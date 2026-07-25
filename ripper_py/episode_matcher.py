#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
episode_matcher.py - Blu-ray/DVD Disc zu TV-Episoden Matchen
=============================================================

Dieses Skript ordnet Disc-Titel (aus MakeMKV o.ä.) automatisch TV-Episoden zu.
Es verwendet eine Fallback-Kette: Laufzeit-Matching → Fallback-Methoden → Manuelle Auswahl.

NUTZUNG:
    1. TMDB-Zugang in Ultra setzen (DPAPI-geschuetzte Konfiguration) oder fuer
       einen Standalone-Lauf die Umgebungsvariable TMDB_API_KEY verwenden
    2. Suchbegriff eingeben oder direkt search_series() aufrufen
    3. Episoden mit get_episodes() holen
    4. Disc-Titel mit match_episode() matchen

BEISPIEL:
    >>> from episode_matcher import search_series, get_episodes, match_episode
    >>> series_id = search_series("Avatar The Last Airbender")
    >>> episodes = get_episodes(series_id, 1)
    >>> disc_titles = [{"duration": 1380, "name": "Disc 1 Title 01"}]
    >>> for disc in disc_titles:
    ...     result = match_episode(disc, episodes)
    ...     print(result)

DETAILLIERTE EINBINDUNG VON MAKEMKV-DATEN:
    - MakeMKV gibt Duration in Sekunden aus (XXX sec)
    - Einfach den 'duration'-Wert aus der MakeMKV-Textdatei übergeben:
        {"duration": 1380} für 23:00 Minuten
