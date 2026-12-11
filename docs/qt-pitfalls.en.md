# Known Qt pitfalls

[繁體中文](qt-pitfalls.md) | [English](qt-pitfalls.en.md)

Platform problems hit while developing FShot whose cause is not visible from the code itself. Each entry lists the symptom, root cause, how to verify, and the countermeasure in the code. Read this before adding similar features.

| Problem | Platform | Countermeasure |
| --- | --- | --- |
| [`SizeAllCursor` and `WaitCursor` abort the process](#1-sizeallcursor-and-waitcursor-abort-on-macos) | macOS | Use hand cursors; a test forbids both names |
| [First CJK text stalls for about 2 seconds](#2-first-cjk-text-stalls-for-about-2-seconds) | Windows | Default font follows the system UI font |
| [Font list shows hidden fonts such as `.AppleSystemUIFont`](#3-the-font-list-shows-dot-prefixed-hidden-fonts) | macOS | Filter dot-prefixed names and show “System font” |

## 1. `SizeAllCursor` and `WaitCursor` abort on macOS

**Symptom**: hovering an annotation with the Select tool suddenly terminates the whole program, with no Python exception.

**Root cause**: Qt's cocoa plugin has no system cursor for these two shapes, so it builds them from an image. Converting that image aborts inside `CGColorSpaceGetType` (`EXC_BREAKPOINT`/`SIGTRAP`):

```
QWidget::setCursor → QWindowPrivate::setCursor → QImage::toCGImage
  → CGImageCreate → CGColorSpaceGetType  ← abort
```

**Measured per shape** (calling `setCursor` for every `Qt.CursorShape` on macOS):

| Result | Shapes |
| --- | --- |
| Crashes | `SizeAllCursor`, `WaitCursor` |
| Fine | `ArrowCursor`, `CrossCursor`, `IBeamCursor`, `PointingHandCursor`, `OpenHandCursor`, `ClosedHandCursor`, `DragMoveCursor`, `SizeHorCursor`/`SizeVerCursor`/`SizeBDiagCursor`/`SizeFDiagCursor`, `SplitHCursor`/`SplitVCursor`, `BusyCursor`, `ForbiddenCursor`, and custom `QPixmap` cursors |

**Dead ends**:

- The first suspect was the pen's custom cursor pixmap. Caching it and adding a macOS-only crosshair did not stop the crash; those changes never reached `main`.
- Assigning an explicit sRGB color space to a cursor pixmap crashes immediately; do not do it.

**Countermeasure**:

- The Select tool uses `OpenHandCursor` over annotations and `ClosedHandCursor` while dragging (`_update_select_cursor` in `canvas.py`).
- For a busy cursor use `BusyCursor`, never `WaitCursor`.
- A test in `tests/test_canvas.py` scans all sources under `src/` and fails if `SizeAllCursor` or `WaitCursor` appears.

**How to verify**: on macOS call `widget.setCursor(shape)` followed by `QApplication.processEvents()` for each shape, each in its own process, and check the exit code (a crash gives -5).

## 2. First CJK text stalls for about 2 seconds

**Symptom**: on Windows, the first text added to an image appears 1.5–2.3 seconds after the dialog closes; later ones are instant.

**Root cause**: the default font was Segoe UI, which is Latin-only. When Qt first paints a CJK glyph it cannot find it and searches the whole system's fonts for a fallback. That search happens once and is then cached.

**Rejected approach**: warming it up on a background thread does not help. The Python GIL is held during the search, so the UI freezes anyway.

**Countermeasure**: the default font is `QGuiApplication.instance().font().family()` (`DrawingSettings.default()` in `settings.py`), i.e. the system UI font. On Chinese systems it already contains CJK glyphs, so no fallback search occurs; macOS and Linux follow their UI font in the same way. `Segoe UI` is only a last-resort fallback.

## 3. The font list shows dot-prefixed hidden fonts

**Symptom**: the text dialog's font drop-down on macOS lists names such as `.AppleSystemUIFont` and `.Apple Color Emoji UI`, which users cannot interpret and should not pick.

**Root cause**: `QFontDatabase.families()` includes internal system fonts whose names start with `.`; about 17 of roughly 270 entries were of this kind. macOS's default UI font is itself `.AppleSystemUIFont`, so the default font is a hidden font.

**Countermeasure** (`TextDialog` in `dialogs.py`):

- Dot-prefixed names are filtered out of the list.
- When the current font is dot-prefixed, the first entry shows a localized “System font”, with the real name stored as item data. `font_family()` returns `currentData() or currentText()`, so the saved value is still the real font name.
