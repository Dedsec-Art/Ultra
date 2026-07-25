"""Headless-Verträge der modernen Ultra-Darstellungskomponenten."""

import ast
import inspect
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import customtkinter as ctk

from ripper_py.gui import ultra
from ripper_py.gui import theme as T


class WorkflowModelTests(unittest.TestCase):
    def test_three_stable_steps_have_user_facing_labels(self):
        self.assertEqual(
            ultra.WORKFLOW_STEPS,
            (("source", "Quelle"),
             ("selection", "Auswahl & Reihenfolge"),
             ("ripping", "Rippen & prüfen")))

    def test_state_normalization_is_closed_and_never_throws(self):
        for state in ultra.WORKFLOW_STATES:
            self.assertEqual(ultra.normalize_workflow_state(state.upper()), state)
        for invalid in (None, "", "fertig", object()):
            self.assertEqual(ultra.normalize_workflow_state(invalid), "disabled")

        class BrokenText:
            def __str__(self):
                raise RuntimeError("kaputt")

        self.assertEqual(ultra.normalize_workflow_state(BrokenText()), "disabled")

    def test_step_resolution_accepts_keys_labels_and_safe_indices(self):
        self.assertEqual(ultra.workflow_step_key("source"), "source")
        self.assertEqual(ultra.workflow_step_key("Auswahl & Reihenfolge"),
                         "selection")
        self.assertEqual(ultra.workflow_step_key("3"), "ripping")
        self.assertEqual(ultra.workflow_step_key(0), "source")
        self.assertIsNone(ultra.workflow_step_key(99))
        self.assertIsNone(ultra.workflow_step_key(object()))

    def test_state_map_is_complete_for_mapping_sequence_and_default(self):
        self.assertEqual(
            ultra.workflow_state_map(),
            {"source": "current", "selection": "disabled",
             "ripping": "disabled"})
        self.assertEqual(
            ultra.workflow_state_map({
                "Quelle": "completed", "selection": "attention",
                "ripping": "current", "unbekannt": "completed"}),
            {"source": "completed", "selection": "attention",
             "ripping": "current"})
        self.assertEqual(
            ultra.workflow_state_map(["completed", "current", "disabled"]),
            {"source": "completed", "selection": "current",
             "ripping": "disabled"})

    def test_workflow_styles_include_redundant_text_and_are_isolated(self):
        expected = {
            "current": "Aktueller Schritt",
            "completed": "Abgeschlossen",
            "attention": "Prüfung erforderlich",
            "disabled": "Noch nicht verfügbar",
        }
        for state, text in expected.items():
            style = ultra.workflow_style(state)
            self.assertEqual(style["status_text"], text)
            self.assertTrue(style["symbol"])
            self.assertIn("text_color", style)
        changed = ultra.workflow_style("current")
        changed["status_text"] = "manipuliert"
        self.assertEqual(ultra.workflow_style("current")["status_text"],
                         "Aktueller Schritt")

    def test_failed_render_rolls_back_and_reports_false(self):
        stepper = object.__new__(ultra.WorkflowStepper)
        stepper._states = ultra.workflow_state_map()
        stepper._callbacks = {}
        stepper._on_step = None
        stepper._step_buttons = {}  # erzwingt einen echten Renderfehler
        previous = dict(stepper._states)

        self.assertFalse(stepper.set_state("source", "completed"))
        self.assertEqual(stepper._states, previous)
        self.assertFalse(stepper.update_states(
            ("completed", "current", "disabled")))
        self.assertEqual(stepper._states, previous)


class InfoBarModelTests(unittest.TestCase):
    def test_all_severities_have_explicit_text_not_only_color(self):
        expected = {
            "info": "Hinweis", "success": "Erfolg",
            "warning": "Warnung", "error": "Fehler",
        }
        for severity, label in expected.items():
            style = ultra.info_bar_style(severity)
            self.assertEqual(style["label"], label)
            self.assertTrue(style["symbol"])
            for key in ("surface", "foreground", "border"):
                self.assertIn(key, style)

    def test_unknown_severity_falls_back_to_info_and_style_is_isolated(self):
        self.assertEqual(ultra.normalize_info_severity(None), "info")
        self.assertEqual(ultra.normalize_info_severity("kritisch"), "info")
        changed = ultra.info_bar_style("error")
        changed["label"] = "manipuliert"
        self.assertEqual(ultra.info_bar_style("error")["label"], "Fehler")

    def test_infobar_has_responsive_wrap_and_action_layout(self):
        source = inspect.getsource(ultra.UltraInfoBar)
        self.assertIn('bind("<Configure>"', source)
        self.assertIn("available = max(160", source)
        self.assertIn("def _layout_actions", source)


class ReducedMotionTests(unittest.TestCase):
    def test_running_nav_pulse_stops_when_reduced_motion_is_enabled(self):
        stopped = Mock()
        fake = SimpleNamespace(
            _dot_visible=True, _pulse_after_id="timer", _stop_pulse=stopped)
        with patch.object(T, "reduced_motion", return_value=True):
            ultra.NavButton._pulse(fake)
        stopped.assert_called_once_with()


class ComponentApiTests(unittest.TestCase):
    def test_components_remain_customtkinter_frames(self):
        for component in (ultra.WorkflowStepper, ultra.UltraInfoBar,
                          ultra.EmptyState):
            self.assertTrue(issubclass(component, ctk.CTkFrame))

    def test_public_component_contracts_are_available_without_tk_root(self):
        workflow = set(vars(ultra.WorkflowStepper))
        info = set(vars(ultra.UltraInfoBar))
        empty = set(vars(ultra.EmptyState))
        self.assertTrue({"set_state", "update_states", "get_state",
                         "set_callback"}.issubset(workflow))
        self.assertTrue({"set_message", "dismiss"}.issubset(info))
        self.assertIn("set_content", empty)

        info_sig = inspect.signature(ultra.UltraInfoBar.__init__)
        for name in ("severity", "action_text", "action", "dismissible",
                     "on_close"):
            self.assertIn(name, info_sig.parameters)
        empty_sig = inspect.signature(ultra.EmptyState.__init__)
        for name in ("primary_text", "primary_action", "secondary_text",
                     "secondary_action"):
            self.assertIn(name, empty_sig.parameters)

    def test_component_methods_are_defensive_by_static_contract(self):
        source_path = (Path(__file__).resolve().parents[1]
                       / "gui" / "ultra.py")
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        required = {
            "WorkflowStepper": {"set_state", "update_states", "get_state",
                                "set_callback", "_invoke"},
            "UltraInfoBar": {"set_message", "_run_action", "dismiss"},
            "EmptyState": {"set_content", "_run_primary", "_run_secondary"},
        }
        classes = {node.name: node for node in tree.body
                   if isinstance(node, ast.ClassDef)}
        for class_name, method_names in required.items():
            methods = {node.name: node for node in classes[class_name].body
                       if isinstance(node, (ast.FunctionDef,
                                            ast.AsyncFunctionDef))}
            self.assertTrue(method_names.issubset(methods))
            for method_name in method_names:
                method = methods[method_name]
                self.assertTrue(
                    any(isinstance(node, ast.Try) for node in ast.walk(method)),
                    f"{class_name}.{method_name} braucht einen defensiven Try")


class ProgressContrastTests(unittest.TestCase):
    def test_progress_on_dark_track_meets_non_text_contrast(self):
        ratio = T.contrast_ratio(T.C_PROGRESS_ON_DARK, T.C_DARK2)
        self.assertIsNotNone(ratio)
        self.assertGreaterEqual(ratio, 3.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
