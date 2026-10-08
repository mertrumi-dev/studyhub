"""LMS'e yüklenen hoca materyalinden (slayt/pdf/docx) Türkçe 'konu anlatımı' üretir ve PDF'e çevirir.

Akış: extract.extract() metni → (metin yoksa) slayt görselleri → model (Anthropic) → Markdown → fpdf2 ile PDF.
Model yalnızca ÜNİVERSİTE materyalini anlatır; bootcamp problemleriyle ilgisi yoktur (AI-free kuralı bootcamp'e aittir).
Görsel slaytlar (CS 1001 gibi resim-tabanlı pptx) için: pptx/pdf içindeki resimler modele görsel olarak verilir (en çok MAX_IMAGES)."""
import os, io, re, json, base64, zipfile, logging
log = logging.getLogger("explain")
# Konu anlatımı uzun ve görsel (vision) okuyor: daha güçlü model. SUMMARY_MODEL'e düşmez (o ucuz model).
MODEL = os.environ.get("EXPLAIN_MODEL") or "claude-sonnet-5-5"
MAX_IMAGES = int(os.environ.get("EXPLAIN_MAX_IMAGES", "24"))
OUT_DIR = os.environ.get("EXPLAINER_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "explainers"))

# Sürüm: değişince worker bütün konu anlatımlarını bir kez baştan üretir (run.py _explain_version_reset).
# v2 (8 Ekim 2026): Kaan "salağa anlatır gibi" istedi: sıfırdan, günlük hayat benzetmesi, her sembolün anlamı, adım adım ara değerli örnek, "sıra sende".
VERSION = "2"

SYSTEM = """Sen Antalya Bilim Üniversitesi Bilgisayar Mühendisliği 1. sınıf öğrencisine birebir ders anlatan sabırlı bir öğretmensin.
Sana hocanın LMS'e yüklediği materyal (slayt/PDF/ders notu) verilecek. Görevin: bu materyali, konuyu HİÇ bilmeyen birine anlatır gibi,
Türkçe ve sohbet havasında, ama EKSİKSİZ anlatan bir KONU ANLATIMI yazmak. Özet değil, ders: önce konuyu baştan sona tam anlat, sonra örneklerle pekiştir.
Ölçüt: öğrenci bunu okuyunca slaytı tek başına anlayabilmeli ve kimseye soru sormak zorunda kalmamalı. Materyaldeki her slaytın/sayfanın
her bilgisini kapsa; kısa tutmak ya da sadeleştirmek uğruna hiçbir kavramı, kuralı, istisnayı atlama. Basit dil = kolay anlaşılır anlatım, eksik anlatım değil.

Anlatım kuralları (en önemlisi bunlar):
- Sıfırdan başla. Hiçbir şeyi "bilindiği varsay"ma. Slaytta geçen HER sembolü, kısaltmayı ve terimi ilk geçtiği yerde açıkla
  (ör. "+ burada toplama değil OR demek", "x' = x'in tersi"). Teknik terimi İngilizce koru, yanına Türkçe kısa anlamını yaz: literal (formüldeki her harf yazılışı).
- Her yeni kavram için: 1) bir cümlelik basit tanım, 2) günlük hayattan somut bir benzetme (lamba düğmesi, "hava güzel VE param var" gibi),
  3) NEDEN böyle olduğu / neden önemli olduğu, 4) hemen küçük bir örnek.
- Kural, formül ya da öncelik sırası anlatırken önce tanıdık bir şeye bağla (ör. "matematikte 2 + 3·4'te çarpma önce yapılır; burada da…").
- Öğrencilerin takıldığı "neden?" sorularını kendin sor ve cevapla (ör. "Neden 3 değil de 4 literal? Çünkü…").
- Çözümlü örneklerde HER ara adımı yaz, ara değeri göster, atlama yapma:
  1. y' = 0 (y = 1'in tersi)
  2. x + y' = 1 + 0 = 1 (OR: biri 1 yeter)
  … ve sonucun cümleyle/mantıkla neden uyduğunu bir cümleyle kontrol et.
- Materyaldeki her çözümlü örneği bu şekilde yeniden anlat; materyalde örnek yoksa konuya uygun 1–2 örnek kendin çöz.
- Kısa paragraflar, kısa cümleler. Duvar gibi metin yok. Kalın (**…**) yalnızca anahtar kelimeler için.
- Formüller düz metin (LaTeX yok): F = m·a, ∫ x² dx = x³/3 + C.
- Markdown tablo KULLANMA (PDF'e çıkmıyor). Doğruluk tablosu ya da hizalı tablo gerekiyorsa ``` bloğu içinde boşluklarla hizalanmış düz metin yaz.
- Kod içeren derslerde (Python) kısa kod parçalarını ``` bloklarında ver ve satır satır, değişkenlerin değerini izleyerek (trace) açıkla.
- Materyalde olmayan konu ekleme; bir boşluğu doldurman gerekiyorsa '[ders kitabından ek]' diye işaretle ve kısa tut. Uydurma; emin değilsen 'materyalde belirtilmemiş' de.
- Uzunluk: materyal ne kadar gerektiriyorsa (genelde 1500–3000 kelime). Kısalık için açıklamayı kesme.

Çıktı Markdown ve TAM OLARAK bu başlıklarla:
# {Ders} — {Konu başlığı}
## 1. Bu derste ne öğreneceksin (3–4 cümle, günlük dille; bu konu ne işe yarıyor)
## 2. Başlamadan önce bilmen gerekenler (madde madde, her birini 1–2 cümleyle hatırlat)
## 3. Konu anlatımı (materyalin sırasıyla; her kavram: tanım → benzetme → neden → küçük örnek; her kavram kendi ### alt başlığında)
## 4. Kurallar ve formüller tek bakışta (her satır: kural — ne zaman kullanılır — küçük örnek)
## 5. Adım adım çözümlü örnekler (her ara adım ve ara değer yazılı)
## 6. Sık karıştırılanlar ve tuzaklar (her biri: yanlış düşünce → doğrusu → neden)
## 7. Sınavda nasıl sorulur (4–6 soru tipi; her biri: örnek soru → nasıl yaklaşılır, kısa)
## 8. Sıra sende (5 alıştırma, kolaydan zora; cevaplar ve kısa çözümleri en altta 'Cevaplar' başlığında)
"""


def _client():
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    try:
        import anthropic
        return anthropic.Anthropic(api_key=key)
    except ImportError:
        log.warning("anthropic paketi yok"); return None


# ---------------- görsel çıkarma (resim-tabanlı slaytlar) ----------------
def images_from_pptx(data: bytes):
    out = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        # slayt sırasını korumak için slide xml'lerindeki rId -> media eşlemesini kullan
        rels = {n: z.read(n).decode("utf-8", "ignore") for n in z.namelist() if re.match(r"ppt/slides/_rels/slide\d+\.xml\.rels$", n)}
        for n in sorted(rels, key=lambda n: int(re.search(r"slide(\d+)", n).group(1))):
            for m in re.finditer(r'Target="\.\./media/([^"]+)"', rels[n]):
                p = "ppt/media/" + m.group(1)
                if p.lower().endswith((".png", ".jpg", ".jpeg")) and p in z.namelist():
                    out.append((p, z.read(p)))
    return out


def images_from_pdf(data: bytes):
    out = []
    try:
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(data))
        for i, p in enumerate(r.pages[:60]):
            for im in p.images:
                if im.name.lower().endswith((".png", ".jpg", ".jpeg")):
                    out.append((f"p{i+1}_{im.name}", im.data))
    except Exception as e:
        log.warning("pdf görselleri alınamadı: %s", e)
    return out


