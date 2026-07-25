# tests/test_sub_fingerprint.py – Episode am Untertitel-Timing erkennen
#
# Pure Logik: SRT-Zeiten parsen, Versatz-Suche + Trefferquote, Anker-
# Entscheidung mit Kontroll-Episode. Kein ffprobe/Netz noetig.
import random
import unittest
from unittest import mock
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ripper_py.core.sub_fingerprint import (parse_srt_times, dedupe_times,
                                            timing_match_score, decide_anchor,
                                            match_episode_order,
                                            _choose_subtitle_stream)
import ripper_py.core.sub_fingerprint as sub_fingerprint


def srt(times):
    """Baut SRT-Text mit Cues an den gegebenen Startsekunden."""
    blocks = []
    for i, t in enumerate(times, 1):
        h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
        blocks.append(f"{i}\n{h:02d}:{m:02d}:{int(s):02d},"
                      f"{int(round((s % 1) * 1000)):03d} --> "
                      f"{h:02d}:{m:02d}:{int(s) + 2:02d},000\nText {i}\n")
    return "\n".join(blocks)


def episode_times(seed, n=200, span=1350.0):
    """Simulierte Dialog-Startzeiten einer 22,5-min-Folge."""
    rng = random.Random(seed)
    ts = sorted(rng.uniform(5, span) for _ in range(n))
    return dedupe_times(ts, 0.3)


class TestParsing(unittest.TestCase):

    def test_parse_srt(self):
        text = srt([1.5, 62.25, 3599.0])
        got = parse_srt_times(text)
        self.assertEqual(len(got), 3)
        self.assertAlmostEqual(got[0], 1.5, places=2)
        self.assertAlmostEqual(got[1], 62.25, places=2)

    def test_parse_wirft_nie(self):
        self.assertEqual(parse_srt_times(None), [])
        self.assertEqual(parse_srt_times("kein srt"), [])

    def test_dedupe(self):
        self.assertEqual(dedupe_times([5.0, 5.1, 5.05, 9.0]), [5.0, 9.0])


class TestSubtitleStreamSelection(unittest.TestCase):

    def test_forced_und_kommentar_werden_nie_gewaehlt(self):
        streams = [
            {"tags": {"language": "deu"},
             "disposition": {"forced": 1, "default": 1}},
            {"tags": {"language": "deu", "title": "Regiekommentar"},
             "disposition": {"forced": 0, "default": 0}},
            {"tags": {"language": "eng"},
             "disposition": {"forced": 0, "default": 1}},
        ]
        self.assertEqual(_choose_subtitle_stream(streams), 2)
        self.assertIsNone(_choose_subtitle_stream(streams, 0))
        self.assertIsNone(_choose_subtitle_stream(streams, 1))
        self.assertEqual(_choose_subtitle_stream(streams, 2), 2)

    def test_kaputte_metadaten_sind_keine_stimme(self):
        self.assertIsNone(_choose_subtitle_stream(None))
        self.assertIsNone(_choose_subtitle_stream([{"tags": []}]))


