@echo off
cd /d "%~dp0"
rem Better transcript of the latest meeting.
rem You can also drag a meeting folder or any audio file onto this file.
uv run final.py %*
pause
