from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import math

from PySide6.QtGui import QColor, QGuiApplication

from fshot.splice import SPLICE_GAP, SPLICE_WAVE, SPLICE_WAVE_AMPLITUDE, SPLICE_WAVE_COLOR


class CaptureMode(str, Enum):
    ACTIVE_WINDOW = "active_window"
    REGION = "region"
    FULLSCREEN = "fullscreen"
    WINDOW_UNDER_CURSOR = "window_under_cursor"


class Tool(str, Enum):
    SELECT = "select"
    PEN = "pen"
    LINE = "line"
    RECTANGLE = "rectangle"
    MEASURE = "measure"
    TEXT = "text"
    MOSAIC = "mosaic"
    SPLICE = "splice"


class ShapeStyle(str, Enum):
    RECTANGLE = "rectangle"
    ELLIPSE = "ellipse"


class LineEndStyle(str, Enum):
    NONE = "none"
    ARROW = "arrow"
    CIRCLE = "circle"


@dataclass
class CaptureSettings:
    include_cursor: bool = False
    delay_seconds: float = 0
    virtual_screen: bool = False
    virtual_repaint_seconds: float = 1.5


def virtual_repaint_seconds(value) -> float:
    """Read persisted repaint timing without allowing invalid or unbounded waits."""
    try:
        seconds = float(value)
    except (TypeError, ValueError, OverflowError):
        return 1.5
    return min(10.0, max(0.0, seconds)) if math.isfinite(seconds) else 1.5


@dataclass
class DrawingSettings:
    color: QColor
    line_width: int = 3
    shape_style: ShapeStyle = ShapeStyle.RECTANGLE
    line_start_style: LineEndStyle = LineEndStyle.CIRCLE
    line_end_style: LineEndStyle = LineEndStyle.ARROW
    font_family: str = "Segoe UI"
    font_size: int = 24
    # How "cut and join" leaves the seam; see fshot.splice.
    splice_gap: int = SPLICE_GAP
    splice_wave: bool = SPLICE_WAVE
    splice_wave_amplitude: int = SPLICE_WAVE_AMPLITUDE
    splice_wave_color: QColor = field(default_factory=lambda: QColor(SPLICE_WAVE_COLOR))

    def reset_splice(self) -> None:
        self.splice_gap = SPLICE_GAP
        self.splice_wave = SPLICE_WAVE
        self.splice_wave_amplitude = SPLICE_WAVE_AMPLITUDE
        self.splice_wave_color = QColor(SPLICE_WAVE_COLOR)

    @classmethod
    def default(cls) -> "DrawingSettings":
        # Default to the UI font: it is already loaded and covers CJK. A Latin-only
        # default makes Qt search every system font the first time Chinese is typed,
        # which freezes the window for about two seconds.
        app = QGuiApplication.instance()
        family = app.font().family() if app is not None else cls.font_family
        return cls(color=QColor("#e03131"), font_family=family)
