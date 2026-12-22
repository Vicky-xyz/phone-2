# Aether Pulse Android APK + Python Laptop Host

## Get Installable APK (Zero Android Studio Install)
1. Upload this folder to a GitHub repository (`main` branch).
2. Open **Actions** tab -> wait ~90s for **Build Android APK** workflow.
3. Download **AetherPulse-APK** artifact -> unzip -> install `AetherPulse.apk` on Android phone.

## Connect to Laptop (ADB USB)
```bash
cd laptop-host
pip install -r requirements.txt
adb reverse tcp:7878 tcp:7878
python server.py
```
(Windows shortcut: double-click `laptop-host/start_adb.bat`)

Open **Aether Pulse** app on phone — auto-connects to `ws://127.0.0.1:7878/ws` in fullscreen landscape with Wake Lock. For Wi-Fi, set `ws://<laptop-ip>:7878/ws` in **Settings -> Monitor & Layout -> Laptop Host**.
