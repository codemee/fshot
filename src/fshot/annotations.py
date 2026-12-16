"""Editable annotation objects drawn on top of the base screenshot.

Annotations live in image coordinates. They are painted with the canvas
transform (zoom + padding) while editing and with an identity transform when
the image is exported, so what is saved is exactly what was on screen.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import NamedTuple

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

    def swallows(self, rect: QRectF) -> bool:
        """Whether an object with these bounds vanishes with the edit."""
        return False


class SpliceTransform(ImageTransform):
    """Columns (``axis`` ``"x"``) or rows (``"y"``) from ``start`` to ``end`` were cut out
    and ``gap`` blank pixels left in their place.

    What lies before the strip stays put, what lies after it moves up by the strip's
    size minus the gap, and anything inside the strip is squeezed into the gap, so an
    object spanning the join shrinks instead of tearing."""

    def __init__(self, axis: str, start: int, end: int, gap: int) -> None:
        super().__init__(QTransform())
        self.axis = axis
        self.start = start
        self.end = end
        self.gap = gap

    def _map(self, value: float) -> float:
        if value <= self.start:
            return value
        if value >= self.end:
            return value - (self.end - self.start) + self.gap
        return self.start + self.gap * (value - self.start) / (self.end - self.start)

    def point(self, point: QPointF) -> QPointF:
        if self.axis == "x":
            return QPointF(self._map(point.x()), point.y())
        return QPointF(point.x(), self._map(point.y()))

    def rect(self, rect: QRectF) -> QRectF:
        rect = rect.normalized()
        if self.axis == "x":
            low, high = self._map(rect.left()), self._map(rect.right())
            return QRectF(low, rect.top(), high - low, rect.height())
        low, high = self._map(rect.top()), self._map(rect.bottom())
        return QRectF(rect.left(), low, rect.width(), high - low)

    def swallows(self, rect: QRectF) -> bool:
        rect = rect.normalized()
        low, high = (rect.left(), rect.right()) if self.axis == "x" else (rect.top(), rect.bottom())
        return self.start <= low and high <= self.end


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


SNAP_BOX = "box"  # anchored by position inside the object's box: survives resizing
SNAP_PATH = "path"  # anchored by fraction of the outline's length: survives reshaping

_next_uid = 1


@dataclass(frozen=True)
class AnchorLink:
    """Where a line end is glued: the object with id ``uid`` and a spot on its outline.

    ``box`` links store (a, b) as fractions of the object's box; ``path`` links store
    ``a`` as the fraction of the outline's length."""

    uid: int
    kind: str
    a: float
    b: float = 0.0


class SnapHit(NamedTuple):
    """Where a line end would glue: the spot, the link that finds it again, and whether the
    spot is one of the object's own handles (as opposed to anywhere along its outline)."""

    point: QPointF
    link: AnchorLink
    at_handle: bool = False


def _polylines(path: QPainterPath) -> list[list[QPointF]]:
    lines = []
    for polygon in path.toSubpathPolygons():
        points = [polygon.at(index) for index in range(polygon.count())]
        if len(points) > 1 and polygon.isClosed() and points[0] != points[-1]:
            points.append(points[0])
        if len(points) > 1:
            lines.append(points)
    return lines


def _nearest_on_polylines(
    lines: list[list[QPointF]], point: QPointF
) -> tuple[float, QPointF, float] | None:
    """The closest spot on the polylines: (distance, spot, fraction of first line's length)."""
    best = None
    for line_index, points in enumerate(lines):
        total = sum(math.hypot(b.x() - a.x(), b.y() - a.y()) for a, b in zip(points, points[1:]))
        run = 0.0
        for a, b in zip(points, points[1:]):
            dx, dy = b.x() - a.x(), b.y() - a.y()
            length = math.hypot(dx, dy)
            if length == 0:
                continue
            t = max(0.0, min(1.0, ((point.x() - a.x()) * dx + (point.y() - a.y()) * dy) / (length * length)))
            spot = QPointF(a.x() + dx * t, a.y() + dy * t)
            distance = math.hypot(point.x() - spot.x(), point.y() - spot.y())
            if best is None or distance < best[0]:
                fraction = (run + t * length) / total if line_index == 0 and total else 0.0
                best = (distance, spot, fraction)
            run += length
    return best


