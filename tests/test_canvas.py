from PySide6.QtCore import QPoint, Qt
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest

from fshot.annotations import LineAnnotation, MosaicAnnotation, PenAnnotation, RectAnnotation, TextAnnotation
from fshot.canvas import CANVAS_PADDING, ImageCanvas
from fshot.settings import DrawingSettings, LineEndStyle, ShapeStyle, Tool


def _colored_pixels(image: QImage, left: int, top: int, right: int, bottom: int) -> int:
    white = QColor("white")
    return sum(
        QColor(image.pixel(x, y)) != white
        for y in range(top, bottom + 1)
        for x in range(left, right + 1)
    )


def test_line_draws_independent_circle_and_arrow_endpoints(qt_app):
    image = QImage(60, 40, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    settings = DrawingSettings(
        color=QColor("#e03131"),
        line_width=3,
        line_start_style=LineEndStyle.CIRCLE,
        line_end_style=LineEndStyle.ARROW,
    )
    canvas = ImageCanvas(image, settings)
    canvas._items.append(canvas._make_line(QPoint(10, 20), QPoint(45, 20)))
    exported = canvas.export_image()

    # The circle colors pixels away from the horizontal shaft at the start.
    assert _colored_pixels(exported, 8, 16, 12, 18) > 0
    # The open arrow colors pixels above the shaft near the end.
    assert _colored_pixels(exported, 30, 11, 44, 18) > 0


def test_measure_tool_reports_pixel_deltas_without_modifying_image(qt_app):
    image = QImage(80, 60, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    canvas = ImageCanvas(image, DrawingSettings.default())
    canvas.set_tool(Tool.MEASURE)
    canvas.show()

    start = QPoint(CANVAS_PADDING + 10, CANVAS_PADDING + 12)
    end = QPoint(CANVAS_PADDING + 43, CANVAS_PADDING + 37)
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(canvas, end)

    assert canvas.measurement == (33, 25)

    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=end)

    assert canvas.measurement == (33, 25)
    assert not canvas.can_undo
    exported = canvas.export_image()
    assert all(
        QColor(exported.pixel(x, y)) == QColor("white")
        for y in range(image.height())
        for x in range(image.width())
    )

    canvas.set_tool(Tool.RECTANGLE)
    assert canvas.measurement is None


def test_rotate_clockwise_changes_dimensions_and_is_undoable(qt_app):
    image = QImage(2, 3, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    image.setPixelColor(0, 0, QColor("red"))
    image.setPixelColor(0, 2, QColor("blue"))
    canvas = ImageCanvas(image, DrawingSettings.default())

    canvas.rotate_clockwise()

    assert (canvas.image.width(), canvas.image.height()) == (3, 2)
    assert canvas.image.pixelColor(2, 0) == QColor("red")
    assert canvas.image.pixelColor(0, 0) == QColor("blue")
    assert canvas.can_undo

    canvas.undo()

    assert (canvas.image.width(), canvas.image.height()) == (2, 3)
    assert canvas.image.pixelColor(0, 0) == QColor("red")


def test_horizontal_and_vertical_flips_are_undoable(qt_app):
    image = QImage(3, 2, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    image.setPixelColor(0, 0, QColor("red"))
    image.setPixelColor(2, 1, QColor("blue"))
    canvas = ImageCanvas(image, DrawingSettings.default())

    canvas.flip_horizontal()
    assert canvas.image.pixelColor(2, 0) == QColor("red")
    assert canvas.image.pixelColor(0, 1) == QColor("blue")
    canvas.undo()
    assert canvas.image.pixelColor(0, 0) == QColor("red")

    canvas.flip_vertical()
    assert canvas.image.pixelColor(0, 1) == QColor("red")
    assert canvas.image.pixelColor(2, 0) == QColor("blue")
    canvas.undo()
    assert canvas.image.pixelColor(2, 1) == QColor("blue")


def test_scale_down_resamples_dimensions_and_rejects_invalid_ratios(qt_app):
    image = QImage(10, 8, QImage.Format.Format_ARGB32)
    image.fill(QColor("red"))
    canvas = ImageCanvas(image, DrawingSettings.default())

    assert not canvas.scale_down(0)
    assert not canvas.scale_down(100)
    assert not canvas.can_undo

    assert canvas.scale_down(50)
    assert (canvas.image.width(), canvas.image.height()) == (5, 4)
    assert canvas.can_undo

    canvas.undo()
    assert (canvas.image.width(), canvas.image.height()) == (10, 8)


# --------------------------------------------------------------- editable annotations


def _white_canvas(width=200, height=160, **settings_kwargs):
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    settings = DrawingSettings(
        color=QColor("#e03131"),
        line_width=3,
        line_start_style=LineEndStyle.NONE,
        line_end_style=LineEndStyle.NONE,
        **settings_kwargs,
    )
    canvas = ImageCanvas(image, settings)
    canvas.show()
    return canvas


def _at(x, y):
    return QPoint(CANVAS_PADDING + x, CANVAS_PADDING + y)


def _drag(canvas, start, end):
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=_at(*start))
    QTest.mouseMove(canvas, _at(*end))
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=_at(*end))


def test_drawn_shapes_stay_editable_objects_until_export(qt_app):
    canvas = _white_canvas()
    canvas.set_tool(Tool.LINE)
    _drag(canvas, (20, 20), (120, 20))
    canvas.set_tool(Tool.RECTANGLE)
    _drag(canvas, (30, 50), (90, 100))
    canvas.set_tool(Tool.PEN)
    _drag(canvas, (10, 140), (80, 140))

    assert [type(item) for item in canvas.annotations] == [
        LineAnnotation, RectAnnotation, PenAnnotation,
    ]
    # The base screenshot is untouched; only the export contains the drawing.
    assert _colored_pixels(canvas.image, 0, 0, 199, 159) == 0
    assert _colored_pixels(canvas.export_image(), 0, 0, 199, 159) > 0


def test_select_tool_moves_a_line_and_undo_restores_it(qt_app):
    canvas = _white_canvas()
    canvas.set_tool(Tool.LINE)
    _drag(canvas, (20, 20), (120, 20))
    canvas.set_tool(Tool.SELECT)

    _drag(canvas, (70, 20), (70, 70))

    line = canvas.annotations[0]
    assert (line.start.x(), line.start.y()) == (20, 70)
    assert (line.end.x(), line.end.y()) == (120, 70)
    exported = canvas.export_image()
    assert _colored_pixels(exported, 20, 18, 120, 22) == 0
    assert _colored_pixels(exported, 20, 68, 120, 72) > 0

    canvas.undo()
    restored = canvas.annotations[0]
    assert (restored.start.y(), restored.end.y()) == (20, 20)


def test_select_tool_resizes_line_by_dragging_an_endpoint(qt_app):
    canvas = _white_canvas()
    canvas.set_tool(Tool.LINE)
    _drag(canvas, (20, 20), (120, 20))
    canvas.set_tool(Tool.SELECT)
    _drag(canvas, (70, 20), (70, 20))  # plain click selects without editing
    assert canvas.selected_annotation is canvas.annotations[0]
    undo_steps = len(canvas._undo)

    _drag(canvas, (120, 20), (160, 40))

    line = canvas.annotations[0]
    assert (line.start.x(), line.start.y()) == (20, 20)
    assert (line.end.x(), line.end.y()) == (160, 40)
    assert len(canvas._undo) == undo_steps + 1


def test_select_click_without_movement_does_not_create_undo_step(qt_app):
    canvas = _white_canvas()
    canvas.set_tool(Tool.RECTANGLE)
    _drag(canvas, (30, 30), (100, 90))
    steps = len(canvas._undo)
    canvas.set_tool(Tool.SELECT)

    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=_at(30, 60))

    assert canvas.selected_annotation is canvas.annotations[0]
    assert len(canvas._undo) == steps


