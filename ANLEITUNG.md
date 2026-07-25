# Ultra – Anleitung

**Sprache:** Deutsch · [English](ANLEITUNG.en.md)

Kurzer Spickzettel, wie Ultra bedient wird.

> **Hinweis zum Start:** Direkt nach dem Doppelklick erscheint ein kleines
> „Ultra"-Startfenster; das Hauptfenster folgt mit der Quelle-Ansicht, die
> übrigen Bereiche laden unsichtbar im Hintergrund nach. Fenstergröße und
> -position werden beim Schließen gemerkt.

## Starten

- **Beim ersten Mal: `Ultra setup.bat`** — akzeptiert nur Python 3.10–3.14,
  legt die isolierte Umgebung `.venv` an und installiert ausschließlich die
  exakt gepinnten, per SHA-256 geprüften Pakete aus
  `ripper_py\requirements.lock`.
- **Ultra starten.bat** — startet das Programm normal (ohne schwarzes Fenster).
- **Ultra DEBUG.bat** — startet mit schwarzem Konsolenfenster; dort erscheinen Fehler­meldungen. Diese Version nutzen, wenn etwas klemmt.

Ultra erzwingt automatisch genau **eine Instanz pro Windows-Benutzer**, auch
über lokale und RDP-Sitzungen hinweg. Ein zweiter Start wird sicher abgewiesen,
damit er keinen laufenden Rip als Absturz behandeln kann.

## Die neue Oberfläche (Ultra-Design)

Links sitzt die **Sidebar** mit den Bereichen **Quelle · Titel · Aktiver Rip ·
Warteschlange · Verlauf · Einstellungen** (unten die Laufwerks-Karte mit der
drehenden Disc). Oben rechts im Header: **⏹ Stopp** (bricht Scan/Rip jederzeit ab),
der **Hell/Dunkel-Knopf** (wechselt sofort zwischen den Designs, wird gemerkt)
und der **Werkzeuge-Button** mit allen Werkzeugen (Datei · Disc · Tools ·
VLC) — dort stecken alle Spezialfunktionen wie früher in der Menüleiste.

Alle Hauptaktionen verwenden ein gemeinsames Designsystem mit sichtbarem
Tastaturfokus, semantischen Statusfarben und mindestens 40 px hohen
Standard-Controls. Mit **Alt+1 bis Alt+6** wechselst du direkt zwischen den
Bereichen. In den Einstellungen stehen **System/Hell/Dunkel**, 90–150 %
Oberflächen-Skalierung und **Bewegung reduzieren** zur Wahl.

### Sprache umstellen

Unter **Einstellungen → Erscheinungsbild → Sprache** kannst du zwischen
**Deutsch** und **Englisch** wählen. Nach **Speichern** werden bereits sichtbare
Bereiche sofort aktualisiert; die Auswahl gilt auch beim nächsten Start.
Fachwerte, Mediennamen, Metadaten, Sprachcodes und die Reihenfolge-Erkennung
bleiben davon unverändert.

## Der typische Ablauf

