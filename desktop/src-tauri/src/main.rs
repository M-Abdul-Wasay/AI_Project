#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

#[cfg(target_os = "windows")]
#[tauri::command]
fn set_window_region(
    window: tauri::WebviewWindow,
    layout: String,
) -> Result<(), String> {
    use std::ffi::c_void;

    #[link(name = "user32")]
    extern "system" {
        fn SetWindowRgn(
            hwnd: *mut c_void,
            region: *mut c_void,
            redraw: i32,
        ) -> i32;
    }
    #[link(name = "gdi32")]
    extern "system" {
        fn CreateEllipticRgn(left: i32, top: i32, right: i32, bottom: i32) -> *mut c_void;
        fn CreateRectRgn(left: i32, top: i32, right: i32, bottom: i32) -> *mut c_void;
        fn DeleteObject(object: *mut c_void) -> i32;
    }

    let hwnd = window.hwnd().map_err(|error| error.to_string())?;
    let size = window.inner_size().map_err(|error| error.to_string())?;
    let scale = window.scale_factor().map_err(|error| error.to_string())?;
    let width = i32::try_from(size.width).map_err(|error| error.to_string())?;
    let height = i32::try_from(size.height).map_err(|error| error.to_string())?;
    let panel_width = (420.0 * scale).round() as i32;
    let bubble_size = (54.0 * scale).round() as i32;
    let region = unsafe {
        match layout.as_str() {
            "bubble" => CreateEllipticRgn(
                (width - bubble_size).max(0),
                0,
                width,
                bubble_size.min(height),
            ),
            "panel" => CreateRectRgn((width - panel_width).max(0), 0, width, height),
            "preview" => CreateRectRgn(0, 0, width, height),
            _ => return Err("Unknown Ilm window layout.".to_string()),
        }
    };

    if region.is_null() {
        return Err(std::io::Error::last_os_error().to_string());
    }

    let applied = unsafe { SetWindowRgn(hwnd.0, region, 1) };
    if applied == 0 {
        unsafe {
            DeleteObject(region);
        }
        Err(std::io::Error::last_os_error().to_string())
    } else {
        Ok(())
    }
}

#[cfg(not(target_os = "windows"))]
#[tauri::command]
fn set_window_region(window: tauri::WebviewWindow, layout: String) -> Result<(), String> {
    let scale = window.scale_factor().map_err(|error| error.to_string())?;
    let (logical_width, logical_height) = match layout.as_str() {
        "bubble" => (54, 54),
        "panel" => (420, 600),
        "preview" => (932, 600),
        _ => return Err("Unknown Ilm window layout.".to_string()),
    };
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

fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![set_window_region])
        .run(tauri::generate_context!())
        .expect("error while running Ilm");
}
