# core/tv_identify.py
"""
Anbindung an das externe Tool **tvidentify** (https://github.com/ram-nat/tvidentify):
inhaltsbasierte Episodenerkennung per Untertitel-OCR + LLM (standardmaessig Google
Gemini). Wir rufen tvidentify als Subprozess auf und parsen sein JSON
(``batch_results.json``). Dieses Modul wirft nie ungewollt nach aussen – es liefert
strukturierte Ergebnisse bzw. eine Fehlermeldung als String.

Aufruf-Schema von tvidentify (siehe README des Projekts):

    tvidentify <ORDNER> --series-name "<NAME>" --provider google \
        --model gemini-2.5-flash --ocr-engine tesseract --output-dir <TMP> \
        --offset 3 --scan-duration 5 --max-frames 10

* Der API-Key wird ueber die Umgebungsvariable ``GOOGLE_API_KEY`` (bzw.
  ``OPENAI_API_KEY`` / ``PERPLEXITY_API_KEY``) uebergeben.
* tvidentify schreibt mit ``--output-dir`` eine ``batch_results.json`` (JSON-Liste)
  sowie pro Datei eine ``<name>_result.json``. Jeder Eintrag enthaelt u.a.
  ``input_file_name``, ``video_file_path``, ``season``, ``episode``.

Systemvoraussetzungen von tvidentify (einmalig zu installieren, siehe Setup-Anleitung):
ffmpeg/ffprobe, Tesseract-OCR, MKVToolNix sowie ``pip install tvidentify``.
"""

import os
import sys
import json
import re
import shlex
import shutil
import tempfile
import subprocess
from pathlib import Path

# Windows: Konsolenfenster der Subprozesse unterdruecken; sonst 0 (POSIX-kompatibel).
_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

# Standardmodell: der Alias "gemini-flash-latest" zeigt immer auf das aktuelle
# Flash-Modell. Feste Versionsnamen (z. B. gemini-2.5-flash) werden von Google
# irgendwann abgeschaltet ("no longer available to new users", D-013).
DEFAULT_MODEL = "gemini-flash-latest"


def _extra_tool_dirs():
    """Werkzeug-Ordner (ffmpeg/Tesseract/MKVToolNix), die oft NICHT im System-
    PATH stehen. Sie werden dem Subprozess-PATH vorangestellt, damit tvidentify
    seine Helfer findet, ohne dass der Nutzer den System-PATH anfassen muss.
    Wirft nie."""
    dirs = []
    try:                                   # ffmpeg-Ordner wie in Ultra erkannt
        try:
            from . import thumbs as _thumbs
        except ImportError:
            import thumbs as _thumbs
        ff = _thumbs.detect_ffmpeg()
        if ff:
            dirs.append(os.path.dirname(str(ff)))
    except Exception:
        pass
    dirs += [
        r"C:\Program Files\MKVToolNix",
        r"C:\Program Files (x86)\MKVToolNix",
        r"C:\Program Files\Tesseract-OCR",
        os.path.join(os.environ.get("LOCALAPPDATA", ""),
                     "Programs", "Tesseract-OCR"),
    ]
    try:                                   # portabler tools-Ordner des Rippers
        try:
            from .utils import tools_dir
        except ImportError:
            from utils import tools_dir
        dirs.append(str(tools_dir()))
    except Exception:
        pass
    return [d for d in dirs if d and os.path.isdir(d)]


def build_command(cmd_override: str = "") -> list:
    """Basis-Kommando fuer tvidentify.

    Standard (cmd_override leer): dasselbe Python wie Ultra, als Modul-Aufruf
    ``python -m tvidentify.batch_identifier`` – das braucht kein PATH-Eintrag und
    funktioniert, sobald ``pip install tvidentify`` im selben Interpreter lief.

    cmd_override: eigener Befehl/Pfad, z.B. ``tvidentify`` oder
    ``C:\\Tools\\tvidentify.exe`` (wird in Argumente zerlegt).
    """
    cmd_override = (cmd_override or "").strip()
    if cmd_override:
        try:
            parts = shlex.split(cmd_override, posix=(os.name != "nt"))
        except Exception:
            parts = [cmd_override]
        return parts or [cmd_override]
    return [sys.executable, "-m", "tvidentify.batch_identifier"]


