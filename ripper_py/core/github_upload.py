# core/github_upload.py
"""
Direkter TheDiscDb-Beitrag über die GitHub-API mit dem GitHub-Token des Nutzers.

Ablauf von ``contribute()``:
  1. Token prüfen -> Login des Nutzers holen.
  2. Fork von ``TheDiscDb/data`` sicherstellen (anlegen + auf Verfügbarkeit warten).
  3. NUR die nötigen Dateien in den Fork schreiben (Contents-API):
       - metadata.json / release.json: nur ANLEGEN, wenn noch nicht vorhanden
         (bestehende, evtl. reichere Daten NIE überschreiben).
       - discNN.json: anlegen oder aktualisieren.
  4. Pull-Request vom Fork gegen ``TheDiscDb/data:main`` öffnen.

WICHTIG (Datenschutz): Die Commits werden über die Contents-API OHNE explizite
Autor-/Committer-Angabe erstellt -> GitHub nutzt die Konto-Standard-Identität und
respektiert die Einstellung „Keep my email addresses private" (dann noreply-Adresse).

Alle Netzaufrufe sind defensiv gekapselt; ``_http`` ist injizierbar (Tests ohne
Netz/Token). Nichts wirft nach außen – Fehler kommen als strukturiertes Ergebnis.
"""
import json
import time
import base64
import urllib.request
import urllib.error

UPSTREAM = "TheDiscDb/data"
API = "https://api.github.com"
_UA = "Ultra/2.0"


def _http(method, url, token, body=None, timeout=30):
    """Ein GitHub-API-Aufruf. -> (status_code, dict|None). Wirft nie."""
    try:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", "Bearer %s" % token)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("User-Agent", _UA)
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", errors="replace")
            return r.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as e:
        try:
            raw = e.read().decode("utf-8", errors="replace")
            return e.code, (json.loads(raw) if raw.strip() else {})
        except Exception:
            return e.code, None
    except Exception:
        return 0, None


def get_login(token, http=_http):
    """GitHub-Login des Token-Besitzers. -> login|None."""
    st, js = http("GET", "%s/user" % API, token)
    if st == 200 and isinstance(js, dict):
        return js.get("login")
    return None


def find_existing_fork(token, upstream=UPSTREAM, http=_http):
    """Sucht in den Repos des Nutzers einen vorhandenen Fork von ``upstream``
    (unabhängig vom Namen – GitHub kann ihn z. B. 'data-series-' nennen).
    Die Repo-Liste führt ``source``/``parent`` oft NICHT; darum wird jeder als
    Fork markierte Eintrag per Detail-Abruf gegen ``upstream`` geprüft.
    -> (full_name, default_branch) oder (None, None)."""
    forks = []
    for page in (1, 2, 3):
        st, js = http("GET",
                      "%s/user/repos?per_page=100&type=owner&page=%d" % (API, page),
                      token)
        if st != 200 or not isinstance(js, list) or not js:
            break
        for r in js:
            try:
                if not r.get("fork"):
                    continue
                src = (r.get("source") or {}).get("full_name", "")
                par = (r.get("parent") or {}).get("full_name", "")
                if src == upstream or par == upstream:
                    return r.get("full_name"), r.get("default_branch", "main")
                forks.append(r.get("full_name"))     # später per Detail prüfen
            except Exception:
                continue
        if len(js) < 100:
            break
    # Detail-Abruf: source/parent stehen nur im vollen Repo-Objekt.
    for fn in forks[:20]:
        st, r = http("GET", "%s/repos/%s" % (API, fn), token)
        if st == 200 and isinstance(r, dict):
            src = (r.get("source") or {}).get("full_name", "")
            par = (r.get("parent") or {}).get("full_name", "")
            if src == upstream or par == upstream:
                return fn, r.get("default_branch", "main")
    return None, None


def ensure_fork(token, upstream=UPSTREAM, http=_http, waits=12, delay=2.0,
                sleep=time.sleep):
    """Stellt sicher, dass der Nutzer einen Fork von ``upstream`` hat.
    Nimmt den ECHTEN Fork-Namen aus der GitHub-Antwort (nicht geraten) und
    wartet, bis er abrufbar ist. -> (fork_full_name, default_branch) oder
    (None, None)."""
    login = get_login(token, http=http)
    if not login:
        return None, None
    # Fork anstoßen; die Antwort enthält den ECHTEN full_name des (evtl. schon
    # vorhandenen) Forks – egal wie er heißt.
    st, js = http("POST", "%s/repos/%s/forks" % (API, upstream), token)
    fork = branch = None
    if isinstance(js, dict) and js.get("full_name"):
        fork = js["full_name"]
        branch = js.get("default_branch", "main")
    if not fork:
        # Fallback: unter den eigenen Repos den Fork von upstream finden.
        fork, branch = find_existing_fork(token, upstream, http=http)
    if not fork:
        return None, None
    # Kurz warten, bis der Fork wirklich abrufbar ist (frisch erstellt kann
    # er ein paar Sekunden brauchen). Ist er schon da, bricht die Schleife sofort.
    for _ in range(max(1, int(waits))):
        st, j = http("GET", "%s/repos/%s" % (API, fork), token)
        if st == 200 and isinstance(j, dict) and not j.get("message"):
            return fork, j.get("default_branch", branch or "main")
        sleep(delay)
    return fork, branch or "main"


