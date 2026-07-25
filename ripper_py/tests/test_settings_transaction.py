"""Transaktions- und Fehlerfalltests fuer MakeMKVs settings.conf."""
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from ripper_py.core import settings as S


class TestSettingsTransaction(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_appdata = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self._tmp.name

    def tearDown(self):
        if self._old_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self._old_appdata
        self._tmp.cleanup()

    @property
    def settings_path(self) -> Path:
        return Path(self._tmp.name) / "MakeMKV" / "settings.conf"

    def test_vorher_fehlende_datei_wird_nach_restore_entfernt(self):
        self.assertFalse(self.settings_path.exists())
        self.assertTrue(S.backup_settings())
        self.assertTrue(S.has_backup())
        self.assertTrue(S.get_absence_marker_path().exists())

        self.assertTrue(S.write_settings(drive_speed="0=8"))
        self.assertTrue(self.settings_path.exists())
        self.assertTrue(S.get_owned_state_path().exists())
        self.assertTrue(S.restore_settings())

        self.assertFalse(self.settings_path.exists())
        self.assertFalse(S.has_backup())

    def test_fremde_aenderung_wird_nicht_mit_backup_ueberschrieben(self):
        self.settings_path.parent.mkdir(parents=True)
        original = b"original=ja\n"
        foreign = b"von-anderem-programm=ja\n"
        self.settings_path.write_bytes(original)

        self.assertTrue(S.backup_settings())
        self.assertTrue(S.write_settings(drive_speed="0=8"))
        self.settings_path.write_bytes(foreign)

        self.assertFalse(S.restore_settings())
        self.assertEqual(self.settings_path.read_bytes(), foreign)
        self.assertEqual(S.get_backup_path().read_bytes(), original)
        self.assertTrue(S.get_owned_state_path().exists())
        self.assertTrue(S.get_transaction_lock_path().exists())

    def test_fremd_angelegte_datei_wird_nicht_geloescht(self):
        foreign = b"extern=angelegt\n"
        self.assertTrue(S.backup_settings())
        self.assertTrue(S.write_settings(drive_speed="0=8"))
        self.settings_path.write_bytes(foreign)

        self.assertFalse(S.restore_settings())
        self.assertEqual(self.settings_path.read_bytes(), foreign)
        self.assertTrue(S.get_absence_marker_path().exists())
        self.assertTrue(S.get_owned_state_path().exists())
        self.assertTrue(S.get_transaction_lock_path().exists())

    def test_nach_absenzbackup_extern_angelegte_datei_bleibt_ohne_beleg(self):
        self.assertTrue(S.backup_settings())
        marker_before = S.get_absence_marker_path().read_bytes()
        lock_before = S.get_transaction_lock_path().read_bytes()
        foreign = b"extern-nach-backup=ja\n"
        self.settings_path.write_bytes(foreign)

        self.assertFalse(S.restore_settings())

        self.assertEqual(self.settings_path.read_bytes(), foreign)
        self.assertEqual(S.get_absence_marker_path().read_bytes(), marker_before)
        self.assertEqual(S.get_transaction_lock_path().read_bytes(), lock_before)
        self.assertFalse(S.get_owned_state_path().exists())

    def test_absenzwrite_lest_und_ueberschreibt_fremddatei_nicht(self):
        self.assertTrue(S.backup_settings())
        marker_before = S.get_absence_marker_path().read_bytes()
        lock_before = S.get_transaction_lock_path().read_bytes()
        foreign = b"externes-programm=alleiniger-owner\n"
        self.settings_path.write_bytes(foreign)

        self.assertFalse(S.write_settings(drive_speed="0=8"))

        self.assertEqual(self.settings_path.read_bytes(), foreign)
        self.assertEqual(S.get_absence_marker_path().read_bytes(), marker_before)
        self.assertEqual(S.get_transaction_lock_path().read_bytes(), lock_before)
        self.assertFalse(S.get_owned_state_path().exists())

    def test_absenzwrite_commit_race_bleibt_atomar_no_clobber(self):
        self.assertTrue(S.backup_settings())
        marker_before = S.get_absence_marker_path().read_bytes()
        lock_before = S.get_transaction_lock_path().read_bytes()
        foreign = b"extern-im-commitfenster=ja\n"
        real_create = S._atomic_create_bytes

        def _foreign_wins_at_commit(path, data):
            if Path(path) == self.settings_path:
                self.settings_path.write_bytes(foreign)
            return real_create(path, data)

        with patch.object(S, "_atomic_create_bytes",
                          side_effect=_foreign_wins_at_commit):
            self.assertFalse(S.write_settings(drive_speed="0=8"))

        self.assertEqual(self.settings_path.read_bytes(), foreign)
        self.assertEqual(S.get_absence_marker_path().read_bytes(), marker_before)
        self.assertEqual(S.get_transaction_lock_path().read_bytes(), lock_before)
        self.assertFalse(S.get_owned_state_path().exists())
        self.assertFalse(S.restore_settings())
        self.assertEqual(self.settings_path.read_bytes(), foreign)

    def test_ungueltiger_absenzmarker_bleibt_fail_closed_erhalten(self):
        self.assertTrue(S.backup_settings())
        S.get_absence_marker_path().write_bytes(b"settings.conf was absent\n{}\n")
        marker_before = S.get_absence_marker_path().read_bytes()
        lock_before = S.get_transaction_lock_path().read_bytes()

        self.assertFalse(S.restore_settings())

        self.assertFalse(self.settings_path.exists())
        self.assertEqual(S.get_absence_marker_path().read_bytes(), marker_before)
        self.assertEqual(S.get_transaction_lock_path().read_bytes(), lock_before)

    def test_kaputter_commit_beleg_bleibt_fail_closed_erhalten(self):
        self.settings_path.parent.mkdir(parents=True)
        self.settings_path.write_bytes(b"original=ja\n")
        self.assertTrue(S.backup_settings())
        self.assertTrue(S.write_settings(drive_speed="0=8"))
        S.get_owned_state_path().write_text("{}", encoding="ascii")

        current = self.settings_path.read_bytes()
        self.assertFalse(S.restore_settings())
        self.assertEqual(self.settings_path.read_bytes(), current)
        self.assertTrue(S.get_backup_path().exists())
        self.assertTrue(S.get_owned_state_path().exists())

    def test_vorhandene_datei_wird_bytegenau_restauriert(self):
        self.settings_path.parent.mkdir(parents=True)
        original = b"user_setting = \xff\xfe\napp_DriveSpeed = 0=24\n"
        self.settings_path.write_bytes(original)

        self.assertTrue(S.backup_settings())
        self.assertTrue(S.write_settings(drive_speed="0=8"))
        self.assertNotEqual(self.settings_path.read_bytes(), original)
        self.assertTrue(S.restore_settings())

        self.assertEqual(self.settings_path.read_bytes(), original)
        self.assertFalse(S.has_backup())

    def test_backup_fehler_veraendert_original_nicht(self):
        self.settings_path.parent.mkdir(parents=True)
        self.settings_path.write_text("original=ja\n", encoding="utf-8")

        with patch.object(S, "_atomic_write_bytes", return_value=False):
            self.assertFalse(S.backup_settings())

        self.assertEqual(self.settings_path.read_text(encoding="utf-8"),
                         "original=ja\n")
        self.assertFalse(S.has_backup())
        self.assertFalse(S.get_transaction_lock_path().exists())

    def test_write_fehler_veraendert_original_nicht_und_restore_bleibt_moeglich(self):
        self.settings_path.parent.mkdir(parents=True)
        original = b"original=ja\n"
        self.settings_path.write_bytes(original)
        self.assertTrue(S.backup_settings())

        with patch.object(S, "_atomic_write_bytes", return_value=False):
            self.assertFalse(S.write_settings(drive_speed="0=8"))

        self.assertEqual(self.settings_path.read_bytes(), original)
        self.assertTrue(S.has_backup())
        self.assertTrue(S.restore_settings())
        self.assertEqual(self.settings_path.read_bytes(), original)

    def test_stales_backup_wird_nicht_ueberschrieben(self):
        self.settings_path.parent.mkdir(parents=True)
        self.settings_path.write_text("neu=1\n", encoding="utf-8")
        S.get_backup_path().write_bytes(b"altes-original\n")

        self.assertFalse(S.backup_settings())
        self.assertEqual(S.get_backup_path().read_bytes(), b"altes-original\n")

    def test_main_und_batch_haben_genau_einen_transaktionsgewinner(self):
        """Zwei Engine-Threads duerfen nie beide bis zum Journal-Write kommen."""
        self.settings_path.parent.mkdir(parents=True)
        self.settings_path.write_text("original=ja\n", encoding="utf-8")
        start = threading.Barrier(2)
        winner_ready = threading.Event()
        loser_done = threading.Event()
        allow_restore = threading.Event()
        results = []
        progress_writes = []
        errors = []
        guard = threading.Lock()

        def _engine_like(label):
            try:
                start.wait(timeout=3)
                won = S.backup_settings()
                with guard:
                    results.append((label, won))
                if not won:
                    loser_done.set()
                    return
                if not S.write_settings(sel_string=f"+sel:{label}"):
                    raise AssertionError("Owner durfte settings.conf nicht schreiben")
                # Entspricht dem save_progress-Punkt der Engine: Nur der Lock-
                # Gewinner darf ihn erreichen und das globale Journal belegen.
                with guard:
                    progress_writes.append(label)
                winner_ready.set()
                if not allow_restore.wait(3):
                    raise AssertionError("Testfreigabe fuer Restore fehlt")
                if not S.restore_settings():
                    raise AssertionError("Owner-Restore fehlgeschlagen")
            except Exception as exc:
                with guard:
                    errors.append(exc)
                winner_ready.set()
                loser_done.set()

        threads = [threading.Thread(target=_engine_like, args=(name,))
                   for name in ("main", "batch")]
        for thread in threads:
            thread.start()
        self.assertTrue(winner_ready.wait(3))
        self.assertTrue(loser_done.wait(3))
        allow_restore.set()
        for thread in threads:
            thread.join(3)

        self.assertFalse(errors, errors)
        self.assertEqual(sorted(won for _label, won in results), [False, True])
        self.assertEqual(len(progress_writes), 1)
        self.assertEqual(self.settings_path.read_text(encoding="utf-8"),
                         "original=ja\n")
        self.assertFalse(S.has_backup())

    def test_fremder_lebender_owner_darf_weder_schreiben_noch_restaurieren(self):
        self.settings_path.parent.mkdir(parents=True)
        self.settings_path.write_text("original=ja\n", encoding="utf-8")
        ready = threading.Event()
        release = threading.Event()
        owner_results = []

        def _owner():
            owner_results.append(S.backup_settings())
            owner_results.append(S.write_settings(sel_string="+sel:owner"))
            ready.set()
            release.wait(3)
            owner_results.append(S.restore_settings())

        thread = threading.Thread(target=_owner)
        thread.start()
        self.assertTrue(ready.wait(3))
        before = self.settings_path.read_bytes()

        self.assertFalse(S.write_settings(sel_string="+sel:foreign"))
        self.assertFalse(S.restore_settings())
        self.assertEqual(self.settings_path.read_bytes(), before)
        self.assertTrue(S.get_transaction_lock_path().exists())

        release.set()
        thread.join(3)
        self.assertEqual(owner_results, [True, True, True])
        self.assertEqual(self.settings_path.read_text(encoding="utf-8"),
                         "original=ja\n")
        self.assertFalse(S.has_backup())

    def test_toter_owner_wird_fail_closed_restauriert_und_aufgeraeumt(self):
        self.settings_path.parent.mkdir(parents=True)
        self.settings_path.write_text("veraendert=ja\n", encoding="utf-8")
        S.get_backup_path().write_bytes(b"original=ja\n")
        stale_owner = {
            "version": S._LOCK_VERSION,
            "pid": 999999999,
            "thread": 123456789,
            "nonce": "stale-owner-token",
            "created_ns": 1,
        }
        S.get_transaction_lock_path().write_bytes(S._owner_bytes(stale_owner))

        with patch.object(S, "_owner_is_live", return_value=False):
            self.assertTrue(S.restore_settings())

        self.assertEqual(self.settings_path.read_bytes(), b"original=ja\n")
        self.assertFalse(S.get_backup_path().exists())
        self.assertFalse(S.get_absence_marker_path().exists())
        self.assertFalse(S.get_transaction_lock_path().exists())
        self.assertFalse(S._get_recovery_lock_path().exists())
        self.assertFalse(S.has_backup())

    def test_legacy_backup_ohne_lock_bleibt_recoverbar(self):
        self.settings_path.parent.mkdir(parents=True)
        self.settings_path.write_bytes(b"veraendert\n")
        S.get_backup_path().write_bytes(b"legacy-original\n")

        self.assertFalse(S.write_settings(sel_string="+sel:falsch"))
        self.assertTrue(S.restore_settings())

        self.assertEqual(self.settings_path.read_bytes(), b"legacy-original\n")
        self.assertFalse(S.has_backup())


if __name__ == "__main__":
    unittest.main(verbosity=2)
