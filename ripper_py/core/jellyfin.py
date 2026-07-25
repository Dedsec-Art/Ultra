# core/jellyfin.py
"""
Jellyfin sofort aktualisieren  —  nach dem Rip erscheint die Folge **sofort**
in der Bibliothek, ohne auf den geplanten Scan zu warten.

Zwei Wege (Jellyfin-API):
* **global**   – ``POST /Library/Refresh``            → scannt alle Bibliotheken.
* **gezielt**  – ``POST /Library/Media/Updated``      → meldet nur den geänderten
                 Pfad; deutlich effizienter bei großen Bibliotheken.

Die *Bauer* (URL/Payload/Pfad-Mapping) sind rein und testbar; nur ``trigger``
macht den HTTP-Aufruf (requests, optional). Wirft nie nach außen.

Konfig-Keys (siehe config.py):
  JellyfinEnabled 0|1 · JellyfinUrl · JellyfinApiKey ·
  JellyfinScanMode global|targeted · JellyfinPathMap
"""


# ── URL / Payload (pure) ──────────────────────────────────────────────────────

def normalize_base_url(url):
    """Trimmt eine Text-URL und entfernt End-Slashes. Wirft nie."""
    try:
        if not isinstance(url, str):
            return ""
        u = url.strip()
        while u.endswith("/"):
            u = u[:-1]
        return u
    except Exception:
        return ""


def build_refresh_url(base, api_key):
    """URL fuer den globalen Refresh; Secrets gehoeren nie in die URL."""
    try:
        b = normalize_base_url(base)
        return f"{b}/Library/Refresh"
    except Exception:
        return ""


def build_media_updated_url(base, api_key):
    """URL fuer ``/Library/Media/Updated``; der Key kommt in den Header."""
    try:
        b = normalize_base_url(base)
        return f"{b}/Library/Media/Updated"
    except Exception:
        return ""


def build_media_updated_payload(paths, update_type="Created"):
    """Baut das JSON für ``/Library/Media/Updated``. Pure.

    ``{"Updates": [{"Path": p, "UpdateType": "Created"}, …]}``"""
    items = []
    try:
        if not isinstance(paths, (list, tuple, set, frozenset)):
            return {"Updates": items}
        safe_type = (update_type.strip()
                     if isinstance(update_type, str) and update_type.strip()
                     else "Created")
        for path in paths:
            try:
                if not isinstance(path, str):
                    continue
                value = path.strip()
                if value:
                    items.append({"Path": value, "UpdateType": safe_type})
            except Exception:
                continue
    except Exception:
        pass
    return {"Updates": items}


# ── Pfad-Übersetzung (Windows → Jellyfin-Sicht) ───────────────────────────────

def parse_path_map(text):
    """Liest eine Pfad-Zuordnung ``lokal=>jellyfin`` (mehrere per ``;`` oder
    Zeile). Liefert Liste ``[(von, nach), …]`` – längste Präfixe zuerst. Pure.

    Beispiel:  ``D:\\Bluray=>/media/serien; E:\\Filme=>/media/filme``"""
    pairs = []
    try:
        if not isinstance(text, str):
            return pairs
        for chunk in text.replace("\n", ";").split(";"):
            if "=>" in chunk:
                a, _, b = chunk.partition("=>")
                a, b = a.strip(), b.strip()
                if a and b:
                    pairs.append((a, b))
        pairs.sort(key=lambda item: len(item[0]), reverse=True)
    except Exception:
        return []
    return pairs


def map_local_path(path, path_map):
    """Übersetzt einen lokalen Pfad in die Jellyfin-Sicht anhand des
    Präfix-Mappings und normalisiert Backslashes zu Slashes. Ohne Treffer wird
    der Pfad (nur slash-normalisiert) zurückgegeben. Pure.

    path_map : Liste ``[(von, nach), …]`` (aus ``parse_path_map``) oder Text."""
    try:
        if not isinstance(path, str):
            return ""
        mappings = (parse_path_map(path_map) if isinstance(path_map, str)
                    else path_map if isinstance(path_map, (list, tuple))
                    else [])
        value = path
        for pair in mappings:
            if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                    or not all(isinstance(item, str) for item in pair)):
                continue
            src, dst = pair
            if value.lower().startswith(src.lower()):
                rest = value[len(src):].replace("\\", "/")
                dst = dst.rstrip("/")
                if rest and not rest.startswith("/"):
                    rest = "/" + rest
                return dst + rest
        return value.replace("\\", "/")
    except Exception:
        return ""


# ── Dünner HTTP-Aufruf ────────────────────────────────────────────────────────

def trigger(base, api_key, *, paths=None, mode="global", path_map="",
            timeout=15):
    """Stößt den Jellyfin-Scan an. Liefert (ok, msg). Wirft nie.

    mode='targeted' + paths → gezielter ``/Library/Media/Updated``-Aufruf
    (lokale Pfade werden via ``path_map`` in die Jellyfin-Sicht übersetzt).
    Sonst globaler ``/Library/Refresh``."""
    try:
        base = normalize_base_url(base)
        if not base:
            return False, "Keine Jellyfin-URL konfiguriert"
    except Exception:
        return False, "Keine Jellyfin-URL konfiguriert"
    try:
        import requests
    except Exception:
        return False, "Python-Paket 'requests' fehlt (pip install requests)"

    try:
        key = api_key.strip() if isinstance(api_key, str) else ""
        headers = {"X-Emby-Token": key} if key else {}
        if mode == "targeted" and paths:
            mapped = [map_local_path(p, path_map) for p in paths]
            url = build_media_updated_url(base, api_key)
            payload = build_media_updated_payload(mapped)
            r = requests.post(url, json=payload, headers=headers,
                              timeout=timeout, allow_redirects=False)
        else:
            url = build_refresh_url(base, api_key)
            r = requests.post(url, headers=headers, timeout=timeout,
                              allow_redirects=False)
    except Exception:
        # requests-Fehler enthalten oft die komplette Request-URL. Selbst bei
        # fremden Proxies/Adapters niemals deren Text in Log oder GUI spiegeln.
        return False, "Jellyfin-Anfrage fehlgeschlagen"

    try:
        status = int(getattr(r, "status_code", 0))
    except Exception:
        return False, "Jellyfin-Antwort ohne gueltigen HTTP-Status"
    if 200 <= status < 300:
        return True, f"Jellyfin benachrichtigt (HTTP {status})"
    if 300 <= status < 400:
        return False, f"Jellyfin-Redirect blockiert (HTTP {status})"
    return False, f"Jellyfin antwortete HTTP {status}"


def refresh_after_rip(cfg, final_path):
    """Komfort-Wrapper: liest die Jellyfin-Konfig und stößt (falls aktiviert)
    den passenden Scan für die gerade fertige Datei an. Liefert (ok, msg) oder
    (None, 'deaktiviert'). Wirft nie. Ideal direkt in ``_on_rip_done`` aufrufbar."""
    try:
        if str(cfg.get("JellyfinEnabled", "0")).strip() not in ("1", "true", "True"):
            return None, "deaktiviert"
        base = cfg.get("JellyfinUrl", "")
        key = cfg.get("JellyfinApiKey", "")
        mode = (cfg.get("JellyfinScanMode", "global") or "global").strip()
        pmap = cfg.get("JellyfinPathMap", "")
        paths = [str(final_path)] if final_path else None
        return trigger(base, key, paths=paths, mode=mode, path_map=pmap)
    except Exception:
        return False, "Jellyfin-Aktualisierung fehlgeschlagen"
