# studyhub — Windows Server kurulumu (1. adım). Yönetici PowerShell'de, repo kökünde çalıştır:
#   powershell -ExecutionPolicy Bypass -File deploy\windows\install.ps1
# Ne yapar: Python sanal ortamı (venv) kurar, paketleri yükler, .env yoksa örnekten oluşturur, veritabanı tablolarını ve planı yükler (seed).
$ErrorActionPreference = "Stop"
# Python her yerde UTF-8 kullansın: Türkçe bölge ayarında çıktı cp1252 olur ve 'ı' gibi harfler UnicodeEncodeError verir.
$env:PYTHONUTF8 = "1"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
Set-Location $Root
Write-Host "Repo: $Root"

# 1) Python var mı?
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command python -ErrorAction SilentlyContinue }
if (-not $py) { throw "Python bulunamadı. Önce: winget install -e --id Python.Python.3.12  (sonra PowerShell'i kapatıp aç)" }

# 2) venv + paketler
if (-not (Test-Path ".venv")) { & $py.Source -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "pip install başarısız" }

# 3) .env
if (-not (Test-Path ".env")) {
  Copy-Item .env.example .env
  Write-Host ".env oluşturuldu — ŞİMDİ Not Defteri ile doldur (notepad .env), sonra bu scripti tekrar çalıştır." -ForegroundColor Yellow
  exit 0
}

# 4) veri klasörü
New-Item -ItemType Directory -Force -Path "$Root\data\explainers" | Out-Null

# 5) veritabanı bağlantısı + seed (plan/ders programı yüklenir; kullanıcı verisi korunur)
& .\.venv\Scripts\python.exe -m app.seed
# $ErrorActionPreference harici programların hatasını yakalamaz; çıkış kodunu elle kontrol et.
if ($LASTEXITCODE -ne 0) { throw "seed başarısız (yukarıdaki hataya bak)" }
Write-Host "Kurulum tamam. Test: .\.venv\Scripts\python.exe serve.py  → tarayıcıda http://127.0.0.1:8000" -ForegroundColor Green
