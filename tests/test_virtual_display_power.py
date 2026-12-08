import subprocess

import pytest

from fshot import virtual_display_power as power


def _fake_run(code, calls):
    def run(script, timeout):
        calls.append(script)
        return subprocess.CompletedProcess([], code, "", "boom")
    return run


@pytest.mark.parametrize("connected, action", [(True, "connect"), (False, "disconnect")])
def test_script_targets_only_the_mtt_display(monkeypatch, connected, action):
    calls = []
    monkeypatch.setattr(power, "_run", _fake_run(0, calls))
    assert power.set_connected(connected) == power.OK
    assert f"'{action}'" in calls[0]
    assert power.VDD_HARDWARE_ID in calls[0]
    assert "__" not in calls[0]


@pytest.mark.parametrize("code, expected", [(2, power.NO_MODULE), (3, power.NO_DEVICE)])
def test_known_exit_codes_are_reported_not_raised(monkeypatch, code, expected):
    monkeypatch.setattr(power, "_run", _fake_run(code, []))
    assert power.set_connected(True) == expected


def test_unexpected_failure_raises_with_stderr(monkeypatch):
    monkeypatch.setattr(power, "_run", _fake_run(1, []))
    with pytest.raises(RuntimeError, match="boom"):
        power.set_connected(False)


def test_install_failure_raises(monkeypatch):
    monkeypatch.setattr(power, "_run", _fake_run(1, []))
    with pytest.raises(RuntimeError, match="boom"):
        power.install_module()
