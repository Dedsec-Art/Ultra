# core/segments.py
"""
Seamless-Branching- / Segment-Analyse  —  die *härtere* Reihenfolge-Frage.

Hintergrund (aus der Projektdoku, Teil D.5):
TV-Blu-rays bauen Episoden oft aus *geteilten Segmenten* zusammen (gemeinsames
Intro / Outro / Sender-Logo). Eine Playlist ist eine **Sequenz von Clip-Segmenten**;
die eigentliche Folge steckt in den *einzigartigen* Body-Segmenten. Zusätzlich gibt
es meist eine **„Play All"-Playlist**, die alle Episoden hintereinander verkettet —
und damit die **disc-eigene Soll-Reihenfolge** verrät, selbst wenn die Dateinamen
(00801.mpls, 00802.mpls …) bewusst anders sortiert sind.

Dieses Modul arbeitet **rein auf Clip-ID-Sequenzen** (die `core/mpls.py` bereits
liefert) und braucht weder Disc noch externe Tools. Als Reihenfolge gibt es nur
noch einen vollständigen, eindeutigen Play-All-Beweis zurück. Body-Clips bleiben
Diagnosedaten; ihre Nummernfolge ist kein unabhängiger Identitätsbeweis.

Alle Funktionen sind seiteneffektfrei und werfen nie.
"""

from collections import Counter


# ── Normalisierung ────────────────────────────────────────────────────────────

def from_mpls_playlists(playlists):
    """Wandelt die Ausgabe von ``mpls.analyze_disc()['playlists']`` –
    Liste von ``(stem, {'items': int, 'clips': [...]})`` – in die hier genutzte
    Normalform um: Liste von ``{'stem', 'clips', 'items'}``. Pure. Wirft nie."""
    out = []
    try:
        entries = list(playlists or [])
    except Exception:
        return out
    for entry in entries:
        try:
            stem, info = entry
            clips = list((info or {}).get("clips", []) or [])
            items = int((info or {}).get("items", len(clips)) or 0)
        except Exception:
            continue
        if stem:
            out.append({"stem": str(stem), "clips": clips, "items": items})
    return out


def _clips(pl):
    try:
        if not isinstance(pl, dict):
            return []
        raw = pl.get("clips", []) or []
        if isinstance(raw, (str, bytes, bytearray, dict)):
            return []
        return list(raw)
    except Exception:
        return []


# ── Play-All finden ───────────────────────────────────────────────────────────

def guess_play_all(playlists):
    """Rät die „Play All"-Playlist: die mit den **meisten Clip-Segmenten**
    (verkettet alle Episoden). Tie-Break: meiste PlayItems, dann Stem. Liefert den
    Stem oder ``None``. Pure.

    Eine echte Play-All muss deutlich mehr Segmente haben als eine Einzelepisode –
    ist nur *eine* Playlist vorhanden oder sind alle gleich lang, gilt es als
    'keine Play-All' (None)."""
    try:
        pls = [p for p in list(playlists or [])
               if isinstance(p, dict) and p.get("stem") and _clips(p)]
        if len(pls) < 2:
            return None

        def rank_key(p):
            try:
                items = int(p.get("items", 0) or 0)
            except Exception:
                items = 0
            return len(_clips(p)), items, str(p.get("stem"))

        ranked = sorted(pls, key=rank_key, reverse=True)
        top, second = ranked[0], ranked[1]
        # Play-All muss echt größer sein als die nächstgrößere Playlist.
        if len(_clips(top)) <= len(_clips(second)):
            return None
        return top.get("stem")
    except Exception:
        return None


# ── Geteilte Segmente / Body ──────────────────────────────────────────────────

def segment_counts(playlists, exclude_stem=None):
    """Zählt, in wie vielen Playlists jedes Clip-Segment vorkommt (die Play-All
    optional ausgeschlossen). Liefert ``collections.Counter``. Pure."""
    c = Counter()
    try:
        entries = list(playlists or [])
    except Exception:
        return c
    for p in entries:
        try:
            if (not isinstance(p, dict)
                    or (exclude_stem is not None
                        and p.get("stem") == exclude_stem)):
                continue
            for clip in set(_clips(p)):  # je Playlist nur einmal zählen
                c[clip] += 1
        except Exception:
            continue
    return c


def shared_segments(playlists, play_all=None, min_share=2):
    """Menge der *geteilten* Segmente (Intro/Outro/Logo): Clips, die in
    ``min_share`` oder mehr **Episoden**-Playlists vorkommen (die Play-All zählt
    nicht mit, damit sie die Häufigkeit nicht verfälscht). Liefert ``set``. Pure."""
    counts = segment_counts(playlists, exclude_stem=play_all)
    try:
        threshold = max(2, int(min_share))
    except Exception:
        threshold = 2
    return {clip for clip, n in counts.items() if n >= threshold}


