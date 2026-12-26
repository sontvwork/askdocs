@echo off
chcp 65001 >nul
if exist "%USERPROFILE%\.kb\go-cai-dat.ps1" goto run
echo Khong thay ban cai nao tren may nay.
pause
exit /b 0
:run
rem Script nay xoa ca file .bat dang chay, nen lenh thoat phai nam cung dong.
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File "%USERPROFILE%\.kb\go-cai-dat.ps1" & exit /b
