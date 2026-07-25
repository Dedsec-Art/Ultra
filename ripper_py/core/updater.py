# core/updater.py  –  GitHub Update-Checker
import json
import subprocess
import threading
from pathlib import Path
from urllib.parse import urlsplit

APP_VERSION = "2.0.0"
# Das Repository bleibt bis zur manuellen Veröffentlichung privat. In dieser
# Phase liefert GitHub ohne Zugangsdaten nur 404; der Checker bleibt dabei
# fail-closed. Nach der Veröffentlichung ist derselbe Endpunkt direkt nutzbar.
GITHUB_API = (
    "https://api.github.com/repos/Dedsec-Art/Ultra/releases/latest")


def _valid_release_api(url) -> bool:
    """Akzeptiert ausschließlich einen konkreten GitHub-Release-Endpunkt."""
    try:
        parsed = urlsplit(str(url or "").strip())
        if parsed.scheme != "https" or parsed.hostname != "api.github.com":
            return False
        parts = [part for part in parsed.path.split("/") if part]
        return (len(parts) == 5 and parts[0] == "repos"
                and parts[1].lower() not in ("owner", "organisation")
                and parts[2].lower() not in ("repo", "repository",
                                             "bluray-ripper")
                and parts[3:] == ["releases", "latest"]
                and not parsed.query and not parsed.fragment)
    except Exception:
        return False


def _curl_get(url: str, timeout: int = 15) -> tuple[bool, str]:
    """HTTP GET via curl.exe (umgeht Bitdefender SSL-Scanning)."""
    import os
    curl = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
    if not curl.exists():
        curl = Path(r"C:\Windows\System32\curl.exe")

    try:
        r = subprocess.run(
            [str(curl), "-sS", "--fail", "--max-time", str(timeout),
             "-H", "Accept: application/vnd.github.v3+json",
             "-A", f"Ultra/{APP_VERSION}",
             url],
            capture_output=True, text=True, timeout=timeout + 5,
            creationflags=0x08000000,
        )
        if r.returncode == 0 and r.stdout.strip():
            return True, r.stdout.strip()
        return False, r.stderr.strip() or "Keine Antwort"
    except Exception as e:
        return False, str(e)


def parse_version(v: str) -> tuple:
    """'1.2.3' → (1, 2, 3)"""
    try:
        parts = v.lstrip("v").split(".")
        return tuple(int(x) for x in parts[:3])
    except Exception:
        return (0, 0, 0)


def check_update(on_result=None):
    """
    Prüft GitHub auf neue Version (im Hintergrund).
    on_result(has_update: bool, latest_version: str, download_url: str)
    """
    def _deliver(has_update=False, latest=APP_VERSION, url=""):
        try:
            if callable(on_result):
                on_result(bool(has_update), str(latest), str(url))
        except Exception:
            pass

    def _check():
        if not _valid_release_api(GITHUB_API):
            _deliver()
            return
        ok, raw = _curl_get(GITHUB_API, timeout=10)
        if not ok:
            _deliver()
            return
        try:
            data    = json.loads(raw)
            if not isinstance(data, dict):
                _deliver()
                return
            latest  = data.get("tag_name", APP_VERSION).lstrip("v")
            dl_url  = data.get("html_url", "")
            assets  = data.get("assets", [])
            # Suche nach .exe in Assets
            for a in assets if isinstance(assets, list) else []:
                if (isinstance(a, dict)
                        and str(a.get("name", "")).lower().endswith(".exe")):
                    dl_url = a.get("browser_download_url", dl_url)
                    break
            has_update = parse_version(latest) > parse_version(APP_VERSION)
            _deliver(has_update, latest, dl_url)
        except Exception:
            _deliver()

    t = threading.Thread(target=_check, daemon=True)
    t.start()
    return t


def show_update_dialog(parent, latest_version: str, download_url: str):
    """Zeigt Update-Dialog in GUI (muss im Haupt-Thread aufgerufen werden)."""
    from ..gui import localized_ctk as ctk
    import webbrowser

    win = ctk.CTkToplevel(parent)
    win.title("Update verfügbar!")
    win.geometry("420x200")
    win.resizable(False, False)
    win.grab_set()
    win.lift()

    f = ctk.CTkFrame(win, fg_color="transparent")
    f.pack(padx=20, pady=20, fill="both", expand=True)

    ctk.CTkLabel(f, text="🎉 Update verfügbar!",
                 font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w")
    ctk.CTkLabel(f, text=f"Aktuelle Version: {APP_VERSION}").pack(anchor="w", pady=(8, 0))
    ctk.CTkLabel(f, text=f"Neue Version:     {latest_version}",
                 text_color="#2ECC71").pack(anchor="w")

    btn_f = ctk.CTkFrame(f, fg_color="transparent")
    btn_f.pack(fill="x", pady=(16, 0))

    def _dl():
        if download_url:
            webbrowser.open(download_url)
        win.destroy()

    ctk.CTkButton(btn_f, text="Herunterladen", command=_dl,
                  fg_color="#2ECC71", hover_color="#27AE60").pack(side="left")
    ctk.CTkButton(btn_f, text="Später", fg_color="#666",
                  command=win.destroy).pack(side="left", padx=8)
