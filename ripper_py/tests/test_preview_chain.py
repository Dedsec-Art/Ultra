# tests/test_preview_chain.py – Vorschau-Kette (Anime): pure Logik
#
# dHash, Frame-Rohdaten -> Hashes, und die strenge Ketten-Aufloesung mit
# synthetischen Hashes (kein ffmpeg noetig).
import random
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ripper_py.core.preview_chain import (dhash64, hamming, frames_to_hashes,
                                          match_chain, FRAME_BYTES)


class TestHash(unittest.TestCase):

    def test_dhash_bekannte_bits(self):
        flat = bytes(72)                       # alles gleich hell -> Hash 0
        self.assertEqual(dhash64(flat), 0)
        frame = bytearray(72)
        frame[0] = 200                         # Zeile 0: Pixel0 > Pixel1 -> Bit 0
        self.assertEqual(dhash64(bytes(frame)), 1)

    def test_hamming(self):
        self.assertEqual(hamming(0b1010, 0b0011), 2)
        self.assertEqual(hamming(5, 5), 0)

    def test_frames_to_hashes_dedupe(self):
        f1 = bytes([10] * FRAME_BYTES)
        f2 = bytes([200] + [10] * (FRAME_BYTES - 1))   # anderes Hash-Bit 0
        raw = f1 + f1 + f2 + f2 + f1           # Duplikate hintereinander
        hashes = frames_to_hashes(raw)
        self.assertEqual(len(hashes), 3)       # f1, f2, f1

    def test_wirft_nie(self):
        self.assertEqual(frames_to_hashes(None), [])
        self.assertEqual(frames_to_hashes(b"xx"), [])


def _rand_hashes(rng, n):
    return [rng.getrandbits(64) for _ in range(n)]


class TestKette(unittest.TestCase):

    def _szenario(self, order, *, shared_op=True, hits=5, seed=7):
        """Baut tails/bodies fuer die gewuenschte Abspiel-Reihenfolge:
        die Vorschau (Tail) jeder Folge enthaelt Frames aus dem Body der
        NAECHSTEN. OP/ED-Frames stecken in JEDEM Body (muessen rausfliegen)."""
        rng = random.Random(seed)
        op = _rand_hashes(rng, 8) if shared_op else []
        bodies = {k: _rand_hashes(rng, 120) + op for k in order}
        tails = {}
        for i, k in enumerate(order):
            tail = _rand_hashes(rng, 10)              # einzigartiger Vorschau-Rest
            tail += op[:3]                            # ED-Frames (ueberall) -> weg
            if i + 1 < len(order):
                nxt = order[i + 1]
                tail += rng.sample(bodies[nxt][:120], hits)   # echte Vorschau
            tails[k] = tail
        return tails, bodies

    def test_kette_wird_gefunden(self):
        order = ("e3", "e1", "e4", "e2")               # bewusst verwuerfelt
        tails, bodies = self._szenario(order)
        self.assertEqual(match_chain(tails, bodies), order)

    def test_op_ed_stoert_nicht(self):
        order = ("a", "b", "c")
        tails, bodies = self._szenario(order, shared_op=True)
        self.assertEqual(match_chain(tails, bodies), order)

    def test_zu_wenig_treffer_ist_none(self):
        order = ("a", "b", "c")
        tails, bodies = self._szenario(order, hits=2)   # < MIN_HITS
        self.assertIsNone(match_chain(tails, bodies))

    def test_keine_vorschau_ist_none(self):
        rng = random.Random(3)
        bodies = {k: _rand_hashes(rng, 100) for k in ("a", "b")}
        tails = {k: _rand_hashes(rng, 20) for k in ("a", "b")}
        self.assertIsNone(match_chain(tails, bodies))

    def test_gabel_ist_none(self):
        """Zwei Folgen zeigen auf DENSELBEN Nachfolger -> keine Kette."""
        rng = random.Random(4)
        bodies = {k: _rand_hashes(rng, 100) for k in ("a", "b", "c")}
        common = rng.sample(bodies["c"], 6)
        tails = {"a": common[:], "b": common[:],
                 "c": _rand_hashes(rng, 10)}
        self.assertIsNone(match_chain(tails, bodies))

    def test_eigener_und_fremder_body_ist_mehrdeutig(self):
        """Eigener+ein fremder Body darf nicht als eindeutige Kante gelten."""
        shared = [0x11, 0x22, 0x44]
        tails = {"a": list(shared), "b": []}
        bodies = {"a": list(shared), "b": list(shared)}
        self.assertIsNone(match_chain(
            tails, bodies, tol=0, min_hits=3))

    def test_ein_hash_kann_min_hits_nicht_mehrfach_erfuellen(self):
        tails = {"a": [0x55, 0x55, 0x55], "b": []}
        bodies = {"a": [0xAA], "b": [0x55]}
        self.assertIsNone(match_chain(
            tails, bodies, tol=0, min_hits=3))

    def test_nahe_varianten_desselben_body_hashes_zaehlen_einmal(self):
        tails = {"a": [0b0000, 0b0001, 0b0010], "b": []}
        bodies = {"a": [0b111111], "b": [0b0000]}
        self.assertIsNone(match_chain(
            tails, bodies, tol=1, min_hits=3))

    def test_wirft_nie(self):
        self.assertIsNone(match_chain(None, None))
        self.assertIsNone(match_chain({}, {}))
        self.assertIsNone(match_chain({"a": [1]}, {"b": [1]}))


if __name__ == "__main__":
    unittest.main()
