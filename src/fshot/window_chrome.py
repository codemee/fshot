"""Windows toolbar title bar, retaining the native resize frame and Snap Layouts."""
from __future__ import annotations

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QWidget

from fshot.theme import ThemeMode


class CaptionButton(QToolButton):
    def __init__(self, kind, window):
        super().__init__()
        self.kind = kind
        self.editor = window
        self.native_hover = False
        self.setObjectName(f"caption_{kind}")
        self.setFixedSize(46, 42)
        self.setStyleSheet("padding: 0; border: 0; border-radius: 0; background: transparent;")
        self.clicked.connect(self.activate)

    def activate(self):
        if self.kind == "close":
            self.editor.close()
        elif self.kind == "minimize":
            self.editor.showMinimized()
        else:
            self.editor.showNormal() if self.editor.isMaximized() else self.editor.showMaximized()

    def paintEvent(self, event):
        painter = QPainter(self)
        hover = self.underMouse() or self.native_hover
        if hover:
            color = "#c42b1c" if self.kind == "close" else (
                "#45404e" if self.editor.theme_manager.effective_mode == ThemeMode.DARK else "#e5e5e5")
            painter.fillRect(self.rect(), QColor(color))
        ink = QColor("white") if hover and self.kind == "close" else self.palette().color(QPalette.ColorRole.WindowText)
        painter.setPen(QPen(ink, 1))
        painter.translate(self.width() / 2, self.height() / 2)
        if self.kind == "close":
            painter.drawLine(QPointF(-5, -5), QPointF(5, 5))
            painter.drawLine(QPointF(5, -5), QPointF(-5, 5))
        elif self.kind == "minimize":
            painter.drawLine(QPointF(-5, 0), QPointF(5, 0))
        elif self.editor.isMaximized():
            back = QPainterPath(QPointF(-3, -3))
            for point in ((-3, -5), (5, -5), (5, 3), (3, 3)):
                back.lineTo(QPointF(*point))
            painter.drawPath(back)
            painter.drawRect(QRectF(-5, -3, 8, 8))
        else:
            painter.drawRect(QRectF(-5, -5, 10, 10))


