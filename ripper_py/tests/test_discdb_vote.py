# tests/test_discdb_vote.py – Tests fuer TheDiscDb-Matching (reine Logik)
# und das Serien-Muster-Gedaechtnis.
# Aufruf:  python -m unittest ripper_py.tests.test_discdb_vote
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ripper_py.core.discdb import (normalize_name, name_year_from_dirname,
                                   score_series_candidate, parse_mpls_int,
                                   episodes_from_disc, disc_match_score,
                                   order_and_window)
from ripper_py.core import discdb as discdb_mod
from ripper_py.core.order_vote import (derive_pattern, pattern_vote,
                                       series_key, load_series_patterns,
                                       save_series_patterns)

# Vollstaendig synthetische Disc-Struktur fuer sieben gleich lange Folgen.
# mpls 00004..00010 -> S1E1..E7; dazu ein Play-All-Titel und ein Bonusclip.
SYNTHETIC_DISC = {
    "Index": 1, "Name": "Disc 1", "Format": "Blu-ray",
    "Titles": [
        {"SourceFile": "00009.mpls", "Duration": "0:25:00",
         "Item": {"Type": "Episode", "Season": "1", "Episode": "6"}},
        {"SourceFile": "00008.mpls", "Duration": "0:25:00",
         "Item": {"Type": "Episode", "Season": "1", "Episode": "5"}},
        {"SourceFile": "00007.mpls", "Duration": "0:25:00",
         "Item": {"Type": "Episode", "Season": "1", "Episode": "4"}},
        {"SourceFile": "00006.mpls", "Duration": "0:25:00",
         "Item": {"Type": "Episode", "Season": "1", "Episode": "3"}},
        {"SourceFile": "00005.mpls", "Duration": "0:25:00",
         "Item": {"Type": "Episode", "Season": "1", "Episode": "2"}},
        {"SourceFile": "00004.mpls", "Duration": "0:25:00",
         "Item": {"Type": "Episode", "Season": "1", "Episode": "1"}},
        {"SourceFile": "00010.mpls", "Duration": "0:25:00",
         "Item": {"Type": "Episode", "Season": "1", "Episode": "7"}},
        # Play-All + Bonus OHNE Item -> muessen ignoriert werden:
        {"SourceFile": "00003.mpls", "Duration": "2:55:00"},
        {"SourceFile": "00016.m2ts", "Duration": "0:00:10"},
    ],
}
# Synthetische lokale MakeMKV-Sicht (mpls -> Sekunden):
LOCAL_TITLES = {4: 1500, 5: 1500, 6: 1500, 7: 1500,
                8: 1500, 9: 1500, 10: 1500}


