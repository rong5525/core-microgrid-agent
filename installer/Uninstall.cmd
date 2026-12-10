@echo off
setlocal
set "INSTALL_DIR=%LOCALAPPDATA%\COREMicrogridAgent"
taskkill /IM COREMicrogridAgent.exe /F >nul 2>nul
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\CORE Microgrid Agent.lnk" >nul 2>nul
if exist "%INSTALL_DIR%" rmdir /S /Q "%INSTALL_DIR%"
echo CORE Microgrid Local Agent was removed, including its local database and uploads.
endlocal

