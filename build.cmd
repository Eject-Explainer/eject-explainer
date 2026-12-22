@echo off
rem Builds dist\release: installer, portable zip and checksums.
setlocal
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
if defined GITHUB_ACTIONS set "PY=python"

set "MAKENSIS="
for /f "delims=" %%I in ('where makensis 2^>nul') do set "MAKENSIS=%%I"
if not defined MAKENSIS if exist "%ProgramFiles(x86)%\NSIS\makensis.exe" set "MAKENSIS=%ProgramFiles(x86)%\NSIS\makensis.exe"
if not defined MAKENSIS if exist "%ProgramFiles%\NSIS\makensis.exe" set "MAKENSIS=%ProgramFiles%\NSIS\makensis.exe"
if not defined MAKENSIS goto nonsis

if not exist .venv-build\Scripts\python.exe %PY% -m venv .venv-build
if errorlevel 1 goto failed
set "VPY=.venv-build\Scripts\python.exe"
"%VPY%" -m pip install --quiet -r requirements-build.txt
if errorlevel 1 goto failed
if exist tests "%VPY%" -m unittest discover
if errorlevel 1 goto failed

if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
"%VPY%" scripts\prepare_build.py
if errorlevel 1 goto failed
"%VPY%" -m PyInstaller --noconfirm --clean --noconsole --onedir --name EjectExplainer --icon "%CD%\assets\icon.ico" --version-file "%CD%\build\version_info.txt" --add-data "%CD%\assets\icon.ico;assets" --add-data "%CD%\LICENSE;." --specpath build run.py
if errorlevel 1 goto failed

set /p VERSION=<build\version.txt
mkdir dist\release
"%MAKENSIS%" /V2 /DVERSION=%VERSION% installer\installer.nsi
if errorlevel 1 goto failed
"%VPY%" scripts\package.py
if errorlevel 1 goto failed
echo.
echo Done. Files are in dist\release
exit /b 0

:nonsis
echo NSIS was not found. Install it from https://nsis.sourceforge.io/Download
echo or run:  winget install NSIS.NSIS
exit /b 1
:failed
echo Build failed.
exit /b 1
