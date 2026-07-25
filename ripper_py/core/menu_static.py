# menu_static.py – statische Menü-Analyse für Blu-ray-Discs.
#
# EIGENSTÄNDIGES Drop-in-Modul (nur Standardbibliothek, keine Abhängig-
# keiten) zum Einfügen in ein bestehendes Programm, z. B. ripper_py/core/.
# Es liest die Episoden-Reihenfolge bzw. den Hauptfilm OHNE Abspielen
# direkt aus den Menü-Dateien der Disc – funktioniert auf entschlüsselten
# Backups UND auf der Original-Disc im Laufwerk (AACS verschlüsselt nur
# die Videostreams, nicht JAR/MPLS).
#
# Belegte Fundlagen (2026-07-12, jeweils an echten Discs verifiziert):
#
#  1) WARNER-artig: Klartext-Menüdefinition in
#     BDMV\JAR\<nnnnn>\*.prop. Episode->Playlist steht wörtlich drin,
#     für ALLE Discs der Box:
#         episode04.type=EpisodeButton
#         episode04.discName=EXAMPLE_SERIES_DISC_1
#         episode04.playlistNumber=62
#     Achtung: auskommentierte Zeilen (#...) enthalten verworfene
#     Alternativen und MÜSSEN ignoriert werden. Playlist-Nummern
#     wiederholen sich zwischen den Discs einer Box!
#
#  2) DISNEY / 20TH CENTURY: Authoring-
#     Projekt in BDMV\JAR\<nnnnn>\bluray_project.bin. Benannte Playlists
#     als u16-längenpräfixierte ASCII-Strings + u16-Pad + u32-Nummer:
#         ..00 0F 'FPL_MainFeature' 00 00 00 00 03 20   -> 00800.mpls
#     FPL_MainFeature = Hauptfilm (Quelle des MakeMKV-Labels),
#     FPL_MainFeature_Narrative = Fassung mit Audiodeskription.
#
# ULTRA-SICHERHEITSPRINZIPIEN: Dieses Modul liefert nur
# STRUKTUR-/REIHENFOLGE-Evidenz mit eingebauter Prüfkette. Es begründet
# NIE die Identität einer Episode (das bleibt Content-ID/Augencheck),
# wirft nie, und ein nicht bestandener Check macht das Ergebnis
# ausdrücklich "ungeprüft" statt still falsch.
#
# API:
#     ergebnis = analyze_menu_static(r"G:\")            # oder Backup-Pfad
#     ergebnis["quelle"]     -> None | "warner_prop" | "disney_bin"
#     ergebnis["geprueft"]   -> True nur, wenn ALLE Prüfungen bestanden
#     ergebnis["pruefungen"] -> [{"name","ok","detail"}, ...]
#     ergebnis["episoden"]   -> Warner: [{"episode","mpls","dauer_s",...}]
#     ergebnis["box"]        -> Warner: komplette Box-Zuordnung
#     ergebnis["benannte"]   -> Disney: [{"name","mpls","dauer_s",...}]
#
# Selbsttest (baut synthetische Discs im Temp-Ordner):
#     python menu_static.py --selftest
# Echtlauf:
#     python menu_static.py "G:\"

from __future__ import annotations

import re
import struct
from pathlib import Path

TICKS_PER_S = 45000          # MPLS-Zeitstempel: 45-kHz-Ticks
MIN_EPISODE_S = 15 * 60      # Episodenfenster für die Plausibilitäts-
MAX_EPISODE_S = 95 * 60      # prüfung (überschreibbar per Parameter)

_PROP_LINE_RE = re.compile(
    r"^\s*([A-Za-z0-9_]+)\.([A-Za-z0-9_]+)\s*=\s*(.*?)\s*$")
