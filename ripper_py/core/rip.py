"""Defensiver Legacy-Wrapper fuer MakeMKV-Backup und Titel-Rips.

Die oeffentlichen Funktionen folgen dem Core-Contract und werfen nie. Ein
Titel gilt nur mit verifiziertem Completion-Marker als fertig. MakeMKV schreibt
zunaechst in ein titelbezogenes Staging-Verzeichnis; erst ein erfolgreicher,
plausibler MKV-Output wird atomar an den endgueltigen Ort verschoben.
"""

import json
import hashlib
import math
import os
import shutil
import stat as statmod
import subprocess
import tempfile
import uuid
from pathlib import Path

try:                                  # als Paket importiert (ripper_py.core.rip)
    from . import manifest as _manifest
except ImportError:                   # standalone (Verzeichnis 'core' auf sys.path)
    import manifest as _manifest


BACKUP_MARKER = ".backup_complete"
RIP_MARKER_SUFFIX = ".complete"
_BACKUP_MARKER_TEXT = "ok\n"
_MKV_MAGIC = b"\x1a\x45\xdf\xa3"
_SEGMENT_MAGIC = b"\x18\x53\x80\x67"
_MIN_MKV_BYTES = 64 * 1024

_MAKEMKV_PATHS = (
    r"C:\Program Files (x86)\MakeMKV\makemkvcon64.exe",
    r"C:\Program Files\MakeMKV\makemkvcon64.exe",
    r"C:\Program Files (x86)\MakeMKV\makemkvcon.exe",
    r"C:\Program Files\MakeMKV\makemkvcon.exe",
)


def _safe_text(value):
    try:
        if value is None:
            return None
        if isinstance(value, os.PathLike):
            value = os.fspath(value)
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return str(value)
    except Exception:
        return None


def _safe_path(value):
    try:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        path = Path(value)
        if not str(path).strip():
            return None
        return path
    except Exception:
        return None


def _nonnegative_int(value):
    """Konservative Ganzzahl-Konvertierung; bool und Bruchteile sind ungueltig."""
    try:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value if value >= 0 else None
        if isinstance(value, float):
            if not math.isfinite(value) or not value.is_integer():
                return None
            value = int(value)
            return value if value >= 0 else None
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped or not stripped.lstrip("+").isdigit():
                return None
            value = int(stripped, 10)
            return value if value >= 0 else None
    except Exception:
        pass
    return None


def _safe_timeout(value, default):
    try:
        if isinstance(value, bool):
            return default
        timeout = float(value)
        return timeout if math.isfinite(timeout) and timeout > 0 else default
    except Exception:
        return default


def _tail(value, limit):
    text = _safe_text(value) or ""
    return text.strip()[-limit:]


def _stat_signature(path):
    try:
        stat = Path(path).stat()
        return (stat.st_dev, stat.st_ino, stat.st_size,
                stat.st_mtime_ns, stat.st_ctime_ns)
    except Exception:
        return None


def _write_verified(path, text):
    """Schreiben plus Read-back; ein stiller No-op zaehlt nicht als Erfolg."""
    try:
        target = Path(path)
        before = _stat_signature(target)
        _manifest.atomic_write_text(target, text)
        after = _stat_signature(target)
        if after is None or (before is not None and after == before):
            return False
        return target.read_text(encoding="utf-8") == text
    except Exception:
        return False


def find_makemkvcon(explicit=None):
    """Pfad zu makemkvcon: explizit vor Standardpfaden. Wirft nie."""
    try:
        candidates = []
        if explicit is not None:
            candidates.append(explicit)
        candidates.extend(_MAKEMKV_PATHS)
        for candidate in candidates:
            try:
                path = Path(candidate)
                if path.is_file():
                    return str(path)
            except Exception:
                continue
    except Exception:
        pass
    return None


def _default_runner(cmd, timeout_s):
    """Fuehrt den Prozess aus. -> (returncode, stdout_text). Wirft nie."""
    try:
        cp = subprocess.run(cmd, capture_output=True, text=True,
                            encoding="utf-8", errors="replace",
                            timeout=timeout_s)
        return cp.returncode, (cp.stdout or "") + (cp.stderr or "")
    except subprocess.TimeoutExpired:
        return -1, "TIMEOUT nach %s s" % timeout_s
    except Exception as exc:
        return -2, "%s: %s" % (type(exc).__name__, exc)


