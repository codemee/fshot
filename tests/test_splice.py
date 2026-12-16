import pytest
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QImage

from fshot import editable_png
from fshot.annotations import RectAnnotation, SpliceTransform, TextAnnotation
from fshot.canvas import ImageCanvas
from fshot.settings import DrawingSettings, ShapeStyle
from fshot.splice import SPLICE_GAP, drag_span, effective_gap, splice_image, valid_span


def _striped(width: int = 40, height: int = 20) -> QImage:
    """Columns colored by index so a cut leaves recognizable pixels behind."""
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    for x in range(width):
        for y in range(height):
            image.setPixelColor(x, y, QColor(x * 5 % 256, y * 10 % 256, 100))
    return image


def _settings() -> DrawingSettings:
    return DrawingSettings(color=QColor("#e03131"), line_width=3)


def _canvas(qt_app, image: QImage | None = None) -> ImageCanvas:
    return ImageCanvas(_striped() if image is None else image, _settings())


# ----------------------------------------------------------------- the picture


def test_vertical_strip_is_removed_and_a_gap_left(qt_app):
    source = _striped()

    result = splice_image(source, "x", 10, 20, wave=False)

    assert (result.width(), result.height()) == (40 - 10 + SPLICE_GAP, 20)
    assert result.pixelColor(9, 3) == source.pixelColor(9, 3)
    assert result.pixelColor(10, 3) == QColor("white")
    assert result.pixelColor(10 + SPLICE_GAP - 1, 3) == QColor("white")
    assert result.pixelColor(10 + SPLICE_GAP, 3) == source.pixelColor(20, 3)
    assert result.pixelColor(result.width() - 1, 3) == source.pixelColor(39, 3)


def test_horizontal_strip_is_removed_the_same_way(qt_app):
    source = _striped()

    result = splice_image(source, "y", 5, 12, wave=False)

    assert (result.width(), result.height()) == (40, 20 - 7 + SPLICE_GAP)
    assert result.pixelColor(3, 4) == source.pixelColor(3, 4)
    assert result.pixelColor(3, 5) == QColor("white")
    assert result.pixelColor(3, 5 + SPLICE_GAP) == source.pixelColor(3, 12)


def test_strip_touching_an_edge_leaves_no_gap(qt_app):
    source = _striped()

    assert effective_gap(0, 10, 40) == 0
    assert effective_gap(30, 40, 40) == 0
    assert splice_image(source, "x", 0, 10).width() == 30
    assert splice_image(source, "x", 30, 40).width() == 30


def test_wave_is_drawn_inside_the_gap_only(qt_app):
    source = _striped()
    plain = splice_image(source, "x", 10, 20, wave=False)
    waved = splice_image(source, "x", 10, 20, wave=True)

    assert waved.size() == plain.size()
    gap_columns = range(10, 10 + SPLICE_GAP)
    changed = {x for x in range(plain.width()) for y in range(plain.height()) if plain.pixel(x, y) != waved.pixel(x, y)}
    assert changed and changed <= set(gap_columns)


@pytest.mark.parametrize(
    ("axis", "start", "end", "extent", "valid"),
    [
        ("x", 10, 20, 40, True),
        ("x", 0, 40, 40, False),  # would leave nothing
        ("x", 20, 20, 40, False),  # empty strip
        ("x", 30, 50, 40, False),  # outside the image
        ("z", 1, 2, 40, False),
    ],
)
def test_valid_span(axis, start, end, extent, valid):
    assert valid_span(axis, start, end, extent) is valid


def test_drag_picks_the_longer_direction_and_includes_both_end_pixels():
    assert drag_span((5, 8), (14, 9), 1.0, (40, 20)) == ("x", 5, 15)
    assert drag_span((14, 2), (13, 12), 1.0, (40, 20)) == ("y", 2, 13)
    assert drag_span((14, 9), (5, 8), 1.0, (40, 20)) == ("x", 5, 15)  # either direction
    assert drag_span((5, 8), (6, 8), 1.0, (40, 20)) is None  # too small to mean it
    assert drag_span((5, 8), (6, 8), 4.0, (40, 20)) == ("x", 5, 7)  # but fine when zoomed in


# ---------------------------------------------------------------- the objects


def test_points_before_the_strip_stay_and_points_after_it_move_back():
    change = SpliceTransform("x", 10, 20, SPLICE_GAP)

    assert change.point(QPointF(4, 7)) == QPointF(4, 7)
    assert change.point(QPointF(30, 7)) == QPointF(30 - 10 + SPLICE_GAP, 7)
    assert change.point(QPointF(15, 7)).x() == pytest.approx(10 + SPLICE_GAP / 2)


