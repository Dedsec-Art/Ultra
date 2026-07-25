# core/settings.py  –  MakeMKV settings.conf Verwaltung (Backup/Restore)
import os
import json
import hashlib
import tempfile
import threading
import time
import uuid
from pathlib import Path
from datetime import datetime


_TRANSACTION_MUTEX = threading.RLock()
_TRANSACTION_LOCAL = threading.local()
_LOCK_VERSION = 1
_OWNED_STATE_VERSION = 1
_ABSENCE_MARKER_PREFIX = b"settings.conf was absent\n"


def get_settings_path() -> Path:
    return Path(os.environ.get("APPDATA", "")) / "MakeMKV" / "settings.conf"


def get_backup_path() -> Path:
    return get_settings_path().with_suffix(".conf.bak")


def get_absence_marker_path() -> Path:
    """Marker fuer eine Transaktion, bei der settings.conf vorher fehlte."""
    return Path(str(get_backup_path()) + ".absent")


def get_transaction_lock_path() -> Path:
    """Besitzer-Lock der kurzlebigen Rip-Settings-Transaktion."""
    return Path(str(get_backup_path()) + ".lock")


def get_owned_state_path() -> Path:
    """Hash-Beleg des zuletzt von der Transaktion publizierten Inhalts."""
    return Path(str(get_backup_path()) + ".owned")


def _get_recovery_lock_path() -> Path:
    """Serialisiert die Uebernahme eines Locks nach einem Prozessabsturz."""
    return Path(str(get_transaction_lock_path()) + ".recover")


def _path_key(path) -> str:
    try:
        return os.path.normcase(os.path.abspath(str(Path(path))))
    except Exception:
        return str(path)


def _local_owners() -> dict:
    owners = getattr(_TRANSACTION_LOCAL, "owners", None)
    if not isinstance(owners, dict):
        owners = {}
        _TRANSACTION_LOCAL.owners = owners
    return owners


def _remember_owner(path, owner: dict) -> None:
    try:
        _local_owners()[_path_key(path)] = dict(owner)
    except Exception:
        pass


def _forget_owner(path, owner=None) -> None:
    try:
        owners = _local_owners()
        key = _path_key(path)
        known = owners.get(key)
        if owner is None or _same_owner(known, owner):
            owners.pop(key, None)
    except Exception:
        pass


def _new_owner() -> dict:
    return {
        "version": _LOCK_VERSION,
        "pid": int(os.getpid()),
        "thread": int(threading.get_ident()),
        "nonce": uuid.uuid4().hex,
        "created_ns": int(time.time_ns()),
    }


def _owner_bytes(owner: dict) -> bytes:
    return (json.dumps(owner, ensure_ascii=True, sort_keys=True,
                       separators=(",", ":")) + "\n").encode("ascii")


def _same_owner(left, right) -> bool:
    try:
        return (isinstance(left, dict) and isinstance(right, dict)
                and int(left.get("version", -1)) == _LOCK_VERSION
                and int(right.get("version", -1)) == _LOCK_VERSION
                and int(left.get("pid", -1)) == int(right.get("pid", -2))
                and int(left.get("thread", -1)) == int(right.get("thread", -2))
                and str(left.get("nonce", ""))
                and str(left.get("nonce", "")) == str(right.get("nonce", "")))
    except Exception:
        return False


def _read_lock_owner(path) -> dict | None:
    """Liest einen Lock nur bei vollstaendig gueltigem Besitzer-Token."""
    try:
        p = Path(path)
        if not p.is_file() or p.stat().st_size > 4096:
            return None
        owner = json.loads(p.read_text(encoding="ascii"))
        if not isinstance(owner, dict):
            return None
        normalized = {
            "version": int(owner.get("version", -1)),
            "pid": int(owner.get("pid", -1)),
            "thread": int(owner.get("thread", -1)),
            "nonce": str(owner.get("nonce", "")),
            "created_ns": int(owner.get("created_ns", 0)),
        }
        if (normalized["version"] != _LOCK_VERSION
                or normalized["pid"] <= 0
                or normalized["thread"] <= 0
                or not normalized["nonce"]):
            return None
        return normalized
    except Exception:
        return None