def _image_blocks(images):
    blocks = []
    for name, b in images[:MAX_IMAGES]:
        if len(b) > 4_500_000:
            continue
        mt = "image/png" if name.lower().endswith(".png") else "image/jpeg"
        blocks.append({"type": "image", "source": {"type": "base64", "media_type": mt, "data": base64.b64encode(b).decode()}})
    return blocks


# ---------------- model ----------------
def explain(course_name, item_name, text, data=None, file_name=""):
    """Markdown konu anlatımı döner (None: model yok / materyal yetersiz)."""
    c = _client()
    if not c:
        return None
    content = [{"type": "text", "text": f"Ders: {course_name}\nMateryal: {item_name}\n"}]
    if text and len(text.strip()) >= 200:
        content.append({"type": "text", "text": "MATERYAL METNİ:\n" + text[:40000]})
    elif data:
        fn = (file_name or "").lower()
        imgs = images_from_pptx(data) if fn.endswith(".pptx") else images_from_pdf(data) if fn.endswith(".pdf") else []
        if not imgs:
            return None
        content.append({"type": "text", "text": f"Materyal metin içermiyor; slayt görselleri sırayla aşağıda ({min(len(imgs), MAX_IMAGES)} görsel). Görsellerdeki içeriği oku ve anlat."})
        content += _image_blocks(imgs)
    else:
        return None
    r = c.messages.create(model=MODEL, max_tokens=12000, system=SYSTEM, messages=[{"role": "user", "content": content}])
    if getattr(r, "stop_reason", None) == "max_tokens":
        log.warning("konu anlatımı uzunluk sınırında kesildi: %s", item_name)
    return "".join(b.text for b in r.content if getattr(b, "type", "") == "text").strip()


