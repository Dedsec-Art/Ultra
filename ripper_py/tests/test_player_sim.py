# tests/test_player_sim.py – Beweise fuer die puren Teile der
# Player-Simulation (v2, Titel-Direktwahl per MRL-Fragment).
import struct
import tempfile
import unittest
from pathlib import Path

from ripper_py.core.player_sim import (parse_new_playlists,
                                       parse_selected_playlists,
                                       map_steps_to_order,
                                       read_index_num_titles,
                                       wait_new_playlists)


class TestParseSelectedPlaylists(unittest.TestCase):
    """Nur AUSWAHL-Zeilen zaehlen – der Datei-Scan beim Disc-Oeffnen
    (alle .mpls via file_win32.c) hatte den alten Parser geflutet.
    Testdaten = vollständig synthetischer Log-Auszug."""

    REAL_LOG = (
        "../src/file/file_win32.c:140: Opened WIN32 file "
        "F:\\BDMV\\PLAYLIST\\00055.mpls (00000179be03aaf0)\n"
        "../src/file/file_win32.c:47: Closed WIN32 file\n"
        "../src/file/file_win32.c:140: Opened WIN32 file "
        "F:\\BDMV\\PLAYLIST\\00901.mpls (00000179be03aaf0)\n"
        "../src/libbluray/bdnav/navigation.c:369: main title "
        "(00056.mpls,): prefer \"known\" playlist\n"
        "../src/file/file_win32.c:140: Opened WIN32 file "
        "F:\\BDMV\\PLAYLIST\\00062.mpls (x)\n")

    def test_nur_auswahl_zeile_zaehlt(self):
        self.assertEqual(parse_selected_playlists(self.REAL_LOG), [56])

    def test_datei_scan_allein_liefert_nichts(self):
        scan_only = "\n".join(
            f"../src/file/file_win32.c:140: Opened WIN32 file "
            f"F:\\BDMV\\PLAYLIST\\{n:05d}.mpls (x)" for n in (1, 2, 3))
        self.assertEqual(parse_selected_playlists(scan_only), [])

    def test_reale_bdj_title_selected_zeile_zaehlt(self):
        text = (
            "../src/libbluray/disc/udf_fs.c:79: Opening UDF file "
            "BDMV\\PLAYLIST\\01313.mpls...\n"
            "../src/libbluray/bluray.c:2462: Title 01313.mpls selected\n")
        self.assertEqual(parse_selected_playlists(text), [1313])

    def test_dedupe_und_defensiv(self):
        t = self.REAL_LOG + self.REAL_LOG
        self.assertEqual(parse_selected_playlists(t), [56])
        self.assertEqual(parse_selected_playlists(""), [])
        self.assertEqual(parse_selected_playlists(None), [])


class TestParseNewPlaylists(unittest.TestCase):
    def test_delta_und_dedupe(self):
        t1 = "open 00051.mpls ... again 00051.mpls"
        new, pos = parse_new_playlists(t1, 0)
        self.assertEqual(new, [51])
        t2 = t1 + " menu 00000.mpls then 00062.mpls"
        new2, pos2 = parse_new_playlists(t2, pos)
        self.assertEqual(new2, [0, 62])
        self.assertEqual(pos2, len(t2))

    def test_leer_und_defensiv(self):
        self.assertEqual(parse_new_playlists("", 0), ([], 0))
        self.assertEqual(parse_new_playlists(None, 0), ([], 0))
        new, _ = parse_new_playlists("kein treffer 123.mpls 1234567", 0)
        self.assertEqual(new, [])


class TestMapStepsToOrder(unittest.TestCase):
    def test_titelfolge_ergibt_reihenfolge(self):
        steps = [[0], [62], [51, 900], [], [53]]
        self.assertEqual(map_steps_to_order(steps, [51, 53, 62]), (62, 51, 53))

    def test_wiederholung_wird_ignoriert(self):
        steps = [[62], [62], [51]]
        self.assertEqual(map_steps_to_order(steps, [51, 62]), (62, 51))

    def test_playall_titel_zaehlt_nicht(self):
        # Ein Titel meldet ZWEI Episoden (Play-All) -> mehrdeutig -> skip
        steps = [[62, 51], [53]]
        self.assertIsNone(map_steps_to_order(steps, [51, 53, 62]))

    def test_wachen(self):
        self.assertIsNone(map_steps_to_order([], [1, 2]))
        self.assertIsNone(map_steps_to_order([[1]], [1, 2]))
        self.assertIsNone(map_steps_to_order([[1], [2]], [1]))
        self.assertIsNone(map_steps_to_order(None, None))


class TestReadIndexNumTitles(unittest.TestCase):
    def test_liest_titelzahl(self):
        root = Path(tempfile.mkdtemp())
        bdmv = root / "BDMV"
        bdmv.mkdir(parents=True)
        indexes_start = 40
        table = (b"\x00\x00\x00\x00" + b"\x00" * 12 + b"\x00" * 12
                 + struct.pack(">H", 7) + b"\x00" * (7 * 12))
        head = b"INDX0200" + struct.pack(">I", indexes_start) + b"\x00" * 4
        head += b"\x00" * (indexes_start - len(head))
        (bdmv / "index.bdmv").write_bytes(head + table)
        self.assertEqual(read_index_num_titles(root), 7)

    def test_wachen(self):
        self.assertEqual(read_index_num_titles("/gibt/es/nicht"), 0)
        self.assertEqual(read_index_num_titles(None), 0)
        root = Path(tempfile.mkdtemp())
        (root / "BDMV").mkdir(parents=True)
        (root / "BDMV" / "index.bdmv").write_bytes(b"MUELL")
        self.assertEqual(read_index_num_titles(root), 0)


class TestWaitNewPlaylists(unittest.TestCase):
    def _clockwork(self):
        state = {"t": 0.0}
        def clock():
            return state["t"]
        def sleep(s):
            state["t"] += s
        return state, clock, sleep

    def test_frueher_ausstieg_bei_reaktion(self):
        state, clock, sleep = self._clockwork()
        log = {"txt": ""}
        def read_fn():
            if state["t"] >= 1.0:
                log["txt"] = "open 00062.mpls"
            return log["txt"]
        new, pos = wait_new_playlists(read_fn, 0, min_wait=0.8, max_wait=5.0,
                                      poll=0.3, clock=clock, sleep=sleep)
        self.assertEqual(new, [62])
        self.assertLess(state["t"], 2.0)

    def test_ohne_reaktion_bis_maximum(self):
        state, clock, sleep = self._clockwork()
        new, pos = wait_new_playlists(lambda: "", 0, min_wait=0.5,
                                      max_wait=2.0, poll=0.3,
                                      clock=clock, sleep=sleep)
        self.assertEqual(new, [])
        self.assertGreaterEqual(state["t"], 2.0)

    def test_wirft_nie(self):
        state, clock, sleep = self._clockwork()
        def boom():
            raise RuntimeError("kaputt")
        new, pos = wait_new_playlists(boom, 7, min_wait=0.1, max_wait=0.3,
                                      poll=0.1, clock=clock, sleep=sleep)
        self.assertEqual((new, pos), ([], 7))


if __name__ == "__main__":
    unittest.main(verbosity=1)
