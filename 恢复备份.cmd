@echo off
call "%~dp0RoadLens-ALPR.cmd" -Restore %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" if "%~2"=="" pause
exit /b %RC%
