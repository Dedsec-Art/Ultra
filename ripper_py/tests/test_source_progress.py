"""Headless regression tests for the source-progress UI contracts."""

import inspect
import math
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import customtkinter as ctk

from ripper_py.gui import i18n, ultra
from ripper_py.gui import theme as T
from ripper_py.gui.main_window import (
    RipperApp,
    _ScanSourceBinding,
    _SourceActivityContext,
    _callable_accepts_keyword,
    _iso_progress_view,
    _source_activity_context_matches,
)


class IsoProgressViewTests(unittest.TestCase):
    def test_valid_progress_reports_exact_fraction_and_byte_context(self):
        fraction, detail = _iso_progress_view(
            5 * 1024 * 1024, 20 * 1024 * 1024, 2.0)

        self.assertAlmostEqual(fraction, 0.25)
        self.assertIn("von", detail)
        self.assertIn("gelesen", detail)
        self.assertIn("/s", detail)
        self.assertIn("noch ca.", detail)

    def test_zero_progress_is_valid_but_does_not_invent_speed(self):
        fraction, detail = _iso_progress_view(0, 4096, 10.0)

        self.assertEqual(fraction, 0.0)
        self.assertIn("von", detail)
        self.assertIn("gelesen", detail)
        self.assertNotIn("/s", detail)
        self.assertNotIn("noch ca.", detail)

    def test_complete_progress_is_exact_and_has_no_remaining_time(self):
        fraction, detail = _iso_progress_view(4096, 4096, 1.0)

        self.assertEqual(fraction, 1.0)
        self.assertIn("von", detail)
        self.assertNotIn("noch ca.", detail)

    def test_done_above_total_never_claims_a_percentage(self):
        fraction, detail = _iso_progress_view(4097, 4096, 1.0)

        self.assertIsNone(fraction)
        self.assertIn("gelesen", detail)
        self.assertNotIn("von", detail)

    def test_invalid_values_fail_closed_and_never_raise(self):
        invalid = (
            (-1, 10, 1.0),
            (0, 0, 1.0),
            (True, 10, 1.0),
            (1, False, 1.0),
            ("1", 10, 1.0),
            (1, None, 1.0),
            (1, 10, object()),
            (1, 10, math.inf),
        )
        for done, total, elapsed in invalid:
            with self.subTest(done=done, total=total, elapsed=elapsed):
                fraction, detail = _iso_progress_view(done, total, elapsed)
                self.assertTrue(
                    fraction is None or 0.0 <= fraction <= 1.0)
                self.assertIsInstance(detail, str)
                self.assertTrue(detail)