_FPL_RE = re.compile(rb"FPL_[A-Za-z0-9_]+")
_NUM_RE = re.compile(r"(\d+)")
# In BD-J-Menue-JARs (Bytecode) stehen die Episoden-Buttons als String-
# Konstanten „btn_Episode_01“, „btn_Episode_02“ … – ihre hoechste Nummer
# verraet, wie viele Folgen die Disc laut ihrem eigenen Menue hat.
_BTN_EP_RE = re.compile(rb"btn_Episode_0*(\d{1,2})\b")
_BD_PLAYLIST_RE = re.compile(rb"bd://PLAYLIST:0*(\d{1,5})")
# Disc-spezifische Episoden-Auswahl-GRAFIKEN, z. B. „EP/DEU/ep1_3_n.png“
# (Seite 1, Button 3). Anders als die Vorlagen-Konstante btn_Episode_04 sind
# diese Bilder je Disc individuell erzeugt → die Zahl der Buttons = Folgenzahl.
_EP_GFX_RE = re.compile(r"(?:^|[/\\])ep(\d+)_(\d+)(?:_[a-z])?\.(?:png|jpg)$",
                        re.IGNORECASE)


# ────────────────────────────────────────────────────────────────────────
# Basis: Disc-Struktur lesen (wirft nie)
# ────────────────────────────────────────────────────────────────────────

def _bdmv_dir(root):
    try:
        for name in ("BDMV", "bdmv"):
            d = Path(root) / name
            if d.is_dir():
                return d
    except Exception:
        pass
    return None


def find_disc_root(path):
    """Backup-Ordner, Laufwerk ('G:\\') oder direkt der BDMV-Ordner."""
    try:
        p = Path(path)
        if p.name.upper() == "BDMV" and p.is_dir():
            return p.parent
        if _bdmv_dir(p) is not None:
            return p
    except Exception:
        pass
    return None


def parse_mpls_dauer(path) -> float | None:
    """Gesamtdauer einer .mpls in Sekunden (Summe out-in je PlayItem)
    oder None. Wirft nie."""
    try:
        data = Path(path).read_bytes()
        if len(data) < 12 or data[0:4] != b"MPLS":
            return None
        pl = struct.unpack_from(">I", data, 8)[0]
        if pl + 10 > len(data):
            return None
        n_items = struct.unpack_from(">H", data, pl + 6)[0]
        total, off = 0.0, pl + 10
        for _ in range(n_items):
            if off + 2 > len(data):
                break
            item_len = struct.unpack_from(">H", data, off)[0]
            body = off + 2
            if body + 20 <= len(data):
                in_t = struct.unpack_from(">I", data, body + 12)[0]
                out_t = struct.unpack_from(">I", data, body + 16)[0]
                if out_t > in_t:
                    total += (out_t - in_t) / TICKS_PER_S
            off = body + item_len
        return total
    except Exception:
        return None


def _scan_playlist_dauern(root) -> dict:
    """{playlist_nummer: dauer_s} für alle lesbaren .mpls der Disc."""
    out = {}
    bd = _bdmv_dir(root)
    if bd is None:
        return out
    for name in ("PLAYLIST", "playlist"):
        d = bd / name
        if not d.is_dir():
            continue
        try:
            files = sorted(d.glob("*.mpls"))
        except Exception:
            return out
        for f in files:
            if not f.stem.isdigit():
                continue
            dur = parse_mpls_dauer(f)
            if dur is not None:
                out[int(f.stem)] = dur
        break
    return out


# ────────────────────────────────────────────────────────────────────────
# Fund 1: Warner-Klartext-Menüs (*.prop)
# ────────────────────────────────────────────────────────────────────────

def parse_prop_text(text: str, quelle: str = "?") -> list:
    """Episode-Buttons aus einem prop-Text. Liefert Liste von Dicts
    {episode, mpls, disc_name, quelle}. Kommentarzeilen (#) werden
    ignoriert. Wirft nie."""
    objekte: dict = {}
    try:
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            m = _PROP_LINE_RE.match(line)
            if m:
                obj, prop, val = m.groups()
                objekte.setdefault(obj, {})[prop] = val
    except Exception:
        return []
    eintraege = []
    for obj, props in objekte.items():
        pl = props.get("playlistNumber", "")
        if not pl.strip().isdigit():
            continue
        if props.get("type") and props["type"] != "EpisodeButton":
            continue
        esn = props.get("episodeStringName", "")
        if esn.strip().isdigit():
            ep = int(esn)
        else:
            m = _NUM_RE.search(obj)
            if not m:
                continue
            ep = int(m.group(1))
        eintraege.append({"episode": ep, "mpls": int(pl),
                          "disc_name": props.get("discName", "?"),
                          "quelle": quelle})
    return eintraege


