# studyhub — Claude Code için proje bağlamı

Önce `docs/PROJECT_STATUS.md`'yi oku (iki reponun genel durumu). Plan verisinin kaynağı kardeş repo `../bootcamp-planner` (`python3 export.py` → `data/*.json`).

Kaan'ın kişisel canlı çalışma paneli: bootcamp planı (54 takvim haftası: 40 içerik + 14 vize/final kampı) + ABÜ ders programı + LMS (Moodle HTML scraping) + Outlook (Microsoft Graph, device code) + model özetleri (Gemini ücretsiz katman; `worker/llm.py`, Claude'a da geçilebilir) + hoca dosyalarından Türkçe konu anlatımı PDF'leri.

## Çalışma ortamı — ÖNEMLİ
- **Claude Code Mac'te, bulutta ve VDS'te (Remote Control) çalışabilir**; bulut oturumunun VDS'e doğrudan erişimi yok. Uygulama **Windows Server VDS**'te çalışır (Docker'sız): PostgreSQL 16 servisi + `StudyhubWeb` (waitress, `serve.py`) + `StudyhubWorker` (`python -m worker.run`), NSSM servisleri.
- **VDS'e erişimin YOK** (SSH yok). Dağıtım otomatik: `main`'e merge edilen her commit en geç 5 dk içinde VDS'e gelir (`StudyhubAutoUpdate` görevi → `deploy/windows/autoupdate.ps1` → `update.ps1`; log `logs\autoupdate.log`). Bu yüzden:
  1. Değişikliği yap ve **PostgreSQL 16 + Python 3.12 ile test et** (SQLite FK ve uzunluk kontrollerini atlıyor).
  2. PR aç, **PR linkini thread'e ayrı satırda at**; Kaan merge eder.
  3. Teşhis için Kaan'dan `deploy\windows\doctor.ps1` çıktısını iste (şifreler maskeli). Tahminle yama yapma; rapordan kanıt göster.
  4. VDS'te elle çalışacak her komutu **kopyala-yapıştır PowerShell bloğu** olarak ver. PowerShell 5.1: `??`, `&&` yok; `$args` otomatik değişken; betikler UTF-8 BOM ile kaydedilir. Sistem dili Türkçe: büyük/küçük harfe duyarsız `-match` `I`'yı `[A-Z]` dışı sayar, `-cmatch` kullan.
  5. Elle aktarma yedeği: `git archive --format=tar.gz --prefix=studyhub/ -o studyhub_update.tar.gz HEAD` → `update.ps1 -Archive <yol>`.
- Panel: https://studyhub.tail815e76.ts.net (Tailscale, yalnızca tailnet).
- `.env` repo kökünde; `app/db.py` ve `worker/__init__.py` python-dotenv ile yükler. `.env` asla commit edilmez; Kaan'dan `.env` değerlerini **isteme**.
- PostgreSQL VDS'te `C:\pgdata16` klasöründe, servis adı `postgresql-x64-16` (Türkçe bölge ayarı yüzünden `initdb --locale=C` ile elle kuruldu; README-windows §2).
- `/healthz` şifresizdir ve yalnızca sayı döner; oraya gizli bilgi ekleme.

## Kod haritası
- `app/models.py` — tablolar (Week.kind = content|camp; kamp haftası n = 100 + takvim haftası). `app/seed.py` — `data/*.json`'dan idempotent yükleme (kullanıcı verisi korunur).
- `app/__init__.py` — REST API (/api/day, /api/week, /api/lms/<id>/explainer ...), HTTP Basic auth (APP_PASSWORD).
- `app/static/` — vanilla JS SPA, 4 sekme (Bugün = ana ekran / Hafta / Sorular / Notlar; Ödevler 21 Ekim 2026'da kaldırıldı); yönlendirme `#/today/<tarih>`, `#/week/<n>`. Renk standardı: Okul mavi, Bootcamp turuncu.
- `worker/llm.py` — bütün model çağrıları (Gemini/Claude seçimi, sınır dolunca bekleme). `worker/run.py` — tur: sync_lms → sync_outlook → classify_pending → exam_scope_pending → summarize_pending → explain_pending → quiz_pending. `worker/quiz.py` — PDF başına 15 soru (bootcamp soruları modelsiz, plandan). `worker/explain.py` — konu anlatımı (metin yoksa slayt görselleri → vision) + fpdf2 PDF.
- `data/weeks.json`, `data/university.json` — plan verisi; ÜRETİLMİŞ dosyalar (kaynak: bootcamp planlama reposu `export.py`). Elle düzenleme yerine orada değiştir.

## Kurallar (değişmez)
- Model çağrıları yalnızca **üniversite materyali ve mailler** içindir. Bootcamp görevleri için asla çözüm/kod üretme (bootcamp AI-free; `summarize_bootcamp_topic` yalnızca kavram tanıtır).
- LMS şifresi yalnızca sunucudaki `.env`'de durur; loglara/nota yazma.
- Kaan öğreniyor: değişiklikten önce ne/neden/hangi kavram (kısa, Türkçe); sonunda "What you should understand" 3–5 madde. Hata ayıklamada: belirti → hipotez → kanıt → kök neden → en küçük düzeltme → doğrulama.
- Yıkıcı komut yok (DROP, Remove-Item -Recurse, git reset --hard) — önce sor.

## Açık işler
1. VDS kurulumu tamam (2 Ekim 2026); güncel durum `docs/PROJECT_STATUS.md` §2'de.
2. `GEMINI_API_KEY` ile özet/konu anlatımı PDF'lerini gerçek dosyalarla dene (`python -m worker.llm` bağlantı testi).
3. Outlook device-code login; okul tenant'ı izin vermezse plan B: Outlook kuralı → Gmail → IMAP.
4. Bahar dönemi (Şubat 2027): OBS programı gelince `data/university.json` (bootcamp-planner'dan üret).
