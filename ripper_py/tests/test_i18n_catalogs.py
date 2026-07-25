"""Structural contracts for Ultra's reviewed English translation catalogs."""

from __future__ import annotations

import ast
import importlib
import re
import unittest
from pathlib import Path

from ripper_py.gui import i18n


CATALOG_NAMES = (
    "i18n_catalog_aux",
    "i18n_catalog_main_a",
    "i18n_catalog_main_b",
    "i18n_catalog_main_c",
)


def _catalogs():
    return tuple(
        importlib.import_module(f"ripper_py.gui.{name}")
        for name in CATALOG_NAMES)


class TestCatalogStructure(unittest.TestCase):
    def test_catalog_entries_and_replacements_are_valid(self):
        for module in _catalogs():
            exact = module.EXACT_TRANSLATIONS
            rules = module.REGEX_TRANSLATIONS
            self.assertIsInstance(exact, dict, module.__name__)
            self.assertGreater(len(exact), 0, module.__name__)
            self.assertIsInstance(rules, tuple, module.__name__)

            for source, translated in exact.items():
                self.assertIsInstance(source, str, module.__name__)
                self.assertIsInstance(translated, str, module.__name__)
                self.assertTrue(source, module.__name__)
                self.assertTrue(translated, module.__name__)

            for item in rules:
                self.assertIsInstance(item, tuple, module.__name__)
                self.assertEqual(len(item), 2, module.__name__)
                pattern, replacement = item
                self.assertIsInstance(pattern, str, module.__name__)
                self.assertIsInstance(replacement, str, module.__name__)
                self.assertTrue(pattern.startswith("^"), pattern)
                self.assertTrue(pattern.endswith("$"), pattern)
                compiled = re.compile(pattern)
                # Python validates replacement escapes and group references
                # even when the empty sample does not match the expression.
                compiled.sub(replacement, "")

    def test_duplicate_entries_never_disagree(self):
        exact_seen = {
            key: ("i18n._BASE_ENGLISH", value)
            for key, value in i18n._BASE_ENGLISH.items()}
        regex_seen = {}

        for module in _catalogs():
            for source, translated in module.EXACT_TRANSLATIONS.items():
                if source in exact_seen:
                    origin, previous = exact_seen[source]
                    self.assertEqual(
                        previous, translated,
                        f"{source!r}: {origin} conflicts with "
                        f"{module.__name__}")
                else:
                    exact_seen[source] = (module.__name__, translated)

            for pattern, replacement in module.REGEX_TRANSLATIONS:
                if pattern in regex_seen:
                    origin, previous = regex_seen[pattern]
                    self.assertEqual(
                        previous, replacement,
                        f"{pattern!r}: {origin} conflicts with "
                        f"{module.__name__}")
                else:
                    regex_seen[pattern] = (module.__name__, replacement)

    def test_exact_dict_literals_contain_no_shadowed_keys(self):
        for module in _catalogs():
            source_path = Path(module.__file__)
            tree = ast.parse(source_path.read_text(encoding="utf-8"))
            dictionaries = []
            for node in tree.body:
                target = None
                value = None
                if isinstance(node, ast.Assign):
                    target = node.targets[0] if node.targets else None
                    value = node.value
                elif isinstance(node, ast.AnnAssign):
                    target = node.target
                    value = node.value
                if (isinstance(target, ast.Name)
                        and target.id == "EXACT_TRANSLATIONS"
                        and isinstance(value, ast.Dict)):
                    dictionaries.append(value)
            self.assertEqual(len(dictionaries), 1, module.__name__)

            seen = {}
            for key_node in dictionaries[0].keys:
                key = ast.literal_eval(key_node)
                self.assertNotIn(
                    key, seen,
                    f"duplicate exact key {key!r} in {module.__name__}")
                seen[key] = True


class TestCatalogCoverage(unittest.TestCase):
    def test_representative_application_surfaces_are_english(self):
        samples = (
            "Quelle vorbereiten",
            "Titel auswählen",
            "Aktiver Rip",
            "Warteschlange",
            "Verlauf",
            "Einstellungen",
            "Virtuelle Menüabfrage",
            "Ultra wird gestartet …",
            "Einstellungen gespeichert.",
            "Schritt 2 von 7 · E03",
        )
        for source in samples:
            with self.subTest(source=source):
                self.assertNotEqual(
                    i18n.translate_text(source, language="en"), source)

    def test_dynamic_singular_and_plural_copy_is_grammatical(self):
        self.assertEqual(
            i18n.translate_text(
                "  (davon 1 Extra/keine Folge)", language="en"),
            "  (1 is an extra, not an episode)")
        self.assertEqual(
            i18n.translate_text(
                "  (davon 2 Extra/keine Folge)", language="en"),
            "  (2 are extras, not episodes)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
