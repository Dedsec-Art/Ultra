# core/sub_fingerprint.py – Episode am UNTERTITEL-TIMING erkennen (ohne KI).
"""
Die Idee (wie bei Untertitel-Sync-Tools à la ffsubsync): die ZEITPUNKTE der
Untertitel-Einblendungen folgen dem Dialog-Rhythmus einer Folge und sind damit
ein robuster Fingerabdruck – GANZ OHNE den Text zu lesen (kein OCR, keine KI).

Zwei Untertitel-Dateien derselben Folge (Disc-PGS vs. OpenSubtitles-SRT)
teilen – nach Abzug eines globalen Versatzes – die meisten Einblendezeiten;
verschiedene Folgen praktisch keine.

Verwendung (Ein-Anker-Prüfung ohne Gemini-Key):
  1. probe_sub_times()      – Einblendezeiten der gerippten MKV (ffprobe,
                              funktioniert auch fuer BILD-Untertitel/PGS!)
  2. fetch_reference_times()– Referenz-SRT der ERWARTETEN Episode per
                              subliminal (Serie + Staffel + Episode)
  3. timing_match_score()   – bester globaler Versatz + Trefferquote
  4. decide_anchor()        – Entscheidung mit Kontroll-Episode und Wachen

Reine Logik (parse/score/decide) ist pur und getestet; die Runner (ffprobe,
subliminal) sind duenn und defensiv. Wirft nie nach aussen.
"""
import json
import math
import os
import re
import subprocess

_CNW = 0x08000000 if os.name == "nt" else 0

MIN_CUES     = 80      # unter so vielen Referenz-Cues ist der Abgleich Raten
MIN_SCORE    = 0.55    # Mindest-Trefferquote fuer „gleiche Episode"
MIN_MARGIN   = 0.15    # Vorsprung vor der Kontroll-Episode
STRONG_SCORE = 0.65    # Legacy-API-Grenze; ohne Kontrolle dennoch Enthaltung

# Harte Ressourcen-/Plausibilitaetsgrenzen.  Sie verhindern insbesondere,
# dass NaN/Inf oder extrem kleine Rasterweiten eine unendliche bzw. praktisch
# unbeschraenkte Suche ausloesen.  Die Werte liegen weit ausserhalb normaler
# Episoden-Untertitel, sind also Sicherheitswachen und keine Erkennungsheuristik.
_MAX_CUE_TIME = 7 * 24 * 3600.0
_MAX_DEDUPE_GAP = 60.0
_MAX_TOL = 10.0
_MAX_OFFSET = 3600.0
_MAX_COARSE = 60.0
_MAX_SEARCH_STEPS = 20000
_MAX_CUE_RATIO = 6.0
_MAX_CUES = 5000
_MAX_EPISODES = 32
_MAX_IDENTIFIER = 2147483647
_OFFSET_SAMPLE_SIZE = 128
_OFFSET_CANDIDATES_PER_SCALE = 8

# Physikalisch plausible Zeitbasis-/Framerate-Abweichungen. Eine freie
# Skalensuche waere nicht nur fehlanfaelliger, sondern in der N²-Vollmatrix
# auch viel zu teuer. Das enge Intervall bleibt zusaetzliche Tiefenabwehr.
_MIN_SCALE = 0.95
_MAX_SCALE = 1.05
_SCALE_CANDIDATES = (
    1.0,
    25.0 / (24000.0 / 1001.0),
    (24000.0 / 1001.0) / 25.0,
    1001.0 / 1000.0,
    1000.0 / 1001.0,
)


def _finite_float(value, low: float, high: float, *, low_open=False):
    """Begrenzt einen numerischen Parameter; ``None`` bedeutet ungueltig."""
    try:
        if isinstance(value, bool):
            return None
        number = float(value)
        if not math.isfinite(number):
            return None
        if number < low or number > high or (low_open and number == low):
            return None
        return number
    except Exception:
        return None