class TestScore(unittest.TestCase):

    def test_gleiche_folge_mit_versatz(self):
        """Dieselben Cue-Zeiten, global um 7,3 s verschoben + leichtes Zittern
        -> hohe Trefferquote und der Versatz wird gefunden."""
        base = episode_times(1)
        rng = random.Random(2)
        shifted = [t + 7.3 + rng.uniform(-0.3, 0.3) for t in base]
        score, off = timing_match_score(base, shifted)
        self.assertGreater(score, 0.9)
        self.assertAlmostEqual(off, 7.3, delta=0.7)

    def test_andere_folge_niedrig(self):
        a, b = episode_times(1), episode_times(99)
        score, _ = timing_match_score(a, b)
        self.assertLess(score, 0.45)

    def test_mkv_seite_darf_extra_zeiten_haben(self):
        """PGS liefert auch End-/Schild-Pakete – die duerfen nicht schaden."""
        base = episode_times(3)
        mkv = sorted(base + [t + 2.0 for t in base])   # Endzeiten dazu
        score, _ = timing_match_score(base, mkv)
        self.assertGreater(score, 0.8)

    def test_dichte_zufallsspur_kann_referenz_nicht_abdecken(self):
        """Recall allein war hier 1.0: ein Cue pro Sekunde traf jede Referenz.

        Praezision und Dichtewache muessen verhindern, dass beliebige dichte
        Paketzeitpunkte als Episodenbeweis gelten.
        """
        ref = [float(i * 30) for i in range(80)]
        dense = [float(i) for i in range(2400)]
        score, _ = timing_match_score(ref, dense)
        self.assertLess(score, 0.55)
        verdict, anchor_score, _ = decide_anchor(dense, ref, None)
        self.assertEqual(verdict, "unklar")
        self.assertLess(anchor_score, 0.65)

    def test_leichte_zeitbasis_skalierung_bleibt_erkennbar(self):
        """23.976/25-fps-artige Drift darf einen echten Treffer nicht kosten."""
        base = episode_times(17)
        scaled = [t * 1.0427 + 4.2 for t in base]
        score, off = timing_match_score(base, scaled)
        self.assertGreater(score, 0.9)
        self.assertAlmostEqual(off, 4.2, delta=0.8)

    def test_ein_kandidaten_cue_wird_nur_einmal_verbraucht(self):
        # Je zwei Referenz-Cues liegen innerhalb der Toleranz desselben
        # Kandidaten. Ohne 1:1-Verbrauch ergab dieser Fall faelschlich 1.0.
        score, _ = timing_match_score(
            [0.0, 0.3, 10.0, 10.3], [0.15, 10.15],
            tol=0.8, max_offset=1.0, coarse=0.5)
        self.assertLess(score, 0.65)

    def test_wirft_nie(self):
        self.assertEqual(timing_match_score(None, None), (0.0, 0.0))
        self.assertEqual(timing_match_score([1], [1]), (0.0, 0.0))

    def test_ungueltige_suchparameter_brechen_sicher_ab(self):
        ref = [0.0, 10.0, 20.0]
        bad = (
            {"coarse": 0.0},
            {"coarse": float("nan")},
            {"coarse": float("inf")},
            {"coarse": 1e-12},
            {"max_offset": float("inf")},
            {"max_offset": float("nan")},
            {"max_offset": -1.0},
            {"tol": float("inf")},
            {"tol": float("nan")},
            {"tol": 0.0},
        )
        for kwargs in bad:
            with self.subTest(kwargs=kwargs):
                self.assertEqual(
                    timing_match_score(ref, ref, **kwargs), (0.0, 0.0))

    def test_offset_suche_hat_feste_arbeitsgrenze(self):
        ref = episode_times(44, n=500)
        shifted = [t + 12.3 for t in ref]
        original = sub_fingerprint._match_fraction
        with mock.patch.object(sub_fingerprint, "_match_fraction",
                               wraps=original) as matcher:
            score, _ = timing_match_score(ref, shifted)
        self.assertGreater(score, 0.9)
        self.assertLessEqual(matcher.call_count, 80)


