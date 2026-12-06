#include <flutter/dart_project.h>
#include <flutter/flutter_view_controller.h>
#include <flutter_windows.h>
#include <windows.h>

#include "flutter_window.h"
#include "utils.h"

int APIENTRY wWinMain(_In_ HINSTANCE instance, _In_opt_ HINSTANCE prev,
                      _In_ wchar_t *command_line, _In_ int show_command) {
  // Attach to console when present (e.g., 'flutter run') or create a
  // new console when running with a debugger.
  if (!::AttachConsole(ATTACH_PARENT_PROCESS) && ::IsDebuggerPresent()) {
    CreateAndAttachConsole();
  }

  // Initialize COM, so that it is available for use in the library and/or
  // plugins.
  ::CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);

  flutter::DartProject project(L"data");

  std::vector<std::string> command_line_arguments =
      GetCommandLineArguments();

  project.set_dart_entrypoint_arguments(std::move(command_line_arguments));

  FlutterWindow window(project);
  constexpr int kInitialWindowSize = 78;
  constexpr int kWindowInset = 4;
  Win32Window::Point origin(0, 0);
  Win32Window::Size size(kInitialWindowSize, kInitialWindowSize);
  if (!window.Create(L"app", origin, size)) {
    return EXIT_FAILURE;
  }

  const HMONITOR primary_monitor =
      MonitorFromPoint(POINT{0, 0}, MONITOR_DEFAULTTOPRIMARY);
  MONITORINFO primary_info{};
  primary_info.cbSize = sizeof(primary_info);
  if (GetMonitorInfo(primary_monitor, &primary_info)) {
    const UINT dpi = FlutterDesktopGetDpiForMonitor(primary_monitor);
    const int inset = MulDiv(kWindowInset, dpi, 96);
    const int window_size = MulDiv(kInitialWindowSize, dpi, 96);
    SetWindowPos(window.GetHandle(), HWND_TOP,
                 primary_info.rcWork.right - window_size - inset,
                 primary_info.rcWork.top + inset, 0, 0,
                 SWP_NOSIZE | SWP_NOACTIVATE);
  }

  window.SetQuitOnClose(true);

  ::MSG msg;
  while (::GetMessage(&msg, nullptr, 0, 0)) {
    ::TranslateMessage(&msg);
    ::DispatchMessage(&msg);
  }

  ::CoUninitialize();
  return EXIT_SUCCESS;
}