def test_rectangle_corner_handle_resizes_and_normalizes(qt_app):
    canvas = _white_canvas()
    canvas.set_tool(Tool.RECTANGLE)
    _drag(canvas, (40, 40), (100, 100))
    canvas.set_tool(Tool.SELECT)
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=_at(40, 70))

    # Drag the south-east handle past the opposite corner to flip the rectangle.
    _drag(canvas, (101, 101), (20, 10))

    rect = canvas.annotations[0].rect
    assert rect.width() > 0 and rect.height() > 0
    assert (rect.left(), rect.top()) == (20, 10)


def test_delete_key_removes_selected_annotation_and_undo_brings_it_back(qt_app):
    canvas = _white_canvas()
    canvas.set_tool(Tool.PEN)
    _drag(canvas, (10, 10), (90, 10))
    canvas.set_tool(Tool.SELECT)
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=_at(50, 10))
    assert canvas.selected_annotation is not None

    QTest.keyClick(canvas, Qt.Key.Key_Delete)

    assert canvas.annotations == []
    assert _colored_pixels(canvas.export_image(), 0, 0, 199, 159) == 0
    canvas.undo()
    assert len(canvas.annotations) == 1


def test_click_on_empty_area_deselects(qt_app):
    canvas = _white_canvas()
    canvas.set_tool(Tool.LINE)
    _drag(canvas, (20, 20), (120, 20))
    canvas.set_tool(Tool.SELECT)
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=_at(60, 20))
    assert canvas.selected_annotation is not None

    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=_at(150, 120))

    assert canvas.selected_annotation is None


