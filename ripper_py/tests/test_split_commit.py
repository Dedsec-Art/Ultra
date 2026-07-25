"""Regressionstests gegen Datenverlust beim Aufteilen eines Gesamt-Rips."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ripper_py.core import split


def _mkv(path: Path, payload=b"data") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x1a\x45\xdf\xa3ebml\x18\x53\x80\x67" + payload)
    return path


class TestSplitCommit(unittest.TestCase):
    def setUp(self):
        self._probe = patch.object(
            split, "_probe_part", return_value=(True, ""))
        self._probe.start()

    def tearDown(self):
        self._probe.stop()

    def test_erfolg_committet_alle_und_behaelt_sicherheitskopie(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            whole = _mkv(root / "gesamt.mkv")
            parts = [_mkv(root / "teil-001.mkv"),
                     _mkv(root / "teil-002.mkv")]
            destinations = [root / "S01E01.mkv", root / "S01E02.mkv"]

            ok, msg = split.commit_split_parts(
                parts, destinations, whole, mkvmerge="mkvmerge")

            self.assertTrue(ok, msg)
            self.assertTrue(whole.exists())
            self.assertTrue(all(p.is_file() for p in destinations))
            self.assertIn("Sicherheitskopie", msg)

    def test_vorhandenes_ziel_bleibt_unveraendert(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            whole = _mkv(root / "gesamt.mkv")
            part = _mkv(root / "teil-001.mkv")
            destination = root / "S01E01.mkv"
            destination.write_bytes(b"bestehende-gute-datei")

            ok, msg = split.commit_split_parts(
                [part], [destination], whole, mkvmerge="mkvmerge")

            self.assertFalse(ok)
            self.assertIn("existiert", msg)
            self.assertEqual(destination.read_bytes(), b"bestehende-gute-datei")
            self.assertTrue(whole.exists())
            self.assertTrue(part.exists())

    def test_commit_fehler_rollt_bereits_verschobenen_teil_zurueck(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            whole = _mkv(root / "gesamt.mkv")
            parts = [_mkv(root / "teil-001.mkv"),
                     _mkv(root / "teil-002.mkv")]
            destinations = [root / "S01E01.mkv", root / "S01E02.mkv"]
            real_move = split._move_no_replace
            calls = 0

            def _move(src, dst):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError("simulierter Commit-Fehler")
                return real_move(src, dst)

            with patch.object(split, "_move_no_replace", side_effect=_move):
                ok, msg = split.commit_split_parts(
                    parts, destinations, whole, mkvmerge="mkvmerge")

            self.assertFalse(ok)
            self.assertIn("Commit-Fehler", msg)
            self.assertTrue(whole.exists())
            self.assertTrue(parts[0].exists())
            self.assertTrue(parts[1].exists())
            self.assertFalse(any(p.exists() for p in destinations))

    def test_unvollstaendige_teile_werden_abgelehnt(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bad = root / "teil.mkv"
            bad.write_bytes(b"kein ebml")
            ok, msg = split.validate_split_parts([bad], 1)
            self.assertFalse(ok)
            self.assertIn("EBML", msg)

    def test_nur_ebml_kopf_ist_keine_gueltige_teildatei(self):
        with tempfile.TemporaryDirectory() as td:
            tiny = Path(td) / "tiny.mkv"
            tiny.write_bytes(b"\x1a\x45\xdf\xa3x")

            ok, msg = split.validate_split_parts(
                [tiny], 1, mkvmerge="mkvmerge")

            self.assertFalse(ok)
            self.assertIn("leer", msg)

    def test_toctou_ziel_wird_nicht_ueberschrieben(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            whole = _mkv(root / "gesamt.mkv")
            part = _mkv(root / "teil-001.mkv")
            destination = root / "S01E01.mkv"
            real_move = split._move_no_replace

            def _race(src, dst):
                Path(dst).write_bytes(b"fremde-gute-datei")
                return real_move(src, dst)

            with patch.object(split, "_move_no_replace", side_effect=_race):
                ok, msg = split.commit_split_parts(
                    [part], [destination], whole, mkvmerge="mkvmerge")

            self.assertFalse(ok)
            self.assertEqual(destination.read_bytes(), b"fremde-gute-datei")
            self.assertTrue(part.exists())
            self.assertTrue(whole.exists())

    def test_windows_split_commit_braucht_keine_hardlinks(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = _mkv(root / "teil-001.mkv")
            destination = root / "S01E01.mkv"
            with patch.object(split.os, "name", "nt"), \
                 patch.object(split.os, "link",
                              side_effect=OSError(
                                  "hardlinks unsupported")) as link:
                split._move_no_replace(source, destination)
            link.assert_not_called()
            self.assertTrue(destination.is_file())
            self.assertFalse(source.exists())

    def test_lexikalische_alias_zielpfade_werden_abgelehnt(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            whole = _mkv(root / "gesamt.mkv")
            parts = [_mkv(root / "teil-001.mkv"),
                     _mkv(root / "teil-002.mkv")]
            destinations = [root / "alias" / ".." / "S01E01.mkv",
                            root / "S01E01.mkv"]

            ok, msg = split.commit_split_parts(
                parts, destinations, whole, mkvmerge="mkvmerge")

            self.assertFalse(ok)
            self.assertIn("Doppelte", msg)
            self.assertTrue(whole.exists())
            self.assertTrue(all(part.exists() for part in parts))

    def test_zwischenzeitlich_ersetzte_gesamtdatei_wird_nicht_geloescht(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            whole = _mkv(root / "gesamt.mkv")
            part = _mkv(root / "teil-001.mkv")
            destination = root / "S01E01.mkv"
            real_move = split._move_no_replace

            def _replace_whole_after_move(src, dst):
                real_move(src, dst)
                whole.write_bytes(b"zwischenzeitlich-neue-fremde-datei")

            with patch.object(split, "_move_no_replace",
                              side_effect=_replace_whole_after_move):
                ok, msg = split.commit_split_parts(
                    [part], [destination], whole, mkvmerge="mkvmerge")

            self.assertFalse(ok)
            self.assertTrue(destination.exists())
            self.assertEqual(
                whole.read_bytes(), b"zwischenzeitlich-neue-fremde-datei")
            self.assertIn("nicht sicher", msg)

    def test_nach_move_ersetztes_ziel_wird_nicht_bestaetigt(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            whole = _mkv(root / "gesamt.mkv")
            part = _mkv(root / "teil-001.mkv", b"original-episode")
            destination = root / "S01E01.mkv"
            real_move = split._move_no_replace

            def _replace_destination_after_move(src, dst):
                real_move(src, dst)
                Path(dst).write_bytes(b"fremde-datei")

            with patch.object(split, "_move_no_replace",
                              side_effect=_replace_destination_after_move):
                ok, msg = split.commit_split_parts(
                    [part], [destination], whole, mkvmerge="mkvmerge")

            self.assertFalse(ok)
            self.assertEqual(destination.read_bytes(), b"fremde-datei")
            self.assertTrue(whole.exists())
            self.assertIn("ersetzt", msg)


class TestSplitPlan(unittest.TestCase):
    def test_bumper_bleiben_in_der_originalzeitleiste(self):
        plan = split.build_split_plan([30, 1200, 15, 1300, 20], 300)
        self.assertEqual(plan, ((1230.0,), 2))

    def test_mehrere_bumper_verschieben_spaetere_grenze_korrekt(self):
        plan = split.build_split_plan([1200, 10, 20, 1300, 15, 1400], 300)
        self.assertEqual(plan, ((1200.0, 2530.0), 3))

    def test_kaputte_oder_zu_kurze_plaene_schweigen(self):
        self.assertIsNone(split.build_split_plan([1200, float("nan"), 1300]))
        self.assertIsNone(split.build_split_plan([30, 1200, 40]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
