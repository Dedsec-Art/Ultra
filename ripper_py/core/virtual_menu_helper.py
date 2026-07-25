"""Isolierter LibVLC-Helfer fuer die gefuehrte Disc-Menueabfrage.

Der Helfer fuehrt das echte HDMV-/BD-J-Menue in einem eigenen Prozess aus.
Die Hauptanwendung steuert nur eine kleine virtuelle Fernbedienung ueber zwei
atomar geschriebene JSON-Dateien.  Ausgewertete Reihenfolge-Beweise entstehen
NICHT hier, sondern in :mod:`ripper_py.core.virtual_menu` aus dem gebundenen
BD_DEBUG-Trace.

Alle oeffentlichen Funktionen sind fail-closed und werfen nicht nach aussen.
"""

from __future__ import annotations

import argparse
import ctypes
import hmac
import json
import os
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote

from .config import atomic_write_text


_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_MAX_JSON_BYTES = 64 * 1024
_MAX_TRACE_BYTES = 8 * 1024 * 1024
_MAX_IDLE_SECONDS = 2 * 60 * 60
_ACK_TIMEOUT_SECONDS = 2.0
_SYNCHRONIZE = 0x00100000
_WAIT_OBJECT_0 = 0x00000000
_WAIT_TIMEOUT = 0x00000102
_PARENT_WATCH_INTERVAL_SECONDS = 0.05
_OWNER_MARKER_NAME = ".ultra-owner"
_SESSION_TOKEN_BYTES = 32
_SESSION_TOKEN_LENGTH = _SESSION_TOKEN_BYTES * 2
_MEDIA_OPTIONS = (b":bluray-menu",)
_INSTANCE_OPTIONS = (
    b"--ignore-config",
    b"--no-one-instance",
    b"--no-media-library",
    b"--no-video-title-show",
    b"--no-metadata-network-access",
    b"--bluray-menu",
    b"--no-audio",
    b"--aout=adummy",
    b"--vout=direct3d9",
    b"--verbose=0",
)
NAV_ACTIONS = {
    "activate": 0,
    "up": 1,
    "down": 2,
    "left": 3,
    "right": 4,
    "popup": 5,
}


class _ParentProcessWatch:
    """Festes Windows-Prozesshandle statt eines wiederverwendbaren PID-Lookups.

    Das Handle bleibt an genau das beim Helferstart vorhandene Prozessobjekt
    gebunden. Selbst wenn Windows dessen PID spaeter neu vergibt, wird der
    neue Prozess deshalb nicht versehentlich als unser Hauptprozess gewertet.
    """

    def __init__(self, kernel32, handle):
        self._kernel32 = kernel32
        self._handle = handle

    def is_alive(self) -> bool:
        try:
            if not self._handle:
                return False
            result = int(self._kernel32.WaitForSingleObject(
                self._handle, 0))
            return result == _WAIT_TIMEOUT
        except Exception:
            return False

    def close(self):
        try:
            handle = self._handle
            self._handle = None
            if handle:
                self._kernel32.CloseHandle(handle)
        except Exception:
            pass


def _hard_exit_process(code):
    """Beendet nur den aktuellen Helferprozess ohne blockierende Finalizer."""
    try:
        os._exit(int(code))
    except BaseException:
        pass


class _ParentWatchdog:
    """Unabhaengige Lebensleine fuer moeglicherweise blockierendes libVLC.

    Der Watchdog fragt ausschliesslich das bereits gebundene Prozesshandle ab.
    Damit bleibt er PID-Reuse-sicher und kann den Helfer auch dann hart
    beenden, wenn der Hauptthread gerade in Init, Navigation oder Close einer
    nativen libVLC-Funktion haengt.
    """

    def __init__(self, parent_watch, cleanup_folder, cleanup_token,
                 exit_callback=None):
        self._parent_watch = parent_watch
        self._cleanup_folder = cleanup_folder
        self._cleanup_token = cleanup_token
        self._exit_callback = (exit_callback if callable(exit_callback)
                               else _hard_exit_process)
        self._stop = threading.Event()
        self._parent_exited = threading.Event()
        self._thread = threading.Thread(
            target=self._run, name="ultra-menu-parent-watch", daemon=True)

    @property
    def parent_exited(self) -> bool:
        try:
            return self._parent_exited.is_set()
        except Exception:
            return True

    def start(self) -> bool:
        try:
            self._thread.start()
            return True
        except Exception:
            return False

    def stop(self, timeout=0.5):
        try:
            self._stop.set()
            if self._thread.is_alive():
                self._thread.join(max(
                    0.0, min(float(timeout), 1.0)))
        except Exception:
            pass

    def _run(self):
        try:
            while not self._stop.wait(_PARENT_WATCH_INTERVAL_SECONDS):
                alive = False
                try:
                    alive = self._parent_watch.is_alive() is True
                except BaseException:
                    alive = False
                if alive:
                    continue
                if self._stop.is_set():
                    return
                self._parent_exited.set()
                if self._cleanup_folder is not None:
                    _remove_owned_session_folder(
                        self._cleanup_folder, self._cleanup_token)
                try:
                    self._exit_callback(0)
                except BaseException:
                    pass
                return
        except BaseException:
            # Ein defekter Watchdog darf nie still "weiterleben": unbekannter
            # Elternstatus ist sicherheitsseitig gleichbedeutend mit beendet.
            if not self._stop.is_set():
                self._parent_exited.set()
                if self._cleanup_folder is not None:
                    _remove_owned_session_folder(
                        self._cleanup_folder, self._cleanup_token)
                try:
                    self._exit_callback(0)
                except BaseException:
                    pass


