"""Regressionen fuer die letzten Reihenfolge-/Artefakt-Commit-Wachen."""

from types import SimpleNamespace
import unittest
from unittest import mock

from ripper_py.gui import main_window
from ripper_py.gui.main_window import (
    RipperApp, _metadata_picker_context_is_current)


class _Var:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


class _ImmediateThread:
    def __init__(self, target=None, **_kwargs):
        self.target = target

    def start(self):
        if self.target:
            self.target()


class FinalOrderGuardsTests(unittest.TestCase):
    def test_mpls_apply_rolls_back_if_ui_refresh_fails(self):
        app = SimpleNamespace(
            _title_order=[1, 2],
            _titles={
                1: SimpleNamespace(
                    tid=1, has_mpls=True, mpls_nr=10),
                2: SimpleNamespace(
                    tid=2, has_mpls=True, mpls_nr=20),
            },
            _populate_titles=mock.Mock(
                side_effect=RuntimeError("widget closed")),
            _select_title=mock.Mock(),
            _update_ep_title=mock.Mock(),
            _update_preview=mock.Mock(),
        )
        self.assertFalse(RipperApp._apply_mpls_order(app, (20, 10)))
        self.assertEqual([1, 2], app._title_order)

    def test_busy_iso_mount_keeps_only_latest_pending_source(self):
        app = SimpleNamespace(
            _iso_mount_running=True, _pending_iso_mount="old.iso")
        RipperApp._mount_iso_async(app, "new.iso")
        self.assertEqual("new.iso", app._pending_iso_mount)

    def test_scan_reset_releases_old_discdb_slot_and_pending_mount(self):
        app = SimpleNamespace(
            _disc_gen=2,
            _anilist_gen=3,
            _discdb_gen=4,
            _discdb_running=True,
            _pending_iso_mount="old.iso",
            _invalidate_tmdb_requests=lambda: None,
            _cb_title=SimpleNamespace(
                configure=lambda **_kwargs: None,
                set=lambda _value: None),
        )
        RipperApp._reset_scan_state(app)
        self.assertFalse(app._discdb_running)
        self.assertEqual("", app._pending_iso_mount)
        self.assertEqual(5, app._discdb_gen)

    def test_stale_discdb_callback_does_not_clear_new_generation_slot(self):
        title_a = SimpleNamespace(
            tid=1, has_mpls=True, mpls_nr=10, duration_secs=1200)
        title_b = SimpleNamespace(
            tid=2, has_mpls=True, mpls_nr=20, duration_secs=1300)
        app = SimpleNamespace(
            _cfg={"DiscDbEnabled": "1"},
            _mode=_Var("Serie"),
            _discdb_running=False,
            _discdb_order=None,
            _discdb_map={},
            _discdb_gen=7,
            _txt_name=SimpleNamespace(get=lambda: "Series"),
            _txt_year=SimpleNamespace(get=lambda: "2020"),
            _disc_name="Series Disc 1",
            _anilist_result=None,
            _title_order=[1, 2],
            _titles={1: title_a, 2: title_b},
            _dvd_order_series_id=None,
            _log=mock.Mock(),
            after=lambda _delay, callback: callback(),
        )

        def _finish_old_after_new_started(*_args, **_kwargs):
            app._discdb_gen = 8
            app._discdb_running = True
            return None

        with mock.patch.object(
                main_window.threading, "Thread", _ImmediateThread), \
             mock.patch(
                 "ripper_py.core.discdb.find_disc",
                 side_effect=_finish_old_after_new_started):
            RipperApp._start_discdb_async(app)

        self.assertEqual(8, app._discdb_gen)
        self.assertTrue(app._discdb_running)

    def test_metadata_picker_context_binds_disc_request_and_mode(self):
        app = SimpleNamespace(
            _disc_gen=4, _tmdb_gen=7, _anilist_gen=9,
            _mode=_Var("Serie"))
        self.assertTrue(_metadata_picker_context_is_current(
            app, 4, 7, "_tmdb_gen", "Serie"))
        for disc, request, attribute, mode in (
                (5, 7, "_tmdb_gen", "Serie"),
                (4, 8, "_tmdb_gen", "Serie"),
                (4, 7, "_tmdb_gen", "Anime"),
                (4, 7, "_other_gen", "Serie")):
            self.assertFalse(_metadata_picker_context_is_current(
                app, disc, request, attribute, mode))

    def test_stale_metadata_picker_endpoints_do_not_touch_new_disc(self):
        app = SimpleNamespace(
            _disc_gen=5, _tmdb_gen=8, _anilist_gen=10,
            _mode=_Var("Serie"))
        self.assertFalse(RipperApp._load_series_episodes(
            app, {"id": 1}, expected_disc_generation=4,
            expected_request_generation=8))
        app._mode = _Var("Anime")
        self.assertFalse(RipperApp._apply_anilist_meta(
            app, {"id": 2}, expected_disc_generation=5,
            expected_request_generation=9))

    def test_anilist_episode_callback_is_rejected_after_mode_change(self):
        callbacks = {}
        app = SimpleNamespace(
            _disc_gen=5,
            _anilist_gen=10,
            _mode=_Var("Anime"),
            _disc_dispatch=lambda _generation, callback, *args:
                callback(*args),
            _on_anilist_episodes=mock.Mock(),
            _log=mock.Mock(),
        )

        def _capture(*_args, **kwargs):
            callbacks.update(kwargs)

        with mock.patch(
                "ripper_py.core.anilist.fetch_episode_titles_async",
                side_effect=_capture):
            RipperApp._fetch_anilist_episodes(app, 123, 6)

        app._mode = _Var("Serie")
        callbacks["on_success"]({1: "Episode"})
        app._on_anilist_episodes.assert_not_called()

    def test_matching_confirmed_consensus_locks_against_late_runtime_reorder(
            self):
        titles = {
            1: SimpleNamespace(tid=1, has_mpls=True, mpls_nr=30),
            2: SimpleNamespace(tid=2, has_mpls=True, mpls_nr=10),
            3: SimpleNamespace(tid=3, has_mpls=True, mpls_nr=20),
        }
        order = (30, 10, 20)
        app = SimpleNamespace(
            _mode=_Var("Serie"),
            _show_all=_Var(False),
            _title_order=[1, 2, 3],
            _titles=titles,
            _order_locked=False,
            _disc_human_confirmed=False,
            _compute_order_methods=lambda: {
                "Play-All": order,
                "Menü": order,
                "Clip": order,
            },
            _remember_disc_order=mock.Mock(return_value=True),
            _log=mock.Mock(),
        )

        RipperApp._order_consensus_check(app)

        self.assertEqual("bestaetigt", app._order_confidence)
        self.assertTrue(app._order_locked)
        app._remember_disc_order.assert_called_once_with(verified=True)

    def test_structure_artifacts_are_not_written_before_source_after_seal(
            self):
        root = r"C:\bound-disc"
        token = "bdmv3:" + ("a" * 64)
        app = SimpleNamespace(
            _disc_source_fingerprint=token,
            _disc_gen=4,
            _disc_name="Bound Disc",
            _log=mock.Mock(),
            after=lambda _delay, callback: callback(),
        )
        analyzed = {
            "ok": True,
            "playlist_dir": root,
            "candidates": {"episodes": [], "play_all": [],
                           "rejected": [], "order": [],
                           "order_method": None,
                           "order_confidence": None, "notes": []},
            "manifest": {},
            "errors": [],
            "written": [],
        }

        def _reject_after_read(_root, _token, operation, **_kwargs):
            operation()
            return False, None, "quelle_geaendert"

        with mock.patch.object(
                RipperApp, "_active_bdmv_root", return_value=root), \
             mock.patch.object(
                 main_window, "_run_bdmv_operation_sealed",
                 side_effect=_reject_after_read), \
             mock.patch.object(
                 main_window.threading, "Thread", _ImmediateThread), \
             mock.patch(
                 "ripper_py.core.analyze.analyze_bdmv",
                 return_value=analyzed) as analyze, \
             mock.patch(
                 "ripper_py.core.manifest.save_disc_manifest") as save, \
             mock.patch(
                 "ripper_py.core.manifest.atomic_write_text") as atomic:
            RipperApp._analyze_structure(app)

        self.assertIsNone(analyze.call_args.kwargs["out_dir"])
        save.assert_not_called()
        atomic.assert_not_called()


if __name__ == "__main__":
    unittest.main()
