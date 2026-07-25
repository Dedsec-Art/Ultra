# core/metadata.py  –  MKV-Metadaten (mkvpropedit) + XMP-Sidecar + Registry
import subprocess
import os
import re
import shutil
import stat
import tempfile
import uuid
from collections.abc import Mapping
from pathlib import Path
from datetime import datetime


# ─── Feld-Katalog (Details-Panel + Filter) ────────────────────────────────────
# Zentrale Liste ALLER Eigenschaften, die beim Rippen gespeichert werden.
# Das Details-Panel in der Titel-Auswahl zeigt genau diese Felder (mit Wert aus
# dem TMDB-/AniList-Abgleich); abgewaehlte Schluessel landen in MetaExclude und
# werden beim Einbetten uebersprungen.
#
# WICHTIG (1:1-Garantie): Alle Eigenschaften werden ausschliesslich per
# mkvpropedit in den CONTAINER-KOPF geschrieben bzw. als Sidecar-Datei daneben
# gelegt. Die Video-/Audio-/Untertitel-STREAMS der MKV bleiben byte-identisch
# zu dem, was MakeMKV von der Disc gerippt hat.

META_FIELD_LABELS = [
    # (key im Meta-Dict, Anzeigename)
    ("title",           "Titel"),
    ("year",            "Jahr"),
    ("genre",           "Genre"),
    ("overview",        "Beschreibung"),
    ("director",        "Regie"),
    ("cast",            "Schauspieler"),
    ("rating",          "Bewertung (TMDB)"),
    ("tagline",         "Slogan"),
    ("studio",          "Studio"),
    ("country",         "Land"),
    ("original_title",  "Originaltitel"),
    ("runtime",         "Laufzeit (TMDB)"),
    ("status",          "Serien-/Filmstatus"),
    ("tmdb_id",         "TMDB-Id"),
]

# Zusaetzliche Speicher-Bausteine ausserhalb des Meta-Dicts
SPECIAL_FIELD_LABELS = [
    ("episode_title",   "Episodentitel (S..E..)"),
    ("cover",           "Cover-Bild (Attachment)"),
    ("bitrate",         "Gesamtbitrate (BPS-Tag)"),
    ("windows_sidecar", "Windows-Details (.xmp-Datei)"),
]

# Technische HERKUNFTS-Felder, die MakeMKV/mkvmerge beim Rippen SELBST in den
# Header schreiben (im Explorer/MediaInfo als „Writing application" usw.
# sichtbar). Auch diese sind im Details-Panel abwaehlbar:
#   tool_info    – Writing/Muxing application (Erstellt-mit-Programm)
#   encode_date  – Kodier-Datum (DateUTC im Segment-Header)
#   track_names  – von MakeMKV vergebene Spur-Namen
#   stats_tags   – Track-Statistik-Tags (BPS/Frames, inkl. Tool-Angabe)
PROVENANCE_FIELD_LABELS = [
    ("tool_info",   "Erstellt-mit-Programm"),
    ("encode_date", "Kodier-Datum (Header)"),
    ("track_names", "Spur-Namen (MakeMKV)"),
    ("stats_tags",  "Track-Statistik-Tags"),
]


def _atomic_write_utf8(path: Path, text: str) -> bool:
    """Atomarer UTF-8-Write für Sidecars. Wirft nie."""
    tmp_name = None
    try:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=target.name + ".", suffix=".tmp", dir=str(target.parent))
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, target)
        return True
    except Exception:
        return False
    finally:
        try:
            if tmp_name and Path(tmp_name).exists():
                Path(tmp_name).unlink()
        except Exception:
            pass


def filter_meta(meta: dict, exclude) -> dict:
    """Entfernt abgewaehlte Felder aus dem Meta-Dict (Details-Panel).
    'poster_path' wird mit 'cover' mit-entfernt. Pure, wirft nie."""
    try:
        if not isinstance(meta, Mapping):
            return {}
        ex = {str(k) for k in (exclude or set())}
        out = {k: v for k, v in meta.items() if k not in ex}
        if "cover" in ex:
            out.pop("poster_path", None)
        return out
    except Exception:
        try:
            return dict(meta) if isinstance(meta, Mapping) else {}
        except Exception:
            return {}


# ─── mkvpropedit ──────────────────────────────────────────────────────────────

def _add_stats_tags_inplace(mkv_path: Path,
                            mkvpropedit: str) -> tuple[bool, str]:
    """Schreibt Statistik-Tags (Bitrate/Dauer) in fertige MKV."""
    try:
        mkv_path = Path(mkv_path)
        tool = Path(str(mkvpropedit))
        if not mkv_path.is_file():
            return False, "Datei nicht gefunden"
        if not tool.is_file():
            return False, "mkvpropedit nicht gefunden"
        # Zeitbudget nach Dateigroesse: mkvpropedit liest die GANZE Datei
        # (Pakete zaehlen). 120 s fix war zu knapp – Rips >12 GB auf HDD
        # rissen still nach 2 Min ab und die Tags fehlten kommentarlos.
        # Budget: 20 MB/s Worst-Case + 5 Min Sockel (33 GB -> ~33 Min Deckel).
        try:
            size = mkv_path.stat().st_size
        except Exception:
            size = 0
        budget = max(600, int(size / (20 * 1024 * 1024)) + 300)
        r = subprocess.run(
            [str(tool), str(mkv_path), "--add-track-statistics-tags"],
            capture_output=True, text=True, timeout=budget,
            creationflags=0x08000000
        )
        return r.returncode == 0, r.stderr.strip()
    except Exception as e:
        return False, str(e)


