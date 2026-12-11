"""Editable annotation objects drawn on top of the base screenshot.

Annotations live in image coordinates. They are painted with the canvas
transform (zoom + padding) while editing and with an identity transform when
the image is exported, so what is saved is exactly what was on screen.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QTransform,
)

from fshot.settings import LineEndStyle, ShapeStyle

MIN_FONT_SIZE = 6  # matches the lower bound of the text dialog's size box
MIN_LINE_WIDTH = 1.0


class ImageTransform:
    """How image coordinates change when the base image is rotated, flipped,
    scaled or cropped. ``scale`` is the size change applied to widths and fonts."""

    def __init__(self, matrix: QTransform, scale: float = 1.0) -> None:
        self.matrix = matrix
        self.scale = scale

    @classmethod
    def rotate_clockwise(cls, width: int, height: int) -> "ImageTransform":
        # A pixel at (x, y) of a width x height image lands at (height - y, x).
        return cls(QTransform(0, 1, -1, 0, height, 0))

    @classmethod
    def flip_horizontal(cls, width: int, height: int) -> "ImageTransform":
        return cls(QTransform(-1, 0, 0, 1, width, 0))

    @classmethod
    def flip_vertical(cls, width: int, height: int) -> "ImageTransform":
        return cls(QTransform(1, 0, 0, -1, 0, height))

    @classmethod
    def resize(cls, old_size: tuple[int, int], new_size: tuple[int, int]) -> "ImageTransform":
        sx = new_size[0] / old_size[0]
        sy = new_size[1] / old_size[1]
        return cls(QTransform.fromScale(sx, sy), (sx + sy) / 2)

    @classmethod
    def crop(cls, rect: QRect) -> "ImageTransform":
        return cls(QTransform.fromTranslate(-rect.x(), -rect.y()))

    def point(self, point: QPointF) -> QPointF:
        return self.matrix.map(point)

    def rect(self, rect: QRectF) -> QRectF:
        return self.matrix.mapRect(rect.normalized())

    def length(self, value: float, minimum: float) -> float:
        """Scale a width; untouched when the image size did not change."""
        return value if self.scale == 1.0 else max(minimum, value * self.scale)


def _make_pen(color: QColor, width: float) -> QPen:
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _stroke_contains(path: QPainterPath, width: float, point: QPointF) -> bool:
    stroker = QPainterPathStroker()
    stroker.setWidth(max(1.0, width))
    stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
    stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return stroker.createStroke(path).contains(point)


class Annotation:
    """Common interface for objects that can be selected and edited."""

    color: QColor
    width: float = 1.0
    supports_color = True
    supports_width = True
    supports_font = False

    @property
    def style_width(self) -> float:
        """The value shown by the width control while this object is selected."""
        return self.width

    def set_style(
        self,
        color: QColor | None = None,
        width: float | None = None,
        font_family: str | None = None,
        font_size: int | None = None,
    ) -> bool:
        """Apply the properties this object supports; return whether anything changed."""
        changed = False
        if color is not None and self.supports_color and self.color != color:
            self.color = QColor(color)
            changed = True
        if width is not None and self.supports_width and self.width != float(width):
            self.width = float(width)
            changed = True
        if self.supports_font:
            if font_family is not None and self.font_family != font_family:
                self.font_family = font_family
                changed = True
            if font_size is not None and self.font_size != font_size:
                self.font_size = int(font_size)
                changed = True
        return changed

    def paint(self, painter: QPainter, base: QImage | None = None) -> None:
        raise NotImplementedError

    def bounds(self) -> QRectF:
        raise NotImplementedError

    def hit_test(self, point: QPointF, tolerance: float) -> bool:
        raise NotImplementedError

    def move_by(self, dx: float, dy: float) -> None:
        raise NotImplementedError

    def clone(self) -> "Annotation":
        raise NotImplementedError

    def handles(self) -> dict[str, QPointF]:
        return {}

    def set_handle(self, name: str, point: QPointF) -> None:
        return None

    def finish_edit(self) -> None:
        """Called once a drag ends, so temporary states can be normalized."""

    def transform(self, change: ImageTransform) -> None:
        """Follow a rotate, flip, resize or crop of the base image, in place."""
        raise NotImplementedError


class LineAnnotation(Annotation):
    def __init__(
        self,
        start: QPointF,
        end: QPointF,
        color: QColor,
        width: float,
        start_style: LineEndStyle,
        end_style: LineEndStyle,
    ) -> None:
        self.start = QPointF(start)
        self.end = QPointF(end)
        self.color = QColor(color)
        self.width = float(width)
        self.start_style = start_style
        self.end_style = end_style

    def clone(self) -> "LineAnnotation":
        return LineAnnotation(
            self.start, self.end, self.color, self.width, self.start_style, self.end_style
        )

    def path(self) -> QPainterPath:
        path = QPainterPath(self.start)
        path.lineTo(self.end)
        return path

    def paint(self, painter: QPainter, base: QImage | None = None) -> None:
        painter.save()
        painter.setPen(_make_pen(self.color, self.width))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(self.start, self.end)
        self._paint_end(painter, self.start, self.end, self.start_style)
        self._paint_end(painter, self.end, self.start, self.end_style)
        painter.restore()

    def _paint_end(
        self, painter: QPainter, tip: QPointF, opposite: QPointF, style: LineEndStyle
    ) -> None:
        if style is LineEndStyle.NONE:
            return
        if style is LineEndStyle.CIRCLE:
            radius = max(4.0, self.width * 1.75)
            painter.save()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self.color)
            painter.drawEllipse(tip, radius, radius)
            painter.restore()
            return

        dx = tip.x() - opposite.x()
        dy = tip.y() - opposite.y()
        if math.hypot(dx, dy) < 2:
            return
        angle = math.atan2(dy, dx)
        head_len = max(10.0, self.width * 5)
        head_angle = math.radians(28)
        for sign in (-1, 1):
            painter.drawLine(
                tip,
                QPointF(
                    tip.x() - head_len * math.cos(angle + sign * head_angle),
                    tip.y() - head_len * math.sin(angle + sign * head_angle),
                ),
            )

    def bounds(self) -> QRectF:
        margin = self.width / 2
        for style in (self.start_style, self.end_style):
            if style is LineEndStyle.CIRCLE:
                margin = max(margin, max(4.0, self.width * 1.75))
            elif style is LineEndStyle.ARROW:
                margin = max(margin, max(10.0, self.width * 5))
        return QRectF(self.start, self.end).normalized().adjusted(-margin, -margin, margin, margin)

    def hit_test(self, point: QPointF, tolerance: float) -> bool:
        return _stroke_contains(self.path(), self.width + 2 * tolerance, point)

    def move_by(self, dx: float, dy: float) -> None:
        self.start = QPointF(self.start.x() + dx, self.start.y() + dy)
        self.end = QPointF(self.end.x() + dx, self.end.y() + dy)

    def handles(self) -> dict[str, QPointF]:
        return {"start": QPointF(self.start), "end": QPointF(self.end)}

    def set_handle(self, name: str, point: QPointF) -> None:
        if name == "start":
            self.start = QPointF(point)
        elif name == "end":
            self.end = QPointF(point)

    def transform(self, change: ImageTransform) -> None:
        self.start = change.point(self.start)
        self.end = change.point(self.end)
        self.width = change.length(self.width, MIN_LINE_WIDTH)


class RectAnnotation(Annotation):
    """A rectangle or ellipse outline. ``rect`` may be un-normalized mid-drag."""

    def __init__(self, rect: QRectF, color: QColor, width: float, shape_style: ShapeStyle) -> None:
        self.rect = QRectF(rect)
        self.color = QColor(color)
        self.width = float(width)
        self.shape_style = shape_style

    def clone(self) -> "RectAnnotation":
        return RectAnnotation(self.rect, self.color, self.width, self.shape_style)

    def path(self) -> QPainterPath:
        path = QPainterPath()
        if self.shape_style is ShapeStyle.ELLIPSE:
            path.addEllipse(self.rect.normalized())
        else:
            path.addRect(self.rect.normalized())
        return path

    def paint(self, painter: QPainter, base: QImage | None = None) -> None:
        painter.save()
        painter.setPen(_make_pen(self.color, self.width))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        rect = self.rect.normalized()
        if self.shape_style is ShapeStyle.ELLIPSE:
            painter.drawEllipse(rect)
        else:
            painter.drawRect(rect)
        painter.restore()

    def bounds(self) -> QRectF:
        half = self.width / 2
        return self.rect.normalized().adjusted(-half, -half, half, half)

    def hit_test(self, point: QPointF, tolerance: float) -> bool:
        return _stroke_contains(self.path(), self.width + 2 * tolerance, point)

    def move_by(self, dx: float, dy: float) -> None:
        self.rect = self.rect.translated(dx, dy)

    def handles(self) -> dict[str, QPointF]:
        rect = self.rect
        left, right, top, bottom = rect.left(), rect.right(), rect.top(), rect.bottom()
        cx, cy = (left + right) / 2, (top + bottom) / 2
        return {
            "nw": QPointF(left, top),
            "n": QPointF(cx, top),
            "ne": QPointF(right, top),
            "e": QPointF(right, cy),
            "se": QPointF(right, bottom),
            "s": QPointF(cx, bottom),
            "sw": QPointF(left, bottom),
            "w": QPointF(left, cy),
        }

    def set_handle(self, name: str, point: QPointF) -> None:
        rect = QRectF(self.rect)
        if "n" in name:
            rect.setTop(point.y())
        if "s" in name:
            rect.setBottom(point.y())
        if "w" in name:
            rect.setLeft(point.x())
        if "e" in name:
            rect.setRight(point.x())
        self.rect = rect

    def finish_edit(self) -> None:
        self.rect = self.rect.normalized()

    def transform(self, change: ImageTransform) -> None:
        self.rect = change.rect(self.rect)
        self.width = change.length(self.width, MIN_LINE_WIDTH)


class PenAnnotation(Annotation):
    """A freehand stroke stored as a polyline. It can be moved but not reshaped."""

    def __init__(self, points: list[QPointF], color: QColor, width: float) -> None:
        self.points = [QPointF(point) for point in points]
        self.color = QColor(color)
        self.width = float(width)

    def clone(self) -> "PenAnnotation":
        return PenAnnotation(self.points, self.color, self.width)

    def path(self) -> QPainterPath:
        path = QPainterPath(self.points[0])
        for point in self.points[1:]:
            path.lineTo(point)
        return path

    def paint(self, painter: QPainter, base: QImage | None = None) -> None:
        if len(self.points) < 2:
            return
        painter.save()
        painter.setPen(_make_pen(self.color, self.width))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(self.path())
        painter.restore()

    def bounds(self) -> QRectF:
        half = self.width / 2
        return self.path().boundingRect().adjusted(-half, -half, half, half)

    def hit_test(self, point: QPointF, tolerance: float) -> bool:
        if len(self.points) < 2:
            return False
        return _stroke_contains(self.path(), self.width + 2 * tolerance, point)

    def move_by(self, dx: float, dy: float) -> None:
        self.points = [QPointF(point.x() + dx, point.y() + dy) for point in self.points]

    def transform(self, change: ImageTransform) -> None:
        self.points = [change.point(point) for point in self.points]
        self.width = change.length(self.width, MIN_LINE_WIDTH)


class TextAnnotation(Annotation):
    """Text (one or more lines) anchored at the first line's baseline-left corner."""

    supports_width = False
    supports_font = True

    def __init__(self, pos: QPointF, text: str, color: QColor, font_family: str, font_size: int) -> None:
        self.pos = QPointF(pos)
        self.text = text
        self.color = QColor(color)
        self.font_family = font_family
        self.font_size = font_size

    def clone(self) -> "TextAnnotation":
        return TextAnnotation(self.pos, self.text, self.color, self.font_family, self.font_size)

    def font(self) -> QFont:
        return QFont(self.font_family, self.font_size)

    def lines(self) -> list[str]:
        return self.text.split("\n")

    def paint(self, painter: QPainter, base: QImage | None = None) -> None:
        painter.save()
        painter.setPen(self.color)
        font = self.font()
        painter.setFont(font)
        step = QFontMetricsF(font).lineSpacing()
        for index, line in enumerate(self.lines()):
            painter.drawText(QPointF(self.pos.x(), self.pos.y() + index * step), line)
        painter.restore()

    def bounds(self) -> QRectF:
        metrics = QFontMetricsF(self.font())
        lines = self.lines()
        return QRectF(
            self.pos.x(),
            self.pos.y() - metrics.ascent(),
            max(metrics.horizontalAdvance(line) for line in lines),
            metrics.height() + (len(lines) - 1) * metrics.lineSpacing(),
        )

    def hit_test(self, point: QPointF, tolerance: float) -> bool:
        return self.bounds().adjusted(-tolerance, -tolerance, tolerance, tolerance).contains(point)

    def move_by(self, dx: float, dy: float) -> None:
        self.pos = QPointF(self.pos.x() + dx, self.pos.y() + dy)

    def transform(self, change: ImageTransform) -> None:
        # Text stays upright and unmirrored: only its center follows the image.
        center = change.point(self.bounds().center())
        if change.scale != 1.0:
            self.font_size = max(MIN_FONT_SIZE, round(self.font_size * change.scale))
        now = self.bounds().center()
        self.pos = QPointF(self.pos.x() + center.x() - now.x(), self.pos.y() + center.y() - now.y())


