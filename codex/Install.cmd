@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "INSTALL=%~dp0install_windows.py"
if not exist "%INSTALL%" goto missing
pushd "%SystemRoot%\System32" || exit /b 1
py.exe -3 -I -B -X utf8 -c "import sys; sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 goto launcher
python.exe -I -B -X utf8 -c "import sys; sys.exit(sys.version_info < (3,9))" >nul 2>&1
if errorlevel 1 goto pythonmissing
python.exe -I -B -X utf8 "%INSTALL%"
goto done
:launcher
py.exe -3 -I -B -X utf8 "%INSTALL%"
:done
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" goto failed
echo Rainbell plugin installation verified.
echo Run Rainbell.exe from this folder for the optional project panel.
pause
exit /b 0
:pythonmissing
popd
echo Python 3.9+ is required. Install Python for Windows and add it to PATH.
goto failed
:missing
echo Please extract the entire ZIP before starting Install.cmd.
:failed
echo Installation did not finish. Check the message above.
pause
exit /b 1
