use std::io::{Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::PathBuf;
use std::sync::Mutex;
use std::thread;
use std::time::Duration;

use tauri::{Manager, RunEvent};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

const API_HOST: &str = "127.0.0.1";
const API_PORT: u16 = 8000;

struct BackendState {
    child: Mutex<Option<CommandChild>>,
}

fn health_check(port: u16) -> bool {
    let address = SocketAddr::from(([127, 0, 0, 1], port));
    let Ok(mut stream) = TcpStream::connect_timeout(&address, Duration::from_millis(300)) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(300)));
    let _ = stream.set_write_timeout(Some(Duration::from_millis(300)));
    if stream
        .write_all(b"GET /api/health HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        .is_err()
    {
        return false;
    }
    let mut response = [0_u8; 128];
    let Ok(bytes_read) = stream.read(&mut response) else {
        return false;
    };
    let response_text = String::from_utf8_lossy(&response[..bytes_read]);
    response_text.starts_with("HTTP/1.1 200") || response_text.starts_with("HTTP/1.0 200")
}

fn find_media_tool(name: &str) -> Option<PathBuf> {
    let candidates = [
        PathBuf::from(format!("/opt/homebrew/bin/{name}")),
        PathBuf::from(format!("/opt/homebrew/opt/ffmpeg/bin/{name}")),
        PathBuf::from(format!("/usr/local/bin/{name}")),
        PathBuf::from(format!("/usr/local/opt/ffmpeg/bin/{name}")),
    ];
    candidates.into_iter().find(|path| path.is_file())
}

fn stop_backend(state: &BackendState) {
    if let Ok(mut child_slot) = state.child.lock() {
        if let Some(mut child) = child_slot.take() {
            let _ = child.kill();
        }
    }
}

pub fn run() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .setup(|app| {
            if health_check(API_PORT) {
                // Reuse a running Villian local API if the developer already started it.
                app.manage(BackendState {
                    child: Mutex::new(None),
                });
                return Ok(());
            }

            TcpListener::bind((API_HOST, API_PORT)).map_err(|error| {
                std::io::Error::new(
                    error.kind(),
                    format!("Villian cannot start: local port {API_PORT} is already occupied."),
                )
            })?;

            let existing_path = std::env::var("PATH").unwrap_or_default();
            let child_path = format!(
                "/opt/homebrew/bin:/opt/homebrew/opt/ffmpeg/bin:/usr/local/bin:/usr/local/opt/ffmpeg/bin:/usr/bin:/bin:/usr/sbin:/sbin:{existing_path}"
            );
            let mut command = app
                .shell()
                .sidecar("villian-api")?
                .args(["--host", API_HOST, "--port", "8000"])
                .env("PATH", child_path);

            if let Some(ffmpeg) = find_media_tool("ffmpeg") {
                command = command.env("VILLIAN_FFMPEG_PATH", ffmpeg.to_string_lossy().to_string());
            }
            if let Some(ffprobe) = find_media_tool("ffprobe") {
                command = command.env("VILLIAN_FFPROBE_PATH", ffprobe.to_string_lossy().to_string());
            }

            let (mut events, mut child) = command.spawn()?;
            let mut ready = false;
            for _ in 0..450 {
                if health_check(API_PORT) {
                    ready = true;
                    break;
                }
                thread::sleep(Duration::from_millis(100));
            }
            if !ready {
                let _ = child.kill();
                return Err(std::io::Error::new(
                    std::io::ErrorKind::TimedOut,
                    "Villian local API did not become healthy within 45 seconds.",
                )
                .into());
            }

            tauri::async_runtime::spawn(async move {
                while let Some(event) = events.recv().await {
                    match event {
                        CommandEvent::Stdout(line) => {
                            eprintln!("[villian-api] {}", String::from_utf8_lossy(&line).trim());
                        }
                        CommandEvent::Stderr(line) => {
                            eprintln!("[villian-api] {}", String::from_utf8_lossy(&line).trim());
                        }
                        _ => {}
                    }
                }
            });

            app.manage(BackendState {
                child: Mutex::new(Some(child)),
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .unwrap_or_else(|error| {
            eprintln!("Failed to initialize Villian desktop: {error}");
            std::process::exit(1);
        });

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            let state = app_handle.state::<BackendState>();
            stop_backend(&state);
        }
    });
}