def _scan_warner(root):
    """Alle *.prop unter BDMV\\JAR einlesen. Liefert (box, konflikte):
    box = {disc_name: {episode: eintrag}}, konflikte = Liste Texte."""
    box: dict = {}
    konflikte: list = []
    bd = _bdmv_dir(root)
    if bd is None:
        return box, konflikte
    jar = bd / "JAR"
    if not jar.is_dir():
        return box, konflikte
    try:
        dateien = sorted(jar.rglob("*.prop"))
    except Exception:
        return box, konflikte
    for f in dateien:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for e in parse_prop_text(text, quelle=f.name):
            per_disc = box.setdefault(e["disc_name"], {})
            alt = per_disc.get(e["episode"])
            if alt is None:
                per_disc[e["episode"]] = e
            elif alt["mpls"] != e["mpls"]:
                konflikte.append(
                    f"{e['disc_name']} Episode {e['episode']}: "
                    f"{alt['quelle']} sagt {alt['mpls']:05d}, "
                    f"{e['quelle']} sagt {e['mpls']:05d}")
    return box, konflikte


# ────────────────────────────────────────────────────────────────────────
# Fund 2: Disney/20th-Century-Projektdatei (bluray_project.bin)
# ────────────────────────────────────────────────────────────────────────

def parse_project_bin(data: bytes, quelle: str = "?") -> list:
    """Benannte FPL_-Playlists. Validierung: u16-Längenpräfix vor dem
    Namen, u16-Pad danach, dann u32-Playlistnummer. Wirft nie."""
    out, gesehen = [], set()
    try:
        for m in _FPL_RE.finditer(data):
            name = m.group().decode("ascii", "replace")
            start, end = m.start(), m.end()
            if start < 2 or end + 6 > len(data):
                continue
            if int.from_bytes(data[start - 2:start], "big") != len(name):
                continue
            if data[end:end + 2] != b"\x00\x00":
                continue
            num = int.from_bytes(data[end + 2:end + 6], "big")
            if not (0 <= num <= 99999):
                continue
            if (name, num) not in gesehen:
                gesehen.add((name, num))
                out.append({"name": name, "mpls": num, "quelle": quelle})
    except Exception:
        pass
    return out


def _scan_disney(root) -> list:
    bd = _bdmv_dir(root)
    if bd is None:
        return []
    jar = bd / "JAR"
    if not jar.is_dir():
        return []
    out = []
    try:
        dateien = sorted(jar.rglob("bluray_project.bin"))
    except Exception:
        return []
    for f in dateien:
        try:
            out.extend(parse_project_bin(f.read_bytes(), quelle=f.name))
        except Exception:
            continue
    return out


# ────────────────────────────────────────────────────────────────────────
# Fund 3: BD-J-Menue-JARs (Java-Menues, z. B. enteractive) – Episodenanzahl
# ────────────────────────────────────────────────────────────────────────
#
# Manche Serien-Discs haben kein Klartext-Menü, sondern ein
# kompiliertes BD-J-Java-Menue in BDMV\JAR\*.jar. Die Episoden-Reihenfolge
# steht dort nicht im Klartext (das Menue springt ueber Title-Nummern), ABER
# die ANZAHL der Episoden-Buttons (btn_Episode_01..NN) verraet, wie viele
# Folgen die Disc laut ihrem eigenen Menue hat. Das ist eine unabhaengige
# Kontrolle fuer die Episode-vs-Extra-Trennung (Ultra sieht sonst nur
# „N Titel“ und muss raten, welche echte Folgen sind).

def scan_bdj_menu_ints(jar_bytes: bytes):
    """Aus dem ROHEN Inhalt einer BD-J-JAR (oder einer einzelnen .class):
    (episode_buttons, playlist_refs) als Mengen von Ganzzahlen. Pure, wirft nie.

    episode_buttons : Nummern der btn_Episode_NN (nur >=1)
    playlist_refs   : Nummern hinter bd://PLAYLIST:NNNNN (Menue-interne Sprünge;
                      oft nur Deko/BD-Live, deshalb streng geprueft verwenden)"""
    eps, refs = set(), set()
    try:
        data = bytes(jar_bytes or b"")
        for m in _BTN_EP_RE.finditer(data):
            n = int(m.group(1))
            if n >= 1:
                eps.add(n)
        for m in _BD_PLAYLIST_RE.finditer(data):
            refs.add(int(m.group(1)))
    except Exception:
        pass
    return eps, refs


