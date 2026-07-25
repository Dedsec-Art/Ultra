#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests fuer die erweiterte Metadaten-Einbettung:
  - tmdb.build_metadata_dict  (volle TMDB-Felder: runtime, studio, country,
                               tagline, original_title, status, alle Genres)
  - metadata._build_tags_xml  (alle Tags inkl. BPS/Gesamtbitrate)

Ausfuehren:
    python tests/test_metadata_embed.py
    pytest tests/test_metadata_embed.py
"""
import sys
from pathlib import Path

_CORE = Path(__file__).resolve().parents[1] / "core"
sys.path.insert(0, str(_CORE))

import tmdb       # noqa: E402
import metadata   # noqa: E402


_FILM = {
    "title": "Example Movie", "original_title": "Example Movie Original",
    "release_date": "2026-03-01", "overview": "Eine Geschichte.",
    "vote_average": 7.4, "poster_path": "/p.jpg", "id": 12345,
}
_DETAILS = {
    "genres": [{"name": "Animation"}, {"name": "Komödie"}, {"name": "Familie"}],
    "runtime": 99, "tagline": "Spring mit!",
    "production_companies": [
        {"name": "Example Studio A"}, {"name": "Example Studio B"}],
    "production_countries": [{"name": "USA"}],
    "status": "Released",
    "credits": {"crew": [{"job": "Director", "name": "Example Director"}],
                "cast": [{"name": "Actor A"}, {"name": "Actor B"}]},
}


def test_build_metadata_full_film():
    m = tmdb.build_metadata_dict(_FILM, _DETAILS, "Film")
    assert m["title"] == "Example Movie"
    assert m["original_title"] == "Example Movie Original"
    assert m["year"] == "2026"
    assert m["runtime"] == "99 min"
    assert ("Example Studio A" in m["studio"]
            and "Example Studio B" in m["studio"])
    assert m["country"] == "USA"
    assert m["tagline"] == "Spring mit!"
    assert m["status"] == "Released"
    # alle Genres (nicht nur 3 abgeschnitten -> hier 3 vorhanden)
    assert "Animation" in m["genre"] and "Familie" in m["genre"]
    assert m["tmdb_id"] == "12345"


def test_original_title_suppressed_when_equal():
    f = dict(_FILM)
    f["original_title"] = "Example Movie"   # == title
    m = tmdb.build_metadata_dict(f, _DETAILS, "Film")
    assert m["original_title"] == ""


def test_build_metadata_no_result():
    m = tmdb.build_metadata_dict({}, None, "Film")
    assert m["title"] == "" and m["runtime"] == "" and m["studio"] == ""


def test_tags_xml_contains_all():
    m = tmdb.build_metadata_dict(_FILM, _DETAILS, "Film")
    xml = metadata._build_tags_xml(m, total_bitrate=8_000_000)
    for needle in ["<Name>TITLE</Name>", "<Name>GENRE</Name>",
                   "<Name>DIRECTOR</Name>", "<Name>COMMENT</Name>",
                   "<Name>PRODUCTION_STUDIO</Name>", "<Name>COUNTRY</Name>",
                   "<Name>ORIGINAL_TITLE</Name>", "<Name>RUNTIME</Name>",
                   "<Name>STATUS</Name>", "<Name>TMDB</Name>",
                   "<Name>BPS</Name>", "8000000"]:
        assert needle in xml, needle


def test_tags_xml_escapes():
    m = {"title": "A & B <C>", "overview": "x>y"}
    xml = metadata._build_tags_xml(m)
    assert "&amp;" in xml and "&lt;" in xml and "&gt;" in xml


def _run():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    passed = failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS  {t.__name__}")
            passed += 1
        except Exception as e:
            print(f"  FAIL  {t.__name__}: {type(e).__name__}: {e}")
            failed += 1
    print(f"\n{passed} bestanden, {failed} fehlgeschlagen, {len(tests)} gesamt")
    return failed == 0


if __name__ == "__main__":
    sys.exit(0 if _run() else 1)
