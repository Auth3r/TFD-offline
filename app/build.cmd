@echo off
setlocal
cd /d "%~dp0"
if not exist bin\temp mkdir bin\temp
set "TEMP=%~dp0bin\temp"
set "TMP=%TEMP%"
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\MSBuild.exe" GPW.Client.csproj /nologo %*
exit /b %ERRORLEVEL%
