@echo off
chcp 65001 >nul
title WebCash 0.3.1 Beta Test
cd /d "%~dp0"

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_webcash.ps1"

if errorlevel 1 (
  echo.
  echo Não foi possível iniciar o WebCash.
  echo Leia a mensagem acima e tente novamente.
  pause
)
