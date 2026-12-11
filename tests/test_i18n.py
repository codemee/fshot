import re

import pytest
from PySide6.QtCore import QLocale, QSettings, Qt
from PySide6.QtGui import QKeySequence

from fshot.i18n import LanguageManager, LanguageMode, _is_traditional_chinese


def test_language_defaults_to_system_and_uses_traditional_chinese(tmp_path):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    manager = LanguageManager(settings, QLocale("zh_TW"))

    assert manager.mode == LanguageMode.SYSTEM
    assert manager.effective_mode == LanguageMode.ZH_TW
    assert manager.text("save") == "儲存"


def test_non_traditional_system_locale_uses_english(tmp_path):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    manager = LanguageManager(settings, QLocale("ja_JP"))

    assert manager.effective_mode == LanguageMode.EN
    assert manager.text("save") == "Save"


def test_macos_traditional_chinese_language_tag_is_recognized():
    assert _is_traditional_chinese("zh-Hant-TW")
    assert _is_traditional_chinese("zh-TW")
    assert not _is_traditional_chinese("zh-Hans-CN")


def test_language_selection_is_persisted(tmp_path):
    path = tmp_path / "settings.ini"
    settings = QSettings(str(path), QSettings.Format.IniFormat)
    manager = LanguageManager(settings, QLocale("en_US"))

    manager.set_mode(LanguageMode.ZH_TW)
    settings.sync()

    restored = LanguageManager(
        QSettings(str(path), QSettings.Format.IniFormat),
        QLocale("en_US"),
    )
    assert restored.mode == LanguageMode.ZH_TW
    assert restored.effective_mode == LanguageMode.ZH_TW


def test_language_cycles_in_expected_order(qt_app, tmp_path):
    from fshot.main_window import EditorWindow

    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    manager = LanguageManager(settings, QLocale("en_US"))
    window = EditorWindow(language_manager=manager)

    window._cycle_language()
    assert manager.mode == LanguageMode.ZH_TW
    window._cycle_language()
    assert manager.mode == LanguageMode.EN
    window._cycle_language()
    assert manager.mode == LanguageMode.SYSTEM


def test_language_change_retranslates_toolbar(qt_app, tmp_path):
    from fshot.main_window import EditorWindow

    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    manager = LanguageManager(settings, QLocale("en_US"))
    window = EditorWindow(language_manager=manager)

    assert window.save_action.toolTip().startswith("Save (")
    manager.set_mode(LanguageMode.ZH_TW)

    assert window.save_action.toolTip().startswith("儲存 (")
    assert window.measure_action.toolTip().startswith("丈量像素 (")
    assert window.rotate_action.toolTip().startswith("順時針旋轉 90° (")
    assert window.flip_horizontal_action.toolTip().startswith("水平鏡射 (")
    assert window.flip_vertical_action.toolTip().startswith("垂直鏡射 (")
    assert window.resize_image_action.toolTip().startswith("依比例縮小圖片 (")
    assert "繁體中文" in window.language_action.toolTip()


def test_toolbar_tooltips_include_shortcuts(qt_app, tmp_path):
    from fshot.main_window import EditorWindow

    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    manager = LanguageManager(settings, QLocale("en_US"))
    window = EditorWindow(language_manager=manager)

    native_pen = QKeySequence("Alt+P").toString(QKeySequence.SequenceFormat.NativeText)
    native_save = QKeySequence.StandardKey.Save
    assert native_pen in window.pen_action.toolTip()
    native_save_text = QKeySequence(native_save).toString(QKeySequence.SequenceFormat.NativeText)
    native_zoom = window.zoom_in_action.shortcuts()[0].toString(
        QKeySequence.SequenceFormat.NativeText
    )
    assert native_save_text in window.save_action.toolTip()
    assert native_zoom in window.zoom_in_action.toolTip()
    native_rotate = QKeySequence("Alt+C").toString(QKeySequence.SequenceFormat.NativeText)
    native_resize = QKeySequence("Alt+S").toString(QKeySequence.SequenceFormat.NativeText)
    assert native_rotate in window.rotate_action.toolTip()
    assert native_resize in window.resize_image_action.toolTip()


