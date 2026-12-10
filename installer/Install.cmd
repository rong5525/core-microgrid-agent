@echo off
setlocal
set "SOURCE_DIR=%~dp0"
set "INSTALL_DIR=%LOCALAPPDATA%\COREMicrogridAgent"
echo Installing CORE Microgrid Local Agent to "%INSTALL_DIR%"...
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"
robocopy "%SOURCE_DIR%" "%INSTALL_DIR%" /E /NFL /NDL /NJH /NJS /NP /XD runtime logs uploads >nul
if errorlevel 8 exit /b 1
if not exist "%INSTALL_DIR%\runtime" mkdir "%INSTALL_DIR%\runtime"
if not exist "%INSTALL_DIR%\runtime\app.db" (
  set /p CORE_USER=Choose administrator username [coreadmin]: 
  if "%CORE_USER%"=="" set "CORE_USER=coreadmin"
  powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$p=Read-Host 'Choose a strong administrator password (14+ chars)' -AsSecureString; $b=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($p); try {$env:CORE_ADMIN_PASSWORD=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($b); & '%INSTALL_DIR%\COREMicrogridAgent.exe' --create-admin --username '%CORE_USER%'; exit $LASTEXITCODE} finally {[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b); Remove-Item Env:CORE_ADMIN_PASSWORD -ErrorAction SilentlyContinue}"
  if errorlevel 1 exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Programs')+'\CORE Microgrid Agent.lnk');$s.TargetPath='%INSTALL_DIR%\COREMicrogridAgent.exe';$s.WorkingDirectory='%INSTALL_DIR%';$s.Save()"
start "CORE Microgrid Agent" /D "%INSTALL_DIR%" "%INSTALL_DIR%\COREMicrogridAgent.exe"
echo Installed. Open http://127.0.0.1:8775
endlocal

