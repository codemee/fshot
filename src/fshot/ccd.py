"""Experimental: connect/disconnect a display with the Windows CCD API from plain Python (ctypes).

Equivalent of Disable-Display / Enable-Display from the DisplayConfig PowerShell module,
without starting PowerShell. No administrator rights are required.
"""
from __future__ import annotations

import ctypes
import struct
from ctypes import wintypes

QDC_ALL_PATHS = 0x1
QDC_ONLY_ACTIVE_PATHS = 0x2

SDC_TOPOLOGY_SUPPLIED = 0x10
SDC_USE_SUPPLIED_DISPLAY_CONFIG = 0x20
SDC_APPLY = 0x80
SDC_SAVE_TO_DATABASE = 0x200
SDC_ALLOW_CHANGES = 0x400
SDC_ALLOW_PATH_ORDER_CHANGES = 0x2000

DISPLAYCONFIG_PATH_ACTIVE = 0x1
DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME = 2
INVALID_IDX = 0xFFFFFFFF
ERROR_INSUFFICIENT_BUFFER = 122


class LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class RATIONAL(ctypes.Structure):
    _fields_ = [("Numerator", wintypes.UINT), ("Denominator", wintypes.UINT)]


class PATH_SOURCE_INFO(ctypes.Structure):
    _fields_ = [("adapterId", LUID), ("id", wintypes.UINT), ("modeInfoIdx", wintypes.UINT),
                ("statusFlags", wintypes.UINT)]


class PATH_TARGET_INFO(ctypes.Structure):
    _fields_ = [("adapterId", LUID), ("id", wintypes.UINT), ("modeInfoIdx", wintypes.UINT),
                ("outputTechnology", wintypes.UINT), ("rotation", wintypes.UINT),
                ("scaling", wintypes.UINT), ("refreshRate", RATIONAL),
                ("scanLineOrdering", wintypes.UINT), ("targetAvailable", wintypes.BOOL),
                ("statusFlags", wintypes.UINT)]


class PATH_INFO(ctypes.Structure):
    _fields_ = [("sourceInfo", PATH_SOURCE_INFO), ("targetInfo", PATH_TARGET_INFO),
                ("flags", wintypes.UINT)]


class MODE_INFO(ctypes.Structure):
    # The union is at most 48 bytes (target mode); keep it opaque since modes are only copied.
    _fields_ = [("infoType", wintypes.UINT), ("id", wintypes.UINT), ("adapterId", LUID),
                ("payload", ctypes.c_ubyte * 48)]


class DEVICE_INFO_HEADER(ctypes.Structure):
    _fields_ = [("type", wintypes.UINT), ("size", wintypes.UINT), ("adapterId", LUID),
                ("id", wintypes.UINT)]


class TARGET_DEVICE_NAME(ctypes.Structure):
    _fields_ = [("header", DEVICE_INFO_HEADER), ("flags", wintypes.UINT),
                ("outputTechnology", wintypes.UINT), ("edidManufactureId", wintypes.WORD),
                ("edidProductCodeId", wintypes.WORD), ("connectorInstance", wintypes.UINT),
                ("monitorFriendlyDeviceName", wintypes.WCHAR * 64),
                ("monitorDevicePath", wintypes.WCHAR * 128)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)


def _check(code: int, what: str) -> None:
    if code:
        raise OSError(code, f"{what} failed ({code})")


def query(flags: int) -> tuple[list[PATH_INFO], list[MODE_INFO]]:
    for _ in range(5):
        n_paths, n_modes = wintypes.UINT(), wintypes.UINT()
        _check(_user32.GetDisplayConfigBufferSizes(flags, ctypes.byref(n_paths), ctypes.byref(n_modes)),
               "GetDisplayConfigBufferSizes")
        paths = (PATH_INFO * n_paths.value)()
        modes = (MODE_INFO * n_modes.value)()
        code = _user32.QueryDisplayConfig(flags, ctypes.byref(n_paths), paths, ctypes.byref(n_modes), modes, None)
        if code == ERROR_INSUFFICIENT_BUFFER:
            continue
        _check(code, "QueryDisplayConfig")
        return list(paths[:n_paths.value]), list(modes[:n_modes.value])
    raise OSError("Display configuration kept changing")


def target_device_path(path: PATH_INFO) -> str:
    info = TARGET_DEVICE_NAME()
    info.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME
    info.header.size = ctypes.sizeof(info)
    info.header.adapterId = path.targetInfo.adapterId
    info.header.id = path.targetInfo.id
    _check(_user32.DisplayConfigGetDeviceInfo(ctypes.byref(info)), "DisplayConfigGetDeviceInfo")
    return info.monitorDevicePath




QDC_VIRTUAL_MODE_AWARE = 0x10
SDC_VIRTUAL_MODE_AWARE = 0x8000


def _source_mode_index(path: PATH_INFO) -> int:
    """Virtual-mode-aware paths pack cloneGroupId (low 16 bits) and sourceModeInfoIdx (high 16 bits)."""
    return path.sourceInfo.modeInfoIdx >> 16


def _source_position(path: PATH_INFO, modes: list[MODE_INFO]) -> tuple[int, int] | None:
    index = _source_mode_index(path)
    if index == 0xFFFF or index >= len(modes):
        return None
    x, y = struct.unpack_from("<ii", bytes(modes[index].payload), 12)  # DISPLAYCONFIG_SOURCE_MODE.position
    return x, y


