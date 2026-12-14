$ErrorActionPreference = "Stop"

$env:PYTHONUTF8 = "1"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
Set-Location $Root
Write-Host "Repo: $Root"

$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command python -ErrorAction SilentlyContinue }
if (-not $py) { throw "Python bulunamadı. Önce: winget install -e --id Python.Python.3.12  (sonra PowerShell'i kapatıp aç)" }

if (-not (Test-Path ".venv")) { & $py.Source -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "pip install başarısız" }

if (-not (Test-Path ".env")) {
  Copy-Item .env.example .env
  Write-Host ".env oluşturuldu — ŞİMDİ Not Defteri ile doldur (notepad .env), sonra bu scripti tekrar çalıştır." -ForegroundColor Yellow
  exit 0
}

New-Item -ItemType Directory -Force -Path "$Root\data\explainers" | Out-Null

& .\.venv\Scripts\python.exe -m app.seed

if ($LASTEXITCODE -ne 0) { throw "seed başarısız (yukarıdaki hataya bak)" }
Write-Host "Kurulum tamam. Test: .\.venv\Scripts\python.exe serve.py  → tarayıcıda http://127.0.0.1:8000" -ForegroundColor Green
