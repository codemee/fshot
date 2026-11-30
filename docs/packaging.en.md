# Desktop Packaging

[繁體中文](packaging.md) | [English](packaging.en.md) · [Development Guide](development.en.md)

FShot uses PyInstaller for desktop packages. Builds must run on the target operating system.

The installed `fshot` command uses a console entry point (`project.scripts`) so it inherits the invoking terminal. Desktop packages use PyInstaller's windowed launcher.

## Local build

```powershell
uv sync
uv run python scripts/build_app.py
```

Windows produces `dist/FShot-<version>-windows-x64.zip`. Apple Silicon macOS produces `dist/FShot-<version>-macos-arm64.dmg` containing `FShot.app` and an Applications shortcut. Intel macOS is not supported.

Generated icons and Windows version resources live under `build/package-assets` and are not source files. The PyInstaller spec copies FShot package metadata so the frozen application title and update checker retain the installed version.

## GitHub Actions

Publishing a GitHub Release automatically builds Windows x64 and macOS arm64 packages, attaches them to that release, and uploads `SHA256SUMS.txt`. **Package desktop apps** can also be run manually: **ref** selects the source commit, while the optional **release_tag** selects an existing GitHub Release that receives the files. Enable **attach_to_release** only when that release exists; if **release_tag** is omitted, it defaults to **ref**.

The workflow does not use Authenticode, Apple Developer ID, or notarization credentials. See the platform installation guides for the resulting SmartScreen and Gatekeeper experience.

The source ref is resolved once to an immutable commit SHA for both platform builds. After both full test suites, packaging checks, and release attachment succeed, source metadata triggers **Publish to PyPI** via `workflow_run`. It checks the `v<version>` tag and publishes from the same SHA. Do not dispatch PyPI separately. Failed, cancelled, and build-only runs do not publish. Manual runs with **attach_to_release** enabled also continue to PyPI; use matching version tags for **ref** and **release_tag**. Reruns skip existing PyPI files. Merge workflow changes into the default branch before using this process for subsequent releases.

Both Windows and macOS builds run `--version` and the Qt GUI `--self-test` from a temporary working directory before packaging. These checks use isolated settings and no global hotkeys; failures stop packaging. Local development uses relevant tests and manual verification rather than routinely repeating full CI suites.

The Windows ZIP contains `FShot/FShot.exe`, `FShot/_internal/`, and `FShot/LICENSE`; retain the entire folder. The build checks the version entry and packaged Qt GUI. Use `uv run python scripts/build_app.py --windows-layout onefile` only to create an instrumented comparison baseline. See [startup measurements](startup-performance.en.md).

The size of the macOS traffic-light buttons depends on the SDK of the final executable. PyInstaller rewrites it to Python's SDK (14.2/15.0 for uv Python), so macOS 26 draws the old small buttons. After the EXE step, `packaging/fshot.spec` restores the bootloader's SDK when it is ≥ 26 and re-signs the binary; Tk is excluded to keep this safe. Verify with `xcrun vtool -show-build dist/FShot.app/Contents/MacOS/FShot` (expect sdk 26.x). Recheck when upgrading PyInstaller.
