@echo off
cd /d "%~dp0"
rem Start a live meeting transcript. Ctrl+C stops.
uv run live.py %*
pause
