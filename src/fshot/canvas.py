from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QImage,
    QMouseEvent,
    QPainter,
    QPen,
    QPolygon,
    QPixmap,
    QTransform,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from fshot.annotations import (
    Annotation,
    ImageTransform,
    LineAnnotation,
    MosaicAnnotation,
    PenAnnotation,
    RectAnnotation,
    SnapHit,
    SpliceTransform,
    TextAnnotation,
)
from fshot.dialogs import TextDialog
from fshot.editable_png import HistoryEntry
from fshot.settings import DrawingSettings, Tool
from fshot.splice import drag_span, effective_gap, splice_image, valid_span

CANVAS_PADDING = 14
HANDLE_SIZE = 8
# How close (in widget pixels) a click must be to an annotation to select it.
HIT_TOLERANCE = 6
MAX_UNDO = 50
# How close (in widget pixels) a dragged line end must come to an outline to glue to it.
SNAP_DISTANCE = 10
SNAP_HANDLE_COLOR = QColor("#f08c00")  # marks a line end that lands exactly on a handle


@dataclass
class _Drag:
    """An in-progress move/resize of the selected annotation."""

    kind: str  # "move" or a handle name
    last: QPointF
    pushed: bool = False


class ImageCanvas(QWidget):
    changed = Signal()
    zoomChanged = Signal(float)
    # Right click (or the menu key): the window builds the menu, at this global position.
    contextRequested = Signal(QPoint)

    def __init__(self, image: QImage, settings: DrawingSettings) -> None:
        super().__init__()
        # The screenshot itself. Line/rectangle/pen/text live in ``_items`` and are
        # only merged into the pixels when exporting (or before a geometry edit).
        self._base = image.convertToFormat(QImage.Format.Format_ARGB32)
        self._items: list[Annotation] = []
        self._selected: Annotation | None = None
        self._drag: _Drag | None = None
        self._style_key: tuple | None = None
        self.settings = settings
        self.tool = Tool.PEN
        self.zoom = 1.0
        self._start: QPoint | None = None
        self._preview: QPoint | None = None
        self._raw_preview: QPoint | None = None
        self._pen_points: list[QPointF] = []
        # Spots on other objects' outlines that the line being drawn or dragged glues to.
        self._start_snap: SnapHit | None = None
        self._end_snap: SnapHit | None = None
        self._drag_snap: SnapHit | None = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._crop_rect = QRect(0, 0, self._base.width(), self._base.height())
        self._crop_handle: str | None = None
        self._crop_start_rect: QRect | None = None
        # Each entry holds the base image (None when unchanged), an annotation snapshot,
        # and the kind of picture edit that made it.
        self._undo: list[HistoryEntry] = []
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._sync_size()
        self._update_cursor()

    @property
    def image(self) -> QImage:
        """The base screenshot, without editable annotations."""
        return self._base

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def annotations(self) -> list[Annotation]:
        return list(self._items)

    @property
    def history(self) -> list[HistoryEntry]:
        """The undo stack, oldest step first, for saving into an editable file."""
        return list(self._undo)

    @property
    def has_picture_history(self) -> bool:
        """Whether some step could bring back an earlier picture (rotate, crop, ...)."""
        return any(entry.image is not None for entry in self._undo)

    def set_annotations(
        self,
        items: list[Annotation],
        history: list[HistoryEntry] | None = None,
    ) -> None:
        """Install annotations (and undo steps) restored from a file."""
        self._items = list(items)
        self._selected = None
        self._drag = None
        self._undo = list(history or [])[-MAX_UNDO:]
        self._style_key = None
        self._refresh_links()
        self.update()

    @property
    def selected_annotation(self) -> Annotation | None:
        return self._selected

    @property
    def measurement(self) -> tuple[int, int] | None:
        if self.tool is not Tool.MEASURE or self._start is None or self._preview is None:
            return None
        return (
            abs(self._preview.x() - self._start.x()),
            abs(self._preview.y() - self._start.y()),
        )

    def set_tool(self, tool: Tool) -> None:
        if self.tool is Tool.MEASURE and tool is not Tool.MEASURE:
            self._start = None
            self._preview = None
        # The selection survives a tool change, so a finished drawing can still be adjusted.
        self._drag = None
        self.tool = tool
        self._update_cursor()
        self.update()

    def set_zoom(self, zoom: float) -> None:
        self.zoom = max(0.01, min(8.0, zoom))
        self._sync_size()
        self.update()
        self.zoomChanged.emit(self.zoom)

    def zoom_in(self) -> None:
        self.set_zoom(self.zoom + 0.25)

    def zoom_out(self) -> None:
        self.set_zoom(self.zoom - 0.25)

    def undo(self) -> None:
        if not self._undo:
            return
        entry = self._undo.pop()
        if entry.image is not None:
            self._base = entry.image
        self._items = entry.items
        self._selected = None
        self._drag = None
        self._style_key = None
        self._image_geometry_changed()

    def rotate_clockwise(self) -> None:
        change = ImageTransform.rotate_clockwise(self._base.width(), self._base.height())
        self._edit_base(self._base.transformed(QTransform().rotate(90)), change, kind="rotate")

    def flip_horizontal(self) -> None:
        change = ImageTransform.flip_horizontal(self._base.width(), self._base.height())
        self._edit_base(self._base.flipped(Qt.Orientation.Horizontal), change, kind="flip")

    def flip_vertical(self) -> None:
        change = ImageTransform.flip_vertical(self._base.width(), self._base.height())
        self._edit_base(self._base.flipped(Qt.Orientation.Vertical), change, kind="flip")

    def scale_down(self, percent: int) -> bool:
        if not 1 <= percent < 100:
            return False
        width = max(1, round(self._base.width() * percent / 100))
        height = max(1, round(self._base.height() * percent / 100))
        if width == self._base.width() and height == self._base.height():
            return False
        change = ImageTransform.resize((self._base.width(), self._base.height()), (width, height))
        self._edit_base(
            self._base.scaled(
                width,
                height,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ),
            change,
            kind="resize",
        )
        return True

    def export_image(self) -> QImage:
        """Return the base image with every annotation painted onto a copy."""
        image = self._base.copy()
        if self._items:
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            for item in self._items:
                item.paint(painter, self._base)
            painter.end()
        return image

    # ------------------------------------------------------------------ painting

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        target = QRect(
            CANVAS_PADDING,
            CANVAS_PADDING,
            int(self._base.width() * self.zoom),
            int(self._base.height() * self.zoom),
        )
        painter.drawImage(target, self._base)
        self._draw_crop_handles(painter)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.translate(CANVAS_PADDING, CANVAS_PADDING)
        painter.scale(self.zoom, self.zoom)
        # What lies outside the image is not exported, so do not show it either.
        painter.setClipRect(QRectF(0, 0, self._base.width(), self._base.height()))
        for item in self._items:
            item.paint(painter, self._base)
        preview = self._preview_annotation()
        if preview is not None:
            preview.paint(painter, self._base)
        painter.restore()

        self._draw_selection(painter)
        self._draw_snap_marks(painter)
        self._draw_splice_preview(painter)
        if (
            self._start is not None
            and self._preview is not None
            and self.tool in {Tool.MEASURE, Tool.MOSAIC}
        ):
            painter.setBrush(Qt.BrushStyle.NoBrush)
            rect = QRect(self._to_widget(self._start), self._to_widget(self._preview)).normalized()
            if self.tool == Tool.MOSAIC:
                self._draw_selection_rect(painter, rect)
            else:
                self._draw_measurement(painter, rect, self._to_widget(self._preview))

    def _preview_annotation(self) -> Annotation | None:
        if self._start is None:
            return None
        if self.tool is Tool.PEN:
            return PenAnnotation(self._pen_points, self.settings.color, self.settings.line_width)
        if self._preview is None:
            return None
        if self.tool is Tool.LINE:
            return self._make_line(self._start, self._preview, self._start_snap, self._end_snap)
        if self.tool is Tool.RECTANGLE:
            return self._make_rect(self._start, self._preview)
        return None

    def _make_line(
        self,
        start: QPoint,
        end: QPoint,
        start_snap: SnapHit | None = None,
        end_snap: SnapHit | None = None,
    ) -> LineAnnotation:
        line = LineAnnotation(
            QPointF(start),
            QPointF(end),
            self.settings.color,
            self.settings.line_width,
            self.settings.line_start_style,
            self.settings.line_end_style,
        )
        if start_snap is not None:
            line.start, line.start_link = QPointF(start_snap[0]), start_snap[1]
        if end_snap is not None:
            line.end, line.end_link = QPointF(end_snap[0]), end_snap[1]
        return line

    def _make_rect(self, start: QPoint, end: QPoint) -> RectAnnotation:
        return RectAnnotation(
            QRectF(QRect(start, end).normalized()),
            self.settings.color,
            self.settings.line_width,
            self.settings.shape_style,
        )

    # -------------------------------------------------------------------- mouse

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        handle = self._crop_handle_at(event.position().toPoint())
        if handle:
            self._crop_handle = handle
            self._crop_start_rect = QRect(self._crop_rect)
            return
        point = self._to_image(event.position().toPoint())
        if not self._contains(point):
            return
        if self.tool is Tool.SELECT:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self._press_select(event.position())
            return
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        # Every tool can adjust the selected object through its handles; any other
        # press starts something new and drops the selection.
        if self._selected is not None:
            name = self._handle_at(self._selected, event.position())
            if name:
                self._drag = _Drag(name, self._to_image_f(event.position()))
                return
            self._selected = None
            self._style_key = None
            self.update()
        if self.tool == Tool.TEXT:
            self._place_text(point)
            return
        self._start = point
        self._end_snap = None
        self._start_snap = None
        if self.tool is Tool.LINE and not self._snap_disabled(event):
            self._start_snap = self._snap_at(self._to_image_f(event.position()))
        self._raw_preview = point
        self._preview = point
        self._pen_points = [QPointF(point)] if self.tool is Tool.PEN else []

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._crop_handle and self._crop_start_rect:
            self._drag_crop_handle(event.position().toPoint())
            self.update()
            return
        if self._drag is not None:
            self._drag_selected(event)
            return
        handle = self._crop_handle_at(event.position().toPoint()) if self._start is None else None
        if handle:
            self.setCursor(self._cursor_for_crop_handle(handle))
            return
        if self.tool is Tool.SELECT:
            self._update_select_cursor(event.position())
            return
        if self._start is None and self._selected is not None:
            name = self._handle_at(self._selected, event.position())
            if name:
                self.setCursor(self._cursor_for_annotation_handle(name))
                return
        self._update_cursor()
        if self._start is None:
            return
        point = self._to_image(event.position().toPoint())
        point = self._clamp(point)
        if self.tool == Tool.PEN and self._pen_points:
            if QPointF(point) != self._pen_points[-1]:
                self._pen_points.append(QPointF(point))
        self._raw_preview = point
        self._preview = self._constrained_point(point, bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
        if self.tool is Tool.LINE:
            self._end_snap = self._line_end_snap(event)
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._crop_handle:
            if self._crop_rect != QRect(0, 0, self._base.width(), self._base.height()):
                self._apply_crop()
            self._crop_handle = None
            self._crop_start_rect = None
            self.update()
            return
        if self._drag is not None:
            self._finish_drag()
            return
        if event.button() != Qt.MouseButton.LeftButton or self._start is None:
            return
        end = self._constrained_point(
            self._clamp(self._to_image(event.position().toPoint())),
            bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
        if self.tool == Tool.LINE:
            line = self._make_line(self._start, end, self._start_snap, self._line_end_snap(event))
            if line.start != line.end:
                self._add_item(line)
        elif self.tool == Tool.RECTANGLE:
            if end != self._start:
                self._add_item(self._make_rect(self._start, end))
        elif self.tool == Tool.PEN:
            if len(self._pen_points) >= 2:
                self._add_item(
                    PenAnnotation(self._pen_points, self.settings.color, self.settings.line_width)
                )
        elif self.tool == Tool.MOSAIC:
            self._add_mosaic(QRect(self._start, end).normalized())
        elif self.tool == Tool.SPLICE:
            span = self._splice_span()
            if span is not None:
                self._start = None
                self._preview = None
                self.splice(*span)
        elif self.tool == Tool.MEASURE:
            self._preview = end
            self.update()
            return
        self._start = None
        self._preview = None
        self._pen_points = []
        self._start_snap = self._end_snap = None
        self.update()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        item = self._selected
        if event.button() == Qt.MouseButton.LeftButton and isinstance(item, LineAnnotation):
            name = self._handle_at(item, event.position())
            if name in {"control1", "control2"}:
                # Double-clicking a control point puts it back on the straight line.
                if item.clone().reset_control(name):
                    self._push_undo()
                    item.reset_control(name)
                    self.changed.emit()
                    self.update()
                return
        if self.tool is Tool.SELECT and event.button() == Qt.MouseButton.LeftButton:
            item = self._item_at(self._to_image_f(event.position()))
            if isinstance(item, TextAnnotation):
                self._selected = item
                self._edit_text(item)
                return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event) -> None:
        if self._drag is not None or self._start is not None:
            return
        # A right click picks the object under the cursor, like a left click in the select
        # tool, so the menu acts on what the user pointed at. The menu key keeps the selection.
        if event.reason() == event.Reason.Mouse:
            self._selected = self._item_at(self._to_image_f(QPointF(event.pos())))
            self._style_key = None
            self.update()
        self.contextRequested.emit(event.globalPos())
        event.accept()

    # ---------------------------------------------------------------- selection

    def _press_select(self, widget_pos: QPointF) -> None:
        if self._selected is not None:
            name = self._handle_at(self._selected, widget_pos)
            if name:
                self._drag = _Drag(name, self._to_image_f(widget_pos))
                return
        item = self._item_at(self._to_image_f(widget_pos))
        self._selected = item
        self._style_key = None
        if item is not None:
            self._drag = _Drag("move", self._to_image_f(widget_pos))
        self._update_select_cursor(widget_pos)
        self.update()

    def _item_at(self, point: QPointF) -> Annotation | None:
        tolerance = HIT_TOLERANCE / self.zoom
        for item in reversed(self._items):
            if item.hit_test(point, tolerance):
                return item
        return None

    def _handle_at(self, item: Annotation, widget_pos: QPointF) -> str | None:
        half = HANDLE_SIZE / 2 + 2
        for name, point in item.handles().items():
            center = self._to_widget_f(point)
            if abs(center.x() - widget_pos.x()) <= half and abs(center.y() - widget_pos.y()) <= half:
                return name
        return None

    def _drag_selected(self, event: QMouseEvent) -> None:
        drag, item = self._drag, self._selected
        if drag is None or item is None:
            return
        point = self._to_image_f(event.position())
        if drag.kind == "move":
            dx, dy = point.x() - drag.last.x(), point.y() - drag.last.y()
            if dx == 0 and dy == 0:
                return
            self._ensure_drag_undo(drag)
            if isinstance(item, LineAnnotation):
                item.set_link("start", None)  # moving the whole line unglues it
                item.set_link("end", None)
            item.move_by(dx, dy)
            drag.last = point
        else:
            point = self._clamp_f(point)
            snap = None
            if isinstance(item, LineAnnotation) and drag.kind in {"start", "end"}:
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    anchor = item.end if drag.kind == "start" else item.start
                    point = self._axis_aligned(anchor, point)
                elif not self._snap_disabled(event):
                    snap = self._snap_at(self._to_image_f(event.position()), item)
                if snap is not None:
                    point = snap[0]
                self._ensure_drag_undo(drag)
                item.set_link(drag.kind, snap[1] if snap is not None else None)
            else:
                self._ensure_drag_undo(drag)
            self._drag_snap = snap
            item.set_handle(drag.kind, point)
        self._refresh_links()
        self.update()

    def _ensure_drag_undo(self, drag: _Drag) -> None:
        # Snapshot lazily so a plain click on an item does not create an undo step.
        if not drag.pushed:
            self._push_undo()
            drag.pushed = True

    def _finish_drag(self) -> None:
        drag, item = self._drag, self._selected
        self._drag = None
        self._drag_snap = None
        if drag is None:
            return
        if item is not None:
            item.finish_edit()
        if drag.pushed:
            self.changed.emit()
        self.update()

    def apply_style(self, **style) -> bool:
        """Restyle the selected annotation (color, width, font_family, font_size).

        Consecutive edits of the same property on the same object, such as dragging
        a slider, share one undo step.
        """
        item = self._selected
        if item is None or item not in self._items:
            return False
        style = {key: value for key, value in style.items() if value is not None}
        if not item.clone().set_style(**style):
            return False
        key = (id(item), tuple(sorted(style)))
        if key != self._style_key:
            self._push_undo()
            self._style_key = key
        item.set_style(**style)
        self._refresh_links()
        self.changed.emit()
        self.update()
        return True

    def delete_selected(self) -> bool:
        if self._selected is None or self._selected not in self._items:
            return False
        self._push_undo()
        self._items.remove(self._selected)
        self._selected = None
        self._drag = None
        self._refresh_links()
        self.changed.emit()
        self.update()
        return True

    def _ask_text(self, text: str, family: str, size: int, color: QColor) -> tuple[str, str, int] | None:
        """Show the text dialog; return (text, font family, size) or None if cancelled."""
        dialog = TextDialog(self, text, family, size, color)
        if dialog.exec() != TextDialog.DialogCode.Accepted or not dialog.text():
            return None
        return dialog.text(), dialog.font_family(), dialog.font_size()

    def edit_selected_text(self) -> bool:
        if isinstance(self._selected, TextAnnotation) and self._selected in self._items:
            self._edit_text(self._selected)
            return True
        return False

    def _edit_text(self, item: TextAnnotation) -> None:
        answer = self._ask_text(item.text, item.font_family, item.font_size, item.color)
        if answer is None:
            return
        text, family, size = answer
        if (text, family, size) == (item.text, item.font_family, item.font_size):
            return
        self._push_undo()
        item.text = text
        item.set_style(font_family=family, font_size=size)
        # Remember the choice for the next text, as with color and width.
        self.settings.font_family, self.settings.font_size = family, size
        self._refresh_links()
        self.changed.emit()
        self.update()

    def _update_select_cursor(self, widget_pos: QPointF) -> None:
        if self._selected is not None:
            name = self._handle_at(self._selected, widget_pos)
            if name:
                self.setCursor(self._cursor_for_annotation_handle(name))
                return
        if self._item_at(self._to_image_f(widget_pos)) is not None:
            # Not SizeAllCursor: Qt on macOS builds that one from an image and crashes
            # in QImage::toCGImage (as it does for WaitCursor). A hand also reads as "grab".
            moving = self._drag is not None and self._drag.kind == "move"
            self.setCursor(Qt.CursorShape.ClosedHandCursor if moving else Qt.CursorShape.OpenHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def _cursor_for_annotation_handle(self, name: str) -> Qt.CursorShape:
        if name in {"start", "end", "control1", "control2"}:
            return Qt.CursorShape.CrossCursor
        return self._cursor_for_crop_handle(name)

    def _draw_selection(self, painter: QPainter) -> None:
        item = self._selected
        if item is not None:
            self._draw_handles(painter, item, item.handles().values())
    # ------------------------------------------------------------------- snapping

    @staticmethod
    def _snap_disabled(event: QMouseEvent) -> bool:
        return bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)

    def _line_end_snap(self, event: QMouseEvent) -> SnapHit | None:
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if shift or self._snap_disabled(event):
            return None
        return self._snap_at(self._to_image_f(event.position()))

    def _snap_at(self, point: QPointF, exclude: Annotation | None = None) -> SnapHit | None:
        """The closest outline spot of any other object within reach of `point`."""
        tolerance = SNAP_DISTANCE / self.zoom
        best = None
        best_rank = (False, 0.0)
        for item in reversed(self._items):
            if item is exclude:
                continue
            hit = item.snap(point, tolerance)
            if hit is None:
                continue
            # A handle always beats a plain outline spot, so two objects' handles can be joined.
            rank = (not hit.at_handle, math.hypot(hit.point.x() - point.x(), hit.point.y() - point.y()))
            if best is None or rank < best_rank:
                best, best_rank = hit, rank
        return best

    def _refresh_links(self) -> None:
        """Move every glued line end to where its object's outline is now."""
        lines = [item for item in self._items if isinstance(item, LineAnnotation)]
        if not any(line.start_link or line.end_link for line in lines):
            return
        by_uid = {item.uid: item for item in self._items}
        for _ in range(3):  # lines glued to lines settle within a few passes
            for line in lines:
                for name in ("start", "end"):
                    link = line.link_of(name)
                    if link is None:
                        continue
                    target = by_uid.get(link.uid)
                    point = target.anchor_point(link) if target is not None and target is not line else None
                    if point is None:
                        line.set_link(name, None)
                    else:
                        line.set_handle(name, point)

    def _draw_snap_marks(self, painter: QPainter) -> None:
        """While a line end is being placed, show the object it would glue to as if it were
        selected (its handles), and mark the spot; a handle gets a stronger mark."""
        hits = [hit for hit in (self._start_snap, self._end_snap, self._drag_snap) if hit is not None]
        if not hits:
            return
        by_uid = {item.uid: item for item in self._items}
        accent = QColor("#1971c2")
        painter.save()
        for hit in hits:
            target = by_uid.get(hit.link.uid)
            if target is not None:
                self._draw_handles(painter, target, target.anchor_handles(), highlight=hit.point if hit.at_handle else None)
        for hit in hits:
            center = self._to_widget_f(hit.point)
            if hit.at_handle:
                painter.setPen(QPen(SNAP_HANDLE_COLOR, 2))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(center, 11, 11)
                painter.setPen(QPen(QColor("#ffffff"), 2))
                painter.setBrush(SNAP_HANDLE_COLOR)
                painter.drawEllipse(center, 5, 5)
            else:
                painter.setPen(QPen(accent, 2))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(center, 7, 7)
        painter.restore()

    def _draw_handles(
        self, painter: QPainter, item: Annotation, points, highlight: QPointF | None = None
    ) -> None:
        """The dashed frame and handle squares shown around a selected (or glue-target) object."""
        bounds = item.bounds()
        rect = QRectF(self._to_widget_f(bounds.topLeft()), self._to_widget_f(bounds.bottomRight()))
        accent = QColor("#1971c2")
        painter.save()
        painter.setPen(QPen(accent, 1, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)
        half = HANDLE_SIZE / 2
        for point in points:
            center = self._to_widget_f(point)
            lit = highlight is not None and point == highlight
            painter.setPen(QPen(SNAP_HANDLE_COLOR if lit else accent, 1))
            painter.setBrush(SNAP_HANDLE_COLOR if lit else QColor("#ffffff"))
            painter.drawRect(QRectF(center.x() - half, center.y() - half, HANDLE_SIZE, HANDLE_SIZE))
        painter.restore()
    # --------------------------------------------------------------- constraints

    def _constrained_point(self, point: QPoint, shift: bool) -> QPoint:
        if not shift or self._start is None:
            return point
        dx, dy = point.x() - self._start.x(), point.y() - self._start.y()
        if self.tool is Tool.LINE:
            return QPoint(point.x(), self._start.y()) if abs(dx) >= abs(dy) else QPoint(self._start.x(), point.y())
        if self.tool is Tool.RECTANGLE:
            sx, sy = (-1 if dx < 0 else 1), (-1 if dy < 0 else 1)
            room_x = self._start.x() if sx < 0 else self._base.width() - 1 - self._start.x()
            room_y = self._start.y() if sy < 0 else self._base.height() - 1 - self._start.y()
            size = min(max(abs(dx), abs(dy)), room_x, room_y)
            return self._start + QPoint(sx * size, sy * size)
        return point

    @staticmethod
    def _axis_aligned(anchor: QPointF, point: QPointF) -> QPointF:
        dx, dy = point.x() - anchor.x(), point.y() - anchor.y()
        if abs(dx) >= abs(dy):
            return QPointF(point.x(), anchor.y())
        return QPointF(anchor.x(), point.y())

    def _shift_preview(self, pressed: bool) -> None:
        if self._start is not None and self._raw_preview is not None:
            self._preview = self._constrained_point(self._raw_preview, pressed)
            if pressed:
                self._end_snap = None  # the axis constraint wins over gluing
            self.update()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Shift:
            self._shift_preview(True)
        elif self._selected is not None and event.key() in {Qt.Key.Key_Delete, Qt.Key.Key_Backspace}:
            self.delete_selected()
        elif self._selected is not None and event.key() == Qt.Key.Key_Escape:
            self._selected = None
            self._drag = None
            self.update()
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Shift:
            self._shift_preview(False)
        else:
            super().keyReleaseEvent(event)

    # ------------------------------------------------------------------- editing

    def _place_text(self, point: QPoint) -> None:
        answer = self._ask_text("", self.settings.font_family, self.settings.font_size, self.settings.color)
        if answer is None:
            return
        text, family, size = answer
        self.settings.font_family, self.settings.font_size = family, size
        self._add_item(TextAnnotation(QPointF(point), text, self.settings.color, family, size))
        self.update()

    def _add_item(self, item: Annotation) -> None:
        self._push_undo()
        self._items.append(item)
        self._selected = item  # a finished drawing stays selected for adjusting
        self.changed.emit()

    def _splice_span(self) -> tuple[str, int, int] | None:
        """The strip the current drag would cut out, as ``(axis, start, end)``."""
        if self._start is None or self._preview is None:
            return None
        return drag_span(
            (self._start.x(), self._start.y()),
            (self._preview.x(), self._preview.y()),
            self.zoom,
            (self._base.width(), self._base.height()),
        )

    def splice(self, axis: str, start: int, end: int) -> bool:
        """Cut columns/rows ``start`` up to ``end`` out of the picture and join the sides.

        Objects move with the picture; those lying wholly inside the strip are removed.
        Undo brings everything back, and so does a saved ``.fshot.png`` once reopened."""
        extent = self._base.width() if axis == "x" else self._base.height()
        if not valid_span(axis, start, end, extent):
            return False
        options = self.settings
        gap = effective_gap(start, end, extent, options.splice_gap)
        self._edit_base(
            splice_image(
                self._base,
                axis,
                start,
                end,
                options.splice_gap,
                options.splice_wave,
                options.splice_wave_amplitude,
                options.splice_wave_color,
            ),
            SpliceTransform(axis, start, end, gap),
            kind="splice",
        )
        return True

    def _add_mosaic(self, rect: QRect) -> None:
        # Mosaics are objects too: they re-pixelate the base wherever they are moved.
        if rect.width() < 2 or rect.height() < 2:
            return
        self._add_item(MosaicAnnotation(QRectF(rect), self.settings.line_width * 3))

    def _push_undo(self, base_changed: bool = False, kind: str = "") -> None:
        self._style_key = None
        base = self._base.copy() if base_changed else None
        self._undo.append(HistoryEntry(base, [item.clone() for item in self._items], kind))
        if len(self._undo) > MAX_UNDO:
            self._undo.pop(0)

    def _edit_base(
        self, new_base: QImage, change: ImageTransform, drop_outside: bool = False, kind: str = ""
    ) -> None:
        """Replace the base image and carry every annotation along with it.

        The undo entry holds the old base and the annotations as they were, so a
        single undo restores both. With ``drop_outside`` (cropping), annotations
        that no longer touch the image are discarded, as they could not be seen
        or selected any more.
        """
        self._push_undo(base_changed=True, kind=kind)
        self._base = new_base
        self._items = [item for item in self._items if not change.swallows(item.bounds())]
        for item in self._items:
            item.transform(change)
        if drop_outside:
            visible = QRectF(0, 0, new_base.width(), new_base.height())
            self._items = [item for item in self._items if item.bounds().intersects(visible)]
        if self._selected not in self._items:
            self._selected = None
        self._drag = None
        self._refresh_links()
        self._image_geometry_changed()

    def _image_geometry_changed(self) -> None:
        self._start = None
        self._preview = None
        self._pen_points = []
        self._crop_rect = QRect(0, 0, self._base.width(), self._base.height())
        self._crop_handle = None
        self._crop_start_rect = None
        self._sync_size()
        self.changed.emit()
        self.update()

    # ------------------------------------------------------------------ overlays

    def _draw_splice_preview(self, painter: QPainter) -> None:
        """Shade the strip that releasing the mouse would cut out."""
        span = self._splice_span() if self.tool is Tool.SPLICE else None
        if span is None:
            return
        axis, start, end = span
        width, height = self._base.width(), self._base.height()
        strip = QRectF(start, 0, end - start, height) if axis == "x" else QRectF(0, start, width, end - start)
        rect = QRectF(
            CANVAS_PADDING + strip.x() * self.zoom,
            CANVAS_PADDING + strip.y() * self.zoom,
            strip.width() * self.zoom,
            strip.height() * self.zoom,
        )
        painter.save()
        painter.setPen(QPen(QColor("#e03131"), 1.5, Qt.PenStyle.DashLine))
        painter.setBrush(QColor(224, 49, 49, 50))
        painter.drawRect(rect)
        painter.restore()

    def _draw_selection_rect(self, painter: QPainter, rect: QRect) -> None:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        pen = QPen(QColor("#868e96"), 1)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.drawRect(rect)

    def _draw_measurement(self, painter: QPainter, rect: QRect, end: QPoint) -> None:
        measurement = self.measurement
        if measurement is None:
            return
        horizontal, vertical = measurement
        painter.save()
        outline = QPen(QColor("#1971c2"), 1.5, Qt.PenStyle.DashLine)
        outline.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(outline)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)

        text = f"↔ {horizontal} px   ↕ {vertical} px"
        label = painter.fontMetrics().boundingRect(text).adjusted(-6, -4, 6, 4)
        label.moveTopLeft(end + QPoint(12, 12))
        bounds = self.rect().adjusted(2, 2, -2, -2)
        if label.right() > bounds.right():
            label.moveRight(end.x() - 12)
        if label.bottom() > bounds.bottom():
            label.moveBottom(end.y() - 12)
        if label.left() < bounds.left():
            label.moveLeft(bounds.left())
        if label.top() < bounds.top():
            label.moveTop(bounds.top())
        painter.setPen(QPen(QColor("#ffffff"), 1))
        painter.setBrush(QColor(33, 37, 41, 225))
        painter.drawRoundedRect(label, 4, 4)
        painter.drawText(label, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def _draw_crop_handles(self, painter: QPainter) -> None:
        rect = self._crop_widget_rect()
        painter.setPen(QPen(QColor("#868e96"), 1))
        painter.drawRect(rect.adjusted(0, 0, -1, -1))
        painter.setBrush(QColor("#f8f9fa"))
        painter.setPen(QPen(QColor("#868e96"), 1))
        for handle_rect in self._crop_handle_rects(rect).values():
            painter.drawRect(handle_rect)

    def _crop_widget_rect(self) -> QRect:
        return QRect(
            int(self._crop_rect.x() * self.zoom) + CANVAS_PADDING,
            int(self._crop_rect.y() * self.zoom) + CANVAS_PADDING,
            int(self._crop_rect.width() * self.zoom),
            int(self._crop_rect.height() * self.zoom),
        )

    def _crop_handle_rects(self, rect: QRect) -> dict[str, QRect]:
        size = HANDLE_SIZE
        half = size // 2
        cx = rect.center().x()
        cy = rect.center().y()
        points = {
            "nw": rect.topLeft() + QPoint(-half, -half),
            "n": QPoint(cx, rect.top() - half),
            "ne": rect.topRight() + QPoint(half, -half),
            "e": QPoint(rect.right() + half, cy),
            "se": rect.bottomRight() + QPoint(half, half),
            "s": QPoint(cx, rect.bottom() + half),
            "sw": rect.bottomLeft() + QPoint(-half, half),
            "w": QPoint(rect.left() - half, cy),
        }
        return {name: QRect(point.x() - half, point.y() - half, size, size) for name, point in points.items()}

    def _crop_handle_at(self, point: QPoint) -> str | None:
        for name, rect in self._crop_handle_rects(self._crop_widget_rect()).items():
            if rect.contains(point):
                return name
        return None

    def _drag_crop_handle(self, point: QPoint) -> None:
        if not self._crop_handle or self._crop_start_rect is None:
            return
        image_point = self._clamp(self._to_image(point))
        rect = QRect(self._crop_start_rect)
        if "n" in self._crop_handle:
            rect.setTop(image_point.y())
        if "s" in self._crop_handle:
            rect.setBottom(image_point.y())
        if "w" in self._crop_handle:
            rect.setLeft(image_point.x())
        if "e" in self._crop_handle:
            rect.setRight(image_point.x())
        rect = rect.normalized().intersected(QRect(0, 0, self._base.width(), self._base.height()))
        if rect.width() >= 8 and rect.height() >= 8:
            self._crop_rect = rect

    def _apply_crop(self) -> None:
        rect = self._crop_rect.intersected(QRect(0, 0, self._base.width(), self._base.height()))
        if rect.width() < 8 or rect.height() < 8:
            self._crop_rect = QRect(0, 0, self._base.width(), self._base.height())
            return
        self._edit_base(self._base.copy(rect), ImageTransform.crop(rect), drop_outside=True, kind="crop")

    def _cursor_for_crop_handle(self, handle: str) -> Qt.CursorShape:
        if handle in {"nw", "se"}:
            return Qt.CursorShape.SizeFDiagCursor
        if handle in {"ne", "sw"}:
            return Qt.CursorShape.SizeBDiagCursor
        if handle in {"n", "s"}:
            return Qt.CursorShape.SizeVerCursor
        return Qt.CursorShape.SizeHorCursor

    # ----------------------------------------------------------------- geometry

    def _sync_size(self) -> None:
        self.setFixedSize(
            int(self._base.width() * self.zoom) + CANVAS_PADDING * 2,
            int(self._base.height() * self.zoom) + CANVAS_PADDING * 2,
        )

    def _to_image(self, point: QPoint) -> QPoint:
        return QPoint(
            int((point.x() - CANVAS_PADDING) / self.zoom),
            int((point.y() - CANVAS_PADDING) / self.zoom),
        )

    def _to_image_f(self, point: QPointF) -> QPointF:
        return QPointF(
            (point.x() - CANVAS_PADDING) / self.zoom,
            (point.y() - CANVAS_PADDING) / self.zoom,
        )

    def _to_widget(self, point: QPoint) -> QPoint:
        return QPoint(
            int(point.x() * self.zoom) + CANVAS_PADDING,
            int(point.y() * self.zoom) + CANVAS_PADDING,
        )

    def _to_widget_f(self, point: QPointF) -> QPointF:
        return QPointF(point.x() * self.zoom + CANVAS_PADDING, point.y() * self.zoom + CANVAS_PADDING)

    def _contains(self, point: QPoint) -> bool:
        return 0 <= point.x() < self._base.width() and 0 <= point.y() < self._base.height()

    def _clamp(self, point: QPoint) -> QPoint:
        return QPoint(
            max(0, min(self._base.width() - 1, point.x())),
            max(0, min(self._base.height() - 1, point.y())),
        )

    def _clamp_f(self, point: QPointF) -> QPointF:
        return QPointF(
            max(0.0, min(self._base.width() - 1.0, point.x())),
            max(0.0, min(self._base.height() - 1.0, point.y())),
        )

    def _update_cursor(self) -> None:
        if self.tool is Tool.SELECT:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        elif self.tool in {Tool.RECTANGLE, Tool.MEASURE, Tool.MOSAIC, Tool.SPLICE}:
            self.setCursor(Qt.CursorShape.CrossCursor)
        elif self.tool == Tool.TEXT:
            self.setCursor(Qt.CursorShape.IBeamCursor)
        elif self.tool == Tool.PEN:
            self.setCursor(_pencil_cursor())
        else:
            self.setCursor(Qt.CursorShape.CrossCursor)


def _pencil_cursor() -> QCursor:
    pixmap = QPixmap(24, 24)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(QPen(QColor("#343a40"), 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QColor("#ffd43b"))
    painter.drawPolygon(QPolygon([QPoint(5, 18), QPoint(8, 21), QPoint(20, 9), QPoint(17, 6)]))
    painter.setBrush(QColor("#f3d19c"))
    painter.drawPolygon(QPolygon([QPoint(5, 18), QPoint(8, 21), QPoint(3, 22)]))
    painter.setBrush(QColor("#343a40"))
    painter.drawPolygon(QPolygon([QPoint(3, 22), QPoint(5, 18), QPoint(6, 20)]))
    painter.drawLine(8, 18, 18, 8)
    painter.end()
    return QCursor(pixmap, 3, 22)
