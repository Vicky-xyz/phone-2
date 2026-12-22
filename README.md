# Aether Pulse — Python & GitHub Pages Phone Secondary Display

Zero-compiler Python host (`FastAPI` + `Uvicorn` + `psutil`) + GitHub Pages static web app. Connects Android phone to laptop over **ADB USB** or **Wi-Fi** as a fullscreen glassmorphism secondary display.

## Quick Start (ADB USB on Windows/Linux/macOS)

1. Install Python 3.9+ and dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Connect phone via USB (USB debugging ON) and run:
   ```bash
   adb reverse tcp:7878 tcp:7878
   python server.py
   ```
   *(Windows shortcut: double-click `start_adb.bat`)*
3. Open `http://127.0.0.1:7878` on phone browser -> landscape -> **Add to Home screen**.

## Wi-Fi Mode
Run `python server.py`, then open `http://<laptop-ip>:7878` on phone (same Wi-Fi). Allow Python in Windows Defender Firewall (Private network).

## GitHub Pages Mode
1. Upload all files to GitHub repo.
2. **Settings -> Pages -> Build and deployment -> Source -> GitHub Actions**.
3. Open `https://<username>.github.io/<repo>/`. To link live laptop stats over HTTPS, tunnel port `7878` (`cloudflared tunnel --url http://127.0.0.1:7878`) and paste `wss://<tunnel-domain>/ws` in **Settings -> Monitor & Layout -> Laptop Host**.