def add_stats_tags(mkv_path: Path, mkvpropedit: str, *, mkvmerge: str = "",
                   ffmpeg: str = "") -> tuple[bool, str]:
    """Schreibt Statistik-Tags transaktional. Das Original bleibt bei jedem
    Werkzeug-, Timeout- oder Validierungsfehler bytegenau unangetastet.
    Wirft nie."""
    try:
        ok, err, _info = apply_metadata_transaction(
            mkv_path, mkvpropedit, mkvmerge, ffmpeg,
            add_statistics=True)
        return ok, err
    except Exception as e:
        return False, f"Statistik-Tags nicht speicherbar: {type(e).__name__}"


def _embed_metadata_impl(mkv_path: Path, mkvpropedit: str, meta: dict,
                         poster_path: Path | None = None,
                         episode_title: str = "",
                         episode_str: str = "",
                         total_bitrate: int = 0) -> tuple[bool, str]:
    """
    Bettet Metadaten in MKV ein:
    - Titel, Jahr, Genre, Beschreibung, Regisseur, Schauspieler, Episodentitel
    - Cover als Attachment
    - total_bitrate: Gesamtbitrate in bit/s (globales BPS-Tag, damit Player/Windows
      eine 'Gesamtbitrate' anzeigen koennen - Matroska hat dafuer kein eigenes Feld)
    episode_title: z.B. "Der erste Tag"
    episode_str:   z.B. "S01E03"
    """
    try:
        mkv_path = Path(mkv_path)
        if not mkv_path.is_file():
            return False, "MKV nicht gefunden"
        if not Path(str(mkvpropedit)).is_file():
            return False, "mkvpropedit nicht gefunden"
        if not isinstance(meta, Mapping):
            return False, "Metadaten sind kein Objekt"
        meta = dict(meta)
        episode_title = str(episode_title or "")
        episode_str = str(episode_str or "")
        if isinstance(total_bitrate, bool):
            total_bitrate = 0
        total_bitrate = int(total_bitrate or 0)
        poster_path = Path(poster_path) if poster_path else None
    except Exception as e:
        return False, f"Metadaten nicht prüfbar: {type(e).__name__}"

    args = [mkvpropedit, str(mkv_path)]
    tags_file = None

    # Globale Titel-Eigenschaft: Episode bevorzugt, sonst Serientitel
    if episode_title:
        display = episode_title
        if episode_str:
            display = f"{episode_str} - {episode_title}"
        args += ["--edit", "info", "--set", f"title={display}"]
    elif meta.get("title"):
        try:
            display = str(meta["title"])
        except Exception:
            return False, "Metadaten-Titel nicht lesbar"
        if meta.get("year"):
            try:
                display += f" ({str(meta['year'])})"
            except Exception:
                return False, "Metadaten-Jahr nicht lesbar"
        args += ["--edit", "info", "--set", f"title={display}"]

    # Tags-Sektion (auch bei reinem Episodentitel ohne TMDB-Meta)
    if any(meta.get(k) for k in ("year", "genre", "overview", "director", "cast", "rating",
                                 "tagline", "studio", "country", "original_title",
                                 "runtime", "status", "tmdb_id")) \
            or episode_title or total_bitrate > 0:
        try:
            tags_xml = _build_tags_xml(meta, episode_title=episode_title,
                                       episode_str=episode_str,
                                       total_bitrate=total_bitrate)
        except Exception as e:
            return False, f"Metadaten-Tags nicht erstellbar: {type(e).__name__}"
        try:
            fd, tmp_name = tempfile.mkstemp(
                prefix=mkv_path.name + ".", suffix=".tags.xml",
                dir=str(mkv_path.parent))
            tags_file = Path(tmp_name)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(tags_xml)
                fh.flush()
                os.fsync(fh.fileno())
            args += ["--tags", f"global:{tags_file}"]
        except Exception as e:
            try:
                if tags_file:
                    tags_file.unlink(missing_ok=True)
            except Exception:
                pass
            return False, f"Temporäre Tag-Datei: {e}"

    # Cover einbetten
    if poster_path and poster_path.is_file():
        mime = "image/jpeg" if poster_path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
        args += [
            "--attachment-name", "cover",
            "--attachment-mime-type", mime,
            "--add-attachment", str(poster_path),
        ]

    try:
        r = subprocess.run(
            args, capture_output=True, text=True, timeout=180,
            creationflags=0x08000000
        )
        return r.returncode == 0, r.stderr.strip()
    except Exception as e:
        return False, str(e)
    finally:
        try:
            if tags_file:
                tags_file.unlink(missing_ok=True)
        except Exception:
            pass


def embed_metadata(mkv_path: Path, mkvpropedit: str, meta: dict,
                   poster_path: Path | None = None,
                   episode_title: str = "",
                   episode_str: str = "",
                   total_bitrate: int = 0, *, mkvmerge: str = "",
                   ffmpeg: str = "") -> tuple[bool, str]:
    """Bettet Metadaten transaktional ein. Die Staging-Datei wird erst nach
    exaktem Spurvergleich und ffmpeg-Paket-Vollscan atomar committed.
    Wirft nie."""
    try:
        if not isinstance(meta, Mapping):
            return False, "Metadaten sind kein Objekt"
        ok, err, _info = apply_metadata_transaction(
            mkv_path, mkvpropedit, mkvmerge, ffmpeg,
            embed_meta=meta, poster_path=poster_path,
            episode_title=episode_title, episode_str=episode_str,
            total_bitrate=total_bitrate)
        return ok, err
    except Exception as e:
        return False, f"Metadaten nicht speicherbar: {type(e).__name__}"


