@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Personal Turing Test
set "APT_START_SCRIPT=%~dp0start_workbench.py"
set "APT_START_MODE="
if /I "%~1"=="--check" (
  if not "%~2"=="" if /I not "%~2"=="--copy" goto check_usage
  if not "%~3"=="" goto check_usage
  set "APT_START_MODE=--check"
  if /I "%~2"=="--copy" set "APT_START_MODE=--check --copy"
)
powershell.exe -NoProfile -STA -Command ^
  "$ErrorActionPreference='Stop'; $prefs=Join-Path $env:LOCALAPPDATA 'APT-Bench\launcher\settings.json'; $py=$null;" ^
  "$projectPython=Join-Path (Split-Path -LiteralPath $env:APT_START_SCRIPT) '.venv\Scripts\python.exe'; if ([IO.File]::Exists($projectPython)) {$py=$projectPython} elseif (Test-Path -LiteralPath $prefs) {try {$py=(Get-Content -Raw -Encoding UTF8 -LiteralPath $prefs | ConvertFrom-Json).python} catch {}};" ^
  "if ($env:APT_START_MODE) {if (!$py -or ![IO.File]::Exists($py)) {Write-Host 'Select a Python 3.10+ environment in Start-Workbench.cmd first, or run python -B start_workbench.py --check.'; exit 1}; $options=$env:APT_START_MODE.Split(' '); & $py -B -X utf8 $env:APT_START_SCRIPT @options; exit $LASTEXITCODE};" ^
  "while ($true) {if (-not $py -or -not [IO.File]::Exists($py)) {Add-Type -AssemblyName System.Windows.Forms; $d=New-Object Windows.Forms.OpenFileDialog; $d.Title='Personal Turing Test - Python 3.10+ (.venv\Scripts\python.exe)'; $d.Filter='Python (python.exe)|python.exe'; if ($d.ShowDialog() -ne 'OK') {exit 0}; $py=$d.FileName; $d.Dispose()};" ^
  "& $py -B -X utf8 $env:APT_START_SCRIPT; $rc=$LASTEXITCODE; if ($rc -ne 78) {exit $rc}; $py=$null}"
set "APT_START_EXIT=%errorlevel%"
if not defined APT_START_MODE if not "%APT_START_EXIT%"=="0" pause
endlocal & exit /b %APT_START_EXIT%

:check_usage
echo Usage: Start-Workbench.cmd --check [--copy]
echo For --model-path or --port, run python -B start_workbench.py --check --help.
endlocal & exit /b 2
