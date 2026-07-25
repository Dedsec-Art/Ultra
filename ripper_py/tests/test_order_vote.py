# tests/test_order_vote.py – Tests fuer den gewichteten Rang-Konsens in Ultra.
# Aufruf:  python tests/test_order_vote.py   (aus dem ripper_py-Ordner)
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ripper_py.core.order_vote import (kendall, mean_kendall, borda,
                                       kemeny_consensus,
                                       runtime_method, decide_order,
                                       playall_duration_order,
                                       chapter_fingerprint_order,
                                       content_order,
                                       position_agreement, uncertain_positions,
                                       record_feedback, adaptive_weights,
                                       DEFAULT_WEIGHTS,
                                       BLURAY_CORE_SOURCES, SPECIAL_SOURCES,
                                       EVIDENCE_FAMILIES)


A = (1, 2, 3, 4)          # Referenz-Reihenfolge
B = (1, 2, 4, 3)          # ein Nachbar-Tausch
R = (4, 3, 2, 1)          # exakt umgekehrt


class TestKendall(unittest.TestCase):
    def test_identisch(self):
        self.assertEqual(kendall(A, A), 1.0)

    def test_umgekehrt(self):
        self.assertEqual(kendall(A, R), 0.0)

    def test_ein_tausch(self):
        # 6 Paare, 1 verdreht -> 5/6
        self.assertAlmostEqual(kendall(A, B), 5 / 6)

    def test_nicht_vergleichbar(self):
        self.assertEqual(kendall(A, (1, 2, 3)), 0.0)
        self.assertEqual(kendall(A, (1, 2, 3, 5)), 0.0)
        self.assertEqual(kendall((1,), (1,)), 0.0)

    def test_mean(self):
        self.assertAlmostEqual(mean_kendall({"Play-All": A, "Menü": A}), 1.0)
        self.assertAlmostEqual(mean_kendall({"Play-All": A, "Menü": B}), 5 / 6)
        self.assertEqual(mean_kendall({}), 0.0)
        self.assertEqual(mean_kendall({"Play-All": A}), 1.0)


class TestBorda(unittest.TestCase):
    def test_einstimmig(self):
        self.assertEqual(borda({"Play-All": A, "Menü": A}), A)

    def test_gewichte_entscheiden(self):
        # Play-All (1.5) + Menü (1.2) gegen Clip (0.6): schwere Seite gewinnt
        out = borda({"Play-All": A, "Menü": A, "Clip": R})
        self.assertEqual(out, A)

    def test_keine_permutation(self):
        self.assertIsNone(borda({"Play-All": (1, 2), "Menü": (1, 3)}))
        self.assertIsNone(borda({}))

    def test_deterministisch(self):
        o1 = borda({"Menü": A, "Clip": R})
        o2 = borda({"Menü": A, "Clip": R})
        self.assertEqual(o1, o2)


class TestKemeny(unittest.TestCase):
    def test_eindeutiges_optimum(self):
        out = kemeny_consensus({"Play-All": A, "Menü": A,
                                "Laufzeit": B})
        self.assertTrue(out["ok"])
        self.assertTrue(out["unique"])
        self.assertEqual(out["order"], A)

    def test_condorcet_zyklus_bleibt_uneindeutig(self):
        # Drei gleich gewichtete, zyklische Familien: 1>2>3, 2>3>1, 3>1>2.
        out = kemeny_consensus(
            {"Menü": (1, 2, 3), "Laufzeit": (2, 3, 1),
             "Muster": (3, 1, 2)},
            weights={"Menü": 1.0, "Laufzeit": 1.0, "Muster": 1.0})
        self.assertTrue(out["ok"])
        self.assertFalse(out["unique"])
        self.assertEqual(out["reason"], "mehrere_optima")

    def test_zu_gross_und_kaputt_fail_closed(self):
        long_a = tuple(range(13))
        self.assertFalse(kemeny_consensus(
            {"Menü": long_a, "Laufzeit": long_a})["ok"])
        for malformed in (None, 7, {"Menü": (1, 1)}):
            self.assertFalse(kemeny_consensus(malformed)["ok"])