def _bounded_int(value, low: int, high: int):
    """Striktes, endliches Integer-Limit; bool und Bruchwerte sind ungueltig."""
    try:
        if isinstance(value, bool):
            return None
        number = float(value)
        if not math.isfinite(number) or not number.is_integer():
            return None
        result = int(number)
        return result if low <= result <= high else None
    except Exception:
        return None


# ── SRT parsen (pure) ────────────────────────────────────────────────────────

_TIME_RE = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->")


def parse_srt_times(text) -> list:
    """SRT-Text -> sortierte Liste der Cue-STARTZEITEN in Sekunden. Pure."""
    out = []
    try:
        for m in _TIME_RE.finditer(str(text or "")):
            h, mi, s, ms = (int(m.group(1)), int(m.group(2)),
                            int(m.group(3)), int(m.group(4).ljust(3, "0")))
            out.append(h * 3600 + mi * 60 + s + ms / 1000.0)
        out.sort()
    except Exception:
        pass
    return out


def dedupe_times(times, min_gap: float = 0.25) -> list:
    """Zeiten sortieren und Naeher-als-min_gap-Duplikate verwerfen (PGS liefert
    mehrere Pakete je Einblendung). Pure."""
    out = []
    try:
        gap = _finite_float(min_gap, 0.0, _MAX_DEDUPE_GAP)
        if gap is None or times is None:
            return out
        clean = []
        for value in times:
            if isinstance(value, bool):
                return []
            t = float(value)
            if not math.isfinite(t) or abs(t) > _MAX_CUE_TIME:
                return []
            clean.append(t)
            if len(clean) > _MAX_CUES:
                return []
        for t in sorted(clean):
            if not out or t - out[-1] >= gap:
                out.append(t)
    except Exception:
        return []
    return out


# ── Timing-Abgleich (pure) ───────────────────────────────────────────────────

def _match_fraction(ref, cand, offset: float, tol: float,
                    scale: float = 1.0) -> float:
    """Praezisionsbewusste 1:1-Uebereinstimmung zweier Cue-Folgen.

    Der Rueckgabewert ist ein recall-betontes F2-Mass.  Anders als die alte
    reine Referenz-Trefferquote bestraft es deshalb auch zusaetzliche
    Kandidaten-Cues.  F2 laesst legitime PGS-Endpakete/Schilder grosszuegiger
    zu als ein symmetrisches F1, waehrend eine dichte Zufallsspur nicht mehr
    durch blosses Abdecken aller Referenzzeitpunkte gewinnen kann.
    """
    try:
        if not ref or not cand:
            return 0.0
        offset = _finite_float(offset, -_MAX_OFFSET - 2.0,
                               _MAX_OFFSET + 2.0)
        tol = _finite_float(tol, 0.0, _MAX_TOL, low_open=True)
        scale = _finite_float(scale, _MIN_SCALE, _MAX_SCALE)
        if offset is None or tol is None or scale is None:
            return 0.0
        hits = 0
        j = 0
        n = len(cand)
        for t in ref:
            want = t * scale + offset
            while j < n and cand[j] < want - tol:
                j += 1
            if j < n and abs(cand[j] - want) <= tol:
                hits += 1
                # Ein Kandidaten-Cue darf genau einen Referenz-Cue erklaeren.
                j += 1
        if hits <= 0:
            return 0.0
        recall = hits / len(ref)
        precision = hits / len(cand)
        denominator = 4.0 * precision + recall
        f2 = ((5.0 * precision * recall) / denominator
              if denominator > 0.0 else 0.0)
        # Ein hoher Praezisionswert darf fehlende Referenz-Cues nicht
        # kaschieren; zugleich verhindert F2 das umgekehrte Dense-Cue-Loch.
        return min(recall, f2)
    except Exception:
        return 0.0


