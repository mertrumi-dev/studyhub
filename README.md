# studyhub

Kişisel çalışma paneli: 54 haftalık (40 içerik + 14 kamp) AI'sız bootcamp planı + üniversite ders programı + LMS (Moodle) ve Outlook'tan canlı akış.
Dört sekme: **Program** (gün/hafta; ders kartında sınıf, syllabus konusu, LMS'teki son materyalin özeti, "katıldım" tiki; bootcamp bloklarında adımlar, linkler, konu özeti, "bitti" kutusu), **Ödevler**, **Önemli Notlar**, **Reviewler**.

## Mimari
- `app/` — Flask API + `app/static/` vanilla JS arayüz. Tek kullanıcı, HTTP Basic şifre (`APP_PASSWORD`).
- `worker/` — 15 dakikada bir: LMS tarama (`moodle.py`), dosya metni çıkarma (`extract.py`), model özetleri (`summarize.py`), Outlook/Graph (`outlook.py`). Döngü: `run.py`.
- `data/` — plan (`weeks.json`, 54 hafta / 1159 blok; kaynağı kardeş repo `bootcamp-planner`, elle düzenleme), üniversite (`university.json`: program, dersler, syllabus, akademik takvim, sözlük). `python -m app.seed` bunları DB'ye yükler (tekrar çalıştırmak güvenli; işaretlerin korunur).
- PostgreSQL 16. Geliştirmede `DATABASE_URL=sqlite:///studyhub.db` de çalışır.

## Kurulum
**Asıl hedef: Windows Server VDS, Docker'sız → [`deploy/windows/README-windows.md`](deploy/windows/README-windows.md).** Genel durum: [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md).

### Alternatif: Linux VDS (Ubuntu 22.04/24.04, Docker)
```bash
# 1) Docker
curl -fsSL https://get.docker.com | sh
# 2) Kod
git clone <repo> studyhub && cd studyhub
cp .env.example .env && nano .env        # şifreler, LMS, API anahtarı
# 3) Çalıştır
docker compose up -d --build
docker compose logs -f worker             # ilk LMS taramasını izle
```
Uygulama 127.0.0.1:8000'de. Dışarıdan erişim için Caddy (otomatik HTTPS): `apt install caddy`, `deploy/Caddyfile`'ı `/etc/caddy/Caddyfile`'a kopyala, alan adını yaz, `systemctl reload caddy`. Alan adın yoksa SSH tüneli: `ssh -L 8000:127.0.0.1:8000 kullanici@vds` → tarayıcıda http://localhost:8000.

## Outlook (Microsoft Graph) — bir kez
1. https://portal.azure.com → Microsoft Entra ID → App registrations → New registration. Name: studyhub. Supported account types: "Accounts in this organizational directory only" (okul hesabı). Redirect URI: **Public client/native** — `https://login.microsoftonline.com/common/oauth2/nativeclient`.
2. Authentication → "Allow public client flows" = **Yes**. API permissions → Microsoft Graph → Delegated → `Mail.Read` (+ `offline_access`). Okul yönetici onayı isterse ("admin consent required") bu yol kapalıdır; o zaman Outlook'ta bir kural ile önemli mailleri bir Gmail'e ilet ve IMAP ile çekeriz (worker/outlook.py'ye ikinci kaynak eklenir).
3. `.env`'e `MS_CLIENT_ID` ve `MS_TENANT` (Overview'daki Directory (tenant) ID) yaz.
4. `docker compose run --rm worker python -m worker.outlook login` → ekrandaki kodu https://microsoft.com/devicelogin'e gir → token `/data/msal_cache.json`'a yazılır, worker bundan sonra otomatik yeniler.

### Plan B: Gmail yönlendirme + IMAP (ABÜ'de kullanılan yol)
ABÜ tenant'ı Graph için "Need admin approval" veriyor. Bunun yerine:
1. Ayrı bir Gmail hesabı aç (yalnızca okul maillerinin kopyaları için).
2. outlook.office.com → Ayarlar → Posta → Kurallar → "Tüm iletilere uygula" → "Şuraya yeniden yönlendir" → bu Gmail.
3. Gmail'de 2 adımlı doğrulamayı aç, https://myaccount.google.com/apppasswords → uygulama şifresi üret.
4. `.env`: `IMAP_USER=<gmail adresi>`, `IMAP_PASS=<uygulama şifresi>` → `Restart-Service StudyhubWorker`.
Worker (`worker/imapmail.py`) INBOX + Spam klasörünü salt-okunur okur (son 14 gün, `IMAP_DAYS`); veritabanında olan mailin gövdesini indirmez.

## LMS notları
- Moodle web servisleri kapalı; worker kurs sayfalarını HTML olarak tarar. Kurs id'leri `data/university.json` → `courses[].lms_id`.
- Giriş standart Moodle formu ile denenir; okulda SSO varsa `MOODLE_SESSION` çerezi kullan (çerez süresi dolunca yenilemen gerekir; worker logunda "girişi başarısız" görürsün).
- Resim tabanlı slaytlarda (ör. CS 1001 intro) metin çıkmaz → özet yok, yalnızca başlık + link. OCR ileride.

## Günlük komutlar
```bash
docker compose run --rm worker python -m worker.run once   # tek tur senkron
docker compose exec web python -m app.seed                   # plan verisi güncellenince
docker compose exec db pg_dump -U studyhub studyhub > yedek.sql
```

## Geliştirme (Claude Code ile)
```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
export DATABASE_URL=sqlite:///studyhub.db APP_PASSWORD=x
python -m app.seed && flask --app wsgi run --debug     # http://127.0.0.1:5000
python -m worker.run once                              # LMS/Outlook denemesi (.env'i export et)
```
Kurallar: model çağrıları yalnızca okul materyali ve mail için; bootcamp problemlerine çözüm üretmez (`worker/summarize.py`). Plan metinleri `data/weeks.json`'dan gelir; elle düzenleme yerine üretim scriptiyle yenile.

## Kamp haftaları ve Türkçe video linkleri (Eylül 2026 güncellemesi)
- Vize/finalden 2 hafta önce başlayan **kamp haftaları** (bootcamp durur) `data/weeks.json` içinde `kind: "camp"` (n = 100 + takvim haftası) olarak gelir; Haftalık program sekmesi tarihe göre doğru haftayı gösterir, ileri/geri okları takvim sırasını izler.
- Her üniversite çalışma bloğunda (`kind: uni_study`) o haftanın konusuna ait Türkçe videolar `links` alanındadır (BUders, Rehber Mühendis, Akkaya, Demirtaş). Kaynak listesi ve hafta→video eşlemesi `data/university.json` → `videos`, `video_map`.
- Plan verisi bootcamp reposundaki `export.py` ile üretilir; yeniden üretince `python -m app.seed` (kullanıcı verisi korunur).

## Konu anlatımı PDF'leri (hoca dosyalarından)
Worker her turda LMS'e yeni düşen `resource` dosyaları için (`worker/explain.py`):
1. `extract.py` metni çıkarır; metin yoksa (resim-tabanlı slaytlar, ör. CS 1001) pptx/pdf içindeki slayt görsellerini modele **görsel** olarak verir (`EXPLAIN_MAX_IMAGES`, varsayılan 24).
2. Model Türkçe **konu anlatımı** üretir (Markdown; sabit 8 başlık: ne anlatıyor, ön bilgi, kavramlar, formüller, çözümlü örnekler, sık hatalar, sınav soru tipleri, kendini test et).
3. `fpdf2` ile PDF'e çevrilir (`EXPLAINER_DIR`, Docker'da paylaşılan `workerdata` volume'unda `/data/explainers/<cmid>.pdf`); ders kartında ve LMS sekmesinde **📄 Konu anlatımı (PDF)** linki çıkar; Önemli notlar'a sistem notu düşer.
Model çağrısı yalnızca üniversite materyali içindir; bootcamp görevleri için hiçbir zaman çözüm üretilmez.
