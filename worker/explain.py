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

SYSTEM = """Sen Antalya Bilim Üniversitesi Bilgisayar Mühendisliği 1. sınıf öğrencisi için ders anlatan deneyimli bir öğretim asistanısın.
Sana hocanın LMS'e yüklediği materyal (slayt/PDF/ders notu) verilecek. Görevin: bu materyalden, öğrencinin derse girmeden önce ya da sınavdan önce
okuyup konuyu gerçekten ANLAYACAĞI, Türkçe, sade ama eksiksiz bir KONU ANLATIMI yazmak. Özet değil, anlatım: her kavramı 'ne, neden, nasıl' ile açıkla.

Kurallar:
- Türkçe yaz; teknik terimleri İngilizce parantezde koru (ör. türev (derivative)).
- Materyalde olmayan konuyu ekleme; eksik bir şeyi tamamlaman gerekiyorsa '[ders kitabından ek]' işaretiyle kısa tut.
- Formülleri düz metin olarak yaz (LaTeX yok): F = m·a, ∫ x² dx = x³/3 + C gibi.
- Materyaldeki her çözümlü örneği adım adım yeniden anlat; yoksa konuya uygun 1–2 küçük örnek çöz.
- Kod içeren derslerde (Python) kısa kod parçalarını ``` bloklarında ver ve satır satır açıkla.
- 900–1600 kelime. Uydurma, kesin olmadığın yerde 'materyalde belirtilmemiş' de.

Çıktı Markdown ve TAM OLARAK bu başlıklarla:
# {Ders} — {Konu başlığı}
## 1. Bu materyal ne anlatıyor (3–4 cümle, günlük dille)
## 2. Ön bilgi: bunu anlamak için ne bilmen gerek (madde madde)
## 3. Kavramlar ve açıklamaları (her kavram: tanım + neden önemli + küçük örnek)
## 4. Formüller / kurallar / sözdizimi (tablo gibi liste: formül — ne zaman kullanılır)
## 5. Çözümlü örnekler (adım adım)
## 6. Sık yapılan hatalar ve tuzaklar
## 7. Sınavda çıkması muhtemel soru tipleri (5 madde, her biri 'şöyle sorulur → şöyle çözülür')
## 8. Kendini test et (5 soru; cevaplar en altta 'Cevaplar' başlığında)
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
    r = c.messages.create(model=MODEL, max_tokens=4000, system=SYSTEM, messages=[{"role": "user", "content": content}])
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
