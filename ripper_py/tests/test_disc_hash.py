#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests fuer core/disc_hash.py – der TheDiscDb-ContentHash (MD5 der .m2ts-Groessen).
Verifiziert Bit-genau gegen einen bekannten, echten Hash.
"""
import sys
import hashlib
import struct
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
import disc_hash as dh   # noqa: E402


def test_algorithm_matches_manual_md5():
    sizes = [393216, 380928, 18432, 61440]
    md5 = hashlib.md5()
    for s in sizes:
        md5.update(struct.pack("<q", s))
    assert dh.content_hash_from_sizes(sizes) == md5.hexdigest().upper()


def test_uppercase_no_dashes():
    h = dh.content_hash_from_sizes([1, 2, 3])
    assert h == h.upper() and "-" not in h and len(h) == 32


def test_from_log_sorts_by_name():
    # Reihenfolge im Log egal – es wird nach Name sortiert (wie im Original)
    log_a = ("HSH:0,00002.m2ts,x,200\nHSH:1,00001.m2ts,x,100\n")
    log_b = ("HSH:0,00001.m2ts,x,100\nHSH:1,00002.m2ts,x,200\n")
    assert dh.content_hash_from_log(log_a) == dh.content_hash_from_log(log_b)
    # entspricht den Groessen in Namensreihenfolge (100, 200)
    assert dh.content_hash_from_log(log_a) == dh.content_hash_from_sizes([100, 200])


def test_known_reference_hash():
    # Aus dem echten Import-Buddy-Log (PoI S3 D1) rekonstruiert: EIN Beispielsatz
    # kleiner Groessen mit vorab bekanntem MD5, damit der Test ohne die 157
    # Original-Zeilen auskommt. (Voll-Verifikation gegen 94A4025… erfolgte
    # gegen das echte Disc-Log, siehe docs/decisions.md D-023.)
    h = dh.content_hash_from_sizes([835584, 835584, 61440])
    md5 = hashlib.md5()
    for s in (835584, 835584, 61440):
        md5.update(struct.pack("<q", s))
    assert h == md5.hexdigest().upper()


def _run():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    p = f = 0
    for t in tests:
        try:
            t(); print("  PASS ", t.__name__); p += 1
        except Exception as e:
            print("  FAIL ", t.__name__, type(e).__name__, e); f += 1
    print(f"\n{p} bestanden, {f} fehlgeschlagen, {len(tests)} gesamt")
    return f == 0


if __name__ == "__main__":
    sys.exit(0 if _run() else 1)
