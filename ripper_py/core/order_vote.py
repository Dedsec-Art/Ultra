# core/order_vote.py
"""
Robuste Konsens-Entscheidung fuer die Episodenreihenfolge in Ultra.

Verbessert den bisherigen Exakt-Vergleich (core/order_consensus.py) in drei
Punkten:

1. GEWICHTE — disc-eigene Quellen zaehlen mehr als Vermutungen. Die
   vollstaendige, verbindliche Tabelle steht in ``DEFAULT_WEIGHTS`` (13
   Blu-ray-Kernstimmen plus verifizierte Warner-/DVD-Spezialquellen).
   Ein frueheres 2:2-„Patt" (z. B. Play-All+Menü gegen Clip+bdpl) loest sich
   damit fast immer sauber auf.

2. RANG-KONSENS — stimmen die Methoden nicht EXAKT ueberein, wird ihre NAEHE
   beruecksichtigt (Kendall-Uebereinstimmung der Paar-Reihenfolgen). Sind sich
   die Methoden im Kern einig (nur z. B. zwei Nachbarn vertauscht), liefert
   eine gewichtete Borda-Zaehlung die wahrscheinlichste Reihenfolge
   („wahrscheinlich") statt vorschnell „unsicher" zu melden.

3. LAUFZEIT-STIMME — runtime_method() macht den TMDB/AniList-Laufzeit-
   Abgleich (Ungarische Methode aus ep_match) zu einer eigenstaendigen,
   unabhaengigen Stimme im Konsens, mit strengen Plausibilitaets-Wachen
   (vollstaendiges Episodenfenster, Mindestabstand der Laufzeiten,
   Fit-Toleranz je Zuordnung).

4. KORRELATIONS-SCHUTZ — technisch gekoppelte Methoden bilden eine
   Evidenzfamilie. Ihr gemeinsames Gewicht ist gedeckelt; ``bestaetigt`` wird
   nur vergeben, wenn mehrere Familien uebereinstimmen und die Reihenfolge
   beim Entfernen jeder einzelnen Familie stabil bleibt.

Vertrauens-Stufen von decide_order():
   'bestaetigt'      ≥2 unabhaengige Evidenzfamilien exakt gleich,
                     korrelationsbegrenzt gewichtete Mehrheit UND stabil beim
                     Entfernen jeder einzelnen Evidenzfamilie
   'wahrscheinlich'  keine exakte Mehrheit, aber hohe mittlere Kendall-
                     Uebereinstimmung -> Borda-Reihenfolge
   'unsicher'        Methoden widersprechen sich deutlich
   'ungeprueft'      hoechstens eine Methode vorhanden

Reine Logik, keine GUI-/Disc-Abhaengigkeiten -> eigenstaendig testbar.
Alle Funktionen werfen nie nach aussen.
"""

import math
import unicodedata
from collections.abc import Mapping

DEFAULT_WEIGHTS = {
    "DiscDB":     1.8,   # TheDiscDb – von Menschen gepflegtes Disc-Mapping
    "Dialog":     1.7,   # Inhalt: Whisper-Transkript ↔ TMDB-Episodentext
    "Warner-Menü": 1.7,  # Klartext-Menüdefinition (JAR/*.prop): Episode->mpls
                         # woertlich, mit bestandener Pruefkette (menu_static)
    "bdpl":       1.6,   # externes Referenz-Tool
    "Play-All":   1.5,   # disc-eigene Sendereihenfolge (Clip-Zerlegung)
    "DVD-Kette":  1.5,   # DVD: next_pgcn-Verkettung („Alle abspielen"-Logik)
    "Marken":     1.4,   # Kapitelmarken-Fingerprint in der Play-All
    "DVD-Menü":   1.4,   # DVD: Titel-Tabelle TT_SRPT (disc-eigene Titelfolge)
    "Kapitel":    1.3,   # Play-All-PlayItem-Dauern vs. Episodendauern
    "Menü":       1.2,   # HDMV-Navigation / index.bdmv
    "Java":       1.1,   # BD-J: Playlist-Erwaehnungen in den Menue-JARs
    "Laufzeit":   1.0,   # TMDB/AniList-Laufzeit-Abgleich
    "Segment":    1.0,   # Seamless-Branching-Segment-Analyse
    "Muster":     0.7,   # gemerktes Serien-Muster (aufsteigend/absteigend)
    "DVD-Lage":   0.7,   # DVD: physische Lage auf der Disc (Presswerk-Layout)
    "Clip":       0.6,   # erste m2ts-Nummer – nur Vermutung
    "Datei-Zeit": 0.5,   # Authoring-Zeitstempel der .mpls (strenge Wachen)
}

# Verbindliche Quellennamen. Die 13 Blu-ray-Kernstimmen entsprechen exakt der
# Projektkonvention; die vier Sonderquellen werden nur von ihren jeweils
# verifizierten Warner-/DVD-Parsern erzeugt. Freie oder angelernte Namen sind
# keine zusaetzlichen Stimmen.
BLURAY_CORE_SOURCES = (
    "DiscDB", "Dialog", "bdpl", "Play-All", "Marken", "Kapitel", "Menü",
    "Java", "Laufzeit", "Segment", "Muster", "Clip", "Datei-Zeit",
)
SPECIAL_SOURCES = ("Warner-Menü", "DVD-Kette", "DVD-Menü", "DVD-Lage")
CANONICAL_SOURCES = frozenset(BLURAY_CORE_SOURCES + SPECIAL_SOURCES)


def _source_key(value):
    """Normalisierte, aber nicht frei erweiterbare Schreibweise eines Namens."""
    try:
        if not isinstance(value, str):
            return None
        key = unicodedata.normalize("NFKC", value).strip().casefold()
        return key or None
    except Exception:
        return None


_SOURCE_BY_KEY = {_source_key(name): name for name in CANONICAL_SOURCES}
# Ausschliesslich bekannte alte ASCII-Schreibweisen migrieren. Sie werden auf
# DIESELBE kanonische Stimme gefaltet und koennen daher nie doppelt zaehlen.
_SOURCE_BY_KEY.update({
    "menue": "Menü",
    "warner-menue": "Warner-Menü",
    "dvd-menue": "DVD-Menü",
})


def _canonical_source(value):
    """Kanonischer Quellenname oder None; wirft nie."""
    try:
        return _SOURCE_BY_KEY.get(_source_key(value))
    except Exception:
        return None

# Reihenfolge fuer deterministische Gleichstands-Aufloesung
_PRIORITY = ("DiscDB", "Dialog", "Warner-Menü", "bdpl", "Play-All",
             "DVD-Kette", "Marken", "DVD-Menü", "Kapitel", "Menü", "Java",
             "Laufzeit", "Segment", "Muster", "DVD-Lage", "Clip", "Datei-Zeit")

# Quellen, deren Einigkeit im „aufsteigend sortiert"-Fall KEINE unabhaengige
# Bestaetigung ist: sie kollabieren alle auf „sortiere nach Nummer" (Clip/
# Segment/Datei-Zeit/bdpl bei BD-J-Discs) bzw. folgen schlicht dem Authoring
# (DVD-Titel-
# folge und Presswerk-Lage einer normal authorten DVD). Siehe decide_order.
NUMERIC_SOURCES = frozenset({"Clip", "Segment", "bdpl", "Datei-Zeit",
                             "DVD-Menü", "DVD-Lage"})

