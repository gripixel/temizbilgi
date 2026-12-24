@echo off
chcp 65001 >nul
cd /d "%~dp0"
title TemizBilgi
python -c "import webview" 1>nul 2>nul
if errorlevel 1 (
  echo pywebview kuruluyor...
  python -m pip install pywebview
)
python "%~dp0app.py"
if errorlevel 1 (
  echo.
  echo Program baslatilamadi. Python ve bagimliliklari kontrol et.
  pause
)