class Annotation:
    """Common interface for objects that can be selected and edited."""

    color: QColor
    width: float = 1.0
    supports_color = True
    supports_width = True
    supports_font = False
    anchor_kind = SNAP_BOX
    _uid: int | None = None

    @property
    def uid(self) -> int:
        """A number that stays the same across clones, so links survive undo."""
        global _next_uid
        if self._uid is None:
            self._uid = _next_uid
            _next_uid += 1
        return self._uid

    def adopt_uid(self, uid: int) -> None:
        global _next_uid
        self._uid = uid
        _next_uid = max(_next_uid, uid + 1)

    def _carry_identity(self, copy: "Annotation") -> "Annotation":
        copy._uid = self.uid
        return copy

    def outline(self) -> QPainterPath:
        """The geometric outline line ends can be glued to (no stroke width)."""
        return self.path()

    def path(self) -> QPainterPath:
        raise NotImplementedError

    def anchor_handles(self) -> list[QPointF]:
        """The points on the outline that line ends prefer to glue to (the corners and
        edge middles of the object's box unless a subclass knows better)."""
        box = self.outline().boundingRect()
        left, right, top, bottom = box.left(), box.right(), box.top(), box.bottom()
        cx, cy = box.center().x(), box.center().y()
        return [
            QPointF(left, top), QPointF(cx, top), QPointF(right, top), QPointF(right, cy),
            QPointF(right, bottom), QPointF(cx, bottom), QPointF(left, bottom), QPointF(left, cy),
        ]

    def snap(self, point: QPointF, tolerance: float) -> SnapHit | None:
        """Where a line end near ``point`` would glue: a handle if one is within
        ``tolerance``, otherwise the closest spot on the outline."""
        if not self.bounds().adjusted(-tolerance, -tolerance, tolerance, tolerance).contains(point):
            return None
        path = self.outline()
        lines = _polylines(path)
        if self.anchor_kind == SNAP_PATH:
            lines = lines[:1]
        handle = None
        for candidate in self.anchor_handles():
            distance = math.hypot(candidate.x() - point.x(), candidate.y() - point.y())
            if distance <= tolerance and (handle is None or distance < handle[0]):
                handle = (distance, candidate)
        if handle is not None:
            spot, at_handle = QPointF(handle[1]), True
        else:
            best = _nearest_on_polylines(lines, point)
            if best is None or best[0] > tolerance:
                return None
            spot, at_handle = best[1], False
        if self.anchor_kind == SNAP_PATH:
            nearest = _nearest_on_polylines(lines, spot)
            return SnapHit(spot, AnchorLink(self.uid, SNAP_PATH, nearest[2] if nearest else 0.0), at_handle)
        box = path.boundingRect()
        u = (spot.x() - box.left()) / box.width() if box.width() else 0.5
        v = (spot.y() - box.top()) / box.height() if box.height() else 0.5
        return SnapHit(spot, AnchorLink(self.uid, SNAP_BOX, u, v), at_handle)
    def anchor_point(self, link: AnchorLink) -> QPointF | None:
        """Where a link to this object lands now, after the object moved or changed."""
        path = self.outline()
        if link.kind == SNAP_PATH:
            lines = _polylines(path)
            if not lines:
                return None
            points = lines[0]
            total = sum(math.hypot(b.x() - a.x(), b.y() - a.y()) for a, b in zip(points, points[1:]))
            remaining = max(0.0, min(1.0, link.a)) * total
            for a, b in zip(points, points[1:]):
                length = math.hypot(b.x() - a.x(), b.y() - a.y())
                if length and remaining <= length:
                    t = remaining / length
                    return QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t)
                remaining -= length
            return QPointF(points[-1])
        box = path.boundingRect()
        return QPointF(box.left() + link.a * box.width(), box.top() + link.b * box.height())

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
    anchor_kind = SNAP_PATH

    def __init__(
        self,
        start: QPointF,
        end: QPointF,
        color: QColor,
        width: float,
        start_style: LineEndStyle,
        end_style: LineEndStyle,
        control1: QPointF | None = None,
        control2: QPointF | None = None,
        start_link: AnchorLink | None = None,
        end_link: AnchorLink | None = None,
    ) -> None:
        # Ends glued to another object; the canvas keeps them on that object's outline.
        self.start_link = start_link
        self.end_link = end_link
        self.start = QPointF(start)
        self.end = QPointF(end)
        self.color = QColor(color)
        self.width = float(width)
        self.start_style = start_style
        self.end_style = end_style
        # A cubic Bezier curve. ``None`` controls sit on the straight line (at 1/3 and
        # 2/3), so an untouched line is straight and follows its endpoints.
        self._control1 = QPointF(control1) if control1 is not None else None
        self._control2 = QPointF(control2) if control2 is not None else None

    @property
    def control1(self) -> QPointF:
        if self._control1 is not None:
            return QPointF(self._control1)
        return self.start + (self.end - self.start) / 3

    @property
    def control2(self) -> QPointF:
        if self._control2 is not None:
            return QPointF(self._control2)
        return self.start + (self.end - self.start) * 2 / 3

    @property
    def is_curved(self) -> bool:
        return self._control1 is not None or self._control2 is not None

    def clone(self) -> "LineAnnotation":
        return self._carry_identity(
            LineAnnotation(
                self.start, self.end, self.color, self.width, self.start_style, self.end_style,
                self._control1, self._control2, self.start_link, self.end_link,
            )
        )

    def link_of(self, name: str) -> AnchorLink | None:
        return self.start_link if name == "start" else self.end_link

    def set_link(self, name: str, link: AnchorLink | None) -> None:
        if name == "start":
            self.start_link = link
        else:
            self.end_link = link

    def path(self) -> QPainterPath:
        path = QPainterPath(self.start)
        if self.is_curved:
            path.cubicTo(self.control1, self.control2, self.end)
        else:
            path.lineTo(self.end)
        return path

    def _tangent_source(self, at_end: bool) -> QPointF:
        """The point the curve approaches the given end from, for arrowhead direction."""
        tip = self.end if at_end else self.start
        candidates = (self.control2, self.control1) if at_end else (self.control1, self.control2)
        for point in candidates:
            if math.hypot(point.x() - tip.x(), point.y() - tip.y()) >= 2:
                return point
        return self.start if at_end else self.end

    def paint(self, painter: QPainter, base: QImage | None = None) -> None:
        painter.save()
        painter.setPen(_make_pen(self.color, self.width))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.is_curved:
            painter.drawPath(self.path())
        else:
            painter.drawLine(self.start, self.end)
        self._paint_end(painter, self.start, self._tangent_source(False), self.start_style)
        self._paint_end(painter, self.end, self._tangent_source(True), self.end_style)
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
        box = self.path().controlPointRect() if self.is_curved else QRectF(self.start, self.end).normalized()
        return box.adjusted(-margin, -margin, margin, margin)

    def hit_test(self, point: QPointF, tolerance: float) -> bool:
        return _stroke_contains(self.path(), self.width + 2 * tolerance, point)

    def move_by(self, dx: float, dy: float) -> None:
        self.start = QPointF(self.start.x() + dx, self.start.y() + dy)
        self.end = QPointF(self.end.x() + dx, self.end.y() + dy)
        if self._control1 is not None:
            self._control1 = QPointF(self._control1.x() + dx, self._control1.y() + dy)
        if self._control2 is not None:
            self._control2 = QPointF(self._control2.x() + dx, self._control2.y() + dy)

    def anchor_handles(self) -> list[QPointF]:
        return [QPointF(self.start), QPointF(self.end)]

    def reset_control(self, name: str) -> bool:
        """Put a control point back on the straight line; return whether it moved."""
        if name == "control1" and self._control1 is not None:
            self._control1 = None
            return True
        if name == "control2" and self._control2 is not None:
            self._control2 = None
            return True
        return False

    def handles(self) -> dict[str, QPointF]:
        return {
            "start": QPointF(self.start),
            "end": QPointF(self.end),
            "control1": self.control1,
            "control2": self.control2,
        }

    def set_handle(self, name: str, point: QPointF) -> None:
        if name == "start":
            self.start = QPointF(point)
        elif name == "end":
            self.end = QPointF(point)
        elif name == "control1":
            self._control1 = QPointF(point)
        elif name == "control2":
            self._control2 = QPointF(point)

    def transform(self, change: ImageTransform) -> None:
        self.start = change.point(self.start)
        self.end = change.point(self.end)
        if self._control1 is not None:
            self._control1 = change.point(self._control1)
        if self._control2 is not None:
            self._control2 = change.point(self._control2)
        self.width = change.length(self.width, MIN_LINE_WIDTH)


