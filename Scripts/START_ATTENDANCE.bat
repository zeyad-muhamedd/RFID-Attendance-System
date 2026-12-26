@echo off
setlocal
title RFID Student Attendance
cd /d "%~dp0" || goto folder_error
set "PORT=COM3"
echo Starting RFID Student Attendance...
echo A new attendance session will start when connected.
echo.
python -c "import sys; sys.exit(0)" >nul 2>&1
if errorlevel 1 goto try_py
python -u "%~dp0..\Python\attendance.py" --port "%PORT%"
set "RESULT=%ERRORLEVEL%"
goto finish

:try_py
py -3 -c "import sys; sys.exit(0)" >nul 2>&1
if errorlevel 1 goto missing_python
py -3 -u "%~dp0..\Python\attendance.py" --port "%PORT%"
set "RESULT=%ERRORLEVEL%"
goto finish

:missing_python
echo Python was not found. Install Python or add it to PATH.
set "RESULT=1"
goto finish

:folder_error
echo Could not open the project folder.
set "RESULT=1"
goto finish

:finish
if not "%RESULT%"=="0" (
    echo.
    echo Startup or attendance failed. Check the error above.
    pause
)
exit /b %RESULT%