class TestRuntimeMethod(unittest.TestCase):
    def test_klare_laufzeiten(self):
        # Episoden: E1=20min, E2=30min, E3=40min; Playlists in wirrer Nummerierung
        durs = {800: 2405, 801: 1195, 802: 1805}     # ~40, ~20, ~30 min
        rts  = {1: 1200, 2: 1800, 3: 2400}
        self.assertEqual(runtime_method(durs, rts, 1), (801, 802, 800))

    def test_start_ep_fenster(self):
        durs = {10: 1195, 11: 1805}
        rts  = {3: 1200, 4: 1800}
        self.assertEqual(runtime_method(durs, rts, 3), (10, 11))

    def test_zu_aehnlich(self):
        # Alle Folgen ~24 min -> keine verlaessliche Aussage
        durs = {1: 1440, 2: 1445, 3: 1450}
        rts  = {1: 1440, 2: 1450, 3: 1460}
        self.assertIsNone(runtime_method(durs, rts, 1))

    def test_fenster_unvollstaendig(self):
        durs = {1: 1200, 2: 1800}
        rts  = {1: 1200}                              # E2 fehlt
        self.assertIsNone(runtime_method(durs, rts, 1))

    def test_schlechter_fit(self):
        # Titel passen zu KEINER Episodenlaufzeit (z.B. Extras statt Folgen)
        durs = {1: 300, 2: 500}
        rts  = {1: 1200, 2: 1800}
        self.assertIsNone(runtime_method(durs, rts, 1))

    def test_identische_playlist_laufzeiten_sind_global_mehrdeutig(self):
        # Jede Playlist passt gleich gut zu beiden klar verschiedenen Folgen.
        # Hungarian liefert zwar irgendeine Bijektion, aber kein Identitaetsbeweis.
        self.assertIsNone(runtime_method(
            {10: 1500, 11: 1500}, {1: 1200, 2: 1800}, 1))

    def test_identische_referenzlaufzeiten_bleiben_none_auch_ohne_mindestabstand(self):
        self.assertIsNone(runtime_method(
            {10: 1190, 11: 1210}, {1: 1200, 2: 1200}, 1, min_gap=0))

    def test_wirft_nie(self):
        self.assertIsNone(runtime_method(None, None, "x"))
        self.assertIsNone(runtime_method({}, {}, 1))
        self.assertIsNone(runtime_method({1: 100}, {1: 100}, 1))  # n < 2


class TestPlayallDurationOrder(unittest.TestCase):
    def test_klare_zuordnung(self):
        # Play-All spielt B(1500) -> A(1200) -> C(1800); Items je Folge geteilt.
        items = [700, 800,   600, 600,   900, 900]
        eps   = {10: 1200, 11: 1500, 12: 1800}
        self.assertEqual(playall_duration_order(items, eps), (11, 10, 12))

    def test_rundungs_toleranz(self):
        items = [702, 799,  598, 601]          # ±2 s Rundung
        eps   = {20: 1500, 21: 1200}
        self.assertEqual(playall_duration_order(items, eps), (20, 21))

    def test_gleich_lange_folgen_mehrdeutig(self):
        items = [1435, 1435]
        eps   = {1: 1435, 2: 1435}             # Anime: identische Laengen
        self.assertIsNone(playall_duration_order(items, eps))

    def test_preroll_macht_unzuverlaessig(self):
        # 30-s-Logo vor der ersten Folge -> Zwischensummen passen nie -> None
        items = [30, 600, 600, 700, 800]
        eps   = {10: 1200, 11: 1500}
        self.assertIsNone(playall_duration_order(items, eps))

    def test_summen_mismatch(self):
        # Play-All deutlich laenger als Episodensumme (Extras enthalten)
        items = [1200, 1500, 2000]
        eps   = {10: 1200, 11: 1500}
        self.assertIsNone(playall_duration_order(items, eps))

    def test_mehrere_vollstaendige_partitionen_sind_none(self):
        # Sowohl 100|200 als auch 200|100 sind vollstaendig und exakt passend.
        self.assertIsNone(playall_duration_order(
            [100, 100, 100], {10: 100, 20: 200}))

    def test_wirft_nie(self):
        self.assertIsNone(playall_duration_order(None, None))
        self.assertIsNone(playall_duration_order([], {}))
        self.assertIsNone(playall_duration_order([100], {1: 100}))


