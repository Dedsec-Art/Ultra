# core/ifo.py – DVD-Reihenfolge aus den IFO-Dateien (VIDEO_TS)
"""
DVD-Gegenstueck zu den Blu-ray-Reihenfolge-Quellen (bdmv_nav/mpls).

Eine DVD traegt ihr Inhaltsverzeichnis in VIDEO_TS/VIDEO_TS.IFO (VMG): die
Titel-Tabelle TT_SRPT nennt JEDEN Titel der Disc in der vom Authoring
festgelegten Reihenfolge (Titel 1, 2, 3 … – genau die Nummern, die auch das
Disc-Menue und jeder Player verwenden), mit VTS-Nummer und Titelnummer im
VTS. Die DAUER jedes Titels steht im zugehoerigen VTS_xx_0.IFO (Playback-
Time seiner PGC), ebenso seine physische LAGE (Start-Sektor).

Daraus entstehen drei Reihenfolge-Stimmen fuer den Konsens (order_vote):

  „DVD-Menü"   – Titel in TT_SRPT-Reihenfolge (die Disc-eigene Titelfolge)
  „DVD-Lage"   – Titel nach physischer Lage auf der Disc (Presswerk-Layout)
  „DVD-Kette"  – Titel entlang der next_pgcn-Verkettung: so verketten viele
                 Serien-DVDs ihre Folgen fuer „Alle abspielen" (Folge 1 ->
                 Folge 2 -> …). Das ist echte ABSPIEL-Logik – das DVD-
                 Gegenstueck zur Play-All-Playlist der Blu-ray.

Die Zuordnung IFO-Titel -> MakeMKV-Titel laeuft ueber die Dauer (Kapitelzahl
als Tie-Breaker), STRENG bijektiv per Eliminations-Verfahren – lieber None
als geraten (gleich lange Folgen sind per Struktur nicht unterscheidbar).

Reine Parser + pure Logik, alles defensiv (wirft nie), eigenstaendig testbar
(synthetische IFO-Bytes reichen, siehe tests/test_ifo.py).
"""
from pathlib import Path

SECTOR = 2048
_VMG_SIG = b"DVDVIDEO-VMG"
_VTS_SIG = b"DVDVIDEO-VTS"


# ── Grundbausteine ────────────────────────────────────────────────────────────

def _u16(data: bytes, off: int) -> int:
    return (data[off] << 8) | data[off + 1]


def _u32(data: bytes, off: int) -> int:
    return ((data[off] << 24) | (data[off + 1] << 16)
            | (data[off + 2] << 8) | data[off + 3])


def _bcd(byte: int) -> int:
    """BCD-Byte -> Zahl (0x25 -> 25). Unplausible Nibbles ergeben trotzdem
    eine Zahl – die Plausibilitaet prueft der Aufrufer ueber die Gesamtdauer."""
    return ((byte >> 4) & 0x0F) * 10 + (byte & 0x0F)


def playback_secs(b4: bytes) -> int:
    """DVD-Playback-Time (4 Bytes BCD: hh mm ss frames+rate) -> Sekunden.
    Frames werden ignoriert (Sekunden-Genauigkeit reicht zum Matchen)."""
    try:
        return _bcd(b4[0]) * 3600 + _bcd(b4[1]) * 60 + _bcd(b4[2])
    except Exception:
        return 0


# ── VMG: Titel-Tabelle (TT_SRPT) ─────────────────────────────────────────────

def parse_tt_srpt(vmg_bytes: bytes) -> list:
    """VIDEO_TS.IFO -> Titel-Tabelle in Disc-Reihenfolge.

    Liefert [{title, vts, vts_ttn, chapters, angles, vts_sector}] –
    title ist die 1-basierte DVD-Titelnummer (= TT_SRPT-Position).
    Leere Liste bei jedem Problem (falsche Signatur, kaputte Tabelle)."""
    out = []
    try:
        data = bytes(vmg_bytes or b"")
        if not data.startswith(_VMG_SIG):
            return []
        table_sector = _u32(data, 0xC4)
        base = table_sector * SECTOR
        if base <= 0 or base + 8 > len(data):
            return []
        n = _u16(data, base)
        if not (1 <= n <= 99):
            return []
        end = _u32(data, base + 4)          # letzte gueltige Byte-Adresse rel. Tabelle
        for i in range(n):
            off = base + 8 + i * 12
            if off + 12 > len(data) or (off + 11 - base) > end:
                break
            out.append({
                "title":      i + 1,
                "angles":     data[off + 1],
                "chapters":   _u16(data, off + 2),
                "vts":        data[off + 6],
                "vts_ttn":    data[off + 7],
                "vts_sector": _u32(data, off + 8),
            })
        return out
    except Exception:
        return []


# ── VTS: Titel -> (Dauer, Lage) ──────────────────────────────────────────────

