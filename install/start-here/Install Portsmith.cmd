@echo off
setlocal
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0install\install.ps1" %*
set "PORTSMITH_EXIT=%ERRORLEVEL%"
echo.
pause
exit /b %PORTSMITH_EXIT%
