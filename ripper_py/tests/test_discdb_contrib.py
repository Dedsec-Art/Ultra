# tests/test_discdb_contrib.py – Rueckmelde-Export im ECHTEN TheDiscDb-Schema:
# getrennte metadata.json (Serie) + discNN.json ({Name, Titles[]}).
# Roundtrip mit dem VORHANDENEN Parser beweist Format-Kompatibilitaet.
import unittest

from ripper_py.core.discdb import (build_contribution, build_series_metadata,
                                   build_release, build_tracks, build_summary,
                                   episodes_from_disc, _secs_to_hms, _display_size,
                                   _slug, _slugify)


class TestHelpers(unittest.TestCase):
    def test_hms(self):
        self.assertEqual(_secs_to_hms(2587), "0:43:07")
        self.assertEqual(_secs_to_hms(3661), "1:01:01")
        self.assertEqual(_secs_to_hms(-5), "0:00:00")
        self.assertEqual(_secs_to_hms("x"), "0:00:00")

    def test_slug(self):
        self.assertEqual(_slugify("Example Series Beta", "2011"),
                         "example-series-beta-2011")
        self.assertEqual(_slugify("KONOSUBA – God's blessing!", "2016"),
                         "konosuba-god-s-blessing-2016")
        self.assertEqual(_slugify("", ""), "disc")


class TestSeriesMetadata(unittest.TestCase):
    def test_schema(self):
        m = build_series_metadata("Example Series Beta", "2011", "100002")
        self.assertEqual(m["Title"], "Example Series Beta")
        self.assertEqual(m["Type"], "Series")
        self.assertEqual(m["Year"], 2011)
        self.assertEqual(m["Slug"], "example-series-beta-2011")
        self.assertEqual(m["ExternalIds"]["Tmdb"], "100002")

    def test_ohne_tmdb_kein_leerer_key(self):
        m = build_series_metadata("X", "2020", "")
        self.assertEqual(m["ExternalIds"], {})

    def test_wachen(self):
        self.assertEqual(build_series_metadata("", "", ""), {})
        self.assertEqual(build_series_metadata(None, None, None), {})


class TestBuildContribution(unittest.TestCase):
    EPS = [(1, 1, 62, 2587), (1, 2, 51, 2600), (1, 3, 53, 2550)]

    def test_disc_schema(self):
        d = build_contribution("EXAMPLE_BETA_S1_D1", self.EPS,
                               {1: "Pilot", 2: "Ghosts", 3: "Mission Creep"})
        self.assertEqual(d["Name"], "EXAMPLE_BETA_S1_D1")
        self.assertEqual(len(d["Titles"]), 3)
        t0 = d["Titles"][0]
        self.assertEqual(t0["SourceFile"], "00062.mpls")
        self.assertEqual(t0["Duration"], "0:43:07")
        self.assertEqual(t0["Item"]["Type"], "Episode")
        self.assertEqual(t0["Item"]["Title"], "Pilot")
        # TheDiscDb-Format: Season/Episode als Strings, Chapters vorhanden
        self.assertEqual(t0["Item"]["Season"], "1")
        self.assertEqual(t0["Item"]["Episode"], "1")
        self.assertEqual(t0["Item"]["Chapters"], [])
        # nach Season/Episode sortiert
        self.assertEqual([t["Item"]["Episode"] for t in d["Titles"]],
                         ["1", "2", "3"])

    def test_roundtrip_mit_import_parser(self):
        d = build_contribution("L", self.EPS)
        got = episodes_from_disc(d)   # unser eigener Import liest den Export
        self.assertEqual(sorted((s, e, m) for s, e, m, _ in got),
                         [(1, 1, 62), (1, 2, 51), (1, 3, 53)])

    def test_ohne_titel_kein_title_key(self):
        d = build_contribution("L", self.EPS)   # keine ep_titles
        self.assertNotIn("Title", d["Titles"][0]["Item"])

    def test_wachen(self):
        self.assertEqual(build_contribution("L", []), {})
        self.assertEqual(build_contribution("L", [(1, 1, 62, 10)]), {})   # <2
        self.assertEqual(build_contribution(None, None), {})
        d = build_contribution("L", [(1, 1, 0, 10), (1, 2, 51, 10),
                                     (1, 3, 53, 10)])
        self.assertEqual(len(d["Titles"]), 3)
        self.assertEqual(d["Titles"][0]["SourceFile"], "00000.mpls")
        d = build_contribution("L", [(1, 1, -1, 10), (1, 2, 51, 10),
                                     (1, 3, 53, 10)])
        self.assertEqual(len(d["Titles"]), 2)   # negative mpls uebersprungen


