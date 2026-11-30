import sys
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QToolBar


@pytest.fixture
def native_editor(qt_app):
    if sys.platform != "darwin" or qt_app.platformName() != "cocoa":
        pytest.skip("Requires the native Cocoa Qt platform")
    from fshot.main_window import EditorWindow

    window = EditorWindow()
    window.resize(1250, 610)
    window.show()
    qt_app.processEvents()
    try:
        yield window
    finally:
        window.hide()
        window.deleteLater()
        qt_app.processEvents()


def test_native_buttons_share_toolbar_row_after_resize(native_editor, qt_app):
    import AppKit

    window = native_editor
    chrome = window.mac_titlebar
    toolbar = window.findChild(QToolBar, "editorToolbar")
    native = chrome._native_window()
    for width, height in ((1250, 610), (600, 450), (1400, 700)):
        window.resize(width, height)
        qt_app.processEvents()
        chrome.sync()
        assert toolbar.y() == 0
        # QToolBar's overflow layout can reclaim one pixel of outer spacing.
        assert abs(toolbar.widgetForAction(window.pen_action).mapTo(toolbar, QPoint()).x() - 90) <= 1
        assert native.styleMask() & AppKit.NSWindowStyleMaskFullSizeContentView
        assert native.titleVisibility() == AppKit.NSWindowTitleHidden
        assert native.title() == window.windowTitle()
        for kind in (AppKit.NSWindowCloseButton, AppKit.NSWindowMiniaturizeButton,
                     AppKit.NSWindowZoomButton):
            button = native.standardWindowButton_(kind)
            rect = button.convertRect_toView_(button.bounds(), native.contentView())
            assert abs(rect.origin.y + rect.size.height / 2 - toolbar.height() / 2) <= 1


def test_fullscreen_inset_uses_native_style_mask(native_editor, monkeypatch, qt_app):
    import AppKit

    window = native_editor
    chrome = window.mac_titlebar
    native = chrome._native_window()
    proxy = Mock(wraps=native)
    monkeypatch.setattr(chrome, "_native_window", lambda: proxy)
    proxy.styleMask.return_value = native.styleMask() | AppKit.NSWindowStyleMaskFullScreen
    chrome.sync()
    qt_app.processEvents()
    assert chrome.left_spacer.width() == 4
    proxy.standardWindowButton_.assert_not_called()
    proxy.styleMask.return_value = native.styleMask()
    chrome.sync()
    qt_app.processEvents()
    assert chrome.left_spacer.width() == 82


def test_toolbar_buttons_do_not_start_window_drag(native_editor, monkeypatch, qt_app):
    from fshot.settings import Tool

    window = native_editor
    handle = window.windowHandle()
    start_move = Mock(return_value=True)
    monkeypatch.setattr(handle, "startSystemMove", start_move)
    window._add_image(QImage(20, 20, QImage.Format.Format_ARGB32), "test")
    toolbar = window.findChild(QToolBar, "editorToolbar")
    QTest.mouseClick(toolbar.widgetForAction(window.measure_action), Qt.MouseButton.LeftButton)
    assert window.active_tool == Tool.MEASURE
    start_move.assert_not_called()
    QTest.mouseClick(window.toolbar_right_spacer, Qt.MouseButton.LeftButton, pos=QPoint(1, 1))
    start_move.assert_called_once()
    window._discard_all_tabs()