def _open_parent_watch(parent_pid):
    """Oeffnet ein nicht vererbtes SYNCHRONIZE-Handle oder liefert ``None``."""
    try:
        if (os.name != "nt" or type(parent_pid) is not int
                or parent_pid <= 0 or parent_pid == os.getpid()):
            return None
        loader = getattr(ctypes, "WinDLL", None)
        if loader is None:
            return None
        kernel32 = loader("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = [
            ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.WaitForSingleObject.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32]
        kernel32.WaitForSingleObject.restype = ctypes.c_uint32
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_int
        handle = kernel32.OpenProcess(
            _SYNCHRONIZE, 0, ctypes.c_uint32(parent_pid))
        if not handle:
            return None
        watch = _ParentProcessWatch(kernel32, handle)
        if not watch.is_alive():
            watch.close()
            return None
        return watch
    except Exception:
        return None


def _argv_option(argv, name) -> str:
    """Liest genau einen argv-Wert fuer fruehes, sicheres Cleanup."""
    try:
        values = list(argv or [])
        indexes = [index for index, item in enumerate(values)
                   if item == name]
        if len(indexes) != 1 or indexes[0] + 1 >= len(values):
            return ""
        value = values[indexes[0] + 1]
        return value if isinstance(value, str) and value else ""
    except Exception:
        return ""


def _stat_is_reparse(value) -> bool:
    try:
        attributes = int(getattr(value, "st_file_attributes", 0) or 0)
        reparse_flag = int(getattr(
            stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x00000400))
        return stat.S_ISLNK(value.st_mode) or bool(attributes & reparse_flag)
    except Exception:
        return True


def _plain_file_identity(value) -> tuple | None:
    """Stable identity for one regular, single-link IPC file."""
    try:
        if (not stat.S_ISREG(value.st_mode) or _stat_is_reparse(value)
                or int(getattr(value, "st_nlink", 1) or 1) != 1):
            return None
        device = int(getattr(value, "st_dev", 0) or 0)
        inode = int(getattr(value, "st_ino", 0) or 0)
        # Modern Windows exposes the file index as st_ino. On an older
        # filesystem that reports zero, creation time is the best available
        # replacement discriminator; it is used only for that fallback.
        discriminator = (
            inode if inode else int(getattr(value, "st_ctime_ns", 0) or 0))
        return (device, discriminator, int(value.st_mode))
    except Exception:
        return None


def _open_bound_plain_file(path) -> tuple[int, tuple] | None:
    """Open one non-link file and bind path identity to its descriptor."""
    descriptor = None
    try:
        p = Path(str(path))
        before = os.lstat(p)
        identity = _plain_file_identity(before)
        if identity is None:
            return None
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(p, flags)
        opened = os.fstat(descriptor)
        after = os.lstat(p)
        if (_plain_file_identity(opened) != identity
                or _plain_file_identity(after) != identity):
            os.close(descriptor)
            return None
        return descriptor, identity
    except Exception:
        try:
            if descriptor is not None:
                os.close(descriptor)
        except Exception:
            pass
        return None


def _read_plain_bytes(
        path, limit, *, descriptor=None, expected_identity=None) -> bytes | None:
    """Bounded no-follow read; replacements and concurrent writes fail closed."""
    opened_here = False
    handle = descriptor
    try:
        maximum = int(limit)
        if maximum < 0:
            return None
        p = Path(str(path))
        before = os.lstat(p)
        identity = _plain_file_identity(before)
        if (identity is None
                or (expected_identity is not None
                    and identity != expected_identity)):
            return None
        if handle is None:
            bound = _open_bound_plain_file(p)
            if bound is None:
                return None
            handle, opened_identity = bound
            opened_here = True
            if opened_identity != identity:
                return None
        opened_before = os.fstat(handle)
        if _plain_file_identity(opened_before) != identity:
            return None
        os.lseek(handle, 0, os.SEEK_SET)
        chunks = []
        remaining = maximum + 1
        while remaining > 0:
            chunk = os.read(handle, min(remaining, 64 * 1024))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        opened_after = os.fstat(handle)
        after = os.lstat(p)
        if (_plain_file_identity(opened_after) != identity
                or _plain_file_identity(after) != identity
                or int(opened_before.st_size) != int(opened_after.st_size)
                or int(opened_before.st_mtime_ns)
                != int(opened_after.st_mtime_ns)
                or int(before.st_size) != int(after.st_size)
                or int(before.st_mtime_ns) != int(after.st_mtime_ns)):
            return None
        return b"".join(chunks)
    except Exception:
        return None
    finally:
        if opened_here and handle is not None:
            try:
                os.close(handle)
            except Exception:
                pass


def _read_json(path) -> dict:
    """Kleine JSON-Datei oder {}. Wirft nie."""
    try:
        raw = _read_plain_bytes(path, _MAX_JSON_BYTES)
        if raw is None or len(raw) > _MAX_JSON_BYTES:
            return {}
        value = json.loads(raw.decode("utf-8"))
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def _write_json(path, value) -> bool:
    """Atomar schreiben und exakten Read-back bestaetigen. Wirft nie."""
    try:
        if not isinstance(value, dict):
            return False
        content = json.dumps(value, ensure_ascii=False, sort_keys=True)
        if len(content.encode("utf-8")) > _MAX_JSON_BYTES:
            return False
        encoded = content.encode("utf-8")
        atomic_write_text(path, content)
        written = _read_plain_bytes(path, _MAX_JSON_BYTES)
        return written == encoded
    except Exception:
        return False


def _valid_session_token(value) -> str:
    """Nur unser kryptografisches, kanonisches Besitz-Token akzeptieren."""
    try:
        if (type(value) is not str or len(value) != _SESSION_TOKEN_LENGTH
                or any(char not in "0123456789abcdef" for char in value)):
            return ""
        return value
    except Exception:
        return ""