def _absence_marker_bytes(owner: dict) -> bytes | None:
    """Bindet den Absenzbeleg bytegenau an den Transaktions-Owner."""
    try:
        nonce = str(owner.get("nonce", "")) if isinstance(owner, dict) else ""
        if (not _same_owner(owner, owner)
                or int(owner.get("pid", -1)) <= 0
                or int(owner.get("thread", -1)) <= 0
                or int(owner.get("created_ns", 0)) <= 0
                or len(nonce) != 32
                or any(ch not in "0123456789abcdef" for ch in nonce.lower())):
            return None
        return _ABSENCE_MARKER_PREFIX + _owner_bytes(owner)
    except Exception:
        return None


def _read_absence_marker(path=None) -> dict | None:
    """Liest nur den kanonischen, vollstaendigen Absenzbeleg.

    Der Marker ist sicherheitsrelevant: Ein frei formulierter/alter Marker darf
    niemals als Erlaubnis dienen, eine spaeter angelegte settings.conf zu
    loeschen.
    """
    try:
        p = Path(path or get_absence_marker_path())
        if not p.is_file() or p.stat().st_size > 4096:
            return None
        raw = p.read_bytes()
        if not raw.startswith(_ABSENCE_MARKER_PREFIX):
            return None
        value = json.loads(raw[len(_ABSENCE_MARKER_PREFIX):].decode("ascii"))
        if not isinstance(value, dict):
            return None
        owner = {
            "version": int(value.get("version", -1)),
            "pid": int(value.get("pid", -1)),
            "thread": int(value.get("thread", -1)),
            "nonce": str(value.get("nonce", "")),
            "created_ns": int(value.get("created_ns", 0)),
        }
        encoded = _absence_marker_bytes(owner)
        if encoded is None or raw != encoded:
            return None
        return owner
    except Exception:
        return None


def _owner_is_live(owner) -> bool | None:
    """True/False bei beweisbarem Zustand, None bei unbekannt (fail-closed)."""
    try:
        if not isinstance(owner, dict):
            return None
        pid = int(owner.get("pid", -1))
        thread_id = int(owner.get("thread", -1))
        if pid <= 0 or thread_id <= 0:
            return None
        if pid == os.getpid():
            # Zwei RipEngine-Instanzen leben im selben Prozess, aber in
            # verschiedenen Threads. Nur der tatsaechliche Owner-Thread zaehlt.
            for thread in threading.enumerate():
                try:
                    if thread.ident == thread_id and thread.is_alive():
                        return True
                except Exception:
                    continue
            return False
        if os.name == "nt":
            import ctypes
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            open_process = kernel32.OpenProcess
            open_process.argtypes = [ctypes.c_uint32, ctypes.c_int,
                                     ctypes.c_uint32]
            open_process.restype = ctypes.c_void_p
            get_exit_code = kernel32.GetExitCodeProcess
            get_exit_code.argtypes = [ctypes.c_void_p,
                                      ctypes.POINTER(ctypes.c_uint32)]
            get_exit_code.restype = ctypes.c_int
            close_handle = kernel32.CloseHandle
            close_handle.argtypes = [ctypes.c_void_p]
            close_handle.restype = ctypes.c_int
            handle = open_process(0x1000, 0, pid)  # QUERY_LIMITED_INFORMATION
            if not handle:
                err = ctypes.get_last_error()
                if err == 87:       # ERROR_INVALID_PARAMETER: PID existiert nicht
                    return False
                if err == 5:        # ACCESS_DENIED: Systemprozess lebt
                    return True
                return None
            try:
                code = ctypes.c_uint32(0)
                if not get_exit_code(handle, ctypes.byref(code)):
                    return None
                return code.value == 259  # STILL_ACTIVE
            finally:
                close_handle(handle)
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except Exception:
            return None
    except Exception:
        return None


def _create_owner_lock(path) -> dict | None:
    """Erzeugt den Besitzer-Lock atomar per O_EXCL. Genau ein Aufrufer gewinnt."""
    fd = None
    created = False
    p = None
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        owner = _new_owner()
        fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        created = True
        with os.fdopen(fd, "wb") as fh:
            fd = None
            fh.write(_owner_bytes(owner))
            fh.flush()
            os.fsync(fh.fileno())
        if not _same_owner(_read_lock_owner(p), owner):
            raise OSError("Besitzer-Lock konnte nicht verifiziert werden")
        _remember_owner(p, owner)
        return owner
    except Exception:
        try:
            if fd is not None:
                os.close(fd)
        except Exception:
            pass
        if created and p is not None:
            try:
                p.unlink()
            except Exception:
                pass
        return None