class SourceActivityContextTests(unittest.TestCase):
    _canonical = r"C:\media\series.iso"
    _drive_value = "iso:" + _canonical

    @classmethod
    def _context(cls, **changes):
        values = {
            "serial": 4,
            "generation": 9,
            "drive_value": cls._drive_value,
            "accepted_token": "iso4:trusted",
        }
        values.update(changes)
        return _SourceActivityContext(**values)

    @classmethod
    def _app(cls, context=None, *, generation=9, drive_value=None,
             accepted_token="iso4:trusted"):
        context = context or cls._context()
        binding = _ScanSourceBinding(
            kind="iso",
            canonical=cls._canonical,
            token=accepted_token,
            generation=9,
        )
        return SimpleNamespace(
            _source_activity_context=context,
            _disc_gen=generation,
            _drive_var=SimpleNamespace(
                get=lambda: (drive_value
                             if drive_value is not None
                             else cls._drive_value)),
            _accepted_scan_binding=binding,
        )

    def test_exact_context_and_accepted_token_match(self):
        context = self._context()
        self.assertTrue(
            _source_activity_context_matches(self._app(context), context))

    def test_new_generation_invalidates_delayed_update(self):
        context = self._context()
        app = self._app(context, generation=context.generation + 1)
        self.assertFalse(_source_activity_context_matches(app, context))

    def test_drive_change_invalidates_delayed_update(self):
        context = self._context()
        app = self._app(context, drive_value="disc:D:")
        self.assertFalse(_source_activity_context_matches(app, context))

    def test_new_activity_context_invalidates_old_update(self):
        old = self._context()
        new = self._context(serial=old.serial + 1)
        app = self._app(new)
        self.assertFalse(_source_activity_context_matches(app, old))

    def test_changed_accepted_token_invalidates_update(self):
        context = self._context()
        app = self._app(context, accepted_token="iso4:other")
        self.assertFalse(_source_activity_context_matches(app, context))

    def test_missing_or_malformed_context_fails_closed(self):
        context = self._context()
        app = self._app(context)
        app._accepted_scan_binding = None
        self.assertFalse(_source_activity_context_matches(app, context))
        self.assertFalse(_source_activity_context_matches(app, object()))

    def test_stale_update_cannot_touch_newer_progress_widget(self):
        old = self._context()
        new = self._context(serial=old.serial + 1)
        app = self._app(new)
        app._source_activity_active = True
        app._source_activity_text = "new"
        app._source_progress = Mock()
        app._hdr_activity = Mock()

        self.assertFalse(RipperApp._set_source_activity(
            app, old, "old", detail="stale", progress=0.5))
        app._source_progress.set_status.assert_not_called()
        app._hdr_activity.configure.assert_not_called()
        self.assertEqual("new", app._source_activity_text)

    def test_retire_closes_only_the_operation_that_still_owns_the_slot(self):
        old = self._context()
        new = self._context(serial=old.serial + 1)
        app = self._app(new)
        app._source_activity_active = True
        app._source_activity_text = "new"
        app._source_progress = Mock()
        app._source_progress.set_status.return_value = True
        app._hdr_activity = Mock()

        self.assertFalse(RipperApp._retire_source_activity(
            app, old, "old"))
        self.assertEqual(new, app._source_activity_context)
        app._source_progress.set_status.assert_not_called()

        self.assertTrue(RipperApp._retire_source_activity(
            app, new, "verworfen", detail="Quelle geändert",
            state="warning"))
        self.assertIsNone(app._source_activity_context)
        self.assertFalse(app._source_activity_active)
        self.assertEqual("", app._source_activity_text)
        app._source_progress.set_status.assert_called_once()

    def test_hold_keeps_only_the_owned_cleanup_visibly_running(self):
        old = self._context()
        new = self._context(serial=old.serial + 1)
        app = self._app(old)
        app._source_activity_active = False
        app._source_activity_text = ""
        app._source_progress = Mock()
        app._source_progress.set_status.return_value = True
        app._hdr_activity = Mock()

        self.assertTrue(RipperApp._hold_source_activity(
            app, old, "Virtuelles Laufwerk wird sicher ausgehängt",
            detail="Windows schließt die ISO-Verbindung."))
        self.assertTrue(app._source_activity_active)
        self.assertIn("ausgehängt", app._source_activity_text)
        app._source_progress.set_status.assert_called_once_with(
            title="Virtuelles Laufwerk wird sicher ausgehängt",
            detail="Windows schließt die ISO-Verbindung.",
            progress=None, state="running")

        app._source_activity_context = new
        app._source_progress.reset_mock()
        self.assertFalse(RipperApp._hold_source_activity(
            app, old, "alte Bereinigung"))
        app._source_progress.set_status.assert_not_called()


class CallbackCompatibilityTests(unittest.TestCase):
    def test_signature_selects_legacy_handler_without_retrying_type_errors(self):
        def legacy(_error):
            return None

        def modern(_error, *, source_activity=None):
            return source_activity

        def flexible(*_args, **_kwargs):
            return None

        self.assertFalse(
            _callable_accepts_keyword(legacy, "source_activity"))
        self.assertTrue(
            _callable_accepts_keyword(modern, "source_activity"))
        self.assertTrue(
            _callable_accepts_keyword(flexible, "source_activity"))


class RipProgressSnapshotTests(unittest.TestCase):
    def test_auto_progress_note_localizes_dynamic_remaining_time(self):
        app = SimpleNamespace(
            _auto_rip=True,
            _auto_total=6,
            _auto_done=1,
            _auto_t0=100.0,
        )
        with patch(
                "ripper_py.gui.main_window.time.time",
                return_value=700.0):
            note = RipperApp._auto_progress_note(app)

        self.assertEqual(
            i18n.render_text(note, language="en"),
            "Episode 2/6 · about 50:00")
        self.assertEqual(
            i18n.render_text(note, language="de"),
            "Episode 2/6 · noch ca. 50:00")

    def test_delayed_tk_callback_renders_the_original_progress_event(self):
        callbacks = []
        progress = SimpleNamespace(
            log_line="", percent=42, phase="ISO vor Rip prüfen",
            eta_sec=10, speed_bps=8 * 1024 * 1024,
            size_bytes=20 * 1024 * 1024, elapsed_sec=3)
        app = SimpleNamespace(
            after=lambda _delay, callback: callbacks.append(callback),
            _progressbar=Mock(),
            _lbl_phase=Mock(),
            _lbl_speed=Mock(),
            _auto_rip=False,
        )

        self.assertTrue(RipperApp._on_rip_progress(app, progress))
        self.assertEqual(1, len(callbacks))
        progress.percent = 0
        progress.phase = "MakeMKV wird gestartet…"
        progress.eta_sec = 0
        progress.speed_bps = 0
        progress.size_bytes = 0
        progress.elapsed_sec = 0
        callbacks[0]()

        app._progressbar.set.assert_called_once_with(0.42)
        rendered_phase = i18n.render_text(
            app._lbl_phase.configure.call_args.kwargs["text"],
            language="de")
        self.assertIn("ISO vor Rip prüfen", rendered_phase)
        self.assertIn("42%", rendered_phase)
        self.assertNotIn("MakeMKV", rendered_phase)


