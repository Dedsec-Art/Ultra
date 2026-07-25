"""Fuehrt die komplette Ultra-Testsuite ohne pytest-Abhaengigkeit aus.

Der Bestand enthaelt sowohl ``unittest.TestCase``-Tests als auch freie
``test_*``-Funktionen. ``unittest discover`` sammelt nur die erste Gruppe.
Dieser Runner importiert jedes ``test_*.py``-Modul genau einmal und nimmt
beide Stile in eine gemeinsame ``unittest``-Suite auf.

Aufruf aus dem Projektordner::

    python -m ripper_py.tests.run_all
"""

from __future__ import annotations

import argparse
import importlib
import inspect
import sys
import unittest
from pathlib import Path
from types import ModuleType
from typing import Iterable


TEST_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TEST_DIR.parents[1]


def test_module_names(test_dir: Path = TEST_DIR) -> list[str]:
    """Liefert die Testmodule stabil sortiert; Hilfsdateien bleiben draussen."""
    package = "ripper_py.tests"
    return [f"{package}.{path.stem}"
            for path in sorted(test_dir.glob("test_*.py"))]


def free_test_functions(module: ModuleType) -> list[tuple[str, object]]:
    """Findet nur in *module* definierte freie ``test_*``-Funktionen."""
    found = []
    for name, value in vars(module).items():
        if (name.startswith("test_") and inspect.isfunction(value)
                and value.__module__ == module.__name__):
            found.append((name, value))
    return sorted(found)


def tests_from_module(module: ModuleType,
                      loader: unittest.TestLoader | None = None
                      ) -> unittest.TestSuite:
    """Sammelt TestCases und freie Testfunktionen ohne Doppelzaehlung."""
    loader = loader or unittest.defaultTestLoader
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromModule(module))
    for _name, function in free_test_functions(module):
        suite.addTest(unittest.FunctionTestCase(function))
    return suite


def build_suite(module_names: Iterable[str] | None = None) -> unittest.TestSuite:
    """Importiert alle Module einmal und baut die vollstaendige Suite."""
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    names = list(module_names) if module_names is not None else test_module_names()
    suite = unittest.TestSuite()
    loader = unittest.TestLoader()
    for name in names:
        module = importlib.import_module(name)
        suite.addTests(tests_from_module(module, loader))
    return suite


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Alle Ultra-Tests ausfuehren")
    parser.add_argument("-q", "--quiet", action="store_true",
                        help="nur Zusammenfassung ausgeben")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="jeden Testnamen ausgeben")
    parser.add_argument("-f", "--failfast", action="store_true",
                        help="beim ersten Fehler abbrechen")
    args = parser.parse_args(argv)

    if not __debug__:
        parser.error("Nicht mit python -O starten: freie Tests verwenden assert.")

    suite = build_suite()
    count = suite.countTestCases()
    print(f"Gesammelt: {count} Tests (unittest.TestCase + freie test_* Funktionen)")
    verbosity = 0 if args.quiet else (2 if args.verbose else 1)
    result = unittest.TextTestRunner(
        verbosity=verbosity, failfast=args.failfast).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
