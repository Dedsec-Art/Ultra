# core/parser.py  –  MakeMKV Ausgabe-Parser
import re
from dataclasses import dataclass, field
from typing import Optional


# ── Datenklassen ──────────────────────────────────────────────────────────────

@dataclass
class StreamInfo:
    sid:        int  = 0
    type_name:  str  = ""
    type_code:  int  = 0     # MakeMKV-Typcode: 6201=Video, 6202=Audio, 6203=Untertitel
    codec_id:   str  = ""
    codec:      str  = ""
    codec_l:    str  = ""
    lang:       str  = ""
    lang_name:  str  = ""
    channels:   str  = ""
    bitrate:    str  = ""
    resolution: str  = ""
    aspect:     str  = ""
    fps:        str  = ""
    flags:      str  = ""
    is_default: bool = False
    is_forced:  bool = False
    is_sdh:     bool = False
    label:      str  = ""


@dataclass
class TitleInfo:
    tid:           int  = 0
    name:          str  = ""
    duration:      str  = ""
    duration_secs: int  = 0
    size_str:      str  = ""
    size_bytes:    int  = 0
    chapters:      int  = 0
    mpls_nr:       int  = 0
    seg:           int  = 99999
    seg_idx:       int  = 0       # Nummer in Klammern bei Play-All-Playlists, z.B. 00003.mpls(5) -> 5
    seg_map:       str  = ""      # TINFO 26: Segment-/Clip-Liste, z.B. "518,512,514,510" (Brücke, INV-7)
    has_mpls:      bool = False   # True wenn echte Playlist-Quelle (auch 00000.mpls)
    order:         int  = 0
    out_name:      str  = ""
    is_playlist:   bool = True   # True = volle .mpls-Playlist (echte Episode), False = rohes .m2ts-Segment (oft Bonus)
    streams:       dict = field(default_factory=dict)


@dataclass
class DriveInfo:
    index:        int  = 0
    disc_type:    str  = ""
    drive_letter: str  = ""
    disc_name:    str  = ""
    is_present:   bool = False
    is_virtual:   bool = False   # gemountete ISO (Msft Virtual DVD-ROM)


# ── Haupt-Parser ──────────────────────────────────────────────────────────────

