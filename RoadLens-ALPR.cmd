@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONHOME="
set "PYTHONPATH="
set "BASE="
call :test ".venv\Scripts\python.exe"
if defined BASE goto run
call :test "%USERPROFILE%\anaconda3\python.exe"
if defined BASE goto run
call :test "%USERPROFILE%\miniconda3\python.exe"
if defined BASE goto run
for %%V in (313 312 311) do if not defined BASE call :test "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
if defined BASE goto run
for /f "delims=" %%P in ('where.exe python.exe 2^>nul ^| findstr.exe /V /I "WindowsApps"') do if not defined BASE call :test "%%P"
if defined BASE goto run
where.exe py.exe >nul 2>nul
if errorlevel 1 goto missing
for %%V in (3.13 3.12 3.11) do if not defined BASE call :launcher %%V
if not defined BASE goto missing
:run
"%BASE%" tools\launch.py -Open %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" if "%~1"=="" pause
popd
exit /b %RC%
:test
if not exist "%~1" exit /b
"%~1" -I -c "import sys;sys.exit(not ((3,11) <= sys.version_info[:2] <= (3,13) and sys.maxsize > 2**32))" >nul 2>nul
if not errorlevel 1 set "BASE=%~1"
exit /b
:launcher
for /f "delims=" %%P in ('py.exe -%1 -I -c "import sys;print(sys.executable)" 2^>nul') do call :test "%%P"
exit /b
:missing
echo RoadLens-ALPR needs 64-bit Python 3.11, 3.12 or 3.13. See README.md.
if "%~1"=="" pause
popd
exit /b 1
