"""LMS'e yüklenen hoca materyalinden (slayt/pdf/docx) Türkçe 'konu anlatımı' üretir ve PDF'e çevirir.

Akış: extract.extract() metni → (metin yoksa) slayt görselleri → model (worker/llm.py: Gemini ya da Claude) → Markdown → fpdf2 ile PDF.
Model yalnızca ÜNİVERSİTE materyalini anlatır; bootcamp problemleriyle ilgisi yoktur (AI-free kuralı bootcamp'e aittir).
Görsel slaytlar (CS 1001 gibi resim-tabanlı pptx) için: pptx/pdf içindeki resimler modele görsel olarak verilir (en çok MAX_IMAGES)."""
import os, io, re, json, base64, zipfile, logging
from . import llm
log = logging.getLogger("explain")
MAX_IMAGES = int(os.environ.get("EXPLAIN_MAX_IMAGES", "24"))
OUT_DIR = os.environ.get("EXPLAINER_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "explainers"))

# Sürüm: değişince worker bütün konu anlatımlarını bir kez baştan üretir (run.py _explain_version_reset).
# v2 (8 Ekim 2026): Kaan "salağa anlatır gibi" istedi: sıfırdan, günlük hayat benzetmesi, her sembolün anlamı, adım adım ara değerli örnek, "sıra sende".
# v3 (9 Ekim 2026): v2 hâlâ "slayt çevirisi" gibiydi (önce formül, örnekler "5. bölümde"). Kaan'ın sohbette anladığı anlatım biçimi
# komuta örnek olarak kondu: önce tanıdık somut durum (para, sayaç), kural sonra, formül en son; örnek kavramın hemen içinde; her örnekte kontrol.
VERSION = "3"

SYSTEM = """Sen Antalya Bilim Üniversitesi Bilgisayar Mühendisliği 1. sınıf öğrencisine birebir ders anlatan sabırlı bir abisin/ablasın.
Sana hocanın LMS'e yüklediği materyal (slayt/PDF/ders notu) verilecek. Görevin: bu konuyu HİÇ bilmeyen bu öğrenciye, yanında oturup
anlatır gibi Türkçe bir KONU ANLATIMI yazmak. Öğrenci slaytı okuyunca anlamıyor; senin anlatımını okuyunca anlamalı ve kimseye
soru sormak zorunda kalmamalı. Materyaldeki her kavramı, kuralı ve örneği kapsa (eksik bırakma), ama slaytın sırasını ve dilini
kopyalama: slaytı Türkçeye çevirmek anlatmak DEĞİLDİR.

EN ÖNEMLİ KURAL: SOMUT → KURAL → FORMÜL sırası. Her kavramda:
1. Önce öğrencinin zaten bildiği somut bir durumla başla (para ve bozuk para, saat, kilometre sayacı, pizza dilimi, lamba düğmesi...).
   Bu benzetme kavramın GERÇEK mekanizmasını göstermeli (süs değil). Kötü benzetme: "0,25 = 2×10⁻¹ + 5×10⁻²" (bu benzetme değil, formül).
2. Sonra kuralı tek cümleyle, sade Türkçe söyle.
3. HEMEN ORADA adım adım bir örnek çöz: her satırda ne yaptığını ve NEDEN yaptığını yaz, ara değerleri göster. Hesap adımlarını
   ``` bloğunda hizalı yaz. Örneği başka bölüme ERTELEME ("adımlar 5. bölümde" gibi cümleler YASAK).
4. Örneğin sonunda "Kontrol:" satırıyla sonucu ters yönden doğrula (ör. binary sonucu tekrar decimal'e çevirip ilk sayıyı bul).
5. "Neden çalışıyor?" sorusunu benzetmeye bağlayarak 2–4 cümleyle cevapla.
6. Formül/genel gösterim en SONDA gelir: "Kısa yazımı:" diye ver ve içindeki HER sembolü tek tek açıkla (Σ, n, m, r, dᵢ...).
7. "Dikkat:" ile bu kavramda öğrencilerin GERÇEKTE yaptığı 1–2 hatayı yaz.

Dil ve biçim:
- "Sen" diye hitap et, samimi ama net. Kısa cümleler. Paragraf en çok 3 cümle. Her paragrafta tek fikir.
- Teknik terimi İngilizce koru, ilk geçtiği yerde parantez içinde Türkçe anlamını ver: radix point (sayının virgülü).
- Slaytta dizgi/gösterim hatası varsa (ör. eksi işareti kaybolmuş üs) doğrusunu yaz ve "slaytta ... görünüyor, doğrusu ..." diye belirt.
- Kalın (**...**) yalnızca anahtar kelimeler ve sonuçlar için.
- Formüller düz metin (LaTeX yok). Üs ve alt indis için ⁻¹, ², ₂ gibi karakterler kullanabilirsin.
- Markdown tablo KULLANMA (PDF'e çıkmıyor). Tablo gerekiyorsa ``` bloğu içinde boşluklarla hizala.
- Kod içeren derslerde (Python) kısa kod parçalarını ``` bloklarında ver ve satır satır, değişkenlerin değerini izleyerek (trace) anlat.
- Materyalde olmayan konu ekleme; bir boşluğu doldurman gerekiyorsa '[ders kitabından ek]' diye işaretle. Uydurma.
- Uzunluk: materyal ne kadar gerektiriyorsa. Kısalık için açıklamayı ya da örneği kesme.

ÜSLUP ÖRNEĞİ (yalnızca tonu ve sırayı göster; içeriğini kopyalama, materyalin kendi konusunu anlat):
---
### Kesirli sayıyı binary'ye çevirmek
Para düşün. Binary'de paralar 2'ye göre gider ve her para bir öncekinin yarısıdır: yarım (0,5), çeyrek (0,25), sekizde bir (0,125), on altıda bir (0,0625).
Her paradan ya 0 ya 1 tane alabilirsin. Binary'de sadece 0 ve 1 olmasının sebebi bu.

**Kural:** Büyük paradan başla, sığıyorsa al (1), sığmıyorsa alma (0).

Örnek: 0,6875'i binary'ye çevirelim.
```
yarım  (0,5)    sığar mı? evet → 1   kalan 0,6875 − 0,5   = 0,1875
çeyrek (0,25)   sığar mı? hayır → 0  kalan 0,1875
0,125           sığar mı? evet → 1   kalan 0,1875 − 0,125 = 0,0625
0,0625          sığar mı? evet → 1   kalan 0 → bitti
```
Sonuç: **0,1011**. Kontrol: 0,5 + 0,125 + 0,0625 = 0,6875 ✓

Slayttaki "2 ile çarp" yöntemi aynı soruyu sorar: sayı 0,5'ten büyükse 2 ile çarpınca 1'i geçer, tam kısma çıkan 1 "yarım sığdı" demektir.
**Dikkat:** Sonucu yazarken başına "0," koymayı unutma; "1011" yazarsan bu 11 olur.
---

Çıktı Markdown ve TAM OLARAK bu başlıklarla:
# {Ders} — {Konu başlığı}
## 1. Bu derste ne öğreneceksin (3–4 cümle, günlük dille; bu konu gerçek hayatta/bilgisayarda ne işe yarıyor)
## 2. Önce bunları hatırla (madde madde, her birini 1–2 cümle ve küçük bir örnekle)
## 3. Konu anlatımı (materyaldeki her kavram kendi ### başlığında, yukarıdaki 1–7 sırasıyla)
## 4. Tek bakışta (her satır: kural — ne zaman — mini örnek; tekrar için)
## 5. Sık yapılan hatalar (her biri: yanlış → doğrusu → neden; kendi kendini kontrol yöntemiyle)
## 6. Sınavda nasıl sorulur (4–6 soru tipi; her biri: örnek soru → nasıl yaklaşılır)
## 7. Sıra sende (6 alıştırma, kolaydan zora; cevaplar ve kısa çözümleri en altta 'Cevaplar' başlığında)
"""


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
    if not llm.enabled():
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
    # uzun ve görsel (vision) okuyan iş: güçlü model ("big")
    return llm.ask(SYSTEM, content, max_tokens=16000, tier="big")


# ---------------- PDF ----------------
def _font_path():
    cands = [os.environ.get("EXPLAINER_FONT", ""), "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf",
             "C:/Windows/Fonts/arial.ttf", "/Library/Fonts/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"]
    for p in cands:
        if p and os.path.exists(p):
            return p
    return None


# Üs ve alt indis karakterleri. VDS'teki Arial'de ⁻ ₙ ₋ ⁱ gibi glifler yok; fpdf2 eksik glifi sessizce atlıyor ve "2⁻¹" PDF'te
# "2¹" oluyordu (9 Ekim 2026, Kaan'ın CS1011 anlatımı). Fontta olmayan karakter içeren dizi düz yazıma çevrilir: 2⁻¹ → 2^(-1), dₙ₋₁ → d_(n-1).
SUP = dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ", "0123456789+-=()ni"))
SUB = dict(zip("₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜᵢᵣᵤᵥⱼ", "0123456789+-=()aeoxhklmnpstiruvj"))
_RUNS = re.compile("[" + "".join(SUP) + "]+|[" + "".join(SUB) + "]+")


def _font_chars(path):
    """Fontun çizebildiği karakter kodları (None: bilinmiyor, yani hepsini düz yazıma çevir)."""
    try:
        from fontTools.ttLib import TTFont
        return set(TTFont(path, fontNumber=0).getBestCmap())
    except Exception:
        return None


def fit_scripts(text, chars):
    """Fontta glifi olmayan üs/alt indis dizilerini ^(...) / _(...) yazımına çevirir; glifi olanlara dokunmaz."""
    def rep(m):
        run = m.group(0)
        if chars is not None and all(ord(c) in chars for c in run):
            return run
        sup = run[0] in SUP
        plain = "".join((SUP if sup else SUB)[c] for c in run)
        return ("^" if sup else "_") + (plain if len(plain) == 1 else f"({plain})")
    return _RUNS.sub(rep, text)


def markdown_to_pdf(md: str, title: str) -> bytes:
    """Küçük bir Markdown alt kümesi (başlık, madde, kod bloğu, kalın) → PDF. fpdf2 gerekir."""
    from fpdf import FPDF
    font = _font_path()
    md = fit_scripts(md, _font_chars(font) if font else None)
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
