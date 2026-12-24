@echo off
title Kaderplaner
cd /d "%~dp0"
where uv >nul 2>nul
if errorlevel 1 (
  echo Das Programm "uv" wurde nicht gefunden. Installation: https://docs.astral.sh/uv/
  pause
  exit /b 1
)
uv run python scripts/webapp.py %*
if errorlevel 1 (
  echo.
  echo Der Kaderplaner wurde mit einem Fehler beendet. Die Meldung steht oben.
  pause
)
