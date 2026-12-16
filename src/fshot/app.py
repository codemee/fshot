from __future__ import annotations

import ctypes
import os
import sys
import time
import traceback
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import (
    QAbstractNativeEventFilter,
    QEvent,
    QObject,
    QSettings,
    QStandardPaths,
    QTimer,
    QUrl,
    Qt,
    Signal,
)
from PySide6.QtGui import QAction, QCursor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon
from uv_tool_updater import (
    InstallStatus,
    ReleaseInfo,
    UpdateCheck,
    UpdateStatus,
    Updater,
)

from fshot.startup_trace import mark as mark_startup
from fshot.dialogs import MessageDialog
from fshot.capture import CaptureService
from fshot.virtual_screen import VirtualCaptureSession
from fshot.icons import camera_icon, tray_icon
from fshot.hotkeys import HotkeyAction, HotkeyCombination, HotkeyStore, validate_hotkeys
from fshot.i18n import LanguageManager
from fshot.main_window import EditorWindow
from fshot.settings import CaptureMode, CaptureSettings
from fshot.theme import ThemeManager
from fshot.autostart import Autostart
from fshot.updates import GITHUB_RELEASES_URL, GitHubReleaseUpdater, UpdateManager

if sys.platform == "win32":
    import win32con
    import win32gui
else:  # pragma: no cover - platform branch
    win32con = None
    win32gui = None


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


class HotkeyBridge(QObject):
    captureRequested = Signal(CaptureMode)
    repeatRequested = Signal()


def _activate_window(window) -> None:
    window.showNormal()
    window.raise_()
    window.activateWindow()
    QApplication.processEvents()
    if sys.platform == "win32":
        hwnd = int(window.winId())
        try:
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            # Windows can reject foreground activation while another process
            # owns mouse capture, notably during an in-progress drag-and-drop.
            pass
        try:
            is_foreground = win32gui.GetForegroundWindow() == hwnd
        except Exception:
            is_foreground = False
        if is_foreground:
            return
        flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW
        try:
            win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, flags)
            win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, flags)
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            # Showing the editor is sufficient; the delayed activation retry
            # can request focus again after the input transaction settles.
            pass


class WindowsHotkeyFilter(QAbstractNativeEventFilter):
    WM_HOTKEY = 0x0312
    MOD_ALT = 0x0001
    MOD_CONTROL = 0x0002
    MOD_SHIFT = 0x0004
    MOD_NOREPEAT = 0x4000

    def __init__(self, hwnd: int | None, bridge: HotkeyBridge, bindings) -> None:
        super().__init__()
        self.hwnd = hwnd
        self.bridge = bridge
        self.bindings = {
            1001 + index: (combination, mode)
            for index, (mode, combination) in enumerate(bindings.items())
        }
        self.registered_ids: list[int] = []

    def register(self) -> None:
        ctypes.windll.user32.RegisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
        ctypes.windll.user32.UnregisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int]
        for hotkey_id, (combination, _mode) in self.bindings.items():
            modifiers = self.modifiers(combination) | self.MOD_NOREPEAT
            ok = ctypes.windll.user32.RegisterHotKey(
                ctypes.c_void_p(self.hwnd or 0),
                hotkey_id,
                modifiers,
                ord(combination.letter),
            )
            if not ok:
                error = ctypes.WinError()
                self.unregister()
                raise OSError(f"{combination.display()}: {error}") from error
            self.registered_ids.append(hotkey_id)

    def unregister(self) -> None:
        for hotkey_id in self.registered_ids:
            ctypes.windll.user32.UnregisterHotKey(ctypes.c_void_p(self.hwnd or 0), hotkey_id)
        self.registered_ids.clear()

    def nativeEventFilter(self, event_type, message):
        event_name = bytes(event_type).decode(errors="ignore") if not isinstance(event_type, str) else event_type
        if event_name not in {"windows_generic_MSG", "windows_dispatcher_MSG"}:
            return False, 0
        msg = MSG.from_address(int(message))
        if msg.message != self.WM_HOTKEY:
            return False, 0
        binding = self.bindings.get(int(msg.wParam))
        if binding is None:
            return False, 0
        _combination, mode = binding
        if mode == HotkeyAction.REPEAT:
            self.bridge.repeatRequested.emit()
        else:
            self.bridge.captureRequested.emit(mode)
        return True, 0

    @classmethod
    def modifiers(cls, combination: HotkeyCombination) -> int:
        return (
            (cls.MOD_CONTROL if combination.ctrl else 0)
            | (cls.MOD_SHIFT if combination.shift else 0)
            | (cls.MOD_ALT if combination.alt else 0)
        )


