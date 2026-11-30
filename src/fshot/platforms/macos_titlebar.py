"""Extend the editor toolbar into the native macOS title bar."""

from PySide6.QtCore import QEvent, QObject, Qt, QTimer


LEFT_INSET = 90
NORMAL_INSET = 12


class MacTitleBar(QObject):
    def __init__(self, window, toolbar, edge_spacers, drag_spacer):
        super().__init__(window)
        self.window = window
        self.toolbar = toolbar
        self.left_spacer = edge_spacers[0]
        self._syncing = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.sync)
        window.setWindowFlags(window.windowFlags() | Qt.WindowType.ExpandedClientAreaHint
                              | Qt.WindowType.NoTitleBarBackgroundHint)
        # We reserve horizontal space for the native buttons ourselves.
        window.setAttribute(Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea, False)
        window.setMinimumWidth(320 + LEFT_INSET)
        self.left_spacer.setFixedWidth(4 + LEFT_INSET - NORMAL_INSET)
        self.drag_widgets = (toolbar, *edge_spacers, drag_spacer)
        window.installEventFilter(self)
        for widget in self.drag_widgets:
            widget.installEventFilter(self)

    def _native_window(self):
        import objc

        if self.window.windowHandle() is None:
            return None
        # On Cocoa, QWidget.winId() is an NSView pointer, not an NSWindow.
        return objc.objc_object(c_void_p=int(self.window.winId())).window()

    def sync(self):
        if self._syncing or not self.window.isVisible():
            return
        import AppKit

        self._syncing = True
        try:
            native = self._native_window()
            if native is None:
                return
            if native.titleVisibility() != AppKit.NSWindowTitleHidden:
                native.setTitleVisibility_(AppKit.NSWindowTitleHidden)
            fullscreen = bool(native.styleMask() & AppKit.NSWindowStyleMaskFullScreen)
            width = 4 if fullscreen else 4 + LEFT_INSET - NORMAL_INSET
            if self.left_spacer.width() != width:
                self.left_spacer.setFixedWidth(width)
            if fullscreen:
                return
            # AppKit resets this container during resizing/fullscreen changes.
            # Keep the native buttons centered in our 42-point toolbar. Do not
            # depend on private class names or retain the native view hierarchy.
            close = native.standardWindowButton_(AppKit.NSWindowCloseButton)
            titlebar = close.superview() if close is not None else None
            container = titlebar.superview() if titlebar is not None else None
            parent = container.superview() if container is not None else None
            if parent is None:
                return
            bounds = parent.bounds()
            height = self.toolbar.height()
            current = container.frame()
            if current.size.height != height or current.size.width != bounds.size.width:
                frame = AppKit.NSMakeRect(bounds.origin.x, bounds.origin.y + bounds.size.height - height,
                                         bounds.size.width, height)
                container.setFrame_(frame)
            # Some macOS versions keep the buttons anchored to the bottom
            # instead of centering them when the container grows. Measure the
            # actual center rather than using a version-specific nudge.
            button_rect = close.convertRect_toView_(close.bounds(), parent)
            center = button_rect.origin.y + button_rect.size.height / 2
            desired = bounds.origin.y + bounds.size.height - height / 2
            current = container.frame()
            if abs(center - desired) > 0.5:
                container.setFrame_(AppKit.NSMakeRect(
                    current.origin.x, current.origin.y + desired - center,
                    current.size.width, current.size.height,
                ))
        finally:
            self._syncing = False

    def _double_click(self):
        from Foundation import NSUserDefaults

        native = self._native_window()
        if native is None:
            return
        action = NSUserDefaults.standardUserDefaults().stringForKey_("AppleActionOnDoubleClick")
        if action == "Minimize":
            native.performMiniaturize_(None)
        elif action != "None":
            native.performZoom_(None)

    def eventFilter(self, watched, event):
        kind = event.type()
        if watched in self.drag_widgets:
            if kind == QEvent.Type.MouseButtonDblClick and event.button() == Qt.MouseButton.LeftButton:
                self._double_click()
                return True
            if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                handle = self.window.windowHandle()
                if handle is not None and handle.startSystemMove():
                    return True
        if watched is self.toolbar and kind == QEvent.Type.Paint:
            # A toolbar paint can run inside AppKit's resize transaction.
            # Updating the native container there can restore stale geometry.
            self._timer.start(0)
        elif watched is self.window and kind in (
            QEvent.Type.Show, QEvent.Type.Resize, QEvent.Type.WindowStateChange,
        ):
            # Run after Qt/AppKit have finished updating native geometry.
            self._timer.start(0)
        return super().eventFilter(watched, event)
