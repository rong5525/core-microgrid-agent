param(
    [string]$Executable = "dist\COREMicrogridAgent\COREMicrogridAgent.exe",
    [string]$WorkingDirectory = "dist\COREMicrogridAgent"
)
$ErrorActionPreference = "Stop"
$exe = (Resolve-Path -LiteralPath $Executable).Path
$cwd = (Resolve-Path -LiteralPath $WorkingDirectory).Path
$process = Start-Process -FilePath $exe -WorkingDirectory $cwd -WindowStyle Hidden -PassThru
$process.Id