class TestDecideOrder(unittest.TestCase):
    def test_leer_und_einzeln(self):
        self.assertEqual(decide_order({})["confidence"], "ungeprueft")
        r = decide_order({"Menü": A})
        self.assertEqual(r["confidence"], "ungeprueft")
        self.assertEqual(r["agree"], ["Menü"])
        self.assertEqual(r["suggestion"], A)

    def test_einstimmig_bestaetigt(self):
        r = decide_order({"Play-All": A, "Menü": A, "Clip": A}, current=A)
        self.assertEqual(r["confidence"], "bestaetigt")
        self.assertEqual(r["best_order"], A)
        self.assertTrue(r["matches_current"])

    def test_patt_durch_gewichte_geloest(self):
        # Das Stimmgewicht liefert A als Kandidaten, aber Play-All ist pivotal:
        # Ohne diese Familie kippt die Restentscheidung. Daher nicht bestaetigt.
        r = decide_order({"Play-All": A, "Menü": A,
                          "Clip": R, "Laufzeit": R})
        self.assertEqual(r["confidence"], "wahrscheinlich")
        self.assertEqual(r["best_order"], A)
        self.assertIn("Play-All", r["agree"])
        self.assertFalse(r["family_stable"])

    def test_starke_stimme_plus_schwache_hypothese_bestaetigt_nicht(self):
        for weak in ("Clip", "Muster", "Datei-Zeit"):
            with self.subTest(weak=weak):
                r = decide_order({"Dialog": A, weak: A})
                self.assertEqual(r["confidence"], "wahrscheinlich")
                self.assertFalse(r["family_stable"])

    def test_fast_einig_wahrscheinlich(self):
        # Kein exaktes Mehrheits-Paar, aber hohe Kern-Einigkeit -> Rang-Konsens
        r = decide_order({"Menü": A, "Laufzeit": B})
        self.assertEqual(r["confidence"], "wahrscheinlich")
        self.assertEqual(r["best_order"], A)   # Menü (1.2) wiegt mehr als Laufzeit (1.0)

    def test_widerspruch_unsicher(self):
        r = decide_order({"Menü": A, "Laufzeit": R})
        self.assertEqual(r["confidence"], "unsicher")
        self.assertIsNone(r["best_order"])
        self.assertIsNotNone(r["suggestion"])  # Kandidat wird trotzdem angeboten

    def test_schwere_einzelstimme_bestaetigt_nicht(self):
        # bdpl allein gegen Clip: keine ZWEI einigen Methoden -> nie 'bestaetigt'
        r = decide_order({"bdpl": A, "Clip": R})
        self.assertNotEqual(r["confidence"], "bestaetigt")

    def test_discdb_dominiert_heuristiken(self):
        # Menschlich geprueftes Mapping vs. Clip-Vermutung -> 'wahrscheinlich'
        # mit der DiscDB-Reihenfolge (statt 'unsicher')
        r = decide_order({"DiscDB": A, "Clip": R})
        self.assertEqual(r["confidence"], "wahrscheinlich")
        self.assertEqual(r["best_order"], A)
        self.assertEqual(r["agree"], ["DiscDB"])

    def test_instabile_mehrheit_ueberstimmt_discdb_nicht_bestaetigt(self):
        # Play-All+Menü gewinnen zwar gewichtet gegen DiscDB. Entfernt man
        # eine ihrer Familien, ist die Ordnung aber nicht stabil genug fuer
        # 'bestaetigt' (evtl. falsches Release gematcht).
        r = decide_order({"Play-All": R, "Menü": R, "DiscDB": A})
        self.assertEqual(r["confidence"], "wahrscheinlich")
        self.assertEqual(r["best_order"], R)

    def test_kompatible_felder(self):
        r = decide_order({"Play-All": A, "Menü": A}, current=B)
        for key in ("confidence", "best_order", "agree", "matches_current",
                    "n_methods", "kendall", "weight_share", "suggestion",
                    "n_families", "family_stable", "rank_stable",
                    "kemeny_order"):
            self.assertIn(key, r)
        self.assertFalse(r["matches_current"])

    def test_kaputte_stimmen_werden_nicht_bestaetigt(self):
        # Duplikate sind keine Permutation und duerfen auch bei zwei
        # uebereinstimmenden Quellen nie zu einer Entscheidung werden.
        r = decide_order({"Play-All": (1, 1, 2), "Menü": (1, 1, 2)})
        self.assertEqual(r["confidence"], "ungeprueft")
        self.assertIsNone(r["best_order"])
        self.assertEqual(r["n_methods"], 0)

    def test_beliebig_malformed_wirft_nie(self):
        for methods in (42, "kaputt", [1, 2], object(), {"Clip": 7},
                        {"Clip": (True, 1)}, {"Clip": (-1, 2)}):
            r = decide_order(methods)
            self.assertIsInstance(r, dict)
            self.assertEqual(r["confidence"], "ungeprueft")
            self.assertIsNone(r["best_order"])

    def test_konkurrierende_id_mengen_fail_closed(self):
        r = decide_order({"Play-All": (1, 2, 3), "Menü": (1, 2, 4)})
        self.assertEqual(r["confidence"], "ungeprueft")
        self.assertEqual(r["n_methods"], 0)