class TestDiscDbPure(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_name("Example Series"), "exampleseries")
        self.assertEqual(normalize_name("Über-Serie! (Teil 2)"), "uberserieteil2")
        self.assertEqual(normalize_name(None), "")

    def test_dirname(self):
        self.assertEqual(name_year_from_dirname("Example Series (2024)"),
                         ("Example Series", 2024))
        self.assertEqual(name_year_from_dirname("Sample Show (2020)"),
                         ("Sample Show", 2020))
        self.assertEqual(name_year_from_dirname("OhneJahr"), ("OhneJahr", None))

    def test_series_score(self):
        exact = score_series_candidate(
            "Example Series", "2024", "Example Series (2024)")
        wrong_year = score_series_candidate(
            "Example Series", "2010", "Example Series (2024)")
        other = score_series_candidate(
            "Example Series", "2024", "Sample Show (2020)")
        self.assertGreater(exact, wrong_year)
        self.assertEqual(other, 0.0)

    def test_parse_mpls(self):
        self.assertEqual(parse_mpls_int("00009.mpls"), 9)
        self.assertIsNone(parse_mpls_int("00016.m2ts"))
        self.assertIsNone(parse_mpls_int("foo00009bar.mpls"))
        self.assertIsNone(parse_mpls_int(""))

    def test_episodes_from_disc(self):
        eps = episodes_from_disc(SYNTHETIC_DISC)
        self.assertEqual(len(eps), 7)                      # Play-All/Bonus raus
        self.assertIn((1, 1, 4, 1500), eps)

    def test_match_perfekt(self):
        score, n = disc_match_score(SYNTHETIC_DISC, LOCAL_TITLES)
        self.assertEqual(n, 7)
        self.assertGreaterEqual(score, 0.99)

    def test_match_falsche_disc(self):
        # Voellig andere mpls-Nummern -> kein Match
        score, n = disc_match_score(
            SYNTHETIC_DISC, {800: 1500, 801: 1500})
        self.assertEqual(n, 0)
        self.assertEqual(score, 0.0)

    def test_match_laufzeit_zaehlt(self):
        # Gleiche mpls, aber voellig andere Dauern -> kein Match
        wrong = {m: 900 for m in LOCAL_TITLES}
        score, _ = disc_match_score(SYNTHETIC_DISC, wrong)
        self.assertEqual(score, 0.0)

    def test_order_and_window(self):
        order, mapping, season, ep_min, ep_max = order_and_window(
            SYNTHETIC_DISC)
        self.assertEqual(order, (4, 5, 6, 7, 8, 9, 10))    # E1..E7
        self.assertEqual(mapping[9], (1, 6))
        self.assertEqual((season, ep_min, ep_max), (1, 1, 7))

    def test_wirft_nie(self):
        self.assertEqual(disc_match_score(None, None), (0.0, 0))
        self.assertIsNone(order_and_window({}))
        self.assertEqual(episodes_from_disc(42), [])
        self.assertEqual(disc_match_score("kaputt", object()), (0.0, 0))

    def test_doppelte_remote_zuordnung_wird_verworfen(self):
        bad = {"Titles": [
            SYNTHETIC_DISC["Titles"][0],
            SYNTHETIC_DISC["Titles"][0],
        ]}
        self.assertEqual(disc_match_score(bad, {9: 1500}), (0.0, 0))
        self.assertIsNone(order_and_window(bad))


class TestDiscDbAmbiguity(unittest.TestCase):
    @staticmethod
    def _disc(start_ep, mpls_order):
        return {
            "Name": f"Disc ab E{start_ep}",
            "Titles": [
                {"SourceFile": f"{mpls:05d}.mpls", "Duration": "0:24:00",
                 "Item": {"Type": "Episode", "Season": "1",
                          "Episode": str(start_ep + i)}}
                for i, mpls in enumerate(mpls_order)
            ],
        }

    def _lookup(self, discs):
        urls = {
            discdb_mod.API_BASE + "data/series": [
                {"type": "dir", "name": "Show (2020)", "url": "series-url"}],
            "series-url": [
                {"type": "dir", "name": "Release", "url": "release-url"}],
            "release-url": [
                {"type": "file", "name": f"disc{i:02d}.json",
                 "download_url": f"disc-url-{i}"}
                for i in range(1, len(discs) + 1)],
        }
        urls.update({f"disc-url-{i}": disc
                     for i, disc in enumerate(discs, 1)})

        def fake_http(url, _cache, _ttl, _timeout=15):
            return urls.get(url)

        with (patch.object(discdb_mod, "_http_json", side_effect=fake_http),
              patch.object(discdb_mod, "_load_cache", return_value={}),
              patch.object(discdb_mod, "_save_cache", return_value=None)):
            return discdb_mod.find_disc(
                "Show", "2020", {1: 1440, 2: 1440, 3: 1440, 4: 1440})

    def test_gleichstand_mit_anderem_fenster_liefert_none(self):
        # Beide Discs haben dasselbe mpls+Dauer-Profil und damit Score 1.0,
        # behaupten aber E1-E4 aufsteigend bzw. E5-E8 absteigend. Frueher
        # gewann allein die API-Reihenfolge; jetzt darf keine Stimme entstehen.
        d1 = self._disc(1, (1, 2, 3, 4))
        d2 = self._disc(5, (4, 3, 2, 1))
        self.assertIsNone(self._lookup([d1, d2]))

    def test_identische_gleichstaende_bleiben_zulaessig(self):
        d1 = self._disc(1, (1, 2, 3, 4))
        d2 = self._disc(1, (1, 2, 3, 4))
        result = self._lookup([d1, d2])
        self.assertIsNotNone(result)
        self.assertEqual(result["order"], (1, 2, 3, 4))

    def test_teiltreffer_wird_keine_vollstaendige_stimme(self):
        # Vier unserer Titel gegen einen 5-Episoden-Eintrag ergeben weiterhin
        # den alten Grenz-Score 0.8, aber keine komplette Permutation.
        disc = self._disc(1, (1, 2, 3, 4, 5))
        self.assertIsNone(self._lookup([disc]))


