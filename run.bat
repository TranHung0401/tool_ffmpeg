@echo off
echo ============================================
echo   FFmpeg Video Tool - Khoi dong ung dung
echo ============================================
echo.
cd /d "%~dp0"
python main.py
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [LOI] Khong the chay ung dung.
    echo Kiem tra Python da duoc cai dat: python --version
    pause
)