class TestStarkeStimmeRegel(unittest.TestCase):
    """Starke disc-eigene Quellen duerfen nicht von blossen Vermutungen auf
    'unsicher' gedrueckt werden – und gelten allein als 'wahrscheinlich'."""
    A = (62, 51, 53); R = (51, 53, 62)

    def test_marken_dominiert_clip(self):
        r = decide_order({"Marken": self.A, "Clip": self.R})
        self.assertEqual(r["confidence"], "wahrscheinlich")
        self.assertEqual(r["best_order"], self.A)
        self.assertEqual(r["agree"], ["Marken"])

    def test_laufzeit_widerspruch_bleibt_unsicher(self):
        # Laufzeit (1.0) ist KEIN schwacher Widerspruch -> ehrlich unsicher
        r = decide_order({"Marken": self.A, "Laufzeit": self.R})
        self.assertEqual(r["confidence"], "unsicher")

    def test_starke_einzelstimme_wahrscheinlich(self):
        r = decide_order({"Play-All": self.A})
        self.assertEqual(r["confidence"], "wahrscheinlich")
        self.assertEqual(r["best_order"], self.A)

    def test_schwache_einzelstimme_ungeprueft(self):
        r = decide_order({"Clip": self.A})
        self.assertEqual(r["confidence"], "ungeprueft")
        self.assertIsNone(r["best_order"])

    def test_zwei_starke_einig_plus_schwache_gegner(self):
        r = decide_order({"Play-All": self.A, "Kapitel": self.A,
                          "Muster": self.R, "Clip": self.R})
        # Play-All und Kapitel stammen aus derselben Play-All-Strukturfamilie.
        self.assertEqual(r["confidence"], "wahrscheinlich")
        self.assertEqual(r["best_order"], self.A)


class TestChapterFingerprint(unittest.TestCase):
    """„Marken"-Stimme: identifiziert Folgen ueber ihre Kapitel-Abstaende in
    der Play-All – auch wenn ALLE Folgen exakt gleich lang sind (Anime)."""
    EP_A = [0, 92, 1310]     # Deltas [92, 1218]
    EP_B = [0, 85, 1295]     # Deltas [85, 1210]
    EP_C = [0, 100, 1330]    # Deltas [100, 1230]
    # Play-All spielt B -> A -> C, alle Folgen 1440 s lang:
    PA = [0, 85, 1295,   1440, 1532, 2750,   2880, 2980, 4210]

    def test_gleich_lange_folgen(self):
        order = chapter_fingerprint_order(
            self.PA, {10: self.EP_A, 11: self.EP_B, 12: self.EP_C})
        self.assertEqual(order, (11, 10, 12))

    def test_identische_muster_mehrdeutig(self):
        self.assertIsNone(chapter_fingerprint_order(
            self.PA, {10: self.EP_A, 11: self.EP_A}))

    def test_wachen(self):
        self.assertIsNone(chapter_fingerprint_order([0, 100],
                                                    {1: self.EP_A, 2: self.EP_B}))
        self.assertIsNone(chapter_fingerprint_order(None, None))
        # Folge ohne mind. 2 Marken faellt raus -> < 2 Folgen -> None
        self.assertIsNone(chapter_fingerprint_order(
            self.PA, {10: [0], 11: self.EP_B}))

    def test_toleranz(self):
        pa_jitter = [t + (0.4 if i % 2 else 0.0) for i, t in enumerate(self.PA)]
        order = chapter_fingerprint_order(
            pa_jitter, {10: self.EP_A, 11: self.EP_B, 12: self.EP_C})
        self.assertEqual(order, (11, 10, 12))


