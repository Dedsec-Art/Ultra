# tests/test_order_fuzz.py – Property-/Grenz-Tests der Reihenfolge-Engine.
# „Ueber die Grenzen gehen": zufaellige, teils absichtlich kaputte Eingaben.
# Beweist die harten Zusagen: wirft NIE, Rueckgabe-Vertrag immer erfuellt,
# deterministisch, und ein synthetischer Evidenz-Widerspruch löst sich
# mit der Dialog-Stimme auf.
import random
import unittest

from ripper_py.core.order_vote import (decide_order, content_order,
                                       DEFAULT_WEIGHTS)

_REQUIRED = {"confidence", "best_order", "agree", "matches_current",
             "n_methods", "kendall", "weight_share", "suggestion",
             "numeric_only", "n_families", "family_stable"}
_VOICES = list(DEFAULT_WEIGHTS.keys())


class TestDecideOrderFuzz(unittest.TestCase):
    def test_20000_zufalls_sets_vertrag_und_wirft_nie(self):
        random.seed(42)
        for _ in range(20000):
            k = random.randint(0, 6)
            n = random.randint(0, 7)
            base = list(range(1, n + 1))
            methods = {}
            for _ in range(k):
                perm = base[:]
                random.shuffle(perm)
                r = random.random()
                if r < 0.10 and perm:
                    perm = perm[:-1]              # zu kurz
                elif r < 0.20 and perm:
                    perm = perm + [perm[0]]       # Duplikat
                elif r < 0.25:
                    perm = []                     # leer
                methods[random.choice(_VOICES)] = tuple(perm)
            cur = (tuple(random.sample(base, len(base)))
                   if base and random.random() < 0.5 else None)
            res = decide_order(methods, cur)     # darf nie werfen
            self.assertIsInstance(res, dict)
            self.assertTrue(_REQUIRED <= set(res))
            self.assertIn(res["confidence"],
                          ("bestaetigt", "wahrscheinlich", "unsicher", "ungeprueft"))
            if res["confidence"] == "bestaetigt":
                self.assertTrue(res["family_stable"])
                self.assertGreaterEqual(res["n_families"], 2)


class TestContentOrderFuzz(unittest.TestCase):
    _JUNK = ["", "  ", "\x00\x01", "の", "🎬", "a", "aaaa " * 2000, None, 123]
    _GOOD = ["reese finch maschine", "geisel bank carter", "kronzeuge mafia prozess"]

    def test_8000_muell_unicode_riesig_wirft_nie(self):
        random.seed(7)
        for _ in range(8000):
            tx = {random.randint(1, 99999): random.choice(self._JUNK + self._GOOD)
                  for _ in range(random.randint(0, 6))}
            ep = {random.randint(1, 50): random.choice(self._JUNK + self._GOOD)
                  for _ in range(random.randint(0, 6))}
            r = content_order(tx, ep)            # darf nie werfen
            if r is not None:
                self.assertEqual(len(set(r)), len(r))   # keine Duplikate

    def test_determinismus(self):
        tx = {62: "reese finch maschine agent",
              51: "geisel bank carter verhandlung",
              53: "kronzeuge mafia prozess gericht"}
        ep = {1: "reese finch maschine ehemaliger agent",
              2: "geisel bank carter verhandlung scharfschuetze",
              3: "kronzeuge mafia prozess gericht anwalt"}
        outs = {content_order(tx, ep) for _ in range(50)}
        self.assertEqual(len(outs), 1)
        self.assertEqual(next(iter(outs)), (62, 51, 53))

    def test_realistische_overviews_mit_fuellwoertern(self):
        # Viele geteilte Fuellwoerter, aber unterscheidende Eigennamen -> loest.
        tx = {62: "reese wird von finch rekrutiert die maschine hat seine nummer",
              51: "eine geisel in einer bank carter uebernimmt die verhandlung",
              53: "ein kronzeuge gegen die mafia muss vor dem prozess beschuetzt"}
        ep = {1: "finch rekrutiert den agenten reese nachdem die maschine seine nummer nannte",
              2: "bei einer geiselnahme in einer bank uebernimmt carter die verhandlung",
              3: "john muss einen kronzeugen gegen die mafia vor dem prozess beschuetzen"}
        self.assertEqual(content_order(tx, ep), (62, 51, 53))

    def test_identische_texte_geben_none(self):
        # Ununterscheidbar -> lieber None als raten
        tx = {10: "gleicher text", 11: "gleicher text"}
        ep = {1: "gleicher text", 2: "gleicher text"}
        self.assertIsNone(content_order(tx, ep))


class TestPoiRealfall(unittest.TestCase):
    """Synthetischer Widerspruchsfall mehrerer Evidenzquellen."""
    CLIP = (61, 52, 53, 62, 55, 56)
    SEG  = (52, 53, 55, 56, 61, 62)
    TRUE = (52, 53, 55, 56, 61, 62)

    def test_struktur_allein_ist_unsicher(self):
        r = decide_order({"Clip": self.CLIP, "Segment": self.SEG})
        self.assertEqual(r["confidence"], "unsicher")

    def test_dialog_plus_laufzeit_loest_auf(self):
        r = decide_order({"Clip": self.CLIP, "Segment": self.SEG,
                          "Dialog": self.TRUE, "Laufzeit": self.TRUE})
        self.assertEqual(r["confidence"], "bestaetigt")
        self.assertEqual(r["best_order"], self.TRUE)

    def test_dialog_allein_bricht_nummern_scheinmehrheit(self):
        # Clip+bdpl aufsteigend (Schein), Dialog kennt die Wahrheit -> unsicher
        asc = (52, 53, 55, 56, 61, 62)
        real = (62, 61, 56, 55, 53, 52)
        r = decide_order({"Clip": asc, "bdpl": asc, "Dialog": real})
        self.assertEqual(r["confidence"], "unsicher")
        self.assertTrue(r["numeric_only"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