class MosaicAnnotation(RectAnnotation):
    """A pixelated region. It samples the base screenshot each time it is painted,
    so moving or resizing it re-pixelates whatever is underneath."""

    def __init__(self, rect: QRectF, block: int) -> None:
        super().__init__(rect, QColor("#868e96"), 1, ShapeStyle.RECTANGLE)
        self.block = max(2, min(80, int(block)))
        self._cache_key: tuple | None = None
        self._cache: QImage | None = None

    supports_color = False

    @property
    def style_width(self) -> float:
        return self.block / 3

    def clone(self) -> "MosaicAnnotation":
        return MosaicAnnotation(self.rect, self.block)

    def set_style(self, color=None, width=None, font_family=None, font_size=None) -> bool:
        # The stroke-width control doubles as the mosaic block size, as when drawing.
        if width is None:
            return False
        block = max(2, min(80, int(width) * 3))
        changed = block != self.block
        self.block = block
        return changed

    def _target(self, base: QImage) -> QRect:
        return self.rect.normalized().toRect().intersected(QRect(0, 0, base.width(), base.height()))

    def paint(self, painter: QPainter, base: QImage | None = None) -> None:
        if base is None:
            return
        target = self._target(base)
        if target.width() < 2 or target.height() < 2:
            return
        key = (target.x(), target.y(), target.width(), target.height(), self.block, base.cacheKey())
        if key != self._cache_key:
            cols = -(-target.width() // self.block)
            rows = -(-target.height() // self.block)
            small = base.copy(target).scaled(
                cols, rows, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation
            )
            self._cache = small.scaled(
                cols * self.block, rows * self.block,
                Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation,
            ).copy(0, 0, target.width(), target.height())
            self._cache_key = key
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.drawImage(target.topLeft(), self._cache)
        painter.restore()

    def transform(self, change: ImageTransform) -> None:
        self.rect = change.rect(self.rect)
        if change.scale != 1.0:
            self.block = max(2, min(80, round(self.block * change.scale)))

    def bounds(self) -> QRectF:
        return self.rect.normalized()

    def hit_test(self, point: QPointF, tolerance: float) -> bool:
        return self.rect.normalized().adjusted(-tolerance, -tolerance, tolerance, tolerance).contains(point)