def _is_reparse_stat(value) -> bool:
    """Symlinks und Windows-Reparse-Points anhand von ``lstat`` erkennen."""
    try:
        return _stat_is_reparse(value)
    except Exception:
        return True


def _same_plain_directory(left, right) -> bool:
    """Verzeichnisidentitaet nach beidseitigem lstat-/Reparse-Check."""
    try:
        left_info = os.lstat(left)
        right_info = os.lstat(right)
        if (not stat.S_ISDIR(left_info.st_mode)
                or not stat.S_ISDIR(right_info.st_mode)
                or _is_reparse_stat(left_info)
                or _is_reparse_stat(right_info)):
            return False
        left_identity = (
            getattr(left_info, "st_dev", None),
            getattr(left_info, "st_ino", None),
        )
        right_identity = (
            getattr(right_info, "st_dev", None),
            getattr(right_info, "st_ino", None),
        )
        if (left_identity[1] not in {None, 0}
                and right_identity[1] not in {None, 0}):
            return left_identity == right_identity
        # Plattform-Fallback erst nach dem beidseitigen No-Reparse-Nachweis.
        return os.path.samefile(left, right)
    except Exception:
        return False


def _lexical_session_folder(value):
    """Direkten Temp-Unterordner pruefen, ohne Links vorher aufzuloesen."""
    try:
        raw = os.fspath(value)
        if (not isinstance(raw, str) or not raw or "\x00" in raw
                or not os.path.isabs(raw)):
            return None
        supplied = Path(raw)
        if any(part in {".", ".."} for part in supplied.parts):
            return None
        folder = Path(os.path.abspath(raw))
        temp_root = Path(os.path.abspath(tempfile.gettempdir()))
        if (folder == temp_root
                or not folder.name.startswith("ultra-virtual-menu-")
                or not _same_plain_directory(folder.parent, temp_root)):
            return None
        info = os.lstat(folder)
        if not stat.S_ISDIR(info.st_mode) or _is_reparse_stat(info):
            return None
        return folder
    except Exception:
        return None


def _owner_marker_matches(folder, token) -> bool:
    """Besitzmarker ohne Symlink-Folgen und mit exaktem Token vergleichen."""
    try:
        expected = _valid_session_token(token)
        if not expected:
            return False
        marker = Path(folder) / _OWNER_MARKER_NAME
        before = os.lstat(marker)
        if (not stat.S_ISREG(before.st_mode) or _is_reparse_stat(before)
                or int(before.st_size) != _SESSION_TOKEN_LENGTH
                or int(getattr(before, "st_nlink", 1) or 1) != 1):
            return False
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(marker, flags)
        try:
            opened = os.fstat(descriptor)
            if (not stat.S_ISREG(opened.st_mode) or _is_reparse_stat(opened)
                    or (getattr(before, "st_dev", None),
                        getattr(before, "st_ino", None))
                    != (getattr(opened, "st_dev", None),
                        getattr(opened, "st_ino", None))):
                return False
            chunks = []
            remaining = _SESSION_TOKEN_LENGTH + 1
            while remaining > 0:
                chunk = os.read(descriptor, remaining)
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            actual = b"".join(chunks)
        finally:
            os.close(descriptor)
        return hmac.compare_digest(actual, expected.encode("ascii"))
    except Exception:
        return False


def _owned_session_folder(value, token):
    """Nur lexikalisch sicheren Ordner mit exaktem Besitzmarker liefern."""
    try:
        folder = _lexical_session_folder(value)
        if folder is None or not _owner_marker_matches(folder, token):
            return None
        return folder
    except Exception:
        return None


def _tree_has_only_plain_entries(folder) -> bool:
    """Vor dem Loeschen rekursiv Links, Junctions und Spezialdateien ablehnen."""
    try:
        info = os.lstat(folder)
        if not stat.S_ISDIR(info.st_mode) or _is_reparse_stat(info):
            return False
        with os.scandir(folder) as entries:
            for entry in entries:
                child_info = entry.stat(follow_symlinks=False)
                if _is_reparse_stat(child_info):
                    return False
                if stat.S_ISDIR(child_info.st_mode):
                    if not _tree_has_only_plain_entries(Path(entry.path)):
                        return False
                elif not stat.S_ISREG(child_info.st_mode):
                    return False
        return True
    except Exception:
        return False


def _remove_owned_session_folder(value, token) -> bool:
    """Nur eine marker- und tokengebundene, linkfreie Sitzung entfernen."""
    try:
        folder = _owned_session_folder(value, token)
        if folder is None or not _tree_has_only_plain_entries(folder):
            return False
        # Die Wurzel unmittelbar vor der atomaren Umbenennung erneut pruefen.
        if _owned_session_folder(folder, token) is None:
            return False
        temp_root = folder.parent
        quarantine = None
        for _attempt in range(8):
            candidate = temp_root / (
                "ultra-virtual-menu-delete-" + secrets.token_hex(16))
            try:
                os.lstat(candidate)
            except FileNotFoundError:
                quarantine = candidate
                break
            except Exception:
                return False
        if quarantine is None:
            return False
        # Nach dem Rename ist die zu loeschende Verzeichnisidentitaet an einen
        # nicht vorhersagbaren Pfad gebunden. Danach werden Marker und kompletter
        # Baum nochmals geprueft, bevor rmtree irgendeinen Eintrag anfasst.
        os.replace(folder, quarantine)
        if (_owned_session_folder(quarantine, token) is None
                or not _tree_has_only_plain_entries(quarantine)):
            return False
        shutil.rmtree(quarantine)
        try:
            os.lstat(folder)
        except FileNotFoundError:
            try:
                os.lstat(quarantine)
            except FileNotFoundError:
                return True
        return False
    except Exception:
        return False


