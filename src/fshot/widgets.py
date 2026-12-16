"""Small shared widgets."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import QCheckBox, QSpinBox, QStyle, QStyleOptionButton, QToolButton


def readable_on(background: QColor) -> QColor:
    """White or near-black, whichever stands out from ``background``."""
    return QColor("#ffffff") if background.lightness() < 140 else QColor("#15121d")


class CheckBox(QCheckBox):
    """A check box whose tick always contrasts with its fill.

    The platform style draws the tick in the palette's text color, which can be
    black on the theme's blue; here the box is filled with the highlight color and
    the tick is white or dark, whichever reads better."""

    def paintEvent(self, _event) -> None:
        option = QStyleOptionButton()
        self.initStyleOption(option)
        style = self.style()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not self.isEnabled():
            painter.setOpacity(0.5)
        # Both rectangles are measured against the whole widget, so get them before
        # ``option.rect`` is narrowed to the label.
        box = style.subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, self)
        option.rect = style.subElementRect(QStyle.SubElement.SE_CheckBoxContents, option, self)
        # Only the label comes from the style; the box is drawn below.
        style.drawControl(QStyle.ControlElement.CE_CheckBoxLabel, option, painter, self)

        palette = self.palette()
        rect = QRectF(box).adjusted(0.5, 0.5, -0.5, -0.5)
        checked = self.isChecked()
        highlight = palette.color(QPalette.ColorRole.Highlight)
        border = highlight if checked else palette.color(QPalette.ColorRole.Text)
        if not checked:
            border.setAlpha(150)
        painter.setPen(QPen(border, 1))
        painter.setBrush(highlight if checked else palette.color(QPalette.ColorRole.Base))
        painter.drawRoundedRect(rect, 3, 3)
        if checked:
            tick = QPainterPath(QPointF(rect.left() + rect.width() * 0.22, rect.top() + rect.height() * 0.52))
            tick.lineTo(rect.left() + rect.width() * 0.43, rect.top() + rect.height() * 0.73)
            tick.lineTo(rect.left() + rect.width() * 0.80, rect.top() + rect.height() * 0.30)
            pen = QPen(readable_on(highlight), max(1.6, rect.width() / 8))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(tick)
        painter.end()


class ArrowSpinBox(QSpinBox):
    BUTTON_WIDTH = 20

    def __init__(self) -> None:
        super().__init__()
        self.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        # QSpinBox's stylesheet already reserves the custom arrow column.
        # Reserving it again in the line edit clips numeric text.
        self.up_button = self._arrow_button(Qt.ArrowType.UpArrow, self.stepUp)
        self.down_button = self._arrow_button(Qt.ArrowType.DownArrow, self.stepDown)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        half = self.height() // 2
        left = self.width() - self.BUTTON_WIDTH
        self.up_button.setGeometry(left, 0, self.BUTTON_WIDTH, half)
        self.down_button.setGeometry(left, half, self.BUTTON_WIDTH, self.height() - half)

    def _arrow_button(self, arrow: Qt.ArrowType, callback) -> QToolButton:
        button = QToolButton(self)
        button.setProperty("spinArrow", True)
        button.setArrowType(arrow)
        button.setAutoRepeat(True)
        button.setAutoRepeatDelay(350)
        button.setAutoRepeatInterval(80)
        button.clicked.connect(callback)
        return button
