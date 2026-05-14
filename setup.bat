@echo off
setlocal
set SCRIPT_DIR=%~dp0

if exist "%SCRIPT_DIR%python\pythonw.exe" (
    echo Python is already set up.
    goto done
)

echo ============================================
echo  FocusGuard - First Time Setup
echo ============================================
echo.
echo Downloading portable Python 3.12...
powershell -Command "Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.0/python-3.12.0-embed-amd64.zip' -OutFile '%SCRIPT_DIR%python_embed.zip' -UseBasicParsing"
if not exist "%SCRIPT_DIR%python_embed.zip" (
    echo ERROR: Failed to download Python. Check your internet connection.
    pause
    exit /b 1
)

echo Extracting Python...
powershell -Command "Expand-Archive -Path '%SCRIPT_DIR%python_embed.zip' -DestinationPath '%SCRIPT_DIR%python' -Force"
del "%SCRIPT_DIR%python_embed.zip"

echo Enabling pip support...
powershell -Command "(Get-Content '%SCRIPT_DIR%python\python312._pth') -replace '#import site','import site' | Set-Content '%SCRIPT_DIR%python\python312._pth'"

echo Downloading pip...
powershell -Command "Invoke-WebRequest -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile '%SCRIPT_DIR%get-pip.py' -UseBasicParsing"
"%SCRIPT_DIR%python\python.exe" "%SCRIPT_DIR%get-pip.py"
del "%SCRIPT_DIR%get-pip.py"

echo Installing dependencies (PyQt6, Pillow, numpy)...
"%SCRIPT_DIR%python\python.exe" -m pip install PyQt6 Pillow numpy --quiet --no-warn-script-location

echo.
echo ============================================
echo  Setup complete!
echo  Run launch_focusguard.bat to start.
echo ============================================

:done
pause