def test_object_spanning_the_strip_shrinks_by_the_strip_less_the_gap():
    change = SpliceTransform("y", 10, 20, 0)

    rect = change.rect(QRectF(3, 5, 8, 30))

    assert (rect.x(), rect.y(), rect.width(), rect.height()) == (3, 5, 8, 20)


def test_object_wholly_inside_the_strip_is_swallowed():
    change = SpliceTransform("x", 10, 20, SPLICE_GAP)

    assert change.swallows(QRectF(11, 0, 5, 5))
    assert not change.swallows(QRectF(5, 0, 10, 5))
    assert not change.swallows(QRectF(25, 0, 5, 5))


def test_splicing_moves_objects_with_the_picture_and_undo_restores_everything(qt_app):
    canvas = _canvas(qt_app)
    before = canvas._items  # noqa: SLF001 - start empty
    assert before == []
    canvas._items = [  # noqa: SLF001
        RectAnnotation(QRectF(2, 2, 4, 4), QColor("red"), 2, ShapeStyle.RECTANGLE),  # before the strip
        RectAnnotation(QRectF(12, 2, 4, 4), QColor("red"), 2, ShapeStyle.RECTANGLE),  # inside it
        TextAnnotation(QPointF(30, 5), "after", QColor("black"), "Arial", 10),  # after it
    ]
    original = canvas.image.copy()
    text_x = canvas._items[2].bounds().x()  # noqa: SLF001

    assert canvas.splice("x", 10, 20) is True

    assert canvas.image.width() == 40 - 10 + SPLICE_GAP
    assert len(canvas.annotations) == 2  # the one inside the strip went with it
    assert canvas.annotations[0].rect.x() == 2
    assert canvas.annotations[1].bounds().x() == pytest.approx(text_x - 10 + SPLICE_GAP, abs=1)

    canvas.undo()

    assert canvas.image == original
    assert len(canvas.annotations) == 3


def test_splice_that_leaves_nothing_is_refused(qt_app):
    canvas = _canvas(qt_app)

    assert canvas.splice("x", 0, 40) is False
    assert canvas.image.width() == 40
    assert not canvas.can_undo


# ------------------------------------------------------- saved and reopened


def test_reopened_file_can_still_step_back_over_a_splice(qt_app):
    canvas = _canvas(qt_app)
    original = canvas.image.copy()
    canvas._items = [RectAnnotation(QRectF(30, 2, 6, 6), QColor("red"), 2, ShapeStyle.RECTANGLE)]  # noqa: SLF001
    canvas.splice("x", 10, 20)
    flattened = canvas.export_image()

    data = editable_png.build(canvas.image, flattened, canvas.annotations, canvas.history)
    restored = editable_png.load(data)

    assert restored is not None
    reopened = ImageCanvas(restored.base, _settings())
    reopened.set_annotations(restored.items, restored.history)
    assert reopened.has_picture_history
    assert reopened.image.width() == 40 - 10 + SPLICE_GAP

    reopened.undo()

    assert reopened.image == original
    assert reopened.annotations[0].rect.x() == 30


def test_history_without_a_picture_change_is_not_a_reason_to_keep_a_file_editable(qt_app):
    canvas = _canvas(qt_app)
    canvas._add_item(RectAnnotation(QRectF(2, 2, 4, 4), QColor("red"), 2, ShapeStyle.RECTANGLE))  # noqa: SLF001

    assert canvas.can_undo
    assert not canvas.has_picture_history


def test_only_the_newest_picture_steps_are_saved(qt_app):
    canvas = _canvas(qt_app, _striped(200, 20))
    for _ in range(editable_png.MAX_HISTORY_IMAGES + 3):
        canvas.splice("x", 10, 12)

    data = editable_png.build(canvas.image, canvas.export_image(), canvas.annotations, canvas.history)
    restored = editable_png.load(data)

    assert restored is not None
    assert sum(1 for image, _items in restored.history if image is not None) == editable_png.MAX_HISTORY_IMAGES
    # Newest steps are kept: undoing all of them still ends one splice short of the original.
    assert len(restored.history) == editable_png.MAX_HISTORY_IMAGES


def test_version_one_files_without_history_still_open(qt_app):
    base = _striped()
    data = editable_png.build(base, base, [])

    restored = editable_png.load(data)

    assert restored is not None
    assert restored.history == []