def _owned_lock(path) -> dict | None:
    try:
        local = _local_owners().get(_path_key(path))
        disk = _read_lock_owner(path)
        return dict(local) if _same_owner(local, disk) else None
    except Exception:
        return None


def _remove_matching_lock(path, owner) -> bool:
    """Entfernt nur exakt den zuvor gelesenen Lock (nie einen neuen Owner)."""
    try:
        p = Path(path)
        if not _same_owner(_read_lock_owner(p), owner):
            return False
        p.unlink()
        if p.exists():
            return False
        _forget_owner(p, owner)
        return True
    except Exception:
        return False


def _atomic_create_bytes(path: Path, data: bytes) -> bool:
    """Publiziert eine vollstaendige Datei atomar und ohne Clobber. Wirft nie."""
    staged = None
    try:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        staged = target.with_name(
            f".{target.name}.{os.getpid()}.{threading.get_ident()}."
            f"{uuid.uuid4().hex}.pending")
        if not _atomic_write_bytes(staged, bytes(data)):
            return False
        # Unter Windows ersetzt os.rename kein vorhandenes Ziel und funktioniert
        # auch auf umgeleitetem APPDATA ohne Hardlink-Unterstuetzung. Auf POSIX
        # liefert Hardlink+Unlink denselben atomaren No-Clobber-Vertrag.
        if os.name == "nt":
            os.rename(str(staged), str(target))
            staged = None
        else:
            os.link(str(staged), str(target))
        return target.is_file() and target.read_bytes() == bytes(data)
    except Exception:
        return False
    finally:
        try:
            if staged is not None and staged.exists():
                staged.unlink()
        except Exception:
            pass


def _acquire_recovery_lock() -> dict | None:
    """Serialisiert die Uebernahme eines nachweislich verwaisten Owners."""
    try:
        path = _get_recovery_lock_path()
        owned = _owned_lock(path)
        if owned is not None:
            return owned
        if path.exists():
            stale = _read_lock_owner(path)
            if stale is None or _owner_is_live(stale) is not False:
                return None
            if not _remove_matching_lock(path, stale):
                return None
        return _create_owner_lock(path)
    except Exception:
        return None


def _write_access_allowed() -> bool:
    """Direkte Writes sind ohne Transaktion oder nur fuer deren Owner erlaubt."""
    try:
        lock = get_transaction_lock_path()
        if _get_recovery_lock_path().exists():
            return False
        if lock.exists():
            return _owned_lock(lock) is not None
        # Legacy-/Crash-Artefakte ohne Lock muessen zuerst restauriert werden.
        return not (get_backup_path().exists()
                    or get_absence_marker_path().exists()
                    or get_owned_state_path().exists())
    except Exception:
        return False


def _atomic_write_bytes(path: Path, data: bytes) -> bool:
    """Schreibt Bytes ueber eine Datei im selben Ordner atomar. Wirft nie."""
    tmp = None
    try:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp",
                                   dir=str(target.parent))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, target)
            return True
        finally:
            try:
                if tmp and os.path.exists(tmp):
                    os.unlink(tmp)
            except Exception:
                pass
    except Exception:
        return False


def _content_digest(data: bytes) -> str:
    try:
        return hashlib.sha256(bytes(data)).hexdigest()
    except Exception:
        return ""


def _owned_state_bytes(data: bytes, owner: dict) -> bytes | None:
    """Serialisiert den Commit-Beleg, gebunden an den Lock-Owner."""
    try:
        digest = _content_digest(data)
        nonce = str(owner.get("nonce", "")) if isinstance(owner, dict) else ""
        if not digest or not nonce:
            return None
        payload = {
            "version": _OWNED_STATE_VERSION,
            "sha256": digest,
            "size": len(data),
            "owner_nonce": nonce,
        }
        return (json.dumps(payload, ensure_ascii=True, sort_keys=True,
                           separators=(",", ":")) + "\n").encode("ascii")
    except Exception:
        return None