def test_drawing_tools_do_not_grab_existing_annotations(qt_app):
    canvas = _white_canvas()
    canvas.set_tool(Tool.LINE)
    _drag(canvas, (20, 20), (120, 20))
    _drag(canvas, (20, 20), (20, 100))  # starts on the first line's endpoint

    assert len(canvas.annotations) == 2
    first = canvas.annotations[0]
    assert (first.start.x(), first.end.x()) == (20, 120)


def test_geometry_edit_merges_annotations_into_pixels_and_is_undoable(qt_app):
    canvas = _white_canvas(40, 30)
    canvas.set_tool(Tool.LINE)
    _drag(canvas, (2, 5), (30, 5))

    canvas.rotate_clockwise()

    assert canvas.annotations == []
    assert (canvas.image.width(), canvas.image.height()) == (30, 40)
    assert _colored_pixels(canvas.image, 0, 0, 29, 39) > 0

    canvas.undo()
    assert (canvas.image.width(), canvas.image.height()) == (40, 30)
    assert len(canvas.annotations) == 1
    assert _colored_pixels(canvas.image, 0, 0, 39, 29) == 0


def test_mosaic_is_an_editable_object_that_repixelates_when_moved(qt_app):
    canvas = _white_canvas(60, 60)
    for x in range(30):
        for y in range(20):
            canvas._base.setPixelColor(x, y, QColor("black"))
    canvas.set_tool(Tool.MOSAIC)
    _drag(canvas, (0, 0), (20, 20))

    assert isinstance(canvas.annotations[0], MosaicAnnotation)
    assert QColor(canvas.image.pixel(5, 5)) == QColor("black")  # base untouched
    before = canvas.export_image()
    assert before.pixelColor(5, 7) == QColor("black")  # sampled from the black area

    canvas.set_tool(Tool.SELECT)
    _drag(canvas, (10, 10), (10, 40))  # move onto the white area
    moved = canvas.export_image()
    assert canvas.annotations[0].rect.top() == 30
    assert moved.pixelColor(5, 35) == QColor("white")  # re-pixelated from the white area
    assert moved.pixelColor(5, 5) == QColor("black")  # black area visible again

    canvas.undo()
    canvas.undo()
    assert canvas.annotations == []

def test_text_annotation_can_be_moved_and_exports_text(qt_app):
    canvas = _white_canvas(160, 80)
    canvas._items.append(
        TextAnnotation(QPointF(10, 40), "Hi", QColor("#e03131"), "Segoe UI", 18)
    )
    canvas.set_tool(Tool.SELECT)
    bounds = canvas.annotations[0].bounds()
    center = bounds.center()
    _drag(canvas, (round(center.x()), round(center.y())), (round(center.x()) + 50, round(center.y()) + 10))

    assert canvas.annotations[0].pos.x() == 60
    assert canvas.annotations[0].pos.y() == 50
    assert _colored_pixels(canvas.export_image(), 55, 20, 120, 60) > 0


def test_leaving_select_tool_clears_selection(qt_app):
    canvas = _white_canvas()
    canvas.set_tool(Tool.RECTANGLE)
    _drag(canvas, (30, 30), (100, 90))
    canvas.set_tool(Tool.SELECT)
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=_at(30, 60))
    assert canvas.selected_annotation is not None

    canvas.set_tool(Tool.PEN)

    assert canvas.selected_annotation is None


def test_ellipse_annotation_hit_test_uses_outline(qt_app):
    ellipse = RectAnnotation(QRectF(20, 20, 100, 60), QColor("red"), 3, ShapeStyle.ELLIPSE)
    assert ellipse.hit_test(QPointF(20, 50), 2)
    assert not ellipse.hit_test(QPointF(70, 50), 2)


# ------------------------------------------------------------ restyling a selection


def _select_only(canvas, item_point):
    canvas.set_tool(Tool.SELECT)
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=_at(*item_point))
    assert canvas.selected_annotation is not None