"""

import builtins
import os
import sys
from dataclasses import dataclass
from typing import Optional, List, Dict, Any

try:
    from .core import tmdb as _tmdb
    from .core.config import load_config as _load_config
except ImportError:  # direkter Aufruf: python ripper_py/episode_matcher.py
    from core import tmdb as _tmdb
    from core.config import load_config as _load_config


def _safe_print(*args, **kwargs):
    """Konsolenausgabe auch auf Windows-cp1252; wirft nie."""
    try:
        builtins.print(*args, **kwargs)
    except UnicodeEncodeError:
        try:
            sep = str(kwargs.get("sep", " "))
            end = str(kwargs.get("end", "\n"))
            stream = kwargs.get("file", sys.stdout)
            text = sep.join(str(arg) for arg in args) + end
            encoding = getattr(stream, "encoding", None) or "utf-8"
            stream.write(text.encode(encoding, errors="replace").decode(encoding))
        except Exception:
            pass
    except Exception:
        pass


# Das Legacy-CLI verwendet an vielen Stellen bewusst Symbole. Ein lokaler
# Alias haelt alle bestehenden Aufrufe kompatibel und den Never-throw-Contract.
print = _safe_print

# =============================================================================
# KONFIGURATION
# =============================================================================

TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "").strip()
BASE_URL = "https://api.themoviedb.org/3"
FALLBACK_URL = "https://api.themoviedb.org/3"

# Schwellenwerte für Konfidenz-Bewertung (in Sekunden)
DIFF_HIGH = 5    # < 5 sec = HIGH Konfidenz
DIFF_MEDIUM = 30 # 5-30 sec = MEDIUM Konfidenz
DIFF_AMBIGUOUS = 10  # Wenn zweitbester Match innerhalb 10s = AMBIG

# =============================================================================
# DATENMODELL
# =============================================================================

@dataclass
class MatchResult:
    """
    Ergebnis eines Episoden-Matchings.

    Attribute:
        episode: Dictionary mit Episoden-Daten (number, name, runtime)
        confidence: Konfidenz-Level ("HIGH", "MEDIUM", "LOW")
        diff: Differenz zwischen Disc-Dauer und TMDB-Laufzeit in Sekunden
        method: Verwendete Methode ("runtime", "fallback", "manual")
    """
    episode: Dict[str, Any]
    confidence: str
    diff: float
    method: str = "runtime"

    def __repr__(self) -> str:
        ep_num = self.episode.get("number", "?")
        ep_name = self.episode.get("name", "Unbekannt")
        runtime = self.episode.get("runtime", "N/A")

        conf_emoji = {
            "HIGH": "🟢",
            "MEDIUM": "🟡",
            "LOW": "🔴"
        }.get(self.confidence, "⚪")

        return (
            f"{conf_emoji} [Konfidenz: {self.confidence}] "
            f"Episode {ep_num}: {ep_name} "
            f"(TMDB: {runtime}min, Diff: {self.diff}s) "
            f"[Methode: {self.method}]"
        )


# =============================================================================
# TMDB FUNKTIONEN
# =============================================================================

def _api_credential() -> str:
    """Liest den TMDB-Zugang ohne Hardcoding; wirft nie.

    Ein explizit gesetztes Modulattribut/Environment hat Vorrang. Andernfalls
    wird Ultras bereits DPAPI-entschluesselter Konfigurationswert verwendet.
    """
    try:
        value = str(TMDB_API_KEY or "").strip()
        if not value:
            cfg = _load_config()
            value = str((cfg or {}).get("TmdbApiKey", "") or "").strip()
        if "\r" in value or "\n" in value:
            return ""
        return value
    except Exception:
        return ""

def search_series(name: str) -> Optional[int]:
    """
    Sucht eine Serie auf TMDB und gibt die erste Serien-ID zurück.

    Args:
        name: Suchbegriff für die Serie

    Returns:
        TMDB Serien-ID oder None wenn nicht gefunden

    Example:
        >>> series_id = search_series("Avatar The Last Airbender")
    """
    credential = _api_credential()
    if not credential:
        print("❌ FEHLER: TMDB-Zugang in Ultra oder TMDB_API_KEY setzen!")
        return None

    try:
        best_match = _tmdb.search_tv(credential, name)
        if not isinstance(best_match, dict):
            print(f"❌ Keine Ergebnisse für: '{name}'")
            return None
        series_id = best_match["id"]
        title = best_match.get("name", "Unbekannt")

        print(f"✅ Gefunden: '{title}' (TMDB ID: {series_id})")
        return series_id

    except Exception as e:
        print(f"❌ Netzwerkfehler bei der Suche: {e}")
        return None


def get_episodes(series_id: int, season: int) -> List[Dict[str, Any]]:
    """
    Holt alle Episoden einer Staffel von TMDB.

    Args:
        series_id: TMDB Serien-ID
        season: Staffel-Nummer (1-basiert)

    Returns:
        Liste von Dictionaries mit Episoden-Daten:
        {
            "number": int,      # Episodennummer
            "name": str,        # Episodentitel
            "runtime": int|None # Laufzeit in Minuten (kann None sein)
        }

    Example:
        >>> episodes = get_episodes(series_id, 1)
        >>> for ep in episodes:
        ...     print(f"Ep {ep['number']}: {ep['name']} ({ep['runtime']}min)")
    """
    credential = _api_credential()
    if not credential:
        print("❌ FEHLER: TMDB-Zugang in Ultra oder TMDB_API_KEY setzen!")
        return []

    try:
        data = _tmdb.get_season_details(credential, series_id, season)
        if not isinstance(data, dict):
            return []
        episodes = []
        for ep in data.get("episodes", []):
            episodes.append({
                "number": ep.get("episode_number", 0),
                "name": ep.get("name", "Unbekannt"),
                "runtime": ep.get("runtime")  # Kann None sein!
            })

        print(f"📺 {len(episodes)} Episoden für Staffel {season} geladen")
        return episodes

    except Exception as e:
        print(f"❌ Netzwerkfehler beim Laden der Episoden: {e}")
        return []


# =============================================================================
# METHODE A & B: LAUFZEIT-MATCHING
# =============================================================================

def match_by_runtime(disc_duration_seconds: float, episodes: List[Dict[str, Any]]) -> Optional[MatchResult]:
    """
    Methode A & B: Matcht eine Disc anhand der Laufzeit.

    Konfidenz-Regeln:
    - diff < 5s  = HIGH   (sehr sicher)
    - diff 5-30s = MEDIUM (wahrscheinlich)
    - diff > 30s = LOW    (unsicher)

    Zusätzlich wird Eindeutigkeit geprüft:
    - Wenn der beste Match nur <10s besser als der zweitbeste ist
      -> Konfidenz auf LOW herabstufen (ambivalent)

    Args:
        disc_duration_seconds: Dauer der Disc in Sekunden
        episodes: Liste der TMDB Episoden

    Returns:
        MatchResult oder None wenn kein valides Matching möglich
    """
    if not episodes:
        print("⚠️ Keine Episoden zum Vergleichen")
        return None

    # Nur Episoden mit bekannter Laufzeit verwenden
    valid_episodes = [ep for ep in episodes if ep.get("runtime") is not None]

    if not valid_episodes:
        print("⚠️ Keine Episoden mit bekannter Laufzeit verfügbar")
        return None

    # Berechne Differenzen
    matches = []
    for ep in valid_episodes:
        tmdb_seconds = ep["runtime"] * 60
        diff = abs(disc_duration_seconds - tmdb_seconds)
        matches.append((ep, diff))

    # Sortiere nach Differenz
    matches.sort(key=lambda x: x[1])

    best_ep, best_diff = matches[0]

    # Prüfe auf Eindeutigkeit (Methode B)
    confidence = _calculate_confidence(best_diff, matches)

    return MatchResult(
        episode=best_ep,
        confidence=confidence,
        diff=best_diff,
        method="runtime"
    )


def _calculate_confidence(diff: float, all_matches: List) -> str:
    """
    Berechnet die Konfidenz basierend auf Differenz und Eindeutigkeit.

    Args:
        diff: Differenz des besten Matches in Sekunden
        all_matches: Liste aller (episode, diff) Tupel

    Returns:
        "HIGH", "MEDIUM" oder "LOW"
    """
    # Basis-Konfidenz aus Differenz
    if diff < DIFF_HIGH:
        base_conf = "HIGH"
    elif diff < DIFF_MEDIUM:
        base_conf = "MEDIUM"
    else:
        base_conf = "LOW"

    # Eindeutigkeits-Prüfung (Methode B)
    if len(all_matches) >= 2:
        second_best_diff = all_matches[1][1]
        # Ist der zweitbeste zu nah am besten?
        if (second_best_diff - diff) < DIFF_AMBIGUOUS:
            print(f"   ⚠️ Ambivalenter Match: Bester={diff}s, Zweitbester={second_best_diff}s → LOW")
            return "LOW"

    return base_conf


# =============================================================================
# METHODE C: FALLBACK (Stub)
# =============================================================================

def match_by_dvdcompare(disc_data: Dict[str, Any], episodes: List[Dict[str, Any]]) -> MatchResult:
    """
    Methode C: Platzhalter für DVD/VOB Vergleich (z.B. via dvdcompare.net).

    HINWEIS: Diese Funktion ist ein Stub!
    Hier könnte später eine echte Implementierung folgen, die:
    - Disc-Metadaten aus VOB-Dateien extrahiert
    - Szenenwechsel-Muster vergleicht
    - Oder eine externe Datenbank like dvdcompare.net abfragt

    Args:
        disc_data: Dictionary mit Disc-Informationen
        episodes: Liste der TMDB Episoden

    Returns:
        LOW Konfidenz MatchResult als Fallback
    """
    print("   📦 Methode C (DVD-Vergleich) nicht verfügbar → LOW Konfidenz")
    return MatchResult(
        episode={"number": 0, "name": "UNBEKANNT", "runtime": None},
        confidence="LOW",
        diff=-1,
        method="dvdcompare_fallback"
    )


# =============================================================================
# METHODE D: MANUELLE BESTÄTIGUNG
# =============================================================================

def manual_confirm(disc_title: Dict[str, Any], episodes: List[Dict[str, Any]]) -> MatchResult:
    """
    Methode D: Manuelle Bestätigung durch den Benutzer.

    Zeigt eine nummerierte Liste aller Episoden und lässt den Benutzer wählen.

    Args:
        disc_title: Dictionary mit Disc-Info (mindestens "duration")
        episodes: Liste der TMDB Episoden

    Returns:
        HIGH Konfidenz MatchResult mit der gewählten Episode
    """
    disc_name = disc_title.get("name", "Unbekannte Disc")
    disc_dur = disc_title.get("duration", 0)
    disc_min = int(disc_dur // 60)
    disc_sec = int(disc_dur % 60)

    print(f"\n{'='*60}")
    print(f"🔍 MANUELLE AUSWAHL für: {disc_name}")
    print(f"   Dauer: {disc_min:02d}:{disc_sec:02d} ({disc_dur} Sekunden)")
    print(f"{'='*60}")
    print("\nEpisoden:")
    print("-" * 40)

    for ep in episodes:
        ep_num = ep.get("number", "?")
        ep_name = ep.get("name", "Unbekannt")
        ep_runtime = ep.get("runtime")

        if ep_runtime:
            print(f"  [{ep_num:02d}] {ep_name} ({ep_runtime}min)")
        else:
            print(f"  [{ep_num:02d}] {ep_name} (Laufzeit unbekannt)")

    print("-" * 40)
    print("[  0] Abbrechen (kein Match)")
    print(f"{'='*60}\n")

    # Validiere Eingabe
    max_ep = max(ep["number"] for ep in episodes) if episodes else 0

    while True:
        try:
            choice = input("Nummer eingeben: ").strip()
            ep_num = int(choice)

            if ep_num == 0:
                print("❌ Auswahl abgebrochen")
                return MatchResult(
                    episode={"number": 0, "name": "KEIN MATCH", "runtime": None},
                    confidence="LOW",
                    diff=-1,
                    method="manual_cancel"
                )

            if 1 <= ep_num <= max_ep:
                break
            else:
                print(f"⚠️ Bitte eine Nummer zwischen 1 und {max_ep} eingeben")
        except ValueError:
            print("⚠️ Bitte eine gültige Nummer eingeben")

    # Finde gewählte Episode
    selected_ep = next((ep for ep in episodes if ep["number"] == ep_num), episodes[0])

    print(f"✅ Ausgewählt: Episode {ep_num} - {selected_ep['name']}")

    return MatchResult(
        episode=selected_ep,
        confidence="HIGH",
        diff=0,
        method="manual"
    )


# =============================================================================
# FALLBACK-KETTE: MATCH_EPISODE
# =============================================================================

def match_episode(disc_title: Dict[str, Any], episodes: List[Dict[str, Any]]) -> MatchResult:
    """
    Hauptfunktion: Führt das Matching für einen Disc-Titel durch.

    Verwendet eine Fallback-Kette:
    1. Methode A/B: Laufzeit-Matching → wenn HIGH → fertig
    2. Methode C: DVD-Vergleich (Stub) → gibt LOW zurück
    3. Methode D: Manuelle Bestätigung

    Args:
        disc_title: Dictionary mit mindestens {"duration": seconds}
                    Optional: {"name": "Titel"}
        episodes: Liste der TMDB Episoden

    Returns:
        MatchResult mit der gematchten Episode

    Example:
        >>> disc = {"duration": 1380, "name": "Title 01"}
        >>> result = match_episode(disc, episodes)
        >>> print(result)
    """
    disc_name = disc_title.get("name", "Unbekannte Disc")
    disc_duration = disc_title.get("duration", 0)

    print(f"\n📀 Verarbeite Disc: {disc_name} ({disc_duration}s)")

    # === METHODE A/B: LAUFZEIT-MATCHING ===
    print("   🔄 Versuche Laufzeit-Matching (Methode A/B)...")
    runtime_result = match_by_runtime(disc_duration, episodes)

    if runtime_result:
        if runtime_result.confidence == "HIGH":
            print(f"   ✅ HIGH Konfidenz erreicht → Episode {runtime_result.episode['number']}")
            return runtime_result
        else:
            print(f"   ⚠️ Nur {runtime_result.confidence} Konfidenz → weiter gehts...")
    else:
        print("   ❌ Kein Laufzeit-Match möglich")

    # === METHODE C: FALLBACK ===
    print("   🔄 Versuche DVD-Vergleich (Methode C)...")
    fallback_result = match_by_dvdcompare(disc_title, episodes)

    if fallback_result.confidence == "HIGH":
        return fallback_result
    # Auch wenn LOW, versuchen wir trotzdem manuell

    # === METHODE D: MANUELLE BESTÄTIGUNG ===
    print("   🔄 Manuelle Bestätigung erforderlich (Methode D)...")
    return manual_confirm(disc_title, episodes)


# =============================================================================
# BATCH-VALIDIERUNG
# =============================================================================

def validate_disc(all_matches: List[MatchResult]) -> str:
    """
    Validiert alle Matches einer Disc auf Konflikte.

    Prüft ob dieselbe Episode mehrfach zugeordnet wurde
    (was ein Fehler wäre).

    Args:
        all_matches: Liste aller MatchResult Objekte einer Disc

    Returns:
        "OK" wenn keine Konflikte, "CONFLICT" wenn Duplikate gefunden
    """
    if not all_matches:
        return "OK"

    # Zähle Episoden-Nummern
    episode_counts: Dict[int, int] = {}

    for result in all_matches:
        ep_num = result.episode.get("number", 0)
        if ep_num > 0:  # Ignoriere "kein Match"
            episode_counts[ep_num] = episode_counts.get(ep_num, 0) + 1

    # Finde Duplikate
    conflicts = [ep for ep, count in episode_counts.items() if count > 1]

    if conflicts:
        print(f"❌ KONFLIKT: Episode(n) {conflicts} mehrfach zugeordnet!")
        return "CONFLICT"

    return "OK"


# =============================================================================
# HILFSFUNKTIONEN FÜR DISPLAY
# =============================================================================

def print_all_matches(matches: List[MatchResult]) -> None:
    """
    Formatiert alle Matches hübsch aus.
    """
    print("\n" + "=" * 70)
    print("📋 ERGEBNISSE")
    print("=" * 70)

    for i, result in enumerate(matches, 1):
        ep = result.episode
        print(f"\n{i}. {result}")

    print("\n" + "-" * 70)
    print(f"Zusammenfassung: {len(matches)} Episoden verarbeitet")


# =============================================================================
# DEMO / HAUPTPROGRAMM
# =============================================================================

if __name__ == "__main__":
    print("""
