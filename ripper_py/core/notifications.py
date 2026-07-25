# core/notifications.py
"""
Push-Benachrichtigungen über **Apprise** (https://github.com/caronc/apprise) –
z.B. an Telegram, Discord, Pushover, ntfy, Slack, E-Mail … (50+ Dienste).

Ideal für den unbeaufsichtigten Modus: „Disc fertig" / „Rip fehlgeschlagen"
aufs Handy. Wirft nie; wenn Apprise nicht installiert oder keine URL gesetzt
ist, passiert einfach nichts (mit Hinweis im Rückgabewert).

Einrichtung beim Nutzer (einmalig):
    pip install apprise
und in den Einstellungen eine oder mehrere Apprise-URLs eintragen, z.B.:
    tgram://<bottoken>/<chat_id>           (Telegram)
    discord://<webhook_id>/<webhook_token> (Discord)
    ntfy://<topic>                          (ntfy.sh)
"""


def parse_apprise_urls(text):
    """Zerlegt das Eingabefeld in einzelne Apprise-URLs (Komma/Zeilen/Semikolon).
    Pure. Wirft nie."""
    if not text:
        return []
    raw = str(text).replace("\r", "\n").replace(";", "\n").replace(",", "\n")
    return [u.strip() for u in raw.split("\n") if u.strip()]


def is_available():
    """True, wenn das apprise-Modul importierbar ist. Wirft nie."""
    try:
        import apprise  # noqa: F401
        return True
    except Exception:
        return False


def send_notification(apprise_urls, title, body) -> tuple:
    """Sendet eine Benachrichtigung an alle konfigurierten Apprise-Ziele.

    Liefert ``(ok: bool, info: str)``. Wirft nie. Ohne URLs oder ohne installiertes
    apprise wird nichts gesendet (ok=False, mit Hinweis).
    """
    urls = parse_apprise_urls(apprise_urls)
    if not urls:
        return False, "keine Benachrichtigungs-URL gesetzt"
    try:
        import apprise
    except Exception:
        return False, "apprise nicht installiert (pip install apprise)"
    try:
        ap = apprise.Apprise()
        added = 0
        for u in urls:
            if ap.add(u):
                added += 1
        if not added:
            return False, "keine gültige Apprise-URL erkannt"
        ok = ap.notify(title=str(title or ""), body=str(body or ""))
        return bool(ok), ("gesendet" if ok else "Senden fehlgeschlagen")
    except Exception as e:  # pragma: no cover - defensiv
        return False, f"{type(e).__name__}: {e}"