class TestPositionDiagnose(unittest.TestCase):
    def test_nur_teil_strittig(self):
        methods = {"Play-All": (1, 2, 3, 4),
                   "Menü": (1, 2, 4, 3),
                   "Laufzeit": (1, 2, 3, 4)}
        shares = [round(s, 2) for s, _m in position_agreement(methods)]
        self.assertEqual(shares, [1.0, 1.0, 0.67, 0.67])
        self.assertEqual(uncertain_positions(methods), [3, 4])

    def test_einstimmig(self):
        methods = {"Play-All": (1, 2), "Menü": (1, 2)}
        self.assertEqual(uncertain_positions(methods), [])

    def test_defensiv(self):
        self.assertEqual(position_agreement({}), [])
        self.assertEqual(uncertain_positions(None), [])


class TestLernGewichte(unittest.TestCase):
    def test_bonus_und_malus(self):
        store = {}
        for _ in range(4):
            store = record_feedback(store,
                                    {"Clip": (2, 1, 3), "Menü": (1, 2, 3)},
                                    (1, 2, 3))
        self.assertEqual(store["Clip"]["miss"], 4)
        self.assertEqual(store["Menü"]["hit"], 4)
        w = adaptive_weights(store)
        self.assertLess(w["Clip"], DEFAULT_WEIGHTS["Clip"])
        self.assertGreater(w["Menü"], DEFAULT_WEIGHTS["Menü"])

    def test_unter_min_votes_unveraendert(self):
        w = adaptive_weights(record_feedback({}, {"Clip": (2, 1)}, (1, 2)))
        self.assertEqual(w["Clip"], DEFAULT_WEIGHTS["Clip"])

    def test_fremde_menge_zaehlt_nicht(self):
        self.assertEqual(record_feedback({}, {"Menü": (7, 8, 9)}, (1, 2, 3)), {})

    def test_klemmen(self):
        store = {"Clip": {"hit": 100, "miss": 0},
                 "DiscDB": {"hit": 0, "miss": 100}}
        w = adaptive_weights(store)
        self.assertLessEqual(w["Clip"], 2.2)
        self.assertGreaterEqual(w["DiscDB"], 0.4)

    def test_wirft_nie(self):
        self.assertEqual(record_feedback(None, None, None), {})
        self.assertEqual(adaptive_weights(None), adaptive_weights({}))

    def test_freie_angelernte_quelle_wird_verworfen(self):
        w = adaptive_weights({"MeineSuperQuelle": {"hit": 100, "miss": 0}})
        self.assertNotIn("MeineSuperQuelle", w)
        self.assertEqual(record_feedback(
            {"MeineSuperQuelle": {"hit": 100, "miss": 0}},
            {"MeineSuperQuelle": (1, 2)}, (1, 2)), {})


