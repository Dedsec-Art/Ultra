# tests/test_meta_details.py – Tests fuer das Details-Panel (Feld-Katalog,
# Filter, XMP-Sidecar). Aufruf: python -m unittest ripper_py.tests.test_meta_details
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ripper_py.core.metadata import (META_FIELD_LABELS, SPECIAL_FIELD_LABELS,
                                     PROVENANCE_FIELD_LABELS,
                                     filter_meta, create_xmp_sidecar,
                                     _scrub_writing_apps_inplace)

# Die EBML-Walk-Tests pruefen bewusst nur den internen laengenerhaltenden
# Patch-Algorithmus. Der oeffentliche Wrapper wird transaktional separat
# getestet und mutiert ohne Spur-/Paketvalidierung keine Quelldatei.
scrub_writing_apps = _scrub_writing_apps_inplace

META = {
    "title": "Example Animation", "year": "2024",
    "genre": "Animation, Drama",
    "overview": "Synthetische Beschreibung …",
    "director": "DIRECTOR_EXAMPLE",
    "cast": ["ACTOR_ALPHA", "ACTOR_BETA"], "rating": "7.6",
    "tagline": "", "studio": "STUDIO_EXAMPLE", "country": "Beispielland",
    "original_title": "架空作品", "runtime": "25 min",
    "status": "Ended", "tmdb_id": "0", "poster_path": "/example.jpg",
}


class TestFieldCatalog(unittest.TestCase):
    def test_katalog_deckt_embed_felder(self):
        # Jeder Katalog-Schluessel muss ein bekanntes Meta-Feld sein
        keys = {k for k, _ in META_FIELD_LABELS}
        for k in ("title", "year", "genre", "overview", "director", "cast",
                  "rating", "tagline", "studio", "country", "original_title",
                  "runtime", "status", "tmdb_id"):
            self.assertIn(k, keys)

    def test_spezialfelder(self):
        keys = {k for k, _ in SPECIAL_FIELD_LABELS}
        self.assertEqual(keys, {"episode_title", "cover", "bitrate",
                                "windows_sidecar"})

    def test_herkunftsfelder(self):
        keys = {k for k, _ in PROVENANCE_FIELD_LABELS}
        self.assertEqual(keys, {"tool_info", "encode_date", "track_names",
                                "stats_tags"})


class TestFilterMeta(unittest.TestCase):
    def test_entfernt_abgewaehlte(self):
        f = filter_meta(META, {"overview", "rating", "cast"})
        self.assertNotIn("overview", f)
        self.assertNotIn("rating", f)
        self.assertNotIn("cast", f)
        self.assertEqual(f["title"], "Example Animation")

    def test_cover_entfernt_posterpfad(self):
        f = filter_meta(META, {"cover"})
        self.assertNotIn("poster_path", f)
        self.assertIn("title", f)

    def test_leer_und_defensiv(self):
        self.assertEqual(filter_meta(META, None), META)
        self.assertEqual(filter_meta(META, set()), META)
        self.assertEqual(filter_meta(None, {"x"}), {})

    def test_alles_entfernt(self):
        f = filter_meta(META, {k for k, _ in META_FIELD_LABELS} | {"cover"})
        self.assertEqual(f, {})


class TestXmpSidecar(unittest.TestCase):
    def test_schreibt_alle_felder(self):
        with tempfile.TemporaryDirectory() as td:
            mkv = Path(td) / "S01E01 - Test.mkv"
            mkv.write_bytes(b"")
            ok = create_xmp_sidecar(mkv, META, episode_title="Pilot",
                                    episode_str="S01E01")
            self.assertTrue(ok)
            xmp = Path(str(mkv) + ".xmp").read_text(encoding="utf-8")
            for musthave in (
                    "Example Animation", "S01E01 - Pilot", "2024",
                    "DIRECTOR_EXAMPLE", "ACTOR_ALPHA", "7.6",
                    "STUDIO_EXAMPLE", "Beispielland", "S01E01"):
                self.assertIn(musthave, xmp)

    def test_gefilterte_felder_fehlen(self):
        with tempfile.TemporaryDirectory() as td:
            mkv = Path(td) / "x.mkv"
            mkv.write_bytes(b"")
            meta = filter_meta(META, {"overview", "cast"})
            create_xmp_sidecar(mkv, meta)
            xmp = Path(str(mkv) + ".xmp").read_text(encoding="utf-8")
            self.assertNotIn("Synthetische Beschreibung …", xmp)
            self.assertNotIn("ACTOR_ALPHA", xmp)
            self.assertIn("Example Animation", xmp)

    def test_xml_escaping(self):
        with tempfile.TemporaryDirectory() as td:
            mkv = Path(td) / "y.mkv"
            mkv.write_bytes(b"")
            create_xmp_sidecar(mkv, {"title": "A & B <C>", "cast": []})
            xmp = Path(str(mkv) + ".xmp").read_text(encoding="utf-8")
            self.assertIn("A &amp; B &lt;C&gt;", xmp)


def _synth_mkv(path: Path) -> tuple[bytes, bytes]:
    """Baut eine strukturell echte Mini-MKV (EBML-Kopf, Segment, Info mit
    MuxingApp/WritingApp, Cluster). Liefert (mux_string, writing_string)."""
    mux = b"libmakemkv12"       # 12 Zeichen
    wri = b"MakeMKV v1.18"      # 13 Zeichen
    info_payload = (b"\x4d\x80" + bytes([0x80 | len(mux)]) + mux
                    + b"\x57\x41" + bytes([0x80 | len(wri)]) + wri)
    data = (b"\x1a\x45\xdf\xa3" + b"\x84" + b"\x00" * 4
            + b"\x18\x53\x80\x67" + b"\xff"
            + b"\x15\x49\xa9\x66" + bytes([0x80 | len(info_payload)])
            + info_payload
            + b"\x1f\x43\xb6\x75" + b"\x84" + b"\xde\xad\xbe\xef")
    path.write_bytes(data)
    return mux, wri


class TestScrubWritingApps(unittest.TestCase):
    def test_patcht_nur_die_app_strings(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "synth.mkv"
            mux, wri = _synth_mkv(p)
            before = p.read_bytes()
            n = scrub_writing_apps(p)
            after = p.read_bytes()
            self.assertEqual(n, 2)
            self.assertEqual(len(after), len(before))     # LAENGENERHALTEND
            self.assertNotIn(mux, after)
            self.assertNotIn(wri, after)
            # Ausser den beiden Strings ist KEIN Byte veraendert:
            diff = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
            self.assertTrue(all(before[i] in mux + wri for i in diff))

    def test_ohne_info_unveraendert(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "noinfo.mkv"
            p.write_bytes(b"\x1a\x45\xdf\xa3\x84" + b"\x00" * 4
                          + b"\x18\x53\x80\x67\xff"
                          + b"\x1f\x43\xb6\x75\x84\x00\x00\x00\x00")
            before = p.read_bytes()
            self.assertEqual(scrub_writing_apps(p), 0)
            self.assertEqual(p.read_bytes(), before)

    def test_keine_mkv_wirft_nie(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "kaputt.mkv"
            p.write_bytes(b"garbage data, kein EBML")
            before = p.read_bytes()
            self.assertEqual(scrub_writing_apps(p), 0)
            self.assertEqual(p.read_bytes(), before)
            self.assertEqual(scrub_writing_apps(Path(td) / "fehlt.mkv"), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
