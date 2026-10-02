# studyhub — otomatik güncelleme. Zamanlanmış görev "StudyhubAutoUpdate" (SYSTEM) bunu 5 dakikada bir çalıştırır.
# GitHub'daki dalda (main) yeni commit varsa update.ps1'i çalıştırır; yoksa hiçbir şey yapmaz (yalnızca 1 git fetch).
# Her yeni commit YALNIZCA BİR KEZ denenir: güncelleme hata verirse servisler 5 dakikada bir durdurulup başlatılmaz.
# Kurulum: deploy\windows\autoupdate-setup.ps1   ·   Log: logs\autoupdate.log
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
Set-Location $Root
$env:GIT_TERMINAL_PROMPT = "0"; $env:GCM_INTERACTIVE = "never"   # şifre sormak için takılıp kalmasın
New-Item -ItemType Directory -Force -Path "$Root\logs" | Out-Null
$log = "$Root\logs\autoupdate.log"
$state = "$Root\logs\autoupdate.last"   # en son denenen commit
if ((Test-Path $log) -and ((Get-Item $log).Length -gt 1MB)) { Move-Item $log "$log.old" -Force }
function Log([string]$m) { Add-Content -Path $log -Value ("{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m) -Encoding UTF8 }

$branch = (git rev-parse --abbrev-ref HEAD 2>$null | Out-String).Trim()
if (-not $branch -or $branch -eq "HEAD") { Log "HATA: git dalı bulunamadı"; exit 1 }
$fetch = ((git fetch -q origin $branch 2>&1 | Out-String).Trim() -split "\r?\n" | Where-Object { $_ }) -join " | "
if ($LASTEXITCODE -ne 0) { Log "fetch HATA (token süresi dolmuş ya da internet yok olabilir): $fetch"; exit 1 }
$local = (git rev-parse HEAD | Out-String).Trim()
$remote = (git rev-parse "origin/$branch" | Out-String).Trim()
if ($local -eq $remote) { exit 0 }
if ((Test-Path $state) -and ((Get-Content $state -Raw).Trim() -eq $remote)) { exit 0 }   # bu commit zaten denendi

Set-Content -Path $state -Value $remote
Log ("yeni sürüm {0} -> {1}; update.ps1 başlıyor" -f $local.Substring(0, 7), $remote.Substring(0, 7))
$out = Join-Path $env:TEMP "studyhub_autoupdate_out.txt"
$err = Join-Path $env:TEMP "studyhub_autoupdate_err.txt"
$p = Start-Process -FilePath (Get-Process -Id $PID).Path -Wait -PassThru -NoNewWindow `
  -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$Root\deploy\windows\update.ps1`"") `
  -RedirectStandardOutput $out -RedirectStandardError $err
foreach ($f in $out, $err) { if (Test-Path $f) { Get-Content $f | ForEach-Object { Log ("  " + $_) }; Remove-Item $f -Force } }
$now = (git rev-parse HEAD | Out-String).Trim()
if ($now -eq $remote) { Log ("TAMAM: {0} çalışıyor" -f $now.Substring(0, 7)) }
else { Log ("HATA: güncelleme tamamlanmadı (HEAD {0}). Yukarıdaki çıktıya bak; düzeltince update.ps1'i elle çalıştır." -f $now.Substring(0, 7)) }
