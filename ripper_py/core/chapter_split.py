# core/chapter_split.py
"""
Kapitel-Split für **Doppelfolgen** (mehrere Episoden in einer Playlist).

Aus der Projektdoku (Teil D.5 / E.2): Für Blu-ray gibt es **kein**
`manualdvd`-Äquivalent. Wenn eine physische Playlist mehrere Episoden enthält
(aufgelöste Playlist-Anzahl < erwartete Episodenanzahl aus TMDB), wird an den
**Kapitelgrenzen** getrennt – über ``mkvmerge --split chapters:…``.

Reine Logik (Regel/Grenzen/Befehlsbau) ist testbar; nur der dünne ``split_file``
ruft mkvmerge als Subprozess auf. Wirft nie nach außen.
"""

import os
import json
import subprocess
from pathlib import Path

_CNW = 0x08000000 if os.name == "nt" else 0


# ── mkvmerge -J: Kapitel zählen ───────────────────────────────────────────────

def chapter_count(mkvmerge_json_text):
    """Anzahl Kapitel-Einträge aus ``mkvmerge -J``-Ausgabe. 0 bei Fehler. Pure."""
    try:
        info = json.loads(mkvmerge_json_text)
    except Exception:
        return 0
    total = 0
    for ch in info.get("chapters", []) or []:
        try:
            total += int(ch.get("num_entries", 0) or 0)
        except Exception:
            continue
    return total


# ── Regel & Grenzen (pure) ────────────────────────────────────────────────────

def needs_chapter_split(n_resolved, n_expected):
    """True, wenn weniger Playlists aufgelöst wurden als erwartet – dann steckt
    vermutlich mehr als eine Episode in mindestens einer Playlist. Pure."""
    try:
        return 0 < int(n_resolved) < int(n_expected)
    except Exception:
        return False


def episodes_per_playlist(n_resolved, n_expected):
    """Grobe Schätzung, wie viele Episoden je Playlist stecken (aufgerundet).
    Beispiel: 3 Playlists, 6 erwartet → 2. Pure."""
    try:
        r, e = int(n_resolved), int(n_expected)
        if r <= 0:
            return 1
        return max(1, round(e / r))
    except Exception:
        return 1


def even_boundaries(total_chapters, n_parts):
    """Kapitel-Nummern (1-basiert), an denen je ein **neuer** Teil beginnt, bei
    gleichmäßiger Aufteilung. Die erste Grenze (Kapitel 1) wird nicht gelistet.

    Beispiel: total=12, n_parts=2 → [7];  total=12, n_parts=3 → [5, 9]. Pure.
    Gibt [] zurück, wenn kein sinnvoller Split möglich ist (z.B. n_parts<2 oder
    weniger Kapitel als Teile)."""
    try:
        total, n = int(total_chapters), int(n_parts)
    except Exception:
        return []
    if n < 2 or total < n:
        return []
    out = []
    for k in range(1, n):
        b = round(k * total / n) + 1      # +1: mkvmerge-Kapitel sind 1-basiert
        b = min(max(b, 2), total)
        if b not in out:
            out.append(b)
    return out


def split_chapters_arg(boundaries):
    """Baut das mkvmerge-Argument ``chapters:A,B,…`` aus Grenz-Kapitelnummern.
    Leere Grenzen → ``chapters:all`` (jedes Kapitel eine Datei). Pure."""
    bs = [int(b) for b in (boundaries or []) if int(b) >= 2]
    if not bs:
        return "chapters:all"
    return "chapters:" + ",".join(str(b) for b in sorted(set(bs)))


def build_split_cmd(mkvmerge, src, out_path, boundaries=None):
    """Baut den mkvmerge-Split-Befehl. mkvmerge nummeriert die Ausgabedateien
    automatisch (``name-001.mkv``, ``name-002.mkv`` …). Pure.

    out_path : gewünschter Basisname (z.B. ``…/Serie - S01E01.mkv``)."""
    arg = split_chapters_arg(boundaries)
    return [str(mkvmerge), "-o", str(out_path), "--split", arg, str(src)]


def rename_plan(produced, first_season, first_episode, series_pattern):
    """Ordnet den nummerierten Split-Ausgaben fortlaufende S/E-Namen zu. Pure.

    produced       : Liste erzeugter Dateipfade (in Reihenfolge).
    series_pattern : Funktion (season, episode) -> Zielname/-pfad (str).

    Liefert Liste ``[(src, ziel), …]``."""
    plan = []
    ep = int(first_episode)
    for src in produced:
        plan.append((src, series_pattern(int(first_season), ep)))
        ep += 1
    return plan


# ── Dünner Runner ─────────────────────────────────────────────────────────────

def _mkvmerge_json(mkvmerge, src, timeout=120):
    if not mkvmerge or not Path(str(src)).exists():
        return ""
    try:
        r = subprocess.run([str(mkvmerge), "-J", str(src)],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, creationflags=_CNW)
        return r.stdout or ""
    except Exception:
        return ""


def count_chapters(src, mkvmerge, timeout=120):
    """Liest die Kapitelanzahl einer MKV/Playlist über mkvmerge. 0 bei Fehler.
    Wirft nie."""
    return chapter_count(_mkvmerge_json(mkvmerge, src, timeout=timeout))


def split_file(mkvmerge, src, out_path, boundaries=None, *, timeout=None):
    """Teilt ``src`` an Kapitelgrenzen. Liefert (ok, produced:list[str], err).

    Existiert mkvmerge nicht oder fehlt die Quelle → (False, [], grund).
    Wirft nie."""
    if not mkvmerge or not Path(str(mkvmerge)).exists():
        return False, [], "mkvmerge nicht gefunden"
    src_p = Path(str(src))
    if not src_p.exists():
        return False, [], "Quelldatei fehlt"
    cmd = build_split_cmd(mkvmerge, src, out_path, boundaries)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, creationflags=_CNW)
    except Exception as e:
        return False, [], f"{type(e).__name__}: {e}"

    # Erzeugte Teile einsammeln (mkvmerge hängt -001/-002 vor die Endung).
    out_p = Path(str(out_path))
    produced = sorted(str(p) for p in out_p.parent.glob(out_p.stem + "-*" + out_p.suffix))
    if r.returncode in (0, 1) and produced:      # 1 = Warnungen, i.d.R. ok
        return True, produced, ""
    err = (r.stderr or r.stdout or f"Exit {r.returncode}")[-300:]
    return False, produced, err
