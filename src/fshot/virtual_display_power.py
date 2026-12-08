"""Connect or disconnect the Windows virtual display without administrator rights.

The driver device stays installed and enabled; only the display path is added to or
removed from the desktop topology through the CCD API (see ``fshot.ccd``), so no UAC
prompt, PowerShell or extra module is needed after the one-time driver setup.
"""
from __future__ import annotations

from fshot import ccd

# Hardware ID reported by the MikeTheTech Virtual Display Driver ("VDD by MTT").
VDD_HARDWARE_ID = "MTT1337"

OK, NO_DEVICE = "ok", "no_device"


def set_connected(connected: bool) -> str:
    """Return OK or NO_DEVICE; raise OSError when Windows rejects the change."""
    try:
        if connected:
            ccd.set_connected(VDD_HARDWARE_ID, True)
        else:
            ccd.disconnect_keep_layout(VDD_HARDWARE_ID)
    except LookupError:
        return NO_DEVICE
    return OK
