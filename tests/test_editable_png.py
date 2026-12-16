import io
import json
import zipfile
from pathlib import Path

import pytest
from PIL import Image
from PySide6.QtCore import QPointF, QRectF, QSettings
from PySide6.QtGui import QColor, QImage

from fshot import editable_png
from fshot.annotations import (
    LineAnnotation,
    MosaicAnnotation,
    PenAnnotation,
    RectAnnotation,
    TextAnnotation,
)
from fshot.settings import LineEndStyle, ShapeStyle


def _base() -> QImage:
    image = QImage(60, 40, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    for x in range(16):
        for y in range(16):
            image.setPixelColor(x, y, QColor("black"))
    return image


def _items(with_mosaic: bool = True):
    red = QColor("#e03131")
    items = [
        LineAnnotation(QPointF(5.5, 30), QPointF(50, 35.25), red, 3, LineEndStyle.CIRCLE, LineEndStyle.ARROW),
        RectAnnotation(QRectF(20, 5, 30, 12), red, 2.5, ShapeStyle.RECTANGLE),
        RectAnnotation(QRectF(22, 20, 20, 8), QColor("#1971c2"), 2, ShapeStyle.ELLIPSE),
        PenAnnotation([QPointF(1, 1), QPointF(4, 9), QPointF(9, 3)], red, 2),
        TextAnnotation(QPointF(30, 38), "你好\nHi", QColor("#000000"), "Arial", 11),
    ]
    if with_mosaic:
        items.append(MosaicAnnotation(QRectF(0, 0, 16, 16), 4))
    return items


def _flattened(base: QImage, items) -> QImage:
    from PySide6.QtGui import QPainter

    image = base.copy()
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    for item in items:
        item.paint(painter, base)
    painter.end()
    return image


def _build(items=None):
    base = _base()
    items = _items() if items is None else items
    flattened = _flattened(base, items)
    return base, flattened, items, editable_png.build(base, flattened, items)


def _described(items):
    return [editable_png.annotation_to_dict(item) for item in items]


# ------------------------------------------------------------------ round trip


def test_every_annotation_type_survives_a_round_trip_with_the_original_base(qt_app):
    base, _flattened_image, items, data = _build()

    restored = editable_png.read(data)

    assert restored is not None
    restored_base, restored_items = restored
    assert restored_base == base
    assert _described(restored_items) == _described(items)
    assert [type(item) for item in restored_items] == [type(item) for item in items]


def test_other_programs_see_an_ordinary_png_of_the_flattened_picture(qt_app):
    _base_image, flattened, _items_list, data = _build()

    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    assert QImage.fromData(data, "PNG") == flattened
    with Image.open(io.BytesIO(data)) as picture:
        picture.load()
        assert picture.size == (60, 40)
    # The mosaic hides the black block in the picture everyone sees...
    assert _flattened(_base(), _items()).pixelColor(1, 1) != QColor("white")
    # ...while the embedded base still has it.
    assert editable_png.read(data)[0].pixelColor(1, 1) == QColor("black")


def test_file_without_the_chunk_gives_nothing(qt_app):
    plain = editable_png._encode_png(_base())

    assert editable_png.read(plain) is None
    assert editable_png.read(b"not a png") is None
    assert editable_png.read(b"") is None


# ----------------------------------------------------- stale and damaged files


def _replace_payload(data: bytes, payload: bytes) -> bytes:
    visible = QImage.fromData(data, "PNG")
    return editable_png._insert_chunk(editable_png._encode_png(visible), editable_png.CHUNK_TYPE, payload)


def _payload(data: bytes) -> bytes:
    return editable_png._find_chunk(data, editable_png.CHUNK_TYPE)


def _edited_bundle(data: bytes, **replacements) -> bytes:
    source = zipfile.ZipFile(io.BytesIO(_payload(data)))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as bundle:
        for name in source.namelist():
            content = replacements.get(name.split(".")[0], source.read(name))
            bundle.writestr(name, content)
    return out.getvalue()


def test_a_picture_changed_by_another_program_is_not_covered_with_stale_objects(qt_app):
    *_rest, data = _build()
    visible = QImage.fromData(data, "PNG")
    visible.setPixelColor(30, 20, QColor("#123456"))  # someone retouched the picture
    retouched = editable_png._insert_chunk(
        editable_png._encode_png(visible), editable_png.CHUNK_TYPE, _payload(data)
    )

    assert editable_png.read(retouched) is None


def test_damaged_or_unsupported_data_falls_back_to_a_plain_image(qt_app):
    *_rest, data = _build()
    payload = _payload(data)

    # Truncated archive.
    assert editable_png.read(_replace_payload(data, payload[: len(payload) // 2])) is None
    # An annotation type from a newer program.
    unknown = json.dumps([{"type": "arrow3d"}]).encode()
    assert editable_png.read(_replace_payload(data, _edited_bundle(data, annotations=unknown))) is None
    # A format version this program does not know.
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(payload)).read("manifest.json"))
    manifest["format"] = editable_png.FORMAT_VERSION + 1
    newer = json.dumps(manifest).encode()
    assert editable_png.read(_replace_payload(data, _edited_bundle(data, manifest=newer))) is None
    # Not a finite number.
    entries = json.loads(zipfile.ZipFile(io.BytesIO(payload)).read("annotations.json"))
    entries[0]["width"] = float("inf")
    broken = json.dumps(entries).encode()
    assert editable_png.read(_replace_payload(data, _edited_bundle(data, annotations=broken))) is None


def test_a_corrupted_chunk_is_ignored(qt_app):
    *_rest, data = _build()
    index = data.index(editable_png.CHUNK_TYPE) + 12
    damaged = data[:index] + bytes([data[index] ^ 0xFF]) + data[index + 1 :]

    assert editable_png.read(damaged) is None
    assert QImage.fromData(damaged, "PNG") is not None  # the picture itself still opens


def test_no_annotations_write_still_embeds_an_empty_list(qt_app):
    base = _base()
    data = editable_png.build(base, base, [])

    restored = editable_png.read(data)

    assert restored is not None and restored[1] == []


def test_transparent_pixels_round_trip(qt_app):
    base = QImage(8, 8, QImage.Format.Format_ARGB32)
    base.fill(QColor(0, 0, 0, 0))
    base.setPixelColor(2, 2, QColor(200, 10, 10, 128))
    items = [RectAnnotation(QRectF(1, 1, 5, 5), QColor("#e03131"), 1, ShapeStyle.RECTANGLE)]
    data = editable_png.build(base, _flattened(base, items), items)

    restored = editable_png.read(data)

    assert restored is not None and restored[0] == base


# ----------------------------------------------------------------------- names


def test_file_name_rules():
    assert editable_png.is_editable_path(Path("C:/x/shot.fshot.png"))
    assert editable_png.is_editable_path("SHOT.FSHOT.PNG")
    assert not editable_png.is_editable_path("shot.png")
    assert not editable_png.is_editable_path("shot.fshot.jpg")

    assert editable_png.with_marker("a") == "a.fshot"
    assert editable_png.with_marker("a.fshot") == "a.fshot"
    assert editable_png.with_marker("a.FSHOT") == "a.FSHOT"


@pytest.mark.parametrize(
    "typed, editable_filter, jpeg_filter, expected",
    [
        ("shot", True, False, "shot.fshot.png"),
        ("shot.png", True, False, "shot.fshot.png"),
        ("shot.fshot.png", False, False, "shot.fshot.png"),  # the name wins over the filter
        ("shot.png", False, False, "shot.png"),
        ("shot", False, False, "shot.png"),
        ("shot", False, True, "shot.jpg"),
        ("shot.jpg", True, False, "shot.jpg"),  # an explicit other extension is respected
    ],
)
def test_save_target_follows_the_typed_name_then_the_filter(typed, editable_filter, jpeg_filter, expected):
    target = editable_png.resolve_save_target(
        Path("dir") / typed, editable_filter=editable_filter, jpeg_filter=jpeg_filter
    )

    assert target == Path("dir") / expected


# ---------------------------------------------------------- editor integration


def _window(tmp_path):
    from fshot.main_window import EditorWindow

    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    return EditorWindow(app_settings=settings), settings


def _add_with_annotations(window, items):
    window._add_image(_base(), "shot")
    canvas = window.documents[0].image
    canvas.set_annotations(items)
    return canvas


def test_saving_and_reopening_a_fshot_png_restores_editable_objects(qt_app, tmp_path, monkeypatch):
    from fshot import main_window

    window, _settings = _window(tmp_path)
    canvas = _add_with_annotations(window, _items())
    target = tmp_path / "shot.fshot.png"
    warnings = []

    def accept(*args, **kwargs):
        warnings.append(args[2])
        return main_window.MessageDialog.StandardButton.Yes

    monkeypatch.setattr(main_window.MessageDialog, "question", accept)

    assert window._save_to_path(window.documents[0], target)
    assert len(warnings) == 1
    assert window._tr("editable_warning_mosaic") in warnings[0]  # the mosaic triggered the warning

    reopened_window, _ = _window(tmp_path)
    assert reopened_window._open_image_path(target, target.name, remember_path=True)
    reopened = reopened_window.documents[0]
    assert _described(reopened.image.annotations) == _described(canvas.annotations)
    assert reopened.image.image == canvas.image  # base without the objects
    assert not reopened.is_dirty
    # And it is a real, editable canvas: the first object can be selected and moved.
    reopened.image.annotations[1].move_by(3, 0)
    assert reopened.image.export_image() != canvas.export_image()


def test_without_a_mosaic_no_warning_is_shown(qt_app, tmp_path, monkeypatch):
    from fshot import main_window

    window, _settings = _window(tmp_path)
    _add_with_annotations(window, _items(with_mosaic=False))
    monkeypatch.setattr(main_window.MessageDialog, "question", lambda *a, **k: pytest.fail("no warning expected"))

    assert window._save_to_path(window.documents[0], tmp_path / "plain.fshot.png")
    assert editable_png.read((tmp_path / "plain.fshot.png").read_bytes()) is not None


def test_declining_the_mosaic_warning_writes_nothing(qt_app, tmp_path, monkeypatch):
    from fshot import main_window

    window, _settings = _window(tmp_path)
    _add_with_annotations(window, _items())
    monkeypatch.setattr(
        main_window.MessageDialog, "question", lambda *a, **k: main_window.MessageDialog.StandardButton.No
    )
    target = tmp_path / "secret.fshot.png"

    assert not window._save_to_path(window.documents[0], target)
    assert not target.exists()
    assert window.documents[0].is_dirty


def test_plain_png_save_never_embeds_anything(qt_app, tmp_path, monkeypatch):
    from fshot import main_window

    window, _settings = _window(tmp_path)
    _add_with_annotations(window, _items())
    monkeypatch.setattr(main_window.MessageDialog, "question", lambda *a, **k: pytest.fail("no warning expected"))
    target = tmp_path / "flat.png"

    assert window._save_to_path(window.documents[0], target)
    assert editable_png.read(target.read_bytes()) is None
    assert editable_png._find_chunk(target.read_bytes(), editable_png.CHUNK_TYPE) is None


def test_save_dialog_choice_creates_the_editable_file_and_is_remembered(qt_app, tmp_path, monkeypatch):
    from fshot import main_window

    window, _settings = _window(tmp_path)
    _add_with_annotations(window, _items(with_mosaic=False))
    chosen = window._tr("save_filter_editable")
    monkeypatch.setattr(
        main_window.QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "typed"), chosen)
    )

    assert window.save_current_as()

    assert (tmp_path / "typed.fshot.png").exists()
    assert window.documents[0].path == tmp_path / "typed.fshot.png"
    assert window._prefers_editable_png()
    fresh = main_window.ShotDocument("new-shot", None)
    assert window._default_save_path(fresh).name == "new-shot.fshot.png"

    # Choosing a plain PNG next time turns the preference off again.
    monkeypatch.setattr(
        main_window.QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "flat.png"), "PNG Image (*.png)")
    )
    assert window.save_current_as()
    assert not window._prefers_editable_png()
    assert window._default_save_path(fresh).name == "new-shot.png"


