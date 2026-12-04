# Cross-Platform Notes

[繁體中文](cross-platform.md) | [English](cross-platform.en.md)

Most FShot UI code uses reusable PySide6 components. Capture, global shortcuts, cursor extraction, window selection, permissions, and some clipboard behavior remain platform-specific.

Themes are shared through `ThemeManager` and Qt system color hints. Language is shared through `LanguageManager`; macOS prioritizes `AppleLanguages`, while other platforms use the Qt locale. Tab close buttons follow platform placement and use FShot's high-contrast icon. Windows places the dirty marker left of the title.

Tab labels explicitly disable platform-default elision. On Windows and macOS, overflowing tabs show scroll arrows at opposite ends of the tab row and a tab dropdown on the right. All three arrows use thin chevrons. Verify control visibility and dropdown selection after adding or closing tabs and resizing the window, including unobscured first/last tabs and disabled buttons at scroll limits.

About opens from the title-bar icon's system menu on Windows and the native application menu through Qt's AboutRole on macOS. On a Mac, verify FShot → About FShot, availability while the editor is hidden, and language changes. Both platforms share version and GPL-3.0-or-later license information.

Image drag/drop and paste use Qt `QMimeData`, `QUrl`, and clipboard APIs. On macOS, verify Finder local-file URLs, HEIC/HEIF decoder availability, and source-file write access in sandboxed builds.

## Current Platform State

### Windows

The editor uses a custom toolbar title bar on Windows; other platforms retain native title bars. Verify dragging empty space, double-click maximize/restore, eight resize directions, maximized content within the work area, minimize-to-tray, unsaved confirmation on close, the icon's system menu, Windows 11 Snap Layouts on Maximize, and mixed-DPI or negative-coordinate monitors. The settings “…” stays immediately left of Minimize; narrow windows move whole tool groups into separate horizontal rows in the “>>” popup.

- Global shortcuts use `RegisterHotKey` and consume `WM_HOTKEY`.
- The toolbar keyboard icon configures the four capture shortcuts and the repeat action; Windows probes `RegisterHotKey` conflicts before applying them.
- Repeat Previous Capture defaults to <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Q</kbd>, is configurable, and preserves the previous region or selected window/control target.
- Full-screen/region capture uses `mss` with Pillow `ImageGrab` fallback.
- Region and window/control selection freeze the virtual desktop before showing the selector, preserving transient menus that disappear on focus loss.
- Focused windows and selected top-level windows use DWM extended frame bounds to exclude invisible resize frames; controls inside a window retain their UI Automation bounds.
- Window/control selection prefers UI Automation with HWND fallback.
- The snapshot also saves transient windows and UI Automation menu-control bounds from the foreground thread. FShot then sends `WM_CANCELMODE` to close the live popup; selection prefers the saved controls, so menus in the frozen image remain selectable. The full-screen selector receives and consumes mouse input itself. For ordinary windows it lazily builds and caches a UI Automation target map for the HWND under the pointer, eliminating the input-transparent overlay, off-screen mouse catcher, and global mouse grab.
- Real cursor images are converted from Win32 handles best-effort.
- Tray, editor, clipboard, save, crop, and drawing workflows are implemented.

The Windows virtual capture path uses its own driver provisioning and input proxy. The delayed active-window preview requires a physical monitor for the mirror and an active virtual monitor for the target. Its frame worker prefers DXGI and falls back to `mss` if DXGI initialization fails. Verify clicking, dragging, scrolling, keyboard focus, native menu/popup inclusion, and full-resolution output. Cancellation, focus loss, target closure, display removal, and input failure must restore window placement and cursor position and release the mouse hook. Compare responsiveness and monitor selection across DPI settings, equal-sized monitors, and elevated apps; custom-drawn menus require separate acceptance. Full-screen capture must always capture the cursor's current monitor directly, and region capture selects native pixels from a frozen preview.

