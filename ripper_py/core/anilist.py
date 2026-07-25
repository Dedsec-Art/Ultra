# core/anilist.py  –  AniList GraphQL + Jikan (MAL) Episodentitel
import json
import os
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import quote

ANILIST_URL = "https://graphql.anilist.co"
JIKAN_URL   = "https://api.jikan.moe/v4"

# AniList-Suche inkl. MAL-ID (idMal) für Jikan-Abruf
_QUERY_SEARCH = """
query ($search: String, $page: Int) {
  Page(page: $page, perPage: 8) {
    media(search: $search, type: ANIME, sort: SEARCH_MATCH) {
      id
      idMal
      title { romaji english native }
      startDate { year }
      episodes
      duration
      format
      status
      description(asHtml: false)
      coverImage { medium }
    }
  }
}
"""


def _curl_path() -> str:
    p = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
    return str(p) if p.exists() else "curl"


def _post(payload: dict, timeout: int = 15) -> dict:
    """HTTP POST als JSON (AniList GraphQL)."""
    body = json.dumps(payload, ensure_ascii=False)
    r = subprocess.run(
        [_curl_path(), "-s", "--max-time", str(timeout),
         "-X", "POST",
         "-H", "Content-Type: application/json",
         "-H", "Accept: application/json",
         "-d", body,
         ANILIST_URL],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout + 5, creationflags=0x08000000,
    )
    if r.returncode != 0:
        raise RuntimeError("curl Fehler: " + (r.stderr or "unbekannt"))
    return json.loads(r.stdout)


def _get(url: str, timeout: int = 12) -> dict:
    """HTTP GET (Jikan REST)."""
    r = subprocess.run(
        [_curl_path(), "-s", "--max-time", str(timeout),
         "-H", "Accept: application/json",
         url],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout + 5, creationflags=0x08000000,
    )
    if r.returncode != 0:
        raise RuntimeError("curl Fehler: " + (r.stderr or ""))
    return json.loads(r.stdout)


# ── AniList-Suche ─────────────────────────────────────────────────────────────

def search_anime(name: str, page: int = 1) -> list[dict]:
    """
    Sucht Anime auf AniList.
    Jedes Ergebnis enthält: id, id_mal, title_romaji/english/native,
    year, episodes, format, status, description, cover
    """
    try:
        data = _post({"query": _QUERY_SEARCH, "variables": {"search": name, "page": page}})
        raw  = data.get("data", {}).get("Page", {}).get("media", [])
    except Exception:
        raw = []
    results = []
    for m in raw:
        t  = m.get("title", {})
        sd = m.get("startDate", {}) or {}
        results.append({
            "id":            m.get("id"),
            "id_mal":        m.get("idMal"),        # ← für Jikan
            "title_romaji":  t.get("romaji")  or "",
            "title_english": t.get("english") or "",
            "title_native":  t.get("native")  or "",
            "year":          str(sd.get("year") or ""),
            "episodes":      m.get("episodes"),
            "duration":      m.get("duration"),     # Minuten pro Folge (für Extras-Filter)
            "format":        m.get("format", ""),
            "status":        m.get("status", ""),
            "description":   (m.get("description") or "")[:300],
            "cover":         (m.get("coverImage") or {}).get("medium", ""),
        })
    # Fallback: AniList ist bei Tippfehlern streng (z.B. "Toyko" statt "Tokyo").
    # Jikan/MAL ist deutlich unschaerfer und findet den Anime trotzdem.
    if not results:
        try:
            results = search_anime_jikan(name)
        except Exception:
            results = []
    return results


def search_anime_jikan(name: str, limit: int = 8) -> list[dict]:
    """
    Sucht Anime auf MyAnimeList via Jikan (REST, sehr tippfehler-tolerant).
    Liefert dasselbe Dict-Format wie search_anime (id_mal wird für Episodentitel
    genutzt). Dient als Fallback, wenn AniList nichts findet.
    """
    url  = f"{JIKAN_URL}/anime?q={quote(name)}&limit={limit}"
    data = _get(url)
    results = []
    for a in (data.get("data") or []):
        prop_from = ((a.get("aired") or {}).get("prop") or {}).get("from") or {}
        results.append({
            "id":            a.get("mal_id"),
            "id_mal":        a.get("mal_id"),
            "title_romaji":  a.get("title")          or "",
            "title_english": a.get("title_english")  or "",
            "title_native":  a.get("title_japanese") or "",
            "year":          str(a.get("year") or prop_from.get("year") or ""),
            "episodes":      a.get("episodes"),
            "format":        a.get("type", ""),
            "status":        a.get("status", ""),
            "description":   (a.get("synopsis") or "")[:300],
            "cover":         ((a.get("images") or {}).get("jpg") or {}).get("image_url", ""),
        })
    return results


def search_anime_async(name: str, on_success, on_error):
    """Asynchrone AniList-Suche."""
    def _run():
        try:
            on_success(search_anime(name))
        except Exception as e:
            on_error(str(e))
    threading.Thread(target=_run, daemon=True).start()


# ── Jikan (MAL) Episodentitel ─────────────────────────────────────────────────

def fetch_episode_titles(mal_id: int,
                         total_eps: int | None = None,
                         on_progress=None) -> dict[int, str]:
    """
    Holt alle Episodentitel von Jikan (MyAnimeList).
    Gibt {episode_nr: titel} zurück (1-basiert).
    on_progress(loaded, total) wird pro Seite aufgerufen.
    Jikan-Rate-Limit: max. 3 req/s → 400 ms Pause zwischen Seiten.
    """
    if not mal_id:
        return {}

    titles: dict[int, str] = {}
    page = 1

    while True:
        url  = f"{JIKAN_URL}/anime/{mal_id}/episodes?page={page}"
        data = _get(url)

        episodes = data.get("data") or []
        if not episodes:
            break

        for ep in episodes:
            nr = ep.get("mal_id")                         # Episodennummer
            t  = (ep.get("title")
                  or ep.get("title_romanji")
                  or ep.get("title_japanese")
                  or f"Episode {nr}")
            if nr:
                titles[int(nr)] = t

        if on_progress:
            on_progress(len(titles), total_eps or len(titles))

        pagination = data.get("pagination") or {}
        if not pagination.get("has_next_page", False):
            break

        page += 1
        if page > 25:          # Sicherheits-Limit (625 Episoden)
            break
        time.sleep(0.4)        # Jikan-Rate-Limit einhalten

    return titles


def fetch_episode_titles_async(mal_id: int, total_eps: int | None,
                                on_success, on_error, on_progress=None):
    """Asynchroner Episodentitel-Abruf."""
    def _run():
        try:
            titles = fetch_episode_titles(mal_id, total_eps, on_progress)
            on_success(titles)
        except Exception as e:
            on_error(str(e))
    threading.Thread(target=_run, daemon=True).start()


# ── Hilfsfunktionen ───────────────────────────────────────────────────────────

def best_title(entry: dict) -> str:
    """Englisch → Romaji → Native."""
    return (entry.get("title_english")
            or entry.get("title_romaji")
            or entry.get("title_native")
            or "")