def parse_scan_output(raw: str) -> tuple[dict, list, str]:
    """
    Parst den kompletten makemkvcon -r --info Output.
    Gibt (titles_dict, drives_list, disc_name) zurück.
    """
    titles: dict[int, TitleInfo] = {}
    drives: list[DriveInfo]      = []
    disc_name                    = ""
    order_counter                = 0

    for raw_line in raw.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        # ── DRV ──────────────────────────────────────────────────────────
        if line.startswith("DRV:"):
            m = re.match(
                r'^DRV:(\d+),(\d+),\d+,\d+,"([^"]*)","([^"]*)"(?:,"([^"]*)")?', line)
            if m:
                idx          = int(m.group(1))
                state        = int(m.group(2))
                drive_hw     = m.group(3)
                disc_id      = m.group(4)
                drive_letter = (m.group(5) or "").rstrip(":")
                is_present   = (state != 256) and bool(drive_hw)
                dtype = ""
                hw_up = drive_hw.upper()
                if "BD-RE" in hw_up or "BD-ROM" in hw_up or "BLU-RAY" in hw_up:
                    dtype = "BD"
                elif "DVD" in hw_up:
                    dtype = "DVD"
                elif "CD" in hw_up:
                    dtype = "CD"
                drives.append(DriveInfo(
                    index=idx,
                    disc_type=dtype,
                    drive_letter=drive_letter,
                    disc_name=disc_id,
                    is_present=is_present,
                    is_virtual=("VIRTUAL" in hw_up),
                ))
            continue

        # ── CINFO ────────────────────────────────────────────────────────
        if line.startswith("CINFO:"):
            m = re.match(r'^CINFO:(\d+),\d+,"(.*)"', line)
            if m and int(m.group(1)) == 2:
                disc_name = m.group(2)
            continue

        # ── TINFO ────────────────────────────────────────────────────────
        if line.startswith("TINFO:"):
            m = re.match(r'^TINFO:(\d+),(\d+),\d+,"(.*)"', line)
            if not m:
                continue
            tid  = int(m.group(1))
            attr = int(m.group(2))
            val  = m.group(3)
            if tid not in titles:
                titles[tid] = TitleInfo(tid=tid, order=order_counter)
                order_counter += 1
            t = titles[tid]
            if   attr == 2:  t.name      = val
            elif attr == 8:  t.chapters  = _safe_int(val)
            elif attr == 9:
                t.duration      = val
                t.duration_secs = _dur_to_secs(val)
            elif attr == 10: t.size_str   = val
            elif attr == 11: t.size_bytes = _safe_int(val)
            elif attr == 16:
                base   = re.sub(r'\([^)]+\)', '', val)
                nr_str = re.sub(r'[^0-9]', '', base.split(".")[0])
                t.mpls_nr  = _safe_int(nr_str) if nr_str else 0
                t.has_mpls = True
                # Segment-Nummer aus Play-All-Playlists, z.B. 00003.mpls(5) -> 5
                pm = re.search(r'\((\d+)\)', val)
                t.seg_idx = int(pm.group(1)) if pm else 0
                # Bonus-Features sind oft rohe .m2ts-Segmente; echte Episoden volle .mpls
                t.is_playlist = ".m2ts" not in val.lower()
            elif attr == 25:
                seg_str = re.sub(r'[^0-9]', '', re.split(r'[,\s]', val)[0])
                t.seg = _safe_int(seg_str) if seg_str else 99999
            elif attr == 26: t.seg_map = val   # Segment-Map = Join-Schlüssel (INV-7)
            elif attr == 27: t.out_name = val
            continue

        # ── SINFO ────────────────────────────────────────────────────────
        if line.startswith("SINFO:"):
            m = re.match(r'^SINFO:(\d+),(\d+),(\d+),(\d+),"(.*)"', line)
            if not m:
                continue
            tid  = int(m.group(1))
            sid  = int(m.group(2))
            attr = int(m.group(3))
            code = int(m.group(4))
            val  = m.group(5)
            if tid not in titles:
                titles[tid] = TitleInfo(tid=tid, order=order_counter)
                order_counter += 1
            if sid not in titles[tid].streams:
                titles[tid].streams[sid] = StreamInfo(sid=sid)
            s = titles[tid].streams[sid]
            if   attr == 1:
                # Typ SPRACHUNABHAENGIG ueber MakeMKVs numerischen Code merken
                # (6201=Video, 6202=Audio, 6203=Untertitel). Der Text daneben
                # ist lokalisiert ("Subtitles"/"Untertitel"/…) und damit
                # unzuverlaessig als alleiniges Erkennungsmerkmal.
                s.type_name = val
                s.type_code = code
            elif attr == 3:  s.lang       = val.lower()
            elif attr == 4:  s.lang_name  = val
            elif attr == 5:  s.codec_id   = val
            elif attr == 6:  s.codec      = val
            elif attr == 7:  s.codec_l    = val
            elif attr == 13: s.bitrate    = val
            elif attr == 14: s.channels   = val
            elif attr == 19: s.resolution = val
            elif attr == 20: s.aspect     = val
            elif attr == 21: s.fps        = val
            elif attr == 22:
                s.flags     = val
                s.is_forced = val not in ("0", "")
            elif attr == 38: s.is_default = (val == "d")
            elif attr == 39: s.is_default = ("default" in val.lower())
            continue

    # Labels setzen
    for t in titles.values():
        for s in t.streams.values():
            s.label = _make_label(s)

    return titles, drives, disc_name


# ── Sortierung ────────────────────────────────────────────────────────────────

def sort_titles(titles: dict, mode: str = "Serie") -> list:
    """
    Film  → nach Größe absteigend
    Serie/Anime → MPLS-Nr → Segment → Original-Reihenfolge

    WICHTIG (DVD-Fix): Die Kriterien seg_idx/seg stammen aus Blu-ray-
    Playlists. Bei DVD-Titeln (kein mpls) enthaelt das Segment-Feld die
    ZELLEN-ANZAHL des Titels – danach zu sortieren hat die Disc-Reihenfolge
    verwuerfelt („Folge 1 ist nicht Folge 1“). DVD-Titel behalten deshalb
    strikt die MakeMKV-/Player-Titelreihenfolge (t.order).
    """
    tlist = list(titles.values())
    if mode == "Film":
        return sorted(tlist, key=lambda t: t.size_bytes, reverse=True)

    def _key(t):
        has_mpls = getattr(t, "has_mpls", False)
        return (
            # Echte Playlist-Quelle (auch 00000.mpls) zuerst; Titel ohne Playlist ans Ende
            t.mpls_nr if has_mpls else 99999,
            getattr(t, "seg_idx", 0) if has_mpls else 0,   # Play-All-Segmente (3),(5),(7)…
            (t.seg if t.seg < 99999 else 99999) if has_mpls else 0,
            t.order,
        )

    return sorted(tlist, key=_key)


