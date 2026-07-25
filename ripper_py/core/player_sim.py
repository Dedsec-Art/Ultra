# core/player_sim.py – EXPERIMENTELL: „Player-Simulation“ fuer die
# Episodenreihenfolge.
#
# Idee (Engine-Ansatz): Ein echter Player kennt die TITEL der Disc – Titel 1,
# 2, 3 … fuehren (auch bei BD-J) zur jeweiligen Episoden-Playlist. Als Engine
# dient VLC/libbluray.
#
# UMSETZUNG (v2, Titel-Direktwahl): Die erste Fassung steuerte EINE laufende
# VLC-Instanz per RC-Fernbedienung (`title_n`) – der bluray-Eingang IGNORIERT
# dieses Kommando jedoch in der Praxis (belegt: 13 Titel, 15 Schaltversuche,
# nur die Menue-Playlist im Log). Jetzt waehlt die Simulation jeden Titel
# DIREKT in der Adresse (MRL-Fragment `bluray:///E:\#N`, ohne Menue-Modus)
# und startet dafuer je Titel eine kurze unsichtbare VLC-Instanz:
#
#   1. index.bdmv liefert die Titelanzahl.
#   2. Je Titel i: BD_DEBUG-Log leeren, VLC headless mit `MRL#i` starten,
#      ADAPTIV warten bis libbluray die geoeffnete .mpls protokolliert
#      (wait_new_playlists bricht frueh ab), Prozess beenden.
#   3. Titelfolge × gestartete Playlist = Menue-/Index-Reihenfolge.
#
# Alles mit Wachen („lieber None als falsch“) und werfen-nie-Contract.
# Die reinen Auswertungs-Funktionen (parse_new_playlists, map_steps_to_order,
# read_index_num_titles, wait_new_playlists) sind pure und getestet; der
# Prozess-Teil (simulate_player_order) ist bewusst duenn gehalten.

import os
import re
import struct
import subprocess
import tempfile
import time
from pathlib import Path

_CNW = 0x08000000
_MPLS_RE = re.compile(r"(\d{5})\.mpls")
# Echte AUSWAHL-Zeile von libbluray (bdnav/navigation.c), z.B.:
#   "navigation.c:369: main title (00056.mpls,): prefer ..."
# – im Gegensatz zum Verzeichnis-Scan (file_win32.c oeffnet ALLE .mpls).
_SELECT_RE = re.compile(
    r"(?:navigation\.c[^\n]*?\((\d{5})\.mpls"
    r"|bluray\.c[^\n]*?\bTitle\s+(\d{5})\.mpls\s+selected\b)",
    re.IGNORECASE)


def parse_selected_playlists(text: str):
    """NUR die von libbluray AUSGEWAEHLTEN Playlists (navigation-Zeilen) –
    der Datei-Scan beim Disc-Oeffnen (alle .mpls) wird ignoriert.
    Dedupliziert, in Auftritts-Reihenfolge. Wirft nie."""
    try:
        seen, out = set(), []
        for m in _SELECT_RE.finditer(text or ""):
            n = int(m.group(1) or m.group(2))
            if n not in seen:
                seen.add(n)
                out.append(n)
        return out
    except Exception:
        return []


# ── Pure Auswertung (getestet) ───────────────────────────────────────────────

def parse_new_playlists(text: str, start: int):
    """Neue Playlist-Nummern im Log ab Position `start` – in Auftritts-
    Reihenfolge, dedupliziert. Liefert (nummern_liste, neue_laenge)."""
    try:
        chunk = (text or "")[start:]
        seen, out = set(), []
        for m in _MPLS_RE.finditer(chunk):
            n = int(m.group(1))
            if n not in seen:
                seen.add(n)
                out.append(n)
        return out, len(text or "")
    except Exception:
        return [], start


def map_steps_to_order(steps, ep_pls):
    """Ordnet Titel-Schritte den Episoden zu. steps = [[mpls, ...], ...]
    (gemeldete Playlists je Titel). Ein Schritt zaehlt nur, wenn er GENAU
    EINE noch nicht zugeordnete Episoden-Playlist enthaelt (Menue-/Play-All-/
    Bonus-Playlists und Wiederholungen werden ignoriert). Liefert
    tuple(mpls, ...) in Titel-Reihenfolge oder None (< 2 Zuordnungen)."""
    try:
        eps = {int(p) for p in (ep_pls or []) if int(p) > 0}
        if len(eps) < 2:
            return None
        order, used = [], set()
        for new in (steps or []):
            hits = [n for n in (new or []) if n in eps and n not in used]
            if len(hits) != 1:
                continue
            used.add(hits[0])
            order.append(hits[0])
        return tuple(order) if len(order) >= 2 else None
    except Exception:
        return None