def is_available(cmd_override: str = "", timeout: int = 40) -> tuple:
    """Prueft, ob tvidentify aufrufbar ist (Paket installiert bzw. Befehl vorhanden).

    Nutzt ``-h`` als harmlosen Probe-Aufruf: argparse gibt die Hilfe aus und beendet
    sich mit 0, *bevor* Tool-/Key-Pruefungen laufen. Schlaegt der Import von
    tvidentify (oder seiner Abhaengigkeiten google-genai/openai) fehl, ist
    returncode != 0 und der Grund steht in stderr.

    Liefert ``(ok: bool, info: str)``.
    """
    base = build_command(cmd_override)
    try:
        p = subprocess.run(base + ["-h"], capture_output=True, text=True,
                           timeout=timeout, creationflags=_CREATE_NO_WINDOW)
    except FileNotFoundError:
        return False, "Befehl bzw. Python-Interpreter nicht gefunden."
    except subprocess.TimeoutExpired:
        return False, "Zeitueberschreitung beim Verfuegbarkeits-Check."
    except Exception as e:  # pragma: no cover - defensiv
        return False, f"{type(e).__name__}: {e}"
    blob = ((p.stdout or "") + (p.stderr or "")).lower()
    if p.returncode == 0 and "usage" in blob:
        return True, "ok"
    reason = (p.stderr or p.stdout or "tvidentify nicht gefunden").strip()
    return False, reason[:300]