def episode_bodies(playlists, shared, play_all=None):
    """Body-Segmente je Episode = Clips **ohne** die geteilten Segmente. Die
    Play-All wird übersprungen. Liefert ``{stem: [body_clip, ...]}`` (Reihenfolge
    erhalten). Pure."""
    bodies = {}
    try:
        entries = list(playlists or [])
        shared_set = set(shared or [])
    except Exception:
        return bodies
    for p in entries:
        try:
            if not isinstance(p, dict):
                continue
            stem = p.get("stem")
            if not stem or stem == play_all:
                continue
            body = [c for c in _clips(p) if c not in shared_set]
            # Fällt (durch reines Teilen) alles weg, nimm die Originalclips als Body.
            bodies[stem] = body or _clips(p)
        except Exception:
            continue
    return bodies


# ── Reihenfolge aus der Play-All ableiten ─────────────────────────────────────

def order_from_play_all(play_all_clips, bodies, allowed_extras=()):
    """Leitet die Episoden-Reihenfolge aus der Position ihrer Body-Segmente
    innerhalb der Play-All-Clip-Sequenz ab. Das ist die **disc-eigene
    Soll-Reihenfolge** – unabhängig von Dateinamen.

    play_all_clips : Clip-Sequenz der Play-All (list).
    bodies         : ``{stem: [body_clip, ...]}``.
    allowed_extras : nachweislich geteilte Intro-/Outro-Clips. Jeder sonstige
                     unbeanspruchte Play-All-Clip macht die Kette unvollstaendig.

    Liefert eine Liste von Stems in Play-All-Reihenfolge oder None. Jeder Body
    muss vollständig und genau einmal in der Play-All verortbar sein. Fehlende,
    wiederholte oder überlappende Bodies werden niemals alphabetisch ergänzt.
    Pure, wirft nie."""
    try:
        clips = list(play_all_clips or [])
        if not isinstance(bodies, dict) or len(bodies) < 2 or not clips:
            return None
        if isinstance(allowed_extras, (str, bytes, bytearray, dict)):
            return None
        allowed = set(allowed_extras or ())
        positions = {}
        claimed_body_clips = set()
        for stem, raw_body in bodies.items():
            if stem is None or isinstance(raw_body, (str, bytes, bytearray)):
                return None
            body = list(raw_body or [])
            if not body or len(set(body)) != len(body):
                return None
            # Zwei Episoden dürfen sich keinen vermeintlich einzigartigen Body-
            # Clip teilen. Das wäre ein unentfernter Shared-Clip, kein Beweis.
            if claimed_body_clips.intersection(body):
                return None
            claimed_body_clips.update(body)
            body_positions = []
            for body_clip in body:
                hits = [i for i, play_clip in enumerate(clips)
                        if play_clip == body_clip]
                if len(hits) != 1:
                    return None
                body_positions.append(hits[0])
            if any(a >= b for a, b in zip(body_positions, body_positions[1:])):
                return None
            positions[stem] = (body_positions[0], body_positions[-1])
        # Ein zusaetzlicher, keiner Episode und keinem nachweislich geteilten
        # Intro/Outro zugeordneter Clip kann Bonusmaterial/Branching sein.
        # Dann ist die Play-All keine exakte Verkettung der Kandidaten.
        if any(clip not in claimed_body_clips and clip not in allowed
               for clip in clips):
            return None
        if len(set(positions.values())) != len(positions):
            return None
        ordered = sorted(positions.items(), key=lambda item: item[1])
        # Mehrclip-Bodies duerfen sich auch zeitlich nicht verschachteln. Eine
        # Folge mit Treffern vor UND nach dem kompletten Body einer anderen
        # Folge ist Branching/Seamless-Authoring, keine lineare Episodenkette.
        spans = [span for _stem, span in ordered]
        if any(left[1] >= right[0]
               for left, right in zip(spans, spans[1:])):
            return None
        return [stem for stem, _span in ordered]
    except Exception:
        return None


# ── Gesamtauswertung ──────────────────────────────────────────────────────────