All Windows virtual captures that move a window share a configurable repaint buffer (default 1.5 seconds; Windows monitor-button dropdown range 0–10000 ms, saved across restarts) before countdown, preview, or capture; full-screen capture adds no buffer. Verify Q-Dir's inset retry when an invisible frame crosses an adjacent display. For maximized Chrome/Claude windows, check that content fills the destination dimensions and that restoring the window afterward retains its original normal size. Repeat capture, cancellation, and failure must also preserve placement. Verify custom repaint intervals and 0 ms across modes without changing the capture countdown. System-DPI bitmap scaling can remain blurry regardless of wait time, while slow renderers may need additional capture delay. These changes are confined to the Windows backend.

### macOS

The editor toolbar extends into the native title bar, retaining traffic-light buttons, resizing, and fullscreen behavior. `platforms/macos_titlebar.py` runs only with the Cocoa backend; other platforms and offscreen tests retain ordinary chrome. Verify alignment in light/dark themes, resizing and HiDPI; dragging and double-clicking empty space; tool clicks without window dragging; narrow-window overflow; and removal/restoration of the left inset across native fullscreen transitions.

- Quartz event taps consume <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>A</kbd>, <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>R</kbd>, <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>F</kbd>, <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>W</kbd>.
- The shortcut listener supports user-configured <kbd>Ctrl</kbd>/<kbd>Shift</kbd>/<kbd>Option</kbd> plus <kbd>A</kbd>–<kbd>Z</kbd> combinations, persisted with `QSettings`.
- Screen Recording permission is checked/requested.
- Accessibility `AXFocusedWindow` is preferred; Core Graphics window fallback avoids transient browser popups.
- Accessibility hit testing finds the smallest valid element under the pointer and clamps results to the owning window.
- Current `NSCursor` image, hotspot, and position are included best-effort.
- Shared Qt tray, editor, clipboard, and save workflows are used.
- The application-level Dock icon is an Apple-template squircle with the camera on it. Packaged App icons generate the `.icns` from the same artwork and are not overridden at runtime, so the Dock icon size does not change with run state; menu-bar artwork retains its existing size and is a monochrome template image (macOS tints it for light/dark menu bars). While no window is visible the app switches to Accessory activation policy so the Dock shows no icon; it returns to Regular when a window is shown (300 ms debounce to avoid flicker during capture). On macOS, fullscreen capture takes only the monitor under the cursor; region selection creates one overlay per display (a macOS window cannot span displays), activates the app first, and raises overlays to screen-saver level so they cover an auto-hidden Dock.

First launch requests Accessibility permission; first capture requests Screen Recording permission. For a DMG installation, enable both permissions for `FShot.app` under **System Settings → Privacy & Security → Accessibility / Screen Recording**. When running through `uv`/`uvx`, the entries usually belong to Terminal, iTerm2, Warp, or the IDE host that launched the command. After changing access, fully quit and reopen FShot or that host app. Without Accessibility permission, global shortcuts and control selection may be unavailable, while window hit testing falls back best-effort.

### Linux

Linux is not currently a primary target. X11 and Wayland differ substantially in global shortcuts, capture permissions, and window discovery.

## Platform Boundaries

- Global hotkeys currently live in `app.py`; a future `hotkeys.py` could expose per-platform backends.
- Capture orchestration currently lives in `capture.py`; future work can split shared flow from `platforms/windows.py` and `platforms/macos.py`.
- Window/control selection uses UI Automation on Windows and Accessibility on macOS.
- Cursor backends should return equivalent image, hotspot, and screen-position data.
- macOS permission checks must remain explicit; Windows currently has no centralized permission flow.

## macOS Implementation Layout

- `platforms/macos.py`: permissions, Core Graphics/Accessibility window queries, cursor, and shortcuts.
- `capture.py`: shared capture flow and platform delegation.
- `app.py`: Windows native filter, macOS event tap, and fallback lifecycle.

## Automatic Updates

- Automatic installation is available only for `uv tool install fshot`; `uvx`, source checkouts, and ordinary virtual environments are conservatively reported as unsupported.
- Frozen Windows EXE and macOS App builds check the latest GitHub Release daily. When a new version is available they open the download page for manual verification and replacement; they never overwrite an unsigned app automatically.
- Windows uses a hidden Windows PowerShell helper, while macOS/Linux use a detached `/bin/sh` helper. The helper only waits for FShot to exit normally; it cancels on timeout and never force-terminates the app.
- uv performs the actual version-qualified `uv tool upgrade`; FShot never mutates the tool environment directly.
- The current capture must finish first, and unsaved tabs require confirmation. After restart, FShot verifies the installed package metadata and reports the actual result.