def _read_owned_state(path=None) -> dict | None:
    """Liest nur einen vollstaendig plausiblen Commit-Beleg."""
    try:
        p = Path(path or get_owned_state_path())
        if not p.is_file() or p.stat().st_size > 4096:
            return None
        value = json.loads(p.read_text(encoding="ascii"))
        if not isinstance(value, dict):
            return None
        version = int(value.get("version", -1))
        size = int(value.get("size", -1))
        digest = str(value.get("sha256", "")).lower()
        nonce = str(value.get("owner_nonce", ""))
        if (version != _OWNED_STATE_VERSION or size < 0 or not nonce
                or len(digest) != 64
                or any(ch not in "0123456789abcdef" for ch in digest)):
            return None
        return {"version": version, "size": size, "sha256": digest,
                "owner_nonce": nonce}
    except Exception:
        return None


def _path_matches_owned_state(path, state) -> bool:
    """True nur bei bytegenauem Read-back des transaktionseigenen Commits."""
    try:
        if not isinstance(state, dict):
            return False
        p = Path(path)
        if not p.is_file() or p.stat().st_size != int(state.get("size", -1)):
            return False
        data = p.read_bytes()
        return (len(data) == int(state.get("size", -1))
                and _content_digest(data) == str(state.get("sha256", "")))
    except Exception:
        return False


def _publish_owned_state(data: bytes, owner: dict) -> bool:
    """Publiziert und verifiziert den Beleg vor dem settings.conf-Commit."""
    try:
        encoded = _owned_state_bytes(data, owner)
        if encoded is None:
            return False
        path = get_owned_state_path()
        if not _atomic_write_bytes(path, encoded):
            return False
        state = _read_owned_state(path)
        return (state is not None
                and state["sha256"] == _content_digest(data)
                and state["size"] == len(data)
                and state["owner_nonce"] == str(owner.get("nonce", "")))
    except Exception:
        return False


def backup_settings() -> bool:
    """Startet eine Restore-faehige Transaktion fuer settings.conf.

    Auch das Fehlen der Originaldatei wird als Marker gesichert. Vorhandene
    Transaktionsartefakte werden nie ueberschrieben. Ein atomarer Besitzer-Lock
    verhindert, dass Haupt- und Batch-Engine dieselbe globale settings.conf bzw.
    das Fortschrittsjournal gleichzeitig benutzen. Wirft nie.
    """
    with _TRANSACTION_MUTEX:
        owner = None
        artifact = None
        success = False
        try:
            src = get_settings_path()
            bak = get_backup_path()
            absent = get_absence_marker_path()
            owned_state = get_owned_state_path()
            lock = get_transaction_lock_path()
            recovery = _get_recovery_lock_path()
            src.parent.mkdir(parents=True, exist_ok=True)
            if (bak.exists() or absent.exists() or owned_state.exists()
                    or lock.exists()
                    or recovery.exists()):
                return False

            owner = _create_owner_lock(lock)
            if owner is None:
                return False
            # Recheck nach dem atomaren Gewinn: kein vor dem Lock gestarteter
            # Legacy-/Recovery-Schritt darf von uns ueberfahren werden.
            if (bak.exists() or absent.exists() or owned_state.exists()
                    or recovery.exists()):
                return False

            if src.exists():
                if not _atomic_create_bytes(bak, src.read_bytes()):
                    return False
                artifact = bak
            else:
                marker = _absence_marker_bytes(owner)
                if marker is None:
                    return False
                if not _atomic_create_bytes(absent, marker):
                    return False
                artifact = absent
                # Ein externes Programm koennte die Datei zwischen exists() und
                # dem Marker angelegt haben. Dann spaeter niemals loeschen.
                if src.exists():
                    return False
            success = True
            return True
        except Exception:
            return False
        finally:
            if not success and owner is not None:
                artifact_gone = True
                if artifact is not None:
                    try:
                        artifact.unlink()
                        artifact_gone = not artifact.exists()
                    except Exception:
                        artifact_gone = False
                if artifact_gone:
                    _remove_matching_lock(get_transaction_lock_path(), owner)


