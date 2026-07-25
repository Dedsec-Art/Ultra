#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
analyze_bdmv.py — Phase-1a-Analyzer: BDMV -> Episoden-Kandidaten (OHNE zu rippen).

Liest einen entschluesselten BDMV-Ordner (oder ein Laufwerk / einen Ordner, der
BDMV enthaelt), bildet Episoden-Kandidaten (Dauer-Prior, Duplikat-Aussonderung,
Play-All-Erkennung) und schreibt die Artefakte `disc_manifest.json` und
`playlist_candidates.json` nach output/<disc_id>/ (Contract §2).

Nutzung:
    python analyze_bdmv.py                       # sucht eine eingelegte Disc
    python analyze_bdmv.py "E:\\"
    python analyze_bdmv.py "D:\\TestMedia\\EXAMPLE_ALPHA_D1" [Ausgabeordner]

Oder bequem: einen Ordner auf "BDMV analysieren.bat" ziehen.
"""
import sys
from pathlib import Path

# 'core' importierbar machen (die Kernmodule haben keine relativen Importe).
sys.path.insert(0, str(Path(__file__).resolve().parent / "core"))

import analyze              # noqa: E402
import mpls as _mpls        # noqa: E402


def _fmt(secs):
    s = int(secs or 0)
    return f"{s // 60:d}:{s % 60:02d} min"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)

    if argv:
        src = Path(argv[0])
    else:
        root = _mpls.find_disc_root()
        if root is None:
            print("Keine Disc gefunden und kein Pfad angegeben.")
            print('Nutzung: python analyze_bdmv.py "<Pfad zu BDMV/Laufwerk>"')
            print('Tipp:    einen BDMV-Ordner auf "BDMV analysieren.bat" ziehen.')
            return 2
        src = root
        print(f"Eingelegte Disc gefunden: {src}")

    disc_id = (src.resolve().name or src.resolve().drive.rstrip(":\\") or "DISC")
    disc_id = "".join(ch if ch.isalnum() or ch in "._- " else "_"
                      for ch in disc_id).strip() or "DISC"
    # gleicher Ort wie im GUI-Werkzeug: ripper_py/output/<disc_id>/
    out_dir = (Path(argv[1]) if len(argv) > 1
               else Path(__file__).resolve().parent / "output" / disc_id)

    res = analyze.analyze_bdmv(src, disc_id=disc_id, out_dir=out_dir)
    if res["playlist_dir"]:
        print(f"\nPLAYLIST-Ordner : {res['playlist_dir']}")
    if not res["ok"]:
        print("\nFEHLER:")
        for e in res["errors"]:
            print(f"  - {e}")
        return 1

    c = res["candidates"]
    print(f"\nEpisoden-Kandidaten ({len(c['episodes'])}) - in Disc-Reihenfolge:")
    for i, p in enumerate(c["episodes"], 1):
        print(f"  {i}. {p['playlist']}  {_fmt(p['duration_s'])}  "
              f"{p['chapters']} Kapitel  Segment-Map: {p['segment_map']}")
    if c["play_all"]:
        for p in c["play_all"]:
            print(f"\nPlay-All: {p['playlist']}  {_fmt(p['duration_s'])}  "
                  f"Segment-Map: {p['segment_map']}")
    real_rejects = [r for r in c["rejected"] if r["reason"] != "structural_playlist"]
    if real_rejects:
        print(f"\nAusgesondert ({len(real_rejects)}):")
        for r in real_rejects:
            extra = f" (behalten: {r['kept']})" if r.get("kept") else ""
            print(f"  - {r['playlist']}: {r['reason']}{extra}")
    print(f"\nReihenfolge-Hypothese: {' -> '.join(c['order'])}"
          f"  (Methode: {c['order_method']}, Konfidenz: {c['order_confidence']})")
    print("Hinweis: Das ist nur ORDNUNG, keine Identitaet - welche Folge welche")
    print("ist, entscheidet erst identify/Content-ID (Phase 1b).")
    for n in c["notes"]:
        print(f"  ! {n}")
    if res["written"]:
        print("\nArtefakte geschrieben:")
        for w in res["written"]:
            print(f"  {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
