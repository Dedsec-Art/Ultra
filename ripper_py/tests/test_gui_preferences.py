"""GUI-freie Regressionen fuer Erscheinungsbild und Skalierung."""
import unittest

from ripper_py.gui import preferences as P


class TestThemePreferences(unittest.TestCase):
    def test_theme_aliases_and_unknown_values(self):
        self.assertEqual(P.normalize_theme("dunkel"), "dark")
        self.assertEqual(P.normalize_theme("HELL"), "light")
        self.assertEqual(P.normalize_theme("auto"), "system")
        self.assertEqual(P.normalize_theme(object()), "system")
        self.assertEqual(P.normalize_theme(None), "system")

    def test_labels_roundtrip(self):
        for stored, label in (("system", "System"), ("light", "Hell"),
                              ("dark", "Dunkel")):
            self.assertEqual(P.theme_label(stored), label)
            self.assertEqual(P.theme_from_label(label), stored)


class TestLanguagePreferences(unittest.TestCase):
    def test_language_labels_roundtrip(self):
        self.assertEqual(P.language_label("de"), "Deutsch")
        self.assertEqual(P.language_label("en-US"), "Englisch")
        for value in ("Deutsch", "German", "de"):
            self.assertEqual(P.language_from_label(value), "de")
        for value in ("Englisch", "English", "en"):
            self.assertEqual(P.language_from_label(value), "en")

    def test_unknown_language_is_safely_german(self):
        for value in (None, "", "fr", object()):
            self.assertEqual(P.normalize_language(value), "de")


class TestScalingPreferences(unittest.TestCase):
    def test_scaling_accepts_percent_and_comma(self):
        self.assertEqual(P.scaling_percent("125%"), 125)
        self.assertEqual(P.scaling_percent("109,6"), 110)
        self.assertEqual(P.scaling_factor("150"), 1.5)

    def test_scaling_is_bounded_and_never_throws(self):
        for value in (None, "", "riesig", -100, 1000, object()):
            self.assertEqual(P.scaling_percent(value), 100)
            self.assertEqual(P.scaling_factor(value), 1.0)


class TestBooleanPreferences(unittest.TestCase):
    def test_enabled_aliases(self):
        self.assertTrue(P.enabled("ja"))
        self.assertTrue(P.enabled(1))
        self.assertFalse(P.enabled("aus", default=True))
        self.assertTrue(P.enabled("unbekannt", default=True))


if __name__ == "__main__":
    unittest.main(verbosity=2)