# ── Filter ────────────────────────────────────────────────────────────────────

def filter_anime_episodes(titles: list, min_sec: int = 900, max_sec: int = 1860) -> list:
    """
    Filtert Anime-Episoden. Anime-Folgen sind nahezu gleich lang, daher:
    1) grobe Laenge-Vorauswahl (15-31 min, sonst weiter/laenger),
    2) Median-Cluster: nur Titel nahe der typischen Folgenlaenge behalten.
    So fallen Specials/OVAs (z.B. die ~30-min 'Jack'-OVA zwischen 24-min-Folgen)
    als Ausreisser heraus, obwohl ihre Laenge knapp im Fenster liegt.
    """
    base = [t for t in titles if min_sec <= t.duration_secs <= max_sec]
    if len(base) < 2:
        base = [t for t in titles if min_sec <= t.duration_secs <= 3900]
    if len(base) < 2:
        base = [t for t in titles if t.duration_secs >= 480]
    if len(base) < 2:
        return titles
    durs = sorted(t.duration_secs for t in base)
    med  = durs[len(durs) // 2]
    result = base
    if med > 0:
        clustered = [t for t in base if 0.8 * med <= t.duration_secs <= 1.2 * med]
        if len(clustered) >= 2:
            result = clustered
    return _drop_after_playall(result, titles, med)


def _drop_after_playall(eps: list, all_titles: list, med: int) -> list:
    """Verwirft Episoden-lange Titel, die NACH einem 'Alles-abspielen'-Titel liegen.
    Typisches Anime-Volume-Layout: [Episoden] [Play-All] [Bonus/Specials]. Ein als
    Episode getarntes Bonus (gleiche Länge/Größe) lässt sich sonst nicht erkennen.
    Greift nur, wenn es >=2 Episoden VOR dem Play-All gibt – sonst würde z.B. ein
    Play-All, das ganz vorne liegt, fälschlich alle Episoden verwerfen."""
    if med <= 0 or len(eps) < 2:
        return eps
    # Play-All = Titel, der deutlich länger ist als eine Episode (mehrere am Stück)
    playall_mpls = [
        t.mpls_nr for t in all_titles
        if (t.duration_secs >= 2.5 * med
            and bool(getattr(t, "has_mpls", False))
            and type(getattr(t, "mpls_nr", None)) is int
            and 0 <= t.mpls_nr <= 99_999)
    ]
    if not playall_mpls:
        return eps
    pa = min(playall_mpls)
    before = [
        t for t in eps
        if (bool(getattr(t, "has_mpls", False))
            and type(getattr(t, "mpls_nr", None)) is int
            and 0 <= t.mpls_nr < pa)
    ]
    after = [
        t for t in eps
        if (bool(getattr(t, "has_mpls", False))
            and type(getattr(t, "mpls_nr", None)) is int
            and pa < t.mpls_nr <= 99_999)
    ]
    if len(before) >= 2 and after:
        return before
    return eps


def filter_series_episodes(titles: list) -> list:
    """
    Entfernt Extras/Bonus und 'Play All' anhand der Laufzeit und behaelt die
    echten Episoden (Titel nahe der typischen Episodenlaenge).
    Robust auch bei vielen kurzen Extras: nutzt den Median der LAENGEREN Haelfte
    als Episodenlaenge (Play-All verfaelscht das kaum), behaelt 0.6x..1.6x davon.
    """
    durs = sorted((t.duration_secs for t in titles if t.duration_secs > 0),
                  reverse=True)
    if len(durs) < 2:
        return titles
    top = durs[:max(1, len(durs) // 2)]      # laengere Haelfte = Episoden (+ Play-All)
    ep_len = top[len(top) // 2]              # Median davon ~ Episodenlaenge
    if ep_len <= 0:
        return titles
    kept = [t for t in titles
            if 0.6 * ep_len <= t.duration_secs <= 1.6 * ep_len]
    # Bonus-Features (z.B. ein 28-min-Extra zwischen 43-min-Episoden) sind meist
    # rohe .m2ts-Segmente, echte Episoden volle .mpls-Playlists. Wenn genug
    # Playlist-Episoden vorhanden sind, rohe Segmente verwerfen.
    playlist_eps = [t for t in kept if getattr(t, "is_playlist", True)]
    if len(playlist_eps) >= 2 and len(playlist_eps) < len(kept):
        kept = playlist_eps
    # Extras haben oft eine viel niedrigere Bitrate -> deutlich kleinere Datei,
    # auch wenn die Laufzeit fast wie eine Episode ist (z.B. 32 min / 1.7 GB
    # zwischen 44 min / 11 GB Episoden). Titel, die viel kleiner als die
    # Median-Groesse der Kandidaten sind, verwerfen.
    sizes = sorted(t.size_bytes for t in kept if t.size_bytes > 0)
    if len(sizes) >= 3:
        med_size = sizes[len(sizes) // 2]
        if med_size > 0:
            big = [t for t in kept if t.size_bytes >= 0.5 * med_size]
            if len(big) >= 2 and len(big) < len(kept):
                kept = big
    return kept if len(kept) >= 1 else titles


def chapter_outlier_tids(titles: list, *, min_keep: int = 3) -> list:
    """Titel-IDs, deren KAPITELZAHL stark vom Cluster der uebrigen abweicht –
    ein disc-eigenes Extra-Signal (von der Community als „chapter count"
    genannt). Echte Episoden EINER Serie haben nahezu identische Kapitelzahl
    (Recap/OP/Part A/Part B/ED …); Extras, Featurettes und Play-All weichen
    klar ab (z. B. 2 oder 35 statt 8 Kapitel). Fängt genau die Extras, die die
    LAUFZEIT-Pruefung ueberleben (aehnlich lang, aber anders strukturiert).

    Streng: nur wenn ein klarer Kapitel-Cluster existiert (>= min_keep Titel
    mit aehnlicher Zahl) UND nach dem Aussortieren noch >= min_keep Episoden
    uebrig bleiben. Sonst leere Liste (lieber nichts als eine Folge verlieren).
    Pure, wirft nie."""
    try:
        items = [(t, int(getattr(t, "chapters", 0) or 0))
                 for t in (titles or [])]
        items = [(t, c) for t, c in items if c > 0]
        if len(items) < min_keep + 1:
            return []
        chs = sorted(c for _t, c in items)
        med = chs[len(chs) // 2]
        if med <= 0:
            return []
        # Cluster = Titel mit aehnlicher Kapitelzahl (±25 %, min. ±1)
        tol = max(1, int(round(med * 0.25)))
        cluster = [t for t, c in items if abs(c - med) <= tol]
        if len(cluster) < min_keep:
            return []
        # Ausreisser: deutlich WENIGER (< 0.4×) oder MEHR (> 2.0×) Kapitel
        outliers = [t for t, c in items if c < 0.4 * med or c > 2.0 * med]
        if outliers and (len(items) - len(outliers)) >= min_keep:
            return [int(getattr(t, "tid", -1)) for t in outliers]
        return []
    except Exception:
        return []


def dedupe_titles(titles: list) -> list:
    """
    Entfernt nur ECHTE Doppel-Playlists DERSELBEN Episode. MakeMKV listet bei
    Seamless-Branching dieselbe Playlist manchmal zweimal (z.B. 00063 und 00093)
    - diese sind dann bit-identisch.
    Erkennung: gleiche Laufzeit (sekundengenau) UND EXAKT gleiche Byte-Groesse.
    WICHTIG: Anime-Episoden sind alle ~gleich lang und fast gleich gross. Frueher
    wurde die Groesse auf MB gerundet -> verschiedene Folgen kollidierten und es
    blieben zu wenige uebrig. Mit der exakten Byte-Groesse bleiben verschiedene
    Folgen (die sich um ein paar KB unterscheiden) erhalten.
    Behaelt jeweils den ersten Treffer (niedrigste MPLS-Nr).
    """
    seen = set()
    out = []
    for t in titles:
        key = (int(t.duration_secs), int(t.size_bytes))
        if key in seen:
            continue
        seen.add(key)
        out.append(t)
    return out


# ── Stream-Helfer ─────────────────────────────────────────────────────────────

def get_audio_streams(title: TitleInfo) -> list:
    """Alle Audio-Spuren eines Titels. Erkennung SPRACHUNABHAENGIG zuerst ueber
    MakeMKVs Typcode 6202, dann ueber Text-/Codec-Heuristiken (Fallback fuer
    aeltere Ausgaben ohne Code)."""
    return [
        s for s in title.streams.values()
        if (s.type_code == 6202
            or "audio" in s.type_name.lower()
            or s.codec_id.upper().startswith("A_")
            or s.codec in ("TrueHD", "DD", "DTS", "AAC", "LPCM",
                           "EAC3", "AC3", "FLAC", "MP3"))
    ]


def get_subtitle_streams(title: TitleInfo) -> list:
    """Alle Untertitel-Spuren eines Titels. Erkennung SPRACHUNABHAENGIG zuerst
    ueber MakeMKVs Typcode 6203 – der lokalisierte Text ("Subtitles"/
    "Untertitel"/…) und die Codec-Strings sind nur noch Fallback. Deckt damit
    auch DVDs (VobSub), TextST und anders lokalisierte MakeMKV-Versionen ab."""
    def _is_sub(s: StreamInfo) -> bool:
        if s.type_code == 6203:
            return True
        tn = s.type_name.lower()
        if "untertitel" in tn or "subtitle" in tn or "sous-titre" in tn:
            return True
        cid = s.codec_id.upper()
        if cid.startswith("S_") or "PGS" in cid or "VOBSUB" in cid or "TEXTST" in cid:
            return True
        return s.codec in ("PGS", "SRT", "ASS", "SSA", "UTF8", "VobSub", "TextST")
    return [s for s in title.streams.values() if _is_sub(s)]


def auto_select_audio(streams: list,
                      german_codes: set,
                      english_codes: set,
                      audio_prio: list) -> list:
    """Beste deutsche + beste englische Spur."""
    selected = []
    best_de = _best_stream(streams, german_codes, audio_prio)
    if best_de is not None:
        selected.append(best_de)
    best_en = _best_stream(streams, english_codes, audio_prio)
    if best_en is not None and best_en != best_de:
        selected.append(best_en)
    if not selected and streams:
        selected.append(0)
    return selected


def auto_select_subs(streams: list, german_codes: set) -> list:
    """Alle deutschen Untertitel-Spuren."""
    return [i for i, s in enumerate(streams) if s.lang in german_codes]


# ── Interne Hilfsfunktionen ───────────────────────────────────────────────────

def _best_stream(streams: list, lang_codes: set, audio_prio: list) -> Optional[int]:
    best_idx  = None
    best_prio = 999
    for i, s in enumerate(streams):
        if s.lang in lang_codes:
            prio = _codec_prio(s.codec_id + " " + s.codec + " " + s.codec_l, audio_prio)
            if prio < best_prio:
                best_prio = prio
                best_idx  = i
    return best_idx


def _codec_prio(codec_str: str, audio_prio: list) -> int:
    u = codec_str.upper()
    for i, p in enumerate(audio_prio):
        if p.upper() in u:
            return i
    return 99


def _make_label(s: StreamInfo) -> str:
    codec = s.codec_l or s.codec or s.codec_id
    lang  = s.lang_name or s.lang or ""
    parts = []
    if s.channels:   parts.append(_ch_label(s.channels))
    if s.bitrate:    parts.append(s.bitrate)
    if s.is_forced:  parts.append("Forced")
    if s.is_sdh:     parts.append("SDH")
    if s.is_default: parts.append("Default")
    extra = f" ({', '.join(parts)})" if parts else ""
    return f"{lang} – {codec}{extra}".strip(" –")


def _ch_label(ch: str) -> str:
    return {"2": "Stereo", "6": "5.1", "8": "7.1", "1": "Mono"}.get(ch.strip(), f"{ch}ch")


def _safe_int(s: str) -> int:
    try:
        return int(s)
    except (ValueError, TypeError):
        return 0


def _dur_to_secs(d: str) -> int:
    m = re.match(r"(\d+):(\d+):(\d+)", d)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
    return 0
