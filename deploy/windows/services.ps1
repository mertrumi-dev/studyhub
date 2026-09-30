# studyhub — Windows servisleri (2. adım). NSSM ile web + worker'ı Windows servisi yapar: sunucu yeniden başlasa da otomatik açılır.
#   Önce: winget install -e --id NSSM.NSSM   (ya da nssm.cc'den indir, nssm.exe'yi PATH'e koy)
#   powershell -ExecutionPolicy Bypass -File deploy\windows\services.ps1
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
$Py = "$Root\.venv\Scripts\python.exe"
if (-not (Get-Command nssm -ErrorAction SilentlyContinue)) { throw "nssm bulunamadı (winget install -e --id NSSM.NSSM)" }
New-Item -ItemType Directory -Force -Path "$Root\logs" | Out-Null

function Install-Svc($name, $arguments) {
  if (Get-Service $name -ErrorAction SilentlyContinue) { nssm stop $name | Out-Null; nssm remove $name confirm | Out-Null }
  nssm install $name $Py $arguments
  nssm set $name AppDirectory $Root
  nssm set $name AppEnvironmentExtra PYTHONUTF8=1   # servis çıktısı log dosyasına UTF-8 yazılsın (Türkçe harfler)
  nssm set $name AppStdout "$Root\logs\$name.log"
  nssm set $name AppStderr "$Root\logs\$name.log"
  nssm set $name AppRotateFiles 1
  nssm set $name AppRotateBytes 5000000
  nssm set $name Start SERVICE_AUTO_START
  nssm start $name
}
Install-Svc "StudyhubWeb" "serve.py"
Install-Svc "StudyhubWorker" "-m worker.run"
Get-Service Studyhub* | Format-Table Name, Status
Write-Host "Loglar: $Root\logs\  ·  Yeniden başlat: Restart-Service StudyhubWeb,StudyhubWorker"