class TestDisplaySizeAndSlug(unittest.TestCase):
    def test_display_size(self):
        self.assertEqual(_display_size(614400), "600.0 KB")
        self.assertTrue(_display_size(5_460_149_607).endswith("GB"))
        self.assertEqual(_display_size(0), "0 B")
        self.assertEqual(_display_size("x"), "0 B")

    def test_slug_no_year(self):
        self.assertEqual(_slug("Season 3, Disc 1"), "season-3-disc-1")
        self.assertEqual(_slug("EXAMPLE_SERIES_BETA_S3_D1"),
                         "example-series-beta-s3-d1")
        self.assertEqual(_slug(""), "disc")


class TestRichContribution(unittest.TestCase):
    RICH = [
        {"season": 3, "episode": 1, "mpls": 51, "dur": 2621,
         "segment_map": "70", "size_bytes": 5_460_149_607},
        {"season": 3, "episode": 2, "mpls": 52, "dur": 2615,
         "segment_map": "71", "size_bytes": 5_422_974_788},
    ]

    def test_disc_level_fields(self):
        d = build_contribution("EXAMPLE_SERIES_BETA_S3_D1", self.RICH,
                               {1: "Episode One", 2: "Episode Two"},
                               disc_index=1)
        self.assertEqual(d["Index"], 1)
        self.assertEqual(d["Format"], "Blu-ray")
        self.assertEqual(d["Slug"], "example-series-beta-s3-d1")
        self.assertEqual(d["Name"], "EXAMPLE_SERIES_BETA_S3_D1")

    def test_per_title_rich_fields(self):
        d = build_contribution("L", self.RICH)
        t0 = d["Titles"][0]
        self.assertEqual(t0["Index"], 0)
        self.assertEqual(t0["SegmentMap"], "70")
        self.assertEqual(t0["Size"], 5_460_149_607)
        self.assertTrue(t0["DisplaySize"].endswith("GB"))
        self.assertEqual(t0["Item"]["Episode"], "1")

    def test_no_hash_by_default(self):
        # Ohne echten Hash steht kein ContentHash/GlobalDiscId drin (nie erfinden).
        d = build_contribution("L", self.RICH)
        self.assertNotIn("ContentHash", d)
        self.assertNotIn("GlobalDiscId", d)

    def test_content_hash_when_provided(self):
        # Echter (aus der Disc berechneter) Hash wird übernommen.
        d = build_contribution("L", self.RICH,
                               content_hash="94a402596cd2c71c133a33dd043dad53")
        self.assertEqual(d["ContentHash"], "94A402596CD2C71C133A33DD043DAD53")
        self.assertNotIn("GlobalDiscId", d)   # bleibt serverseitig

    def test_rich_roundtrip(self):
        d = build_contribution("L", self.RICH)
        got = episodes_from_disc(d)   # unser Import liest den reichen Export
        self.assertEqual(sorted((s, e, m) for s, e, m, _ in got),
                         [(3, 1, 51), (3, 2, 52)])

    def test_backcompat_tuples_no_seg(self):
        d = build_contribution("L", [(1, 1, 62, 2587), (1, 2, 51, 2600)])
        self.assertNotIn("SegmentMap", d["Titles"][0])   # ohne Daten kein Feld
        self.assertEqual(d["Titles"][0]["SourceFile"], "00062.mpls")


class TestReleaseAndRichMeta(unittest.TestCase):
    def test_release_schema(self):
        r = build_release("Example Series Beta", "2011", "Season 3 Blu-ray",
                          release_date="2015-01-01T00:00:00Z",
                          region="B", contributor="example-contributor")
        self.assertEqual(r["Format"], "Blu-ray")
        self.assertEqual(r["Slug"], "season-3-blu-ray")
        self.assertEqual(r["RegionCode"], "B")
        self.assertEqual(
            r["Contributors"][0]["Name"], "example-contributor")

    def test_release_omits_unknown(self):
        r = build_release("X", "2020", "Disc")
        self.assertNotIn("Asin", r)      # nicht erfunden
        self.assertNotIn("Upc", r)
        self.assertNotIn("Contributors", r)

    def test_meta_with_imdb_plot(self):
        m = build_series_metadata("Example Series Beta", "2011", "100002",
                                  "tt1000001", plot="Synthetische Handlung",
                                  release_date="2011-09-22T00:00:00Z")
        self.assertEqual(m["ExternalIds"]["Imdb"], "tt1000001")
        self.assertEqual(m["Plot"], "Synthetische Handlung")
        self.assertIn("ReleaseDate", m)
        self.assertEqual(m["Groups"], [])


