#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests fuer core/github_upload.py – der komplette Beitrags-Ablauf (Fork ->
Dateien -> Pull-Request) gegen ein GEFAELSCHTES GitHub-API (kein Netz, kein
echter Token). Prueft u.a.: nur nötige Dateien, overwrite=False schuetzt
vorhandene metadata.json, Fehler brechen sauber ab.

Ausfuehren:  python tests/test_github_upload.py   (oder pytest)
"""
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
import github_upload as gh    # noqa: E402


class FakeApi:
    """Simuliert die GitHub-API. existing = Menge vorhandener Contents-Pfade."""

    def __init__(self, existing=None, fork_ready_after=0, fail_put=None,
                 pr_status=201, login="example-contributor", fork_name=None):
        self.calls = []
        self.existing = set(existing or [])
        self.fork_ready_after = fork_ready_after
        self._fork_gets = 0
        self.fail_put = fail_put            # Pfad, dessen PUT scheitern soll
        self.pr_status = pr_status
        self.login = login
        # echter Fork-Name (GitHub kann ihn abweichend benennen, z. B. 'data-series-')
        self.fork_name = fork_name or ("%s/data" % login)
        self.put_paths = []

    def __call__(self, method, url, token, body=None, timeout=30):
        self.calls.append((method, url))
        if method == "GET" and url.endswith("/user"):
            return 200, {"login": self.login}
        if method == "POST" and url.endswith("/forks"):
            return 202, {"full_name": self.fork_name, "default_branch": "main"}
        if method == "GET" and ("/repos/%s" % self.fork_name) in url and "/contents/" not in url:
            self._fork_gets += 1
            if self._fork_gets > self.fork_ready_after:
                return 200, {"default_branch": "main"}
            return 404, {"message": "Not Found"}
        if method == "GET" and "/contents/" in url:
            path = urllib.parse.unquote(url.split("/contents/")[1].split("?")[0])
            if path in self.existing:
                return 200, {"sha": "sha_" + path}
            return 404, {"message": "Not Found"}
        if method == "PUT" and "/contents/" in url:
            path = urllib.parse.unquote(url.split("/contents/")[1])
            self.put_paths.append(path)
            if self.fail_put and path.endswith(self.fail_put):
                return 422, {"message": "kaputt"}
            return 201, {"content": {}}
        if method == "POST" and url.endswith("/pulls"):
            if self.pr_status == 201:
                return 201, {"html_url": "https://github.com/TheDiscDb/data/pull/999"}
            return self.pr_status, {"message": "schon offen"}
        if method == "GET" and "/pulls?" in url:
            return 200, [{"html_url": "https://github.com/TheDiscDb/data/pull/500"}]
        return 404, {"message": "unhandled " + url}


def _no_sleep(_s):
    pass


FILES = [
    {"path": "data/series/Example Series Beta (2011)/metadata.json",
     "content": "{}", "overwrite": False},
    {"path": (
        "data/series/Example Series Beta (2011)/"
        "season-3-blu-ray/disc01.json"),
     "content": "{}", "overwrite": True},
]


def test_happy_path():
    api = FakeApi()
    res = gh.contribute("tok", FILES, pr_title="Add example", pr_body="x",
                        http=api)
    assert res["ok"], res["errors"]
    assert res["fork"] == "example-contributor/data"
    assert res["pr_url"].endswith("/pull/999")
    # beide Dateien geschrieben
    assert len(res["steps"]) == 2
    assert all(s["status"] == "created" for s in res["steps"])


def test_custom_fork_name():
    # GitHub benennt den Fork abweichend (z. B. 'data-series-') -> echter Name
    # kommt aus der POST-Antwort, nicht geraten.
    api = FakeApi(fork_name="example-contributor/data-series-")
    res = gh.contribute("tok", FILES, http=api)
    assert res["ok"], res["errors"]
    assert res["fork"] == "example-contributor/data-series-"
    assert any("/data-series-/contents/" in u for (_m, u) in api.calls)


def test_metadata_not_overwritten_when_exists():
    api = FakeApi(existing={
        "data/series/Example Series Beta (2011)/metadata.json"})
    res = gh.contribute("tok", FILES, http=api)
    assert res["ok"], res["errors"]
    by = {s["path"].split("/")[-1]: s["status"] for s in res["steps"]}
    assert by["metadata.json"] == "skipped"     # bestehende NICHT überschrieben
    assert by["disc01.json"] == "created"


def test_invalid_token():
    api = FakeApi(login=None)
    res = gh.contribute("tok", FILES, http=api)
    assert not res["ok"] and any("Token" in e for e in res["errors"])


def test_put_failure_aborts_before_pr():
    api = FakeApi(fail_put="disc01.json")
    res = gh.contribute("tok", FILES, http=api)
    assert not res["ok"]
    assert res["pr_url"] is None                 # kein PR nach Schreibfehler
    assert any("disc01.json" in e for e in res["errors"])


def test_no_token():
    res = gh.contribute("", FILES, http=FakeApi())
    assert not res["ok"] and "Kein GitHub-Token" in res["errors"][0]


def test_fork_wait_then_ready():
    api = FakeApi(fork_ready_after=2)            # erst beim 3. GET verfügbar
    fork, branch = gh.ensure_fork("tok", http=api, delay=0, sleep=_no_sleep)
    assert fork == "example-contributor/data" and branch == "main"


def test_existing_pr_returned_on_422():
    api = FakeApi(pr_status=422)
    ok, url = gh.open_pull_request("tok", gh.UPSTREAM,
                                   "example-contributor",
                                   "t", "b", http=api)
    assert ok and url.endswith("/pull/500")


def _run():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    p = f = 0
    for t in tests:
        try:
            t(); print("  PASS ", t.__name__); p += 1
        except Exception as e:
            print("  FAIL ", t.__name__, type(e).__name__, e); f += 1
    print(f"\n{p} bestanden, {f} fehlgeschlagen, {len(tests)} gesamt")
    return f == 0


if __name__ == "__main__":
    sys.exit(0 if _run() else 1)