def test_apply_style_changes_selected_line_color_and_width(qt_app):
    canvas = _white_canvas()
    canvas.set_tool(Tool.LINE)
    _drag(canvas, (20, 20), (120, 20))
    _select_only(canvas, (60, 20))

    assert canvas.apply_style(color=QColor("#1971c2"), width=9)

    line = canvas.annotations[0]
    assert line.color == QColor("#1971c2") and line.width == 9
    assert canvas.export_image().pixelColor(60, 20) == QColor("#1971c2")
    canvas.undo()
    assert canvas.annotations[0].color == QColor("#e03131") and canvas.annotations[0].width == 3


def test_apply_style_without_selection_or_change_is_a_no_op(qt_app):
    canvas = _white_canvas()
    canvas.set_tool(Tool.LINE)
    _drag(canvas, (20, 20), (120, 20))
    steps = len(canvas._undo)
    canvas.set_tool(Tool.SELECT)
    assert not canvas.apply_style(width=9)  # nothing selected

    _select_only(canvas, (60, 20))
    assert not canvas.apply_style(width=3, color=QColor("#e03131"))  # same values
    assert len(canvas._undo) == steps


def test_slider_style_changes_share_one_undo_step(qt_app):
    canvas = _white_canvas()
    canvas.set_tool(Tool.RECTANGLE)
    _drag(canvas, (30, 30), (100, 90))
    _select_only(canvas, (30, 60))
    steps = len(canvas._undo)

    for width in range(4, 12):
        canvas.apply_style(width=width)
    assert len(canvas._undo) == steps + 1
    canvas.apply_style(color=QColor("#2f9e44"))  # a different property starts a new step
    assert len(canvas._undo) == steps + 2

    canvas.undo()
    assert canvas.annotations[0].width == 11
    canvas.undo()
    assert canvas.annotations[0].width == 3


def test_text_style_applies_font_and_color_but_ignores_width(qt_app):
    canvas = _white_canvas(200, 80)
    canvas._items.append(TextAnnotation(QPointF(10, 50), "Hi", QColor("#e03131"), "Arial", 20))
    canvas.set_tool(Tool.SELECT)
    center = canvas.annotations[0].bounds().center()
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=_at(round(center.x()), round(center.y())))

    assert not canvas.apply_style(width=20)
    assert canvas.apply_style(font_family="Consolas", font_size=32, color=QColor("black"))

    text = canvas.annotations[0]
    assert (text.font_family, text.font_size, text.color) == ("Consolas", 32, QColor("black"))


def test_mosaic_width_control_changes_block_size(qt_app):
    canvas = _white_canvas(80, 80)
    canvas.set_tool(Tool.MOSAIC)
    _drag(canvas, (5, 5), (60, 60))
    _select_only(canvas, (30, 30))
    mosaic = canvas.annotations[0]
    assert mosaic.style_width == 3

    assert canvas.apply_style(width=6, color=QColor("black"))

    assert mosaic.block == 18


def test_default_text_font_follows_the_ui_font(qt_app):
    assert DrawingSettings.default().font_family == qt_app.font().family()


# ------------------------------------------------------------- text dialog workflow


def test_text_tool_uses_font_and_size_from_dialog_and_remembers_them(qt_app, monkeypatch):
    canvas = _white_canvas(200, 100)
    monkeypatch.setattr(canvas, "_ask_text", lambda *_: ("Hello", "Consolas", 30))
    canvas.set_tool(Tool.TEXT)

    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=_at(20, 60))

    text = canvas.annotations[0]
    assert (text.text, text.font_family, text.font_size) == ("Hello", "Consolas", 30)
    assert (canvas.settings.font_family, canvas.settings.font_size) == ("Consolas", 30)


def test_text_tool_cancelled_dialog_adds_nothing(qt_app, monkeypatch):
    canvas = _white_canvas(200, 100)
    monkeypatch.setattr(canvas, "_ask_text", lambda *_: None)
    canvas.set_tool(Tool.TEXT)

    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=_at(20, 60))

    assert canvas.annotations == [] and not canvas.can_undo