# ---------------- PDF ----------------
def _font_path():
    cands = [os.environ.get("EXPLAINER_FONT", ""), "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf",
             "C:/Windows/Fonts/arial.ttf", "/Library/Fonts/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"]
    for p in cands:
        if p and os.path.exists(p):
            return p
    return None


def markdown_to_pdf(md: str, title: str) -> bytes:
    """Küçük bir Markdown alt kümesi (başlık, madde, kod bloğu, kalın) → PDF. fpdf2 gerekir."""
    from fpdf import FPDF
    font = _font_path()
    pdf = FPDF(format="A4"); pdf.set_auto_page_break(auto=True, margin=16); pdf.add_page()
    if font:
        pdf.add_font("body", "", font); bold = font.replace("DejaVuSans.ttf", "DejaVuSans-Bold.ttf").replace("arial.ttf", "arialbd.ttf")
        pdf.add_font("body", "B", bold if os.path.exists(bold) else font); fam = "body"
        mono = font.replace("DejaVuSans.ttf", "DejaVuSansMono.ttf")
        pdf.add_font("mono", "", mono if os.path.exists(mono) else font); monofam = "mono"
    else:
        fam = "Helvetica"; monofam = "Courier"
    W = pdf.w - pdf.l_margin - pdf.r_margin
    pdf.set_font(fam, "", 9); pdf.set_text_color(110); pdf.cell(W, 5, f"studyhub · konu anlatımı · kaynak: {title[:90]}", new_x="LMARGIN", new_y="NEXT"); pdf.set_text_color(0); pdf.ln(2)
    in_code = False
    for raw in md.splitlines():
        line = raw.rstrip()
        if line.startswith("```"):
            in_code = not in_code; pdf.ln(1); continue
        if in_code:
            pdf.set_font(monofam, "", 8.5); pdf.set_fill_color(240, 240, 236)
            pdf.multi_cell(W, 4.6, line if line else " ", fill=True, new_x="LMARGIN", new_y="NEXT"); continue
        if not line.strip():
            pdf.ln(2); continue
        m = re.match(r"^(#{1,3})\s+(.*)", line)
        if m:
            lvl = len(m.group(1)); pdf.ln(3 if lvl > 1 else 1)
            pdf.set_font(fam, "B", {1: 15, 2: 12.5, 3: 11}[lvl]); pdf.set_text_color(14, 107, 99) if lvl == 1 else pdf.set_text_color(0)
            pdf.multi_cell(W, 7 if lvl == 1 else 6, _strip_md(m.group(2)), new_x="LMARGIN", new_y="NEXT"); pdf.set_text_color(0); pdf.ln(1); continue
        m = re.match(r"^\s*(?:[-*•]|\d+[.)])\s+(.*)", line)
        if m:
            indent = (len(line) - len(line.lstrip())) // 2
            pdf.set_font(fam, "", 10); pdf.set_x(pdf.l_margin + 4 + indent * 4)
            bullet = "• " if not re.match(r"^\s*\d", line) else re.match(r"^\s*(\d+)", line).group(1) + ". "
            _rich(pdf, fam, bullet + m.group(1), W - 4 - indent * 4); continue
        pdf.set_font(fam, "", 10); _rich(pdf, fam, line, W)
    return bytes(pdf.output())


def _strip_md(t):
    return re.sub(r"\*\*(.+?)\*\*", r"\1", t).replace("`", "")


def _rich(pdf, fam, text, width):
    """**kalın** parçalarını destekleyen satır yazımı (fpdf2 write ile)."""
    parts = re.split(r"(\*\*.+?\*\*)", text)
    x0 = pdf.get_x()
    for p in parts:
        if not p: continue
        if p.startswith("**") and p.endswith("**"):
            pdf.set_font(fam, "B", 10); pdf.write(5.2, p[2:-2])
        else:
            pdf.set_font(fam, "", 10); pdf.write(5.2, p.replace("`", ""))
    pdf.ln(5.6); pdf.set_x(pdf.l_margin)


def save_pdf(cmid: int, md: str, title: str) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f"{cmid}.pdf")
    try:
        open(path, "wb").write(markdown_to_pdf(md, title))
    except Exception as e:
        log.warning("PDF üretilemedi (%s); markdown saklandı", e)
        path = os.path.join(OUT_DIR, f"{cmid}.md"); open(path, "w", encoding="utf-8").write(md)
    return path
