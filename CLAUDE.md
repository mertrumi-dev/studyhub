# studyhub — Claude Code için proje bağlamı

Önce `docs/PROJECT_STATUS.md`'yi oku (iki reponun genel durumu). Plan verisinin kaynağı kardeş repo `../bootcamp-planner` (`python3 export.py` → `data/*.json`).

Kaan'ın kişisel canlı çalışma paneli: bootcamp planı (54 takvim haftası: 40 içerik + 14 vize/final kampı) + ABÜ ders programı + LMS (Moodle HTML scraping) + Outlook (Microsoft Graph, device code) + Anthropic API özetleri + hoca dosyalarından Türkçe konu anlatımı PDF'leri.

## Çalışma ortamı — ÖNEMLİ
- **Claude Code yalnızca Mac'te çalışır** (`~/projeler/studyhub`). Uygulama **Windows Server VDS**'te çalışır (Docker'sız): PostgreSQL 16 servisi + `StudyhubWeb` (waitress, `serve.py`) + `StudyhubWorker` (`python -m worker.run`), NSSM servisleri.
- **VDS'e erişimin YOK** (SSH yok). Kaan dosyaları elle aktarır ve PowerShell'i kendisi çalıştırır. Bu yüzden:
  1. Değişikliği Mac'te yap ve **Mac'te test et** (SQLite: `.env` içinde `DATABASE_URL=sqlite:///studyhub.db`; `python -m app.seed`, `python serve.py`, `python -m tools.doctor`).
  2. Commit et; aktarma paketi: `git archive --format=tar.gz --prefix=studyhub/ -o ~/Desktop/studyhub_update.tar.gz HEAD`.
  3. Kaan'a VDS'te çalıştıracağı **tek komutu** ver: `powershell -ExecutionPolicy Bypass -File deploy\windows\update.ps1 -Archive <yol>` (git kullanılıyorsa `-Archive`'sız).
  4. Teşhis için Kaan'dan `deploy\windows\doctor.ps1` çıktısını iste (panoya kopyalanır, şifreler maskeli). Tahminle yama yapma; rapordan kanıt göster.
  5. VDS'te elle çalışacak her komutu **kopyala-yapıştır PowerShell bloğu** olarak ver. PowerShell 5.1: `??`, `&&` yok; `$args` otomatik değişken; betikler UTF-8 BOM ile kaydedilir.
- `.env` repo kökünde; `app/db.py` ve `worker/__init__.py` python-dotenv ile yükler. `.env` asla commit edilmez; Kaan'dan `.env` değerlerini **isteme**.
- PostgreSQL VDS'te `C:\pgdata16` klasöründe, servis adı `postgresql-x64-16` (Türkçe bölge ayarı yüzünden `initdb --locale=C` ile elle kuruldu; README-windows §2).
- `/healthz` şifresizdir ve yalnızca sayı döner; oraya gizli bilgi ekleme.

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
1. VDS kurulumu: PostgreSQL elle `initdb` (README-windows §2) → Python/NSSM → `install.ps1` → `.env` → seed → `serve.py` testi → `worker.run once` → `services.ps1` → `doctor.ps1`. Güncel ilerleme `docs/PROJECT_STATUS.md` §2'de.
2. LMS'e sunucudan giriş gerçek ortamda test edilmedi; SSO olursa `MOODLE_SESSION` yolu.
3. Outlook device-code login; okul tenant'ı izin vermezse plan B: Outlook kuralı → Gmail → IMAP.
4. Dışarıdan erişim: alan adı + Caddy ya da Tailscale.
5. Bahar dönemi (Şubat 2027): OBS programı gelince `data/university.json` (bootcamp-planner'dan üret).