def test_line_endpoint_panel_is_translated(qt_app, tmp_path):
    from fshot.main_window import EditorWindow

    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    manager = LanguageManager(settings, QLocale("en_US"))
    window = EditorWindow(language_manager=manager)

    from fshot.settings import LineEndStyle
    action = window.line_style_actions[LineEndStyle.CIRCLE, LineEndStyle.ARROW]
    assert action.text() == ""
    assert action.toolTip() == "Start: Solid circle / End: Arrow"
    manager.set_mode(LanguageMode.ZH_TW)
    assert action.toolTip() == "起點：實心圓／終點：箭頭"


def test_update_messages_are_translated(tmp_path, monkeypatch):
    monkeypatch.setattr("fshot.i18n.sys.platform", "linux")  # macOS strips the access keys
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    manager = LanguageManager(settings, QLocale("en_US"))

    assert manager.text("check_updates") == "Check for &updates..."
    assert manager.text("update_download") == "Open &download page"

    manager.set_mode(LanguageMode.ZH_TW)

    assert manager.text("check_updates") == "檢查更新(&U)…"
    assert manager.text("update_download") == "開啟下載頁面(&D)"
    assert "1.1.0" in manager.text("update_available", current="1.0.0", latest="1.1.0")


def _mnemonics(texts):
    # Parsed by hand: QKeySequence.mnemonic() always returns nothing on macOS.
    keys = []
    for text in texts:
        match = re.search(r"(?<!&)&(\w)", text.replace("&&", "\0\0"))
        keys.append(match.group(1).lower() if match else "")
    return keys


def test_strip_mnemonics_handles_both_marker_styles():
    from fshot.i18n import literal_text, strip_mnemonics

    assert strip_mnemonics("&Save") == "Save"
    assert strip_mnemonics("儲存(&S)") == "儲存"
    assert strip_mnemonics("檢查更新(&U)…") == "檢查更新…"
    assert strip_mnemonics("語言(&L)：{mode}") == "語言：{mode}"
    assert literal_text("R&D notes") == "R&&D notes"
    # A literal ampersand must not become an access key.
    assert QKeySequence.mnemonic(literal_text("Tom & Jerry")).toString() == ""


@pytest.mark.parametrize("mode", [LanguageMode.EN, LanguageMode.ZH_TW])
@pytest.mark.parametrize("group", [
    ("button_save", "dont_save", "continue"),
    ("save_all", "dont_save_all"),
    ("update_now", "update_later", "update_skip"),
    ("update_download", "update_later", "update_skip"),
    ("check_updates", "automatic_update_checks", "autostart", "exit"),
    ("capture_shortcuts_menu", "theme_menu", "language_menu"),
])
def test_access_keys_are_unique_within_each_dialog_or_menu(tmp_path, monkeypatch, mode, group):
    monkeypatch.setattr("fshot.i18n.sys.platform", "linux")  # macOS strips the markers
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    manager = LanguageManager(settings, QLocale("en_US"))
    manager.set_mode(mode)
    keys = _mnemonics(manager.text(key, mode="x", effective="y") for key in group)

    assert all(keys), keys
    assert len(set(keys)) == len(keys), keys


def test_macos_hides_access_keys(tmp_path, monkeypatch):
    monkeypatch.setattr("fshot.i18n.sys.platform", "darwin")
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    manager = LanguageManager(settings, QLocale("en_US"))

    assert manager.text("button_save") == "Save"
    manager.set_mode(LanguageMode.ZH_TW)
    assert manager.text("button_save") == "儲存"
    assert manager.text("language_menu", mode="a", effective="b") == "語言：a（b）"
