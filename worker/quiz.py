"""Pekiştirme soruları (Sorular sekmesi).

1) Ders PDF'leri: hocanın LMS dosyasından model 15 soru üretir (5 hatırlama, 6 çoktan seçmeli, 4 uygulama), her birinin cevabı ve
   kısa açıklamasıyla. Kaynak sırası: dosyanın metni → (metin yoksa) daha önce üretilmiş konu anlatımı → (o da yoksa) slayt görselleri.
   Adı ödev olan dosyalardan soru ÜRETİLMEZ: notlu ödevin cevabını vermiş oluruz.
2) Bootcamp: model YOK (bootcamp AI-free). Soru, haftanın planından (konular + Mastery Gate) türetilir; cevap resmi kaynakta,
   Kaan bakmadan cevaplar, sonra kaynaktan kontrol edip kendini puanlar (retrieval practice)."""
import os, re, json, logging
from app.models import Question, LmsItem, Course, Week, utcnow
from . import explain

log = logging.getLogger("quiz")
MODEL = os.environ.get("QUIZ_MODEL") or explain.MODEL                  # soru kalitesi önemli: konu anlatımıyla aynı (güçlü) model
N = 15
# Notlu iş dosyaları (ödev, quiz, sınav): bunlardan soru-cevap üretmek ödevi çözmek olur. "Assignment" tek başına değil
# (CS1001'de "Variables and Assignment" bir ders konusu), yalnızca "Assignment 2" gibi numaralıysa ödev sayılır.
HOMEWORK = re.compile(r"homework|ödev|odev|problem\s*set|\bhw\s*\d*\b|assignment\s*#?\d|\bquiz|\bexam\b|\bsınav|midterm|\bfinal\s*(exam|sınav)", re.I)

SYSTEM = f"""Sen bir üniversite 1. sınıf Bilgisayar Mühendisliği öğrencisi için, hocanın ders materyalinden pekiştirme soruları hazırlayan öğretim asistanısın.
Amaç: öğrenci materyali çalıştıktan sonra gerçekten anlayıp anlamadığını görsün (retrieval practice).

Kurallar:
- Tam {N} soru: 5 tane "recall" (kısa cevap: tanım, kavram, kural), 6 tane "mcq" (çoktan seçmeli, 4 şık, ANLAMA ölçer; ezber değil),
  4 tane "problem" (uygulama: küçük hesap, dönüşüm, kod izleme (trace) ya da örnek üzerinde akıl yürütme). Kolaydan zora sırala.
- YALNIZCA verilen materyaldeki konulardan sor; materyalde olmayan bilgi gerektiren soru yazma.
- Türkçe yaz; teknik terimleri İngilizce koru (ör. işaretli sayı (signed number)). Formüller düz metin (LaTeX yok).
- mcq çeldiricileri makul olsun (öğrencilerin sık yaptığı hatalar); "hepsi/hiçbiri" şıkkı kullanma; doğru şıkkın yeri dağılsın.
- Her sorunun cevabı kesin ve materyale göre doğru olmalı; emin olmadığın soruyu yazma.
- "answer": recall/problem için kısa örnek cevap (problemde çözüm adımları 1–4 satır); mcq için doğru şıkkın sırası (0–3, sayı).
- "why": 1–3 cümle: neden doğru, öğrencinin karıştırabileceği nokta.
- "topic": sorunun konusu, 2–5 kelime.

Yalnızca JSON döndür:
{{"questions":[{{"kind":"recall|mcq|problem","topic":"...","q":"soru metni","choices":["A","B","C","D"],"answer":"...","why":"..."}}]}}
(choices yalnızca mcq'da.)"""


def _clean(raw):
    """Model çıktısını doğrula: bozuk soruyu at, mcq'da 4 şık ve geçerli cevap sırası şart."""
    out = []
    for q in raw or []:
        if not isinstance(q, dict):
            continue
        kind = q.get("kind") if q.get("kind") in ("recall", "mcq", "problem") else "recall"
        text = str(q.get("q") or "").strip()
        if not text:
            continue
        choices = None
        ans = q.get("answer")
        if kind == "mcq":
            choices = [str(c).strip() for c in (q.get("choices") or [])]
            try:
                ai = int(str(ans).strip())
            except ValueError:
                ai = next((i for i, c in enumerate(choices) if c == str(ans).strip()), -1)   # model şıkkın metnini yazdıysa
            if len(choices) != 4 or not all(choices) or not 0 <= ai < 4:
                continue
            ans = str(ai)
        else:
            ans = str(ans or "").strip()
            if not ans:
                continue
        out.append(dict(kind=kind, topic=str(q.get("topic") or "")[:200], question=text, choices=choices, answer=ans, explanation=str(q.get("why") or "").strip()))
    return out