def _to_int(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def _to_confidence(x):
    """Normalisiert optionale Tool-Konfidenz auf 0..1; sonst None."""
    try:
        value = float(x)
        if value > 1.0 and value <= 100.0:
            value /= 100.0
        return value if 0.0 <= value <= 1.0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def parse_batch_results(text_or_path) -> list:
    """Parst ``batch_results.json`` (eine JSON-Liste) defensiv.

    Akzeptiert entweder einen Dateipfad oder den JSON-Text direkt. Liefert eine
    Liste normalisierter Dicts mit den Schluesseln ``file``, ``path``, ``season``,
    ``episode``, ``error``, ``duplicate_of``, ``skipped``. Wirft nie.
    """
    data = None
    try:
        s = str(text_or_path)
        if os.path.exists(s):
            with open(s, "r", encoding="utf-8", errors="replace") as fh:
                data = json.load(fh)
        else:
            data = json.loads(text_or_path)
    except Exception:
        return []

    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []

    out = []
    for it in data:
        if not isinstance(it, dict):
            continue
        path = it.get("video_file_path", "") or ""
        name = it.get("input_file_name") or (os.path.basename(path) if path else "")
        out.append({
            "file": name,
            "path": path,
            "season": _to_int(it.get("season")),
            "episode": _to_int(it.get("episode")),
            "error": (it.get("error") or "").strip() if isinstance(it.get("error"), str) else "",
            "duplicate_of": it.get("duplicate_of", "") or "",
            "skipped": bool(it.get("skipped", False)),
            # Nicht jedes tvidentify-Backend liefert diese Felder. Fehlen sie,
            # bleibt der Treffer eine einzelne Dialog-Stimme und darf niemals
            # allein zur Bestaetigung hochgestuft werden.
            "confidence": _to_confidence(it.get("confidence")),
            "provider": (str(it.get("provider") or "").strip()[:80]),
            "model": (str(it.get("model") or "").strip()[:120]),
        })
    return out


def _file_identity(path) -> dict | None:
    """Stabile Identitaetswache fuer eine regulaere, lokale Datei."""
    try:
        p = Path(path)
        if p.is_symlink() or not p.is_file():
            return None
        st = p.stat()
        return {
            "dev": int(st.st_dev),
            "ino": int(st.st_ino),
            "size": int(st.st_size),
            "mtime_ns": int(st.st_mtime_ns),
            "ctime_ns": int(st.st_ctime_ns),
        }
    except Exception:
        return None


def _same_file_identity(path, expected) -> bool:
    try:
        return isinstance(expected, dict) and _file_identity(path) == expected
    except Exception:
        return False


def _within(path: Path, root: Path) -> bool:
    try:
        return path == root or root in path.parents
    except Exception:
        return False


def _is_linklike(path) -> bool:
    try:
        p = Path(path)
        junction = getattr(p, "is_junction", None)
        return bool(p.is_symlink() or (callable(junction) and junction()))
    except Exception:
        return True


def _snapshot_mkvs(folder) -> tuple[Path | None, dict]:
    """Erfasst alle echten MKVs unterhalb des gewaehlten Ordners. Wirft nie."""
    try:
        root = Path(folder).resolve(strict=True)
        if not root.is_dir():
            return None, {}
        known = {}
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            base = Path(dirpath)
            # Junctions/Symlinks nie rekursiv betreten.
            dirnames[:] = [name for name in dirnames
                           if not _is_linklike(base / name)]
            for name in filenames:
                if Path(name).suffix.lower() != ".mkv":
                    continue
                candidate = base / name
                if _is_linklike(candidate):
                    continue
                resolved = candidate.resolve(strict=True)
                identity = _file_identity(resolved)
                if (_within(resolved, root) and identity is not None):
                    known[os.path.normcase(str(resolved))] = identity
        return root, known
    except Exception:
        return None, {}


def _validated_results(results, root, known) -> tuple[list, int]:
    """Bindet Tool-Ergebnisse ausschliesslich an den Eingangs-Snapshot."""
    accepted = []
    rejected = 0
    seen = set()
    try:
        root = Path(root).resolve(strict=True)
        for item in (results or []):
            try:
                if not isinstance(item, dict):
                    rejected += 1
                    continue
                raw_path = str(item.get("path") or "").strip()
                raw_name = str(item.get("file") or "").strip()
                if not raw_path:
                    # Ein Dateiname ist nur dann zulaessig, wenn er wirklich
                    # genau eine Komponente ist.
                    if (not raw_name or "/" in raw_name or "\\" in raw_name
                            or Path(raw_name).name != raw_name):
                        rejected += 1
                        continue
                    candidate = root / raw_name
                else:
                    candidate = Path(raw_path)
                    if not candidate.is_absolute():
                        candidate = root / candidate
                resolved = candidate.resolve(strict=True)
                key = os.path.normcase(str(resolved))
                expected = known.get(key)
                if (key in seen or resolved.suffix.lower() != ".mkv"
                        or not _within(resolved, root)
                        or expected is None
                        or not _same_file_identity(resolved, expected)):
                    rejected += 1
                    continue
                clean = dict(item)
                clean["file"] = resolved.name
                clean["path"] = str(resolved)
                clean["source_identity"] = dict(expected)
                accepted.append(clean)
                seen.add(key)
            except Exception:
                rejected += 1
        return accepted, rejected
    except Exception:
        return [], len(results) if isinstance(results, list) else 0


def derive_content_order(ripped_files, structural_order, results, *,
                         expected_season=None, expected_start=None) -> dict:
    """Leitet eine belastbare Disc-Reihenfolge aus VOLLSTAENDIGEN
    Inhalts-Treffern ab.

    ``ripped_files`` und ``structural_order`` muessen positionsgleich sein:
    Datei 0 wurde aus Playlist/Titel 0 erzeugt. ``results`` stammt aus
    :func:`identify_folder` und enthaelt die inhaltlich erkannte Staffel/Folge.

    Eine Aussage entsteht nur bei einer vollstaendigen Bijektion: jede
    aktuelle, unveraenderte Datei genau einmal, genau eine Episode je Datei,
    eine gemeinsame Staffel und ein lueckenloses Episodenfenster. Zusaetzliche
    Ergebnisse aus demselben Staffelordner werden ignoriert; fehlende oder
    doppelte Treffer verwerfen die gesamte Aussage. Wirft nie.
    """
    out = {
        "ok": False,
        "order": None,
        "reason": "ungueltige_eingabe",
        "matches_current": False,
        "season": None,
        "start_episode": None,
        "expected_window_matches": None,
        "calibrated": False,
        "calibration_reason": "keine_vertrauenswuerdige_kalibrierung",
        "min_confidence": None,
        "assignments": [],
    }
    try:
        if isinstance(ripped_files, (str, bytes, bytearray)) or \
                isinstance(structural_order, (str, bytes, bytearray)):
            return out
        files = list(ripped_files or [])
        raw_order = list(structural_order or [])
        n = len(files)
        if n < 2 or len(raw_order) != n:
            out["reason"] = "umfang"
            return out

        order = []
        for value in raw_order:
            if isinstance(value, bool):
                out["reason"] = "ordnung"
                return out
            number = int(value)
            if number < 0:
                out["reason"] = "ordnung"
                return out
            order.append(number)
        if len(set(order)) != n:
            out["reason"] = "ordnung"
            return out

        targets = {}
        identities = {}
        for index, raw_path in enumerate(files):
            path = Path(raw_path).resolve(strict=True)
            identity = _file_identity(path)
            key = os.path.normcase(str(path))
            if (identity is None or path.suffix.lower() != ".mkv"
                    or key in targets):
                out["reason"] = "datei"
                return out
            targets[key] = (index, path)
            identities[key] = identity

        hits = {}
        for item in (results or []):
            if not isinstance(item, dict):
                continue
            raw_path = str(item.get("path") or "").strip()
            if not raw_path:
                continue
            try:
                path = Path(raw_path).resolve(strict=True)
            except Exception:
                continue
            key = os.path.normcase(str(path))
            if key not in targets:
                continue
            if key in hits:
                out["reason"] = "doppelter_dateitreffer"
                return out
            if (item.get("error") or item.get("duplicate_of")
                    or bool(item.get("skipped", False))):
                out["reason"] = "unbrauchbarer_treffer"
                return out
            season = _to_int(item.get("season"))
            episode = _to_int(item.get("episode"))
            confidence = _to_confidence(item.get("confidence"))
            source_identity = item.get("source_identity")
            if (season is None or episode is None or season < 0 or episode <= 0
                    or not isinstance(source_identity, dict)
                    or source_identity != identities[key]
                    or not _same_file_identity(path, source_identity)):
                out["reason"] = "unsicherer_treffer"
                return out
            hits[key] = (season, episode, confidence)

        if len(hits) != n:
            out["reason"] = "unvollstaendig"
            return out
        seasons = {season for season, _episode, _confidence in hits.values()}
        episodes = [episode for _season, episode, _confidence in hits.values()]
        if len(seasons) != 1:
            out["reason"] = "staffelkonflikt"
            return out
        season = next(iter(seasons))
        if expected_season is not None:
            try:
                if season != int(expected_season):
                    out["reason"] = "falsche_staffel"
                    return out
            except (TypeError, ValueError):
                out["reason"] = "falsche_staffel"
                return out
        if len(set(episodes)) != n:
            out["reason"] = "doppelte_episode"
            return out
        start = min(episodes)
        if set(episodes) != set(range(start, start + n)):
            out["reason"] = "episodenluecke"
            return out

        assignments = []
        for key, (index, path) in targets.items():
            hit_season, episode, confidence = hits[key]
            assignments.append({
                "file": str(path),
                "source_index": index,
                "source_id": order[index],
                "season": hit_season,
                "episode": episode,
                "confidence": confidence,
            })
        assignments.sort(key=lambda item: item["episode"])
        resolved = tuple(item["source_id"] for item in assignments)
        if len(resolved) != n or len(set(resolved)) != n:
            out["reason"] = "keine_bijektion"
            return out

        window_matches = None
        if expected_start is not None:
            try:
                window_matches = start == int(expected_start)
            except (TypeError, ValueError):
                window_matches = False
        confidences = [item["confidence"] for item in assignments]
        # Das offizielle tvidentify-Ausgabeformat liefert derzeit keine
        # kalibrierte Trefferwahrscheinlichkeit. Ein optionales/frei geliefertes
        # ``confidence``-Feld ist daher nur Diagnose und niemals automatisch
        # eine Schreibfreigabe. Fuer eine spaetere Freigabe braucht es ein
        # versioniertes, extern validiertes Kalibrationsprofil.
        calibrated = False
        out.update({
            "ok": True,
            "order": resolved,
            "reason": "",
            "matches_current": resolved == tuple(order),
            "season": season,
            "start_episode": start,
            "expected_window_matches": window_matches,
            "calibrated": calibrated,
            "calibration_reason": "upstream_confidence_unkalibriert",
            "min_confidence": (min(confidences)
                               if all(value is not None for value in confidences)
                               else None),
            "assignments": assignments,
        })
        return out
    except Exception:
        return out


def rename_identified_file(folder, source, destination_name,
                           expected_identity) -> tuple[bool, str, Path | None]:
    """Benennt genau eine zuvor erfasste MKV ohne Pfadflucht/Clobber um."""
    try:
        root = Path(folder).resolve(strict=True)
        src = Path(source).resolve(strict=True)
        name = str(destination_name or "").strip()
        try:
            from .utils import safe_filename
        except ImportError:
            from utils import safe_filename
        suffix = Path(name).suffix
        canonical_name = safe_filename(Path(name).stem, max_len=140) + suffix
        if (not root.is_dir() or not name
                or "/" in name or "\\" in name or Path(name).name != name
                or canonical_name != name
                or src.suffix.lower() != ".mkv" or _is_linklike(src)
                or not _within(src, root)
                or not _same_file_identity(src, expected_identity)):
            return False, "Quelle oder Zielname ist nicht sicher", None
        dst = src.with_name(name)
        if dst.parent != src.parent or not _within(dst.parent, root):
            return False, "Ziel liegt ausserhalb des gewaehlten Ordners", None
        try:
            if os.path.normcase(str(dst.resolve(strict=False))) == \
                    os.path.normcase(str(src)):
                return True, "", src
        except Exception:
            return False, "Zielpfad nicht pruefbar", None
        if dst.exists():
            return False, "Zieldatei existiert bereits", None
        if os.name == "nt":
            os.rename(str(src), str(dst))
        else:
            # Hardlink-Erzeugung ist atomar no-clobber. Erst danach verschwindet
            # der alte Name; bei einem Unlink-Fehler wird der Link zurueckgerollt.
            os.link(str(src), str(dst))
            try:
                src.unlink()
            except Exception:
                try:
                    dst.unlink()
                except Exception:
                    pass
                raise
        if (src.exists() or not dst.is_file()
                or not _same_file_identity(dst, expected_identity)):
            # Ein Wechsel zwischen Identitaetscheck und Rename darf zwar nie
            # vernichtet, aber auch nicht unter falschem Namen belassen werden.
            try:
                if dst.is_file() and not src.exists():
                    if os.name == "nt":
                        os.rename(str(dst), str(src))
                    else:
                        os.link(str(dst), str(src))
                        dst.unlink()
            except Exception:
                pass
            return False, "Umbenennung konnte nicht verifiziert werden", None
        return True, "", dst
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}", None