def test_opening_depends_on_the_content_not_the_file_name(qt_app, tmp_path):
    *_rest, data = _build()
    renamed = tmp_path / "renamed.png"
    renamed.write_bytes(data)
    window, _settings = _window(tmp_path)

    assert window._open_image_path(renamed, renamed.name, remember_path=True)

    assert len(window.documents[0].image.annotations) == len(_items())


def test_a_retouched_file_opens_as_a_plain_picture(qt_app, tmp_path):
    *_rest, data = _build()
    visible = QImage.fromData(data, "PNG")
    visible.setPixelColor(40, 30, QColor("#123456"))
    path = tmp_path / "retouched.fshot.png"
    path.write_bytes(
        editable_png._insert_chunk(editable_png._encode_png(visible), editable_png.CHUNK_TYPE, _payload(data))
    )
    window, _settings = _window(tmp_path)

    assert window._open_image_path(path, path.name, remember_path=True)

    assert window.documents[0].image.annotations == []


def test_renaming_a_fshot_png_keeps_the_marker(qt_app, tmp_path):
    window, _settings = _window(tmp_path)
    source = tmp_path / "old.fshot.png"
    source.write_bytes(b"x")
    window._add_image(QImage(6, 5, QImage.Format.Format_ARGB32), source.name, path=source, dirty=False)

    window.rename_current()
    assert window._tab_name_editor.text() == "old.fshot"
    window._tab_name_editor.setText("new")  # the user typed a bare name
    window._commit_tab_rename()

    assert (tmp_path / "new.fshot.png").exists()
    assert not source.exists()
    assert window.tabs.tabText(0) == "new.fshot"


