# Aether Pulse — GitHub Pages & Rust Phone Secondary Display

Run directly on **GitHub Pages** (`https://<your-username>.github.io/<repo>/`) as a fullscreen glassmorphic clock & hardware monitor web app on your phone—and optionally connect it to the included **Rust laptop host** for real-time CPU, RAM, Swap, Disk, Network, Thermal, and Process telemetry.

## 1. Run Directly on GitHub Web (GitHub Pages)

1. Create a new repository on GitHub and upload all files from this folder (keeping `index.html` and `manifest.json` at the root).
2. Open your repository **Settings → Pages**.
3. Under **Build and deployment**, select **Deploy from a branch** → branch `main` → `/ (root)` and click **Save** (or select **GitHub Actions** to use the included `.github/workflows/pages.yml`).
4. Open `https://<your-username>.github.io/<repo>/` on your phone in landscape mode and tap **Add to Home Screen** for fullscreen mode with Screen Wake Lock.

## 2. Optional: Connect Your Laptop's Live Hardware (Rust Host)

To stream real laptop CPU, RAM, Disk, Network, and Processes to the phone UI:

```bash
cargo run --release
```

### Pairing Options
- **Local Wi-Fi (Direct)**: Scan the QR code printed in your terminal (`http://<laptop-ip>:7878`) on your phone—no tunnel needed.
- **USB Cable (Zero-Latency Android ADB)**:
  ```bash
  adb reverse tcp:7878 tcp:7878
  ```
  Then open `http://127.0.0.1:7878` on your phone.
- **From HTTPS GitHub Pages (`github.io`)**: Because GitHub Pages is served over `https://`, browsers require a secure `wss://` WebSocket to reach your laptop. Run a quick tunnel (e.g., `cloudflared tunnel --url http://127.0.0.1:7878`), then paste the `wss://<your-tunnel-domain>/ws` URL into **Settings → Monitor & Layout → Laptop Host URL** inside the app and click **Connect**.

## Repository Layout

```text
aether-pulse-rust/
├── index.html                    # Main GitHub Pages & Rust-embedded Glassmorphism UI
├── manifest.json                 # Fullscreen landscape PWA manifest
├── .github/workflows/pages.yml   # GitHub Pages auto-deploy workflow
├── Cargo.toml                    # Rust companion host manifest
├── src/
│   ├── main.rs                   # Axum HTTP/WebSocket host + LAN QR pairing
│   └── telemetry.rs              # Real-time sysinfo CPU/RAM/Disk/Network/Process collector
├── .gitignore
├── LICENSE
└── README.md
```

## License

MIT
