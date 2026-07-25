# core/tmdb.py  –  TMDB API Integration (curl.exe wie in PS1, umgeht Bitdefender)
import subprocess
import json
import re
import threading
from pathlib import Path
from urllib.parse import urlencode


def _curl_get(url: str, timeout: int = 20,
              auth_token: str = "") -> dict | None:
    """
    HTTP GET via curl.exe (Windows 10+).
    Umgeht Bitdefender SSL-Scanning (der .NET HttpClient abfängt).
    """
    import os
    curl_exe = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32", "curl.exe")
    if not Path(curl_exe).exists():
        curl_exe = "curl"

    try:
        if "\r" in auth_token or "\n" in auth_token:
            return None
        cmd = [curl_exe, "-sS", "--fail", "--max-time", str(timeout),
               "-H", "Accept: application/json", "-A", "Mozilla/5.0"]
        if auth_token:
            cmd.extend(["-H", f"Authorization: Bearer {auth_token}"])
        cmd.append(url)
        r = subprocess.run(
            cmd,
            capture_output=True, text=True,
            encoding="utf-8", errors="replace",   # TMDB liefert UTF-8 -> sonst kaputte Umlaute (fÃ¼r)
            timeout=timeout + 5,
            creationflags=0x08000000   # CREATE_NO_WINDOW
        )
        if r.returncode != 0 or not r.stdout.strip():
            return None
        return json.loads(r.stdout)
    except Exception:
        return None


BASE_URL = "https://api.themoviedb.org/3"
IMG_BASE = "https://image.tmdb.org/t/p/w500"


def _split_api_credential(value: str) -> tuple[str, str]:
    """Liefert (Bearer-Token, alter v3-API-Key), ohne Geheimnisse zu raten.

    TMDBs API Read Access Token ist ein langer JWT und gehoert in den
    Authorization-Header. Der weiterhin unterstuetzte v3-Key muss laut TMDB
    dagegen als ``api_key``-Parameter gesendet werden.
    """
    try:
        raw = str(value or "").strip()
        if not raw or "\r" in raw or "\n" in raw:
            return "", ""
        if raw.lower().startswith("bearer "):
            raw = raw[7:].strip()
            return (raw, "") if raw else ("", "")
        if raw.startswith("eyJ") or (raw.count(".") == 2 and len(raw) > 64):
            return raw, ""
        return "", raw
    except Exception:
        return "", ""


def _tmdb_get(path: str, api_key: str, **params) -> dict | None:
    """Baut einen TMDB-GET sicher; Access Tokens landen nie in der URL."""
    try:
        token, legacy_key = _split_api_credential(api_key)
        if not token and not legacy_key:
            return None
        query = {k: v for k, v in params.items() if v not in (None, "")}
        if legacy_key:
            query["api_key"] = legacy_key
        url = BASE_URL.rstrip("/") + "/" + str(path).lstrip("/")
        if query:
            url += "?" + urlencode(query)
        if token:
            return _curl_get(url, auth_token=token)
        return _curl_get(url)
    except Exception:
        return None


def search_movie(api_key: str, name: str, year: str = "") -> dict | None:
    """Sucht Film auf TMDB. Gibt erstes Ergebnis zurück oder None."""
    if year:
        res = _tmdb_get("search/movie", api_key, query=name,
                        language="de-DE", year=year)
        if res and res.get("results"):
            return res["results"][0]
    res = _tmdb_get("search/movie", api_key, query=name, language="de-DE")
    if res and res.get("results"):
        return res["results"][0]
    return None


def get_movie_details(api_key: str, movie_id: int) -> dict | None:
    """Holt detaillierte Film-Infos inkl. Credits."""
    return _tmdb_get(f"movie/{movie_id}", api_key, language="de-DE",
                     append_to_response="credits")


def search_tv(api_key: str, name: str, year: str = "") -> dict | None:
    """Sucht Serie auf TMDB. Gibt erstes Ergebnis zurück oder None."""
    results = search_tv_results(api_key, name, year)
    return results[0] if results else None


