@echo off
REM Puts Basis online for the Vercel website: starts the API, opens a free Cloudflare tunnel and
REM tells the website where to find it. Keep this window open; press Ctrl+C to go offline.
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
python deploy\go_public.py
pause
