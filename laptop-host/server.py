import asyncio
import json
import os
import platform
import socket
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import psutil
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

ROOT_DIR = Path(__file__).resolve().parent
INDEX_HTML = ROOT_DIR / "index.html"
CONTROL_HTML = ROOT_DIR / "control.html"
MANIFEST_JSON = ROOT_DIR / "manifest.json"
CONFIG_JSON = ROOT_DIR / "config.json"
PORT = int(os.environ.get("PORT", "7878"))

DEFAULT_CONFIG: Dict[str, Any] = {
    "theme": "twilight",
    "is24h": True,
    "showSeconds": True,
    "showAnalog": False,
    "refreshMs": 1000,
    "custom": {
        "customAccent": "",
        "blur": 10,
        "opacity": 15,
        "depth": 10,
        "radius": 18,
        "uiScale": 85,
        "clockModel": "flip",
        "clockFont": "mono",
        "clockScale": 100,
        "tempUnit": "C",
        "ambientMesh": True,
        "reduceMotion": False,
        "wallpaperData": "",
        "wallpaperDim": 35,
        "wallpaperBlur": 0,
    },
}

app = FastAPI(title="Aether Pulse Laptop Host & Control Panel")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class RunProcessReq(BaseModel):
    command: str
    args: List[str] = []


class CommandReq(BaseModel):
    action: str
    slide: Optional[int] = None


def load_config() -> Dict[str, Any]:
    if CONFIG_JSON.exists():
        try:
            saved = json.loads(CONFIG_JSON.read_text(encoding="utf-8"))
            merged = json.loads(json.dumps(DEFAULT_CONFIG))
            for k, v in saved.items():
                if k == "custom" and isinstance(v, dict):
                    merged["custom"].update(v)
                else:
                    merged[k] = v
            return merged
        except Exception:
            pass
    return json.loads(json.dumps(DEFAULT_CONFIG))


def save_config(cfg: Dict[str, Any]) -> None:
    CONFIG_JSON.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


current_config: Dict[str, Any] = load_config()