def _even_sample(values, limit: int) -> list:
    """Deterministische, randhaltige Stichprobe mit fester Arbeitsgrenze."""
    try:
        if len(values) <= limit:
            return list(values)
        if limit < 2:
            return [values[0]]
        last = len(values) - 1
        return [values[round(i * last / (limit - 1))]
                for i in range(limit)]
    except Exception:
        return []


def _likely_offsets(ref, cand, scale: float, max_offset: float,
                    coarse: float) -> list:
    """Histogramm-Kandidaten statt teurem Vollscan jedes Offset-Rasters.

    Hoechstens 128 x 128 Zeitdifferenzen werden betrachtet. Anschliessend
    prueft der exakte 1:1-Matcher nur die staerksten Rasterzellen.
    """
    try:
        ref_sample = _even_sample(ref, _OFFSET_SAMPLE_SIZE)
        cand_sample = _even_sample(cand, _OFFSET_SAMPLE_SIZE)
        counts = {}
        for ref_time in ref_sample:
            scaled = ref_time * scale
            for cand_time in cand_sample:
                diff = cand_time - scaled
                if diff < -max_offset or diff > max_offset:
                    continue
                bucket = int(round(diff / coarse))
                offset = bucket * coarse
                if -max_offset <= offset <= max_offset:
                    counts[offset] = counts.get(offset, 0) + 1
        ranked = sorted(counts,
                        key=lambda value: (-counts[value], abs(value), value))
        result = ranked[:_OFFSET_CANDIDATES_PER_SCALE]
        for sentinel in (0.0, -max_offset, max_offset):
            if sentinel not in result:
                result.append(sentinel)
        return result
    except Exception:
        return []


def timing_match_score(ref_times, mkv_times, *, tol: float = 0.8,
                       max_offset: float = 180.0, coarse: float = 1.0):
    """Bester globaler Versatz zwischen Referenz-Cues (SRT) und den
    Einblendezeiten der MKV. Liefert (score 0..1, offset_sekunden).

    Grobsuche im coarse-Raster ueber ±max_offset, danach eine begrenzte
    Feinabstimmung des Offsets fuer uebliche 23.976/25/NTSC-Zeitbasen.
    ``score`` ist ein
    recall-betontes, aber praezisionsbewusstes F2-Mass: einige zusaetzliche
    PGS-Pakete sind erlaubt, dichte Zufalls-Cues werden klar bestraft.
    Pure, wirft nie."""
    try:
        tol_value = _finite_float(tol, 0.0, _MAX_TOL, low_open=True)
        offset_limit = _finite_float(max_offset, 0.0, _MAX_OFFSET)
        coarse_value = _finite_float(coarse, 0.0, _MAX_COARSE,
                                     low_open=True)
        if (tol_value is None or offset_limit is None
                or coarse_value is None):
            return 0.0, 0.0
        offset_steps = int(math.ceil(
            (2.0 * offset_limit) / coarse_value)) + 1
        if offset_steps < 1 or offset_steps > _MAX_SEARCH_STEPS:
            return 0.0, 0.0

        ref = dedupe_times(ref_times)
        cand = dedupe_times(mkv_times)
        if len(ref) < 2 or len(cand) < 2:
            return 0.0, 0.0
        if len(ref) > _MAX_CUES or len(cand) > _MAX_CUES:
            return 0.0, 0.0
        # Eine Spur, die praktisch die ganze Zeitleiste mit Cues fuellt, darf
        # nicht allein deshalb jede Referenz "treffen". Der grosszuegige
        # Faktor sechs laesst mehrere PGS-Pakete je Einblendung weiterhin zu.
        cue_ratio = max(len(ref), len(cand)) / min(len(ref), len(cand))
        if not math.isfinite(cue_ratio) or cue_ratio > _MAX_CUE_RATIO:
            return 0.0, 0.0

        best_score, best_offset, best_scale = 0.0, 0.0, 1.0

        def consider_coarse(score, offset, scale):
            nonlocal best_score, best_offset, best_scale
            if (score > best_score
                    or (score == best_score
                        and (abs(scale - 1.0), abs(offset))
                        < (abs(best_scale - 1.0), abs(best_offset)))):
                best_score, best_offset, best_scale = score, offset, scale

        coarse_tol = max(tol_value,
                         min(coarse_value / 2.0, _MAX_TOL))
        for scale in _SCALE_CANDIDATES:
            offsets = _likely_offsets(ref, cand, scale, offset_limit,
                                      coarse_value)
            for offset in offsets:
                consider_coarse(_match_fraction(
                    ref, cand, offset, coarse_tol, scale), offset, scale)

        # Feste Schleifengrenze: keine Addition bis zu einem untrusted Ende.
        coarse_best_offset = best_offset
        coarse_best_scale = best_scale
        fine_offsets = []
        for i in range(21):
            offset = coarse_best_offset - 1.0 + i * 0.1
            if -offset_limit <= offset <= offset_limit:
                fine_offsets.append(offset)
        if not fine_offsets:
            fine_offsets = [0.0]
        fine_offsets.sort(key=lambda value: abs(value - coarse_best_offset))
        # Der Grobwert diente nur zur Kandidatenwahl. Zurueckgegeben wird
        # ausschliesslich ein mit der echten Toleranz nachgemessener Wert.
        best_score, best_offset = -1.0, coarse_best_offset
        for offset in fine_offsets:
            score = _match_fraction(ref, cand, offset, tol_value,
                                    coarse_best_scale)
            if score > best_score:
                best_score, best_offset = score, offset
        return round(max(0.0, best_score), 3), round(best_offset, 2)
    except Exception:
        return 0.0, 0.0