def restore_settings() -> bool:
    """Stellt den Ausgangszustand her und entfernt alle Transaktionsartefakte.

    Ein fremder lebender Owner wird niemals angetastet. Ist dessen Prozess bzw.
    Owner-Thread nachweislich beendet, darf Crash-Recovery die Transaktion unter
    einem eigenen Recovery-Lock zu Ende fuehren. Wirft nie.
    """
    with _TRANSACTION_MUTEX:
        recovery_owner = None
        result = False
        try:
            dst = get_settings_path()
            bak = get_backup_path()
            absent = get_absence_marker_path()
            owned_state_path = get_owned_state_path()
            lock = get_transaction_lock_path()
            recovery = _get_recovery_lock_path()

            disk_owner = _read_lock_owner(lock) if lock.exists() else None
            own_owner = _owned_lock(lock) if lock.exists() else None

            if lock.exists():
                # Ein beschaedigter Lock kann zu einem lebenden Prozess gehoeren:
                # ohne beweisbaren Owner niemals raten oder Artefakte anfassen.
                if disk_owner is None:
                    return False
                if own_owner is None:
                    if _owner_is_live(disk_owner) is not False:
                        return False
                    recovery_owner = _acquire_recovery_lock()
                    if recovery_owner is None:
                        return False
                    # Zwischen Liveness-Check und Recovery-Lock koennte ein neuer
                    # Owner erschienen sein. Nur exakt den alten Lock uebernehmen.
                    if (not _same_owner(_read_lock_owner(lock), disk_owner)
                            or _owner_is_live(disk_owner) is not False):
                        return False
                elif recovery.exists():
                    # Ein Recovery-Owner darf nie parallel zum lebenden Owner
                    # schreiben, auch wenn dieser Thread seinen Token noch kennt.
                    return False
            else:
                _forget_owner(lock)
                # Backup/Absent ohne Lock stammt von einer alten Version oder von
                # einem Crash vor Einfuehrung des Owner-Locks.
                if (bak.exists() or absent.exists()
                        or owned_state_path.exists() or recovery.exists()):
                    recovery_owner = _acquire_recovery_lock()
                    if recovery_owner is None:
                        return False
                    if lock.exists():
                        return False
                else:
                    return True

            if bak.exists() and absent.exists():
                return False

            expected_owner = own_owner or disk_owner
            if absent.exists():
                marker_owner = _read_absence_marker(absent)
                # Ohne den kanonischen, exakt zum Lock passenden Absenzbeleg
                # ist der urspruengliche Zustand nicht beweisbar. Nichts
                # anfassen; insbesondere keine inzwischen angelegte Datei.
                if (marker_owner is None or expected_owner is None
                        or not _same_owner(marker_owner, expected_owner)):
                    return False

            # Neue Transaktionen belegen vor jedem Commit den exakten Inhalt,
            # den Ultra selbst publizieren will. Weicht settings.conf jetzt ab,
            # hat sie ein anderes Programm oder der Benutzer geaendert: dann
            # weder ueberschreiben noch loeschen und das Backup aufbewahren.
            state = None
            if owned_state_path.exists():
                state = _read_owned_state(owned_state_path)
                if state is None:
                    return False
                if (expected_owner is None
                        or state["owner_nonce"]
                        != str(expected_owner.get("nonce", ""))):
                    return False
                if bak.exists():
                    original = bak.read_bytes()
                    unchanged_original = (
                        dst.is_file() and dst.read_bytes() == original)
                    if (not _path_matches_owned_state(dst, state)
                            and not unchanged_original):
                        return False
                elif absent.exists():
                    if (dst.exists()
                            and not _path_matches_owned_state(dst, state)):
                        return False
                else:
                    # Ein Commit-Beleg ohne Ausgangszustand ist unvollstaendig.
                    return False

            if bak.exists():
                original = bak.read_bytes()
                if not _atomic_write_bytes(dst, original):
                    return False
                if not dst.is_file() or dst.read_bytes() != original:
                    return False
                bak.unlink()  # Backup erst nach erfolgreichem Restore entfernen.
                if bak.exists():
                    return False
            elif absent.exists():
                if dst.exists():
                    # Ein Absenzmarker allein ist niemals eine
                    # Loesch-Erlaubnis. Nur exakt der von dieser Transaktion
                    # belegte und unveraenderte Inhalt darf entfernt werden.
                    if (state is None
                            or not _path_matches_owned_state(dst, state)):
                        return False
                    dst.unlink()
                absent.unlink()
                if dst.exists() or absent.exists():
                    return False

            if owned_state_path.exists():
                owned_state_path.unlink()
                if owned_state_path.exists():
                    return False

            if lock.exists():
                expected = own_owner or disk_owner
                if expected is None or not _remove_matching_lock(lock, expected):
                    return False
            result = True
        except Exception:
            result = False
        finally:
            if recovery_owner is not None:
                released = _remove_matching_lock(
                    _get_recovery_lock_path(), recovery_owner)
                result = bool(result and released)
        return result


