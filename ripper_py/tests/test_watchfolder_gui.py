"""GUI-Transaktionsvertrag fuer Watchfolder-Quellen."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ripper_py.core import watchfolder
from ripper_py.gui.main_window import RipperApp


class _Var:
    def __init__(self):
        self.value = "disc:0"

    def set(self, value):
        self.value = value


class _Menu:
    def __init__(self):
        self.values = ["disc:0"]

    def cget(self, _key):
        return list(self.values)

    def configure(self, *, values):
        self.values = list(values)


def _fake(folder, start_result):
    return SimpleNamespace(
        _ripping=False,
        _scan_thread=None,
        _cfg={"WatchEnabled": "1", "WatchFolder": str(folder),
              "WatchStableSecs": "0"},
        _watch_state={},
        _watch_active_source=None,
        _watch_pending_result=None,
        _watch_uncertain_queue=None,
        _scan_cancelled=False,
        _scan_proc=None,
        _drive_var=_Var(),
        _drive_menu=_Menu(),
        _start_scan=Mock(return_value=start_result),
        _watch_tick=Mock(),
        _log=Mock(),
        after=Mock(),
    )


class TestWatchfolderGuiTransaction(unittest.TestCase):
    def test_abgelehnter_scan_bleibt_stable_und_retryfaehig(self):
        with tempfile.TemporaryDirectory() as td:
            src = {"path": str(Path(td) / "disc.iso"), "kind": "iso",
                   "size": 10, "signature": "v2:test"}
            app = _fake(td, False)
            with patch.object(watchfolder, "scan_persistent",
                              return_value=([src], {"version": 2})), \
                 patch.object(watchfolder, "transition_persistent") as transition:
                RipperApp._watch_tick(app)
            transition.assert_not_called()
            self.assertIsNone(app._watch_active_source)

    def test_erfolgreicher_scanstart_wird_dauerhaft_gequeued(self):
        with tempfile.TemporaryDirectory() as td:
            src = {"path": str(Path(td) / "disc.iso"), "kind": "iso",
                   "size": 10, "signature": "v2:test"}
            app = _fake(td, True)
            queued_state = {"version": 2, "sources": {"v2:test": {
                "status": "queued"}}}
            with patch.object(watchfolder, "scan_persistent",
                              return_value=([src], {"version": 2})), \
                 patch.object(watchfolder, "transition_persistent",
                              return_value=(queued_state, True)) as transition:
                RipperApp._watch_tick(app)
            transition.assert_called_once_with(src, "queued")
            self.assertEqual("v2:test", app._watch_active_source["signature"])

    def test_scanabschluss_wechselt_queued_zu_completed(self):
        src = {"path": "D:/disc.iso", "kind": "iso",
               "signature": "v2:test"}
        app = SimpleNamespace(
            _watch_active_source=src, _watch_pending_result=None,
            _watch_state={}, _log=Mock())
        with patch.object(watchfolder, "transition_persistent",
                          return_value=({"done": True}, True)) as transition:
            RipperApp._finish_watch_scan(app, True)
        transition.assert_called_once_with(src, "completed", error="")
        self.assertIsNone(app._watch_active_source)
        self.assertIsNone(app._watch_pending_result)

    def test_abschluss_speicherfehler_behaelt_reservation_bis_retry(self):
        src = {"path": "D:/disc.iso", "kind": "iso",
               "signature": "v2:test"}
        app = SimpleNamespace(
            _watch_active_source=src, _watch_pending_result=None,
            _watch_state={}, _log=Mock())
        with patch.object(watchfolder, "transition_persistent",
                          side_effect=[({"queued": True}, False),
                                       ({"done": True}, True)]) as transition:
            RipperApp._finish_watch_scan(app, True)
            self.assertEqual(app._watch_active_source, src)
            self.assertEqual(app._watch_pending_result, (True, ""))
            RipperApp._finish_watch_scan(app, *app._watch_pending_result)
        self.assertEqual(transition.call_count, 2)
        self.assertIsNone(app._watch_active_source)
        self.assertIsNone(app._watch_pending_result)

    def test_queue_speicherfehler_bricht_ungetrackten_scan_ab(self):
        with tempfile.TemporaryDirectory() as td:
            src = {"path": str(Path(td) / "disc.iso"), "kind": "iso",
                   "size": 10, "signature": "v2:test"}
            app = _fake(td, True)
            with patch.object(watchfolder, "scan_persistent",
                              return_value=([src], {"version": 2})), \
                 patch.object(watchfolder, "transition_persistent",
                              return_value=({"version": 3}, False)), \
                 patch.object(watchfolder, "release_queue_persistent",
                              return_value=({"version": 3}, True)):
                RipperApp._watch_tick(app)
            self.assertTrue(app._scan_cancelled)
            self.assertIsNone(app._watch_active_source)
            self.assertIsNone(app._watch_uncertain_queue)
            self.assertTrue(any("abgebrochen" in call.args[0]
                                for call in app._log.call_args_list))

    def test_unklare_queue_blockiert_weitere_quellen_bis_freigabe(self):
        with tempfile.TemporaryDirectory() as td:
            src = {"path": str(Path(td) / "disc.iso"), "kind": "iso",
                   "size": 10, "signature": "v2:test"}
            app = _fake(td, True)
            app._watch_uncertain_queue = src
            with patch.object(watchfolder, "release_queue_persistent",
                              return_value=({"version": 3}, False)), \
                 patch.object(watchfolder, "scan_persistent") as scan:
                RipperApp._watch_tick(app)
            scan.assert_not_called()
            self.assertEqual(app._watch_uncertain_queue, src)
            app.after.assert_called_once_with(15000, app._watch_tick)

    def test_bdmv_abschluss_nutzt_denselben_bestaetigten_retry_pfad(self):
        with tempfile.TemporaryDirectory() as td:
            src = {"path": str(Path(td) / "Disc"), "kind": "bdmv",
                   "size": 10, "signature": "v2:test"}
            app = _fake(td, True)
            app._finish_watch_scan = Mock()
            with patch.object(watchfolder, "scan_persistent",
                              return_value=([src], {"version": 3})), \
                 patch.object(watchfolder, "transition_persistent",
                              return_value=({"version": 3}, True)) as transition:
                RipperApp._watch_tick(app)
            transition.assert_called_once_with(src, "queued")
            self.assertEqual(app._watch_active_source, src)
            app._finish_watch_scan.assert_called_once_with(
                False, "BDMV-Ordner benoetigt manuelle Quelle")


if __name__ == "__main__":
    unittest.main()
