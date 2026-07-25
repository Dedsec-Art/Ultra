"""Regressionen fuer die fail-closed Inhalts-/Anker-Integration."""
import inspect
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ripper_py.gui import main_window
from ripper_py.gui.main_window import RipperApp


class TestAnchorScope(unittest.TestCase):

    def _app(self):
        return SimpleNamespace(
            _log=Mock(),
            _persist_confirmed_order=Mock(return_value=True),
            _titles={},
            _title_order=[],
            _order_confidence="wahrscheinlich",
            _order_locked=False,
        )

    def test_single_anchor_never_persists_relative_order(self):
        app = self._app()
        snap = {"order": [10, 20, 30], "sig": "disc"}
        with patch("ripper_py.gui.main_window.show_toast"):
            ok = RipperApp._anchor_success(app, snap, 1, 4, "Test")
        self.assertFalse(ok)
        app._persist_confirmed_order.assert_not_called()
        self.assertEqual(app._order_confidence, "wahrscheinlich")
        self.assertFalse(app._order_locked)

    def test_caller_fields_cannot_forge_relative_chain(self):
        app = self._app()
        snap = {"order": [10, 20, 30], "sig": "disc",
                "relative_order_verified": True,
                "verified_ground_truth": "preview_chain"}
        with patch("ripper_py.gui.main_window.show_toast"):
            ok = RipperApp._anchor_success(app, snap, 1, 4, "Test")
        self.assertFalse(ok)
        app._persist_confirmed_order.assert_not_called()

    def test_anchor_may_finish_internally_proven_chain(self):
        app = self._app()
        snap = {"order": [10, 20, 30], "sig": "disc",
                "relative_order_verified": True,
                "verified_ground_truth": "preview_chain"}
        snap["_verified_order_proof"] = main_window._make_order_proof(
            "preview_chain", snap)
        with patch("ripper_py.gui.main_window.show_toast"):
            ok = RipperApp._anchor_success(app, snap, 1, 4, "Test")
        self.assertTrue(ok)
        app._persist_confirmed_order.assert_called_once()

    def test_anchor_temp_uses_exclusive_directory(self):
        source = inspect.getsource(RipperApp._run_anchor_gemini)
        self.assertIn("tempfile.mkdtemp", source)
        self.assertIn("shutil.copyfile", source)
        self.assertNotIn("os.link", source)
        self.assertNotIn('first.parent / ".ultra_anker"', source)
        self.assertNotIn("dst.unlink", source)


class TestDialogVote(unittest.TestCase):

    def _app(self):
        return SimpleNamespace(
            _log=Mock(),
            _persist_confirmed_order=Mock(return_value=True),
            _titles={},
            _title_order=[],
            _order_confidence="wahrscheinlich",
            _order_vote_summary={},
            _order_locked=False,
            _apply_vote_order=Mock(return_value=True),
            _update_order_chip=Mock(),
        )

    def test_dialog_alone_is_only_a_suggestion(self):
        app = self._app()
        order = (30, 10, 20)
        snap = {"order": [10, 20, 30], "methods": {}, "sig": "disc"}
        ok = RipperApp._apply_dialog_order_vote(
            app, order, snap, label="Test-Dialog")
        self.assertFalse(ok)
        app._persist_confirmed_order.assert_not_called()

    def test_dialog_plus_stable_independent_families_can_persist(self):
        app = self._app()
        order = (30, 10, 20)
        snap = {
            "order": [10, 20, 30],
            "methods": {"Play-All": order, "Menü": order},
            "sig": "disc",
        }
        ok = RipperApp._apply_dialog_order_vote(
            app, order, snap, label="Test-Dialog")
        self.assertTrue(ok)
        saved = app._persist_confirmed_order.call_args.args[0]
        self.assertEqual(saved["order"], list(order))
        self.assertEqual(saved["verified_ground_truth"], "content_consensus")
        self.assertEqual(saved["methods"]["Dialog"], order)

    def test_uncalibrated_third_party_content_never_persists(self):
        app = self._app()
        order = (30, 10, 20)
        snap = {"order": [10, 20, 30],
                "methods": {"Play-All": order, "Menü": order},
                "sig": "disc"}
        ok = RipperApp._apply_dialog_order_vote(
            app, order, snap, label="Unkalibriert", allow_confirm=False)
        self.assertFalse(ok)
        app._persist_confirmed_order.assert_not_called()

    def test_widersprechender_dialog_wird_nicht_gelernt(self):
        app = self._app()
        structural = (10, 20, 30)
        dialog = (30, 10, 20)
        snap = {
            "order": list(structural),
            "methods": {"Play-All": structural, "Menü": structural},
            "sig": "disc",
        }
        ok = RipperApp._apply_dialog_order_vote(
            app, dialog, snap, label="Test-Dialog")
        self.assertFalse(ok)
        app._persist_confirmed_order.assert_not_called()