# ------------------------------------------- removed content kept in the history


def _crop(canvas):
    from PySide6.QtCore import QRect

    canvas._crop_rect = QRect(0, 0, 30, 20)  # noqa: SLF001
    canvas._apply_crop()  # noqa: SLF001


def _cut(canvas):
    canvas.splice("x", 10, 20)


def _recording_dialog(monkeypatch, answer_yes=True):
    from fshot import main_window

    asked = []
    answer = main_window.MessageDialog.StandardButton.Yes if answer_yes else main_window.MessageDialog.StandardButton.No

    def question(*args, **kwargs):
        asked.append(args[2])
        return answer

    monkeypatch.setattr(main_window.MessageDialog, "question", question)
    return asked


@pytest.mark.parametrize(
    ("edit", "named", "not_named"),
    [(_crop, "editable_warning_crop", "editable_warning_splice"), (_cut, "editable_warning_splice", "editable_warning_crop")],
    ids=["crop only", "cut and join only"],
)
def test_saving_an_editable_file_that_kept_removed_content_names_the_operation(
    qt_app, tmp_path, monkeypatch, edit, named, not_named
):
    window, _settings = _window(tmp_path)
    canvas = _add_with_annotations(window, _items(with_mosaic=False))
    edit(canvas)
    asked = _recording_dialog(monkeypatch)
    target = tmp_path / "shared.fshot.png"

    assert window._save_to_path(window.documents[0], target)

    assert len(asked) == 1  # one question, however many causes
    assert window._tr(named) in asked[0]
    assert window._tr(not_named) not in asked[0]
    assert window._tr("editable_warning_mosaic") not in asked[0]
    assert editable_png.load(target.read_bytes()).history  # the removed picture really is in the file