class TelemetryCollector:
    def __init__(self) -> None:
        psutil.cpu_percent(interval=None)
        self._last_net = psutil.net_io_counters()
        self._last_net_ts = time.monotonic()
        self._hostname = socket.gethostname()
        self._cpu_model = self._detect_cpu_model()
        self._fallback_gpu = self._detect_gpu_model()

    def _detect_cpu_model(self) -> str:
        sys_name = platform.system()
        if sys_name == "Windows":
            try:
                import winreg
                with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
                ) as k:
                    val, _ = winreg.QueryValueEx(k, "ProcessorNameString")
                    if val and str(val).strip():
                        return " ".join(str(val).split())
            except Exception:
                pass
        elif sys_name == "Linux":
            try:
                with open("/proc/cpuinfo", "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        if line.lower().startswith("model name"):
                            return line.split(":", 1)[1].strip()
            except Exception:
                pass
        elif sys_name == "Darwin":
            try:
                out = subprocess.check_output(
                    ["sysctl", "-n", "machdep.cpu.brand_string"], text=True, timeout=1
                ).strip()
                if out:
                    return out
            except Exception:
                pass
        name = (platform.processor() or "").strip()
        return name if name else f"{platform.machine() or 'System'} Processor"

    def _detect_gpu_model(self) -> str:
        sys_name = platform.system()
        if sys_name == "Windows":
            try:
                out = subprocess.check_output(
                    ["wmic", "path", "win32_VideoController", "get", "Name"],
                    stderr=subprocess.DEVNULL,
                    text=True,
                    timeout=1.5,
                )
                names = [
                    l.strip()
                    for l in out.splitlines()
                    if l.strip() and l.strip().lower() != "name"
                ]
                if names:
                    return names[0]
            except Exception:
                pass
        elif sys_name == "Linux":
            try:
                out = subprocess.check_output(
                    ["lspci"], stderr=subprocess.DEVNULL, text=True, timeout=1.5
                )
                for line in out.splitlines():
                    if "VGA" in line or "3D controller" in line:
                        return line.split(":", 2)[-1].strip()
            except Exception:
                pass
        return "Integrated Graphics"

    def _detect_net_iface(self) -> str:
        try:
            stats = psutil.net_if_stats()
            for name, st in stats.items():
                low = name.lower()
                if st.isup and not any(
                    x in low for x in ("loopback", "lo", "vethernet", "virtual", "bluetooth")
                ):
                    return name[:24]
        except Exception:
            pass
        return "Network"

    def _read_nvidia_smi(self) -> Optional[Dict[str, Any]]:
        try:
            out = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=name,utilization.gpu,temperature.gpu,power.draw,memory.used,memory.total",
                    "--format=csv,noheader,nounits",
                ],
                stderr=subprocess.DEVNULL,
                timeout=0.5,
                text=True,
            ).strip()
            if not out:
                return None
            parts = [p.strip() for p in out.splitlines()[0].split(",")]
            if len(parts) < 6:
                return None
            return {
                "model": parts[0],
                "usage": float(parts[1]),
                "temp": float(parts[2]),
                "watts": int(round(float(parts[3]))),
                "vram_used_gb": round(float(parts[4]) / 1024.0, 1),
                "vram_total_gb": round(float(parts[5]) / 1024.0, 1),
            }
        except Exception:
            return None

    def collect(self) -> Dict[str, Any]:
        cpu_usage = round(float(psutil.cpu_percent(interval=None)), 1)
        freq = psutil.cpu_freq()
        cpu_freq_ghz = round((freq.current / 1000.0), 2) if freq and freq.current else 3.2

        cpu_temp = None
        nvme_temp = None
        if hasattr(psutil, "sensors_temperatures"):
            try:
                temps = psutil.sensors_temperatures() or {}
                for group, entries in temps.items():
                    g = group.lower()
                    for e in entries:
                        t = e.current
                        if not t or t <= 0 or t > 130:
                            continue
                        lbl = (e.label or "").lower()
                        if cpu_temp is None and any(
                            k in g or k in lbl for k in ("cpu", "core", "tctl", "package")
                        ):
                            cpu_temp = float(t)
                        if nvme_temp is None and any(
                            k in g or k in lbl for k in ("nvme", "ssd", "composite")
                        ):
                            nvme_temp = float(t)
            except Exception:
                pass

        cpu_temp_c = round(cpu_temp if cpu_temp is not None else 44.0 + (cpu_usage / 100.0) * 40.0)
        cpu_hotspot_c = round(cpu_temp_c + 9.0 + (cpu_usage / 100.0) * 6.0)
        cpu_watts = int(round(22.0 + (cpu_usage / 100.0) * 95.0))

        nv = self._read_nvidia_smi()
        if nv:
            gpu_model = nv["model"]
            gpu_usage = round(nv["usage"], 1)
            gpu_temp_c = round(nv["temp"])
            gpu_watts = nv["watts"]
            vram_used_gb = nv["vram_used_gb"]
            vram_total_gb = nv["vram_total_gb"]
        else:
            gpu_model = self._fallback_gpu
            gpu_usage = round(max(2.0, min(100.0, cpu_usage * 0.45)), 1)
            gpu_temp_c = round(42.0 + (gpu_usage / 100.0) * 34.0)
            gpu_watts = int(round(12.0 + (gpu_usage / 100.0) * 45.0))
            vram_used_gb = round(0.8 + (gpu_usage / 100.0) * 2.4, 1)
            vram_total_gb = 4.0
        gpu_hotspot_c = round(gpu_temp_c + 10.0 + (gpu_usage / 100.0) * 7.0)

        to_gb = 1024.0 ** 3
        vm = psutil.virtual_memory()
        sm = psutil.swap_memory()
        ram_used_gb = round(vm.used / to_gb, 1)
        ram_total_gb = round(max(1.0, vm.total / to_gb), 1)
        swap_used_gb = round(sm.used / to_gb, 1)
        swap_total_gb = round(sm.total / to_gb, 1)

        ram_temp_c = round(32.0 + (vm.percent / 100.0) * 16.0)
        vrm_hotspot_c = round(42.0 + ((cpu_usage + gpu_usage) / 200.0) * 34.0)
        nvme_temp_c = round(nvme_temp if nvme_temp is not None else 41.0)
        nvme_hotspot_c = round(nvme_temp_c + 9.0)

        drives = []
        seen_mounts = set()
        for part in psutil.disk_partitions(all=False):
            if part.mountpoint in seen_mounts:
                continue
            seen_mounts.add(part.mountpoint)
            try:
                usage = psutil.disk_usage(part.mountpoint)
                if usage.total <= 0:
                    continue
                lbl = (
                    part.mountpoint[:2]
                    if len(part.mountpoint) >= 2 and part.mountpoint[1] == ":"
                    else part.mountpoint
                )
                drives.append(
                    {
                        "label": lbl,
                        "used_pct": int(round(usage.percent)),
                        "used_gb": round(usage.used / to_gb, 1),
                        "total_gb": round(usage.total / to_gb, 1),
                    }
                )
                if len(drives) >= 3:
                    break
            except Exception:
                continue
        if not drives:
            drives.append({"label": "/", "used_pct": 45, "used_gb": 225.0, "total_gb": 500.0})

        now = time.monotonic()
        dt = max(0.1, now - self._last_net_ts)
        cur_net = psutil.net_io_counters()
        rx_delta = max(0, cur_net.bytes_recv - self._last_net.bytes_recv)
        tx_delta = max(0, cur_net.bytes_sent - self._last_net.bytes_sent)
        self._last_net = cur_net
        self._last_net_ts = now
        net_down_mbs = round((rx_delta / dt) / (1024.0 ** 2), 1)
        net_up_kbs = round((tx_delta / dt) / 1024.0)

        cpus = max(1, psutil.cpu_count(logical=True) or 1)
        procs = []
        for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info", "status"]):
            try:
                info = p.info
                mem_mb = int(
                    (info["memory_info"].rss if info.get("memory_info") else 0) / (1024 * 1024)
                )
                p_cpu = round(float(info.get("cpu_percent") or 0.0) / cpus, 1)
                procs.append(
                    {
                        "pid": int(info["pid"]),
                        "name": str(info.get("name") or "process")[:28],
                        "cpu": p_cpu,
                        "ram_mb": mem_mb,
                        "status": str(info.get("status") or "Running").capitalize(),
                    }
                )
            except Exception:
                continue
        procs.sort(key=lambda x: x["cpu"], reverse=True)
        procs = procs[:10]

        return {
            "type": "telemetry",
            "hostname": self._hostname,
            "net_iface": self._detect_net_iface(),
            "cpu_model": self._cpu_model,
            "cpu_usage": cpu_usage,
            "cpu_freq_ghz": cpu_freq_ghz,
            "cpu_temp_c": cpu_temp_c,
            "cpu_hotspot_c": cpu_hotspot_c,
            "cpu_watts": cpu_watts,
            "gpu_model": gpu_model,
            "gpu_usage": gpu_usage,
            "gpu_temp_c": gpu_temp_c,
            "gpu_hotspot_c": gpu_hotspot_c,
            "gpu_watts": gpu_watts,
            "vram_used_gb": vram_used_gb,
            "vram_total_gb": vram_total_gb,
            "ram_used_gb": ram_used_gb,
            "ram_total_gb": ram_total_gb,
            "swap_used_gb": swap_used_gb,
            "swap_total_gb": swap_total_gb,
            "ram_temp_c": ram_temp_c,
            "vrm_hotspot_c": vrm_hotspot_c,
            "nvme_temp_c": nvme_temp_c,
            "nvme_hotspot_c": nvme_hotspot_c,
            "drives": drives,
            "net_down_mbs": net_down_mbs,
            "net_up_kbs": net_up_kbs,
            "uptime_sec": int(max(0, time.time() - psutil.boot_time())),
            "processes": procs,
        }


