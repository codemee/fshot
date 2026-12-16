import sys

from PySide6.QtCore import QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QImage, QKeySequence, QPalette, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStyleOptionViewItem,
    QToolBar,
    QToolButton,
    QWidget,
)

from fshot import __version__
from fshot.canvas import CANVAS_PADDING
from fshot.i18n import strip_mnemonics
from fshot.main_window import OverflowToolButton, _align_scrollbars_to_image


def test_virtual_repaint_wait_is_persisted_separately_from_capture_delay(qt_app, tmp_path):
    import sys
    from PySide6.QtCore import QSettings
    from fshot.main_window import EditorWindow

    path = str(tmp_path / "settings.ini")
    settings = QSettings(path, QSettings.Format.IniFormat)
    window = EditorWindow(app_settings=settings)
    menu = window._create_delay_menu()
    try:
        assert window.capture_settings.virtual_repaint_seconds == 1.5
        assert menu.findChild(QSpinBox, "virtualRepaintWait") is None
        if sys.platform == "win32":
            control = window.screen_settings_menu.findChild(QSpinBox, "virtualRepaintWait")
            assert control is not None and control.value() == 1500
            control.setValue(400)
        else:
            assert window.screen_mode_dropdown is None
            window._set_virtual_repaint_wait(0.4)
        window._set_delay(3, None)
        assert window.capture_settings.virtual_repaint_seconds == 0.4
        assert window.capture_settings.delay_seconds == 3
        settings.sync()
        reopened = EditorWindow(app_settings=QSettings(path, QSettings.Format.IniFormat))
        try:
            assert reopened.capture_settings.virtual_repaint_seconds == 0.4
            reopened._set_virtual_repaint_wait(0)
            assert reopened.capture_settings.virtual_repaint_seconds == 0
        finally:
            reopened.hide()
            reopened.deleteLater()
    finally:
        menu.deleteLater()
        window.hide()
        window.deleteLater()
        qt_app.processEvents()


def test_screen_mode_release_fires_only_when_leaving_virtual_mode(qt_app, tmp_path):
    import sys
    import pytest
    from PySide6.QtCore import QSettings
    from fshot.main_window import EditorWindow

    if sys.platform not in {"win32", "darwin"}:
        pytest.skip("Virtual screen is Windows/macOS only")
    window = EditorWindow(app_settings=QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))
    released = []
    window.screen_mode_released = lambda: released.append(True)
    answers = iter([False, True])
    window.screen_mode_validator = lambda: next(answers)
    window._request_screen_mode(True)   # user declines setup: stays physical
    assert released == []
    window._request_screen_mode(True)   # virtual mode accepted
    assert window.capture_settings.virtual_screen and released == []
    window._request_screen_mode(False)  # back to physical releases the display
    assert not window.capture_settings.virtual_screen and released == [True]
    window._request_screen_mode(False)  # already physical: nothing to release
    assert released == [True]


def test_screen_dropdown_and_overflow_preserve_the_mode_toggle(qt_app, tmp_path):
    import sys
    import pytest
    from PySide6.QtCore import QSettings
    from fshot.main_window import EditorWindow

    if sys.platform != "win32":
        pytest.skip("Windows virtual repaint settings")
    window = EditorWindow(app_settings=QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))
    window.screen_mode_validator = lambda: True
    try:
        window.resize(1250, 600)
        window.show()
        assert QTest.qWaitForWindowExposed(window)
        QTest.qWait(100)  # Let Windows finish its initial placement/DPI messages.
        qt_app.processEvents()
        assert window.screen_mode_button.geometry().right() + 1 == window.screen_mode_dropdown.x()
        assert window.screen_mode_button.size() == QSize(34, 34)
        assert window.screen_mode_dropdown.size() == QSize(20, 34)
        assert window.screen_mode_dropdown.menu() is window.screen_settings_menu
        window.screen_mode_button.click()
        assert window.capture_settings.virtual_screen
        assert not window.screen_settings_menu.isVisible()
        window.resize(450, 600)
        qt_app.processEvents()
        toolbar = window.findChild(QToolBar, "editorToolbar")
        window._populate_toolbar_overflow(toolbar, toolbar.overflow_menu)
        overflow_buttons = toolbar.overflow_menu.findChildren(OverflowToolButton)
        assert any(button.source_action is window.screen_mode_action for button in overflow_buttons)
        assert any(button.menu() is window.screen_settings_menu for button in overflow_buttons)
        toggle = next(button for button in overflow_buttons if button.source_action is window.screen_mode_action)
        assert toggle.isChecked()
        toggle.click()
        assert not window.capture_settings.virtual_screen
        assert not window.screen_mode_action.isChecked()
        window._set_virtual_repaint_wait(0.4)
        window.screen_settings_menu.aboutToShow.emit()
        assert window.screen_settings_menu.findChild(QSpinBox, "virtualRepaintWait").value() == 400
    finally:
        window.hide()
        window.deleteLater()
        qt_app.processEvents()