def decide_anchor(mkv_times, ref_expected, ref_control=None, *,
                  min_cues: int = MIN_CUES, min_score: float = MIN_SCORE,
                  min_margin: float = MIN_MARGIN,
                  strong_score: float = STRONG_SCORE):
    """Entscheidet die Anker-Frage: ist die MKV die ERWARTETE Episode?

    mkv_times    : Einblendezeiten der gerippten Datei
    ref_expected : SRT-Startzeiten der erwarteten Episode
    ref_control  : SRT-Startzeiten einer NACHBAR-Episode (Gegenprobe) oder None

    Rueckgabe ('bestaetigt' | 'widerspruch' | 'unklar', score, ctrl_score):
      - bestaetigt : erwartete Episode passt klar (und schlaegt die Kontrolle)
      - widerspruch: die KONTROLLE passt klar besser -> Reihenfolge stimmt nicht
      - unklar     : zu wenige Cues / kein klares Signal -> nichts behaupten
    Pure, wirft nie."""
    try:
        min_cues_value = _bounded_int(min_cues, 2, 100000)
        min_score_value = _finite_float(min_score, 0.0, 1.0)
        min_margin_value = _finite_float(min_margin, 0.0, 1.0)
        strong_score_value = _finite_float(strong_score, 0.0, 1.0)
        if (min_cues_value is None or min_score_value is None
                or min_margin_value is None or strong_score_value is None):
            return "unklar", 0.0, 0.0
        exp = dedupe_times(ref_expected)
        mkv = dedupe_times(mkv_times)
        if len(exp) < min_cues_value or len(mkv) < min_cues_value:
            return "unklar", 0.0, 0.0
        score, _off = timing_match_score(exp, mkv)
        ctrl_score = 0.0
        ctrl = dedupe_times(ref_control) if ref_control else []
        if len(ctrl) >= min_cues_value:
            ctrl_score, _o = timing_match_score(ctrl, mkv)
            if (score >= min_score_value
                    and score >= ctrl_score + min_margin_value):
                return "bestaetigt", score, ctrl_score
            if (ctrl_score >= min_score_value
                    and ctrl_score >= score + min_margin_value):
                return "widerspruch", score, ctrl_score
            return "unklar", score, ctrl_score
        # Ohne unabhaengige Gegenprobe beweist auch ein hoher Treffer nur
        # diese eine Aehnlichkeit, nicht die behauptete Episodenidentitaet.
        # Deshalb niemals automatisch bestaetigen (fail closed).
        return "unklar", score, 0.0
    except Exception:
        return "unklar", 0.0, 0.0