def _all_menu_names(root):
    """Alle Datei-/Eintragsnamen unter BDMV\\JAR: sowohl die Namen IN den JAR-
    ZIPs als auch die Dateien in Ressourcen-ORDNERN (z. B. 00002\\EP\\DEU\\…).
    Fuer die Grafik-basierte Episodenzaehlung. Leere Liste bei Problemen."""
    names = []
    try:
        import zipfile
        bd = _bdmv_dir(root)
        if bd is None:
            return names
        jar_dir = bd / "JAR"
        if not jar_dir.is_dir():
            return names
        for p in jar_dir.rglob("*"):
            try:
                if p.is_file():
                    names.append(p.name)
                    if p.suffix.lower() == ".jar":
                        try:
                            names.extend(zipfile.ZipFile(str(p)).namelist())
                        except Exception:
                            pass
            except Exception:
                continue
    except Exception:
        pass
    return names


def episode_count_from_graphics(root):
    """Folgenzahl aus den disc-eigenen Episoden-Auswahl-GRAFIKEN
    (ep{Seite}_{Button}.png). Diese Bilder werden je Disc individuell erzeugt
    – ihre Anzahl ist die echte Folgenzahl. Streng: die Buttons muessen je
    Seite lueckenlos 1..k sein. None bei Uneindeutigkeit. Wirft nie."""
    try:
        buttons = set()
        for name in _all_menu_names(root):
            m = _EP_GFX_RE.search(str(name).replace("\\", "/"))
            if m:
                buttons.add((int(m.group(1)), int(m.group(2))))
        if not buttons:
            return None
        # je Seite lueckenlos 1..k?
        pages = {}
        for pg, btn in buttons:
            pages.setdefault(pg, set()).add(btn)
        total = 0
        for pg in sorted(pages):
            k = max(pages[pg])
            if pages[pg] != set(range(1, k + 1)):
                return None            # Luecke -> nicht verlaesslich
            total += k
        return total if 2 <= total <= 60 else None
    except Exception:
        return None


def bdj_episode_count(root):
    """Folgenzahl laut BD-J-Menue der Disc. Zwei Wege, robust vor Vorlage:

    1) Episoden-Auswahl-GRAFIKEN (ep{Seite}_{Button}.png) – je Disc individuell,
       daher verlässlich (synthetisch: ep1_1..ep1_4 = 4 Folgen).
    2) Fallback: btn_Episode_01..0N im Bytecode, aber NUR wenn lueckenlos
       (faellt sonst auf die enteractive-Vorlagenkonstante btn_Episode_04 herein).

    None, wenn nichts Eindeutiges. Wirft nie."""
    try:
        g = episode_count_from_graphics(root)
        if g:
            return g
        import zipfile
        bd = _bdmv_dir(root)
        if bd is None:
            return None
        jar_dir = bd / "JAR"
        if not jar_dir.is_dir():
            return None
        eps = set()
        for jar in sorted(jar_dir.glob("*.jar")):
            try:
                z = zipfile.ZipFile(str(jar))
            except Exception:
                continue
            for name in z.namelist():
                if not name.endswith(".class"):
                    continue
                try:
                    e, _r = scan_bdj_menu_ints(z.read(name))
                except Exception:
                    continue
                eps |= e
        if not eps:
            return None
        n = max(eps)
        if eps == set(range(1, n + 1)) and n >= 2:
            return n
        return None
    except Exception:
        return None


