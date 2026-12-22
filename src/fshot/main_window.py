from __future__ import annotations

from contextlib import contextmanager

import io
import os
import string
import subprocess
import sys
import weakref
from ctypes import wintypes
from collections.abc import Callable
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSettings, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QDesktopServices,
    QIcon,
    QKeySequence,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QPainterPath,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMenuBar,
    QPushButton,
    QProxyStyle,
    QScrollArea,
    QSlider,
    QSizePolicy,
    QSpinBox,
    QStyle,
    QStyleFactory,
    QStyleOptionToolButton,
    QTabBar,
    QTabWidget,
    QToolButton,
    QToolBar,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from fshot.startup_trace import mark as mark_startup
from fshot.workspace import EditorPane, SplitWorkspace
from fshot import __version__
from fshot import editable_png
from fshot.annotations import MosaicAnnotation, TextAnnotation
from fshot.dialogs import MessageDialog
from fshot.canvas import CANVAS_PADDING, ImageCanvas
from fshot.document import ShotDocument, make_tab_title
from fshot.splice import MAX_GAP
from fshot.widgets import ArrowSpinBox, CheckBox
from fshot.icons import camera_icon, line_combination_icon, tool_icon
from fshot.hotkeys import HOTKEY_ACTIONS, HotkeyAction, HotkeyCombination, default_hotkeys
from fshot.i18n import LanguageManager, LanguageMode, literal_text
from fshot.qt_image import pil_to_qimage
from fshot.settings import CaptureMode, CaptureSettings, DrawingSettings, LineEndStyle, ShapeStyle, Tool, virtual_repaint_seconds
from fshot.theme import ThemeManager, ThemeMode

if sys.platform == "win32":
    import win32con
    import win32gui
else:
    win32con = win32gui = None

ABOUT_SYSTEM_COMMAND = 0x1FF0

IMAGE_SUFFIXES = {
    ".bmp",
    ".gif",
    ".heic",
    ".heif",
    ".jpeg",
    ".jpg",
    ".png",
    ".tif",
    ".tiff",
    ".webp",
}

LAST_SAVE_DIRECTORY_KEY = "files/last_save_directory"
SAVE_EDITABLE_KEY = "files/save_editable_png"
PNG_FILTER = "PNG Image (*.png)"
JPEG_FILTER = "JPEG Image (*.jpg *.jpeg)"
TOOLBAR_ICON_SIZE = QSize(20, 20)
TOOLBAR_BUTTON_SIZE = QSize(34, 34)
TOOLBAR_DROPDOWN_SIZE = QSize(20, 34)


class TabNavigationStyle(QProxyStyle):
    """Let Qt reserve scroll space at opposite ends of the tab row."""

    def subElementRect(self, element, option, widget=None):
        if element in (QStyle.SubElement.SE_TabBarScrollLeftButton,
                       QStyle.SubElement.SE_TabBarScrollRightButton):
            rect = QRect(option.rect)
            if element == QStyle.SubElement.SE_TabBarScrollRightButton:
                rect.setLeft(rect.right() - 27)
            else:
                rect.setWidth(28)
            return rect
        return super().subElementRect(element, option, widget)


