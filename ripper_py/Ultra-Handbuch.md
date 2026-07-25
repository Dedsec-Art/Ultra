# Ultra – Handbuch & Funktionsübersicht

Stand: Juni 2026. Diese Datei beschreibt **alles, was das Tool kann** und **was jede
Einstellung bewirkt** – damit nichts in Vergessenheit gerät.

---

## 1. Was das Tool macht

Ultra liest Blu-rays, DVDs und gemountete ISO-Images über **MakeMKV**
ein, erkennt automatisch Film/Serie/Anime, bestimmt bei Serien die **richtige
Episodenreihenfolge**, rippt verlustfrei nach **MKV** und legt alles in einer
Ordnerstruktur ab, die **Jellyfin** (bzw. Plex/Kodi) sofort versteht. Metadaten und
Cover werden eingebettet, Spuren aufgeräumt und das Ergebnis geprüft.

**Typischer Ablauf:** Disc/ISO einlegen → automatischer Scan → Titel/Serie erkannt →
Reihenfolge bestimmt & gegengeprüft → rippen → Spuren nachbearbeiten → verifizieren →
(optional) nächste Disc.

---

## 2. Betriebsarten

| Modus | Wofür | Besonderheit |
|---|---|---|
| **Film** | Spielfilme | Wählt den Hauptfilm (längster Titel), Ordner `Name (Jahr)`. |
| **Serie** | TV-Serien | Episoden-Erkennung + Reihenfolge-Logik, `S01E01`-Benennung. |
| **Anime** | Anime-Serien | Wie Serie, zusätzlich Body-Clip-Reihenfolge (geteiltes OP/ED), AniList-Abgleich. |

---

## 3. Der Ablauf Schritt für Schritt

1. **Scan** – MakeMKV liest die Disc. Live-Fortschritt im Log; Timeout konfigurierbar.
2. **Erkennen** – Titel/Serie wird gegen **TMDB** (Filme/Serien) bzw. **AniList**
   (Anime) abgeglichen; bei mehreren Treffern automatische Auswahl per Scoring.
3. **Reihenfolge** (nur Serie/Anime) – mehrere unabhängige Methoden bestimmen die
   Episodenfolge, ein **Konsens-Check** vergleicht sie (siehe Abschnitt 6).
