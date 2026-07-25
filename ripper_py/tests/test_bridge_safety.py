"""Adversariale Wachen fuer die Playlist↔MKV-Bruecke."""
import unittest

from ripper_py.core.bridge import join


class TestBridgeBijection(unittest.TestCase):
    def test_duplicate_title_map_revokes_every_join(self):
        titles = [
            {"tid": 1, "out_name": "a.mkv", "seg_map": "511"},
            {"tid": 2, "out_name": "b.mkv", "seg_map": "511"},
        ]
        candidates = [{"playlist": "00501.mpls", "segment_map": "511"}]
        result = join(titles, candidates)
        self.assertEqual(result["joined"], [])
        self.assertEqual(len(result["ambiguous"]), 2)

    def test_duplicate_candidate_playlist_revokes_every_join(self):
        titles = [
            {"tid": 1, "out_name": "a.mkv", "seg_map": "511"},
            {"tid": 2, "out_name": "b.mkv", "seg_map": "512"},
        ]
        candidates = [
            {"playlist": "00501.mpls", "segment_map": "511"},
            {"playlist": "00501.mpls", "segment_map": "512"},
        ]
        result = join(titles, candidates)
        self.assertEqual(result["joined"], [])
        self.assertEqual(len(result["ambiguous"]), 2)

    def test_unique_full_join_still_works(self):
        titles = [
            {"tid": 1, "out_name": "a.mkv", "seg_map": "511"},
            {"tid": 2, "out_name": "b.mkv", "seg_map": "512"},
        ]
        candidates = [
            {"playlist": "00501.mpls", "segment_map": "511"},
            {"playlist": "00502.mpls", "segment_map": "512"},
        ]
        result = join(titles, candidates)
        self.assertEqual(len(result["joined"]), 2)
        self.assertEqual(result["ambiguous"], [])

    def test_malformed_inputs_never_throw_or_partially_join(self):
        for titles in (None, 7, "x", object(), [None], [{"seg_map": object()}]):
            for candidates in (None, 7, "x", object(), [None],
                               [{"segment_map": object()}]):
                result = join(titles, candidates)
                self.assertIsInstance(result, dict)
                self.assertEqual(result["joined"], [])


if __name__ == "__main__":
    unittest.main()
