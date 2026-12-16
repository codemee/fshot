"""PNG files that also carry the annotations drawn on them (``*.fshot.png``).

The visible picture is an ordinary PNG, so every other program opens it
unchanged. FShot adds one private chunk holding the picture *without* its
annotations plus the annotation objects, which lets a reopened file be edited
again. The chunk therefore contains the original pixels, including whatever a
mosaic hides; the ``.fshot.png`` name is the reminder of that.

Layout of the ``fsHT`` chunk: a ZIP archive with ``manifest.json``,
``base.png`` and ``annotations.json``, plus ``history.json`` and ``history/N.png``
when there are steps to undo. The manifest stores a hash of the visible
pixels, so a file whose picture was changed by another program is opened as a
plain image instead of being covered with stale annotations.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import struct
import zipfile
import zlib
from pathlib import Path
from typing import NamedTuple

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF
from PySide6.QtGui import QColor, QImage

from fshot.annotations import (
    SNAP_BOX,
    SNAP_PATH,
    AnchorLink,
    Annotation,
    LineAnnotation,
    MosaicAnnotation,
    PenAnnotation,
    RectAnnotation,
    TextAnnotation,
)
from fshot.settings import LineEndStyle, ShapeStyle

EDITABLE_SUFFIX = ".fshot.png"
MARKER = ".fshot"  # what remains of the name once the ".png" is taken off
CHUNK_TYPE = b"fsHT"  # ancillary, private, and unsafe to copy when pixels change
FORMAT_VERSION = 2  # 2 added the undo history; version 1 files still open
MAX_HISTORY_IMAGES = 5  # steps that keep a full picture; older ones are not saved

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


# ------------------------------------------------------------------------ names


def is_editable_path(path: str | Path) -> bool:
    return Path(path).name.lower().endswith(EDITABLE_SUFFIX)


def with_marker(name: str) -> str:
    """Make a renamed stem keep the ``.fshot`` part so the file stays recognizable."""
    return name if name.lower().endswith(MARKER) else name + MARKER


def resolve_save_target(path: Path, *, editable_filter: bool, jpeg_filter: bool = False) -> Path:
    """Decide the final file name from what was typed and the file-type filter.

    A name that already says ``.fshot.png`` or has its own extension is respected;
    the selected filter only matters when the name is bare or plain ``.png``.
    """
    name = path.name
    lower = name.lower()
    if lower.endswith(EDITABLE_SUFFIX):
        return path
    if editable_filter and (not path.suffix or lower.endswith(".png")):
        stem = name[: -len(".png")] if lower.endswith(".png") else name
        return path.with_name(stem + EDITABLE_SUFFIX)
    if not path.suffix:
        return path.with_suffix(".jpg" if jpeg_filter else ".png")
    return path


# --------------------------------------------------------------- pixel hashing


def pixel_hash(image: QImage) -> str:
    argb = image.convertToFormat(QImage.Format.Format_ARGB32)
    digest = hashlib.sha256()
    digest.update(struct.pack(">II", argb.width(), argb.height()))
    digest.update(bytes(argb.constBits()))
    return digest.hexdigest()


# ---------------------------------------------------------------- serialization


def _number(value) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("not a finite number")
    return number


def _point(value) -> QPointF:
    x, y = value
    return QPointF(_number(x), _number(y))


def _rect(value) -> QRectF:
    x, y, width, height = value
    return QRectF(_number(x), _number(y), _number(width), _number(height))


def _color(value) -> QColor:
    color = QColor(str(value))
    if not color.isValid():
        raise ValueError("invalid color")
    return color


def _hex(color: QColor) -> str:
    return color.name(QColor.NameFormat.HexArgb)


def _xy(point: QPointF) -> list[float]:
    return [point.x(), point.y()]


def _xywh(rect: QRectF) -> list[float]:
    return [rect.x(), rect.y(), rect.width(), rect.height()]


def _link_to_dict(link: AnchorLink) -> dict:
    return {"id": link.uid, "kind": link.kind, "a": link.a, "b": link.b}


def _link_from_dict(data) -> AnchorLink | None:
    if data is None:
        return None
    kind = data["kind"]
    if kind not in (SNAP_BOX, SNAP_PATH):
        raise ValueError("unknown link kind")
    return AnchorLink(int(data["id"]), kind, _number(data["a"]), _number(data.get("b", 0.0)))


def annotation_to_dict(item: Annotation) -> dict:
    data = _annotation_fields(item)
    data["id"] = item.uid  # lets lines refer to the objects they are glued to
    return data


def _annotation_fields(item: Annotation) -> dict:
    if isinstance(item, MosaicAnnotation):  # before RectAnnotation: it is a subclass
        return {"type": "mosaic", "rect": _xywh(item.rect), "block": item.block}
    if isinstance(item, RectAnnotation):
        return {
            "type": "rect",
            "rect": _xywh(item.rect),
            "color": _hex(item.color),
            "width": item.width,
            "shape": item.shape_style.value,
        }
    if isinstance(item, LineAnnotation):
        data = {
            "type": "line",
            "start": _xy(item.start),
            "end": _xy(item.end),
            "color": _hex(item.color),
            "width": item.width,
            "start_style": item.start_style.value,
            "end_style": item.end_style.value,
        }
        if item.is_curved:
            data["control1"] = _xy(item.control1)
            data["control2"] = _xy(item.control2)
        if item.start_link is not None:
            data["start_link"] = _link_to_dict(item.start_link)
        if item.end_link is not None:
            data["end_link"] = _link_to_dict(item.end_link)
        return data
    if isinstance(item, PenAnnotation):
        return {
            "type": "pen",
            "points": [_xy(point) for point in item.points],
            "color": _hex(item.color),
            "width": item.width,
        }
    if isinstance(item, TextAnnotation):
        return {
            "type": "text",
            "pos": _xy(item.pos),
            "text": item.text,
            "color": _hex(item.color),
            "font_family": item.font_family,
            "font_size": item.font_size,
        }
    raise ValueError(f"cannot save {type(item).__name__}")


def annotation_from_dict(data: dict) -> Annotation:
    item = _annotation_from_fields(data)
    if "id" in data:
        item.adopt_uid(int(data["id"]))
    return item


def _annotation_from_fields(data: dict) -> Annotation:
    kind = data["type"]
    if kind == "line":
        return LineAnnotation(
            _point(data["start"]),
            _point(data["end"]),
            _color(data["color"]),
            _number(data["width"]),
            LineEndStyle(data["start_style"]),
            LineEndStyle(data["end_style"]),
            _point(data["control1"]) if "control1" in data else None,
            _point(data["control2"]) if "control2" in data else None,
            _link_from_dict(data.get("start_link")),
            _link_from_dict(data.get("end_link")),
        )
    if kind == "rect":
        return RectAnnotation(
            _rect(data["rect"]), _color(data["color"]), _number(data["width"]), ShapeStyle(data["shape"])
        )
    if kind == "pen":
        points = [_point(point) for point in data["points"]]
        if not points:
            raise ValueError("empty pen stroke")
        return PenAnnotation(points, _color(data["color"]), _number(data["width"]))
    if kind == "text":
        text = data["text"]
        if not isinstance(text, str):
            raise ValueError("text must be a string")
        return TextAnnotation(
            _point(data["pos"]), text, _color(data["color"]), str(data["font_family"]), int(data["font_size"])
        )
    if kind == "mosaic":
        return MosaicAnnotation(_rect(data["rect"]), int(data["block"]))
    raise ValueError(f"unknown annotation type {kind!r}")


# --------------------------------------------------------------------- PNG I/O


def _encode_png(image: QImage) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise OSError("could not encode PNG")
    return bytes(buffer.data())


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def _insert_chunk(png: bytes, kind: bytes, data: bytes) -> bytes:
    if not png.startswith(_PNG_SIGNATURE) or png[-8:-4] != b"IEND":
        raise ValueError("not a PNG stream")
    return png[:-12] + _chunk(kind, data) + png[-12:]


def _find_chunk(png: bytes, kind: bytes) -> bytes | None:
    if not png.startswith(_PNG_SIGNATURE):
        return None
    position = len(_PNG_SIGNATURE)
    while position + 8 <= len(png):
        length = struct.unpack(">I", png[position : position + 4])[0]
        name = png[position + 4 : position + 8]
        start = position + 8
        end = start + length
        if end + 4 > len(png):
            return None
        if name == kind:
            crc = struct.unpack(">I", png[end : end + 4])[0]
            return png[start:end] if crc == zlib.crc32(name + png[start:end]) & 0xFFFFFFFF else None
        if name == b"IEND":
            return None
        position = end + 4
    return None


class HistoryEntry(NamedTuple):
    """One undo step: the picture as it was (``None`` if the step left it alone), the
    annotations as they were, and which edit made the step (``"crop"``, ``"splice"``,
    ``"rotate"``, ...; empty for an annotation change or a file from before this was kept)."""

    image: QImage | None
    items: list[Annotation]
    kind: str = ""


# Edits that take content out of view, so a file keeping the picture from before them
# can give that content back to whoever receives it. Rotating or flipping loses nothing.
REMOVING_EDITS = ("crop", "splice")


class Restored(NamedTuple):
    base: QImage
    items: list[Annotation]
    history: list[HistoryEntry]


def trim_history(history: list[HistoryEntry]) -> list[HistoryEntry]:
    """Keep the newest steps, dropping the oldest once too many hold a full picture.

    Steps are undone newest first, so cutting off the oldest end never leaves a gap.
    Steps older than the first picture edit are dropped as well: undoing a drawing
    is no reason to hold a file back from programs that only know the plain format."""
    kept = list(history)
    count = 0
    for index in range(len(history) - 1, -1, -1):
        if history[index][0] is not None:
            count += 1
            if count > MAX_HISTORY_IMAGES:
                kept = list(history[index + 1 :])
                break
    first_picture = next((i for i, entry in enumerate(kept) if entry.image is not None), len(kept))
    return kept[first_picture:]


def removed_content_edits(history: list[HistoryEntry]) -> list[str]:
    """The kinds of edit, in the order they were made, whose removed content the saved
    history still holds. ``""`` stands for a picture step of unknown kind."""
    kinds: list[str] = []
    for entry in trim_history(history):
        if entry.image is not None and (entry.kind in REMOVING_EDITS or not entry.kind) and entry.kind not in kinds:
            kinds.append(entry.kind)
    return kinds


def build(
    base: QImage,
    flattened: QImage,
    items: list[Annotation],
    history: list[HistoryEntry] | None = None,
) -> bytes:
    """PNG bytes of ``flattened`` with ``base`` and ``items`` embedded for later editing.

    ``history`` is the undo stack, oldest step first. Each step is the picture as it
    was before a geometry edit (``None`` for steps that did not touch it) and the
    annotations as they were, so a reopened file can still step back."""
    history = trim_history(history or [])
    manifest = {
        # Only files that hold undo steps need a reader that knows them, so the rest
        # stay readable by older versions.
        "format": FORMAT_VERSION if history else 1,
        "pixel_hash": pixel_hash(flattened),
        "width": flattened.width(),
        "height": flattened.height(),
    }
    steps = []
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("manifest.json", json.dumps(manifest), zipfile.ZIP_DEFLATED)
        bundle.writestr("base.png", _encode_png(base), zipfile.ZIP_STORED)  # already compressed
        bundle.writestr(
            "annotations.json",
            json.dumps([annotation_to_dict(item) for item in items]),
            zipfile.ZIP_DEFLATED,
        )
        for number, entry in enumerate(history):
            name = None
            if entry.image is not None:
                name = f"history/{number}.png"
                bundle.writestr(name, _encode_png(entry.image), zipfile.ZIP_STORED)
            step = {"image": name, "items": [annotation_to_dict(item) for item in entry.items]}
            if entry.kind:
                step["op"] = entry.kind
            steps.append(step)
        if steps:
            bundle.writestr("history.json", json.dumps(steps), zipfile.ZIP_DEFLATED)
    return _insert_chunk(_encode_png(flattened), CHUNK_TYPE, archive.getvalue())


def _read_history(bundle: zipfile.ZipFile) -> list[HistoryEntry]:
    if "history.json" not in bundle.namelist():
        return []
    history: list[HistoryEntry] = []
    for step in json.loads(bundle.read("history.json")):
        image = None
        if step["image"] is not None:
            image = QImage.fromData(bundle.read(step["image"]), "PNG")
            if image.isNull():
                raise ValueError("unreadable history picture")
        kind = step.get("op", "")
        if not isinstance(kind, str):
            raise ValueError("edit kind must be a string")
        history.append(HistoryEntry(image, [annotation_from_dict(entry) for entry in step["items"]], kind))
    return history


def load(data: bytes) -> Restored | None:
    """Return the embedded base image, annotations and undo history, or ``None`` when
    the file has none, they are unreadable or newer than this program understands,
    or the visible picture no longer matches them."""
    payload = _find_chunk(data, CHUNK_TYPE)
    if payload is None:
        return None
    try:
        visible = QImage.fromData(data, "PNG")
        if visible.isNull():
            return None
        with zipfile.ZipFile(io.BytesIO(payload)) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            if int(manifest["format"]) > FORMAT_VERSION or manifest["pixel_hash"] != pixel_hash(visible):
                return None
            base = QImage.fromData(bundle.read("base.png"), "PNG")
            if base.isNull() or base.size() != visible.size():
                return None
            items = [annotation_from_dict(entry) for entry in json.loads(bundle.read("annotations.json"))]
            history = _read_history(bundle)
    except (zipfile.BadZipFile, KeyError, ValueError, TypeError, OSError, struct.error):
        return None
    return Restored(base, items, history)


def read(data: bytes) -> tuple[QImage, list[Annotation]] | None:
    """Like :func:`load` but without the undo history."""
    restored = load(data)
    return None if restored is None else (restored.base, restored.items)