class TestAnimeNamensvarianten(unittest.TestCase):
    """Anime: TheDiscDb-Ordner heissen meist nach dem ENGLISCHEN Titel –
    find_disc bekommt deshalb alle AniList-Varianten und wertet die beste."""

    def test_japanischer_titel_wirft_nie(self):
        # native Titel normalisieren zu "" -> Score 0, kein Crash
        self.assertEqual(normalize_name("架空番組"), "")
        self.assertEqual(
            score_series_candidate(
                "架空番組", "2024", "Example Series (2024)"),
            0.0)

    def test_varianten_max_logik(self):
        # Wie find_disc wertet: beste Variante zaehlt
        names = ["架空番組", "Example Series", "Example Series: Complete"]
        best = max(score_series_candidate(
            n, "2024", "Example Series (2024)")
                   for n in names)
        self.assertGreaterEqual(best, 3.0)   # exakter Treffer + Jahres-Bonus

    def test_romaji_variante(self):
        # Zusammengeschriebene Variante ~ englischer Ordnername.
        s = score_series_candidate(
            "ExampleSaga", "2024", "Example Saga (2024)")
        self.assertGreater(s, 0.0)


class TestSeriesPattern(unittest.TestCase):
    def test_derive(self):
        self.assertEqual(derive_pattern([4, 5, 6, 7]), "aufsteigend")
        self.assertEqual(derive_pattern([10, 9, 8]), "absteigend")
        self.assertIsNone(derive_pattern([5, 4, 6]))        # verwuerfelt
        self.assertIsNone(derive_pattern([4]))              # zu kurz
        self.assertIsNone(derive_pattern(None))

    def test_vote(self):
        self.assertEqual(pattern_vote([802, 800, 801], "aufsteigend"),
                         (800, 801, 802))
        self.assertEqual(pattern_vote([800, 801, 802], "absteigend"),
                         (802, 801, 800))
        self.assertIsNone(pattern_vote([800, 801], "unbekannt"))
        self.assertIsNone(pattern_vote([800], "aufsteigend"))

    def test_key(self):
        self.assertEqual(series_key("Example Series", "01"),
                         series_key("example-series!", "1"))
        self.assertNotEqual(series_key("Example Series", "1"),
                            series_key("Example Series", "2"))

    def test_key_japanisch_kollidiert_nicht(self):
        # Rein japanische Titel -> leerer Schluessel -> wird NICHT gespeichert
        # (sonst teilten sich verschiedene Anime dasselbe Muster)
        self.assertEqual(series_key("架空番組", "1"), "")
        self.assertEqual(series_key("", "1"), "")

    def test_persistenz(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "patterns.json"
            save_series_patterns(p, {"k|s1": {"pattern": "absteigend", "count": 7}})
            d = load_series_patterns(p)
            self.assertEqual(d["k|s1"]["pattern"], "absteigend")
            # kaputte Datei -> leeres Dict, wirft nie
            p.write_text("{kaputt", encoding="utf-8")
            self.assertEqual(load_series_patterns(p), {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
