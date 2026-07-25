# core/addaudio.py
"""
Zusätzliche Audiospuren in eine fertige MKV einfügen (#) – mehrere auf einmal,
verlustfrei (mkvmerge, kein Neu-Kodieren), mit **automatischem Sync**.

Der Sync wird per **Kreuzkorrelation** bestimmt: ein kurzer Ausschnitt der neuen
Tonspur wird gegen die (synchrone) Original-Tonspur der MKV verglichen; der
zeitliche Versatz ergibt das ``--sync``-Delay (ms) für mkvmerge. Das deckt den
häufigsten Fall ab (konstanter Versatz, z.B. unterschiedlich lange Vorspänne).
Tonspuren mit *Tempo*-Unterschied (PAL-Speedup 23,976↔25 fps) brauchen weiter
manuelles Nacharbeiten.

Die Befehls-/Mathe-Funktionen sind rein und damit testbar; numpy wird nur für den
Auto-Sync gebraucht (fehlt es, liefert die Sync-Funktion None -> Delay 0/manuell).
"""

import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import uuid
from pathlib import Path

try:
    from .transcode import (
        file_identity,
        release_staging_directory,
        reserve_staging_output,
    )
except ImportError:  # direkter Test-/Skript-Import aus ``core/``
    from transcode import (  # type: ignore
        file_identity,
        release_staging_directory,
        reserve_staging_output,
    )

_CNW = 0x08000000 if os.name == "nt" else 0


# ── Sprache aus Dateinamen raten (pure) ───────────────────────────────────────

_LANG_TOKENS = [
    ("ger", ("german", "deutsch", "ger", "deu", "_de", "de_", ".de.", "[de]",
             " de ", "-de-", "germ")),
    ("eng", ("english", "eng", "_en", "en_", ".en.", "[en]", " en ", "-en-")),
    ("jpn", ("japanese", "japan", "jpn", "_jp", "jp_", "[jp]", "jap")),
    ("fre", ("french", "francais", "français", "fra", "fre", "_fr", "[fr]")),
    ("spa", ("spanish", "espanol", "español", "spa", "_es", "[es]")),
    ("ita", ("italian", "italiano", "ita", "_it", "[it]")),
    ("rus", ("russian", "rus", "_ru", "[ru]")),
    ("kor", ("korean", "kor", "_ko", "[ko]")),
]


def guess_lang(filename) -> str:
    """Rät den ISO-639-2-Sprachcode aus einem Dateinamen. 'und' wenn unklar. Pure."""
    n = ("  " + str(filename or "").lower() + "  ")
    for code, toks in _LANG_TOKENS:
        if any(t in n for t in toks):
            return code
    return "und"


# ── mkvmerge-Befehl bauen (pure) ──────────────────────────────────────────────

def _track_id(value):
    """Normalisiert eine mkvmerge-Track-ID. ``None`` bei Unsicherheit."""
    try:
        if isinstance(value, bool):
            return None
        result = int(value)
        if result < 0 or str(value).strip() != str(result):
            return None
        return result
    except Exception:
        return None


def build_merge_cmd(mkvmerge, mkv, out, additions) -> list:
    """Baut den mkvmerge-Befehl, der ``mkv`` + alle externen Audiodateien zu ``out``
    zusammenfügt (verlustfrei). ``additions`` = Liste von dicts mit
    file, track_id, lang, name, delay_ms, default. Pro externer Datei wird
    ausschliesslich die zuvor identifizierte Audiospur importiert; Video,
    Untertitel, Buttons, Tags, Kapitel und Attachments bleiben draussen. Pure
    und wirft nie.
    """
    try:
        cmd = [str(mkvmerge), "-o", str(out), str(mkv)]
    except Exception:
        return []
    try:
        candidates = additions if isinstance(additions, (list, tuple)) else []
        for a in candidates:
            if not isinstance(a, dict):
                continue
            try:
                f = a.get("file")
                tid = _track_id(a.get("track_id"))
                if not f or tid is None:
                    continue
                lang = str(a.get("lang") or "und").strip() or "und"
                if not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]+)*", lang):
                    lang = "und"
                name = str(a.get("name") or "").strip()
                try:
                    delay = int(a.get("delay_ms") or 0)
                except Exception:
                    delay = 0
                try:
                    default = bool(a.get("default"))
                except Exception:
                    default = False
                track_ref = str(tid)
                cmd += [
                    "--no-video",
                    "--audio-tracks", track_ref,
                    "--no-subtitles",
                    "--no-buttons",
                    "--no-track-tags",
                    "--no-chapters",
                    "--no-attachments",
                    "--no-global-tags",
                    "--language", f"{track_ref}:{lang}",
                ]
                if name:
                    cmd += ["--track-name", f"{track_ref}:{name}"]
                if delay:
                    cmd += ["--sync", f"{track_ref}:{delay}"]
                cmd += ["--default-track-flag",
                        f"{track_ref}:{'yes' if default else 'no'}", str(f)]
            except Exception:
                continue
        return cmd
    except Exception:
        return cmd


