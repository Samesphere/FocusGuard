@echo off
setlocal

:: Self-elevate to admin (required to create C:\FocusGuard)
net session >nul 2>&1
if %errorLevel% neq 0 (
    powershell -Command "Start-Process '%~f0' -Verb RunAs"
    exit /b
)

echo ============================================
echo  FocusGuard Installer
echo ============================================
echo.

set INSTALL_DIR=C:\FocusGuard
set ZIP_URL=https://github.com/Samesphere/FocusGuard/archive/refs/heads/main.zip
set ZIP_TMP=%TEMP%\fg_setup.zip
set EXT_TMP=%TEMP%\fg_extract

echo Creating %INSTALL_DIR%...
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"

echo Downloading FocusGuard...
powershell -Command "Invoke-WebRequest -Uri '%ZIP_URL%' -OutFile '%ZIP_TMP%' -UseBasicParsing"
if not exist "%ZIP_TMP%" (
    echo ERROR: Download failed. Check your internet connection.
    pause
    exit /b 1
)

echo Unpacking...
if exist "%EXT_TMP%" rmdir /s /q "%EXT_TMP%"
powershell -Command "Expand-Archive -Path '%ZIP_TMP%' -DestinationPath '%EXT_TMP%' -Force"
robocopy "%EXT_TMP%\FocusGuard-main" "%INSTALL_DIR%" /E /NFL /NDL /NJH /NJS >nul

echo Cleaning up...
rmdir /s /q "%EXT_TMP%"
del "%ZIP_TMP%"

echo.
echo Running setup (this takes a few minutes)...
echo.
call "%INSTALL_DIR%\setup.bat"
