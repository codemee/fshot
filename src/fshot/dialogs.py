"""Application-rendered message dialogs with shared light/dark styling."""
from __future__ import annotations

import re
import sys

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QKeySequence,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton,
    QSizePolicy, QTextEdit, QVBoxLayout, QWidget,
)

from fshot.i18n import LanguageManager
from fshot.widgets import ArrowSpinBox


class MessageDialog(QDialog):
    # Keep Qt's familiar roles and result values at the application boundary.
    Icon = QMessageBox.Icon
    StandardButton = QMessageBox.StandardButton
    DiscardAll = QMessageBox.StandardButton.NoToAll
    ButtonRole = QMessageBox.ButtonRole

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("messageDialog")
        self.setWindowTitle("FShot")
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setMinimumWidth(420)
        self.setMaximumWidth(560)
        self._clicked: QPushButton | None = None
        self._escape: QPushButton | None = None
        self._standard: dict[QPushButton, QMessageBox.StandardButton] = {}
        self._letter_keys: set[str] = set()
        self._language = getattr(parent, "language_manager", None) or LanguageManager()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        heading_row = QHBoxLayout()
        heading_row.setSpacing(12)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(32, 32)
        self.heading = QLabel()
        self.heading.setObjectName("messageHeading")
        self.heading.setTextFormat(Qt.TextFormat.PlainText)
        self.heading.setWordWrap(True)
        self.heading.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        heading_row.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignTop)
        heading_row.addWidget(self.heading, 1)
        layout.addLayout(heading_row)
        self.body = QTextEdit()
        self.body.setObjectName("messageBody")
        self.body.setReadOnly(True)
        self.body.setFrameShape(QFrame.Shape.NoFrame)
        self.body.document().setDocumentMargin(0)
        self.body.setTabChangesFocus(True)
        layout.addWidget(self.body)
        self.footer = QHBoxLayout()
        self.footer.setContentsMargins(0, 8, 0, 0)
        self.footer.setSpacing(8)
        self.footer.addStretch()
        layout.addLayout(self.footer)
        self.setIcon(self.Icon.Information)

    def showEvent(self, event) -> None:
        # Bound the whole dialog, not just the text area. Inherited/native
        # window geometry must not stretch the header to the screen height.
        self.ensurePolished()
        layout = self.layout()
        layout.activate()
        width = max(self.minimumWidth(), min(self.maximumWidth(), self.sizeHint().width()))
        height = layout.totalHeightForWidth(width) if layout.hasHeightForWidth() else layout.sizeHint().height()
        self.setFixedHeight(height)
        self.resize(width, height)
        super().showEvent(event)

    def setWindowTitle(self, title: str) -> None:
        super().setWindowTitle(title)
        if hasattr(self, "heading") and title != "FShot":
            self.heading.setText(title)

    def setText(self, text: str) -> None:
        self.body.ensurePolished()
        self.body.setPlainText(text)
        self.body.document().setTextWidth(self.minimumWidth() - 48)
        height = int(self.body.document().size().height()) + 4
        self.body.setFixedHeight(min(240, max(24, height)))

    def setIcon(self, icon: QMessageBox.Icon) -> None:
        self._icon = icon
        kind = {
            self.Icon.Question: "question",
            self.Icon.Warning: "warning",
            self.Icon.Critical: "error",
        }.get(icon, "information")
        self.heading.setText(self._language.text(f"message_{kind}"))
        dark = self.palette().color(QPalette.ColorRole.Window).lightness() < 128
        if kind in {"question", "warning"}:
            color = QColor("#ff9d3d" if dark else "#a94b00")
        elif kind == "error":
            color = QColor("#ff8c83" if dark else "#c92a2a")
        else:
            color = self.palette().color(QPalette.ColorRole.Highlight)
        pixmap = QPixmap(64, 64)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(color, 3))
        painter.drawEllipse(5, 5, 54, 54)
        painter.setFont(QFont(self.font().family(), 24, QFont.Weight.DemiBold))
        painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "!" if kind != "information" else "i")
        painter.end()
        pixmap.setDevicePixelRatio(2)
        self.icon_label.setPixmap(pixmap)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "_icon"):
            heading = self.heading.text()
            self.setIcon(self._icon)
            self.heading.setText(heading)

    def addButton(self, text: str, role: QMessageBox.ButtonRole) -> QPushButton:
        button = QPushButton(text, self)
        button.setMinimumSize(88, 34)
        button.setAutoDefault(False)
        if role in (self.ButtonRole.AcceptRole, self.ButtonRole.YesRole):
            style_role = "primary"
        elif role == self.ButtonRole.DestructiveRole:
            style_role = "destructive"
        else:
            style_role = "secondary"
        button.setProperty("dialogRole", style_role)
        self.footer.addWidget(button)
        button.clicked.connect(lambda _checked=False: self._choose(button))
        # Message windows hold no input fields, so, like Windows' own, a bare letter picks
        # the button (Alt+letter still works through the button's access key). macOS
        # text carries no "&", so nothing is bound there.
        match = re.search(r"&(\w)", text)
        if match:
            letter = match.group(1).upper()
            if letter not in self._letter_keys:
                self._letter_keys.add(letter)
                QShortcut(QKeySequence(letter), self, activated=button.click)
        if role in (self.ButtonRole.RejectRole, self.ButtonRole.NoRole) and self._escape is None:
            self._escape = button
        return button

    def _choose(self, button: QPushButton) -> None:
        self._clicked = button
        self.done(QDialog.DialogCode.Accepted)

    def clickedButton(self) -> QPushButton | None:
        return self._clicked

    def setDefaultButton(self, button: QPushButton) -> None:
        for child in self.findChildren(QPushButton):
            child.setDefault(child is button)
        button.setFocus()

    def reject(self) -> None:
        self._clicked = self._escape
        super().reject()

    @classmethod
    def _message(cls, parent, title, text, icon, buttons, default):
        dialog = cls(parent)
        dialog.setIcon(icon)
        dialog.setWindowTitle(title)
        dialog.setText(text)
        preferred = None
        for standard, label, role in (
            (cls.StandardButton.No, "cancel", cls.ButtonRole.RejectRole),
            (cls.StandardButton.Yes, "continue", cls.ButtonRole.AcceptRole),
            (cls.StandardButton.Ok, "ok", cls.ButtonRole.AcceptRole),
        ):
            if buttons & standard:
                button = dialog.addButton(dialog._language.text(label), role)
                dialog._standard[button] = standard
                if standard == default:
                    preferred = button
        if preferred is not None:
            dialog.setDefaultButton(preferred)
        dialog.exec()
        result = dialog._standard.get(dialog.clickedButton(), cls.StandardButton.No)
        dialog.deleteLater()
        return result

    @classmethod
    def unsaved(cls, parent, title: str, text: str, *, multiple: bool, allow_discard_all: bool = False):
        dialog = cls(parent)
        dialog.setIcon(cls.Icon.Warning)
        dialog.setWindowTitle(title)
        dialog.setText(text)
        buttons = [
            (cls.StandardButton.Cancel, "cancel", cls.ButtonRole.RejectRole, "cancel"),
            (cls.StandardButton.Discard, "dont_save_all" if multiple else "dont_save",
             cls.ButtonRole.DestructiveRole, "discard"),
        ]
        if allow_discard_all:
            buttons.append((cls.DiscardAll, "dont_save_all", cls.ButtonRole.DestructiveRole, "discardAll"))
        buttons.append((cls.StandardButton.Save, "save_all" if multiple else "button_save",
                        cls.ButtonRole.AcceptRole, "save"))
        for standard, label, role, name in buttons:
            button = dialog.addButton(dialog._language.text(label), role)
            button.setObjectName(name)
            dialog._standard[button] = standard
            if standard == cls.StandardButton.Cancel:
                dialog.setDefaultButton(button)
        dialog.exec()
        result = dialog._standard.get(dialog.clickedButton(), cls.StandardButton.Cancel)
        dialog.deleteLater()
        return result

    @classmethod
    def question(cls, parent, title, text, buttons=None, default=None):
        return cls._message(parent, title, text, cls.Icon.Question,
                            buttons or cls.StandardButton.Yes | cls.StandardButton.No,
                            default or cls.StandardButton.No)

    @classmethod
    def warning(cls, parent, title, text):
        return cls._message(parent, title, text, cls.Icon.Warning, cls.StandardButton.Ok, cls.StandardButton.Ok)

    @classmethod
    def information(cls, parent, title, text):
        return cls._message(parent, title, text, cls.Icon.Information, cls.StandardButton.Ok, cls.StandardButton.Ok)


