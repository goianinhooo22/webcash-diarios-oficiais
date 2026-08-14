@echo off
setlocal
chcp 65001 >nul
title WebCash 0.3.2 Beta Test
cd /d "%~dp0"

set "WEBCASH_POWERSHELL=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"

if not exist "%WEBCASH_POWERSHELL%" (
  echo.
  echo Nao foi possivel localizar o PowerShell do Windows.
  echo.
  pause
  exit /b 1
)

"%WEBCASH_POWERSHELL%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_webcash.ps1"
set "WEBCASH_EXIT_CODE=%ERRORLEVEL%"

if not "%WEBCASH_EXIT_CODE%"=="0" (
  echo.
  echo Nao foi possivel iniciar o WebCash.
  echo.
  pause
)

exit /b %WEBCASH_EXIT_CODE%
