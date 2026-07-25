# tests/test_bdj_scan.py – Beweise fuer die neuen Reihenfolge-Stimmen
# „Java" (BD-J-JAR-Scan) und „Datei-Zeit" (Authoring-Zeitstempel).
#
# Start:  python -m unittest ripper_py.tests.test_bdj_scan
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

from ripper_py.core.bdj_scan import jar_playlist_order, mpls_mtime_order


def _mk_disc(jar_entries=None):
    """Baut eine Mini-Disc: BDMV/JAR/00000.jar mit gegebenen Eintraegen.
    jar_entries: [(name, bytes), ...]"""
    root = Path(tempfile.mkdtemp())
    jd = root / "BDMV" / "JAR"
    jd.mkdir(parents=True)
    with zipfile.ZipFile(jd / "00000.jar", "w") as zf:
        for name, data in (jar_entries or []):
            zf.writestr(name, data)
    return root


class TestJarPlaylistOrder(unittest.TestCase):
    def test_playlist_zero_is_a_valid_reference(self):
        root = _mk_disc([
            ("menu/Menu.class", b"00001.mpls ... 00000.mpls"),
        ])
        self.assertEqual(jar_playlist_order(root, [0, 1]), (1, 0))

    def test_menue_reihenfolge_aus_jar(self):
        # Menue-Klasse erwaehnt E-Playlists in ECHTER Reihenfolge 62 -> 51 -> 53
        root = _mk_disc([
            ("menu/Menu.class",
             b"\x00\x07js\x00" + b"00062.mpls" + b"\x00pad\x00" +
             b"00051.mpls" + b"\x00" + b"00053.mpls"),
        ])
        self.assertEqual(jar_playlist_order(root, [51, 53, 62]), (62, 51, 53))

    def test_nur_bekannte_playlists_zaehlen(self):
        root = _mk_disc([
            ("a.class", b"00999.mpls 00062.mpls 00051.mpls"),  # 999 keine Episode
        ])
        self.assertEqual(jar_playlist_order(root, [51, 62]), (62, 51))

    def test_mpls_suffix_hat_vorrang_vor_nackten_ziffern(self):
        # nackte "00051" frueh in einer Ressource, echte .mpls-Refs spaeter:
        # die Suffix-Treffer entscheiden (praeziser)
        root = _mk_disc([
            ("res/strings.properties", b"version=00051 build"),
            ("menu/Menu.class", b"00062.mpls" + b"\x00" + b"00051.mpls"),
        ])
        self.assertEqual(jar_playlist_order(root, [51, 62]), (62, 51))

    def test_binaere_ressourcen_ignoriert(self):
        # PNG enthaelt zufaellig beide Ziffernfolgen -> darf nicht zaehlen
        root = _mk_disc([
            ("img/bg.png", b"\x89PNG00051.mpls00062.mpls"),
            ("menu/Menu.class", b"00062.mpls ... 00051.mpls"),
        ])
        self.assertEqual(jar_playlist_order(root, [51, 62]), (62, 51))

    def test_wachen(self):
        self.assertIsNone(jar_playlist_order(None, [1, 2]))
        self.assertIsNone(jar_playlist_order(tempfile.mkdtemp(), [1, 2]))  # kein JAR-Dir
        root = _mk_disc([("a.class", b"nichts hier")])
        self.assertIsNone(jar_playlist_order(root, [51, 62]))              # 0 Treffer
        root2 = _mk_disc([("a.class", b"00051.mpls")])
        self.assertIsNone(jar_playlist_order(root2, [51, 62]))             # nur 1 Treffer
        self.assertIsNone(jar_playlist_order(root2, [51]))                 # < 2 Episoden
        for invalid in ([0, True], [0, "1"], [0, 0], [0, 100_000]):
            with self.subTest(invalid=invalid):
                self.assertIsNone(jar_playlist_order(root2, invalid))


