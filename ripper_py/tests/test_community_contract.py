"""Verträge für die öffentliche Community-Zusammenarbeit."""

import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]


class TestCommunityContract(unittest.TestCase):
    def test_readme_verlinkt_alle_community_einstiege(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        for expected in (
                "(README.en.md)",
                "https://github.com/Dedsec-Art/Ultra/discussions",
                "https://github.com/Dedsec-Art/Ultra/issues/new/choose",
                "https://github.com/Dedsec-Art/Ultra/pulls",
                "(CONTRIBUTING.md)",
                "(CODE_OF_CONDUCT.md)",
                "(SECURITY.md)"):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

    def test_englische_dokumentation_ist_vollstaendig_verlinkt(self):
        pairs = (
            ("README.en.md", "README.md"),
            ("ANLEITUNG.en.md", "ANLEITUNG.md"),
            ("CHANGELOG.en.md", "CHANGELOG.md"),
            ("CONTRIBUTING.en.md", "CONTRIBUTING.md"),
            ("SECURITY.en.md", "SECURITY.md"),
            ("SUPPORT.en.md", "SUPPORT.md"),
            ("CODE_OF_CONDUCT.en.md", "CODE_OF_CONDUCT.md"),
        )
        for english, german in pairs:
            with self.subTest(document=english):
                text = (ROOT / english).read_text(encoding="utf-8")
                self.assertIn(f"({german})", text)
        readme = (ROOT / "README.en.md").read_text(encoding="utf-8")
        for expected in (
                "(ANLEITUNG.en.md)",
                "(CONTRIBUTING.en.md)",
                "(CODE_OF_CONDUCT.en.md)",
                "(SECURITY.en.md)",
                "https://github.com/Dedsec-Art/Ultra/discussions",
                "https://github.com/Dedsec-Art/Ultra/issues/new/choose",
                "https://github.com/Dedsec-Art/Ultra/pulls"):
            with self.subTest(expected=expected):
                self.assertIn(expected, readme)

    def test_security_verweist_auf_vertrauliches_meldeformular(self):
        url = ("https://github.com/Dedsec-Art/Ultra/"
               "security/advisories/new")
        for document in ("SECURITY.md", "SECURITY.en.md"):
            with self.subTest(document=document):
                text = (ROOT / document).read_text(encoding="utf-8")
                self.assertIn(url, text)

    def test_codeowners_fordert_review_des_projektinhabers_an(self):
        text = (ROOT / ".github" / "CODEOWNERS").read_text(
            encoding="utf-8")
        rules = {
            line.strip() for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        }
        self.assertIn("* @Dedsec-Art", rules)
        self.assertIn("/.github/ @Dedsec-Art", rules)

    def test_release_notes_kategorisieren_community_beitraege(self):
        data = yaml.safe_load(
            (ROOT / ".github" / "release.yml").read_text(encoding="utf-8"))
        changelog = data["changelog"]
        self.assertIn("skip-changelog", changelog["exclude"]["labels"])
        categories = changelog["categories"]
        labels = {
            label
            for category in categories
            for label in category["labels"]
        }
        self.assertTrue(
            {"enhancement", "bug", "documentation", "dependencies",
             "github_actions", "*"} <= labels)
        self.assertEqual(categories[-1]["labels"], ["*"])

    def test_reihenfolge_formular_hat_strenge_datenschutz_wachen(self):
        path = (ROOT / ".github" / "ISSUE_TEMPLATE"
                / "order_detection.yml")
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertTrue({"bug", "order-detection"} <= set(data["labels"]))
        body = data["body"]
        ids = {item.get("id") for item in body}
        self.assertTrue(
            {"version", "source", "confidence", "observed", "expected",
             "evidence", "privacy"} <= ids)
        privacy = next(item for item in body if item.get("id") == "privacy")
        options = privacy["attributes"]["options"]
        self.assertGreaterEqual(len(options), 2)
        self.assertTrue(all(option.get("required") is True
                            for option in options))
        rendered = path.read_text(encoding="utf-8").casefold()
        for warning in (
                "keine disc-namen", "persönlichen pfade",
                "vollständigen logs", "keine urheberrechtlich"):
            with self.subTest(warning=warning):
                self.assertIn(warning, rendered)
        for english_warning in (
                "episode-order detection", "personal paths",
                "complete logs", "copyrighted media"):
            with self.subTest(english_warning=english_warning):
                self.assertIn(english_warning, rendered)

    def test_support_verweist_auf_diskussionen_issues_und_security(self):
        text = (ROOT / "SUPPORT.md").read_text(encoding="utf-8")
        self.assertIn("/discussions", text)
        self.assertIn("/issues/new/choose", text)
        self.assertIn("(CONTRIBUTING.md)", text)
        self.assertIn("(SECURITY.md)", text)


if __name__ == "__main__":
    unittest.main()
