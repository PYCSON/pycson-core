@echo off
setlocal
pushd "%~dp0" || exit /b 1
chcp 65001 >nul
set "mode="
if /I "%~1"=="--public" set "mode=--public"
echo PYCSON 3.16.1 - Use the desktop window. Never paste keys into this console.
py -3 -E -s -B -c "import sys, tkinter;sys.exit(sys.version_info[:2] < (3,10))" >nul 2>&1
if not errorlevel 1 (
  py -3 -E -s -B -X utf8 panel316.py %mode%
  goto done
)
python -E -s -B -c "import sys, tkinter;sys.exit(sys.version_info[:2] < (3,10))" >nul 2>&1
if not errorlevel 1 (
  python -E -s -B -X utf8 panel316.py %mode%
  goto done
)
echo Python 3.10+ with Tk is required. Read README3161.txt.
pause
popd
exit /b 1
:done
if errorlevel 1 (
  echo Application closed unexpectedly. See README3161.txt.
  pause
  popd
  exit /b 1
)
popd
exit /b 0