## Packaged Applications

- Releases provide a Windows x64 folder ZIP and an Apple Silicon arm64 DMG only. Intel Macs are not supported.
- Neither platform receives a trusted publisher signature. Windows can show SmartScreen, while macOS requires a Gatekeeper Open Anyway approval; see the platform installation guides.
- The macOS DMG contains `FShot.app` and an Applications shortcut. Without Developer ID signing or notarization, replacement builds can require another Gatekeeper approval and renewed Screen Recording or Accessibility permissions.

## Manual Acceptance Checklist

Check the zoom in/out, Fit to window, and percentage controls on the right of the status bar at narrow widths, different DPI settings, and in both themes. The percentage panel opens above the status bar. Windows uses Ctrl+0 to fit and Ctrl+Alt+0 for 100%; macOS uses ⌘+0 and ⌘+Option+0. Ctrl+1–9 (⌘+1–9 on macOS) still selects tabs, and the left side continues showing image dimensions.

- Shortcuts trigger capture and are not forwarded to the focused application.
- The shortcut panel opens with the active values; **Use defaults** changes only the pending panel values, OK applies and persists them, and Cancel leaves the active settings unchanged.
- On macOS, custom <kbd>Ctrl</kbd>/<kbd>Shift</kbd>/<kbd>Option</kbd> plus letter combinations trigger the intended capture mode and remain configured after restart.
- Immediate and delayed capture behave consistently: Windows region and window/control selection freeze the desktop after the countdown, while other modes resolve the target before counting down and capturing the live image.
- Full-screen, region, focused-window, and selected window/control capture work.
- After a successful capture, the FShot editor is restored and requests foreground activation. If the foreground lock or an unfinished drag-and-drop operation rejects `SetForegroundWindow`, the error is treated as a best-effort activation failure and cannot abort capture; a brief topmost/not-topmost Z-order raise remains the fallback. FShot checks and reasserts the editor foreground state 200ms after capture completes.
- Browser transient URLs/tooltips are not mistaken for the focused window.
- <kbd>Escape</kbd> cancels delayed countdowns and region/window selection.
- Include Cursor captures the current real pointer.
- New captures appear at the editor's top-left.
- Clipboard content pastes into common applications.
- PNG/JPG save works.
- Dropped images open under their original name, start clean, and save edits back to the source.
- Saved tabs rename their source file inline with Windows/Linux <kbd>F2</kbd>, macOS <kbd>Return</kbd>, or a double-click; existing files are not overwritten and the extension is preserved.
- Pasted images and pasted file-manager images create new timestamp-named tabs.
- A 90° clockwise rotation swaps image dimensions; horizontal/vertical flips reflect content along the selected axis; proportional downscaling accepts only 1–99%. Each operation is undoable, and save/copy uses the transformed image.
- Pixel measurement shows live horizontal and vertical deltas while dragging, remains based on source-image pixels at every zoom level, and does not modify exported images.
- Minimize/hide, tray double-click, and tray Exit work.

Start at login uses the current user Run registry value on Windows and `~/Library/LaunchAgents/io.github.codemee.fshot.plist` on macOS, taking effect at the next login. Verify enabling, disabling, checked state after restarting, paths containing spaces, and permission errors. macOS login startup requires device verification.

Split panes use shared Qt QDrag/QSplitter APIs. On Windows and macOS, verify the drag threshold, left/right/bottom previews, center merging, moving between panes, drag cancellation, nested divider ratios, independent tab overflow lists, light/dark themes and DPI scaling, and unsaved confirmation across panes.

Windows releases use an onedir ZIP; macOS retains App/DMG. Validate startup after full extraction, paths containing spaces, unrelated working directories, capture, and update links. Reconfigure Start at login and shortcuts after moving the folder. Distinguish application-reported startup readiness from OS painting completion.