def test_tab_overflow_controls_scroll_select_and_follow_window_width(qt_app):
    from fshot.main_window import EditorWindow
    from fshot.theme import ThemeMode

    window = EditorWindow()
    original_mode = window.theme_manager.mode
    try:
        for mode in (ThemeMode.LIGHT, ThemeMode.DARK):
            window.theme_manager.set_mode(mode)
            window.resize(900, 600)
            window.show()
            if qt_app.platformName() == "cocoa":
                QTest.qWait(100)  # Settle native title-bar geometry before resizing again.
            for i in range(6):
                window._add_image(QImage(5, 5, QImage.Format.Format_ARGB32), f"26-10-29-1430{i:02d}")
                qt_app.processEvents()
            bar = window.tabs.tabBar()
            left = bar.findChild(QToolButton, "ScrollLeftButton")
            right = bar.findChild(QToolButton, "ScrollRightButton")

            assert left.isVisible() and right.isVisible()
            assert left.x() == 0
            assert right.geometry().right() == bar.width() - 1
            assert not left.geometry().intersects(right.geometry())
            assert left.isEnabled() and not right.isEnabled()
            assert bar.tabRect(5).right() < right.x()
            assert window.tab_menu_button.isVisible()
            assert window.tab_menu_button.mapTo(window.tabs, QPoint()).x() > bar.geometry().right()
            assert len(window.tab_menu.actions()) == 6
            before = bar.tabRect(0).left()
            left.click()
            assert bar.tabRect(0).left() > before
            window.tab_menu.actions()[0].trigger()
            assert window.tabs.currentIndex() == 0
            assert bar.tabRect(0).left() > left.geometry().right()
            assert not left.isEnabled() and right.isEnabled()
            before = bar.tabRect(0).left()
            right.click()
            assert bar.tabRect(0).left() < before
            for _ in range(bar.count() + 1):
                if right.isEnabled():
                    right.click()
            assert not right.isEnabled()
            assert bar.tabRect(5).right() < right.x()

            window.resize(1800, 600)
            qt_app.processEvents()
            qt_app.processEvents()
            assert not left.isVisible() and not right.isVisible()
            assert not window.tab_menu_button.isVisible()
            window.resize(900, 600)
            qt_app.processEvents()
            qt_app.processEvents()
            assert left.isVisible() and right.isVisible()
            assert window.tab_menu_button.isVisible()

            window._discard_all_tabs()
            qt_app.processEvents()
            assert not window.tab_menu_button.isVisible()
            assert not left.isVisible() and not right.isVisible()
    finally:
        window.hide()
        window.theme_manager.set_mode(original_mode)
        window.deleteLater()
        qt_app.processEvents()


def test_editor_window_title_includes_installed_version(qt_app):
    from fshot.main_window import EditorWindow

    window = EditorWindow()

    assert window.windowTitle() == f"FShot {__version__}"

    window._add_image(QImage(6, 5, QImage.Format.Format_ARGB32), "example.png")

    assert window.windowTitle() == f"FShot {__version__} - example.png"