def _create_owned_session():
    """Kryptografisch benannte Sitzung samt exklusivem Besitzmarker anlegen."""
    try:
        temp_root = Path(os.path.abspath(tempfile.gettempdir()))
        root_info = os.lstat(temp_root)
        if not stat.S_ISDIR(root_info.st_mode) or _is_reparse_stat(root_info):
            return None
        for _attempt in range(8):
            token = secrets.token_hex(_SESSION_TOKEN_BYTES)
            if not _valid_session_token(token):
                continue
            # Verzeichnisname und Besitz-Token sind bewusst zwei unabhaengige
            # Zufallswerte; aus dem sichtbaren Praefix folgt kein Besitzwissen.
            folder = temp_root / (
                "ultra-virtual-menu-" + secrets.token_hex(16))
            try:
                os.mkdir(folder, 0o700)
            except FileExistsError:
                continue
            except Exception:
                return None
            marker = folder / _OWNER_MARKER_NAME
            descriptor = None
            try:
                flags = (os.O_WRONLY | os.O_CREAT | os.O_EXCL
                         | getattr(os, "O_BINARY", 0)
                         | getattr(os, "O_NOFOLLOW", 0))
                descriptor = os.open(marker, flags, 0o600)
                payload = token.encode("ascii")
                written = 0
                while written < len(payload):
                    count = os.write(descriptor, payload[written:])
                    if count <= 0:
                        raise OSError("owner marker write failed")
                    written += count
                os.fsync(descriptor)
            except Exception:
                try:
                    if descriptor is not None:
                        os.close(descriptor)
                        descriptor = None
                except Exception:
                    pass
                try:
                    marker_info = os.lstat(marker)
                    if (stat.S_ISREG(marker_info.st_mode)
                            and not _is_reparse_stat(marker_info)):
                        os.unlink(marker)
                except Exception:
                    pass
                try:
                    os.rmdir(folder)
                except Exception:
                    pass
                return None
            finally:
                try:
                    if descriptor is not None:
                        os.close(descriptor)
                except Exception:
                    pass
            if _owned_session_folder(folder, token) is not None:
                return folder, token
            # Ohne nachweisbaren Marker beanspruchen oder loeschen wir diesen
            # Pfad nicht mehr; Fail-closed ist hier sicherer als ein Ratespiel.
            return None
        return None
    except Exception:
        return None


def _lexical_session_file(value):
    """Absoluten Dateipfad lexikalisch normalisieren, nie Links aufloesen."""
    try:
        raw = os.fspath(value)
        if (not isinstance(raw, str) or not raw or "\x00" in raw
                or not os.path.isabs(raw)):
            return None
        supplied = Path(raw)
        if any(part in {".", ".."} for part in supplied.parts):
            return None
        return Path(os.path.abspath(raw))
    except Exception:
        return None


def _helper_session_folder(control_path, status_path, trace_path, token):
    try:
        paths = [_lexical_session_file(item)
                 for item in (control_path, status_path, trace_path)]
        if any(item is None for item in paths):
            return None
        if [item.name for item in paths] != [
                "control.json", "status.json", "bd_debug.log"]:
            return None
        parents = {item.parent for item in paths}
        if len(parents) != 1:
            return None
        return _owned_session_folder(parents.pop(), token)
    except Exception:
        return None


def _valid_source(value) -> str:
    """Lokale Windows-Disc-MRL kanonisieren oder ``""`` liefern.

    libVLC erwartet vor allem bei Verzeichnissen Schraegstriche und eine echte
    URI.  Nur die beiden fuer diesen Helfer sinnvollen Disc-Schemata werden
    akzeptiert; relative Pfade, Hosts und mehrdeutige ``file://``-Quellen
    bleiben bewusst draussen.
    """
    try:
        source = str(value or "").strip().replace("\\", "/")
        if not source or len(source) > 4096 or "\x00" in source:
            return ""
        scheme, separator, encoded_path = source.partition("://")
        scheme = scheme.casefold()
        if separator != "://" or scheme not in {"bluray", "dvd"}:
            return ""
        # Nach ``scheme://`` muss bei einer lokalen Windows-Quelle genau der
        # absolute URI-Pfad ``/D:/...`` folgen. Hosts/UNC sind hier absichtlich
        # nicht erlaubt, weil die Reihenfolge nur an lokale Discs gebunden wird.
        try:
            decoded_path = unquote(encoded_path, errors="strict").replace(
                "\\", "/")
        except Exception:
            return ""
        if (len(decoded_path) < 3 or not decoded_path.startswith("/")
                or decoded_path.startswith("//") or "\x00" in decoded_path
                or not decoded_path[1].isalpha() or decoded_path[2] != ":"):
            return ""
        keep_trailing_slash = decoded_path.endswith("/")
        tail = decoded_path[3:]
        if tail and not tail.startswith("/"):
            return ""
        parts = []
        for part in tail.split("/"):
            if not part:
                continue
            if part in {".", ".."} or any(ord(char) < 32 for char in part):
                return ""
            parts.append(part)
        drive = decoded_path[1].upper()
        canonical_path = f"/{drive}:/"
        if parts:
            canonical_path += "/".join(parts)
            if keep_trailing_slash:
                canonical_path += "/"
        return f"{scheme}://{quote(canonical_path, safe='/:')}"
    except Exception:
        return ""


