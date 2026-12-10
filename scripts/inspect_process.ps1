param([Parameter(Mandatory = $true)][int]$ProcessId)
$ErrorActionPreference = "Stop"
Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId" |
    Select-Object ProcessId, ParentProcessId, ExecutablePath, CommandLine, CreationDate |
    Format-List
