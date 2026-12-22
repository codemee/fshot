# FShot

[繁體中文](https://github.com/codemee/fshot/blob/main/README.md) | [English](https://github.com/codemee/fshot/blob/main/README.en.md)

FShot is a desktop screenshot utility with global shortcuts, a persistent system tray, tabbed editing, and fast copy/save workflows for Windows and macOS.

## Supported platforms

- Windows 10/11 x64.
- macOS Apple Silicon; Intel Macs are not supported.
- Linux is not yet officially supported.

Use **Start at login** in the tray menu to enable or disable automatic startup after login. It is off by default. Windows uses the current user startup registry entry; macOS uses a user LaunchAgent. Administrator access is not required. Disable it before moving the portable app or Python environment, then enable it again from the new location.

## Quick Start

### Desktop app

For regular use, download a build from [GitHub Releases](https://github.com/codemee/fshot/releases):

- Windows 10/11 x64: a portable `FShot-<version>-windows-x64.zip`; extract the entire folder and run `FShot.exe` inside it. Python is not required.
- Apple Silicon Mac: `FShot-<version>-macos-arm64.dmg`; open it and drag `FShot.app` to Applications. Intel Macs are not supported.

Windows may show a SmartScreen prompt on first launch. On macOS, you may need **Open Anyway** under System Settings → Privacy & Security, followed by Screen Recording and Accessibility permissions. See the [Windows installation guide](https://github.com/codemee/fshot/blob/main/docs/install-windows.en.md) or [macOS installation guide](https://github.com/codemee/fshot/blob/main/docs/install-macos.en.md) for setup, permissions, and download verification.

### Run from PyPI

FShot is available from [PyPI](https://pypi.org/project/fshot/). Run the latest stable release without installing it:

```powershell
uvx fshot
```

The first run downloads the package from PyPI and creates a uv cache environment. Later runs reuse that cache. Use `uvx` for evaluation and `uv tool install` for regular use.

Install from PyPI with uv:

```powershell
uv tool install fshot
fshot
```

After installation, run the app with `fshot`. Upgrade to the latest PyPI release with:

```powershell
uv tool upgrade fshot
```

When installed with `uv tool install`, FShot checks PyPI in the background at most once per day. The tray menu can check manually or disable automatic checks. When an update is available, you can update and restart, postpone it, or skip that release. FShot asks before discarding any unsaved screenshots. Desktop builds check GitHub Releases and open the download page for manual updates. `uvx` users receive manual update guidance.

FShot starts with its editor hidden and remains in the system tray. Double-click the tray icon to show the editor; use the tray context menu to exit.

On Windows, the toolbar doubles as the title bar. Drag its empty area to move the window, or double-click to maximize or restore it. The app icon opens the system menu. Hovering over Close shows a red background with a white cross; Minimize and Maximize use gray backgrounds.

Shortcut settings, language, and theme live in a permanent “…” menu on the right, immediately left of Minimize on Windows. Tools that no longer fit move into a separate “>>” menu as whole groups: drawing, image transforms and style, capture settings, and undo and saving. Each group occupies one row, with its tool buttons arranged horizontally. Zoom controls stay on the right of the status bar.

On macOS, the toolbar shares the title bar with the native traffic-light buttons. Drag empty toolbar space to move the window; double-clicking follows the system title-bar preference. Fullscreen mode removes the space reserved for the window buttons.

Below the toolbar, a rounded frame encloses both the tab row and image area, with aligned horizontal edges. Its top border separates the workspace from the toolbar, which has no additional bottom rule. Thin chevrons at opposite ends of the tab row scroll overflowing tabs, and a downward chevron on the right opens the tab list. Both Windows and macOS retain full tab labels. Small squares continue to mark unsaved changes.

The theme menu item cycles through Follow System, Light, and Dark. Dark mode uses an Evangelion Unit-01-inspired purple and lime palette. The language menu item cycles through Follow System, Traditional Chinese, and English. Both choices are persisted. Toolbar tooltips follow the selected language and include shortcuts where available.

Selected state buttons use the hover background and accent-colored icons: blue in light mode and lime in dark mode, making active tools and options easy to identify.

The controls on the right of the status bar provide zoom in, zoom out, Fit to window, and the current percentage. Click the percentage to see its current value and enter 1%–800%, then press Enter or Apply. Each tab retains its own scale; `Ctrl+0` fits the image to the window and `Ctrl+Alt+0` resets it to 100% (`⌘+0` / `⌘+Option+0` on macOS). Zoom only changes the display, leaving image content unchanged. Zoom controls remain visible on the right of the status bar.

The keyboard icon opens the global shortcut settings for all four capture modes plus Repeat Previous Capture. Each shortcut can use <kbd>Ctrl</kbd>, <kbd>Shift</kbd>, <kbd>Option</kbd>/<kbd>Alt</kbd>, and an <kbd>A</kbd>–<kbd>Z</kbd> letter; <kbd>Shift</kbd> must be combined with <kbd>Ctrl</kbd> or <kbd>Option</kbd>/<kbd>Alt</kbd>. **Use defaults** restores the five default combinations in the panel. Changes are persisted only after OK successfully registers every shortcut; Cancel keeps the active settings unchanged.

Images can also be added by drag-and-drop or clipboard paste. A dropped image opens under its full file name, retains its source path, and is saved back after editing. Pasted images create new unsaved tabs using the screenshot timestamp naming format. After a successful save, FShot remembers the containing directory and uses it when opening the Save dialog for other unsaved tabs. Paste uses <kbd>Ctrl</kbd>+<kbd>V</kbd> on Windows/Linux and <kbd>⌘</kbd>+<kbd>V</kbd> on macOS.

## Virtual screen capture (experimental)

For higher-resolution window captures, switch the toolbar monitor button to virtual mode; the choice is remembered. This feature needs a virtual display and the relevant system permissions.

On Windows, the dropdown arrow beside the physical/virtual monitor button opens Virtual display repaint wait (0–10000 ms, default 1500 ms). It is saved automatically; 0 disables the extra wait after moving a window. This does not change the capture countdown.

See the [Virtual Screen Capture Guide](https://github.com/codemee/fshot/blob/main/docs/virtual-screen.en.md) for Windows/macOS setup, delayed interaction previews, and limitations.

In virtual mode, `Ctrl+Shift+R` moves the active window to the virtual display and selects a rectangle from a frozen preview of the whole display. A positive delay lets you interact before freezing. Release the mouse to crop original pixels; Esc or right-click cancels. `Ctrl+Shift+Q` recaptures the same window and rectangle.

## Capture Shortcuts

- <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Q</kbd>: Repeat the previous capture (reuses the previous region or selected window/control target; configurable in the shortcut panel)
- <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>A</kbd>: Capture the focused window
- <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>R</kbd>: Capture a rectangular region
- <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>F</kbd>: Capture the full screen
- <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>W</kbd>: Select and capture a window or control

macOS uses the same <kbd>Ctrl</kbd>+<kbd>Shift</kbd> letter combinations. Grant the packaged `FShot.app` both Screen Recording and Accessibility access. When running through `uv`/`uvx`, the permission entry usually belongs to the host that launched the command, such as Terminal, iTerm2, or an IDE. After granting access, fully quit and reopen FShot or that host app.

Editor shortcuts:

The line tool also creates arrows and endpoint markers, with a solid circle at the start and an arrow at the end by default. Use the dropdown beside the line button to choose one of nine line previews combining none, an arrow, and a solid circle. Hover over a preview for its endpoint description.
The pixel measurement tool uses the same press-and-drag interaction as a rectangle and shows live horizontal and vertical deltas from the starting point. The reading remains after release until you measure again or switch tools. It is an editor-only overlay and never changes the image or adds an undo entry.
The leading editor-tool group can also rotate the current image 90° clockwise or flip it horizontally or vertically. The downscale button opens a panel matching the line-style controls and accepts a 1–99% physical image size. These operations mark the document as modified and can be undone.

- <kbd>Alt</kbd>+<kbd>E</kbd>: Select and edit annotations
- <kbd>Alt</kbd>+<kbd>P</kbd>: Freehand pen
- <kbd>Alt</kbd>+<kbd>L</kbd>: Line
- <kbd>Alt</kbd>+<kbd>R</kbd>: Rectangle
- <kbd>Alt</kbd>+<kbd>D</kbd>: Measure pixels
- <kbd>Alt</kbd>+<kbd>T</kbd>: Text
- <kbd>Alt</kbd>+<kbd>M</kbd>: Mosaic
- <kbd>Alt</kbd>+<kbd>J</kbd>: Cut and join
- <kbd>Alt</kbd>+<kbd>C</kbd>: Rotate clockwise 90°
- <kbd>Alt</kbd>+<kbd>S</kbd>: Scale image down
- <kbd>Alt</kbd>+<kbd>H</kbd>: Flip horizontally
- <kbd>Alt</kbd>+<kbd>V</kbd>: Flip vertically
- <kbd>Ctrl</kbd>+<kbd>+</kbd> / <kbd>Ctrl</kbd>+<kbd>=</kbd>: Zoom in
- <kbd>Ctrl</kbd>+<kbd>-</kbd>: Zoom out
- <kbd>Ctrl</kbd>+<kbd>0</kbd>: Fit to window
- <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>0</kbd>: Reset zoom to 100%
- <kbd>F2</kbd>: Rename the current saved file directly in its tab (<kbd>Return</kbd> on macOS)

You can also double-click the name of a saved tab to rename it. The original file extension is preserved.

### Tab shortcuts

These Windows/Linux shortcuts work within the editor window:

| Shortcut | Action |
| --- | --- |
| <kbd>Ctrl</kbd>+<kbd>Tab</kbd> / <kbd>Ctrl</kbd>+<kbd>Page Down</kbd> | Next tab, wrapping to the first |
| <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Tab</kbd> / <kbd>Ctrl</kbd>+<kbd>Page Up</kbd> | Previous tab, wrapping to the last |
| <kbd>Ctrl</kbd>+<kbd>1</kbd>–<kbd>8</kbd> | Select the first through eighth tab from the left |
| <kbd>Ctrl</kbd>+<kbd>9</kbd> | Select the last tab |
| <kbd>Ctrl</kbd>+<kbd>W</kbd> / <kbd>Ctrl</kbd>+<kbd>F4</kbd> | Close the current tab, confirming unsaved changes first |

On macOS, closing and numbered selection use <kbd>⌘</kbd>; previous/next use Qt's platform-standard bindings. Closing the last tab leaves the editor window open.

Before closing tabs, closing the editor, quitting, or updating, unsaved screenshots can be saved, discarded, or kept by cancelling. Save all processes each document separately; cancelling a save or encountering a write error preserves the tabs and stops the close/update. Closing the editor leaves FShot in the system tray.

When multiple images have unsaved changes, the discard button says “Don't save any.” When closing a single unsaved tab, “Don't save” closes only that tab. If other tabs exist, “Don't save any” also appears and clears image tabs across all panes while keeping the editor open; this extra option is omitted for the last remaining tab. When closing other tabs or the tabs to the right from the tab right-click menu, “Don't save any” discards only the tabs being closed and leaves the rest untouched.

The left side of the status bar shows the active image dimensions in pixels (width × height). It updates when switching tabs or panes, cropping, rotating, downscaling, or undoing. Display zoom does not change these dimensions.

Hold <kbd>Shift</kbd> while drawing a line to constrain it horizontally or vertically. The dropdown beside the rectangle tool selects a rectangle or ellipse; hold <kbd>Shift</kbd> to draw a square or circle. Pressing or releasing Shift during a drag updates the preview immediately.

## Editing annotations

Lines, rectangles/ellipses, freehand pen strokes, text, and mosaics are separate objects. They are not burned into the image when drawn; they are merged with the image only when you save or copy. Within the same tab you can keep editing after saving.

A finished object is selected automatically and shows its handles, so you can drag a handle to adjust it without switching tools. To click or move older annotations, switch to the **Select** tool.

<picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/select.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/select.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/select.png" width="28" height="28" alt="Select"></picture> With the **Select** tool (<kbd>Alt</kbd>+<kbd>E</kbd>) you can select and move any annotation; every tool can work the handles of the currently selected object:

| To… | Do this |
| --- | --- |
| Select an annotation | A finished drawing is selected automatically, or click it with the Select tool. Press <kbd>Esc</kbd> to deselect (clicking empty space with the Select tool also works) |
| Move it | The pointer becomes an open hand over an annotation and a closed hand while you drag |
| Change length or size | Drag a line endpoint, or a handle of a rectangle/ellipse or mosaic |
| Bend a line into a curve | A line is a Bezier curve with a control point at 1/3 and 2/3 of its length. Drag one to bend it; double-click a control point to put it back on the line, and when both are back the line is straight |
| Glue a line end to another object | While drawing or dragging a line end near a rectangle, ellipse, text frame, line, or pen stroke, it snaps on and shows that object's handles; landing on a handle turns orange. Moving or resizing the object later drags the line end along. Hold <kbd>Ctrl</kbd> to skip snapping; <kbd>Shift</kbd> (horizontal/vertical) does not snap; dragging the end away or moving the whole line unglues it |
| Change width or color | Open the Line width and color panel with the annotation selected; only that annotation changes. Mosaics have no color; their width sets the block size |
| Edit text, font, or size | Double-click the text with the Select tool to reopen the text dialog (<kbd>Enter</kbd>/<kbd>F2</kbd> stay reserved for renaming tabs) |
| Delete | Select it and press <kbd>Delete</kbd> or <kbd>Backspace</kbd> |
| Undo | <kbd>Ctrl</kbd>+<kbd>Z</kbd> undoes moves, resizes, style changes, and deletions |

Text dialog:

- The input box accepts multiple lines and shows scrollbars when needed; <kbd>Ctrl</kbd>+<kbd>Enter</kbd> confirms.
- Pick a font and size (6–200); the preview uses the current color and size. The default font follows the system UI font.
- Drag a corner to resize the dialog; the size is remembered next time.

Good to know:

- Rotating, flipping, downscaling, cropping, and cut and join carry the annotations along with the image. They stay individually editable, and one Undo restores both the image and the annotations:
  - Text stays upright and is never mirrored; only its position follows (its center is mapped).
  - Downscaling also scales line widths, text sizes, and mosaic block sizes proportionally; text never goes below 6 pt.
  - Cropping deletes annotations that fall completely outside the crop (Undo brings them back) and keeps partly visible ones, whose overflow is cut off when saved.
- Saving as a plain PNG, JPG, or another format writes the flattened picture, so reopening it does not bring the annotations back. To keep editing later, save as `.fshot.png` (next section).
- A moved mosaic re-samples the base image, so it hides whatever is under its new position.

## Right-click menus

Right-click the canvas or a tab (on macOS also <kbd>Ctrl</kbd>+click, or press the keyboard's menu key). The menu lists only what makes sense for what you pointed at.

**Canvas**: a right-click first selects the object under the pointer.

| Right-click on | Menu items |
| --- | --- |
| Text | Edit text…, Text color, Delete |
| Line, rectangle/ellipse, pen stroke | Line and color, Delete |
| Mosaic | Mosaic size, Delete |
| Empty space or the picture | Undo, Copy image, Paste image, Save, Save As, Fit to window, Reset zoom |

On an object the menu holds only that object's items, with no whole-picture commands such as Save or Copy image, so they cannot be mistaken for object commands.

**Tabs**

| Right-click on | Menu items |
| --- | --- |
| A tab | Rename file (once it has a file), Save, Save As, Copy image, Show in folder (once it has a file), Close tab, Close other tabs, Close tabs to the right |
| Empty tab-bar space | Paste image |

When closing several tabs at once, each tab with unsaved changes asks first; choosing Cancel stops there and leaves the remaining tabs open.
## Cut and join: remove a strip from the middle

<picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/splice.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/splice.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/splice.png" width="28" height="28" alt="Cut and join"></picture> Choose **Cut and join** (<kbd>Alt</kbd>+<kbd>J</kbd>) and drag across the picture to select a horizontal or vertical strip. Releasing the mouse removes it and joins the two sides. Handy for dropping an unimportant stretch from the middle of a screenshot.

| To… | Do this |
| --- | --- |
| Remove a vertical strip | Drag sideways; the range to be removed is shown as a red dashed rectangle |
| Remove a horizontal strip | Drag up or down; the longer direction of the drag decides which |
| Back out | A drag shorter than 3 screen pixels is ignored; the picture does not change before you release |
| Undo | <kbd>Ctrl</kbd>+<kbd>Z</kbd> |

The dropdown arrow beside the button sets the seam:

| Option | Range | Default |
| --- | --- | --- |
| Gap width | 0–200 px | 12 px |
| Draw two parallel wavy lines in the gap | On/off | Off |
| Wave amplitude | 0–100% (of the largest amplitude that fits the gap) | 85% |
| Wave color | Any | Dark gray |
| Restore defaults | Resets all of the above | |

- A strip that touches the edge of the picture leaves no gap, which just trims that side. A gap under 3 px is too narrow for wavy lines, so the amplitude and color are grayed out.
- Annotations move with the picture. Those spanning the removed strip are shortened; those wholly inside it are deleted (Undo brings them back).
- These options are not kept after you close the program.

## Saving editable files (.fshot.png)

When saving you can choose whether the annotations go into the file too, so they can still be selected and changed after reopening.

| Save type | File name | Contents | Good for |
| --- | --- | --- | --- |
| PNG Image | `shot.png` | The flattened picture only | Sharing, pasting into documents |
| FShot editable PNG (includes the original image) | `shot.fshot.png` | The flattened picture plus the un-annotated original, every annotation object, and the picture edits you can step back over | Continuing to edit yourself |
| JPEG Image | `shot.jpg` | The flattened picture only | Smaller files |

- **How**: in Save As, choose the “FShot editable PNG” file type, or simply type a name ending in `.fshot.png`. Drag a `.fshot.png` into FShot to keep editing. FShot remembers your last choice; the default is a plain PNG.
- **Other software**: a `.fshot.png` is an ordinary PNG. Any viewer, browser, or document editor opens it and shows the flattened picture; only FShot reads the extra data.
- **File size**: the file holds a second copy of the picture, so it is roughly twice the size of a plain PNG; each kept picture edit (next item) adds one more copy.
- **Undo history**: edits that change the picture (rotate, flip, downscale, crop, cut and join) are saved with the annotations as they were, so after reopening you can still step back with <kbd>Ctrl</kbd>+<kbd>Z</kbd>. The latest 5 picture edits (and the annotation changes after them) are kept; older ones are not, and a file whose picture was never edited holds no history.
- **Older FShot**: a file with undo history needs 0.1.31 or later to restore its annotations; older versions open it as a plain picture. Files without history work in both old and new versions.
- **Save rules**: `Ctrl+S` writes back the same type, decided by the file name. A file opened as a plain PNG is never quietly turned into a `.fshot.png`; use Save As to change the type.
- **Renaming**: renaming a tab always keeps `.fshot`, so a bare new name cannot turn it into an ordinary file name.
- **Changed by another program**: if the picture is modified outside FShot (for example re-saved from a photo editor), the embedded annotations no longer match. FShot then opens it as a plain picture instead of covering it with stale annotations.
- **Copy and drag**: copying to the clipboard always gives the flattened picture only, without the original or annotations.

Privacy note: a `.fshot.png` contains the **original image without annotations**, including whatever your mosaics hide and the parts that cropping or cut and join removed (kept in the undo history), and anyone who receives the file can extract it. Save a plain PNG before sharing. When the picture has a mosaic, or has been cropped or cut and joined (so the file keeps content that was hidden or removed), FShot shows one warning every time you save as `.fshot.png`, listing the operations that caused it (mosaic, crop, cut and join). Rotating, flipping, and downscaling remove nothing, so they do not warn. Saving a plain PNG shows no warning and contains none of this data. Some sites and messengers rename files, so the name is a reminder, not a safeguard.

## Split panes

Drag a tab to the left, right, or bottom edge of any pane's content area. A placement preview shows where the new pane will appear. Split existing panes again to create nested layouts, and drag the dividers to adjust their width and height ratios.

Each pane has its own tab bar and tab list. Drop a tab in another pane's center or tab bar to move it there; drop within the same tab bar to reorder. Moving or closing the last tab collapses the empty pane. Click a pane to make it active, indicated by an accent border. Zoom, undo, and save act on its current image. Moving a tab preserves its zoom, edits, and unsaved state. Quitting checks unsaved images across all panes.

## More help

- [Windows installation and permissions](https://github.com/codemee/fshot/blob/main/docs/install-windows.en.md)
- [macOS installation and permissions](https://github.com/codemee/fshot/blob/main/docs/install-macos.en.md)
- [Virtual Screen Capture Guide](https://github.com/codemee/fshot/blob/main/docs/virtual-screen.en.md)

For contributions, see the [Development Guide](https://github.com/codemee/fshot/blob/main/docs/development.en.md), including links to architecture, platform notes, and packaging documentation.

## License

FShot is licensed under the **GNU General Public License v3.0 or later (GPL-3.0-or-later)**. See [LICENSE](https://github.com/codemee/fshot/blob/main/LICENSE) for the full terms. Third-party components retain their respective licenses.

Code signing status: [download verification and current signing status](https://github.com/codemee/fshot/blob/main/docs/code-signing-policy.md). Current Windows releases are unsigned.

View version and license information in About FShot: open the title-bar icon's system menu on Windows, or choose FShot → About FShot in the macOS menu bar. You can also click "About FShot <version>…" at the bottom of the toolbar "…" panel.

## Keyboard access keys

The underlined letter in a menu item or a dialog that has input fields is its access key: press `Alt` + that letter on Windows and Linux, or just the letter while a menu is open. Message windows with no input field (unsaved changes, confirmations, update notice, warnings) work like Windows' own: press **just the letter** to pick a button, no `Alt` needed (`Alt` + letter works too). macOS has no such mechanism, so nothing is underlined or bound there.

| Where | Access keys |
| --- | --- |
| Unsaved changes | Save `S`, Don't save `N`, Don't save any `D` |
| Confirmations | Continue `C` (press `Esc` to cancel) |
| Update notice | Update and restart `U`, Open download page `D`, Later `L`, Skip this version `S` |
| Tray menu | Check for updates `U`, Automatically check `A`, Start at login `S`, Exit `X` |
| "…" menu | Capture shortcuts `K`, Language `L`, Theme `T` |
| Text dialog | `Alt+F` opens the font list, `Alt+S` jumps to the size |
