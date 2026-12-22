mod telemetry;

use axum::{
    extract::{
        ws::{Message, WebSocket, WebSocketUpgrade},
        Path, State,
    },
    http::{header, StatusCode},
    response::{Html, IntoResponse},
    routing::{get, post},
    Json, Router,
};
use local_ip_address::local_ip;
use qrcode::{render::unicode, QrCode};
use serde::{Deserialize, Serialize};
use std::{net::SocketAddr, process::Command, sync::Arc, time::Duration};
use telemetry::{TelemetryCollector, TelemetrySnapshot};
use tokio::sync::{broadcast, Mutex};
use tower_http::cors::CorsLayer;

const INDEX_HTML: &str = include_str!("../web/index.html");

const MANIFEST_JSON: &str = r#"{
  "name": "Aether Pulse Secondary Display",
  "short_name": "Aether Pulse",
  "display": "fullscreen",
  "orientation": "landscape",
  "background_color": "#0f131a",
  "theme_color": "#0f131a",
  "start_url": "/"
}"#;

#[derive(Clone)]
struct AppState {
    tx: broadcast::Sender<String>,
    collector: Arc<Mutex<TelemetryCollector>>,
    latest: Arc<Mutex<Option<TelemetrySnapshot>>>,
}

#[derive(Deserialize)]
struct RunProcessReq {
    command: String,
    #[serde(default)]
    args: Vec<String>,
}

#[derive(Serialize)]
struct ApiStatus {
    ok: bool,
    message: String,
}

#[tokio::main]
async fn main() {
    let port: u16 = std::env::var("PORT")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(7878);

    let (tx, _rx) = broadcast::channel::<String>(32);
    let collector = Arc::new(Mutex::new(TelemetryCollector::new()));
    let latest = Arc::new(Mutex::new(None));

    let state = AppState {
        tx: tx.clone(),
        collector: collector.clone(),
        latest: latest.clone(),
    };

    // Background telemetry sampler pushing live snapshots to all connected phones
    let bg_state = state.clone();
    tokio::spawn(async move {
        let interval_secs = 1.0_f64;
        let mut ticker = tokio::time::interval(Duration::from_millis(1000));
        loop {
            ticker.tick().await;
            let snapshot = {
                let mut guard = bg_state.collector.lock().await;
                guard.collect(interval_secs)
            };
            if let Ok(json) = serde_json::to_string(&snapshot) {
                let _ = bg_state.tx.send(json);
            }
            let mut latest_guard = bg_state.latest.lock().await;
            *latest_guard = Some(snapshot);
        }
    });

    let app = Router::new()
        .route("/", get(serve_index))
        .route("/manifest.json", get(serve_manifest))
        .route("/ws", get(ws_handler))
        .route("/api/telemetry", get(get_telemetry))
        .route("/api/processes/:pid/kill", post(kill_process))
        .route("/api/processes/run", post(run_process))
        .layer(CorsLayer::permissive())
        .with_state(state);

    let addr = SocketAddr::from(([0, 0, 0, 0], port));
    print_startup_banner(port);

    let listener = tokio::net::TcpListener::bind(addr)
        .await
        .expect("Failed to bind server port");

    axum::serve(listener, app)
        .await
        .expect("Server error");
}

fn print_startup_banner(port: u16) {
    let lan_ip = local_ip()
        .map(|ip| ip.to_string())
        .unwrap_or_else(|_| "127.0.0.1".to_string());
    let phone_url = format!("http://{lan_ip}:{port}");

    println!("\n========================================================");
    println!("  AETHER PULSE — Rust Secondary Display Host");
    println!("========================================================");
    println!("  Local Laptop URL : http://127.0.0.1:{port}");
    println!("  Phone Wi-Fi URL  : {phone_url}");
    println!("  USB (ADB) Mode   : adb reverse tcp:{port} tcp:{port}");
    println!("                     then open http://127.0.0.1:{port} on phone");
    println!("--------------------------------------------------------");

    if let Ok(code) = QrCode::new(phone_url.as_bytes()) {
        let qr = code
            .render::<unicode::Dense1x2>()
            .dark_color(unicode::Dense1x2::Light)
            .light_color(unicode::Dense1x2::Dark)
            .build();
        println!("  Scan on your phone (same Wi-Fi):\n");
        for line in qr.lines() {
            println!("    {line}");
        }
    }
    println!("\n  Press Ctrl+C to stop.\n");
}

async fn serve_index() -> Html<&'static str> {
    Html(INDEX_HTML)
}

async fn serve_manifest() -> impl IntoResponse {
    ([(header::CONTENT_TYPE, "application/manifest+json")], MANIFEST_JSON)
}

async fn get_telemetry(State(state): State<AppState>) -> impl IntoResponse {
    let guard = state.latest.lock().await;
    match &*guard {
        Some(snap) => (StatusCode::OK, Json(snap.clone())).into_response(),
        None => (
            StatusCode::SERVICE_UNAVAILABLE,
            Json(ApiStatus {
                ok: false,
                message: "Telemetry warming up".to_string(),
            }),
        )
            .into_response(),
    }
}

async fn kill_process(
    State(state): State<AppState>,
    Path(pid): Path<u32>,
) -> impl IntoResponse {
    let mut guard = state.collector.lock().await;
    let killed = guard.kill_process(pid);
    if killed {
        (
            StatusCode::OK,
            Json(ApiStatus {
                ok: true,
                message: format!("Ended process PID {pid}"),
            }),
        )
    } else {
        (
            StatusCode::NOT_FOUND,
            Json(ApiStatus {
                ok: false,
                message: format!("Could not end PID {pid} (not found or insufficient privileges)"),
            }),
        )
    }
}

async fn run_process(Json(payload): Json<RunProcessReq>) -> impl IntoResponse {
    let cmd = payload.command.trim();
    if cmd.is_empty() {
        return (
            StatusCode::BAD_REQUEST,
            Json(ApiStatus {
                ok: false,
                message: "Command cannot be empty".to_string(),
            }),
        );
    }

    match Command::new(cmd).args(&payload.args).spawn() {
        Ok(child) => (
            StatusCode::OK,
            Json(ApiStatus {
                ok: true,
                message: format!("Started '{cmd}' (PID {})", child.id()),
            }),
        ),
        Err(err) => (
            StatusCode::BAD_REQUEST,
            Json(ApiStatus {
                ok: false,
                message: format!("Failed to start '{cmd}': {err}"),
            }),
        ),
    }
}

async fn ws_handler(
    ws: WebSocketUpgrade,
    State(state): State<AppState>,
) -> impl IntoResponse {
    ws.on_upgrade(|socket| handle_socket(socket, state))
}

async fn handle_socket(mut socket: WebSocket, state: AppState) {
    // Send latest snapshot immediately on connect
    if let Some(snap) = state.latest.lock().await.clone() {
        if let Ok(json) = serde_json::to_string(&snap) {
            if socket.send(Message::Text(json)).await.is_err() {
                return;
            }
        }
    }

    let mut rx = state.tx.subscribe();
    loop {
        tokio::select! {
            msg = rx.recv() => {
                match msg {
                    Ok(json) => {
                        if socket.send(Message::Text(json)).await.is_err() {
                            break;
                        }
                    }
                    Err(broadcast::error::RecvError::Lagged(_)) => continue,
                    Err(_) => break,
                }
            }
            incoming = socket.recv() => {
                match incoming {
                    Some(Ok(Message::Close(_))) | None => break,
                    Some(Ok(Message::Ping(p))) => {
                        let _ = socket.send(Message::Pong(p)).await;
                    }
                    _ => {}
                }
            }
        }
    }
}
