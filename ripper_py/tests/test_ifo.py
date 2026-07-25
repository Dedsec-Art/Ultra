# tests/test_ifo.py – DVD-IFO-Parser + Titel-Zuordnung (core/ifo.py)
#
# Baut MINIMALE, aber strukturell echte IFO-Bytes (VMG mit TT_SRPT, VTS mit
# PTT_SRPT/PGCIT/PGC/Zellen-Tabelle) und prueft Parsen, Zuordnung und die
# beiden DVD-Stimmen. Kein Laufwerk noetig.
import struct
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ripper_py.core.ifo import (parse_tt_srpt, parse_vts_titles,
                                dvd_title_order, match_titles,
                                dvd_menu_and_layout_order, playback_secs,
                                chain_order, dvd_votes)


def _bcd(n: int) -> int:
    return ((n // 10) << 4) | (n % 10)


def make_vmg(entries) -> bytes:
    """VIDEO_TS.IFO: Signatur + TT_SRPT bei Sektor 1.
    entries: [{chapters, vts, vts_ttn, vts_sector}]"""
    buf = bytearray(2048 * 2)
    buf[0:12] = b"DVDVIDEO-VMG"
    struct.pack_into(">I", buf, 0xC4, 1)                 # TT_SRPT-Sektor
    base = 2048
    struct.pack_into(">H", buf, base, len(entries))
    struct.pack_into(">I", buf, base + 4, 8 + len(entries) * 12 - 1)
    for i, e in enumerate(entries):
        off = base + 8 + i * 12
        buf[off + 1] = 1                                 # Angles
        struct.pack_into(">H", buf, off + 2, e.get("chapters", 4))
        buf[off + 6] = e["vts"]
        buf[off + 7] = e["vts_ttn"]
        struct.pack_into(">I", buf, off + 8, e.get("vts_sector", 0))
    return bytes(buf)


def make_vts(titles) -> bytes:
    """VTS_xx_0.IFO: PTT_SRPT bei Sektor 1, PGCIT bei Sektor 2, PGCN==TTN.
    titles: {ttn: {"secs": s, "first_sector": n, "next_pgcn": p}}
    mit ttn 1..N lueckenlos; next_pgcn optional (0 = kein Nachfolger)."""
    nt = max(titles)
    buf = bytearray(4096 + 8 + nt * 8 + nt * 0x200 + 0x200)
    buf[0:12] = b"DVDVIDEO-VTS"
    struct.pack_into(">I", buf, 0xC8, 1)                 # VTS_PTT_SRPT-Sektor
    struct.pack_into(">I", buf, 0xCC, 2)                 # VTS_PGCIT-Sektor

    ptt = 2048
    struct.pack_into(">H", buf, ptt, nt)
    struct.pack_into(">I", buf, ptt + 4, 8 + nt * 8 - 1)
    for i in range(nt):
        ent = 8 + nt * 4 + i * 4                         # rel. Tabellenstart
        struct.pack_into(">I", buf, ptt + 8 + i * 4, ent)
        struct.pack_into(">H", buf, ptt + ent, i + 1)    # PGCN der 1. PTT
        struct.pack_into(">H", buf, ptt + ent + 2, 1)    # PGN

    pgcit = 4096
    struct.pack_into(">H", buf, pgcit, nt)
    struct.pack_into(">I", buf, pgcit + 4, 0xFFFFFF)
    for i in range(nt):
        info = titles[i + 1]
        pgc_rel = 8 + nt * 8 + i * 0x200
        struct.pack_into(">I", buf, pgcit + 8 + i * 8 + 4, pgc_rel)
        pgc = pgcit + pgc_rel
        secs = int(info["secs"])
        buf[pgc + 4] = _bcd(secs // 3600)                # Playback-Time BCD
        buf[pgc + 5] = _bcd((secs % 3600) // 60)
        buf[pgc + 6] = _bcd(secs % 60)
        buf[pgc + 7] = 0xC0                              # 30fps-Marker, egal
        struct.pack_into(">H", buf, pgc + 0x9C,
                         int(info.get("next_pgcn", 0)))  # Kette
        struct.pack_into(">H", buf, pgc + 0xE8, 0x100)   # Zellen-Tabelle rel. PGC
        struct.pack_into(">I", buf, pgc + 0x100 + 0x08,
                         int(info.get("first_sector", 0)))
    return bytes(buf)


def write_disc(tmp: Path, vmg: bytes, vts_files: dict) -> Path:
    """Legt VIDEO_TS/ mit VIDEO_TS.IFO + VTS_xx_0.IFO an; liefert die Wurzel."""
    vt = tmp / "VIDEO_TS"
    vt.mkdir(parents=True, exist_ok=True)
    (vt / "VIDEO_TS.IFO").write_bytes(vmg)
    for vtsn, data in vts_files.items():
        (vt / f"VTS_{vtsn:02d}_0.IFO").write_bytes(data)
    return tmp


class TestParsing(unittest.TestCase):

    def test_playback_secs(self):
        self.assertEqual(playback_secs(bytes([_bcd(1), _bcd(23), _bcd(45), 0xC0])),
                         1 * 3600 + 23 * 60 + 45)
        self.assertEqual(playback_secs(b""), 0)

    def test_tt_srpt_roundtrip(self):
        vmg = make_vmg([{"chapters": 6, "vts": 1, "vts_ttn": 1, "vts_sector": 100},
                        {"chapters": 5, "vts": 1, "vts_ttn": 2, "vts_sector": 100},
                        {"chapters": 4, "vts": 2, "vts_ttn": 1, "vts_sector": 9000}])
        got = parse_tt_srpt(vmg)
        self.assertEqual([e["title"] for e in got], [1, 2, 3])
        self.assertEqual([e["vts"] for e in got], [1, 1, 2])
        self.assertEqual(got[0]["chapters"], 6)
        self.assertEqual(got[2]["vts_sector"], 9000)

    def test_vts_titles_roundtrip(self):
        vts = make_vts({1: {"secs": 1421, "first_sector": 50},
                        2: {"secs": 1389, "first_sector": 700000}})
        got = parse_vts_titles(vts)
        self.assertEqual(got[1]["secs"], 1421)
        self.assertEqual(got[1]["first_sector"], 50)
        self.assertEqual(got[2]["secs"], 1389)
        self.assertEqual(got[2]["first_sector"], 700000)

    def test_garbage_never_throws(self):
        for junk in (b"", b"NIX", b"DVDVIDEO-VMG" + b"\x00" * 10,
                     b"DVDVIDEO-VTS" + b"\xff" * 300, bytes(5000)):
            self.assertIsInstance(parse_tt_srpt(junk), list)
            self.assertIsInstance(parse_vts_titles(junk), dict)
        self.assertEqual(dvd_title_order("Q:\\gibtsnicht"), [])


class TestDiscOrder(unittest.TestCase):

    def _disc(self, tmp):
        """4 Folgen: Titel 1-4 in VTS 1+2; physische Lage von Titel 2 VOR
        Titel 1 (Presswerk-Layout weicht von der Titelfolge ab)."""
        vmg = make_vmg([{"chapters": 5, "vts": 1, "vts_ttn": 1, "vts_sector": 0},
                        {"chapters": 5, "vts": 1, "vts_ttn": 2, "vts_sector": 0},
                        {"chapters": 5, "vts": 2, "vts_ttn": 1, "vts_sector": 5_000_000},
                        {"chapters": 5, "vts": 2, "vts_ttn": 2, "vts_sector": 5_000_000}])
        vts1 = make_vts({1: {"secs": 1420, "first_sector": 900_000},
                         2: {"secs": 1380, "first_sector": 100}})
        vts2 = make_vts({1: {"secs": 1440, "first_sector": 100},
                         2: {"secs": 1400, "first_sector": 900_000}})
        return write_disc(Path(tmp), vmg, {1: vts1, 2: vts2})

    def test_dvd_title_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            got = dvd_title_order(self._disc(tmp))
        self.assertEqual([e["title"] for e in got], [1, 2, 3, 4])
        self.assertEqual([e["secs"] for e in got], [1420, 1380, 1440, 1400])
        # Lage: Titel 2 liegt physisch vor Titel 1
        self.assertLess(got[1]["sector"], got[0]["sector"])

    def test_menu_and_layout_votes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._disc(tmp)
            mkv = {10: (1420, 5), 11: (1380, 5), 12: (1440, 5), 13: (1400, 5)}
            menu, layout = dvd_menu_and_layout_order(root, mkv)
        self.assertEqual(menu, (10, 11, 12, 13))          # TT_SRPT-Folge
        self.assertEqual(layout, (11, 10, 12, 13))        # physische Folge

    def test_votes_none_wenn_dauer_mehrdeutig(self):
        """Gleich lange Folgen UND gleiche Kapitelzahl -> ehrlich None."""
        with tempfile.TemporaryDirectory() as tmp:
            vmg = make_vmg([{"chapters": 5, "vts": 1, "vts_ttn": 1},
                            {"chapters": 5, "vts": 1, "vts_ttn": 2}])
            vts = make_vts({1: {"secs": 1420, "first_sector": 10},
                            2: {"secs": 1420, "first_sector": 999}})
            root = write_disc(Path(tmp), vmg, {1: vts})
            menu, layout = dvd_menu_and_layout_order(
                root, {10: (1420, 5), 11: (1420, 5)})
        self.assertIsNone(menu)
        self.assertIsNone(layout)


class TestMatching(unittest.TestCase):

    IFO = [{"title": 1, "secs": 1420, "chapters": 5, "sector": 100},
           {"title": 2, "secs": 1380, "chapters": 5, "sector": 200},
           {"title": 3, "secs": 1420, "chapters": 7, "sector": 300}]

    def test_eindeutig_per_dauer(self):
        m = match_titles(self.IFO[:2], {7: (1421, 5), 8: (1379, 5)})
        self.assertEqual(m[7]["title"], 1)
        self.assertEqual(m[8]["title"], 2)

    def test_kapitel_als_tiebreaker(self):
        # 1420s doppelt -> Kapitelzahl (5 vs 7) entscheidet
        m = match_titles(self.IFO, {7: (1420, 5), 8: (1380, 5), 9: (1420, 7)})
        self.assertEqual(m[7]["title"], 1)
        self.assertEqual(m[9]["title"], 3)

    def test_none_bei_echter_mehrdeutigkeit(self):
        ifo = [{"title": 1, "secs": 1420, "chapters": 5, "sector": 1},
               {"title": 2, "secs": 1420, "chapters": 5, "sector": 2}]
        self.assertIsNone(match_titles(ifo, {7: (1420, 5), 8: (1420, 5)}))

    def test_none_wenn_titel_fehlt(self):
        self.assertIsNone(match_titles(self.IFO[:1], {7: (1420, 5), 8: (999, 5)}))

    def test_none_bei_unsinn(self):
        self.assertIsNone(match_titles([], {}))
        self.assertIsNone(match_titles(None, None))
        self.assertIsNone(match_titles(self.IFO, {7: ("kaputt", 5), 8: (None, 1)}))


class TestKette(unittest.TestCase):
    """„DVD-Kette": next_pgcn-Verkettung (die „Alle abspielen"-Logik der DVD)."""

    def _disc(self, tmp, chain):
        """3 Folgen in einem VTS; chain = {ttn: next_pgcn} (PGCN==TTN)."""
        vmg = make_vmg([{"chapters": 5, "vts": 1, "vts_ttn": 1},
                        {"chapters": 5, "vts": 1, "vts_ttn": 2},
                        {"chapters": 5, "vts": 1, "vts_ttn": 3}])
        vts = make_vts({1: {"secs": 1420, "first_sector": 100,
                            "next_pgcn": chain.get(1, 0)},
                        2: {"secs": 1380, "first_sector": 200,
                            "next_pgcn": chain.get(2, 0)},
                        3: {"secs": 1440, "first_sector": 300,
                            "next_pgcn": chain.get(3, 0)}})
        return write_disc(Path(tmp), vmg, {1: vts})

    MKV = {10: (1420, 5), 11: (1380, 5), 12: (1440, 5)}

    def test_kette_folgt_der_verkettung(self):
        """Disc spielt 2 -> 1 -> 3 (verwuerfelt zur Titelnummer!)."""
        with tempfile.TemporaryDirectory() as tmp:
            votes = dvd_votes(self._disc(tmp, {2: 1, 1: 3}), self.MKV)
        self.assertEqual(votes["DVD-Kette"], (11, 10, 12))
        self.assertEqual(votes["DVD-Menü"], (10, 11, 12))   # TT_SRPT unveraendert

    def test_normale_kette_bestaetigt_titelfolge(self):
        with tempfile.TemporaryDirectory() as tmp:
            votes = dvd_votes(self._disc(tmp, {1: 2, 2: 3}), self.MKV)
        self.assertEqual(votes["DVD-Kette"], (10, 11, 12))

    def test_keine_kette_ohne_verkettung(self):
        """next_pgcn ueberall 0 (Menue-gesteuerte Disc) -> keine Ketten-Stimme."""
        with tempfile.TemporaryDirectory() as tmp:
            votes = dvd_votes(self._disc(tmp, {}), self.MKV)
        self.assertNotIn("DVD-Kette", votes)
        self.assertIn("DVD-Menü", votes)

    def test_keine_kette_bei_zyklus_oder_gabel(self):
        with tempfile.TemporaryDirectory() as tmp:
            votes = dvd_votes(self._disc(tmp, {1: 2, 2: 1}), self.MKV)  # Zyklus 1<->2
        self.assertNotIn("DVD-Kette", votes)
        # Gabel: zwei PGCs zeigen auf dieselbe naechste -> zwei Anfaenge
        with tempfile.TemporaryDirectory() as tmp:
            votes = dvd_votes(self._disc(tmp, {1: 3, 2: 3}), self.MKV)
        self.assertNotIn("DVD-Kette", votes)

    def test_chain_order_pure_wirft_nie(self):
        self.assertIsNone(chain_order(None))
        self.assertIsNone(chain_order({}))
        self.assertIsNone(chain_order({1: {"vts": 1}, 2: {"vts": 2}}))


class TestKonsensVerhalten(unittest.TestCase):
    """Wie sich die DVD-Stimmen in decide_order verhalten sollen."""

    def test_dvd_menue_allein_ist_wahrscheinlich(self):
        from ripper_py.core.order_vote import decide_order
        res = decide_order({"DVD-Menü": (0, 1, 2)})
        self.assertEqual(res["confidence"], "wahrscheinlich")
        self.assertEqual(res["best_order"], (0, 1, 2))

    def test_dvd_quellen_aufsteigend_nur_wahrscheinlich(self):
        """Menü+Lage folgen beide dem Authoring -> aufsteigende Einigkeit ist
        KEINE unabhaengige Bestaetigung (numeric_only), nur 'wahrscheinlich'."""
        from ripper_py.core.order_vote import decide_order
        res = decide_order({"DVD-Menü": (0, 1, 2), "DVD-Lage": (0, 1, 2)})
        self.assertEqual(res["confidence"], "wahrscheinlich")
        self.assertTrue(res["numeric_only"])

    def test_dvd_plus_laufzeit_ist_bestaetigt(self):
        """Kommt eine ECHTE unabhaengige Stimme (Laufzeit) dazu -> bestaetigt."""
        from ripper_py.core.order_vote import decide_order
        res = decide_order({"DVD-Menü": (0, 1, 2), "DVD-Lage": (0, 1, 2),
                            "Laufzeit": (0, 1, 2)})
        self.assertEqual(res["confidence"], "bestaetigt")
        self.assertFalse(res["numeric_only"])

    def test_abweichende_dvd_ordnung_bleibt_ohne_starken_zweitbeleg_vorsichtig(self):
        """Weicht die gemeinsame Ordnung von der Nummernfolge AB, ist das echte
        Signal. DVD-Lage allein ist nach Entfernen der Menüfamilie aber zu
        schwach fuer eine automatische Bestaetigung."""
        from ripper_py.core.order_vote import decide_order
        res = decide_order({"DVD-Menü": (1, 0, 2), "DVD-Lage": (1, 0, 2)})
        self.assertEqual(res["confidence"], "wahrscheinlich")
        self.assertFalse(res["family_stable"])


if __name__ == "__main__":
    unittest.main()
