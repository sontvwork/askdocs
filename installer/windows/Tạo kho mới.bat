@echo off
chcp 65001 >nul
if exist "%USERPROFILE%\.kb\tao-kho-moi.ps1" goto run
echo May nay chua cai bo cong cu. Hay chay file cai dat trong bo cai truoc.
pause
exit /b 1
:run
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File "%USERPROFILE%\.kb\tao-kho-moi.ps1"
