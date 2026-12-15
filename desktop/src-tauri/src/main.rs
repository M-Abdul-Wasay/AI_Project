#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

/// Window sizes in logical pixels. The window is exactly as big as what it shows (no cutouts, no
/// invisible area): the bubble plus room for its soft shadow, the chat panel, or slide + panel.
fn layout_size(layout: &str) -> Result<(f64, f64), String> {
    match layout {
        "bubble" => Ok((66.0, 66.0)),
        "panel" => Ok((420.0, 600.0)),
        "preview" => Ok((932.0, 600.0)),
        _ => Err("Unknown Ilm window layout.".to_string()),
    }
}

#[cfg(target_os = "windows")]
mod native {
    use std::ffi::c_void;

    #[link(name = "user32")]
    extern "system" {
        pub fn SetWindowPos(
            hwnd: *mut c_void,
            after: *mut c_void,
            x: i32,
            y: i32,
            cx: i32,
            cy: i32,
            flags: u32,
        ) -> i32;
        pub fn ShowWindow(hwnd: *mut c_void, cmd: i32) -> i32;
        pub fn SetWindowRgn(hwnd: *mut c_void, region: *mut c_void, redraw: i32) -> i32;
    }
    #[link(name = "dwmapi")]
    extern "system" {
        pub fn DwmSetWindowAttribute(hwnd: *mut c_void, attribute: u32, value: *const c_void, size: u32) -> i32;
    }

    pub const SWP_NOZORDER: u32 = 0x0004;
    pub const SWP_NOACTIVATE: u32 = 0x0010;
    pub const SWP_NOCOPYBITS: u32 = 0x0100;
    pub const SW_HIDE: i32 = 0;
    pub const SW_SHOWNOACTIVATE: i32 = 4;

    /// Turn off Windows' own fade/zoom when the window is shown or hidden. That animation drew a
    /// snapshot of the whole window: the afterimage in the middle of the screen.
    pub fn disable_transitions(hwnd: *mut c_void) {
        const DWMWA_TRANSITIONS_FORCEDISABLED: u32 = 3;
        let on: i32 = 1;
        unsafe {
            DwmSetWindowAttribute(
                hwnd,
                DWMWA_TRANSITIONS_FORCEDISABLED,
                &on as *const i32 as *const c_void,
                std::mem::size_of::<i32>() as u32,
            );
        }
    }
}

/// Resize the window for a layout, keeping its top-right corner fixed (the widget lives there).
/// When it grows, it is hidden and stays hidden until the page has drawn at the new size and calls
/// reveal_window, so no old, stretched picture is ever shown. Shrinking is done in one step.
#[cfg(target_os = "windows")]
#[tauri::command]
fn set_window_region(window: tauri::WebviewWindow, layout: String) -> Result<(), String> {
    use native::*;
    let (w, h) = layout_size(&layout)?;
    let hwnd = window.hwnd().map_err(|error| error.to_string())?.0;
    let scale = window.scale_factor().map_err(|error| error.to_string())?;
    let (width, height) = ((w * scale).round() as i32, (h * scale).round() as i32);
    let position = window.outer_position().map_err(|error| error.to_string())?;
    let current = window.outer_size().map_err(|error| error.to_string())?;
    let right = position.x + current.width as i32;
    if current.width as i32 == width && current.height as i32 == height {
        return Ok(());
    }
    let growing = width > current.width as i32 || height > current.height as i32;

    disable_transitions(hwnd);
    unsafe {
        SetWindowRgn(hwnd, std::ptr::null_mut(), 0);
        if growing {
            ShowWindow(hwnd, SW_HIDE);
        }
        let ok = SetWindowPos(
            hwnd,
            std::ptr::null_mut(),
            right - width,
            position.y,
            width,
            height,
            SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOCOPYBITS,
        );
        if ok == 0 {
            ShowWindow(hwnd, SW_SHOWNOACTIVATE);
            return Err(std::io::Error::last_os_error().to_string());
        }
    }
    Ok(())
}

/// Show the window again after set_window_region hid it to grow (see above).
#[tauri::command]
fn reveal_window(window: tauri::WebviewWindow) -> Result<(), String> {
    #[cfg(target_os = "windows")]
    {
        let hwnd = window.hwnd().map_err(|error| error.to_string())?.0;
        native::disable_transitions(hwnd);
        unsafe {
            native::ShowWindow(hwnd, native::SW_SHOWNOACTIVATE);
        }
        Ok(())
    }
    #[cfg(not(target_os = "windows"))]
    {
        window.show().map_err(|error| error.to_string())
    }
}

#[cfg(not(target_os = "windows"))]
#[tauri::command]
fn set_window_region(window: tauri::WebviewWindow, layout: String) -> Result<(), String> {
    let scale = window.scale_factor().map_err(|error| error.to_string())?;
    let (logical_width, logical_height) = layout_size(&layout)?;
    let width = (logical_width as f64 * scale).round() as u32;
    let height = (logical_height as f64 * scale).round() as u32;
    let position = window.outer_position().map_err(|error| error.to_string())?;
    let current_size = window.outer_size().map_err(|error| error.to_string())?;
    let left = position.x + current_size.width as i32 - width as i32;

    window
        .set_size(tauri::PhysicalSize::new(width, height))
        .map_err(|error| error.to_string())?;
    window
        .set_position(tauri::PhysicalPosition::new(left, position.y))
        .map_err(|error| error.to_string())
}

