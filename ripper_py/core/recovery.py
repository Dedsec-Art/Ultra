"""Fail-closed owner identity checks for crash-recovery journals.

PIDs are reusable.  A journal therefore identifies its owner by both PID and
the operating system's process creation token.  Every public helper in this
module follows the core "never throw" contract.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable


_STILL_ACTIVE = 259
_ERROR_INVALID_PARAMETER = 87
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _query_windows_process(pid: int) -> tuple[bool | None, str | None]:
    """Return (is_live, creation_token) for a Windows PID, fail-closed."""
    handle = None
    try:
        import ctypes
        from ctypes import wintypes

        class _FILETIME(ctypes.Structure):
            _fields_ = [("dwLowDateTime", wintypes.DWORD),
                        ("dwHighDateTime", wintypes.DWORD)]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        open_process = kernel32.OpenProcess
        open_process.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        open_process.restype = wintypes.HANDLE
        get_exit_code = kernel32.GetExitCodeProcess
        get_exit_code.argtypes = [wintypes.HANDLE,
                                  ctypes.POINTER(wintypes.DWORD)]
        get_exit_code.restype = wintypes.BOOL
        get_process_times = kernel32.GetProcessTimes
        get_process_times.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(_FILETIME), ctypes.POINTER(_FILETIME),
            ctypes.POINTER(_FILETIME), ctypes.POINTER(_FILETIME),
        ]
        get_process_times.restype = wintypes.BOOL
        close_handle = kernel32.CloseHandle
        close_handle.argtypes = [wintypes.HANDLE]
        close_handle.restype = wintypes.BOOL

        handle = open_process(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            # Only this error proves that the PID does not exist. Access denied
            # and all other errors remain unknown, so recovery stays blocked.
            if ctypes.get_last_error() == _ERROR_INVALID_PARAMETER:
                return False, None
            return None, None

        exit_code = wintypes.DWORD(0)
        if not get_exit_code(handle, ctypes.byref(exit_code)):
            return None, None
        if int(exit_code.value) != _STILL_ACTIVE:
            return False, None

        created = _FILETIME()
        exited = _FILETIME()
        kernel = _FILETIME()
        user = _FILETIME()
        if not get_process_times(handle, ctypes.byref(created),
                                 ctypes.byref(exited), ctypes.byref(kernel),
                                 ctypes.byref(user)):
            return None, None
        # FILETIME is an OS-provided 100 ns creation timestamp. Keep it as an
        # integer string; no lossy datetime conversion is involved.
        value = ((int(created.dwHighDateTime) << 32)
                 | int(created.dwLowDateTime))
        if value <= 0:
            return None, None

        # Close the small race where the process exits while times are read.
        if (not get_exit_code(handle, ctypes.byref(exit_code))
                or int(exit_code.value) != _STILL_ACTIVE):
            return False, None
        return True, f"win:{value}"
    except Exception:
        return None, None
    finally:
        if handle:
            try:
                close_handle(handle)
            except Exception:
                pass


def _query_posix_process(pid: int) -> tuple[bool | None, str | None]:
    """Best-effort equivalent used by tests and non-Windows development."""
    try:
        stat_path = Path("/proc") / str(pid) / "stat"
        try:
            raw = stat_path.read_text(encoding="ascii", errors="strict")
        except FileNotFoundError:
            return False, None
        except Exception:
            raw = ""

        if raw:
            # comm (field 2) may itself contain spaces or parentheses. Fields
            # after its final ')' start with state (field 3); starttime is 22.
            end = raw.rfind(")")
            fields = raw[end + 2:].split() if end >= 0 else []
            if len(fields) > 19:
                start_ticks = int(fields[19])
                boot_id = ""
                try:
                    boot_id = Path(
                        "/proc/sys/kernel/random/boot_id").read_text(
                            encoding="ascii").strip()
                except Exception:
                    pass
                if start_ticks > 0:
                    return True, f"posix:{boot_id}:{start_ticks}"

        # Platforms without /proc can prove liveness, but cannot safely create
        # an identity token. Callers will consequently return "unknown".
        try:
            os.kill(pid, 0)
            return True, None
        except ProcessLookupError:
            return False, None
        except PermissionError:
            return True, None
        except Exception:
            return None, None
    except Exception:
        return None, None


def _query_process_identity(pid: int) -> tuple[bool | None, str | None]:
    """Internal OS dispatcher. Never raises."""
    try:
        pid = int(pid)
        if pid <= 0:
            return None, None
        if os.name == "nt":
            return _query_windows_process(pid)
        return _query_posix_process(pid)
    except Exception:
        return None, None


def current_process_start_token() -> str | None:
    """Return the current process' stable creation token, or None."""
    try:
        live, token = _query_process_identity(os.getpid())
        return str(token) if live is True and token else None
    except Exception:
        return None


def journal_owner_state(
        journal,
        query: Callable[[int], tuple[bool | None, str | None]] | None = None,
) -> bool | None:
    """Determine whether a journal still belongs to its original process.

    ``True`` means that PID *and* creation token match. ``False`` means the PID
    is dead or has been reused. ``None`` means that identity cannot be proven;
    callers must not mutate recovery data in that case.
    """
    try:
        if not isinstance(journal, dict):
            return None
        pid = int(journal.get("owner_pid", 0))
        expected = journal.get("owner_process_start")
        if pid <= 0 or not isinstance(expected, str) or not expected.strip():
            return None
        checker = query or _query_process_identity
        live, actual = checker(pid)
        if live is False:
            return False
        if live is not True or not isinstance(actual, str) or not actual:
            return None
        return actual == expected
    except Exception:
        return None
