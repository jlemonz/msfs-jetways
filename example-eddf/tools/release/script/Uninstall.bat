@echo off
rem EDDF Jetways: starts setup\install.ps1 (a readable script) to put your original files back.
rem -ExecutionPolicy Bypass counts for this one script only; your Windows settings are not changed.
title EDDF Jetways
if not exist "%~dp0setup\install.ps1" goto unzip
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup\install.ps1" -Action askuninstall %*
goto end
:unzip
echo.
echo   Please unzip the whole download first: right-click the zip, choose "Extract All",
echo   then start this file again from the unzipped folder.
:end
echo.
pause
