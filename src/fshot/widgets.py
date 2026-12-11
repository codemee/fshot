"""Small shared widgets."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QSpinBox, QToolButton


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
