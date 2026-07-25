"""Fail-closed-Regressionen fuer die Blu-ray-Reihenfolge-Parser."""
import struct
import tempfile
import unittest
from pathlib import Path

from ripper_py.core import bdmv_nav, parser


def _mpls(clips, *, declared=None):
    """Minimale synthetische MPLS mit gueltigen 22-Byte-PlayItems."""
    pls = bytearray(b"\x00" * 6)
    pls += struct.pack(">H", len(clips) if declared is None else declared)
    pls += b"\x00\x00"
    for clip in clips:
        item = bytearray(22)
        item[0:5] = f"{clip:05d}".encode("ascii")
        struct.pack_into(">I", item, 12, 0)
        struct.pack_into(">I", item, 16, 45_000)
        pls += struct.pack(">H", len(item)) + item
    return (b"MPLS0200" + struct.pack(">I", 40) + b"\x00" * 28
            + bytes(pls))


def _disc(playlists):
    root = Path(tempfile.mkdtemp(prefix="bdmv_hardening_"))
    pl_dir = root / "BDMV" / "PLAYLIST"
    pl_dir.mkdir(parents=True)
    for number, clips in playlists.items():
        (pl_dir / f"{number:05d}.mpls").write_bytes(_mpls(clips))
    return root


class TestPlayAllFailClosed(unittest.TestCase):
    def test_playlist_zero_participates_in_playall_order(self):
        root = _disc({0: [100], 1: [101], 900: [101, 100]})
        self.assertEqual(
            bdmv_nav.episode_order_from_playall(root, [0, 1]),
            [1, 0])

    def test_unvollstaendige_abdeckung_liefert_none(self):
        root = _disc({1: [101], 2: [102], 3: [103], 4: [104],
                      900: [101, 102]})
        self.assertIsNone(
            bdmv_nav.episode_order_from_playall(root, [1, 2, 3, 4]))

    def test_geteilter_erstclip_liefert_none(self):
        # Ein gemeinsames Logo/OP kann keine vier Episoden verorten.
        root = _disc({1: [10, 101], 2: [10, 102], 3: [10, 103],
                      900: [10, 103, 10, 101, 10, 102]})
        self.assertIsNone(
            bdmv_nav.episode_order_from_playall(root, [1, 2, 3]))

    def test_vollstaendige_eindeutige_abdeckung(self):
        root = _disc({1: [101], 2: [102], 3: [103],
                      900: [103, 101, 102]})
        self.assertEqual(
            bdmv_nav.episode_order_from_playall(root, [1, 2, 3]),
            [3, 1, 2])

    def test_widersprechende_playall_kandidaten_liefern_none(self):
        root = _disc({1: [101], 2: [102], 3: [103],
                      900: [103, 101, 102], 901: [101, 102, 103]})
        self.assertIsNone(
            bdmv_nav.episode_order_from_playall(root, [1, 2, 3]))


class TestParserAndClipVotesFailClosed(unittest.TestCase):
    def test_abgeschnittene_mpls_liefert_none(self):
        with tempfile.TemporaryDirectory(prefix="mpls_truncated_") as td:
            path = Path(td) / "00001.mpls"
            path.write_bytes(_mpls([101], declared=2))
            self.assertIsNone(bdmv_nav.parse_mpls(path))

    def test_clip_stimme_braucht_jede_episode(self):
        root = _disc({1: [101], 2: [102]})
        self.assertIsNone(bdmv_nav.order_by_clips(root, [1, 2, 3]))
        self.assertIsNone(bdmv_nav.order_by_body_clip(root, [1, 2, 3]))

    def test_doppelte_playlist_ids_sind_keine_permutation(self):
        root = _disc({1: [101], 2: [102], 900: [101, 102]})
        self.assertIsNone(bdmv_nav.episode_order_from_playall(root, [1, 1, 2]))
        self.assertIsNone(bdmv_nav.order_by_clips(root, [1, 1, 2]))

    def test_playlist_zero_counts_as_an_episode_before_playall(self):
        zero = parser.TitleInfo(
            tid=1, mpls_nr=0, has_mpls=True, duration_secs=1000)
        one = parser.TitleInfo(
            tid=2, mpls_nr=1, has_mpls=True, duration_secs=1000)
        playall = parser.TitleInfo(
            tid=3, mpls_nr=2, has_mpls=True, duration_secs=3000)
        bonus = parser.TitleInfo(
            tid=4, mpls_nr=3, has_mpls=True, duration_secs=1000)

        result = parser._drop_after_playall(
            [zero, one, bonus], [zero, one, playall, bonus], 1000)

        self.assertEqual(result, [zero, one])


if __name__ == "__main__":
    unittest.main(verbosity=2)
