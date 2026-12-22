# Aether Pulse — Rust Phone Secondary Display

Turn any Android or iOS phone into a wireless (Wi-Fi) or zero-latency wired (USB/ADB) **landscape secondary screen** for your laptop—featuring a frosted-glass Hype4 Glassmorphism UI, 3D Flip Clock, live CPU/GPU/Memory/Network telemetry, Thermal & Hotspot monitoring, and remote Process Run/End controls.

## Features

- **Single-Binary Rust Host**: Built with `axum`, `tokio`, and `sysinfo`. The entire web dashboard is embedded inside the compiled Rust binary (`include_str!`), with zero external CDN dependencies.
- **Instant QR Code Pairing**: Starts on port `7878`, detects your laptop's LAN IP, and prints a scannable QR code in the terminal.
- **Wired USB Mode (Android ADB)**: Supports zero-latency USB cable streaming via `adb reverse`.
- **Fullscreen PWA + Screen Wake Lock**: Tap **Add to Home Screen** on your phone browser for a true fullscreen landscape display that stays awake.
- **Live Hardware Telemetry & Process Control**:
  - Real-time CPU %, model name, clock speed, temperature & hotspots
  - Real-time RAM, Swap, and storage drive usage (`C:`, `D:`, `E:` / mount points)
  - Real-time Network download/upload throughput and system uptime
  - Live top processes with remote **Run** (`POST /api/processes/run`) and **End** (`POST /api/processes/:pid/kill`)
- **Full UI Customization**:
  - Themes: **Twilight (Default)**, **Warm Stone (Light)**, **Cool Slate (Light)**, **Charcoal Onyx (Dark)**
  - Live Glassmorphism controls (**Blur Value**, **Refraction**, **Depth**, **Corner Radius**)
  - Custom Wallpaper Preview, Drag-to-Crop & Blur Studio
  - Modular Widgets with workspace capacity meter & out-of-space alerts

## Quick Start

### 1. Prerequisites
Install Rust via [rustup.rs](https://rustup.rs/).

### 2. Run on Your Laptop
```bash
cargo run --release
```
(Optionally set a custom port: `PORT=8080 cargo run --release`)

### 3. Connect Your Phone (Wi-Fi)
1. Ensure your phone and laptop are on the **same Wi-Fi network**.
2. Scan the **QR code** printed in your laptop terminal (or open the displayed `http://<laptop-ip>:7878` URL in Chrome/Safari).
3. Rotate your phone to **landscape** and tap **Add to Home Screen** for fullscreen mode.

> **Windows Firewall Note**: On first launch, Windows Defender Firewall may prompt you to allow `aether-pulse.exe` on Private Networks—click **Allow access**.

### 4. Connect Your Phone via USB (Zero-Latency Android ADB)
If you don't want to use Wi-Fi:
1. Enable **USB Debugging** on your Android phone and plug it into your laptop.
2. Run:
   ```bash
   adb reverse tcp:7878 tcp:7878
   ```
3. Open `http://127.0.0.1:7878` on your phone's browser.

## HTTP & WebSocket API

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/` | `GET` | Serves the embedded glassmorphism dashboard UI |
| `/manifest.json` | `GET` | Fullscreen landscape PWA manifest |
| `/ws` | `GET` (WS) | 1 Hz live JSON telemetry stream |
| `/api/telemetry` | `GET` | Latest hardware telemetry snapshot |
| `/api/processes/run` | `POST` | Launch a process (`{"command": "notepad", "args": []}`) |
| `/api/processes/:pid/kill` | `POST` | Terminate a running process by PID |

## Project Structure

```text
aether-pulse-rust/
├── Cargo.toml          # Rust dependencies & release optimizations
├── src/
│   ├── main.rs         # Axum HTTP/WebSocket host + LAN QR code banner
│   └── telemetry.rs    # Live sysinfo CPU, RAM, Disk, Network & Process collector
├── web/
│   └── index.html      # Embedded zero-dependency glassmorphism phone UI
├── .gitignore
├── LICENSE
└── README.md
```

## License

MIT