def disconnect_keep_layout(marker: str) -> bool:
    """Remove the monitor from the desktop while passing the other monitors' modes unchanged.

    Unlike a topology-only change, this keeps every remaining monitor's position and
    primary status, so the desktop does not get rearranged while the monitor is away.
    """
    paths, modes = query(QDC_ONLY_ACTIVE_PATHS | QDC_VIRTUAL_MODE_AWARE)
    kept = [p for p in paths if not _matches(p, marker)]
    if len(kept) == len(paths):
        return False
    remap: dict[int, int] = {}
    new_modes: list[MODE_INFO] = []

    def keep(old: int) -> int:
        if old >= len(modes):
            return old
        if old not in remap:
            remap[old] = len(new_modes)
            new_modes.append(modes[old])
        return remap[old]

    for path in kept:
        source = path.sourceInfo.modeInfoIdx
        if source >> 16 != 0xFFFF:
            path.sourceInfo.modeInfoIdx = (keep(source >> 16) << 16) | (source & 0xFFFF)
        target = path.targetInfo.modeInfoIdx
        if target & 0xFFFF != 0xFFFF:
            target = (target & 0xFFFF0000) | keep(target & 0xFFFF)
        if target >> 16 != 0xFFFF:
            target = (keep(target >> 16) << 16) | (target & 0xFFFF)
        path.targetInfo.modeInfoIdx = target
    flags = (SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_APPLY | SDC_ALLOW_CHANGES
             | SDC_SAVE_TO_DATABASE | SDC_VIRTUAL_MODE_AWARE)
    path_array = (PATH_INFO * len(kept))(*kept)
    mode_array = (MODE_INFO * len(new_modes))(*new_modes)
    _check(_user32.SetDisplayConfig(len(kept), path_array, len(new_modes), mode_array, flags), "SetDisplayConfig")
    return True


def set_connected(marker: str, connected: bool) -> bool:
    """Connect/disconnect the monitor whose device path contains *marker*.

    Mirrors DisplayConfig's Enable/Disable-Display: supply the topology only, invalidate
    mode indexes, and let Windows restore its remembered modes and positions.
    Returns False when nothing needed to change.
    """
    paths, modes = query(QDC_ALL_PATHS | QDC_VIRTUAL_MODE_AWARE)
    # One path per available monitor; prefer its active path.
    chosen: dict[tuple[int, int, int], int] = {}
    for i, path in enumerate(paths):
        if not path.targetInfo.targetAvailable:
            continue
        key = (path.targetInfo.adapterId.LowPart, path.targetInfo.adapterId.HighPart, path.targetInfo.id)
        if key not in chosen or (path.flags & DISPLAYCONFIG_PATH_ACTIVE
                                 and not paths[chosen[key]].flags & DISPLAYCONFIG_PATH_ACTIVE):
            chosen[key] = i
    indexes = sorted(chosen.values())
    target = [i for i in indexes if _matches(paths[i], marker)]
    if not target:
        raise LookupError(f"No available display matches {marker!r}")
    if bool(paths[target[0]].flags & DISPLAYCONFIG_PATH_ACTIVE) == connected:
        return False

    group_by_position: dict[tuple[int, int] | None, int] = {}
    next_group = 0
    source_ids: dict[tuple[int, int], int] = {}
    for i in indexes:
        path = paths[i]
        path.targetInfo.modeInfoIdx = INVALID_IDX
        if path.flags & DISPLAYCONFIG_PATH_ACTIVE:
            if i == target[0] and not connected:
                path.sourceInfo.modeInfoIdx = INVALID_IDX
                path.flags &= ~DISPLAYCONFIG_PATH_ACTIVE
            else:
                position = _source_position(path, modes)
                if position not in group_by_position or position is None:
                    group_by_position[position] = next_group
                    next_group += 1
                path.sourceInfo.modeInfoIdx = (0xFFFF << 16) | group_by_position[position]
        elif i == target[0] and connected:
            path.sourceInfo.modeInfoIdx = (0xFFFF << 16) | next_group
            next_group += 1
            path.flags |= DISPLAYCONFIG_PATH_ACTIVE
        if path.flags & DISPLAYCONFIG_PATH_ACTIVE:
            adapter = (path.sourceInfo.adapterId.LowPart, path.sourceInfo.adapterId.HighPart)
            path.sourceInfo.id = source_ids.get(adapter, 0)
            source_ids[adapter] = path.sourceInfo.id + 1

    flags = SDC_TOPOLOGY_SUPPLIED | SDC_APPLY | SDC_ALLOW_PATH_ORDER_CHANGES | SDC_VIRTUAL_MODE_AWARE
    path_array = (PATH_INFO * len(paths))(*paths)
    _check(_user32.SetDisplayConfig(len(paths), path_array, 0, None, flags), "SetDisplayConfig")
    return True


def is_active(marker: str) -> bool:
    return any(_matches(p, marker) for p in query(QDC_ONLY_ACTIVE_PATHS)[0])


def _matches(path: PATH_INFO, marker: str) -> bool:
    try:
        return marker.casefold() in target_device_path(path).casefold()
    except OSError:
        return False