def has_backup() -> bool:
    try:
        return (get_backup_path().exists() or
                get_absence_marker_path().exists() or
                get_owned_state_path().exists() or
                get_transaction_lock_path().exists() or
                _get_recovery_lock_path().exists())
    except Exception:
        return False


def write_settings(sel_string: str = "+sel:all",
                   beta_key: str | None = None,
                   preserve_existing: bool = True,
                   drive_speed: str = "") -> bool:
    """
    Schreibt MakeMKV settings.conf.
    - sel_string: DefaultSelectionString
    - beta_key:   Wenn angegeben, wird app_Key gesetzt
    - preserve_existing: Bestehende Einträge (außer den gesetzten) behalten
    - drive_speed: Optionales Laufwerks-Tempo (MakeMKVs app_DriveSpeed, Format
      "0=N", N = MB/s; z.B. "0=8" ≈ 2x für schwache/externe USB-Laufwerke oder
      zerkratzte Discs). LEER = nicht anfassen (MakeMKV-Standard = Maximum);
      dann bleibt ein evtl. vorhandener Wert erhalten. Beeinflusst NUR die
      Lese-Zuverlässigkeit, nie die 1:1-Daten.

    WICHTIG: UTF-8 OHNE BOM – MakeMKV ignoriert BOM!
    """
    with _TRANSACTION_MUTEX:
        return _write_settings_locked(
            sel_string=sel_string, beta_key=beta_key,
            preserve_existing=preserve_existing, drive_speed=drive_speed)