# Quellen aus demselben technischen Ursprung sind keine unabhaengigen
# Bestaetigungen.  Ihre Einzelgewichte bleiben fuer Diagnose/Feedback erhalten,
# ihr gemeinsames Gewicht wird im Konsens jedoch auf die staerkste Quelle der
# Familie begrenzt.  Quellen, die nur zufaellig dieselbe Information liefern
# koennen (z. B. Laufzeit und Dialog), bleiben bewusst getrennt.
#
# Wichtig: ``bdpl`` bleibt eine eigene Referenzfamilie. Nur wenn es gemeinsam
# mit Nummernquellen die aufsteigende Nummernfolge liefert, greift zusaetzlich
# die strengere NUMERIC_SOURCES-Regel. Bei abweichender Reihenfolge enthaelt
# bdpl dagegen echte externe Index-Information.
EVIDENCE_FAMILIES = {
    "DiscDB":      "curated-reference",
    "Dialog":      "semantic-content",
    "Warner-Menü": "menu-navigation",
    "bdpl":        "bdpl-reference",
    "Play-All":    "playall-structure",
    "DVD-Kette":   "dvd-navigation",
    "Marken":      "playall-structure",
    "DVD-Menü":    "dvd-navigation",
    "Kapitel":     "playall-structure",
    "Menü":        "menu-navigation",
    "Java":        "menu-navigation",
    "Laufzeit":    "runtime-metadata",
    # Die produktive Segment-Stimme wird nur noch aus einer vollständig
    # beobachteten Play-All-Kette erzeugt und ist daher KEIN unabhängiger
    # Gegenbeleg zu Play-All/Kapiteln/Marken.
    "Segment":     "playall-structure",
    "Muster":      "learned-pattern",
    "DVD-Lage":    "disc-layout",
    "Clip":        "numeric-structure",
    # MPLS-Dateizeit und Clipnummer folgen beide häufig derselben
    # Authoring-/Dateisystemreihenfolge.
    "Datei-Zeit":  "numeric-structure",
}

# Abgeschlossenes, technisch nicht belastbares Experiment: VLC kann Blu-ray-
# Titel nicht reproduzierbar skriptgesteuert anwählen. Alte gespeicherte
# Feedback-/GUI-Daten dürfen diese verworfene Quelle deshalb nie reaktivieren.
_DISABLED_SOURCES = frozenset({"Player"})

LIKELY_THRESHOLD = 0.75

# „Starke Stimme"-Regel: disc-eigene, sehr verlaessliche Quellen (Gewicht >=
# STRONG_MIN) sollen sich nicht von blossen Vermutungen (Gewicht <= WEAK_MAX,
# z.B. Clip/Muster) auf 'unsicher' druecken lassen – und auch ALLEIN mehr
# gelten als 'ungeprueft'.
STRONG_MIN = 1.3
WEAK_MAX   = 0.99   # hoechstes Gewicht einer bloss schwachen Gegenstimme


def _valid_order(value):
    """Normalisiert eine Stimme zu einer eindeutigen ID-Permutation.

    Reihenfolge-IDs sind im Produktionspfad MakeMKV-Titelnummern (DVD, ab 0)
    oder mpls-Nummern (Blu-ray, 0..99999).  Bool, negative/sonstige IDs,
    Duplikate, Skalare und Folgen mit weniger als zwei Elementen sind keine
    belastbare Reihenfolge und werden deshalb verworfen.  Wirft nie.
    """
    try:
        if value is None or isinstance(value, (str, bytes, bytearray, Mapping)):
            return None
        order = tuple(value)
        if len(order) < 2:
            return None
        seen = set()
        for item in order:
            if isinstance(item, bool) or not isinstance(item, int) or item < 0:
                return None
            if item in seen:
                return None
            seen.add(item)
        return order
    except Exception:
        return None


def _normalise_methods(methods, current=None):
    """Nur vollstaendige Stimmen derselben eindeutigen ID-Menge behalten.

    ``current`` ist im Produkt der kanonische Umfang. Ohne gueltiges
    ``current`` muessen sich alle individuell gueltigen Stimmen auf dieselbe
    Menge beziehen; bei konkurrierenden Mengen gibt es keine belastbare Basis
    und damit bewusst gar keine Stimme.  Wirft nie.
    """
    try:
        cur = _valid_order(current)
        if not isinstance(methods, Mapping):
            return {}, cur
        clean = {}
        conflicted = set()
        for name, value in methods.items():
            order = _valid_order(value)
            if order is None:
                continue
            key = _canonical_source(name)
            if key is None or key in conflicted:
                continue
            # Zwei Schreibweisen derselben bekannten Quelle sind EINE Stimme.
            # Widersprechen sie sich, ist diese Quelle selbst unklar und wird
            # vollstaendig verworfen statt von der Eintragsreihenfolge abzuhaengen.
            if key in clean:
                if clean[key] != order:
                    del clean[key]
                    conflicted.add(key)
                continue
            clean[key] = order
        if not clean:
            return {}, cur
        if cur is not None:
            expected = frozenset(cur)
            clean = {name: order for name, order in clean.items()
                     if len(order) == len(cur) and frozenset(order) == expected}
            return clean, cur
        item_sets = {frozenset(order) for order in clean.values()}
        if len(item_sets) != 1:
            return {}, None
        return clean, None
    except Exception:
        return {}, None


def _weights(weights=None):
    """Gueltige Overrides ausschliesslich auf kanonische Quellen anwenden."""
    out = dict(DEFAULT_WEIGHTS)
    try:
        if isinstance(weights, Mapping):
            overrides = {}
            conflicted = set()
            for name, raw_value in weights.items():
                key = _canonical_source(name)
                if key is None or key in conflicted:
                    continue
                value = float(raw_value)
                if not math.isfinite(value) or value <= 0:
                    continue
                if key in overrides and overrides[key] != value:
                    del overrides[key]
                    conflicted.add(key)
                else:
                    overrides[key] = value
            out.update(overrides)
    except Exception:
        pass
    return out


def _evidence_family(name):
    """Stabile Evidenzfamilie einer kanonischen Quelle; wirft nie."""
    try:
        canonical = _canonical_source(name)
        return EVIDENCE_FAMILIES.get(canonical)
    except Exception:
        return None


def _correlation_limited_weights(methods, weights):
    """Begrenzt das Gesamtgewicht jeder Evidenzfamilie auf ihr Maximum.

    Mehrere Parser desselben technischen Artefakts duerfen dessen Aussage
    verfeinern, aber nicht wie unabhaengige Zeugen mehrfach zaehlen. Bei
    Widerspruch innerhalb einer Familie wird ihr begrenztes Gewicht
    proportional auf die Einzelstimmen verteilt. Wirft nie.
    """
    try:
        if not isinstance(methods, Mapping) or not isinstance(weights, Mapping):
            return {}
        families = {}
        for name in methods:
            family = _evidence_family(name)
            if family is None:
                continue
            raw = float(weights.get(name, 1.0))
            if not math.isfinite(raw) or raw <= 0:
                continue
            families.setdefault(family, []).append((name, raw))

        limited = {}
        for members in families.values():
            family_sum = sum(raw for _name, raw in members)
            family_cap = max(raw for _name, raw in members)
            if family_sum <= 0 or not math.isfinite(family_sum):
                continue
            scale = min(1.0, family_cap / family_sum)
            for name, raw in members:
                limited[name] = raw * scale
        return limited
    except Exception:
        return {}


