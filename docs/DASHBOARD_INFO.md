# Dashboard bilgi dosyası — studyhub

Bu repoda **3 ürün** var: (A) studyhub web paneli, (B) studyhub worker, (C) StudyhubAutoUpdate otomasyonu. Üçü de aynı Windows VDS'te, aynı klasörde çalışır.
**bootcamp-planner** (mertrumi-dev/bootcamp-planner) çalışan bir ürün değil: Mac'te elle `python3 export.py` ile `data/weeks.json` + `data/university.json` üretir; burada yalnızca bağımlılık.

> Durum `main` @ `5f23b94` (PR #23) koduna göre yazıldı; bu dosya yazılırken canlı ölçüm yapılmadı. Açık iki PR durumu değiştirecek:
> **#24** LMS, mail, model özetleri, Sorular/Notlar'ı kaldırır; worker'ı boşta bekleyen bir sürece çevirir; `/healthz`'den `last_sync*` alanlarını çıkarır.
> **#25** yalnızca plan verisini değiştirir (bootcamp 9 Kasım 2026'dan başlar).
> Aşağıda "(#24 sonrası)" notları merge sonrası durumu anlatır.

Ortak bilgiler (üç ürün için):
- **Sunucu / klasör:** Windows Server 2025 VDS, `C:\studyhub\studyhub` (deploy/windows/README-windows.md). Docker yok (Dockerfile/docker-compose.yml repoda var, VDS'te kullanılmıyor).
- **Python:** `C:\studyhub\studyhub\.venv\Scripts\python.exe` (3.12).
- **Log klasörü:** `C:\studyhub\studyhub\logs\`.
- **Yapılandırma:** repo kökündeki `.env` (python-dotenv ile yüklenir; repoda yok).
- **Teşhis:** `deploy\windows\doctor.ps1` → servis durumları, `/healthz`, env anahtarları VAR/BOŞ, tablo sayıları, son 12 `sync_log`, log kuyrukları (şifre yazmaz).

---

## A) studyhub web paneli

---
product: studyhub-web
repo: mertrumi-dev/studyhub
type: web sitesi
language: Python 3.12 — Flask 3.1, SQLAlchemy 2.0, psycopg 3, waitress 3; arayüz vanilla JS (app/static)
runs_on: VPS (Windows)
run_method: NSSM servisi (StudyhubWeb)
status: canlı (son kanıt: docs/PROJECT_STATUS.md'deki 2 Ekim 2026 VDS doğrulaması)
---

### 1. Ürün ne yapıyor
Bootcamp planını ve üniversite ders programını gün gün, saat saat gösteren kişisel çalışma paneli (sekmeler: Bugün, Hafta; `main`'de ayrıca Sorular, Notlar). Kaan blokları "bitti" işaretler, saatleri değiştirir, derse katılımı ve haftalık değerlendirmeyi girer. Tek kullanıcı: Kaan (telefon + Mac).

### 2. Nerede ve nasıl çalışıyor
- Başlatma: `.venv\Scripts\python.exe serve.py` (waitress, 8 thread). Adres `HOST`/`PORT` env'den; varsayılan localhost:**8000**.
- Servis: `StudyhubWeb` (NSSM, otomatik başlar; deploy/windows/services.ps1).
- Log: `logs\StudyhubWeb.log` (stdout+stderr, 5 MB'da döner).
- Yeniden başlatma: `Restart-Service StudyhubWeb` (yönetici PowerShell).
- Dışarıya açılış: Tailscale `serve` 8000'i tailnet'e HTTPS olarak açar (yalnızca tailnet). Bu ayar kodda değil, docs/PROJECT_STATUS.md'de kayıtlı.
- Veritabanı servisi: `postgresql-x64-16`, veri klasörü `C:\pgdata16`.

### 3. Sakladığı veriler
**PostgreSQL 16**, bağlantı `DATABASE_URL`. Kurulum belgesindeki DB/kullanıcı adı `studyhub`; VDS'teki gerçek değer BİLİNMİYOR (`.env` okunmadı). Şema `app/models.py`; `init_db()` eksik tablo/sütunu kendisi ekler, plan `python -m app.seed` ile `data/*.json`'dan yüklenir (kullanıcı verisi korunur).
- `weeks` — plan haftaları (`n`, `start`, `kind` = content|camp, `title`, `gate`, `lab_week`, `lab2_week`)
- `blocks` — günlük görevler (`on_date`, `kind` = bootcamp|uni_study|review|holiday, `clock`/`clock_user`, `minutes`, **`done`**, **`done_at`** UTC naive, `note`)
- `attendance` (`slot_id`, `on_date`, `attended`), `class_slots`, `courses` — ders programı ve katılım
- `reviews` — haftalık değerlendirme (`hours`, `problems`, `scores` JSON, `updated_at`); `gate_checks`
- `settings` — anahtar/değer (`plan_version`, `plan_start`, `topic_override`, …)

### 4. Dashboard'da gösterilebilecek canlı bilgiler
| Bilgi | Nereden | Sıklık |
|---|---|---|
| Web + DB ayakta mı | `GET /healthz` → 200 `{"ok":true,"db":true,"weeks":N,...}` / 503 `{"ok":false,"db":false,"error":"<tip>"}` | anlık |
| Servis durumu | VDS'te `Get-Service StudyhubWeb,postgresql-x64-16` | olay bazlı |
| Bugünkü ilerleme | `blocks` WHERE `on_date = bugün` → bitti/toplam (`count(*) FILTER (WHERE done)`), `sum(minutes)`, `kind` ile bootcamp/okul ayrımı; ya da `GET /api/day` (şifreli) | Kaan işaretledikçe |
| Son aktivite zamanı | `SELECT max(done_at) FROM blocks` (UTC) | Kaan işaretledikçe |
| Aktif plan haftası | `weeks` WHERE `start <= bugün < start + 7` → `n`, `title`, `kind`; ya da `GET /api/week` (şifreli) | haftalık |
| Haftalık bootcamp ilerlemesi | `blocks` WHERE `week_n = <aktif>` AND `kind = 'bootcamp'` → done oranı | Kaan işaretledikçe |
| Derse katılım | `attendance` (`attended`, `on_date`) | ders günlerinde |
| Son 24 saat web hatası | `logs\StudyhubWeb.log` (yapısal hata sayacı yok) | BİLİNMİYOR |

DB saatleri UTC; uygulama "bugün"ü sunucu saatiyle (Turkey Standard Time) hesaplar.

### 5. Şu an dışarıya veri veriyor mu?
- **`GET /healthz`** — şifresiz, JSON, yalnızca sayı/durum: `ok`, `db`, `weeks`, `last_sync` (ISO UTC + `Z`), `last_sync_ok`. (#24 sonrası: `ok`, `db`, `weeks`.) Tailnet içinden panel adresiyle erişilebilir.
- **REST API** — `/api/day?date=YYYY-MM-DD`, `/api/week?n=`, `/api/weeks`, `/api/reviews` …; HTTP Basic auth (`APP_PASSWORD`), JSON.
- Webhook / heartbeat dosyası / metrik ucu: **yok**.

### 6. Dashboard'a bağlamak için önerin
1. **Kod değişikliği yok (pull):** toplayıcı tailnet'teyse `/healthz`'yi 10–30 sn'de bir okur → "ayakta mı" hemen gelir. Risk yok; toplayıcı tailnet dışındaysa erişemez.
2. **Küçük kod değişikliği:** `/healthz`'ye bugünkü bitti/toplam, `max(done_at)`, aktif hafta `n`/`kind` eklenir (yalnızca sayı; CLAUDE.md kuralı: bu uca gizli bilgi konmaz). Birkaç basit SQL sayımı, maliyeti düşük. Risk: şifresiz uçta kişisel ilerleme sayıları görünür (yalnızca tailnet'te).
3. Toplayıcı tailnet dışındaysa: C bölümündeki nabız görevi `/healthz` çıktısını merkezi adrese POST eder.

Öneri: **2 + 1** (tailnet içi toplayıcı) ya da **2 + C'deki nabız** (dışarıdaki toplayıcı).

### 7. Bağımlılıklar ve erişim
- Tailscale gerekli (8000 internete açık değil); panel ve `/api/*` için HTTP Basic şifre.
- Plan verisi: mertrumi-dev/bootcamp-planner (çalışma anında bağlı değil; üretilmiş JSON commit edilir).
- Env: `APP_PASSWORD`, `DATABASE_URL`, `HOST`, `PORT` (+ `main`'de `/api/questions/.../generate` worker modüllerini çağırdığı için B'deki model/LMS değişkenleri).

### 8. Bilinen sorunlar
- PR #24 / #25 merge bekliyor; VDS `main` @ PR #23'ü çalıştırıyor.
- Tailscale'de VDS için key expiry kapatılması açık iş olarak kayıtlı (kapatıldı mı BİLİNMİYOR); süre dolarsa erişim kesilir.
- "Bugün" sunucu saat dilimine bağlı (Turkey Standard Time + `tzdata`).

---

## B) studyhub worker

---
product: studyhub-worker
repo: mertrumi-dev/studyhub
type: worker
language: Python 3.12 — SQLAlchemy 2.0, requests, beautifulsoup4, pypdf, fpdf2, msal, anthropic; Gemini çağrıları worker/llm.py (requests)
runs_on: VPS (Windows)
run_method: NSSM servisi (StudyhubWorker)
status: canlı süreç (servis kurulu); adımlarının şu an başarılı olup olmadığı BİLİNMİYOR. #24 sonrası: iş yapmayan, boşta bekleyen süreç
---

### 1. Ürün ne yapıyor
`main`'de: her turda okul LMS'ini (Moodle, HTML scraping) ve maili tarar, yeni hoca dosyalarının metnini çıkarır, model (Gemini, alternatif Claude) ile özet, Türkçe konu anlatımı PDF'i ve 15 soruluk set üretir; panelde gösterilir. Tek kullanıcı: Kaan. #24 sonrası bu işlerin hepsi kaldırılır; süreç yalnızca NSSM yeniden başlatma döngüsüne girmesin diye bekler.

### 2. Nerede ve nasıl çalışıyor
- Başlatma: `.venv\Scripts\python.exe -m worker.run` (sonsuz döngü). Tek tur: `python -m worker.run once`.
- Tur: `sync_lms → sync_outlook → classify_pending → exam_scope_pending → summarize_pending → explain_pending → quiz_pending`. Tur arası `SYNC_INTERVAL_MIN` (varsayılan 15 dk); LMS `LMS_INTERVAL_MIN` (varsayılan 60 dk), İstanbul saatiyle 00–07 arası taranmaz.
- Servis: `StudyhubWorker` (NSSM). Log: `logs\StudyhubWorker.log` (5 MB'da döner).
- Yeniden başlatma: `Restart-Service StudyhubWorker`.
- Model bağlantı testi: `.venv\Scripts\python.exe -m worker.llm`.

### 3. Sakladığı veriler
Aynı PostgreSQL DB (A/3):
- `sync_log` — her adımın sonucu (`at` UTC, `source` = lms|outlook|classify|exam_scope|summarize|explain|quiz, `ok`, `message`)
- `lms_items` (`summary`, `explainer_md`, `explainer_path`, `quiz_status`, …), `questions`, `mails`, `notes`, `assignments` (#24 sonrası kullanılmaz, tabloda durur)
- Dosyalar: konu anlatımı PDF'leri `EXPLAINER_DIR` (varsayılan `data\explainers`); Outlook token önbelleği `MSAL_CACHE`.

### 4. Dashboard'da gösterilebilecek canlı bilgiler
| Bilgi | Nereden | Sıklık |
|---|---|---|
| Süreç çalışıyor mu | `Get-Service StudyhubWorker` | olay bazlı |
| Son tur zamanı + sonucu | `/healthz` → `last_sync`, `last_sync_ok`; ya da `SELECT * FROM sync_log ORDER BY at DESC LIMIT 1` | 15 dk |
| Son 24 saat hata sayısı | `SELECT count(*) FROM sync_log WHERE ok = false AND at > (now() at time zone 'utc') - interval '24 hours'` | 15 dk |
| Adım bazında son sonuç | `sync_log` son satır, `source` başına | 15 dk |
| Konu anlatımı kuyruğu | `lms_items` WHERE `explainer_md IS NULL AND modtype = 'resource'` sayısı | turlarda |

(#24 sonrası bu tablo güncellenmez; yalnızca "süreç çalışıyor mu" anlamlı kalır.)

### 5. Şu an dışarıya veri veriyor mu?
Kendi ucu **yok**. Durumu A'daki `/healthz` (`last_sync`, `last_sync_ok`) ve `sync_log` tablosu üzerinden görünür.

### 6. Dashboard'a bağlamak için önerin
`main`'de kod değişikliği gerekmez: `/healthz`'deki `last_sync` yeterli ("son tur 20 dk'dan eskiyse uyarı"). #24 merge edilecekse worker'ın izlenecek bir işi kalmıyor; dashboard'a yalnızca servis durumu (C'deki nabızla) eklenmeli ya da servis tamamen kaldırılıp (`nssm remove StudyhubWorker confirm`, #24'teki öneri) dashboard'dan çıkarılmalı.

### 7. Bağımlılıklar ve erişim
- Dış servisler (`main`): Google Gemini API, Anthropic API (alternatif), okul Moodle LMS, Microsoft Graph / Outlook (device code), IMAP. #24 sonrası: yok.
- Env: `SYNC_INTERVAL_MIN`, `LMS_INTERVAL_MIN`, `MAX_FILE_MB`, `MOODLE_BASE`, `MOODLE_USER`, `MOODLE_PASS`, `MOODLE_SESSION`, `MOODLE_VERIFY_SSL`, `MOODLE_MIN_GAP_SEC`, `LLM_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_MODEL_SMALL`, `GEMINI_MIN_INTERVAL_S`, `ANTHROPIC_API_KEY`, `SUMMARY_MODEL`, `EXPLAIN_MODEL`, `EXPLAIN_MAX_IMAGES`, `EXPLAINER_DIR`, `EXPLAINER_FONT`, `MS_CLIENT_ID`, `MS_TENANT`, `MSAL_CACHE`, `IMAP_HOST`, `IMAP_USER`, `IMAP_PASS`, `IMAP_DAYS`, `DATABASE_URL`.

### 8. Bilinen sorunlar
- Kaan 24 Ekim 2026'da LMS/mail bağlantısının tamamen kalkmasını istedi, ama #24 merge edilmediği için VDS'te bu kod hâlâ çalışıyor.
- Okul tenant'ı Microsoft Graph iznini vermiyor → Outlook adımı çalışmıyor.
- Worker logunda Türkçe karakterler bozuk görünebiliyor (kozmetik).
- Gemini ücretsiz katman sınırı: 429 gelince model bekletilir, işler sonraki turlara kayar.

---

## C) StudyhubAutoUpdate (otomatik dağıtım)

---
product: studyhub-autoupdate
repo: mertrumi-dev/studyhub
type: otomasyon
language: PowerShell 5.1 + git
runs_on: VPS (Windows)
run_method: scheduled task (StudyhubAutoUpdate, SYSTEM, 5 dk'da bir)
status: canlı (son kanıt: 2 Ekim 2026 uçtan uca doğrulama, docs/PROJECT_STATUS.md)
---

### 1. Ürün ne yapıyor
GitHub'daki `main`'de yeni commit varsa VDS'i günceller: Kaan PR'ı merge eder, en geç 5 dk sonra yeni kod çalışır. Her yeni commit yalnızca bir kez denenir.

### 2. Nerede ve nasıl çalışıyor
- Görev: `StudyhubAutoUpdate` → `powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\studyhub\studyhub\deploy\windows\autoupdate.ps1` (kurulum: `deploy\windows\autoupdate-setup.ps1`).
- Yeni commit varsa `deploy\windows\update.ps1`: servisleri durdur → `git pull --ff-only` → `pip install -r requirements.txt` → `python -m app.seed` → servisleri başlat → `doctor.ps1`. Hata olursa servisleri eski kodla yeniden açar.
- Log: `logs\autoupdate.log` (1 MB'da `autoupdate.log.old` olur). Durum: `logs\autoupdate.last` (en son denenen commit SHA'sı).
- Elle çalıştırma: `powershell -ExecutionPolicy Bypass -File deploy\windows\update.ps1`; elle tetikleme: `Start-ScheduledTask StudyhubAutoUpdate`.

### 3. Sakladığı veriler
Yalnızca dosya: `logs\autoupdate.log`, `logs\autoupdate.last`. GitHub erişim token'ı `.git\config` içinde (`http.https://github.com/.extraheader`).

### 4. Dashboard'da gösterilebilecek canlı bilgiler
| Bilgi | Nereden | Sıklık |
|---|---|---|
| Çalışan sürüm | VDS'te `git rev-parse HEAD`; `autoupdate.log` son `TAMAM: <sha> çalışıyor` satırı | her merge'de |
| Son deploy zamanı + sonucu | `autoupdate.log` son `yeni sürüm …` / `TAMAM:` / `HATA:` satırı (başta `yyyy-MM-dd HH:mm:ss`, sunucu saati) | her merge'de |
| GitHub'a erişebiliyor mu | `autoupdate.log`'da `fetch HATA` satırı (token süresi / internet) | 5 dk (yalnızca hatada yazar) |
| Görev durumu | `Get-ScheduledTaskInfo StudyhubAutoUpdate` → `LastRunTime`, `LastTaskResult` | 5 dk |
| Bekleyen deploy var mı | `main`'in GitHub'daki SHA'sı ≠ VDS'teki HEAD | 5 dk |

### 5. Şu an dışarıya veri veriyor mu?
**Yok.** Başarılı ve "değişiklik yok" kontrolleri log'a yazılmaz; yalnızca deploy ve hata satırları yazılır.

### 6. Dashboard'a bağlamak için önerin
**Nabız görevi (kod değişikliği yok, ayrı script):** yeni bir scheduled task (ör. 1 dk) localhost `/healthz` çıktısını, `git rev-parse HEAD`'i, `autoupdate.log` son satırını, `Get-Service StudyhubWeb,StudyhubWorker,postgresql-x64-16` durumlarını ve `Get-ScheduledTaskInfo StudyhubAutoUpdate`'i tek JSON yapıp merkezi adrese POST eder. Böylece üç ürün tek nabızla gelir ve toplayıcı tailnet dışında da olabilir.
Riskler: merkezi adres ve token için yeni env isimleri gerekir (ör. `DASHBOARD_URL`, `DASHBOARD_TOKEN`, `.env`'de); token loga yazılmamalı; PowerShell 5.1 ve Türkçe yerel ayar kuralları (`-cmatch`, UTF-8 BOM) geçerli; VDS'ten dışarı çıkış trafiği ekler. Alternatif: GitHub tarafında son merge SHA'sı ile `/healthz`'ye eklenecek bir `version` alanı karşılaştırılır (küçük kod değişikliği).

### 7. Bağımlılıklar ve erişim
- GitHub (`mertrumi-dev/studyhub`, salt-okunur fine-grained token). Tailscale gerekmez.
- Env değişkeni kullanmaz (token `.git\config`'te).

### 8. Bilinen sorunlar
- `autoupdate.log`'da alt süreç çıktısının Türkçe karakterleri bozuk görünebiliyor (ANSI/UTF-8; kozmetik).
- Token'ın son kullanma tarihi BİLİNMİYOR; dolunca `fetch HATA` yazar ve deploy sessizce durur (panel eski kodla çalışmaya devam eder).
- Başarısız bir commit bir daha denenmez; düzeltme için yeni commit ya da `update.ps1`'i elle çalıştırmak gerekir.