class UltraProgressStatusTests(unittest.TestCase):
    @staticmethod
    def _headless_status():
        return SimpleNamespace(
            _bar=SimpleNamespace(
                stop=Mock(), start=Mock(), configure=Mock(), set=Mock()),
            _title=SimpleNamespace(configure=Mock()),
            _detail=SimpleNamespace(configure=Mock()),
            _value=SimpleNamespace(configure=Mock()),
            _fraction=ultra.UltraProgressStatus._fraction,
        )

    def test_public_api_and_closed_state_normalization(self):
        self.assertTrue(issubclass(ultra.UltraProgressStatus, ctk.CTkFrame))
        self.assertIn("set_status", vars(ultra.UltraProgressStatus))
        parameters = inspect.signature(
            ultra.UltraProgressStatus.set_status).parameters
        self.assertTrue(
            {"title", "detail", "progress", "state"}.issubset(parameters))

        for state in ultra.SOURCE_PROGRESS_STATES:
            self.assertEqual(
                ultra.normalize_source_progress_state(state.upper()), state)
            self.assertIn("label", ultra.source_progress_style(state))
        for invalid in (None, "", "unknown", object()):
            self.assertEqual(
                ultra.normalize_source_progress_state(invalid), "idle")

        changed = ultra.source_progress_style("running")
        changed["label"] = "changed"
        self.assertNotEqual(
            ultra.source_progress_style("running")["label"], "changed")

    def test_fraction_accepts_only_finite_values_in_closed_interval(self):
        fraction = ultra.UltraProgressStatus._fraction
        self.assertEqual(fraction(0), 0.0)
        self.assertEqual(fraction(0.375), 0.375)
        self.assertEqual(fraction(1), 1.0)
        for invalid in (
                -0.01, 1.01, True, None, "0.5", math.nan, math.inf,
                -math.inf, object()):
            with self.subTest(invalid=invalid):
                self.assertIsNone(fraction(invalid))

    def test_determinate_update_sets_percentage_without_animation(self):
        status = self._headless_status()

        result = ultra.UltraProgressStatus.set_status(
            status, title="ISO lesen", detail="25 von 100",
            progress=0.25, state="running")

        self.assertTrue(result)
        status._bar.stop.assert_called_once_with()
        status._bar.configure.assert_any_call(mode="determinate")
        status._bar.set.assert_called_once_with(0.25)
        status._bar.start.assert_not_called()
        status._value.configure.assert_any_call(text="25 %")

    def test_reduced_motion_uses_static_running_representation(self):
        status = self._headless_status()

        with patch.object(T, "reduced_motion", return_value=True):
            result = ultra.UltraProgressStatus.set_status(
                status, title="MakeMKV analysiert", state="running")

        self.assertTrue(result)
        status._bar.configure.assert_any_call(mode="determinate")
        status._bar.set.assert_called_once_with(0.5)
        status._bar.start.assert_not_called()
        status._value.configure.assert_any_call(
            text=ultra.source_progress_style("running")["label"])

    def test_normal_motion_uses_indeterminate_bar_for_unknown_work(self):
        status = self._headless_status()

        with patch.object(T, "reduced_motion", return_value=False):
            result = ultra.UltraProgressStatus.set_status(
                status, title="MakeMKV analysiert", state="running")

        self.assertTrue(result)
        status._bar.configure.assert_any_call(mode="indeterminate")
        status._bar.start.assert_called_once_with()

    def test_complete_state_is_always_visibly_complete(self):
        status = self._headless_status()

        result = ultra.UltraProgressStatus.set_status(
            status, title="Fertig", progress=0.1, state="complete")

        self.assertTrue(result)
        status._bar.configure.assert_any_call(mode="determinate")
        status._bar.set.assert_called_once_with(1.0)
        status._value.configure.assert_any_call(
            text=ultra.source_progress_style("complete")["label"])

    def test_widget_failure_is_contained_and_reported(self):
        status = self._headless_status()
        status._title.configure.side_effect = RuntimeError("widget gone")

        result = ultra.UltraProgressStatus.set_status(
            status, title="ISO lesen", state="running")

        self.assertFalse(result)
        self.assertGreaterEqual(status._bar.stop.call_count, 2)


class SourceProgressContrastTests(unittest.TestCase):
    def test_every_progress_state_has_three_to_one_track_contrast(self):
        for state in ultra.SOURCE_PROGRESS_STATES:
            color = ultra.source_progress_style(state)["progress_color"]
            for dark in (False, True):
                foreground = T.color_for_mode(color, dark)
                background = T.color_for_mode(T.C_BORDER, dark)
                ratio = T.contrast_ratio(foreground, background)
                with self.subTest(state=state, dark=dark):
                    self.assertIsNotNone(ratio)
                    self.assertGreaterEqual(ratio, 3.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