class TestKanonischeQuellen(unittest.TestCase):
    def test_exakt_13_bluray_kernstimmen_plus_verifizierte_sonderquellen(self):
        self.assertEqual(len(BLURAY_CORE_SOURCES), 13)
        self.assertEqual(set(DEFAULT_WEIGHTS),
                         set(BLURAY_CORE_SOURCES) | set(SPECIAL_SOURCES))

    def test_case_alias_zaehlt_nicht_als_zweite_stimme(self):
        order = (10, 20, 30)
        result = decide_order({"Clip": order, "clip": order})
        self.assertEqual(result["n_methods"], 1)
        self.assertEqual(result["confidence"], "ungeprueft")

    def test_widersprechende_aliasvarianten_verwerfen_die_quelle(self):
        result = decide_order({"Clip": (10, 20, 30),
                               " clip ": (30, 20, 10)})
        self.assertEqual(result["n_methods"], 0)
        self.assertEqual(result["confidence"], "ungeprueft")

    def test_beliebige_quellen_koennen_keinen_konsens_erfinden(self):
        order = (10, 20, 30)
        result = decide_order({"Foo": order, "Bar": order})
        self.assertEqual(result["n_methods"], 0)
        self.assertIsNone(result["best_order"])

    def test_bekannte_altschreibweise_wird_kanonisch_gefaltet(self):
        result = decide_order({"Menue": (10, 20), "MENÜ": (10, 20)})
        self.assertEqual(result["n_methods"], 1)
        self.assertEqual(result["agree"], ["Menü"])


class TestEvidenzfamilienUndStabilitaet(unittest.TestCase):
    A = (10, 20, 30, 40)
    R = (40, 30, 20, 10)

    def test_jede_kanonische_quelle_hat_genau_eine_familie(self):
        expected = set(BLURAY_CORE_SOURCES) | set(SPECIAL_SOURCES)
        self.assertEqual(set(EVIDENCE_FAMILIES), expected)
        self.assertTrue(all(isinstance(v, str) and v
                            for v in EVIDENCE_FAMILIES.values()))

    def test_drei_korrelierte_playall_stimmen_bestaetigen_nicht(self):
        res = decide_order({"Play-All": self.A, "Marken": self.A,
                            "Kapitel": self.A})
        self.assertEqual(res["n_methods"], 3)
        self.assertEqual(res["n_families"], 1)
        self.assertEqual(res["confidence"], "wahrscheinlich")
        self.assertEqual(res["best_order"], self.A)
        self.assertFalse(res["family_stable"])

    def test_schwache_zweite_familie_bestaetigt_nicht_allein(self):
        res = decide_order({"Play-All": self.A, "Marken": self.A,
                            "Kapitel": self.A, "Menü": self.A})
        self.assertEqual(res["n_families"], 2)
        # Nach Entfernen der Play-All-Familie bleibt nur die Menue-Heuristik
        # (Gewicht 1.2). Sie darf die LOO-Wache nicht alleine tragen.
        self.assertEqual(res["confidence"], "wahrscheinlich")
        self.assertFalse(res["family_stable"])

    def test_korrelierte_stimmen_koennen_keine_mehrheit_aufblaehen(self):
        # Die drei A-Stimmen zaehlen zusammen hoechstens wie die staerkste
        # Play-All-Quelle (1.5). Dialog+Menü fuer R wiegen unabhaengig 2.9.
        res = decide_order({"Play-All": self.A, "Marken": self.A,
                            "Kapitel": self.A, "Dialog": self.R,
                            "Menü": self.R})
        self.assertEqual(res["best_order"], self.R)
        # R ist jedoch beim Entfernen von Dialog oder Menü pivotal.
        self.assertEqual(res["confidence"], "wahrscheinlich")
        self.assertFalse(res["family_stable"])

    def test_leave_one_family_out_stabile_redundanz_bestaetigt(self):
        res = decide_order({"Play-All": self.A, "Menü": self.A,
                            "Dialog": self.A, "Clip": self.R})
        self.assertEqual(res["confidence"], "bestaetigt")
        self.assertEqual(res["best_order"], self.A)
        self.assertTrue(res["family_stable"])

    def test_pivotale_exakt_mehrheit_wird_abgestuft(self):
        res = decide_order({"Play-All": self.A, "Menü": self.A,
                            "Dialog": self.R})
        self.assertEqual(res["best_order"], self.A)
        self.assertEqual(res["confidence"], "wahrscheinlich")
        self.assertFalse(res["family_stable"])

    def test_unsichere_borda_suggestion_ist_keine_loo_stabilitaet(self):
        res = decide_order({"DiscDB": self.A, "Dialog": self.A,
                            "Warner-Menü": self.R})
        self.assertEqual(res["best_order"], self.A)
        self.assertEqual(res["confidence"], "wahrscheinlich")
        self.assertFalse(res["family_stable"])

    def test_interner_familienwiderspruch_bestaetigt_nie(self):
        res = decide_order({"Play-All": self.A, "Marken": self.R,
                            "Kapitel": self.A})
        self.assertNotEqual(res["confidence"], "bestaetigt")
        self.assertEqual(res["n_families"], 1)

    def test_mehr_parser_aendern_familienkonsens_nicht(self):
        weights = {"Play-All": 1.5, "Marken": 1.4, "Kapitel": 1.3,
                   "Dialog": 1.5}
        single = decide_order({"Play-All": self.A, "Dialog": self.R},
                              weights=weights)
        repeated = decide_order({"Play-All": self.A, "Marken": self.A,
                                 "Kapitel": self.A, "Dialog": self.R},
                                weights=weights)
        for field in ("confidence", "best_order", "suggestion", "kendall",
                      "weight_share", "n_families", "family_stable"):
            self.assertEqual(repeated[field], single[field], field)


