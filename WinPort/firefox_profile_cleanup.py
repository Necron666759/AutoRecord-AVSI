"""Safe cleanup of AutoRecord's disposable Firefox profiles.

This module is deliberately importable on non-Windows platforms so its
filesystem decisions and WinAPI boundary can be unit-tested with mocks.
"""
from __future__ import annotations

import ctypes
import shutil
import tempfile
import time
from pathlib import Path
from typing import Callable


def _windows_profile_lock_is_held(profile_dir: Path) -> bool | None:
    """True if Firefox holds parent.lock, False if free, None if uncertain."""
    lock_file = profile_dir / "parent.lock"
    if not lock_file.exists():
        return False
    if lock_file.is_symlink() or not lock_file.is_file():
        return None

    class OVERLAPPED(ctypes.Structure):
        _fields_ = [
            ("Internal", ctypes.c_void_p),
            ("InternalHigh", ctypes.c_void_p),
            ("Offset", ctypes.c_uint32),
            ("OffsetHigh", ctypes.c_uint32),
            ("hEvent", ctypes.c_void_p),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = [
        ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
    ]
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.LockFileEx.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(OVERLAPPED),
    ]
    kernel32.LockFileEx.restype = ctypes.c_int
    kernel32.UnlockFileEx.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.c_uint32, ctypes.POINTER(OVERLAPPED),
    ]
    kernel32.UnlockFileEx.restype = ctypes.c_int
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_int

    handle = kernel32.CreateFileW(
        str(lock_file), 0x80000000, 0x00000007, None, 3, 0x00000080, None
    )
    invalid_handle = ctypes.c_void_p(-1).value
    if handle in (None, invalid_handle):
        error = ctypes.get_last_error()
        return True if error == 32 else None

    overlapped = OVERLAPPED()
    try:
        if not kernel32.LockFileEx(handle, 0x00000003, 0, 1, 0,
                                   ctypes.byref(overlapped)):
            error = ctypes.get_last_error()
            return True if error == 33 else None
        kernel32.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(overlapped))
        return False
    finally:
        kernel32.CloseHandle(handle)


def _autorecord_profile_is_running(profile_dir: Path) -> bool | None:
    """Fail safe: uncertainty must never authorize deleting a profile."""
    try:
        return _windows_profile_lock_is_held(profile_dir)
    except (OSError, AttributeError, ctypes.ArgumentError):
        return None


def cleanup_autorecord_firefox_profiles(
    pid_is_alive: Callable[[int], bool],
) -> None:
    """Remove only orphaned AutoRecord temp profiles; never the persistent cache."""
    cutoff = time.time() - 24 * 60 * 60
    temp_root = Path(tempfile.gettempdir())
    for stale_dir in temp_root.glob("auto_record_suno_profile_*"):
        try:
            if not stale_dir.is_dir() or stale_dir.is_symlink():
                continue

            owner_file = stale_dir / ".autorecord-owner"
            if owner_file.is_file():
                try:
                    owner_pid = int(owner_file.read_text(encoding="ascii").strip())
                except (OSError, ValueError):
                    continue
                if pid_is_alive(owner_pid):
                    continue
            elif stale_dir.stat().st_mtime > cutoff:
                continue

            profile_dir = stale_dir / "profile"
            if not profile_dir.is_dir():
                shutil.rmtree(stale_dir)
                print(f"Удалён осиротевший временный профиль Firefox: {stale_dir}")
                continue

            if _autorecord_profile_is_running(profile_dir) is not False:
                continue

            shutil.rmtree(stale_dir)
            print(f"Удалён осиротевший временный профиль Firefox: {stale_dir}")
        except FileNotFoundError:
            continue
        except OSError as exc:
            print(f"WARNING: не удалось удалить временный профиль {stale_dir}: {exc}")
