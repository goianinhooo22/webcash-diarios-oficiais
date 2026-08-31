@echo off
chcp 65001 >nul
setlocal
title WebCash 0.4.5 Beta
pushd "%~dp0"

set "POWERSHELL_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%POWERSHELL_EXE%" (
  echo.
  echo O Windows PowerShell não foi encontrado em:
  echo %POWERSHELL_EXE%
  set "EXIT_CODE=1"
  goto :finish
)

if defined WEBCASH_PYTHON_BOOTSTRAP_SELF_TEST (
  "%POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_webcash.ps1" -PythonBootstrapSelfTest
) else if defined WEBCASH_LAUNCHER_SELF_TEST (
  "%POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_webcash.ps1" -LauncherSelfTest
) else (
  "%POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_webcash.ps1"
)
set "EXIT_CODE=%ERRORLEVEL%"

:finish
popd
if not "%EXIT_CODE%"=="0" (
  echo.
  echo Não foi possível iniciar o WebCash.
  echo Leia a mensagem acima e tente novamente.
  if not defined WEBCASH_LAUNCHER_SELF_TEST pause
)

endlocal & exit /b %EXIT_CODE%
