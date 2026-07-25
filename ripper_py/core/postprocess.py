# core/postprocess.py
"""
Nachbearbeitung fertiger MKVs (alles optional, alles defensiv – wirft nie):

* **Forced-Untertitel** erkennen und korrekt flaggen  (Feature #2)
* **Standard-Audiospur** auf die bevorzugte Sprache setzen, Kommentar-Spuren
  dabei ueberspringen                                  (Feature #4)
* **Deep-Verify**: ffmpeg-Decode-Test + Stream-Check gegen stille Fehlrips
                                                       (Feature #3)

Die *Entscheidungs*-Logik (welche Spur wird wie geflaggt) ist rein und ohne
Seiteneffekte – dadurch testbar. Nur die duennen `curate_tracks` /
`deep_verify`-Wrapper rufen mkvmerge/mkvpropedit/ffmpeg als Subprozess auf.

mkvmerge/mkvpropedit/ffmpeg-Pfade werden vom Aufrufer uebergeben.
"""

import os
import re
import json
import shutil
import subprocess
from pathlib import Path

# CREATE_NO_WINDOW nur unter Windows; sonst 0 (POSIX akzeptiert 0).
_CNW = 0x08000000 if os.name == "nt" else 0

# Namensbestandteile, die auf eine Kommentar-/Audiokommentar-Spur hindeuten.
COMMENTARY_HINTS = ("commentary", "kommentar", "audiokommentar", "audio comment",
                    "director", "regie", "making of", "behind the scenes")

# Standard-Reihenfolge bevorzugter Audiosprachen (deutsch zuerst).
DEFAULT_PREFER_LANGS = ("de", "ger", "deu", "en", "eng", "ja", "jpn")


# ── mkvmerge -J parsen ────────────────────────────────────────────────────────

def parse_tracks(mkvmerge_json_text):
    """``mkvmerge -J``-Ausgabe (Text) -> Liste von Track-Dicts. Pure. Wirft nie.

    Jedes Dict: id, type ('video'|'audio'|'subtitles'), type_index (1-basiert je
    Typ – fuer mkvpropedit a1/s2/…), codec, lang, name, forced(bool), default(bool),
    number.
    """
    try:
        info = json.loads(mkvmerge_json_text)
        if not isinstance(info, dict):
            return []
        raw_tracks = info.get("tracks", [])
        if not isinstance(raw_tracks, list):
            return []
        out = []
        counts = {"audio": 0, "video": 0, "subtitles": 0}
        for tr in raw_tracks:
            if not isinstance(tr, dict):
                continue
            t = tr.get("type", "")
            props = tr.get("properties", {}) or {}
            if not isinstance(props, dict):
                props = {}
            if t in counts:
                counts[t] += 1
                tindex = counts[t]
            else:
                tindex = 0
            out.append({
                "id": tr.get("id"),
                "type": t,
                "type_index": tindex,
                "codec": tr.get("codec", "") or "",
                "lang": (props.get("language_ietf") or props.get("language") or "und"),
                "name": props.get("track_name", "") or "",
                "forced": bool(props.get("forced_track", False)),
                "default": bool(props.get("default_track", False)),
                "number": props.get("number"),
            })
        return out
    except Exception:
        return []


def is_commentary(name):
    """True, wenn der Spurname auf einen Audiokommentar hindeutet. Pure."""
    try:
        n = str(name or "").lower()
        return any(h in n for h in COMMENTARY_HINTS)
    except Exception:
        return False


def container_title(mkvmerge_json_text):
    """Segment-/Container-Titel aus ``mkvmerge -J`` (info.title). Pure. Wirft nie."""
    try:
        info = json.loads(mkvmerge_json_text)
        if not isinstance(info, dict):
            return ""
        container = info.get("container", {}) or {}
        if not isinstance(container, dict):
            return ""
        props = container.get("properties", {}) or {}
        if not isinstance(props, dict):
            return ""
        return str(props.get("title") or "").strip()
    except Exception:
        return ""


