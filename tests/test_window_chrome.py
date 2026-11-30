import sys

import pytest
from PySide6.QtCore import QPoint, QSettings, QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QToolBar

from fshot.main_window import EditorWindow
from fshot.theme import ThemeManager, ThemeMode


@pytest.mark.skipif(sys.platform != "win32", reason="Windows title bar")
def test_caption_stays_visible_and_logo_has_five_pixel_vertical_padding(qt_app, tmp_path):
    theme = ThemeManager(qt_app, QSettings(str(tmp_path / "theme.ini"), QSettings.Format.IniFormat))
    window = EditorWindow(theme_manager=theme)
    try:
        for width in (450, 1800):
            window.resize(width, 600)
            window.show()
            qt_app.processEvents()
            chrome = window.chrome
            assert chrome.height() == 42
            assert chrome.logo.size() == QSize(32, 32)
            assert chrome.logo.y() == 5
            assert chrome.logo.iconSize() == QSize(24, 24)
            assert chrome.buttons["close"].geometry().right() == chrome.width() - 1
            for button in chrome.buttons.values():
                assert button.isVisible()
                assert button.size() == QSize(46, 42)
                assert button.y() == 0
            toolbar = window.findChild(QToolBar, "editorToolbar")
            assert toolbar.mapTo(chrome, QPoint()).y() == 0
        QTest.mouseClick(chrome.buttons["maximize"], Qt.MouseButton.LeftButton)
        qt_app.processEvents()
        assert window.isMaximized()
        QTest.mouseClick(chrome.buttons["maximize"], Qt.MouseButton.LeftButton)
        qt_app.processEvents()
        assert not window.isMaximized()
        for mode, gray in ((ThemeMode.LIGHT, "#e5e5e5"), (ThemeMode.DARK, "#45404e")):
            theme.set_mode(mode)
            for kind, color in (("close", "#c42b1c"), ("minimize", gray), ("maximize", gray)):
                button = chrome.buttons[kind]
                button.native_hover = True
                assert button.grab().toImage().pixelColor(1, 1).name() == color
                button.native_hover = False
    finally:
        window.hide()
        window.deleteLater()