class TestKorrelationsRegel(unittest.TestCase):
    """Clip+bdpl sind sich nur einig, weil beide nach Playlist-
    Nummer sortieren (BD-J-Disc, Menue nicht auswertbar). Das darf nicht als
    unabhaengige Bestaetigung gelten."""

    def test_clip_bdpl_aufsteigend_nur_wahrscheinlich(self):
        asc = (100, 101, 102, 103)
        res = decide_order({"Clip": asc, "bdpl": asc})
        self.assertEqual(res["confidence"], "wahrscheinlich")
        self.assertTrue(res["numeric_only"])
        self.assertEqual(res["best_order"], asc)   # angewendet wird sie trotzdem

    def test_abweichende_bdpl_ordnung_mit_schwachem_clip_bleibt_vorsichtig(self):
        # bdpl liefert NICHT die Nummernfolge -> echte Index-Information. Die
        # zweite Familie besteht aber nur aus der schwachen Clip-Heuristik und
        # kann nach Entfernen von bdpl keinen Beweis tragen.
        real = (102, 100, 103, 101)
        res = decide_order({"Clip": real, "bdpl": real})
        self.assertEqual(res["confidence"], "wahrscheinlich")
        self.assertFalse(res["numeric_only"])
        self.assertFalse(res["family_stable"])

    def test_inhaltsquelle_dabei_bleibt_bestaetigt(self):
        # Marken (Kapitel-Fingerprint) ist inhaltsbasiert -> unabhaengig,
        # auch wenn die Ordnung zufaellig aufsteigend ist.
        asc = (100, 101, 102, 103)
        res = decide_order({"Marken": asc, "bdpl": asc, "Clip": asc})
        self.assertEqual(res["confidence"], "bestaetigt")
        self.assertFalse(res["numeric_only"])

    def test_segment_und_clip_aufsteigend_bestaetigen_nicht(self):
        asc = (1, 2, 3)
        res = decide_order({"Segment": asc, "Clip": asc})
        self.assertEqual(res["confidence"], "wahrscheinlich")
        self.assertTrue(res["numeric_only"])

    def test_dateizeit_und_clip_aufsteigend_bestaetigen_nicht(self):
        asc = (1, 2, 3)
        res = decide_order({"Datei-Zeit": asc, "Clip": asc})
        self.assertEqual(res["n_families"], 1)
        self.assertEqual(res["confidence"], "wahrscheinlich")
        self.assertTrue(res["numeric_only"])

    def test_korrelierte_playall_stimmen_ueberstimmen_nummern_nicht(self):
        # Marken+Kapitel stammen aus derselben Familie. Gegen zwei numerische
        # Familien ist die Lage daher ehrlich unsicher statt scheinbestaetigt.
        real = (3, 1, 2)
        asc  = (1, 2, 3)
        res = decide_order({"Marken": real, "Kapitel": real,
                            "Clip": asc, "bdpl": asc})
        self.assertEqual(res["confidence"], "unsicher")
        self.assertIsNone(res["best_order"])
        self.assertTrue(res["numeric_only"])


