"""Sicherer Mehrdatei-Commit für einen mit mkvmerge geteilten Gesamt-Rip."""
from __future__ import annotations

import json
import math
import os
import stat
import subprocess
import uuid
from pathlib import Path


_EBML_HEADER = b"\x1a\x45\xdf\xa3"
_SEGMENT_ID = b"\x18\x53\x80\x67"


def build_split_plan(durations, min_episode_seconds: float = 300.0):
    """Liefert ``(Grenzen_in_Sekunden, Episodenzahl)`` oder ``None``.

    Kurze Bumper werden nicht als Episoden gezaehlt, bleiben aber auf der
    echten Zeitleiste. Eine Grenze liegt jeweils direkt hinter einer langen
    Episode; kurze Einspieler davor gehoeren damit zur aktuellen, solche
    danach zur folgenden Episode. Wirft nie und raet bei kaputten Werten nie.
    """
    try:
        if isinstance(durations, (str, bytes, bytearray)):
            return None
        threshold = float(min_episode_seconds)
        if not math.isfinite(threshold) or threshold <= 0:
            return None
        clean = []
        for raw in durations:
            value = float(raw)
            if not math.isfinite(value) or value <= 0:
                return None
            clean.append(value)
        episode_count = sum(1 for value in clean if value >= threshold)
        if episode_count < 2:
            return None
        bounds = []
        elapsed = 0.0
        episodes_seen = 0
        for value in clean:
            elapsed += value
            if value >= threshold:
                episodes_seen += 1
                if episodes_seen < episode_count:
                    bounds.append(elapsed)
        if len(bounds) != episode_count - 1:
            return None
        return tuple(bounds), episode_count
    except Exception:
        return None


def _probe_part(path: Path, mkvmerge, ffmpeg=None) -> tuple[bool, str]:
    """Validiert Container und Pflichtspuren mit mkvmerge. Wirft nie."""
    try:
        executable = str(mkvmerge or "").strip()
        if not executable:
            return False, "mkvmerge fuer Strukturpruefung fehlt"
        result = subprocess.run(
            [executable, "--identify", "--identification-format", "json",
             str(path)],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=60,
            creationflags=0x08000000 if os.name == "nt" else 0)
        if result.returncode not in (0, 1):
            return False, f"mkvmerge identify Exit {result.returncode}"
        data = json.loads(result.stdout)
        tracks = data.get("tracks") if isinstance(data, dict) else None
        if not isinstance(tracks, list):
            return False, "ungueltige mkvmerge-Strukturantwort"
        kinds = {track.get("type") for track in tracks
                 if isinstance(track, dict)}
        if "video" not in kinds or "audio" not in kinds:
            return False, "Video- oder Audiospur fehlt"
        from .postprocess import packet_scan
        scan_ok, scan_issues = packet_scan(path, ffmpeg)
        if scan_ok is not True:
            detail = "; ".join(scan_issues or []) or "unbekannter Fehler"
            return False, f"Dateiende nicht vollstaendig verifiziert: {detail}"
        return True, ""
    except Exception as e:
        return False, f"Struktur nicht pruefbar: {type(e).__name__}: {e}"


def validate_split_parts(parts, expected_count: int, mkvmerge=None,
                         ffmpeg=None) -> tuple[bool, str]:
    """Prueft Anzahl, Matroska-Struktur und Pflichtspuren aller Teile."""
    try:
        paths = [Path(p) for p in (parts or [])]
        expected = int(expected_count)
        if expected < 1 or len(paths) != expected:
            return False, (f"mkvmerge erzeugte {len(paths)} statt "
                           f"{expected} Teilen")
        for path in paths:
            if not path.is_file() or path.stat().st_size <= 8:
                return False, f"Teildatei fehlt oder ist leer: {path.name}"
            with path.open("rb") as fh:
                prefix = fh.read(65536)
                if prefix[:4] != _EBML_HEADER:
                    return False, f"Teildatei ohne EBML-Kopf: {path.name}"
                if _SEGMENT_ID not in prefix[4:]:
                    return False, f"Teildatei ohne Matroska-Segment: {path.name}"
            ok, error = _probe_part(path, mkvmerge, ffmpeg)
            if not ok:
                return False, f"Teildatei {path.name}: {error}"
        return True, ""
    except Exception as e:
        return False, f"Teildateien nicht prüfbar: {type(e).__name__}: {e}"


def _move_no_replace(source: Path, destination: Path) -> None:
    """Verschiebt atomar, ohne ein inzwischen entstandenes Ziel zu ersetzen."""
    src, dst = Path(source), Path(destination)
    identity = _file_identity(src)
    if os.path.lexists(str(dst)):
        raise FileExistsError(str(dst))
    if os.name == "nt":
        # Atomarer No-Clobber-Move, auch auf exFAT/SMB ohne Hardlinks.
        os.rename(str(src), str(dst))
        if (_file_identity(dst) != identity
                or os.path.lexists(str(src))):
            raise OSError("No-Clobber-Verschiebung nicht verifizierbar")
        return

    anchor = src.with_name(
        f".{src.name}.split-anchor-{uuid.uuid4().hex}")
    try:
        # POSIX-Fallback mit privatem Recovery-Anker gegen Link+Unlink-Races.
        os.link(str(src), str(anchor))
        os.link(str(src), str(dst))
    except FileExistsError:
        try:
            anchor.unlink(missing_ok=True)
        except Exception:
            pass
        raise
    except OSError:
        try:
            anchor.unlink(missing_ok=True)
        except Exception:
            pass
        raise
    try:
        src.unlink()
    except Exception:
        try:
            if _file_identity(dst) == identity and _file_identity(src) == identity:
                dst.unlink(missing_ok=True)
        except Exception:
            pass
        try:
            anchor.unlink(missing_ok=True)
        except Exception:
            pass
        raise
    if _file_identity(dst) != identity or os.path.lexists(str(src)):
        try:
            if not os.path.lexists(str(src)) and _file_identity(anchor) == identity:
                os.link(str(anchor), str(src))
        except Exception:
            pass
        raise OSError("No-Clobber-Verschiebung nicht verifizierbar")
    try:
        anchor.unlink()
    except Exception:
        pass


