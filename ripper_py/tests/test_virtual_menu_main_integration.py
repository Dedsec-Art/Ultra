"""Sicherheitsvertrag der virtuellen Menüabfrage im Hauptfenster."""

import ast
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from ripper_py.gui import main_window
from ripper_py.gui.main_window import RipperApp


class VirtualMenuMainIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = (Path(__file__).resolve().parents[1]
                    / "gui" / "main_window.py")
        cls.source = cls.path.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)

    @classmethod
    def _method(cls, name):
        for node in ast.walk(cls.tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                    and node.name == name:
                return node
        return None

    def test_vlc_menu_uses_only_guided_entry_point(self):
        guided = []
        unsafe_commands = []
        for node in ast.walk(self.tree):
            if not (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "add_command"):
                continue
            keywords = {kw.arg: kw.value for kw in node.keywords if kw.arg}
            label = keywords.get("label")
            command = keywords.get("command")
            if (isinstance(label, ast.Constant)
                    and label.value == "🧭 Virtuelle Menüabfrage (geführt)…"):
                guided.append(command)
            if (isinstance(command, ast.Attribute)
                    and command.attr == "_vlc_capture"):
                unsafe_commands.append(node.lineno)

        self.assertEqual(len(guided), 1)
        command = guided[0]
        self.assertIsInstance(command, ast.Attribute)
        self.assertIsInstance(command.value, ast.Name)
        self.assertEqual(command.value.id, "self")
        self.assertEqual(command.attr, "_virtual_menu_query")
        self.assertEqual(unsafe_commands, [])

    def test_legacy_capture_is_only_a_safe_wrapper(self):
        method = self._method("_vlc_capture")
        self.assertIsNotNone(method)
        statements = [node for node in method.body
                      if not (isinstance(node, ast.Expr)
                              and isinstance(node.value, ast.Constant)
                              and isinstance(node.value.value, str))]
        self.assertEqual(len(statements), 1)
        self.assertIsInstance(statements[0], ast.Return)
        call = statements[0].value
        self.assertIsInstance(call, ast.Call)
        self.assertIsInstance(call.func, ast.Attribute)
        self.assertEqual(call.func.attr, "_virtual_menu_query")
        self.assertEqual(call.args, [])
        self.assertEqual(call.keywords, [])

    def test_callback_delegates_lazily(self):
        dialog = ModuleType("ripper_py.gui.virtual_menu_dialog")
        dialog.open_virtual_menu_dialog = Mock(return_value=None)
        app = SimpleNamespace(_log=Mock())
        with patch.dict(sys.modules, {dialog.__name__: dialog}):
            result = RipperApp._virtual_menu_query(app)
        self.assertIsNone(result)
        dialog.open_virtual_menu_dialog.assert_called_once_with(app)

    def test_callback_swallows_even_nonstandard_failures(self):
        class DialogFailure(BaseException):
            pass

        dialog = ModuleType("ripper_py.gui.virtual_menu_dialog")
        dialog.open_virtual_menu_dialog = Mock(side_effect=DialogFailure("kaputt"))
        app = SimpleNamespace(_log=Mock())
        with patch.dict(sys.modules, {dialog.__name__: dialog}), \
             patch.object(main_window.messagebox, "showerror") as showerror:
            result = RipperApp._virtual_menu_query(app)
        self.assertIsNone(result)
        app._log.assert_called_once()
        showerror.assert_called_once()

    def test_app_close_shuts_down_virtual_menu_before_destroy(self):
        method = self._method("_on_close")
        self.assertIsNotNone(method)
        shutdown_lines = []
        destroy_lines = []
        for node in ast.walk(method):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Name) and func.id == "shutdown":
                shutdown_lines.append(node.lineno)
            if isinstance(func, ast.Attribute) and func.attr == "destroy":
                destroy_lines.append(node.lineno)
        self.assertEqual(len(shutdown_lines), 1)
        self.assertTrue(destroy_lines)
        self.assertLess(shutdown_lines[0], max(destroy_lines))


if __name__ == "__main__":
    unittest.main()