def _invoke_runner(runner, cmd, timeout_s):
    try:
        run = runner if runner is not None else _default_runner
        if not callable(run):
            return -2, "ungueltiger Prozess-Runner"
        result = run(cmd, timeout_s)
        if not isinstance(result, (tuple, list)) or len(result) < 2:
            return -2, "ungueltiges Runner-Ergebnis"
        rc = result[0]
        if isinstance(rc, bool):
            rc = int(rc)
        elif not isinstance(rc, int):
            rc = int(rc)
        return rc, _safe_text(result[1]) or ""
    except Exception as exc:
        return -2, "%s: %s" % (type(exc).__name__, exc)


def info(source, exe=None, timeout_s=600, runner=None):
    """``makemkvcon -r info`` -> ``(ok, raw_text)``. Wirft nie."""
    try:
        exe_path = find_makemkvcon(exe)
        source_text = _safe_text(source)
        if not exe_path:
            return False, "makemkvcon nicht gefunden"
        if source_text is None:
            return False, "ungueltige Quelle"
        rc, out = _invoke_runner(
            runner, [exe_path, "-r", "info", source_text],
            _safe_timeout(timeout_s, 600))
        return rc == 0 and "TINFO:" in out, out
    except Exception:
        return False, "ungueltige Eingabe"


def _playlist_ready(dest):
    try:
        playlist = Path(dest) / "BDMV" / "PLAYLIST"
        return playlist.is_dir() and any(playlist.glob("*.mpls"))
    except Exception:
        return False


def _backup_complete(dest):
    try:
        marker = Path(dest) / BACKUP_MARKER
        return (_playlist_ready(dest)
                and marker.is_file()
                and marker.read_text(encoding="utf-8").strip() == "ok")
    except Exception:
        return False


def backup(source, dest_dir, exe=None, timeout_s=7200, runner=None, decrypt=True):
    """Erstellt ein Disc-Backup; Marker und Playlist belegen Completion."""
    dest = _safe_path(dest_dir)
    dest_text = _safe_text(dest) or ""
    try:
        if dest is None:
            return {"ok": False, "skipped": False, "dest": dest_text,
                    "error": "ungueltiges Zielverzeichnis"}
        marker = dest / BACKUP_MARKER
        if _backup_complete(dest):
            return {"ok": True, "skipped": True, "dest": str(dest), "error": ""}

        exe_path = find_makemkvcon(exe)
        source_text = _safe_text(source)
        if not exe_path:
            return {"ok": False, "skipped": False, "dest": str(dest),
                    "error": "makemkvcon nicht gefunden"}
        if source_text is None:
            return {"ok": False, "skipped": False, "dest": str(dest),
                    "error": "ungueltige Quelle"}
        try:
            dest.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            return {"ok": False, "skipped": False, "dest": str(dest),
                    "error": "Ziel nicht anlegbar: %s" % _tail(exc, 300)}

        cmd = [exe_path, "-r", "backup"]
        if bool(decrypt):
            cmd.append("--decrypt")
        cmd += [source_text, str(dest)]
        rc, out = _invoke_runner(runner, cmd, _safe_timeout(timeout_s, 7200))
        if rc != 0 or not _playlist_ready(dest):
            return {"ok": False, "skipped": False, "dest": str(dest),
                    "error": _tail(out, 500) or "Backup unvollstaendig"}
        if not _write_verified(marker, _BACKUP_MARKER_TEXT):
            return {"ok": False, "skipped": False, "dest": str(dest),
                    "error": "Completion-Marker konnte nicht geschrieben werden"}
        return {"ok": True, "skipped": False, "dest": str(dest), "error": ""}
    except Exception as exc:
        return {"ok": False, "skipped": False, "dest": dest_text,
                "error": "ungueltige Eingabe: %s" % _tail(exc, 300)}


def _safe_output_name(value):
    text = _safe_text(value)
    try:
        if not text or text in (".", ".."):
            return None
        if text.endswith((" ", ".")):
            return None
        if any(ord(char) < 32 or char in '<>:"/\\|?*' for char in text):
            return None
        if Path(text).name != text or Path(text).is_absolute():
            return None
        device = text.split(".", 1)[0].rstrip(" .").upper()
        reserved = {"CON", "PRN", "AUX", "NUL",
                    *(f"COM{i}" for i in range(1, 10)),
                    *(f"LPT{i}" for i in range(1, 10))}
        if device in reserved:
            return None
        return text
    except Exception:
        return None


def _valid_mkv(path):
    try:
        target = Path(path)
        identity = _regular_file_identity(target)
        if identity is None or identity[2] < _MIN_MKV_BYTES:
            return False
        with target.open("rb") as handle:
            header = handle.read(min(identity[2], 1024 * 1024))
        return (header.startswith(_MKV_MAGIC)
                and _SEGMENT_MAGIC in header[len(_MKV_MAGIC):])
    except Exception:
        return False