@pytest.mark.parametrize("edit", [_crop, _cut], ids=["crop only", "cut and join only"])
def test_declining_the_removed_content_warning_writes_nothing(qt_app, tmp_path, monkeypatch, edit):
    window, _settings = _window(tmp_path)
    canvas = _add_with_annotations(window, _items(with_mosaic=False))
    edit(canvas)
    _recording_dialog(monkeypatch, answer_yes=False)
    target = tmp_path / "secret.fshot.png"

    assert not window._save_to_path(window.documents[0], target)
    assert not target.exists()
    assert not (tmp_path / "secret.fshot.png.tmp").exists()
    assert window.documents[0].is_dirty


def test_every_cause_is_listed_in_one_dialog_in_the_order_it_happened(qt_app, tmp_path, monkeypatch):
    window, _settings = _window(tmp_path)
    canvas = _add_with_annotations(window, _items())  # includes a mosaic
    _crop(canvas)
    canvas.splice("x", 5, 8)
    asked = _recording_dialog(monkeypatch)

    assert window._save_to_path(window.documents[0], tmp_path / "all.fshot.png")

    assert len(asked) == 1
    message = asked[0]
    positions = [
        message.index(window._tr(key))
        for key in ("editable_warning_mosaic", "editable_warning_crop", "editable_warning_splice")
    ]
    assert positions == sorted(positions)
    assert message.count("•") == 3  # one bullet per operation, nothing else
    assert message.startswith(window._tr("editable_warning_intro"))
    assert message.endswith(window._tr("editable_warning_outro"))