def search_tv_results(api_key: str, name: str, year: str = "",
                      limit: int = 8) -> list[dict]:
    """Sucht Serie auf TMDB. Gibt Liste von Treffern zurück (für Picker)."""
    results = []
    if year:
        res = _tmdb_get("search/tv", api_key, query=name, language="de-DE",
                        first_air_date_year=year)
        if res and res.get("results"):
            results = res["results"][:limit]
    if not results:
        res = _tmdb_get("search/tv", api_key, query=name, language="de-DE")
        if res and res.get("results"):
            results = res["results"][:limit]
    return results


def get_season_details(api_key: str, tv_id: int, season: int) -> dict | None:
    """Holt Staffel-Details mit Episodenliste."""
    return _tmdb_get(f"tv/{tv_id}/season/{season}", api_key,
                     language="de-DE")


def get_tv_details(api_key: str, tv_id: int) -> dict | None:
    """Holt Serie-Details inkl. Credits."""
    return _tmdb_get(f"tv/{tv_id}", api_key, language="de-DE",
                     append_to_response="credits")


# ── DVD-Reihenfolge (TMDB Episode-Groups) ─────────────────────────────────────
# Serien-Discs sind oft in "DVD-Order" produziert, die von der Sendereihenfolge
# (aired order) abweicht. TMDB bietet dafuer "episode groups": eine Gruppe vom
# Typ 3 = DVD enthaelt die Episoden in DVD-Reihenfolge, aufgeteilt in Volumes.

# TMDB episode_group "type"-Codes: 1=Original air date, 2=Absolute, 3=DVD,
# 4=Digital, 5=Story arc, 6=Production, 7=TV.
DVD_GROUP_TYPE = 3


def get_episode_groups(api_key: str, tv_id: int) -> list[dict]:
    """Listet alle Episode-Groups einer Serie (Metadaten, ohne Episoden)."""
    res = _tmdb_get(f"tv/{tv_id}/episode_groups", api_key)
    return (res or {}).get("results", []) if res else []


def get_episode_group(api_key: str, group_id: str) -> dict | None:
    """Holt eine einzelne Episode-Group inkl. ihrer geordneten Episoden."""
    return _tmdb_get(f"tv/episode_group/{group_id}", api_key,
                     language="de-DE")


def flatten_episode_group(detail: dict | None) -> list[dict]:
    """Macht aus einer Episode-Group-Antwort eine flache, geordnete Liste:
    [{seq, name, runtime_secs, season, episode}, ...] in Gruppen-Reihenfolge
    (group.order) und innerhalb jeder Gruppe nach episode.order. Reine Funktion,
    gut testbar. Gibt [] bei leerer/fehlender Antwort. Laufzeit kann None sein,
    da die Group-Antwort nicht immer 'runtime' liefert."""
    if not detail or not detail.get("groups"):
        return []
    out = []
    seq = 0
    for grp in sorted(detail["groups"], key=lambda g: g.get("order", 0)):
        for ep in sorted(grp.get("episodes", []), key=lambda e: e.get("order", 0)):
            seq += 1
            rt = ep.get("runtime")
            out.append({
                "seq":          seq,
                "name":         ep.get("name") or f"Episode {seq}",
                "runtime_secs": int(rt) * 60 if rt else None,
                "season":       ep.get("season_number"),
                "episode":      ep.get("episode_number"),
            })
    return out


def fetch_dvd_order(api_key: str, tv_id: int) -> list[dict] | None:
    """Sucht eine DVD-Reihenfolge (Episode-Group Typ 3) und gibt sie als flache,
    geordnete Liste zurueck (siehe flatten_episode_group) oder None, wenn die Serie
    keine DVD-Group hat. Bei mehreren DVD-Groups wird die mit den meisten Episoden
    genommen."""
    groups = get_episode_groups(api_key, tv_id)
    if not groups:
        return None
    dvd = [g for g in groups if g.get("type") == DVD_GROUP_TYPE]
    if not dvd:
        return None
    dvd.sort(key=lambda g: g.get("episode_count", 0), reverse=True)
    detail = get_episode_group(api_key, dvd[0].get("id", ""))
    flat = flatten_episode_group(detail)
    return flat or None