def read_index_num_titles(disc_root):
    """Anzahl der Titel laut index.bdmv (HDMV + BD-J) oder 0. Wirft nie."""
    try:
        root = Path(disc_root)
        path = None
        for bd in ("BDMV", "bdmv"):
            for name in ("index.bdmv", "INDEX.BDMV"):
                cand = root / bd / name
                if cand.exists():
                    path = cand
                    break
            if path:
                break
        if path is None:
            return 0
        data = path.read_bytes()
        if len(data) < 16 or data[0:4] != b"INDX":
            return 0
        pos = struct.unpack_from(">I", data, 8)[0] + 4 + 12 + 12
        if pos + 2 > len(data):
            return 0
        n = struct.unpack_from(">H", data, pos)[0]
        return n if 0 < n <= 10000 else 0
    except Exception:
        return 0


def wait_new_playlists(read_fn, pos, *, min_wait=0.8, max_wait=3.5,
                       poll=0.3, clock=time.monotonic, sleep=time.sleep):
    """ADAPTIVES Warten (Leistung): pollt das Log und kehrt zurueck, SOBALD
    neue Playlists auftauchen (fruehestens nach min_wait) – statt stur
    max_wait zu schlafen. Nur Titel OHNE Reaktion warten bis zum Maximum.
    clock/sleep injizierbar (Tests). Liefert (neue_nummern, neue_position).
    Wirft nie."""
    try:
        t0 = clock()
        deadline = t0 + max(float(min_wait), float(max_wait))
        earliest = t0 + float(min_wait)
        while True:
            now = clock()
            if now >= deadline:
                break
            sleep(min(float(poll), max(0.05, deadline - now)))
            if clock() < earliest:
                continue
            new, npos = parse_new_playlists(read_fn(), pos)
            if new:
                return new, npos
        return parse_new_playlists(read_fn(), pos)
    except Exception:
        return [], pos


def _wait_selected(read_fn, *, min_wait=1.0, max_wait=12.0, poll=0.3,
                   clock=time.monotonic, sleep=time.sleep):
    """Wartet adaptiv auf die AUSWAHL-Zeile im Log (parse_selected_playlists).
    Liefert die Liste der ausgewaehlten Playlists (evtl. leer). Wirft nie."""
    try:
        t0 = clock()
        deadline = t0 + max(float(min_wait), float(max_wait))
        earliest = t0 + float(min_wait)
        while True:
            now = clock()
            if now >= deadline:
                break
            sleep(min(float(poll), max(0.05, deadline - now)))
            if clock() < earliest:
                continue
            sel = parse_selected_playlists(read_fn())
            if sel:
                return sel
        return parse_selected_playlists(read_fn())
    except Exception:
        return []


# ── Prozess-Teil (duenn, wirft nie) ──────────────────────────────────────────

