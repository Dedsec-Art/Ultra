# tests/test_bdj_menu.py – Beweis fuer die BD-J-Menü-Stimme:
# index.bdmv (BD-J-Titel in Menue-Reihenfolge) × BDJO→Playlist.
# Byte-Layout verifiziert gegen libbluray index_parse.c (_parse_bdj_obj:
# 2 bit playback_type + 14 skip + 5 ASCII name + 8 skip; Titeleintrag 12 Byte).
#
# Start:  python -m unittest ripper_py.tests.test_bdj_menu
import struct
import tempfile
import unittest
from pathlib import Path

from ripper_py.core.bdmv_nav import bdj_menu_order


def _title_entry_bdj(bdjo_stem: str) -> bytes:
    """12-Byte-Titeleintrag: object_type=2 (BD-J), name an +6..+10."""
    e = bytearray(12)
    e[0] = 2 << 6                      # object_type=2, access_type=0
    e[6:11] = bdjo_stem.encode("ascii")
    return bytes(e)


def _title_entry_hdmv(mobj_id: int) -> bytes:
    e = bytearray(12)
    e[0] = 1 << 6                      # object_type=1 (HDMV)
    struct.pack_into(">H", e, 6, mobj_id)
    return bytes(e)


def _mk_disc(titles: list, bdjo_files: dict, playlists: list) -> Path:
    """Baut Mini-Disc: index.bdmv mit Titeln, BDJO/-Dateien, PLAYLIST/-Dateien.
    titles: Liste von 12-Byte-Eintraegen; bdjo_files: {stem: [pl_nummern]}"""
    root = Path(tempfile.mkdtemp())
    bdmv = root / "BDMV"
    (bdmv / "BDJO").mkdir(parents=True)
    (bdmv / "PLAYLIST").mkdir(parents=True)
    for pl in playlists:
        (bdmv / "PLAYLIST" / f"{pl:05d}.mpls").write_bytes(b"MPLS0200")
    for stem, pls in bdjo_files.items():
        # read_bdjo_playlists sucht 5-stellige Zahlen, die als .mpls existieren
        body = b"BDJO0200" + b"\x00" * 8
        for pl in pls:
            body += f"\x00{pl:05d}\x00".encode("ascii")
        (bdmv / "BDJO" / f"{stem}.bdjo").write_bytes(body)
    # index.bdmv: Header (INDX0200 + indexes_start@8 + ext@12 ... bis 40),
    # dann Index-Tabelle: len(4) + FirstPlay(12) + TopMenu(12) + num(2) + Titel
    indexes_start = 40
    table = b"\x00\x00\x00\x00" + b"\x00" * 12 + b"\x00" * 12
    table += struct.pack(">H", len(titles)) + b"".join(titles)
    head = b"INDX0200" + struct.pack(">I", indexes_start) + struct.pack(">I", 0)
    head += b"\x00" * (indexes_start - len(head))
    (bdmv / "index.bdmv").write_bytes(head + table)
    return root


class TestBdjMenuOrder(unittest.TestCase):
    def test_verwuerfelte_menue_reihenfolge(self):
        # Menue: Titel1->BDJO 00001->PL 62, Titel2->00002->51, Titel3->00003->53
        root = _mk_disc(
            titles=[_title_entry_bdj("00001"), _title_entry_bdj("00002"),
                    _title_entry_bdj("00003")],
            bdjo_files={"00001": [62], "00002": [51], "00003": [53]},
            playlists=[51, 53, 62])
        self.assertEqual(bdj_menu_order(root, [51, 53, 62]), (62, 51, 53))

    def test_menue_bdjo_ohne_episode_wird_uebersprungen(self):
        # Titel1 = Hauptmenue (BDJO nennt keine Episoden-PL), dann Episoden
        root = _mk_disc(
            titles=[_title_entry_bdj("00000"), _title_entry_bdj("00001"),
                    _title_entry_bdj("00002")],
            bdjo_files={"00000": [900], "00001": [62], "00002": [51]},
            playlists=[51, 62, 900])
        self.assertEqual(bdj_menu_order(root, [51, 62]), (62, 51))

    def test_sammel_bdjo_liefert_none(self):
        # EIN BDJO fuer alle Titel, nennt ALLE Episoden -> keine 1:1-Zuordnung
        root = _mk_disc(
            titles=[_title_entry_bdj("00000"), _title_entry_bdj("00000")],
            bdjo_files={"00000": [51, 62]},
            playlists=[51, 62])
        self.assertIsNone(bdj_menu_order(root, [51, 62]))

    def test_doppelte_zuordnung_liefert_none(self):
        # Zwei Titel -> BDJOs, die auf DIESELBE Episode zeigen -> mehrdeutig
        root = _mk_disc(
            titles=[_title_entry_bdj("00001"), _title_entry_bdj("00002")],
            bdjo_files={"00001": [51], "00002": [51]},
            playlists=[51, 62])
        self.assertIsNone(bdj_menu_order(root, [51, 62]))

    def test_hdmv_titel_zaehlen_nicht(self):
        # Reine HDMV-Disc: keine BD-J-Titel -> None (dafuer gibt es die
        # bestehende HDMV-Menü-Stimme)
        root = _mk_disc(
            titles=[_title_entry_hdmv(0), _title_entry_hdmv(1)],
            bdjo_files={},
            playlists=[51, 62])
        self.assertIsNone(bdj_menu_order(root, [51, 62]))

    def test_gemischt_hdmv_und_bdj(self):
        # HDMV-Trailer-Titel dazwischen stoeren die BD-J-Kette nicht
        root = _mk_disc(
            titles=[_title_entry_hdmv(0), _title_entry_bdj("00001"),
                    _title_entry_bdj("00002")],
            bdjo_files={"00001": [62], "00002": [51]},
            playlists=[51, 62])
        self.assertEqual(bdj_menu_order(root, [51, 62]), (62, 51))

    def test_wachen(self):
        self.assertIsNone(bdj_menu_order(None, [1, 2]))
        self.assertIsNone(bdj_menu_order(tempfile.mkdtemp(), [1, 2]))
        root = _mk_disc(titles=[_title_entry_bdj("00001")],
                        bdjo_files={"00001": [51]}, playlists=[51, 62])
        self.assertIsNone(bdj_menu_order(root, [51, 62]))   # nur 1 BD-J-Titel
        self.assertIsNone(bdj_menu_order(root, [51]))       # < 2 Episoden


if __name__ == "__main__":
    unittest.main(verbosity=1)