def _paint_tab_navigation(button: QToolButton, direction: str) -> None:
    option = QStyleOptionToolButton()
    button.initStyleOption(option)
    option.arrowType = Qt.ArrowType.NoArrow
    option.features = QStyleOptionToolButton.ToolButtonFeature.None_
    option.icon = QIcon()
    painter = QPainter(button)
    button.style().drawComplexControl(QStyle.ComplexControl.CC_ToolButton, option, painter, button)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    group = QPalette.ColorGroup.Active if button.isEnabled() else QPalette.ColorGroup.Disabled
    painter.setPen(QPen(button.palette().color(group, QPalette.ColorRole.ButtonText), 1.0,
                        Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    points = {"left": ((2, -4), (-2, 0), (2, 4)),
              "right": ((-2, -4), (2, 0), (-2, 4)),
              "down": ((-4, -2), (0, 2), (4, -2))}[direction]
    center = QPointF(button.rect().center())
    path = QPainterPath(center + QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(center + QPointF(*point))
    painter.drawPath(path)
    painter.end()


class TabMenuButton(QToolButton):
    def paintEvent(self, event) -> None:
        _paint_tab_navigation(self, "down")


class EditorTabBar(QTabBar):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        # Own a separate base style; QProxyStyle takes ownership of it.
        self.navigation_style = TabNavigationStyle(QStyleFactory.create(QApplication.style().objectName()))
        self.navigation_style.setParent(self)
        self.setStyle(self.navigation_style)
        for name in ("ScrollLeftButton", "ScrollRightButton"):
            self.findChild(QToolButton, name).installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.Paint and isinstance(watched, QToolButton):
            _paint_tab_navigation(watched, "left" if watched.objectName() == "ScrollLeftButton" else "right")
            return True
        return super().eventFilter(watched, event)


def _paint_more_tools(button: QToolButton) -> None:
    option = QStyleOptionToolButton()
    button.initStyleOption(option)
    option.icon = QIcon()
    option.text = ""
    option.arrowType = Qt.ArrowType.NoArrow
    option.features = QStyleOptionToolButton.ToolButtonFeature.None_
    painter = QPainter(button)
    button.style().drawComplexControl(QStyle.ComplexControl.CC_ToolButton, option, painter, button)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(button.palette().color(QPalette.ColorRole.ButtonText))
    # Draw the same centered, 14.5 px-wide glyph at every font size.
    for offset in (-6, 0, 6):
        painter.drawEllipse(QPointF(button.width() / 2 + offset, button.height() / 2), 1.25, 1.25)
    painter.end()


class MoreToolsButton(QToolButton):
    def paintEvent(self, event) -> None:
        _paint_more_tools(self)


class OverflowToolButton(QToolButton):
    """Mirror a toolbar button without moving its action or original widget."""

    def __init__(self, source: QToolButton, menu: QMenu) -> None:
        super().__init__()
        self._source = weakref.ref(source)
        action = source.defaultAction()
        self._source_action = weakref.ref(action) if action is not None else lambda: None
        self._overflow_menu = weakref.ref(menu)
        self.setFixedSize(source.size())
        self.setIconSize(source.iconSize())
        self.setToolButtonStyle(source.toolButtonStyle())
        self.setArrowType(source.arrowType())
        if self.source_action is not None:
            self.proxy_action = QAction(self)
            self.setDefaultAction(self.proxy_action)
            self.proxy_action.triggered.connect(self._trigger)
            self.source_action.changed.connect(self._sync_action)
            self._sync_action()
        else:
            self.setEnabled(source.isEnabled())
            self.setToolTip(source.toolTip())
        if source.menu() is not None:
            self.setMenu(source.menu())
            self.setPopupMode(source.popupMode())
        self._sync_properties()

    @property
    def source(self):
        return self._source()

    @property
    def source_action(self):
        return self._source_action()

    def _sync_action(self) -> None:
        source = self.source_action
        proxy = self.proxy_action
        proxy.setText(source.text())
        proxy.setToolTip(source.toolTip())
        proxy.setIcon(source.icon())
        proxy.setEnabled(source.isEnabled())
        proxy.setCheckable(source.isCheckable())
        proxy.setChecked(source.isChecked())

    def _trigger(self) -> None:
        # Close before triggering: some actions open their own settings popup.
        self._overflow_menu().close()
        self.source_action.trigger()

    def _sync_properties(self) -> None:
        changed = False
        for name in ("lineToolMain", "lineToolDropdown", "lineSelected"):
            value = self.source.property(name)
            if self.property(name) != value:
                self.setProperty(name, value)
                changed = True
        if changed:
            self.style().unpolish(self)
            self.style().polish(self)

    def paintEvent(self, event) -> None:
        self._sync_properties()
        super().paintEvent(event)


class EditorToolBar(QToolBar):
    """Use a popup for overflow while keeping the toolbar height fixed."""

    def __init__(self, title):
        super().__init__(title)
        self.groups = []

    def add_group(self):
        group = QToolBar(self)
        group.setObjectName("toolbarGroup")
        group.setMovable(False)
        group.setFloatable(False)
        group.setIconSize(TOOLBAR_ICON_SIZE)
        group.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        group.setFixedHeight(34)
        group.setStyleSheet("QToolBar#toolbarGroup { padding: 0; spacing: 4px; border: 0; }")
        if self.groups:
            super().addSeparator()
        self.groups.append(group)
        super().addWidget(group)
        return group

    def actions(self):
        # Keep the editor's action lookup independent of the group containers.
        result = []
        for action in super().actions():
            widget = super().widgetForAction(action)
            if widget in self.groups:
                result.extend(widget.actions())
            else:
                result.append(action)
        return result

    def widgetForAction(self, action):
        widget = super().widgetForAction(action)
        if widget is not None:
            return widget
        for group in self.groups:
            widget = group.widgetForAction(action)
            if widget is not None:
                return widget
        return None

    def configure_overflow(self, populate: Callable[[QMenu], None]) -> None:
        self.overflow_menu = QMenu(self)
        self.overflow_menu.setObjectName("toolbarOverflowMenu")
        self.overflow_menu.aboutToShow.connect(lambda: populate(self.overflow_menu))
        extension = self.findChild(QToolButton, "qt_toolbar_ext_button")
        extension.setMenu(self.overflow_menu)
        extension.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        extension.setFixedHeight(TOOLBAR_BUTTON_SIZE.height())
        extension.installEventFilter(self)
        extension.setEnabled(True)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.EnabledChange and not watched.isEnabled():
            # Qt cannot represent grouped QWidgetActions in its generated menu.
            # Our popup exposes their actions, including capture settings when
            # no image is open, so the overflow button must remain available.
            watched.setEnabled(True)
        if event.type() == QEvent.Type.Paint and isinstance(watched, QToolButton):
            option = QStyleOptionToolButton()
            watched.initStyleOption(option)
            option.text = ""
            option.icon = QIcon()
            option.arrowType = Qt.ArrowType.NoArrow
            option.features = QStyleOptionToolButton.ToolButtonFeature.None_
            option.toolButtonStyle = Qt.ToolButtonStyle.ToolButtonTextOnly
            painter = QPainter(watched)
            watched.style().drawComplexControl(QStyle.ComplexControl.CC_ToolButton, option, painter, watched)
            # Qt's extension is only 16 points wide. Stylesheet padding leaves
            # no room for a text label, so draw the chevrons over the background.
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(watched.palette().color(QPalette.ColorRole.ButtonText), 1.5,
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                Qt.PenJoinStyle.RoundJoin))
            center = QPointF(watched.width() / 2, watched.height() / 2)
            for offset in (-3, 3):
                path = QPainterPath(center + QPointF(offset - 2, -4))
                path.lineTo(center + QPointF(offset + 2, 0))
                path.lineTo(center + QPointF(offset - 2, 4))
                painter.drawPath(path)
            painter.end()
            return True
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress):
            # QToolBarLayout resets the extension's menu when it relayouts.
            # Restore our popup before QToolButton handles the input event.
            watched.setMenu(self.overflow_menu)
            watched.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        return super().eventFilter(watched, event)

    def event(self, event) -> bool:
        result = super().event(event)
        if event.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest, QEvent.Type.Show):
            self._position_extension()
        return result

    def _position_extension(self) -> None:
        extension = self.findChild(QToolButton, "qt_toolbar_ext_button")
        if extension is None:
            return
        # Qt reserves the right edge for overflow. Keep our button next to the
        # last visible group instead of leaving the unused width between them.
        right = 8
        for action in super().actions():
            widget = super().widgetForAction(action)
            if widget is not None and widget.isVisible() and (widget in self.groups or action.isSeparator()):
                right = max(right, widget.geometry().right() + 1)
        extension.move(min(right + 4, self.width() - extension.width() - 4),
                       (self.height() - extension.height()) // 2)
        extension.raise_()


def _align_scrollbars_to_image(area: QScrollArea) -> None:
    for alignment in (Qt.AlignmentFlag.AlignTop, Qt.AlignmentFlag.AlignBottom):
        spacer = QWidget()
        spacer.setObjectName("imageScrollBarPadding")
        spacer.setAutoFillBackground(True)
        spacer.setFixedHeight(CANVAS_PADDING)
        area.addScrollBarWidget(spacer, alignment)
    for alignment in (Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignRight):
        spacer = QWidget()
        spacer.setObjectName("imageScrollBarPadding")
        spacer.setAutoFillBackground(True)
        spacer.setFixedWidth(CANVAS_PADDING)
        area.addScrollBarWidget(spacer, alignment)
    corner = QWidget()
    corner.setObjectName("imageScrollBarPadding")
    corner.setAutoFillBackground(True)
    area.setCornerWidget(corner)


class ReturnSubmitMenu(QMenu):
    submitted = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.aboutToShow.connect(self._start_watching_return)
        self.aboutToHide.connect(self._stop_watching_return)

    def _start_watching_return(self) -> None:
        QApplication.instance().installEventFilter(self)

    def _stop_watching_return(self) -> None:
        QApplication.instance().removeEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if (
            self.isVisible()
            and event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        ):
            event.accept()
            self.submitted.emit()
            return True
        return super().eventFilter(watched, event)


class TabStatusWidget(QWidget):
    def __init__(self, close_button: QWidget | None = None, marker_on_left: bool = False) -> None:
        super().__init__()
        self.has_close_button = close_button is not None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(7 if marker_on_left else 6, 0, 6 if marker_on_left else 14, 0)
        layout.setSpacing(5)
        self.marker = QLabel()
        self.marker.setFixedSize(7, 7)
        self.marker.setBackgroundRole(QPalette.ColorRole.BrightText)
        self.marker.setAutoFillBackground(True)
        layout.addWidget(self.marker, 0, Qt.AlignmentFlag.AlignVCenter)
        self.close_button = close_button if isinstance(close_button, QAbstractButton) else None
        if close_button is not None:
            close_button.setParent(self)
            layout.addWidget(close_button, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_dirty(self, dirty: bool) -> None:
        self.marker.setVisible(dirty)
        self.setVisible(dirty or self.has_close_button)


class TabCloseWidget(QWidget):
    def __init__(self, close_button: QAbstractButton) -> None:
        super().__init__()
        self.close_button = close_button
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 0, 4, 0)
        close_button.setParent(self)
        layout.addWidget(close_button, 0, Qt.AlignmentFlag.AlignVCenter)


class TabNameEditor(QLineEdit):
    accepted = Signal()
    cancelled = Signal()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.accepted.emit()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self.accepted.emit()


class EditorWindow(QMainWindow):
    hiddenByMinimize = Signal()

    def __init__(
        self,
        theme_manager: ThemeManager | None = None,
        language_manager: LanguageManager | None = None,
        app_settings: QSettings | None = None,
    ) -> None:
        super().__init__()
        from PySide6.QtWidgets import QApplication

        self.theme_manager = theme_manager or ThemeManager(QApplication.instance())
        self.custom_titlebar = sys.platform == "win32"
        self.chrome = None
        self.language_manager = language_manager or LanguageManager()
        self.app_settings = app_settings if app_settings is not None else QSettings()
        self.setWindowIcon(camera_icon(macos=sys.platform == "darwin"))
        self.setAcceptDrops(True)
        self.settings = DrawingSettings.default()
        self.capture_settings = CaptureSettings()
        self.capture_settings.virtual_repaint_seconds = virtual_repaint_seconds(
            self.app_settings.value("capture/virtual_repaint_seconds", 1.5)
        )
        self.screen_mode_validator: Callable[[], bool] | None = None
        self.screen_mode_released: Callable[[], None] | None = None
        self.hotkey_bindings = default_hotkeys()
        self._hotkey_validator: Callable | None = None
        self._hotkey_applier: Callable | None = None
        self._resize_percent = 50
        self.active_tool = Tool.PEN
        self._rename_tab_index = None
        self._rename_commit_active = False
        self._active_pane = None
        self.workspace = SplitWorkspace(self)
        self.workspace.setObjectName("splitWorkspace")
        pane = self._create_editor_pane()
        self.workspace.add_initial(pane)
        self._load_pane(pane)
        self._active_pane = pane
        workspace = QWidget()
        workspace.setObjectName("editorWorkspace")
        workspace_layout = QVBoxLayout(workspace)
        workspace_layout.setContentsMargins(12, 0, 12, 0)
        workspace_layout.addWidget(self.workspace)
        self.setCentralWidget(workspace)
        self.image_size_label = QLabel()
        self.image_size_label.setObjectName("imageSizeStatus")
        self.image_size_label.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.statusBar().setSizeGripEnabled(False)
        # QStatusBar adds 2 px before its first item; align content to the
        # workspace's 12 px edges, including future items at the right.
        self.statusBar().setContentsMargins(10, 0, 12, 0)
        self.statusBar().setFixedHeight(28)
        status_info = QWidget()
        status_info.setObjectName("imageSizeStatusGroup")
        status_layout = QHBoxLayout(status_info)
        status_layout.setContentsMargins(0, 0, 0, 0)
        status_layout.setSpacing(6)
        status_layout.addWidget(self.image_size_label, 0, Qt.AlignmentFlag.AlignVCenter)
        separator = QWidget()
        separator.setObjectName("statusSeparator")
        separator.setFixedSize(1, 12)
        status_layout.addWidget(separator, 0, Qt.AlignmentFlag.AlignVCenter)
        self.statusBar().addWidget(status_info)
        self._build_tab_shortcuts()
        self._build_toolbar()
        self._build_about_menu()
        self.theme_manager.changed.connect(self._theme_changed)
        self.language_manager.changed.connect(self._language_changed)
        self._retranslate_ui()
        self._update_title()
        self._update_actions()
        self.resize(1100, 760)

    def _create_editor_pane(self):
        pane = EditorPane(self.workspace)
        pane.setTabBar(EditorTabBar(pane))
        pane.setObjectName("editorTabs")
        pane.setTabsClosable(True)
        pane.setUsesScrollButtons(True)
        # macOS otherwise elides labels to fit before showing scroll buttons.
        pane.setElideMode(Qt.TextElideMode.ElideNone)
        pane.tabBar().setExpanding(False)
        pane.tabBar().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        pane.tabBar().customContextMenuRequested.connect(lambda pos: self._tab_context_menu(pane, pos))
        pane.currentChanged.connect(lambda index: self._pane_call(pane, self._current_changed, index))
        pane.tabCloseRequested.connect(lambda index: self._pane_call(pane, self._close_tab, index))
        pane.tabBarDoubleClicked.connect(lambda index: self._pane_call(pane, self._start_tab_rename, index))
        pane.name_editor = TabNameEditor(pane.tabBar())
        pane.name_editor.setObjectName("tabNameEditor")
        pane.name_editor.hide()
        pane.name_editor.accepted.connect(lambda: self._pane_call(pane, self._commit_tab_rename))
        pane.name_editor.cancelled.connect(lambda: self._pane_call(pane, self._cancel_tab_rename))
        pane.menu_button = TabMenuButton()
        pane.menu_button.setObjectName("tabMenuButton")
        pane.menu_button.setFixedWidth(28)
        pane.menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        pane.menu_button.setAutoRaise(True)
        pane.menu_button.setToolTip("Open tabs")
        pane.menu = QMenu(self)
        pane.menu_button.setMenu(pane.menu)
        pane.menu_button.hide()
        pane.setCornerWidget(pane.menu_button, Qt.Corner.TopRightCorner)
        self.workspace.watch(pane)
        return pane

    def _load_pane(self, pane):
        self.tabs = pane
        self.documents = pane.documents
        self._tab_name_editor = pane.name_editor
        self.tab_menu_button = pane.menu_button
        self.tab_menu = pane.menu

    @contextmanager
    def _pane_context(self, pane):
        previous = self.tabs
        self._load_pane(pane)
        try:
            yield
        finally:
            self._load_pane(previous)

    def _activate_pane(self, pane):
        if pane is self._active_pane:
            return
        self._cancel_tab_rename()
        self._active_pane = pane
        self._load_pane(pane)
        self._update_pane_highlights()
        self._current_changed(pane.currentIndex())

    def _update_pane_highlights(self):
        for pane in self.workspace.panes:
            active = len(self.workspace.panes) > 1 and pane is self._active_pane
            if pane.property("activePane") != active:
                pane.setProperty("activePane", active)
                pane.style().unpolish(pane)
                pane.style().polish(pane)
                pane.update()

    def _pane_call(self, pane, callback, *args):
        self._activate_pane(pane)
        callback(*args)

    def _pane_overflow(self, pane):
        if hasattr(pane, 'menu_button') and hasattr(self, 'tabs'):
            with self._pane_context(pane):
                self._update_tab_overflow()

    def _all_documents(self):
        return [doc for pane in self.workspace.panes for doc in pane.documents.values()]

    def _move_tab(self, source, index, target, edge="center", insertion=-1):
        if source not in self.workspace.panes or target not in self.workspace.panes:
            return
        if index not in source.documents:
            return
        if source is target and source.count() == 1 and edge != "center":
            return
        self._activate_pane(source)
        self._cancel_tab_rename()
        if edge != "center":
            new_pane = self._create_editor_pane()
            self.workspace.split(target, new_pane, edge)
            target = new_pane
        page = source.widget(index)
        doc = source.documents[index]
        source.blockSignals(True)
        target.blockSignals(True)
        try:
            source.removeTab(index)
            docs = [d for i, d in sorted(source.documents.items()) if i != index]
            source.documents.clear()
            source.documents.update(enumerate(docs))
            insertion = target.count() if insertion < 0 else min(insertion, target.count())
            docs = [d for _, d in sorted(target.documents.items())]
            docs.insert(insertion, doc)
            target.insertTab(insertion, page, literal_text(doc.display_title))
            target.documents.clear()
            target.documents.update(enumerate(docs))
            target.setCurrentIndex(insertion)
        finally:
            source.blockSignals(False)
            target.blockSignals(False)
        self._active_pane = target
        self._load_pane(target)
        self.workspace.remove_empty(source)
        self._refresh_tabs()
        self._current_changed(target.currentIndex())

    def _build_tab_shortcuts(self) -> None:
        self.next_tab_action = QAction(self)
        self.next_tab_action.setShortcuts(
            QKeySequence.keyBindings(QKeySequence.StandardKey.NextChild)
            + [QKeySequence("Ctrl+PgDown")]
        )
        self.next_tab_action.triggered.connect(lambda: self._cycle_tab(1))
        self.previous_tab_action = QAction(self)
        self.previous_tab_action.setShortcuts(
            QKeySequence.keyBindings(QKeySequence.StandardKey.PreviousChild)
            + [QKeySequence("Ctrl+PgUp")]
        )
        self.previous_tab_action.triggered.connect(lambda: self._cycle_tab(-1))
        self.close_tab_action = QAction(self)
        self.close_tab_action.setShortcuts(QKeySequence.keyBindings(QKeySequence.StandardKey.Close))
        self.close_tab_action.triggered.connect(lambda: self._close_tab(self.tabs.currentIndex()))
        self.addActions([self.next_tab_action, self.previous_tab_action, self.close_tab_action])
        self.numbered_tab_actions = []
        for number in range(1, 10):
            action = QAction(self)
            action.setShortcut(QKeySequence(f"Ctrl+{number}"))
            action.triggered.connect(lambda _checked=False, number=number: self._select_tab_number(number))
            self.addAction(action)
            self.numbered_tab_actions.append(action)

    def _cycle_tab(self, offset: int) -> None:
        count = self.tabs.count()
        if count:
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + offset) % count)

    def _select_tab_number(self, number: int) -> None:
        index = self.tabs.count() - 1 if number == 9 else number - 1
        if 0 <= index < self.tabs.count():
            self.tabs.setCurrentIndex(index)

    def add_shot(self, image: Image.Image) -> None:
        self._add_image(pil_to_qimage(image), make_tab_title())

    def _add_image(
        self,
        qimage,
        title: str,
        path: Path | None = None,
        dirty: bool = True,
        annotations: list | None = None,
        history: list | None = None,
    ) -> None:
        canvas = ImageCanvas(qimage, self.settings)
        if annotations or history:
            canvas.set_annotations(annotations or [], history)
        canvas.set_tool(self.active_tool)
        canvas.changed.connect(self._mark_current_dirty)
        canvas.zoomChanged.connect(self._update_zoom_display)
        canvas.contextRequested.connect(lambda pos, canvas=canvas: self._canvas_context_menu(canvas, pos))
        area = QScrollArea()
        _align_scrollbars_to_image(area)
        area.setWidget(canvas)
        for widget in (canvas, area, area.viewport(), area.horizontalScrollBar(), area.verticalScrollBar()):
            widget.installEventFilter(self.workspace)
        area.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        index = self.tabs.addTab(area, literal_text(title))
        self._ensure_tab_status_widget(index)
        self.documents[index] = ShotDocument(
            title=title,
            image=canvas,
            path=path,
            dirty=dirty,
        )
        self.tabs.setCurrentIndex(index)
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._refresh_tabs()
        mark_startup("first_document_ready")

    def dragEnterEvent(self, event) -> None:
        if self._image_paths_from_mime(event.mimeData()):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:
        if self._image_paths_from_mime(event.mimeData()):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event) -> None:
        paths = self._image_paths_from_mime(event.mimeData())
        if not paths:
            super().dropEvent(event)
            return
        for path in paths:
            self._open_image_path(path, path.name, remember_path=True)
        event.acceptProposedAction()

    def paste_image(self) -> None:
        from PySide6.QtWidgets import QApplication

        mime = QApplication.clipboard().mimeData()
        paths = self._image_paths_from_mime(mime)
        if paths:
            for path in paths:
                self._open_image_path(path, make_tab_title())
            return
        image = QApplication.clipboard().image()
        if not image.isNull():
            self._add_image(image.copy(), make_tab_title())

    def _open_image_path(self, path: Path, title: str, remember_path: bool = False) -> bool:
        source = path
        annotations = None
        history = None
        try:
            if path.suffix.lower() == ".png":
                data = path.read_bytes()
                restored = editable_png.load(data)
                if restored is not None:
                    # A .fshot.png: continue from the original picture, its objects and undo steps.
                    qimage, annotations, history = restored
                source = io.BytesIO(data)
            if annotations is None:
                with Image.open(source) as image:
                    qimage = pil_to_qimage(image)
        except (OSError, ValueError):
            MessageDialog.warning(self, "FShot", self._tr("open_image_failed", path=path))
            return False
        self._add_image(
            qimage,
            title,
            path=path if remember_path else None,
            dirty=not remember_path,
            annotations=annotations,
            history=history,
        )
        return True

    @staticmethod
    def _image_paths_from_mime(mime) -> list[Path]:
        if mime is None or not mime.hasUrls():
            return []
        paths: list[Path] = []
        for url in mime.urls():
            if url.isLocalFile():
                path = Path(url.toLocalFile())
                if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
                    paths.append(path)
        return paths

    def set_active_tool(self, tool: Tool) -> None:
        self.active_tool = tool
        canvas = self._current_canvas()
        if canvas:
            canvas.set_tool(tool)

    def copy_current(self) -> None:
        canvas = self._current_canvas()
        if canvas is None:
            return
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setImage(canvas.export_image())

    def save_current(self) -> bool:
        doc = self._current_doc()
        if doc is None:
            return False
        return not doc.can_save or self._save_document(doc)

    def save_current_as(self) -> bool:
        doc = self._current_doc()
        return self._save_document(doc, choose_path=True) if doc is not None else False

    def _save_document(self, doc: ShotDocument, *, choose_path: bool = False) -> bool:
        if doc.path is not None and not choose_path:
            return self._save_to_path(doc, doc.path)
        for pane in self.workspace.panes:
            for index, candidate in pane.documents.items():
                if candidate is doc:
                    self._activate_pane(pane)
                    self.tabs.setCurrentIndex(index)
                    break
        default_path = self._default_save_path(doc)
        editable_filter = self._tr("save_filter_editable")
        if editable_png.is_editable_path(default_path):
            initial_filter = editable_filter
        elif default_path.suffix.lower() in {".jpg", ".jpeg"}:
            initial_filter = JPEG_FILTER
        else:
            initial_filter = PNG_FILTER
        path, selected = QFileDialog.getSaveFileName(
            self,
            self._tr("save_screenshot"),
            str(default_path),
            f"{PNG_FILTER};;{editable_filter};;{JPEG_FILTER}",
            initial_filter,
        )
        if not path:
            return False
        target = editable_png.resolve_save_target(
            Path(path),
            editable_filter=selected == editable_filter,
            jpeg_filter="JPEG" in selected,
        )
        if not self._save_to_path(doc, target):
            return False
        if editable_png.is_editable_path(target):
            self.app_settings.setValue(SAVE_EDITABLE_KEY, True)
        elif target.suffix.lower() == ".png":
            self.app_settings.setValue(SAVE_EDITABLE_KEY, False)
        return True

    def _prefers_editable_png(self) -> bool:
        return str(self.app_settings.value(SAVE_EDITABLE_KEY, False)).lower() in {"true", "1"}

    def _default_save_path(self, doc: ShotDocument) -> Path:
        if doc.path is not None:
            return doc.path
        extension = editable_png.EDITABLE_SUFFIX if self._prefers_editable_png() else ".png"
        default_name = doc.title if Path(doc.title).suffix else f"{doc.title}{extension}"
        stored_directory = str(self.app_settings.value(LAST_SAVE_DIRECTORY_KEY, "") or "")
        last_directory = Path(stored_directory) if stored_directory else None
        default_directory = (
            last_directory if last_directory is not None and last_directory.is_dir() else Path.cwd()
        )
        return default_directory / default_name

    def zoom_in(self) -> None:
        canvas = self._current_canvas()
        if canvas:
            canvas.zoom_in()

    def zoom_out(self) -> None:
        canvas = self._current_canvas()
        if canvas:
            canvas.zoom_out()

    def zoom_reset(self) -> None:
        canvas = self._current_canvas()
        if canvas:
            canvas.set_zoom(1.0)

    def zoom_fit(self) -> None:
        canvas = self._current_canvas()
        area = self._current_area()
        if canvas is None or area is None:
            return
        available = area.maximumViewportSize()
        canvas.set_zoom(min(
            max(1, available.width() - CANVAS_PADDING * 2) / canvas.image.width(),
            max(1, available.height() - CANVAS_PADDING * 2) / canvas.image.height(),
        ))
        area.horizontalScrollBar().setValue(0)
        area.verticalScrollBar().setValue(0)

    def _update_zoom_display(self, _zoom: float | None = None) -> None:
        canvas = self._current_canvas()
        percent = f"{canvas.zoom * 100:.0f}" if canvas else "—"
        self.zoom_percent_action.setText(f"{percent}%" if canvas else percent)
        self.zoom_percent_action.setToolTip(self._tr("zoom_percent", percent=percent))

    def _show_zoom_panel(self) -> None:
        canvas = self._current_canvas()
        if canvas is None:
            return
        menu = ReturnSubmitMenu(self)
        menu.setObjectName("zoomPercentMenu")
        panel = QWidget(menu)
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(12, 10, 12, 10)
        label = QLabel(self._tr("zoom_value"))
        percent = ArrowSpinBox()
        percent.setObjectName("zoomPercentSpin")
        percent.setRange(1, 800)
        percent.setSuffix(" %")
        percent.setValue(round(canvas.zoom * 100))
        # Leave room for three digits, the suffix, and the custom arrow column.
        percent.setMinimumWidth(110)
        apply_button = QPushButton(self._tr("zoom_apply"))
        apply_button.setObjectName("zoomApplyButton")
        layout.addWidget(label)
        layout.addWidget(percent)
        layout.addWidget(apply_button)
        action = QWidgetAction(menu)
        action.setDefaultWidget(panel)
        menu.addAction(action)

        def apply_zoom() -> None:
            canvas.set_zoom(percent.value() / 100)
            menu.close()

        apply_button.clicked.connect(apply_zoom)
        menu.submitted.connect(apply_zoom)
        percent.setFocus()
        menu.exec(self.zoom_percent_button.mapToGlobal(QPoint(0, 0)) - QPoint(0, menu.sizeHint().height()))
        menu.deleteLater()

    def rotate_current_clockwise(self) -> None:
        canvas = self._current_canvas()
        if canvas:
            canvas.rotate_clockwise()

    def flip_current_horizontal(self) -> None:
        canvas = self._current_canvas()
        if canvas:
            canvas.flip_horizontal()

    def flip_current_vertical(self) -> None:
        canvas = self._current_canvas()
        if canvas:
            canvas.flip_vertical()

    def closeEvent(self, event) -> None:
        if not self.confirm_discard_all():
            event.ignore()
            return
        self._discard_all_tabs()
        self.hide()
        event.ignore()

    def confirm_discard_all(self, message_key: str = "close_discard_all") -> bool:
        documents = [doc for doc in self._all_documents() if doc.is_dirty]
        return self._confirm_unsaved(documents, message_key)

    def _confirm_unsaved(self, documents: list[ShotDocument], message_key: str) -> bool:
        if not documents:
            return True
        if len(documents) == 1:
            summary = self._tr("unsaved_single", title=documents[0].title)
        else:
            summary = self._tr("unsaved_many", count=len(documents))
        batch = getattr(self, "_closing_batch", None)
        if batch is not None:
            # Closing several tabs at once: "discard all" only covers the tabs in this batch.
            allow_discard_all = message_key == "close_discard_tab" and sum(d.is_dirty for d in batch) > 1
            batch_help = "unsaved_batch_help"
        else:
            allow_discard_all = message_key == "close_discard_tab" and len(self._all_documents()) > 1
            batch_help = "unsaved_tab_help"
        context = {
            "close_discard_tab": batch_help if allow_discard_all else "unsaved_close_help",
            "update_discard_all": "unsaved_update_help",
            "quit_unsaved": "unsaved_quit_help",
        }.get(message_key, "unsaved_close_help")
        reply = MessageDialog.unsaved(
            self, self._tr("unsaved_title"), f"{summary}\n\n{self._tr(context)}",
            multiple=len(documents) > 1,
            allow_discard_all=allow_discard_all,
        )
        if reply == MessageDialog.DiscardAll and message_key == "close_discard_tab":
            if batch is not None:
                self._batch_discard = True
            else:
                self._discard_all_tabs()
            return True
        if reply == MessageDialog.StandardButton.Discard:
            return True
        if reply == MessageDialog.StandardButton.Save:
            return all(self._save_document(doc) for doc in documents)
        return False

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.WindowStateChange and getattr(self, "chrome", None) is not None:
            self.chrome.retranslate()
        if event.type() == event.Type.WindowStateChange and self.isMinimized():
            self.hide()
            self.hiddenByMinimize.emit()
        super().changeEvent(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.chrome is not None and QApplication.platformName() == "windows":
            win32gui.SetWindowPos(int(self.winId()), 0, 0, 0, 0, 0,
                                  win32con.SWP_FRAMECHANGED | win32con.SWP_NOACTIVATE
                                  | win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOZORDER)
        self._update_system_menu()

    def _update_system_menu(self) -> None:
        if (sys.platform != "win32" or win32gui is None
                or QApplication.platformName() != "windows" or self.windowHandle() is None):
            return
        menu = win32gui.GetSystemMenu(int(self.windowHandle().winId()), False)
        if not menu:
            return
        label = self._tr("about_fshot_menu")
        if any(win32gui.GetMenuItemID(menu, i) == ABOUT_SYSTEM_COMMAND
               for i in range(win32gui.GetMenuItemCount(menu))):
            win32gui.ModifyMenu(menu, ABOUT_SYSTEM_COMMAND, win32con.MF_BYCOMMAND | win32con.MF_STRING,
                                ABOUT_SYSTEM_COMMAND, label)
        else:
            win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
            win32gui.AppendMenu(menu, win32con.MF_STRING, ABOUT_SYSTEM_COMMAND, label)

    def nativeEvent(self, event_type, message):
        if sys.platform == "win32" and win32gui is not None:
            msg = wintypes.MSG.from_address(int(message))
            chrome = getattr(self, "chrome", None)
            if chrome is not None and QApplication.platformName() == "windows":
                result = chrome.native_event(msg)
                if result is not None:
                    return result
            if msg.message == win32con.WM_SYSCOMMAND and (msg.wParam & 0xFFF0) == ABOUT_SYSTEM_COMMAND:
                QTimer.singleShot(0, self._show_about)
                return True, 0
        return super().nativeEvent(event_type, message)

    def _show_about(self) -> None:
        MessageDialog.information(self, self._tr("about_fshot"), self._tr("about_details", version=__version__))

    def _build_about_menu(self) -> None:
        self.about_action = QAction(self._tr("about_fshot"), self)
        self.about_action.setMenuRole(QAction.MenuRole.AboutRole)
        self.about_action.triggered.connect(self._show_about)
        self.application_menu_bar = None
        if sys.platform == "darwin":
            # A parentless native menu bar remains available with the editor
            # hidden in the tray. Cocoa moves AboutRole into the FShot menu.
            self.application_menu_bar = QMenuBar()
            self.application_menu_bar.setNativeMenuBar(True)
            self.about_menu = self.application_menu_bar.addMenu(self._tr("help_menu"))
            self.about_menu.addAction(self.about_action)
            self.destroyed.connect(self.application_menu_bar.deleteLater)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # Child geometry is updated after the main window's resize event.
        QTimer.singleShot(0, self._update_tab_overflow)

    def _build_toolbar(self) -> None:
        toolbar = EditorToolBar("Tools")
        toolbar.setObjectName("editorToolbar")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        toolbar.setIconSize(TOOLBAR_ICON_SIZE)
        # Reserve 4 px above and below the fixed-size button backgrounds.
        toolbar.setFixedHeight(TOOLBAR_BUTTON_SIZE.height() + 8)
        root_toolbar = toolbar
        self.toolbar_edge_spacers = []

        def add_edge_space() -> None:
            spacer = QWidget()
            # 4 px toolbar inset + 4 px spacer + 4 px action gap = 12 px.
            spacer.setFixedWidth(4)
            root_toolbar.addWidget(spacer)
            self.toolbar_edge_spacers.append(spacer)

        add_edge_space()
        toolbar = root_toolbar.add_group()
        self.tool_group = QActionGroup(self)
        self.tool_group.setExclusive(True)

        self.select_action = self._tool_action("Select", "Alt+E", Tool.SELECT, "select")
        self.pen_action = self._tool_action("Pen", "Alt+P", Tool.PEN, "pen")
        self.line_action = self._tool_action("Line", "Alt+L", Tool.LINE, "line")
        self.rect_action = self._tool_action("Rectangle", "Alt+R", Tool.RECTANGLE, "rectangle")
        self.measure_action = self._tool_action("Measure pixels", "Alt+D", Tool.MEASURE, "measure")
        self.text_action = self._tool_action("Text", "Alt+T", Tool.TEXT, "text")
        self.mosaic_action = self._tool_action("Mosaic", "Alt+M", Tool.MOSAIC, "mosaic")
        self.splice_action = self._tool_action("Cut and join", "Alt+J", Tool.SPLICE, "splice")
        for action in [
            self.select_action,
            self.pen_action,
            self.line_action,
            self.rect_action,
            self.measure_action,
            self.text_action,
            self.mosaic_action,
            self.splice_action,
        ]:
            self.tool_group.addAction(action)
            if action is self.line_action:
                self.line_end_menu = self._create_line_end_menu()
                self.line_tool_group = QWidget()
                self.line_tool_group.setObjectName("lineToolGroup")
                line_tool_layout = QHBoxLayout(self.line_tool_group)
                line_tool_layout.setContentsMargins(0, 0, 0, 0)
                line_tool_layout.setSpacing(0)
                self.line_button = QToolButton()
                self.line_button.setObjectName("lineToolButton")
                self.line_button.setProperty("lineToolMain", True)
                self.line_button.setDefaultAction(self.line_action)
                self.line_end_button = QToolButton()
                self.line_end_button.setObjectName("lineEndButton")
                self.line_end_button.setProperty("lineToolDropdown", True)
                self.line_end_button.setProperty("lineSelected", False)
                self.line_end_button.setArrowType(Qt.ArrowType.DownArrow)
                self.line_end_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
                self.line_end_button.setMenu(self.line_end_menu)
                line_tool_layout.addWidget(self.line_button)
                line_tool_layout.addWidget(self.line_end_button)
                toolbar.addWidget(self.line_tool_group)
                self.line_action.toggled.connect(self._sync_line_tool_group)
            elif action is self.rect_action:
                self.shape_menu = QMenu(self)
                self.shape_menu.setObjectName("shapeMenu")
                group = QActionGroup(self.shape_menu)
                self.shape_actions = {}
                for shape in ShapeStyle:
                    option = QAction(self.shape_menu)
                    option.setCheckable(True)
                    group.addAction(option)
                    self.shape_menu.addAction(option)
                    option.triggered.connect(lambda checked=False, shape=shape: self._set_shape_style(shape))
                    self.shape_actions[shape] = option
                self.shape_tool_group = QWidget()
                layout = QHBoxLayout(self.shape_tool_group)
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(0)
                self.shape_button = QToolButton()
                self.shape_button.setProperty("lineToolMain", True)
                self.shape_button.setDefaultAction(self.rect_action)
                self.shape_dropdown = QToolButton()
                self.shape_dropdown.setProperty("lineToolDropdown", True)
                self.shape_dropdown.setArrowType(Qt.ArrowType.DownArrow)
                self.shape_dropdown.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
                self.shape_dropdown.setMenu(self.shape_menu)
                self.shape_button.setFixedSize(TOOLBAR_BUTTON_SIZE)
                self.shape_dropdown.setFixedSize(TOOLBAR_DROPDOWN_SIZE)
                layout.addWidget(self.shape_button)
                layout.addWidget(self.shape_dropdown)
                self.shape_tool_group.setFixedSize(TOOLBAR_BUTTON_SIZE.width() + TOOLBAR_DROPDOWN_SIZE.width(), TOOLBAR_BUTTON_SIZE.height())
                toolbar.addWidget(self.shape_tool_group)
                self.rect_action.toggled.connect(self._sync_shape_group)
            elif action is self.splice_action:
                self.splice_menu = QMenu(self)
                self.splice_menu.setObjectName("spliceMenu")
                # Rebuilt each time it opens so it shows the current values and language.
                self.splice_menu.aboutToShow.connect(self._populate_splice_menu)
                self.splice_tool_group = QWidget()
                layout = QHBoxLayout(self.splice_tool_group)
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(0)
                self.splice_button = QToolButton()
                self.splice_button.setProperty("lineToolMain", True)
                self.splice_button.setDefaultAction(self.splice_action)
                self.splice_dropdown = QToolButton()
                self.splice_dropdown.setProperty("lineToolDropdown", True)
                self.splice_dropdown.setArrowType(Qt.ArrowType.DownArrow)
                self.splice_dropdown.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
                self.splice_dropdown.setMenu(self.splice_menu)
                self.splice_button.setFixedSize(TOOLBAR_BUTTON_SIZE)
                self.splice_dropdown.setFixedSize(TOOLBAR_DROPDOWN_SIZE)
                layout.addWidget(self.splice_button)
                layout.addWidget(self.splice_dropdown)
                self.splice_tool_group.setFixedSize(TOOLBAR_BUTTON_SIZE.width() + TOOLBAR_DROPDOWN_SIZE.width(), TOOLBAR_BUTTON_SIZE.height())
                toolbar.addWidget(self.splice_tool_group)
                self.splice_action.toggled.connect(self._sync_splice_group)
            else:
                toolbar.addAction(action)
        self.pen_action.setChecked(True)

        toolbar = root_toolbar.add_group()

        self.rotate_action = QAction(tool_icon("rotate_clockwise"), "Rotate clockwise", self)
        self.rotate_action.setShortcut("Alt+C")
        self.rotate_action.triggered.connect(self.rotate_current_clockwise)
        toolbar.addAction(self.rotate_action)

        self.flip_horizontal_action = QAction(tool_icon("flip_horizontal"), "Flip horizontal", self)
        self.flip_horizontal_action.setShortcut("Alt+H")
        self.flip_horizontal_action.triggered.connect(self.flip_current_horizontal)
        toolbar.addAction(self.flip_horizontal_action)

        self.flip_vertical_action = QAction(tool_icon("flip_vertical"), "Flip vertical", self)
        self.flip_vertical_action.setShortcut("Alt+V")
        self.flip_vertical_action.triggered.connect(self.flip_current_vertical)
        toolbar.addAction(self.flip_vertical_action)

        self.resize_image_action = QAction(tool_icon("resize_down"), "Resize image", self)
        self.resize_image_action.setShortcut("Alt+S")
        self.resize_image_action.triggered.connect(self._show_resize_panel)
        toolbar.addAction(self.resize_image_action)

        self.style_action = QAction(self._style_icon(), "Line and color", self)
        self.style_action.triggered.connect(self._show_style_panel)
        toolbar.addAction(self.style_action)
        self.zoom_in_action = QAction(tool_icon("zoom_in"), "Zoom in", self)
        self.zoom_in_action.setShortcuts([QKeySequence("Ctrl++"), QKeySequence("Ctrl+=")])
        self.zoom_in_action.triggered.connect(self.zoom_in)

        self.zoom_out_action = QAction(tool_icon("zoom_out"), "Zoom out", self)
        self.zoom_out_action.setShortcuts([QKeySequence("Ctrl+-")])
        self.zoom_out_action.triggered.connect(self.zoom_out)

        self.zoom_reset_action = QAction("Reset zoom", self)
        self.zoom_reset_action.setShortcut(QKeySequence("Ctrl+Alt+0"))
        self.zoom_reset_action.triggered.connect(self.zoom_reset)
        self.addAction(self.zoom_reset_action)

        self.zoom_fit_action = QAction(tool_icon("zoom_fit"), self._tr("zoom_fit"), self)
        self.zoom_fit_action.setShortcut(QKeySequence("Ctrl+0"))
        self.zoom_fit_action.triggered.connect(self.zoom_fit)
        self.zoom_percent_action = QAction(self)
        self.zoom_percent_action.triggered.connect(self._show_zoom_panel)
        self.zoom_status = QWidget()
        self.zoom_status.setObjectName("zoomStatusGroup")
        self.zoom_status.setStyleSheet("QToolButton { padding: 2px; }")
        zoom_layout = QHBoxLayout(self.zoom_status)
        zoom_layout.setContentsMargins(0, 0, 0, 0)
        zoom_layout.setSpacing(2)
        for action in (self.zoom_in_action, self.zoom_out_action, self.zoom_fit_action, self.zoom_percent_action):
            button = QToolButton(self.zoom_status)
            button.setAutoRaise(True)
            button.setIconSize(QSize(16, 16))
            button.setFixedSize(24, 24)
            button.setDefaultAction(action)
            zoom_layout.addWidget(button)
            self.addAction(action)
            if action is self.zoom_percent_action:
                self.zoom_percent_button = button
        self.statusBar().addPermanentWidget(self.zoom_status)
        toolbar = root_toolbar.add_group()

        self.cursor_action = QAction(tool_icon("cursor", checked=False), "Include cursor", self)
        self.cursor_action.setCheckable(True)
        self.cursor_action.toggled.connect(self._set_include_cursor)
        toolbar.addAction(self.cursor_action)

        self.delay_action = QAction(self._delay_icon(), "Delay", self)
        self.delay_action.triggered.connect(self._show_delay_panel)
        toolbar.addAction(self.delay_action)

        self.screen_mode_action = QAction(self)
        self.screen_mode_action.setCheckable(True)
        self.screen_mode_action.setEnabled(sys.platform in {"win32", "darwin"})
        self.screen_mode_action.triggered.connect(self._request_screen_mode)
        self.screen_mode_group = None
        self.screen_mode_dropdown = None
        if sys.platform == "win32":
            self.screen_settings_menu = self._create_screen_settings_menu()
            self.screen_mode_group = QWidget()
            self.screen_mode_group.setObjectName("screenModeGroup")
            screen_layout = QHBoxLayout(self.screen_mode_group)
            screen_layout.setContentsMargins(0, 0, 0, 0)
            screen_layout.setSpacing(0)
            self.screen_mode_button = QToolButton()
            self.screen_mode_button.setProperty("lineToolMain", True)
            self.screen_mode_button.setDefaultAction(self.screen_mode_action)
            self.screen_mode_button.setFixedSize(TOOLBAR_BUTTON_SIZE)
            self.screen_mode_dropdown = QToolButton()
            self.screen_mode_dropdown.setObjectName("screenModeDropdown")
            self.screen_mode_dropdown.setProperty("lineToolDropdown", True)
            self.screen_mode_dropdown.setArrowType(Qt.ArrowType.DownArrow)
            self.screen_mode_dropdown.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self.screen_mode_dropdown.setMenu(self.screen_settings_menu)
            self.screen_mode_dropdown.setFixedSize(TOOLBAR_DROPDOWN_SIZE)
            screen_layout.addWidget(self.screen_mode_button)
            screen_layout.addWidget(self.screen_mode_dropdown)
            self.screen_mode_group.setFixedSize(
                TOOLBAR_BUTTON_SIZE.width() + TOOLBAR_DROPDOWN_SIZE.width(), TOOLBAR_BUTTON_SIZE.height(),
            )
            toolbar.addWidget(self.screen_mode_group)
        else:
            toolbar.addAction(self.screen_mode_action)
        self.screen_mode_action.setChecked(
            sys.platform in {"win32", "darwin"} and self.app_settings.value("capture/virtual_screen", False, type=bool)
        )
        self._set_screen_mode(self.screen_mode_action.isChecked())

        toolbar = root_toolbar.add_group()

        self.undo_action = QAction(tool_icon("undo"), "Undo", self)
        self.undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        self.undo_action.triggered.connect(lambda: self._current_canvas() and self._current_canvas().undo())
        toolbar.addAction(self.undo_action)

        self.copy_action = QAction(tool_icon("copy"), "Copy", self)
        self.copy_action.setShortcut(QKeySequence.StandardKey.Copy)
        self.copy_action.triggered.connect(self.copy_current)
        toolbar.addAction(self.copy_action)

        self.paste_action = QAction(self._tr("paste"), self)
        self.paste_action.setShortcut(QKeySequence.StandardKey.Paste)
        self.paste_action.triggered.connect(self.paste_image)
        self.addAction(self.paste_action)

        self.save_action = QAction(tool_icon("save"), "Save", self)
        self.save_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_action.triggered.connect(self.save_current)
        toolbar.addAction(self.save_action)

        self.save_as_action = QAction(tool_icon("save_as"), "Save As", self)
        self.save_as_action.setShortcut(QKeySequence.StandardKey.SaveAs)
        self.save_as_action.triggered.connect(self.save_current_as)
        toolbar.addAction(self.save_as_action)

        self.rename_action = QAction("Rename", self)
        self.rename_action.setShortcut(QKeySequence("Return" if sys.platform == "darwin" else "F2"))
        self.rename_action.triggered.connect(self.rename_current)
        self.addAction(self.rename_action)

        self.toolbar_right_spacer = QWidget()
        self.toolbar_right_spacer.setObjectName("toolbarRightSpacer")
        self.toolbar_right_spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        root_toolbar.addWidget(self.toolbar_right_spacer)

        self.hotkey_action = QAction(tool_icon("keyboard"), "Capture shortcuts", self)
        self.hotkey_action.triggered.connect(self._show_hotkey_panel)

        self.theme_action = QAction(self._theme_icon(), "Theme: follow system", self)
        self.theme_action.triggered.connect(self._cycle_theme)

        self.language_action = QAction(tool_icon("language", badge="system"), "Language", self)
        self.language_action.triggered.connect(self._cycle_language)
        self.settings_actions = (self.hotkey_action, self.language_action, self.theme_action)
        self.toolbar_more_button = MoreToolsButton()
        self.toolbar_more_button.setObjectName("toolbarMoreButton")
        self.toolbar_more_button.setText("…")
        self.toolbar_more_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.toolbar_more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.toolbar_more_button.setFixedSize(TOOLBAR_BUTTON_SIZE)
        self.toolbar_more_button.setStyleSheet("QToolButton#toolbarMoreButton { border-radius: 8px; }")
        self.toolbar_settings_menu = QMenu(self)
        self.toolbar_settings_menu.setObjectName("toolbarSettingsMenu")
        self.toolbar_settings_menu.addActions(self.settings_actions)
        # The only place that always shows the running version.
        self.toolbar_settings_menu.addSeparator()
        self.about_version_action = QAction(self._tr("about_menu_item", version=__version__), self)
        self.about_version_action.setMenuRole(QAction.MenuRole.NoRole)
        self.about_version_action.triggered.connect(self._show_about)
        self.toolbar_settings_menu.addAction(self.about_version_action)
        self.toolbar_more_button.setMenu(self.toolbar_settings_menu)
        add_edge_space()
        toolbar = root_toolbar
        for action in toolbar.actions():
            button = toolbar.widgetForAction(action)
            if isinstance(button, QToolButton):
                button.setFixedSize(TOOLBAR_BUTTON_SIZE)
        self.line_button.setFixedSize(TOOLBAR_BUTTON_SIZE)
        # Reserve three digits and a percent sign, with the same 7 px per side
        # (6 px padding + 1 px border) as the icon buttons.
        metrics = self.zoom_percent_button.fontMetrics()
        digit = max("0123456789", key=metrics.horizontalAdvance)
        self.zoom_percent_button.setFixedWidth(metrics.horizontalAdvance(digit * 3 + "%") + 14)
        self.line_end_button.setFixedSize(TOOLBAR_DROPDOWN_SIZE)
        self.line_tool_group.setFixedSize(
            TOOLBAR_BUTTON_SIZE.width() + TOOLBAR_DROPDOWN_SIZE.width(),
            TOOLBAR_BUTTON_SIZE.height(),
        )
        toolbar.configure_overflow(lambda menu: self._populate_toolbar_overflow(toolbar, menu))
        for group in toolbar.groups:
            group.ensurePolished()
            group.setFixedWidth(group.sizeHint().width())
        # Keep shortcuts active even when the owning toolbar group overflows.
        for action in toolbar.actions() + self.tool_group.actions():
            if not action.isSeparator() and not isinstance(action, QWidgetAction):
                self.addAction(action)
        if self.custom_titlebar:
            from fshot.window_chrome import WindowsChrome
            self.chrome = WindowsChrome(self, toolbar, self.toolbar_more_button)
            self.setMenuWidget(self.chrome)
        else:
            bar = QWidget(self)
            bar.setFixedHeight(42)
            layout = QHBoxLayout(bar)
            layout.setContentsMargins(0, 0, 12, 0)
            layout.setSpacing(0)
            layout.addWidget(toolbar, 1)
            layout.addWidget(self.toolbar_more_button)
            self.setMenuWidget(bar)
        self.mac_titlebar = None
        if sys.platform == "darwin" and QApplication.platformName() == "cocoa":
            from fshot.platforms.macos_titlebar import MacTitleBar

            self.mac_titlebar = MacTitleBar(
                self, toolbar, self.toolbar_edge_spacers, self.toolbar_right_spacer,
            )
        self._refresh_toolbar_icons()

    def _populate_toolbar_overflow(self, toolbar: QToolBar, menu: QMenu) -> None:
        menu.clear()
        for group in toolbar.groups:
            if group.isVisible():
                continue
            row = QToolBar(menu)
            row.setObjectName("toolbarOverflowGroup")
            row.setMovable(False)
            row.setFloatable(False)
            row.setFixedHeight(42)
            row.setStyleSheet("QToolBar#toolbarOverflowGroup { padding: 4px; spacing: 4px; border: 0; background: transparent; }")
            for action in group.actions():
                if not action.isVisible():
                    continue
                source = group.widgetForAction(action)
                if isinstance(source, QToolButton):
                    row.addWidget(OverflowToolButton(source, menu))
                elif source is not None:
                    # Preserve split controls: main button and dropdown touch.
                    control = QWidget()
                    layout = QHBoxLayout(control)
                    layout.setContentsMargins(0, 0, 0, 0)
                    layout.setSpacing(0)
                    for button in source.findChildren(QToolButton, options=Qt.FindChildOption.FindDirectChildrenOnly):
                        layout.addWidget(OverflowToolButton(button, menu))
                    row.addWidget(control)
            if menu.actions():
                menu.addSeparator()
            entry = QWidgetAction(menu)
            entry.setDefaultWidget(row)
            menu.addAction(entry)

    def _tool_action(self, text: str, shortcut: str, tool: Tool, icon_name: str) -> QAction:
        action = QAction(tool_icon(icon_name), text, self)
        action.setCheckable(True)
        action.setShortcut(shortcut)
        action.triggered.connect(lambda: self.set_active_tool(tool))
        return action

    def _set_shape_style(self, shape: ShapeStyle) -> None:
        self.settings.shape_style = shape
        self.rect_action.setChecked(True)
        self.set_active_tool(Tool.RECTANGLE)
        self._refresh_shape_menu()

    def _sync_shape_group(self, checked: bool) -> None:
        self.shape_dropdown.setProperty("lineSelected", checked)
        self.shape_dropdown.style().unpolish(self.shape_dropdown)
        self.shape_dropdown.style().polish(self.shape_dropdown)

    def _sync_splice_group(self, checked: bool) -> None:
        self.splice_dropdown.setProperty("lineSelected", checked)
        self.splice_dropdown.style().unpolish(self.splice_dropdown)
        self.splice_dropdown.style().polish(self.splice_dropdown)

    def _populate_splice_menu(self) -> None:
        """Fill the "cut and join" options; every change applies to the next cut at once."""
        options = self.settings
        menu = self.splice_menu
        menu.clear()
        panel = QWidget(menu)
        panel.setObjectName("splicePanel")
        layout = QGridLayout(panel)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setHorizontalSpacing(10)
        layout.setVerticalSpacing(8)

        gap = ArrowSpinBox()
        gap.setRange(0, MAX_GAP)
        gap.setSuffix(" px")
        gap.setMinimumWidth(110)
        gap.setValue(options.splice_gap)
        wave = CheckBox(self._tr("splice_wave"))
        wave.setChecked(options.splice_wave)
        amplitude_label = QLabel(self._tr("splice_amplitude"))
        amplitude = ArrowSpinBox()
        amplitude.setRange(0, 100)
        amplitude.setSuffix(" %")
        amplitude.setMinimumWidth(110)
        amplitude.setValue(options.splice_wave_amplitude)
        color_label = QLabel(self._tr("splice_color"))
        color_button = QPushButton()
        color_button.setAutoDefault(False)
        reset_button = QPushButton(self._tr("splice_reset"))
        reset_button.setAutoDefault(False)

        def show_color() -> None:
            swatch = QPixmap(16, 16)
            swatch.fill(options.splice_wave_color)
            color_button.setIcon(QIcon(swatch))
            color_button.setText(options.splice_wave_color.name().upper())

        def update_enabled() -> None:
            # Lines only fit in a gap of a few pixels.
            usable = wave.isChecked() and gap.value() >= 3
            for widget in (amplitude_label, amplitude, color_label, color_button):
                widget.setEnabled(usable)

        def set_gap(value: int) -> None:
            options.splice_gap = value
            update_enabled()

        def set_wave(checked: bool) -> None:
            options.splice_wave = checked
            update_enabled()

        def choose_color() -> None:
            color = QColorDialog.getColor(options.splice_wave_color, self, self._tr("splice_color_dialog"))
            if color.isValid():
                options.splice_wave_color = color
                show_color()

        def reset() -> None:
            options.reset_splice()
            gap.setValue(options.splice_gap)
            wave.setChecked(options.splice_wave)
            amplitude.setValue(options.splice_wave_amplitude)
            show_color()
            update_enabled()

        gap.valueChanged.connect(set_gap)
        wave.toggled.connect(set_wave)
        amplitude.valueChanged.connect(lambda value: setattr(options, "splice_wave_amplitude", value))
        color_button.clicked.connect(choose_color)
        reset_button.clicked.connect(reset)
        layout.addWidget(QLabel(self._tr("splice_gap")), 0, 0)
        layout.addWidget(gap, 0, 1)
        layout.addWidget(wave, 1, 0, 1, 2)
        layout.addWidget(amplitude_label, 2, 0)
        layout.addWidget(amplitude, 2, 1)
        layout.addWidget(color_label, 3, 0)
        layout.addWidget(color_button, 3, 1)
        layout.addWidget(reset_button, 4, 0, 1, 2)
        show_color()
        update_enabled()

        action = QWidgetAction(menu)
        action.setDefaultWidget(panel)
        menu.addAction(action)

    def _refresh_shape_menu(self) -> None:
        for shape, action in self.shape_actions.items():
            action.setText(self._tr(shape.value))
            action.setIcon(tool_icon(shape.value, dark=self._is_dark_theme()))
            action.setChecked(self.settings.shape_style is shape)
        label = self._tr(self.settings.shape_style.value)
        self.rect_action.setText(label)
        self.rect_action.setToolTip(self._tooltip_with_shortcuts(label, self.rect_action))
        self.rect_action.setIcon(tool_icon(self.settings.shape_style.value, dark=self._is_dark_theme()))
        self.shape_dropdown.setToolTip(self._tr("shape_settings"))

    def _create_line_end_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.setObjectName("lineEndMenu")
        self.line_style_actions = {}
        group = QActionGroup(menu)
        group.setExclusive(True)
        for start in LineEndStyle:
            for end in LineEndStyle:
                action = QAction(menu)
                action.setCheckable(True)
                action.setData((start.value, end.value))
                group.addAction(action)
                button = QToolButton(menu)
                button.setDefaultAction(action)
                button.setIconSize(QSize(64, 24))
                button.setMinimumSize(88, 32)
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                row = QWidgetAction(menu)
                row.setDefaultWidget(button)
                menu.addAction(row)
                action.triggered.connect(menu.close)
                action.triggered.connect(
                    lambda checked=False, start=start, end=end: self._set_line_styles(start, end)
                )
                self.line_style_actions[start, end] = action
        self._refresh_line_end_panel()
        return menu

    def _refresh_line_end_panel(self) -> None:
        for (start, end), action in self.line_style_actions.items():
            label = self._tr(
                "line_combination",
                start=self._tr(f"line_end_{start.value}"),
                end=self._tr(f"line_end_{end.value}"),
            )
            action.setToolTip(label)
            action.setText("")
            action.setIcon(line_combination_icon(start.value, end.value, dark=self._is_dark_theme()))
            action.setChecked((start, end) == (
                self.settings.line_start_style, self.settings.line_end_style))

    def _set_line_styles(self, start: LineEndStyle, end: LineEndStyle) -> None:
        self.settings.line_start_style = start
        self.settings.line_end_style = end
        self.line_action.setIcon(self._line_icon())
        self._refresh_line_end_panel()

    def _sync_line_tool_group(self, checked: bool) -> None:
        self.line_end_button.setProperty("lineSelected", checked)
        self.line_end_button.style().unpolish(self.line_end_button)
        self.line_end_button.style().polish(self.line_end_button)

    def _show_resize_panel(self) -> None:
        menu = self._create_resize_menu()
        menu.exec(self.mapToGlobal(self._toolbar_anchor(self.resize_image_action)))

    def _create_resize_menu(self) -> QMenu:
        menu = ReturnSubmitMenu(self)
        menu.setObjectName("resizeImageMenu")
        panel = QWidget(menu)
        panel.setObjectName("resizeImagePanel")
        layout = QGridLayout(panel)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setHorizontalSpacing(10)
        layout.setVerticalSpacing(8)

        label = QLabel(self._tr("resize_percent"))
        percent = ArrowSpinBox()
        percent.setObjectName("resizePercentSpin")
        percent.setRange(1, 99)
        percent.setSuffix(" %")
        percent.setMinimumWidth(110)
        percent.setValue(self._resize_percent)
        apply_button = QPushButton(self._tr("resize_apply"))
        apply_button.setObjectName("resizeApplyButton")
        apply_button.setAutoDefault(False)
        apply_button.setDefault(False)

        def apply_resize(_checked: bool = False) -> None:
            self._apply_resize_percent(percent.value(), menu)

        apply_button.clicked.connect(apply_resize)
        menu.submitted.connect(apply_resize)
        layout.addWidget(label, 0, 0)
        layout.addWidget(percent, 0, 1)
        layout.addWidget(apply_button, 1, 0, 1, 2)

        action = QWidgetAction(menu)
        action.setDefaultWidget(panel)
        menu.addAction(action)
        return menu

    def _apply_resize_percent(self, percent: int, menu: QMenu | None = None) -> None:
        canvas = self._current_canvas()
        if canvas is None:
            return
        self._resize_percent = percent
        canvas.scale_down(percent)
        if menu is not None:
            menu.close()

    def _show_style_panel(self) -> None:
        menu = QMenu(self)
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        # While an annotation is selected, the panel shows and edits that object
        # (as well as the defaults used for the next drawing).
        canvas = self._current_canvas()
        selected = canvas.selected_annotation if canvas is not None else None
        shown_width = round(selected.style_width) if selected is not None and selected.supports_width else self.settings.line_width
        shown_width = max(1, min(48, shown_width))
        width_row = QHBoxLayout()
        width_row.addWidget(QLabel(self._tr("width")))
        width_slider = QSlider(Qt.Orientation.Horizontal)
        width_slider.setRange(1, 48)
        width_slider.setValue(shown_width)
        width_spin = ArrowSpinBox()
        width_spin.setRange(1, 48)
        width_spin.setValue(shown_width)
        width_slider.valueChanged.connect(width_spin.setValue)
        width_spin.valueChanged.connect(width_slider.setValue)
        width_spin.valueChanged.connect(self._set_line_width)
        if selected is not None and not selected.supports_width:
            width_slider.setEnabled(False)
            width_spin.setEnabled(False)
        width_row.addWidget(width_slider)
        width_row.addWidget(width_spin)
        layout.addLayout(width_row)

        swatches = QGridLayout()
        colors = [
            "#000000",
            "#212529",
            "#343a40",
            "#495057",
            "#868e96",
            "#adb5bd",
            "#ced4da",
            "#ffffff",
            "#fff5f5",
            "#ffe3e3",
            "#ffc9c9",
            "#ff8787",
            "#fa5252",
            "#e03131",
            "#c92a2a",
            "#fff4e6",
            "#ffe8cc",
            "#ffc078",
            "#ff922b",
            "#f76707",
            "#e8590c",
            "#fff9db",
            "#fff3bf",
            "#ffe066",
            "#ffd43b",
            "#fab005",
            "#f08c00",
            "#ebfbee",
            "#d3f9d8",
            "#8ce99a",
            "#51cf66",
            "#37b24d",
            "#2b8a3e",
            "#e6fcf5",
            "#c3fae8",
            "#63e6be",
            "#20c997",
            "#0ca678",
            "#087f5b",
            "#e3fafc",
            "#c5f6fa",
            "#66d9e8",
            "#22b8cf",
            "#15aabf",
            "#0b7285",
            "#e7f5ff",
            "#d0ebff",
            "#74c0fc",
            "#339af0",
            "#228be6",
            "#1971c2",
            "#edf2ff",
            "#dbe4ff",
            "#91a7ff",
            "#5c7cfa",
            "#4263eb",
            "#364fc7",
            "#f3f0ff",
            "#e5dbff",
            "#b197fc",
            "#845ef7",
            "#7048e8",
            "#5f3dc4",
            "#f8f0fc",
            "#eebefa",
            "#da77f2",
            "#be4bdb",
            "#ae3ec9",
            "#862e9c",
            "#fff0f6",
            "#fcc2d7",
            "#f783ac",
            "#f06595",
            "#d6336c",
            "#a61e4d",
        ]
        for index, value in enumerate(colors):
            button = QPushButton()
            button.setFixedSize(18, 18)
            button.setStyleSheet(f"background: {value}; border: 0; border-radius: 2px;")
            button.clicked.connect(lambda _checked=False, color=value: self._set_line_color(QColor(color)))
            swatches.addWidget(button, index // 12, index % 12)
        layout.addLayout(swatches)

        custom_button = QPushButton(self._tr("custom_color"))
        custom_button.clicked.connect(self._choose_custom_line_color)
        layout.addWidget(custom_button)

        action = QWidgetAction(menu)
        action.setDefaultWidget(panel)
        menu.addAction(action)
        menu.exec(self.mapToGlobal(self._toolbar_anchor(self.style_action)))

    def _show_delay_panel(self) -> None:
        menu = self._create_delay_menu()
        menu.exec(self.mapToGlobal(self._toolbar_anchor(self.delay_action)))

    def _create_delay_menu(self) -> QMenu:
        menu = QMenu(self)
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        row = QHBoxLayout()
        for seconds in (0, 1, 3, 5):
            button = QPushButton(self._tr("off") if seconds == 0 else f"{seconds}s")
            button.setCheckable(True)
            button.setChecked(self.capture_settings.delay_seconds == seconds)
            button.clicked.connect(lambda _checked=False, value=seconds, popup=menu: self._set_delay(value, popup))
            row.addWidget(button)
        layout.addLayout(row)
        custom_row = QHBoxLayout()
        custom_row.addWidget(QLabel(self._tr("custom")))
        custom = ArrowSpinBox()
        custom.setRange(0, 60)
        custom.setSuffix(" s")
        custom.setValue(round(self.capture_settings.delay_seconds))
        custom.valueChanged.connect(lambda value: self._set_delay(float(value), None))
        custom_row.addWidget(custom)
        layout.addLayout(custom_row)
        action = QWidgetAction(menu)
        action.setDefaultWidget(panel)
        menu.addAction(action)
        return menu

    def _create_screen_settings_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.setObjectName("virtualScreenSettingsMenu")
        menu.aboutToShow.connect(lambda: self._populate_screen_settings_menu(menu))
        self._populate_screen_settings_menu(menu)
        return menu

    def _populate_screen_settings_menu(self, menu: QMenu) -> None:
        menu.clear()
        menu.setTitle(self._tr("virtual_repaint_wait"))
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        layout.addWidget(QLabel(self._tr("virtual_repaint_wait")))
        repaint = ArrowSpinBox()
        repaint.setObjectName("virtualRepaintWait")
        repaint.setRange(0, 10000)
        repaint.setSingleStep(100)
        repaint.setSuffix(" ms")
        repaint.setMinimumWidth(130)
        repaint.setValue(round(self.capture_settings.virtual_repaint_seconds * 1000))
        repaint.valueChanged.connect(lambda value: self._set_virtual_repaint_wait(value / 1000))
        layout.addWidget(repaint)
        hint = QLabel(self._tr("virtual_repaint_help"))
        hint.setWordWrap(True)
        hint.setMaximumWidth(320)
        layout.addWidget(hint)
        action = QWidgetAction(menu)
        action.setDefaultWidget(panel)
        menu.addAction(action)

    def configure_hotkeys(
        self,
        bindings,
        validator: Callable,
        applier: Callable,
    ) -> None:
        self.hotkey_bindings = dict(bindings)
        self._hotkey_validator = validator
        self._hotkey_applier = applier

    def _show_hotkey_panel(self) -> None:
        menu = self._create_hotkey_menu()
        menu.exec(self.mapToGlobal(self._toolbar_anchor(self.hotkey_action)))

    def _create_hotkey_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.setObjectName("hotkeyMenu")
        panel = QWidget()
        panel.setObjectName("hotkeyPanel")
        layout = QGridLayout(panel)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setHorizontalSpacing(10)
        layout.setVerticalSpacing(7)
        for column, key in enumerate(("capture_type", "ctrl", "shift", "alt", "letter")):
            layout.addWidget(QLabel(self._tr(key)), 0, column)

        controls = {}
        mode_keys = {
            CaptureMode.ACTIVE_WINDOW: "capture_active_window",
            CaptureMode.REGION: "capture_region",
            CaptureMode.FULLSCREEN: "capture_fullscreen",
            CaptureMode.WINDOW_UNDER_CURSOR: "capture_window_under_cursor",
            HotkeyAction.REPEAT: "capture_repeat",
        }
        for row, mode in enumerate(HOTKEY_ACTIONS, start=1):
            combination = self.hotkey_bindings[mode]
            ctrl = CheckBox()
            shift = CheckBox()
            alt = CheckBox()
            letter = QComboBox()
            ctrl.setObjectName(f"{mode.value}Ctrl")
            shift.setObjectName(f"{mode.value}Shift")
            alt.setObjectName(f"{mode.value}Alt")
            letter.setObjectName(f"{mode.value}Letter")
            letter.addItems(string.ascii_uppercase)
            ctrl.setChecked(combination.ctrl)
            shift.setChecked(combination.shift)
            alt.setChecked(combination.alt)
            letter.setCurrentText(combination.letter)
            controls[mode] = (ctrl, shift, alt, letter)
            layout.addWidget(QLabel(self._tr(mode_keys[mode])), row, 0)
            layout.addWidget(ctrl, row, 1, Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(shift, row, 2, Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(alt, row, 3, Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(letter, row, 4)

        warning = QLabel()
        warning.setObjectName("hotkeyWarning")
        warning.setWordWrap(True)
        warning.setStyleSheet(f"color: {self.palette().color(QPalette.ColorRole.BrightText).name()};")
        layout.addWidget(warning, len(HOTKEY_ACTIONS) + 1, 0, 1, 5)
        buttons = QHBoxLayout()
        default_button = QPushButton(self._tr("use_defaults"))
        default_button.setObjectName("hotkeyDefaultButton")
        buttons.addWidget(default_button)
        buttons.addStretch()
        ok_button = QPushButton(self._tr("ok"))
        ok_button.setObjectName("hotkeyOkButton")
        cancel_button = QPushButton(self._tr("cancel"))
        cancel_button.setObjectName("hotkeyCancelButton")
        buttons.addWidget(ok_button)
        buttons.addWidget(cancel_button)
        layout.addLayout(buttons, len(HOTKEY_ACTIONS) + 2, 0, 1, 5)

        def selected_bindings():
            return {
                mode: HotkeyCombination(
                    letter.currentText(), ctrl.isChecked(), shift.isChecked(), alt.isChecked()
                )
                for mode, (ctrl, shift, alt, letter) in controls.items()
            }

        def update_state() -> None:
            for ctrl, shift, alt, _letter in controls.values():
                has_primary_modifier = ctrl.isChecked() or alt.isChecked()
                if not has_primary_modifier and shift.isChecked():
                    shift.setChecked(False)
                shift.setEnabled(has_primary_modifier)
            if self._hotkey_validator is None:
                valid, message = True, ""
            else:
                valid, message = self._hotkey_validator(selected_bindings())
            warning.setText(message)
            warning.setVisible(not valid)
            ok_button.setEnabled(valid)

        def apply() -> None:
            if self._hotkey_applier is None:
                menu.close()
                return
            valid, message = self._hotkey_applier(selected_bindings())
            if valid:
                menu.close()
                return
            warning.setText(message)
            warning.show()
            ok_button.setEnabled(False)

        def use_defaults() -> None:
            for mode, combination in default_hotkeys().items():
                ctrl, shift, alt, letter = controls[mode]
                ctrl.setChecked(combination.ctrl)
                alt.setChecked(combination.alt)
                shift.setChecked(combination.shift)
                letter.setCurrentText(combination.letter)
            update_state()

        for ctrl, shift, alt, letter in controls.values():
            ctrl.toggled.connect(update_state)
            shift.toggled.connect(update_state)
            alt.toggled.connect(update_state)
            letter.currentTextChanged.connect(update_state)
        ok_button.clicked.connect(apply)
        cancel_button.clicked.connect(menu.close)
        default_button.clicked.connect(use_defaults)
        action = QWidgetAction(menu)
        action.setDefaultWidget(panel)
        menu.addAction(action)
        update_state()
        return menu

    def _cycle_theme(self) -> None:
        modes = (ThemeMode.SYSTEM, ThemeMode.LIGHT, ThemeMode.DARK)
        index = modes.index(self.theme_manager.mode)
        self.theme_manager.set_mode(modes[(index + 1) % len(modes)])

    def _cycle_language(self) -> None:
        modes = (LanguageMode.SYSTEM, LanguageMode.ZH_TW, LanguageMode.EN)
        index = modes.index(self.language_manager.mode)
        self.language_manager.set_mode(modes[(index + 1) % len(modes)])

    def _apply_to_selection(self, **style) -> None:
        canvas = self._current_canvas()
        if canvas is not None:
            canvas.apply_style(**style)

    def _set_line_width(self, width: int) -> None:
        self.settings.line_width = width
        self.style_action.setIcon(self._style_icon())
        self._apply_to_selection(width=width)

    def _set_line_color(self, color: QColor) -> None:
        self.settings.color = color
        self.style_action.setIcon(self._style_icon())
        self._apply_to_selection(color=color)

    def _choose_custom_line_color(self) -> None:
        color = QColorDialog.getColor(self.settings.color, self, self._tr("line_color_dialog"))
        if color.isValid():
            self._set_line_color(color)

    def _set_delay(self, seconds: float, popup: QMenu | None) -> None:
        self.capture_settings.delay_seconds = seconds
        self.delay_action.setToolTip(self._tr("delay_value", seconds=seconds))
        self.delay_action.setIcon(self._delay_icon())
        if popup is not None:
            popup.close()

    def _set_virtual_repaint_wait(self, seconds: float) -> None:
        seconds = virtual_repaint_seconds(seconds)
        self.capture_settings.virtual_repaint_seconds = seconds
        self.app_settings.setValue("capture/virtual_repaint_seconds", seconds)

    def _request_screen_mode(self, checked: bool) -> None:
        self.screen_mode_action.setEnabled(False)
        try:
            was_virtual = self.capture_settings.virtual_screen
            if checked and self.screen_mode_validator is not None:
                checked = self.screen_mode_validator()
            self.screen_mode_action.setChecked(checked)
            self._set_screen_mode(checked)
            if was_virtual and not checked and self.screen_mode_released is not None:
                self.screen_mode_released()
        finally:
            self.screen_mode_action.setEnabled(sys.platform in {"win32", "darwin"})

    def _set_screen_mode(self, checked: bool) -> None:
        self.capture_settings.virtual_screen = checked
        self.app_settings.setValue("capture/virtual_screen", checked)
        label = self._tr("capture_screen_virtual" if checked else "capture_screen_physical")
        self.screen_mode_action.setText(label)
        help_key = "mac_virtual_help" if sys.platform == "darwin" else "capture_screen_help"
        self.screen_mode_action.setToolTip(label + "\n" + self._tr(help_key))
        self.screen_mode_action.setIcon(tool_icon("screen_mode", checked=checked, dark=self._is_dark_theme()))
        if self.screen_mode_dropdown is not None:
            self.screen_mode_dropdown.setProperty("lineSelected", checked)
            self.screen_mode_dropdown.style().unpolish(self.screen_mode_dropdown)
            self.screen_mode_dropdown.style().polish(self.screen_mode_dropdown)

    def _set_include_cursor(self, checked: bool) -> None:
        self.capture_settings.include_cursor = checked
        self.cursor_action.setIcon(tool_icon("cursor", checked=checked, dark=self._is_dark_theme()))
        self.cursor_action.setToolTip(
            self._tr("include_cursor_on") if checked else self._tr("include_cursor_off")
        )

    def rename_current(self) -> None:
        self._start_tab_rename(self.tabs.currentIndex())

    def _start_tab_rename(self, index: int) -> None:
        doc = self.documents.get(index)
        if doc is None or doc.path is None:
            return
        self._rename_tab_index = index
        self.tabs.setCurrentIndex(index)
        self._position_tab_name_editor()
        self._tab_name_editor.setText(doc.path.stem)
        self._tab_name_editor.show()
        self._tab_name_editor.raise_()
        self._tab_name_editor.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self._tab_name_editor.selectAll()
        self.rename_action.setEnabled(False)

    def _position_tab_name_editor(self) -> None:
        index = self._rename_tab_index
        if index is None:
            return
        tab_bar = self.tabs.tabBar()
        rect = tab_bar.tabRect(index)
        left = tab_bar.tabButton(index, QTabBar.ButtonPosition.LeftSide)
        right = tab_bar.tabButton(index, QTabBar.ButtonPosition.RightSide)
        left_width = left.width() if left is not None and left.isVisible() else 0
        right_width = right.width() if right is not None and right.isVisible() else 0
        rect.adjust(left_width + 4, 2, -(right_width + 4), -2)
        self._tab_name_editor.setGeometry(rect)

    def _commit_tab_rename(self) -> None:
        if self._rename_commit_active:
            return
        self._rename_commit_active = True
        try:
            self._try_commit_tab_rename()
        finally:
            self._rename_commit_active = False

    def _try_commit_tab_rename(self) -> None:
        index = self._rename_tab_index
        if index is None:
            return
        doc = self.documents.get(index)
        name = self._tab_name_editor.text().strip()
        if doc is None or doc.path is None:
            self._finish_tab_rename()
            return
        if not name or name in {".", ".."} or "/" in name or "\\" in name:
            MessageDialog.warning(self, "FShot", self._tr("rename_invalid"))
            self._tab_name_editor.setFocus(Qt.FocusReason.OtherFocusReason)
            self._tab_name_editor.selectAll()
            return

        source = doc.path
        if editable_png.is_editable_path(source):
            name = editable_png.with_marker(name)  # keep the ".fshot" reminder in the name
        target = source.with_name(f"{name}{source.suffix}")
        if target.name == source.name:
            self._finish_tab_rename()
            return
        try:
            target_is_other_file = target.exists() and not target.samefile(source)
        except OSError:
            target_is_other_file = target.exists()
        if target_is_other_file:
            MessageDialog.warning(self, "FShot", self._tr("rename_exists", name=target.name))
            self._tab_name_editor.setFocus(Qt.FocusReason.OtherFocusReason)
            self._tab_name_editor.selectAll()
            return
        try:
            source.rename(target)
        except OSError:
            MessageDialog.warning(self, "FShot", self._tr("rename_failed", path=source))
            self._tab_name_editor.setFocus(Qt.FocusReason.OtherFocusReason)
            self._tab_name_editor.selectAll()
            return
        doc.mark_renamed(target)
        self._finish_tab_rename()
        self._refresh_tabs()

    def _cancel_tab_rename(self) -> None:
        if self._rename_tab_index is not None:
            self._finish_tab_rename()

    def _finish_tab_rename(self) -> None:
        self._rename_tab_index = None
        self._tab_name_editor.hide()
        self._update_actions()

    def _save_to_path(self, doc: ShotDocument, path: Path) -> bool:
        canvas = doc.image
        suffix = path.suffix.lower()
        image = canvas.export_image()
        if editable_png.is_editable_path(path) and (canvas.annotations or canvas.has_picture_history):
            if not self._confirm_editable_save(canvas):
                return False
            if not self._write_editable_png(canvas, image, path):
                return False
            return self._finish_save(doc, path)
        formats = {
            ".bmp": "BMP",
            ".jpeg": "JPG",
            ".jpg": "JPG",
            ".png": "PNG",
            ".tif": "TIFF",
            ".tiff": "TIFF",
            ".webp": "WEBP",
        }
        fmt = formats.get(suffix, "PNG")
        if not image.save(str(path), fmt):
            MessageDialog.warning(self, "FShot", self._tr("save_failed", path=path))
            return False
        return self._finish_save(doc, path)

    def _finish_save(self, doc: ShotDocument, path: Path) -> bool:
        doc.mark_saved(path)
        self.app_settings.setValue(LAST_SAVE_DIRECTORY_KEY, str(path.parent))
        self._refresh_tabs()
        return True

    def _editable_save_warning(self, canvas: ImageCanvas) -> str | None:
        """What the file will give back to whoever receives it, or ``None`` when nothing.

        The file holds the original pixels (under any mosaic) and the picture from
        before each kept edit, so a mosaic or a crop or cut that took content out of
        view has not really removed it. Each cause is listed by the operation."""
        causes = []
        if any(isinstance(item, MosaicAnnotation) for item in canvas.annotations):
            causes.append(self._tr("editable_warning_mosaic"))
        for kind in editable_png.removed_content_edits(canvas.history):
            causes.append(self._tr(f"editable_warning_{kind or 'unknown'}"))
        if not causes:
            return None
        bullets = "\n".join(f"•  {cause}" for cause in causes)
        return f"{self._tr('editable_warning_intro')}\n\n{bullets}\n\n{self._tr('editable_warning_outro')}"

    def _confirm_editable_save(self, canvas: ImageCanvas) -> bool:
        message = self._editable_save_warning(canvas)
        if message is None:
            return True
        answer = MessageDialog.question(
            self,
            "FShot",
            message,
            MessageDialog.StandardButton.Yes | MessageDialog.StandardButton.No,
            MessageDialog.StandardButton.No,
        )
        return answer == MessageDialog.StandardButton.Yes

    def _write_editable_png(self, canvas: ImageCanvas, flattened, path: Path) -> bool:
        temporary = path.with_name(path.name + ".tmp")
        try:
            data = editable_png.build(canvas.image, flattened, canvas.annotations, canvas.history)
            temporary.write_bytes(data)
            os.replace(temporary, path)
        except (OSError, ValueError):
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            MessageDialog.warning(self, "FShot", self._tr("save_failed", path=path))
            return False
        return True

    def _current_area(self) -> QScrollArea | None:
        widget = self.tabs.currentWidget()
        return widget if isinstance(widget, QScrollArea) else None

    def _current_canvas(self) -> ImageCanvas | None:
        area = self._current_area()
        if area is None:
            return None
        widget = area.widget()
        return widget if isinstance(widget, ImageCanvas) else None

    def _current_doc(self) -> ShotDocument | None:
        return self.documents.get(self.tabs.currentIndex())

    def _mark_current_dirty(self) -> None:
        sender = self.sender()
        doc = next((doc for doc in self._all_documents() if doc.image is sender), None)
        if doc is None:
            doc = self._current_doc()
        if doc:
            doc.mark_dirty()
        self._refresh_tabs()

    def _current_changed(self, _index: int) -> None:
        if self._rename_tab_index is not None and self._rename_tab_index != _index:
            self._cancel_tab_rename()
        canvas = self._current_canvas()
        if canvas is not None:
            canvas.set_tool(self.active_tool)
        self._update_title()
        self._update_actions()

    def _close_tab(self, index: int) -> None:
        if self._rename_tab_index is not None:
            self._cancel_tab_rename()
        doc = self.documents.get(index)
        if doc is None:
            return
        if (doc.is_dirty and not getattr(self, "_batch_discard", False)
                and not self._confirm_unsaved([doc], "close_discard_tab")):
            return
        # "Don't save any" has already removed this page along with all others.
        if self.documents.get(index) is not doc:
            return
        page = self.tabs.widget(index)
        self.tabs.blockSignals(True)
        self.tabs.removeTab(index)
        self._reindex_documents(index)
        self.tabs.blockSignals(False)
        page.deleteLater()
        if not self.tabs.count() and len(self.workspace.panes) > 1:
            empty = self.tabs
            self._activate_pane(next(p for p in self.workspace.panes if p is not empty))
            self.workspace.remove_empty(empty)
        self._refresh_tabs()

    # ------------------------------------------------------------- context menus

    def _canvas_context_menu(self, canvas: ImageCanvas, global_pos: QPoint) -> None:
        for pane in self.workspace.panes:
            for index in range(pane.count()):
                area = pane.widget(index)
                if isinstance(area, QScrollArea) and area.widget() is canvas:
                    self._activate_pane(pane)
                    pane.setCurrentIndex(index)
                    break
            else:
                continue
            break
        else:
            return
        menu = QMenu(self)
        menu.setObjectName("contextMenu")
        if canvas.selected_annotation is not None:
            # Only what acts on the object: the image-wide commands would read as object ones.
            item = canvas.selected_annotation
            if isinstance(item, TextAnnotation):
                menu.addAction(self.text_action.icon(), self._tr("edit_text"), canvas.edit_selected_text)
                label = "text_color"
            else:
                label = "mosaic_size" if isinstance(item, MosaicAnnotation) else "line_color"
            menu.addAction(self.style_action.icon(), self._tr(label), self._show_style_panel)
            menu.addSeparator()
            menu.addAction(tool_icon("delete", dark=self._is_dark_theme()), self._tr("delete"), canvas.delete_selected)
        else:
            for action in (self.undo_action, None, self._copy_image_action(menu), self.paste_action, None,
                           self.save_action, self.save_as_action, None,
                           self.zoom_fit_action, self.zoom_reset_action):
                menu.addSeparator() if action is None else menu.addAction(action)
        self._popup_menu(menu, global_pos)

    def _copy_image_action(self, menu: QMenu) -> QAction:
        # The toolbar's plain "Copy" means the whole image; say so where it sits among other things.
        action = QAction(self.copy_action.icon(), self._tr("copy_image"), menu)
        action.setShortcut(QKeySequence.StandardKey.Copy)
        action.triggered.connect(self.copy_current)
        return action

    @staticmethod
    def _popup_menu(menu: QMenu, global_pos: QPoint) -> None:
        menu.exec(global_pos)

    def _tab_context_menu(self, pane, pos: QPoint) -> None:
        bar = pane.tabBar()
        index = bar.tabAt(pos)
        self._activate_pane(pane)
        menu = QMenu(self)
        menu.setObjectName("contextMenu")
        doc = self.documents.get(index) if index >= 0 else None
        if doc is None:
            menu.addAction(self.paste_action)
        else:
            self.tabs.setCurrentIndex(index)
            if doc.path is not None:
                menu.addAction(self.rename_action)
            menu.addAction(self.save_action)
            menu.addAction(self.save_as_action)
            menu.addAction(self._copy_image_action(menu))
            if doc.path is not None and doc.path.exists():
                menu.addAction(self._tr("show_in_folder"), lambda: self._show_in_folder(doc.path))
            menu.addSeparator()
            menu.addAction(self.close_tab_action)
            others = menu.addAction(
                self._tr("close_other_tabs"),
                lambda: self._close_documents([d for d in self.documents.values() if d is not doc]),
            )
            others.setEnabled(self.tabs.count() > 1)
            right = menu.addAction(
                self._tr("close_tabs_right"),
                lambda: self._close_documents([d for i, d in sorted(self.documents.items()) if i > index]),
            )
            right.setEnabled(index < self.tabs.count() - 1)
        self._popup_menu(menu, bar.mapToGlobal(pos))

    def _close_documents(self, docs: list[ShotDocument]) -> None:
        """Close several tabs of the active pane, stopping when the user cancels one."""
        self._closing_batch = docs
        self._batch_discard = False
        try:
            for doc in docs:
                index = next((i for i, d in self.documents.items() if d is doc), None)
                if index is None:
                    continue
                self._close_tab(index)
                if any(d is doc for d in self.documents.values()):
                    break
        finally:
            self._closing_batch = None
            self._batch_discard = False

    @staticmethod
    def _show_in_folder(path: Path) -> None:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", f"/select,{path}"])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))

    def _pick_tab(self, picker_index: int) -> None:
        if picker_index >= 0 and picker_index != self.tabs.currentIndex():
            self.tabs.setCurrentIndex(picker_index)

    def _reindex_documents(self, closed_index: int) -> None:
        new_docs: dict[int, ShotDocument] = {}
        for index, doc in self.documents.items():
            if index < closed_index:
                new_docs[index] = doc
            elif index > closed_index:
                new_docs[index - 1] = doc
        self.documents.clear()
        self.documents.update(new_docs)

    def _discard_all_tabs(self) -> None:
        for pane in list(self.workspace.panes):
            pane.blockSignals(True)
            pages = [pane.widget(i) for i in range(pane.count())]
            pane.clear()
            pane.documents.clear()
            pane.blockSignals(False)
            for page in pages:
                page.deleteLater()
        keep = self._active_pane
        for pane in list(self.workspace.panes):
            if pane is not keep:
                self.workspace.remove_empty(pane)
        self._refresh_tabs()

    def _refresh_tabs(self) -> None:
        self._update_pane_highlights()
        for pane in self.workspace.panes:
            with self._pane_context(pane):
                self._refresh_pane_tabs()
        self._update_title()
        self._update_actions()

    def _refresh_pane_tabs(self) -> None:
        current = self.tabs.currentIndex()
        for i in range(self.tabs.count()):
            doc = self.documents.get(i)
            if doc:
                self.tabs.setTabText(i, literal_text(doc.display_title))
                self._ensure_tab_status_widget(i).set_dirty(doc.is_dirty)
        self.tab_menu.clear()
        for i in range(self.tabs.count()):
            action = self.tab_menu.addAction(self.tabs.tabText(i))
            action.setCheckable(True)
            action.setChecked(i == current)
            action.triggered.connect(lambda _checked=False, index=i, pane=self.tabs: self._pane_call(pane, pane.setCurrentIndex, index))
        self._update_title()
        self._update_actions()
        self._update_tab_overflow()

    def _ensure_tab_status_widget(self, index: int) -> TabStatusWidget:
        tab_bar = self.tabs.tabBar()
        if sys.platform == "win32":
            left = tab_bar.tabButton(index, QTabBar.ButtonPosition.LeftSide)
            if not isinstance(left, TabStatusWidget):
                left = TabStatusWidget(marker_on_left=True)
                tab_bar.setTabButton(index, QTabBar.ButtonPosition.LeftSide, left)

            right = tab_bar.tabButton(index, QTabBar.ButtonPosition.RightSide)
            if isinstance(right, TabCloseWidget):
                self._style_tab_close_button(right.close_button)
            else:
                close_button = self._new_tab_close_button()
                right = TabCloseWidget(close_button)
                close_button.clicked.connect(
                    lambda _checked=False, widget=right: self._close_tab_widget(widget)
                )
                tab_bar.setTabButton(index, QTabBar.ButtonPosition.RightSide, right)
            return left

        close_side = QTabBar.ButtonPosition(
            tab_bar.style().styleHint(QStyle.StyleHint.SH_TabBar_CloseButtonPosition)
        )
        if close_side == QTabBar.ButtonPosition.LeftSide:
            left_button = tab_bar.tabButton(index, QTabBar.ButtonPosition.LeftSide)
            if isinstance(left_button, TabCloseWidget):
                self._style_tab_close_button(left_button.close_button)
            else:
                close_button = self._new_tab_close_button()
                close_widget = TabCloseWidget(close_button)
                close_button.clicked.connect(
                    lambda _checked=False, widget=close_widget: self._close_tab_widget(widget)
                )
                tab_bar.setTabButton(
                    index,
                    QTabBar.ButtonPosition.LeftSide,
                    close_widget,
                )

        button_side = QTabBar.ButtonPosition.RightSide
        current = tab_bar.tabButton(index, button_side)
        if isinstance(current, TabStatusWidget):
            if current.close_button is not None:
                self._style_tab_close_button(current.close_button)
            return current
        close_button = self._new_tab_close_button() if close_side == button_side else None
        status = TabStatusWidget(close_button)
        if close_button is not None:
            close_button.clicked.connect(
                lambda _checked=False, widget=status: self._close_tab_widget(widget)
            )
        tab_bar.setTabButton(index, button_side, status)
        return status

    def _new_tab_close_button(self) -> QToolButton:
        button = QToolButton()
        button.setAutoRaise(True)
        button.setFixedSize(18, 18)
        button.setStyleSheet("padding: 0; border: 0; background: transparent;")
        self._style_tab_close_button(button)
        return button

    def _close_tab_widget(self, widget: QWidget) -> None:
        pane = next((p for p in self.workspace.panes if p.isAncestorOf(widget)), None)
        if pane is None:
            return
        self._activate_pane(pane)
        tab_bar = pane.tabBar()
        for index in range(tab_bar.count()):
            if widget in (
                tab_bar.tabButton(index, QTabBar.ButtonPosition.LeftSide),
                tab_bar.tabButton(index, QTabBar.ButtonPosition.RightSide),
            ):
                self._close_tab(index)
                return

    def _style_tab_close_button(self, button: QAbstractButton) -> None:
        button.setIcon(self._tab_close_icon())
        button.setToolTip(self._tooltip_with_shortcuts(self._tr("close_tab"), self.close_tab_action))
        button.setIconSize(QSize(11, 11))

    def _tab_close_icon(self) -> QIcon:
        pixmap = QPixmap(12, 12)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor("#ced4da") if self._is_dark_theme() else QColor("#495057")
        painter.setPen(QPen(color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(3, 3, 9, 9)
        painter.drawLine(9, 3, 3, 9)
        painter.end()
        return QIcon(pixmap)

    def _update_title(self) -> None:
        doc = self._current_doc()
        app_title = f"FShot {__version__}"
        self.setWindowTitle(f"{app_title} - {doc.title}" if doc else app_title)

    def _update_actions(self) -> None:
        self._update_image_status()
        has_doc = self._current_doc() is not None
        doc = self._current_doc()
        canvas = self._current_canvas()
        for action in [
            self.select_action,
            self.pen_action,
            self.line_action,
            self.rect_action,
            self.measure_action,
            self.text_action,
            self.mosaic_action,
            self.splice_action,
        ]:
            action.setEnabled(has_doc)
        self.line_end_button.setEnabled(has_doc)
        self.shape_dropdown.setEnabled(has_doc)
        self.splice_dropdown.setEnabled(has_doc)
        self.style_action.setEnabled(has_doc)
        self.rotate_action.setEnabled(has_doc)
        self.flip_horizontal_action.setEnabled(has_doc)
        self.flip_vertical_action.setEnabled(has_doc)
        self.resize_image_action.setEnabled(has_doc)
        self.copy_action.setEnabled(has_doc)
        self.save_action.setEnabled(bool(doc and doc.can_save))
        self.save_as_action.setEnabled(has_doc)
        self.rename_action.setEnabled(bool(doc and doc.path) and self._rename_tab_index is None)
        self.undo_action.setEnabled(bool(canvas and canvas.can_undo))
        self.zoom_in_action.setEnabled(has_doc)
        self.zoom_out_action.setEnabled(has_doc)
        self.zoom_reset_action.setEnabled(has_doc)
        self.zoom_fit_action.setEnabled(has_doc)
        self.zoom_percent_action.setEnabled(has_doc)
        self._update_zoom_display()
        self.close_tab_action.setEnabled(has_doc)
        self.next_tab_action.setEnabled(self.tabs.count() > 1)
        self.previous_tab_action.setEnabled(self.tabs.count() > 1)
        for number, action in enumerate(self.numbered_tab_actions, start=1):
            action.setEnabled(self.tabs.count() > 0 if number == 9 else number <= self.tabs.count())

    def _has_dirty_documents(self) -> bool:
        return any(doc.is_dirty for doc in self._all_documents())

    def _update_image_status(self) -> None:
        canvas = self._current_canvas()
        if canvas is None:
            text = self._tr("image_size_empty")
        else:
            text = self._tr("image_size", width=canvas.image.width(), height=canvas.image.height())
        self.image_size_label.setText(text)
        self.image_size_label.setAccessibleName(text)

    def _style_icon(self) -> QIcon:
        return tool_icon("style", self.settings.color, self.settings.line_width, dark=self._is_dark_theme())

    def _line_icon(self) -> QIcon:
        return tool_icon(
            "line",
            dark=self._is_dark_theme(),
            line_start=self.settings.line_start_style.value,
            line_end=self.settings.line_end_style.value,
        )

    def _delay_icon(self) -> QIcon:
        seconds = self.capture_settings.delay_seconds
        if seconds <= 0:
            return tool_icon("delay", badge="off", dark=self._is_dark_theme())
        return tool_icon("delay", badge=f"{seconds:g}", dark=self._is_dark_theme())

    def _theme_icon(self) -> QIcon:
        badge = (
            "system"
            if self.theme_manager.mode == ThemeMode.SYSTEM
            else self.theme_manager.effective_mode.value
        )
        return tool_icon("theme", badge=badge, dark=self._is_dark_theme())

    def _theme_changed(self, mode: ThemeMode, effective: ThemeMode) -> None:
        self._refresh_toolbar_icons()
        self._retranslate_ui()

    def _language_changed(self, _mode: LanguageMode, _effective: LanguageMode) -> None:
        self._retranslate_ui()
        self._refresh_toolbar_icons()

    def _tr(self, key: str, **values) -> str:
        return self.language_manager.text(key, **values)

    def _tooltip_with_shortcuts(self, label: str, action: QAction) -> str:
        shortcuts = [
            shortcut.toString(QKeySequence.SequenceFormat.NativeText)
            for shortcut in action.shortcuts()
            if not shortcut.isEmpty()
        ]
        if not shortcuts:
            return label
        return self._tr("tooltip_shortcut", label=label, shortcut=" / ".join(shortcuts))

    def _retranslate_ui(self) -> None:
        self._update_image_status()
        labels = (
            (self.select_action, "select"),
            (self.pen_action, "pen"),
            (self.line_action, "line"),
            (self.rect_action, "rectangle"),
            (self.measure_action, "measure"),
            (self.text_action, "text"),
            (self.mosaic_action, "mosaic"),
            (self.splice_action, "splice"),
            (self.style_action, "line_color"),
            (self.undo_action, "undo"),
            (self.rotate_action, "rotate_clockwise"),
            (self.flip_horizontal_action, "flip_horizontal"),
            (self.flip_vertical_action, "flip_vertical"),
            (self.resize_image_action, "resize_image"),
            (self.copy_action, "copy"),
            (self.paste_action, "paste"),
            (self.save_action, "save"),
            (self.save_as_action, "save_as"),
            (self.rename_action, "rename"),
            (self.zoom_in_action, "zoom_in"),
            (self.zoom_out_action, "zoom_out"),
            (self.zoom_reset_action, "reset_zoom"),
            (self.zoom_fit_action, "zoom_fit"),
            (self.delay_action, "delay"),
            (self.hotkey_action, "capture_shortcuts"),
            (self.next_tab_action, "next_tab"),
            (self.previous_tab_action, "previous_tab"),
            (self.close_tab_action, "close_tab"),
        )
        for action, key in labels:
            label = self._tr(key)
            action.setText(label)
            action.setToolTip(self._tooltip_with_shortcuts(label, action))
        for number, action in enumerate(self.numbered_tab_actions, start=1):
            label = self._tr("last_tab") if number == 9 else self._tr("select_tab", number=number)
            action.setText(label)
            action.setToolTip(self._tooltip_with_shortcuts(label, action))
        self.line_action.setToolTip(self._tooltip_with_shortcuts(self._tr("line"), self.line_action) + "\n" + self._tr("line_shift_hint"))
        self.line_end_button.setToolTip(self._tr("line_end_settings"))
        self.splice_dropdown.setToolTip(self._tr("splice_settings"))
        if self.screen_mode_dropdown is not None:
            self.screen_mode_dropdown.setToolTip(self._tr("virtual_repaint_wait"))
            self.screen_settings_menu.setTitle(self._tr("virtual_repaint_wait"))
        self._update_system_menu()
        self.about_action.setText(self._tr("about_fshot"))
        self.about_version_action.setText(self._tr("about_menu_item", version=__version__))
        if self.chrome is not None:
            self.chrome.retranslate()
        if self.application_menu_bar is not None:
            self.about_menu.setTitle(self._tr("help_menu"))
        self._refresh_line_end_panel()
        self._refresh_shape_menu()
        for pane in self.workspace.panes:
            pane.menu_button.setToolTip(self._tr("open_tabs"))
        self.cursor_action.setText(self._tr("include_cursor"))
        self._set_include_cursor(self.capture_settings.include_cursor)
        self._set_screen_mode(self.capture_settings.virtual_screen)
        self._set_delay(self.capture_settings.delay_seconds, None)
        mode = self.theme_manager.mode.value
        effective = self.theme_manager.effective_mode.value
        self.theme_action.setToolTip(
            self._tr(
                "theme",
                mode=self._tr(f"theme_{mode}"),
                effective=self._tr(f"theme_{effective}"),
            )
        )
        self.theme_action.setText(
            self._tr(
                "theme_menu",
                mode=self._tr(f"theme_{mode}"),
                effective=self._tr(f"theme_{effective}"),
            )
        )
        language_mode = self.language_manager.mode.value
        language_effective = self.language_manager.effective_mode.value
        self.language_action.setToolTip(
            self._tr(
                "language",
                mode=self._tr(f"language_{language_mode}"),
                effective=self._tr(f"language_{language_effective}"),
            )
        )
        self.language_action.setText(
            self._tr(
                "language_menu",
                mode=self._tr(f"language_{language_mode}"),
                effective=self._tr(f"language_{language_effective}"),
            )
        )
        self.hotkey_action.setText(self._tr("capture_shortcuts_menu"))
        self.toolbar_more_button.setToolTip(self._tr("toolbar_settings"))
        self.findChild(EditorToolBar, "editorToolbar").findChild(QToolButton, "qt_toolbar_ext_button").setToolTip(self._tr("more_tools"))

    def _is_dark_theme(self) -> bool:
        return self.theme_manager.effective_mode == ThemeMode.DARK

    def _refresh_toolbar_icons(self) -> None:
        dark = self._is_dark_theme()
        for action, name in (
            (self.select_action, "select"),
            (self.pen_action, "pen"),
            (self.rect_action, "rectangle"),
            (self.measure_action, "measure"),
            (self.text_action, "text"),
            (self.mosaic_action, "mosaic"),
            (self.splice_action, "splice"),
            (self.undo_action, "undo"),
            (self.rotate_action, "rotate_clockwise"),
            (self.flip_horizontal_action, "flip_horizontal"),
            (self.flip_vertical_action, "flip_vertical"),
            (self.resize_image_action, "resize_down"),
            (self.copy_action, "copy"),
            (self.save_action, "save"),
            (self.save_as_action, "save_as"),
            (self.zoom_in_action, "zoom_in"),
            (self.zoom_out_action, "zoom_out"),
            (self.zoom_fit_action, "zoom_fit"),
            (self.hotkey_action, "keyboard"),
        ):
            action.setIcon(tool_icon(name, dark=dark))
        self._refresh_shape_menu()
        self.line_action.setIcon(self._line_icon())
        self.style_action.setIcon(self._style_icon())
        self.cursor_action.setIcon(tool_icon("cursor", checked=self.capture_settings.include_cursor, dark=dark))
        self.delay_action.setIcon(self._delay_icon())
        self.screen_mode_action.setIcon(tool_icon("screen_mode", checked=self.capture_settings.virtual_screen, dark=dark))
        self.theme_action.setIcon(self._theme_icon())
        self.language_action.setIcon(
            tool_icon("language", badge=self.language_manager.mode.value, dark=dark)
        )
        for pane in self.workspace.panes:
            with self._pane_context(pane):
                for index in range(pane.count()):
                    self._ensure_tab_status_widget(index)

    def _toolbar_anchor(self, action: QAction) -> QPoint:
        if action in self.settings_actions:
            button = self.toolbar_more_button
            return button.mapTo(self, button.rect().bottomLeft())
        for toolbar in self.findChildren(QToolBar):
            widget = toolbar.widgetForAction(action)
            if widget:
                if not widget.isVisible():
                    widget = toolbar.findChild(QToolButton, "qt_toolbar_ext_button") or widget
                point = widget.mapTo(self, widget.rect().bottomLeft())
                return point
        return QPoint(0, 0)

    def _update_tab_overflow(self) -> None:
        tab_bar = self.tabs.tabBar()
        # Laid-out tab rectangles can shrink and depend on the corner button's
        # visibility. The natural width keeps the overflow decision stable.
        total_width = tab_bar.sizeHint().width()
        available = max(0, self.tabs.width() - 8)
        self.tab_menu_button.setVisible(total_width > available and self.tabs.count() > 0)
        if self.tabs is self._active_pane:
            self._position_tab_name_editor()
