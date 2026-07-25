"""Vertraege des Ultra-Designsystems ohne grafischen Tk-Test-Root."""

import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

from ripper_py.gui import ultra
from ripper_py.gui import theme as T
from ripper_py.gui.main_window import RipperApp


class ThemeContrastTests(unittest.TestCase):
    def assertContrast(self, foreground, background, minimum=4.5):
        ratio = T.contrast_ratio(foreground, background)
        self.assertIsNotNone(ratio)
        self.assertGreaterEqual(
            ratio, minimum,
            f"{foreground} auf {background}: {ratio:.2f}:1 < {minimum}:1")

    def test_wcag_rechenbeispiel_und_ungueltige_eingaben(self):
        self.assertAlmostEqual(T.contrast_ratio("#000000", "#FFFFFF"),
                               21.0, places=6)
        for invalid in (None, "", "red", "#12", object()):
            self.assertIsNone(T.relative_luminance(invalid))
            self.assertIsNone(T.contrast_ratio(invalid, "#FFFFFF"))

    def test_standardtext_auf_hellen_und_dunklen_flaechen(self):
        for dark in (False, True):
            card = T.color_for_mode(T.C_CARD, dark)
            for token in (T.C_INK, T.C_INK2, T.C_MUTED):
                self.assertContrast(T.color_for_mode(token, dark), card)

    def test_semantische_soft_flaechen_haben_aa_textkontrast(self):
        pairs = (
            (T.C_ACCENT_INK, T.C_ACCENT_SOFT),
            (T.C_SUCCESS_INK, T.C_SUCCESS_SOFT),
            (T.C_WARNING_INK, T.C_WARN_BG),
            (T.C_DANGER_INK, T.C_DANGER_SOFT),
        )
        for dark in (False, True):
            for foreground, background in pairs:
                self.assertContrast(T.color_for_mode(foreground, dark),
                                    T.color_for_mode(background, dark))

    def test_im_hauptfenster_verwendete_statusfarben_sind_auf_ultra_flaechen_aa(self):
        surfaces = (T.C_WINDOW, T.C_PAPER, T.C_CARD, T.C_CARD2,
                    T.C_SIDEBAR, T.C_FIELD)
        text_tokens = (T.C_GRAY, T.C_ORANGE, T.C_MUTED,
                       T.C_ACCENT_INK, T.C_SUCCESS_INK,
                       T.C_WARNING_INK, T.C_DANGER_INK)
        for dark in (False, True):
            for token in text_tokens:
                for surface in surfaces:
                    self.assertContrast(
                        T.color_for_mode(token, dark),
                        T.color_for_mode(surface, dark))
        dark_panel = "#0f141c"
        self.assertContrast(T.color_for_mode(T.C_INK_HEAD, True), dark_panel)
        self.assertContrast(T.color_for_mode(T.C_MUTED, True), dark_panel)

    def test_protokollfarben_haben_auf_ihrer_papierflaeche_aa(self):
        for dark, tags in ((False, T.LOG_TAGS_LIGHT),
                           (True, T.LOG_TAGS_DARK)):
            background = T.color_for_mode(T.C_PAPER, dark)
            for color in tags.values():
                self.assertContrast(color, background)

    def test_medientyp_segmentzustande_haben_eine_gemeinsame_aa_textfarbe(self):
        for dark in (False, True):
            foreground = T.color_for_mode(T.C_INK, dark)
            for surface in (T.C_CARD2, T.C_HOVER, T.C_ACCENT_BORDER,
                            T.C_ACCENT_SOFT):
                self.assertContrast(
                    foreground, T.color_for_mode(surface, dark))

    def test_solide_aktionen_haben_aa_textkontrast(self):
        self.assertContrast(T.C_ON_ACCENT, T.C_ACCENT)
        self.assertContrast(T.C_ON_SUCCESS, T.C_GREEN)
        self.assertContrast(T.C_ON_DANGER, T.C_DANGER_SOLID)
        for dark in (False, True):
            self.assertContrast(T.C_ON_ACCENT,
                                T.color_for_mode(T.C_TEAL, dark))
        self.assertContrast(T.C_ON_ACCENT, T.C_TEAL_H)

    def test_fokusring_hat_auf_flaechen_und_akzent_mindestens_drei_zu_eins(self):
        for dark in (False, True):
            focus = T.color_for_mode(T.C_FOCUS, dark)
            for surface in (T.C_WINDOW, T.C_PAPER, T.C_CARD, T.C_SIDEBAR):
                self.assertContrast(focus, T.color_for_mode(surface, dark), 3.0)
            self.assertContrast(focus, T.C_ACCENT, 3.0)