def match_episode_order(mkv_times_by_source, ref_times_by_episode, *,
                        min_cues: int = MIN_CUES,
                        min_score: float = MIN_SCORE,
                        min_margin: float = MIN_MARGIN) -> dict:
    """Ordnet ALLE Quellen einer Disc per Untertitel-Timing den Episoden zu.

    Anders als :func:`decide_anchor` beweist diese Funktion nicht nur einen
    Fixpunkt. Sie verlangt eine vollstaendige, eindeutige Bijektion und prueft
    die Marge in beiden Richtungen: jede Datei muss ihre Episode klar schlagen
    und jede Episode muss ihre Datei klar schlagen. Zusaetzlich wird fuer jede
    gewaehlt Kante das beste alternative Gesamt-Matching berechnet. Nur wenn
    auch dieses schlechter ist, entsteht eine Reihenfolge.

    Rueckgabe ``{ok, order, assignments, reason}``; ``order`` enthaelt die
    Quellen-IDs in Episodenreihenfolge. Pure und wirft nie.
    """
    out = {"ok": False, "order": None, "assignments": [],
           "reason": "ungueltige_eingabe", "global_margin": 0.0}
    try:
        if not isinstance(mkv_times_by_source, dict) or \
                not isinstance(ref_times_by_episode, dict):
            return out
        if (not 2 <= len(mkv_times_by_source) <= _MAX_EPISODES
                or len(ref_times_by_episode) != len(mkv_times_by_source)):
            out["reason"] = "umfang"
            return out
        min_cues = _bounded_int(min_cues, 2, 100000)
        min_score = _finite_float(min_score, 0.0, 1.0)
        min_margin = _finite_float(min_margin, 0.0, 1.0)
        if min_cues is None or min_score is None or min_margin is None:
            return out

        sources = {}
        for raw_key, raw_times in mkv_times_by_source.items():
            if type(raw_key) is not int:
                return out
            key = raw_key
            if key < 0 or key > _MAX_IDENTIFIER or key in sources:
                return out
            times = dedupe_times(raw_times)
            if len(times) < min_cues:
                out["reason"] = "zu_wenige_datei_cues"
                return out
            sources[key] = times
        refs = {}
        for raw_key, raw_times in ref_times_by_episode.items():
            if type(raw_key) is not int:
                return out
            key = raw_key
            if key <= 0 or key > _MAX_IDENTIFIER or key in refs:
                return out
            times = dedupe_times(raw_times)
            if len(times) < min_cues:
                out["reason"] = "zu_wenige_referenz_cues"
                return out
            refs[key] = times

        n = len(sources)
        if n < 2 or len(refs) != n:
            out["reason"] = "umfang"
            return out
        source_ids = sorted(sources)
        episodes = sorted(refs)
        if set(episodes) != set(range(episodes[0], episodes[0] + n)):
            out["reason"] = "episodenfenster"
            return out

        sim = []
        for source in source_ids:
            row = []
            for episode in episodes:
                score, _offset = timing_match_score(
                    refs[episode], sources[source])
                row.append(float(score))
            sim.append(row)

        try:
            from .ep_match import _hungarian
        except ImportError:  # direkter Modulstart in Diagnose-/Alt-Tests
            from ep_match import _hungarian
        cost = [[int(round((1.0 - score) * 1000000)) for score in row]
                for row in sim]
        assign = _hungarian(cost)
        if (not isinstance(assign, (list, tuple)) or len(assign) != n
                or any(isinstance(col, bool) or not isinstance(col, int)
                       or col < 0 or col >= n for col in assign)
                or len(set(assign)) != n):
            out["reason"] = "keine_bijektion"
            return out

        # Lokale Eindeutigkeit in BEIDEN Richtungen. Nur Zeilen zu pruefen
        # reicht nicht: zwei Dateien koennten dieselbe Referenz bevorzugen.
        for row_index, col_index in enumerate(assign):
            chosen = sim[row_index][col_index]
            row_alt = [score for j, score in enumerate(sim[row_index])
                       if j != col_index]
            col_alt = [sim[i][col_index] for i in range(n)
                       if i != row_index]
            if (chosen < min_score
                    or (row_alt and chosen - max(row_alt) < min_margin)
                    or (col_alt and chosen - max(col_alt) < min_margin)):
                out["reason"] = "zu_kleine_marge"
                return out

        chosen_total = sum(sim[i][assign[i]] for i in range(n))
        best_alternative = float("-inf")
        blocked_cost = n * 1000000 + sum(max(row) for row in cost) + 1
        for blocked_row, blocked_col in enumerate(assign):
            alternative = [list(row) for row in cost]
            alternative[blocked_row][blocked_col] = blocked_cost
            alt_assign = _hungarian(alternative)
            if (not isinstance(alt_assign, (list, tuple))
                    or len(alt_assign) != n
                    or any(isinstance(col, bool) or not isinstance(col, int)
                           or col < 0 or col >= n for col in alt_assign)
                    or len(set(alt_assign)) != n
                    or alt_assign[blocked_row] == blocked_col):
                out["reason"] = "alternative_unpruefbar"
                return out
            alt_total = sum(sim[i][alt_assign[i]] for i in range(n))
            best_alternative = max(best_alternative, alt_total)
        global_margin = (chosen_total - best_alternative
                         if best_alternative != float("-inf") else 0.0)
        if global_margin < min_margin:
            out["reason"] = "global_nicht_eindeutig"
            return out

        assignments = []
        for row_index, col_index in enumerate(assign):
            assignments.append({
                "source_id": source_ids[row_index],
                "episode": episodes[col_index],
                "score": round(sim[row_index][col_index], 3),
            })
        assignments.sort(key=lambda item: item["episode"])
        resolved = tuple(item["source_id"] for item in assignments)
        out.update({
            "ok": True,
            "order": resolved,
            "assignments": assignments,
            "reason": "",
            "global_margin": round(global_margin, 3),
        })
        return out
    except Exception:
        return out