def scan_bdj_all(root):
    """Öffnet ALLE JARs in BDMV\\JAR automatisch (JAR = ZIP, kein externes
    Tool nötig) und sammelt die Menü-Hinweise: Episode-Buttons, Playlist-
    Referenzen, Studio-Kennung, Anzahl JARs/Klassen. Für die Menü-Diagnose.
    Wirft nie."""
    out = {"jars": 0, "classes": 0, "episode_buttons": [], "playlist_refs": [],
           "studio": None}
    try:
        import zipfile
        bd = _bdmv_dir(root)
        if bd is None:
            return out
        jar_dir = bd / "JAR"
        if not jar_dir.is_dir():
            return out
        eps, refs = set(), set()
        studio = None
        for jar in sorted(jar_dir.glob("*.jar")):
            try:
                z = zipfile.ZipFile(str(jar))
            except Exception:
                continue
            out["jars"] += 1
            for name in z.namelist():
                low = name.lower()
                if "enteractive" in low:
                    studio = "enteractive"
                elif "bydeluxe" in low or "deluxe" in low:
                    studio = studio or "Deluxe"
                if not name.endswith(".class"):
                    continue
                out["classes"] += 1
                try:
                    e, r = scan_bdj_menu_ints(z.read(name))
                except Exception:
                    continue
                eps |= e
                refs |= r
        out["episode_buttons"] = sorted(eps)
        out["playlist_refs"] = sorted(refs)
        out["studio"] = studio
        return out
    except Exception:
        return out


def diagnose_menu(disc_pfad, ep_durs_by_mpls: dict | None = None) -> list:
    """Menschlich lesbare Menü-Diagnose einer Disc: fasst ALLE statischen
    Menü-Funde zusammen (Warner-Klartext, Disney-Hauptfilm, BD-J-JAR-Analyse)
    und sagt ehrlich, was verwertbar ist und was nicht. Liefert eine Liste
    von Textzeilen (für Log/Anzeige). Wirft nie.

    ep_durs_by_mpls : optional {mpls: sek} der erkannten Episoden – erlaubt den
    Abgleich, ob im JAR referenzierte Playlists den Episoden entsprechen."""
    lines = []
    try:
        root = find_disc_root(disc_pfad)
        if root is None:
            return [f"[Menü] Kein BDMV unter {disc_pfad} gefunden."]

        # 1) Warner-Klartext / Disney-Projektdatei (mit Prüfkette)
        ms = analyze_menu_static(root)
        q = ms.get("quelle")
        if q == "warner_prop" and ms.get("geprueft"):
            lines.append("[Menü] ✓ Warner-Klartextmenü: Episode→Playlist steht "
                         "wörtlich in den .prop-Dateien.")
            for e in ms.get("episoden", []):
                lines.append(f"   Episode {e['episode']}: "
                             f"{e['mpls']:05d}.mpls")
        elif q == "disney_bin" and ms.get("geprueft"):
            haupt = next((e for e in ms.get("benannte", [])
                          if e.get("name") == "FPL_MainFeature"), None)
            if haupt:
                lines.append(f"[Menü] ✓ Disney/20th-Menü: Hauptfilm ist "
                             f"{haupt['mpls']:05d}.mpls "
                             f"({int(haupt.get('dauer_s', 0))//60} min).")
        # 2) BD-J-JAR-Analyse (immer, auch wenn 1 nichts fand)
        s = scan_bdj_all(root)
        if s["jars"]:
            st = f" ({s['studio']})" if s.get("studio") else ""
            lines.append(f"[Menü] BD-J-Java-Menü{st}: {s['jars']} JAR(s), "
                         f"{s['classes']} Klassen automatisch ausgelesen.")
            mc = bdj_episode_count(root)
            g = episode_count_from_graphics(root)
            if mc:
                quelle = ("Episoden-Auswahlgrafiken ep1_1…ep1_%d" % g if g
                          else "btn_Episode_01…0%d" % mc)
                lines.append(f"[Menü] → Menü nennt eindeutig {mc} Episode(n) "
                             f"({quelle}).")
            elif s["episode_buttons"]:
                lines.append("[Menü] → Episode-Buttons dynamisch generiert "
                             f"(nur {s['episode_buttons']} explizit) – keine "
                             "verlässliche Folgenzahl ableitbar.")
            elif not s["episode_buttons"] and not (q and ms.get("geprueft")):
                # keine Episoden-Buttons/-Grafiken UND kein Klartext-Fund ->
                # Film oder Laufzeit-Menü (bei Warner-Klartext waere die
                # Episodentabelle ja schon oben gemeldet)
                lines.append("[Menü] → Keine Episoden-Struktur im Menü "
                             "(wahrscheinlich Film, oder das Menü wählt die "
                             "Playlist erst zur Laufzeit) – Hauptfilm über die "
                             "Länge / Content-Prüfung.")
            # Playlist-Referenzen gegen echte Episoden abgleichen
            if ep_durs_by_mpls and s["playlist_refs"]:
                ep_set = {int(m) for m in ep_durs_by_mpls}
                treffer = sorted(ep_set & set(s["playlist_refs"]))
                if treffer and len(treffer) >= max(2, len(ep_set) - 1):
                    lines.append("[Menü] → Menü referenziert die Episoden-"
                                 f"Playlists direkt: {treffer}.")
                else:
                    lines.append("[Menü] → Die Playlist-Nummern im Menü sind "
                                 "Deko/Vorlage (decken die Episoden nicht ab) "
                                 "– nicht für die Reihenfolge verwertbar.")
        if not lines:
            lines.append("[Menü] Kein statisch auswertbares Menü gefunden "
                         "(HDMV/verschlüsselt) – Reihenfolge über Struktur/"
                         "Inhalt klären.")
        return lines
    except Exception as e:
        return [f"[Menü] Analyse-Fehler: {type(e).__name__}: {e}"]