class ThemeTokenTests(unittest.TestCase):
    def test_abstandsrampe_ist_monoton_und_basiert_auf_vier_pixeln(self):
        values = list(T.SPACING.values())
        self.assertEqual(values, sorted(values))
        self.assertEqual(T.S_4, 4)
        self.assertEqual(T.S_8, 2 * T.S_4)
        self.assertEqual(T.S_16, 4 * T.S_4)

    def test_interaktive_mindesthoehen_erfuellen_wcag_22(self):
        self.assertGreaterEqual(T.CONTROL_HEIGHT_SM, T.TARGET_MIN)
        self.assertGreaterEqual(T.CONTROL_HEIGHT_MD, T.TARGET_MIN)
        self.assertGreaterEqual(T.CONTROL_HEIGHT_LG, T.TARGET_MIN)
        self.assertGreaterEqual(T.TARGET_RECOMMENDED, T.TARGET_MIN)

    def test_windows_typorampe_ist_hierarchisch(self):
        ramp = (T.TYPE_CAPTION, T.TYPE_BODY, T.TYPE_BODY_LARGE,
                T.TYPE_SUBTITLE, T.TYPE_TITLE, T.TYPE_LARGE_TITLE)
        self.assertEqual(ramp, tuple(sorted(ramp)))
        self.assertEqual(T.TYPE_BODY, 14)

    def test_reduced_motion_api_ist_idempotent_und_wirft_nie(self):
        try:
            T.set_reduced_motion(True)
            self.assertTrue(T.reduced_motion())
            T.set_reduced_motion(0)
            self.assertFalse(T.reduced_motion())
            T.set_reduced_motion(object())
            self.assertTrue(T.reduced_motion())
        finally:
            T.set_reduced_motion(False)


class UltraComponentContractTests(unittest.TestCase):
    def test_button_varianten_sind_vollstaendig_und_isoliert(self):
        for variant in ("primary", "secondary", "subtle", "danger"):
            style = ultra.button_style(variant)
            self.assertIn("fg_color", style)
            self.assertIn("hover_color", style)
            self.assertIn("text_color", style)
        changed = ultra.button_style("primary")
        changed["fg_color"] = "#000000"
        self.assertEqual(ultra.button_style("primary")["fg_color"],
                         T.C_ACCENT)

    def test_unbekannte_button_variante_faellt_sicher_zurueck(self):
        self.assertEqual(ultra.button_style("unbekannt"),
                         ultra.button_style("secondary"))
        self.assertEqual(ultra.button_style(None),
                         ultra.button_style("secondary"))

    def test_interaktive_klassen_bleiben_customtkinter_kompatibel(self):
        import customtkinter as ctk
        self.assertTrue(issubclass(ultra.UltraButton, ctk.CTkButton))
        self.assertTrue(issubclass(ultra.UltraSwitch, ctk.CTkSwitch))
        self.assertTrue(issubclass(ultra.UltraEntry, ctk.CTkEntry))


class MainWindowButtonMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (Path(__file__).resolve().parents[1]
                  / "gui" / "main_window.py").read_text(encoding="utf-8")
        cls.source = source
        cls.tree = ast.parse(source)

    @staticmethod
    def _qualified_call(node, owner, name):
        return (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == name
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == owner)

    def test_ab_migrationsgrenze_bleibt_keine_rohe_ctk_schaltflaeche(self):
        raw = [node.lineno for node in ast.walk(self.tree)
               if getattr(node, "lineno", 0) >= 2500
               and self._qualified_call(node, "ctk", "CTkButton")]
        self.assertEqual(raw, [])

    def test_migrierte_explizite_buttonhoehen_sind_mindestens_32(self):
        names = {"UltraButton", "primary_button", "ghost_button",
                 "subtle_button", "danger_button"}
        migrated = []
        too_small = []
        for node in ast.walk(self.tree):
            if getattr(node, "lineno", 0) < 2500:
                continue
            if not (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "ultra"
                    and node.func.attr in names):
                continue
            migrated.append(node.lineno)
            height = next((kw.value for kw in node.keywords
                           if kw.arg == "height"), None)
            if (isinstance(height, ast.Constant)
                    and isinstance(height.value, (int, float))
                    and height.value < 32):
                too_small.append((node.lineno, height.value))
        # Der gefuehrte Disc-Menue-Dialog lebt in virtual_menu_dialog.py.
        # Zusaetzlich wurden die zwei nicht beweisbaren Uebernahmeaktionen
        # fuer rohe BDJO-/libbluray-Diagnosedaten bewusst entfernt.
        self.assertGreaterEqual(len(migrated), 29)
        self.assertEqual(too_small, [])

    def test_escape_bindings_schliessen_nur_den_dialog(self):
        bindings = []
        for node in ast.walk(self.tree):
            if getattr(node, "lineno", 0) < 2500:
                continue
            if not (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "bind"
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and node.args[0].value == "<Escape>"):
                continue
            bindings.append(node)
        # Der alte VLC-Mitschnitt-Dialog wurde durch das eigene, zustandsvolle
        # Virtual-Menu-Modul ersetzt. Dessen sichere Close-Logik wird dort
        # separat getestet; im Hauptfenster verbleiben dreizehn Alt-Dialoge.
        self.assertEqual(len(bindings), 13)
        for binding in bindings:
            self.assertGreaterEqual(len(binding.args), 2)
            callback = binding.args[1]
            self.assertIsInstance(callback, ast.Lambda)
            body = callback.body
            self.assertTrue(
                isinstance(body, ast.Call)
                and isinstance(body.func, ast.Attribute)
                and body.func.attr == "destroy"
                and not body.args and not body.keywords,
                f"Escape darf nur schliessen (Zeile {binding.lineno})")

    def test_solide_erfolgsfarbe_wird_nicht_als_normaler_text_verwendet(self):
        risky = []
        actually_used = set()
        for node in ast.walk(self.tree):
            if not isinstance(node, ast.Call):
                continue
            for keyword in node.keywords:
                if keyword.arg != "text_color":
                    continue
                if isinstance(keyword.value, ast.Name):
                    actually_used.add(keyword.value.id)
                    if keyword.value.id == "C_SUCCESS":
                        risky.append(node.lineno)
        self.assertIn("C_GRAY", actually_used)
        self.assertIn("C_ORANGE", actually_used)
        self.assertEqual(risky, [])

    def test_medientyp_segment_definiert_effektive_farben_explizit(self):
        calls = [
            node for node in ast.walk(self.tree)
            if self._qualified_call(node, "ctk", "CTkSegmentedButton")
        ]
        self.assertEqual(len(calls), 1)
        keywords = {item.arg: ast.unparse(item.value)
                    for item in calls[0].keywords if item.arg}
        self.assertEqual(keywords.get("text_color"), "C_INK")
        self.assertEqual(keywords.get("unselected_color"), "C_CARD2")
        self.assertEqual(keywords.get("selected_color"),
                         "ultra_theme.C_ACCENT_BORDER")
        self.assertEqual(keywords.get("selected_hover_color"),
                         "ultra_theme.C_ACCENT_SOFT")

    def test_medientyp_hat_einen_redundanten_textindikator(self):
        self.assertIn("_mode_state_label", self.source)
        self.assertGreaterEqual(self.source.count("✓ Ausgewählt:"), 2)


class LazyViewLayeringTests(unittest.TestCase):
    def test_lazy_build_raises_the_current_view_again(self):
        events = []

        class _View:
            def tkraise(self):
                events.append("raise-source")

        app = SimpleNamespace(
            _current_view="source",
            _views={"source": _View()},
            winfo_exists=lambda: True,
            update_idletasks=lambda: events.append("flush"),
            _resume_ctk_flushes=lambda: events.append("resume"),
            _render_log=lambda: events.append("render-log"),
            _on_mode_change=lambda: events.append("mode"),
            _check_crash_recovery=lambda: None,
            _start_scan=lambda: None,
            _update_nav_state=lambda: None,
            _poll_drives=lambda: None,
            _watch_tick=lambda: None,
        )
        for name in ("titles", "rip", "queue", "history", "settings"):
            setattr(
                app, f"_build_view_{name}",
                lambda name=name: events.append(f"build-{name}"))

        scheduled = []

        def _after(delay, callback):
            if delay == 15:
                callback()
            else:
                scheduled.append((delay, callback))

        app.after = _after
        RipperApp._build_remaining_views(app)

        self.assertEqual(
            [item for item in events if item.startswith("build-")],
            ["build-titles", "build-rip", "build-queue",
             "build-history", "build-settings"])
        self.assertEqual(events.count("raise-source"), 1)
        self.assertLess(events.index("resume"), events.index("raise-source"))
        self.assertEqual([delay for delay, _callback in scheduled],
                         [200, 500, 900, 5000, 15000])


if __name__ == "__main__":
    unittest.main()