class TestContentOrder(unittest.TestCase):
    """Dialog-Stimme: ordnet Playlists ihrem Episodentext per Wort-Ueberlappung
    zu – der Fall, in dem Struktur/Laufzeit versagen (gleich lange Folgen)."""

    # Drei Folgen, strukturell ununterscheidbar, aber inhaltlich verschieden.
    EP = {
        1: "Reese trifft Finch Maschine Nummer Ausgangspunkt ehemaliger Agent",
        2: "Geisel Bank Ueberfall Verhandlung Detective Carter Scharfschuetze",
        3: "Kronzeuge Mafia Prozess Zeugenschutz Anwalt Bombe Gericht",
    }
    # Transkripte der Playlists (wirre mpls-Nummern), je Folge klarer Bezug.
    TX = {
        62: "also Reese der ehemalige Agent und Finch mit seiner Maschine",
        51: "die Geisel in der Bank Detective Carter fuehrt die Verhandlung",
        53: "der Kronzeuge im Prozess gegen die Mafia der Anwalt und die Bombe",
    }

    def test_ordnet_nach_inhalt(self):
        # Erwartet: E1=62, E2=51, E3=53 -> Reihenfolge (62, 51, 53)
        self.assertEqual(content_order(self.TX, self.EP), (62, 51, 53))

    def test_zu_schwacher_treffer_ist_none(self):
        tx = {10: "belangloses geplauder ohne bezug", 11: "noch mehr fuellwort"}
        ep = {1: "spezifische einzigartige handlung alpha",
              2: "voellig andere handlung beta gamma"}
        self.assertIsNone(content_order(tx, ep))

    def test_mehrdeutig_ohne_marge_ist_none(self):
        # Beide Transkripte enthalten dieselben Woerter -> keine klare Zuordnung
        tx = {10: "alpha beta gamma delta", 11: "alpha beta gamma delta"}
        ep = {1: "alpha beta gamma delta", 2: "alpha beta gamma delta"}
        self.assertIsNone(content_order(tx, ep))

    def test_globale_zuordnung_darf_keinen_zweitbesten_erfinden(self):
        # Beide Transkripte bevorzugen E1 klar. Die ungarische Bijektion
        # wuerde frueher Playlist 10 trotzdem E2 zuweisen und (11, 10)
        # liefern. Ohne eigenen klaren E2-Treffer muss die Stimme schweigen.
        tx = {
            10: "reese finch agent machine banking hostage",
            11: "reese finch agent machine banking",
        }
        ep = {
            1: "reese finch agent machine",
            2: "banking hostage carter robbery",
        }
        self.assertIsNone(content_order(tx, ep))

    def test_wachen(self):
        self.assertIsNone(content_order(None, None))
        self.assertIsNone(content_order({}, {}))
        self.assertIsNone(content_order({10: "nur eine folge"}, {1: "nur eine folge"}))

    def test_als_konsens_stimme_bricht_nummern(self):
        # Dialog widerspricht der Nummern-Scheinmehrheit -> ehrlich unsicher
        asc  = (51, 53, 62)
        real = (62, 51, 53)
        res = decide_order({"Clip": asc, "bdpl": asc, "Dialog": real})
        self.assertEqual(res["confidence"], "unsicher")
        self.assertTrue(res["numeric_only"])

    def test_dialog_gewicht(self):
        self.assertEqual(DEFAULT_WEIGHTS["Dialog"], 1.7)


class TestVerworfenePlayerStimme(unittest.TestCase):
    """Das abgeschlossene VLC-Experiment darf den Konsens nie beeinflussen."""

    def test_player_ist_keine_aktive_stimme(self):
        self.assertNotIn("Player", DEFAULT_WEIGHTS)
        asc = (51, 53, 62)
        real = (62, 51, 53)
        res = decide_order({"Clip": asc, "bdpl": asc, "Player": real})
        self.assertEqual(res["confidence"], "wahrscheinlich")
        self.assertTrue(res["numeric_only"])
        self.assertEqual(res["best_order"], asc)
        self.assertEqual(res["n_methods"], 2)

    def test_alte_player_daten_allein_werden_verworfen(self):
        res = decide_order({"Player": (62, 51, 53)})
        self.assertEqual(res["confidence"], "ungeprueft")
        self.assertIsNone(res["best_order"])
        self.assertEqual(res["n_methods"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