def _resolve_tool(tool):
    """Liefert einen ausfuehrbaren Tool-Pfad oder ``None``. Wirft nie."""
    try:
        raw = str(tool or "").strip()
        if not raw:
            return None
        candidate = Path(raw)
        if candidate.is_file():
            return str(candidate)
        found = shutil.which(raw)
        return str(found) if found else None
    except Exception:
        return None


def identify_single_audio_track(mkvmerge, media_path, *, timeout=60):
    """Identifiziert exakt eine externe Audiospur via ``mkvmerge -J``.

    Rueckgabe ``(track_id, error)``. Keine Audiospur, mehrere Audiospuren,
    ungueltige IDs und nicht vertrauenswuerdige Tool-Ausgaben schlagen bewusst
    fehl, statt still Track 0 zu raten. Wirft nie.
    """
    try:
        tool = _resolve_tool(mkvmerge)
        if not tool:
            return None, "mkvmerge nicht gefunden"
        path = Path(str(media_path))
        if not path.is_file():
            return None, "Audiodatei nicht gefunden"
        result = subprocess.run(
            [tool, "-J", str(path)], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
            creationflags=_CNW)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            return None, (detail[:400] or f"mkvmerge Exit {result.returncode}")
        info = json.loads(result.stdout or "")
        if not isinstance(info, dict) or not isinstance(info.get("tracks"), list):
            return None, "mkvmerge-Trackdaten sind ungueltig"
        audio_ids = []
        for track in info["tracks"]:
            if not isinstance(track, dict) or track.get("type") != "audio":
                continue
            tid = _track_id(track.get("id"))
            if tid is None or tid in audio_ids:
                return None, "Audiospur-ID ist nicht eindeutig"
            audio_ids.append(tid)
        if not audio_ids:
            return None, "keine Audiospur gefunden"
        if len(audio_ids) != 1:
            return None, (f"{len(audio_ids)} Audiospuren gefunden; "
                          "Datei ist ohne Spurauswahl nicht eindeutig")
        return audio_ids[0], ""
    except Exception as e:
        return None, f"Audiospur nicht identifizierbar: {type(e).__name__}: {e}"


def prepare_additions(mkvmerge, additions):
    """Prueft alle angeforderten Dateien und ergaenzt ihre sichere Track-ID.

    Liefert ``(prepared, error)``. Die Operation ist transaktional: sobald eine
    Datei nicht exakt eine identifizierbare Audiospur hat, wird keine Teilmenge
    zurueckgegeben. Wirft nie.
    """
    try:
        if not isinstance(additions, (list, tuple)) or not additions:
            return [], "keine Audiodateien angegeben"
        prepared = []
        for index, item in enumerate(additions, 1):
            if not isinstance(item, dict) or not item.get("file"):
                return [], f"Audiodatei {index} ist ungueltig"
            tid, error = identify_single_audio_track(mkvmerge, item.get("file"))
            if tid is None:
                try:
                    label = Path(str(item.get("file"))).name
                except Exception:
                    label = f"Datei {index}"
                return [], f"{label}: {error or 'Audiospur nicht eindeutig'}"
            clean = dict(item)
            clean["track_id"] = tid
            prepared.append(clean)
        return prepared, ""
    except Exception as e:
        return [], f"Audiodateien nicht pruefbar: {type(e).__name__}: {e}"


# ── PCM-Ausschnitt holen (ffmpeg) ─────────────────────────────────────────────

def decode_segment(ffmpeg, path, *, audio_index=0, start=0, dur=180, sr=8000):
    """Dekodiert einen Mono-Ausschnitt (float32) per ffmpeg und liefert ihn als
    Liste von floats. Leer bei Fehler. numpy NICHT nötig (struct). Wirft nie."""
    if not ffmpeg or not Path(str(path)).exists():
        return []
    cmd = [str(ffmpeg), "-v", "quiet", "-ss", str(int(start)), "-i", str(path),
           "-map", f"0:a:{int(audio_index)}", "-t", str(int(dur)),
           "-ac", "1", "-ar", str(int(sr)), "-f", "f32le", "-"]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=180,
                           creationflags=_CNW)
        raw = r.stdout or b""
        n = len(raw) // 4
        if n <= 0:
            return []
        return list(struct.unpack("<%df" % n, raw[:n * 4]))
    except Exception:
        return []


