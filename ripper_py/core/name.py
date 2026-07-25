# core/name.py  –  Benennung: FileBot-Handoff, Trockenlauf zuerst (M3, Phase 1b)
#
# Brief §7.8, Variante A: identify benennt provisorisch "Serie - S01E01.mkv",
# FileBot matcht gegen die DB und schreibt kanonische Namen + Artwork.
#
# HARTE REGELN (Contract §1 / INV-2 / INV-8):
#  - Benannt wird NUR status == confirmed. flagged/rejected erreichen dieses
#    Modul nie als Plan-Eintrag – flagged wartet auf den Menschen (review).
#  - Ohne source_file (= ohne Segment-Map-Brücke) wird NICHTS benannt (INV-2).
#  - Default ist der Trockenlauf (--action test); echtes Umbenennen ist eine
#    bewusste, separate Entscheidung.
import json
from pathlib import Path

try:                                  # als Paket importiert
    from . import manifest as _manifest
except ImportError:                   # standalone ('core' auf sys.path)
    import manifest as _manifest


def provisional_name(series, season, episode, ext=".mkv"):
    """Variante A: provisorischer Name 'Serie - S01E01.mkv'. Pure."""
    safe = "".join(ch for ch in str(series) if ch not in '\\/:*?"<>|').strip()
    return "%s - S%02dE%02d%s" % (safe or "Serie", int(season), int(episode), ext)


def build_plan(manifest_dict, series, source_dir=None):
    """Benennungs-Plan aus dem fortgeschriebenen Disc-Manifest. Pure. Wirft nie.

    -> {"items": [{source_file, source_path, target_name, season, episode}],
        "skipped": [{playlist, reason}]}  – items NUR für confirmed + Brücke."""
    plan = {"items": [], "skipped": []}
    for e in (manifest_dict or {}).get("episodes", []):
        pl = e.get("playlist")
        if e.get("status") != _manifest.STATUS_CONFIRMED:
            plan["skipped"].append(
                {"playlist": pl,
                 "reason": "status=%s (nur confirmed wird benannt)"
                           % e.get("status")})
            continue
        if not e.get("source_file"):
            plan["skipped"].append(
                {"playlist": pl,
                 "reason": "keine MKV über die Segment-Map-Brücke (INV-2)"})
            continue
        hyp = e.get("hypothesis") or {}
        src = e["source_file"]
        plan["items"].append({
            "source_file": src,
            "source_path": str(Path(source_dir) / src) if source_dir else src,
            "target_name": provisional_name(series, hyp.get("season", 0),
                                            hyp.get("episode", 0)),
            "season": hyp.get("season"),
            "episode": hyp.get("episode"),
        })
    return plan


def filebot_cmd(plan_items, series, db="TheMovieDB::TV", fmt="{plex}",
                action="test", filebot_exe="filebot"):
    """FileBot-Kommando für den Plan – Default ist der TROCKENLAUF
    (--action test, Brief §7.8). Leerer Plan -> None (FileBot wird für
    flagged/rejected NIE aufgerufen; die sind gar nicht erst im Plan). Pure."""
    if not plan_items:
        return None
    cmd = [filebot_exe, "-rename"]
    cmd += [it["source_path"] for it in plan_items]
    cmd += ["--db", db, "--q", str(series), "--format", fmt,
            "--action", str(action), "-non-strict"]
    return cmd


def save_plan(plan, out_dir, series=None):
    """Artefakte (Contract §2): filebot_plan.json + rename_preview.txt.
    -> Liste geschriebener Pfade. Wirft nie."""
    written = []
    try:
        out = Path(out_dir)
        p1 = out / "filebot_plan.json"
        _manifest.atomic_write_text(
            p1, json.dumps({"series": series, "plan": plan},
                           ensure_ascii=False, indent=2))
        written.append(str(p1))
        lines = ["# Trockenlauf-Vorschau (nichts wurde umbenannt)"]
        for it in plan.get("items", []):
            lines.append("%s  ->  %s" % (it["source_file"], it["target_name"]))
        for sk in plan.get("skipped", []):
            lines.append("ÜBERSPRUNGEN %s: %s" % (sk["playlist"], sk["reason"]))
        p2 = out / "rename_preview.txt"
        _manifest.atomic_write_text(p2, "\n".join(lines) + "\n")
        written.append(str(p2))
    except Exception:
        pass
    return written