class TestMplsMtimeOrder(unittest.TestCase):
    def _mk_playlists(self, times_by_ep):
        root = Path(tempfile.mkdtemp())
        pd = root / "BDMV" / "PLAYLIST"
        pd.mkdir(parents=True)
        for ep, t in times_by_ep.items():
            p = pd / f"{ep:05d}.mpls"
            p.write_bytes(b"MPLS0200")
            os.utime(p, (t, t))
        return root

    def test_produktions_reihenfolge(self):
        # Authoring: 62 zuerst (10:00), dann 51 (10:05), dann 53 (10:11)
        root = self._mk_playlists({62: 1000.0, 51: 1300.0, 53: 1660.0})
        self.assertEqual(mpls_mtime_order(root, [51, 53, 62]), (62, 51, 53))

    def test_playlist_zero_is_a_valid_authoring_candidate(self):
        root = self._mk_playlists({0: 1000.0, 1: 1100.0})
        self.assertEqual(mpls_mtime_order(root, [0, 1]), (0, 1))

    def test_batch_authoring_liefert_none(self):
        # Alle im selben Kompilier-Lauf (Spannweite < 60 s) -> wertlos
        root = self._mk_playlists({51: 1000.0, 62: 1030.0})
        self.assertIsNone(mpls_mtime_order(root, [51, 62]))

    def test_zu_dichte_zeiten_liefern_none(self):
        # Spannweite ok, aber zwei Zeiten < 1 s auseinander
        root = self._mk_playlists({51: 1000.0, 53: 1000.5, 62: 1200.0})
        self.assertIsNone(mpls_mtime_order(root, [51, 53, 62]))

    def test_fehlende_mpls_liefert_none(self):
        root = self._mk_playlists({51: 1000.0})
        self.assertIsNone(mpls_mtime_order(root, [51, 62]))

    def test_wirft_nie(self):
        self.assertIsNone(mpls_mtime_order(None, None))
        self.assertIsNone(mpls_mtime_order("/gibt/es/nicht", [1, 2]))
        root = self._mk_playlists({0: 1000.0, 1: 1100.0})
        for invalid in ([0, True], [0, "1"], [0, 0], [0, 100_000]):
            with self.subTest(invalid=invalid):
                self.assertIsNone(mpls_mtime_order(root, invalid))


class TestKonsensIntegration(unittest.TestCase):
    """Die neuen Stimmen zaehlen im Konsens als UNABHAENGIG (nicht in der
    Nummern-Korrelationsmenge) und haben Gewichte/Prioritaet."""

    def test_gewichte_und_prioritaet(self):
        from ripper_py.core.order_vote import DEFAULT_WEIGHTS, _PRIORITY
        self.assertEqual(DEFAULT_WEIGHTS["Java"], 1.1)
        self.assertEqual(DEFAULT_WEIGHTS["Datei-Zeit"], 0.5)
        self.assertIn("Java", _PRIORITY)
        self.assertIn("Datei-Zeit", _PRIORITY)

    def test_java_bricht_nummern_scheinbestaetigung(self):
        # Synthetisches Szenario: Clip+bdpl aufsteigend, Java kennt die echte
        # Menue-Reihenfolge -> Konsens folgt nicht mehr blind den Nummern.
        from ripper_py.core.order_vote import decide_order
        asc  = (51, 53, 62)
        real = (62, 51, 53)
        res = decide_order({"Clip": asc, "bdpl": asc, "Java": real})
        # Nummern-Gruppe (2.2) hat die Mehrheit, aber numeric_only greift:
        self.assertNotEqual(res["confidence"], "bestaetigt")

    def test_java_plus_inhaltsquelle_liefert_instabilen_kandidaten(self):
        from ripper_py.core.order_vote import decide_order
        real = (62, 51, 53)
        res = decide_order({"Java": real, "Marken": real, "Clip": (51, 53, 62)})
        # Ohne die Marken-Familie ist Java gegen Clip nicht stabil genug.
        self.assertEqual(res["confidence"], "wahrscheinlich")
        self.assertEqual(res["best_order"], real)


if __name__ == "__main__":
    unittest.main(verbosity=1)
