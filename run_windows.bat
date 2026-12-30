@echo off
cd /d "%~dp0"
if not exist main.py goto notextracted
if not exist recorder.py goto notextracted
call :findpython
if defined PY goto ready
echo Python 3.13 is needed. Installing it now, please wait...
winget install -e --id Python.Python.3.13 --architecture x64
call :findpython
if defined PY goto ready
py install 3.13
call :findpython
if not defined PY goto nopython
:ready
%PY% --version > run_log.txt 2>&1
echo Installing what the app needs, please wait...
%PY% -m pip install --only-binary=:all: kivy lameenc >> run_log.txt 2>&1 || goto failed
%PY% -m pip install sounddevice >> run_log.txt 2>&1
echo Starting the app...
%PY% main.py >> run_log.txt 2>&1 || goto failed
exit /b 0

:notextracted
echo Extract the whole ZIP first (right click, Extract All), then run this file again.
pause
exit /b 1

:nopython
echo Python 3.13 could not be installed automatically.
echo Get "Windows installer (64-bit)" for Python 3.13 from python.org, then run this file again.
pause
exit /b 1

:findpython
set "PY="
for %%v in (3.13 3.12 3.14) do if not defined PY py -%%v --version >nul 2>&1 && set "PY=py -%%v"
exit /b 0

:failed
echo.
echo It did not run. Send a photo of this window, or the file run_log.txt
echo.
type run_log.txt
pause
exit /b 1