def _build_tags_xml(meta: dict, episode_title: str = "", episode_str: str = "",
                    total_bitrate: int = 0) -> str:
    """Erstellt MKV-Tags XML inkl. Episodentitel."""
    try:
        meta = dict(meta) if isinstance(meta, Mapping) else {}
    except Exception:
        meta = {}

    def esc(s):
        try:
            return str(s or "").replace("&", "&amp;").replace(
                "<", "&lt;").replace(">", "&gt;")
        except Exception:
            return ""

    tags = []
    def tag(name, val):
        try:
            if val:
                tags.append(
                    f'    <Simple><Name>{name}</Name><String>{esc(val)}</String></Simple>')
        except Exception:
            pass

    tag("TITLE",         meta.get("title", ""))
    tag("DATE_RELEASED", meta.get("year", ""))
    tag("GENRE",         meta.get("genre", ""))
    tag("SUMMARY",       meta.get("overview", ""))
    tag("DIRECTOR",      meta.get("director", ""))
    cast = meta.get("cast")
    if isinstance(cast, (list, tuple, set)):
        safe_cast = []
        for value in cast:
            try:
                safe_cast.append(str(value))
            except Exception:
                continue
        tag("ACTOR", ", ".join(safe_cast))
    elif cast:
        tag("ACTOR", cast)
    tag("RATING",        meta.get("rating", ""))
    # Weitere TMDB-Daten (nur wenn vorhanden) – möglichst vollständig in der Info.
    tag("COMMENT",           meta.get("tagline", ""))
    tag("PRODUCTION_STUDIO", meta.get("studio", ""))
    tag("COUNTRY",           meta.get("country", ""))
    tag("ORIGINAL_TITLE",    meta.get("original_title", ""))
    tag("RUNTIME",           meta.get("runtime", ""))
    tag("STATUS",            meta.get("status", ""))
    tag("TMDB",              meta.get("tmdb_id", ""))
    # Globale Gesamtbitrate (bit/s) – Matroska hat kein Standardfeld dafuer,
    # ein globales BPS-Tag wird von vielen Anzeigen als Gesamtbitrate gelesen.
    try:
        bitrate = 0 if isinstance(total_bitrate, bool) else int(total_bitrate or 0)
    except Exception:
        bitrate = 0
    if bitrate > 0:
        tag("BPS", bitrate)

    # Episodentitel-Tags (Jellyfin/Kodi/Plex lesen SUBTITLE als Episodentitel)
    try:
        has_episode_title = bool(episode_title)
    except Exception:
        has_episode_title = False
    if has_episode_title:
        tag("SUBTITLE",      episode_title)
        tag("PART_NUMBER",   episode_str)

    inner = "\n".join(tags)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE Tags SYSTEM "matroskatags.dtd">
<Tags>
  <Tag>
    <Targets/>
{inner}
  </Tag>
