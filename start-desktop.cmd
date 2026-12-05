@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not defined YOLO_DESKTOP_PYTHON if exist "%~dp0desktop.local.cmd" call "%~dp0desktop.local.cmd"
if not defined YOLO_DESKTOP_PYTHON if exist "%~dp0.venv\Scripts\python.exe" set "YOLO_DESKTOP_PYTHON=%~dp0.venv\Scripts\python.exe"
if not defined YOLO_DESKTOP_PYTHON set "YOLO_DESKTOP_PYTHON=python"
"%YOLO_DESKTOP_PYTHON%" -B -m yolo_desktop.main
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" pause
popd
exit /b %RESULT%
