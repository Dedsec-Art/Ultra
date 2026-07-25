# core/ep_match.py
# Ordnet Disc-Titel den TMDB-Episoden per Laufzeit zu – mit einer GLOBAL-OPTIMALEN
# Zuordnung (Ungarische Methode). Eigenstaendig, keine externen Abhaengigkeiten
# (kein 'requests' und kein altes episode_matcher.py mehr noetig).

import math
import re
from collections.abc import Mapping


def _dur_secs(d) -> int:
    """'0:43:48' -> Sekunden."""
    try:
        m = re.fullmatch(r'\s*(\d+):(\d{1,2}):(\d{1,2})\s*', str(d or ""))
        if not m:
            return 0
        hours, minutes, seconds = (int(m.group(i)) for i in range(1, 4))
        if minutes >= 60 or seconds >= 60:
            return 0
        return hours * 3600 + minutes * 60 + seconds
    except Exception:
        return 0


def _hungarian(cost):
    """Global-optimale Zuordnung (minimale Gesamtkosten) fuer eine n*n-Kostenmatrix
    (Liste von Listen). Gibt eine Liste `assign` zurueck mit assign[i] = der Zeile i
    zugeordneten Spalte. Ungarische Methode (Kuhn-Munkres), O(n^3), reines Python,
    keine Abhaengigkeiten. Wirft ValueError bei leerer/nicht-quadratischer Matrix."""
    n = len(cost)
    if n == 0 or any(len(row) != n for row in cost):
        raise ValueError("Kostenmatrix muss quadratisch und nicht leer sein.")
    INF = float("inf")
    u = [0.0] * (n + 1)
    v = [0.0] * (n + 1)
    p = [0] * (n + 1)     # p[j] = der Spalte j zugeordnete Zeile (1-basiert)
    way = [0] * (n + 1)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [INF] * (n + 1)
        used = [False] * (n + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = INF
            j1 = -1
            for j in range(1, n + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(n + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
    assign = [0] * n
    for j in range(1, n + 1):
        if p[j] > 0:
            assign[p[j] - 1] = j - 1
    return assign


def _unique_optimal_assignment(cost):
    """Liefert nur ein *eindeutig* globales Minimum, sonst ``None``.

    Die ungarische Methode liefert bei mehreren gleich guten Loesungen eine
    davon deterministisch aus. Fuer eine Episodenzuordnung waere diese Wahl
    dennoch geraten. Deshalb wird jede gewaehlte Kante einmal gesperrt und das
    Problem erneut geloest. Erreicht irgendeine Alternative dieselben Kosten,
    ist die Identitaet nicht bewiesen. Wirft nie.
    """
    try:
        n = len(cost)
        if n < 1 or any(len(row) != n for row in cost):
            return None
        clean = []
        for row in cost:
            converted = []
            for value in row:
                number = float(value)
                if not math.isfinite(number) or number < 0:
                    return None
                converted.append(number)
            clean.append(converted)
        chosen = _hungarian(clean)
        if (len(chosen) != n or len(set(chosen)) != n
                or any(isinstance(col, bool) or not isinstance(col, int)
                       or col < 0 or col >= n for col in chosen)):
            return None
        best_total = sum(clean[row][chosen[row]] for row in range(n))
        # Groesser als jede moegliche ungesperrte Gesamtsumme; dadurch kann
        # eine gesperrte Kante nie Teil einer echten Alternativloesung sein.
        blocked_cost = sum(max(row) for row in clean) + best_total + 1.0
        for blocked_row, blocked_col in enumerate(chosen):
            alternative = [list(row) for row in clean]
            alternative[blocked_row][blocked_col] = blocked_cost
            other = _hungarian(alternative)
            if (len(other) != n or len(set(other)) != n
                    or other[blocked_row] == blocked_col):
                return None
            other_total = sum(clean[row][other[row]] for row in range(n))
            if other_total <= best_total:
                return None
        return chosen
    except Exception:
        return None


def reorder_by_runtime(title_order, titles, ep_runtimes, ep_start=1, *,
                       fit_tol_abs=180, fit_tol_frac=0.12):
    """
    Ordnet die Disc-Titel den TMDB-Episoden anhand der Laufzeit zu – mit einer
    GLOBAL-OPTIMALEN Zuordnung (Ungarische Methode) statt einer gierigen Auswahl.
    Das vermeidet Folgefehler, bei denen eine fruehe gierige Wahl spaetere Titel
    in die falsche Episode draengt.

    title_order : Liste von Titel-IDs (aktuelle Reihenfolge)
    titles      : dict tid -> TitleInfo (Attribut .duration als '0:43:48')
    ep_runtimes : dict ep_nr -> Laufzeit in SEKUNDEN (aus TMDB)
    ep_start    : erste Episodennummer dieser Disc

    Rueckgabe: (neue_title_order | None, log_zeilen)
    Es wird NUR umsortiert, wenn:
      - die TMDB-Episoden dieser Disc vollstaendig vorliegen UND
      - die Episoden-Laufzeiten eindeutig unterscheidbar sind (min. Abstand >= 90 s).
    Sonst bleibt die Reihenfolge unveraendert (None). Die Zuordnung ist eine
    Bijektion (keine Doppelzuordnung moeglich).
    """
    log = []
    try:
        if (not isinstance(title_order, (list, tuple))
                or len(title_order) < 2
                or len(set(title_order)) != len(title_order)
                or not isinstance(titles, Mapping)
                or not isinstance(ep_runtimes, Mapping)):
            return None, log
        tolerance_abs = int(fit_tol_abs)
        tolerance_frac = float(fit_tol_frac)
        if (isinstance(fit_tol_abs, bool) or tolerance_abs < 0
                or not math.isfinite(tolerance_frac)
                or tolerance_frac < 0):
            return None, log
    except Exception:
        return None, log

    # NUR die Episoden DIESER Disc betrachten (ab ep_start, so viele wie Titel).
    try:
        ep_start = int(ep_start)
    except (TypeError, ValueError):
        ep_start = 1
    count  = len(title_order)
    window = range(ep_start, ep_start + count)
    disc_runtimes = {}
    try:
        for number in window:
            if number not in ep_runtimes:
                continue
            raw = ep_runtimes[number]
            if isinstance(raw, bool):
                return None, log
            value = int(raw)
            if value <= 0 or str(raw).strip() != str(value):
                return None, log
            disc_runtimes[number] = value
    except Exception:
        return None, log
    if len(disc_runtimes) < count:
        log.append("  Laufzeit-Matching uebersprungen (TMDB-Episoden dieser Disc unvollstaendig).")
        return None, log

    # Laufzeit-Abgleich NUR, wenn die Episoden-Laufzeiten EINDEUTIG unterscheidbar
    # sind. Liegen zwei Episoden zu nah beieinander (z.B. zwei 44-min-Folgen), ist die
    # Zuordnung per Laufzeit nicht zuverlaessig -> lieber die bestehende
    # (Playlist-)Reihenfolge behalten.
    rts_sorted = sorted(disc_runtimes.values())
    min_gap = min((rts_sorted[i + 1] - rts_sorted[i])
                  for i in range(len(rts_sorted) - 1)) if len(rts_sorted) > 1 else 0
    if min_gap < 90:
        log.append("  Laufzeit-Matching uebersprungen (Episoden zu aehnlich lang "
                   "-> Playlist-Reihenfolge beibehalten).")
        return None, log

    # Episodennummern dieser Disc + Disc-Laufzeiten (Sekunden) in aktueller Reihenfolge.
    eps = sorted(disc_runtimes)
    durs = []
    for tid in title_order:
        try:
            t = titles.get(tid)
            if t is None:
                return None, log
            duration = _dur_secs(getattr(t, "duration", ""))
        except Exception:
            return None, log
        if duration <= 0:
            return None, log
        durs.append(duration)

    # Kostenmatrix |Disc-Laufzeit - TMDB-Laufzeit| -> global-optimale Zuordnung.
    cost = [[abs(d - disc_runtimes[ep]) for ep in eps] for d in durs]
    try:
        assign = _unique_optimal_assignment(cost)
    except Exception:
        return None, log

    if assign is None:
        log.append("  Laufzeit-Matching uebersprungen (optimale Zuordnung ist "
                   "nicht eindeutig).")
        return None, log

    # Auch ein eindeutiges mathematisches Minimum ist kein inhaltlicher Match,
    # wenn alle Kandidaten weit von den Referenzlaufzeiten entfernt liegen.
    for row, column in enumerate(assign):
        tolerance = max(tolerance_abs,
                        int(disc_runtimes[eps[column]] * tolerance_frac))
        if cost[row][column] > tolerance:
            log.append("  Laufzeit-Matching uebersprungen (Laufzeiten passen "
                       "nicht belastbar zum Episodenfenster).")
            return None, log

    tid_to_ep = {title_order[i]: eps[assign[i]] for i in range(count)}
    if len(set(tid_to_ep.values())) != count:   # Sicherung: echte Bijektion
        return None, log

    new_order = sorted(title_order, key=lambda t: tid_to_ep[t])
    if new_order != list(title_order):
        log.append("Laufzeit-Matching (optimale Zuordnung): Reihenfolge nach TMDB-Episoden korrigiert.")
    return new_order, log


def runtime_fit_cost(durations_secs, runtimes_secs):
    """Wie gut passt eine Menge Disc-Laufzeiten zu einer Menge Episoden-Laufzeiten?
    Beide Listen werden sortiert und paarweise verglichen; Rueckgabe = Summe der
    absoluten Differenzen in Sekunden (kleiner = besser passend). Bei ungleicher
    Anzahl, leeren Listen o.ae. -> None (nicht vergleichbar). Reine Funktion."""
    try:
        a = sorted(int(x) for x in durations_secs if x)
        b = sorted(int(x) for x in runtimes_secs if x)
        if not a or not b or len(a) != len(b):
            return None
        return sum(abs(x - y) for x, y in zip(a, b))
    except Exception:
        return None
