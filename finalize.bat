@echo off
cd /d "%~dp0"
rem Transcribe the latest unfinalized meeting, or drag a meeting folder / audio file onto this file.
uv run final.py %*
pause
