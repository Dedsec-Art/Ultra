# core/diagnose.py
# Disc-Reihenfolge DIAGNOSTIZIEREN, ohne zu rippen: erkennt die Episoden-Playlists
# anhand der Laufzeit und zeigt, was jede unabhaengige Methode (index.bdmv, Menue,
# Play-All, Body-Clip, First-Clip) als Reihenfolge liefert – plus das Konsens-Urteil.
# Gut zum Gegenpruefen an echten Discs. Reine Logik (keine GUI). Wirft nie.
from pathlib import Path

try:                                  # als Paket importiert (ripper_py.core.diagnose)
    from . import bdmv_nav
    from .order_consensus import decide_consensus
except ImportError:                   # standalone (Verzeichnis 'core' auf sys.path)
    import bdmv_nav
    from order_consensus import decide_consensus


def _fmt_secs(s):
    s = int(s or 0)
    return f"{s // 60:d}:{s % 60:02d}"


def _fmt_order(order):
    return " → ".join(f"{p:05d}" for p in order) if order else "—"


def detect_episode_playlists(playlists: dict):
    """playlists: {pl_num: (clips, dur_secs)}. Gibt sortierte Liste der Playlist-Nummern
    zurueck, deren Laufzeit im typischen Episodenband liegt (Median der laengeren
    Haelfte, 0.55x..1.6x) – filtert Extras (zu kurz) und Play-All (zu lang)."""
    durs = sorted((d for (_c, d) in playlists.values() if d and d > 0), reverse=True)
    if not durs:
        return []
    upper = durs[:max(1, len(durs) // 2)]
    med = upper[len(upper) // 2]
    if med <= 0:
        return []
    lo, hi = med * 0.55, med * 1.6
    return sorted(pl for pl, (_c, d) in playlists.items() if d and lo <= d <= hi)


def diagnose_disc(disc_root) -> list:
    """Erzeugt einen lesbaren Diagnose-Report (Liste von Zeilen) fuer eine Disc/BDMV.
    disc_root: Pfad zur Disc-Wurzel ODER zum BDMV-Ordner ODER dessen Elternordner."""
    lines = []
    try:
        root = Path(disc_root)
        # BDMV finden (Wurzel, BDMV selbst oder Elternordner)
        bdmv = bdmv_nav._bdmv_dir(root)
        if bdmv is None and root.name.upper() == "BDMV":
            bdmv = root
            root = root.parent
        if bdmv is None:
            return [f"Kein BDMV-Ordner unter: {root}"]
        pl_dir = None
        for name in ("PLAYLIST", "playlist"):
            if (bdmv / name).is_dir():
                pl_dir = bdmv / name
                break
        if pl_dir is None:
            return [f"Kein PLAYLIST-Ordner in: {bdmv}"]

        # Alle Playlists parsen
        playlists = {}
        for f in sorted(pl_dir.glob("*.mpls")):
            if f.stem.isdigit():
                r = bdmv_nav.parse_mpls(f)
                if r is not None:
                    clips, dur = r
                    playlists[int(f.stem)] = (clips, dur)
        if not playlists:
            return [f"Keine lesbaren .mpls in: {pl_dir}"]

        ep_pls = detect_episode_playlists(playlists)
        menu_type = bdmv_nav.detect_menu_type(str(root)) or "unbekannt"

        lines.append("=" * 60)
        lines.append(f"Disc-Reihenfolge-Diagnose   ({pl_dir})")
        lines.append(f"Menue-Typ: {menu_type}   ·   Playlists gesamt: {len(playlists)}")
        lines.append("=" * 60)
        lines.append(f"Erkannte Episoden ({len(ep_pls)}):")
        for pl in ep_pls:
            _clips, dur = playlists[pl]
            lines.append(f"   {pl:05d}.mpls   {_fmt_secs(dur)}")
        if len(ep_pls) < 2:
            lines.append("")
            lines.append("Zu wenige Episoden-Playlists erkannt – Diagnose nicht aussagekraeftig.")
            return lines

        ep_set = set(ep_pls)
        nep = len(ep_pls)
        root_s = str(root)

        def _full(order):
            if not order:
                return None
            seq = [p for p in order if p in ep_set]
            return tuple(seq) if len(seq) == nep and set(seq) == ep_set else None

        # Unabhaengige Methoden
        raw = {
            "index.bdmv": bdmv_nav.read_index_title_order(root_s),
            "Menue":      bdmv_nav.read_playlist_order(root_s),
            "Play-All":   bdmv_nav.episode_order_from_playall(root_s, ep_pls),
            "Body-Clip":  bdmv_nav.order_by_body_clip(root_s, ep_pls),
            "First-Clip": bdmv_nav.order_by_clips(root_s, ep_pls),
        }
        methods = {}
        lines.append("")
        lines.append("Reihenfolge je Methode (auf Episoden gefiltert):")
        for name, order in raw.items():
            full = _full(order)
            if full:
                methods[name] = full
                lines.append(f"   {name:11s} {_fmt_order(full)}")
            else:
                lines.append(f"   {name:11s} —  (nicht verfuegbar/unvollstaendig)")

        # Konsens
        res = decide_consensus(methods, None)
        lines.append("")
        if res["confidence"] == "bestaetigt":
            lines.append(f"KONSENS: ✓ bestaetigt durch {', '.join(res['agree'])} "
                         f"-> {_fmt_order(res['best_order'])}")
        elif res["confidence"] == "unsicher":
            lines.append("KONSENS: ⚠ unsicher – die Methoden widersprechen sich. "
                         "Per Vorschau/VLC oder Inhalt pruefen.")
        else:
            who = f" ({res['agree'][0]})" if res.get("agree") else ""
            lines.append(f"KONSENS: ℹ nicht gegengeprueft{who} – nur eine/keine Methode "
                         "lieferte eine vollstaendige Reihenfolge.")
        lines.append("Hinweis: Laufzeit-/DVD-Abgleich (TMDB) laeuft separat in Ultra.")
        return lines
    except Exception as e:
        return lines + [f"[Diagnose-Fehler] {type(e).__name__}: {e}"]
