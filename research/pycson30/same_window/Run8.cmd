@echo off
setlocal
pushd "%~dp0" || exit /b 1
chcp 65001 >nul
py -3 -E -s -B -c "import sys;sys.exit(sys.version_info[:2] < (3,10))" >nul 2>&1
if errorlevel 1 goto fallback
py -3 -E -s -B -X utf8 main.py --repeat8
goto done
:fallback
python -E -s -B -X utf8 main.py --repeat8
:done
pause
popd
endlocal