def _mean_cross_family_kendall(methods):
    """Mittlere Kendall-Einigkeit nur zwischen unabhaengigen Familien.

    Innerhalb derselben Familie waere hohe Einigkeit erwartbar und darf den
    Rang-Konsens daher nicht kuenstlich stabil erscheinen lassen. Wirft nie.
    """
    try:
        if not isinstance(methods, Mapping):
            return 0.0
        grouped = {}
        for name, order in methods.items():
            family = _evidence_family(name)
            if family is not None:
                grouped.setdefault(family, []).append(order)
        families = sorted(grouped)
        family_pair_scores = []
        for i, family_a in enumerate(families):
            for family_b in families[i + 1:]:
                cross = [
                    kendall(order_a, order_b)
                    for order_a in grouped[family_a]
                    for order_b in grouped[family_b]
                ]
                if cross:
                    # Jede Familienpaarung zaehlt genau einmal, unabhaengig
                    # davon, wie viele Parser eine Familie besitzt.
                    family_pair_scores.append(sum(cross) / len(cross))
        return (sum(family_pair_scores) / len(family_pair_scores)
                if family_pair_scores else 0.0)
    except Exception:
        return 0.0


def _empty_decision(n_methods=0):
    """Stabile Fail-closed-Rueckgabe fuer ``decide_order``."""
    try:
        n_methods = max(0, int(n_methods))
    except Exception:
        n_methods = 0
    return {
        "confidence": "ungeprueft",
        "best_order": None,
        "agree": [],
        "matches_current": False,
        "n_methods": n_methods,
        "kendall": 0.0,
        "weight_share": 0.0,
        "suggestion": None,
        "numeric_only": False,
        "n_families": 0,
        "family_stable": False,
        "rank_stable": False,
        "kemeny_order": None,
    }


# ── Grundbausteine ────────────────────────────────────────────────────────────

def kendall(a, b) -> float:
    """Normierte Kendall-Uebereinstimmung zweier Reihenfolgen derselben Menge:
    Anteil der Element-PAARE, die in beiden Reihenfolgen gleich herum stehen.
    1.0 = identisch, 0.0 = exakt umgekehrt (oder nicht vergleichbar)."""
    try:
        a, b = _valid_order(a), _valid_order(b)
        if a is None or b is None or len(a) != len(b) or set(a) != set(b):
            return 0.0
        pos = {x: i for i, x in enumerate(b)}
        agree = total = 0
        for i in range(len(a)):
            for j in range(i + 1, len(a)):
                total += 1
                if pos[a[i]] < pos[a[j]]:
                    agree += 1
        return agree / total if total else 0.0
    except Exception:
        return 0.0


def mean_kendall(methods: dict) -> float:
    """Mittlere paarweise Kendall-Uebereinstimmung aller Methoden (0..1)."""
    try:
        clean, _cur = _normalise_methods(methods)
        orders = list(clean.values())
        if len(orders) < 2:
            return 1.0 if orders else 0.0
        vals = []
        for i in range(len(orders)):
            for j in range(i + 1, len(orders)):
                vals.append(kendall(orders[i], orders[j]))
        return sum(vals) / len(vals) if vals else 0.0
    except Exception:
        return 0.0


def borda(methods: dict, weights: dict | None = None):
    """Gewichtete Borda-Zaehlung: jede Methode vergibt (n-1 .. 0) Punkte mal
    ihr Gewicht; Ergebnis ist die Reihenfolge nach Punktesumme. Gleichstaende
    loest die hoechstpriorisierte vorhandene Methode deterministisch auf.
    None, wenn die Methoden keine Permutationen derselben Menge sind."""
    try:
        methods, _cur = _normalise_methods(methods)
        if not methods:
            return None
        first = next(iter(methods.values()))
        items = set(first)
        n = len(first)
        for o in methods.values():
            if len(o) != n or set(o) != items:
                return None
        w = _weights(weights)
        score = {x: 0.0 for x in items}
        for name, order in methods.items():
            wt = float(w.get(name, 1.0))
            for posi, x in enumerate(order):
                score[x] += wt * (n - 1 - posi)
        prio = next((m for m in _PRIORITY if m in methods), None)
        prio_pos = ({x: i for i, x in enumerate(methods[prio])}
                    if prio else {x: 0 for x in items})
        return tuple(sorted(items,
                            key=lambda x: (-score[x], prio_pos.get(x, 0), str(x))))
    except Exception:
        return None


def kemeny_consensus(methods: dict, weights: dict | None = None,
                     max_items: int = 12) -> dict:
    """Exakter gewichteter Kemeny-Konsens fuer kleine Episodenmengen.

    Optimiert die Summe aller gewichteten paarweisen Uebereinstimmungen per
    Teilmengen-DP (``O(n * 2**n)`` Zustaende plus Paar-Summen). Das Resultat
    ist nur dann als Gegenpruefung brauchbar, wenn genau EIN optimales Ranking
    existiert. Mehrere Optima/Condorcet-Zyklen bleiben absichtlich uneindeutig.
    Gewichte werden wie im Hauptkonsens nach Evidenzfamilie begrenzt.

    Rueckgabe ``{ok, order, unique, score, reason}``; wirft nie.
    """
    out = {"ok": False, "order": None, "unique": False,
           "score": 0.0, "reason": "ungueltige_eingabe"}
    try:
        clean, _cur = _normalise_methods(methods)
        if len(clean) < 2:
            out["reason"] = "zu_wenige_stimmen"
            return out
        items = sorted(next(iter(clean.values())))
        n = len(items)
        limit = int(max_items)
        if limit < 2 or n < 2 or n > limit:
            out["reason"] = "zu_viele_elemente" if n > limit else "umfang"
            return out
        item_set = set(items)
        if any(len(order) != n or set(order) != item_set
               for order in clean.values()):
            return out

        raw_weights = _weights(weights)
        effective = _correlation_limited_weights(clean, raw_weights)
        if not effective:
            out["reason"] = "keine_gewichte"
            return out
        index = {item: pos for pos, item in enumerate(items)}
        prefer = [[0.0] * n for _ in range(n)]
        for name, order in clean.items():
            weight = float(effective.get(name, 0.0))
            if not math.isfinite(weight) or weight <= 0.0:
                continue
            positions = {item: pos for pos, item in enumerate(order)}
            for a in items:
                ia = index[a]
                for b in items:
                    if a != b and positions[a] < positions[b]:
                        prefer[ia][index[b]] += weight

        size = 1 << n
        best = [float("-inf")] * size
        ways = [0] * size                 # bei 2 kappen: nur Eindeutigkeit zaehlt
        parent = [-1] * size
        best[0], ways[0] = 0.0, 1
        eps = 1e-9
        for mask in range(1, size):
            candidate_best = float("-inf")
            candidate_ways = 0
            candidate_last = -1
            bits = mask
            while bits:
                bit = bits & -bits
                last = bit.bit_length() - 1
                previous = mask ^ bit
                gain = 0.0
                remaining = previous
                while remaining:
                    prior_bit = remaining & -remaining
                    prior = prior_bit.bit_length() - 1
                    gain += prefer[prior][last]
                    remaining ^= prior_bit
                score = best[previous] + gain
                if score > candidate_best + eps:
                    candidate_best = score
                    candidate_ways = ways[previous]
                    candidate_last = last
                elif abs(score - candidate_best) <= eps:
                    candidate_ways = min(2, candidate_ways + ways[previous])
                    if candidate_last < 0 or last < candidate_last:
                        candidate_last = last
                bits ^= bit
            best[mask] = candidate_best
            ways[mask] = min(2, candidate_ways)
            parent[mask] = candidate_last

        mask = size - 1
        reverse_order = []
        while mask:
            last = parent[mask]
            if last < 0:
                out["reason"] = "rekonstruktion"
                return out
            reverse_order.append(items[last])
            mask ^= 1 << last
        order = tuple(reversed(reverse_order))
        unique = ways[-1] == 1
        out.update({"ok": True, "order": order, "unique": unique,
                    "score": round(best[-1], 6),
                    "reason": "" if unique else "mehrere_optima"})
        return out
    except Exception:
        return out