def test_editor_toolbar_uses_compact_buttons(qt_app):
    from fshot.main_window import EditorWindow

    window = EditorWindow()
    toolbar = window.findChild(QToolBar, "editorToolbar")
    buttons = [
        toolbar.widgetForAction(action)
        for action in toolbar.actions()
        if isinstance(toolbar.widgetForAction(action), QToolButton)
    ]

    assert toolbar.iconSize() == QSize(20, 20)
    assert buttons
    assert window.line_button.size() == QSize(34, 34)
    line_end_button = window.line_end_button
    assert line_end_button.size() == QSize(20, 34)
    assert all(
        button.size() == QSize(34, 34)
        for button in buttons
        if button is not line_end_button and button.defaultAction() is not window.zoom_percent_action
    )
    assert window.measure_action.shortcut() == QKeySequence("Alt+D")
    assert window.rotate_action.shortcut() == QKeySequence("Alt+C")
    assert window.resize_image_action.shortcut() == QKeySequence("Alt+S")
    assert window.flip_horizontal_action.shortcut() == QKeySequence("Alt+H")
    assert window.flip_vertical_action.shortcut() == QKeySequence("Alt+V")
    assert window.style_action.shortcut().isEmpty()
    actions = toolbar.actions()
    assert actions.index(window.mosaic_action) < actions.index(window.rotate_action)
    assert actions.index(window.rotate_action) < actions.index(window.flip_horizontal_action)
    assert actions.index(window.flip_horizontal_action) < actions.index(window.flip_vertical_action)
    assert actions.index(window.flip_vertical_action) < actions.index(window.resize_image_action)
    assert actions.index(window.rotate_action) < actions.index(window.resize_image_action)
    assert actions.index(window.resize_image_action) < actions.index(window.style_action)


def test_toolbar_and_icon_have_exact_outer_gaps(qt_app):
    from fshot.main_window import EditorWindow
    from fshot.theme import ThemeMode, _stylesheet

    window = EditorWindow()
    original_stylesheet = qt_app.styleSheet()
    window._add_image(QImage(80, 60, QImage.Format.Format_ARGB32), "example.png")
    window.resize(1250, 610)
    window.show()
    toolbar = window.findChild(QToolBar, "editorToolbar")
    # A solid marker measures the icon canvas, regardless of artwork shape.
    marker = QPixmap(20, 20)
    marker.fill(QColor("#ff0000"))
    window.select_action.setIcon(QIcon(marker))
    try:
        for mode in (ThemeMode.LIGHT, ThemeMode.DARK):
            qt_app.setStyleSheet(_stylesheet(mode))
            qt_app.processEvents()
            buttons = [toolbar.widgetForAction(action) for action in toolbar.actions()]
            buttons += [window.line_button, window.line_end_button]
            for button in buttons:
                if not isinstance(button, QToolButton) or not button.isVisible():
                    continue
                top = button.mapTo(toolbar, QPoint(0, 0)).y()
                assert top == 4
                assert toolbar.height() - top - button.height() == 4
            button = toolbar.widgetForAction(window.select_action)
            assert button.mapTo(toolbar, QPoint()).x() == (78 if window.mac_titlebar is not None else 12)
            image = button.grab().toImage()
            pixels = [(x, y) for y in range(image.height()) for x in range(image.width())
                      if image.pixelColor(x, y) == QColor("#ff0000")]
            scale = image.devicePixelRatio()
            assert (min(x for x, y in pixels), min(y for x, y in pixels)) == (round(7 * scale),) * 2
            assert (max(x for x, y in pixels), max(y for x, y in pixels)) == (round(27 * scale) - 1,) * 2
    finally:
        window.hide()
        window.deleteLater()
        qt_app.processEvents()
        qt_app.setStyleSheet(original_stylesheet)