</Tags>
"""


# ─── Herkunfts-Felder entfernen (1:1-sicher) ─────────────────────────────────

def _scrub_header_fields_inplace(mkv_path: Path, mkvpropedit: str, *,
                                 delete_title: bool = False,
                                 delete_date: bool = False,
                                 clear_track_names: bool = False,
                                 delete_stats: bool = False,
                                 clear_global_tags: bool = False,
                                 video_tracks: int = 1,
                                 audio_tracks: int = 0,
                                 sub_tracks: int = 0) -> tuple[bool, str]:
    """Entfernt abgewaehlte Header-Felder per mkvpropedit (in-place, die
    Streams bleiben byte-identisch): Segment-Titel, Kodier-Datum (DateUTC),
    Spur-Namen, Track-Statistik-Tags und – falls gewuenscht – ALLE globalen
    Tags (z.B. ein ENCODER-Tag). Wirft nie."""
    try:
        if not mkv_path.exists() or not Path(mkvpropedit).exists():
            return False, "Datei/mkvpropedit nicht gefunden"
        args = [mkvpropedit, str(mkv_path)]
        if delete_title:
            args += ["--edit", "info", "--delete", "title"]
        if delete_date:
            args += ["--edit", "info", "--delete", "date"]
        if clear_global_tags:
            # Leere Datei-Angabe = globale Tags komplett entfernen
            args += ["--tags", "global:"]
        if clear_track_names:
            for i in range(1, max(0, int(video_tracks)) + 1):
                args += ["--edit", f"track:v{i}", "--delete", "name"]
            for i in range(1, max(0, int(audio_tracks)) + 1):
                args += ["--edit", f"track:a{i}", "--delete", "name"]
            for i in range(1, max(0, int(sub_tracks)) + 1):
                args += ["--edit", f"track:s{i}", "--delete", "name"]
        if delete_stats:
            args += ["--delete-track-statistics-tags"]
        if len(args) == 2:
            return True, "nichts zu tun"
        r = subprocess.run(args, capture_output=True, text=True, timeout=180,
                           creationflags=0x08000000)
        return r.returncode == 0, r.stderr.strip()
    except Exception as e:
        return False, str(e)


def scrub_header_fields(mkv_path: Path, mkvpropedit: str, *,
                        delete_title: bool = False,
                        delete_date: bool = False,
                        clear_track_names: bool = False,
                        delete_stats: bool = False,
                        clear_global_tags: bool = False,
                        video_tracks: int = 1,
                        audio_tracks: int = 0,
                        sub_tracks: int = 0,
                        mkvmerge: str = "", ffmpeg: str = "") -> tuple[bool, str]:
    """Entfernt Header-Felder in einer einzigen sicheren Transaktion."""
    try:
        options = {
            "delete_title": delete_title,
            "delete_date": delete_date,
            "clear_track_names": clear_track_names,
            "delete_stats": delete_stats,
            "clear_global_tags": clear_global_tags,
            "video_tracks": video_tracks,
            "audio_tracks": audio_tracks,
            "sub_tracks": sub_tracks,
        }
        ok, err, _info = apply_metadata_transaction(
            mkv_path, mkvpropedit, mkvmerge, ffmpeg,
            header_edits=options)
        return ok, err
    except Exception as e:
        return False, f"Header nicht bereinigbar: {type(e).__name__}"


# EBML-IDs (Matroska)
_EBML_HEAD   = b"\x1a\x45\xdf\xa3"
_EBML_SEG    = b"\x18\x53\x80\x67"
_EBML_INFO   = b"\x15\x49\xa9\x66"
_EBML_CLUST  = b"\x1f\x43\xb6\x75"
_EBML_MUXAPP = b"\x4d\x80"
_EBML_WRIAPP = b"\x57\x41"


def _ebml_id_at(buf, pos):
    """Rohe Element-ID (1–4 Bytes) an Position lesen: (bytes, laenge)."""
    if pos >= len(buf):
        return None, 0
    b0 = buf[pos]
    n = 1 if b0 & 0x80 else 2 if b0 & 0x40 else 3 if b0 & 0x20 else \
        4 if b0 & 0x10 else 0
    if n == 0 or pos + n > len(buf):
        return None, 0
    return bytes(buf[pos:pos + n]), n


def _ebml_size_at(buf, pos):
    """Element-GROESSE (VINT) lesen: (wert, laenge, unbekannt?)."""
    if pos >= len(buf):
        return None, 0, False
    b0 = buf[pos]
    mask, n = 0x80, 1
    while n <= 8 and not (b0 & mask):
        mask >>= 1
        n += 1
    if n > 8 or pos + n > len(buf):
        return None, 0, False
    val = b0 & (mask - 1)
    all_ones = val == (mask - 1)
    for i in range(1, n):
        byte = buf[pos + i]
        val = (val << 8) | byte
        all_ones = all_ones and byte == 0xFF
    return val, n, all_ones


def _scrub_writing_apps_inplace(mkv_path: Path,
                                scan_limit: int = 8 * 1024 * 1024) -> int:
    """Entfernt „Erstellt-mit"-Angaben (WritingApp/MuxingApp) aus dem
    Matroska-Segment-Info-Header – LAENGENERHALTEND (Strings werden mit
    Leerzeichen gefuellt). Dadurch bleiben ALLE Offsets/SeekHeads gueltig und
    die Datei ansonsten byte-identisch; mkvpropedit kann diese Felder nicht
    aendern, ein Remux wuerde sie nur durch mkvmerge-Eintraege ersetzen.

    Sauberer EBML-Walk (EBML-Header -> Segment -> Info); es wird NIE blind
    nach Byte-Mustern gesucht. Liefert die Zahl gepatchter Felder (0 = nichts
    gefunden/nichts getan). Wirft nie."""
    try:
        if not mkv_path.exists():
            return 0
        with open(mkv_path, "rb") as f:
            buf = f.read(int(scan_limit))
        pos = 0
        # EBML-Kopf ueberspringen
        eid, idl = _ebml_id_at(buf, pos)
        if eid != _EBML_HEAD:
            return 0
        size, sl, unk = _ebml_size_at(buf, pos + idl)
        if size is None or unk:
            return 0
        pos += idl + sl + size
        # Segment
        eid, idl = _ebml_id_at(buf, pos)
        if eid != _EBML_SEG:
            return 0
        _size, sl, _unk = _ebml_size_at(buf, pos + idl)
        if sl == 0:
            return 0
        pos += idl + sl                      # Kinder des Segments
        patches = []                         # (offset, laenge)
        while pos < len(buf):
            eid, idl = _ebml_id_at(buf, pos)
            if eid is None:
                break
            size, sl, unk = _ebml_size_at(buf, pos + idl)
            if size is None or (unk and eid != _EBML_INFO):
                break
            if eid == _EBML_CLUST:
                break                        # Info kam nicht vor den Clustern
            if eid == _EBML_INFO:
                ipos = pos + idl + sl
                iend = min(ipos + size, len(buf))
                while ipos < iend:
                    cid, cidl = _ebml_id_at(buf, ipos)
                    if cid is None:
                        break
                    csize, csl, cunk = _ebml_size_at(buf, ipos + cidl)
                    if csize is None or cunk:
                        break
                    payload = ipos + cidl + csl
                    if cid in (_EBML_MUXAPP, _EBML_WRIAPP) \
                            and payload + csize <= len(buf) and csize > 0:
                        patches.append((payload, csize))
                    ipos = payload + csize
                break                        # Info gefunden -> fertig gesucht
            pos += idl + sl + size
        if not patches:
            return 0
        with open(mkv_path, "r+b") as f:
            for off, ln in patches:
                f.seek(off)
                f.write(b" " * ln)           # gleiche Laenge -> Offsets bleiben
        return len(patches)
    except Exception:
        return 0


_NO_METADATA = object()


def _file_signature(path: Path):
    """Identitaet einer regulaeren Datei ohne Symlink-Follow. Wirft nie."""
    try:
        st = os.stat(str(Path(path)), follow_symlinks=False)
        if not stat.S_ISREG(st.st_mode):
            return None
        return (int(getattr(st, "st_dev", 0)),
                int(getattr(st, "st_ino", 0)),
                int(getattr(st, "st_size", -1)),
                int(getattr(st, "st_mtime_ns", 0)))
    except Exception:
        return None


def _remove_staging(path: Path) -> bool:
    """Entfernt nur die eindeutig erzeugte Staging-Datei. Wirft nie."""
    try:
        candidate = Path(path)
        if candidate.exists():
            candidate.unlink()
        return not candidate.exists()
    except Exception:
        return False


def _move_metadata_no_clobber(source: Path, destination: Path) -> None:
    """Atomarer No-Clobber-Move fuer den Windows-Metadaten-Commit.

    ``link()+unlink()`` ist hier absichtlich verboten: ein Fremdprozess koennte
    das neue Ziel zwischen beiden Operationen austauschen und dadurch die
    letzte Staging-Kopie vernichten. Unter Windows ersetzt ``os.rename`` kein
    vorhandenes Ziel. Andere Plattformen werden fail-closed abgelehnt, weil
    Python dort kein portables RENAME_NOREPLACE anbietet.
    """
    src, dst = Path(source), Path(destination)
    identity = _file_signature(src)
    if identity is None:
        raise OSError("Quelle ist keine regulaere Datei")
    if os.name != "nt":
        raise OSError("Atomarer No-Clobber-Move ist nur unter Windows freigegeben")
    if os.path.lexists(str(dst)):
        raise FileExistsError(str(dst))
    os.rename(str(src), str(dst))
    if os.path.lexists(str(src)) or _file_signature(dst) != identity:
        raise OSError("No-Clobber-Move nicht verifizierbar")


def _publish_metadata_recovery(staged: Path, preferred: Path,
                               attempts: int = 24):
    """Publiziert eine Recovery-Datei sichtbar und ohne Ziel-Clobber."""
    try:
        src, wanted = Path(staged), Path(preferred)
        identity = _file_signature(src)
        if identity is None:
            return False, None, "Recovery-Quelle fehlt"
        for index in range(max(1, min(100, int(attempts)))):
            dst = wanted if index == 0 else wanted.with_name(
                f"{wanted.stem}-{uuid.uuid4().hex[:12]}{wanted.suffix}")
            try:
                _move_metadata_no_clobber(src, dst)
            except FileExistsError:
                continue
            except Exception as exc:
                return (False, None,
                        f"Recovery nicht publizierbar: "
                        f"{type(exc).__name__}: {exc}")
            if _file_signature(dst) == identity:
                return True, dst, ""
            return False, None, "Recovery-Ziel nicht verifizierbar"
        return False, None, "Kein freier Recovery-Name gefunden"
    except Exception as exc:
        return False, None, f"Recovery nicht publizierbar: {type(exc).__name__}: {exc}"


def _preserve_metadata_commit_failure(stage: Path, source: Path,
                                      backup: Path | None, reason: str):
    """Bewahrt Fremdpfad, vorherige Quelle und validierte Stage getrennt."""
    notes = [str(reason or "Metadaten-Commit fehlgeschlagen")]
    recovery_path = None
    try:
        if backup is not None and _file_signature(backup) is not None:
            if not os.path.lexists(str(source)):
                try:
                    _move_metadata_no_clobber(backup, source)
                except Exception:
                    pass
            if _file_signature(backup) is not None:
                original_name = source.with_name(
                    f"{source.stem}.source-preserved{source.suffix}")
                kept, kept_path, keep_error = _publish_metadata_recovery(
                    backup, original_name)
                if kept and kept_path is not None:
                    notes.append(f"vorherige Quelle bewahrt: {kept_path.name}")
                elif keep_error:
                    notes.append(keep_error)
        if _file_signature(stage) is not None:
            stage_name = source.with_name(
                f"{source.stem}.metadata-validated{source.suffix}")
            kept, kept_path, keep_error = _publish_metadata_recovery(
                stage, stage_name)
            if kept and kept_path is not None:
                recovery_path = kept_path
                notes.append(f"validierte Ausgabe separat: {kept_path.name}")
            elif keep_error:
                notes.append(keep_error)
                recovery_path = stage if _file_signature(stage) is not None else None
        return False, recovery_path, "; ".join(notes)
    except Exception as exc:
        recovery_path = stage if _file_signature(stage) is not None else None
        notes.append(f"Sicherung fehlgeschlagen: {type(exc).__name__}: {exc}")
        return False, recovery_path, "; ".join(notes)


def _commit_metadata_no_clobber(stage: Path, source: Path,
                                expected_identity):
    """Commit ohne Check-then-replace-Fenster; Windows-only, wirft nie."""
    try:
        staged, src = Path(stage), Path(source)
        stage_identity = _file_signature(staged)
        if stage_identity is None:
            return False, None, "Validierte Staging-Datei fehlt"
        if expected_identity is None or _file_signature(src) != expected_identity:
            return _preserve_metadata_commit_failure(
                staged, src, None,
                "Original nicht ersetzt: Quellidentitaet wurde veraendert")
        backup = staged.parent / "source-before-commit.mkv"
        if os.path.lexists(str(backup)):
            return _preserve_metadata_commit_failure(
                staged, src, None, "Interner Backup-Pfad ist belegt")
        try:
            _move_metadata_no_clobber(src, backup)
        except Exception as exc:
            return _preserve_metadata_commit_failure(
                staged, src, backup,
                f"Original nicht beanspruchbar: {type(exc).__name__}: {exc}")
        if _file_signature(backup) != expected_identity:
            return _preserve_metadata_commit_failure(
                staged, src, backup,
                "Quellpfad wurde waehrend des Commit-Claims ausgetauscht")
        try:
            _move_metadata_no_clobber(staged, src)
        except Exception as exc:
            return _preserve_metadata_commit_failure(
                staged, src, backup,
                f"Validierte Ausgabe nicht publizierbar: "
                f"{type(exc).__name__}: {exc}")
        if _file_signature(src) != stage_identity:
            return _preserve_metadata_commit_failure(
                staged, src, backup,
                "Publizierte Ausgabe stimmt nicht mit dem Staging ueberein")
        cleanup_info = ""
        try:
            if _file_signature(backup) == expected_identity:
                backup.unlink()
            else:
                cleanup_info = "Vorherige Quelle blieb im Arbeitsordner erhalten"
        except Exception as exc:
            cleanup_info = ("Vorherige Quelle blieb im Arbeitsordner erhalten: "
                            f"{type(exc).__name__}: {exc}")
        return True, src, cleanup_info
    except Exception as exc:
        fallback = stage if _file_signature(stage) is not None else None
        return False, fallback, f"Commit nicht moeglich: {type(exc).__name__}: {exc}"


def apply_metadata_transaction(mkv_path: Path, mkvpropedit: str,
                               mkvmerge: str, ffmpeg: str, *,
                               add_statistics: bool = False,
                               embed_meta=_NO_METADATA,
                               poster_path: Path | None = None,
                               episode_title: str = "",
                               episode_str: str = "",
                               total_bitrate: int = 0,
                               header_edits: dict | None = None,
                               scrub_writing: bool = False,
                               scan_limit: int = 8 * 1024 * 1024
                               ) -> tuple[bool, str, dict]:
    """Fuehrt optionale MKV-Metadaten-Aenderungen als eine Transaktion aus.

    Die Quelle wird in eine eindeutige Arbeitsmappe neben dem Ziel kopiert;
    ausschliesslich diese Kopie wird geaendert. Erst wenn Video-, Audio- und
    Untertitelanzahlen exakt der Quelle entsprechen und ffmpeg alle Pakete bis
    zum Dateiende gelesen hat, wird die Quelle no-clobber beansprucht und die
    Staging-Datei ebenfalls no-clobber publiziert.
    Eine verifizierte Kopie bleibt bei einem Commit-Fehler als Recovery-Datei
    erhalten. Wirft nie.
    """
    stage = None
    work_dir = None
    info = {"statistics": False, "embedded": False,
            "header": False, "writing_apps": 0,
            "staging_path": ""}

    def _fail(message, *, keep_stage=False):
        try:
            detail = str(message or "Metadaten-Transaktion fehlgeschlagen")
        except Exception:
            detail = "Metadaten-Transaktion fehlgeschlagen"
        try:
            stage_exists = stage is not None and Path(stage).exists()
        except Exception:
            stage_exists = False
        if stage_exists:
            if keep_stage:
                info["staging_path"] = str(stage)
                detail += f"; verifizierte Staging-Datei blieb erhalten: {stage}"
            elif not _remove_staging(Path(stage)):
                info["staging_path"] = str(stage)
                detail += f"; Staging-Datei konnte nicht entfernt werden: {stage}"
        if not keep_stage and work_dir is not None:
            try:
                Path(work_dir).rmdir()
            except Exception:
                pass
        return False, detail, info

    try:
        source = Path(mkv_path)
        requested = (bool(add_statistics) or embed_meta is not _NO_METADATA
                     or header_edits is not None or bool(scrub_writing))
        if not requested:
            return True, "nichts zu tun", info
        source_signature = _file_signature(source)
        if source_signature is None:
            return False, "MKV-Quelle fehlt oder ist keine regulaere Datei", info
        needs_propedit = (bool(add_statistics)
                          or embed_meta is not _NO_METADATA
                          or header_edits is not None)
        if needs_propedit and not Path(str(mkvpropedit)).is_file():
            return False, "mkvpropedit nicht gefunden", info
        if not str(mkvmerge or "").strip() or not str(ffmpeg or "").strip():
            return False, ("mkvmerge und ffmpeg werden fuer die sichere "
                           "Metadaten-Freigabe benoetigt"), info
        work_dir = Path(tempfile.mkdtemp(
            prefix=f".{source.name}.metadata-", dir=str(source.parent)))
        stage = work_dir / "output.partial.mkv"
        if os.path.lexists(str(stage)):
            return _fail("Reservierter Staging-Pfad ist unerwartet belegt")
        try:
            shutil.copy2(str(source), str(stage))
        except Exception as e:
            return _fail(f"Staging-Kopie fehlgeschlagen: {type(e).__name__}: {e}")
        if _file_signature(source) != source_signature:
            return _fail("Quelldatei wurde waehrend der Staging-Kopie geaendert")

        mutated = False
        if embed_meta is not _NO_METADATA:
            ok, err = _embed_metadata_impl(
                stage, mkvpropedit, embed_meta, poster_path=poster_path,
                episode_title=episode_title, episode_str=episode_str,
                total_bitrate=total_bitrate)
            if not ok:
                return _fail("Metadaten: " + str(err or "mkvpropedit-Fehler"))
            info["embedded"] = True
            mutated = True

        if add_statistics:
            ok, err = _add_stats_tags_inplace(stage, mkvpropedit)
            if not ok:
                return _fail("Statistik-Tags: " + str(err or "mkvpropedit-Fehler"))
            info["statistics"] = True
            mutated = True

        if header_edits is not None:
            if not isinstance(header_edits, Mapping):
                return _fail("Header-Aenderungen sind kein Objekt")
            options = dict(header_edits)
            ok, err = _scrub_header_fields_inplace(
                stage, mkvpropedit, **options)
            if not ok:
                return _fail("Header-Bereinigung: "
                             + str(err or "mkvpropedit-Fehler"))
            if err != "nichts zu tun":
                info["header"] = True
                mutated = True

        if scrub_writing:
            count = _scrub_writing_apps_inplace(stage, scan_limit=scan_limit)
            info["writing_apps"] = count
            mutated = mutated or count > 0

        if not mutated:
            if not _remove_staging(stage):
                return _fail("Unveraenderte Staging-Datei nicht entfernbar")
            try:
                work_dir.rmdir()
            except Exception:
                pass
            return True, "nichts zu tun", info

        try:
            with open(stage, "r+b") as fh:
                fh.flush()
                os.fsync(fh.fileno())
        except Exception as e:
            return _fail(f"Staging-Datei nicht synchronisierbar: "
                         f"{type(e).__name__}: {e}")

        # Lazy-Import vermeidet einen Modulzyklus.
        from .postprocess import validate_media_output
        valid, validation_error = validate_media_output(
            stage, mkvmerge, ffmpeg, source_path=source,
            expected_audio_delta=0)
        if valid is not True:
            return _fail("Staging-Datei nicht freigegeben: "
                         + str(validation_error or "Validierung unklar"))

        # Der Commit hat absichtlich KEIN Check-then-os.replace-Fenster. Die
        # Quelle wird zuerst exklusiv/no-clobber in unserer privaten Mappe
        # beansprucht und dort erneut identifiziert; anschliessend wird auch
        # die validierte Ausgabe no-clobber publiziert. Ein im kritischen
        # Fenster auftauchender Fremdpfad bleibt dadurch unangetastet.
        committed, final_path, commit_info = _commit_metadata_no_clobber(
            stage, source, source_signature)
        if committed is not True:
            try:
                if final_path is not None:
                    info["staging_path"] = str(final_path)
                elif _file_signature(stage) is not None:
                    info["staging_path"] = str(stage)
                if work_dir is not None:
                    Path(work_dir).rmdir()
            except Exception:
                pass
            return (False,
                    str(commit_info or "No-Clobber-Commit fehlgeschlagen"),
                    info)

        stage = None
        try:
            if work_dir is not None:
                Path(work_dir).rmdir()
        except Exception:
            pass
        if _file_signature(source) is None:
            return False, "Commit nicht nachweisbar", info
        return True, str(commit_info or ""), info
    except Exception as e:
        return _fail(f"Metadaten-Transaktion: {type(e).__name__}: {e}")


def scrub_writing_apps(mkv_path: Path, scan_limit: int = 8 * 1024 * 1024,
                       *, mkvmerge: str = "", ffmpeg: str = "") -> int:
    """Entfernt Writing-/Muxing-App-Felder transaktional. Ohne vollstaendige
    Medienpruefung bleibt die Quelle unveraendert. Liefert die Zahl committed
    gepatchter Felder, sonst 0. Wirft nie."""
    try:
        ok, _err, info = apply_metadata_transaction(
            mkv_path, "", mkvmerge, ffmpeg, scrub_writing=True,
            scan_limit=scan_limit)
        return int(info.get("writing_apps", 0)) if ok else 0
    except Exception:
        return 0


# ─── XMP Sidecar ──────────────────────────────────────────────────────────────

def _create_xmp_sidecar_impl(mkv_path: Path, meta: dict,
                             episode_title: str = "",
                             episode_str: str = "") -> bool:
    """
    Erstellt .xmp Sidecar-Datei neben der MKV (film.mkv -> film.mkv.xmp).
    Windows/Adobe-kompatible Anwendungen lesen XMP-Sidecars für den
    Details-Tab. Enthält ALLE Felder des TMDB-Abgleichs (bereits gefiltert
    durch das Details-Panel) inkl. Episodentitel.
    """
    xmp_path = Path(str(mkv_path) + ".xmp")

    def esc(s): return (str(s) if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    title    = esc(meta.get("title", ""))
    if episode_title:
        disp = f"{episode_str} - {episode_title}" if episode_str else episode_title
        title = esc(disp) if not title else f"{title} – {esc(disp)}"
    year     = esc(meta.get("year", ""))
    overview = esc(meta.get("overview", ""))
    genre    = esc(meta.get("genre", ""))
    director = esc(meta.get("director", ""))
    rating   = esc(meta.get("rating", ""))
    cast     = esc(", ".join(meta.get("cast", []) or []))
    tagline  = esc(meta.get("tagline", ""))
    studio   = esc(meta.get("studio", ""))
    country  = esc(meta.get("country", ""))
    orig     = esc(meta.get("original_title", ""))
    episode  = esc(episode_str)

    xmp = f"""<?xpacket begin='﻿' id='W5M0MpCehiHzreSzNTczkc9d'?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
  <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
    <rdf:Description
      xmlns:dc="http://purl.org/dc/elements/1.1/"
      xmlns:xmp="http://ns.adobe.com/xap/1.0/"
      xmlns:xmpDM="http://ns.adobe.com/xmp/1.0/DynamicMedia/"
      rdf:about="">
      <dc:title>{title}</dc:title>
      <dc:description>{overview}</dc:description>
      <dc:date>{year}</dc:date>
      <dc:creator>{director}</dc:creator>
      <dc:subject>{genre}</dc:subject>
      <xmp:Rating>{rating}</xmp:Rating>
      <xmpDM:director>{director}</xmpDM:director>
      <xmpDM:actor>{cast}</xmpDM:actor>
      <xmpDM:releaseDate>{year}</xmpDM:releaseDate>
      <xmpDM:genre>{genre}</xmpDM:genre>
      <xmpDM:logComment>{tagline}</xmpDM:logComment>
      <xmpDM:client>{studio}</xmpDM:client>
      <xmpDM:shotLocation>{country}</xmpDM:shotLocation>
      <xmpDM:altTapeName>{orig}</xmpDM:altTapeName>
      <xmpDM:episode>{episode}</xmpDM:episode>
    </rdf:Description>
  </rdf:RDF>
