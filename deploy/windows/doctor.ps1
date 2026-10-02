# studyhub — teşhis raporu. VDS'te, repo kökünde:
#   powershell -ExecutionPolicy Bypass -File deploy\windows\doctor.ps1
# Servis durumu + sağlık kontrolü + .env anahtarları (değer değil) + DB sayıları + son senkronlar + logların sonu.
# Gizli değerler maskelenir. Rapor doctor.txt'ye yazılır ve panoya kopyalanır → Mac'te Claude Code'a yapıştır.
$ErrorActionPreference = "Continue"
# Python her yerde UTF-8 kullansın: Türkçe bölge ayarında çıktı cp1252 olur ve 'ı' gibi harfler UnicodeEncodeError verir.
$env:PYTHONUTF8 = "1"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
Set-Location $Root
$out = New-Object System.Collections.Generic.List[string]
function Add-Line([string]$s) { $out.Add($s) }

Add-Line "=== studyhub doctor $(Get-Date -Format 'yyyy-MM-dd HH:mm') ==="
Add-Line "--- Sistem"
Add-Line ((Get-CimInstance Win32_OperatingSystem).Caption)
if (Test-Path "$Root\.git") { Add-Line ("git: " + (git -C $Root log --oneline -1 2>&1)) } else { Add-Line "git: yok (tarball ile kurulmuş)" }

Add-Line "--- Servisler"
$svcs = @(Get-Service -Name "StudyhubWeb","StudyhubWorker" -ErrorAction SilentlyContinue)
$svcs += @(Get-Service -Name "postgresql*" -ErrorAction SilentlyContinue)
$svcs = @($svcs | Where-Object { $_ })
if ($svcs.Count -eq 0) { Add-Line "(hiç servis yok — services.ps1 çalıştırılmamış)" }
foreach ($s in $svcs) { Add-Line ("{0,-30} {1}" -f $s.Name, $s.Status) }

Add-Line "--- Web sağlık kontrolü (http://127.0.0.1:8000/healthz)"
try {
  $r = Invoke-WebRequest -Uri "http://127.0.0.1:8000/healthz" -UseBasicParsing -TimeoutSec 5
  Add-Line ("HTTP " + $r.StatusCode + "  " + $r.Content)
} catch { Add-Line ("ERİŞİLEMEDİ: " + $_.Exception.Message) }

$py = "$Root\.venv\Scripts\python.exe"
if (Test-Path $py) {
  $pyout = & $py -m tools.doctor 2>&1
  foreach ($l in $pyout) { Add-Line ([string]$l) }
} else { Add-Line "--- Python: .venv yok (install.ps1 çalıştırılmamış)" }

Add-Line "--- Otomatik güncelleme"
$task = Get-ScheduledTask -TaskName "StudyhubAutoUpdate" -ErrorAction SilentlyContinue
if ($task) { Add-Line ("görev: " + $task.State) } else { Add-Line "görev: kurulu değil (autoupdate-setup.ps1)" }
if (Test-Path "$Root\logs\autoupdate.log") { Get-Content "$Root\logs\autoupdate.log" -Tail 8 | ForEach-Object { Add-Line $_ } }

foreach ($n in "StudyhubWeb","StudyhubWorker") {
  $f = "$Root\logs\$n.log"
  Add-Line "--- $n.log (son 40 satır)"
  if (Test-Path $f) { Get-Content $f -Tail 40 | ForEach-Object { Add-Line $_ } } else { Add-Line "(log yok)" }
}

# Gizli değerleri maskele (rapora sızmış olabilecek her ihtimale karşı)
$text = $out -join "`r`n"
$text = [regex]::Replace($text, 'sk-ant-[A-Za-z0-9_\-]+', 'sk-ant-***')
$text = [regex]::Replace($text, '(postgresql[^:/]*://[^:/@\s]+):[^@\s]+@', '$1:***@')
$text = [regex]::Replace($text, '(?i)((password|passwd|pass|secret|token|api_key|apikey|moodlesession)\s*[=:]\s*)\S+', '$1***')
Set-Content -Path "$Root\doctor.txt" -Value $text -Encoding UTF8
try { Set-Clipboard -Value $text; $clip = "panoya kopyalandı" } catch { $clip = "panoya kopyalanamadı" }
Write-Host $text
Write-Host ""
Write-Host "Rapor doctor.txt'ye yazıldı ve $clip. Mac'te Claude Code'a yapıştır." -ForegroundColor Green