def test_narrow_toolbar_opens_centered_overflow_menu(qt_app):
    from fshot.main_window import EditorWindow

    window = EditorWindow()
    original_stylesheet = qt_app.styleSheet()
    window.theme_manager.apply()
    window._add_image(QImage(80, 60, QImage.Format.Format_ARGB32), "example.png")
    window.resize(600, 610)
    window.show()
    if qt_app.platformName() == "windows":
        QTest.qWait(100)  # Finish native placement/DPI messages before measuring.
    qt_app.processEvents()
    toolbar = window.findChild(QToolBar, "editorToolbar")
    extension = toolbar.findChild(QToolButton, "qt_toolbar_ext_button")
    menu = toolbar.overflow_menu
    observed = {}
    triggered = []
    window.copy_action.triggered.connect(lambda: triggered.append(True))

    def choose_hidden_action():
        observed["visible"] = menu.isVisible()
        buttons = menu.findChildren(OverflowToolButton)
        observed["actions"] = [button.source_action for button in buttons]
        rows = [action.defaultWidget() for action in menu.actions() if not action.isSeparator()]
        assert len(rows) == sum(not group.isVisible() for group in toolbar.groups)
        for row in rows:
            assert {button.mapTo(row, QPoint()).y() for button in row.findChildren(OverflowToolButton)} == {4}
        button = next(button for button in buttons if button.source_action is window.copy_action)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        menu.close()

    try:
        assert toolbar.height() == 42
        assert extension.isVisible()
        assert extension.height() == 34
        last_group = max(group.geometry().right() for group in toolbar.groups if group.isVisible())
        assert 0 < extension.x() - last_group <= 18
        assert abs(extension.geometry().center().y() - toolbar.rect().center().y()) <= 1
        assert not toolbar.widgetForAction(window.copy_action).isVisible()
        QTimer.singleShot(0, choose_hidden_action)
        QTest.mouseClick(extension, Qt.MouseButton.LeftButton)
        qt_app.processEvents()
        assert observed["visible"]
        assert window.copy_action in observed["actions"]
        assert all(action not in observed["actions"] for action in window.settings_actions)
        assert window.pen_action not in observed["actions"]
        assert triggered == [True]
        assert toolbar.height() == 42

        window.resize(1250, 610)
        qt_app.processEvents()
        assert not extension.isVisible()
        assert window.toolbar_more_button.isVisible()
        assert toolbar.widgetForAction(window.language_action) is None

        window.resize(600, 610)
        qt_app.processEvents()
        QTimer.singleShot(0, choose_hidden_action)
        QTest.mouseClick(extension, Qt.MouseButton.LeftButton)
        qt_app.processEvents()
        assert triggered == [True, True]
    finally:
        window.hide()
        window.deleteLater()
        qt_app.processEvents()
        qt_app.setStyleSheet(original_stylesheet)


def test_overflow_chevrons_are_visible_in_both_themes(qt_app):
    from fshot.main_window import EditorWindow
    from fshot.theme import ThemeMode

    window = EditorWindow()
    original_mode = window.theme_manager.mode
    toolbar = window.findChild(QToolBar, "editorToolbar")
    extension = toolbar.findChild(QToolButton, "qt_toolbar_ext_button")
    window.resize(600, 610)
    window.show()
    try:
        for mode in (ThemeMode.LIGHT, ThemeMode.DARK):
            window.theme_manager.set_mode(mode)
            qt_app.processEvents()
            assert extension.isVisible()
            image = extension.grab().toImage()
            ink = extension.palette().color(QPalette.ColorRole.ButtonText)
            # Background-only rendering must fail, including on Retina screens.
            pixels = 0
            for y in range(image.height()):
                for x in range(image.width()):
                    color = image.pixelColor(x, y)
                    distance = sum(abs(a - b) for a, b in zip(color.getRgb()[:3], ink.getRgb()[:3]))
                    pixels += distance < 75
            assert pixels >= 8 * image.devicePixelRatio()
    finally:
        window.hide()
        window.theme_manager.set_mode(original_mode)
        window.deleteLater()
        qt_app.processEvents()


def test_empty_editor_more_menu_remains_enabled_after_resize(qt_app):
    from fshot.main_window import EditorWindow

    window = EditorWindow()
    toolbar = window.findChild(QToolBar, "editorToolbar")
    extension = toolbar.findChild(QToolButton, "qt_toolbar_ext_button")
    menu = window.toolbar_settings_menu
    try:
        for width in (600, 1100, 1800, 600):
            window.resize(width, 610)
            window.show()
            qt_app.processEvents()
            button = window.toolbar_more_button
            assert button.isVisible()
            assert button.isEnabled()
            observed = []

            def inspect_menu():
                observed.append(menu.isVisible())
                observed.append(all(action in menu.actions() for action in window.settings_actions))
                menu.close()

            QTimer.singleShot(0, inspect_menu)
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            qt_app.processEvents()
            assert observed == [True, True]
            if extension.isVisible():
                assert extension.isEnabled()
                window._populate_toolbar_overflow(toolbar, toolbar.overflow_menu)
                assert all(action not in toolbar.overflow_menu.actions() for action in window.settings_actions)
            for group in toolbar.groups:
                assert all(group.widgetForAction(action).isVisible() == group.isVisible()
                           for action in group.actions())
            if window.chrome is not None:
                assert button.mapTo(window.chrome, QPoint(button.width(), 0)).x() == window.chrome.buttons["minimize"].x()
    finally:
        window.hide()
        window.deleteLater()
        qt_app.processEvents()