def simulate_player_order(vlc: str, mrl: str, disc_root, ep_pls,
                          on_log=None, per_title_wait: float = 12.0,
                          max_titles: int = 30):
    """Fuehrt die Player-Simulation aus (eine kurze Headless-Instanz je
    Titel, Titelwahl per MRL-Fragment `#N`). Liefert (order|None, hinweis).
    Blockiert mehrere Sekunden je Titel – nur im Hintergrund-Thread rufen."""
    def log(msg):
        if on_log:
            try:
                on_log(msg)
            except Exception:
                pass

    try:
        if not vlc or not Path(vlc).exists():
            return None, "VLC nicht gefunden."
        n_titles = read_index_num_titles(disc_root)
        if n_titles < 2:
            return None, "index.bdmv nicht lesbar oder zu wenige Titel."
        n_check = min(n_titles, int(max_titles))

        logf = Path(tempfile.gettempdir()) / "ripper_player_sim.log"
        env = dict(os.environ)
        # VOLLE Debug-Maske: ohne Menü-Modus meldet libbluray die Playlist
        # nicht über die Navigations-Schicht (0x00fff reichte dort), sondern
        # z.B. über Datei-/Stream-Ebenen – alles mitschreiben.
        env["BD_DEBUG_MASK"] = "0xfffff"
        env["BD_DEBUG_FILE"] = str(logf)

        def read_log() -> str:
            try:
                return logf.read_text(encoding="utf-8", errors="replace")
            except Exception:
                return ""

        log(f"[Player-Sim] Engine bereit – prüfe {n_check} Titel "
            f"(je Titel eine kurze unsichtbare VLC-Instanz)…")

        steps = []
        for i in range(1, n_check + 1):
            try:
                logf.write_text("", encoding="utf-8")
            except Exception:
                pass
            # --no-one-instance: sonst reicht ein offenes VLC-Fenster und
            #   unser Aufruf wird nur an die fremde Instanz weitergeleitet.
            # vdummy/adummy: kein Video-/Audio-Ausgang -> kein DX11, kein
            #   "blending YUVA"-Spam, nichts sichtbar.
            cmd = [vlc, "-I", "dummy", "--no-one-instance",
                   "--no-bluray-menu", "--run-time=2", "--play-and-exit",
                   "--vout=vdummy", "--aout=adummy", "--verbose=0",
                   "--no-video-title-show", f"{mrl}#{i}"]
            proc = None
            try:
                proc = subprocess.Popen(cmd, env=env, creationflags=_CNW,
                                        stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL)
            except Exception as e:
                return None, f"VLC-Start fehlgeschlagen: {str(e)[-120:]}"
            # Erster Titel: laenger warten (Laufwerks-Aufwachen/Disc-Init).
            # Gewartet wird auf die AUSWAHL-Zeile (navigation.c), nicht auf
            # den Datei-Scan – deshalb eigener Parser statt _MPLS_RE-Flut.
            wait_max = max(20.0, float(per_title_wait)) if i == 1 \
                else float(per_title_wait)
            new = _wait_selected(read_log, min_wait=1.0, max_wait=wait_max)
            try:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)
            except Exception:
                pass
            steps.append(new)
            if new:
                log(f"[Player-Sim] Titel {i}: "
                    + ", ".join(f"{n:05d}" for n in new))
            if i == 1:
                # SELBST-DIAGNOSE: Roh-Log des ersten Titels neben der App
                # ablegen – zeigt beim naechsten Fehlversuch schwarz auf
                # weiss, was libbluray in diesem Modus wirklich schreibt.
                try:
                    raw = read_log()
                    diag = (Path(__file__).resolve().parents[2]
                            / "player_sim_debug.txt")
                    diag.write_text(
                        "# Kommando: " + " ".join(cmd) + "\n"
                        "# Log-Bytes: " + str(len(raw)) + "\n\n" + raw[:8000],
                        encoding="utf-8", errors="replace")
                    if not raw.strip():
                        log("[Player-Sim] Diagnose: BD_DEBUG-Log blieb beim "
                            "ersten Titel LEER – Auszug/Kommando in "
                            "player_sim_debug.txt gespeichert.")
                    elif not new:
                        log("[Player-Sim] Diagnose: Log kam an, aber ohne "
                            ".mpls-Zeile – Auszug in player_sim_debug.txt.")
                except Exception:
                    pass

        # SELBST-ERKENNTNIS: Meldet (fast) jeder Titel DIESELBE Playlist,
        # ignoriert VLC die Titelwahl und spielt stets den Haupttitel –
        # eine bestaetigte VLC-Grenze (weder RC `title_n` noch MRL `#N`
        # waehlen beim bluray-Eingang einen Titel). Dann ehrlich sagen,
        # statt "nichts gefunden" zu raten.
        nonempty = [tuple(s) for s in steps if s]
        if len(nonempty) >= 3 and len(set(nonempty)) == 1:
            pl = nonempty[0][0]
            return None, (f"VLC ignoriert die Titelwahl (spielt immer den "
                          f"Haupttitel {pl:05d}.mpls). Die Menü-Reihenfolge "
                          f"ist mit VLC automatisch NICHT auslesbar – bitte "
                          f"den Mitschnitt nutzen: VLC-Menü → „🛰 Echte "
                          f"Playlist über VLC MITLESEN“ (Folgen im Disc-Menü "
                          f"nacheinander starten, je 2–3 s).")
        order = map_steps_to_order(steps, ep_pls)
        if order is None:
            return None, ("Zu wenige eindeutige Episoden-Starts mitgelesen. "
                          "Fallback: VLC-Menü → „🛰 Echte Playlist über VLC "
                          "MITLESEN“ (Folgen manuell im Menü starten).")
        return order, ""
    except Exception as e:
        return None, str(e)[-200:]