╔══════════════════════════════════════════════════════════════════════╗
║           EPISODE MATCHER - Demo / Haupttest                         ║
║           Blu-ray/DVD Disc → TV Episode Matchen                      ║
╚══════════════════════════════════════════════════════════════════════╝
    """)

    # ==========================================================================
    # HINWEISE ZUR KONFIGURATION
    # ==========================================================================
    if not _api_credential():
        print("""
⚠️  WICHTIG: Bitte den TMDB-Zugang setzen!

    1. Registriere dich auf https://www.themoviedb.org/
    2. Fordere einen API Key an (Settings → API)
    3. Speichere ihn in Ultra (DPAPI-geschützt) oder setze für diesen
       Standalone-Lauf die Umgebungsvariable TMDB_API_KEY.

    Demo läuft trotzdem mit Beispieldaten durch.
        """)

    # ==========================================================================
    # BEISPIEL-SERIE UND EPISODEN
    # ==========================================================================
    print("\n📺 Lade Demo-Daten...")

    # Simulierte TMDB-Daten für einen Demo
    # In echtem Einsatz: episodes = get_episodes(series_id, staffel)
    demo_episodes = [
        {"number": 1, "name": "Der Junge in den Felsen", "runtime": 22},
        {"number": 2, "name": "Meister Appa", "runtime": 24},
        {"number": 3, "name": "Die Höhle des Beneideten", "runtime": 23},
        {"number": 4, "name": "Der König der Omashu", "runtime": 24},
        {"number": 5, "name": "Der Krieger des Ostens", "runtime": 24},
        {"number": 6, "name": "Die Entführten", "runtime": 23},
        {"number": 7, "name": "Die Entflamten", "runtime": 24},
        {"number": 8, "name": "Der Hirte", "runtime": 24},
        {"number": 9, "name": "Das Phantom", "runtime": 23},
        {"number": 10, "name": "Ein stürmischer Tag", "runtime": 24},
    ]
    print(f"   ✅ {len(demo_episodes)} Demo-Episoden geladen")

    # ==========================================================================
    # BEISPIEL DISCS (typisch von MakeMKV)
    # ==========================================================================
    # In echtem Einsatz: Disc-Titel aus MakeMKV-Log auslesen
    # MakeMKV gibt Duration in Sekunden aus: "XXX sec"
    #
    # TYPISCHES MAKEMKV FORMAT:
    #   Title 00001.mkv, 0:22:37 duration, ...
    #   Title 00002.mkv, 0:24:05 duration, ...
    #
    # Hier als Beispiel-Disc-Liste:
    demo_discs = [
        {"duration": 1362, "name": "Title 01"},  # ~22:42min → Ep 1 (22min) → diff ~42s → MEDIUM
        {"duration": 1442, "name": "Title 02"},  # ~24:02min → Ep 2 (24min) → diff ~2s → HIGH!
        {"duration": 1385, "name": "Title 03"},  # ~23:05min → Ep 3 (23min) → diff ~5s → MEDIUM
        {"duration": 1445, "name": "Title 04"},  # ~24:05min → Ep 4 (24min) → diff ~5s → MEDIUM
        {"duration": 1442, "name": "Title 05"},  # ~24:02min → Ep 5 (24min) → diff ~2s → HIGH!
    ]
    print(f"   ✅ {len(demo_discs)} Demo-Disc-Titel geladen")

    # ==========================================================================
    # LAUFZEIT-MATCHING TESTEN
    # ==========================================================================
    print("\n" + "=" * 70)
    print("🧪 TEST: Laufzeit-Matching (ohne manuelle Eingabe)")
    print("=" * 70)

    test_results: List[MatchResult] = []

    for disc in demo_discs[:3]:  # Nur die ersten 3 für Demo
        disc_duration = disc["duration"]

        # Direktes Runtime-Matching (Methode A/B)
        result = match_by_runtime(disc_duration, demo_episodes)

        if result:
            print(f"\n📀 Disc: {disc['name']} ({disc_duration}s)")
            print(f"   {result}")
            test_results.append(result)
        else:
            print(f"\n📀 Disc: {disc['name']} → Kein Match möglich")

    # ==========================================================================
    # BATCH-VALIDIERUNG
    # ==========================================================================
    print("\n" + "=" * 70)
    print("🔍 BATCH-VALIDIERUNG")
    print("=" * 70)

    status = validate_disc(test_results)
    print(f"\nStatus: {'✅ OK' if status == 'OK' else '❌ KONFLICT'}")

    # ==========================================================================
    # ANLEITUNG FÜR ECHTE NUTZUNG
    # ==========================================================================
    print("\n" + "=" * 70)
    print("📘 ANLEITUNG FÜR ECHTE NUTZUNG")
    print("=" * 70)
    print("""
