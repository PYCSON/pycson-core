@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
chcp 65001 >nul
echo PYCSON 3.14.10 - Use the separate window. Do NOT paste a key here.
py -3 -E -s -c "import sys, tkinter;sys.exit(sys.version_info[:2] < (3,10))" >nul 2>&1
if not errorlevel 1 (
  py -3 -E -s -X utf8 window314.py --repair
  goto done
)
python -E -s -c "import sys, tkinter;sys.exit(sys.version_info[:2] < (3,10))" >nul 2>&1
if not errorlevel 1 (
  python -E -s -X utf8 window314.py --repair
  goto done
)
echo Python 3.10+ with Tk unavailable. Open README31410.txt for manual instructions.
pause
exit /b 1
:done
if errorlevel 1 (
  echo Cannot open the app. Use README31410.txt for manual instructions.
  pause
)
