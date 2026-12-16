"""Cut a strip out of an image and join the two sides, as picview's "cut and join" does.

``axis`` is ``"x"`` for a vertical strip (columns ``start`` up to ``end`` are removed)
and ``"y"`` for a horizontal one. A blank gap with two wavy lines is left at the
join so it is visible that something was cut out.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen

SPLICE_GAP = 12  # pixels of blank space left at a join
MAX_GAP = 200
SPLICE_WAVE = False
SPLICE_WAVE_AMPLITUDE = 85  # percent of the largest amplitude that fits in the gap
SPLICE_WAVE_COLOR = "#464646"
MIN_DRAG = 3  # on-screen pixels a drag must cover before it counts as a strip


def valid_span(axis: str, start: int, end: int, extent: int) -> bool:
    """A strip must lie inside the image and leave at least one pixel behind."""
    return axis in ("x", "y") and 0 <= start < end <= extent and end - start < extent


def effective_gap(start: int, end: int, extent: int, gap: int = SPLICE_GAP) -> int:
    """No gap when the strip touches an edge: nothing is joined, so nothing is marked."""
    return 0 if start == 0 or end == extent else gap


def wave_geometry(gap: int) -> tuple[float, float, float]:
    """Line thickness, spacing between the two lines, and the largest amplitude that fits."""
    thickness = max(1.0, gap / 12)
    spacing = gap * 0.45
    return thickness, spacing, max(0.0, (gap - spacing - thickness) / 2 - 0.5)


def splice_image(
    image: QImage,
    axis: str,
    start: int,
    end: int,
    gap: int = SPLICE_GAP,
    wave: bool = SPLICE_WAVE,
    amplitude: int = SPLICE_WAVE_AMPLITUDE,
    color: QColor | str = SPLICE_WAVE_COLOR,
) -> QImage:
    width, height = image.width(), image.height()
    extent = width if axis == "x" else height
    if not valid_span(axis, start, end, extent):
        raise ValueError("A splice must leave at least one pixel")
    gap = effective_gap(start, end, extent, gap)
    removed = end - start
    if axis == "x":
        result = QImage(width - removed + gap, height, QImage.Format.Format_ARGB32)
    else:
        result = QImage(width, height - removed + gap, QImage.Format.Format_ARGB32)
    result.fill(QColor("white"))
    painter = QPainter(result)
    if axis == "x":
        painter.drawImage(0, 0, image, 0, 0, start, height)
        painter.drawImage(start + gap, 0, image, end, 0, width - end, height)
    else:
        painter.drawImage(0, 0, image, 0, 0, width, start)
        painter.drawImage(0, start + gap, image, 0, end, width, height - end)
    if wave and gap >= 3:
        _draw_wave(painter, result.width(), result.height(), axis, start, gap, amplitude, QColor(color))
    painter.end()
    return result


def _draw_wave(
    painter: QPainter, width: int, height: int, axis: str, offset: int, gap: int, percent: int, color: QColor
) -> None:
    """Two parallel sine lines with white space between them, along the whole gap."""
    thickness, spacing, limit = wave_geometry(gap)
    amplitude = limit * max(0, min(100, percent)) / 100
    length = width if axis == "y" else height
    period = max(gap * 2.0, 8.0)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    box = QRectF(0, offset, width, gap) if axis == "y" else QRectF(offset, 0, gap, height)
    painter.setClipRect(box)
    painter.setPen(QPen(color, thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for side in (-1, 1):
        path = QPainterPath()
        for step in range(length + 1):
            across = offset + gap / 2 + side * spacing / 2 + amplitude * math.sin(2 * math.pi * step / period)
            point = QPointF(step, across) if axis == "y" else QPointF(across, step)
            if step == 0:
                path.moveTo(point)
            else:
                path.lineTo(point)
        painter.drawPath(path)
    painter.restore()


def drag_span(start: QPointF | tuple, end: QPointF | tuple, zoom: float, size: tuple[int, int]):
    """Turn a drag between two image points into ``(axis, start, end)``, or ``None``.

    The longer side of the drag picks the direction, so a sideways drag cuts a
    vertical strip. The pixel under the pointer at both ends is included."""
    x0, y0 = (start.x(), start.y()) if isinstance(start, QPointF) else start
    x1, y1 = (end.x(), end.y()) if isinstance(end, QPointF) else end
    dx, dy = abs(x1 - x0), abs(y1 - y0)
    if max(dx, dy) * zoom < MIN_DRAG:
        return None
    if dx >= dy:
        axis, low, high, extent = "x", min(x0, x1), max(x0, x1) + 1, size[0]
    else:
        axis, low, high, extent = "y", min(y0, y1), max(y0, y1) + 1, size[1]
    low, high = int(low), int(min(high, extent))
    return (axis, low, high) if valid_span(axis, low, high, extent) else None
