"""Connect or disconnect the Windows virtual display without administrator rights.

The driver device stays installed and enabled; only the display path is added to or
removed from the desktop topology through the DisplayConfig PowerShell module
(CCD API), so no UAC prompt is needed after the one-time driver setup.
"""
from __future__ import annotations

import shutil
import subprocess

# Hardware ID reported by the MikeTheTech Virtual Display Driver ("VDD by MTT").
VDD_HARDWARE_ID = "MTT1337"

OK, NO_MODULE, NO_DEVICE = "ok", "no_module", "no_device"
_EXIT_NO_MODULE, _EXIT_NO_DEVICE = 2, 3

_SET_SCRIPT = r"""$ErrorActionPreference = 'Stop'
if (-not (Get-Module -ListAvailable DisplayConfig)) { exit 2 }
Import-Module DisplayConfig
$target = Get-DisplayInfo | Where-Object { $_.DevicePath -match '__HARDWARE_ID__' } | Select-Object -First 1
if (-not $target) { exit 3 }
if ('__ACTION__' -eq 'connect') {
    if (-not $target.Active) { Enable-Display -DisplayId $target.DisplayId }
} elseif ($target.Active) {
    Disable-Display -DisplayId $target.DisplayId
}
"""

_INSTALL_SCRIPT = (
    "$ErrorActionPreference = 'Stop'; "
    "Install-Module DisplayConfig -Scope CurrentUser -Force -AcceptLicense"
)


def _shell() -> str:
    # pwsh is preferred when present; both editions are supported by DisplayConfig.
    return shutil.which("pwsh") or "powershell.exe"


def _run(script: str, timeout: float) -> subprocess.CompletedProcess:
    return subprocess.run(
        [_shell(), "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True, timeout=timeout,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def module_available() -> bool:
    result = _run("if (Get-Module -ListAvailable DisplayConfig) { exit 0 } else { exit 2 }", 30)
    return result.returncode == 0


def install_module() -> None:
    """Install DisplayConfig for the current user only; run after the user agrees."""
    result = _run(_INSTALL_SCRIPT, 180)
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout).strip() or "Unable to install DisplayConfig.")


def set_connected(connected: bool, timeout: float = 30) -> str:
    """Return OK, NO_MODULE or NO_DEVICE; raise RuntimeError for other failures."""
    script = (_SET_SCRIPT
              .replace("__HARDWARE_ID__", VDD_HARDWARE_ID)
              .replace("__ACTION__", "connect" if connected else "disconnect"))
    result = _run(script, timeout)
    if result.returncode == 0:
        return OK
    if result.returncode == _EXIT_NO_MODULE:
        return NO_MODULE
    if result.returncode == _EXIT_NO_DEVICE:
        return NO_DEVICE
    raise RuntimeError((result.stderr or result.stdout).strip() or "Unable to change the virtual display connection.")