def test_double_click_edits_selected_text_font(qt_app, monkeypatch):
    canvas = _white_canvas(200, 100)
    canvas._items.append(TextAnnotation(QPointF(10, 50), "Hi", QColor("#e03131"), "Arial", 20))
    canvas.set_tool(Tool.SELECT)
    center = canvas.annotations[0].bounds().center()
    pos = _at(round(center.x()), round(center.y()))
    answers = iter([("Hi there", "Times New Roman", 40), ("Hi there", "Times New Roman", 40)])  # 2nd: unchanged
    monkeypatch.setattr(canvas, "_ask_text", lambda *_: next(answers))

    QTest.mouseDClick(canvas, Qt.MouseButton.LeftButton, pos=pos)
    text = canvas.annotations[0]
    assert (text.text, text.font_family, text.font_size) == ("Hi there", "Times New Roman", 40)
    steps = len(canvas._undo)

    QTest.mouseDClick(canvas, Qt.MouseButton.LeftButton, pos=pos)  # unchanged answer: no new undo step
    assert len(canvas._undo) == steps
    canvas.undo()
    assert (canvas.annotations[0].text, canvas.annotations[0].font_family) == ("Hi", "Arial")


def test_text_dialog_returns_text_font_and_size(qt_app):
    from fshot.dialogs import TextDialog

    dialog = TextDialog(None, "abc", "Arial", 18, QColor("#1971c2"))
    assert (dialog.text(), dialog.font_family(), dialog.font_size()) == ("abc", "Arial", 18)
    dialog.edit.setPlainText("new")
    last = dialog.font_box.count() - 1
    dialog.font_box.setCurrentIndex(last)
    dialog.size_spin.setValue(33)
    assert (dialog.text(), dialog.font_family(), dialog.font_size()) == ("new", dialog.font_box.itemText(last), 33)


def test_text_dialog_previews_in_the_given_color(qt_app):
    from fshot.dialogs import TextDialog

    dialog = TextDialog(None, "abc", "Arial", 18, QColor("#2f9e44"))
    dialog.show()
    dialog.edit.moveCursor(dialog.edit.textCursor().MoveOperation.End)  # drop the selection highlight
    qt_app.processEvents()
    assert "#2f9e44" in dialog.edit.styleSheet()
    pixels = dialog.edit.grab().toImage()
    assert any(
        QColor(pixels.pixel(x, y)).green() > QColor(pixels.pixel(x, y)).red() + 40
        for x in range(pixels.width()) for y in range(pixels.height())
    )

def test_text_dialog_preview_follows_font_size_up_to_a_cap(qt_app):
    from fshot.dialogs import TextDialog

    dialog = TextDialog(None, "abc", "Arial", 10, QColor("black"))
    dialog.show()
    small_height = dialog.height()
    assert dialog.edit.font().pointSize() == 10

    dialog.size_spin.setValue(24)
    qt_app.processEvents()
    assert dialog.edit.font().pointSize() == 24
    assert dialog.edit.minimumHeight() > 32
    assert dialog.height() >= small_height

    dialog.size_spin.setValue(120)
    assert dialog.edit.font().pointSize() == TextDialog.PREVIEW_MAX_POINTS

def test_multiline_text_annotation_measures_and_exports_every_line(qt_app):
    one = TextAnnotation(QPointF(10, 40), "abc", QColor("black"), "Arial", 18)
    two = TextAnnotation(QPointF(10, 40), "abc\nabcdef", QColor("black"), "Arial", 18)
    assert two.bounds().height() > one.bounds().height() * 1.7
    assert two.bounds().width() > one.bounds().width()  # widest line wins

    canvas = _white_canvas(200, 120)
    canvas._items.append(two)
    exported = canvas.export_image()
    second_line_top = round(two.bounds().top() + two.bounds().height() / 2)
    assert _colored_pixels(exported, 5, second_line_top, 190, round(two.bounds().bottom())) > 0


def test_text_dialog_is_resizable_and_remembers_its_size(qt_app):
    from PySide6.QtCore import QSize
    from fshot.dialogs import TextDialog

    TextDialog._remembered_size = None
    first = TextDialog(None, "abc", "Arial", 18, QColor("black"))
    assert first.minimumWidth() != first.maximumWidth()
    assert first.isSizeGripEnabled()
    first.resize(QSize(520, 300))
    first.accept()

    second = TextDialog(None, "", "Arial", 18, QColor("black"))
    assert second.size() == QSize(520, 300)
    TextDialog._remembered_size = None