# Default-/Platzhalter-Titel, die MakeMKV o.ae. hinterlaesst (z.B. "Folge 1",
# "Titel 1", "title_t00", "Episode 3"). Solche sollen nie in der fertigen Datei
# stehenbleiben.
_DEFAULT_TITLE_RE = re.compile(
    r"^(folge|titel|title|episode|kapitel|chapter|track|disc)\s*\d+$", re.IGNORECASE)
_DEFAULT_TITLE_RE2 = re.compile(r"^title_t?\d+$", re.IGNORECASE)


def looks_like_default_title(title):
    """True, wenn der Titel leer ist oder wie ein MakeMKV-Default aussieht. Pure."""
    try:
        t = str(title or "").strip()
        if not t:
            return True
        return bool(_DEFAULT_TITLE_RE.match(t) or _DEFAULT_TITLE_RE2.match(t))
    except Exception:
        return True


def selector(track):
    """mkvpropedit-Track-Selektor aus einem Track-Dict, z.B. 'track:a1'. Pure."""
    try:
        if not isinstance(track, dict):
            return ""
        code = {"audio": "a", "video": "v", "subtitles": "s"}.get(
            track.get("type", ""), "")
        index = track.get("type_index", 0)
        if isinstance(index, bool):
            return ""
        index = int(index)
        if not code or index < 1:
            return ""
        return f"track:{code}{index}"
    except Exception:
        return ""


def _norm_lang(lang):
    try:
        code = str(lang or "").lower().split("-")[0].strip()
        aliases = {
            "de": "de", "deu": "de", "ger": "de",
            "en": "en", "eng": "en",
            "fr": "fr", "fra": "fr", "fre": "fr",
            "es": "es", "spa": "es", "esp": "es",
            "it": "it", "ita": "it",
            "ja": "ja", "jpn": "ja",
            "nl": "nl", "nld": "nl", "dut": "nl",
            "pt": "pt", "por": "pt",
        }
        return aliases.get(code, code)
    except Exception:
        return ""


# ── Entscheidungs-Logik (pure) ────────────────────────────────────────────────

def decide_forced_edits(tracks):
    """Welche Untertitelspuren sollten 'forced' sein? Sicher (nur eindeutige
    Signale): vorhandenes forced_track-Flag oder 'forced'/'erzwungen' im Namen.
    Liefert nur *noetige* Aenderungen als Liste (selector, 'flag-forced', '1'|'0').
    Pure. Setzt nie faelschlich forced auf eine normale Vollspur."""
    try:
        edits = []
        for tr in (tracks or []):
            if not isinstance(tr, dict) or tr.get("type") != "subtitles":
                continue
            name = str(tr.get("name") or "").lower()
            want = bool(tr.get("forced")) or "forced" in name or "erzwung" in name
            sel = selector(tr)
            if want and not tr.get("forced") and sel:
                edits.append((sel, "flag-forced", "1"))
        return edits
    except Exception:
        return []


def choose_default_audio(tracks, prefer_langs=DEFAULT_PREFER_LANGS):
    """Waehlt die Audiospur, die Standard sein soll: erste Nicht-Kommentar-Spur in
    bevorzugter Sprachreihenfolge; sonst erste Nicht-Kommentar-Spur; sonst erste
    Audiospur. Liefert das gewaehlte Track-Dict oder None. Pure."""
    try:
        audios = [t for t in (tracks or [])
                  if isinstance(t, dict) and t.get("type") == "audio"]
        if not audios:
            return None
        pool = [t for t in audios if not is_commentary(t.get("name"))] or audios
        prefs = (prefer_langs if not isinstance(prefer_langs, (str, bytes))
                 else (prefer_langs,))
        for pl in (prefs or []):
            for t in pool:
                if _norm_lang(t.get("lang")) == _norm_lang(pl):
                    return t
        return pool[0]
    except Exception:
        return None


