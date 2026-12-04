@echo off
rem Puts this project on GitHub (github.com/saipavaniv/Basis_PM_Project). Run it again any time to upload changes.
rem Secrets and data never leave this computer: .env, data\, .venv and uploads are in .gitignore.
title Publish Basis to GitHub
cd /d "%~dp0"

where git >nul 2>nul
if errorlevel 1 (
  echo Git is not installed. Install it from https://git-scm.com/download/win , then run this again.
  pause
  exit /b 1
)

if not exist ".git" (
  git init -q -b main
  git remote add origin https://github.com/saipavaniv/Basis_PM_Project.git
  if exist "basis-history.bundle" (
    rem Keep the project history (each feature as its own commit) without touching your files
    git fetch -q basis-history.bundle main:refs/remotes/history/main && git reset -q --mixed history/main
  )
)
git config user.name >nul 2>nul || git config user.name "saipavaniv"
git config user.email >nul 2>nul || git config user.email "saipavaniv@users.noreply.github.com"

rem Safety check: refuse to continue if a secret file would be uploaded
git add -A
git diff --cached --name-only | findstr /R /I "^\.env$ \.env\. \.secret_key \.db$ \.npz$" | findstr /V /I ".env.example" >nul
if not errorlevel 1 (
  echo STOPPED: a secret or data file was about to be uploaded:
  git diff --cached --name-only | findstr /R /I "^\.env$ \.env\. \.secret_key \.db$ \.npz$" | findstr /V /I ".env.example"
  git reset -q
  pause
  exit /b 1
)

git commit -q -m "Update Basis" || echo Nothing new to commit.
rem If the GitHub repository already has a commit (for example a README made on github.com), keep it
git fetch -q origin 2>nul
git rev-parse -q --verify origin/main >nul 2>nul && git merge -q --allow-unrelated-histories -X ours -m "Merge the GitHub repository" origin/main
echo Uploading to GitHub (a browser window may ask you to sign in the first time)...
git push -u origin main
if errorlevel 1 (
  echo.
  echo Upload failed. Check that the empty repository https://github.com/saipavaniv/Basis_PM_Project exists, then run this again.
) else (
  echo.
  echo Done: https://github.com/saipavaniv/Basis_PM_Project
)
pause
