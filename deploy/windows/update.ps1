param([string]$Archive = "")
$ErrorActionPreference = "Stop"

$env:PYTHONUTF8 = "1"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
Set-Location $Root
$py = "$Root\.venv\Scripts\python.exe"

trap {
  Write-Host "HATA: $_" -ForegroundColor Red
  foreach ($n in "StudyhubWeb","StudyhubWorker") { if (Get-Service $n -ErrorAction SilentlyContinue) { Start-Service $n -ErrorAction SilentlyContinue } }
  Write-Host "Servisler yeniden başlatıldı. doctor.ps1 çalıştırıp çıktıyı gelistirici'a yapıştır." -ForegroundColor Yellow
  break
}

Write-Host "1/6 Servisler durduruluyor"
foreach ($n in "StudyhubWorker","StudyhubWeb") { if (Get-Service $n -ErrorAction SilentlyContinue) { Stop-Service $n } }

Write-Host "2/6 Yeni kod"
if ($Archive) {
  if (-not (Test-Path $Archive)) { throw "Arşiv bulunamadı: $Archive" }
  $tmp = Join-Path $env:TEMP ("studyhub_upd_" + (Get-Date -Format "yyyyMMddHHmmss"))
  New-Item -ItemType Directory -Path $tmp | Out-Null
  & { $ErrorActionPreference = "Continue"; tar xzf $Archive -C $tmp }
  if ($LASTEXITCODE -ne 0) { throw "tar açılamadı" }
  $src = Join-Path $tmp "studyhub"
  if (-not (Test-Path $src)) { throw "Arşivin içinde 'studyhub' klasörü yok" }
  robocopy $src $Root /E /NFL /NDL /NJH /NJS /XD ".git" ".venv" "logs" "explainers" /XF ".env" "doctor.txt" | Out-Null
  if ($LASTEXITCODE -ge 8) { throw "robocopy hata kodu $LASTEXITCODE" }
  $global:LASTEXITCODE = 0
} elseif (Test-Path "$Root\.git") {
  & { $ErrorActionPreference = "Continue"; git pull --ff-only -q }
  if ($LASTEXITCODE -ne 0) { throw "git pull başarısız (yerel değişiklik olabilir: git status)" }
} else { throw "Ne .git var ne -Archive verildi. Tarball yolunu -Archive ile ver." }

Write-Host "3/6 Paketler"
& { $ErrorActionPreference = "Continue"; & $py -m pip install -q --disable-pip-version-check -r requirements.txt }
if ($LASTEXITCODE -ne 0) { throw "pip install başarısız" }

Write-Host "4/6 Plan verisi (seed)"
& { $ErrorActionPreference = "Continue"; & $py -m app.seed }
if ($LASTEXITCODE -ne 0) { throw "seed başarısız" }

Write-Host "5/6 Servisler başlatılıyor"
foreach ($n in "StudyhubWeb","StudyhubWorker") { if (Get-Service $n -ErrorAction SilentlyContinue) { Start-Service $n } }
Start-Sleep -Seconds 4

Write-Host "6/6 Kontrol"
& "$PSScriptRoot\doctor.ps1"
