#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Erzeugt das synthetische Korpus-Fixture ``tests/corpus/tv_clean/BDMV``.

Contract Phase 1a (Exit-Kriterium): der Analyzer muss darauf **genau 4
Episoden-Kandidaten und 1 Play-All-Kandidat** liefern, mit gefüllten
Segment-Maps. Zusätzlich enthalten: eine Duplikat-Playlist (Dedup: kleinste
.mpls gewinnt) und ein kurzer Menü-Loop (Dauer-Prior). Deterministisch,
komplett discfrei – kann jederzeit neu erzeugt werden.

Direkt ausführbar:  python tests/fixture_tv_clean.py
"""
import struct
import sys
from pathlib import Path

TICKS = 45000  # MPLS-Zeitstempel: 45 kHz

# (mpls-Name, [(clip_nr, sekunden), ...], kapitel)
TV_CLEAN = [
    ("00501.mpls", [(511, 2517)], 6),                     # Episode 1 (~42,0 min)
    ("00502.mpls", [(512, 2483)], 6),                     # Episode 2 (~41,4 min)
    ("00503.mpls", [(513, 2551)], 6),                     # Episode 3 (~42,5 min)
    ("00504.mpls", [(514, 2498)], 7),                     # Episode 4 (~41,6 min)
    ("00800.mpls", [(511, 2517), (512, 2483),
                    (513, 2551), (514, 2498)], 24),       # Play-All (~2,8 h)
    ("00599.mpls", [(511, 2517)], 6),                     # Duplikat von 00501
    ("00900.mpls", [(900, 32)], 0),                       # Menü-Loop (32 s)
]


def make_mpls(specs, chapters=0):
    """Minimal-gültige .mpls: Header (PlayList-Start=40, Mark-Start), PlayItems
    mit IN/OUT-Zeiten (45-kHz-Ticks), PlayListMark-Block mit Kapitel-Marken."""
    body = bytearray()
    for cnum, secs in specs:
        item = bytearray(34)
        item[0:5] = f"{int(cnum):05d}".encode("ascii")     # Clip-Name
        item[5:9] = b"M2TS"                                # Codec-Kennung
        struct.pack_into(">I", item, 12, 0)                # IN_time (Ticks)
        struct.pack_into(">I", item, 16, int(secs * TICKS))  # OUT_time (Ticks)
        body += struct.pack(">H", len(item)) + item

    pl = bytearray()
    pl += struct.pack(">I", 6 + len(body))                 # Sektionslänge
    pl += b"\x00\x00"                                      # reserviert
    pl += struct.pack(">H", len(specs))                    # n_PlayItems (pl+6)
    pl += struct.pack(">H", 0)                             # n_SubPaths -> Items ab pl+10
    pl += body

    marks = bytearray()
    marks += struct.pack(">I", 2 + 14 * chapters)
    marks += struct.pack(">H", chapters)
    for i in range(chapters):
        e = bytearray(14)
        e[1] = 1                                           # mark_type 1 = Kapitel
        struct.pack_into(">I", e, 4, i * 60 * TICKS)       # Zeitstempel
        marks += e

    pl_start = 40
    head = bytearray(pl_start)
    head[0:8] = b"MPLS0200"
    struct.pack_into(">I", head, 8, pl_start)              # PlayList-Start
    struct.pack_into(">I", head, 12, pl_start + len(pl))   # PlayListMark-Start
    return bytes(head) + bytes(pl) + bytes(marks)


def build(dest_root):
    """Schreibt das Fixture nach ``<dest_root>/BDMV`` (überschreibt deterministisch).
    Liefert den BDMV-Pfad."""
    root = Path(dest_root)
    playlist_dir = root / "BDMV" / "PLAYLIST"
    playlist_dir.mkdir(parents=True, exist_ok=True)
    for name, specs, chapters in TV_CLEAN:
        (playlist_dir / name).write_bytes(make_mpls(specs, chapters))
    # index.bdmv nur der Vollständigkeit halber (der Analyzer braucht es nicht)
    (root / "BDMV" / "index.bdmv").write_bytes(b"INDX0200" + b"\x00" * 32)
    return root / "BDMV"


if __name__ == "__main__":
    dest = Path(__file__).resolve().parent / "corpus" / "tv_clean"
    bdmv = build(dest)
    print(f"Fixture erzeugt: {bdmv}")
    sys.exit(0)
