# core/bdj_scan.py – zwei experimentelle BD-J-/Authoring-Diagnosen.
#
# 1) JAR-Scan: BD-J-Xlets/-Ressourcen koennen Episoden-Playlists erwaehnen.
#    Deren erste Byteposition ist jedoch KEINE Ausfuehrungsreihenfolge:
#    Constant-Pool, Ressourcen, tote Pfade und Verzweigungen koennen beliebig
#    angeordnet sein. Der Parser bleibt fuer Diagnose/Recherche erhalten,
#    erzeugt im produktiven Konsens aber bewusst keine Stimme.
#
# 2) „Datei-Zeit"-Stimme (Authoring-Zeitstempel): Die .mpls-Dateien tragen im
#    UDF-Dateisystem die Zeitstempel des Authorings. Werden Folgen einzeln
#    kompiliert, folgen die Zeiten der PRODUKTIONS-Reihenfolge – unabhaengig
#    davon, wie die Nummern (absichtlich) verwuerfelt wurden. Strenge Wachen:
#    Batch-Authoring (alle Zeiten fast gleich) liefert None statt Rauschen.
#
# Beide Funktionen sind lokale Heuristiken mit Wachen („lieber None als falsch")
# und werfen nie. Nur Datei-Zeit ist als schwache, nummernkorrelierte Stimme
# verdrahtet; der JAR-Scan ist ausschliesslich diagnostisch.

import re
import zipfile
from pathlib import Path

# Eintraege, die typischerweise Text/Code enthalten (Playlist-Referenzen).
# Reine Mediendateien werden uebersprungen – 5-Ziffern-Folgen in PNG/JPG
# waeren Zufallstreffer.
_TEXTY_SUFFIXES = ("", ".class", ".xml", ".properties", ".txt", ".json",
                   ".perm", ".mf", ".sf", ".ini", ".cfg", ".dat")

_MAX_ENTRY_BYTES = 4 * 1024 * 1024      # je JAR-Eintrag
_MAX_TOTAL_BYTES = 64 * 1024 * 1024     # Gesamtbudget je Disc


def _jar_dir(disc_root):
    """BDMV/JAR-Ordner (case-tolerant) oder None."""
    try:
        root = Path(disc_root)
        for bd in ("BDMV", "bdmv"):
            for jd in ("JAR", "jar"):
                p = root / bd / jd
                if p.is_dir():
                    return p
    except Exception:
        pass
    return None


def _candidate_playlists(values):
    """Return a strict, unique playlist universe including valid ``00000``."""
    try:
        if (values is None
                or isinstance(values, (str, bytes, bytearray, dict))):
            return None
        raw = tuple(values)
        if (len(raw) < 2
                or any(type(value) is not int
                       or not 0 <= value <= 99_999
                       for value in raw)
                or len(set(raw)) != len(raw)):
            return None
        return tuple(sorted(raw))
    except Exception:
        return None


def jar_playlist_order(disc_root, ep_pls):
    """Diagnose: Playlists nach erster Erwaehnung in BD-J-JAR-Dateien.

    Das Resultat ist keine belegte Java-/Menue-Ausfuehrungsreihenfolge und darf
    nicht als automatische Konsensstimme verwendet werden. Es dient nur dazu,
    relevante Xlets/Ressourcen fuer eine gefuehrte Analyse einzugrenzen.
    Liefert tuple(mpls, ...) oder None.

    Wachen:
      - nur BEKANNTE Episoden-Playlists zaehlen (ep_pls),
      - bevorzugt Treffer MIT ".mpls"-Suffix; nur wenn es davon < 2 gibt,
        zaehlen nackte 5-Ziffern-Strings in text-artigen Eintraegen,
      - mindestens 2 verschiedene Playlists gefunden, sonst None.
    Wirft nie."""
    try:
        eps = _candidate_playlists(ep_pls)
        if eps is None:
            return None
        jd = _jar_dir(disc_root)
        if jd is None:
            return None
        jars = sorted(jd.glob("*.jar"))
        if not jars:
            return None

        needles_mpls = {e: f"{e:05d}.mpls".encode("ascii") for e in eps}
        needles_bare = {e: f"{e:05d}".encode("ascii") for e in eps}
        first_mpls: dict = {}
        first_bare: dict = {}
        offset = 0          # globale Position ueber alle JARs/Eintraege
        budget = _MAX_TOTAL_BYTES

        for jar in jars:
            try:
                with zipfile.ZipFile(jar) as zf:
                    for info in zf.infolist():
                        if info.is_dir() or info.file_size > _MAX_ENTRY_BYTES:
                            continue
                        suffix = Path(info.filename).suffix.lower()
                        if suffix not in _TEXTY_SUFFIXES:
                            continue
                        if budget <= 0:
                            break
                        try:
                            data = zf.read(info)
                        except Exception:
                            continue
                        budget -= len(data)
                        for e in eps:
                            if e not in first_mpls:
                                i = data.find(needles_mpls[e])
                                if i >= 0:
                                    first_mpls[e] = offset + i
                            if e not in first_bare:
                                i = data.find(needles_bare[e])
                                if i >= 0:
                                    first_bare[e] = offset + i
                        offset += len(data) + 1
            except Exception:
                continue

        found = first_mpls if len(first_mpls) >= 2 else first_bare
        if len(found) < 2:
            return None
        order = tuple(sorted(found, key=lambda e: found[e]))
        return order
    except Exception:
        return None


def mpls_mtime_order(disc_root, ep_pls, *, min_span=60.0, min_gap=1.0):
    """„Datei-Zeit"-Stimme: Episoden-Playlists nach Authoring-Zeitstempel
    (st_mtime der .mpls im BDMV/PLAYLIST). Liefert tuple(mpls, ...) oder None.

    Wachen (Batch-Authoring aussortieren – lieber None als Rauschen):
      - jede Episoden-mpls muss existieren und lesbar sein,
      - paarweiser Mindestabstand min_gap Sekunden,
      - Gesamtspannweite mindestens min_span Sekunden (sonst wurden alle
        Playlists im selben Kompilier-Lauf erzeugt -> keine Information).
    Wirft nie."""
    try:
        eps = _candidate_playlists(ep_pls)
        if eps is None:
            return None
        root = Path(disc_root)
        pl_dir = None
        for bd in ("BDMV", "bdmv"):
            for pd in ("PLAYLIST", "playlist"):
                cand = root / bd / pd
                if cand.is_dir():
                    pl_dir = cand
                    break
            if pl_dir:
                break
        if pl_dir is None:
            return None
        times = {}
        for e in eps:
            p = pl_dir / f"{e:05d}.mpls"
            if not p.exists():
                p2 = pl_dir / f"{e:05d}.MPLS"
                if not p2.exists():
                    return None
                p = p2
            times[e] = float(p.stat().st_mtime)
        vals = sorted(times.values())
        if vals[-1] - vals[0] < float(min_span):
            return None                      # Batch-Authoring -> wertlos
        if any(b - a < float(min_gap) for a, b in zip(vals, vals[1:])):
            return None                      # Zeiten nicht unterscheidbar
        return tuple(sorted(times, key=lambda e: times[e]))
    except Exception:
        return None