def test_repeating_an_operation_lists_it_once(qt_app, tmp_path, monkeypatch):
    window, _settings = _window(tmp_path)
    canvas = _add_with_annotations(window, _items(with_mosaic=False))
    canvas.splice("x", 5, 8)
    canvas.splice("x", 2, 4)
    asked = _recording_dialog(monkeypatch)

    assert window._save_to_path(window.documents[0], tmp_path / "twice.fshot.png")

    assert asked[0].count(window._tr("editable_warning_splice")) == 1


@pytest.mark.parametrize("operation", ["rotate_clockwise", "flip_horizontal", "flip_vertical"])
def test_edits_that_remove_nothing_do_not_warn_but_stay_undoable_after_reopening(
    qt_app, tmp_path, monkeypatch, operation
):
    window, _settings = _window(tmp_path)
    canvas = _add_with_annotations(window, _items(with_mosaic=False))
    getattr(canvas, operation)()
    asked = _recording_dialog(monkeypatch)
    target = tmp_path / "turned.fshot.png"

    assert window._save_to_path(window.documents[0], target)

    assert asked == []
    assert editable_png.load(target.read_bytes()).history


def test_the_operation_survives_reopening_and_saving_again(qt_app, tmp_path, monkeypatch):
    window, _settings = _window(tmp_path)
    canvas = _add_with_annotations(window, _items(with_mosaic=False))
    _crop(canvas)
    first = tmp_path / "first.fshot.png"
    _recording_dialog(monkeypatch)
    assert window._save_to_path(window.documents[0], first)

    reopened_window, _ = _window(tmp_path)
    assert reopened_window._open_image_path(first, first.name, remember_path=True)
    asked = _recording_dialog(monkeypatch)
    assert reopened_window._save_to_path(reopened_window.documents[0], tmp_path / "second.fshot.png")

    assert len(asked) == 1
    assert reopened_window._tr("editable_warning_crop") in asked[0]


def test_steps_of_unknown_kind_from_older_files_still_warn(qt_app, tmp_path, monkeypatch):
    window, _settings = _window(tmp_path)
    window._add_image(_base(), "old")
    canvas = window.documents[0].image
    before = _base()
    before.fill(QColor("red"))
    canvas.set_annotations([], [editable_png.HistoryEntry(before, [])])  # a step with no recorded kind
    asked = _recording_dialog(monkeypatch)

    assert window._save_to_path(window.documents[0], tmp_path / "old.fshot.png")

    assert window._tr("editable_warning_unknown") in asked[0]


def test_undoing_the_edit_removes_the_reason_to_warn(qt_app, tmp_path, monkeypatch):
    from fshot import main_window

    window, _settings = _window(tmp_path)
    canvas = _add_with_annotations(window, _items(with_mosaic=False))
    _cut(canvas)
    canvas.undo()
    monkeypatch.setattr(
        main_window.MessageDialog,
        "question",
        lambda *a, **k: pytest.fail("nothing was removed, so no warning is expected"),
    )

    assert window._save_to_path(window.documents[0], tmp_path / "undone.fshot.png")
    assert not editable_png.load((tmp_path / "undone.fshot.png").read_bytes()).history


@pytest.mark.parametrize("edit", [_crop, _cut], ids=["crop only", "cut and join only"])
def test_plain_png_export_after_an_edit_has_no_warning_and_no_editable_data(qt_app, tmp_path, monkeypatch, edit):
    window, _settings = _window(tmp_path)
    canvas = _add_with_annotations(window, _items(with_mosaic=False))
    edit(canvas)
    edited_size = (canvas.image.width(), canvas.image.height())
    asked = _recording_dialog(monkeypatch)
    target = tmp_path / "share.png"

    assert window._save_to_path(window.documents[0], target)

    data = target.read_bytes()
    assert asked == []
    assert editable_png._find_chunk(data, editable_png.CHUNK_TYPE) is None
    assert editable_png.load(data) is None
    exported = QImage.fromData(data, "PNG")
    assert (exported.width(), exported.height()) == edited_size  # only what remains in view
