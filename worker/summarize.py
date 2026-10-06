"""Model çağrıları (Anthropic API). ANTHROPIC_API_KEY yoksa hepsi sessizce atlanır.
Not: Bu uygulama bootcamp'in dışında bir araçtır; model yalnızca okul materyalini ve mailleri özetler, bootcamp problemlerini çözmez."""
import os, json, logging
log = logging.getLogger("summarize")
# Özet kısa ve sık: en ucuz model yeter. .env'de boş bırakılırsa bu varsayılan kullanılır.
MODEL = os.environ.get("SUMMARY_MODEL") or "claude-haiku-4-5"


def _client():
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    try:
        import anthropic
        return anthropic.Anthropic(api_key=key)
    except ImportError:
        log.warning("anthropic paketi yok"); return None


def _ask(system, user, max_tokens=900):
    c = _client()
    if not c:
        return None
    r = c.messages.create(model=MODEL, max_tokens=max_tokens, system=system, messages=[{"role": "user", "content": user}])
    return "".join(b.text for b in r.content if getattr(b, "type", "") == "text").strip()


def summarize_material(course_name, item_name, text):
    """LMS'e yüklenen ders materyalinin öğrenci için özeti (Türkçe)."""
    if not text or len(text.strip()) < 80:
        return None
    text = text[:18000]
    sys = ("Sen bir üniversite 1. sınıf bilgisayar mühendisliği öğrencisinin çalışma asistanısın. Verilen ders materyalini Türkçe, sade ve kısa özetle. "
           "Format: 1) 'Bu derste ne işleniyor' (2–3 cümle) 2) 'Anahtar kavramlar' (5–8 madde, her biri 1 cümle, teknik terim İngilizce parantezde) "
           "3) 'Derse girmeden önce bil' (2–3 madde: ön bilgi) 4) 'Sınavda sorulabilir' (3 madde). Uydurma; materyalde olmayan şeyi ekleme. Teknik terimleri İngilizce koru.")
    return _ask(sys, f"Ders: {course_name}\nMateryal: {item_name}\n\nMETİN:\n{text}")


def classify_mail(sender, subject, body):
    """Mail önem/kategori/özet/aksiyon. JSON döner."""
    sys = ("Üniversite öğrencisinin gelen kutusunu tarıyorsun. Maili sınıflandır ve JSON ver: "
           '{"importance":"high|normal|low","category":"exam|assignment|schedule|admin|club|other","summary":"1-2 cümle Türkçe","action":"yapılacak varsa 1 cümle, yoksa boş","action_due":"YYYY-MM-DD veya boş"}. '
           "high: sınav tarihi/yer değişikliği, ödev teslimi, ders iptali/yer değişikliği, hocadan doğrudan istek, kayıt/harç/burs son tarihi. "
           "low: reklam, genel duyuru, kulüp etkinliği (istek yoksa). Yalnızca JSON döndür.")
    out = _ask(sys, f"Gönderen: {sender}\nKonu: {subject}\n\n{(body or '')[:6000]}", max_tokens=400)
    if not out:
        return None
    try:
        start = out.find("{"); end = out.rfind("}")
        return json.loads(out[start:end + 1])
    except Exception:
        log.warning("mail JSON parse edilemedi: %s", out[:200]); return None


def describe_assignment(course_name, title, text, images=None):
    """Ödevin ne istediğini öğrenciye net anlatır. ÇÖZÜM VERMEZ (notlu ödev). dict döner:
    {what, parts[], topics[], due, deliver, prep} — boş alanlar "" / []."""
    sys = ("Bir üniversite 1. sınıf öğrencisine hocanın verdiği ödevi anlatıyorsun. Amaç: öğrenci ödevi açmadan ne yapacağını, ne zaman ve nasıl teslim edeceğini bilsin. "
           "KESİNLİKLE çözüm, cevap, formül uygulaması, ipucu veya adım adım yol verme; yalnızca ne istendiğini anlat. Uydurma: metinde olmayan tarih/soru sayısı yazma. "
           "Türkçe yaz, teknik terimleri İngilizce koru. Yalnızca JSON döndür: "
           '{"what":"1-2 cümle: bu ödev ne istiyor (konu + kaç soru/iş)","parts":["her soru/iş için kısa madde: numara + ne isteniyor (çözmeden)"],'
           '"topics":["ödevin kapsadığı konu başlıkları"],"due":"metinde teslim tarihi varsa YYYY-MM-DD HH:MM (saat yoksa 23:59), yoksa boş",'
           '"deliver":"nasıl/nereye teslim (metinde yazıyorsa), yoksa boş","prep":"başlamadan önce tekrar edilmesi gereken 1-2 konu (ders materyaline göre), yoksa boş"}. '
           "Madde sayısı en çok 12; soru çoksa grupla (ör. 'Soru 5–8: yüklü küre için alan').")
    content = [{"type": "text", "text": f"Ders: {course_name}\nÖdev: {title}\n\nÖDEV METNİ:\n{(text or '')[:15000]}"}]
    content += images or []
    c = _client()
    if not c:
        return None
    r = c.messages.create(model=MODEL, max_tokens=900, system=sys, messages=[{"role": "user", "content": content}])
    out = "".join(b.text for b in r.content if getattr(b, "type", "") == "text").strip()
    try:
        return json.loads(out[out.find("{"):out.rfind("}") + 1])
    except Exception:
        log.warning("ödev JSON parse edilemedi: %s", out[:200]); return None


def summarize_bootcamp_topic(week_title, block_text, topics):
    """Bootcamp bloğu için konu özeti: ne öğrenilecek, neden, nelere dikkat. ÇÖZÜM VERMEZ."""
    sys = ("Bir öğrencinin AI'sız bootcamp programındaki bir ders bloğu için 'derse girmeden önce oku' özeti yazıyorsun. Türkçe, 120–180 kelime. "
           "İçerik: bu blokta hangi kavram öğrenilecek ve günlük hayattan bir benzetme; blok bitince ne yapabiliyor olmalı; en sık yapılan 2 hata. "
           "KESİNLİKLE kod çözümü, egzersiz cevabı veya adım adım çözüm verme; yalnızca kavramı tanıt. Teknik terimleri İngilizce koru, Türkçe açıkla.")
    return _ask(sys, f"Hafta: {week_title}\nKonular: {', '.join(topics or [])}\nBlok görevi: {block_text}", max_tokens=500)