def decide_audio_edits(tracks, prefer_langs=DEFAULT_PREFER_LANGS):
    """Standard-Flag der Audiospuren so setzen, dass genau die gewaehlte Spur
    default ist. Liefert (chosen_selector|None, edits) mit edits als Liste
    (selector, 'flag-default', '1'|'0') – nur fuer noetige Aenderungen. Pure."""
    try:
        chosen = choose_default_audio(tracks, prefer_langs)
        chosen_sel = selector(chosen)
        if not chosen or not chosen_sel:
            return None, []
        edits = []
        for t in (tracks or []):
            if not isinstance(t, dict) or t.get("type") != "audio":
                continue
            want = (t is chosen)
            sel = selector(t)
            if sel and bool(t.get("default")) != want:
                edits.append((sel, "flag-default", "1" if want else "0"))
        return chosen_sel, edits
    except Exception:
        return None, []


def build_propedit_cmd(mkvpropedit, mkv_path, edits):
    """edits: Liste (selector, prop, value). Leere Liste -> []. Pure."""
    try:
        if not edits:
            return []
        cmd = [str(mkvpropedit), str(mkv_path)]
        for edit in edits:
            if not isinstance(edit, (list, tuple)) or len(edit) != 3:
                return []
            sel, prop, val = edit
            if not sel or not prop:
                return []
            cmd += ["--edit", str(sel), "--set", f"{prop}={val}"]
        return cmd
    except Exception:
        return []


def parse_prefer_langs(text):
    """Komma-/Leerzeichen-getrennte Sprachliste -> Tupel. Leer -> Default. Pure."""
    try:
        if not text:
            return DEFAULT_PREFER_LANGS
        parts = [p.strip().lower() for p in
                 str(text).replace(";", ",").replace(" ", ",").split(",")]
        parts = [p for p in parts if p]
        return tuple(parts) or DEFAULT_PREFER_LANGS
    except Exception:
        return DEFAULT_PREFER_LANGS


# ── Wrapper mit Subprozess (duenn) ────────────────────────────────────────────

