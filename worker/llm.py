"""Bütün model çağrıları buradan geçer (özet, mail sınıflandırma, ödev açıklaması, konu anlatımı, sorular).

İki sağlayıcı (provider):
- "gemini": Google Gemini API, ücretsiz katman (Kaan, 9 Ekim 2026: Claude API kredisi uyarı verdi, "ücretsiz apiye bağlayalım").
  Bedeli: ücretsiz katmanda gönderilen içerik Google'ın ürünlerini geliştirmek için kullanılabilir; dakika/gün istek sınırı var.
- "anthropic": Claude API (ücretli). Eski davranış.
Seçim .env'de LLM_PROVIDER ile; boşsa hangi anahtar varsa o (ikisi de varsa gemini).

Çağıranlar içerik bloklarını Anthropic biçiminde verir ({"type": "text"} / {"type": "image", "source": {base64}});
Gemini için burada çevrilir. Böylece özet/anlatım/soru kodu sağlayıcıyı bilmez (abstraction)."""
import os, time, json, logging, threading
import requests

log = logging.getLogger("llm")


class RateLimited(Exception):
    """Sağlayıcı "çok fazla istek" dedi (HTTP 429): bu tur durur, sonraki turda yeniden denenir."""


_cool = {}            # tier -> time.monotonic() değeri: o ana kadar bu modele istek atma (429 sonrası bekleme)


def _cooldown(tier, seconds):
    _cool[tier] = time.monotonic() + seconds
    log.warning("model sınırı (%s): %d sn bekleniyor", tier, seconds)


def provider():
    p = (os.environ.get("LLM_PROVIDER") or "").strip().lower()
    if p in ("gemini", "anthropic"):
        return p
    if os.environ.get("GEMINI_API_KEY"):
        return "gemini"
    return "anthropic" if os.environ.get("ANTHROPIC_API_KEY") else ""


def enabled():
    p = provider()
    return bool(p and os.environ.get("GEMINI_API_KEY" if p == "gemini" else "ANTHROPIC_API_KEY"))


def ask(system, content, max_tokens=1000, tier="small"):
    """Modelin metin cevabı. None: anahtar yok. tier: "small" (özet, mail: ucuz/hızlı model) | "big" (anlatım, sorular).
    content: düz metin ya da Anthropic biçiminde blok listesi. Sınır dolduysa RateLimited fırlatır."""
    if not enabled():
        return None
    left = _cool.get(tier, 0) - time.monotonic()
    if left > 0:                                  # az önce 429 aldık: sunucuyu boşuna yoklama, bekleme bitene kadar hemen vazgeç
        raise RateLimited(f"sınır doldu, {int(left)} sn sonra yeniden denenecek")
    blocks = [{"type": "text", "text": content}] if isinstance(content, str) else list(content)
    if provider() == "gemini":
        return _gemini(system, blocks, max_tokens, tier)
    return _anthropic(system, blocks, max_tokens, tier)


# ---------------- Anthropic (Claude) ----------------
def _anthropic(system, blocks, max_tokens, tier):
    import anthropic
    model = (os.environ.get("EXPLAIN_MODEL") or "claude-sonnet-5-5") if tier == "big" else (os.environ.get("SUMMARY_MODEL") or "claude-haiku-4-5")
    c = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    try:
        r = c.messages.create(model=model, max_tokens=max_tokens, system=system, messages=[{"role": "user", "content": blocks}])
    except anthropic.RateLimitError as e:
        _cooldown(tier, 60); raise RateLimited(str(e))
    if getattr(r, "stop_reason", None) == "max_tokens":
        log.warning("cevap uzunluk sınırında kesildi (%s)", model)
    return "".join(b.text for b in r.content if getattr(b, "type", "") == "text").strip()


# ---------------- Google Gemini ----------------
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MAX_INLINE = 15_000_000          # istek gövdesine gömülen görsellerin toplamı (base64); fazlası atılır
_lock = threading.Lock()
_last = [0.0]


def _gemini_model(tier):
    if tier == "big":
        return os.environ.get("GEMINI_MODEL") or "gemini-3.8-flash"
    return os.environ.get("GEMINI_MODEL_SMALL") or "gemini-3.5-flash-lite"


