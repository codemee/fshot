from pathlib import Path
import os
import sys
import tomllib

from PyInstaller.utils.hooks import copy_metadata


ROOT = Path.cwd()
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
GENERATED = ROOT / "build" / "package-assets"

hidden_imports = []
if sys.platform == "win32":
    hidden_imports.append("comtypes.gen.UIAutomationClient")
elif sys.platform == "darwin":
    hidden_imports.extend(["AppKit", "ApplicationServices", "Quartz", "ScreenCaptureKit", "CoreMedia", "libdispatch"])

analysis = Analysis(
    [str(ROOT / "src" / "fshot" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=copy_metadata("fshot") + [(str(ROOT / "LICENSE"), ".")],
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(analysis.pure)

if sys.platform == "win32":
    executable = EXE(
        pyz,
        analysis.scripts,
        analysis.binaries if os.environ.get("FSHOT_WINDOWS_LAYOUT") == "onefile" else [],
        analysis.datas if os.environ.get("FSHOT_WINDOWS_LAYOUT") == "onefile" else [],
        [],
        exclude_binaries=os.environ.get("FSHOT_WINDOWS_LAYOUT") != "onefile",
        name="FShot",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        icon=str(GENERATED / "fshot.ico"),
        version=str(GENERATED / "windows-version.txt"),
    )
    if os.environ.get("FSHOT_WINDOWS_LAYOUT") != "onefile":
        collected = COLLECT(executable, analysis.binaries, analysis.datas,
                            strip=False, upx=False, name="FShot")
elif sys.platform == "darwin":
    executable = EXE(
        pyz,
        analysis.scripts,
        [],
        exclude_binaries=True,
        name="FShot",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
    )
    # PyInstaller rewrites the executable's SDK to Python's (e.g. 14.2/15.0), which
    # makes macOS 26 draw the old small traffic lights. Restore the bootloader's SDK.
    from PyInstaller.utils import osx as osxutils
    bootloader_sdk = osxutils.get_macos_sdk_version(executable._bootloader_file("run", ""))
    if bootloader_sdk >= (26, 0, 0):
        osxutils.set_macos_sdk_version(executable.name, *bootloader_sdk)
        osxutils.sign_binary(executable.name, executable.codesign_identity, executable.entitlements_file)
    collected = COLLECT(
        executable,
        analysis.binaries,
        analysis.datas,
        strip=False,
        upx=False,
        name="FShot",
    )
    app = BUNDLE(
        collected,
        name="FShot.app",
        icon=str(GENERATED / "fshot.icns"),
        bundle_identifier="com.codemee.fshot",
        info_plist={
            "CFBundleDisplayName": "FShot",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "LSApplicationCategoryType": "public.app-category.utilities",
            "NSHighResolutionCapable": True,
            "NSScreenCaptureUsageDescription": "FShot captures windows and virtual displays for screenshots.",
        },
    )
else:
    raise SystemExit("Desktop packaging currently supports Windows and macOS only")