class TestPersistenceBarrier(unittest.TestCase):

    @staticmethod
    def _verified_snapshot():
        snap = {
            "sig": "disc",
            "order": [10, 20],
            "verified_ground_truth": "preview_chain",
            "methods": {},
        }
        snap["_verified_order_proof"] = main_window._make_order_proof(
            "preview_chain", snap)
        return snap

    def test_unverified_snapshot_is_rejected_before_any_write(self):
        app = SimpleNamespace()
        self.assertFalse(RipperApp._persist_confirmed_order(
            app, {"sig": "disc", "order": [1, 2, 3]}))

    def test_proof_label_without_internal_token_is_rejected(self):
        app = SimpleNamespace()
        self.assertFalse(RipperApp._persist_confirmed_order(app, {
            "sig": "disc", "order": [1, 2, 3],
            "verified_ground_truth": "preview_chain",
        }))

    def test_verified_snapshot_requires_exact_order_readback(self):
        app = SimpleNamespace(_log=Mock())
        with patch("ripper_py.core.config.load_disc_orders_state",
                   side_effect=[(False, True, {}), (True, True, {})]), \
             patch("ripper_py.core.config.save_disc_orders") as save, \
             patch("ripper_py.core.config.record_seen_disc") as seen:
            result = RipperApp._persist_confirmed_order(
                app, self._verified_snapshot())
        self.assertFalse(result)
        save.assert_called_once_with({"disc": [10, 20]})
        seen.assert_not_called()

    def test_verified_snapshot_continues_only_after_exact_readback(self):
        app = SimpleNamespace(_log=Mock())
        with patch("ripper_py.core.config.load_disc_orders_state",
                   side_effect=[(False, True, {}),
                                (True, True, {"disc": [10, 20]})]), \
             patch("ripper_py.core.config.save_disc_orders") as save, \
             patch("ripper_py.core.config.record_seen_disc") as seen:
            result = RipperApp._persist_confirmed_order(
                app, self._verified_snapshot())
        self.assertTrue(result)
        save.assert_called_once_with({"disc": [10, 20]})
        seen.assert_called_once()

    def test_corrupt_store_is_not_replaced_by_confirmed_snapshot(self):
        app = SimpleNamespace(_log=Mock())
        with patch("ripper_py.core.config.load_disc_orders_state",
                   return_value=(True, False, {})), \
             patch("ripper_py.core.config.save_disc_orders") as save:
            result = RipperApp._persist_confirmed_order(
                app, self._verified_snapshot())
        self.assertFalse(result)
        save.assert_not_called()

    def test_late_side_effect_failure_keeps_confirmed_commit_successful(self):
        app = SimpleNamespace(_log=Mock())
        expected = {"disc": [10, 20]}
        with patch("ripper_py.core.config.load_disc_orders_state",
                   side_effect=[(False, True, {}),
                                (True, True, expected)]), \
             patch("ripper_py.core.config.save_disc_orders"), \
             patch("ripper_py.core.config.record_seen_disc",
                   side_effect=RuntimeError("late")):
            self.assertTrue(RipperApp._persist_confirmed_order(
                app, self._verified_snapshot()))