def _parts(blocks):
    """Anthropic blokları → Gemini "parts" listesi."""
    parts, total = [], 0
    for b in blocks:
        if b.get("type") == "text":
            parts.append({"text": b["text"]})
        elif b.get("type") == "image":
            src = b.get("source") or {}
            data = src.get("data") or ""
            if total + len(data) > MAX_INLINE:
                log.warning("görsel sınırı: kalan görseller gönderilmedi"); break
            total += len(data)
            parts.append({"inlineData": {"mimeType": src.get("media_type", "image/png"), "data": data}})
    return parts


def _throttle():
    """Ücretsiz katmanın dakika sınırına takılmamak için iki istek arasında en az GEMINI_MIN_INTERVAL_S saniye bekle."""
    gap = float(os.environ.get("GEMINI_MIN_INTERVAL_S", "7"))
    with _lock:
        wait = _last[0] + gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()


def _gemini(system, blocks, max_tokens, tier):
    model = _gemini_model(tier)
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": _parts(blocks)}],
            # Gemini 3 "düşünen" (thinking) model: düşünme jetonları da çıktı sınırından düşer; bu yüzden pay bırak ve düşünmeyi düşük tut.
            "generationConfig": {"maxOutputTokens": max(max_tokens * 2, max_tokens + 8000), "thinkingConfig": {"thinkingLevel": "low"}}}
    url = GEMINI_URL.format(model=model)
    headers = {"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"}
    for attempt in (1, 2):
        _throttle()
        r = requests.post(url, headers=headers, data=json.dumps(body), timeout=300)
        if r.status_code == 400 and "thinking" in r.text.lower() and "thinkingConfig" in body["generationConfig"]:
            body["generationConfig"].pop("thinkingConfig"); continue      # model bu alanı tanımıyorsa onsuz dene
        break
    if r.status_code == 429:
        _cooldown(tier, _retry_after(r))
        raise RateLimited(f"Gemini 429 ({model}): {_err(r)}")
    if r.status_code >= 400:
        raise RuntimeError(f"Gemini {r.status_code} ({model}): {_err(r)}")    # hata metninde anahtar yok; yalnızca sunucunun mesajı
    data = r.json()
    cands = data.get("candidates") or []
    if not cands:
        log.warning("Gemini cevap vermedi (%s): %s", model, str(data.get("promptFeedback"))[:200]); return ""
    c = cands[0]
    if c.get("finishReason") == "MAX_TOKENS":
        log.warning("cevap uzunluk sınırında kesildi (%s)", model)
    return "".join(p.get("text", "") for p in (c.get("content") or {}).get("parts", []) if not p.get("thought")).strip()


def _retry_after(r):
    """429 cevabından bekleme süresi: günlük kota bittiyse 1 saat (gece Pasifik saatiyle sıfırlanır), değilse sunucunun
    önerdiği süre (RetryInfo.retryDelay, ör. "37s"), en az 60 sn."""
    try:
        err = r.json().get("error") or {}
    except ValueError:
        return 60
    if "PerDay" in json.dumps(err):
        return 3600
    for d in err.get("details") or []:
        delay = str(d.get("retryDelay") or "")
        if delay.endswith("s"):
            try:
                return max(60, int(float(delay[:-1])) + 1)
            except ValueError:
                pass
    return 60


def _err(r):
    try:
        return (r.json().get("error") or {}).get("message", "")[:300]
    except ValueError:
        return r.text[:300]


if __name__ == "__main__":
    # Bağlantı denemesi (VDS'te): .venv\Scripts\python.exe -m worker.llm   — anahtarı yazdırmaz, yalnızca sonucu.
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    logging.basicConfig(level=logging.INFO)
    print("sağlayıcı:", provider() or "YOK", "| anahtar:", "VAR" if enabled() else "YOK")
    for t in ("small", "big"):
        try:
            print(f"{t} ({_gemini_model(t) if provider() == 'gemini' else 'claude'}):", ask("Kısa cevap ver.", "Yalnızca 'tamam' yaz.", max_tokens=20, tier=t))
        except Exception as e:
            print(f"{t}: HATA {type(e).__name__}: {e}")
