#include "flutter_window.h"

#include <cmath>
#include <optional>

#include "flutter/generated_plugin_registrant.h"

FlutterWindow::FlutterWindow(const flutter::DartProject& project)
    : project_(project) {}

FlutterWindow::~FlutterWindow() {}

bool FlutterWindow::OnCreate() {
  if (!Win32Window::OnCreate()) {
    return false;
  }

  RECT frame = GetClientArea();

  // The size here must match the window dimensions to avoid unnecessary surface
  // creation / destruction in the startup path.
  flutter_controller_ = std::make_unique<flutter::FlutterViewController>(
      frame.right - frame.left, frame.bottom - frame.top, project_);
  // Ensure that basic setup of the controller was successful.
  if (!flutter_controller_->engine() || !flutter_controller_->view()) {
    return false;
  }
  RegisterPlugins(flutter_controller_->engine());
  SetChildContent(flutter_controller_->view()->GetNativeWindow());

  corner_channel_ =
      std::make_unique<flutter::MethodChannel<flutter::EncodableValue>>(
          flutter_controller_->engine()->messenger(), "ilm/window",
          &flutter::StandardMethodCodec::GetInstance());
  corner_channel_->SetMethodCallHandler(
      [this](const auto& call, auto result) {
        const bool position_top_right =
            call.method_name() == "positionTopRight";
        const bool resize_anchored = call.method_name() == "resizeAnchored";
        if (!position_top_right && !resize_anchored) {
          result->NotImplemented();
          return;
        }

        double requested_width = 0;
        double requested_height = 0;
        if (resize_anchored) {
          const auto* arguments =
              std::get_if<flutter::EncodableMap>(call.arguments());
          if (!arguments) {
            result->Error("invalid_window_size",
                          "A target window size is required.");
            return;
          }
          const auto width_entry =
              arguments->find(flutter::EncodableValue("width"));
          const auto height_entry =
              arguments->find(flutter::EncodableValue("height"));
          const auto* width =
              width_entry == arguments->end()
                  ? nullptr
                  : std::get_if<double>(&width_entry->second);
          const auto* height =
              height_entry == arguments->end()
                  ? nullptr
                  : std::get_if<double>(&height_entry->second);
          if (!width || !height || *width <= 0 || *height <= 0) {
            result->Error("invalid_window_size",
                          "The target window size must be positive.");
            return;
          }
          requested_width = *width;
          requested_height = *height;
        }

        const HWND hwnd = GetHandle();
        RECT bounds{};
        if (!hwnd || !GetWindowRect(hwnd, &bounds)) {
          result->Error("window_bounds_failed",
                        "Could not read the floating window bounds.");
          return;
        }

        const HMONITOR monitor =
            MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST);
        MONITORINFO monitor_info{};
        monitor_info.cbSize = sizeof(monitor_info);
        if (!GetMonitorInfo(monitor, &monitor_info)) {
          result->Error("monitor_bounds_failed",
                        "Could not read the display work area.");
          return;
        }

        const UINT dpi = GetDpiForWindow(hwnd);
        const LONG inset = MulDiv(4, dpi == 0 ? 96 : dpi, 96);
        LONG width = bounds.right - bounds.left;
        LONG height = bounds.bottom - bounds.top;
        LONG left = 0;
        LONG top = 0;
        LONG right_anchor = bounds.right;
        LONG top_anchor = bounds.top;
        UINT flags = SWP_NOACTIVATE;
        const LONG work_width =
            monitor_info.rcWork.right - monitor_info.rcWork.left;
        const LONG work_height =
            monitor_info.rcWork.bottom - monitor_info.rcWork.top;

        if (resize_anchored) {
          const UINT effective_dpi = dpi == 0 ? 96 : dpi;
          width = static_cast<LONG>(
              std::lround(requested_width * effective_dpi / 96.0));
          height = static_cast<LONG>(
              std::lround(requested_height * effective_dpi / 96.0));
        } else {
          right_anchor = monitor_info.rcWork.right - inset;
          top_anchor = monitor_info.rcWork.top + inset;
          flags |= SWP_NOSIZE;
        }

        if (right_anchor > monitor_info.rcWork.right) {
          right_anchor = monitor_info.rcWork.right;
        }
        if (width < work_width &&
            right_anchor - width < monitor_info.rcWork.left) {
          right_anchor = monitor_info.rcWork.left + width;
        }
        left = right_anchor - width;
        top = top_anchor;

        if (width >= work_width) {
          left = monitor_info.rcWork.left;
        }
        if (height >= work_height) {
          top = monitor_info.rcWork.top;
        } else {
          if (top < monitor_info.rcWork.top) top = monitor_info.rcWork.top;
          if (top + height > monitor_info.rcWork.bottom) {
            top = monitor_info.rcWork.bottom - height;
          }
        }

        if (!SetWindowPos(hwnd, HWND_TOP, left, top, width, height, flags)) {
          result->Error("window_position_failed",
                        "Windows could not position the floating window.");
          return;
        }

        RECT actual_bounds{};
        if (!GetWindowRect(hwnd, &actual_bounds)) {
          result->Error("window_bounds_failed",
                        "Could not verify the resized window bounds.");
          return;
        }
        const LONG actual_width =
            actual_bounds.right - actual_bounds.left;
        const LONG actual_height =
            actual_bounds.bottom - actual_bounds.top;
        LONG aligned_left = right_anchor - actual_width;
        LONG aligned_top = top_anchor;
        if (actual_width >= work_width) {
          aligned_left = monitor_info.rcWork.left;
        } else {
          if (aligned_left < monitor_info.rcWork.left) {
            aligned_left = monitor_info.rcWork.left;
          }
          if (aligned_left + actual_width > monitor_info.rcWork.right) {
            aligned_left = monitor_info.rcWork.right - actual_width;
          }
        }
        if (actual_height >= work_height) {
          aligned_top = monitor_info.rcWork.top;
        } else {
          if (aligned_top < monitor_info.rcWork.top) {
            aligned_top = monitor_info.rcWork.top;
          }
          if (aligned_top + actual_height > monitor_info.rcWork.bottom) {
            aligned_top = monitor_info.rcWork.bottom - actual_height;
          }
        }
        if (!SetWindowPos(hwnd, nullptr, aligned_left, aligned_top, 0, 0,
                          SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)) {
          result->Error("window_position_failed",
                        "Windows could not preserve the widget anchor.");
          return;
        }
        result->Success(flutter::EncodableValue(true));
      });

  flutter_controller_->engine()->SetNextFrameCallback([&]() {
    this->Show();
  });

  // Flutter can complete the first frame before the "show window" callback is
  // registered. The following call ensures a frame is pending to ensure the
  // window is shown. It is a no-op if the first frame hasn't completed yet.
  flutter_controller_->ForceRedraw();

  return true;
}

void FlutterWindow::OnDestroy() {
  corner_channel_.reset();
  if (flutter_controller_) {
    flutter_controller_ = nullptr;
  }

  Win32Window::OnDestroy();
}

LRESULT
FlutterWindow::MessageHandler(HWND hwnd, UINT const message,
                              WPARAM const wparam,
                              LPARAM const lparam) noexcept {
  // Give Flutter, including plugins, an opportunity to handle window messages.
  if (flutter_controller_) {
    std::optional<LRESULT> result =
        flutter_controller_->HandleTopLevelWindowProc(hwnd, message, wparam,
                                                      lparam);
    if (result) {
      return *result;
    }
  }

  switch (message) {
    case WM_FONTCHANGE:
      flutter_controller_->engine()->ReloadSystemFonts();
      break;
  }

  return Win32Window::MessageHandler(hwnd, message, wparam, lparam);
}