# ------------------------------------------------------------------ options


def test_canvas_uses_the_gap_and_wave_options(qt_app):
    canvas = _canvas(qt_app)
    canvas.settings.splice_gap = 30
    canvas.settings.splice_wave = True
    canvas.settings.splice_wave_color = QColor("#0000ff")
    original = canvas.image.copy()

    canvas.splice("x", 10, 20)

    assert canvas.image.width() == 40 - 10 + 30
    blue = [
        (x, y)
        for x in range(canvas.image.width())
        for y in range(canvas.image.height())
        if canvas.image.pixelColor(x, y).blue() > 200 and canvas.image.pixelColor(x, y).red() < 60
    ]
    assert blue and all(10 <= x < 40 for x, _y in blue)
    canvas.undo()
    assert canvas.image == original


def test_gap_of_zero_joins_the_sides_directly(qt_app):
    canvas = _canvas(qt_app)
    canvas.settings.splice_gap = 0
    canvas.settings.splice_wave = True  # nothing to draw in

    canvas.splice("y", 5, 12)

    assert canvas.image.height() == 20 - 7


def test_wave_only_fits_in_a_gap_of_a_few_pixels():
    from fshot.splice import wave_geometry

    assert wave_geometry(12)[2] > 0
    assert wave_geometry(2)[2] == 0


# ------------------------------------------------------------------ check box


def _tick_colors(background: str, checked: bool):
    from PySide6.QtGui import QPalette

    from fshot.widgets import CheckBox

    box = CheckBox("wave")
    palette = box.palette()
    palette.setColor(QPalette.ColorRole.Highlight, QColor(background))
    box.setPalette(palette)
    box.setChecked(checked)
    box.resize(box.sizeHint())
    image = box.grab().toImage()
    return {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height())}


@pytest.mark.parametrize(("fill", "tick"), [("#1971c2", "#ffffff"), ("#a8f02b", "#15121d")])
def test_check_mark_contrasts_with_the_fill_color(qt_app, fill, tick):
    colors = _tick_colors(fill, True)

    assert fill in colors  # the box is filled with the highlight color
    assert tick in colors  # and the tick stands out from it


def test_unchecked_box_is_not_filled(qt_app):
    assert "#1971c2" not in _tick_colors("#1971c2", False)


def test_files_without_undo_steps_keep_the_old_format_so_older_versions_read_them(qt_app):
    import io
    import json
    import zipfile

    base = _striped()
    plain = editable_png.build(base, base, [])
    canvas = _canvas(qt_app)
    canvas.splice("x", 10, 20)
    with_steps = editable_png.build(canvas.image, canvas.export_image(), [], canvas.history)

    def format_of(data):
        bundle = zipfile.ZipFile(io.BytesIO(editable_png._find_chunk(data, editable_png.CHUNK_TYPE)))
        return json.loads(bundle.read("manifest.json"))["format"]

    assert format_of(plain) == 1
    assert format_of(with_steps) == editable_png.FORMAT_VERSION == 2


def test_drawing_alone_does_not_put_undo_steps_in_the_file(qt_app):
    import io
    import json
    import zipfile

    canvas = _canvas(qt_app)
    canvas._add_item(RectAnnotation(QRectF(2, 2, 4, 4), QColor("red"), 2, ShapeStyle.RECTANGLE))  # noqa: SLF001
    assert canvas.can_undo

    data = editable_png.build(canvas.image, canvas.export_image(), canvas.annotations, canvas.history)
    payload = editable_png._find_chunk(data, editable_png.CHUNK_TYPE)  # noqa: SLF001
    bundle = zipfile.ZipFile(io.BytesIO(payload))

    assert "history.json" not in bundle.namelist()
    assert json.loads(bundle.read("manifest.json"))["format"] == 1


def test_steps_older_than_the_first_picture_edit_are_not_saved(qt_app):
    canvas = _canvas(qt_app)
    canvas._add_item(RectAnnotation(QRectF(2, 2, 4, 4), QColor("red"), 2, ShapeStyle.RECTANGLE))  # noqa: SLF001
    canvas.splice("x", 10, 20)
    canvas._add_item(RectAnnotation(QRectF(3, 3, 4, 4), QColor("red"), 2, ShapeStyle.RECTANGLE))  # noqa: SLF001

    restored = editable_png.load(
        editable_png.build(canvas.image, canvas.export_image(), canvas.annotations, canvas.history)
    )

    assert restored is not None
    assert [image is not None for image, _items in restored.history] == [True, False]
