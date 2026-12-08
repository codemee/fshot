import sys

import pytest

if sys.platform != "win32":
    pytest.skip("the CCD display API is Windows-only", allow_module_level=True)

from fshot import virtual_display_power as power


def test_connect_and_disconnect_target_only_the_mtt_display(monkeypatch):
    calls = []
    monkeypatch.setattr(power.ccd, "set_connected", lambda marker, on: calls.append(("connect", marker, on)))
    monkeypatch.setattr(power.ccd, "disconnect_keep_layout", lambda marker: calls.append(("disconnect", marker)))
    assert power.set_connected(True) == power.OK
    assert power.set_connected(False) == power.OK
    assert calls == [("connect", "MTT1337", True), ("disconnect", "MTT1337")]


def test_missing_display_is_reported_not_raised(monkeypatch):
    def missing(*args):
        raise LookupError("none")

    monkeypatch.setattr(power.ccd, "set_connected", missing)
    assert power.set_connected(True) == power.NO_DEVICE


def test_windows_rejection_propagates(monkeypatch):
    def rejected(*args):
        raise OSError(87, "SetDisplayConfig failed (87)")

    monkeypatch.setattr(power.ccd, "disconnect_keep_layout", rejected)
    with pytest.raises(OSError):
        power.set_connected(False)
