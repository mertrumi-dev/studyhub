"""Dosyadan metin çıkarma: pdf, docx, pptx (metin yoksa boş döner — resimli slaytlar için OCR yok)."""
import io, re, zipfile, logging
log = logging.getLogger("extract")


def _xml_text(xml, para_tag):
    xml = re.sub(rf"</{para_tag}>", "\n", xml)
    xml = re.sub(r"<[^>]+>", "", xml)
    xml = xml.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
    return re.sub(r"\n{3,}", "\n\n", xml).strip()


def docx_text(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return _xml_text(z.read("word/document.xml").decode("utf-8", "ignore"), "w:p")


def pptx_text(data: bytes) -> str:
    out = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = sorted([n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)], key=lambda n: int(re.search(r"(\d+)", n).group(1)))
        for n in names:
            t = _xml_text(z.read(n).decode("utf-8", "ignore"), "a:p")
            num = re.search(r"(\d+)", n).group(1)
            if t.strip():
                out.append("--- Slayt " + num + " ---\n" + t)
    return "\n".join(out)


def pdf_text(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        log.warning("pypdf yok"); return ""
    try:
        r = PdfReader(io.BytesIO(data))
        return "\n".join((p.extract_text() or "") for p in r.pages[:60])
    except Exception as e:
        log.warning("pdf okunamadı: %s", e); return ""


def extract(data: bytes, mime: str, name: str) -> str:
    n = (name or "").lower()
    try:
        if "pdf" in mime or n.endswith(".pdf"):
            return pdf_text(data)
        if "wordprocessingml" in mime or n.endswith(".docx"):
            return docx_text(data)
        if "presentationml" in mime or n.endswith(".pptx"):
            return pptx_text(data)
        if mime.startswith("text/") or n.endswith((".txt", ".md", ".py", ".c")):
            return data.decode("utf-8", "ignore")
    except Exception as e:
        log.warning("extract hata %s: %s", name, e)
    return ""