def download_poster(poster_path: str, save_to: Path) -> bool:
    """Lädt Poster-Bild herunter."""
    if not poster_path:
        return False
    import os
    curl_exe = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32", "curl.exe")
    if not Path(curl_exe).exists():
        curl_exe = "curl"
    url = IMG_BASE + poster_path
    try:
        r = subprocess.run(
            [curl_exe, "-sS", "--fail", "--max-time", "30",
             "-o", str(save_to), url],
            capture_output=True, timeout=35,
            creationflags=0x08000000
        )
        return r.returncode == 0 and save_to.exists() and save_to.stat().st_size > 0
    except Exception:
        return False


class TmdbFetcher:
    """
    Asynchroner TMDB-Abruf mit Callback.
    Nutzt Threading statt Runspaces (Python-Äquivalent).
    """
    def __init__(self, api_key: str):
        self.api_key = api_key
        self._thread: threading.Thread | None = None
        self._cancel = False

    def fetch_movie_async(self, name: str, year: str,
                          on_success, on_error):
        """Sucht Film asynchron; Callbacks laufen im Worker-Thread.

        GUI-Aufrufer müssen sie selbst in ihren UI-Dispatcher einreihen.
        """
        self._cancel = False
        def _run():
            try:
                result = search_movie(self.api_key, name, year)
                if self._cancel:
                    return
                if result:
                    details = get_movie_details(self.api_key, result["id"])
                    on_success(result, details)
                else:
                    on_error(f"Film nicht gefunden: '{name}'")
            except Exception as e:
                if not self._cancel:
                    on_error(str(e))
        self._thread = threading.Thread(target=_run, daemon=True)
        self._thread.start()

    def fetch_series_results_async(self, name: str, year: str, on_results, on_error):
        """Sucht Serie asynchron, gibt Liste von Treffern zurück (für Picker)."""
        self._cancel = False
        def _run():
            try:
                results = search_tv_results(self.api_key, name, year)
                if self._cancel:
                    return
                if not results:
                    on_error(f"Serie nicht gefunden: '{name}'")
                    return
                on_results(results)
            except Exception as e:
                if not self._cancel:
                    on_error(str(e))
        self._thread = threading.Thread(target=_run, daemon=True)
        self._thread.start()

    def fetch_series_episodes_async(self, tv_result: dict, season: int,
                                    on_success, on_error):
        """Lädt Staffel-Details + Episodentitel für einen bekannten TMDB-Treffer."""
        self._cancel = False
        def _run():
            try:
                tv_id       = tv_result["id"]
                season_data = get_season_details(self.api_key, tv_id, season)
                tv_details  = get_tv_details(self.api_key, tv_id)
                if self._cancel:
                    return
                eps      = {}
                runtimes = {}
                if season_data and season_data.get("episodes"):
                    for ep in season_data["episodes"]:
                        n = int(ep.get("episode_number", 0))
                        if n > 0:
                            eps[n] = ep.get("name", f"Episode {n}")
                            rt = ep.get("runtime")
                            if rt:
                                runtimes[n] = int(rt) * 60
                on_success(tv_result, tv_details, season_data, eps, runtimes)
            except Exception as e:
                if not self._cancel:
                    on_error(str(e))
        self._thread = threading.Thread(target=_run, daemon=True)
        self._thread.start()

    def fetch_series_async(self, name: str, year: str, season: int,
                           on_success, on_error):
        """Sucht Serie + Staffel asynchron (Kompatibilität: nimmt ersten Treffer)."""
        self._cancel = False
        def _run():
            try:
                result = search_tv(self.api_key, name, year)
                if self._cancel:
                    return
                if not result:
                    on_error(f"Serie nicht gefunden: '{name}'")
                    return
                tv_id       = result["id"]
                season_data = get_season_details(self.api_key, tv_id, season)
                tv_details  = get_tv_details(self.api_key, tv_id)
                if self._cancel:
                    return
                eps = {}
                runtimes = {}
                if season_data and season_data.get("episodes"):
                    for ep in season_data["episodes"]:
                        n = int(ep.get("episode_number", 0))
                        if n > 0:
                            eps[n] = ep.get("name", f"Episode {n}")
                            rt = ep.get("runtime")
                            if rt:
                                runtimes[n] = int(rt) * 60
                on_success(result, tv_details, season_data, eps, runtimes)
            except Exception as e:
                if not self._cancel:
                    on_error(str(e))
        self._thread = threading.Thread(target=_run, daemon=True)
        self._thread.start()

    def fetch_dvd_order_async(self, tv_id: int, on_success, on_error):
        """Holt die DVD-Reihenfolge (Episode-Group Typ 3) asynchron. on_success
        bekommt die flache Liste (oder None, wenn keine DVD-Group existiert)."""
        self._cancel = False
        def _run():
            try:
                order = fetch_dvd_order(self.api_key, tv_id)
                if self._cancel:
                    return
                on_success(order)
            except Exception as e:
                if not self._cancel:
                    on_error(str(e))
        threading.Thread(target=_run, daemon=True).start()

    def cancel(self):
        self._cancel = True


