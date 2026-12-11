$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Monitor = Join-Path $Root "scripts\public_monitor.py"
Start-Process -WindowStyle Hidden -FilePath $Python -ArgumentList @($Monitor) -WorkingDirectory $Root
Write-Output "CORE public monitor launch requested."