collector = TelemetryCollector()
clients: set[WebSocket] = set()
latest_snapshot: Optional[Dict[str, Any]] = None


async def broadcast_json(obj: Dict[str, Any]) -> None:
    payload = json.dumps(obj)
    dead = []
    for ws in list(clients):
        try:
            await ws.send_text(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        clients.discard(ws)


async def broadcast_loop() -> None:
    global latest_snapshot
    while True:
        snap = await asyncio.to_thread(collector.collect)
        latest_snapshot = snap
        await broadcast_json(snap)
        await asyncio.sleep(1.0)


@app.on_event("startup")
async def on_startup() -> None:
    asyncio.create_task(broadcast_loop())


@app.get("/")
async def serve_index():
    return FileResponse(INDEX_HTML, media_type="text/html")


@app.get("/control")
async def serve_control():
    return FileResponse(CONTROL_HTML, media_type="text/html")


@app.get("/manifest.json")
async def serve_manifest():
    return FileResponse(MANIFEST_JSON, media_type="application/manifest+json")


@app.get("/api/config")
async def api_get_config():
    return current_config


@app.post("/api/config")
async def api_set_config(payload: Dict[str, Any]):
    global current_config
    for k, v in payload.items():
        if k == "custom" and isinstance(v, dict):
            current_config.setdefault("custom", {}).update(v)
        else:
            current_config[k] = v
    save_config(current_config)
    await broadcast_json({"type": "config", "config": current_config})
    return {"ok": True, "config": current_config}


@app.post("/api/command")
async def api_command(req: CommandReq):
    await broadcast_json({"type": "command", "action": req.action, "slide": req.slide})
    return {"ok": True}


@app.get("/api/adb/status")
async def api_adb_status():
    try:
        out = subprocess.check_output(
            ["adb", "devices"], stderr=subprocess.STDOUT, text=True, timeout=2.5
        )
        devices = []
        for line in out.splitlines()[1:]:
            parts = line.strip().split()
            if len(parts) >= 2:
                devices.append({"serial": parts[0], "state": parts[1]})
        return {
            "ok": True,
            "adb_available": True,
            "devices": devices,
            "connected_clients": len(clients),
        }
    except Exception as exc:
        return {
            "ok": False,
            "adb_available": False,
            "devices": [],
            "connected_clients": len(clients),
            "error": str(exc),
        }


@app.post("/api/adb/connect")
async def api_adb_connect():
    results = []
    try:
        r1 = subprocess.run(
            ["adb", "reverse", f"tcp:{PORT}", f"tcp:{PORT}"],
            capture_output=True,
            text=True,
            timeout=4,
        )
        results.append(r1.stdout.strip() or r1.stderr.strip() or f"reverse tcp:{PORT} ok")
        r2 = subprocess.run(
            ["adb", "shell", "am", "start", "-n", "com.aetherpulse.app/.MainActivity"],
            capture_output=True,
            text=True,
            timeout=4,
        )
        results.append(r2.stdout.strip() or r2.stderr.strip() or "launched app")
        return {"ok": r1.returncode == 0, "log": " | ".join([x for x in results if x])}
    except Exception as exc:
        return JSONResponse({"ok": False, "log": str(exc)}, status_code=400)


@app.get("/api/telemetry")
async def api_telemetry():
    if latest_snapshot is None:
        return JSONResponse({"ok": False, "message": "Telemetry warming up"}, status_code=503)
    return latest_snapshot


@app.post("/api/processes/{pid}/kill")
async def api_kill_process(pid: int):
    try:
        proc = psutil.Process(pid)
        name = proc.name()
        proc.terminate()
        return {"ok": True, "message": f"Ended {name} (PID {pid})"}
    except Exception as exc:
        return JSONResponse({"ok": False, "message": f"Failed to end PID {pid}: {exc}"}, status_code=400)


@app.post("/api/processes/run")
async def api_run_process(req: RunProcessReq):
    cmd = req.command.strip()
    if not cmd:
        return JSONResponse({"ok": False, "message": "Command cannot be empty"}, status_code=400)
    try:
        proc = subprocess.Popen([cmd, *req.args])
        return {"ok": True, "message": f"Started '{cmd}' (PID {proc.pid})"}
    except Exception as exc:
        return JSONResponse({"ok": False, "message": f"Failed to start '{cmd}': {exc}"}, status_code=400)


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    clients.add(ws)
    try:
        await ws.send_text(json.dumps({"type": "config", "config": current_config}))
        if latest_snapshot is not None:
            await ws.send_text(json.dumps(latest_snapshot))
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        clients.discard(ws)


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


if __name__ == "__main__":
    lan_ip = get_lan_ip()
    print("\n========================================================")
    print("  AETHER PULSE — Laptop Control Panel & ADB Host")
    print("========================================================")
    print(f"  Laptop Control Panel : http://127.0.0.1:{PORT}/control")
    print(f"  Phone Panel (USB)    : http://127.0.0.1:{PORT}/?panel=1")
    print(f"  Phone Wi-Fi URL      : http://{lan_ip}:{PORT}/?panel=1")
    print(f"  ADB USB Command      : adb reverse tcp:{PORT} tcp:{PORT}")
    print("========================================================\n")
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="warning")
