@echo off
setlocal EnableExtensions DisableDelayedExpansion
title APT-Bench
set "APT_START_SCRIPT=%~dp0start_workbench.py"
powershell.exe -NoProfile -STA -Command ^
  "$ErrorActionPreference='Stop'; $prefs=Join-Path $env:LOCALAPPDATA 'APT-Bench\launcher\settings.json'; $py=$null;" ^
  "$projectPython=Join-Path (Split-Path -LiteralPath $env:APT_START_SCRIPT) '.venv\Scripts\python.exe'; if ([IO.File]::Exists($projectPython)) {$py=$projectPython} elseif (Test-Path -LiteralPath $prefs) {try {$py=(Get-Content -Raw -Encoding UTF8 -LiteralPath $prefs | ConvertFrom-Json).python} catch {}};" ^
  "while ($true) {if (-not $py -or -not [IO.File]::Exists($py)) {Add-Type -AssemblyName System.Windows.Forms; $d=New-Object Windows.Forms.OpenFileDialog; $d.Title='APT-Bench - Python environment (python.exe)'; $d.Filter='Python (python.exe)|python.exe'; if ($d.ShowDialog() -ne 'OK') {exit 0}; $py=$d.FileName; $d.Dispose()};" ^
  "& $py -B -X utf8 $env:APT_START_SCRIPT; $rc=$LASTEXITCODE; if ($rc -ne 78) {exit $rc}; $py=$null}"
set "APT_START_EXIT=%errorlevel%"
if not "%APT_START_EXIT%"=="0" pause
endlocal & exit /b %APT_START_EXIT%
