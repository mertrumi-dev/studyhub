# studyhub — Windows Server (VDS) kurulumu, adım adım

Mimari: **PostgreSQL** (Windows servisi) ← **StudyhubWeb** (waitress, 127.0.0.1:8000) + **StudyhubWorker** (LMS/Outlook/özet/PDF, 15 dk'da bir) → dışarıya **Caddy** (HTTPS, 443). Docker yok.

## 0. Uzak masaüstü ile VDS'e bağlan, PowerShell'i "Yönetici olarak" aç
```powershell
winget --version        # yoksa: Microsoft Store'dan "App Installer" veya winget'i elle kur
```

## 1. Araçlar
```powershell
winget install -e --id Python.Python.3.12
winget install -e --id Git.Git
winget install -e --id PostgreSQL.PostgreSQL.16     # exit code 1 verebilir — normal, 2. adıma bak
winget install -e --id NSSM.NSSM
winget install -e --id CaddyServer.Caddy            # alan adın varsa (HTTPS için)
```
Kurulumdan sonra PowerShell'i kapatıp yeniden aç (PATH güncellensin).

## 2. Veritabanı
> **Bilinen sorun (Türkiye bölge ayarlı Windows):** `winget install PostgreSQL...` "Installation completed" der ama **exit code 1** ile biter. Nedeni: kurulum `initdb`'yi dil vermeden çalıştırır, Windows "Turkish_Türkiye.1252" döner, `initdb` `ü` yüzünden reddeder (`locale name ... contains non-ASCII characters`). Sonuç: program dosyaları var, **veritabanı klasörü ve servis yok**. Aşağıdaki adımlar bu durumu da düzeltir; winget "başarılı" dese bile aynen uygula.

Program dosyaları kurulduktan sonra veritabanını ve servisi elle oluştur:
```powershell
$pg   = "C:\Program Files\PostgreSQL\16"
$data = "C:\pgdata16"
& "$pg\bin\initdb.exe" -D $data -U postgres -A scram-sha-256 -E UTF8 --locale=C --pwprompt   # postgres şifresi (harf+rakam)
icacls $data /grant "*S-1-5-20:(OI)(CI)F" /T | Out-Null                                          # Network Service'e izin
& "$pg\bin\pg_ctl.exe" register -N postgresql-x64-16 -U "NT AUTHORITY\NetworkService" -D $data -S auto
Start-Service postgresql-x64-16
& "$pg\bin\psql.exe" -U postgres -h 127.0.0.1 -c "CREATE USER studyhub WITH PASSWORD 'STUDYHUB_SIFRESI';" -c "CREATE DATABASE studyhub OWNER studyhub;"
& "$pg\bin\psql.exe" -U studyhub -h 127.0.0.1 -d studyhub -c "select current_user, version();"      # doğrulama
```
Şifrelerde `@ : / #` kullanma (`.env`'deki bağlantı adresini bozar). `initdb` ile kurulan sunucu yalnızca `localhost`'u dinler — dışarıya kapalı, doğru olan bu.

## 3. Repo
```powershell
mkdir C:\studyhub; cd C:\studyhub
# Mac'ten: studyhub_v2.tar.gz'yi RDP ile kopyala, sonra:
tar xzf studyhub_v2.tar.gz          # Windows 10+/Server 2019+ içinde tar var
cd studyhub
```
(İleride istersen: GitHub private repo → VDS'te `git clone`; o zaman `update.ps1` `-Archive`'sız çalışır ve `git pull` yapar.)

## 4. Kurulum scripti
```powershell
powershell -ExecutionPolicy Bypass -File deploy\windows\install.ps1   # ilk çalıştırma .env oluşturur
notepad .env
```
`.env` içinde doldur: `APP_PASSWORD`, `DATABASE_URL=postgresql+psycopg://studyhub:guclu-bir-sifre@127.0.0.1:5432/studyhub`, `MOODLE_USER/MOODLE_PASS` (ya da `MOODLE_SESSION`), `GEMINI_API_KEY` (ücretsiz, aistudio.google.com; Claude istenirse `ANTHROPIC_API_KEY`), `MS_CLIENT_ID`, en alttaki Windows satırlarının başındaki `#`'yi kaldır (`MSAL_CACHE`, `EXPLAINER_DIR` → `C:\studyhub\studyhub\data\...`).
```powershell
powershell -ExecutionPolicy Bypass -File deploy\windows\install.ps1   # ikinci çalıştırma: seed
.\.venv\Scripts\python.exe serve.py                                   # test: tarayıcıda http://127.0.0.1:8000
.\.venv\Scripts\python.exe -m worker.run once                          # test: bir tur LMS/Outlook senkronu
```

## 5. Outlook'u bir kez yetkilendir (device code)
```powershell
.\.venv\Scripts\python.exe -m worker.outlook login     # ekrandaki kodu microsoft.com/devicelogin'e gir
```

## 6. Servisler (her açılışta otomatik)
```powershell
powershell -ExecutionPolicy Bypass -File deploy\windows\services.ps1
Get-Content .\logs\StudyhubWorker.log -Tail 30 -Wait      # canlı log
```

## 7. Dışarıdan erişim
- **Alan adı varsa (önerilen):** DNS'te A kaydı → VDS IP. `deploy\Caddyfile`'daki alan adını değiştir, sonra:
  ```powershell
  New-NetFirewallRule -DisplayName "HTTPS" -Direction Inbound -Protocol TCP -LocalPort 80,443 -Action Allow
  nssm install Caddy (Get-Command caddy).Source "run --config C:\studyhub\studyhub\deploy\Caddyfile"
  nssm start Caddy
  ```
- **Alan adı yoksa:** Tailscale kur (VDS + telefon + Mac), `http://<tailscale-ip>:8000` — `.env`'de `HOST=0.0.0.0`. 8000'i internete **açma** (HTTPS'siz şifre gider).

## Günlük çalışma döngüsü (SSH yok)
Claude Code Mac'te, uygulama VDS'te. Aradaki köprü sensin:

1. **Mac:** Claude Code değişikliği yapar ve test eder, sonra aktarma paketini üretir (`~/Desktop/studyhub_update.tar.gz`).
2. **Aktar:** Uzak Masaüstü'nde dosyayı Mac'ten kopyala → VDS masaüstüne yapıştır.
3. **VDS (tek komut):**
   ```powershell
   cd C:\studyhub\studyhub
   powershell -ExecutionPolicy Bypass -File deploy\windows\update.ps1 -Archive "$env:USERPROFILE\Desktop\studyhub_update.tar.gz"
   ```
   Servisleri durdurur → kodu kopyalar (`.env`, `.venv`, `logs`, `data\explainers` korunur) → paketler → seed → servisleri başlatır → rapor. Bir adım hata verirse servisler eski kodla yeniden açılır.
### Otomatik güncelleme (önerilen; bir kez kurulur)
GitHub'da `main`'e merge edilen her değişiklik en geç 5 dakika içinde VDS'e kendiliğinden gelir; yukarıdaki elle aktarma gerekmez.
1. GitHub → Settings → Developer settings → Fine-grained tokens → Generate: yalnızca `mertrumi-dev/studyhub`, izin **Contents: Read-only**.
2. Token'ı GitHub'daki **kopyala ikonuyla** al, Notepad'le `Desktop\gh.txt` olarak kaydet (RDP'de konsola yapıştırma tokenı bozabiliyor). VDS'te (yönetici PowerShell):
   ```powershell
   cd C:\studyhub\studyhub
   powershell -ExecutionPolicy Bypass -File deploy\windows\autoupdate-setup.ps1 -TokenFile "$env:USERPROFILE\Desktop\gh.txt"
   ```
   Token'ın biçimini denetler (hatalıysa yalnızca parça uzunluklarını gösterir), kodu `main` ile eşitlemeden önce farkları gösterip onay ister, `update.ps1`'i çalıştırır ve `StudyhubAutoUpdate` görevini (SYSTEM, 5 dakikada bir) kurar. Başarılı olunca `gh.txt` silinir. `-TokenFile` verilmezse token konsoldan sorulur.
3. `autoupdate.ps1` her çalışmada yalnızca `git fetch` yapar; yeni commit varsa `update.ps1`'i çağırır. Her commit **bir kez** denenir (hata olursa servisler sürekli yeniden başlatılmaz). Log: `logs\autoupdate.log`; özet doctor raporunda.

4. **Sorun varsa:**
   ```powershell
   powershell -ExecutionPolicy Bypass -File deploy\windows\doctor.ps1
   ```
   Rapor panoya kopyalanır (şifreler `***`). Mac'te Claude Code'a yapıştır: "VDS raporu bu, teşhis et".