def _vlc_files(vlc_path):
    try:
        exe = Path(str(vlc_path)).resolve()
        root = exe.parent
        core = root / "libvlccore.dll"
        lib = root / "libvlc.dll"
        plugins = root / "plugins"
        if (exe.name.casefold() != "vlc.exe" or not exe.is_file()
                or not core.is_file() or not lib.is_file()
                or not plugins.is_dir()):
            return None
        return exe, core, lib, plugins
    except Exception:
        return None


class _LibVlcMenu:
    """Duennes ctypes-Handle. Nur im isolierten Helferprozess verwenden."""

    def __init__(self, vlc_path, source):
        self.error = ""
        self.instance = None
        self.media = None
        self.player = None
        self.lib = None
        self.core = None
        self.dll_cookie = None
        self._open(vlc_path, source)

    @property
    def ok(self):
        return bool(self.lib and self.instance and self.player and not self.error)

    def _open(self, vlc_path, source):
        try:
            files = _vlc_files(vlc_path)
            src = _valid_source(source)
            if files is None or not src:
                self.error = "VLC-Installation oder Disc-Quelle ungueltig."
                return
            _exe, core_path, lib_path, plugins = files
            os.environ["VLC_PLUGIN_PATH"] = str(plugins)
            if hasattr(os, "add_dll_directory"):
                self.dll_cookie = os.add_dll_directory(str(lib_path.parent))
            self.core = ctypes.CDLL(str(core_path))
            self.lib = ctypes.CDLL(str(lib_path))
            lib = self.lib
            lib.libvlc_new.restype = ctypes.c_void_p
            lib.libvlc_new.argtypes = [
                ctypes.c_int, ctypes.POINTER(ctypes.c_char_p)]
            lib.libvlc_media_new_location.restype = ctypes.c_void_p
            lib.libvlc_media_new_location.argtypes = [
                ctypes.c_void_p, ctypes.c_char_p]
            lib.libvlc_media_add_option.argtypes = [
                ctypes.c_void_p, ctypes.c_char_p]
            lib.libvlc_media_add_option.restype = None
            lib.libvlc_media_player_new_from_media.restype = ctypes.c_void_p
            lib.libvlc_media_player_new_from_media.argtypes = [ctypes.c_void_p]
            lib.libvlc_media_release.argtypes = [ctypes.c_void_p]
            lib.libvlc_media_release.restype = None
            lib.libvlc_media_player_play.argtypes = [ctypes.c_void_p]
            lib.libvlc_media_player_play.restype = ctypes.c_int
            lib.libvlc_media_player_navigate.argtypes = [
                ctypes.c_void_p, ctypes.c_uint]
            lib.libvlc_media_player_navigate.restype = None
            lib.libvlc_media_player_stop.argtypes = [ctypes.c_void_p]
            lib.libvlc_media_player_stop.restype = None
            lib.libvlc_media_player_release.argtypes = [ctypes.c_void_p]
            lib.libvlc_media_player_release.restype = None
            lib.libvlc_release.argtypes = [ctypes.c_void_p]
            lib.libvlc_release.restype = None

            opts = _INSTANCE_OPTIONS
            argv = (ctypes.c_char_p * len(opts))(*opts)
            self.instance = lib.libvlc_new(len(opts), argv)
            if not self.instance:
                self.error = "libVLC konnte nicht initialisiert werden."
                return
            self.media = lib.libvlc_media_new_location(
                self.instance, src.encode("utf-8"))
            if not self.media:
                self.error = "Disc-Menuequelle konnte nicht geoeffnet werden."
                return
            # Der Instanzschalter bleibt fuer VLCs Modulkonfiguration gesetzt;
            # als konstante Media-Option wird die Menuewahl zusaetzlich exakt an
            # dieses Medium gebunden, bevor der Player es uebernimmt.
            for option in _MEDIA_OPTIONS:
                lib.libvlc_media_add_option(self.media, option)
            self.player = lib.libvlc_media_player_new_from_media(self.media)
            lib.libvlc_media_release(self.media)
            self.media = None
            if not self.player:
                self.error = "libVLC-Menueplayer konnte nicht erstellt werden."
                return
            if int(lib.libvlc_media_player_play(self.player)) < 0:
                self.error = "libVLC konnte die Menuewiedergabe nicht starten."
        except Exception as exc:
            self.error = f"libVLC-Ladefehler: {type(exc).__name__}"

    def navigate(self, action) -> bool:
        try:
            mode = NAV_ACTIONS.get(str(action or "").casefold())
            if not self.ok or mode is None:
                return False
            self.lib.libvlc_media_player_navigate(self.player, mode)
            return True
        except Exception:
            return False

    def close(self):
        try:
            if self.lib and self.player:
                self.lib.libvlc_media_player_stop(self.player)
        except Exception:
            pass
        try:
            if self.lib and self.player:
                self.lib.libvlc_media_player_release(self.player)
        except Exception:
            pass
        self.player = None
        try:
            if self.lib and self.media:
                self.lib.libvlc_media_release(self.media)
        except Exception:
            pass
        self.media = None
        try:
            if self.lib and self.instance:
                self.lib.libvlc_release(self.instance)
        except Exception:
            pass
        self.instance = None
        try:
            if self.dll_cookie is not None:
                self.dll_cookie.close()
        except Exception:
            pass