def analyze(playlists, expected_count=None, min_share=2):
    """Vollständige Segment-Analyse einer Disc.

    playlists      : Normalform (siehe ``from_mpls_playlists``) ODER die rohe
                     ``(stem, info)``-Liste aus ``mpls`` (wird automatisch erkannt).
    expected_count : erwartete Episodenanzahl (z.B. aus TMDB) – nur für die
                     Konfidenz-/Kapitel-Split-Hinweise.

    Liefert ein Dict:
      play_all      : Stem der Play-All | None
      shared        : sortierte Liste geteilter Segmente
      bodies        : {stem: [body_clip, ...]}
      order         : abgeleitete Episoden-Reihenfolge (Stems) | None
      method        : 'play_all' | None
      confidence    : 'hoch' | 'mittel' | 'niedrig'
      ambiguous     : [Stem, ...] – Episoden mit identischem Body (Branching-Risiko)
      needs_split   : bool – aufgelöste Episodenzahl < expected_count (Doppelfolgen)
      notes         : [str, ...]
    Pure. Wirft nie."""
    # Rohe (stem, info)-Liste automatisch normalisieren. Beliebiger Müll wird
    # verworfen; damit bleibt der öffentliche Wirft-nie-Contract erhalten.
    try:
        raw_playlists = list(playlists or [])
    except Exception:
        raw_playlists = []
    normalized = []
    for entry in raw_playlists:
        try:
            if isinstance(entry, dict):
                stem = entry.get("stem")
                if not stem:
                    continue
                clips = _clips(entry)
                items = int(entry.get("items", len(clips)) or 0)
                normalized.append({"stem": str(stem), "clips": clips,
                                   "items": items})
            else:
                normalized.extend(from_mpls_playlists([entry]))
        except Exception:
            continue
    playlists = normalized

    notes = []
    out = {
        "play_all": None, "shared": [], "bodies": {}, "order": None,
        "method": None, "confidence": "niedrig", "ambiguous": [],
        "needs_split": False, "notes": notes,
    }
    if not playlists:
        notes.append("Keine Playlists übergeben.")
        return out

    play_all = guess_play_all(playlists)
    shared = shared_segments(playlists, play_all=play_all, min_share=min_share)
    bodies = episode_bodies(playlists, shared, play_all=play_all)
    out["play_all"] = play_all
    out["shared"] = sorted(shared, key=str)
    out["bodies"] = bodies

    # Branching-Ambiguität: mehrere Episoden mit identischem Body-Set.
    sig = {}
    for stem, body in bodies.items():
        key = tuple(body)
        sig.setdefault(key, []).append(stem)
    ambiguous = sorted(s for group in sig.values() if len(group) > 1 for s in group)
    out["ambiguous"] = ambiguous
    if ambiguous:
        notes.append(f"Identische Body-Segmente bei: {', '.join(ambiguous)} "
                     f"→ Reihenfolge dort nicht eindeutig (Branching).")

    # Reihenfolge nur aus einem vollständigen, eindeutigen Play-All-Beweis.
    # Eine Body-Clip-Nummernfolge wäre lediglich eine numerische Heuristik und
    # wird hier bewusst nicht als Segment-Reihenfolge ausgegeben.
    n = len(bodies)
    if play_all and not ambiguous and n >= 2:
        play_all_clips = next((_clips(p) for p in playlists
                               if p.get("stem") == play_all), [])
        order = order_from_play_all(play_all_clips, bodies, shared)
        if (order is not None and len(order) == n
                and len(set(order)) == n and set(order) == set(bodies)):
            out["order"] = order
            out["method"] = "play_all"
            out["confidence"] = "hoch"
        else:
            notes.append("Play-All deckt nicht jeden Episoden-Body vollständig "
                         "und eindeutig ab – keine Reihenfolge abgeleitet.")

    # Doppelfolgen-Hinweis (Kapitel-Split, siehe chapter_split.py).
    if expected_count:
        try:
            exp = int(expected_count)
            if 0 < n < exp:
                out["needs_split"] = True
                notes.append(f"Aufgelöste Episoden ({n}) < erwartet ({exp}) "
                             f"→ evtl. Kapitel-Split nötig (Doppelfolgen pro Playlist).")
        except Exception:
            pass

    return out


def order_as_method(analysis):
    """Bequemer Adapter für ``order_consensus.decide_consensus``: liefert die
    abgeleitete Reihenfolge als Tupel (oder ``None``), sodass sie als eine
    unabhängige Methode eingehängt werden kann. Pure."""
    try:
        if (not isinstance(analysis, dict)
                or analysis.get("method") != "play_all"
                or analysis.get("confidence") != "hoch"):
            return None
        order = tuple(analysis.get("order") or ())
        bodies = analysis.get("bodies") or {}
        if (len(order) < 2 or len(set(order)) != len(order)
                or set(order) != set(bodies)):
            return None
        return order
    except Exception:
        return None