def get_file_sha(token, repo, path, branch, http=_http):
    """SHA einer vorhandenen Datei (für Updates) oder None, wenn sie fehlt."""
    url = "%s/repos/%s/contents/%s?ref=%s" % (API, repo, _q(path), branch)
    st, js = http("GET", url, token)
    if st == 200 and isinstance(js, dict):
        return js.get("sha")
    return None


def put_file(token, repo, path, content, message, branch,
             overwrite=True, http=_http):
    """Datei anlegen/aktualisieren (Contents-API). -> (status, note).
    content: str (Text, UTF-8) ODER bytes (Binär, z. B. cover.jpg).
    overwrite=False: existiert die Datei bereits, wird sie NICHT verändert."""
    sha = get_file_sha(token, repo, path, branch, http=http)
    if sha and not overwrite:
        return "skipped", "existiert bereits – nicht überschrieben"
    raw = content if isinstance(content, (bytes, bytearray)) \
        else str(content).encode("utf-8")
    body = {
        "message": message,
        "content": base64.b64encode(raw).decode("ascii"),
        "branch": branch,
    }
    if sha:
        body["sha"] = sha
    st, js = http("PUT", "%s/repos/%s/contents/%s" % (API, repo, _q(path)),
                  token, body)
    if st in (200, 201):
        return ("updated" if sha else "created"), "ok"
    msg = (js or {}).get("message", "HTTP %s" % st) if isinstance(js, dict) else "HTTP %s" % st
    return "failed", msg


def open_pull_request(token, upstream, head_login, title, body,
                      base="main", head_branch="main", http=_http):
    """PR vom Fork (head_login:head_branch) gegen upstream:base. -> (ok, url|msg).
    Existiert bereits ein offener PR mit gleichem head, wird dessen URL geliefert."""
    payload = {"title": title, "body": body,
               "head": "%s:%s" % (head_login, head_branch), "base": base}
    st, js = http("POST", "%s/repos/%s/pulls" % (API, upstream), token, payload)
    if st == 201 and isinstance(js, dict):
        return True, js.get("html_url", "")
    # 422 = evtl. schon ein PR offen -> vorhandenen suchen
    if st == 422:
        url = ("%s/repos/%s/pulls?head=%s:%s&state=open"
               % (API, upstream, head_login, head_branch))
        st2, js2 = http("GET", url, token)
        if st2 == 200 and isinstance(js2, list) and js2:
            return True, js2[0].get("html_url", "")
    msg = (js or {}).get("message", "HTTP %s" % st) if isinstance(js, dict) else "HTTP %s" % st
    return False, msg


def contribute(token, files, *, upstream=UPSTREAM, pr_title="", pr_body="",
               http=_http, open_pr=True):
    """Kompletter Beitrag: Fork -> Dateien schreiben -> PR öffnen. Wirft nie.

    files: Liste von {"path": str, "content": str, "overwrite": bool}.
    -> {ok, fork, branch, pr_url, steps:[...], errors:[...]}"""
    res = {"ok": False, "fork": None, "branch": None, "pr_url": None,
           "steps": [], "errors": []}
    if not str(token or "").strip():
        res["errors"].append("Kein GitHub-Token hinterlegt.")
        return res
    if not files:
        res["errors"].append("Keine Dateien zum Hochladen.")
        return res

    login = get_login(token, http=http)
    if not login:
        res["errors"].append("Token ungültig oder ohne Berechtigung (kein Login).")
        return res
    fork, branch = ensure_fork(token, upstream, http=http)
    if not fork:
        res["errors"].append("Fork konnte nicht angelegt/gefunden werden.")
        return res
    res["fork"], res["branch"] = fork, branch

    wrote_any = False
    for f in files:
        path = str(f.get("path", "")).strip()
        if not path:
            continue
        content = f.get("content", "")
        status, note = put_file(
            token, fork, path, content,
            "Add %s" % path.split("/")[-1], branch,
            overwrite=bool(f.get("overwrite", True)), http=http)
        res["steps"].append({"path": path, "status": status, "note": note})
        if status == "failed":
            res["errors"].append("%s: %s" % (path, note))
        elif status in ("created", "updated"):
            wrote_any = True

    if res["errors"]:
        return res
    if not wrote_any:
        res["errors"].append("Nichts geschrieben (alle Dateien schon vorhanden?).")
        return res
    if open_pr:
        ok, url = open_pull_request(
            token, upstream, login,
            pr_title or "Add disc mapping", pr_body or "", base="main",
            head_branch=branch or "main", http=http)
        if ok:
            res["pr_url"] = url
        else:
            res["errors"].append("Pull-Request: %s" % url)
            return res
    res["ok"] = True
    return res


def _q(path):
    """Pfad für die Contents-API url-encoden, aber Schrägstriche behalten."""
    import urllib.parse
    return urllib.parse.quote(str(path), safe="/")