class TestContentFileBinding(unittest.TestCase):

    def test_file_replacement_invalidates_late_result(self):
        with tempfile.TemporaryDirectory() as td:
            first = Path(td) / "a.mkv"
            second = Path(td) / "b.mkv"
            first.write_bytes(b"a")
            second.write_bytes(b"b")
            app = SimpleNamespace()
            context = RipperApp._bind_content_files(
                app, [str(first), str(second)], [10, 20], "disc")
            self.assertEqual(
                RipperApp._validated_content_files(
                    app, context, [10, 20], "disc"),
                [str(first.resolve()), str(second.resolve())])
            self.assertEqual(RipperApp._validated_content_files(
                app, context, [20, 10], "disc"), [])
            first.write_bytes(b"changed")
            self.assertEqual(
                RipperApp._validated_content_files(app, context), [])

    def test_two_hardlinks_are_not_two_episodes(self):
        with tempfile.TemporaryDirectory() as td:
            first = Path(td) / "a.mkv"
            second = Path(td) / "b.mkv"
            first.write_bytes(b"same object")
            os.link(first, second)
            self.assertIsNone(RipperApp._bind_content_files(
                SimpleNamespace(), [str(first), str(second)]))

    def test_preview_does_not_lock_when_persistence_fails(self):
        app = SimpleNamespace(
            _tvid_running=True,
            _validated_content_files=lambda *_args: ["a.mkv", "b.mkv"],
            _tvid_cfg=lambda: {"key": ""},
            _cfg={"TvIdentify": "0"},
            _log=Mock(),
            _persist_confirmed_order=Mock(return_value=False),
            _titles={}, _title_order=[],
            _order_confidence="wahrscheinlich", _order_locked=False,
        )
        ok = RipperApp._preview_chain_done(
            app, ("a.mkv", "b.mkv"), ["a.mkv", "b.mkv"],
            "Serie", {"order": [10, 20], "sig": "disc"}, ".", {})
        self.assertFalse(ok)
        app._persist_confirmed_order.assert_called_once()
        self.assertFalse(app._order_locked)

    def test_stale_subtitle_matrix_never_reaches_vote(self):
        app = SimpleNamespace(
            _tvid_running=True,
            _validated_content_files=lambda *_args: [],
            _log=Mock(), _apply_dialog_order_vote=Mock())
        ok = RipperApp._full_subtitle_order_done(
            app, {"ok": True, "order": (10, 20)},
            {"order": [10, 20]}, {})
        self.assertFalse(ok)
        app._apply_dialog_order_vote.assert_not_called()


class TestWorkflowIntegration(unittest.TestCase):

    @staticmethod
    def _app(*, view="titles", titles=None, completed=False,
             render_ok=True):
        stepper = SimpleNamespace(
            update_states=Mock(return_value=render_ok))
        app = SimpleNamespace(
            _workflow_wrap=SimpleNamespace(grid=Mock(), grid_remove=Mock()),
            _workflow=stepper,
            _current_view=view,
            _title_order=list(titles or []),
            _scan_thread=None,
            _ripping=False,
            _workflow_rip_completed=completed,
            _order_confidence="wahrscheinlich",
            _workflow_state_cache=None,
        )
        return app, stepper

    def test_titles_without_scan_keeps_source_actionable(self):
        app, stepper = self._app(view="titles", titles=[])
        RipperApp._update_workflow_stepper(app)
        stepper.update_states.assert_called_once_with(
            ("attention", "disabled", "disabled"))
        self.assertEqual(app._workflow_state_cache,
                         ("attention", "disabled", "disabled"))

    def test_verified_job_marks_last_step_completed(self):
        app, stepper = self._app(
            view="ripping", titles=[1, 2], completed=True)
        RipperApp._update_workflow_stepper(app)
        stepper.update_states.assert_called_once_with(
            ("completed", "completed", "completed"))

    def test_failed_render_is_not_cached(self):
        app, stepper = self._app(
            view="source", titles=[1], render_ok=False)
        RipperApp._update_workflow_stepper(app)
        stepper.update_states.assert_called_once()
        self.assertIsNone(app._workflow_state_cache)


if __name__ == "__main__":
    unittest.main()
