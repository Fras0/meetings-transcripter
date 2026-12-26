@echo off
cd /d "%~dp0"
rem Record meeting audio (mic + speakers). Ctrl+C stops and offers to build final.md.
uv run record.py %*
pause
