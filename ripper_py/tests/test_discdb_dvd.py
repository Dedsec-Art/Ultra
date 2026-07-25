# tests/test_discdb_dvd.py – TheDiscDb-Abgleich fuer DVDs (Dauer-basiert)
#
# DVDs haben keine mpls-Playlists; der Match laeuft rein ueber die Episoden-
# Laufzeiten (streng bijektiv, Elimination). Reine Logik, kein Netz.
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ripper_py.core.discdb import (episodes_from_disc_any,
                                   match_episodes_by_durations,
                                   disc_match_score_durs,
                                   order_and_window_durs)


def _disc(rows):
    """rows: [(season, episode, 'H:MM:SS', source)] -> discNN.json-Struktur."""
    return {"Titles": [
        {"SourceFile": src, "Duration": dur,
         "Item": {"Type": "Episode", "Season": str(s), "Episode": str(e)}}
        for s, e, dur, src in rows]}


DISC = _disc([(1, 5, "0:23:41", "title_t02"),     # DVD-Quellnamen, keine .mpls
              (1, 6, "0:22:58", "title_t00"),
              (1, 7, "0:24:19", "title_t01")])


class TestEpisodesAny(unittest.TestCase):

    def test_liest_auch_ohne_mpls(self):
        eps = episodes_from_disc_any(DISC)
        self.assertEqual([(s, e) for s, e, _d in eps], [(1, 5), (1, 6), (1, 7)])
        self.assertEqual(eps[0][2], 23 * 60 + 41)

    def test_ignoriert_extras_und_ohne_dauer(self):
        d = _disc([(1, 1, "0:20:00", "a")])
        d["Titles"].append({"SourceFile": "b", "Duration": "0:05:00",
                            "Item": {"Type": "Extra"}})
        d["Titles"].append({"SourceFile": "c",
                            "Item": {"Type": "Episode", "Season": "1",
                                     "Episode": "2"}})
        self.assertEqual(len(episodes_from_disc_any(d)), 1)

    def test_wirft_nie(self):
        self.assertEqual(episodes_from_disc_any(None), [])
        self.assertEqual(episodes_from_disc_any({"Titles": "kaputt"}), [])


class TestDurationMatch(unittest.TestCase):

    # unsere gescannten DVD-Titel: tid -> Sekunden
    OURS = {2: 23 * 60 + 41, 0: 22 * 60 + 58, 1: 24 * 60 + 19}

    def test_eindeutige_zuordnung(self):
        mapping, n = match_episodes_by_durations(DISC, self.OURS)
        self.assertEqual(n, 3)
        self.assertEqual(mapping[2], (1, 5))
        self.assertEqual(mapping[0], (1, 6))
        self.assertEqual(mapping[1], (1, 7))

    def test_toleranz(self):
        ours = {k: v + 2 for k, v in self.OURS.items()}    # ±3 s erlaubt
        mapping, n = match_episodes_by_durations(DISC, ours)
        self.assertEqual(n, 3)

    def test_mehrdeutig_bricht_ab(self):
        """Zwei gleich lange Folgen -> ehrlich None statt raten."""
        disc = _disc([(1, 1, "0:22:00", "a"), (1, 2, "0:22:00", "b")])
        mapping, _n = match_episodes_by_durations(disc, {0: 1320, 1: 1320})
        self.assertIsNone(mapping)

    def test_fremde_episoden_matchen_nicht(self):
        """Eintraege ohne Dauer-Treffer bleiben einfach unzugeordnet."""
        disc = _disc([(1, 1, "0:22:00", "a"), (1, 2, "0:30:00", "b"),
                      (1, 3, "1:30:00", "c")])
        mapping, n = match_episodes_by_durations(disc, {0: 1320, 1: 1800})
        self.assertEqual(n, 2)
        self.assertEqual(set(mapping), {0, 1})

    def test_score(self):
        score, n = disc_match_score_durs(DISC, self.OURS)
        self.assertEqual(n, 3)
        self.assertAlmostEqual(score, 1.0)
        score, n = disc_match_score_durs(DISC, {9: 100, 8: 200})
        self.assertEqual(score, 0.0)

    def test_order_and_window(self):
        oaw = order_and_window_durs(DISC, self.OURS)
        self.assertIsNotNone(oaw)
        order, mapping, season, ep_min, ep_max = oaw
        self.assertEqual(order, (2, 0, 1))                 # E5, E6, E7
        self.assertEqual((season, ep_min, ep_max), (1, 5, 7))

    def test_wirft_nie(self):
        self.assertEqual(match_episodes_by_durations(None, None), (None, 0))
        self.assertIsNone(order_and_window_durs({}, {}))
        self.assertEqual(disc_match_score_durs(None, {"x": "y"}), (0.0, 0))


if __name__ == "__main__":
    unittest.main()