4. **Rippen** – verlustfreier Remux mit den gewählten Audio-/Untertitelspuren.
5. **Metadaten** – Titel, Jahr, Episodentitel, Cover als Attachment werden eingebettet.
6. **Nachbearbeitung** – Forced-Untertitel flaggen, Standard-Audiospur setzen,
   optional PGS→SRT (Abschnitt 5, Karte „Nachbearbeitung").
7. **Verifikation** – Laufzeit- und Spur-Prüfung, optional gründlicher Decode-Test.
8. **Weiter** – Disc auswerfen, bei Serien ggf. nächste Disc (oder unbeaufsichtigt).

---

## 4. Menüs

### Datei
- **ISO öffnen…** – ein ISO-Image mounten und scannen.
- **Ausgabe-Ordner…** – Zielordner wählen.
- **Einstellungen… (Strg+,)** – der große Einstellungsdialog (Abschnitt 5).
- **Beenden.**

### Disc
- **Erneut scannen (F5)** – aktuelle Disc/ISO neu einlesen.
- **Disc auswerfen (Strg+E).**

### Tools
- **Rip-Verlauf** – Liste der bisher gerippten Dateien.
- **🖼 Kontaktabzug** – Standbild-Raster aller Episoden (Reihenfolge-Kontrolle).
- **📊 Disc-Info / Qualität** – Codecs, Auflösung, Bitrate des gewählten Titels.
- **🎁 Aussortierte Extras als Specials (S00) rippen.**
- **✂ Lange Datei in Episoden aufteilen (Play-All)** – einen „alle Folgen am
  Stück"-Titel automatisch in Einzelfolgen schneiden.
- **🗣 Episoden per Dialog erkennen (Whisper, kostenlos)** – externes `mkv-match`
  erkennt Folgen am gesprochenen Text.
- **🧠 Folgen per Inhalt prüfen (tvidentify · Gemini)** – Untertitel-OCR + KI ordnet
  Folgen zu und kann umbenennen (siehe `tvidentify_setup.md`).
- **➕ / 📋 Warteschlange** – Batch-Modus: mehrere Rips nacheinander.
- **🛡 MakeMKV: Custom-Java setzen** – für manche BD+/AACS-geschützten Discs nötig.
- **📄 Log-Datei / settings.conf öffnen.**

### VLC (Absicherung & experimentelle Reihenfolge-Werkzeuge)
- Quelle/Ergebnis in VLC prüfen, Notfall-Rip mit VLC.
- 🩺 **Disc-Reihenfolge diagnostizieren (ohne Rippen)** – zeigt, was jede Methode
  liefert, plus Konsens.
- 🧩 **Disc-Struktur analysieren (Kandidaten + Manifest, ohne Rippen)** – bildet
  Episoden-Kandidaten (Dauer-Prior, Duplikat-Aussonderung, Play-All, Segment-Maps)
  und schreibt `output/<disc_id>/disc_manifest.json` + `playlist_candidates.json`
  (Pipeline Phase 1a; auch ohne GUI: Ordner auf `BDMV analysieren.bat` ziehen).
- 📀 **Serien: DVD-Reihenfolge (TMDB) ein/aus.**
- 🔬 **Mit bdpl-Tool gegenchecken.**
- Weitere experimentelle Leser (Menü-Navigation, BD-J/BDJO, Segment-Analyse).

---

## 5. Alle Einstellungen (Datei → Einstellungen)

Gruppiert wie im Dialog. In Klammern der interne Schlüssel und der Standardwert.

### 🛠 Programme & Pfade
- **MakeMKV-Pfad** (`MakeMKVPath`, leer=auto) – `makemkvcon64.exe`.
- **mkvmerge-Pfad** (`MkvMergePath`) – für den verlustfreien Remux.
- **mkvpropedit-Pfad** (`MkvPropPath`) – für Metadaten **und** Spur-Flags (Forced/Standard).
- **VLC-Pfad** (`VlcPath`) – Vorschau/Absicherung.
- **ffmpeg-Pfad** (`FfmpegPath`) – Vorschaubilder **und** der gründliche Decode-Test.

### 📁 Ausgabe
- **Ausgabe-Ordner** (`OutputFolder`) – Zielverzeichnis.
- **Episoden pro Disc** (`EpPerDisc`, `6`) – nur zur Berechnung der Start-Episode.
- **Mindest-Titellänge Sek.** (`MinLength`, `0`) – blendet zu kurze Fake-Playlists beim
  Scan aus; `0` = aus.
- **Ordner-Format** (`FolderFormat`, `Jellyfin`) – `Jellyfin` / `Plex` / `Kodi` /
  `Custom`. Bei Custom greift `CustomPattern`.
- **Sprache** (`Language`, `de`) – Oberflächensprache `de`/`en`.

### 🔑 Schlüssel (API)
- **TMDB API-Key** (`TmdbApiKey`) – für Titel, Cover, Episodenlisten und DVD-Order.
  Kostenlos auf themoviedb.org.
- **MakeMKV Beta-Key** (`BetaKey`) – optionaler aktueller Beta-Schlüssel.

### ✔ Optionen
- **Auto-Start bei Disc-Einlage** (`AutoStart`, `1`) – scannt automatisch, sobald eine
  Disc/ISO erkannt wird.
- **Disc auswerfen nach Rip** (`AutoEject`, `0`).
- **SRT aus MKV extrahieren** (`ExtractSrt`, `0`).
- **Reihenfolge automatisch vom bdpl-Tool holen** (`UseBdplOrder`, `1`).
- **Extras nach Auto-Rip als Specials (S00) mitrippen** (`RipSpecials`, `0`).
- **Vorhandene Folgen im Auto-Rip überspringen** (`SkipExisting`, `1`).
- **Ton bei Fertigstellung** (`NotifySound`, `1`).

### 🧠 Inhaltsprüfung (tvidentify · Gemini)
- **Google-Gemini API-Key** (`GoogleApiKey`) – kostenlos via Google AI Studio.
- **Gemini-Modell** (`TvIdentifyModel`, `gemini-2.5-flash`).
- **tvidentify-Befehl** (`TvIdentifyCmd`, leer = `python -m tvidentify.batch_identifier`).
- **Automatisch nach unsicherem Auto-Rip prüfen** (`TvIdentify`, `0`).
- *Nur in der Konfig (erweitert):* `TvIdentifyProvider` (`google`/`openai`/`perplexity`),
  `TvIdentifyOcr` (`tesseract`/`ollama`).
- Details & einmalige Einrichtung: **`tvidentify_setup.md`**.

### 🎚 Nachbearbeitung (Spuren · Prüfung · Auto)
- **Forced-Untertitel automatisch flaggen** (`ForceSubFlag`, `1`) – setzt das
  Forced-Flag bei Spuren, die die Disc als forced markiert oder „forced/erzwungen" im
  Namen tragen. Konservativ: flaggt nie eine normale Vollspur.
- **Standard-Audiospur auf bevorzugte Sprache setzen** (`AudioCleanup`, `1`) – wählt die
  erste Nicht-Kommentar-Spur in der bevorzugten Sprache als Standard.
- **Bevorzugte Audiosprachen** (`PreferAudioLang`, `de,ger,deu,en,eng,ja,jpn`) – Reihen-
  folge zählt; erste vorhandene gewinnt. Für Anime-Original z. B. `ja,jpn,de` setzen.
- **Gründlicher Decode-Test nach dem Rip** (`DeepVerify`, `0`) – ffmpeg dekodiert die
  ganze Datei und meldet Korruption. Sehr gründlich, aber **langsam** → standardmäßig aus.
- **Voll unbeaufsichtigt – keine Dialoge** (`UnattendedMode`, `0`) – Auto-Rip ohne jede
  Rückfrage: rippen → auswerfen → auf nächste Disc/ISO warten → automatisch weiter.
- **PGS→SRT-Tool** (`PgsToSrtCmd`, leer) – optionaler Befehl/Pfad zu einem externen
  PGS→SRT-Konverter (z. B. PgsToSrt). Platzhalter `{input}` wird durch die MKV ersetzt,
  sonst angehängt. Leer = aus.

---

## 6. Die Episoden-Reihenfolge-Logik (Serie/Anime)

Das ist das Herzstück. Mehrere **unabhängige** Methoden bestimmen die Folge:

1. **index.bdmv** – Titelreihenfolge aus der Disc-Index-Tabelle.
2. **Menü (HDMV)** – aus der Menü-Navigation gelesen.
3. **Play-All** – Segmentplan einer „alle Folgen"-Playlist.
4. **Body-Clip** – ignoriert geteiltes Intro/Outro (wichtig bei Anime).
5. **First-Clip / m2ts-Reihenfolge** – als Rückfall.
6. **bdpl-Tool** (optional) und **TMDB DVD-Order**.

Ein **Konsens-Check** vergleicht die Methoden:
- **Bestätigt** – mehrere stimmen überein → Reihenfolge wird (falls nötig) automatisch
  darauf korrigiert und gemerkt.
- **Unsicher** – Methoden widersprechen sich → Warnung; hier greift optional die
  **tvidentify/Gemini-Inhaltsprüfung** automatisch (wenn aktiviert).
- **Ungeprüft** – nur eine Methode verfügbar.

Zusätzlich als Absicherung am Inhalt: **Whisper** (`mkv-match`, am Dialog) und
**tvidentify** (Untertitel-OCR + Gemini). Gemerkte Reihenfolgen gelten auch über
mehrere Discs einer Serie hinweg.

---

## 7. Externe Werkzeuge – was wofür

| Werkzeug | Wofür | Pflicht? |
|---|---|---|
| **MakeMKV** | Disc/ISO einlesen & rippen | **Ja** |
| **MKVToolNix** (mkvmerge/mkvpropedit) | Remux, Metadaten, Spur-Flags | **Ja** |
| **TMDB-Key** | Titel, Cover, Episodenlisten, DVD-Order | Sehr empfohlen |
| **ffmpeg/ffprobe** | Vorschaubilder, Laufzeit-/Decode-Prüfung | Empfohlen |
| **VLC** | Vorschau, Notfall-Rip | Optional |
| **mkv-match** | Whisper-Episodenerkennung | Optional |
| **tvidentify + Tesseract + Gemini-Key** | Inhalts-Episodenerkennung | Optional |
| **PgsToSrt o. ä.** | PGS→SRT (Bild→Text-Untertitel) | Optional |

---

## 8. Empfohlene Standard-Konfiguration

- TMDB-Key eintragen, Ausgabe-Ordner setzen, Format **Jellyfin**.
- Optionen: Auto-Start **an**, Vorhandene überspringen **an**, Ton **an**.
- Nachbearbeitung: Forced-Flag **an**, Audio-Standard **an**, bevorzugte Sprache nach
  Geschmack (Filme/Serien `de…`, Anime `ja,jpn,de…`).
- Decode-Test nur bei Verdacht auf Lesefehler einschalten (langsam).
- Unbeaufsichtigt nur für Stapelbetrieb über viele Discs.
- tvidentify/Gemini optional, wenn dir die Reihenfolge wichtig ist (siehe Setup-Datei).

---

## 9. Wo was gespeichert wird

Alle Dateien liegen neben dem Programm (bzw. im `ripper_py`-Ordner):
- **`ripper_config.ini`** – alle Einstellungen.
- **`disc_orders.json`** – gemerkte Episodenreihenfolgen pro Disc.
- **`rip_history.json`** – Verlauf der Rips.
- **`progress.json`** – laufender Auto-Rip-Fortschritt.
- **`startup_log.txt` / `error.log`** – Protokolle.
- **`output/<disc_id>/`** – Artefakte der Struktur-Analyse (`disc_manifest.json`,
  `playlist_candidates.json`; siehe `..\docs\` für die Pipeline-Dokumente).

---

## 10. Troubleshooting (Kurz)

| Symptom | Wahrscheinliche Ursache / Lösung |
|---|---|
| Disc startet/scant nicht | Timeout zu kurz bei riesigen Discs → erneut scannen; MakeMKV-Java setzen (Tools). |
| „Reihenfolge unsicher" | Per Vorschau/Kontaktabzug prüfen oder tvidentify/Gemini laufen lassen. |
| Erste Folge ist nicht Folge 1 | Reihenfolge diagnostizieren (VLC-Menü) oder Inhaltsprüfung. |
| Falsche Standard-Tonspur | `Bevorzugte Audiosprachen` anpassen; `AudioCleanup` muss an sein. |
| Forced-Untertitel fehlt | Nur erkennbar, wenn Disc sie als forced markiert/benennt (bewusst konservativ). |
| Untertitel sind Bilder (nicht durchsuchbar) | PGS→SRT-Tool eintragen (Karte Nachbearbeitung). |
| Datei evtl. unvollständig | Decode-Test (gründlich) einschalten und erneut prüfen. |

---

*Verwandte Dateien: `tvidentify_setup.md` (Inhalts-Episodenerkennung einrichten) ·
`..\docs\` (Pipeline-Dokumente: Fahrplan, Brief, Agent-Contract, Entscheidungen) ·
`..\BDMV analysieren.bat` (Struktur-Analyse) · `..\Disc identifizieren.bat`
(Phase-1b-Kette: Kandidaten → Erwartung → Identität → confirmed/flagged).*
