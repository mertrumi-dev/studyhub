# studyhub — otomatik güncellemeyi BİR KEZ kurar (yönetici PowerShell'de, repo kökünde):
#   powershell -ExecutionPolicy Bypass -File deploy\windows\autoupdate-setup.ps1
# Yaptıkları: GitHub'a salt-okunur token ile bağlanır → kodu GitHub'daki main ile eşitler (sorar) → update.ps1 →
# 5 dakikada bir autoupdate.ps1 çalıştıran "StudyhubAutoUpdate" zamanlanmış görevini kurar.
# .env, .venv, logs, data\explainers git'te izlenmez; bunlara dokunulmaz. Token ekrana ve loglara yazılmaz.
param([string]$Branch = "main", [string]$RepoUrl = "https://github.com/mertrumi-dev/studyhub.git")
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
Set-Location $Root
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw "git bulunamadı" }
$env:GCM_INTERACTIVE = "never"; $env:GIT_TERMINAL_PROMPT = "0"   # şifre penceresi açılıp takılmasın
function G { $a = $args; & { $ErrorActionPreference = "Continue"; & git @a }; if ($LASTEXITCODE -ne 0) { throw "git komutu başarısız (çıkış kodu $LASTEXITCODE)" } }

Write-Host "1/5 GitHub token"
$sec = Read-Host "GitHub token'ı yapıştır (ekranda görünmez)" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
try { $token = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr).Trim() } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
if ($token.Length -lt 20) { throw "token çok kısa; doğru kopyaladığından emin ol" }
$basic = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("x-access-token:$token"))

Write-Host "2/5 Git ayarları"
if (-not (Test-Path "$Root\.git")) { G init -q }
G config core.autocrlf false                       # dosyalar GitHub'dakiyle bayt bayt aynı kalsın (CRLF'ye çevrilmesin)
G config "http.https://github.com/.extraheader" "AUTHORIZATION: basic $basic"
$remotes = @(& git remote)
if ($remotes -contains "origin") { G remote set-url origin $RepoUrl } else { G remote add origin $RepoUrl }
# Görev SYSTEM hesabıyla çalışır; repo Administrator'a ait olduğu için git'e "bu klasör güvenli" demek gerekiyor.
$safe = $Root -replace '\\', '/'
$known = @(& { $ErrorActionPreference = "Continue"; git config --system --get-all safe.directory })
if ($known -notcontains $safe) { G config --system --add safe.directory $safe }

Write-Host "3/5 GitHub'dan $Branch alınıyor"
& { $ErrorActionPreference = "Continue"; git fetch -q origin $Branch }
if ($LASTEXITCODE -ne 0) { throw "GitHub'a bağlanılamadı: token yanlış, süresi dolmuş ya da bu repoya 'Contents: Read' izni yok" }

Write-Host "4/5 Kod GitHub'daki $Branch ile eşitlenecek. Şu dosyaların İÇERİĞİ farklı (satır sonu farkları sayılmaz):"
$diff = (& { $ErrorActionPreference = "Continue"; git diff -R --stat --ignore-cr-at-eol "origin/$Branch" } | Out-String).Trim()
if ($diff) { Write-Host $diff } else { Write-Host "  (fark yok; yalnızca satır sonları ve git kaydı güncellenecek)" }
Write-Host "Bu dosyalar GitHub'daki sürümle değiştirilecek. .env, .venv, logs, data\explainers'a dokunulmaz."
$ans = Read-Host "Devam edilsin mi? (E/H)"
if ($ans -notmatch '^[EeYy]') { Write-Host "İptal edildi; hiçbir dosya değişmedi."; exit 1 }
G checkout -q -f -B $Branch "origin/$Branch"
& "$PSScriptRoot\update.ps1"

Write-Host "5/5 Zamanlanmış görev: StudyhubAutoUpdate (5 dakikada bir)"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$Root\deploy\windows\autoupdate.ps1`""
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -StartWhenAvailable
Register-ScheduledTask -TaskName "StudyhubAutoUpdate" -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
Get-ScheduledTask -TaskName "StudyhubAutoUpdate" | Format-Table TaskName, State
Write-Host ("Kurulum tamam. Çalışan sürüm: " + (git log --oneline -1)) -ForegroundColor Green
Write-Host "Bundan sonra: GitHub'da PR'ı merge et → en geç 5 dk sonra VDS kendini günceller. Log: logs\autoupdate.log"