class RectAnnotation(Annotation):
    """A rectangle or ellipse outline. ``rect`` may be un-normalized mid-drag."""

    def __init__(self, rect: QRectF, color: QColor, width: float, shape_style: ShapeStyle) -> None:
        self.rect = QRectF(rect)
        self.color = QColor(color)
        self.width = float(width)
        self.shape_style = shape_style

    def anchor_handles(self) -> list[QPointF]:
        points = super().anchor_handles()
        if self.shape_style is ShapeStyle.ELLIPSE:
            return [points[1], points[3], points[5], points[7]]  # only the edge middles touch it
        return points

    def clone(self) -> "RectAnnotation":
        return self._carry_identity(RectAnnotation(self.rect, self.color, self.width, self.shape_style))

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

    anchor_kind = SNAP_PATH

    def __init__(self, points: list[QPointF], color: QColor, width: float) -> None:
        self.points = [QPointF(point) for point in points]
        self.color = QColor(color)
        self.width = float(width)

    def anchor_handles(self) -> list[QPointF]:
        return [QPointF(self.points[0]), QPointF(self.points[-1])]

    def clone(self) -> "PenAnnotation":
        return self._carry_identity(PenAnnotation(self.points, self.color, self.width))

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
        return self._carry_identity(
            TextAnnotation(self.pos, self.text, self.color, self.font_family, self.font_size)
        )

    def path(self) -> QPainterPath:
        """The text's virtual frame, which line ends can be glued to."""
        path = QPainterPath()
        path.addRect(self.bounds())
        return path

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
        return self._carry_identity(MosaicAnnotation(self.rect, self.block))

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
