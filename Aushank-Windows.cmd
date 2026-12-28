@echo off
rem Windows: double click. In a terminal the same words as launch.py: Aushank-Windows.cmd live
rem Without Python 3.10 to 3.14 it gets one for Aushank alone, into the folder .aushank. programs\Aushank-Windows.exe does the same as this file.
setlocal
cd /d "%~dp0"
if not exist "launch.py" (
  echo The files of Aushank are not here. Right click the ZIP, choose "Extract all", and start from the new folder.
  goto end
)
set "BASE=%AUSHANK_HOME%"
if not defined BASE set "BASE=%CD%\.aushank"
set "PY="
call :own
for %%V in (3.13 3.12 3.14 3.11 3.10) do if not defined PY call :try py -%%V
if not defined PY call :try python
if not defined PY call :try python3
if defined PY goto run

set "UV=0.14.0"
set "FILE=uv-x86_64-pc-windows-msvc.zip"
set "SUM=4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f"
if /i "%PROCESSOR_ARCHITECTURE%"=="ARM64" set "FILE=uv-aarch64-pc-windows-msvc.zip"
if /i "%PROCESSOR_ARCHITECTURE%"=="ARM64" set "SUM=8499027486706f43a068b484e8ff22cc2eafe84d9207da46de848832544ff404"
set "FROM=https://github.com/astral-sh/uv/releases/download/%UV%/%FILE%"
echo This computer has no Python 3.10 to 3.14. Aushank gets one for itself, once:
echo   1. the program uv %UV% from %FROM%
echo   2. with it Python 3.12, from github.com
echo   Both go to "%BASE%" and nowhere else. No administrator is needed.
if not exist "%BASE%\uv-%UV%" mkdir "%BASE%\uv-%UV%"
if not exist "%BASE%\uv-%UV%" echo This folder cannot be written. Copy Aushank to your Documents and start it there.& goto end
if exist "%BASE%\uv-%UV%\uv.exe" goto python
echo Fetching uv ...
curl.exe -fsSL -o "%BASE%\%FILE%" "%FROM%" 2>nul || powershell -NoProfile -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; $ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing $env:FROM -OutFile (Join-Path $env:BASE $env:FILE)"
if not exist "%BASE%\%FILE%" echo uv could not be fetched. Is this computer online?& goto byhand
certutil -hashfile "%BASE%\%FILE%" SHA256 | findstr /i "%SUM%" >nul
if errorlevel 1 echo The file of uv is not the one we expect, or could not be compared. Nothing was run.& del "%BASE%\%FILE%"& goto byhand
tar.exe -xf "%BASE%\%FILE%" -C "%BASE%\uv-%UV%" 2>nul || powershell -NoProfile -Command "Expand-Archive -Force (Join-Path $env:BASE $env:FILE) (Join-Path $env:BASE ('uv-' + $env:UV))"
del "%BASE%\%FILE%"
:python
echo Installing Python 3.12 ...
set "UV_NO_CONFIG=1"
set "UV_CACHE_DIR=%BASE%\uv-cache"
set "UV_PYTHON_INSTALL_DIR=%BASE%\python"
set "UV_PYTHON_INSTALL_MIRROR=https://github.com/astral-sh/python-build-standalone/releases/download"
set "UV_PYTHON_INSTALL_REGISTRY=0"
"%BASE%\uv-%UV%\uv.exe" --quiet python install --no-bin 3.12
rem The second try takes the certificates of this computer, for networks of companies.
if errorlevel 1 set "UV_SYSTEM_CERTS=true"
if errorlevel 1 "%BASE%\uv-%UV%\uv.exe" --quiet python install --no-bin 3.12
if exist "%BASE%\uv-cache" rmdir /s /q "%BASE%\uv-cache"
call :own
if defined PY goto run
echo Python could not be installed. Is this computer online?
:byhand
echo Or get Python 3.13, 64 bit, from https://www.python.org/downloads/ . No administrator is needed. Then double click this file again.
goto end

:run
%PY% launch.py %*
goto end

rem The Python that an earlier start put here.
:own
for /f "delims=" %%D in ('dir /b /ad "%BASE%\python\cpython-3.12*" 2^>nul') do if not defined PY call :try "%BASE%\python\%%D\python.exe"
goto :eof

rem Does this command run a Python that fits? The entry of the Microsoft Store has the name, but runs nothing.
:try
%* -c "import sys, venv, ensurepip; sys.exit(not ((3, 10) <= sys.version_info[:2] <= (3, 14)))" >nul 2>nul
if errorlevel 1 goto :eof
if "%ERRORLEVEL%"=="0" set PY=%*
goto :eof

:end
echo.
if not defined AUSHANK_NO_PAUSE pause