class TestTracksAndImages(unittest.TestCase):
    STREAMS = [
        {"index": 0, "kind": "Video", "name": "Mpeg4 AVC High@L4.1",
         "resolution": "1920x1080", "aspect": "16:9"},
        {"index": 1, "kind": "Audio", "name": "DTS-HD Master Audio",
         "audio_type": "Surround 5.1", "lang_code": "eng", "language": "English"},
        {"index": 5, "kind": "Subtitles", "name": "HDMV PGS Subtitles",
         "lang_code": "ger", "language": "German"},
        {"index": 9, "kind": "Other", "name": "x"},   # unbekannt -> ignoriert
    ]

    def test_build_tracks(self):
        tr = build_tracks(self.STREAMS)
        self.assertEqual(len(tr), 3)                 # 'Other' fiel raus
        self.assertEqual(tr[0], {"Index": 0, "Name": "Mpeg4 AVC High@L4.1",
                                 "Type": "Video", "Resolution": "1920x1080",
                                 "AspectRatio": "16:9"})
        self.assertEqual(tr[1]["AudioType"], "Surround 5.1")
        self.assertEqual(tr[1]["LanguageCode"], "eng")
        self.assertEqual(tr[2]["Type"], "Subtitles")

    def test_contribution_with_tracks_and_comment(self):
        eps = [
            {"season": 3, "episode": 1, "mpls": 51, "dur": 2621,
             "segment_map": "70", "size_bytes": 5_000_000_000,
             "tracks": build_tracks(self.STREAMS),
             "comment": "Example Series Beta - S03 - Disc 1.mkv"},
            {"season": 3, "episode": 2, "mpls": 52, "dur": 2615,
             "segment_map": "71"},
        ]
        d = build_contribution(
            "EXAMPLE_BETA_S3_D1", eps, {1: "Episode One"})
        t0 = d["Titles"][0]
        self.assertEqual(
            t0["Comment"], "Example Series Beta - S03 - Disc 1.mkv")
        self.assertEqual(len(t0["Tracks"]), 3)
        self.assertNotIn("Tracks", d["Titles"][1])   # ohne Daten kein Feld

    def test_metadata_with_image_and_runtime(self):
        m = build_series_metadata(
            "Example Series Beta", "2011", "100002",
            "tt1000001", image_url="Series/example-beta/cover.jpg",
                                  runtime_minutes=43)
        self.assertEqual(
            m["ImageUrl"], "Series/example-beta/cover.jpg")
        self.assertEqual(m["RuntimeMinutes"], 43)
        self.assertIn("DateAdded", m)

    def test_release_with_image_and_region(self):
        r = build_release("Example Series Beta", "2011", "Season 3 Blu-ray",
                          region="B", locale="de-DE",
                          image_url=(
                              "Series/example-beta/season-3-blu-ray.jpg"))
        self.assertEqual(
            r["ImageUrl"],
            "Series/example-beta/season-3-blu-ray.jpg")
        self.assertEqual(r["Locale"], "de-DE")
        self.assertIn("DateAdded", r)


class TestBuildSummary(unittest.TestCase):
    def test_full_format_with_required_fields(self):
        items = [
            {"name": "Episode One", "mpls": 51,
             "duration_secs": 2621, "chapters": 6,
             "size_bytes": 5_460_149_607, "segment_map": "70", "season": 3,
             "episode": 1,
             "file_name": "Example Series Beta.S03.E01.Episode One.mkv"},
            {"name": "Episode Two", "mpls": 52, "duration_secs": 2615,
             "chapters": 6, "size_bytes": 5_000_000_000, "segment_map": "71,72",
             "season": 3, "episode": 2,
             "file_name": "Example Series Beta.S03.E02.Episode Two.mkv"},
        ]
        txt = build_summary(items)
        for f in ("Name: Episode One", "Source file name: 00051.mpls",
                  "Duration: 0:43:41", "Chapters count: 6", "Size: 5.1 GB",
                  "Segment count: 1", "Segment count: 2", "Segment Map: 70",
                  "Season: 3", "Episode: 2", "Type: Episode",
                  "File name: "
                  "Example Series Beta.S03.E02.Episode Two.mkv"):
            self.assertIn(f, txt)
        self.assertEqual(txt.count("Type: Episode"), 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
