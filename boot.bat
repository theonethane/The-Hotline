@echo off
setlocal

set SCRIPT_DIR=C:\python
set SCRIPT_NAME=narutobot.py
set PYTHON_EXEC=C:\python\python.exe

set LOGDIR=%SCRIPT_DIR%
set LOGFILE=%LOGDIR%\narutobot.log
set LOGTEMP=%LOGDIR%\narutobot_temp.log

REM Ensure the log directory exists
if not exist "%LOGDIR%" (
    mkdir "%LOGDIR%"
    echo Created log directory: %LOGDIR%
) else (
    echo Log directory already exists: %LOGDIR%
)

REM Log the start time
echo Script started at %date% %time% >> %LOGFILE%
echo Script started at %date% %time%

REM Check if Python process is running
tasklist /FI "IMAGENAME eq python.exe" 2>NUL | find /I /N "python.exe">NUL
if "%ERRORLEVEL%"=="0" (
    echo Bot is already running. Exiting... >> %LOGFILE%
    echo Bot is already running. Exiting...
    exit /B
) else (
    echo No existing Python process found. >> %LOGFILE%
    echo No existing Python process found.
    echo Starting bot at %date% %time% >> %LOGFILE%
    echo Starting bot at %date% %time%
    "%PYTHON_EXEC%" "%SCRIPT_DIR%\%SCRIPT_NAME%" >> %LOGTEMP% 2>&1
    echo Bot started. >> %LOGFILE%
    type %LOGTEMP% >> %LOGFILE%
    del %LOGTEMP%
)

REM Add a delay before restarting the check
timeout /t 2
goto start

endlocal