def probe_vlc_menu_runtime(vlc_path) -> dict:
    """Prueft DLLs und Navigationssymbol ohne eine Disc zu starten."""
    try:
        files = _vlc_files(vlc_path)
        if files is None:
            return {"ok": False, "error": "VLC-Laufzeit unvollstaendig."}
        _exe, core_path, lib_path, _plugins = files
        cookie = None
        try:
            if hasattr(os, "add_dll_directory"):
                cookie = os.add_dll_directory(str(lib_path.parent))
            ctypes.CDLL(str(core_path))
            lib = ctypes.CDLL(str(lib_path))
            required = {
                "libvlc_media_player_navigate": "libVLC-Navigation fehlt.",
                "libvlc_media_add_option": "libVLC-Medienoptionen fehlen.",
            }
            for symbol, error in required.items():
                if not getattr(lib, symbol, None):
                    return {"ok": False, "error": error}
            return {"ok": True, "error": "", "backend": "libvlc"}
        finally:
            if cookie is not None:
                cookie.close()
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}"}


def helper_main(argv=None, *, _exit_callback=None) -> int:
    """Datei-IPC-Helfer; Terminalstatus bleibt bis zum Eltern-Cleanup lesbar."""
    raw_argv = list(argv or [])
    status_path = ""
    raw_status_path = _argv_option(raw_argv, "--status")
    menu = None
    parent_watch = None
    watchdog = None
    cleanup_folder = None
    cleanup_token = ""
    try:
        # Vor argparse wird nur ein kryptografisch nachgewiesener Sitzungsstatus
        # als Schreibziel vertraut. Ein bloss passender Temp-Praefix reicht nie.
        if "--probe" in raw_argv:
            status_path = raw_status_path
        else:
            early_token = _argv_option(raw_argv, "--session-token")
            cleanup_folder = _helper_session_folder(
                _argv_option(raw_argv, "--control"),
                raw_status_path,
                _argv_option(raw_argv, "--trace"),
                early_token)
            if cleanup_folder is not None:
                cleanup_token = early_token
                status_path = raw_status_path
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("--vlc", required=True)
        parser.add_argument("--source", default="")
        parser.add_argument("--control", default="")
        parser.add_argument("--status", required=True)
        parser.add_argument("--trace", default="")
        parser.add_argument("--session-token", default="")
        parser.add_argument("--parent-pid", type=int, default=0)
        parser.add_argument("--probe", action="store_true")
        ns = parser.parse_args(raw_argv)
        if ns.probe:
            status_path = ns.status
            result = probe_vlc_menu_runtime(ns.vlc)
            _write_json(status_path, result)
            return 0 if result.get("ok") else 2
        cleanup_token = _valid_session_token(ns.session_token)
        cleanup_folder = _helper_session_folder(
            ns.control, ns.status, ns.trace, cleanup_token)
        if cleanup_folder is None:
            # Ohne exakten Marker/Token darf der Helfer weder fremde Pfade
            # beschreiben noch sie spaeter als vermeintlich eigene entfernen.
            return 2
        status_path = ns.status
        os.environ["BD_DEBUG_MASK"] = "0x00fff"
        os.environ["BD_DEBUG_FILE"] = str(ns.trace)
        if (not ns.control or not _valid_source(ns.source)
                or ns.parent_pid <= 0):
            _write_json(status_path, {
                "ok": False, "state": "error", "error": "Ungueltige Helferparameter."})
            return 2
        parent_watch = _open_parent_watch(ns.parent_pid)
        if parent_watch is None:
            _write_json(status_path, {
                "ok": False, "state": "error",
                "error": "Hauptprozess ist nicht sicher erreichbar."})
            return 2
        if not parent_watch.is_alive():
            # Es gibt keinen auswertenden Elternprozess mehr. Nur in diesem
            # eindeutigen Parent-death-Fall reinigt sich der Helfer selbst.
            _remove_owned_session_folder(cleanup_folder, cleanup_token)
            return 0
        watchdog = _ParentWatchdog(
            parent_watch, cleanup_folder, cleanup_token,
            exit_callback=_exit_callback)
        if not watchdog.start():
            _write_json(status_path, {
                "ok": False, "state": "error",
                "error": "Elternprozess-Watchdog konnte nicht starten."})
            return 2
        menu = _LibVlcMenu(ns.vlc, ns.source)
        if watchdog.parent_exited:
            return 0
        if not menu.ok:
            _write_json(status_path, {
                "ok": False, "state": "error", "error": menu.error})
            return 3
        _write_json(status_path, {
            "ok": True, "state": "ready", "error": "", "ack_seq": -1,
            "pid": os.getpid()})
        last_seq = -1
        deadline = time.monotonic() + _MAX_IDLE_SECONDS
        while time.monotonic() < deadline:
            if watchdog.parent_exited:
                return 0
            command = _read_json(ns.control)
            raw_seq = command.get("seq", -1)
            seq = raw_seq if type(raw_seq) is int else -1
            if 0 <= seq <= 1_000_000_000 and seq > last_seq:
                last_seq = seq
                raw_cmd = command.get("cmd", "")
                cmd = raw_cmd.casefold() if isinstance(raw_cmd, str) else ""
                if cmd == "stop":
                    _write_json(status_path, {
                        "ok": True, "state": "stopping", "error": "",
                        "ack_seq": seq, "pid": os.getpid()})
                    return 0
                if cmd == "navigate":
                    raw_action = command.get("action", "")
                    action = (raw_action.casefold()
                              if isinstance(raw_action, str) else "")
                    ok = menu.navigate(action)
                    if watchdog.parent_exited:
                        return 0
                    _write_json(status_path, {
                        "ok": bool(ok), "state": "ready" if ok else "error",
                        "error": "" if ok else "Navigationsbefehl abgelehnt.",
                        "ack_seq": seq, "action": action,
                        "pid": os.getpid()})
                    deadline = time.monotonic() + _MAX_IDLE_SECONDS
                elif cmd not in {"idle", "navigate"}:
                    _write_json(status_path, {
                        "ok": False, "state": "error",
                        "error": "Unbekannter Helferbefehl.",
                        "ack_seq": seq, "pid": os.getpid()})
            time.sleep(0.08)
        _write_json(status_path, {
            "ok": False, "state": "timeout", "error": "Menuesitzung abgelaufen.",
            "ack_seq": last_seq, "pid": os.getpid()})
        return 4
    except BaseException as exc:
        if status_path:
            _write_json(status_path, {
                "ok": False, "state": "error",
                "error": f"Helferfehler: {type(exc).__name__}"})
        return 5
    finally:
        if menu is not None:
            menu.close()
        if watchdog is not None:
            watchdog.stop()
        if parent_watch is not None:
            parent_watch.close()


