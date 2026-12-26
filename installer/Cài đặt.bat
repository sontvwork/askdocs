@echo off
chcp 65001 >nul
if exist "%~dp0windows\install.ps1" goto run
echo Hay giai nen het bo cai (chuot phai, Extract All) roi bam dup lai file nay.
pause
exit /b 1
:run
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0windows\install.ps1"
if errorlevel 1 pause
