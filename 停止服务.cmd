@echo off
call "%~dp0RoadLens-ALPR.cmd" -Stop %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" if "%~1"=="" pause
exit /b %RC%