def extract_credits(details: dict | None) -> dict:
    """Extrahiert Regisseur + Schauspieler aus TMDB Details."""
    if not details:
        return {"director": "", "cast": []}
    credits = details.get("credits", {})
    crew    = credits.get("crew", [])
    cast    = credits.get("cast", [])
    director = next((p["name"] for p in crew if p.get("job") == "Director"), "")
    actors   = [p["name"] for p in cast[:5]]   # Top-5 Schauspieler
    return {"director": director, "cast": actors}


def build_metadata_dict(tmdb_result: dict, tmdb_details: dict | None,
                        mode: str = "Film") -> dict:
    """Erstellt ein einheitliches Metadaten-Dict aus TMDB-Antworten."""
    meta = {
        "title": "", "year": "", "genre": "", "overview": "",
        "director": "", "cast": [], "rating": "", "poster_path": "",
        "tmdb_id": "", "original_title": "", "tagline": "", "runtime": "",
        "studio": "", "country": "", "status": "",
    }
    if not tmdb_result:
        return meta

    def _details_extras(details):
        """Zusätzliche, möglichst vollständige TMDB-Detailfelder einsammeln."""
        genres = details.get("genres", [])
        meta["genre"] = ", ".join(g.get("name", "") for g in genres if g.get("name"))
        credits = extract_credits(details)
        meta["director"] = credits["director"]
        meta["cast"]     = credits["cast"]
        meta["tagline"]  = details.get("tagline", "") or ""
        rt = details.get("runtime") or details.get("episode_run_time") or ""
        if isinstance(rt, list):
            rt = rt[0] if rt else ""
        meta["runtime"]  = (f"{rt} min" if rt else "")
        meta["studio"]   = ", ".join(
            c.get("name", "") for c in details.get("production_companies", [])[:3] if c.get("name"))
        meta["country"]  = ", ".join(
            c.get("name", "") for c in details.get("production_countries", [])[:3] if c.get("name"))
        meta["status"]   = details.get("status", "") or ""

    if mode == "Film":
        meta["title"]       = tmdb_result.get("title", "")
        _ot                 = tmdb_result.get("original_title", "")
        meta["original_title"] = _ot if _ot and _ot != meta["title"] else ""
        release             = tmdb_result.get("release_date", "")
        meta["year"]        = release[:4] if len(release) >= 4 else ""
        meta["overview"]    = tmdb_result.get("overview", "")
        meta["rating"]      = str(tmdb_result.get("vote_average", ""))
        meta["poster_path"] = tmdb_result.get("poster_path", "")
        meta["tmdb_id"]     = str(tmdb_result.get("id", ""))
        if tmdb_details:
            _details_extras(tmdb_details)
    else:  # Serie
        meta["title"]       = tmdb_result.get("name", "")
        _ot                 = tmdb_result.get("original_name", "")
        meta["original_title"] = _ot if _ot and _ot != meta["title"] else ""
        fad                 = tmdb_result.get("first_air_date", "")
        meta["year"]        = fad[:4] if len(fad) >= 4 else ""
        meta["overview"]    = tmdb_result.get("overview", "")
        meta["rating"]      = str(tmdb_result.get("vote_average", ""))
        meta["poster_path"] = tmdb_result.get("poster_path", "")
        meta["tmdb_id"]     = str(tmdb_result.get("id", ""))
        if tmdb_details:
            _details_extras(tmdb_details)
    return meta