# ── Laufzeit-Stimme (TMDB/AniList) ───────────────────────────────────────────

def runtime_method(durs_by_mpls: dict, ep_runtimes_secs: dict, start_ep=1,
                   *, min_gap=90, fit_tol_abs=150, fit_tol_frac=0.25):
    """Baut aus dem Laufzeit-Abgleich eine eigenstaendige Reihenfolge-Stimme.

    durs_by_mpls     : {mpls-Nr: Titel-Dauer in Sekunden}
    ep_runtimes_secs : {Episoden-Nr: Laufzeit in Sekunden} (TMDB/AniList)
    start_ep         : erste Episodennummer dieser Disc

    Liefert tuple(mpls, ...) in Episodenreihenfolge – oder None, wenn der
    Abgleich nicht VERLAESSLICH ist:
      - Episodenfenster unvollstaendig,
      - Episoden-Laufzeiten zu aehnlich (min. Abstand < min_gap Sekunden),
      - eine Zuordnung passt nicht plausibel (>|fit_tol_abs| und >fit_tol_frac
        der Episodenlaufzeit daneben),
      - Zuordnung keine echte Bijektion.
    """
    try:
        durs = {int(k): int(v) for k, v in (durs_by_mpls or {}).items() if v}
        rts  = {int(k): int(v) for k, v in (ep_runtimes_secs or {}).items() if v}
        n = len(durs)
        if n < 2 or not rts:
            return None
        try:
            start = int(start_ep)
        except (TypeError, ValueError):
            start = 1
        eps = list(range(start, start + n))
        if any(e not in rts for e in eps):
            return None                       # Fenster unvollstaendig
        win = [rts[e] for e in eps]
        srt = sorted(win)
        if len(srt) > 1 and min(b - a for a, b in zip(srt, srt[1:])) < min_gap:
            return None                       # Laufzeiten zu aehnlich
        mpls = sorted(durs)                   # deterministische Eingangsreihenfolge
        dur  = [durs[m] for m in mpls]
        cost = [[abs(d - r) for r in win] for d in dur]
        from .ep_match import _hungarian
        assign = _hungarian(cost)
        if (not isinstance(assign, (list, tuple)) or len(assign) != n
                or any(isinstance(j, bool) or not isinstance(j, int)
                       or j < 0 or j >= n for j in assign)
                or len(set(assign)) != n):
            return None
        for i, j in enumerate(assign):        # Plausibilitaet jeder Zuordnung
            tol = max(int(fit_tol_abs), int(win[j] * float(fit_tol_frac)))
            if abs(dur[i] - win[j]) > tol:
                return None
        # Ein Hungarian-Ergebnis ist nur EIN Optimum. Bei gleich guten
        # Alternativen haengt seine konkrete Wahl von der Iterationsreihenfolge
        # ab und darf keine Stimme werden. Fuer jede gewaehlte Kante loesen wir
        # das Problem noch einmal mit genau dieser Kante gesperrt. Erreicht eine
        # Alternative dieselben Gesamtkosten, ist die Identitaet nicht bewiesen.
        chosen_total = sum(cost[i][assign[i]] for i in range(n))
        max_unblocked_total = sum(max(row) for row in cost)
        blocked_cost = max_unblocked_total + chosen_total + 1
        for blocked_row, blocked_col in enumerate(assign):
            alternative = [list(row) for row in cost]
            alternative[blocked_row][blocked_col] = blocked_cost
            alt_assign = _hungarian(alternative)
            if (not isinstance(alt_assign, (list, tuple))
                    or len(alt_assign) != n
                    or any(isinstance(j, bool) or not isinstance(j, int)
                           or j < 0 or j >= n for j in alt_assign)
                    or len(set(alt_assign)) != n):
                return None
            if alt_assign[blocked_row] == blocked_col:
                return None
            alt_total = sum(cost[i][alt_assign[i]] for i in range(n))
            if alt_total <= chosen_total:
                return None
        ep_of = {mpls[i]: eps[assign[i]] for i in range(n)}
        if len(set(ep_of.values())) != n:
            return None
        return tuple(sorted(mpls, key=lambda m: ep_of[m]))
    except Exception:
        return None


# ── Inhalts-Stimme (Dialog/Untertitel-Text ↔ TMDB) ───────────────────────────

_WORD_RE = _re_compile = None  # lazy, s.u.


def _tokset(text):
    """Text → Menge aussagekraeftiger Woerter (kleingeschrieben, >=4 Zeichen,
    ohne Satzzeichen). Kurze Fuellwoerter fliegen raus – sie matchen sonst
    ueberall. Pure, wirft nie."""
    try:
        import re
        words = re.findall(r"[^\W\d_]{4,}", str(text or "").lower(), re.UNICODE)
        return {w for w in words}
    except Exception:
        return set()


def _overlap(a: set, b: set) -> float:
    """Overlap-Koeffizient |A∩B| / min(|A|,|B|) – robust gegen sehr
    unterschiedlich lange Texte (kurzer Dialog-Ausschnitt vs. langer
    Episodentext). 0..1. Pure."""
    try:
        if not a or not b:
            return 0.0
        return len(a & b) / min(len(a), len(b))
    except Exception:
        return 0.0