def test_overflowed_drawing_group_keeps_keyboard_shortcuts(qt_app):
    from fshot.main_window import EditorWindow
    from fshot.settings import Tool

    window = EditorWindow()
    try:
        window._add_image(QImage(80, 60, QImage.Format.Format_ARGB32), "example.png")
        window.resize(320, 610)
        window.show()
        qt_app.setActiveWindow(window)
        qt_app.processEvents()
        toolbar = window.findChild(QToolBar, "editorToolbar")
        assert not toolbar.groups[0].isVisible()
        canvas = window._current_canvas()
        canvas.setFocus()
        QTest.keyClick(canvas, Qt.Key.Key_L, Qt.KeyboardModifier.AltModifier)
        qt_app.processEvents()
        assert window.active_tool is Tool.LINE
        QTest.keyClick(canvas, Qt.Key.Key_P, Qt.KeyboardModifier.AltModifier)
        qt_app.processEvents()
        assert window.active_tool is Tool.PEN
    finally:
        window.hide()
        window.deleteLater()
        qt_app.processEvents()


def test_wide_toolbar_keeps_settings_in_more_menu(qt_app):
    from fshot.main_window import EditorWindow

    window = EditorWindow()
    original_mode = window.theme_manager.mode
    window.resize(1800, 610)
    window.show()
    qt_app.processEvents()
    toolbar = window.findChild(QToolBar, "editorToolbar")
    more = window.toolbar_more_button
    menu = more.menu()
    observed = {}

    def choose_theme():
        observed["actions"] = menu.actions()
        menu.setActiveAction(window.theme_action)
        QTest.keyClick(menu, Qt.Key.Key_Return)
        menu.close()

    try:
        assert more.isVisible()
        assert all(action not in toolbar.actions() for action in window.settings_actions)
        assert window._toolbar_anchor(window.hotkey_action) == more.mapTo(window, more.rect().bottomLeft())
        QTimer.singleShot(0, choose_theme)
        QTest.mouseClick(more, Qt.MouseButton.LeftButton)
        shown = observed["actions"]
        assert shown[:3] == list(window.settings_actions)
        assert shown[3].isSeparator()
        assert shown[4] is window.about_version_action
        assert len(shown) == 5
        assert window.theme_manager.mode != original_mode
        # The menu text carries an access key; the tooltip does not.
        assert strip_mnemonics(window.theme_action.text()) == window.theme_action.toolTip()
        assert strip_mnemonics(window.language_action.text()) == window.language_action.toolTip()
        assert "&" not in window.theme_action.toolTip()
    finally:
        window.hide()
        window.theme_manager.set_mode(original_mode)
        window.deleteLater()
        qt_app.processEvents()


def test_tab_navigation_shortcuts_work_from_canvas_focus(qt_app, tmp_path):
    from fshot.main_window import EditorWindow

    window = EditorWindow()
    image = QImage(80, 60, QImage.Format.Format_ARGB32)
    for index in range(10):
        window._add_image(image, f"{index}.png", path=tmp_path / f"{index}.png", dirty=False)
    window.activateWindow()
    qt_app.processEvents()

    def press(keys):
        canvas = window._current_canvas()
        canvas.setFocus()
        QTest.keySequence(canvas, QKeySequence(keys))
        qt_app.processEvents()

    try:
        assert window.tabs.currentIndex() == 9
        press(window.next_tab_action.shortcuts()[0])
        assert window.tabs.currentIndex() == 0
        press(window.previous_tab_action.shortcuts()[0])
        assert window.tabs.currentIndex() == 9
        press("Ctrl+PgDown")
        assert window.tabs.currentIndex() == 0
        press("Ctrl+PgUp")
        assert window.tabs.currentIndex() == 9
        for number in range(1, 9):
            press(f"Ctrl+{number}")
            assert window.tabs.currentIndex() == number - 1
        press("Ctrl+9")
        assert window.tabs.currentIndex() == 9
        press("Ctrl+W")
        assert window.tabs.count() == 9
        assert window.isVisible()
        alternate_close = QKeySequence("Ctrl+F4")
        press(alternate_close if alternate_close in window.close_tab_action.shortcuts() else "Ctrl+W")
        assert window.tabs.count() == 8
        press("Ctrl+9")
        assert window.tabs.currentIndex() == 7
    finally:
        window.hide()
        window.deleteLater()
        qt_app.processEvents()