class FShotApplication(QObject):
    def __init__(
        self,
        app: QApplication,
        *,
        updater: Updater | None = None,
        update_settings: QSettings | None = None,
        packaged: bool | None = None,
    ) -> None:
        super().__init__()
        self.app = app
        self.app.setApplicationName("FShot")
        self.app.setOrganizationName("FShot")
        # macOS uses the application icon for the Dock, including when run
        # through uv/uvx without an app bundle. A QWidget icon alone is not enough.
        # In the packaged .app the Dock uses the bundle's .icns, constant in every
        # state; overriding it at runtime can change the Dock icon's size.
        if not (sys.platform == "darwin" and getattr(sys, "frozen", False)):
            self.app.setWindowIcon(camera_icon(512 if sys.platform == "darwin" else 64,
                                              macos=sys.platform == "darwin"))
        self.app.setQuitOnLastWindowClosed(False)
        self.packaged = bool(getattr(sys, "frozen", False)) if packaged is None else packaged
        self.update_settings = update_settings if update_settings is not None else QSettings()
        self.updater = updater or self._default_updater()
        self.update_manager = UpdateManager(self.updater, self.update_settings)
        self.update_manager.checkFinished.connect(self._update_check_finished)
        self.update_manager.checkFailed.connect(self._update_check_failed)
        self.update_manager.checkingChanged.connect(self._update_checking_changed)
        self.theme_manager = ThemeManager(self.app)
        self.language_manager = LanguageManager()
        self.capture = CaptureService()
        self.virtual_capture = VirtualCaptureSession()
        if sys.platform == "darwin":
            from fshot.platforms.macos_virtual import VirtualCaptureSession as MacVirtualCaptureSession

            self.virtual_capture = MacVirtualCaptureSession()
        self.window = EditorWindow(self.theme_manager, self.language_manager)
        self.window.screen_mode_validator = self._ensure_virtual_screen
        self.window.screen_mode_released = self._disconnect_virtual_display
        self.hotkey_store = HotkeyStore()
        self.hotkeys = self.hotkey_store.load()
        self.bridge = HotkeyBridge()
        self.bridge.captureRequested.connect(self.capture_mode)
        self.bridge.repeatRequested.connect(self.repeat_capture)
        self.tray = self._build_tray()
        self.language_manager.changed.connect(self._language_changed)
        self._hotkey_handles: list[object] = []
        self._hotkey_error = ""
        self._native_hotkey_filter: WindowsHotkeyFilter | None = None
        self._mac_hotkey_listener = None
        self._capture_in_progress = False
        self.window.configure_hotkeys(self.hotkeys, self._validate_hotkeys, self._apply_hotkeys)
        self._register_hotkeys()

    def _sync_dock_icon(self) -> None:
        if sys.platform != "darwin":
            return
        try:
            from fshot.platforms.macos import set_dock_icon_visible

            set_dock_icon_visible(self.window.isVisible())
        except Exception:  # pragma: no cover - best effort
            pass

    def eventFilter(self, obj, event) -> bool:
        if (sys.platform == "darwin" and obj is self.window
                and event.type() in (QEvent.Type.Show, QEvent.Type.Hide)):
            # Debounce so brief hide/show (e.g. during capture) doesn't flicker.
            self._dock_timer.start()
        return False

    def run(self) -> int:
        if sys.platform == "darwin":
            self._dock_timer = QTimer(self.window)
            self._dock_timer.setSingleShot(True)
            self._dock_timer.setInterval(300)
            self._dock_timer.timeout.connect(self._sync_dock_icon)
            self.window.installEventFilter(self)
        self.tray.show()
        mark_startup("tray_ready")
        QTimer.singleShot(0, lambda: mark_startup("event_loop_ready"))
        if "--startup-probe" in sys.argv:
            QTimer.singleShot(100, self._shutdown)
        self.window.hide()
        self._sync_dock_icon()
        if not self.packaged:
            QTimer.singleShot(0, self._show_pending_update_result)
        QTimer.singleShot(5000, self._start_automatic_update_check)
        if sys.platform == "win32" and not self.window.capture_settings.virtual_screen:
            QTimer.singleShot(8000, self._release_stale_virtual_display)
        if sys.platform in {"win32", "darwin"} and self.window.capture_settings.virtual_screen:
            # Virtual mode is saved, but the display was disconnected on exit: reconnect now so the
            # first capture finds it, and fall back to physical mode if that is impossible.
            QTimer.singleShot(1500, self._reconnect_saved_virtual_mode)
        return self.app.exec()

    def _release_stale_virtual_display(self) -> None:
        """A crash can leave the virtual display connected while the app is in physical mode."""
        import threading

        def work() -> None:
            try:
                from fshot.virtual_screen import displays

                if any(display.is_virtual for display in displays()):
                    from fshot import virtual_display_power as power

                    power.set_connected(False)
            except Exception:
                traceback.print_exc()

        threading.Thread(target=work, daemon=True).start()

    def _default_updater(self):
        if self.packaged:
            return GitHubReleaseUpdater()
        return Updater(
            package_name="fshot",
            command_name="fshot",
            state_dir=Path(
                QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
            )
            / "updates",
        )

    def show_window(self) -> None:
        _activate_window(self.window)
        mark_startup("editor_visible")

    def quit(self) -> None:
        if self.window.confirm_discard_all("quit_unsaved"):
            self._shutdown()

    def _shutdown(self) -> None:
        # Callers already confirmed unsaved changes. QApplication.quit() closes every window,
        # whose closeEvent would ask again, so drop the (saved or discarded) tabs first.
        self.window._discard_all_tabs()
        self._disconnect_virtual_display()
        self._unregister_hotkeys()
        self.tray.hide()
        self.app.quit()

    def capture_mode(self, mode: CaptureMode) -> None:
        if self._capture_in_progress:
            return
        settings = self.window.capture_settings
        if settings.virtual_screen and sys.platform in {"win32", "darwin"}:
            if not self._restore_virtual_display_for_capture():
                return
            try:
                target = self.virtual_capture.active_target() if mode in {CaptureMode.ACTIVE_WINDOW, CaptureMode.REGION} else None
            except Exception as exc:
                self._show_capture_error(exc)
                return
            frozen = None

            def prepare_virtual_selection():
                nonlocal frozen
                if mode == CaptureMode.WINDOW_UNDER_CURSOR:
                    frozen = self.capture.prepare_frozen_selection(mode, CaptureSettings())

            self._start_capture(
                lambda: self.virtual_capture.capture(
                    self.capture, mode, settings, self.language_manager.text, target, frozen,
                ),
                before_event_flush=prepare_virtual_selection,
            )
            return
        frozen_selection = None

        def freeze_before_hotkey_returns() -> None:
            nonlocal frozen_selection
            frozen_selection = self.capture.prepare_frozen_selection(mode, settings)

        self._start_capture(
            lambda: self.capture.capture(mode, settings, frozen_selection),
            before_event_flush=freeze_before_hotkey_returns,
        )

    def repeat_capture(self) -> None:
        if self.window.capture_settings.virtual_screen and sys.platform in {"win32", "darwin"}:
            if not self._restore_virtual_display_for_capture():
                return
            self._start_capture(lambda: self.virtual_capture.repeat(
                self.capture, self.window.capture_settings, self.language_manager.text,
            ))
            return
        self._start_capture(lambda: self.capture.repeat(self.window.capture_settings))

    def _disconnect_virtual_display(self) -> None:
        """Windows: take the virtual display off the desktop so it does not affect normal use.

        Best effort and UAC-free; the driver stays installed and the display is
        reconnected the next time virtual capture needs it.
        """
        if self._capture_in_progress:
            return
        if sys.platform == "darwin":
            try:
                from fshot.platforms.macos_virtual_setup import disconnect_display

                disconnect_display(self.window, self.window.app_settings)
            except Exception:
                traceback.print_exc()
            return
        if sys.platform != "win32":
            return
        try:
            from fshot import virtual_display_power as power

            power.set_connected(False)
        except Exception:
            traceback.print_exc()

    def _restore_virtual_display_for_capture(self, report: bool = True) -> bool:
        """Virtual mode is saved across launches, but the display is disconnected on exit."""
        if sys.platform == "darwin":
            return self._restore_mac_virtual_display(report)
        if sys.platform != "win32":
            return True
        from fshot.virtual_screen import displays

        try:
            if any(display.is_virtual for display in displays()):
                return True
            reconnected = self._reconnect_virtual_display()
        except Exception as exc:
            self._report_restore_error(exc, report)
            return False
        # When capturing, a still-missing display is reported by the capture itself.
        return reconnected or report

    def _reconnect_saved_virtual_mode(self) -> None:
        if self._capture_in_progress or not self.window.capture_settings.virtual_screen:
            return
        self._capture_in_progress = True
        try:
            ok = self._restore_virtual_display_for_capture(report=False)
        finally:
            self._capture_in_progress = False
        if not ok:
            # Keep the saved mode consistent with the system: no display, so use physical mode.
            self.window.screen_mode_action.setChecked(False)
            self.window._set_screen_mode(False)

    def _restore_mac_virtual_display(self, report: bool = True) -> bool:
        """macOS: FShot-4K is disconnected on exit/switch-back; reconnect it for a saved virtual mode."""
        from fshot.platforms.macos_virtual import DISPLAY_KEY, displays
        from fshot.platforms.macos_virtual_setup import DISPLAY_NAME, ensure_display

        try:
            if any(display.name == DISPLAY_NAME for display in displays()):
                return True
            settings = self.window.app_settings
            created = ensure_display(self.window, settings, self.language_manager.text)
            settings.setValue(DISPLAY_KEY, created.identifier)
        except Exception as exc:
            self._report_restore_error(exc, report)
            return False
        return True

    def _report_restore_error(self, error: Exception, report: bool) -> None:
        if report:
            self._show_capture_error(error)
        else:
            traceback.print_exception(error)

    def _reconnect_virtual_display(self) -> bool:
        """Windows: bring a disconnected virtual display back; True once it is on the desktop."""
        from fshot import virtual_display_power as power
        from fshot.virtual_screen import displays

        def present() -> bool:
            return any(display.is_virtual for display in displays())

        if power.set_connected(True) != power.OK:
            return False
        deadline = time.monotonic() + 5
        while not present() and time.monotonic() < deadline:
            time.sleep(0.1)
        return present()

    def _ensure_virtual_screen(self) -> bool:
        if sys.platform == "darwin":
            from fshot.platforms.macos_virtual import choose_display

            if self._capture_in_progress:
                return False
            self._capture_in_progress = True
            try:
                return choose_display(self.window, self.window.app_settings, self.language_manager.text)
            except Exception as exc:
                self._show_capture_error(exc)
                return False
            finally:
                self._capture_in_progress = False
        from fshot.virtual_screen import displays
        from fshot.virtual_display_setup import installed_driver, install_driver, create_4k_display

        if self._capture_in_progress:
            return False
        self._capture_in_progress = True
        try:
            if any(display.is_virtual for display in displays()):
                return True
            if self._reconnect_virtual_display():
                return True
            if not installed_driver():
                answer = MessageDialog.question(
                    self.window, "FShot", self.language_manager.text("virtual_install_question"),
                    MessageDialog.StandardButton.Yes | MessageDialog.StandardButton.No,
                    MessageDialog.StandardButton.No,
                )
                if answer != MessageDialog.StandardButton.Yes:
                    return False
                install_driver(self.window, self.language_manager.text)
            else:
                answer = MessageDialog.question(
                    self.window, "FShot", self.language_manager.text("virtual_create_question"),
                    MessageDialog.StandardButton.Yes | MessageDialog.StandardButton.No,
                    MessageDialog.StandardButton.No,
                )
                if answer != MessageDialog.StandardButton.Yes:
                    return False
            create_4k_display(self.window, self.language_manager.text)
            return True
        except Exception as exc:
            self._show_capture_error(exc)
            return False
        finally:
            self._capture_in_progress = False

    def _start_capture(self, capture, before_event_flush=None) -> None:
        if self._capture_in_progress:
            return
        self._capture_in_progress = True
        self.window.hide()
        if before_event_flush is not None:
            try:
                before_event_flush()
            except Exception as exc:  # pragma: no cover - UI guard
                traceback.print_exc()
                self._show_capture_error(exc)
                self._capture_in_progress = False
                return
        QApplication.processEvents()

        def do_capture() -> None:
            try:
                image = capture()
            except Exception as exc:  # pragma: no cover - UI guard
                traceback.print_exc()
                self._show_capture_error(exc)
                self._capture_in_progress = False
                return
            if image is None:
                self._capture_in_progress = False
                return
            self.window.add_shot(image)
            self.show_window()
            mark_startup("first_capture_ready")
            # Selection completion can post a delayed activation restore after
            # SetForegroundWindow initially succeeds. Reassert the editor once
            # that input transaction has fully settled.
            QTimer.singleShot(200, self.show_window)
            self.window.copy_current()
            self._capture_in_progress = False

        QTimer.singleShot(120, do_capture)

    def _show_capture_error(self, error: Exception) -> None:
        dialog = MessageDialog(self.window)
        dialog.setIcon(MessageDialog.Icon.Warning)
        dialog.setText(self.language_manager.text("capture_failed", error=error))
        ok_button = dialog.addButton(self.language_manager.text("ok"), MessageDialog.ButtonRole.AcceptRole)
        dialog.setDefaultButton(ok_button)
        dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if screen is not None:
            dialog.winId()
            dialog.windowHandle().setScreen(screen)
            dialog.adjustSize()
            dialog.move(screen.availableGeometry().center() - dialog.rect().center())

        def bring_to_front() -> None:
            _activate_window(dialog)
            if sys.platform == "win32":
                try:
                    # Keep the warning above other apps even if Windows rejects
                    # foreground activation while the editor is hidden.
                    win32gui.SetWindowPos(
                        int(dialog.winId()), win32con.HWND_TOPMOST, 0, 0, 0, 0,
                        win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW,
                    )
                except Exception:
                    pass

        QTimer.singleShot(0, bring_to_front)
        dialog.exec()

    def _build_tray(self) -> QSystemTrayIcon:
        tray = QSystemTrayIcon(tray_icon(macos=sys.platform == "darwin"), self.app)
        tray.setToolTip("FShot")
        menu = QMenu(self.window)
        self.tray_menu = menu
        self.check_updates_action = QAction(self.language_manager.text("check_updates"), menu)
        self.check_updates_action.triggered.connect(
            lambda _checked=False: self.update_manager.start_check(manual=True)
        )
        menu.addAction(self.check_updates_action)
        self.automatic_updates_action = QAction(
            self.language_manager.text("automatic_update_checks"), menu
        )
        self.automatic_updates_action.setCheckable(True)
        self.automatic_updates_action.setChecked(self.update_manager.automatic_checks_enabled)
        self.automatic_updates_action.toggled.connect(self._automatic_update_checks_toggled)
        menu.addAction(self.automatic_updates_action)
        self.autostart = Autostart()
        self.autostart_action = QAction(self.language_manager.text("autostart"), menu)
        self.autostart_action.setCheckable(True)
        self.autostart_action.setEnabled(self.autostart.supported)
        try:
            self.autostart_action.setChecked(self.autostart.enabled())
        except OSError:
            self.autostart_action.setEnabled(False)
        self.autostart_action.toggled.connect(self._autostart_toggled)
        menu.addAction(self.autostart_action)
        menu.aboutToShow.connect(self._refresh_autostart)
        menu.addSeparator()
        self.exit_action = QAction(self.language_manager.text("exit"), menu)
        self.exit_action.triggered.connect(self.quit)
        menu.addAction(self.exit_action)
        # Cocoa's attached NSMenu opens on the first mouse-down and prevents
        # reliable DoubleClick delivery. Show it only for an explicit right
        # click on macOS; keep the native tray menu elsewhere.
        if sys.platform != "darwin":
            tray.setContextMenu(menu)
        tray.activated.connect(self._tray_activated)
        return tray

    def _language_changed(self, _mode, _effective) -> None:
        self.check_updates_action.setText(
            self.language_manager.text(
                "checking_updates" if self.update_manager.is_checking else "check_updates"
            )
        )
        self.automatic_updates_action.setText(
            self.language_manager.text("automatic_update_checks")
        )
        self.exit_action.setText(self.language_manager.text("exit"))
        self.autostart_action.setText(self.language_manager.text("autostart"))

    def _refresh_autostart(self) -> None:
        try:
            enabled = self.autostart.enabled()
        except OSError:
            return
        self.autostart_action.blockSignals(True)
        self.autostart_action.setChecked(enabled)
        self.autostart_action.blockSignals(False)

    def _autostart_toggled(self, enabled: bool) -> None:
        try:
            self.autostart.set_enabled(enabled)
        except OSError as exc:
            self._refresh_autostart()
            self.tray.showMessage("FShot", self.language_manager.text("autostart_failed", error=str(exc)),
                                  QSystemTrayIcon.MessageIcon.Warning)

    def _automatic_update_checks_toggled(self, enabled: bool) -> None:
        self.update_manager.set_automatic_checks_enabled(enabled)
        if enabled:
            QTimer.singleShot(0, self._start_automatic_update_check)

    def _start_automatic_update_check(self) -> None:
        self.update_manager.start_check(manual=False)

    def _update_checking_changed(self, checking: bool) -> None:
        self.check_updates_action.setEnabled(not checking)
        self.check_updates_action.setText(
            self.language_manager.text("checking_updates" if checking else "check_updates")
        )

    def _update_check_failed(self, message: str, manual: bool) -> None:
        if manual:
            MessageDialog.warning(
                self.window,
                "FShot",
                self.language_manager.text("update_check_failed", error=message),
            )

    def _update_check_finished(self, check: UpdateCheck, manual: bool) -> None:
        if check.status is UpdateStatus.UPDATE_AVAILABLE and check.release is not None:
            version = str(check.release.version)
            if not manual and self.update_manager.is_version_skipped(version):
                return
            self._offer_update(check)
            return
        if not manual:
            return
        if check.status is UpdateStatus.UP_TO_DATE:
            current = str(check.installed.current_version) if check.installed is not None else ""
            MessageDialog.information(
                self.window,
                "FShot",
                self.language_manager.text("update_up_to_date", version=current),
            )
        elif check.status is UpdateStatus.UNSUPPORTED_INSTALLATION:
            MessageDialog.information(
                self.window,
                "FShot",
                self.language_manager.text("update_unsupported"),
            )
        else:
            MessageDialog.warning(
                self.window,
                "FShot",
                self.language_manager.text(
                    "update_check_failed", error=check.message or check.error_code or "Unknown error"
                ),
            )

    def _offer_update(self, check: UpdateCheck) -> None:
        release = check.release
        if release is None:
            return
        current = str(check.installed.current_version) if check.installed is not None else ""
        latest = str(release.version)
        dialog = MessageDialog(self.window)
        dialog.setIcon(MessageDialog.Icon.Information)
        dialog.setWindowTitle(self.language_manager.text("update_available_title"))
        dialog.setText(
            self.language_manager.text(
                "update_available", current=current, latest=latest
            )
        )
        update_button = dialog.addButton(
            self.language_manager.text("update_download" if self.packaged else "update_now"),
            MessageDialog.ButtonRole.AcceptRole,
        )
        later_button = dialog.addButton(
            self.language_manager.text("update_later"), MessageDialog.ButtonRole.RejectRole
        )
        skip_button = dialog.addButton(
            self.language_manager.text("update_skip"), MessageDialog.ButtonRole.DestructiveRole
        )
        dialog.setDefaultButton(update_button)
        dialog.exec()
        clicked = dialog.clickedButton()
        if clicked is skip_button:
            self.update_manager.skip_version(latest)
        elif clicked is update_button:
            if self.packaged:
                self._open_packaged_release(release)
            else:
                self._install_update(release)
        elif clicked is later_button:
            return

    def _open_packaged_release(self, release: ReleaseInfo) -> None:
        QDesktopServices.openUrl(QUrl(release.release_url or GITHUB_RELEASES_URL))

    def _install_update(self, release: ReleaseInfo) -> None:
        if self._capture_in_progress:
            MessageDialog.information(
                self.window,
                "FShot",
                self.language_manager.text("update_capture_in_progress"),
            )
            return
        if not self.window.confirm_discard_all("update_discard_all"):
            return
        try:
            session = self.updater.prepare_update(
                release,
                restart_args=[],
                restart_on_failure=True,
                wait_timeout=600,
            )
            session.start_helper(host_pid=os.getpid())
        except Exception as exc:
            MessageDialog.warning(
                self.window,
                "FShot",
                self.language_manager.text("update_start_failed", error=exc),
            )
            return
        self._shutdown()

    def _show_pending_update_result(self) -> None:
        try:
            result = self.updater.consume_latest_result()
        except Exception as exc:
            self.tray.showMessage(
                "FShot",
                self.language_manager.text("update_result_invalid", error=exc),
                QSystemTrayIcon.MessageIcon.Warning,
                10000,
            )
            return
        if result is None:
            return
        icon = QSystemTrayIcon.MessageIcon.Information
        if result.status is InstallStatus.SUCCEEDED:
            message = self.language_manager.text(
                "update_result_succeeded",
                version=result.actual_version or result.requested_version or "",
            )
        elif result.status is InstallStatus.NO_CHANGE:
            icon = QSystemTrayIcon.MessageIcon.Warning
            message = self.language_manager.text(
                "update_result_no_change", version=result.actual_version or result.previous_version
            )
        elif result.status is InstallStatus.APP_EXIT_TIMEOUT:
            icon = QSystemTrayIcon.MessageIcon.Warning
            message = self.language_manager.text("update_result_timeout")
        elif result.status is InstallStatus.RESTART_FAILED:
            icon = QSystemTrayIcon.MessageIcon.Warning
            message = self.language_manager.text("update_result_restart_failed")
        else:
            icon = QSystemTrayIcon.MessageIcon.Critical
            message = self.language_manager.text(
                "update_result_failed", error=result.error or "Unknown error"
            )
        self.tray.showMessage("FShot", message, icon, 10000)

    def _tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_window()
        elif sys.platform == "darwin" and reason == QSystemTrayIcon.ActivationReason.Context:
            self.tray_menu.popup(QCursor.pos())

    def _register_hotkeys(self, bindings=None, show_warning: bool = True) -> bool:
        bindings = bindings or self.hotkeys
        self._hotkey_error = ""
        if sys.platform == "win32":
            try:
                self._native_hotkey_filter = WindowsHotkeyFilter(None, self.bridge, bindings)
                self._native_hotkey_filter.register()
                self.app.installNativeEventFilter(self._native_hotkey_filter)
                return True
            except Exception as exc:
                self._native_hotkey_filter = None
                self._hotkey_error = str(exc)
                if show_warning:
                    MessageDialog.warning(self.window, "FShot", f"Native global hotkeys unavailable: {exc}")
                return False

        if sys.platform == "darwin":
            try:
                from fshot.platforms.macos import MacHotkeyListener, accessibility_allowed

                accessibility_allowed(request=True)
                actions = {combination: action for action, combination in bindings.items()}

                def dispatch(combination) -> None:
                    action = actions[combination]
                    if action == HotkeyAction.REPEAT:
                        self.bridge.repeatRequested.emit()
                    else:
                        self.bridge.captureRequested.emit(action)

                self._mac_hotkey_listener = MacHotkeyListener(
                    dispatch,
                    tuple(actions),
                )
                self._mac_hotkey_listener.start()
                return True
            except Exception as exc:
                if show_warning:
                    MessageDialog.warning(self.window, "FShot", f"macOS global hotkeys unavailable: {exc}")
                return False

        try:
            import keyboard
        except Exception as exc:  # pragma: no cover - optional dependency guard
            if show_warning:
                MessageDialog.warning(self.window, "FShot", f"Global hotkeys unavailable: {exc}")
            return False

        for action, combination in bindings.items():
            shortcut = combination.display().lower()
            try:
                if action == HotkeyAction.REPEAT:
                    callback = lambda: self.bridge.repeatRequested.emit()
                else:
                    callback = lambda capture_mode=action: self.bridge.captureRequested.emit(capture_mode)
                handle = keyboard.add_hotkey(shortcut, callback, suppress=True)
                self._hotkey_handles.append(handle)
            except Exception as exc:
                self._unregister_hotkeys()
                if show_warning:
                    MessageDialog.warning(self.window, "FShot", f"Could not register {shortcut}: {exc}")
                return False
        return True

    def _validate_hotkeys(self, bindings) -> tuple[bool, str]:
        problem = validate_hotkeys(bindings)
        if problem:
            return False, self.language_manager.text(f"hotkey_{problem}")
        if sys.platform != "win32" or self._native_hotkey_filter is None:
            return True, ""
        owned = {combination for combination, _mode in self._native_hotkey_filter.bindings.values()}
        registered: list[int] = []
        try:
            for index, combination in enumerate(bindings.values()):
                if combination in owned:
                    continue
                hotkey_id = 2101 + index
                ok = ctypes.windll.user32.RegisterHotKey(
                    ctypes.c_void_p(0),
                    hotkey_id,
                    WindowsHotkeyFilter.modifiers(combination)
                    | WindowsHotkeyFilter.MOD_NOREPEAT,
                    ord(combination.letter),
                )
                if not ok:
                    return False, self.language_manager.text(
                        "hotkey_conflict", shortcut=combination.display()
                    )
                registered.append(hotkey_id)
        finally:
            for hotkey_id in registered:
                ctypes.windll.user32.UnregisterHotKey(ctypes.c_void_p(0), hotkey_id)
        return True, ""

    def _apply_hotkeys(self, bindings) -> tuple[bool, str]:
        valid, message = self._validate_hotkeys(bindings)
        if not valid:
            return valid, message
        previous = self.hotkeys
        self._unregister_hotkeys()
        if not self._register_hotkeys(bindings, show_warning=False):
            detail = self._hotkey_error
            self._register_hotkeys(previous, show_warning=False)
            if detail:
                return False, f"{self.language_manager.text('hotkey_registration_failed')}\n{detail}"
            return False, self.language_manager.text("hotkey_registration_failed")
        self.hotkeys = dict(bindings)
        self.hotkey_store.save(self.hotkeys)
        self.window.configure_hotkeys(self.hotkeys, self._validate_hotkeys, self._apply_hotkeys)
        return True, ""

    def _unregister_hotkeys(self) -> None:
        if self._mac_hotkey_listener is not None:
            self._mac_hotkey_listener.stop()
            self._mac_hotkey_listener = None
        if self._native_hotkey_filter is not None:
            self.app.removeNativeEventFilter(self._native_hotkey_filter)
            self._native_hotkey_filter.unregister()
            self._native_hotkey_filter = None
        try:
            import keyboard
        except Exception:
            return
        for handle in self._hotkey_handles:
            try:
                keyboard.remove_hotkey(handle)
            except Exception:
                pass
        self._hotkey_handles.clear()


def main(*, instance=None) -> int:
    if "--version" in sys.argv:
        from fshot import __version__

        print(f"FShot {__version__}")
        return 0
    if sys.stderr is not None:
        import faulthandler

        try:
            faulthandler.enable(file=sys.stderr, all_threads=True)
        except (OSError, RuntimeError):
            pass
    app = QApplication(sys.argv)
    mark_startup("application_created")
    controller = FShotApplication(app)
    mark_startup("controller_ready")
    if instance is not None:
        def activate_existing() -> None:
            if instance.activation_pending():
                controller.show_window()

        activation_timer = QTimer(app)
        activation_timer.setInterval(100)
        activation_timer.timeout.connect(activate_existing)
        activation_timer.start()
    return controller.run()