def content_order(texts_by_mpls: dict, ep_texts: dict, *,
                  min_sim=0.12, min_margin=0.05):
    """„Dialog“-Stimme: ordnet jede Episoden-Playlist ihrem TMDB/AniList-
    Episodentext zu – ueber die WORT-UEBERLAPPUNG zwischen dem gesprochenen
    Dialog (Whisper-Transkript oder Untertitel-Text der Playlist) und dem
    Referenztext der Episode (Titel + Inhaltsangabe). Der Clou: das
    funktioniert GENAU DANN, wenn Struktur/Laufzeit versagen – gleich lange,
    strukturell ununterscheidbare Folgen (z. B. Boxsets und Anime), denn
    der INHALT jeder Folge ist verschieden.

    texts_by_mpls : {mpls-Nr: Dialog-/Untertiteltext der Playlist}
    ep_texts      : {Episoden-Nr: Referenztext (Titel + Overview)}

    Ungarische Zuordnung auf der Aehnlichkeit; liefert tuple(mpls, ...) in
    Episodenreihenfolge oder None, wenn NICHT VERLAESSLICH:
      - weniger als 2 Playlists/Episoden mit Text,
      - eine Zuordnung ist zu schwach (beste Aehnlichkeit < min_sim),
      - die beste Zuordnung schlaegt die zweitbeste nicht klar (< min_margin)
        – dann waere es Raten,
      - keine echte Bijektion.
    Lieber None als falsch. Pure, wirft nie."""
    try:
        if not isinstance(texts_by_mpls, Mapping) or not isinstance(ep_texts, Mapping):
            return None
        min_sim = float(min_sim)
        min_margin = float(min_margin)
        if (not math.isfinite(min_sim) or not math.isfinite(min_margin)
                or not 0.0 <= min_sim <= 1.0 or not 0.0 <= min_margin <= 1.0):
            return None
        texts = {}
        for key, value in texts_by_mpls.items():
            key = int(key)
            if key < 0 or key in texts:       # int-Konvertierung darf nichts kollabieren
                return None
            tokens = _tokset(value)
            if tokens:
                texts[key] = tokens
        refs = {}
        for key, value in ep_texts.items():
            key = int(key)
            if key <= 0 or key in refs:
                return None
            tokens = _tokset(value)
            if tokens:
                refs[key] = tokens
        n = len(texts)
        if n < 2 or len(refs) < n:
            return None
        mpls = sorted(texts)
        eps  = sorted(refs)[:n] if len(refs) >= n else sorted(refs)
        # Referenzfenster: nimm die n Episoden mit den staerksten Gesamt-Treffern
        # NICHT noetig – wir erwarten genau die Disc-Episoden in ep_texts.
        eps = sorted(refs)
        if len(eps) != n:
            # mehr Referenzen als Playlists -> nur zulaessig, wenn Aufrufer
            # exakt die Disc-Episoden uebergibt; sonst nicht raten.
            return None
        sim = [[_overlap(texts[m], refs[e]) for e in eps] for m in mpls]
        # Verlaesslichkeits-Wache je Zeile: bester Treffer klar und eindeutig
        for row in sim:
            srt = sorted(row, reverse=True)
            if srt[0] < min_sim:
                return None
            if len(srt) > 1 and (srt[0] - srt[1]) < min_margin:
                return None
        # Ungarische Zuordnung (maximale Aehnlichkeit = minimale Kosten)
        cost = [[int(round((1.0 - s) * 1000)) for s in row] for row in sim]
        from .ep_match import _hungarian
        assign = _hungarian(cost)
        ep_of = {mpls[i]: eps[assign[i]] for i in range(n)}
        if len(set(ep_of.values())) != n:
            return None
        # Die globale Optimierung darf eine Zeile nicht auf ihren zweitbesten
        # Treffer zwingen. Genau das passiert, wenn mehrere Transkripte dieselbe
        # Episode bevorzugen: eine blosse Bijektion waere dann eine erfundene
        # Identitaet. Deshalb muss die TATSAECHLICH zugeordnete Spalte fuer jede
        # Zeile selbst der klare, eindeutige Bestwert sein.
        for i in range(n):
            chosen = sim[i][assign[i]]
            alternatives = [score for j, score in enumerate(sim[i])
                            if j != assign[i]]
            if chosen < min_sim:
                return None
            if alternatives and chosen - max(alternatives) < min_margin:
                return None
        return tuple(sorted(mpls, key=lambda m: ep_of[m]))
    except Exception:
        return None


# ── Kapitel-Stimme (Play-All-Dauer-Abgleich) ─────────────────────────────────

def playall_duration_order(playall_item_durs, ep_durs_by_mpls, *, tol=4):
    """„Kapitel"-Stimme: leitet die Reihenfolge aus den PlayItem-DAUERN der
    Play-All-Playlist ab. Die Play-All spielt die Folgen NACHEINANDER – laufen
    wir ihre Item-Dauern auf und vergleichen die Zwischensummen mit den
    Episodendauern, ergibt sich die Soll-Reihenfolge. Das funktioniert auch,
    wenn Clip-IDs geteilt oder bewusst verwürfelt sind.

    playall_item_durs : [Sekunden je PlayItem der Play-All, in Abspielfolge]
    ep_durs_by_mpls   : {mpls-Nr: Episodendauer in Sekunden}

    Liefert tuple(mpls, ...) oder None, wenn nicht VERLAESSLICH:
      - Gesamtdauer der Play-All passt nicht zur Episodensumme (Pre-Roll/Extras),
      - eine Zwischensumme passt auf MEHRERE unbenutzte Episoden
        (gleich lange Folgen -> per Dauer nicht unterscheidbar),
      - am Ende bleiben Episoden oder ein Rest uebrig.
    Lieber None als eine falsche Reihenfolge. Pure, wirft nie."""
    try:
        items = [int(x) for x in (playall_item_durs or []) if int(x) > 0]
        eps   = {int(m): int(d) for m, d in (ep_durs_by_mpls or {}).items()
                 if int(d) > 0}
        n = len(eps)
        if n < 2 or not items:
            return None
        total_eps = sum(eps.values())
        if abs(sum(items) - total_eps) > max(10, int(0.03 * total_eps)):
            return None                    # Play-All != Summe der Episoden
        tolerance = float(tol)
        if not math.isfinite(tolerance) or tolerance < 0:
            return None

        # Nicht greedy am ersten passenden Rand schneiden: [100,100,100] kann
        # bei Episodenlaengen 100/200 sowohl 100|200 als auch 200|100 bedeuten.
        # Es gilt nur eine Reihenfolge, fuer die genau EINE vollstaendige
        # Partition der PlayItems existiert. Nach zwei Loesungen wird beendet.
        episode_ids = tuple(sorted(eps))
        solutions = []

        def _search(item_pos, remaining, path):
            if len(solutions) >= 2:
                return
            if not remaining:
                if item_pos == len(items):
                    solutions.append(tuple(path))
                return
            if item_pos >= len(items):
                return
            acc = 0
            max_duration = max(eps[m] for m in remaining)
            for end in range(item_pos, len(items)):
                acc += items[end]
                if acc > max_duration + tolerance:
                    break
                hits = [m for m in remaining
                        if abs(acc - eps[m]) <= tolerance]
                for m in hits:
                    _search(end + 1,
                            tuple(x for x in remaining if x != m),
                            path + (m,))
                    if len(solutions) >= 2:
                        return

        _search(0, episode_ids, ())
        return solutions[0] if len(solutions) == 1 else None
    except Exception:
        return None


# ── Kapitelmarken-Fingerprint („Marken"-Stimme) ──────────────────────────────