So nutzt du das Skript mit echten MakeMKV-Daten:

1. API-ZUGANG SETZEN:
   In Ultra speichern oder Umgebungsvariable TMDB_API_KEY setzen.

2. SERIE SUCHEN UND EPISODEN HOLEN:

   >>> series_id = search_series("Avatar The Last Airbender")
   >>> episodes = get_episodes(series_id, 1)

3. DISCS AUS MAKEMKV PARSEN (Beispiel):

   disc_titles = []
   with open("makemkv_output.txt") as f:
       for line in f:
           if "duration" in line:
               # Zeile parsen: "Title 00001.mkv, 0:22:37 duration"
               parts = line.split(",")
               duration_str = parts[1].split("duration")[0].strip()
               # "0:22:37" → Sekunden
               h, m, s = map(int, duration_str.split(":"))
               duration_sec = h * 3600 + m * 60 + s
               disc_titles.append({"duration": duration_sec})

4. MATCHING DURCHFÜHREN:

   results = []
   for disc in disc_titles:
       result = match_episode(disc, episodes)
       results.append(result)

   print_all_matches(results)

5. KONFLIKTE PRÜFEN:

   status = validate_disc(results)
   if status == "CONFLICT":
       print("⚠️ Bitte Konflikte manuell lösen!")

Viel Erfolg! 🎉
    """)
