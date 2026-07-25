# core/discdb.py
"""
TheDiscDb-Anbindung (https://thediscdb.com) — von MENSCHEN gepflegte
Disc→Episoden-Zuordnungen als staerkste Stimme im Reihenfolge-Konsens.

Datenquelle ist das oeffentliche GitHub-Repo ``TheDiscDb/data`` (MIT-Lizenz):
  data/series/<Name (Jahr)>/metadata.json          (u.a. TMDB-/IMDB-Id)
  data/series/<Name (Jahr)>/<release>/discNN.json  (Titles[]: SourceFile
        "00009.mpls" + Item {Season, Episode, Title, Type:"Episode"})

Ablauf von ``find_disc()``:
  1. Serienliste holen (7 Tage gecacht) und per normalisiertem Namen (+Jahr)
     vorfiltern; Kandidaten optional ueber die TMDB-Id verifizieren.
  2. Je Kandidat die Releases und deren discNN.json laden (30 Tage gecacht).
  3. Die eingelegte Disc wird per INHALT gematcht: mpls-Nummern + Laufzeiten
     (±3 s) der Episoden-Titel muessen uebereinstimmen — nicht ueber Namen.
  4. Bestes Match ab 80 % Trefferquote und >=2 Episoden gewinnt.

Alle Netz-/Cache-Zugriffe sind defensiv (werfen nie); die reine Match-Logik
(normalize_name, parse_mpls_int, disc_match_score, order_and_window) ist ohne
Netz testbar.
"""

import json
import re
import time
import unicodedata
import urllib.request
import urllib.parse
from collections.abc import Mapping
from pathlib import Path

RAW_BASE   = "https://raw.githubusercontent.com/TheDiscDb/data/main/"
API_BASE   = "https://api.github.com/repos/TheDiscDb/data/contents/"
_HEADERS   = {"User-Agent": "Ultra/2.0 (TheDiscDb-Lookup)",
              "Accept": "application/vnd.github+json"}
CACHE_TTL_DISC   = 30 * 24 * 3600     # Disc-/Metadata-JSONs: 30 Tage
CACHE_TTL_LISTS  = 7 * 24 * 3600      # Verzeichnis-Listings: 7 Tage
MIN_SCORE  = 0.8                       # Mindest-Trefferquote fuer ein Disc-Match
DUR_TOL    = 3                         # Laufzeit-Toleranz in Sekunden


# ── Cache (APP_DIR/discdb_cache.json) ────────────────────────────────────────

def _cache_file() -> Path:
    from .config import APP_DIR
    return APP_DIR / "discdb_cache.json"


def _load_cache() -> dict:
    try:
        p = _cache_file()
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            if isinstance(d, dict):
                return d
    except Exception:
        pass
    return {}


def _save_cache(cache: dict) -> None:
    try:
        from .config import atomic_write_text
        atomic_write_text(_cache_file(), json.dumps(cache))
    except Exception:
        pass


