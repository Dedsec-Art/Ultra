"""Pure localization contracts: safe fallback, formatting and live refresh."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ripper_py.gui import i18n
from ripper_py.core import presets


class _BrokenText:
    def __str__(self):
        raise RuntimeError("must stay contained")


class _Refresher:
    def __init__(self):
        self.calls = 0

    def _refresh_language(self):
        self.calls += 1


class TestLanguageNormalization(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("de")

    def test_supported_codes_and_labels_are_normalized(self):
        for value in ("en", "EN", "en-US", "en_US", "English", "Englisch"):
            self.assertEqual(i18n.normalize_language(value), "en")
        for value in ("de", "DE-de", "Deutsch", "German", "deu"):
            self.assertEqual(i18n.normalize_language(value), "de")

    def test_unknown_values_fail_closed_to_german(self):
        for value in (None, "", "fr", object(), _BrokenText()):
            self.assertEqual(i18n.normalize_language(value), "de")

    def test_setting_language_refreshes_only_on_real_change(self):
        refresher = _Refresher()
        self.assertTrue(i18n.register_refresher(refresher))
        i18n.set_language("de")
        self.assertEqual(refresher.calls, 0)
        self.assertEqual(i18n.set_language("en"), "en")
        self.assertEqual(refresher.calls, 1)
        i18n.set_language("EN_us")
        self.assertEqual(refresher.calls, 1)
        i18n.unregister_refresher(refresher)


class TestTranslationFallback(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("de")

    def test_exact_translation_and_german_fallback(self):
        with patch.dict(
                i18n.ENGLISH_TRANSLATIONS,
                {"Quellentest": "Source test"}, clear=False):
            self.assertEqual(
                i18n.translate_text("Quellentest", language="en"),
                "Source test")
            self.assertEqual(
                i18n.translate_text("Quellentest", language="de"),
                "Quellentest")
            self.assertEqual(
                i18n.translate_text("Unbekannter Disc-Titel", language="en"),
                "Unbekannter Disc-Titel")

    def test_named_formatting_happens_exactly_once(self):
        key = "Datei {name} enthält {count} Titel"
        with patch.dict(
                i18n.ENGLISH_TRANSLATIONS,
                {key: "File {name} contains {count} titles"}, clear=False):
            self.assertEqual(
                i18n.tr(
                    key, language="en", name="{raw}.mkv", count=3),
                "File {raw}.mkv contains 3 titles")
            self.assertEqual(
                i18n.tr(key, language="en", name="x.mkv"),
                key)

    def test_reviewed_regex_translation_handles_runtime_values(self):
        rules = ((r"^Schritt (?P<step>\d+) von (?P<total>\d+)$",
                  r"Step \g<step> of \g<total>"),)
        with patch.object(i18n, "REGEX_TRANSLATIONS", rules):
            self.assertEqual(
                i18n.translate_text("Schritt 2 von 7", language="en"),
                "Step 2 of 7")
            self.assertEqual(
                i18n.translate_text("Schritt zwei von sieben", language="en"),
                "Schritt zwei von sieben")

    def test_specific_regex_beats_an_earlier_generic_prefix_rule(self):
        rules = (
            (r"^Fertig: (?P<label>[\s\S]+)$",
             r"Complete: \g<label>"),
            (r"^Fertig: (?P<done>\d+)/(?P<total>\d+) Standbilder\.$",
             r"Complete: \g<done>/\g<total> still images."),
        )
        with patch.object(i18n, "REGEX_TRANSLATIONS", rules):
            self.assertEqual(
                i18n.translate_text(
                    "Fertig: 3/6 Standbilder.", language="en"),
                "Complete: 3/6 still images.")

    def test_regex_prefix_index_handles_escaped_control_characters(self):
        rules = ((r"^\aEND$", "Bell end"),)
        with patch.object(i18n, "REGEX_TRANSLATIONS", rules):
            self.assertEqual(
                i18n.translate_text("\aEND", language="en"),
                "Bell end")

    def test_hostile_values_and_bad_catalog_entries_never_raise(self):
        with patch.object(
                i18n, "REGEX_TRANSLATIONS",
                ((r"(", "broken"), (r"^Hallo$", r"\g<missing>"))):
            self.assertEqual(i18n.translate_text(_BrokenText(), "en"), "")
            self.assertEqual(i18n.translate_text("Hallo", "en"), "Hallo")

    def test_dialog_wrapper_translates_and_never_invokes_twice(self):
        original = Mock(side_effect=RuntimeError("native dialog failed"))
        wrapped = i18n._localized_dialog_call(original)
        with patch.dict(
                i18n.ENGLISH_TRANSLATIONS,
                {"Titel": "Title", "Nachricht": "Message"},
                clear=False):
            i18n.set_language("en")
            self.assertIsNone(wrapped("Titel", "Nachricht"))
        original.assert_called_once_with("Title", "Message")

    def test_raw_text_never_translates_even_when_it_matches_ui_copy(self):
        with patch.dict(
                i18n.ENGLISH_TRANSLATIONS,
                {"Film": "Movie", "Fehler": "Error"}, clear=False):
            i18n.set_language("en")
            self.assertEqual(i18n.render_text(i18n.raw_text("Film")), "Film")
            self.assertEqual(
                i18n.render_text(i18n.localized_text(
                    "Fehler", ": ", i18n.raw_text("Film"))),
                "Error: Film")

    def test_dialog_wrapper_unwraps_raw_external_message(self):
        original = Mock(return_value="ok")
        wrapped = i18n._localized_dialog_call(original)
        with patch.dict(
                i18n.ENGLISH_TRANSLATIONS,
                {"Fehler": "Error", "Film": "Movie"}, clear=False):
            i18n.set_language("en")
            self.assertEqual(
                wrapped("Fehler", i18n.raw_text("Film")), "ok")
        original.assert_called_once_with("Error", "Film")

    def test_mixed_legacy_error_provenance_uses_reviewed_catalog_only(self):
        with patch.dict(
                i18n.ENGLISH_TRANSLATIONS,
                {"Interner Fehler": "Internal error"}, clear=False):
            reviewed = i18n.reviewed_text_or_raw("Interner Fehler")
            external = i18n.reviewed_text_or_raw("opaque tool failure")

        self.assertIsInstance(reviewed, str)
        self.assertNotIsInstance(reviewed, i18n.RawText)
        self.assertIsInstance(external, i18n.RawText)
        self.assertEqual(str(external), "opaque tool failure")


class TestLanguageIsolation(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("de")

    def test_rip_presets_never_capture_or_apply_ui_language(self):
        current = {
            "Language": "en", "TranscodeCodec": "hevc_nvenc"}
        captured = presets.current_as_preset(
            current, base={"Language": "de", "TranscodeCodec": "x265"})
        self.assertEqual(captured, {"TranscodeCodec": "hevc_nvenc"})
        self.assertEqual(
            presets.validate_preset(
                {"Language": "en", "AutoTranscode": "1"},
                allowed={"Language"}),
            {})
        self.assertEqual(
            presets.apply_preset(
                {"Language": "de"}, {"Language": "en"}),
            {"Language": "de"})

    def test_disc_business_logic_never_reads_localized_label(self):
        from ripper_py.gui.main_window import RipperApp

        label = Mock()
        app = SimpleNamespace(_disc_name="", _lbl_disc_name=label)
        with patch(
                "ripper_py.gui.main_window.messagebox.showinfo") as showinfo:
            RipperApp._auto_fill_from_disc(app)

        label.cget.assert_not_called()
        showinfo.assert_called_once()

    def test_existing_batch_log_is_rendered_in_current_language(self):
        from ripper_py.gui.batch_window import BatchPanel

        log = Mock()
        panel = SimpleNamespace(
            _log=log, _log_lines=[("12:00:00", "Testmeldung")])
        with patch.dict(
                i18n.ENGLISH_TRANSLATIONS,
                {"Testmeldung": "Test message"}, clear=False):
            i18n.set_language("en")
            BatchPanel._render_log(panel)

        log.insert.assert_called_once_with(
            "end", "[12:00:00] Test message\n")


if __name__ == "__main__":
    unittest.main(verbosity=2)
