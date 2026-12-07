<#
.SYNOPSIS
Starts database migrations, the FastAPI backend, and the Vite React frontend on Windows.

.EXAMPLE
.\run.ps1
.\run.ps1 -NoReload -BackendPort 8000 -FrontendPort 5173
#>
[CmdletBinding()]
param(
    [switch]$NoReload,
    [switch]$SkipMigrate,
    [int]$BackendPort = $(if ($env:PORT) { [int]$env:PORT } else { 8000 }),
    [int]$FrontendPort = $(if ($env:FRONTEND_PORT) { [int]$env:FRONTEND_PORT } else { 5173 })
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RunPy = Join-Path $RootDir "run.py"

$VenvPython = Join-Path $RootDir "backend\.venv\Scripts\python.exe"
$PythonCmd = $null
$PythonPrefixArgs = @()

if (Test-Path $VenvPython) {
    $PythonCmd = $VenvPython
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    $PythonCmd = "py"
    $PythonPrefixArgs = @("-3")
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $PythonCmd = "python"
} else {
    Write-Error "Python 3.12+ was not found. Install Python 3.12 or create backend\.venv first."
    exit 1
}

$LauncherArgs = @() + $PythonPrefixArgs + @($RunPy, "--backend-port", $BackendPort, "--frontend-port", $FrontendPort)
if ($NoReload) {
    $LauncherArgs += "--no-reload"
}
if ($SkipMigrate) {
    $LauncherArgs += "--skip-migrate"
}

& $PythonCmd @LauncherArgs
exit $LASTEXITCODE