def _regular_file_identity(path):
    """Identitaet einer regulaeren Datei ohne Symlink-Folgen; sonst ``None``."""
    try:
        result = os.stat(str(Path(path)), follow_symlinks=False)
        if not statmod.S_ISREG(result.st_mode):
            return None
        return (int(result.st_dev), int(result.st_ino), int(result.st_size),
                int(result.st_mtime_ns))
    except Exception:
        return None


def _sha256_file(path):
    """SHA-256 nur bei stabiler regulaerer Datei; sonst ``None``."""
    try:
        target = Path(path)
        before = _regular_file_identity(target)
        if before is None:
            return None
        digest = hashlib.sha256()
        with target.open("rb") as handle:
            while True:
                block = handle.read(1024 * 1024)
                if not block:
                    break
                digest.update(block)
        if _regular_file_identity(target) != before:
            return None
        return digest.hexdigest()
    except Exception:
        return None


def _validate_complete_mkv(path, mkvmerge=None, ffmpeg=None, validator=None):
    """Container-/Paketprüfung mit injizierbarem Test-Validator. Wirft nie."""
    try:
        target = Path(path)
        if not _valid_mkv(target):
            return False, "MKV-Struktur ist nicht plausibel"
        if validator is not None:
            result = validator(target)
            if isinstance(result, tuple):
                ok = result[0] is True if result else False
                detail = str(result[1] or "") if len(result) > 1 else ""
            else:
                ok, detail = result is True, ""
            return (True, "") if ok else (
                False, detail or "injizierte Medienpruefung fehlgeschlagen")

        try:
            from .utils import detect_mkvmerge
            from .thumbs import detect_ffmpeg
            from .postprocess import validate_media_output
        except ImportError:
            from utils import detect_mkvmerge
            from thumbs import detect_ffmpeg
            from postprocess import validate_media_output
        merge_tool = str(mkvmerge or "").strip() or detect_mkvmerge()
        ffmpeg_tool = str(ffmpeg or "").strip() or detect_ffmpeg()
        ok, error = validate_media_output(
            target, merge_tool, ffmpeg_tool, source_path=None)
        return (True, "") if ok is True else (
            False, str(error or "Medienpruefung nicht vollstaendig"))
    except Exception as exc:
        return False, f"Medienpruefung nicht ausfuehrbar: {type(exc).__name__}: {exc}"


def _move_no_replace(source, target):
    """Publiziert eine Datei no-clobber und identitaetsgeprueft."""
    src, dst = Path(source), Path(target)
    identity = _regular_file_identity(src)
    if identity is None:
        raise OSError("Staging-Datei ist nicht regulaer")
    if os.path.lexists(str(dst)):
        raise FileExistsError(f"Ziel ist bereits belegt: {dst.name}")
    if os.name == "nt":
        os.rename(str(src), str(dst))
        if (_regular_file_identity(dst) != identity
                or os.path.lexists(str(src))):
            raise OSError("No-Clobber-Publish nicht verifizierbar")
        return

    anchor = src.with_name(f".{src.name}.anchor-{uuid.uuid4().hex}")
    try:
        os.link(str(src), str(anchor), follow_symlinks=False)
        os.link(str(src), str(dst), follow_symlinks=False)
        src.unlink()
        if (_regular_file_identity(dst) != identity
                or os.path.lexists(str(src))):
            if (not os.path.lexists(str(src))
                    and _regular_file_identity(anchor) == identity):
                try:
                    os.link(str(anchor), str(src), follow_symlinks=False)
                except Exception:
                    pass
            raise OSError("No-Clobber-Publish nicht verifizierbar")
    finally:
        try:
            anchor_id = _regular_file_identity(anchor)
            if (anchor_id is not None
                    and anchor_id in (_regular_file_identity(src),
                                      _regular_file_identity(dst))):
                anchor.unlink()
        except Exception:
            pass


def _output_key(dest, out_name):
    """Windows-kanonischer Zielschluessel, unabhaengig vom Testsystem."""
    try:
        return str((Path(dest) / str(out_name)).resolve(strict=False)).casefold()
    except Exception:
        return None


def _rip_marker(target):
    return Path(target).with_name(Path(target).name + RIP_MARKER_SUFFIX)


def _marker_text(target, tid, out_name):
    stat = Path(target).stat()
    digest = _sha256_file(target)
    if digest is None:
        raise OSError("Datei-Hash nicht stabil lesbar")
    return json.dumps({
        "version": 2,
        "tid": tid,
        "out_name": out_name,
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "sha256": digest,
    }, ensure_ascii=False, sort_keys=True) + "\n"