def chapter_fingerprint_order(playall_marks, ep_marks_by_mpls, *, tol=1.5):
    """Verortet jede Episode ueber ihr KAPITELMARKEN-MUSTER (die Abstaende
    zwischen ihren Kapiteln) als zusammenhaengende Teilfolge in der
    Kapitelfolge der Play-All-Playlist. Der Clou: Das funktioniert auch dann,
    wenn alle Folgen exakt gleich LANG sind (Anime!) – die Kapitelmarken
    (Intro-Ende, Outro-Beginn) liegen praktisch nie sekundengleich.

    playall_marks    : [absolute Kapitelzeiten der Play-All in Sekunden]
    ep_marks_by_mpls : {mpls: [absolute Kapitelzeiten der Episode]}

    Liefert tuple(mpls, ...) in Play-All-Reihenfolge oder None, wenn nicht
    VERLAESSLICH: Episode ohne >=2 Marken, Muster mehrfach/gar nicht in der
    Play-All gefunden, Fundstellen ueberlappen sich, oder Episoden mit
    identischem Muster (starres Authoring). Lieber None als falsch. Pure."""
    try:
        pa = sorted(float(t) for t in (playall_marks or []) if t >= 0)
        eps = {}
        for m, ts in (ep_marks_by_mpls or {}).items():
            ts = sorted(float(t) for t in (ts or []) if t >= 0)
            if len(ts) >= 2:
                eps[int(m)] = [b - a for a, b in zip(ts, ts[1:])]
        if len(eps) < 2 or len(pa) < 3:
            return None
        D = [b - a for a, b in zip(pa, pa[1:])]

        hits = {}
        for m, d in eps.items():
            k = len(d)
            found = [i for i in range(len(D) - k + 1)
                     if all(abs(D[i + j] - d[j]) <= tol for j in range(k))]
            if len(found) != 1:
                return None                    # nicht/mehrfach gefunden
            hits[m] = (found[0], found[0] + k)
        # Fundstellen muessen sich paarweise ausschliessen (disjunkte Fenster)
        spans = sorted(hits.items(), key=lambda kv: kv[1][0])
        for (m1, s1), (m2, s2) in zip(spans, spans[1:]):
            if s2[0] < s1[1]:
                return None                    # Ueberlappung -> mehrdeutig
        return tuple(m for m, _s in spans)
    except Exception:
        return None


# ── Positionsgenaue Konsens-Diagnose ─────────────────────────────────────────

def position_agreement(methods: dict):
    """Je Listenposition: (Zustimmungsanteil, Mehrheits-mpls). Grundlage fuer
    die praezise Diagnose „nur Folge 3–4 sind strittig". Pure, wirft nie."""
    try:
        clean, _cur = _normalise_methods(methods)
        orders = list(clean.values())
        if not orders:
            return []
        n = len(orders[0])
        base = set(orders[0])
        orders = [o for o in orders if len(o) == n and set(o) == base]
        if not orders:
            return []
        out = []
        for p in range(n):
            counts = {}
            for o in orders:
                counts[o[p]] = counts.get(o[p], 0) + 1
            best, cnt = max(counts.items(), key=lambda kv: kv[1])
            out.append((cnt / len(orders), best))
        return out
    except Exception:
        return []


def uncertain_positions(methods: dict, threshold: float = 0.999):
    """1-basierte Positionen, an denen sich die Methoden NICHT einig sind."""
    try:
        return [i + 1 for i, (share, _m) in enumerate(position_agreement(methods))
                if share < threshold]
    except Exception:
        return []


# ── Selbstlernende Gewichte (Feedback aus final geloesten Discs) ─────────────
#
# Jede FINAL geloeste Reihenfolge (bestaetigter Konsens, gemerkte Disc oder
# manuelle Korrektur) ist ein Urteil darueber, welche Methoden auf DEINEN
# Discs recht hatten. Das Feedback wird gezaehlt und fliesst als sanfter
# Bonus/Malus (max ±0.4, geklemmt auf 0.4..2.2) in die Stimmgewichte ein –
# das Tool wird mit jeder Disc ein Stueck treffsicherer.

FEEDBACK_MIN_VOTES = 4      # erst ab so vielen Urteilen wird angepasst
FEEDBACK_MAX_BONUS = 0.4


def _normalise_feedback(store) -> dict:
    """Nur eindeutige Statistiken kanonischer Quellen behalten; wirft nie."""
    try:
        if not isinstance(store, Mapping):
            return {}
        clean = {}
        conflicted = set()
        for raw_name, raw_stats in store.items():
            name = _canonical_source(raw_name)
            if name is None or name in conflicted or not isinstance(raw_stats, Mapping):
                continue
            hit = max(0, int(raw_stats.get("hit", 0)))
            miss = max(0, int(raw_stats.get("miss", 0)))
            stats = {"hit": hit, "miss": miss}
            if name in clean and clean[name] != stats:
                del clean[name]
                conflicted.add(name)
            else:
                clean[name] = stats
        return clean
    except Exception:
        return {}


def load_feedback(path) -> dict:
    """{Methode: {"hit": n, "miss": m}} laden. Wirft nie."""
    try:
        import json
        from pathlib import Path as _P
        p = _P(str(path))
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            if isinstance(d, dict):
                return _normalise_feedback(d)
    except Exception:
        pass
    return {}


def save_feedback(path, data: dict) -> None:
    """Speichert das Lern-Feedback (ATOMAR). Wirft nie."""
    try:
        import json
        from .config import atomic_write_text
        atomic_write_text(path, json.dumps(_normalise_feedback(data),
                                           ensure_ascii=False, indent=1))
    except Exception:
        pass


def record_feedback(store: dict, methods: dict, final_order) -> dict:
    """Verbucht je Methode Treffer/Fehler gegen die final geloeste Reihenfolge
    (nur Methoden mit derselben Episodenmenge zaehlen). Pure, wirft nie."""
    try:
        store = _normalise_feedback(store)
        fo = _valid_order(final_order)
        if fo is None:
            return store
        clean, _cur = _normalise_methods(methods, fo)
        for name, o in clean.items():
            if set(o) != set(fo):
                continue
            st = dict(store.get(name, {}))
            key = "hit" if o == fo else "miss"
            st[key] = int(st.get(key, 0)) + 1
            store[name] = st
        return store
    except Exception:
        try:
            return _normalise_feedback(store)
        except Exception:
            return {}


def adaptive_weights(store: dict, base: dict | None = None) -> dict:
    """Stimmgewichte inkl. Lern-Bonus/-Malus aus dem Feedback. Pure."""
    w = _weights(base)
    try:
        for name, st in _normalise_feedback(store).items():
            hit = int((st or {}).get("hit", 0))
            miss = int((st or {}).get("miss", 0))
            n = hit + miss
            if n >= FEEDBACK_MIN_VOTES:
                bonus = FEEDBACK_MAX_BONUS * (hit - miss) / n
                w[name] = round(min(2.2, max(0.4, w.get(name, 1.0) + bonus)), 2)
    except Exception:
        pass
    return w


# ── Serien-Muster-Gedaechtnis („Muster"-Stimme) ──────────────────────────────
#
# Wird eine Reihenfolge FINAL geloest (bestaetigter Konsens, gemerkte Disc oder
# manuelles Verschieben), leiten wir das MUSTER relativ zur mpls-Nummerierung
# ab. Nur die zwei generalisierbaren Faelle werden gemerkt:
#   "aufsteigend"  – Reihenfolge == mpls aufsteigend (Normalfall)
#   "absteigend"   – Reihenfolge == mpls absteigend
# Bei der NAECHSTEN Disc derselben Serie/Staffel stimmt das Muster als
# schwache Stimme (0.7) mit – individuelle Verwuerfelungen werden bewusst
# NICHT generalisiert.

