@echo off
rem Starts Basis: the API and the web app in their own windows, then opens the browser.
rem Double-click this file. Close the two windows to stop Basis.
title Basis launcher
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Setting up Python for the first time...
  py -3.11 -m venv .venv || py -m venv .venv
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

if not exist "web\node_modules" (
  echo Installing the web app for the first time...
  pushd web && call npm install && popd
)

rem Rebuild the web app only when its code changed since the last build
powershell -NoProfile -Command ^
  "$b='web\.next\BUILD_ID'; if (!(Test-Path $b)) { exit 1 };" ^
  "$t=(Get-Item $b).LastWriteTime;" ^
  "$n=Get-ChildItem web\app,web\components,web\lib,web\next.config.ts,web\package.json -Recurse -File | Where-Object { $_.LastWriteTime -gt $t };" ^
  "if ($n) { exit 1 } else { exit 0 }"
if errorlevel 1 (
  echo Building the web app ^(about a minute, only after updates^)...
  pushd web && call npm run build && popd
)

start "Basis API (keep open)" cmd /k ".venv\Scripts\python.exe -m basis serve"
start "Basis web (keep open)" cmd /k "cd web && npm start"

echo Waiting for Basis to start...
powershell -NoProfile -Command ^
  "for ($i=0; $i -lt 60; $i++) { try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:3100/login -TimeoutSec 2 | Out-Null; exit 0 } catch { Start-Sleep 1 } }; exit 1"
start "" http://localhost:3100
exit