class TestDecide(unittest.TestCase):

    def test_bestaetigt_gegen_kontrolle(self):
        ep5, ep6 = episode_times(5), episode_times(6)
        mkv = [t + 3.0 for t in ep5]
        verdict, score, ctrl = decide_anchor(mkv, ep5, ep6)
        self.assertEqual(verdict, "bestaetigt")
        self.assertGreater(score, ctrl)

    def test_widerspruch_wenn_kontrolle_passt(self):
        """Die MKV ist in Wahrheit die KONTROLL-Episode -> widerspruch."""
        ep5, ep6 = episode_times(5), episode_times(6)
        mkv = [t + 3.0 for t in ep6]
        verdict, _s, _c = decide_anchor(mkv, ep5, ep6)
        self.assertEqual(verdict, "widerspruch")

    def test_ohne_kontrolle_wird_nie_bestaetigt(self):
        ep5 = episode_times(5)
        mkv = [t + 1.0 for t in ep5]
        verdict, score, _ = decide_anchor(mkv, ep5, None)
        self.assertEqual(verdict, "unklar")
        self.assertGreaterEqual(score, 0.65)
        # fremde Folge ohne Kontrolle -> unklar, nie faelschlich bestaetigt
        verdict, _s, _c = decide_anchor([t + 1 for t in episode_times(77)],
                                        ep5, None)
        self.assertEqual(verdict, "unklar")

    def test_zu_wenig_cues_ist_unklar(self):
        verdict, _s, _c = decide_anchor([1, 2, 3], [1, 2, 3], None)
        self.assertEqual(verdict, "unklar")

    def test_wirft_nie(self):
        self.assertEqual(decide_anchor(None, None, None)[0], "unklar")


class TestFullOrder(unittest.TestCase):

    def test_vollstaendige_bijektion_korrigiert_reihenfolge(self):
        refs = {4: episode_times(4), 5: episode_times(5),
                6: episode_times(6)}
        # Quellen liegen strukturell 101, 102, 103; inhaltlich sind sie aber
        # E06, E04, E05. Ein globaler Versatz darf je Datei verschieden sein.
        mkv = {
            101: [t + 7.2 for t in refs[6]],
            102: [t - 2.5 for t in refs[4]],
            103: [t + 12.0 for t in refs[5]],
        }
        got = match_episode_order(mkv, refs)
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["order"], (102, 103, 101))
        self.assertGreaterEqual(got["global_margin"], 0.15)

    def test_unvollstaendig_oder_nicht_eindeutig_liefert_nichts(self):
        ep1, ep2, ep3 = (episode_times(21), episode_times(22),
                         episode_times(23))
        self.assertFalse(match_episode_order(
            {1: ep1, 2: ep2}, {7: ep1})["ok"])

        # Zwei Quellen haben denselben Fingerabdruck. Eine Hungarian-Bijektion
        # koennte sie zwar verteilen, aber Zeilen-/Spaltenmargen muessen das
        # als erfundene Identitaet verwerfen.
        ambiguous = match_episode_order(
            {1: ep1, 2: ep1, 3: ep3}, {7: ep1, 8: ep2, 9: ep3})
        self.assertFalse(ambiguous["ok"])
        self.assertIn(ambiguous["reason"],
                      ("zu_kleine_marge", "global_nicht_eindeutig"))

    def test_lueckenhaftes_fenster_und_kurze_spuren_sind_unklar(self):
        ep1, ep2 = episode_times(31), episode_times(32)
        gap = match_episode_order({1: ep1, 2: ep2}, {1: ep1, 3: ep2})
        self.assertFalse(gap["ok"])
        self.assertEqual(gap["reason"], "episodenfenster")
        short = match_episode_order({1: [1, 2], 2: ep2},
                                    {1: ep1, 2: ep2})
        self.assertFalse(short["ok"])
        self.assertEqual(short["reason"], "zu_wenige_datei_cues")

    def test_wirft_nie(self):
        self.assertFalse(match_episode_order(None, None)["ok"])
        self.assertFalse(match_episode_order({True: []}, {1: []})["ok"])

    def test_ids_und_matrixgroesse_werden_strikt_begrenzt(self):
        ep1, ep2 = episode_times(51), episode_times(52)
        self.assertFalse(match_episode_order(
            {1.9: ep1, 2: ep2}, {1: ep1, 2: ep2})["ok"])
        too_many = {i: ep1 for i in range(101)}
        got = match_episode_order(too_many, dict(too_many))
        self.assertFalse(got["ok"])
        self.assertEqual(got["reason"], "umfang")


if __name__ == "__main__":
    unittest.main()