def _write_settings_locked(sel_string: str = "+sel:all",
                           beta_key: str | None = None,
                           preserve_existing: bool = True,
                           drive_speed: str = "") -> bool:
    """Implementierung unter dem prozessinternen Transaktions-Mutex."""
    try:
        if not _write_access_allowed():
            return False
        drive_speed = (drive_speed or "").strip()
        settings_dir = get_settings_path().parent
        settings_path = get_settings_path()
        transaction_owner = (_owned_lock(get_transaction_lock_path())
                             if get_transaction_lock_path().exists() else None)
        absence_transaction = False
        if transaction_owner is not None and get_absence_marker_path().exists():
            marker_owner = _read_absence_marker(get_absence_marker_path())
            if (marker_owner is None
                    or not _same_owner(marker_owner, transaction_owner)
                    or get_backup_path().exists()):
                return False
            absence_transaction = True
            # Die Datei fehlte beim Backup. Taucht sie danach auf, gehoert sie
            # nicht zu Ultra und darf weder eingelesen noch als eigener Commit
            # beansprucht werden. Der eigentliche Commit unten bleibt trotzdem
            # atomar no-clobber, damit auch ein spaeteres Rennen sicher endet.
            if settings_path.exists():
                return False
        settings_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        return False

    existing_lines = []
    try:
        if (preserve_existing and not absence_transaction
                and settings_path.exists()):
            sz = settings_path.stat().st_size
            if sz > 1024 * 1024:  # > 1 MB = kaputt
                # Erst eine atomare Rettungskopie erstellen. Schlaegt das fehl,
                # bleibt die grosse Originaldatei unangetastet.
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                corrupt_backup = settings_path.with_suffix(
                    f".conf.kaputt_{stamp}")
                if not _atomic_write_bytes(corrupt_backup,
                                           settings_path.read_bytes()):
                    return False
            else:
                existing_lines = settings_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return False

    new_lines = []
    had_bd  = False
    had_dvd = False
    had_sel = False
    had_key = False
    had_speed = False

    for line in existing_lines:
        stripped = line.strip()
        if stripped.startswith("app_BDRipSpeed"):
            new_lines.append("app_BDRipSpeed = 0")
            had_bd = True
        elif stripped.startswith("app_DVDRipSpeed"):
            new_lines.append("app_DVDRipSpeed = 0")
            had_dvd = True
        elif stripped.startswith("app_DriveSpeed"):
            # Nur ersetzen, wenn der Nutzer ein Tempo gewaehlt hat; sonst die
            # vorhandene Zeile UNVERAENDERT behalten (nicht ungefragt kappen).
            if drive_speed:
                new_lines.append(f"app_DriveSpeed = {drive_speed}")
                had_speed = True
            else:
                new_lines.append(line)
        elif stripped.startswith("app_DefaultSelectionString"):
            new_lines.append(f"app_DefaultSelectionString = {sel_string}")
            had_sel = True
        elif stripped.startswith("app_PreferredLanguage"):
            pass  # NICHT schreiben!
        elif stripped.startswith("app_Key") and beta_key:
            new_lines.append(f"app_Key = {beta_key}")
            had_key = True
        else:
            new_lines.append(line)

    if not had_bd:  new_lines.append("app_BDRipSpeed = 0")
    if not had_dvd: new_lines.append("app_DVDRipSpeed = 0")
    if not had_sel: new_lines.append(f"app_DefaultSelectionString = {sel_string}")
    if beta_key and not had_key:
        new_lines.append(f"app_Key = {beta_key}")
    # Laufwerks-Tempo nur schreiben, wenn gewaehlt (leer = MakeMKV-Standard/Max)
    if drive_speed and not had_speed:
        new_lines.append(f"app_DriveSpeed = {drive_speed}")

    content = "\n".join(new_lines) + "\n"
    content_bytes = content.encode("utf-8")
    try:
        # Owner noch einmal unmittelbar vor dem Commit pruefen. So kann weder
        # Restore noch eine neue Transaktion waehrend des Parsens dazwischenfunken.
        if not _write_access_allowed():
            return False
        if transaction_owner is not None:
            if not _same_owner(
                    _owned_lock(get_transaction_lock_path()),
                    transaction_owner):
                return False
            # Bei vorhandenem Ausgangsbestand bleibt der Beleg vor dem
            # ersetzenden Commit. Im Absenzpfad muss dagegen zuerst der atomare
            # No-Clobber-Commit gewinnen: Sonst koennte ein fremder Gewinner mit
            # zufaellig identischen Bytes spaeter fuer unseren Commit gehalten
            # und beim Restore geloescht werden.
            if (not absence_transaction
                    and not _publish_owned_state(
                        content_bytes, transaction_owner)):
                return False
        elif get_owned_state_path().exists():
            return False
        # UTF-8 OHNE BOM  (encoding="utf-8" schreibt ohne BOM in Python)
        if absence_transaction:
            # Kein exists()+replace: _atomic_create_bytes publiziert unter
            # Windows per Rename ohne Ersetzen (sonst Link+Unlink). Gewinnt
            # zwischenzeitlich eine Fremddatei, bleibt sie unangetastet.
            committed = _atomic_create_bytes(settings_path, content_bytes)
        else:
            committed = _atomic_write_bytes(settings_path, content_bytes)
        if not committed:
            return False
        if (absence_transaction and transaction_owner is not None
                and not _publish_owned_state(
                    content_bytes, transaction_owner)):
            # Crash/Fehler zwischen Commit und Beleg bleibt bewusst
            # fail-closed: Die Datei wird ohne Beleg niemals geloescht.
            return False
        return (settings_path.is_file()
                and settings_path.read_bytes() == content_bytes)
    except Exception:
        return False


def check_makemkv_license(makemkv_exe: str) -> tuple[bool, str]:
    """
    Prüft ob MakeMKV lizenziert ist.
    Gibt (licensed: bool, info: str) zurück.
    """
    import subprocess
    try:
        r = subprocess.run(
            [makemkv_exe, "-r", "--noscan", "info", "dev:"],
            capture_output=True, text=True, timeout=10,
            creationflags=0x08000000   # CREATE_NO_WINDOW
        )
        out = r.stdout + r.stderr
        if "APP:NoKey" in out or "evaluation" in out.lower():
            return False, "Beta/Demo-Modus"
        if "MSG:3028" in out or "registered" in out.lower():
            return True, "Registriert"
        return True, "OK"
    except Exception as e:
        return False, str(e)


def set_beta_key(makemkv_exe: str, key: str) -> bool:
    """Trägt Beta-Key in MakeMKV ein."""
    return write_settings(beta_key=key)