// ---------------------------------------------------------------- backend auto-start
// When the app opens and nothing answers on 127.0.0.1:8000, it starts `ilm.py` from the Ilm folder.
// The folder is found via ILM_HOME, then ~/.ilm/home (written by every `py ilm.py` run, so running
// `py ilm.py --setup` once is enough), then the folders above this .exe (dev builds).
// ilm.py gets --parent-pid and shuts itself and the models down when the app closes.

use std::path::{Path, PathBuf};
use std::sync::Mutex;

#[derive(Clone, serde::Serialize)]
struct BackendInfo {
    /// "running" (was already up), "starting", "not_found", "failed"
    state: String,
    root: Option<String>,
    log: Option<String>,
    message: String,
}

struct BackendState(Mutex<BackendInfo>);

fn backend_up() -> bool {
    let addr = std::net::SocketAddr::from(([127, 0, 0, 1], 8000));
    std::net::TcpStream::connect_timeout(&addr, std::time::Duration::from_millis(400)).is_ok()
}

fn home_dir() -> Option<PathBuf> {
    std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).map(PathBuf::from)
}

fn is_ilm_root(path: &Path) -> bool {
    path.join("ilm.py").is_file() && path.join("backend").is_dir()
}

fn find_ilm_root() -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Some(env) = std::env::var_os("ILM_HOME") {
        candidates.push(PathBuf::from(env));
    }
    if let Some(home) = home_dir() {
        if let Ok(text) = std::fs::read_to_string(home.join(".ilm").join("home")) {
            candidates.push(PathBuf::from(text.trim()));
        }
    }
    if let Ok(exe) = std::env::current_exe() {
        candidates.extend(exe.ancestors().skip(1).map(Path::to_path_buf));
    }
    candidates.into_iter().find(|path| is_ilm_root(path))
}

fn python_for(root: &Path) -> PathBuf {
    let venv = if cfg!(windows) {
        root.join(".venv").join("Scripts").join("python.exe")
    } else {
        root.join(".venv").join("bin").join("python")
    };
    if venv.is_file() {
        venv
    } else if cfg!(windows) {
        PathBuf::from("py")
    } else {
        PathBuf::from("python3")
    }
}

fn start_backend() -> BackendInfo {
    if backend_up() {
        return BackendInfo {
            state: "running".into(),
            root: None,
            log: None,
            message: "Ilm's backend is already running.".into(),
        };
    }
    let Some(root) = find_ilm_root() else {
        return BackendInfo {
            state: "not_found".into(),
            root: None,
            log: None,
            message: "Can't find the Ilm folder. Open a terminal in it and run: py ilm.py --setup".into(),
        };
    };
    let logs = root.join("logs");
    let _ = std::fs::create_dir_all(&logs);
    let log_path = logs.join("desktop-backend.log");
    let shown_root = Some(root.display().to_string());
    let shown_log = Some(log_path.display().to_string());
    let failed = |message: String| BackendInfo {
        state: "failed".into(),
        root: shown_root.clone(),
        log: shown_log.clone(),
        message,
    };

    let log = match std::fs::File::create(&log_path) {
        Ok(file) => file,
        Err(error) => return failed(format!("Can't write {}: {error}", log_path.display())),
    };
    let log_err = match log.try_clone() {
        Ok(file) => file,
        Err(error) => return failed(error.to_string()),
    };

    let mut command = std::process::Command::new(python_for(&root));
    command
        .arg(root.join("ilm.py"))
        .args(["--no-browser", "--parent-pid", &std::process::id().to_string()])
        .current_dir(&root)
        .env("PYTHONUNBUFFERED", "1")
        .stdin(std::process::Stdio::null())
        .stdout(log)
        .stderr(log_err);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }

    match command.spawn() {
        Ok(_) => BackendInfo {
            state: "starting".into(),
            root: shown_root.clone(),
            log: shown_log.clone(),
            message: "Starting Ilm's backend and model. This takes up to a minute.".into(),
        },
        Err(error) => failed(format!(
            "Couldn't start Python ({error}). Run once in the Ilm folder: py ilm.py --setup"
        )),
    }
}

#[tauri::command]
fn backend_info(state: tauri::State<BackendState>) -> BackendInfo {
    state.0.lock().map(|info| info.clone()).unwrap_or_else(|poisoned| poisoned.into_inner().clone())
}

fn main() {
    let info = start_backend();
    tauri::Builder::default()
        .manage(BackendState(Mutex::new(info)))
        .setup(|_app| {
            #[cfg(target_os = "windows")]
            {
                use tauri::Manager;
                if let Some(window) = _app.get_webview_window("main") {
                    if let Ok(hwnd) = window.hwnd() {
                        native::disable_transitions(hwnd.0);
                    }
                }
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![set_window_region, reveal_window, backend_info])
        .run(tauri::generate_context!())
        .expect("error while running Ilm");
}
