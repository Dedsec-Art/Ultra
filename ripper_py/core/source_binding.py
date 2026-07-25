"""Strict, read-only binding helpers for local optical-disc sources.

The public helpers deliberately fail closed and never raise. Folder tokens do
not read media payload streams; ISO tokens hash the complete container because
bounded samples cannot prove that a queued image is still byte-identical.
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
import threading
from pathlib import Path


_LOCAL_ROOT_RE = re.compile(r"^[A-Za-z]:[\\/]")
_MAX_PATH_CHARS = 32_767
_MAX_BIND_FILES = 10_000
_MAX_PLAYLIST_FILE = 2 * 1024 * 1024
_MAX_MENU_JAR_FILE = 128 * 1024 * 1024
_MAX_MENU_BDJO_FILE = 4 * 1024 * 1024
_MAX_DVD_CONTROL_FILE = 32 * 1024 * 1024
_MAX_MENU_ENTRIES = 10_000
_MAX_MENU_DEPTH = 16
_MAX_TOTAL_BYTES = 256 * 1024 * 1024
_ISO_HASH_CHUNK = 4 * 1024 * 1024
_FILE_ATTRIBUTE_REPARSE_POINT = 0x400
_ISO_LEASE_CAPABILITY = object()


def _stat_identity(info) -> tuple:
    return (int(info.st_dev), int(info.st_ino), int(info.st_mode),
            int(info.st_size), int(info.st_mtime_ns))


def _is_reparse(info) -> bool:
    try:
        return bool(int(getattr(info, "st_file_attributes", 0))
                    & _FILE_ATTRIBUTE_REPARSE_POINT)
    except Exception:
        return True


def _cancel_requested(callback) -> bool:
    """Treat a failing or malformed cancellation callback as cancellation."""
    try:
        if callback is None:
            return False
        return True if not callable(callback) else bool(callback())
    except Exception:
        return True


def _emit_iso_progress(callback, done, total, phase) -> None:
    """Publish one best-effort ISO read observation; never affects binding.

    Progress is deliberately observational.  A broken UI callback (including
    one raising ``BaseException``) must neither weaken nor abort the source
    proof.
    """
    try:
        if callable(callback):
            callback(int(done), int(total), str(phase or "iso_hash"))
    except BaseException:
        pass


def _iso_token_from_digest(resolved, opened, payload_digest) -> str | None:
    """Build the canonical v4 token from one already sealed full read."""
    try:
        path_bytes = os.path.normcase(
            os.path.normpath(str(resolved))).encode("utf-8", "strict")
        digest = hashlib.sha256()
        digest.update(b"ultra-iso-source-v4\0")
        digest.update(len(path_bytes).to_bytes(4, "big"))
        digest.update(path_bytes)
        for number in (
                int(opened.st_dev), int(opened.st_ino),
                int(opened.st_size), int(opened.st_mtime_ns)):
            if number < 0:
                return None
            digest.update(number.to_bytes(16, "big", signed=False))
        digest.update(payload_digest.digest())
        return "iso4:" + digest.hexdigest()
    except Exception:
        return None


def _open_windows_read_lease(path):
    """Open a Windows read lease and retain the exact failure class.

    ``unsupported`` is the only class for which callers may safely use the
    legacy before/after hash fallback.  Sharing/access failures are kept
    distinct so an ISO that is actively writable is never silently downgraded
    to the weaker fallback.
    """
    if os.name != "nt":
        return None, "unsupported"
    raw_handle = None
    try:
        import ctypes
        import msvcrt
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_file = kernel32.CreateFileW
        create_file.argtypes = (
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
            wintypes.HANDLE)
        create_file.restype = wintypes.HANDLE
        close_handle = kernel32.CloseHandle
        close_handle.argtypes = (wintypes.HANDLE,)
        close_handle.restype = wintypes.BOOL

        normalized = os.path.normpath(str(path))
        extended = (
            normalized if normalized.startswith("\\\\?\\")
            else "\\\\?\\" + normalized)
        raw_handle = create_file(
            extended,
            0x80000000,       # GENERIC_READ
            0x00000001,       # FILE_SHARE_READ only
            None,
            3,                # OPEN_EXISTING
            0x08000080,       # FILE_FLAG_SEQUENTIAL_SCAN | NORMAL
            None)
        invalid = ctypes.c_void_p(-1).value
        handle_value = (
            int(raw_handle) if isinstance(raw_handle, int)
            else int(getattr(raw_handle, "value", 0) or 0))
        if not handle_value or handle_value == invalid:
            error = int(ctypes.get_last_error() or 0)
            if error == 32:  # ERROR_SHARING_VIOLATION
                return None, "sharing_conflict"
            if error in (1, 50, 87, 120):
                # INVALID_FUNCTION, NOT_SUPPORTED, INVALID_PARAMETER,
                # CALL_NOT_IMPLEMENTED: this filesystem/Windows layer cannot
                # provide the lease semantics, so the old double hash remains
                # the compatible proof.
                return None, "unsupported"
            return None, "access_error"
        try:
            fd = msvcrt.open_osfhandle(
                handle_value,
                os.O_RDONLY | int(getattr(os, "O_BINARY", 0)))
        except Exception:
            close_handle(raw_handle)
            return None, "lease_error"
        raw_handle = None  # CRT descriptor now owns the Windows handle.
        try:
            return os.fdopen(fd, "rb", buffering=0), "ok"
        except Exception:
            try:
                os.close(fd)
            except Exception:
                pass
            return None, "lease_error"
    except Exception:
        if raw_handle is not None:
            try:
                import ctypes
                ctypes.windll.kernel32.CloseHandle(raw_handle)
            except Exception:
                pass
        return None, "lease_error"


class _IsoSourceLease:
    """Process-local proof plus an open handle denying write/delete sharing."""

    __slots__ = (
        "_capability", "_path", "_token", "_identity", "_handle", "_guard")

    def __init__(self, capability, path, token, identity, handle):
        self._capability = capability
        self._path = str(path)
        self._token = str(token)
        self._identity = tuple(identity)
        self._handle = handle
        self._guard = threading.RLock()

    @property
    def token(self) -> str:
        try:
            with self._guard:
                if (self._capability is not _ISO_LEASE_CAPABILITY
                        or self._handle is None
                        or bool(getattr(self._handle, "closed", True))):
                    return ""
                return self._token
        except Exception:
            return ""

    @property
    def path(self) -> str:
        try:
            return self._path if self.token else ""
        except Exception:
            return ""

    def valid_for(self, value, token, *, is_cancelled=None) -> bool:
        """Prove that this exact live lease still owns the accepted source."""
        try:
            if _cancel_requested(is_cancelled):
                return False
            with self._guard:
                handle = self._handle
                if (self._capability is not _ISO_LEASE_CAPABILITY
                        or handle is None
                        or bool(getattr(handle, "closed", True))
                        or str(token or "") != self._token
                        or re.fullmatch(
                            r"iso4:[0-9a-f]{64}", self._token) is None):
                    return False
                if not isinstance(value, (str, os.PathLike)):
                    return False
                raw = os.fspath(value).strip()
                if (not raw or "\x00" in raw
                        or len(raw) > _MAX_PATH_CHARS
                        or not _LOCAL_ROOT_RE.match(raw)
                        or raw.startswith("\\\\")):
                    return False
                lexical = Path(raw)
                current = lexical.stat(follow_symlinks=False)
                if (_is_reparse(current)
                        or stat.S_ISLNK(current.st_mode)
                        or not stat.S_ISREG(current.st_mode)):
                    return False
                resolved = lexical.resolve(strict=True)
                if (os.path.normcase(os.path.normpath(str(resolved)))
                        != os.path.normcase(os.path.normpath(self._path))):
                    return False
                opened = os.fstat(handle.fileno())
                return (
                    self._identity == _stat_identity(opened)
                    and self._identity == _stat_identity(current)
                    and not _is_reparse(opened))
        except Exception:
            return False

    def close(self) -> None:
        """Release the mutation lock exactly once; never raises."""
        handle = None
        try:
            with self._guard:
                handle = self._handle
                self._handle = None
        except BaseException:
            handle = None
        if handle is not None:
            try:
                handle.close()
            except BaseException:
                pass

    def __del__(self):
        try:
            self.close()
        except BaseException:
            pass


def _acquire_iso_source_lease_result(
        value, *, is_cancelled=None, on_progress=None,
        phase="iso_hash"):
    """Internal lease acquisition returning ``(lease, status)``."""
    handle = None
    try:
        if os.name != "nt":
            return None, "unsupported"
        if _cancel_requested(is_cancelled):
            return None, "cancelled"
        if not isinstance(value, (str, os.PathLike)):
            return None, "invalid_source"
        raw = os.fspath(value).strip()
        if (not raw or "\x00" in raw or len(raw) > _MAX_PATH_CHARS
                or not _LOCAL_ROOT_RE.match(raw) or raw.startswith("\\\\")):
            return None, "invalid_source"
        lexical = Path(raw)
        before = lexical.stat(follow_symlinks=False)
        if (_is_reparse(before) or stat.S_ISLNK(before.st_mode)
                or not stat.S_ISREG(before.st_mode)
                or int(before.st_size) < 0):
            return None, "invalid_source"
        resolved = lexical.resolve(strict=True)
        if not _LOCAL_ROOT_RE.match(str(resolved)):
            return None, "invalid_source"
        handle, open_status = _open_windows_read_lease(resolved)
        if handle is None:
            return None, str(open_status or "lease_error")
        opened = os.fstat(handle.fileno())
        identity = _stat_identity(before)
        if (_is_reparse(opened)
                or not stat.S_ISREG(opened.st_mode)
                or identity != _stat_identity(opened)):
            return None, "source_changed"
        size = int(opened.st_size)
        payload_digest = hashlib.sha256()
        bytes_read = 0
        if size > 0:
            _emit_iso_progress(on_progress, 0, size, phase)
        while True:
            if _cancel_requested(is_cancelled):
                return None, "cancelled"
            data = handle.read(_ISO_HASH_CHUNK)
            if not data:
                break
            bytes_read += len(data)
            if bytes_read > size:
                return None, "source_changed"
            payload_digest.update(data)
            if bytes_read < size:
                _emit_iso_progress(
                    on_progress, bytes_read, size, phase)
        opened_after = os.fstat(handle.fileno())
        after = lexical.stat(follow_symlinks=False)
        cancelled = _cancel_requested(is_cancelled)
        if (cancelled
                or bytes_read != size
                or identity != _stat_identity(opened_after)
                or identity != _stat_identity(after)
                or _is_reparse(after)):
            return (
                (None, "cancelled")
                if cancelled else (None, "source_changed"))
        token = _iso_token_from_digest(
            resolved, opened, payload_digest)
        if not token:
            return None, "lease_error"
        lease = _IsoSourceLease(
            _ISO_LEASE_CAPABILITY, resolved, token, identity, handle)
        handle = None
        _emit_iso_progress(on_progress, size, size, phase)
        return lease, "ok"
    except Exception:
        return None, "lease_error"
    finally:
        if handle is not None:
            try:
                handle.close()
            except BaseException:
                pass


def acquire_iso_source_lease(
        value, *, is_cancelled=None, on_progress=None,
        phase="iso_hash"):
    """Hash once and retain a Windows read lease that blocks mutation.

    The returned opaque object permits parallel readers (MakeMKV and Windows
    mounting) but denies new write/delete handles until
    :func:`close_iso_source_lease` is called. Unsupported platforms, sharing
    conflicts, cancellation and races return ``None``. Never raises.
    """
    try:
        lease, _status = _acquire_iso_source_lease_result(
            value, is_cancelled=is_cancelled,
            on_progress=on_progress, phase=phase)
        return lease
    except BaseException:
        return None


def acquire_iso_source_lease_status(
        value, *, is_cancelled=None, on_progress=None,
        phase="iso_hash"):
    """Return ``(lease, status)`` without collapsing unsafe open failures.

    ``status == "unsupported"`` alone permits the compatibility double-hash.
    All other non-success states are fail-closed. Never raises.
    """
    try:
        lease, status = _acquire_iso_source_lease_result(
            value, is_cancelled=is_cancelled,
            on_progress=on_progress, phase=phase)
        return lease, str(status or "lease_error")
    except BaseException:
        return None, "lease_error"


def iso_source_lease_matches(
        lease, value, token, *, is_cancelled=None) -> bool:
    """Validate one exact process-local ISO lease; never raises."""
    try:
        return (
            isinstance(lease, _IsoSourceLease)
            and lease.valid_for(
                value, token, is_cancelled=is_cancelled))
    except Exception:
        return False


def close_iso_source_lease(lease) -> None:
    """Release one lease if it is genuine; malformed values are ignored."""
    try:
        if isinstance(lease, _IsoSourceLease):
            lease.close()
    except BaseException:
        pass


def normalize_bdmv_root(value) -> str | None:
    """Return the canonical local disc root or ``None``.

    Accepted layouts are exactly ``root/BDMV/index.bdmv`` and a directly
    supplied ``root/BDMV`` directory. Relative paths, UNC paths, files and
    guessed ancestor/child searches are rejected. The function never raises.
    """
    try:
        if not isinstance(value, (str, os.PathLike)):
            return None
        raw = os.fspath(value).strip()
        if not raw or "\x00" in raw or len(raw) > _MAX_PATH_CHARS:
            return None
        if not _LOCAL_ROOT_RE.match(raw):
            return None
        path = Path(raw).resolve(strict=True)
        if not path.is_dir() or str(path).startswith("\\\\"):
            return None
        root = path.parent if path.name.casefold() == "bdmv" else path
        bdmv = root / "BDMV"
        index = bdmv / "index.bdmv"
        if not bdmv.is_dir() or not index.is_file():
            return None
        # Resolve once more so junctions cannot turn the accepted result into
        # a relative/UNC spelling between validation and use.
        root = root.resolve(strict=True)
        if not _LOCAL_ROOT_RE.match(str(root)) or str(root).startswith("\\\\"):
            return None
        return str(root)
    except Exception:
        return None


def normalize_dvd_root(value) -> str | None:
    """Return the canonical local DVD root or ``None``; never guesses."""
    try:
        if not isinstance(value, (str, os.PathLike)):
            return None
        raw = os.fspath(value).strip()
        if not raw or "\x00" in raw or len(raw) > _MAX_PATH_CHARS:
            return None
        if not _LOCAL_ROOT_RE.match(raw):
            return None
        path = Path(raw).resolve(strict=True)
        if not path.is_dir() or str(path).startswith("\\\\"):
            return None
        root = path.parent if path.name.casefold() == "video_ts" else path
        video_ts = root / "VIDEO_TS"
        index = video_ts / "VIDEO_TS.IFO"
        if not video_ts.is_dir() or not index.is_file():
            return None
        root = root.resolve(strict=True)
        if not _LOCAL_ROOT_RE.match(str(root)) or str(root).startswith("\\\\"):
            return None
        return str(root)
    except Exception:
        return None


def iso_source_fingerprint(
        value, *, is_cancelled=None, on_progress=None,
        phase="iso_hash") -> str | None:
    """Return a fresh full-content identity for one explicit local ISO file.

    The token binds the canonical target's stable file ID, size, modification
    time and a streaming SHA-256 over every payload byte. Reparse points,
    directories, UNC/relative paths, cancellation and observable read races
    fail closed. ``on_progress(done, total, phase)`` is best-effort and cannot
    influence the result.  Its final ``total / total`` event is emitted only
    after every closing identity check succeeded. The function never raises.
    """
    try:
        if _cancel_requested(is_cancelled):
            return None
        if not isinstance(value, (str, os.PathLike)):
            return None
        raw = os.fspath(value).strip()
        if (not raw or "\x00" in raw or len(raw) > _MAX_PATH_CHARS
                or not _LOCAL_ROOT_RE.match(raw) or raw.startswith("\\\\")):
            return None
        lexical = Path(raw)
        before = lexical.stat(follow_symlinks=False)
        if (_is_reparse(before) or stat.S_ISLNK(before.st_mode)
                or not stat.S_ISREG(before.st_mode)
                or int(before.st_size) < 0):
            return None
        resolved = lexical.resolve(strict=True)
        if not _LOCAL_ROOT_RE.match(str(resolved)):
            return None
        payload_digest = hashlib.sha256()
        with resolved.open("rb") as handle:
            opened = os.fstat(handle.fileno())
            identity = _stat_identity(before)
            if (_is_reparse(opened)
                    or not stat.S_ISREG(opened.st_mode)
                    or identity != _stat_identity(opened)):
                return None
            size = int(opened.st_size)
            bytes_read = 0
            # Bei einer leeren Datei wäre ``0 / 0`` bereits nicht von einem
            # verifizierten Abschluss unterscheidbar. Deshalb dort nur das
            # finale Ereignis nach den Stabilitätsprüfungen senden.
            if size > 0:
                _emit_iso_progress(on_progress, 0, size, phase)
            while True:
                if _cancel_requested(is_cancelled):
                    return None
                data = handle.read(_ISO_HASH_CHUNK)
                if not data:
                    break
                bytes_read += len(data)
                if bytes_read > size:
                    return None
                payload_digest.update(data)
                # ``100 %`` is intentionally withheld until the final fstat /
                # stat race checks below have sealed the exact same file.
                if bytes_read < size:
                    _emit_iso_progress(
                        on_progress, bytes_read, size, phase)
            opened_after = os.fstat(handle.fileno())
        after = lexical.stat(follow_symlinks=False)
        if (_cancel_requested(is_cancelled)
                or bytes_read != size
                or identity != _stat_identity(opened_after)
                or identity != _stat_identity(after)
                or _is_reparse(after)):
            return None
        token = _iso_token_from_digest(
            resolved, opened, payload_digest)
        if not token:
            return None
        _emit_iso_progress(on_progress, size, size, phase)
        return token
    except Exception:
        return None


def _read_bound_file(
        path: Path,
        limit: int,
        expected_identity: tuple | None = None,
) -> tuple[bytes, tuple] | None:
    """Read one small control file and prove it did not change while read."""
    try:
        before = (path.stat(follow_symlinks=False)
                  if expected_identity is None else None)
        identity_before = (_stat_identity(before)
                           if before is not None else expected_identity)
        if identity_before is None:
            return None
        size = int(identity_before[3])
        if (before is not None
                and (_is_reparse(before)
                     or not stat.S_ISREG(before.st_mode))):
            return None
        if size < 0 or size > limit:
            return None
        with path.open("rb") as handle:
            opened_before = os.fstat(handle.fileno())
            if (_is_reparse(opened_before)
                    or not stat.S_ISREG(opened_before.st_mode)
                    or _stat_identity(opened_before) != identity_before):
                return None
            data = handle.read(limit + 1)
            opened_after = os.fstat(handle.fileno())
        if (len(data) != size
                or identity_before != _stat_identity(opened_after)):
            return None
        if expected_identity is None:
            after = path.stat(follow_symlinks=False)
            if (_is_reparse(after)
                    or identity_before != _stat_identity(after)):
                return None
        return data, identity_before
    except Exception:
        return None


def _candidate_numbers(values) -> tuple[int, ...] | None:
    try:
        if values is None:
            return ()
        if not isinstance(values, (list, tuple, set, frozenset)):
            return None
        result = []
        for value in values:
            if type(value) is not int or not 0 <= value <= 99_999:
                return None
            result.append(value)
        if not result or len(result) > _MAX_BIND_FILES:
            return None
        if len(set(result)) != len(result):
            return None
        return tuple(sorted(result))
    except Exception:
        return None


def _safe_directory_identity(path: Path, boundary: Path) -> tuple | None:
    """Return a stable no-follow directory identity inside ``boundary``."""
    try:
        before = path.stat(follow_symlinks=False)
        if (_is_reparse(before) or stat.S_ISLNK(before.st_mode)
                or not stat.S_ISDIR(before.st_mode)):
            return None
        resolved = path.resolve(strict=True)
        if resolved != boundary and boundary not in resolved.parents:
            return None
        return _stat_identity(before)
    except Exception:
        return None


def _tree_snapshot(
        base: Path,
        boundary: Path,
        logical_prefix: str,
        *,
        skip_root_directories: frozenset[str] = frozenset(),
        is_cancelled=None,
) -> tuple[tuple[tuple[Path, str, tuple], ...],
           tuple[tuple[Path, str, tuple], ...]] | None:
    """Take a bounded, no-follow membership snapshot of a local tree.

    The returned directory and file records include stat identities.  Calling
    this function again after all payload reads gives the caller a coherent
    two-pass guard: additions, removals, replacements and ancestor junction
    swaps fail closed instead of producing a stale-but-valid token.
    """
    try:
        boundary = boundary.resolve(strict=True)
        directories: list[tuple[Path, str, tuple]] = []
        files: list[tuple[Path, str, tuple]] = []
        entry_count = 0

        def _walk(directory: Path, logical: str, depth: int) -> bool:
            nonlocal entry_count
            if depth > _MAX_MENU_DEPTH or _cancel_requested(is_cancelled):
                return False
            before_id = _safe_directory_identity(directory, boundary)
            if before_id is None:
                return False
            directories.append((directory, logical.casefold(), before_id))
            with os.scandir(directory) as scan:
                entries = list(scan)
            entry_count += len(entries)
            if entry_count > _MAX_MENU_ENTRIES:
                return False
            entries.sort(key=lambda item: (item.name.casefold(), item.name))
            for entry in entries:
                if _cancel_requested(is_cancelled):
                    return False
                child = Path(entry.path)
                # On Windows DirEntry.stat() may report st_dev/st_ino as zero
                # while Path.stat()/fstat return the real file identity. Use a
                # single identity source so the later bound read is comparable.
                info = child.stat(follow_symlinks=False)
                if _is_reparse(info) or stat.S_ISLNK(info.st_mode):
                    return False
                child_logical = f"{logical}/{entry.name}".casefold()
                if stat.S_ISDIR(info.st_mode):
                    if (depth == 0
                            and entry.name.casefold()
                            in skip_root_directories):
                        child_id = _safe_directory_identity(child, boundary)
                        if child_id is None:
                            return False
                        directories.append((child, child_logical, child_id))
                    elif not _walk(child, child_logical, depth + 1):
                        return False
                elif stat.S_ISREG(info.st_mode):
                    files.append((child, child_logical,
                                  _stat_identity(info)))
                    if len(files) > _MAX_BIND_FILES:
                        return False
                else:
                    return False
            after = directory.stat(follow_symlinks=False)
            return (
                not _is_reparse(after)
                and stat.S_ISDIR(after.st_mode)
                and before_id == _stat_identity(after)
            )

        if not _walk(base, logical_prefix, 0):
            return None
        directories.sort(key=lambda item: (item[1], str(item[0])))
        files.sort(key=lambda item: (item[1], str(item[0])))
        logical_names = [item[1] for item in directories]
        logical_names.extend(item[1] for item in files)
        if len(logical_names) != len(set(logical_names)):
            return None
        return tuple(directories), tuple(files)
    except Exception:
        return None


def _control_file_limit(logical: str) -> int:
    """Return a conservative per-file bound for BDMV control data."""
    try:
        suffix = Path(logical).suffix.casefold()
        if suffix == ".mpls":
            return _MAX_PLAYLIST_FILE
        if suffix == ".jar":
            return _MAX_MENU_JAR_FILE
        if suffix == ".bdjo":
            return _MAX_MENU_BDJO_FILE
        return _MAX_MENU_JAR_FILE
    except Exception:
        return 0


def _optional_tree_snapshot(
        path: Path,
        boundary: Path,
        logical_prefix: str,
        *,
        is_cancelled=None,
) -> tuple[bool, tuple | None] | None:
    """Return an exact absent/present snapshot for an optional control tree."""
    try:
        try:
            info = path.stat(follow_symlinks=False)
        except FileNotFoundError:
            return False, None
        if (_is_reparse(info) or stat.S_ISLNK(info.st_mode)
                or not stat.S_ISDIR(info.st_mode)):
            return None
        snapshot = _tree_snapshot(
            path, boundary, logical_prefix, is_cancelled=is_cancelled)
        if snapshot is None:
            return None
        return True, snapshot
    except Exception:
        return None


def bdmv_source_fingerprint(
        value,
        candidate_ids=None,
        *,
        is_cancelled=None,
) -> str | None:
    """Return a fresh stable token for the current BDMV contents.

    All non-media files below BDMV plus the standard root control trees
    ``AACS``, ``BDPLUS``, ``BDSVM``, ``CERTIFICATE`` and ``MAKEMKV`` are
    byte-bound. This includes PLAYLIST, CLIPINF, BACKUP, JAR/BDJO resources,
    AUXDATA, META, AACS and CMAP data.
    ``candidate_ids`` additionally requires every referenced MPLS to exist.
    STREAM payload bytes are never opened; their complete name/size layout is
    bound instead. A second tree snapshot rejects membership or ancestor
    races. Any ambiguity returns ``None``.
    """
    try:
        if _cancel_requested(is_cancelled):
            return None
        root_text = normalize_bdmv_root(value)
        candidates = _candidate_numbers(candidate_ids)
        if root_text is None or candidates is None:
            return None
        root = Path(root_text)
        root_boundary = root.resolve(strict=True)
        root_identity = _safe_directory_identity(root, root_boundary)
        if root_identity is None:
            return None
        bdmv = root / "BDMV"
        playlist_dir = bdmv / "PLAYLIST"
        bdmv_boundary = bdmv.resolve(strict=True)
        if (_safe_directory_identity(bdmv, bdmv_boundary) is None
                or _safe_directory_identity(
                    playlist_dir, bdmv_boundary) is None):
            return None

        control_before = _tree_snapshot(
            bdmv, bdmv_boundary, "BDMV",
            skip_root_directories=frozenset({"stream"}),
            is_cancelled=is_cancelled)
        if control_before is None:
            return None
        control_directories, control_files = control_before
        control_names = {logical for _path, logical, _identity
                         in control_files}
        if ("bdmv/index.bdmv" not in control_names
                or "bdmv/playlist" not in {
                    logical for _path, logical, _identity
                    in control_directories
                }):
            return None
        playlist_names = {
            logical for logical in control_names
            if (logical.startswith("bdmv/playlist/")
                and logical.endswith(".mpls"))
        }
        if not playlist_names:
            return None
        for number in candidates:
            if f"bdmv/playlist/{number:05d}.mpls" not in playlist_names:
                return None

        stream_dir = bdmv / "STREAM"
        if stream_dir.exists():
            if _safe_directory_identity(stream_dir, bdmv_boundary) is None:
                return None
            stream_before = _tree_snapshot(
                stream_dir, bdmv_boundary, "BDMV/STREAM",
                is_cancelled=is_cancelled)
            if stream_before is None:
                return None
        else:
            stream_before = None

        extra_before = []
        for folder_name in (
                "AACS", "BDPLUS", "BDSVM", "CERTIFICATE", "MAKEMKV"):
            path = root / folder_name
            snapshot = _optional_tree_snapshot(
                path, root_boundary, folder_name,
                is_cancelled=is_cancelled)
            if snapshot is None:
                return None
            extra_before.append((folder_name.casefold(), path, snapshot))

        total_entries = len(control_directories) + len(control_files)
        if stream_before is not None:
            total_entries += len(stream_before[0]) + len(stream_before[1])
        for _folder_name, _path, state in extra_before:
            if state[0] and state[1] is not None:
                total_entries += len(state[1][0]) + len(state[1][1])
        if total_entries > _MAX_MENU_ENTRIES:
            return None

        digest = hashlib.sha256()
        digest.update(b"ultra-bdmv-source-v3\0")
        total = 0

        def _bind_file(
                path: Path,
                logical: str,
                limit: int,
                expected_identity: tuple,
        ) -> bool:
            nonlocal total
            if _cancel_requested(is_cancelled):
                return False
            result = _read_bound_file(path, limit, expected_identity)
            if result is None:
                return False
            data, identity = result
            if identity != expected_identity:
                return False
            total += len(data)
            if total > _MAX_TOTAL_BYTES:
                return False
            name = logical.encode("utf-8", "strict")
            digest.update(len(name).to_bytes(4, "big"))
            digest.update(name)
            digest.update(len(data).to_bytes(8, "big"))
            digest.update(data)
            return True

        digest.update(
            f"control-dirs:{len(control_directories)}\n".encode("ascii"))
        for _path, logical, _identity in control_directories:
            encoded = logical.encode("utf-8", "strict")
            digest.update(len(encoded).to_bytes(4, "big"))
            digest.update(encoded)
        digest.update(f"control-files:{len(control_files)}\n".encode("ascii"))
        for path, logical, identity in control_files:
            limit = _control_file_limit(logical)
            if limit <= 0 or not _bind_file(
                    path, logical, limit, identity):
                return None

        for folder_name, _path, state in extra_before:
            present, snapshot = state
            if not present:
                digest.update(
                    f"root-control:{folder_name}:missing\n".encode("ascii"))
                continue
            if snapshot is None:
                return None
            directories, files = snapshot
            digest.update(
                f"root-control:{folder_name}:dirs:{len(directories)}\n"
                .encode("ascii"))
            for _child, logical, _identity in directories:
                encoded = logical.encode("utf-8", "strict")
                digest.update(len(encoded).to_bytes(4, "big"))
                digest.update(encoded)
            digest.update(
                f"root-control:{folder_name}:files:{len(files)}\n"
                .encode("ascii"))
            for child, logical, identity in files:
                limit = _control_file_limit(logical)
                if limit <= 0 or not _bind_file(
                        child, logical, limit, identity):
                    return None

        # Bind the stream layout without touching multi-gigabyte media bytes.
        if stream_before is not None:
            stream_directories, stream_files = stream_before
            digest.update(
                f"stream-dirs:{len(stream_directories)}\n".encode("ascii"))
            for _path, logical, _identity in stream_directories:
                encoded = logical.encode("utf-8", "strict")
                digest.update(len(encoded).to_bytes(4, "big"))
                digest.update(encoded)
            digest.update(
                f"stream-files:{len(stream_files)}\n".encode("ascii"))
            for _path, logical, identity in stream_files:
                size = int(identity[3])
                if size < 0:
                    return None
                encoded = logical.encode("utf-8", "strict")
                digest.update(len(encoded).to_bytes(4, "big"))
                digest.update(encoded)
                digest.update(size.to_bytes(8, "big"))
        else:
            digest.update(b"no-stream-directory\0")

        # Re-enumerate after every byte read. This is deliberately stricter
        # than relying on directory mtimes, which can miss a file created in a
        # directory that was already validated earlier in the traversal.
        control_after = _tree_snapshot(
            bdmv, bdmv_boundary, "BDMV",
            skip_root_directories=frozenset({"stream"}),
            is_cancelled=is_cancelled)
        if control_after is None or control_after != control_before:
            return None
        if stream_before is not None:
            stream_after = _tree_snapshot(
                stream_dir, bdmv_boundary, "BDMV/STREAM",
                is_cancelled=is_cancelled)
            if stream_after is None or stream_after != stream_before:
                return None
        elif stream_dir.exists():
            return None
        for folder_name, path, before in extra_before:
            after = _optional_tree_snapshot(
                path, root_boundary, folder_name,
                is_cancelled=is_cancelled)
            if after is None or after != before:
                return None
        if _safe_directory_identity(root, root_boundary) != root_identity:
            return None

        return "bdmv3:" + digest.hexdigest()
    except Exception:
        return None


def bdmv_source_state(value, *, is_cancelled=None) -> str | None:
    """Return a fast metadata seal for detecting a changed mounted source.

    Unlike :func:`bdmv_source_fingerprint`, this never reads control payload
    bytes. It binds the complete no-follow tree membership plus file
    identities, sizes and mtimes, including STREAM and root control trees.
    It is intended as a cheap UI-time media-swap guard; security-sensitive
    commits still require the full ``bdmv3`` byte fingerprint.
    """
    try:
        if _cancel_requested(is_cancelled):
            return None
        root_text = normalize_bdmv_root(value)
        if root_text is None:
            return None
        root = Path(root_text)
        root_boundary = root.resolve(strict=True)
        root_identity = _safe_directory_identity(root, root_boundary)
        if root_identity is None:
            return None
        bdmv = root / "BDMV"
        bdmv_boundary = bdmv.resolve(strict=True)
        control = _tree_snapshot(
            bdmv, bdmv_boundary, "BDMV",
            is_cancelled=is_cancelled)
        if control is None:
            return None
        extras = []
        for folder_name in (
                "AACS", "BDPLUS", "BDSVM", "CERTIFICATE", "MAKEMKV"):
            state = _optional_tree_snapshot(
                root / folder_name, root_boundary, folder_name,
                is_cancelled=is_cancelled)
            if state is None:
                return None
            extras.append((folder_name.casefold(), state))

        digest = hashlib.sha256()
        digest.update(b"ultra-bdmv-state-v1\0")

        def _bind_snapshot(label, snapshot) -> bool:
            try:
                directories, files = snapshot
                digest.update(
                    f"{label}:dirs:{len(directories)}\n".encode("ascii"))
                for _path, logical, identity in directories:
                    encoded = logical.encode("utf-8", "strict")
                    digest.update(len(encoded).to_bytes(4, "big"))
                    digest.update(encoded)
                    for number in identity:
                        digest.update(int(number).to_bytes(
                            16, "big", signed=False))
                digest.update(
                    f"{label}:files:{len(files)}\n".encode("ascii"))
                for _path, logical, identity in files:
                    encoded = logical.encode("utf-8", "strict")
                    digest.update(len(encoded).to_bytes(4, "big"))
                    digest.update(encoded)
                    for number in identity:
                        digest.update(int(number).to_bytes(
                            16, "big", signed=False))
                return True
            except Exception:
                return False

        if not _bind_snapshot("bdmv", control):
            return None
        for folder_name, state in extras:
            present, snapshot = state
            if not present:
                digest.update(
                    f"{folder_name}:missing\n".encode("ascii"))
            elif snapshot is None or not _bind_snapshot(
                    folder_name, snapshot):
                return None
        if _safe_directory_identity(root, root_boundary) != root_identity:
            return None
        return "bdmv-state1:" + digest.hexdigest()
    except Exception:
        return None


def dvd_source_fingerprint(value, *, is_cancelled=None) -> str | None:
    """Bind one local DVD's control bytes and complete VIDEO_TS layout.

    IFO/BUP and other small control files are byte-bound. VOB payload bytes
    are never read; their exact logical names and sizes are bound instead.
    A second no-follow tree snapshot rejects membership and replacement races.
    """
    try:
        if _cancel_requested(is_cancelled):
            return None
        root_text = normalize_dvd_root(value)
        if root_text is None:
            return None
        root = Path(root_text)
        boundary = root.resolve(strict=True)
        root_identity = _safe_directory_identity(root, boundary)
        video_ts = root / "VIDEO_TS"
        video_boundary = video_ts.resolve(strict=True)
        if (root_identity is None
                or _safe_directory_identity(
                    video_ts, video_boundary) is None):
            return None
        before = _tree_snapshot(
            video_ts, video_boundary, "VIDEO_TS",
            is_cancelled=is_cancelled)
        if before is None:
            return None
        directories, files = before
        names = {logical for _path, logical, _identity in files}
        if "video_ts/video_ts.ifo" not in names or not files:
            return None

        digest = hashlib.sha256()
        digest.update(b"ultra-dvd-source-v1\0")
        digest.update(f"dirs:{len(directories)}\n".encode("ascii"))
        for _path, logical, _identity in directories:
            encoded = logical.encode("utf-8", "strict")
            digest.update(len(encoded).to_bytes(4, "big"))
            digest.update(encoded)
        digest.update(f"files:{len(files)}\n".encode("ascii"))
        total = 0
        for path, logical, identity in files:
            if _cancel_requested(is_cancelled):
                return None
            encoded = logical.encode("utf-8", "strict")
            digest.update(len(encoded).to_bytes(4, "big"))
            digest.update(encoded)
            size = int(identity[3])
            if size < 0:
                return None
            suffix = path.suffix.casefold()
            if suffix == ".vob":
                digest.update(b"vob-layout\0")
                digest.update(size.to_bytes(8, "big"))
                continue
            result = _read_bound_file(
                path, _MAX_DVD_CONTROL_FILE, identity)
            if result is None:
                return None
            data, observed = result
            if observed != identity:
                return None
            total += len(data)
            if total > _MAX_TOTAL_BYTES:
                return None
            digest.update(b"control-bytes\0")
            digest.update(len(data).to_bytes(8, "big"))
            digest.update(data)

        after = _tree_snapshot(
            video_ts, video_boundary, "VIDEO_TS",
            is_cancelled=is_cancelled)
        if (after is None or after != before
                or _safe_directory_identity(
                    root, boundary) != root_identity):
            return None
        return "dvd1:" + digest.hexdigest()
    except Exception:
        return None


def dvd_source_state(value, *, is_cancelled=None) -> str | None:
    """Return a fast no-follow metadata seal for one DVD; never raises."""
    try:
        if _cancel_requested(is_cancelled):
            return None
        root_text = normalize_dvd_root(value)
        if root_text is None:
            return None
        root = Path(root_text)
        boundary = root.resolve(strict=True)
        root_identity = _safe_directory_identity(root, boundary)
        video_ts = root / "VIDEO_TS"
        video_boundary = video_ts.resolve(strict=True)
        if (root_identity is None
                or _safe_directory_identity(
                    video_ts, video_boundary) is None):
            return None
        before = _tree_snapshot(
            video_ts, video_boundary, "VIDEO_TS",
            is_cancelled=is_cancelled)
        if before is None:
            return None
        after = _tree_snapshot(
            video_ts, video_boundary, "VIDEO_TS",
            is_cancelled=is_cancelled)
        if (after is None or after != before
                or _safe_directory_identity(
                    root, boundary) != root_identity):
            return None

        digest = hashlib.sha256()
        digest.update(b"ultra-dvd-state-v1\0")
        directories, files = before
        digest.update(
            f"dirs:{len(directories)}\n".encode("ascii"))
        for _path, logical, identity in directories:
            encoded = logical.encode("utf-8", "strict")
            digest.update(len(encoded).to_bytes(4, "big"))
            digest.update(encoded)
            for number in identity:
                value_int = int(number)
                if value_int < 0:
                    return None
                digest.update(value_int.to_bytes(
                    16, "big", signed=False))
        digest.update(f"files:{len(files)}\n".encode("ascii"))
        for _path, logical, identity in files:
            encoded = logical.encode("utf-8", "strict")
            digest.update(len(encoded).to_bytes(4, "big"))
            digest.update(encoded)
            for number in identity:
                value_int = int(number)
                if value_int < 0:
                    return None
                digest.update(value_int.to_bytes(
                    16, "big", signed=False))
        return "dvd-state1:" + digest.hexdigest()
    except Exception:
        return None


__all__ = [
    "normalize_bdmv_root",
    "normalize_dvd_root",
    "iso_source_fingerprint",
    "acquire_iso_source_lease",
    "acquire_iso_source_lease_status",
    "iso_source_lease_matches",
    "close_iso_source_lease",
    "bdmv_source_fingerprint",
    "bdmv_source_state",
    "dvd_source_fingerprint",
    "dvd_source_state",
]