def make_questions(course_name, item_name, text=None, images=None):
    """Materyalden soru listesi (dict). None: model yok; []: üretilemedi."""
    c = explain._client()
    if not c:
        return None
    content = [{"type": "text", "text": f"Ders: {course_name}\nMateryal: {item_name}\n"}]
    if text:
        content.append({"type": "text", "text": "MATERYAL:\n" + text[:40000]})
    elif images:
        content.append({"type": "text", "text": "Materyal metin içermiyor; slayt görselleri sırayla aşağıda."})
        content += images
    else:
        return []
    r = c.messages.create(model=MODEL, max_tokens=7000, system=SYSTEM, messages=[{"role": "user", "content": content}])
    out = "".join(b.text for b in r.content if getattr(b, "type", "") == "text").strip()
    try:
        data = json.loads(out[out.find("{"):out.rfind("}") + 1])
    except ValueError:
        log.warning("soru JSON'u okunamadı: %s", out[:200]); return []
    return _clean(data.get("questions"))


def eligible(it):
    """Soru üretilecek dosya mı: LMS kaynağı (dosya) ve ödev/sınav dosyası değil."""
    return it.modtype == "resource" and not HOMEWORK.search(f"{it.name or ''} {it.file_name or ''}")


def generate_for_item(s, it, download=None):
    """Bir LMS dosyası için soruları üretip yazar; yazılan soru sayısını döner (zaten varsa dokunmaz).
    download(url) -> bytes: metni olmayan slaytlar için dosyayı indirir (LMS'e en çok 1 istek)."""
    have = s.query(Question).filter_by(lms_item_id=it.id).count()
    if have:
        it.quiz_status = "ok"; s.commit(); return 0
    if not eligible(it):
        it.quiz_status = "none"; s.commit(); return 0
    text = it.text if it.text and len(it.text.strip()) >= 200 else (it.explainer_md or None)   # konu anlatımı da materyalden üretildi
    images = None
    fn = (it.file_name or "").lower()
    if not text and download and it.file_url and fn.endswith((".pdf", ".pptx")):
        data = download(it.file_url)
        imgs = (explain.images_from_pptx(data) if fn.endswith(".pptx") else explain.images_from_pdf(data)) if data else []
        images = explain._image_blocks(imgs) or None
    if not text and not images:
        it.quiz_status = "none"; s.commit(); return 0
    c = s.query(Course).filter_by(code=it.course_code).one_or_none()
    qs = make_questions(c.name if c else it.course_code, it.name, text, images)
    if qs is None:                      # anahtar yok: işaretleme, anahtar gelince yeniden denenir
        return 0
    if not qs:
        it.quiz_status = "none"; s.commit(); return 0
    if s.query(Question).filter_by(lms_item_id=it.id).count():     # bu arada (ör. worker ile panel aynı anda) üretildiyse ikinciyi yazma
        it.quiz_status = "ok"; s.commit(); return 0
    for i, q in enumerate(qs, 1):
        s.add(Question(lms_item_id=it.id, course_code=it.course_code, idx=i, **q))
    it.quiz_status = "ok"; s.commit()
    return len(qs)


# ---------------- bootcamp (model yok) ----------------
def _plain(t):
    return re.sub(r"`", "", str(t or "")).strip()


def bootcamp_questions(w):
    """Haftanın planından en çok 15 soru: her konu için 'bakmadan açıkla', her Mastery Gate maddesi için 'göster'.
    Cevap resmi kaynakta (haftanın kaynak listesi); Kaan önce bakmadan cevaplar, sonra kontrol edip kendini puanlar."""
    if (w.kind or "content") != "content":
        return []
    src = "; ".join(r[0] for r in (w.resources or [])[:3] if r) or "haftanın kaynakları"
    out = []
    for t in (w.topics or []):
        out.append(dict(kind="explain", topic=_plain(t)[:200], question=f"Bakmadan, kendi cümlelerinle açıkla ve kağıda küçük bir örnek yaz: {_plain(t)}",
                        answer=f"Kontrol: {src}. Açıklaman kaynaktaki tanımla örtüşüyor ve örneğin çalışıyorsa 'Bildim' de.", explanation=""))
    for g in (w.gate or []):
        out.append(dict(kind="explain", topic="Mastery Gate", question=f"Şimdi göster (bakmadan): {_plain(g)}",
                        answer=f"Kontrol: {src}. Takılmadan yapabildiysen 'Bildim' de; takıldığın yeri not et ve kaynağa dön.", explanation=""))
    return out[:N]


def ensure_week(s, n):
    """Bootcamp haftasının soruları yoksa plandan oluşturur (idempotent). Soru sayısını döner."""
    have = s.query(Question).filter_by(week_n=n).count()
    if have:
        return have
    w = s.get(Week, n)
    qs = bootcamp_questions(w) if w else []
    for i, q in enumerate(qs, 1):
        s.add(Question(week_n=n, course_code="BOOTCAMP", idx=i, **q))
    s.commit()
    return len(qs)