# ── Kreuzkorrelation -> Versatz (pure, numpy) ─────────────────────────────────

def correlation_offset_ms(ref, other, sr):
    """Versatz von ``other`` gegenüber ``ref`` per FFT-Kreuzkorrelation.

    Liefert ``(delay_ms, confidence)``: ``delay_ms`` ist der Wert, der mkvmerge als
    ``--sync 0:<delay_ms>`` für die neue Spur übergeben wird, damit sie zur
    Referenz passt. ``confidence`` 0..1 (Höhe des Korrelationsgipfels). Ohne numpy
    -> ``(None, 0.0)``. Wirft nie.
    """
    try:
        import numpy as np
    except Exception:
        return None, 0.0
    try:
        a = np.asarray(ref, dtype=np.float64)
        b = np.asarray(other, dtype=np.float64)
        if a.size < 4 or b.size < 4:
            return None, 0.0
        a = a - a.mean()
        b = b - b.mean()
        # Hüllkurve (Betrag) korreliert robuster über Sprachen/Codecs hinweg
        a = np.abs(a)
        b = np.abs(b)
        a = a - a.mean()
        b = b - b.mean()
        nfft = 1
        need = a.size + b.size
        while nfft < need:
            nfft <<= 1
        fa = np.fft.rfft(a, nfft)
        fb = np.fft.rfft(b, nfft)
        corr = np.fft.irfft(fa * np.conj(fb), nfft)
        # Lags von -(b-1) .. (a-1)
        corr = np.concatenate((corr[-(b.size - 1):], corr[:a.size]))
        lags = np.arange(-(b.size - 1), a.size)
        peak = int(np.argmax(corr))
        lag_samples = int(lags[peak])
        # lag>0 bedeutet: 'other' muss um lag nach RECHTS (später) -> positives Delay
        delay_ms = int(round(lag_samples * 1000.0 / float(sr)))
        denom = (np.linalg.norm(a) * np.linalg.norm(b)) or 1.0
        conf = float(max(0.0, min(1.0, corr[peak] / denom)))
        return delay_ms, conf
    except Exception:
        return None, 0.0


def find_offset_ms(ffmpeg, mkv, ext_file, *, mkv_ref_audio=0, ext_audio=0,
                   total_secs=0, sr=8000) -> tuple:
    """Bestimmt automatisch das Sync-Delay (ms) für ``ext_file`` relativ zur
    Referenz-Tonspur in ``mkv``. Liefert ``(delay_ms, confidence)`` oder
    ``(None, 0.0)``. Wirft nie."""
    # Ausschnitt aus der Mitte (Dialog wahrscheinlich, Vor-/Abspann vermeiden)
    start = max(60, int(total_secs * 0.25)) if total_secs else 300
    dur = 180
    ref = decode_segment(ffmpeg, mkv, audio_index=mkv_ref_audio, start=start,
                         dur=dur, sr=sr)
    oth = decode_segment(ffmpeg, ext_file, audio_index=ext_audio, start=start,
                        dur=dur, sr=sr)
    if not ref or not oth:
        return None, 0.0
    return correlation_offset_ms(ref, oth, sr)


def _merge_audio_to_stage(mkvmerge, mkv, out, additions, *, on_progress=None,
                          on_log=None, timeout=None) -> tuple:
    """Schreibt nur in ein vom Aufrufer exklusiv reserviertes Staging-Ziel."""
    try:
        tool = _resolve_tool(mkvmerge)
        if not tool:
            return False, "mkvmerge nicht gefunden"
        source = Path(str(mkv))
        destination = Path(str(out))
        if not source.is_file():
            return False, "MKV nicht gefunden"
        try:
            if source.resolve() == destination.resolve():
                return False, "Ausgabe darf nicht die Quell-MKV sein"
            if destination.exists():
                try:
                    if os.path.samefile(str(source), str(destination)):
                        return False, "Ausgabe verweist auf die Quell-MKV"
                except Exception:
                    pass
                return False, "Ausgabedatei existiert bereits"
        except Exception as e:
            return False, f"Ausgabepfad nicht pruefbar: {type(e).__name__}: {e}"

        prepared, error = prepare_additions(tool, additions)
        if not prepared:
            return False, error or "keine eindeutigen Audiospuren"
        for item in prepared:
            try:
                if os.path.samefile(str(source), str(item["file"])):
                    return False, "Quell-MKV darf nicht als externe Audiodatei dienen"
            except FileNotFoundError:
                return False, "Audiodatei nicht gefunden"
            except Exception:
                # ``samefile`` kann auf einzelnen Netzwerk-Dateisystemen nicht
                # verfuegbar sein. Der kanonische Vergleich bleibt als Wache.
                try:
                    if source.resolve() == Path(str(item["file"])).resolve():
                        return False, ("Quell-MKV darf nicht als externe "
                                       "Audiodatei dienen")
                except Exception:
                    return False, "Audiodateipfad nicht sicher pruefbar"

        cmd = build_merge_cmd(tool, source, destination, prepared)
        if len(cmd) <= 4:
            return False, "keine sicheren Audiospuren fuer mkvmerge"
        pct_re = re.compile(r"(\d{1,3})\s*%")
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace",
                             creationflags=_CNW, bufsize=1)
    except FileNotFoundError:
        return False, "mkvmerge nicht gefunden"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    try:
        for line in (p.stdout or []):
            line = line.rstrip()
            if on_log and line:
                try:
                    on_log(line)
                except Exception:
                    pass
            if on_progress:
                m = pct_re.search(line)
                if m:
                    try:
                        on_progress(float(m.group(1)))
                    except Exception:
                        pass
        p.wait(timeout=timeout)
    except Exception as e:
        try:
            p.kill()
            p.wait(timeout=10)
        except Exception:
            pass
        return False, f"{type(e).__name__}: {e}"
    return (p.returncode == 0), ("" if p.returncode == 0 else f"Exit {p.returncode}")