def _mkvmerge_json(mkv_path, mkvmerge, timeout=120):
    """Roh-Ausgabe von ``mkvmerge -J`` als Text. Leer bei Fehler. Wirft nie."""
    try:
        if not mkvmerge or not Path(str(mkv_path)).exists():
            return ""
        r = subprocess.run(
            [str(mkvmerge), "-J", str(mkv_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, creationflags=_CNW)
        return r.stdout or ""
    except Exception:
        return ""


def read_tracks(mkv_path, mkvmerge, timeout=120):
    """Ruft ``mkvmerge -J`` auf und liefert geparste Tracks. Wirft nie."""
    try:
        return parse_tracks(_mkvmerge_json(mkv_path, mkvmerge, timeout=timeout))
    except Exception:
        return []


def curate_tracks(mkv_path, mkvmerge, mkvpropedit, *, set_forced=True,
                  set_default_audio=True, prefer_langs=DEFAULT_PREFER_LANGS,
                  desired_title="", timeout=120):
    """Setzt Forced-Untertitel-Flags, die Standard-Audiospur und – falls der
    eingebettete Titel ein Default ist (z.B. „Folge 1") – den Segment-Titel per
    mkvpropedit. Liefert (ok, changes:list[str], err). Wirft nie."""
    changes = []
    try:
        if not mkvpropedit or not Path(str(mkvpropedit)).exists():
            return False, changes, "mkvpropedit nicht gefunden"
        raw = _mkvmerge_json(mkv_path, mkvmerge, timeout=timeout)
        tracks = parse_tracks(raw)
        if not tracks:
            return False, changes, "Keine Spuren gelesen (mkvmerge?)"

        edits = []
        # Titel-Sanity: leeren/Default-Titel auf den Wunschtitel (Dateiname) setzen.
        desired_title = str(desired_title or "").strip()
        if desired_title and not looks_like_default_title(desired_title):
            if looks_like_default_title(container_title(raw)):
                edits.append(("info", "title", desired_title))
                changes.append(f"Titel -> {desired_title}")
        if set_forced:
            fe = decide_forced_edits(tracks)
            edits += fe
            for sel, _, _ in fe:
                changes.append(f"forced: {sel}")
        if set_default_audio:
            chosen, ae = decide_audio_edits(tracks, prefer_langs)
            edits += ae
            if ae and chosen:
                changes.append(f"Standard-Audio -> {chosen}")

        if not edits:
            return True, changes, ""   # nichts zu tun ist Erfolg

        cmd = build_propedit_cmd(mkvpropedit, mkv_path, edits)
        if not cmd:
            return False, [], "Ungültige Track-Änderungen"
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           creationflags=_CNW)
        if r.returncode == 0:
            return True, changes, ""
        # ``changes`` beschreibt nur erfolgreich angewendete Aenderungen. Ein
        # externer Schreibfehler darf nie wie ein Teilerfolg aussehen.
        return False, [], (r.stderr or r.stdout or "mkvpropedit-Fehler")[-300:]
    except Exception as e:
        return False, [], f"{type(e).__name__}: {e}"


# ── Deep-Verify ───────────────────────────────────────────────────────────────

def parse_ffprobe_streams(json_text):
    """``ffprobe -show_streams -of json`` -> Dict mit Zaehlern. Pure. Wirft nie."""
    try:
        info = json.loads(json_text)
        if not isinstance(info, dict):
            return {}
        streams = info.get("streams", [])
        if not isinstance(streams, list):
            return {}
        n_v = n_a = n_s = 0
        for st in streams:
            if not isinstance(st, dict):
                continue
            t = st.get("codec_type")
            if t == "video":
                n_v += 1
            elif t == "audio":
                n_a += 1
            elif t == "subtitle":
                n_s += 1
        return {"has_video": n_v > 0, "has_audio": n_a > 0,
                "n_video": n_v, "n_audio": n_a, "n_sub": n_s}
    except Exception:
        return {}


def detect_hdr(ffprobe_json):
    """Bestimmt die HDR-Art aus ``ffprobe -show_streams``-JSON der Videospur.
    Liefert 'Dolby Vision' / 'HDR10+' / 'HDR10' / 'HLG' / 'SDR' / '' (unbekannt).
    Pure. Wirft nie."""
    try:
        info = json.loads(ffprobe_json)
        if not isinstance(info, dict):
            return ""
        streams = info.get("streams", [])
        if not isinstance(streams, list):
            return ""
        for st in streams:
            if not isinstance(st, dict) or st.get("codec_type") != "video":
                continue
            transfer = str(st.get("color_transfer") or "").lower()
            side_data = st.get("side_data_list") or []
            if not isinstance(side_data, list):
                side_data = []
            sd_types = " ".join(
                str(sd.get("side_data_type", "")).lower()
                for sd in side_data if isinstance(sd, dict))
            if "dovi" in sd_types or "dolby vision" in sd_types:
                return "Dolby Vision"
            if ("hdr10+" in sd_types or "smpte2094" in sd_types
                    or "dynamic hdr" in sd_types):
                return "HDR10+"
            if transfer in ("smpte2084", "smpte 2084", "pq"):
                return "HDR10"
            if transfer in ("arib-std-b67", "hlg"):
                return "HLG"
            return "SDR"
        return ""
    except Exception:
        return ""


def is_hdr(label):
    """True, wenn das Label eine HDR-Variante ist (nicht SDR/leer/unbekannt). Pure."""
    try:
        return str(label or "").strip().lower() not in ("", "sdr")
    except Exception:
        return False


def summarize_decode_errors(ffmpeg_stderr, max_lines=5):
    """Aus dem stderr von ``ffmpeg -v error … -f null -`` echte Fehlerzeilen
    extrahieren. Liefert (ok, issues:list[str]). Pure."""
    try:
        lines = [ln.strip() for ln in str(ffmpeg_stderr or "").splitlines()
                 if ln.strip()]
        limit = max(0, int(max_lines))
        return (len(lines) == 0, lines[:limit])
    except Exception:
        return False, ["Decode-Ausgabe nicht auswertbar"]


def packet_scan(mkv_path, ffmpeg, *, timeout=7200):
    """Liest alle Matroska-Streams paketweise bis zum Dateiende. Wirft nie.

    Anders als ``mkvmerge --identify`` erkennt dieser Copy-Remux nach
    ``os.devnull`` auch abgeschnittene Cluster am Dateiende, ohne Video oder
    Audio neu zu decodieren. Rueckgabe: True bestanden, False Fehler bewiesen,
    None ohne verfuegbares Werkzeug bzw. nicht ausfuehrbar.
    """
    try:
        media = Path(str(mkv_path))
        if not media.is_file():
            return False, ["Datei fehlt"]
        raw_tool = str(ffmpeg or "").strip()
        tool = (raw_tool if raw_tool and Path(raw_tool).is_file()
                else shutil.which(raw_tool))
        if not tool:
            return None, ["ffmpeg fehlt – Dateiende nicht vollstaendig pruefbar"]
        result = subprocess.run(
            [str(tool), "-nostdin", "-v", "error", "-xerror", "-i",
             str(media), "-map", "0", "-c", "copy", "-f", "matroska",
             "-y", os.devnull],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout, creationflags=_CNW)
        errors = [line.strip() for line in (result.stderr or "").splitlines()
                  if line.strip()]
        if result.returncode != 0 or errors:
            detail = " | ".join(errors[:5])
            if not detail:
                detail = f"ffmpeg Exit {result.returncode}"
            return False, ["Paket-Vollscan: " + detail]
        return True, []
    except Exception as e:
        return None, [f"Paket-Vollscan nicht ausfuehrbar: {type(e).__name__}"]


def _media_track_counts(tracks):
    """Zaehlt Video-, Audio- und Untertitelspuren. Pure; wirft nie."""
    try:
        counts = {"video": 0, "audio": 0, "subtitles": 0}
        if not isinstance(tracks, list):
            return counts
        for track in tracks:
            if not isinstance(track, dict):
                continue
            kind = track.get("type")
            if kind in counts:
                counts[kind] += 1
        return counts
    except Exception:
        return {"video": 0, "audio": 0, "subtitles": 0}


def validate_media_output(mkv_path, mkvmerge, ffmpeg, source_path=None,
                          expected_audio_delta=0):
    """Prueft Pflichtspuren und komplettes Dateiende vor einem Ersetzen.

    Geeignet fuer Transcode-/Normalize-Ausgaben. Ein Tool-Erfolg oder eine
    positive Dateigroesse allein ist kein Integritaetsbeweis. Wenn
    ``source_path`` gesetzt ist, muessen Video- und Untertitelanzahl exakt mit
    der Quelle uebereinstimmen. Audio muss der Quellanzahl plus
    ``expected_audio_delta`` entsprechen (Standard 0). Wirft nie.
    """
    try:
        path = Path(str(mkv_path))
        if not path.is_file() or path.stat().st_size <= 8:
            return False, "Ausgabedatei fehlt oder ist leer"
        tracks = read_tracks(path, mkvmerge)
        output_counts = _media_track_counts(tracks)
        if output_counts["video"] < 1 or output_counts["audio"] < 1:
            return False, "Video- oder Audiospur fehlt"
        try:
            if isinstance(expected_audio_delta, bool):
                raise ValueError
            audio_delta = int(expected_audio_delta)
            if audio_delta < 0 or str(expected_audio_delta).strip() != str(audio_delta):
                raise ValueError
        except Exception:
            return False, "Erwartete Audiospur-Aenderung ist ungueltig"
        if source_path is None and audio_delta:
            return False, "Audiospur-Zuwachs erfordert eine Quelldatei"
        if source_path is not None:
            source = Path(str(source_path))
            if not source.is_file():
                return False, "Quelldatei fuer Spurvergleich fehlt"
            source_tracks = read_tracks(source, mkvmerge)
            source_counts = _media_track_counts(source_tracks)
            if source_counts["video"] < 1 or source_counts["audio"] < 1:
                return False, "Quellspuren nicht zuverlaessig lesbar"
            expected_counts = dict(source_counts)
            expected_counts["audio"] += audio_delta
            if output_counts != expected_counts:
                labels = (("video", "Video"), ("audio", "Audio"),
                          ("subtitles", "Untertitel"))
                detail = ", ".join(
                    (f"{label} {source_counts[kind]}->{output_counts[kind]}"
                     if expected_counts[kind] == source_counts[kind] else
                     f"{label} erwartet {expected_counts[kind]}, "
                     f"gefunden {output_counts[kind]}")
                    for kind, label in labels
                    if expected_counts[kind] != output_counts[kind])
                return False, "Spurverlust oder unerwartete Spuraenderung: " + detail
        scan_ok, scan_issues = packet_scan(path, ffmpeg)
        if scan_ok is not True:
            return False, ("Dateiende nicht vollstaendig verifiziert: "
                           + ("; ".join(scan_issues or [])
                              or "unbekannter Fehler"))
        return True, ""
    except Exception as e:
        return False, f"Ausgabe nicht pruefbar: {type(e).__name__}: {e}"


def deep_verify(mkv_path, ffmpeg, ffprobe, *, decode_timeout=3600,
                probe_timeout=60):
    """Gründliche Prüfung der fertigen Datei. Wirft nie.

    Liefert ``(status, issues)`` mit drei ehrlichen Zuständen:
    ``True`` = vollständig bestanden, ``False`` = Fehler nachgewiesen,
    ``None`` = nicht vollständig prüfbar. Fehlende Tools oder Ausnahmen dürfen
    dadurch niemals mehr als grüner Erfolg erscheinen.

    1. ffprobe: Sind Video- UND Audiospur vorhanden?
    2. ffmpeg-Decode-Test aller Video- und Audiospuren: meldet Korruption.
       Explizites ``-map`` verhindert, dass ffmpeg nur die Default-Spuren
       prueft. Kann bei grossen Dateien dauern (daher als Option gedacht).
    """
    failures = []
    inconclusive = []
    try:
        p = Path(str(mkv_path))
        if not p.is_file():
            return False, ["Datei fehlt"]

        # 1. Stream-Vorhandensein
        probe_path = Path(str(ffprobe)) if ffprobe else None
        if probe_path is None or not probe_path.is_file():
            inconclusive.append("ffprobe fehlt – Spuren nicht geprüft")
        else:
            try:
                r = subprocess.run(
                    [str(probe_path), "-v", "quiet", "-show_streams", "-of",
                     "json", str(p)],
                    capture_output=True, text=True, timeout=probe_timeout,
                    creationflags=_CNW)
                if r.returncode != 0:
                    inconclusive.append(f"ffprobe fehlgeschlagen (Exit {r.returncode})")
                else:
                    info = parse_ffprobe_streams(r.stdout or "")
                    if not info:
                        inconclusive.append("ffprobe lieferte keine auswertbaren Spuren")
                    else:
                        if not info.get("has_video"):
                            failures.append("keine Videospur")
                        if not info.get("has_audio"):
                            failures.append("keine Audiospur")
            except Exception as e:
                inconclusive.append(
                    f"ffprobe abgebrochen: {type(e).__name__}")

        # 2. Vollständiger Software-Decode-Test
        ffmpeg_path = Path(str(ffmpeg)) if ffmpeg else None
        if ffmpeg_path is None or not ffmpeg_path.is_file():
            inconclusive.append("ffmpeg fehlt – Decode-Test nicht durchgeführt")
        else:
            try:
                r = subprocess.run(
                    [str(ffmpeg_path), "-threads", "0", "-v", "error", "-i",
                     str(p), "-map", "0:v?", "-map", "0:a?",
                     "-f", "null", "-"],
                    capture_output=True, text=True, timeout=decode_timeout,
                    creationflags=_CNW)
                ok_decode, errs = summarize_decode_errors(r.stderr or "")
                if not ok_decode:
                    failures.append("Decode-Fehler: " + " | ".join(errs))
                elif r.returncode != 0:
                    failures.append(f"Decode-Test fehlgeschlagen (Exit {r.returncode})")
            except Exception as e:
                inconclusive.append(
                    f"Decode-Test abgebrochen: {type(e).__name__}")

        issues = failures + inconclusive
        if failures:
            return False, issues
        if inconclusive:
            return None, issues
        return True, []
    except Exception as e:
        return None, [f"Verifikation nicht möglich: {type(e).__name__}"]