def derive_pattern(order):
    """Muster einer geloesten mpls-Reihenfolge: 'aufsteigend' | 'absteigend' |
    None (nicht generalisierbar). Pure, wirft nie."""
    try:
        o = [int(x) for x in (order or [])]
        if len(o) < 2 or len(set(o)) != len(o):
            return None
        if o == sorted(o):
            return "aufsteigend"
        if o == sorted(o, reverse=True):
            return "absteigend"
        return None
    except Exception:
        return None


def pattern_vote(ep_pls, pattern):
    """Wendet ein gemerktes Muster auf die Episoden-Playlists der NEUEN Disc
    an. Liefert tuple(mpls, ...) oder None. Pure, wirft nie."""
    try:
        pls = sorted({int(p) for p in (ep_pls or [])})
        if len(pls) < 2:
            return None
        if pattern == "aufsteigend":
            return tuple(pls)
        if pattern == "absteigend":
            return tuple(reversed(pls))
        return None
    except Exception:
        return None


def series_key(name, season="") -> str:
    """Stabiler Schluessel je Serie+Staffel (namensnormalisiert). Liefert ""
    wenn der Name nicht normalisierbar ist (z.B. rein japanischer Titel) –
    sonst wuerden verschiedene Serien auf demselben Schluessel kollidieren."""
    try:
        import re as _re
        import unicodedata as _ud
        s = _ud.normalize("NFKD", str(name or ""))
        s = s.encode("ascii", "ignore").decode("ascii").lower()
        s = _re.sub(r"[^a-z0-9]", "", s)
        if not s:
            return ""
        return f"{s}|s{str(season or '').strip().lstrip('0') or '0'}"
    except Exception:
        return ""


def load_series_patterns(path) -> dict:
    """Laedt das Muster-Gedaechtnis ({key: {pattern, count}}). Wirft nie."""
    try:
        import json
        from pathlib import Path as _P
        p = _P(str(path))
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            if isinstance(d, dict):
                return d
    except Exception:
        pass
    return {}


def save_series_patterns(path, data: dict) -> None:
    """Speichert das Muster-Gedaechtnis (ATOMAR). Wirft nie."""
    try:
        import json
        from .config import atomic_write_text
        atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=1))
    except Exception:
        pass


# ── Konsens-Entscheidung ─────────────────────────────────────────────────────

def _decision_candidate(result):
    """Nur einen mindestens wahrscheinlichen Teilentscheid lesen.

    ``suggestion`` ist auch bei ``unsicher`` lediglich ein Borda-Hinweis und
    darf deshalb niemals die Leave-one-family-out-Stabilitaet bestaetigen.
    """
    try:
        if not isinstance(result, Mapping):
            return None
        if result.get("confidence") not in ("wahrscheinlich", "bestaetigt"):
            return None
        return result.get("best_order")
    except Exception:
        return None


def _leave_one_family_out_stable(methods, current, weights,
                                  likely_threshold, expected_order):
    """Prueft, ob jede Leave-one-family-out-Variante dieselbe Ordnung traegt.

    Geprueft wird die Rangentscheidung, nicht erneut die Vertrauensstufe: Zwei
    unabhaengige, uebereinstimmende Familien duerfen sich bestaetigen, sofern
    jede fuer sich wenigstens denselben eindeutigen Vorschlag liefert. Ein
    einzelner pivotaler Signalblock, dessen Entfernung den Rang kippt, sperrt
    dagegen ``bestaetigt``. Wirft nie und ist im Zweifel False.
    """
    try:
        if expected_order is None or not isinstance(methods, Mapping):
            return False
        families = {_evidence_family(name) for name in methods}
        families.discard(None)
        if len(families) < 2:
            return False
        for removed in sorted(families):
            reduced = {
                name: order for name, order in methods.items()
                if _evidence_family(name) != removed
            }
            if not reduced:
                return False
            # Auch eine exakt einheitliche Restmenge muss als eigenstaendige
            # Entscheidung mindestens ``wahrscheinlich`` tragen. Andernfalls
            # wuerde nach Entfernen der starken Familie eine einzelne schwache
            # Clip-/Muster-/Dateizeit-Stimme die LOO-Wache blind bestehen.
            probe = _decide_order_impl(
                reduced, current, weights, likely_threshold,
                _check_family_stability=False,
            )
            if _decision_candidate(probe) != expected_order:
                return False
        return True
    except Exception:
        return False