def _rip_complete(target, tid, out_name):
    try:
        target = Path(target)
        if not _valid_mkv(target):
            return False
        marker_data = json.loads(_rip_marker(target).read_text(encoding="utf-8"))
        stat = target.stat()
        if not (isinstance(marker_data, dict)
                and marker_data.get("version") == 2
                and marker_data.get("tid") == tid
                and marker_data.get("out_name") == out_name
                and marker_data.get("size") == stat.st_size
                and marker_data.get("mtime_ns") == stat.st_mtime_ns
                and isinstance(marker_data.get("sha256"), str)
                and len(marker_data["sha256"]) == 64):
            return False
        return _sha256_file(target) == marker_data["sha256"]
    except Exception:
        return False


def _remove_invalid_marker(target):
    try:
        marker = _rip_marker(target)
        marker.unlink(missing_ok=True)
        return not marker.exists()
    except Exception:
        return False


def _failed_result(tid, out_name, error):
    return {"tid": tid, "out_name": out_name,
            "status": "failed", "error": _tail(error, 300)}


def rip_titles(source, titles, dest_dir, exe=None, timeout_s=7200,
               minlength=None, runner=None, mkvmerge=None, ffmpeg=None,
               validator=None):
    """Rippt Titel ueber atomare Staging-Verzeichnisse. Wirft nie.

    Nur eine plausible MKV samt passendem Completion-Marker wird bei einem
    Neustart uebersprungen. Vorhandene, unmarkierte oder veraenderte Dateien
    und Marker bleiben fail-closed unangetastet.
    """
    try:
        dest = _safe_path(dest_dir)
        source_text = _safe_text(source)
        minimum = None if minlength is None else _nonnegative_int(minlength)
        if dest is None:
            return {"ok": False, "results": [],
                    "error": "ungueltiges Zielverzeichnis"}
        if source_text is None:
            return {"ok": False, "results": [], "error": "ungueltige Quelle"}
        if minlength is not None and minimum is None:
            return {"ok": False, "results": [],
                    "error": "ungueltige Mindestlaufzeit"}
        if titles is None:
            title_items = []
        elif isinstance(titles, (list, tuple)):
            title_items = titles
        else:
            return {"ok": False, "results": [], "error": "ungueltige Titelliste"}

        exe_path = find_makemkvcon(exe)
        if not exe_path:
            return {"ok": False, "results": [],
                    "error": "makemkvcon nicht gefunden"}
        try:
            dest.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            return {"ok": False, "results": [],
                    "error": "Ziel nicht anlegbar: %s" % _tail(exc, 300)}

        # Alle Zieldateien werden vor dem ersten externen Prozess auf
        # Windows-kanonische Kollisionen geprueft. Dadurch kann auch eine spaet
        # in der Liste stehende Dublette keinen bereits gerippten Titel ersetzen.
        key_counts = {}
        try:
            for item in title_items:
                if not isinstance(item, dict):
                    continue
                pre_tid = _nonnegative_int(item.get("tid"))
                pre_name = _safe_output_name(item.get("out_name"))
                if pre_tid is None or pre_name is None:
                    continue
                key = _output_key(dest, pre_name)
                if key is not None:
                    key_counts[key] = key_counts.get(key, 0) + 1
        except Exception:
            key_counts = {}
        duplicate_keys = {key for key, count in key_counts.items() if count > 1}

        results = []
        all_ok = True
        timeout = _safe_timeout(timeout_s, 7200)
        for title in title_items:
            tid = -1
            out_name = ""
            try:
                if not isinstance(title, dict):
                    raise ValueError("Titel ist kein Mapping")
                tid = _nonnegative_int(title.get("tid"))
                out_name = _safe_output_name(title.get("out_name"))
                if tid is None:
                    tid = -1
                    raise ValueError("ungueltige Titelnummer")
                if out_name is None:
                    out_name = ""
                    raise ValueError("ungueltiger Ausgabename")
            except Exception as exc:
                all_ok = False
                results.append(_failed_result(tid, out_name, exc))
                continue

            target = dest / out_name
            target_key = _output_key(dest, out_name)
            if target_key is None or target_key in duplicate_keys:
                all_ok = False
                results.append(_failed_result(
                    tid, out_name, "doppelter oder unklarer Ausgabe-Zielpfad"))
                continue
            if _rip_complete(target, tid, out_name):
                results.append({"tid": tid, "out_name": out_name,
                                "status": "skipped", "error": ""})
                continue
            marker = _rip_marker(target)
            if os.path.lexists(str(target)) or os.path.lexists(str(marker)):
                all_ok = False
                results.append(_failed_result(
                    tid, out_name,
                    "vorhandenes Ziel oder Completion-Marker ist nicht "
                    "eindeutig als fertig bestaetigt; nichts wurde veraendert"))
                continue

            stage_dir = None
            staged_target = None
            keep_validated_stage = False
            try:
                stage_dir = Path(tempfile.mkdtemp(
                    prefix=".rip-%d-" % tid, suffix=".partial", dir=str(dest)))
                cmd = [exe_path, "-r"]
                if minimum is not None:
                    cmd.append("--minlength=%d" % minimum)
                cmd += ["mkv", source_text, str(tid), str(stage_dir)]
                rc, out = _invoke_runner(runner, cmd, timeout)
                staged_target = stage_dir / out_name
                if rc != 0:
                    raise RuntimeError(_tail(out, 300) or "MakeMKV fehlgeschlagen")
                media_ok, media_error = _validate_complete_mkv(
                    staged_target, mkvmerge=mkvmerge, ffmpeg=ffmpeg,
                    validator=validator)
                if media_ok is not True:
                    raise RuntimeError(
                        media_error or "MakeMKV lieferte keine vollstaendige MKV")
                staged_identity = _regular_file_identity(staged_target)
                if staged_identity is None:
                    raise RuntimeError("Staging-MKV ist nicht sicher identifizierbar")
                keep_validated_stage = True
                _move_no_replace(staged_target, target)
                keep_validated_stage = False
                if _regular_file_identity(target) != staged_identity:
                    raise RuntimeError("Publizierte MKV wurde zwischenzeitlich ersetzt")
                marker_text = _marker_text(target, tid, out_name)
                if _regular_file_identity(target) != staged_identity:
                    raise RuntimeError("Publizierte MKV wurde vor Marker-Commit ersetzt")
                marker_stage = stage_dir / (out_name + RIP_MARKER_SUFFIX + ".pending")
                _manifest.atomic_write_text(marker_stage, marker_text)
                if (not marker_stage.is_file()
                        or marker_stage.read_text(encoding="utf-8") != marker_text):
                    raise RuntimeError("Completion-Marker konnte nicht vorbereitet werden")
                _move_no_replace(marker_stage, marker)
                if (_regular_file_identity(target) != staged_identity
                        or not _rip_complete(target, tid, out_name)):
                    raise RuntimeError("Completion-Marker konnte nicht geschrieben werden")
                results.append({"tid": tid, "out_name": out_name,
                                "status": "ripped", "error": ""})
            except Exception as exc:
                all_ok = False
                detail = str(exc)
                try:
                    if (keep_validated_stage and staged_target is not None
                            and _valid_mkv(staged_target)):
                        detail += ("; validierte Staging-Datei blieb erhalten: "
                                   f"{staged_target}")
                except Exception:
                    pass
                results.append(_failed_result(tid, out_name, detail))
            finally:
                if stage_dir is not None:
                    try:
                        if not (keep_validated_stage and staged_target is not None
                                and _valid_mkv(staged_target)):
                            shutil.rmtree(stage_dir, ignore_errors=True)
                    except Exception:
                        pass
        return {"ok": all_ok, "results": results}
    except Exception as exc:
        return {"ok": False, "results": [],
                "error": "ungueltige Eingabe: %s" % _tail(exc, 300)}


def write_rip_manifest(out_dir, source, backup_result, rip_result, raw_info=None):
    """Schreibt Rip-Artefakte und meldet nur verifizierte Dateien. Wirft nie."""
    written = []
    try:
        out_path = _safe_path(out_dir)
        if out_path is None:
            return written
        backup_data = backup_result if isinstance(backup_result, dict) else {}
        rip_data = rip_result if isinstance(rip_result, dict) else {}
        results = rip_data.get("results", [])
        if not isinstance(results, list):
            results = []
        source_text = _safe_text(source)
        if source_text is None:
            source_text = ""
        try:
            text = json.dumps({"source": source_text,
                               "backup": backup_data,
                               "titles": results},
                              ensure_ascii=False, indent=2)
        except Exception:
            text = None
        if text is not None and _write_verified(out_path / "rip_manifest.json", text):
            written.append("rip_manifest.json")

        if raw_info is not None:
            try:
                info_text = json.dumps({"raw": raw_info},
                                       ensure_ascii=False, indent=2)
            except Exception:
                info_text = None
            if (info_text is not None
                    and _write_verified(out_path / "makemkv_info.json", info_text)):
                written.append("makemkv_info.json")
    except Exception:
        pass
    return written
