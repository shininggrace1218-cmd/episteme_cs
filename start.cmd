@echo off
rem Runs start.ps1 for this process only. The system execution policy is not changed.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
set EP_EXIT=%ERRORLEVEL%
if not "%EP_EXIT%"=="0" if "%CI%"=="" pause
exit /b %EP_EXIT%
