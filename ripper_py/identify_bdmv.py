#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
identify_bdmv.py — Phase-1b-Kette: BDMV -> analyze -> verify -> identify (+name).

Analysiert ein BDMV (oder Laufwerk/Ordner mit BDMV), prueft gegen die
erwartete Episodenzahl/-laufzeit und vergibt den Status
confirmed/flagged/rejected — NIE wird still geraten. Artefakte landen in
output/<disc_id>/ (disc_manifest.json, playlist_candidates.json,
identification.json, review_manifest.json, tmdb_expected.json,
content_id_hits.json, ggf. filebot_plan.json + rename_preview.txt).

Nutzung:
    python identify_bdmv.py <Pfad> --count 4 --season 1
    python identify_bdmv.py <Pfad> --boxset config/boxsets/serie.yaml --disc 1
    python identify_bdmv.py <Pfad> ... --anchors anker.json --series "Serienname"

Anker-Datei (Identitaets-Anker, z. B. aus Handcheck/tvidentify):
    {"00501.mpls": [{"season":1,"episode":1,"confidence":0.97,"method":"..."}]}
Ohne Anker ist das ehrliche Ergebnis: flagged (no_identity_anchor).
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "core"))

import analyze              # noqa: E402
import content_id           # noqa: E402
import identify             # noqa: E402
import manifest             # noqa: E402
import name as name_mod     # noqa: E402
import verify_tmdb          # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description="Phase-1b: identifizieren mit Flagging")
    ap.add_argument("pfad", help="BDMV-Ordner, Laufwerk oder Ordner mit BDMV")
    ap.add_argument("--boxset", help="Boxset-YAML (Brief §6.1)")
    ap.add_argument("--disc", type=int, default=1, help="disc_index im Boxset")
    ap.add_argument("--count", type=int, help="erwartete Episodenzahl (ohne Boxset)")
    ap.add_argument("--season", type=int, help="Staffel (ohne Boxset)")
    ap.add_argument("--anchors", help="JSON mit Content-ID-Treffern")
    ap.add_argument("--series", help="Serienname (fuer den Benennungs-Plan)")
    ap.add_argument("--out", help="Ausgabeordner (Default: output/<disc_id>)")
    args = ap.parse_args(argv)

    # 1) Struktur (Phase 1a)
    src = Path(args.pfad)
    disc_id = "".join(ch if ch.isalnum() or ch in "._- " else "_"
                      for ch in (src.resolve().name or "DISC")).strip() or "DISC"
    out_dir = Path(args.out) if args.out else \
        Path(__file__).resolve().parent / "output" / disc_id
    a = analyze.analyze_bdmv(src, disc_id=disc_id, out_dir=out_dir)
    if not a["ok"]:
        for e in a["errors"]:
            print("FEHLER:", e)
        return 1
    cands = a["candidates"]
    print("Analyse: %d Episoden-Kandidaten, %d Play-All"
          % (len(cands["episodes"]), len(cands["play_all"])))

    # 2) Erwartung (Stufe 0 – Constraints, nie Identitaet)
    season = args.season
    expected = None
    if args.boxset:
        box, errs = manifest.load_boxset(args.boxset)
        if errs:
            for e in errs:
                print("Boxset:", e)
            return 1
        exp_box = verify_tmdb.expected_for_disc(box, args.disc)
        season = exp_box.get("season")
        tmdb = None
        api_key = os.environ.get("TMDB_API_KEY")
        if api_key and box.get("tmdb_id") and season is not None:
            tmdb = verify_tmdb.fetch_expected(box["tmdb_id"], season, api_key)
        expected = verify_tmdb.merge_expected(exp_box, tmdb)
    elif args.count:
        eps = list(range(1, args.count + 1))
        expected = {"episodes": eps, "count": args.count,
                    "season": season, "runtimes_s": {}, "errors": []}
    else:
        expected = {"episodes": None, "count": None, "season": season,
                    "runtimes_s": {}, "errors": ["keine erwartete Anzahl "
                    "(--count oder --boxset) – Vollstaendigkeits-Klausel blind!"]}
    for e in expected.get("errors") or []:
        print("Hinweis:", e)
    verify_tmdb.save_expected(expected, out_dir)

    # 3) Identitaets-Anker (Content-ID) – ohne Anker wird NICHT geraten
    keys = [p["playlist"] for p in cands["episodes"]]
    matcher = content_id.matcher_from_json(args.anchors) if args.anchors \
        else (lambda k: [])
    settings, _ = manifest.load_settings(
        Path(__file__).resolve().parent / "config" / "settings.yaml")
    collected = content_id.collect_anchors(
        keys, matcher, threshold=settings["content_id_threshold"])
    content_id.save_hits(collected, out_dir)
    print("Anker: %d von %d Titeln" % (len(collected["anchors"]), len(keys)))

    # 4) Fusion + Status (Herzstueck)
    res = identify.run_identify(cands, a["manifest"], expected=expected,
                                anchors=collected["anchors"], season=season,
                                out_dir=out_dir,
                                pal_tolerance=settings["pal_tolerance"])
    if not res["ok"]:
        for e in res["errors"]:
            print("FEHLER:", e)
        return 1
    print("\nStatus je Kandidat:")
    for x in res["fusion"]["assignments"]:
        hyp = x["hypothesis"]
        se = ("S%02dE%02d" % (hyp["season"], hyp["episode"])) if hyp else "?"
        grund = (" (%s)" % x["flag_reason"]) if x["flag_reason"] else ""
        conf = (" %.2f" % x["confidence"]) if x["confidence"] else ""
        print("  %-12s %-9s %s%s%s" % (x["playlist"], x["status"], se, conf, grund))
    for n in res["fusion"]["notes"]:
        print("  ! %s" % n)

    # 5) Benennungs-Plan (nur confirmed + Bruecke; Trockenlauf)
    if args.series:
        plan = name_mod.build_plan(res["manifest"], args.series)
        name_mod.save_plan(plan, out_dir, series=args.series)
        if plan["items"]:
            print("\nBenennungs-Plan (%d Eintraege, Trockenlauf):"
                  % len(plan["items"]))
            for it in plan["items"]:
                print("  %s -> %s" % (it["source_file"], it["target_name"]))
        else:
            print("\nBenennungs-Plan leer: es wird nur confirmed MIT "
                  "Segment-Map-Bruecke benannt (INV-2) – vor dem Rip gibt es "
                  "keine MKVs.")

    n_flag = len(res["review"]["flagged"])
    print("\nErgebnis: %d confirmed, %d flagged  ->  %s"
          % (sum(1 for x in res["fusion"]["assignments"]
                 if x["status"] == "confirmed"), n_flag, out_dir))
    if n_flag:
        print("flagged wartet auf den Handcheck (review_manifest.json) – "
              "nichts davon wird automatisch bewegt (INV-8).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
