# Development Guide

[繁體中文](development.md) | [English](development.en.md) · [Back to README](../README.en.md)

This guide covers development setup, testing, and documentation maintenance. See the [README](../README.en.md) for stable installation and everyday use.

## Run from source

Use uv from the repository root:

```powershell
uv sync
uv run fshot
```

To install the latest development version from GitHub's `main` branch:

```powershell
uv tool install --force "fshot @ git+https://github.com/codemee/fshot.git@main"
```

## Tests

```powershell
uv run pytest -q tests/test_startup_packaging.py
```

This example targets packaging changes. Run tests relevant to the change locally, then reopen the app for manual verification. Windows and macOS CI each run the complete `uv run pytest -q` suite; a routine release does not require another local full-suite or `compileall` run. Full local testing remains useful for broad refactoring or debugging.

Native macOS title-bar tests require the Cocoa backend with access to a desktop; the default offscreen run skips them. Run from a macOS terminal:

```sh
QT_QPA_PLATFORM=cocoa uv run pytest -q tests/test_macos_titlebar.py tests/test_main_window.py tests/test_zoom_tools.py
```

Run startup benchmarks only when startup or packaging changes. The build script already performs packaged version and GUI checks; do not repeat them manually for every release.

## Documentation icons

```powershell
uv run python scripts/export_toolbar_icons.py
```

The exporter uses the application's renderer to generate 31 light and 31 dark icons:

- `docs/images/toolbar/`: light assets, also used as fallbacks.
- `docs/images/toolbar/dark/`: dark assets.

README pictures use `<picture>` and `prefers-color-scheme` to select a version. Viewers without theme switching display an `<img>` fallback with an opaque light background to preserve contrast. Check both themes, fallback images, and README references when changing icons.

## Windows preview benchmark

```powershell
uv run python scripts/benchmark_windows_preview.py
```

Compare the local DXGI and MSS preview paths. Speed depends on the system and display driver. See the [Virtual Screen Capture Guide](virtual-screen.en.md) for setup and operation.

## Technical documentation

- [Architecture](architecture.en.md): modules and data flow.
- [Cross-Platform Notes](cross-platform.en.md): platform differences, permissions, and manual acceptance.
- [Known Qt pitfalls](qt-pitfalls.en.md): causes and countermeasures for the macOS cursor crash, CJK font stall, and hidden fonts.
- [Desktop Packaging](packaging.en.md): local builds and GitHub Release workflows.
- [PRD](../PRD.en.md): original product requirements.
- [uv-tool-updater design draft](uv-tool-updater-spec.md) (Traditional Chinese): updater design and integration status.
- [macOS virtual-screen implementation history](macos-virtual-screen.md) (Traditional Chinese): development stages and acceptance records.
