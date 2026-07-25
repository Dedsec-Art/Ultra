# tests/test_menu_static.py – statische Menü-Analyse (core/menu_static)
#
# Das Modul stammt aus dem bd-menu-machine-Projekt (Projekt 2) und bringt
# seinen eigenen Selbsttest mit synthetischen Warner-/Disney-Discs mit –
# hier in die Suite eingehaengt, plus die Konsens-Verdrahtung der neuen
# „Warner-Menü"-Stimme.
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ripper_py.core.menu_static import (selftest, parse_prop_text,
                                        parse_project_bin,
                                        analyze_menu_static)


class TestSelbsttest(unittest.TestCase):

    def test_eingebauter_selbsttest(self):
        ok, meldungen = selftest()
        self.assertTrue(ok, "\n".join(meldungen))


class TestPureLogik(unittest.TestCase):

    def test_prop_kommentare_ignoriert(self):
        text = ("#episode01.playlistNumber=99\n"
                "episode01.type=EpisodeButton\n"
                "episode01.discName=D1\n"
                "episode01.playlistNumber=61\n")
        eintraege = parse_prop_text(text)
        self.assertEqual(len(eintraege), 1)
        self.assertEqual(eintraege[0]["mpls"], 61)

    def test_project_bin_validierung(self):
        import struct
        name = b"FPL_MainFeature"
        gut = (b"x" * 4 + struct.pack(">H", len(name)) + name
               + b"\x00\x00" + struct.pack(">I", 800))
        self.assertEqual(parse_project_bin(gut)[0]["mpls"], 800)
        # falsches Laengenpraefix -> verworfen
        schlecht = b"xx\x00\x01" + name + b"\x00\x00" + struct.pack(">I", 800)
        self.assertEqual(parse_project_bin(schlecht), [])

    def test_wirft_nie(self):
        self.assertFalse(analyze_menu_static(r"Q:\gibtsnicht")["geprueft"])
        self.assertEqual(parse_prop_text(None), [])
        self.assertEqual(parse_project_bin(None), [])


class TestBdmtTitel(unittest.TestCase):
    """Offizieller Disc-Titel aus BDMV/META/DL (utils.read_bdmt_title)."""

    def _disc(self, tmp, dateien):
        meta = Path(tmp) / "BDMV" / "META" / "DL"
        meta.mkdir(parents=True)
        for name, titel in dateien.items():
            (meta / name).write_text(
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<disclib xmlns="urn:BDA:bdmv;disclib">'
                '<di:discinfo xmlns:di="urn:BDA:bdmv;discinfo">'
                f'<di:title><di:name>{titel}</di:name></di:title>'
                '</di:discinfo></disclib>', encoding="utf-8")
        return tmp

    def test_deutsch_vor_englisch(self):
        import tempfile
        from ripper_py.core.utils import read_bdmt_title
        with tempfile.TemporaryDirectory() as t:
            root = self._disc(t, {"bdmt_eng.xml": "English Title",
                                  "bdmt_deu.xml": "Example Series S2 P1"})
            self.assertEqual(read_bdmt_title(root), "Example Series S2 P1")

    def test_staffel_und_name_aus_meta(self):
        from ripper_py.core.utils import (detect_season_number,
                                          strip_disc_markers)
        self.assertEqual(detect_season_number("Example Series S2 P1"), 2)
        self.assertEqual(strip_disc_markers("Example Series S2 P1"),
                         "Example Series")

    def test_marketing_anhang_wird_entfernt(self):
        """Das ™ blockierte früher die gesamte Titelbereinigung."""
        from ripper_py.core.utils import strip_disc_markers
        self.assertEqual(
            strip_disc_markers(
                "EXAMPLE DRAMA - Die komplette 1. Staffel - Disc 1 - Blu-ray™"),
            "EXAMPLE DRAMA")
        self.assertEqual(
            strip_disc_markers("Example Movie 4K Ultra HD Steelbook"),
            "Example Movie")
        self.assertEqual(
            strip_disc_markers("Example Classic – Die komplette Serie"),
            "Example Classic")

    def test_platzhalter_wird_verworfen(self):
        """META-Titel „Blu-ray" ist ein Platzhalter und wird verworfen,
        damit das Volume-Label (EXAMPLE_SERIES_S1_D4) greift. Wenn eine
        ANDERE Sprachdatei den echten Titel hat, wird der genommen."""
        import tempfile
        from ripper_py.core.utils import read_bdmt_title, _is_placeholder_title
        for junk in ("Blu-ray", "BD-ROM", "Disc", "4K Ultra HD", "", "DVD"):
            self.assertTrue(_is_placeholder_title(junk), junk)
        for good in (
                "Example Series Beta", "Example Series S2 P1",
                "Example Drama"):
            self.assertFalse(_is_placeholder_title(good), good)
        # nur Platzhalter vorhanden -> "" (Fallback aufs Label)
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(read_bdmt_title(self._disc(t,
                {"bdmt_deu.xml": "Blu-ray"})), "")
        # Platzhalter (deu) + echter Titel (eng) -> echter gewinnt
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(read_bdmt_title(self._disc(t,
                {"bdmt_deu.xml": "Blu-ray",
                 "bdmt_eng.xml": "Example Series Beta"})),
                "Example Series Beta")

    def test_wirft_nie(self):
        from ripper_py.core.utils import read_bdmt_title
        self.assertEqual(read_bdmt_title(r"Q:\gibtsnicht"), "")
        self.assertEqual(read_bdmt_title(None), "")