def _http_json(url: str, cache: dict, ttl: int, timeout: int = 15):
    """JSON von URL holen, mit Datei-Cache. None bei jedem Problem."""
    try:
        ent = cache.get(url)
        if ent and (time.time() - float(ent.get("ts", 0))) < ttl:
            return ent.get("data")
    except Exception:
        pass
    try:
        req = urllib.request.Request(url, headers=_HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
        cache[url] = {"ts": time.time(), "data": data}
        return data
    except Exception:
        return None


# ── Reine Logik (testbar, wirft nie) ─────────────────────────────────────────

def normalize_name(s: str) -> str:
    """Sprach-/zeichenunabhaengige Vergleichsform: Kleinbuchstaben,
    Akzente/Umlaute entfernt, nur [a-z0-9]."""
    try:
        s = unicodedata.normalize("NFKD", str(s or ""))
        s = s.encode("ascii", "ignore").decode("ascii").lower()
        return re.sub(r"[^a-z0-9]", "", s)
    except Exception:
        return ""


def name_year_from_dirname(dirname: str):
    """'Example Series (2024)' -> ('Example Series', 2024). Jahr optional."""
    m = re.match(r"^(.*?)\s*\((\d{4})\)\s*$", str(dirname or ""))
    if m:
        try:
            return m.group(1).strip(), int(m.group(2))
        except Exception:
            return m.group(1).strip(), None
    return str(dirname or "").strip(), None


def score_series_candidate(query: str, year, cand_dirname: str) -> float:
    """Wie gut passt ein Serien-Ordnername zur Suche? 0 = gar nicht."""
    cname, cyear = name_year_from_dirname(cand_dirname)
    qn, cn = normalize_name(query), normalize_name(cname)
    if not qn or not cn:
        return 0.0
    if qn == cn:
        s = 3.0
    elif cn.startswith(qn) or qn.startswith(cn):
        s = 2.0
    elif qn in cn or cn in qn:
        s = 1.0
    else:
        return 0.0
    try:
        y = int(str(year).strip()) if str(year or "").strip() else None
    except Exception:
        y = None
    if y and cyear:
        if y == cyear:
            s += 1.0
        elif abs(y - cyear) == 1:
            s += 0.5
        else:
            s -= 1.0
    return s


def parse_mpls_int(source_file: str):
    """'00009.mpls' -> 9. Nur echte Playlists (kein .m2ts). Sonst None."""
    try:
        sf = str(source_file or "").strip().lower()
        if not re.fullmatch(r"\d{5}\.mpls", sf):
            return None
        return int(sf[:5])
    except Exception:
        return None


def _dur_secs(d) -> int:
    m = re.search(r"(\d+):(\d+):(\d+)", str(d or ""))
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
    return 0


def episodes_from_disc(disc_json: dict):
    """Episoden-Titel eines discNN.json: [(season, episode, mpls, dur_secs)]."""
    try:
        if not isinstance(disc_json, dict):
            return []
        titles = disc_json.get("Titles", []) or []
        if not isinstance(titles, list):
            return []
        out = []
        for t in titles:
            try:
                if not isinstance(t, dict):
                    continue
                item = t.get("Item") or {}
                if not isinstance(item, dict):
                    continue
                if str(item.get("Type", "")).lower() != "episode":
                    continue
                mpls = parse_mpls_int(t.get("SourceFile", ""))
                if mpls is None:
                    continue
                season  = int(str(item.get("Season", "0")) or 0)
                episode = int(str(item.get("Episode", "0")) or 0)
                if season < 0 or episode <= 0:
                    continue
                out.append((season, episode, mpls, _dur_secs(t.get("Duration"))))
            except Exception:
                continue
        return out
    except Exception:
        return []


def episodes_from_disc_any(disc_json: dict):
    """Episoden-Titel eines discNN.json UNABHAENGIG vom Quellformat:
    [(season, episode, dur_secs)] – fuer DVDs, deren SourceFile keine .mpls
    ist. Nur Eintraege mit Dauer > 0 (ohne Dauer ist kein Abgleich moeglich)."""
    try:
        if not isinstance(disc_json, dict):
            return []
        titles = disc_json.get("Titles", []) or []
        if not isinstance(titles, list):
            return []
        out = []
        for t in titles:
            try:
                if not isinstance(t, dict):
                    continue
                item = t.get("Item") or {}
                if not isinstance(item, dict):
                    continue
                if str(item.get("Type", "")).lower() != "episode":
                    continue
                dur = _dur_secs(t.get("Duration"))
                if dur <= 0:
                    continue
                season  = int(str(item.get("Season", "0")) or 0)
                episode = int(str(item.get("Episode", "0")) or 0)
                if season < 0 or episode <= 0:
                    continue
                out.append((season, episode, dur))
            except Exception:
                continue
        return out
    except Exception:
        return []


def _unique_episode_rows(rows, *, with_mpls=False) -> bool:
    """Remote Episodenzeilen muessen eine echte Bijektion bilden."""
    try:
        rows = list(rows or [])
        if not rows:
            return False
        identities = [(int(row[0]), int(row[1])) for row in rows]
        if len(set(identities)) != len(rows):
            return False
        if with_mpls:
            mpls = [int(row[2]) for row in rows]
            if len(set(mpls)) != len(rows):
                return False
        return True
    except Exception:
        return False


def _positive_duration_map(values):
    """Eindeutige nichtnegative Titel-IDs mit positiven Dauern oder None."""
    try:
        if not isinstance(values, Mapping):
            return None
        out = {}
        for key, value in values.items():
            if isinstance(key, bool):
                return None
            key, value = int(key), int(value)
            if key < 0 or value <= 0 or key in out:
                return None
            out[key] = value
        return out
    except Exception:
        return None


def match_episodes_by_durations(disc_json: dict, our_durs: dict,
                                tol: int = DUR_TOL):
    """DVD-Variante des Disc-Abgleichs: ordnet die Episoden eines discNN.json
    unseren gescannten Titeln (tid) ueber die LAUFZEIT zu (±tol s) – streng
    bijektiv per Eliminations-Verfahren, Mehrdeutigkeit (gleich lange Folgen)
    bricht ehrlich ab statt zu raten.

    Liefert (mapping, matched): mapping = {tid: (season, episode)} oder None
    bei Mehrdeutigkeit; matched = Zahl eindeutig zugeordneter Episoden."""
    try:
        eps  = episodes_from_disc_any(disc_json)
        if not _unique_episode_rows(eps):
            return None, 0
        ours = _positive_duration_map(our_durs)
        if not eps or not ours or len(ours) < 2:
            return None, 0
        cands = {i: [tid for tid, d in ours.items()
                     if abs(d - dur) <= int(tol)]
                 for i, (_s, _e, dur) in enumerate(eps)}
        # Episoden ohne Kandidaten matchen einfach nicht (fremde Disc/Staffel)
        cands = {i: cl for i, cl in cands.items() if cl}
        assigned: dict = {}
        for _round in range(len(eps) + 1):
            progressed = False
            for i, cl in list(cands.items()):
                if i in assigned:
                    continue
                cl = [tid for tid in cl if tid not in assigned.values()]
                cands[i] = cl
                if not cl:
                    return None, 0            # Kandidat weggeschnappt -> unklar
                if len(cl) == 1:
                    assigned[i] = cl[0]
                    progressed = True
            if len(assigned) == len(cands):
                break
            if not progressed:
                return None, len(assigned)    # echte Mehrdeutigkeit
        if len(assigned) != len(cands):
            return None, len(assigned)
        mapping = {tid: (eps[i][0], eps[i][1]) for i, tid in assigned.items()}
        return mapping, len(mapping)
    except Exception:
        return None, 0


def disc_match_score_durs(disc_json: dict, our_durs: dict) -> tuple:
    """DVD-Gegenstueck zu disc_match_score: Trefferquote rein ueber die
    Laufzeiten (streng bijektiv). (score 0..1, n_matched)."""
    try:
        eps = episodes_from_disc_any(disc_json)
        ours = _positive_duration_map(our_durs)
        if not eps or not ours:
            return 0.0, 0
        mapping, matched = match_episodes_by_durations(disc_json, our_durs)
        if not mapping:
            return 0.0, 0
        prec = matched / len(eps)
        cov  = matched / max(1, len(ours))
        return min(prec, cov), matched
    except Exception:
        return 0.0, 0


def order_and_window_durs(disc_json: dict, our_durs: dict):
    """DVD-Gegenstueck zu order_and_window: (order, mapping, season, ep_min,
    ep_max) mit order = tuple UNSERER Titel-IDs in Episodenreihenfolge und
    mapping = {tid: (season, episode)}. None wenn keine eindeutige Zuordnung."""
    try:
        eps = episodes_from_disc_any(disc_json)
        ours = _positive_duration_map(our_durs)
        if not ours:
            return None
        mapping, _n = match_episodes_by_durations(disc_json, ours)
        if (not mapping or not _unique_episode_rows(eps)
                or len(mapping) != len(eps) or len(mapping) != len(ours)
                or set(mapping) != set(ours)):
            return None
        order = tuple(sorted(mapping, key=lambda tid: mapping[tid]))
        if len(set(order)) != len(order):
            return None
        seasons = sorted({s for s, _e in mapping.values()})
        if len(seasons) != 1:
            return None
        ep_nums = [e for _s, e in mapping.values()]
        return order, mapping, seasons[0], min(ep_nums), max(ep_nums)
    except Exception:
        return None


def disc_match_score(disc_json: dict, our_durs: dict) -> tuple:
    """Passt ein DiscDB-Eintrag zur eingelegten Disc?

    our_durs : {mpls-Nr: Titel-Dauer in Sekunden} der ERKANNTEN Episoden.
    Rueckgabe (score 0..1, n_matched): Anteil der DiscDB-Episoden, die per
    mpls-Nummer UND positive Laufzeit (±DUR_TOL s; fehlende Dauern enthalten
    sich, weil eine Playlist-Nummer allein kein Inhaltsbeweis ist)
    in unserer Disc wiedergefunden werden — mal Abdeckung unserer Episoden."""
    try:
        ours = _positive_duration_map(our_durs)
        eps = episodes_from_disc(disc_json)
        if not _unique_episode_rows(eps, with_mpls=True) or not ours:
            return 0.0, 0
        matched = 0
        for _s, _e, mpls, dur in eps:
            # Ohne Referenzdauer ist die auf vielen Discs wiederkehrende
            # Playlist-Nummer kein Inhaltsbeweis.
            if dur > 0 and mpls in ours and abs(ours[mpls] - dur) <= DUR_TOL:
                matched += 1
        prec = matched / len(eps)                 # DiscDB-Seite abgedeckt
        cov  = matched / max(1, len(ours))        # unsere Seite abgedeckt
        return min(prec, cov), matched
    except Exception:
        return 0.0, 0


def order_and_window(disc_json: dict):
    """Aus einem passenden discNN.json: (order, mapping, season, ep_min, ep_max).
    order   = tuple der mpls-Nummern in Episodenreihenfolge (S, dann E),
    mapping = {mpls: (season, episode)}. None wenn keine Episoden."""
    try:
        eps = episodes_from_disc(disc_json)
        if not _unique_episode_rows(eps, with_mpls=True):
            return None
        seasons = sorted({s for s, _e, _m, _d in eps})
        if len(seasons) != 1:
            return None
        eps.sort(key=lambda t: (t[0], t[1]))
        order   = tuple(m for _s, _e, m, _d in eps)
        mapping = {m: (s, e) for s, e, m, _d in eps}
        if len(order) != len(mapping):
            return None
        ep_nums = [e for _s, e, _m, _d in eps]
        return order, mapping, seasons[0], min(ep_nums), max(ep_nums)
    except Exception:
        return None


# ── Rueckmeldung AN die Community (Beitrag erzeugen) ──────────────────────────
# Kritischer Punkt: TheDiscDb ist klein, WEIL das Eintragen von Hand muehsam
# ist. Wir berechnen die mpls->Episode-Zuordnung ohnehin mit Konsens/Inhalt –
# also erzeugen wir daraus einen fertigen, TheDiscDb-KOMPATIBLEN Datensatz
# (dasselbe Titles[]-Schema, das episodes_from_disc() liest), den der Nutzer
# per Pull-Request einreichen kann. So wird aus dem reinen Konsumenten ein
# Beitragender – das schliesst die Luecke, die die Community selbst beklagt.

def _secs_to_hms(secs) -> str:
    """Sekunden -> 'H:MM:SS' (TheDiscDb-Duration-Format). Pure, wirft nie."""
    try:
        s = max(0, int(secs))
        return f"{s // 3600}:{(s % 3600) // 60:02d}:{s % 60:02d}"
    except Exception:
        return "0:00:00"


def _display_size(nbytes) -> str:
    """Bytes -> '5.1 GB' / '308.1 MB' (TheDiscDb-DisplaySize-Format). Pure."""
    try:
        n = float(nbytes or 0)
        if n <= 0:
            return "0 B"
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if n < 1024 or unit == "TB":
                return (f"{int(n)} {unit}" if unit == "B"
                        else f"{n:.1f} {unit}")
            n /= 1024.0
    except Exception:
        pass
    return "0 B"


def _slug(text) -> str:
    """Freitext -> 'season-3-disc-1' (ohne Jahr-Anhang). Pure, wirft nie."""
    try:
        s = unicodedata.normalize("NFKD", str(text or ""))
        s = s.encode("ascii", "ignore").decode("ascii").lower()
        return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "disc"
    except Exception:
        return "disc"


def _slugify(name, year="") -> str:
    """'Example Series', 2020 -> 'example-series-2020'. Pure."""
    try:
        s = unicodedata.normalize("NFKD", str(name or ""))
        s = s.encode("ascii", "ignore").decode("ascii").lower()
        s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
        y = str(year or "").strip()
        return f"{s}-{y}" if (s and y) else (s or "disc")
    except Exception:
        return "disc"


def _today_iso():
    import datetime
    return datetime.datetime.now().strftime("%Y-%m-%dT00:00:00Z")


def build_series_metadata(name, year, tmdb_id="", imdb_id="",
                          plot="", release_date="", image_url="",
                          runtime_minutes=0) -> dict:
    """Serien-metadata.json im ECHTEN TheDiscDb-Schema. Pure, wirft nie.
    image_url (z. B. 'Series/<slug>/cover.jpg') verweist auf das mitgelieferte
    Cover; plot/runtime/release_date runden den Eintrag ab."""
    try:
        nm = str(name or "").strip()
        if not nm:
            return {}
        try:
            yr = int(str(year).strip())
        except Exception:
            yr = 0
        ext = {}
        if str(tmdb_id or "").strip():
            ext["Tmdb"] = str(tmdb_id).strip()
        if str(imdb_id or "").strip():
            ext["Imdb"] = str(imdb_id).strip()
        out = {
            "Title": nm, "FullTitle": nm, "SortTitle": nm,
            "Slug": _slugify(nm, year), "Type": "Series", "Year": yr,
        }
        if str(image_url or "").strip():
            out["ImageUrl"] = str(image_url).strip()
        out["ExternalIds"] = ext
        out["Groups"] = []
        if str(plot or "").strip():
            out["Plot"] = str(plot).strip()
        try:
            rm = int(runtime_minutes or 0)
        except Exception:
            rm = 0
        out["RuntimeMinutes"] = rm
        if str(release_date or "").strip():
            out["ReleaseDate"] = str(release_date).strip()
        out["DateAdded"] = _today_iso()
        return out
    except Exception:
        return {}


def build_release(name, year, disc_label, *, release_date="",
                  region="", contributor="", asin="", upc="",
                  image_url="", locale="") -> dict:
    """release.json im ECHTEN TheDiscDb-Schema (eine je Release/Blu-ray-Box).
    Nur ehrlich bekannte Felder werden gesetzt; ASIN/UPC/RegionCode/Locale
    bleiben leer, wenn nicht angegeben (vom Menschen/Betreuer ergaenzbar). Pure."""
    try:
        label = str(disc_label or "").strip()
        rel_title = label or f"{str(name or '').strip()} Blu-ray"
        slug = _slug(rel_title)
        try:
            yr = int(str(year).strip())
        except Exception:
            yr = 0
        out = {"Slug": slug}
        if str(asin or "").strip():
            out["Asin"] = str(asin).strip()
        if str(upc or "").strip():
            out["Upc"] = str(upc).strip()
        out["Year"] = yr
        if str(locale or "").strip():
            out["Locale"] = str(locale).strip()
        if str(region or "").strip():
            out["RegionCode"] = str(region).strip()
        out["Title"] = rel_title
        out["SortTitle"] = rel_title
        out["Format"] = "Blu-ray"
        if str(image_url or "").strip():
            out["ImageUrl"] = str(image_url).strip()
        if str(release_date or "").strip():
            out["ReleaseDate"] = str(release_date).strip()
        out["DateAdded"] = _today_iso()
        if str(contributor or "").strip():
            out["Contributors"] = [{"Name": str(contributor).strip(),
                                    "Source": "github"}]
        out["Groups"] = []
        return out
    except Exception:
        return {}


def build_summary(items):
    """``discNN-summary.txt`` im vollen TheDiscDb-Format (die vom Betreuer
    verlangten Pflichtfelder). Ein Block je Folge, Leerzeile dazwischen. Pure.

    items: Liste von Dicts mit name, mpls (int), duration_secs, chapters,
    size_bytes, segment_map (str), season, episode, file_name."""
    blocks = []
    for it in (items or []):
        try:
            mpls = int(it.get("mpls"))
            seg = str(it.get("segment_map", "") or "").strip()
            segc = len([x for x in seg.split(",") if x.strip()]) if seg else 1
            lines = [
                "Name: %s" % str(it.get("name", "") or "").strip(),
                "Source file name: %05d.mpls" % mpls,
                "Duration: %s" % _secs_to_hms(it.get("duration_secs")),
                "Chapters count: %d" % int(it.get("chapters", 0) or 0),
                "Size: %s" % _display_size(it.get("size_bytes")),
                "Segment count: %d" % segc,
                "Segment Map: %s" % seg,
                "Season: %d" % int(it.get("season", 1) or 1),
                "Episode: %d" % int(it.get("episode", 0) or 0),
                "Type: Episode",
                "File name: %s" % str(it.get("file_name", "") or "").strip(),
            ]
            blocks.append("\n".join(lines))
        except Exception:
            continue
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def build_tracks(streams) -> list:
    """Wandelt Stream-Infos in TheDiscDb-Tracks. streams: Liste von Dicts mit
    index, kind ('Video'|'Audio'|'Subtitles'), name, resolution, aspect,
    audio_type, lang_code, language. Nur echte Werte werden gesetzt. Pure."""
    out = []
    for s in (streams or []):
        try:
            kind = str(s.get("kind") or "").strip()
            if kind not in ("Video", "Audio", "Subtitles"):
                continue
            tr = {"Index": int(s.get("index", 0))}
            if str(s.get("name") or "").strip():
                tr["Name"] = str(s["name"]).strip()
            tr["Type"] = kind
            if kind == "Video":
                if str(s.get("resolution") or "").strip():
                    tr["Resolution"] = str(s["resolution"]).strip()
                if str(s.get("aspect") or "").strip():
                    tr["AspectRatio"] = str(s["aspect"]).strip()
            else:
                if str(s.get("audio_type") or "").strip():
                    tr["AudioType"] = str(s["audio_type"]).strip()
                if str(s.get("lang_code") or "").strip():
                    tr["LanguageCode"] = str(s["lang_code"]).strip()
                if str(s.get("language") or "").strip():
                    tr["Language"] = str(s["language"]).strip()
            out.append(tr)
        except Exception:
            continue
    return out


def build_contribution(disc_label, episodes, ep_titles=None, *,
                       disc_index=1, disc_format="Blu-ray",
                       disc_name=None, content_hash="") -> dict:
    """Disc-Datensatz (discNN.json), am ECHTEN TheDiscDb-Schema orientiert.

    episodes: iterable von entweder
        (season, episode, mpls, dur_secs)                      – schlank, oder
        dict {season, episode, mpls, dur, segment_map, size_bytes} – reich.
    ep_titles: optional {episode_nr: titel}.

    Ergibt {Index, Slug, Name, Format, Titles[]}. Jeder Titel:
    Index/SourceFile/Duration/Item, plus – falls bekannt – SegmentMap, Size,
    DisplaySize. **Bewusst NICHT enthalten:** ContentHash/GlobalDiscId (Disc-
    Fingerabdruecke, die nur TheDiscDbs eigenes Scan-Tool berechnet – erfundene
    Werte wuerden die Datenbank verfaelschen). Pure, wirft nie (leer bei Unsinn)."""
    try:
        ep_titles = ep_titles or {}
        parsed = []
        for ep in (episodes or []):
            try:
                if isinstance(ep, dict):
                    s = int(ep.get("season"))
                    e = int(ep.get("episode"))
                    mpls = int(ep.get("mpls"))
                    dur = int(ep.get("dur", ep.get("duration_secs", 0)) or 0)
                    seg = str(ep.get("segment_map", "") or "").strip()
                    size = int(ep.get("size_bytes", ep.get("size", 0)) or 0)
                    tracks = ep.get("tracks") or []
                    comment = str(ep.get("comment", "") or "").strip()
                else:
                    s, e, mpls, dur = int(ep[0]), int(ep[1]), int(ep[2]), int(ep[3])
                    seg, size, tracks, comment = "", 0, [], ""
                if not 0 <= mpls <= 99_999:
                    continue
                parsed.append((s, e, mpls, dur, seg, size, tracks, comment))
            except Exception:
                continue
        if len(parsed) < 2:
            return {}
        parsed.sort(key=lambda r: (r[0], r[1]))
        rows = []
        for i, (s, e, mpls, dur, seg, size, tracks, comment) in enumerate(parsed):
            # Item exakt im TheDiscDb-Format (Season/Episode als Strings, Chapters)
            item = {}
            t = str(ep_titles.get(e, "") or "").strip()
            if t:
                item["Title"] = t
            item["Type"] = "Episode"
            item["Chapters"] = []
            item["Season"] = str(s)
            item["Episode"] = str(e)
            row = {"Index": i}
            if comment:
                row["Comment"] = comment
            row["SourceFile"] = f"{mpls:05d}.mpls"
            if seg:
                row["SegmentMap"] = seg
            row["Duration"] = _secs_to_hms(dur)
            if size > 0:
                row["Size"] = size
                row["DisplaySize"] = _display_size(size)
            if tracks:
                row["Tracks"] = tracks
            row["Item"] = item
            rows.append(row)
        name = str(disc_name or disc_label or "").strip() or "Disc"
        out = {
            "Index": int(disc_index),
            "Slug": _slug(name),
            "Name": name,
            "Format": str(disc_format or "Blu-ray"),
        }
        if str(content_hash or "").strip():
            # verifizierter TheDiscDb-ContentHash (core/disc_hash.py) – macht den
            # Eintrag vollständig, ganz ohne Import Buddy. GlobalDiscId vergibt
            # der TheDiscDb-Server serverseitig.
            out["ContentHash"] = str(content_hash).strip().upper()
        out["Titles"] = rows
        return out
    except Exception:
        return {}


# ── Orchestrierung (Netz + Cache) ────────────────────────────────────────────

def find_disc(series_name, year="", our_durs: dict | None = None,
              *, tmdb_id: str = "", timeout: int = 15, max_candidates: int = 3,
              dvd: bool = False):
    """Sucht die eingelegte Disc in TheDiscDb. Liefert bei Erfolg ein Dict:
      { order, map, season, ep_min, ep_max, score, series, release, disc }
    sonst None. Wirft nie; alle Abrufe gecacht (APP_DIR/discdb_cache.json).

    series_name darf ein String ODER eine Liste von Namens-VARIANTEN sein
    (wichtig fuer Anime: deutscher Titel, Romaji, englischer AniList-Titel …
    – TheDiscDb-Ordner heissen meist nach dem englischen Titel). Gewertet
    wird je Kandidat die beste Variante.

    dvd=False (Blu-ray): our_durs = {mpls: Sekunden}; Match ueber mpls+Dauer,
        order/map sind mpls-basiert.
    dvd=True (DVD, keine Playlists): our_durs = {tid: Sekunden}; Match rein
        ueber die Laufzeiten (streng bijektiv), order/map bestehen aus UNSEREN
    Titel-IDs – direkt als Konsens-Stimme im DVD-Modus verwendbar."""
    try:
        ours = _positive_duration_map(our_durs)
        if isinstance(series_name, (list, tuple, set)):
            names = [str(n).strip() for n in series_name if str(n or "").strip()]
        else:
            names = [str(series_name or "").strip()]
        names = [n for n in dict.fromkeys(names) if n]     # dedupe, Reihenfolge halten
        if not ours or len(ours) < 2 or not names:
            return None
        cache = _load_cache()

        listing = _http_json(API_BASE + "data/series", cache, CACHE_TTL_LISTS,
                             timeout)
        if not isinstance(listing, list):
            _save_cache(cache)
            return None
        scored = []
        for entry in listing:
            try:
                if entry.get("type") != "dir":
                    continue
                s = max(score_series_candidate(n, year, entry.get("name", ""))
                        for n in names)
                if s > 0:
                    scored.append((s, entry))
            except Exception:
                continue
        scored.sort(key=lambda t: -t[0])
        matches = []  # qualifizierte, bereits vollstaendige Kandidaten

        for s, entry in scored[:max(1, int(max_candidates))]:
            ser_name = entry.get("name", "")
            ser_url  = entry.get("url", "")
            # TMDB-Id gegenpruefen, falls bekannt (starke Verifikation)
            if tmdb_id:
                meta = _http_json(
                    RAW_BASE + urllib.parse.quote(f"data/series/{ser_name}/metadata.json"),
                    cache, CACHE_TTL_DISC, timeout)
                try:
                    ext = ((meta or {}).get("ExternalIds") or {}).get("Tmdb", "")
                    if ext and str(ext) != str(tmdb_id):
                        continue
                except Exception:
                    pass
            rels = _http_json(ser_url, cache, CACHE_TTL_LISTS, timeout)
            if not isinstance(rels, list):
                continue
            for rel in rels:
                if rel.get("type") != "dir":
                    continue
                files = _http_json(rel.get("url", ""), cache, CACHE_TTL_LISTS,
                                   timeout)
                if not isinstance(files, list):
                    continue
                for f in files:
                    fname = str(f.get("name", ""))
                    if not re.match(r"^disc\d+\.json$", fname):
                        continue
                    dj = _http_json(f.get("download_url") or "", cache,
                                    CACHE_TTL_DISC, timeout)
                    if not isinstance(dj, dict):
                        continue
                    score, nm = (disc_match_score_durs(dj, ours) if dvd
                                 else disc_match_score(dj, ours))
                    if score >= MIN_SCORE and nm >= 2:
                        oaw = (order_and_window_durs(dj, ours) if dvd
                               else order_and_window(dj))
                        if not oaw:
                            continue
                        order, mapping, season, ep_min, ep_max = oaw
                        # Eine DiscDB-Stimme muss exakt dieselbe Titelmenge
                        # abdecken; 80%-Teiltreffer duerfen nur Kandidaten
                        # suchen, nie eine fehlende Position erfinden.
                        if (len(order) != len(ours) or len(set(order)) != len(order)
                                or set(order) != set(ours)
                                or set(mapping) != set(ours)):
                            continue
                        matches.append({
                            "score": score, "n": nm, "order": tuple(order),
                            "map": dict(mapping), "season": season,
                            "ep_min": ep_min, "ep_max": ep_max,
                            "series": ser_name, "release": rel.get("name", ""),
                            "disc": dj.get("Name", fname),
                        })
        _save_cache(cache)
        if not matches:
            return None
        rank = max((row["score"], row["n"]) for row in matches)
        tied = [row for row in matches if (row["score"], row["n"]) == rank]
        # Gleiche mpls-Nummern und (insbesondere bei Anime) gleiche Laufzeiten
        # koennen auf mehreren Discs desselben Releases vorkommen. Wenn diese
        # gleich guten Treffer unterschiedliche Episodenfenster/Zuordnungen
        # behaupten, gibt es ohne ContentHash keinen ehrlichen Gewinner.
        signatures = {
            (row["order"], tuple(sorted(row["map"].items())), row["season"],
             row["ep_min"], row["ep_max"])
            for row in tied
        }
        if len(signatures) != 1:
            return None
        best = tied[0]
        return {
            "order": best["order"], "map": best["map"],
            "season": best["season"], "ep_min": best["ep_min"],
            "ep_max": best["ep_max"], "score": round(best["score"], 3),
            "series": best["series"], "release": best["release"],
            "disc": best["disc"],
        }
    except Exception:
        return None