# ── Transaktionales Staging / Commit ─────────────────────────────────────────

def _visible_name(source, label) -> Path:
    """Eindeutiger, sichtbarer Recovery-Name neben der Quelle. Wirft nie."""
    try:
        src = Path(source)
        clean = re.sub(r"[^a-z0-9-]+", "-", str(label).lower()).strip("-")
        clean = (clean or "recovery")[:32]
        return src.with_name(
            f"{src.stem}.addaudio-{clean}-{uuid.uuid4().hex[:12]}.mkv")
    except Exception:
        return Path(str(source) + f".addaudio-recovery-{uuid.uuid4().hex[:12]}.mkv")


def _atomic_move_no_clobber(source, destination) -> tuple:
    """Verschiebt unter Windows atomar und ohne vorhandene Ziele zu ersetzen.

    Ein Hardlink mit anschließendem ``unlink`` ist hier ausdrücklich ungeeignet:
    Wird das Ziel dazwischen fremd ersetzt, könnte die letzte eigene Kopie
    gelöscht werden. ``os.rename`` besitzt unter Windows die benötigte atomare
    No-Clobber-Semantik. Auf anderen Plattformen wird fail-closed abgebrochen.
    Liefert ``(ok, error)`` und wirft nie.
    """
    try:
        src, dst = Path(source), Path(destination)
        identity = file_identity(src)
        if identity is None:
            return False, "Quelle fehlt oder ist keine regulaere Datei"
        if os.name != "nt":
            return False, "Atomarer No-Clobber-Move wird nur unter Windows unterstuetzt"
        if not dst.parent.is_dir():
            return False, "Zielordner fehlt"
        if os.path.lexists(str(dst)):
            return False, "Ziel existiert bereits"
        try:
            os.rename(str(src), str(dst))
        except FileExistsError:
            return False, "Ziel existiert bereits"
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"
        # Ein nach dem erfolgreichen Rename neu auftauchender ``src``-Pfad ist
        # eine andere Datei. Die erwartete Datei liegt bereits sicher am Ziel;
        # der fremde Race-Gewinner bleibt unangetastet im privaten Staging.
        if file_identity(dst) != identity:
            return False, "Atomarer Move ist nicht identitaetsgleich verifizierbar"
        return True, ""
    except Exception as exc:
        return False, f"No-Clobber-Move: {type(exc).__name__}: {exc}"


def _publish_unique(staged, preferred, attempts=32) -> tuple:
    """Publiziert eine Datei sichtbar; Kollisionen erhalten neue UUID-Namen."""
    try:
        src, wanted = Path(staged), Path(preferred)
        if file_identity(src) is None:
            return False, None, "Staging-Ausgabe fehlt"
        count = max(1, min(100, int(attempts)))
        for index in range(count):
            target = wanted if index == 0 else wanted.with_name(
                f"{wanted.stem}-{uuid.uuid4().hex[:12]}{wanted.suffix}")
            ok, error = _atomic_move_no_clobber(src, target)
            if ok:
                return True, target, ""
            if file_identity(src) is None:
                # Der atomare Move hat die Quelle bereits weggenommen. Das Ziel
                # bleibt als sichtbare Recovery unangetastet, auch wenn eine
                # nachträgliche Identitätsprüfung nicht eindeutig war.
                return False, target if os.path.lexists(str(target)) else None, error
            if os.path.lexists(str(target)):
                continue
            return False, None, error
        return False, None, "Kein freier eindeutiger Ausgabename gefunden"
    except Exception as exc:
        fallback = Path(staged) if file_identity(staged) is not None else None
        return False, fallback, f"Publikation: {type(exc).__name__}: {exc}"