def identify_folder(folder, series_name, *, api_key="", model=DEFAULT_MODEL,
                    provider="google", cmd_override="", ocr_engine="tesseract",
                    offset=3, scan_duration=5, max_frames=10,
                    timeout=1800) -> dict:
    """Ruft tvidentify auf einem Ordner mit gerippten Episoden auf.

    Liefert ein Dict ``{ok, results, error, stdout, stderr}``:
      * ``ok``      – True, wenn mindestens ein Ergebnis geparst wurde.
      * ``results`` – Liste aus :func:`parse_batch_results`.
      * ``error``   – Fehlertext (leer bei Erfolg).
      * ``stdout`` / ``stderr`` – gekuerzte Tool-Ausgabe (zur Diagnose).

    Der ``api_key`` wird passend zum Provider als Umgebungsvariable gesetzt
    (Google -> ``GOOGLE_API_KEY``). Wirft nie.
    """
    res = {"ok": False, "results": [], "error": "", "stdout": "", "stderr": ""}
    raw_folder = str(folder or "").strip()
    root, known = _snapshot_mkvs(raw_folder)
    if root is None:
        res["error"] = f"Ordner nicht gefunden: {raw_folder}"
        return res
    folder = str(root)
    if not str(series_name or "").strip():
        res["error"] = "Kein Serienname angegeben."
        return res

    base = build_command(cmd_override)
    try:
        out_dir = tempfile.mkdtemp(prefix="tvid_")
    except Exception as exc:
        res["error"] = f"Temp-Ordner nicht erstellbar: {type(exc).__name__}"
        return res

    def _cleanup_out_dir():
        try:
            shutil.rmtree(out_dir)
        except Exception:
            pass

    try:
        args = base + [
            folder,
            "--series-name", str(series_name),
            "--provider", str(provider or "google"),
            "--model", str(model or DEFAULT_MODEL),
            "--ocr-engine", str(ocr_engine or "tesseract"),
            "--output-dir", out_dir,
            "--offset", str(int(offset)),
            "--scan-duration", str(int(scan_duration)),
            "--max-frames", str(int(max_frames)),
        ]
    except Exception as exc:
        _cleanup_out_dir()
        res["error"] = f"Ungueltige Tool-Option: {type(exc).__name__}"
        return res

    try:
        env = dict(os.environ)
        extra = _extra_tool_dirs()
        if extra:
            # ffmpeg/Tesseract/MKVToolNix fuer den Subprozess sichtbar machen,
            # ohne den System-PATH zu veraendern.
            env["PATH"] = os.pathsep.join(extra + [env.get("PATH", "")])
        key = str(api_key or "").strip()
        if key:
            prov = str(provider or "google").lower()
            env["GOOGLE_API_KEY" if prov == "google" else
                "OPENAI_API_KEY" if prov == "openai" else
                "PERPLEXITY_API_KEY" if prov == "perplexity" else
                "GOOGLE_API_KEY"] = key
    except Exception as exc:
        _cleanup_out_dir()
        res["error"] = f"Tool-Umgebung nicht erstellbar: {type(exc).__name__}"
        return res

    try:
        p = subprocess.run(args, capture_output=True, text=True, env=env,
                           timeout=timeout, creationflags=_CREATE_NO_WINDOW)
        res["stdout"] = (p.stdout or "")[-4000:]
        res["stderr"] = (p.stderr or "")[-4000:]
    except subprocess.TimeoutExpired:
        res["error"] = f"Zeitueberschreitung nach {timeout}s."
        _cleanup_out_dir()
        return res
    except FileNotFoundError:
        res["error"] = ("tvidentify nicht gefunden. Bitte 'pip install tvidentify' "
                        "im selben Python ausfuehren oder den Pfad in den "
                        "Einstellungen setzen.")
        _cleanup_out_dir()
        return res
    except Exception as e:  # pragma: no cover - defensiv
        res["error"] = f"{type(e).__name__}: {e}"
        _cleanup_out_dir()
        return res

    parsed = parse_batch_results(os.path.join(out_dir, "batch_results.json"))
    results, rejected = _validated_results(parsed, root, known)
    _cleanup_out_dir()
    res["results"] = results
    res["rejected_results"] = rejected
    if results:
        res["ok"] = True
    else:
        if parsed and rejected:
            res["error"] = ("Alle Tool-Ergebnisse wurden wegen unsicherer oder "
                            "veraenderter Dateipfade verworfen.")
            return res
        msg = (res["stderr"] or res["stdout"] or "").strip()
        res["error"] = (msg[-600:] if msg else
                        "Keine Ergebnisse – Tools (ffmpeg/Tesseract/MKVToolNix) "
                        "und Gemini-Key pruefen.")
    return res


def plex_name(series_name: str, season, episode, ext: str = ".mkv") -> str:
    """Bildet den Plex/Jellyfin-Dateinamen ``<Serie> S01E02.mkv``. Wirft nie."""
    try:
        s = int(season)
        e = int(episode)
        if s < 0 or e < 0 or s > 999 or e > 9999:
            return ""
        suffix = str(ext or ".mkv")
        if not re.fullmatch(r"\.[A-Za-z0-9]{1,8}", suffix):
            return ""
        try:
            from .utils import safe_filename
        except ImportError:
            from utils import safe_filename
        raw_base = str(series_name or "").strip()
        base = safe_filename(raw_base, max_len=110) if raw_base else ""
        return (f"{base} S{s:02d}E{e:02d}{suffix}" if base
                else f"S{s:02d}E{e:02d}{suffix}")
    except Exception:
        return ""