def build_helper_command(vlc_path, source, control_path, status_path,
                         trace_path, *, executable=None, frozen=None,
                         parent_pid=None, session_token=None):
    """Deterministischer argv-Vektor fuer Source- und PyInstaller-Betrieb."""
    try:
        exe = str(executable or sys.executable)
        is_frozen = bool(getattr(sys, "frozen", False) if frozen is None
                         else frozen)
        pid = os.getpid() if parent_pid is None else parent_pid
        token = _valid_session_token(session_token)
        ipc_paths = [_lexical_session_file(item) for item in (
            control_path, status_path, trace_path)]
        if (not exe or _vlc_files(vlc_path) is None or not _valid_source(source)
                or type(pid) is not int or pid <= 0 or not token
                or any(item is None for item in ipc_paths)
                or _helper_session_folder(
                    control_path, status_path, trace_path, token) is None):
            return []
        args = [exe]
        if not is_frozen:
            args.append(str(Path(__file__).resolve().parents[1] / "ripper.py"))
        args += [
            "--virtual-menu-helper",
            "--vlc", str(Path(str(vlc_path)).resolve()),
            "--source", _valid_source(source),
            # Die bereits validierte lexikalische Darstellung muss zwischen
            # Eltern- und Helferprozess unveraendert bleiben. ``resolve()``
            # expandiert auf Windows nur diese drei 8.3-Pfade zu Langpfaden
            # und wuerde dadurch eine an sich identische Sitzung entkoppeln.
            "--control", str(ipc_paths[0]),
            "--status", str(ipc_paths[1]),
            "--trace", str(ipc_paths[2]),
            "--session-token", token,
            "--parent-pid", str(pid),
        ]
        return args
    except Exception:
        return []


@dataclass(frozen=True)
class TraceSnapshot:
    """Explizites Ergebnis eines begrenzten, strikt UTF-8-dekodierten Traces."""

    ok: bool
    text: str = ""
    error: str = ""


