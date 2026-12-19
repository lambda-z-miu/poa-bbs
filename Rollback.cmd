@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>&1
if errorlevel 1 goto fallback
py -3 -X utf8 -u start.py rollback %*
goto finish
:fallback
python -X utf8 -u start.py rollback %*
:finish
if errorlevel 1 pause

