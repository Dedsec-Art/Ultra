"""Vertraege fuer reproduzierbare Windows-Installation und Builds."""

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUNTIME_REQUIREMENTS = {"customtkinter", "pillow", "requests", "numpy", "pyyaml"}


class TestSetupContract(unittest.TestCase):
    def test_root_setup_nutzt_isolierte_gehashte_lockdatei(self):
        text = (ROOT / "Ultra setup.bat").read_text(
            encoding="utf-8", errors="replace").lower()
        self.assertIn("-m venv --clear", text)
        self.assertIn("--require-hashes", text)
        self.assertIn("--only-binary=:all:", text)
        self.assertIn("ripper_py\\requirements.lock", text)
        self.assertIn("(3,10)", text)
        self.assertIn("(3,15)", text)

    def test_paket_setup_delegiert_an_den_geprueften_einstieg(self):
        text = (ROOT / "ripper_py" / "setup.bat").read_text(
            encoding="utf-8", errors="replace").lower()
        self.assertIn("ultra setup.bat", text)

    def test_alle_startvarianten_nutzen_die_isolierte_umgebung(self):
        for name in ("Ultra starten.bat", "Ultra DEBUG.bat",
                     "BDMV analysieren.bat", "Disc identifizieren.bat"):
            with self.subTest(name=name):
                text = (ROOT / name).read_text(
                    encoding="utf-8", errors="replace").lower()
                self.assertIn(".venv\\scripts\\python", text)

    def test_requirements_enthaelt_alle_importierten_laufzeitpakete(self):
        lines = (ROOT / "ripper_py" / "requirements.txt").read_text(
            encoding="utf-8").splitlines()
        packages = {
            line.split("#", 1)[0].strip().split(">", 1)[0].lower()
            for line in lines
            if line.split("#", 1)[0].strip()
        }
        self.assertTrue(RUNTIME_REQUIREMENTS <= packages,
                        RUNTIME_REQUIREMENTS - packages)

    def test_runtime_lock_pinnt_und_hasht_alle_pakete(self):
        text = (ROOT / "ripper_py" / "requirements.lock").read_text(
            encoding="utf-8")
        names = {
            match.group(1).lower()
            for match in re.finditer(r"(?m)^([A-Za-z0-9_.-]+)==[^\\\n]+\\", text)
        }
        self.assertTrue(RUNTIME_REQUIREMENTS <= names,
                        RUNTIME_REQUIREMENTS - names)
        requirement_lines = re.findall(
            r"(?ms)^[A-Za-z0-9_.-]+==.*?(?=\n(?:[A-Za-z0-9_.-]+==|\Z))",
            text,
        )
        self.assertTrue(requirement_lines)
        self.assertTrue(all("--hash=sha256:" in block
                            for block in requirement_lines))

    def test_build_lock_enthaelt_gehashten_pyinstaller(self):
        text = (ROOT / "ripper_py" / "requirements-build.lock").read_text(
            encoding="utf-8").lower()
        self.assertRegex(text, r"(?m)^pyinstaller==[0-9]")
        pyinstaller_block = text.split("pyinstaller==", 1)[1].split(
            "\npyinstaller-hooks-contrib==", 1)[0]
        self.assertIn("--hash=sha256:", pyinstaller_block)
        build = (ROOT / "Portabel_bauen.bat").read_text(
            encoding="utf-8", errors="replace").lower()
        self.assertIn("requirements-build.lock", build)
        self.assertIn("--require-hashes", build)
        self.assertNotIn("pip install --upgrade pip", build)

    def test_pyproject_deklariert_python_vertrag(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertRegex(text, r'(?m)^requires-python\s*=\s*">=3\.10,<3\.15"$')


if __name__ == "__main__":
    unittest.main()
