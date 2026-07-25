"""Selbsttests fuer den kombinierten unittest-/Funktionstest-Runner."""

import types
import unittest

from ripper_py.tests import run_all


class TestCombinedRunner(unittest.TestCase):
    def _module(self):
        module = types.ModuleType("synthetic_test_module")
        calls = []

        class SampleCase(unittest.TestCase):
            def test_case(self):
                calls.append("case")

        def test_free():
            calls.append("free")

        def imported_test():
            calls.append("imported")

        SampleCase.__module__ = module.__name__
        test_free.__module__ = module.__name__
        imported_test.__module__ = "anderes_modul"
        module.SampleCase = SampleCase
        module.test_free = test_free
        module.test_imported = imported_test
        return module, calls

    def test_sammelt_beide_teststile_genau_einmal(self):
        module, calls = self._module()
        suite = run_all.tests_from_module(module)
        result = unittest.TestResult()
        suite.run(result)
        self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
        self.assertEqual(result.testsRun, 2)
        self.assertCountEqual(calls, ["case", "free"])

    def test_importierte_funktion_wird_nicht_als_test_dupliziert(self):
        module, _calls = self._module()
        names = [name for name, _fn in run_all.free_test_functions(module)]
        self.assertEqual(names, ["test_free"])

    def test_modulliste_ist_sortiert_und_enthaelt_keine_hilfsdateien(self):
        names = run_all.test_module_names()
        self.assertEqual(names, sorted(names))
        self.assertIn("ripper_py.tests.test_test_runner", names)
        self.assertNotIn("ripper_py.tests.fixture_tv_clean", names)
        self.assertNotIn("ripper_py.tests.run_all", names)


if __name__ == "__main__":
    unittest.main()