1. **Disc einlegen** — das Laufwerk steht in der Sidebar-Karte unten (wird meist automatisch gefunden).
2. In **Quelle** den **Modus wählen**: **Film**, **Serie** oder **Anime**.
3. **🔍 Titel einlesen** klicken (oben rechts). Ultra liest die Disc, füllt Name/Staffel/Disc-Nummer automatisch und springt zur **Titel-Auswahl**.
4. Bei Serie/Anime werden die **Episodentitel** automatisch geladen:
   - **Serie:** über TMDB (deutsche Titel).
   - **Anime:** über AniList; findet AniList nichts (z. B. Tippfehler auf der Disc), wird automatisch über MyAnimeList weitergesucht. Bei mehreren Treffern erscheint eine Auswahl — die richtige Staffel wählen (z. B. „Tokyo Ghoul √A" = Staffel 2).
5. **Spuren wählen:** in der **Titel-Auswahl** unter *Audiospuren* und *Untertitel* die gewünschten Haken setzen. Die Auswahl wird für alle weiteren Episoden **und** beim nächsten Start gemerkt.
6. **▶ Rip starten** (eine Episode, Leiste unten) oder **⏩ Auto** (ganze Disc, siehe unten). Während des Rips zeigt **Aktiver Rip** Fortschritt, Geschwindigkeit und das Protokoll.

## Felder in „Quelle"

- **Name** — Serien-/Filmname (wird aus dem Disc-Namen vorgeschlagen, kann überschrieben werden).
- **Jahr** — optional, hilft TMDB bei der Suche.
- **Staffel / Episode / Disc** — werden aus dem Disc-Namen erkannt (z. B. „Season 2 Disc 1", „S2 P1", „2-1"). Bei Bedarf von Hand anpassen.
- **🔍 TMDB-Suche / AniList** — manuelle Suche, falls die automatische nicht passt.
- **↺ vom Disc-Namen** — füllt Name/Jahr erneut aus dem Disc-Namen.
- **EP-Titel** — Titel der aktuellen Episode (wird automatisch gesetzt).
- **Ausgabeordner / Profil** — Zielordner und Schnell-Profile (z. B. „Serie klein (NVENC)"). Darunter die Vorschau des fertigen Dateipfads.

## Titel-Liste & „Alle Titel anzeigen"

Standardmäßig zeigt Ultra nur die **echten Episoden** (Extras, Bonus und „Alles abspielen"-Playlists werden automatisch herausgefiltert).

Haken bei **„Alle Titel anzeigen"** setzen, wenn du wirklich *jede* Playlist sehen willst — z. B. um ein Extra zu rippen oder eine Episode selbst auszuwählen.

## Details-Karte: was wird gespeichert?

In der **Titel-Auswahl** (unter Audio/Untertitel) zeigt die Karte
**„Details – wird in die MKV gespeichert"** alle Eigenschaften aus dem
TMDB-/AniList-Abgleich: Titel, Jahr, Genre, Beschreibung, Regie, Schauspieler,
Bewertung, Studio, Land, Originaltitel, Episodentitel, Cover, Gesamtbitrate
und die Windows-Details-Datei (.xmp).

- **✕** vor einem Feld = wird beim Rippen **nicht** gespeichert (die Wahl wird
  dauerhaft gemerkt). „Alle wiederherstellen" holt alles zurück.
- Ganz unten stehen auch die **technischen Herkunfts-Felder**, die MakeMKV/
  mkvmerge sonst automatisch hineinschreiben: **Erstellt-mit-Programm**
  („Writing/Muxing application"), **Kodier-Datum**, **Spur-Namen** und
  **Track-Statistik**. Auch die lassen sich mit ✕ entfernen — das
  Erstell-Programm wird dabei längenerhaltend aus dem Header getilgt,
  die Datei bleibt zu 100 % gültig und die Streams byte-identisch.
- **🔒 1:1-Garantie:** Die gewählten Video-, Audio- und Untertitelstreams
  bleiben **byte-identisch zu ihren Quellstreams** und werden im 1:1-Workflow
  nie neu kodiert. Alle Details liegen nur im Container-Kopf (mkvpropedit)
  bzw. in der .xmp-Datei daneben — an den Streams ändert sich nichts. Die Karte
  warnt,
  falls „Automatisch komprimieren"/„Lautstärke angleichen" aktiv ist (das
  würde den Inhalt verändern).
- **Windows:** Der Explorer hat für MKV keinen eigenen Eigenschaften-Leser —
  die Details stecken in den Matroska-Tags (Jellyfin, VLC, MediaInfo zeigen
  alles) und in der .xmp-Datei. Für den vollen Details-Tab im Explorer den
  kostenlosen **Icaros**-Property-Handler installieren.

## ▶ Rippen (einzeln)

Rippt den aktuell gewählten Titel mit den gewählten Spuren. Ausgabe nach Jellyfin-Schema, z. B.:
```
<Ausgabe>\<Name>\Staffel 02\S02E01 - Episodentitel.mkv
```
Sind **alle** Spuren ausgewählt, wird die Datei schnell umbenannt; die gewählten
Streams bleiben dabei byte-identisch. Wählst du Spuren ab, wird ohne
Neukodierung der verbleibenden Streams neu zusammengesetzt.

### Sicherheitskopien und vorhandene Ziele

- Ultra überschreibt keine Datei, die erst nach dem Start eines Jobs am Ziel
  erscheint. Ein vorhandenes Ziel muss ausdrücklich bestätigt werden und darf
  sich bis zum Commit nicht verändert haben.
- Nach einem bestätigten Überschreiben bleibt die vorige Datei als
  `ultra-original-*` bzw. bei Transcode/Normalisierung als
  `source-preserved-*` erhalten. Erst nach eigener Wiedergabe- oder Hashprüfung
  manuell löschen.
- Beim verlustfreien Aufteilen eines Gesamt-Rips bleibt die Datei
  `*_GESAMT-Sicherheitskopie-*.mkv` auch nach erfolgreicher Erstellung aller
  Episoden bestehen. Das benötigt bewusst zusätzlichen Speicherplatz.
- Bleibt nach einem Absturz ein Recovery-Journal offen, startet Ultra keinen
  weiteren Rip, bis der Recovery-Dialog die Dateien eindeutig geklärt hat.
  Auch eine vorhandene, aber beschädigte Journaldatei blockiert fail-closed;
  sie wird niemals still von einem neuen Auftrag überschrieben.

## ⏩ Auto (alle Episoden)

Rippt **alle Episoden ab der aktuell gewählten** automatisch nacheinander — ohne Nachfrage. Die gewählten Spuren gelten für alle.

**Mehrere Discs:** Ist die letzte Episode einer Disc fertig, wird die Disc **automatisch ausgeworfen** und ein Fenster fragt nach der nächsten. Neue Disc einlegen → **„Weiter (nächste Disc)"** klicken → es wird neu gescannt und automatisch weitergerippt; alle Einstellungen bleiben erhalten. **„Fertig"** beendet den Auto-Lauf.

## ⏹ Stopp

Stoppt **sofort und komplett**: der laufende Rip wird abgebrochen, geplante nächste Episoden/Discs werden nicht mehr gestartet.

## 📦 Extras

Rippt den aktuell gewählten Titel als **Bonusmaterial** in einen Extras-Unterordner:
```
<Ausgabe>\<Name>\Extras\<Extra-Name>.mkv
```
Vorgehen: Titel wählen (ggf. „Alle Titel anzeigen") → **Extras** → Namen eingeben (z. B. „Behind the Scenes"). Keine Episodennummer; Jellyfin erkennt den Ordner als Bonus.

## ⚙ Einstellungen

Eigener Bereich in der Sidebar. Enthält **alles**: Pfade zu MakeMKV/MKVToolNix,
TMDB-API-Key, Ausgabeformat, Episoden pro Disc — und die Ultra-Werkzeuge als
Schalter: **GPU-Encoding** (hevc_nvenc u. a.), **Jellyfin-Sofortscan**,
**Untertitel-Download**, **Watch-Folder**, **Reihenfolge/Kapitel-Split** und
**Profile**. Unter **Erscheinungsbild** stehen System/Hell/Dunkel,
UI-Skalierung und reduzierte Bewegung. Speichern über den Knopf oben rechts
im Header. Ein Schreibfehler wird ausdrücklich gemeldet; „gespeichert“
erscheint erst nach exaktem Rücklesen der INI.

Der Watch-Folder wartet nicht mehr nur auf eine unveränderte Dateigröße. Er
prüft zusätzlich Nanosekunden-Zeitstempel, Dateiidentität und bei BDMV-Bäumen
Dateizahl sowie Baum-Fingerprint. Sein atomarer Zustand
`stable/retry → queued → completed/failed` verhindert doppelte Verarbeitung
nach einem Neustart. Jede Queue-Reservation enthält PID plus Prozess-
Starttoken: Nur ein nachweislich beendeter Besitzer wird automatisch als
`retry` freigegeben; unklare Zustände bleiben sicher gesperrt. Direkte
BDMV-Ordner werden erkannt und einmalig gemeldet, aber
ohne sichere Windows-Mount-/Menüidentität nicht automatisch gerippt.

## DVDs und die Episoden-Reihenfolge

Auch DVDs haben jetzt eigene Reihenfolge-Stimmen: Ultra liest das
Disc-Inhaltsverzeichnis (die IFO-Dateien) und gewinnt daraus die **Titelfolge
des Disc-Menüs**, die **physische Lage** der Folgen auf der Disc und — wo
vorhanden — die **„Alle abspielen"-Verkettung** (das DVD-Gegenstück zur
Play-All-Playlist der Blu-ray). Dazu kommen der **Laufzeit-Abgleich** mit
TMDB/AniList und **TheDiscDb** (bei DVDs über die Episoden-Laufzeiten).
Nur wenn ALLE diese Signale stumm bleiben (z. B. alle Folgen exakt gleich
lang), meldet Ultra weiter ehrlich „unsicher" — dann: erste Folge kurz
per **🖼 Vorschau** ansehen; stimmt die Reihenfolge nicht, mit **▲▼**
verschieben (wird für diese Disc dauerhaft gemerkt).

Technisch gekoppelte Stimmen zählen dabei nicht mehrfach: Play-All, Marken
und Kapitel bilden beispielsweise eine Beweisfamilie; Menü, Java und
Warner-Menü eine weitere. „Bestätigt“ verlangt mindestens zwei unabhängige
Familien und dieselbe belastbare Reihenfolge auch dann, wenn jeweils eine
ganze Familie probeweise entfernt wird. Ein bloßer Borda-Hinweis aus einem
unsicheren Teillauf zählt dabei nicht. Nur nummernbasierte Einigkeit bleibt höchstens
„wahrscheinlich“.

## Nach dem Auto-Rip: die Reihenfolge bestätigt sich selbst

War die Reihenfolge nur „wahrscheinlich", prüft Ultra sie nach der Disc
automatisch — gestaffelt nach Kosten:

1. **Vorschau-Kette (offline, ohne KI):** Anime-Folgen enden fast immer mit
   einer Vorschau auf die nächste Folge. Ultra vergleicht per
   Bild-Fingerprint das Ende jeder Folge mit dem Hauptteil aller anderen —
   verketten sich die Folgen genau in der gerippten Reihenfolge, ist die
   Ordnung belegt und wird gemerkt. Schalter in den Einstellungen
   („Vorschau-Kette nach dem Auto-Rip", standardmäßig an). Manuell an einer
   fertigen Staffel testen: **⋯ → „🔗 Reihenfolge per Vorschau-Kette
   prüfen (offline)"**.
2. **Ein-Anker-Prüfung:** nur die ERSTE Folge der Disc wird per Inhalt
   geprüft — mit Gemini-Key über tvidentify (eine Anfrage statt aller
   Folgen), ohne Key über das **Untertitel-Timing** gegen OpenSubtitles
   (braucht subliminal, keine KI). Stimmt der Anker, gilt die ganze
   Disc-Reihenfolge als bestätigt.
3. Nur bei „unsicher" oder einem Widerspruch läuft wie bisher die volle
   Inhaltsprüfung aller Folgen (**tvidentify · Gemini**).

## Wenn mal etwas nicht stimmt

- **Disc wird nicht erkannt:** kurz warten und erneut **Scannen**; sicherstellen, dass nur ein Ultra-Fenster läuft.
- **Falscher Anime/Serie gefunden:** Namen im Feld korrigieren und erneut suchen.
- **Reihenfolge/Episoden prüfen:** „Alle Titel anzeigen" einschalten und die Laufzeiten vergleichen.
- **Genauere Fehlersuche:** über **Ultra DEBUG.bat** starten — die Datei `debug_scan.txt` enthält außerdem die Rohdaten des letzten Scans.

## Hinweis: „Gesamtbitrate 0" im Windows-Explorer

Bei MKV zeigt der Windows-Explorer im Details-Tab die *Gesamtbitrate* oft als „0" an. Das ist eine Eigenheit von Windows/MKV — die einzelnen Werte für Video und Audio sind korrekt gespeichert, und Jellyfin, VLC und MediaInfo zeigen alles richtig an. Auf Wiedergabe oder Qualität hat das keinen Einfluss.