def parse_vts_titles(vts_bytes: bytes) -> dict:
    """VTS_xx_0.IFO -> {vts_ttn: {"secs", "first_sector", "pgcn", "next_pgcn"}}.

    Weg: VTS_PTT_SRPT (0xC8) nennt je Titel seine erste PGC; die PGC (ueber
    VTS_PGCIT, 0xCC) traegt Playback-Time, die Verkettung zur naechsten PGC
    (next_pgcn, Offset 0x9C) und – ueber ihre Zellen-Tabelle – den Start-
    Sektor der ersten Zelle. Leeres Dict bei jedem Problem."""
    out = {}
    try:
        data = bytes(vts_bytes or b"")
        if not data.startswith(_VTS_SIG):
            return {}

        # 1) VTS_PTT_SRPT: Titelnummer im VTS -> erste PGC-Nummer
        ptt_base = _u32(data, 0xC8) * SECTOR
        if ptt_base <= 0 or ptt_base + 8 > len(data):
            return {}
        n_titles = _u16(data, ptt_base)
        if not (1 <= n_titles <= 99):
            return {}
        ttn_to_pgcn = {}
        for i in range(n_titles):
            off_off = ptt_base + 8 + i * 4
            if off_off + 4 > len(data):
                break
            first_ptt = ptt_base + _u32(data, off_off)
            if first_ptt + 4 > len(data):
                continue
            ttn_to_pgcn[i + 1] = _u16(data, first_ptt)      # PGCN der 1. PTT

        # 2) VTS_PGCIT: PGC-Nummer -> (Playback-Time, erste Zelle)
        pgcit_base = _u32(data, 0xCC) * SECTOR
        if pgcit_base <= 0 or pgcit_base + 8 > len(data):
            return {}
        n_pgcs = _u16(data, pgcit_base)
        pgc_off = {}
        for i in range(n_pgcs):
            ent = pgcit_base + 8 + i * 8
            if ent + 8 > len(data):
                break
            pgc_off[i + 1] = pgcit_base + _u32(data, ent + 4)

        for ttn, pgcn in ttn_to_pgcn.items():
            pgc = pgc_off.get(pgcn, -1)
            if pgc < 0 or pgc + 0xEC > len(data):
                continue
            secs = playback_secs(data[pgc + 4:pgc + 8])
            next_pgcn = _u16(data, pgc + 0x9C)              # 0 = Kettenende
            first_sector = 0
            cell_tbl = _u16(data, pgc + 0xE8)               # rel. PGC-Start
            if cell_tbl > 0 and pgc + cell_tbl + 24 <= len(data):
                # Zellen-Playback-Info: Eintrag 24 Bytes; +0x08 = Start-Sektor
                # (erste VOBU) der ERSTEN Zelle.
                first_sector = _u32(data, pgc + cell_tbl + 0x08)
            if secs > 0:
                out[ttn] = {"secs": secs, "first_sector": first_sector,
                            "pgcn": pgcn, "next_pgcn": next_pgcn}
        return out
    except Exception:
        return {}


# ── Disc-weite Sicht ─────────────────────────────────────────────────────────

def _video_ts_dir(root) -> Path | None:
    try:
        p = Path(str(root))
        if p.name.upper() == "VIDEO_TS":
            return p if p.is_dir() else None
        vt = p / "VIDEO_TS"
        return vt if vt.is_dir() else None
    except Exception:
        return None


def dvd_title_order(root) -> list:
    """Alle DVD-Titel der Disc in TT_SRPT-Reihenfolge, mit Dauer und Lage.

    root: Laufwerks-Wurzel ('F:\\') oder Ordner, der VIDEO_TS enthaelt.
    Liefert [{title, secs, chapters, sector}] (sector = absolute Lage:
    VTS-Start + erste Zelle) – leere Liste bei jedem Problem."""
    try:
        vt = _video_ts_dir(root)
        if vt is None:
            return []
        vmg = vt / "VIDEO_TS.IFO"
        if not vmg.is_file():
            return []
        entries = parse_tt_srpt(vmg.read_bytes())
        if not entries:
            return []
        vts_cache: dict = {}
        out = []
        for e in entries:
            vtsn = int(e.get("vts", 0))
            if vtsn <= 0:
                continue
            if vtsn not in vts_cache:
                f = vt / f"VTS_{vtsn:02d}_0.IFO"
                vts_cache[vtsn] = (parse_vts_titles(f.read_bytes())
                                   if f.is_file() else {})
            info = vts_cache[vtsn].get(int(e.get("vts_ttn", 0)))
            if not info:
                continue
            out.append({
                "title":     int(e["title"]),
                "secs":      int(info["secs"]),
                "chapters":  int(e.get("chapters", 0)),
                "sector":    int(e.get("vts_sector", 0)) + int(info["first_sector"]),
                "vts":       vtsn,
                "pgcn":      int(info.get("pgcn", 0)),
                "next_pgcn": int(info.get("next_pgcn", 0)),
            })
        return out
    except Exception:
        return []


# ── Zuordnung IFO-Titel -> MakeMKV-Titel (pure, streng) ─────────────────────