class _TextInput(QPlainTextEdit):
    """Multi-line input where Enter adds a line and Ctrl+Enter submits."""

    submitted = Signal()

    def keyPressEvent(self, event) -> None:
        if (
            event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            event.accept()
            self.submitted.emit()
            return
        super().keyPressEvent(event)


class TextDialog(QDialog):
    """Prompt for a text annotation: multi-line text, its font and its size.

    The window can be resized, and remembers its size for the next time.
    """

    PREVIEW_MAX_POINTS = 32
    _remembered_size: QSize | None = None

    def __init__(self, parent: QWidget | None, text: str, font_family: str, font_size: int, color: QColor) -> None:
        super().__init__(parent)
        # Reuse the message dialogs' flat styling (accent primary button, quiet secondary one).
        self.setObjectName("messageDialog")
        language = getattr(parent.window() if parent is not None else None, "language_manager", None) or LanguageManager()
        self.setWindowTitle(language.text("text"))
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setSizeGripEnabled(True)
        self.setMinimumWidth(300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 14)
        layout.setSpacing(8)

        self.edit = _TextInput()
        self.edit.setPlainText(text)
        self.edit.setPlaceholderText(language.text("text"))
        self.edit.setTabChangesFocus(True)
        # Preview in the color the text will actually get.
        self.edit.setStyleSheet(f"QPlainTextEdit {{ color: {QColor(color).name()}; }}")
        layout.addWidget(self.edit, 1)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.font_box = QComboBox()
        self.font_box.setToolTip(language.text("font"))
        self.font_box.setMaxVisibleItems(14)
        # Names starting with "." are the platform's hidden system faces (for example
        # macOS's .AppleSystemUIFont); they are not meant to be picked by name.
        self.font_box.addItems([name for name in QFontDatabase.families() if not name.startswith(".")])
        if font_family.startswith("."):
            # Keep the system font reachable, under a readable name.
            self.font_box.insertItem(0, language.text("system_font"), font_family)
            self.font_box.setCurrentIndex(0)
        else:
            index = self.font_box.findText(font_family)
            if index >= 0:
                self.font_box.setCurrentIndex(index)
            elif font_family:
                self.font_box.insertItem(0, font_family)
                self.font_box.setCurrentIndex(0)
        self.size_spin = ArrowSpinBox()
        self.size_spin.setToolTip(language.text("font_size"))
        self.size_spin.setRange(6, 200)
        self.size_spin.setValue(font_size)
        self.size_spin.setFixedWidth(68)
        for widget in (self.font_box, self.size_spin):
            widget.setMinimumHeight(32)
        if sys.platform != "darwin":
            # The two fields have no visible labels to carry a mnemonic, so give them
            # shortcuts and say so in the tooltip. Not on macOS, where Option+letter
            # types special characters into the text box.
            def open_font_list() -> None:
                # Show the list so the shortcut visibly does something.
                self.font_box.setFocus()
                self.font_box.showPopup()

            def focus_size() -> None:
                self.size_spin.setFocus()
                self.size_spin.selectAll()

            for sequence, widget, key, action in (
                ("Alt+F", self.font_box, "font", open_font_list),
                ("Alt+S", self.size_spin, "font_size", focus_size),
            ):
                QShortcut(QKeySequence(sequence), self, activated=action)
                widget.setToolTip(f"{language.text(key)} ({sequence})")
        row.addWidget(self.font_box, 1)
        row.addWidget(self.size_spin)
        layout.addLayout(row)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 6, 0, 0)
        footer.setSpacing(8)
        footer.addStretch()
        cancel = QPushButton(language.text("cancel"))
        cancel.setProperty("dialogRole", "secondary")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        ok = QPushButton(language.text("ok"))
        ok.setProperty("dialogRole", "primary")
        ok.setToolTip("Ctrl+Enter")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        for button in (cancel, ok):
            button.setMinimumSize(80, 32)
            footer.addWidget(button)
        layout.addLayout(footer)

        # Enter starts a new line, so confirm with Ctrl+Enter.
        self.edit.submitted.connect(self.accept)

        self.font_box.currentTextChanged.connect(self._update_preview)
        self.size_spin.valueChanged.connect(self._update_preview)
        self._update_preview()
        self.resize(TextDialog._remembered_size or QSize(360, 0).expandedTo(self.sizeHint()))
        self.edit.setFocus()
        self.edit.selectAll()

    def done(self, result: int) -> None:
        TextDialog._remembered_size = self.size()
        super().done(result)

    def _update_preview(self, *_args) -> None:
        # Preview at the real size (capped); the field never gets smaller than one line.
        font = QFont(self.font_family(), min(self.size_spin.value(), self.PREVIEW_MAX_POINTS))
        self.edit.setFont(font)
        self.edit.setMinimumHeight(max(32, QFontMetrics(font).lineSpacing() + 18))

    def text(self) -> str:
        return self.edit.toPlainText()

    def font_family(self) -> str:
        # The real family: the "system font" entry carries its hidden name as data.
        return self.font_box.currentData() or self.font_box.currentText()

    def font_size(self) -> int:
        return self.size_spin.value()