</x:xmpmeta>
<?xpacket end='w'?>"""

    try:
        # UTF-8 OHNE BOM
        return _atomic_write_utf8(xmp_path, xmp)
    except Exception:
        return False


def create_xmp_sidecar(mkv_path: Path, meta: dict,
                       episode_title: str = "", episode_str: str = "") -> bool:
    """Fail-closed-Wrapper für XMP-Sidecars. Wirft nie."""
    try:
        if not isinstance(meta, Mapping):
            return False
        return _create_xmp_sidecar_impl(
            mkv_path, dict(meta), episode_title=episode_title,
            episode_str=episode_str)
    except Exception:
        return False


def rename_xmp_with_mkv(old_mkv: Path, new_mkv: Path):
    """XMP-Datei no-clobber umbenennen wenn die MKV umbenannt wird."""
    try:
        old_xmp = Path(str(old_mkv) + ".xmp")
        new_xmp = Path(str(new_mkv) + ".xmp")
        if not old_xmp.is_file() or os.path.lexists(str(new_xmp)):
            return
        if os.name == "nt":
            os.rename(str(old_xmp), str(new_xmp))
        # Das Programm ist Windows-spezifisch. Auf anderen Plattformen wird
        # ohne portables RENAME_NOREPLACE bewusst nichts geraten/ersetzt.
    except Exception:
        pass


def move_xmp_with_mkv(old_mkv: Path, new_mkv: Path):
    """XMP-Datei mitverschieben wenn MKV verschoben wird."""
    rename_xmp_with_mkv(old_mkv, new_mkv)


# ─── Windows Registry Shell Extension ─────────────────────────────────────────

def register_mkv_shell_extension() -> bool:
    """
    Trägt MKV-Erweiterung in Windows Registry ein (einmalig beim Start).
    Ermöglicht Details-Tab für MKV-Dateien in Windows Explorer.
    Benötigt Admin-Rechte.
    """
    try:
        import winreg
        key_path = r"Software\Classes\.mkv\ShellEx\{BB2E617C-0920-11d1-9A0B-00C04FC2D6C1}"
        # Property Handler für MKV
        with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, key_path,
                                0, winreg.KEY_WRITE) as key:
            # Matroska Property Handler (falls MPC-HC oder VLC installiert)
            winreg.SetValue(key, "", winreg.REG_SZ,
                            "{30651578-B3DC-4DA9-8624-97CBAE706F12}")
        return True
    except Exception:
        return False


# ─── SRT Extraktion ───────────────────────────────────────────────────────────

def extract_srt(mkv_path: Path, mkvextract: str,
                track_id: int, lang: str = "") -> tuple[bool, Path | None]:
    """Extrahiert eine Untertitel-Spur als SRT."""
    try:
        source = Path(mkv_path)
        tool = Path(str(mkvextract))
        if not source.is_file() or not tool.is_file():
            return False, None
        if isinstance(track_id, bool):
            return False, None
        track_id = int(track_id)
        if track_id < 0:
            return False, None
        lang_suffix = f".{str(lang)}" if lang else ""
        srt_path = source.with_suffix(f"{lang_suffix}.srt")
        r = subprocess.run(
            [str(tool), str(source), "tracks",
             f"{track_id}:{srt_path}"],
            capture_output=True, text=True, timeout=300,
            creationflags=0x08000000
        )
        if r.returncode == 0 and srt_path.exists():
            return True, srt_path
        return False, None
    except Exception:
        return False, None
