@echo off
setlocal DisableDelayedExpansion

:: BatchGotAdmin
:checkPrivileges
NET FILE 1>NUL 2>NUL
if '%errorlevel%' == '0' ( goto gotAdmin ) else ( goto getAdmin )

:getAdmin
if '%1'=='ELEV' (echo EVELEVATING DID NOT WORK & shift & goto gotAdmin)
echo Requesting administrative privileges...
echo Set UAC = CreateObject^("Shell.Application"^) > "%temp%\getadmin.vbs"
echo UAC.ShellExecute "cmd.exe", "/c ""%~s0"" ELEV", "", "runas", 1 >> "%temp%\getadmin.vbs"
"%temp%\getadmin.vbs"
del "%temp%\getadmin.vbs"
exit /B

:gotAdmin
:: Change directory to the script location
CD /D "%~dp0"

echo [SENTINEL] Starting Sentinel in Admin Mode...
python sentinel_gui.py

pause
