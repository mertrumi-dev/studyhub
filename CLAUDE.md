# studyhub — Claude Code için proje bağlamı

Kaan'ın kişisel canlı çalışma paneli: bootcamp planı (54 takvim haftası: 40 içerik + 14 vize/final kampı) + ABÜ ders programı + LMS (Moodle HTML scraping) + Outlook (Microsoft Graph, device code) + Anthropic API özetleri + hoca dosyalarından Türkçe konu anlatımı PDF'leri.

## Çalışma ortamı
- **Hedef: Windows Server VDS, Docker'sız.** PostgreSQL 16 (Windows servisi), web = `serve.py` (waitress), worker = `python -m worker.run`, ikisi de NSSM servisi. Adımlar: `deploy/windows/README-windows.md`. Docker dosyaları (Linux için) duruyor, silme.
- Shell PowerShell 5.1: `??`, `&&` yok; `$args` otomatik değişken. Yol ayırıcı `\`.
- `.env` repo kökünde; `app/db.py` ve `worker/__init__.py` python-dotenv ile yükler. `.env` asla commit edilmez.

## Kod haritası
- `app/models.py` — tablolar (Week.kind = content|camp; kamp haftası n = 100 + takvim haftası). `app/seed.py` — `data/*.json`'dan idempotent yükleme (kullanıcı verisi korunur).
- `app/__init__.py` — REST API (/api/day, /api/week, /api/lms/<id>/explainer ...), HTTP Basic auth (APP_PASSWORD).
- `app/static/` — vanilla JS SPA, 4 sekme (Haftalık program / Ödevler / Önemli notlar / Reviewler).
- `worker/run.py` — tur: sync_lms → sync_outlook → summarize_pending → explain_pending. `worker/explain.py` — konu anlatımı (metin yoksa slayt görselleri → vision) + fpdf2 PDF.
- `data/weeks.json`, `data/university.json` — plan verisi; ÜRETİLMİŞ dosyalar (kaynak: bootcamp planlama reposu `export.py`). Elle düzenleme yerine orada değiştir.

## Kurallar (değişmez)
- Model çağrıları yalnızca **üniversite materyali ve mailler** içindir. Bootcamp görevleri için asla çözüm/kod üretme (bootcamp AI-free; `summarize_bootcamp_topic` yalnızca kavram tanıtır).
- LMS şifresi yalnızca sunucudaki `.env`'de durur; loglara/nota yazma.
- Kaan öğreniyor: değişiklikten önce ne/neden/hangi kavram (kısa, Türkçe); sonunda "What you should understand" 3–5 madde. Hata ayıklamada: belirti → hipotez → kanıt → kök neden → en küçük düzeltme → doğrulama.
- Yıkıcı komut yok (DROP, Remove-Item -Recurse, git reset --hard) — önce sor.

## Açık işler
1. VDS'te kurulum + ilk `worker.run once` çıktısını doğrula (LMS login: SSO olursa MOODLE_SESSION yolu).
2. Outlook device-code login; okul tenant'ı üçüncü taraf uygulamaya izin vermezse alternatif: Outlook kuralı ile Gmail'e yönlendirme + IMAP.
3. Alan adı / Tailscale kararı → Caddy.
4. Bahar dönemi (Şubat 2027): OBS programı gelince `data/university.json` schedule + bahar syllabus'ları.
