# studyhub

Kişisel çalışma paneli: 40 haftalık AI'sız bootcamp planı + üniversite ders programı + LMS (Moodle) ve Outlook'tan canlı akış.
Dört sekme: **Program** (gün/hafta; ders kartında sınıf, syllabus konusu, LMS'teki son materyalin özeti, "katıldım" tiki; bootcamp bloklarında adımlar, linkler, konu özeti, "bitti" kutusu), **Ödevler**, **Önemli Notlar**, **Reviewler**.

## Mimari
- `app/` — Flask API + `app/static/` vanilla JS arayüz. Tek kullanıcı, HTTP Basic şifre (`APP_PASSWORD`).
- `worker/` — 15 dakikada bir: LMS tarama (`moodle.py`), dosya metni çıkarma (`extract.py`), model özetleri (`summarize.py`), Outlook/Graph (`outlook.py`). Döngü: `run.py`.
- `data/` — plan (`weeks.json`, 40 hafta / 827 blok), üniversite (`university.json`: program, dersler, syllabus, akademik takvim, sözlük). `python -m app.seed` bunları DB'ye yükler (tekrar çalıştırmak güvenli; işaretlerin korunur).
- PostgreSQL 16 (Docker). Geliştirmede `DATABASE_URL=sqlite:///studyhub.db` de çalışır.

## VDS kurulumu (Ubuntu 22.04/24.04)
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
