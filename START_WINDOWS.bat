@echo off
setlocal
cd /d "%~dp0"
echo ============================================
echo   SOVIET-OS // INSTALL AND START
 echo ============================================
where py >nul 2>nul
if not errorlevel 1 (
    py -m pip install -r requirements.txt
    if errorlevel 1 goto install_failed
    py main.py
    if errorlevel 1 goto run_failed
    goto done
)
python -m pip install -r requirements.txt
if errorlevel 1 goto install_failed
python main.py
if errorlevel 1 goto run_failed
goto done

:install_failed
echo.
echo Could not install requirements. Check your internet connection and Python pip.
pause
exit /b 1

:run_failed
echo.
echo FakeOS did not start. Read the error message above.
pause
exit /b 1

:done
pause
