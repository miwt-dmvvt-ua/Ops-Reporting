# Щоденний автопарсинг звітів АМПУ/МПРС з Outlook -> Supabase
# Запуск: PowerShell від імені користувача, у якого відкритий Outlook (o.akimov@mtu.gov.ua)
#   .\schedule_daily_sync.ps1
#   .\schedule_daily_sync.ps1 -Unregister

param(
    [switch]$Unregister,
    [string]$TaskName = "Ops-Reporting Daily Outlook Sync",
    [string]$Time = "07:30",
    [string]$PythonExe = "",
    [string]$ScriptDir = ""
)

$ErrorActionPreference = "Stop"

if (-not $ScriptDir) {
    $ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
}
$SyncScript = Join-Path $ScriptDir "ops_outlook_sync.py"
if (-not (Test-Path $SyncScript)) {
    Write-Error "Не знайдено ops_outlook_sync.py у $ScriptDir"
}

if (-not $PythonExe) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $PythonExe = $cmd.Source }
    else {
        $cmd = Get-Command py -ErrorAction SilentlyContinue
        if ($cmd) { $PythonExe = $cmd.Source }
    }
}
if (-not $PythonExe -or -not (Test-Path $PythonExe)) {
    Write-Error "Не знайдено Python. Вкажіть -PythonExe 'C:\Path\to\python.exe'"
}

if ($Unregister) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Задачу '$TaskName' видалено (якщо існувала)."
    exit 0
}

# Аргументи: один прогін на день (--once). Для фону з інтервалом див. run_sync_loop.bat
$arg = "`"$SyncScript`" --once"
$action = New-ScheduledTaskAction -Execute $PythonExe -Argument $arg -WorkingDirectory $ScriptDir
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
# Запуск лише коли користувач увійшов (потрібен Outlook/профіль)
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null

Write-Host "OK: задача '$TaskName' зареєстрована."
Write-Host "  Python : $PythonExe"
Write-Host "  Script : $SyncScript"
Write-Host "  Час    : щодня о $Time (локальний час ПК)"
Write-Host "  Лог    : $(Join-Path $ScriptDir 'sync.log')"
Write-Host ""
Write-Host "Перевірка зараз (одноразово):"
Write-Host "  & `"$PythonExe`" `"$SyncScript`" --once"
Write-Host ""
Write-Host "Примітки:"
Write-Host "  - Outlook має бути налаштований під обліковим записом з папкою Звіти_АМПУ"
Write-Host "  - У Supabase (mail_ingest_sources) додайте o.somin@mtu.gov.ua, enterprise AMPU"
Write-Host "  - Для видалення: .\schedule_daily_sync.ps1 -Unregister"