# ── Runner: MKV-Einblendezeiten (ffprobe) ────────────────────────────────────

_UNSAFE_SUBTITLE_TITLES = (
    "commentary", "kommentar", "director", "forced", "forciert",
    "signs only", "songs only", "nur schilder", "nur zeichen",
)
_PREFERRED_SUBTITLE_LANGS = ("deu", "ger", "de", "eng", "en")


def _choose_subtitle_stream(streams, requested=None):
    """Waehlt einen vollwertigen Untertitelstream, nie forced/commentary.

    Rueckgabe ist der relative ``s:N``-Index oder ``None``. Die Funktion ist
    pure und verarbeitet auch kaputte ffprobe-JSON-Strukturen fail closed.
    """
    try:
        if not isinstance(streams, list) or not streams:
            return None
        requested_value = None
        if requested is not None:
            requested_value = _bounded_int(requested, 0, 255)
            if requested_value is None:
                return None
        safe = []
        for ordinal, stream_info in enumerate(streams):
            if not isinstance(stream_info, dict):
                return None
            disposition = stream_info.get("disposition")
            tags = stream_info.get("tags")
            if disposition is None:
                disposition = {}
            if tags is None:
                tags = {}
            if not isinstance(disposition, dict) or not isinstance(tags, dict):
                return None
            forced = disposition.get("forced", 0)
            if forced not in (0, False, "0", None):
                continue
            title = str(tags.get("title") or "").casefold()
            if any(marker in title for marker in _UNSAFE_SUBTITLE_TITLES):
                continue
            language = str(tags.get("language") or "").casefold()
            default = disposition.get("default", 0) in (1, True, "1")
            try:
                language_rank = _PREFERRED_SUBTITLE_LANGS.index(language)
            except ValueError:
                language_rank = len(_PREFERRED_SUBTITLE_LANGS)
            safe.append((ordinal, language_rank, not default))
        if requested_value is not None:
            return (requested_value
                    if any(item[0] == requested_value for item in safe)
                    else None)
        if not safe:
            return None
        safe.sort(key=lambda item: (item[1], item[2], item[0]))
        return safe[0][0]
    except Exception:
        return None