def _retain_visible(staged, source, label) -> tuple:
    """Bewahrt Staging unter einem unvorhersagbaren Recovery-Namen."""
    try:
        return _publish_unique(staged, _visible_name(source, label))
    except Exception as exc:
        fallback = Path(staged) if file_identity(staged) is not None else None
        return False, fallback, f"Recovery: {type(exc).__name__}: {exc}"


def _release_bound_snapshot(snapshot, source, expected_identity, work_dir) -> tuple:
    """Entfernt den Quell-Snapshot ohne Hardlink/Unlink-Race.

    Der öffentliche Quellpfad wird zuerst atomar in die private Arbeitsmappe
    geclaimt. Erst während diese identische Kopie sicher besteht, darf der
    Snapshot-Link verschwinden. Anschließend wird das Original no-clobber
    zurückgelegt. Taucht dabei ein fremder Pfad auf, bleibt das Original als
    sichtbare Recovery erhalten. Liefert ``(restored, recovery, error)``.
    """
    claim = None
    try:
        snap, src = Path(snapshot), Path(source)
        claim = Path(work_dir) / "source-cleanup-claim.mkv"
        if file_identity(snap) != expected_identity:
            return False, snap, "Snapshot-Identität wurde verändert"
        if os.path.lexists(str(claim)):
            return False, snap, "Interner Cleanup-Claim ist belegt"
        claimed, claim_error = _atomic_move_no_clobber(src, claim)
        if not claimed:
            kept, path, keep_error = _retain_visible(
                snap, src, "source-preserved")
            return False, path if kept else snap, claim_error or keep_error
        if file_identity(claim) != expected_identity:
            if not os.path.lexists(str(src)):
                _atomic_move_no_clobber(claim, src)
            kept, path, keep_error = _retain_visible(
                snap, src, "source-preserved")
            return (False, path if kept else snap,
                    "Quellpfad wurde beim Snapshot-Cleanup ausgetauscht"
                    + (f"; {keep_error}" if keep_error else ""))
        try:
            snap.unlink()
        except Exception as exc:
            if not os.path.lexists(str(src)):
                _atomic_move_no_clobber(claim, src)
            return False, snap, f"Snapshot nicht entfernbar: {type(exc).__name__}: {exc}"
        restored, restore_error = _atomic_move_no_clobber(claim, src)
        if restored:
            return True, None, ""
        kept, path, keep_error = _retain_visible(
            claim, src, "source-preserved")
        detail = restore_error or "Original nicht zurücklegbar"
        if keep_error:
            detail += f"; {keep_error}"
        return False, path if kept else claim, detail
    except Exception as exc:
        fallback = claim if claim is not None and file_identity(claim) is not None else snapshot
        return False, fallback, f"Snapshot-Cleanup: {type(exc).__name__}: {exc}"


def _replace_validated(stage, source, expected_identity, work_dir) -> tuple:
    """Atomarer Windows-Commit mit Quell-Claim und TOCTOU-Prüfung.

    Liefert ``(ok, final_path, backup_path, error)``. Bei jedem Fehler bleiben
    Stage und gegebenenfalls geclaimte Quelle bestehen. Wirft nie.
    """
    try:
        staged, src = Path(stage), Path(source)
        backup = Path(work_dir) / "source-before-commit.mkv"
        stage_identity = file_identity(staged)
        if stage_identity is None:
            return False, None, None, "Validierte Ausgabe fehlt"
        if expected_identity is None or file_identity(src) != expected_identity:
            return False, None, None, "Quelle wurde vor dem Commit ausgetauscht"
        if os.path.lexists(str(backup)):
            return False, None, backup, "Interner Backup-Pfad ist belegt"

        claimed, claim_error = _atomic_move_no_clobber(src, backup)
        if not claimed:
            return False, None, backup if file_identity(backup) is not None else None, (
                f"Quelle konnte nicht sicher geclaimt werden: {claim_error}")
        # Ein Austausch exakt zwischen Vorprüfung und Rename landet im Backup,
        # wird hier erkannt und niemals durch die Stage ersetzt.
        if file_identity(backup) != expected_identity:
            if not os.path.lexists(str(src)):
                _atomic_move_no_clobber(backup, src)
            return False, None, backup if file_identity(backup) is not None else None, (
                "Quellpfad wurde im Commitfenster ausgetauscht")

        published, publish_error = _atomic_move_no_clobber(staged, src)
        if not published:
            # Ein später Race-Gewinner am Quellpfad bleibt unangetastet. Nur wenn
            # der Pfad noch frei ist, wird das erwartete Original zurückgelegt.
            if not os.path.lexists(str(src)):
                _atomic_move_no_clobber(backup, src)
            return False, None, backup if file_identity(backup) is not None else None, (
                f"Validierte Ausgabe nicht übernommen: {publish_error}")
        if file_identity(src) != stage_identity:
            return False, src, backup, "Übernommene Ausgabe ist nicht identitätsgleich"

        # Der Benutzer hat Ersetzen ausdrücklich gewählt. Gelöscht werden nur
        # die zwei privaten, UUID-geschützten Links auf das exakt gebundene
        # Original; bei jeder Unsicherheit bleiben sie als Recovery bestehen.
        try:
            if file_identity(backup) == expected_identity:
                backup.unlink()
            else:
                return True, src, backup, "Vorherige Quelle blieb als Recovery erhalten"
        except Exception as exc:
            return (True, src, backup,
                    f"Vorherige Quelle blieb als Recovery erhalten: "
                    f"{type(exc).__name__}: {exc}")
        return True, src, None, ""
    except Exception as exc:
        return False, None, None, f"Commit: {type(exc).__name__}: {exc}"


