@echo off
setlocal
set SCRIPT_DIR=%~dp0
set GITHUB_RAW=https://raw.githubusercontent.com/Samesphere/FocusGuard/main

if not exist "%SCRIPT_DIR%python\pythonw.exe" (
    echo Python not found. Please run setup.bat first.
    pause
    exit /b 1
)

:: Read local version
set LOCAL_VER=
if exist "%SCRIPT_DIR%VERSION" set /p LOCAL_VER=<"%SCRIPT_DIR%VERSION"

:: Fetch remote version silently (ignore failures - works offline)
powershell -Command "try { $r=(Invoke-WebRequest -Uri '%GITHUB_RAW%/VERSION' -UseBasicParsing -TimeoutSec 3).Content.Trim(); Set-Content '%SCRIPT_DIR%_rv.tmp' $r } catch { Set-Content '%SCRIPT_DIR%_rv.tmp' '' }" 2>nul

set REMOTE_VER=
if exist "%SCRIPT_DIR%_rv.tmp" set /p REMOTE_VER=<"%SCRIPT_DIR%_rv.tmp"
del "%SCRIPT_DIR%_rv.tmp" 2>nul

:: Update if remote version differs from local
if not "%LOCAL_VER%"=="%REMOTE_VER%" if not "%REMOTE_VER%"=="" (
    echo Updating FocusGuard to %REMOTE_VER%...
    powershell -Command "Invoke-WebRequest -Uri '%GITHUB_RAW%/focus_monitor.py' -OutFile '%SCRIPT_DIR%focus_monitor.py' -UseBasicParsing"
    echo %REMOTE_VER%>"%SCRIPT_DIR%VERSION"
)

start "" "%SCRIPT_DIR%python\pythonw.exe" "%SCRIPT_DIR%focus_monitor.py"
