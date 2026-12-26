@echo off
setlocal
set "RFID_PROJECT_DIR=%~dp0"
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $root=$env:RFID_PROJECT_DIR; $desktop=[Environment]::GetFolderPath('DesktopDirectory'); $shell=New-Object -ComObject WScript.Shell; $shortcut=$shell.CreateShortcut((Join-Path $desktop 'RFID In Out.lnk')); $shortcut.TargetPath=(Join-Path $root 'START_ATTENDANCE.bat'); $shortcut.WorkingDirectory=$root; $shortcut.IconLocation=(Join-Path $root '..\Assets\RFID.ico')+',0'; $shortcut.Description='Start a fresh RFID attendance session'; $shortcut.Save()"
if errorlevel 1 (
    echo Could not create the desktop shortcut. You can still double-click START_ATTENDANCE.bat.
    pause
    exit /b 1
)
echo RFID Student Attendance icon created on your Desktop.
echo Keep the project folder in its current location.
pause