def match_titles(ifo_titles: list, mkv_titles: dict, *, tol: int = 2):
    """Ordnet jedem MakeMKV-Titel (tid) genau einen IFO-Titel zu.

    ifo_titles : Ausgabe von dvd_title_order() (oder Teilmenge davon)
    mkv_titles : {tid: (dauer_sekunden, kapitelzahl)} der ERKANNTEN Episoden
    tol        : Dauer-Toleranz in Sekunden

    Verfahren: je tid alle IFO-Titel mit passender Dauer sammeln; ist die
    Dauer mehrdeutig, entscheidet die exakte Kapitelzahl. Dann Eliminations-
    Runden (eindeutige Zuordnungen fixieren, Kandidaten der anderen
    ausduennen). Bleibt IRGENDEINE Mehrdeutigkeit -> None (nicht raten).

    Liefert {tid: ifo_eintrag} fuer ALLE tids – oder None."""
    try:
        ifo = [dict(e) for e in (ifo_titles or [])
               if int(e.get("secs", 0)) > 0]
        mkv = {}
        for tid, val in (mkv_titles or {}).items():
            try:
                d, ch = int(val[0]), int(val[1])
            except (TypeError, ValueError, IndexError):
                continue
            if d > 0:
                mkv[int(tid)] = (d, ch)
        if not ifo or len(mkv) < 2 or len(ifo) < len(mkv):
            return None

        def _cands(dur, ch):
            byd = [e for e in ifo if abs(int(e["secs"]) - dur) <= int(tol)]
            if len(byd) > 1 and ch > 0:
                bych = [e for e in byd if int(e.get("chapters", 0)) == ch]
                if bych:
                    return bych
            return byd

        cands = {tid: _cands(d, ch) for tid, (d, ch) in mkv.items()}
        if any(not c for c in cands.values()):
            return None

        assigned: dict = {}
        for _round in range(len(mkv) + 1):
            progressed = False
            for tid, cl in list(cands.items()):
                if tid in assigned:
                    continue
                cl = [e for e in cl
                      if e["title"] not in {a["title"] for a in assigned.values()}]
                cands[tid] = cl
                if not cl:
                    return None                 # Kandidat weggeschnappt
                if len(cl) == 1:
                    assigned[tid] = cl[0]
                    progressed = True
            if len(assigned) == len(mkv):
                return assigned
            if not progressed:
                return None                     # echte Mehrdeutigkeit -> nicht raten
        return None
    except Exception:
        return None


def chain_order(matched: dict):
    """„DVD-Kette": tid-Reihenfolge entlang der next_pgcn-Verkettung.

    matched: {tid: ifo_eintrag} (aus match_titles; Eintraege brauchen
    vts/pgcn/next_pgcn). Streng: alle Titel muessen in EINEM VTS liegen,
    genau EIN Ketten-Anfang, die Kette muss linear sein und ALLE Titel
    abdecken – sonst None (z.B. Kette zeigt zwischendurch ins Menue).
    Pure, wirft nie."""
    try:
        m = {int(tid): e for tid, e in (matched or {}).items()}
        if len(m) < 2:
            return None
        if len({int(e.get("vts", 0)) for e in m.values()}) != 1:
            return None                       # Folgen ueber mehrere VTS verteilt
        by_pgcn = {}
        for tid, e in m.items():
            pgcn = int(e.get("pgcn", 0))
            if pgcn <= 0 or pgcn in by_pgcn:
                return None
            by_pgcn[pgcn] = tid
        nxt = {int(e.get("pgcn", 0)): int(e.get("next_pgcn", 0))
               for e in m.values()}
        # Kettenglieder, auf die KEIN anderes Episoden-PGC zeigt = Anfaenge
        targets = {n for n in nxt.values() if n in by_pgcn}
        heads = [p for p in by_pgcn if p not in targets]
        if len(heads) != 1:
            return None
        order, seen = [], set()
        p = heads[0]
        while p in by_pgcn and p not in seen:
            seen.add(p)
            order.append(by_pgcn[p])
            p = nxt.get(p, 0)
        if len(order) != len(m):
            return None                       # Kette reisst ab / Zyklus
        return tuple(order)
    except Exception:
        return None


def dvd_votes(root, mkv_titles: dict, *, tol: int = 2) -> dict:
    """Alle DVD-Stimmen fuer den Konsens-Check auf einmal:
    {"DVD-Menü": tid-Tupel, "DVD-Lage": …, "DVD-Kette": …} – nur Stimmen,
    die sich STRENG eindeutig ergeben haben (fehlende fehlen einfach).
    Wirft nie."""
    out = {}
    try:
        ifo = dvd_title_order(root)
        if not ifo:
            return out
        m = match_titles(ifo, mkv_titles, tol=tol)
        if not m:
            return out
        out["DVD-Menü"] = tuple(sorted(m, key=lambda tid: m[tid]["title"]))
        out["DVD-Lage"] = tuple(sorted(m, key=lambda tid: (m[tid]["sector"],
                                                           m[tid]["title"])))
        kette = chain_order(m)
        if kette:
            out["DVD-Kette"] = kette
        return out
    except Exception:
        return out


def dvd_menu_and_layout_order(root, mkv_titles: dict, *, tol: int = 2):
    """Kompatibilitaets-Wrapper um dvd_votes(): (menue, lage) oder (None, None)."""
    v = dvd_votes(root, mkv_titles, tol=tol)
    return v.get("DVD-Menü"), v.get("DVD-Lage")