# ────────────────────────────────────────────────────────────────────────
# Hauptfunktion mit Prüfkette
# ────────────────────────────────────────────────────────────────────────

def analyze_menu_static(disc_pfad, min_ep_s: int = MIN_EPISODE_S,
                        max_ep_s: int = MAX_EPISODE_S) -> dict:
    """Statische Menü-Analyse mit eingebauter Prüfung. Wirft nie.

    geprueft=True bedeutet: alle Prüfungen bestanden -> die Reihenfolge/
    der Hauptfilm darf als starke STRUKTUR-Evidenz verwendet werden.
    Identität (welche Episode inhaltlich welche ist) bleibt Sache von
    Content-ID/Augencheck – niemals dieses Moduls."""
    ergebnis = {
        "quelle": None, "geprueft": False, "pruefungen": [],
        "warnungen": [], "diese_disc": None, "episoden": [],
        "box": {}, "benannte": [],
        "hinweis": ("Nur Struktur-/Reihenfolge-Evidenz; Identität "
                    "immer am Inhalt bestätigen."),
    }

    def pruefe(name: str, ok: bool, detail: str = ""):
        ergebnis["pruefungen"].append(
            {"name": name, "ok": bool(ok), "detail": detail})
        return ok

    root = find_disc_root(disc_pfad)
    if root is None:
        pruefe("bdmv_gefunden", False, f"kein BDMV unter {disc_pfad}")
        return ergebnis
    pruefe("bdmv_gefunden", True, str(root))
    dauern = _scan_playlist_dauern(root)
    if not dauern:
        ergebnis["warnungen"].append(
            "Keine .mpls lesbar – Dauer-Prüfungen entfallen.")

    # ── Zweig 1: Warner ─────────────────────────────────────────────
    box, konflikte = _scan_warner(root)
    if box:
        ergebnis["quelle"] = "warner_prop"
        ok = True
        ok &= pruefe("warner_quellen_einig", not konflikte,
                     "; ".join(konflikte) or "alle prop-Dateien einig")

        # Eigene Disc = Sektion, deren Playlists hier vollständig
        # existieren (Nummern wiederholen sich zwischen Discs!).
        abdeckung = {
            name: (sum(1 for e in eintraege.values()
                       if e["mpls"] in dauern) / max(1, len(eintraege)))
            for name, eintraege in box.items()
        }
        beste = max(abdeckung, key=lambda k: (abdeckung[k], len(box[k])))
        voll = [n for n, a in abdeckung.items() if a >= 1.0]
        ok &= pruefe("warner_eigene_disc_eindeutig", len(voll) == 1,
                     f"vollständig abgedeckt: {voll or 'keine'}"
                     f" (beste: {beste} {abdeckung[beste]:.0%})")
        ergebnis["diese_disc"] = voll[0] if len(voll) == 1 else None

        ergebnis["box"] = {
            name: [{"episode": ep, "mpls": e["mpls"], "quelle": e["quelle"]}
                   for ep, e in sorted(eintraege.items())]
            for name, eintraege in sorted(box.items())
        }

        if ergebnis["diese_disc"]:
            eigene = ergebnis["box"][ergebnis["diese_disc"]]
            for e in eigene:
                e["dauer_s"] = round(dauern.get(e["mpls"], -1), 1)
                e["auf_disc"] = e["mpls"] in dauern
            ergebnis["episoden"] = eigene

            ok &= pruefe(
                "warner_playlists_vorhanden",
                all(e["auf_disc"] for e in eigene),
                "alle Ziel-Playlists existieren auf dieser Disc"
                if all(e["auf_disc"] for e in eigene) else
                "fehlend: " + ", ".join(f"{e['mpls']:05d}"
                                        for e in eigene
                                        if not e["auf_disc"]))
            if dauern:
                falsch = [e for e in eigene if e["auf_disc"] and not
                          (min_ep_s <= e["dauer_s"] <= max_ep_s)]
                ok &= pruefe(
                    "warner_episodenlaenge",
                    not falsch,
                    "alle im Episodenfenster "
                    f"({min_ep_s // 60}-{max_ep_s // 60} min)" if not falsch
                    else "außerhalb: " + ", ".join(
                        f"{e['mpls']:05d}={e['dauer_s']:.0f}s"
                        for e in falsch))
            mpls_liste = [e["mpls"] for e in eigene]
            ok &= pruefe("warner_keine_duplikate",
                         len(mpls_liste) == len(set(mpls_liste)),
                         "jede Playlist nur einmal verwendet"
                         if len(mpls_liste) == len(set(mpls_liste))
                         else "doppelt: " + ", ".join(
                             f"{m:05d}" for m in mpls_liste
                             if mpls_liste.count(m) > 1))
            eps = [e["episode"] for e in eigene]
            if eps != list(range(eps[0], eps[0] + len(eps))):
                ergebnis["warnungen"].append(
                    "Episodennummern nicht lückenlos: "
                    + ", ".join(map(str, eps)))
        else:
            ok = False
        ergebnis["geprueft"] = bool(ok)
        return ergebnis

    # ── Zweig 2: Disney / 20th Century ──────────────────────────────
    benannte = _scan_disney(root)
    if benannte:
        ergebnis["quelle"] = "disney_bin"
        for e in benannte:
            e["dauer_s"] = round(dauern.get(e["mpls"], -1), 1)
            e["auf_disc"] = e["mpls"] in dauern
        ergebnis["benannte"] = benannte
        ok = True
        haupt = [e for e in benannte if e["name"] == "FPL_MainFeature"]
        ok &= pruefe("disney_hauptfilm_benannt", len(haupt) == 1,
                     f"{len(haupt)} Eintrag/Einträge FPL_MainFeature")
        if haupt:
            h = haupt[0]
            ok &= pruefe("disney_hauptfilm_vorhanden", h["auf_disc"],
                         f"{h['mpls']:05d}.mpls")
            if dauern and h["auf_disc"]:
                ok &= pruefe("disney_hauptfilm_laenge",
                             h["dauer_s"] >= 45 * 60,
                             f"{h['dauer_s']:.0f}s")
            narrativ = [e for e in benannte
                        if e["name"] == "FPL_MainFeature_Narrative"
                        and e["auf_disc"]]
            if narrativ and dauern and h["auf_disc"]:
                diff = abs(narrativ[0]["dauer_s"] - h["dauer_s"])
                if diff > 5:
                    ergebnis["warnungen"].append(
                        f"Narrative-Fassung weicht {diff:.0f}s vom "
                        "Hauptfilm ab.")
        ergebnis["geprueft"] = bool(ok)
        return ergebnis

    pruefe("statische_quelle_gefunden", False,
           "weder Warner-*.prop noch bluray_project.bin – Menü verrät "
           "sich nicht statisch (Fallback: Menü-Klick-Maschine/Augencheck)")
    return ergebnis


