"""Small Windows smoke tests for localized CustomTkinter presentation."""

import os
import unittest
from unittest.mock import patch

from ripper_py.gui import i18n
from ripper_py.gui import localized_ctk as ctk
from ripper_py.gui import localized_tk as tk


@unittest.skipUnless(os.name == "nt", "Ultra's graphical runtime is Windows")
class TestLocalizedWidgets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = ctk.CTk()
            cls.root.withdraw()
        except Exception as exc:
            raise unittest.SkipTest(f"Tk root unavailable: {exc}")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def tearDown(self):
        i18n.set_language("de")

    def test_existing_label_refreshes_in_both_directions(self):
        with patch.dict(
                i18n.ENGLISH_TRANSLATIONS,
                {"Testquelle": "Test source"}, clear=False):
            i18n.set_language("de")
            label = ctk.CTkLabel(self.root, text="Testquelle")
            self.assertEqual(label.cget("text"), "Testquelle")
            i18n.set_language("en")
            self.root.update_idletasks()
            self.assertEqual(label.cget("text"), "Test source")
            i18n.set_language("de")
            self.root.update_idletasks()
            self.assertEqual(label.cget("text"), "Testquelle")
            label.destroy()

    def test_raw_data_label_never_translates_external_value(self):
        i18n.set_language("en")
        label = ctk.CTkLabel(
            self.root, text="Film", localize=False)
        self.assertEqual(label.cget("text"), "Film")
        i18n.set_language("de")
        i18n.set_language("en")
        self.assertEqual(label.cget("text"), "Film")
        label.configure(text="Serie")
        self.assertEqual(label.cget("text"), "Serie")
        label.configure(text="Keine Disc", localize=True)
        self.assertEqual(label.cget("text"), "No Disc")
        label.destroy()

    def test_option_menu_keeps_canonical_business_value(self):
        i18n.set_language("en")
        variable = ctk.StringVar(master=self.root, value="Film")
        selected = []
        callback = selected.append
        menu = ctk.CTkOptionMenu(
            self.root, values=["Film", "Serie", "Anime"],
            variable=variable, command=callback)

        self.assertEqual(menu.get(), "Film")
        self.assertEqual(variable.get(), "Film")
        self.assertEqual(menu.cget("values"), ["Film", "Serie", "Anime"])
        self.assertIs(menu.cget("variable"), variable)
        self.assertIs(menu.cget("command"), callback)
        self.assertEqual(menu._current_value, "Movie")
        menu._dropdown_callback("Series")
        self.assertEqual(menu.get(), "Serie")
        self.assertEqual(variable.get(), "Serie")
        self.assertEqual(selected, ["Serie"])
        menu.destroy()

    def test_segmented_button_translates_display_not_mode_variable(self):
        i18n.set_language("en")
        variable = ctk.StringVar(master=self.root, value="Film")
        selected = []
        segment = ctk.CTkSegmentedButton(
            self.root, values=["Film", "Serie", "Anime"],
            variable=variable, command=selected.append)

        self.assertEqual(segment.get(), "Film")
        self.assertEqual(variable.get(), "Film")
        self.assertEqual(
            segment.cget("values"), ["Film", "Serie", "Anime"])
        self.assertEqual(segment._current_value, "Movie")
        segment.set("Serie")
        self.assertEqual(segment.get(), "Serie")
        self.assertEqual(variable.get(), "Serie")
        self.assertEqual(segment._current_value, "Series")
        segment.destroy()

    def test_combo_box_keeps_canonical_values_and_callback(self):
        i18n.set_language("en")
        variable = ctk.StringVar(master=self.root, value="Film")
        selected = []
        combo = ctk.CTkComboBox(
            self.root, values=["Film", "Serie", "Anime"],
            variable=variable, command=selected.append)

        self.assertEqual(combo.cget("values"), ["Film", "Serie", "Anime"])
        self.assertEqual(combo.get(), "Film")
        self.assertEqual(variable.get(), "Film")
        self.assertEqual(combo._i18n_display_variable.get(), "Movie")
        combo._dropdown_callback("Series")
        self.assertEqual(combo.get(), "Serie")
        self.assertEqual(variable.get(), "Serie")
        self.assertEqual(combo._i18n_display_variable.get(), "Series")
        self.assertEqual(selected, ["Serie"])
        combo.destroy()

    def test_editable_combo_syncs_typed_value_to_business_variable(self):
        i18n.set_language("en")
        variable = ctk.StringVar(master=self.root, value="Film")
        combo = ctk.CTkComboBox(
            self.root, values=["Film", "Serie"], variable=variable)

        combo._i18n_display_variable.set("My custom title")
        self.root.update_idletasks()

        self.assertEqual(combo.get(), "My custom title")
        self.assertEqual(variable.get(), "My custom title")
        combo.destroy()

    def test_choice_collision_never_selects_wrong_canonical_value(self):
        i18n.set_language("en")
        variable = ctk.StringVar(master=self.root, value="Film")
        selected = []
        menu = ctk.CTkOptionMenu(
            self.root,
            values=["Film", "Movie"],
            localize_values={"Film"},
            variable=variable,
            command=selected.append)

        self.assertEqual(
            menu._dropdown_menu.cget("values"),
            ["Movie", "Movie (Custom)"])
        menu._dropdown_callback("Movie")
        self.assertEqual(variable.get(), "Film")
        menu._dropdown_callback("Movie (Custom)")
        self.assertEqual(variable.get(), "Movie")
        self.assertEqual(selected, ["Film", "Movie"])
        menu.set("Movie")
        self.assertEqual(variable.get(), "Movie")
        menu.destroy()

    def test_raw_choice_values_are_never_translated(self):
        i18n.set_language("en")
        combo = ctk.CTkComboBox(
            self.root, values=["Film", "Serie"], localize_values=False)
        self.assertEqual(combo._i18n_choice_displays, ["Film", "Serie"])
        combo.destroy()

    def test_native_menu_refreshes_live(self):
        with patch.dict(
                i18n.ENGLISH_TRANSLATIONS,
                {"Testmenü": "Test Menu"}, clear=False):
            i18n.set_language("de")
            menu = tk.Menu(self.root, tearoff=False)
            menu.add_command(label="Testmenü")
            self.assertEqual(menu.entrycget(0, "label"), "Testmenü")
            i18n.set_language("en")
            self.root.update_idletasks()
            self.assertEqual(menu.entrycget(0, "label"), "Test Menu")
            menu.destroy()

    def test_native_report_text_translates_only_reviewed_lines(self):
        with patch.dict(
                i18n.ENGLISH_TRANSLATIONS,
                {"Geprüfte Zeile": "Reviewed Line"}, clear=False):
            i18n.set_language("en")
            report = tk.Text(self.root)
            report.insert("end", "Geprüfte Zeile\nDiscName-42\n")
            self.assertEqual(
                report.get("1.0", "end-1c"),
                "Reviewed Line\nDiscName-42\n")
            report.configure(state="disabled")
            report.insert("end", "Must not appear")
            i18n.set_language("de")
            self.assertEqual(
                report.get("1.0", "end-1c"),
                "Geprüfte Zeile\nDiscName-42\n")
            i18n.set_language("en")
            self.assertEqual(
                report.get("1.0", "end-1c"),
                "Reviewed Line\nDiscName-42\n")
            report.destroy()

    def test_native_report_renders_localized_and_raw_fragments(self):
        with patch.dict(
                i18n.ENGLISH_TRANSLATIONS,
                {" – zuletzt ": " – last seen "}, clear=False):
            i18n.set_language("en")
            report = tk.Text(self.root)
            report.insert(
                "end",
                i18n.localized_text(
                    i18n.raw_text("DiscName-42"),
                    " – zuletzt ",
                    i18n.raw_text("2026-07-25")))
            self.assertEqual(
                report.get("1.0", "end-1c"),
                "DiscName-42 – last seen 2026-07-25")
            report.configure(state="disabled")
            i18n.set_language("de")
            self.assertEqual(
                report.get("1.0", "end-1c"),
                "DiscName-42 – zuletzt 2026-07-25")
            report.destroy()


if __name__ == "__main__":
    unittest.main(verbosity=2)
