@echo off
chcp 65001 >nul
echo ========================================
echo  Desktop Task Widget - Build Script
echo ========================================
echo.

REM Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python not found, please install Python 3.10+
    pause
    exit /b 1
)

REM Check PyInstaller
pyinstaller --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] PyInstaller not found, installing...
    pip install pyinstaller
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to install PyInstaller
        pause
        exit /b 1
    )
)

echo [1/3] Cleaning old build files...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist TaskWidget.spec del /f TaskWidget.spec

echo [2/3] Building executable...
pyinstaller --noconfirm --onefile --windowed --name "TaskWidget" --icon=NONE --hidden-import "PySide6.QtCore" --hidden-import "PySide6.QtGui" --hidden-import "PySide6.QtWidgets" --hidden-import "store" --hidden-import "widgets" --hidden-import "dialogs" --hidden-import "main_window" --hidden-import "acrylic" main.py

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Build failed, check error messages above
    pause
    exit /b 1
)

echo [3/3] Build complete!
echo.
echo ========================================
echo  Output: dist\TaskWidget.exe
echo ========================================
echo.
echo Usage:
echo   1. Copy dist\TaskWidget.exe to any folder
echo   2. Double-click to run
echo   3. Data will be saved to:
echo      %%USERPROFILE%%\Documents\TaskWidget\data\
echo.
echo For auto-start, place shortcut in:
echo   %%APPDATA%%\Microsoft\Windows\Start Menu\Programs\Startup
echo.
pause