# ────────────────────────────────────────────────────────────────────────
# Selbsttest mit synthetischen Discs (für die Integration ins Zielprojekt)
# ────────────────────────────────────────────────────────────────────────

def _mpls_bytes(dauer_s: float) -> bytes:
    payload = (b"00001M2TS\x00\x01\x00"
               + struct.pack(">II", 0, int(dauer_s * TICKS_PER_S))
               + b"\x00" * 24)
    item = struct.pack(">H", len(payload)) + payload
    block = struct.pack(">IHHH", 10 + len(item), 0, 1, 0) + item
    head = b"MPLS0200" + struct.pack(">III", 40, 0, 0)
    return head + b"\x00" * (40 - len(head)) + block


def selftest() -> tuple:
    """Baut eine synthetische Warner- und Disney-Disc im Temp-Ordner
    und prüft das Modul dagegen. Liefert (ok, meldungen)."""
    import tempfile
    meldungen = []
    ok = True

    def check(bedingung, text):
        nonlocal ok
        meldungen.append(("OK  " if bedingung else "FEHL") + " " + text)
        if not bedingung:
            ok = False

    with tempfile.TemporaryDirectory() as t:
        # Warner-Fixture: 2 Discs im prop, nur Disc 1 liegt "ein"
        w = Path(t) / "warner"
        (w / "BDMV" / "JAR" / "10001").mkdir(parents=True)
        (w / "BDMV" / "PLAYLIST").mkdir(parents=True)
        (w / "BDMV" / "JAR" / "10001" / "menu_base.prop").write_text(
            "#episode01.playlistNumber=99\n"
            "episode01.type=EpisodeButton\n"
            "episode01.discName=TEST_D1\n"
            "episode01.playlistNumber=61\n"
            "episode01.episodeStringName=1\n"
            "episode02.type=EpisodeButton\n"
            "episode02.discName=TEST_D1\n"
            "episode02.playlistNumber=52\n"
            "episode02.episodeStringName=2\n"
            "episode03.type=EpisodeButton\n"
            "episode03.discName=TEST_D2\n"
            "episode03.playlistNumber=51\n"
            "episode03.episodeStringName=3\n", encoding="utf-8")
        for n in (61, 52):
            (w / "BDMV" / "PLAYLIST" / f"{n:05d}.mpls").write_bytes(
                _mpls_bytes(22 * 60))
        r = analyze_menu_static(w)
        check(r["quelle"] == "warner_prop", "Warner erkannt")
        check(r["geprueft"] is True, "Warner-Prüfkette bestanden")
        check(r["diese_disc"] == "TEST_D1", "eigene Disc erkannt")
        check([e["mpls"] for e in r["episoden"]] == [61, 52],
              "Reihenfolge 61,52 (Kommentarzeile 99 ignoriert)")
        check("TEST_D2" in r["box"], "Box-Info für andere Disc da")

        # Disney-Fixture
        d = Path(t) / "disney"
        (d / "BDMV" / "JAR" / "20001").mkdir(parents=True)
        (d / "BDMV" / "PLAYLIST").mkdir(parents=True)
        name = b"FPL_MainFeature"
        eintrag = (struct.pack(">H", len(name)) + name + b"\x00\x00"
                   + struct.pack(">I", 800))
        (d / "BDMV" / "JAR" / "20001" / "bluray_project.bin").write_bytes(
            b"\x00rauschen" + eintrag + b"\x00mehr")
        (d / "BDMV" / "PLAYLIST" / "00800.mpls").write_bytes(
            _mpls_bytes(107 * 60))
        r = analyze_menu_static(d)
        check(r["quelle"] == "disney_bin", "Disney erkannt")
        check(r["geprueft"] is True, "Disney-Prüfkette bestanden")
        check(r["benannte"] and r["benannte"][0]["mpls"] == 800,
              "FPL_MainFeature -> 00800")

        # Leere Disc -> ehrliches Nichts
        leer = Path(t) / "leer"
        (leer / "BDMV" / "PLAYLIST").mkdir(parents=True)
        r = analyze_menu_static(leer)
        check(r["quelle"] is None and r["geprueft"] is False,
              "keine Quelle -> quelle=None, geprueft=False")
    return ok, meldungen


if __name__ == "__main__":
    import json
    import sys
    args = sys.argv[1:]
    if not args or args[0] == "--selftest":
        ok, meldungen = selftest()
        print("\n".join(meldungen))
        print("Selbsttest:", "BESTANDEN" if ok else "FEHLGESCHLAGEN")
        sys.exit(0 if ok else 1)
    print(json.dumps(analyze_menu_static(args[0]),
                     ensure_ascii=False, indent=2))