class WindowsChrome(QWidget):
    def __init__(self, window, toolbar, settings_button):
        super().__init__(window)
        self.editor = window
        self.setFixedHeight(42)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 0, 0, 0)
        layout.setSpacing(0)
        self.logo = QToolButton()
        self.logo.setObjectName("titlebarIcon")
        self.logo.setFixedSize(32, 32)
        from PySide6.QtCore import QSize
        self.logo.setIconSize(QSize(24, 24))
        self.logo.setIcon(window.windowIcon())
        self.logo.setStyleSheet("padding: 0; border: 0; background: transparent;")
        self.logo.clicked.connect(self.system_menu)
        layout.addWidget(self.logo)
        layout.addWidget(toolbar, 1)
        layout.addWidget(settings_button)
        self.buttons = {kind: CaptionButton(kind, window) for kind in ("minimize", "maximize", "close")}
        for button in self.buttons.values():
            layout.addWidget(button)
        self.timer = QTimer(self)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self.refresh_hover)
        self.pressed = False

    def retranslate(self):
        for kind, button in self.buttons.items():
            key = "restore" if kind == "maximize" and self.editor.isMaximized() else kind
            text = self.editor._tr(f"window_{key}")
            button.setToolTip(text)
            button.setAccessibleName(text)
            button.update()
        self.logo.setAccessibleName("FShot")

    def refresh_hover(self):
        button = self.buttons["maximize"]
        button.native_hover = button.rect().contains(button.mapFromGlobal(QCursor.pos()))
        button.update()
        if not button.native_hover:
            self.timer.stop()

    def system_menu(self):
        import win32con
        import win32gui
        hwnd = int(self.editor.winId())
        self.editor._update_system_menu()
        pos = self.logo.mapToGlobal(QPoint(0, self.height() - 5))
        command = win32gui.TrackPopupMenu(win32gui.GetSystemMenu(hwnd, False),
                                         win32con.TPM_RETURNCMD | win32con.TPM_RIGHTBUTTON,
                                         pos.x(), pos.y(), 0, hwnd, None)
        if command:
            win32gui.PostMessage(hwnd, win32con.WM_SYSCOMMAND, command, 0)

    def native_event(self, msg):
        import win32con as c
        import win32gui as g
        hwnd = int(msg.hWnd)
        if not hasattr(self, "user32"):
            self.user32 = ctypes.WinDLL("user32", use_last_error=True)
            self.user32.IsZoomed.argtypes = [wintypes.HWND]
            self.user32.IsZoomed.restype = wintypes.BOOL
            self.user32.GetDpiForWindow.argtypes = [wintypes.HWND]
            self.user32.GetDpiForWindow.restype = wintypes.UINT
        maximized = self.user32.IsZoomed(hwnd)
        if msg.message == c.WM_NCCALCSIZE:
            if msg.wParam:
                rect = wintypes.RECT.from_address(msg.lParam)
                top = rect.top
                g.DefWindowProc(hwnd, msg.message, msg.wParam, msg.lParam)
                dpi = self.user32.GetDpiForWindow(hwnd)
                inset = sum(self.user32.GetSystemMetricsForDpi(i, dpi) for i in (33, 92)) if maximized else 0
                rect.top = top + inset
            return True, 0
        if msg.message == c.WM_NCHITTEST:
            x = ctypes.c_short(msg.lParam & 0xffff).value
            y = ctypes.c_short((msg.lParam >> 16) & 0xffff).value
            left, top, right, bottom = g.GetWindowRect(hwnd)
            scale = self.user32.GetDpiForWindow(hwnd) / 96
            if not maximized:
                edge, corner = round(6 * scale), round(12 * scale)
                if y < top + edge:
                    return True, c.HTTOPLEFT if x < left + corner else c.HTTOPRIGHT if x >= right - corner else c.HTTOP
                if y >= bottom - edge:
                    return True, c.HTBOTTOMLEFT if x < left + corner else c.HTBOTTOMRIGHT if x >= right - corner else c.HTBOTTOM
                if x < left + edge:
                    return True, c.HTTOPLEFT if y < top + corner else c.HTBOTTOMLEFT if y >= bottom - corner else c.HTLEFT
                if x >= right - edge:
                    return True, c.HTTOPRIGHT if y < top + corner else c.HTBOTTOMRIGHT if y >= bottom - corner else c.HTRIGHT
            # Qt maps physical screen coordinates to logical coordinates itself.
            cx, cy = g.ScreenToClient(hwnd, (x, y))
            point = QPoint(round(cx / self.editor.devicePixelRatioF()), round(cy / self.editor.devicePixelRatioF()))
            child = self.editor.childAt(point)
            if child is self.buttons["maximize"]:
                return True, c.HTMAXBUTTON
            if point.y() < self.height() and (child is self or child is None or child.objectName() in (
                    "editorToolbar", "toolbarRightSpacer") or child in self.editor.toolbar_edge_spacers):
                return True, c.HTCAPTION
            return True, c.HTCLIENT
        if msg.message == c.WM_NCMOUSEMOVE and msg.wParam == c.HTMAXBUTTON:
            self.refresh_hover()
            self.timer.start()
            # DefWindowProc must receive this message to open Snap Layouts.
            return True, g.DefWindowProc(hwnd, msg.message, msg.wParam, msg.lParam)
        if msg.message == c.WM_NCLBUTTONDOWN and msg.wParam == c.HTMAXBUTTON:
            self.pressed = True
            return True, 0
        if msg.message == c.WM_NCLBUTTONUP and msg.wParam == c.HTMAXBUTTON:
            if self.pressed:
                self.pressed = False
                QTimer.singleShot(0, self.buttons["maximize"].activate)
            return True, 0
        if msg.message in (c.WM_LBUTTONUP, c.WM_NCLBUTTONUP, c.WM_CANCELMODE):
            self.pressed = False
        return None