def add_audio(mkvmerge, mkv, out, additions, *, on_progress=None, on_log=None,
              timeout=None) -> tuple:
    """Kompatibilitäts-API mit exklusivem Staging und exaktem No-Clobber-Ziel.

    mkvmerge sieht nie den vorhersagbaren Zielpfad. Für die vollständige
    Quellidentitäts- und Medienprüfung nutzt die GUI
    :func:`add_audio_transaction`. Liefert ``(ok, error)`` und wirft nie.
    """
    work_dir = stage = None
    try:
        source, destination = Path(str(mkv)), Path(str(out))
        if file_identity(source) is None:
            return False, "MKV ist keine regulaere Datei"
        if not destination.parent.is_dir():
            return False, "Ausgabeordner nicht gefunden"
        try:
            if source.resolve(strict=True) == destination.resolve(strict=False):
                return False, "Ausgabe darf nicht die Quell-MKV sein"
        except Exception as exc:
            return False, f"Ausgabepfad nicht pruefbar: {type(exc).__name__}: {exc}"
        if os.path.lexists(str(destination)):
            return False, "Ausgabedatei existiert bereits"
        work_dir = Path(tempfile.mkdtemp(
            prefix=".ultra-addaudio-merge-", dir=str(destination.parent)))
        stage = work_dir / "output.mkv"
        ok, error = _merge_audio_to_stage(
            mkvmerge, source, stage, additions, on_progress=on_progress,
            on_log=on_log, timeout=timeout)
        if not ok or file_identity(stage) is None:
            if file_identity(stage) is not None:
                kept, path, keep_error = _retain_visible(
                    stage, destination, "unverified")
                if kept and path is not None:
                    error = f"{error}; ungeprüfte Ausgabe bewahrt: {path.name}"
                elif keep_error:
                    error = f"{error}; {keep_error}"
            return False, error or "mkvmerge-Ausgabe fehlt"
        published, publish_error = _atomic_move_no_clobber(stage, destination)
        if not published:
            kept, path, keep_error = _retain_visible(
                stage, destination, "uncommitted")
            detail = f"Ausgabe nicht publizierbar: {publish_error}"
            if kept and path is not None:
                detail += f"; Merge bewahrt: {path.name}"
            elif keep_error:
                detail += f"; {keep_error}"
            return False, detail
        return True, ""
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"
    finally:
        try:
            if work_dir is not None:
                release_staging_directory(work_dir)
        except Exception:
            pass