class VirtualMenuRuntime:
    """Lebenszyklus des isolierten Helfers; alle Methoden werfen nie."""

    def __init__(self):
        self.process = None
        self.session_dir = None
        self.session_token = None
        self.control_path = None
        self.status_path = None
        self.trace_path = None
        self._trace_descriptor = None
        self._trace_identity = None
        self.error = ""
        self._seq = 0
        self._command_lock = threading.Lock()

    @classmethod
    def start(cls, vlc_path, source):
        runtime = cls()
        launched = False
        try:
            files = _vlc_files(vlc_path)
            src = _valid_source(source)
            if files is None or not src:
                runtime.error = "VLC-Laufzeit oder Disc-Quelle ungueltig."
                return runtime
            owned_session = _create_owned_session()
            if owned_session is None:
                runtime.error = "Sicherer Sitzungsordner konnte nicht angelegt werden."
                return runtime
            folder, token = owned_session
            runtime.session_dir = folder
            runtime.session_token = token
            runtime.control_path = folder / "control.json"
            runtime.status_path = folder / "status.json"
            runtime.trace_path = folder / "bd_debug.log"
            atomic_write_text(runtime.trace_path, "")
            if (not runtime.trace_path.is_file()
                    or runtime.trace_path.read_bytes() != b""):
                runtime.error = "Trace-Datei konnte nicht angelegt werden."
                return runtime
            bound_trace = _open_bound_plain_file(runtime.trace_path)
            if bound_trace is None:
                runtime.error = "Trace-Datei konnte nicht sicher gebunden werden."
                return runtime
            runtime._trace_descriptor, runtime._trace_identity = bound_trace
            if not _write_json(runtime.control_path, {"seq": 0, "cmd": "idle"}):
                runtime.error = "Steuerdatei konnte nicht angelegt werden."
                return runtime
            cmd = build_helper_command(
                vlc_path, src, runtime.control_path, runtime.status_path,
                runtime.trace_path, parent_pid=os.getpid(),
                session_token=runtime.session_token)
            if not cmd:
                runtime.error = "Helferkommando konnte nicht erstellt werden."
                return runtime
            env = dict(os.environ)
            env["BD_DEBUG_MASK"] = "0x00fff"
            env["BD_DEBUG_FILE"] = str(runtime.trace_path)
            env["VLC_PLUGIN_PATH"] = str(files[3])
            # BD-J-Cache/Config dieser Sitzung von den normalen Playerdaten
            # trennen. Die Disc selbst wird ausschliesslich gelesen.
            cache = folder / "cache"
            config = folder / "config"
            cache.mkdir(); config.mkdir()
            env["XDG_CACHE_HOME"] = str(cache)
            env["XDG_CONFIG_HOME"] = str(config)
            env["LIBBLURAY_CACHE_ROOT"] = str(cache)
            env["LIBBLURAY_PERSISTENT_ROOT"] = str(config)
            process = subprocess.Popen(
                cmd, cwd=str(Path(__file__).resolve().parents[2]), env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=_CREATE_NO_WINDOW)
            if process is None:
                runtime.error = "Menuehelfer konnte nicht gestartet werden."
                return runtime
            runtime.process = process
            launched = True
            return runtime
        except Exception as exc:
            runtime.error = f"Menuehelfer konnte nicht starten: {type(exc).__name__}"
            return runtime
        finally:
            if not launched and runtime.session_dir is not None:
                runtime._cleanup_session()

    def is_alive(self) -> bool:
        try:
            return self.process is not None and self.process.poll() is None
        except Exception:
            return False

    def status(self) -> dict:
        try:
            value = _read_json(self.status_path)
            if value:
                return value
            if self.error:
                return {"ok": False, "state": "error", "error": self.error}
            if self.process is not None and self.process.poll() is not None:
                return {"ok": False, "state": "error",
                        "error": "Menuehelfer wurde beendet."}
            return {"ok": False, "state": "starting", "error": ""}
        except Exception:
            return {"ok": False, "state": "error", "error": "Statusfehler."}

    def navigate(self, action) -> bool:
        try:
            action = str(action or "").casefold()
            if action not in NAV_ACTIONS or not self.is_alive():
                return False
            # Ein einzelner atomarer Command-Slot ist sicher, solange erst nach
            # ACK der naechste Befehl geschrieben wird. Ohne diese Bindung kann
            # z. B. ein schnelles "rechts, aktivieren" das "rechts" verlieren.
            with self._command_lock:
                if not self.is_alive() or self._seq >= 1_000_000_000:
                    return False
                self._seq += 1
                seq = self._seq
                value = {"seq": seq, "cmd": "navigate", "action": action}
                if not _write_json(self.control_path, value):
                    return False
                return self._wait_for_ack(seq, _ACK_TIMEOUT_SECONDS)
        except Exception:
            return False

    def _wait_for_ack(self, seq, timeout) -> bool:
        """Auf genau die Befehlsquittung warten; spaetere ACKs sind Fehler."""
        try:
            expected = int(seq)
            deadline = time.monotonic() + max(0.02, min(float(timeout), 5.0))
            while time.monotonic() < deadline and self.is_alive():
                status = _read_json(self.status_path)
                raw_ack = status.get("ack_seq", -1)
                ack = raw_ack if type(raw_ack) is int else -1
                if ack == expected:
                    return (status.get("ok") is True
                            and status.get("state") == "ready")
                if ack > expected:
                    return False
                time.sleep(0.02)
            return False
        except Exception:
            return False

    def trace_snapshot(self) -> TraceSnapshot:
        """Liefert Trace oder einen expliziten Fehler; wirft nie."""
        try:
            if (self.trace_path is None or self.session_dir is None
                    or self._trace_descriptor is None
                    or self._trace_identity is None
                    or _owned_session_folder(
                        self.session_dir, self.session_token) is None):
                return TraceSnapshot(False, "", "missing")
            p = Path(str(self.trace_path))
            if (p.name != "bd_debug.log"
                    or p.parent != Path(str(self.session_dir))):
                return TraceSnapshot(False, "", "missing")
            raw = _read_plain_bytes(
                p, _MAX_TRACE_BYTES,
                descriptor=self._trace_descriptor,
                expected_identity=self._trace_identity)
            if raw is None:
                return TraceSnapshot(False, "", "identity")
            if len(raw) > _MAX_TRACE_BYTES:
                return TraceSnapshot(False, "", "overflow")
            try:
                text = raw.decode("utf-8", errors="strict")
            except UnicodeDecodeError:
                return TraceSnapshot(False, "", "encoding")
            return TraceSnapshot(True, text, "")
        except Exception:
            return TraceSnapshot(False, "", "io")

    def trace_text(self):
        """Kompatibilitaetszugriff: Fehler sind ``None``, nie gueltiges Leertext."""
        try:
            snapshot = self.trace_snapshot()
            return snapshot.text if snapshot.ok is True else None
        except Exception:
            return None

    def _cleanup_session(self) -> bool:
        """Entfernt ausschliesslich den von uns erzeugten Temp-Sitzungsordner."""
        try:
            descriptor = self._trace_descriptor
            self._trace_descriptor = None
            self._trace_identity = None
            if descriptor is not None:
                try:
                    os.close(descriptor)
                except Exception:
                    return False
            if self.session_dir is None:
                return True
            token = _valid_session_token(self.session_token)
            folder = _owned_session_folder(self.session_dir, token)
            if folder is None:
                return False
            if not _remove_owned_session_folder(folder, token):
                return False
            self.session_dir = None
            self.session_token = None
            self.control_path = None
            self.status_path = None
            self.trace_path = None
            return True
        except Exception:
            return False

    def stop(self, timeout=4.0) -> bool:
        try:
            if self.process is None:
                return self._cleanup_session()
            if self.process.poll() is None:
                with self._command_lock:
                    self._seq += 1
                    _write_json(self.control_path, {
                        "seq": self._seq, "cmd": "stop"})
                try:
                    self.process.wait(timeout=max(0.2, min(float(timeout), 10.0)))
                except Exception:
                    try:
                        self.process.terminate()
                    except Exception:
                        pass
                    try:
                        self.process.wait(timeout=2.0)
                    except Exception:
                        try:
                            self.process.kill()
                            self.process.wait(timeout=2.0)
                        except Exception:
                            pass
            stopped = self.process.poll() is not None
            if not stopped:
                return False
            return self._cleanup_session()
        except Exception:
            return False

    def close(self, timeout=4.0) -> bool:
        """Alias fuer Eltern-Lifecycle-Code; behaelt den Wirft-nie-Contract."""
        try:
            return self.stop(timeout=timeout)
        except Exception:
            return False


if __name__ == "__main__":
    raise SystemExit(helper_main(sys.argv[1:]))