def test_close_tab_shortcut_respects_unsaved_confirmation(qt_app, monkeypatch):
    from fshot.dialogs import MessageDialog
    from fshot.main_window import EditorWindow

    window = EditorWindow()
    assert not window.close_tab_action.isEnabled()
    window._add_image(QImage(80, 60, QImage.Format.Format_ARGB32), "unsaved")
    window.activateWindow()
    qt_app.processEvents()
    replies = [MessageDialog.StandardButton.Cancel, MessageDialog.StandardButton.Discard]
    monkeypatch.setattr(MessageDialog, "unsaved", lambda *args, **kwargs: replies.pop(0))
    try:
        for expected_count in (1, 0):
            canvas = window._current_canvas()
            canvas.setFocus()
            QTest.keySequence(canvas, QKeySequence("Ctrl+W"))
            qt_app.processEvents()
            assert window.tabs.count() == expected_count
        assert not replies
        assert not window.close_tab_action.isEnabled()
        assert not window.next_tab_action.isEnabled()
        assert not window.previous_tab_action.isEnabled()
        assert not any(action.isEnabled() for action in window.numbered_tab_actions)
        assert window.isVisible()
    finally:
        window.hide()
        window.deleteLater()
        qt_app.processEvents()


def test_selected_tool_applies_when_switching_tabs(qt_app):
    from fshot.main_window import EditorWindow
    from fshot.settings import Tool

    window = EditorWindow()
    image = QImage(80, 60, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.white)
    window._add_image(image, "first.png")
    first = window._current_canvas()
    window._add_image(image, "second.png")
    second = window._current_canvas()

    window.measure_action.trigger()
    window.tabs.setCurrentIndex(0)
    qt_app.processEvents()

    start = QPoint(CANVAS_PADDING + 10, CANVAS_PADDING + 12)
    end = QPoint(CANVAS_PADDING + 43, CANVAS_PADDING + 37)
    QTest.mousePress(first, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(first, end)
    QTest.mouseRelease(first, Qt.MouseButton.LeftButton, pos=end)

    assert window.measure_action.isChecked()
    assert first.measurement == (33, 25)
    assert first.image == image
    assert not first.can_undo

    window.rect_action.trigger()
    window.tabs.setCurrentIndex(1)

    assert window.rect_action.isChecked()
    assert second.tool is Tool.RECTANGLE

    window.tabs.setCurrentIndex(0)
    assert first.tool is Tool.RECTANGLE
    assert first.measurement is None
    window._discard_all_tabs()
    window.hide()


def test_image_transform_actions_modify_current_canvas(qt_app):
    from fshot.main_window import ArrowSpinBox, EditorWindow

    window = EditorWindow()
    window._add_image(QImage(10, 8, QImage.Format.Format_ARGB32), "example.png")
    window.show()
    qt_app.processEvents()
    canvas = window._current_canvas()

    window.rotate_current_clockwise()
    assert (canvas.image.width(), canvas.image.height()) == (8, 10)

    window.flip_current_horizontal()
    window.flip_current_vertical()
    assert (canvas.image.width(), canvas.image.height()) == (8, 10)

    menu = window._create_resize_menu()
    percent = menu.findChild(ArrowSpinBox, "resizePercentSpin")
    apply_button = menu.findChild(QPushButton, "resizeApplyButton")

    assert percent is not None
    assert apply_button is not None
    assert percent.buttonSymbols() == QSpinBox.ButtonSymbols.NoButtons
    assert percent.minimumWidth() >= 110
    assert percent.up_button.property("spinArrow") is True
    assert percent.down_button.property("spinArrow") is True
    percent.setValue(50)
    apply_button.click()

    assert (canvas.image.width(), canvas.image.height()) == (4, 5)
    assert window._resize_percent == 50
    assert window._current_doc().is_dirty

    enter_menu = window._create_resize_menu()
    enter_percent = enter_menu.findChild(ArrowSpinBox, "resizePercentSpin")
    enter_percent.setValue(50)
    enter_menu.popup(QPoint(0, 0))
    enter_percent.setFocus()
    qt_app.processEvents()
    QTest.keyClick(enter_percent.lineEdit(), Qt.Key.Key_Return)

    assert (canvas.image.width(), canvas.image.height()) == (2, 2)


def test_line_button_and_dropdown_are_flush(qt_app):
    from fshot.main_window import EditorWindow

    window = EditorWindow()
    window.show()
    qt_app.processEvents()

    assert window.line_button.parentWidget() is window.line_tool_group
    assert window.line_end_button.parentWidget() is window.line_tool_group
    assert window.line_button.geometry().right() + 1 == window.line_end_button.geometry().left()
    assert window.line_button.property("lineToolMain")
    assert window.line_end_button.property("lineToolDropdown")


def test_line_tool_selects_all_endpoint_combinations(qt_app):
    from fshot.main_window import EditorWindow
    from fshot.settings import LineEndStyle
    window = EditorWindow()
    try:
        assert len(window.line_end_menu.actions()) == 9
        for start in LineEndStyle:
            for end in LineEndStyle:
                action = window.line_style_actions[start, end]
                action.trigger()
                assert window.settings.line_start_style is start
                assert window.settings.line_end_style is end
                assert action.isChecked()
                assert sum(a.isChecked() for a in window.line_style_actions.values()) == 1
    finally:
        window.deleteLater()


def test_update_can_proceed_without_unsaved_documents(qt_app):
    from fshot.main_window import EditorWindow

    window = EditorWindow()

    assert window.confirm_discard_all("update_discard_all")


def test_image_scrollbars_exclude_canvas_padding(qt_app):
    area = QScrollArea()
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
    _align_scrollbars_to_image(area)
    area.resize(600, 400)
    area.show()
    qt_app.processEvents()

    vertical = area.verticalScrollBar()
    horizontal = area.horizontalScrollBar()
    padding = area.findChildren(QWidget, "imageScrollBarPadding")

    assert len(padding) == 5
    assert all(widget.autoFillBackground() for widget in padding)
    assert area.cornerWidget() in padding
    assert vertical.y() == CANVAS_PADDING
    assert vertical.height() == vertical.parentWidget().height() - CANVAS_PADDING * 2
    assert horizontal.x() == CANVAS_PADDING
    assert horizontal.width() == horizontal.parentWidget().width() - CANVAS_PADDING * 2


def test_saved_tab_can_rename_file_inline(qt_app, tmp_path):
    from fshot.main_window import EditorWindow

    source = tmp_path / "old-name.png"
    source.write_bytes(b"image")
    window = EditorWindow()
    image = QImage(6, 5, QImage.Format.Format_ARGB32)
    window._add_image(image, source.name, path=source, dirty=False)

    window.rename_current()

    assert window._tab_name_editor.isVisible()
    assert window._tab_name_editor.text() == "old-name"
    window._tab_name_editor.setText("new-name")
    window._commit_tab_rename()

    target = tmp_path / "new-name.png"
    assert target.exists()
    assert not source.exists()
    assert window.documents[0].path == target
    assert window.tabs.tabText(0) == "new-name"


def test_ampersand_in_file_name_is_not_an_access_key(qt_app, tmp_path):
    from fshot.main_window import EditorWindow

    source = tmp_path / "R&D notes.png"
    source.write_bytes(b"image")
    window = EditorWindow()
    window._add_image(QImage(6, 5, QImage.Format.Format_ARGB32), source.name, path=source, dirty=False)
    window._refresh_pane_tabs()

    assert QKeySequence.mnemonic(window.tabs.tabText(0)).toString() == ""
    assert window.tabs.tabText(0) == "R&&D notes.png"
    assert [a.text() for a in window.tab_menu.actions()] == ["R&&D notes.png"]


def test_settings_menu_shows_version(qt_app):
    from fshot.main_window import EditorWindow

    window = EditorWindow()

    assert __version__ in window.about_version_action.text()
    assert "&" in window.about_version_action.text() or sys.platform == "darwin"


def test_unsaved_tab_cannot_be_renamed(qt_app):
    from fshot.main_window import EditorWindow

    window = EditorWindow()
    window._add_image(QImage(6, 5, QImage.Format.Format_ARGB32), "new-shot")

    assert not window.rename_action.isEnabled()
    window.rename_current()
    assert not window._tab_name_editor.isVisible()


def test_rename_preserves_dirty_state_and_does_not_replace_existing_file(
    qt_app, tmp_path, monkeypatch
):
    import fshot.main_window as main_window

    source = tmp_path / "old.png"
    existing = tmp_path / "existing.png"
    source.write_bytes(b"old")
    existing.write_bytes(b"existing")
    warnings = []
    monkeypatch.setattr(main_window.MessageDialog, "warning", lambda *args: warnings.append(args))
    window = main_window.EditorWindow()
    window._add_image(
        QImage(6, 5, QImage.Format.Format_ARGB32), source.name, path=source, dirty=True
    )

    try:
        window.rename_current()
        window._tab_name_editor.setText("existing")
        window._commit_tab_rename()

        assert source.exists()
        assert existing.read_bytes() == b"existing"
        assert window.documents[0].path == source
        assert window.documents[0].is_dirty
        assert warnings
    finally:
        window._cancel_tab_rename()
        window.hide()
        window.deleteLater()


def test_rename_shortcut_matches_platform_file_manager(qt_app, monkeypatch):
    import fshot.main_window as main_window

    monkeypatch.setattr(main_window.sys, "platform", "darwin")
    mac_window = main_window.EditorWindow()
    assert mac_window.rename_action.shortcut() == QKeySequence("Return")

    monkeypatch.setattr(main_window.sys, "platform", "win32")
    windows_window = main_window.EditorWindow()
    assert windows_window.rename_action.shortcut() == QKeySequence("F2")


def test_no_two_toolbar_actions_share_a_shortcut(qt_app):
    from collections import defaultdict

    from fshot.main_window import EditorWindow

    window = EditorWindow()
    try:
        owners = defaultdict(list)
        for action in window.findChildren(QAction):
            for sequence in action.shortcuts():
                if not sequence.isEmpty():
                    owners[sequence.toString()].append(action.text() or action.objectName() or repr(action))
        # Ambiguous shortcuts fire neither action, so every sequence needs one owner.
        shared = {key: names for key, names in owners.items() if len(names) > 1}
        assert not shared, shared
        assert window.select_action.shortcut() == QKeySequence("Alt+E")
        assert window.resize_image_action.shortcut() == QKeySequence("Alt+S")
    finally:
        window.hide()
        window.deleteLater()

def test_splice_options_panel_edits_the_settings_and_can_be_reset(qt_app):
    from PySide6.QtWidgets import QCheckBox, QPushButton

    from fshot.main_window import EditorWindow
    from fshot.widgets import ArrowSpinBox

    window = EditorWindow()
    window._populate_splice_menu()
    panel = window.splice_menu.actions()[0].defaultWidget()
    gap = panel.findChildren(ArrowSpinBox)[0]
    wave = panel.findChild(QCheckBox)
    amplitude = panel.findChildren(ArrowSpinBox)[1]

    assert not amplitude.isEnabled()  # the lines are off, so their size is moot

    gap.setValue(40)
    wave.setChecked(True)

    assert window.settings.splice_gap == 40
    assert window.settings.splice_wave is True
    assert amplitude.isEnabled()

    gap.setValue(2)  # too narrow for lines

    assert not amplitude.isEnabled()

    reset = [button for button in panel.findChildren(QPushButton) if button.text() == window._tr("splice_reset")][0]
    reset.click()

    assert (window.settings.splice_gap, window.settings.splice_wave) == (12, False)
    assert gap.value() == 12
    assert not wave.isChecked()