def probe_sub_times(ffprobe, mkv_path, *, stream=None,
                    timeout: int = 180) -> list:
    """Einblendezeiten des Untertitel-Streams einer MKV via ffprobe.
    Funktioniert auch fuer BILD-Untertitel (PGS/VOBSUB) – gelesen werden nur
    die Paket-Zeitstempel, kein OCR. Leere Liste bei jedem Problem."""
    try:
        if not ffprobe or not str(mkv_path):
            return []
        timeout_value = _bounded_int(timeout, 1, 86400)
        if timeout_value is None:
            return []
        if stream is not None and _bounded_int(stream, 0, 255) is None:
            return []
        inventory_cmd = [
            str(ffprobe), "-v", "error", "-select_streams", "s",
            "-show_entries",
            "stream=index:stream_tags=language,title:"
            "stream_disposition=default,forced",
            "-of", "json", str(mkv_path),
        ]
        inventory = subprocess.run(
            inventory_cmd, capture_output=True, text=True,
            timeout=min(timeout_value, 30), creationflags=_CNW)
        if inventory.returncode != 0 or len(inventory.stdout or "") > 1048576:
            return []
        payload = json.loads(inventory.stdout or "{}")
        if not isinstance(payload, dict):
            return []
        stream_value = _choose_subtitle_stream(payload.get("streams"), stream)
        if stream_value is None:
            return []
        cmd = [str(ffprobe), "-v", "error",
               "-select_streams", f"s:{stream_value}",
               "-show_entries", "packet=pts_time",
               "-of", "csv=p=0", str(mkv_path)]
        p = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=timeout_value, creationflags=_CNW)
        out = []
        for line in (p.stdout or "").splitlines():
            line = line.strip().rstrip(",")
            if not line:
                continue
            try:
                out.append(float(line))
            except ValueError:
                continue
        return dedupe_times(out)
    except Exception:
        return []


# ── Runner: Referenz-SRT holen (subliminal-Bibliothek) ──────────────────────

def fetch_reference_times(series, season, episode, *,
                          langs=("deu", "eng")) -> list:
    """Holt per subliminal (falls installiert) die beste Untertitel-Datei fuer
    Serie+Staffel+Episode – OHNE lokale Videodatei (Suche rein ueber die
    Episoden-Angaben) – und liefert deren Cue-Startzeiten. Leere Liste bei
    jedem Problem (kein subliminal, kein Netz, kein Treffer)."""
    try:
        season_value = _bounded_int(season, 0, 999)
        episode_value = _bounded_int(episode, 1, 9999)
        if season_value is None or episode_value is None:
            return []
        from subliminal import download_best_subtitles
        from subliminal.video import Episode
        from babelfish import Language
        name = f"{series} S{season_value:02d}E{episode_value:02d}.mkv"
        video = Episode(name, str(series), season_value, episode_value)
        languages = set()
        for l in langs:
            try:
                languages.add(Language(l))
            except Exception:
                continue
        if not languages:
            return []
        subs = download_best_subtitles([video], languages)
        best: list = []
        for s in (subs or {}).get(video) or []:
            try:
                text = (s.content or b"").decode("utf-8", errors="replace")
            except Exception:
                continue
            times = parse_srt_times(text)
            if len(times) > len(best):
                best = times
        return best
    except Exception:
        return []
