@echo off
echo Setting up ADB USB reverse tunnel on port 7878...
adb devices
adb reverse tcp:7878 tcp:7878
echo Starting Aether Pulse Python Host...
python server.py
pause
