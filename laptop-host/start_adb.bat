@echo off
echo Setting up ADB USB reverse tunnel on port 7878...
adb devices
adb reverse tcp:7878 tcp:7878
adb shell am start -n com.aetherpulse.app/.MainActivity >nul 2>&1
echo Opening Laptop Control Panel at http://127.0.0.1:7878/control ...
start "" http://127.0.0.1:7878/control
python server.py
pause
