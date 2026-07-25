#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
diagnose_order.py — Disc-Reihenfolge diagnostizieren OHNE zu rippen.

Zeigt fuer einen entschluesselten BDMV-Ordner (oder ein gemountetes Laufwerk),
welche Reihenfolge jede unabhaengige Methode liefert (index.bdmv, Menue, Play-All,
Body-Clip, First-Clip) und ob sie sich einig sind (Konsens). Praktisch zum
Gegenpruefen, bevor man rippt.

Nutzung:
    python diagnose_order.py "E:\\"
    python diagnose_order.py "/pfad/zu/BDMV"
"""
import sys
from pathlib import Path

# 'core' importierbar machen (die Kernmodule haben keine relativen Importe).
sys.path.insert(0, str(Path(__file__).resolve().parent / "core"))

from diagnose import diagnose_disc      # noqa: E402


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print('Nutzung: python diagnose_order.py <Pfad zur Disc/BDMV>')
        print('Beispiel: python diagnose_order.py "E:\\"')
        return 2
    for line in diagnose_disc(argv[0]):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