class TestBdjMenu(unittest.TestCase):
    """Episodenanzahl aus BD-J-Menue-JARs (scan_bdj_menu_ints/bdj_episode_count)."""

    def test_ints_aus_bytecode(self):
        from ripper_py.core.menu_static import scan_bdj_menu_ints
        data = (b"...btn_Episode_01...btn_Episode_02...btn_Episode_03..."
                b"bd://PLAYLIST:00031 bd://PLAYLIST:00011...")
        eps, refs = scan_bdj_menu_ints(data)
        self.assertEqual(eps, {1, 2, 3})
        self.assertEqual(refs, {31, 11})

    def test_episodenanzahl_luekenlos(self):
        """Vollstaendige Buttons 01..04 -> 4; lueckenhaft -> None (nicht raten)."""
        import tempfile, zipfile
        from ripper_py.core.menu_static import bdj_episode_count

        def _disc(tmp, classdata):
            jar = Path(tmp) / "BDMV" / "JAR"
            jar.mkdir(parents=True)
            with zipfile.ZipFile(jar / "00000.jar", "w") as z:
                z.writestr("menu.class", classdata)
            return tmp

        with tempfile.TemporaryDirectory() as t:
            good = b"btn_Episode_01 btn_Episode_02 btn_Episode_03 btn_Episode_04"
            self.assertEqual(bdj_episode_count(_disc(t, good)), 4)
        with tempfile.TemporaryDirectory() as t:
            # Nur _04 explizit (Rest dynamisch) -> ehrlich None
            self.assertIsNone(bdj_episode_count(_disc(t, b"btn_Episode_04")))

    def test_episodenanzahl_aus_grafiken(self):
        """Disc-eigene Auswahlgrafiken ep{Seite}_{Button}.png -> Folgenzahl
        (synthetisch: ep1_1..ep1_4 = 4). Robuster als die Bytecode-Konstante."""
        import tempfile
        from ripper_py.core.menu_static import (episode_count_from_graphics,
                                                bdj_episode_count)
        with tempfile.TemporaryDirectory() as t:
            ep = Path(t) / "BDMV" / "JAR" / "00002" / "EP" / "DEU"
            ep.mkdir(parents=True)
            for i in (1, 2, 3, 4):
                for state in ("n", "s"):
                    (ep / f"ep1_{i}_{state}.png").write_bytes(b"\x89PNG")
            (ep / "ep1_bg.png").write_bytes(b"\x89PNG")   # Hintergrund zählt nicht
            self.assertEqual(episode_count_from_graphics(str(t)), 4)
            self.assertEqual(bdj_episode_count(str(t)), 4)   # Grafik-Weg zuerst

    def test_grafik_luecke_ist_none(self):
        import tempfile
        from ripper_py.core.menu_static import episode_count_from_graphics
        with tempfile.TemporaryDirectory() as t:
            ep = Path(t) / "BDMV" / "JAR" / "00002" / "EP"
            ep.mkdir(parents=True)
            for i in (1, 2, 4):                # Lücke bei 3 -> nicht verlässlich
                (ep / f"ep1_{i}_n.png").write_bytes(b"\x89PNG")
            self.assertIsNone(episode_count_from_graphics(str(t)))

    def test_wirft_nie(self):
        from ripper_py.core.menu_static import (bdj_episode_count,
                                                scan_bdj_menu_ints,
                                                episode_count_from_graphics)
        self.assertIsNone(bdj_episode_count(r"Q:\gibtsnicht"))
        self.assertIsNone(episode_count_from_graphics(r"Q:\gibtsnicht"))
        self.assertEqual(scan_bdj_menu_ints(None), (set(), set()))

    def test_diagnose_menu_bdj_jar(self):
        """diagnose_menu öffnet die JARs automatisch und meldet die
        BD-J-Episodenzahl bzw. die ehrliche Einordnung. Kein externes Tool."""
        import tempfile, zipfile
        from ripper_py.core.menu_static import diagnose_menu, scan_bdj_all
        with tempfile.TemporaryDirectory() as t:
            jar = Path(t) / "BDMV" / "JAR"
            jar.mkdir(parents=True)
            with zipfile.ZipFile(jar / "00000.jar", "w") as z:
                z.writestr("com/enteractive/menu.class",
                           b"btn_Episode_01 btn_Episode_02 btn_Episode_03 "
                           b"btn_Episode_04 bd://PLAYLIST:00011")
            s = scan_bdj_all(str(t))
            self.assertEqual(s["jars"], 1)
            self.assertEqual(s["studio"], "enteractive")
            lines = diagnose_menu(str(t))
            self.assertTrue(any("4 Episode" in l for l in lines), lines)

    def test_diagnose_menu_wirft_nie(self):
        from ripper_py.core.menu_static import diagnose_menu, scan_bdj_all
        self.assertIsInstance(diagnose_menu(r"Q:\gibtsnicht"), list)
        self.assertTrue(diagnose_menu(r"Q:\gibtsnicht"))   # nicht leer
        self.assertEqual(scan_bdj_all(None)["jars"], 0)


class TestKonsensVerdrahtung(unittest.TestCase):

    def test_gewicht_prioritaet_nicht_numerisch(self):
        from ripper_py.core.order_vote import (DEFAULT_WEIGHTS, _PRIORITY,
                                               NUMERIC_SOURCES, decide_order)
        self.assertGreaterEqual(DEFAULT_WEIGHTS.get("Warner-Menü", 0), 1.3)
        self.assertIn("Warner-Menü", _PRIORITY)
        self.assertNotIn("Warner-Menü", NUMERIC_SOURCES)
        # allein als starke Stimme -> 'wahrscheinlich' (nicht 'ungeprueft')
        res = decide_order({"Warner-Menü": (61, 52, 53)})
        self.assertEqual(res["confidence"], "wahrscheinlich")
        # zusammen mit einer zweiten echten Stimme -> 'bestaetigt'
        res = decide_order({"Warner-Menü": (61, 52, 53),
                            "Play-All": (61, 52, 53)})
        self.assertEqual(res["confidence"], "bestaetigt")


if __name__ == "__main__":
    unittest.main()