def add_audio_transaction(mkvmerge, mkv, additions, *, replace=False,
                          validator=None, prepare=None, on_progress=None,
                          on_log=None, timeout=None) -> tuple:
    """Mischt, vollprüft und übernimmt eine MKV als sichere Transaktion.

    ``prepare(snapshot, additions)`` kann Track-Identifikation und Auto-Sync
    nach dem Quell-Bind durchführen. ``validator(output, snapshot)`` muss
    ``(bool, error)`` liefern. Rückgabe: ``(ok, error, details)``. Wirft nie.
    """
    info = {
        "final_path": "", "output_recovery": "", "source_recovery": "",
        "work_dir": "", "validated": False, "replaced": False,
        "source_changed": False,
    }
    work_dir = stage = snapshot = backup = None
    expected_identity = None
    preserve_snapshot = False
    replace_succeeded = False

    def _copy_items(values):
        try:
            if not isinstance(values, (list, tuple)):
                return []
            return [dict(item) if isinstance(item, dict) else item
                    for item in values]
        except Exception:
            return []

    try:
        tool = _resolve_tool(mkvmerge)
        source = Path(str(mkv))
        raw_additions = _copy_items(additions)
        if not tool:
            return False, "mkvmerge nicht gefunden", info
        if not callable(validator):
            return False, "Vollständige Ausgabeprüfung fehlt", info
        if file_identity(source) is None:
            return False, "MKV ist keine reguläre Datei", info
        if not raw_additions:
            return False, "keine Audiodateien angegeben", info

        work_dir, stage, error = reserve_staging_output(source, "addaudio")
        if work_dir is None or stage is None:
            return False, error or "Staging nicht möglich", info
        work_dir, stage = Path(work_dir), Path(stage)
        snapshot = work_dir / "source-snapshot.mkv"
        if os.path.lexists(str(snapshot)):
            return False, "Interner Snapshot-Pfad ist belegt", info
        try:
            # Nur ein zusätzlicher Link, kein Unlink: Ein späterer Pfadtausch
            # kann die gebundene Originaldatei dadurch nicht vernichten.
            os.link(str(source), str(snapshot))
        except Exception as exc:
            return (False,
                    f"Quell-Snapshot nicht möglich: {type(exc).__name__}: {exc}",
                    info)
        expected_identity = file_identity(snapshot)
        if expected_identity is None or file_identity(source) != expected_identity:
            preserve_snapshot = True
            info["source_changed"] = True
            return False, "Quelle wurde beim Erstellen des Snapshots ausgetauscht", info

        try:
            prepared_result = (prepare(snapshot, raw_additions)
                               if callable(prepare)
                               else prepare_additions(tool, raw_additions))
        except Exception as exc:
            return (False,
                    f"Audiospur-Vorbereitung: {type(exc).__name__}: {exc}", info)
        if (not isinstance(prepared_result, tuple)
                or len(prepared_result) != 2):
            return False, "Audiospur-Vorbereitung ist nicht eindeutig", info
        prepared, prepare_error = prepared_result
        prepared = _copy_items(prepared)
        if not prepared:
            return False, str(prepare_error or "keine eindeutigen Audiospuren"), info
        if file_identity(snapshot) != expected_identity:
            preserve_snapshot = True
            return False, "Quell-Snapshot wurde bei der Vorbereitung verändert", info

        ok, merge_error = _merge_audio_to_stage(
            tool, snapshot, stage, prepared, on_progress=on_progress,
            on_log=on_log, timeout=timeout)
        stage_identity = file_identity(stage)
        if not ok or stage_identity is None:
            return False, merge_error or "mkvmerge-Ausgabe fehlt", info
        if file_identity(snapshot) != expected_identity:
            preserve_snapshot = True
            return False, "Quell-Snapshot wurde beim Mischen verändert", info

        # Explizite Identitätsprüfung VOR dem Vollscan. Validiert wird weiterhin
        # gegen den unveränderten Snapshot; ein Konflikt sperrt nur den Commit.
        if file_identity(source) != expected_identity:
            preserve_snapshot = True
            info["source_changed"] = True
        try:
            validation = validator(stage, snapshot)
        except Exception as exc:
            return False, f"Ausgabeprüfung: {type(exc).__name__}: {exc}", info
        if (not isinstance(validation, tuple) or len(validation) != 2
                or not isinstance(validation[0], bool)):
            return False, "Ausgabeprüfung ist nicht eindeutig", info
        valid, validation_error = validation
        if not valid:
            return False, str(validation_error or "Ausgabeprüfung fehlgeschlagen"), info
        if file_identity(stage) != stage_identity:
            return False, "Ausgabe wurde während der Prüfung verändert", info
        if file_identity(snapshot) != expected_identity:
            preserve_snapshot = True
            return False, "Quell-Snapshot wurde während der Prüfung verändert", info
        info["validated"] = True

        # Zweite Identitätsprüfung unmittelbar VOR dem Commit.
        if file_identity(source) != expected_identity:
            preserve_snapshot = True
            info["source_changed"] = True
            return (False,
                    "Original nicht ersetzt: Quelle wurde während der Verarbeitung "
                    "ausgetauscht", info)

        if replace:
            committed, final_path, backup, commit_error = _replace_validated(
                stage, source, expected_identity, work_dir)
            if final_path is not None:
                info["final_path"] = str(final_path)
            if not committed:
                if file_identity(source) != expected_identity:
                    preserve_snapshot = True
                    info["source_changed"] = True
                return False, commit_error or "Ausgabe nicht übernommen", info
            replace_succeeded = True
            info["replaced"] = True
            cleanup_note = ""
            try:
                if file_identity(snapshot) == expected_identity:
                    snapshot.unlink()
                    snapshot = None
                else:
                    cleanup_note = "Quell-Snapshot blieb im Arbeitsordner erhalten"
            except Exception as exc:
                cleanup_note = ("Quell-Snapshot blieb im Arbeitsordner erhalten: "
                                f"{type(exc).__name__}: {exc}")
            note = "; ".join(part for part in (commit_error, cleanup_note) if part)
            return True, note, info

        preferred = source.with_name(source.stem + ".addaudio.mkv")
        committed, final_path, commit_error = _publish_unique(stage, preferred)
        if final_path is not None:
            info["final_path"] = str(final_path)
        if not committed:
            return False, commit_error or "Ausgabe nicht publiziert", info
        if file_identity(source) != expected_identity:
            preserve_snapshot = True
            info["source_changed"] = True
            info["output_recovery"] = str(final_path or "")
            return (False,
                    "Quelle wurde im Commitfenster verändert; validierte Ausgabe "
                    "blieb separat erhalten", info)
        # Auch das Entfernen des Hardlink-Snapshots ist Teil der erfolgreichen
        # Transaktion. Der atomare Cleanup-Claim schließt einen Pfadtausch exakt
        # zwischen Identitätsprüfung und ``unlink`` aus.
        restored, recovery, cleanup_error = _release_bound_snapshot(
            snapshot, source, expected_identity, work_dir)
        if file_identity(snapshot) is None:
            snapshot = None
        if not restored:
            if recovery is not None:
                info["source_recovery"] = str(recovery)
            info["source_changed"] = file_identity(source) != expected_identity
            info["output_recovery"] = str(final_path or "")
            return (False,
                    cleanup_error or "Quelle beim Snapshot-Cleanup verändert",
                    info)
        return True, "", info
    except Exception as exc:
        return False, f"Add-Audio-Transaktion: {type(exc).__name__}: {exc}", info
    finally:
        try:
            source = Path(str(mkv))
        except Exception:
            source = Path("addaudio-source.mkv")

        # Jede verbliebene Merge-Ausgabe wird sichtbar bewahrt; nie rekursiv
        # löschen und nie unter einem vorhersagbaren Fremdziel überschreiben.
        try:
            if stage is not None and file_identity(stage) is not None:
                label = "validated-recovery" if info.get("validated") else "unverified"
                kept, kept_path, _error = _retain_visible(stage, source, label)
                if kept and kept_path is not None:
                    info["output_recovery"] = str(kept_path)
                    if not info.get("final_path"):
                        info["final_path"] = str(kept_path)
        except Exception:
            pass

        # Bei einem fremden/fehlenden Quellpfad ist der Snapshot die letzte
        # sichere Referenz auf das ursprüngliche MKV und bleibt sichtbar erhalten.
        try:
            current_identity = file_identity(source)
            should_keep = bool(
                preserve_snapshot
                or (expected_identity is not None
                    and current_identity != expected_identity
                    and not replace_succeeded))
            if snapshot is not None and file_identity(snapshot) is not None:
                if should_keep:
                    kept, kept_path, _error = _retain_visible(
                        snapshot, source, "source-preserved")
                    if kept and kept_path is not None:
                        info["source_recovery"] = str(kept_path)
                elif replace_succeeded and file_identity(snapshot) == expected_identity:
                    # Beim ausdrücklich gewünschten Ersetzen ist das alte
                    # Original bereits erfolgreich abgelöst; der private Link
                    # darf gezielt verschwinden.
                    snapshot.unlink()
                elif work_dir is not None:
                    restored, recovery, _error = _release_bound_snapshot(
                        snapshot, source, expected_identity, work_dir)
                    if not restored and recovery is not None:
                        info["source_recovery"] = str(recovery)
        except Exception:
            pass

        # Ein im kritischen Fenster geclaimter fremder/alter Quellpfad wird
        # niemals gelöscht, sondern ebenfalls sichtbar no-clobber publiziert.
        try:
            if backup is not None and file_identity(backup) is not None:
                kept, kept_path, _error = _retain_visible(
                    backup, source, "source-preserved")
                if kept and kept_path is not None and not info.get("source_recovery"):
                    info["source_recovery"] = str(kept_path)
        except Exception:
            pass

        try:
            if work_dir is not None and not release_staging_directory(work_dir):
                if Path(work_dir).exists():
                    info["work_dir"] = str(work_dir)
        except Exception:
            try:
                if work_dir is not None and Path(work_dir).exists():
                    info["work_dir"] = str(work_dir)
            except Exception:
                pass
