@echo off
rem Runs setup.ps1 for this process only. The system execution policy is not changed.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
set EP_EXIT=%ERRORLEVEL%
if not "%EP_EXIT%"=="0" if "%CI%"=="" pause
exit /b %EP_EXIT%