def test_text_dialog_keeps_newlines_and_confirms_with_ctrl_enter(qt_app):
    from fshot.dialogs import TextDialog

    TextDialog._remembered_size = None
    dialog = TextDialog(None, "", "Arial", 18, QColor("black"))
    dialog.show()
    dialog.edit.setFocus()
    QTest.keyClicks(dialog.edit, "one")
    QTest.keyClick(dialog.edit, Qt.Key.Key_Return)
    QTest.keyClicks(dialog.edit, "two")
    assert dialog.text() == "one\ntwo"
    assert dialog.isVisible()  # Enter alone must not close it

    QTest.keyClick(dialog.edit, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert dialog.result() == dialog.DialogCode.Accepted
    TextDialog._remembered_size = None

class _FakeFontDatabase:
    @staticmethod
    def families():
        return [".Apple Color Emoji UI", "Arial", ".AppleSystemUIFont", "Zed Mono"]


def test_text_dialog_hides_dotted_system_fonts_behind_a_readable_entry(qt_app, monkeypatch):
    from fshot import dialogs
    from fshot.dialogs import TextDialog
    from fshot.i18n import LanguageManager

    monkeypatch.setattr(dialogs, "QFontDatabase", _FakeFontDatabase)
    dialog = TextDialog(None, "x", ".AppleSystemUIFont", 24, QColor("black"))
    items = [dialog.font_box.itemText(i) for i in range(dialog.font_box.count())]

    assert not any(name.startswith(".") for name in items)
    assert items == [LanguageManager().text("system_font"), "Arial", "Zed Mono"]
    # The readable entry still stands for the hidden family, so drawing is unchanged.
    assert dialog.font_family() == ".AppleSystemUIFont"
    dialog.font_box.setCurrentIndex(1)
    assert dialog.font_family() == "Arial"
    dialog.font_box.setCurrentIndex(0)
    assert dialog.font_family() == ".AppleSystemUIFont"


def test_text_dialog_regular_default_font_has_no_system_font_entry(qt_app, monkeypatch):
    from fshot import dialogs
    from fshot.dialogs import TextDialog

    monkeypatch.setattr(dialogs, "QFontDatabase", _FakeFontDatabase)
    dialog = TextDialog(None, "x", "Zed Mono", 24, QColor("black"))

    assert dialog.font_box.count() == 2
    assert dialog.font_family() == "Zed Mono"

# --------------------------------------------------------------- cursor safety


# Qt on macOS builds these two from an image and crashes in QImage::toCGImage.
UNSAFE_CURSORS = {Qt.CursorShape.SizeAllCursor, Qt.CursorShape.WaitCursor}


def test_select_tool_never_uses_cursors_that_crash_qt_on_macos(qt_app, monkeypatch):
    canvas = _white_canvas()
    shapes = []
    original = canvas.setCursor

    def record(cursor):
        shapes.append(cursor.shape() if hasattr(cursor, "shape") else cursor)
        original(cursor)

    monkeypatch.setattr(canvas, "setCursor", record)
    canvas.set_tool(Tool.RECTANGLE)
    _drag(canvas, (30, 30), (100, 90))
    canvas.set_tool(Tool.TEXT)
    canvas.set_tool(Tool.SELECT)
    for point in ((30, 60), (65, 30), (150, 120), (101, 91)):  # edge, handle, empty, corner
        canvas._update_select_cursor(QPointF(_at(*point)))
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=_at(30, 60))
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=_at(30, 60))
    QTest.mouseMove(canvas, _at(40, 60))
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=_at(40, 60))

    assert shapes, "expected the canvas to set some cursors"
    assert not UNSAFE_CURSORS & set(shapes), set(shapes) & UNSAFE_CURSORS


def test_hovering_an_annotation_shows_an_open_hand_and_dragging_a_closed_one(qt_app):
    canvas = _white_canvas()
    canvas.set_tool(Tool.RECTANGLE)
    _drag(canvas, (30, 30), (100, 90))
    canvas.set_tool(Tool.SELECT)

    canvas._update_select_cursor(QPointF(_at(50, 30)))
    assert canvas.cursor().shape() == Qt.CursorShape.OpenHandCursor

    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=_at(50, 30))
    assert canvas.cursor().shape() == Qt.CursorShape.ClosedHandCursor
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=_at(50, 30))

    canvas._update_select_cursor(QPointF(_at(150, 120)))
    assert canvas.cursor().shape() == Qt.CursorShape.ArrowCursor


def test_no_source_file_asks_qt_for_the_cursors_that_crash_on_macos():
    import pathlib
    import re

    source = pathlib.Path(__file__).resolve().parents[1] / "src" / "fshot"
    for path in source.rglob("*.py"):
        code = "\n".join(line.split("#", 1)[0] for line in path.read_text(encoding="utf-8").splitlines())
        assert not re.search(r"\b(SizeAllCursor|WaitCursor)\b", code), path.name