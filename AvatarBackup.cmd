@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>&1
if errorlevel 1 goto fallback
py -3 -X utf8 -u avatars.py --fetch %*
goto finish
:fallback
python -X utf8 -u avatars.py --fetch %*
:finish
pause