def _canonical_path_key(path: Path) -> str:
    """Normalisierte Identitaet auch fuer ``..`` und vorhandene Symlinks."""
    return os.path.normcase(str(Path(path).resolve(strict=False)))


def _file_identity(path: Path):
    """Stabile Identitaet fuer TOCTOU-Wachen; Fehler werden aussen gefangen."""
    result = os.stat(str(Path(path)), follow_symlinks=False)
    if not stat.S_ISREG(result.st_mode):
        raise OSError("Pfad ist keine regulaere Datei")
    return (int(result.st_dev), int(result.st_ino), int(result.st_size),
            int(result.st_mtime_ns))


def commit_split_parts(parts, destinations, whole_mkv, mkvmerge=None,
                       ffmpeg=None) -> tuple[bool, str]:
    """Übernimmt alle Teile oder rollt den Mehrdatei-Commit zurück.

    Vorhandene Ziele werden nie überschrieben. Die Gesamt-MKV bleibt auch nach
    erfolgreichem Split als Sicherheitskopie erhalten: Ein atomarer Commit über
    mehrere Episodendateien ist auf üblichen Dateisystemen nicht möglich. Wirft
    nie.
    """
    try:
        srcs = [Path(p) for p in (parts or [])]
        dsts = [Path(p) for p in (destinations or [])]
        whole = Path(whole_mkv)
        ok, error = validate_split_parts(
            srcs, len(dsts), mkvmerge=mkvmerge, ffmpeg=ffmpeg)
        if not ok:
            return False, error
        if not whole.is_file():
            return False, "Gesamt-MKV fehlt"
        part_identities = [_file_identity(path) for path in srcs]
        whole_identity = _file_identity(whole)
        src_keys = [_canonical_path_key(path) for path in srcs]
        dst_keys = [_canonical_path_key(path) for path in dsts]
        if len(set(src_keys)) != len(src_keys):
            return False, "Doppelte Teildatei-Pfade"
        if len(set(dst_keys)) != len(dst_keys):
            return False, "Doppelte Episoden-Zielpfade"
        if set(src_keys) & set(dst_keys):
            return False, "Teil- und Zielpfade duerfen nicht identisch sein"
        whole_key = _canonical_path_key(whole)
        if whole_key in set(src_keys) | set(dst_keys):
            return False, "Gesamt-, Teil- und Zielpfade duerfen nicht identisch sein"
        for dst in dsts:
            if os.path.lexists(str(dst)):
                return False, f"Zieldatei existiert bereits: {dst.name}"

        committed = []
        try:
            for src, dst, identity in zip(srcs, dsts, part_identities):
                if _file_identity(src) != identity:
                    raise OSError(f"Teildatei wurde waehrend Commit veraendert: "
                                  f"{src.name}")
                dst.parent.mkdir(parents=True, exist_ok=True)
                _move_no_replace(src, dst)
                if _file_identity(dst) != identity:
                    raise OSError(f"Episoden-Zieldatei wurde waehrend Commit "
                                  f"ersetzt: {dst.name}")
                committed.append((dst, src, identity))
        except Exception as commit_error:
            rollback_errors = []
            for dst, src, identity in reversed(committed):
                try:
                    if _file_identity(dst) != identity:
                        raise OSError("Zieldatei hat eine fremde Identitaet")
                    _move_no_replace(dst, src)
                except Exception as rollback_error:
                    rollback_errors.append(
                        f"{dst.name}: {type(rollback_error).__name__}")
            suffix = ("; Rollback unvollständig: " + ", ".join(rollback_errors)
                      if rollback_errors else "")
            return False, (f"Episoden konnten nicht übernommen werden: "
                           f"{commit_error}{suffix}")

        try:
            for dst, identity in zip(dsts, part_identities):
                if _file_identity(dst) != identity:
                    return False, ("Split-Ergebnis nicht sicher bestaetigbar; "
                                   f"Gesamtdatei blieb erhalten: {dst.name}")
            if _file_identity(whole) != whole_identity:
                return False, ("Split-Ergebnis nicht sicher bestaetigbar; "
                               "Gesamtdatei wurde zwischenzeitlich veraendert")
        except Exception as e:
            return False, ("Split-Ergebnis nicht sicher bestaetigbar; "
                           f"Gesamtdatei blieb erhalten: {e}")
        return True, (f"{len(dsts)} Episoden erstellt; Gesamtdatei blieb als "
                      f"Sicherheitskopie erhalten: {whole.name}")
    except Exception as e:
        return False, f"Split-Commit nicht möglich: {type(e).__name__}: {e}"