def _decide_order_impl(methods: dict, current=None, weights: dict | None = None,
                       likely_threshold: float = LIKELY_THRESHOLD,
                       _check_family_stability: bool = True) -> dict:
    """Bewertet die Uebereinstimmung mehrerer Reihenfolge-Methoden – gewichtet
    und mit Rang-Konsens. Rueckgabe (kompatibel zu decide_consensus, erweitert):

      confidence      'bestaetigt' | 'wahrscheinlich' | 'unsicher' | 'ungeprueft'
      best_order      tuple | None
      agree           [Methodennamen], die best_order exakt liefern
      matches_current bool
      n_methods       int
      kendall         mittlere paarweise Uebereinstimmung (0..1)
      weight_share    Gewichtsanteil der staerksten Exakt-Gruppe (0..1)
      suggestion      Borda-Reihenfolge (auch bei 'unsicher' als Hinweis)
      n_families      Zahl technisch unabhaengiger Evidenzfamilien
      family_stable   True nur bei stabiler bestaetigter Entscheidung
    """
    methods, cur = _normalise_methods(methods, current)
    w = _weights(weights)
    effective_w = _correlation_limited_weights(methods, w)
    total = len(methods)
    out = _empty_decision(total)
    out["n_families"] = len({
        family for family in (_evidence_family(name) for name in methods)
        if family is not None
    })
    if total == 0:
        return out

    if total == 1:
        name, order = next(iter(methods.items()))
        out["agree"] = [name]
        out["suggestion"] = order
        out["matches_current"] = (cur == order)
        # Eine STARKE disc-eigene Quelle (Play-All, Marken, Kapitel, bdpl,
        # DiscDB) ist allein mehr wert als 'ungeprueft': als 'wahrscheinlich'
        # anwenden (nicht sperren, nicht merken).
        if float(w.get(name, 1.0)) >= STRONG_MIN:
            out["confidence"] = "wahrscheinlich"
            out["best_order"] = order
        return out

    # Exakt-Gruppen + Gewichte
    groups: dict = {}
    for name, order in methods.items():
        groups.setdefault(order, []).append(name)
    total_w = sum(float(effective_w.get(n, 0.0)) for n in methods)

    def gweight(names):
        return sum(float(effective_w.get(n, 0.0)) for n in names)

    def gfamily_count(names):
        return len({
            family for family in (_evidence_family(name) for name in names)
            if family is not None
        })

    best_order, best_names = max(
        groups.items(),
        key=lambda kv: (gweight(kv[1]), gfamily_count(kv[1]),
                        -min(_PRIORITY.index(n) if n in _PRIORITY else 99
                             for n in kv[1])))
    best_w = gweight(best_names)
    k = _mean_cross_family_kendall(methods)
    sug = borda(methods, effective_w)
    # Borda ist schnell, kann bei zyklischen Praeferenzen aber einen scheinbar
    # eindeutigen Tie-Break erzeugen. Fuer typische Disc-Groessen prueft ein
    # exakter Kemeny-Konsens deshalb Eindeutigkeit und dieselbe Rangfolge.
    rank_applicable = bool(sug is not None and len(sug) <= 12)
    rank_check = (kemeny_consensus(methods, w, max_items=12)
                  if rank_applicable else {})
    if rank_check.get("ok"):
        out["kemeny_order"] = rank_check.get("order")
        out["rank_stable"] = bool(
            rank_check.get("unique") and rank_check.get("order") == sug)
    rank_guard = (not rank_applicable or out["rank_stable"])
    out["kendall"] = round(k, 3)
    out["weight_share"] = round(best_w / total_w, 3) if total_w else 0.0
    out["suggestion"] = sug

    best_families = {
        family for family in (_evidence_family(name) for name in best_names)
        if family is not None
    }
    if len(best_names) >= 2 and best_w > total_w / 2:
        # Eine korrelationsbegrenzt gewichtete Exakt-Mehrheit ist mindestens
        # ein belastbarer Hinweis. Fuer ``bestaetigt`` muessen ihre Stimmen
        # zusaetzlich aus mehreren unabhaengigen Familien stammen.
        independent_majority = len(best_families) >= 2
        # AUSNAHME (Korrelations-Regel): Sind sich NUR Nummern-
        # Quellen einig (Clip/Segment/Datei-Zeit/bdpl) UND ihre Ordnung ist
        # exakt die
        # aufsteigende Playlist-Nummernfolge, dann bestaetigen sie sich nicht
        # unabhaengig – alle drei kollabieren bei BD-J-Discs (Java-Menue nicht
        # auswertbar) auf "sortiere nach Nummer". Screen-Pass-Discs verwuerfeln
        # genau diese Nummern absichtlich. Dann nur 'wahrscheinlich' + Hinweis.
        # Weicht die gemeinsame Ordnung von der Nummernfolge AB, hat bdpl echte
        # Index-Information geliefert -> echte Bestaetigung bleibt bestaetigt.
        _numeric_sources = NUMERIC_SOURCES
        numeric_only = (set(best_names) <= _numeric_sources
                        and best_order == tuple(sorted(best_order)))
        if numeric_only:
            # Widerspricht eine ECHTE (nicht-numerische) Quelle – z.B. die
            # eine echte Inhalts-/Menüquelle – etwa Dialog oder JAR-Scan –
            # der Nummernfolge, ist die
            # Lage ehrlich 'unsicher' (die Nummern-Mehrheit zaehlt nicht als
            # unabhaengig, die echte Quelle ist aber auch allein nicht stark
            # genug zum Ueberstimmen). Der Borda-Vorschlag bleibt als Hinweis.
            dissent_real = sorted(
                n for n, o in methods.items()
                if n not in _numeric_sources and o != best_order)
            if dissent_real:
                out["confidence"] = "unsicher"
                out["numeric_only"] = True
                out["agree"] = sorted(best_names,
                                      key=lambda n: _PRIORITY.index(n)
                                      if n in _PRIORITY else 99)
                out["matches_current"] = bool(cur and sug and cur == sug)
                return out
        family_stable = False
        if independent_majority and not numeric_only and rank_guard:
            family_stable = (
                not _check_family_stability
                or _leave_one_family_out_stable(
                    methods, cur, w, likely_threshold, best_order)
            )
        out["confidence"] = (
            "bestaetigt" if independent_majority and not numeric_only
            and rank_guard
            and family_stable
            else "wahrscheinlich"
        )
        out["family_stable"] = bool(
            independent_majority and not numeric_only and rank_guard
            and family_stable)
        out["numeric_only"] = numeric_only
        out["best_order"] = best_order
        out["agree"] = sorted(best_names,
                              key=lambda n: _PRIORITY.index(n) if n in _PRIORITY else 99)
        out["matches_current"] = (cur == best_order)
        return out

    if "DiscDB" in methods:
        # Menschlich kuratiertes Community-Mapping: einzelne widersprechende
        # HEURISTIKEN reichen nicht, um es zu entkraeften (nur eine exakte
        # Mehrheit anderer Quellen – oben – ueberstimmt es). Vorsichtig als
        # 'wahrscheinlich' anwenden (nicht sperren, nicht merken).
        ddo = methods["DiscDB"]
        out["confidence"] = "wahrscheinlich"
        out["best_order"] = ddo
        out["agree"] = sorted((n for n, o in methods.items() if o == ddo),
                              key=lambda n: _PRIORITY.index(n) if n in _PRIORITY else 99)
        out["matches_current"] = (cur == ddo)
        return out

    # „Starke Stimme"-Regel: Sind sich ALLE starken Quellen (Gewicht >=
    # STRONG_MIN, z.B. Play-All/Marken/Kapitel/bdpl) einig und widersprechen
    # nur schwache Vermutungen (Gewicht <= WEAK_MAX, z.B. Clip/Muster), dann
    # gilt die starke Reihenfolge als 'wahrscheinlich' statt 'unsicher'.
    strong = [nm for nm in methods if float(w.get(nm, 1.0)) >= STRONG_MIN]
    if strong:
        strong_orders = {methods[nm] for nm in strong}
        if len(strong_orders) == 1:
            so = next(iter(strong_orders))
            dissent = [nm for nm, o in methods.items()
                       if o != so and float(w.get(nm, 1.0)) > WEAK_MAX]
            if not dissent:
                out["confidence"] = "wahrscheinlich"
                out["best_order"] = so
                out["agree"] = sorted(
                    (nm for nm, o in methods.items() if o == so),
                    key=lambda nm: _PRIORITY.index(nm) if nm in _PRIORITY else 99)
                out["matches_current"] = (cur == so)
                return out

    threshold = float(likely_threshold)
    if not math.isfinite(threshold) or not 0.0 <= threshold <= 1.0:
        threshold = LIKELY_THRESHOLD
    if k >= threshold and sug is not None and rank_guard:
        # Kern-Einigkeit (nur kleine Abweichungen) -> Rang-Konsens
        out["confidence"] = "wahrscheinlich"
        out["best_order"] = sug
        out["agree"] = sorted((n for n, o in methods.items() if o == sug),
                              key=lambda n: _PRIORITY.index(n) if n in _PRIORITY else 99)
        out["matches_current"] = (cur == sug)
        return out

    out["confidence"] = "unsicher"
    out["matches_current"] = bool(cur and sug and cur == sug)
    return out


def decide_order(methods: dict, current=None, weights: dict | None = None,
                 likely_threshold: float = LIKELY_THRESHOLD) -> dict:
    """Fail-closed-Wrapper der Konsens-Entscheidung.

    Beliebige kaputte Eingaben bleiben beim stabilen ``ungeprueft``-Vertrag;
    keine Ausnahme verlaesst die Kernfunktion.
    """
    try:
        return _decide_order_impl(methods, current, weights, likely_threshold)
    except Exception:
        return _empty_decision(0)
