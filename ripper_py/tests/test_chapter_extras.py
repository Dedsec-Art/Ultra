#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests fuer den Kapitelzahl-Extra-Filter (parser.chapter_outlier_tids).

Echte Folgen einer Serie haben nahezu identische Kapitelzahl; Extras/Play-All
weichen klar ab. Verifiziert am ECHTEN PoI-Muster (6 Folgen 7-8 Kapitel + ein
35-Kapitel-Titel)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ripper_py.core.parser import chapter_outlier_tids, TitleInfo


def _t(tid, chapters, dur=2640):
    return TitleInfo(tid=tid, chapters=chapters, duration_secs=dur)


class TestChapterOutliers(unittest.TestCase):

    def test_poi_muster(self):
        """PoI Disc1: 6 Folgen (7-8 Kap.) + ein 35-Kapitel-Titel -> der fliegt."""
        titles = [_t(0, 8), _t(1, 8), _t(2, 8), _t(3, 8), _t(4, 7),
                  _t(5, 8), _t(6, 35)]
        self.assertEqual(chapter_outlier_tids(titles), [6])

    def test_wenig_kapitel_featurette(self):
        """Featurette mit 2 Kapiteln zwischen 8-Kapitel-Folgen (der wertvolle
        Fall: laufzeitmaessig wie eine Folge, aber andere Struktur)."""
        titles = [_t(0, 8), _t(1, 8), _t(2, 8), _t(3, 8), _t(9, 2)]
        self.assertEqual(chapter_outlier_tids(titles), [9])

    def test_kein_ausreisser_kein_eingriff(self):
        """Alle Folgen 7-9 Kapitel -> nichts aussortieren (kein Ausreisser)."""
        titles = [_t(0, 8), _t(1, 7), _t(2, 9), _t(3, 8), _t(4, 8)]
        self.assertEqual(chapter_outlier_tids(titles), [])

    def test_streng_genug_folgen_bleiben(self):
        """Wenn nach dem Aussortieren < min_keep bleiben -> Finger weg."""
        titles = [_t(0, 8), _t(1, 8), _t(2, 2), _t(3, 2)]  # 2:2 kein klarer Cluster
        self.assertEqual(chapter_outlier_tids(titles), [])

    def test_ohne_kapitel_leer(self):
        titles = [_t(0, 0), _t(1, 0), _t(2, 0)]
        self.assertEqual(chapter_outlier_tids(titles), [])

    def test_wirft_nie(self):
        self.assertEqual(chapter_outlier_tids(None), [])
        self.assertEqual(chapter_outlier_tids([]), [])


if __name__ == "__main__":
    unittest.main()
