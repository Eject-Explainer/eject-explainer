@echo off
rem Run from source. Examples:  run.cmd    run.cmd --demo busy    run.cmd test
setlocal
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" || goto nopython
if /i "%~1"=="test" goto test
%PY% run.py %*
if errorlevel 1 goto failed
exit /b 0
:test
%PY% -m unittest discover -v
exit /b %errorlevel%
:nopython
echo Python 3.10 or newer is required: https://www.python.org/downloads/
pause
exit /b 1
:failed
echo.
echo The app exited with an error. See %LOCALAPPDATA%\EjectExplainer\app.log
pause
exit /b 1
