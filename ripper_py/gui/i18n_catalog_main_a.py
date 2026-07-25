"""Reviewed English copy for ``gui.main_window`` through line 8200.

The German runtime text is the source of truth.  Exact entries cover complete
static strings; anchored regular expressions cover only complete rendered
messages whose variable data must remain untouched.
"""

from __future__ import annotations


EXACT_TRANSLATIONS: dict[str, str] = {
    # Shell, navigation, and common state.
    "Fortschritt wird ermittelt": "Determining progress",
    "Ultra (Python) gestartet": "Ultra (Python) started",
    "Quelle vorbereiten": "Prepare Source",
    "Disc oder ISO erkennen und Metadaten prüfen":
        "Detect a disc or ISO and review metadata",
    "Titel auswählen": "Select Titles",
    "Reihenfolge, Sprachen und Ausgabe kontrollieren":
        "Review order, languages, and output",
    "Aktiver Rip": "Active Rip",
    "Fortschritt und technische Details":
        "Progress and technical details",
    "Warteschlange": "Queue",
    "Aufträge sicher nacheinander ausführen": "Run jobs safely in sequence",
    "Verlauf": "History",
    "Abgeschlossene und geprüfte Rips": "Completed and verified rips",
    "Einstellungen": "Settings",
    "Darstellung, Werkzeuge und Verhalten":
        "Appearance, tools, and behavior",
    "Quelle": "Source",
    "Titel": "Titles",
    "Gewählter Titel": "Selected Title",
    "Auswerfen": "Eject",
    "Scannen": "Scan",
    "Keine Disc": "No Disc",
    "‹  Zurück": "‹  Back",
    "■  Stopp": "■  Stop",
    "☀  Hell": "☀  Light",
    "◐  Dunkel": "◐  Dark",
    "⋯  Werkzeuge": "⋯  Tools",
    "Ordner": "Folder",
    "Rip läuft": "Rip in Progress",
    "Disc wird analysiert": "Analyzing Disc",
    "Bereit": "Ready",
    "Film": "Movie",
    "Serie": "Series",
    "Anime": "Anime",
    "bestaetigt": "confirmed",
    "wahrscheinlich": "likely",
    "unsicher": "uncertain",
    "ungeprueft": "unchecked",
    "abgebrochen": "canceled",
    "Muster": "Pattern",
    "Laufzeit": "Runtime",
    "diese Disc": "this disc",

    # Source view.
    "Warte auf Disc...": "Waiting for disc...",
    "Quellenprüfung": "Source Check",
    "Bereit zum sicheren Einlesen einer Disc, ISO oder eines Ordners.":
        "Ready to safely scan a disc, ISO, or folder.",
    "Titel gefunden": "Titles Found",
    "Disc-Größe": "Disc Size",
    "Laufwerk": "Drive",
    "Medientyp": "Media Type",
    "Titel & Metadaten": "Title & Metadata",
    "Name": "Name",
    "Filmtitel / Serienname": "Movie / series title",
    "TMDB durchsuchen": "Search TMDB",
    "Jahr": "Year",
    "Vom Disc-Namen übernehmen": "Use Disc Name",
    "Staffel:": "Season:",
    "Episode:": "Episode:",
    "Disc:": "Disc:",
    "EP-Titel": "Episode Title",
    "Optionaler Episodentitel": "Optional episode title",
    "Episodentitel laden": "Load Episode Titles",
    "Ausgabeordner": "Output Folder",
    "Wählen …": "Choose…",
    "Profil": "Profile",
    "Anwenden": "Apply",
    "ISO öffnen": "Open ISO",
    "Titel einlesen": "Scan Titles",

    # Title selection and metadata details.
    "🖼  Vorschau": "🖼  Preview",
    "Folge verschieben": "Move Episode",
    "Alle Titel anzeigen": "Show All Titles",
    "Übersicht – alle Titel (Extras hier benennen)":
        "Overview – all titles (name extras here)",
    "Audiospuren": "Audio Tracks",
    "Untertitel": "Subtitles",
    "Details – wird in die MKV gespeichert": "Details – saved to the MKV",
    "Alle wiederherstellen": "Restore All",
    "Reihenfolge ungeprüft": "Order Not Checked",
    "Vorschau prüfen": "Review Preview",
    "Inhalt prüfen…": "Check Content…",
    "Belege anzeigen": "Show Evidence",
    "GEWÄHLTER TITEL": "SELECTED TITLE",
    "Extras rippen": "Rip Extras",
    "Alle Episoden automatisch": "Rip All Episodes Automatically",
    "Rip starten": "Start Rip",
    "☰  Zur Warteschlange": "☰  Open Queue",
    "Episodentitel": "Episode Title",
    "Cover-Bild": "Cover Image",
    "TMDB-Poster (Attachment)": "TMDB Poster (Attachment)",
    "Standbild aus dem Video (Attachment)":
        "Video Frame (Attachment)",
    "Gesamtbitrate": "Overall bitrate",
    "wird nach dem Rip berechnet (BPS-Tag)":
        "calculated after the rip (BPS tag)",
    "Windows-Details": "Windows Details",
    ".xmp-Datei neben der MKV (Explorer/Adobe)":
        ".xmp file next to the MKV (Explorer/Adobe)",
    "Erstellt-mit-Programm": "Writing Application",
    "MakeMKV/mkvmerge („Writing/Muxing application“ im Header)":
        "MakeMKV/mkvmerge (“Writing/Muxing application” in the header)",
    "Kodier-Datum": "Encoding Date",
    "Erstellungszeitpunkt im Video-Header (DateUTC)":
        "Creation timestamp in the video header (DateUTC)",
    "Spur-Namen": "Track Names",
    "von MakeMKV vergebene Namen je Audio-/Untertitelspur":
        "names assigned by MakeMKV to each audio/subtitle track",
    "Track-Statistik": "Track Statistics",
    "BPS/Frames je Spur inkl. Tool-Angabe (automatisch)":
        "BPS/frames per track, including tool information (automatic)",
    "Keine Details ausgewählt – es wird nur die reine 1:1-MKV gespeichert.":
        "No details selected – only the unmodified 1:1 MKV will be saved.",
    "🔒 1:1-Garantie: Video, Audio und Untertitel bleiben byte-identisch zur "
    "Disc. Alle Details oben liegen nur im Container-Kopf (mkvpropedit) bzw. "
    "als .xmp-Datei daneben – am Inhalt ändert sich nichts.":
        "🔒 1:1 Guarantee: Video, audio, and subtitles remain byte-identical "
        "to the disc. All details above are stored only in the container "
        "header (mkvpropedit) or in a separate .xmp file – the content remains "
        "unchanged.",

    # Rip, log, queue, history, and settings views.
    "Bereit.": "Ready.",
    "Protokoll": "Log",
    "Protokoll filtern…": "Filter log…",
    "Log-Datei": "Log File",
    "Kopieren": "Copy",
    "Leeren": "Clear",
    "➕  Aktuelle Auswahl": "➕  Current Selection",
    "Noch keine Rips im Verlauf": "No Rips in History Yet",
    "Sobald eine Datei vollständig geprüft wurde, erscheint sie hier mit "
    "Größe und Laufzeit.":
        "Once a file has been fully verified, it will appear here with its "
        "size and runtime.",
    "Zur Quelle": "Go to Source",
    "💾  Speichern": "💾  Save",
    "Einstellungen konnten nicht verifiziert gespeichert werden; die "
    "bisherige Konfiguration bleibt aktiv.":
        "Settings could not be saved and verified; the previous "
        "configuration remains active.",
    "Einstellungen nicht gespeichert": "Settings Not Saved",
    "Die Konfigurationsdatei konnte nicht sicher geschrieben und "
    "zurückgelesen werden. Die bisherigen Einstellungen bleiben aktiv. Bitte "
    "freien Speicherplatz und Dateiberechtigungen prüfen.":
        "The configuration file could not be written and read back safely. "
        "The previous settings remain active. Check available disk space and "
        "file permissions.",
    "Oberflächensprache geändert. Bereits sichtbare Bereiche wurden "
    "aktualisiert.":
        "Interface language changed. Visible areas have been updated.",
    "Einstellungen gespeichert.": "Settings saved.",

    # Watched sources and ISO preparation.
    "Scan vor sicherer Queue-Bestaetigung abgebrochen":
        "Scan canceled before the queue could be confirmed safely",
    "Quelle ist wieder retry-fähig.": "The source can be retried.",
    "Reservation bleibt bis zur sicheren Klärung blockiert.":
        "The reservation remains blocked until its state is resolved safely.",
    "BDMV-Ordner benoetigt manuelle Quelle":
        "BDMV folder requires manual source selection",
    "BDMV-Queue konnte nicht sicher bestaetigt werden":
        "BDMV queue could not be confirmed safely",
    "ISO wird für die Reihenfolge vorbereitet":
        "Preparing ISO for Order Analysis",
    "Die Abbilddatei und ihre Disc-Struktur werden sicher geprüft.":
        "The image file and its disc structure are being verified safely.",
    "ISO ist bereit": "ISO Is Ready",
    "Disc-Struktur und Reihenfolge-Belege sind sicher gebunden.":
        "Disc structure and order evidence are bound safely.",
    "ISO-Analyse abgebrochen": "ISO Analysis Canceled",
    "Es wurden keine neuen Reihenfolge-Belege übernommen.":
        "No new order evidence was accepted.",
    "Windows konnte die ISO nicht bereitstellen":
        "Windows Could Not Mount the ISO",
    "Der Scan bleibt nutzbar; Disc-Menü- und Strukturstimmen sind "
    "eingeschränkt.":
        "The scan remains usable; disc-menu and structure votes are limited.",
    "ISO-Struktur nicht sicher bestätigt":
        "ISO Structure Could Not Be Verified Safely",
    "Die Reihenfolge-Belege wurden verworfen; bitte erneut scannen.":
        "The order evidence was discarded; scan again.",
    "ISO-Datei hat sich geändert": "ISO File Changed",
    "Die Analyse wurde verworfen; bitte die Quelle erneut scannen.":
        "The analysis was discarded; scan the source again.",
    "ISO-Datei ist nicht sicher sperrbar":
        "ISO File Cannot Be Locked Safely",
    "Ein anderes Programm greift schreibend oder exklusiv auf die ISO zu. "
    "Bitte dieses Programm schließen und erneut scannen.":
        "Another program has write or exclusive access to the ISO. Close that "
        "program and scan again.",
    "ISO-Analyse verworfen": "ISO Analysis Discarded",
    "Die ausgewählte Quelle hat sich geändert.":
        "The selected source changed.",
    "Virtuelles Laufwerk noch eingebunden": "Virtual Drive Still Mounted",
    "Windows konnte die ISO nicht sicher aushängen. Sie bleibt für einen "
    "späteren Auswurf vorgemerkt.":
        "Windows could not unmount the ISO safely. It remains queued for a "
        "later eject attempt.",
    "ISO-Analyse fehlgeschlagen": "ISO Analysis Failed",
    "Der Hintergrundvorgang wurde sicher beendet.":
        "The background operation ended safely.",
    "Virtuelles Laufwerk wird sicher ausgehängt":
        "Unmounting Virtual Drive Safely",
    "Windows schließt die ISO-Verbindung; anschließend wird der Vorgang "
    "beendet.":
        "Windows is closing the ISO connection; the operation will then end.",
    "[ISO] Windows konnte das virtuelle Laufwerk nicht sicher aushängen. Kein "
    "weiteres ISO wird automatisch bereitgestellt.":
        "[ISO] Windows could not unmount the virtual drive safely. No "
        "additional ISO will be mounted automatically.",
    "ISO wird vor dem Bereitstellen geprüft":
        "Verifying ISO Before Mounting",
    "Einmalige Vollprüfung; anschließend bleibt die ISO während Mount und "
    "Strukturlesung geschützt.":
        "One full verification; the ISO then remains protected during "
        "mounting and structure analysis.",
    "ISO wird im Kompatibilitätsmodus geprüft":
        "Verifying ISO in Compatibility Mode",
    "Die sichere Windows-Lesesperre ist nicht verfügbar; vollständige "
    "Doppelprüfung.":
        "The secure Windows read lock is unavailable; running a complete "
        "double verification.",
    "ISO wird in Windows bereitgestellt": "Mounting ISO in Windows",
    "Windows bindet das Abbild als virtuelles Laufwerk ein.":
        "Windows is mounting the image as a virtual drive.",
    "Windows-Mount im Kompatibilitätsmodus":
        "Windows Mount in Compatibility Mode",
    "Die ISO bleibt durch vollständige Vorher-/Nachher-Prüfung sicher "
    "gebunden.":
        "Complete before-and-after verification keeps the ISO bound safely.",
    "Reihenfolge-Belege werden gelesen": "Reading Order Evidence",
    "Menü-, Playlist-, Kapitel- und Segmentinformationen werden geprüft.":
        "Checking menu, playlist, chapter, and segment information.",
    "ISO-Schutz wird abschließend bestätigt":
        "Completing ISO Protection Verification",
    "Während Mount und Strukturprüfung waren Schreiben und Ersetzen gesperrt.":
        "Writes and replacement remained blocked during mounting and "
        "structure analysis.",
    "ISO wird abschließend bestätigt": "Completing ISO Verification",
    "Vollständige Sicherheitsprüfung · Schritt 2 von 2":
        "Complete safety verification · Step 2 of 2",
    "[ISO] Die ISO-Datei hat sich während der Bereitstellung geändert; "
    "Ergebnis verworfen.":
        "[ISO] The ISO file changed while it was being mounted; the result was "
        "discarded.",
    "[ISO] Die Datei konnte nicht gegen Änderungen geschützt werden. Bitte "
    "andere Programme mit Schreibzugriff schließen und erneut scannen.":
        "[ISO] The file could not be protected from changes. Close other "
        "programs with write access and scan again.",
    "[ISO] Bereitstellen fehlgeschlagen – die Reihenfolge-Stimmen sind "
    "eingeschränkt. Tipp: ISO in Windows mounten (Rechtsklick → "
    "Bereitstellen) und erneut scannen.":
        "[ISO] Mounting failed – order votes are limited. Tip: Mount the ISO "
        "in Windows (right-click → Mount), then scan again.",
    "[ISO] Die ISO-Datei oder ihre gemountete Struktur war während der Bindung "
    "nicht unverändert. Ergebnis verworfen; bitte erneut scannen.":
        "[ISO] The ISO file or its mounted structure changed while it was "
        "being bound. The result was discarded; scan again.",
    "[ISO] Die abschließende Strukturprüfung ist fehlgeschlagen; Ergebnis "
    "verworfen.":
        "[ISO] Final structure verification failed; the result was discarded.",
    "Unbekannter Hintergrundfehler": "Unknown background error",
    "Die ISO konnte nicht für die Reihenfolge vorbereitet werden.":
        "The ISO could not be prepared for order analysis.",
    "[DiscDB] Suche Community-Mapping für diese Disc…":
        "[DiscDB] Searching for a community mapping for this disc…",
    "[DiscDB] Kein Community-Eintrag für diese Disc gefunden (oder kein Netz).":
        "[DiscDB] No community entry was found for this disc (or the network "
        "is unavailable).",

    # Application menus.
    "Datei": "File",
    "ISO öffnen...": "Open ISO...",
    "Blu-ray-Ordner öffnen...": "Open Blu-ray Folder...",
    "Ausgabe-Ordner...": "Output Folder...",
    "Einstellungen...": "Settings...",
    "Beenden": "Exit",
    "Disc": "Disc",
    "Erneut scannen": "Scan Again",
    "Disc auswerfen": "Eject Disc",
    "Rip-Verlauf": "Rip History",
    "💿 Schon bearbeitete Discs (gesehen/bestätigt)":
        "💿 Previously Processed Discs (seen/confirmed)",
    "🖼 Kontaktabzug (alle Episoden)":
        "🖼 Contact Sheet (all episodes)",
    "📊 Disc-Info / Qualität (gewählter Titel)":
        "📊 Disc Info / Quality (selected title)",
    "🏷 Extras benennen (Namen aus dem VLC-Menü)…":
        "🏷 Name Extras (names from the VLC menu)…",
    "🎁 Aussortierte Extras als Specials (S00) rippen":
        "🎁 Rip Filtered Extras as Specials (S00)",
    "✂ Lange Datei in Episoden aufteilen (Play-All)":
        "✂ Split a Long File into Episodes (Play All)",
    "🗣 Episoden per Dialog erkennen (Whisper, kostenlos)":
        "🗣 Identify Episodes by Dialogue (Whisper, free)",
    "🧠 Folgen per Inhalt prüfen (tvidentify · Gemini)…":
        "🧠 Verify Episodes by Content (tvidentify · Gemini)…",
    "🔗 Reihenfolge per Vorschau-Kette prüfen (offline)…":
        "🔗 Verify Order via Preview Chain (offline)…",
    "🧩 Disc-Menü auslesen (BD-J/JAR, Warner, Disney)…":
        "🧩 Read Disc Menu (BD-J/JAR, Warner, Disney)…",
    "🗜 Datei komprimieren (HandBrake)…":
        "🗜 Compress File (HandBrake)…",
    "🔊 Lautstärke angleichen (EBU R128)…":
        "🔊 Normalize Volume (EBU R128)…",
    "➕ Audiospuren hinzufügen (auto-sync)…":
        "➕ Add Audio Tracks (auto-sync)…",
    "➕ Zur Warteschlange hinzufügen (aktuelle Auswahl)":
        "➕ Add Current Selection to Queue",
    "📋 Warteschlange öffnen": "📋 Open Queue",
    "🛡 MakeMKV: Custom-Java für Schutz setzen":
        "🛡 MakeMKV: Set Custom Java for Protection",
    "🤝 Bei TheDiscDb eintragen & hochladen (komplett, mit Hash)…":
        "🤝 Add to TheDiscDb and Upload (complete, with hash)…",
    "🖴 Laufwerk-Info (Modell · Firmware · LibreDrive)":
        "🖴 Drive Info (model · firmware · LibreDrive)",
    "📄 Log-Datei öffnen": "📄 Open Log File",
    "settings.conf öffnen": "Open settings.conf",
    "🔓 Quelle entschlüsselt in VLC (MakeMKV-Stream)":
        "🔓 Stream Decrypted Source to VLC (MakeMKV stream)",
    "■ MakeMKV-Stream beenden": "■ Stop MakeMKV Stream",
    "▶ Ergebnis prüfen (letzte MKV in VLC)":
        "▶ Review Output (latest MKV in VLC)",
    "🔎 Quelle prüfen (Disc/ISO direkt in VLC)":
        "🔎 Check Source (disc/ISO directly in VLC)",
    "🎯 Echte Playlist in VLC prüfen (Titel-Punkt-Trick)":
        "🎯 Check Actual Playlist in VLC (title-dot trick)",
    "🧭 Virtuelle Menüabfrage (geführt)…":
        "🧭 Guided Virtual Menu Check…",
    "🆘 Notfall-Rip mit VLC…": "🆘 Emergency Rip with VLC…",
    "🧪 Disc-Reihenfolge aus Menü-Navigation lesen (HDMV, experimentell)":
        "🧪 Read Disc Order from Menu Navigation (HDMV, experimental)",
    "🧪 BD-J: Playlists aus BDJO-Dateien lesen (experimentell)":
        "🧪 BD-J: Read Playlists from BDJO Files (experimental)",
    "🧪 Echte Playlists finden (Segment-Analyse, experimentell)":
        "🧪 Find Actual Playlists (segment analysis, experimental)",
    "🧪 Serien: Episodenreihenfolge aus Play-All (automatisch)":
        "🧪 Series: Derive Episode Order from Play All (automatic)",
    "📀 Serien: DVD-Reihenfolge (TMDB) ein/aus":
        "📀 Series: Toggle DVD Order (TMDB)",
    "🩺 Disc-Reihenfolge diagnostizieren (ohne Rippen)":
        "🩺 Diagnose Disc Order (without ripping)",
    "🧩 Disc-Struktur analysieren (Kandidaten + Manifest, ohne Rippen)":
        "🧩 Analyze Disc Structure (candidates + manifest, without ripping)",
    "🔬 Mit bdpl-Tool gegenchecken (Reihenfolge vergleichen)":
        "🔬 Cross-Check with the bdpl Tool (compare order)",

    # Log handling and scan lifecycle.
    "\n[UNERWARTETER FEHLER in GUI-Callback]\n":
        "\n[UNEXPECTED ERROR in GUI callback]\n",
    "Thread-Crash (%s):\n%s": "Thread crash (%s):\n%s",
    "Fehler beim Nachbau der Views (Schritt %d)":
        "Error rebuilding views (step %d)",
    "Rippen läuft": "Rip in Progress",
    "Bitte warten bis der aktuelle Rip abgeschlossen ist.":
        "Wait for the current rip to finish.",
    "Die gewählte Quelle ist nicht mehr eindeutig lesbar. Bitte die Quelle "
    "erneut auswählen.":
        "The selected source can no longer be read reliably. Select it again.",
    "Quelle wird vorbereitet": "Preparing Source",
    "Sicherheitsprüfung und Analyse werden gestartet.":
        "Starting safety checks and analysis.",
    "Scanne...": "Scanning...",
    "Titel, Spuren und Reihenfolge-Belege werden eingelesen. Du kannst den "
    "Scan jederzeit mit „Stopp“ abbrechen.":
        "Reading titles, tracks, and order evidence. You can stop the scan at "
        "any time with “Stop.”",
    "Starte Disc-Scan...": "Starting disc scan...",
    "Unbekannter Scan-Fehler": "Unknown scan error",
    "Titel und Spuren werden analysiert": "Analyzing Titles and Tracks",
    "Ordnerquelle wird sicher geprüft": "Verifying Folder Source Safely",
    "Sicherheitsprüfung vor der Titelanalyse · Schritt 1 von 2":
        "Safety check before title analysis · Step 1 of 2",
    "Die Ordnerquelle konnte nicht vollständig und eindeutig gebunden werden.":
        "The folder source could not be bound completely and unambiguously.",
    "ISO wird vollständig geprüft": "Verifying ISO Completely",
    "Einmalige Vollprüfung; anschließend bleibt die ISO während der Analyse "
    "schreibgeschützt.":
        "One full verification; the ISO then remains protected from writes "
        "during analysis.",
    "Die ISO-Datei ist durch ein anderes Programm schreibend oder exklusiv "
    "geöffnet und kann nicht sicher geschützt werden. Bitte dieses Programm "
    "schließen und erneut scannen.":
        "Another program has the ISO open for writing or exclusive access, so "
        "it cannot be protected safely. Close that program and scan again.",
    "Die ISO-Datei konnte nicht vollständig und eindeutig gebunden werden.":
        "The ISO file could not be bound completely and unambiguously.",
    "MakeMKV liest Playlists, Kapitel und Spuren.":
        "MakeMKV is reading playlists, chapters, and tracks.",
    "Blu-ray-Quelle wird analysiert – das kann bei großen Discs mehrere "
    "Minuten dauern, bitte warten… (mit Stopp abbrechbar)":
        "Analyzing Blu-ray source – large discs can take several minutes; "
        "please wait… (you can stop the scan)",
    "MakeMKV-Scan im Kompatibilitätsmodus":
        "MakeMKV Scan in Compatibility Mode",
    "Die ISO wird weiterhin vollständig vor und nach der Analyse geprüft.":
        "The ISO is still verified completely before and after analysis.",
    "Ordnerquelle wird bestätigt": "Confirming Folder Source",
    "Sicherheitsprüfung nach der Titelanalyse · Schritt 2 von 2":
        "Safety check after title analysis · Step 2 of 2",
    "Die Ordnerquelle hat sich während des Scans geändert; das Ergebnis wurde "
    "verworfen.":
        "The folder source changed during the scan; the result was discarded.",
    "Die Ordnerquelle konnte nach dem Scan nicht stabil versiegelt werden.":
        "The folder source could not be sealed in a stable state after the "
        "scan.",
    "ISO-Schutz wird bestätigt": "Confirming ISO Protection",
    "Während der gesamten MakeMKV-Analyse waren Schreiben und Ersetzen "
    "gesperrt.":
        "Writes and replacement remained blocked throughout the MakeMKV "
        "analysis.",
    "ISO wird unverändert bestätigt": "Confirming the ISO Is Unchanged",
    "Die ISO-Datei hat sich während des Scans geändert; das Ergebnis wurde "
    "verworfen.":
        "The ISO file changed during the scan; the result was discarded.",
    "Eingelegte Disc wird geprüft": "Checking Inserted Disc",
    "Laufwerke und Disc-Struktur werden erkannt.":
        "Detecting drives and disc structure.",
    "Disc-Struktur wird gebunden": "Binding Disc Structure",
    "Die Blu-ray konnte vor dem Scan nicht eindeutig gebunden werden.":
        "The Blu-ray could not be bound unambiguously before the scan.",
    "Die Blu-ray hat sich während des Scans geändert; das Ergebnis wurde "
    "verworfen.":
        "The Blu-ray changed during the scan; the result was discarded.",
    "Die Disc konnte nach dem Scan nicht stabil versiegelt werden.":
        "The disc could not be sealed in a stable state after the scan.",
    "[Quelle] Disc-Struktur konnte nicht sicher gebunden werden; gespeicherte "
    "Reihenfolgen bleiben für diesen Scan deaktiviert.":
        "[Source] The disc structure could not be bound safely; saved orders "
        "remain disabled for this scan.",
    "Die Blu-ray ist während des Scans nicht mehr eindeutig erreichbar; "
    "Ergebnis verworfen.":
        "The Blu-ray was no longer accessible unambiguously during the scan; "
        "the result was discarded.",
    "Disc-Analyse wird abgeschlossen": "Completing Disc Analysis",
    "Das erkannte Laufwerk wird sicher übernommen.":
        "Accepting the detected drive safely.",
    "[Watch] Abschlusszustand konnte nicht sicher gespeichert werden; wird "
    "erneut versucht.":
        "[Watch] The final state could not be saved safely; it will be retried.",
    "Scan-Ergebnis verworfen": "Scan Result Discarded",
    "Die ausgewählte Quelle hat sich während der Analyse geändert.":
        "The selected source changed during analysis.",
    "Scan-Quelle wurde während des Scans geändert":
        "Scan source changed during the scan",
    "[Scan] Quelle oder Scan-Generation hat sich geändert; Ergebnis wird "
    "vollständig verworfen.":
        "[Scan] The source or scan generation changed; the result is being "
        "discarded completely.",
    "Scan-Ergebnis verworfen – Quelle geändert":
        "Scan Result Discarded – Source Changed",
    "Keine lesbaren Titel gefunden": "No Readable Titles Found",
    "Disc-Menü: BD-J / Java – Menü-Reihenfolge nicht auslesbar "
    "(Auto-Reihenfolge + Vorschau nutzen).":
        "Disc menu: BD-J / Java – menu order cannot be read (use automatic "
        "ordering plus preview).",
    "Disc-Menü: HDMV – Reihenfolge über das VLC-Menue auslesbar "
    "(Disc-Reihenfolge aus Menue-Navigation).":
        "Disc menu: HDMV – order can be read through the VLC menu (disc order "
        "from menu navigation).",
    "Die Quelle wurde geprüft, lieferte aber keine übernehmbaren Titel.":
        "The source was checked but did not provide any usable titles.",
    "Keine Titel gefunden": "No Titles Found",
    "[FEHLER] Keine Titel auf Disc gefunden.":
        "[ERROR] No titles were found on the disc.",
    "Prüfe das gewählte Laufwerk oder öffne eine ISO und starte den Scan "
    "erneut.":
        "Check the selected drive or open an ISO, then run the scan again.",
    "[Auto] Keine Disc/Titel erkannt – Auto-Rip gestoppt.":
        "[Auto] No disc or titles detected – automatic rip stopped.",
    "Keine Disc im Laufwerk – Laufwerk/ISO wählen und „🔍 Scannen“":
        "No disc in the drive—select a drive or ISO, then choose “🔍 Scan”.",
    "Keine (lesbare) Disc im Laufwerk gefunden. Oben das richtige Laufwerk "
    "wählen oder „◎ ISO öffnen“, dann „🔍 Scannen“ klicken.":
        "No readable disc was found in the drive. Select the correct drive "
        "above or choose “◎ Open ISO,” then click “🔍 Scan.”",
    "Keine Staffel im Disc-Namen erkannt → Staffel 01.":
        "No season detected in the disc name → Season 01.",
    "Keine Disc-/Part-Nummer erkannt → Disc 1, Start-Episode 1.":
        "No disc/part number detected → Disc 1, starting episode 1.",
    "Unbekannte Disc": "Unknown Disc",
    "Quellenprüfung abgeschlossen": "Source Check Complete",
    "Quelle erfolgreich eingelesen": "Source Scanned Successfully",
    "Titel prüfen": "Review Titles",
    "[Auto] Neue Disc gescannt – Auto-Rip startet gleich…":
        "[Auto] New disc scanned – automatic rip will start shortly…",
    "[Auto] Keine Titel auf neuer Disc – gestoppt.":
        "[Auto] No titles on the new disc – stopped.",
    "[Auto] Unbeaufsichtigt – warte auf nächste Disc/ISO…":
        "[Auto] Unattended – waiting for the next disc/ISO…",
    "Disc fertig": "Disc Complete",
    "Warte auf nächste Disc…": "Waiting for the next disc…",
    "Nächste Disc": "Next Disc",
    "Disc fertig und ausgeworfen.": "Disc complete and ejected.",
    "Bitte die nächste Disc einlegen und auf Weiter klicken.\nAlle "
    "Einstellungen (Spuren, Ausgabe, Serie) werden übernommen.":
        "Insert the next disc and click Continue.\nAll settings (tracks, "
        "output, series) will be retained.",
    "[Auto] Nächste Disc – starte Scan…":
        "[Auto] Next disc – starting scan…",
    "[Auto] Auto-Rip beendet.": "[Auto] Automatic rip finished.",
    "Auto-Rip fertig": "Automatic Rip Complete",
    "Alle Discs gerippt": "All discs ripped",
    "▶ Weiter (nächste Disc)": "▶ Continue (next disc)",
    "Veralteter Scan beendet": "Outdated Scan Ended",
    "Die Anzeige gehört nicht mehr zur ausgewählten Quelle.":
        "This status no longer belongs to the selected source.",
    "Quellenprüfung fehlgeschlagen": "Source Check Failed",
    "Scan-Fehler": "Scan Error",
    "Quelle konnte nicht gelesen werden": "Source Could Not Be Read",
    "Erneut versuchen": "Try Again",
    "Scan abgebrochen": "Scan Canceled",
    "Es wurden keine neuen Disc-Daten übernommen.":
        "No new disc data was accepted.",
    "Vom Nutzer abgebrochen": "Canceled by the user",
    "Neu starten": "Restart",
    "[STOP] Scan abgebrochen.": "[STOP] Scan canceled.",

    # Ordering, diagnostics, and evidence.
    "[Reihenfolge] Vorhandener Speicher ist nicht lesbar; er bleibt "
    "unverändert.":
        "[Order] Existing saved data is unreadable; it remains unchanged.",
    "[Reihenfolge] Speichern nicht bestaetigt; Reihenfolge bleibt entsperrt.":
        "[Order] Save was not confirmed; order remains unlocked.",
    "Reihenfolge für diese Disc gemerkt – beim nächsten Einlegen wird sie "
    "automatisch gesetzt.":
        "Order saved for this disc – it will be applied automatically the next "
        "time the disc is inserted.",
    "Gemerkte Reihenfolge für diese Disc automatisch gesetzt.":
        "Applied the saved order for this disc automatically.",
    " – Inhalts-Prüfung (Gemini) wird übersprungen.":
        " – content verification (Gemini) will be skipped.",
    "Auto-Reihenfolge nach Clip-/Segment-Nummer gesetzt: ":
        "Automatic order set by clip/segment number: ",
    " (Vermutung – mit Vorschau/VLC prüfen).":
        " (estimate – verify with preview/VLC).",
    "⚠ DVD: keine verwertbaren Reihenfolge-Signale (IFO-Titeltabelle "
    "mehrdeutig/nicht lesbar, Laufzeiten zu ähnlich, kein DiscDB-Treffer). "
    "Die Folgen stehen in DISC-Titelreihenfolge – ob „E01“ wirklich die erste "
    "Folge ist, kann die Disc selbst nicht belegen.":
        "⚠ DVD: no usable order signals (IFO title table is ambiguous or "
        "unreadable, runtimes are too similar, and there is no DiscDB match). "
        "Episodes remain in DISC title order – the disc itself cannot prove "
        "that “E01” is actually the first episode.",
    "   Empfehlung: erste Folge per 🖼 Vorschau ansehen (und ggf. mit ▲▼ "
    "verschieben – wird gemerkt) oder die Inhaltsprüfung nutzen (⋯ → „Folgen "
    "per Inhalt prüfen“). Bei aktivierter Option läuft sie nach dem Auto-Rip "
    "automatisch.":
        "   Recommendation: review the first episode with 🖼 Preview (move it "
        "with ▲▼ if needed; the change will be saved), or use content "
        "verification (⋯ → “Verify Episodes by Content”). When enabled, it "
        "runs automatically after the automatic rip.",
    "Reihenfolge-Diagnose": "Order Diagnostics",
    "Keine sicher gebundene Blu-ray-Struktur verfügbar. Disc, ISO oder "
    "BDMV-Ordner bitte erneut scannen.":
        "No safely bound Blu-ray structure is available. Scan the disc, ISO, "
        "or BDMV folder again.",
    "[Diagnose] Analysiere Disc-Reihenfolge (ohne Rippen)…":
        "[Diagnostics] Analyzing disc order (without ripping)…",
    "Struktur-Analyse": "Structure Analysis",
    "[Struktur] Bilde Episoden-Kandidaten (ohne Rippen)…":
        "[Structure] Building episode candidates (without ripping)…",
    "Verifikation fehlgeschlagen": "Verification failed",
    "[Struktur] Hinweis: nur ORDNUNG, keine Identitaet – welche Folge welche "
    "ist, klaert erst die Content-ID.":
        "[Structure] Note: this establishes ORDER only, not identity – content "
        "ID is still required to identify each episode.",
    "[Voting] Keine Reihenfolge-Stimmen verfügbar (DVD/keine mpls oder Disc "
    "nicht bereitgestellt).":
        "[Voting] No order votes are available (DVD/no MPLS, or disc not "
        "mounted).",
    "unbekannt": "unknown",
    "Leave-one-family-out stabil": "stable under leave-one-family-out",
    "nicht familien-stabil": "not family-stable",
    "   Strittige Position(en): ": "   Disputed position(s): ",
    " – nur diese ggf. per Vorschau prüfen.":
        " – review only these with preview if needed.",
    "   (* = Gewicht durch Lern-Feedback deiner gelösten Discs angepasst)":
        "   (* = weight adjusted using learning feedback from discs you "
        "resolved)",
    "✓ Reihenfolge bestätigt": "✓ Order Confirmed",
    "Diese Reihenfolge wurde von dir manuell bestätigt.":
        "You confirmed this order manually.",
    "≈ Reihenfolge wahrscheinlich korrekt": "≈ Order Likely Correct",
    "Die Einigkeit stammt aus korrelierten Nummernquellen; eine Inhalts- oder "
    "Menüprüfung bleibt sinnvoll.":
        "The agreement comes from correlated numeric sources; content or menu "
        "verification is still recommended.",
    "⚠ Reihenfolge unsicher": "⚠ Order Uncertain",
    "Die unabhängigen Belege widersprechen sich. Bitte nur die markierten "
    "Folgen prüfen oder manuell festlegen.":
        "Independent evidence conflicts. Review only the marked episodes or "
        "set their order manually.",
    "· Reihenfolge ungeprüft": "· Order Not Checked",
    "Noch nicht genug belastbare Belege für eine Aussage.":
        "There is not enough reliable evidence to determine the order.",
    "Noch keine Titel – erst „Titel einlesen“.":
        "No Titles Yet – Scan Titles First.",
    "◀ Hauptfilm": "◀ Main Feature",
    "EXTRAS – NAME EINTRAGEN": "EXTRAS – ENTER A NAME",
    "z. B. Making-of…": "e.g., Behind the Scenes…",
    "Keine Audiospuren auf diesem Titel gefunden.":
        "No audio tracks found for this title.",
    "Keine Untertitel auf diesem Titel gefunden.":
        "No subtitles found for this title.",

    # TMDB and series-order UI.
    "🔍 AniList": "🔍 AniList",
    "🔍 TMDB-Suche": "🔍 TMDB Search",
    "TMDB API-Key fehlt": "TMDB API Key Missing",
    "Bitte zuerst den TMDB API-Key in den Einstellungen eintragen.\n\nDie "
    "Einstellungen öffnen sich jetzt automatisch.":
        "Enter the TMDB API key in Settings first.\n\nSettings will open "
        "automatically.",
    "Kein Name eingegeben.": "No name entered.",
    "Suche...": "Searching...",
    "[TMDB] Kein API-Key – Serien-Erkennung übersprungen.":
        "[TMDB] No API key – series detection skipped.",
    "Kein Serienname eingegeben.": "No series name entered.",
    "Suche Serie…": "Searching for series…",
    "Serie nicht gefunden.": "Series not found.",
    "[TMDB] Serie nicht gefunden – bitte Name prüfen und 'TMDB-Suche' nutzen.":
        "[TMDB] Series not found – check the name and use “TMDB Search.”",
    "Serie auswählen": "Select Series",
    "Welche Serie ist gemeint?": "Which series is this?",
    "[TMDB] Alte Auswahl verworfen – Disc, Modus oder Suchanfrage hat sich "
    "geändert.":
        "[TMDB] Outdated selection discarded – the disc, mode, or search "
        "request changed.",
    "TMDB-Auswahl veraltet": "TMDB Selection Is Outdated",
    "Disc, Modus oder Suchanfrage hat sich seit dem Öffnen geändert. Bitte die "
    "Suche erneut öffnen.":
        "The disc, mode, or search request changed after this window opened. "
        "Open the search again.",
    "Abbrechen": "Cancel",
    "[TMDB] Hinweis: Der Detail-Abruf (Genre, Schauspieler, Studio, …) lieferte "
    "nichts – Details unvollständig. 🔍 TMDB-Suche einfach erneut ausführen.":
        "[TMDB] Note: the detail request (genre, cast, studio, …) returned "
        "nothing – details are incomplete. Run 🔍 TMDB Search again.",
    "[TMDB] Keine nutzbare DVD-Reihenfolge – bleibe bei Sende-Reihenfolge.":
        "[TMDB] No usable DVD order – keeping broadcast order.",
    "Sende-Reihenfolge aktiv (Standard).":
        "Broadcast order active (default).",
    "DVD-Reihenfolge": "DVD Order",
    "Das gilt nur für Serien (TMDB).":
        "This applies only to series (TMDB).",
    "Für diese Serie hat TMDB keine eigene DVD-Reihenfolge hinterlegt (oder "
    "sie wurde noch nicht geladen). Es bleibt bei der Sende-Reihenfolge.":
        "TMDB has no separate DVD order for this series (or it has not loaded "
        "yet). Broadcast order remains active.",
    "[Match] Laufzeit-Abgleich übersprungen – gesicherte Reihenfolge hat "
    "Vorrang.":
        "[Match] Runtime matching skipped – the verified order takes priority.",
}


REGEX_TRANSLATIONS: tuple[tuple[str, str], ...] = (
    # ISO byte progress.  Keep formatted sizes, speeds, and durations verbatim.
    (
        r"^(?P<done>.+?) von (?P<total>.+?) gelesen · "
        r"(?P<speed>.+?)/s · noch ca\. (?P<remaining>.+)$",
        r"\g<done> of \g<total> read · \g<speed>/s · about "
        r"\g<remaining> remaining",
    ),
    (
        r"^(?P<done>.+?) von (?P<total>.+?) gelesen · (?P<speed>.+?)/s$",
        r"\g<done> of \g<total> read · \g<speed>/s",
    ),
    (
        r"^(?P<done>.+?) von (?P<total>.+?) gelesen$",
        r"\g<done> of \g<total> read",
    ),
    (r"^(?P<done>.+?) gelesen$", r"\g<done> read"),
    (
        r"^=== Ultra-Sitzung (?P<timestamp>.+) ===\n$",
        r"=== Ultra Session \g<timestamp> ===\n",
    ),

    # Profiles, drive display, selected mode, and metadata counters.
    (
        r"^Eigenes Profil · setzt: (?P<fields>.+)$",
        r"Custom profile · sets: \g<fields>",
    ),
    (
        r"^Profil „(?P<name>.+?)“ angewendet\.(?P<info> – .+)?$",
        r"Profile “\g<name>” applied.\g<info>",
    ),
    (
        r"^Profil konnte nicht angewendet werden: (?P<error>[\s\S]+)$",
        r"Profile could not be applied: \g<error>",
    ),
    (r"^LW (?P<index>\d+)$", r"Drive \g<index>"),
    (
        r"^(?P<lead>  )?✓ Ausgewählt: Film(?P<trail>  )?$",
        r"\g<lead>✓ Selected: Movie\g<trail>",
    ),
    (
        r"^(?P<lead>  )?✓ Ausgewählt: Serie(?P<trail>  )?$",
        r"\g<lead>✓ Selected: Series\g<trail>",
    ),
    (
        r"^(?P<lead>  )?✓ Ausgewählt: Anime(?P<trail>  )?$",
        r"\g<lead>✓ Selected: Anime\g<trail>",
    ),
    (r"^(?P<count>\d+) Episoden$", r"\g<count> episodes"),
    (
        r"^(?P<shown>\d+) Felder aktiv · (?P<removed>\d+) entfernt$",
        r"\g<shown> fields active · \g<removed> removed",
    ),
    (r"^(?P<shown>\d+) Felder aktiv$", r"\g<shown> fields active"),
    (
        r"^⚠ 1:1 NICHT garantiert: „Nach dem Rip automatisch komprimieren“ "
        r"und „Lautstärke angleichen“ ist aktiviert – das verändert den "
        r"Inhalt\. In den Einstellungen ausschalten für bitgenaue Rips\.$",
        r"⚠ 1:1 NOT guaranteed: “Compress automatically after ripping” and "
        r"“Normalize volume” are enabled – this changes the content. Disable "
        r"them in Settings for bit-exact rips.",
    ),
    (
        r"^⚠ 1:1 NICHT garantiert: „Nach dem Rip automatisch komprimieren“ "
        r"ist aktiviert – das verändert den Inhalt\. In den Einstellungen "
        r"ausschalten für bitgenaue Rips\.$",
        r"⚠ 1:1 NOT guaranteed: “Compress automatically after ripping” is "
        r"enabled – this changes the content. Disable it in Settings for "
        r"bit-exact rips.",
    ),
    (
        r"^⚠ 1:1 NICHT garantiert: „Lautstärke angleichen“ ist aktiviert – "
        r"das verändert den Inhalt\. In den Einstellungen ausschalten für "
        r"bitgenaue Rips\.$",
        r"⚠ 1:1 NOT guaranteed: “Normalize volume” is enabled – this changes "
        r"the content. Disable it in Settings for bit-exact rips.",
    ),

    # Source-bound status headings with a live percentage.
    (
        r"^ISO wird vor dem Bereitstellen geprüft · (?P<percent>\d+) %$",
        r"Verifying ISO Before Mounting · \g<percent> %",
    ),
    (
        r"^ISO wird abschließend bestätigt · (?P<percent>\d+) %$",
        r"Completing ISO Verification · \g<percent> %",
    ),
    (
        r"^ISO wird vollständig geprüft · (?P<percent>\d+) %$",
        r"Verifying ISO Completely · \g<percent> %",
    ),
    (
        r"^ISO wird unverändert bestätigt · (?P<percent>\d+) %$",
        r"Confirming the ISO Is Unchanged · \g<percent> %",
    ),

    # Watched sources and ISO mounting.
    (
        r"^\[Watch\] Neue ISO erkannt: (?P<name>.+?) – wird eingelesen…$",
        r"[Watch] New ISO detected: \g<name> – scanning…",
    ),
    (
        r"^\[Watch\] Scan abgebrochen: Der Queue-Zustand konnte nicht sicher "
        r"gespeichert werden; Quelle ist wieder retry-fähig\.$",
        r"[Watch] Scan canceled: the queue state could not be saved safely; "
        r"the source can be retried.",
    ),
    (
        r"^\[Watch\] Scan abgebrochen: Der Queue-Zustand konnte nicht sicher "
        r"gespeichert werden; Reservation bleibt bis zur sicheren Klärung "
        r"blockiert\.$",
        r"[Watch] Scan canceled: the queue state could not be saved safely; "
        r"the reservation remains blocked until its state is resolved safely.",
    ),
    (
        r"^\[Watch\] Neuer Disc-Ordner erkannt: (?P<name>.+?) \(BDMV\)\. "
        r"Direkte Ordner sind erkannt, werden aber wegen fehlender "
        r"Windows-Mount-/Menüidentität nicht automatisch gerippt\.$",
        r"[Watch] New disc folder detected: \g<name> (BDMV). Direct folders "
        r"are recognized but are not ripped automatically because Windows "
        r"mount/menu identity is unavailable.",
    ),
    (
        r"^\[ISO\] In Windows bereitgestellt \((?P<drive>[A-Za-z]):\) – "
        r"Reihenfolge-Analyse läuft jetzt auf der echten Disc-Struktur\.$",
        r"[ISO] Mounted in Windows (\g<drive>:) – order analysis is now "
        r"running on the actual disc structure.",
    ),
    (
        r"^\[ISO\] Abschlussfehler: (?P<error>[\s\S]+)$",
        r"[ISO] Finalization error: \g<error>",
    ),
    (
        r"^\[ISO\] Hintergrundfehler: (?P<error>[\s\S]+)$",
        r"[ISO] Background error: \g<error>",
    ),
    (
        r"^\[DiscDB\] ✓ Disc erkannt: (?P<series>.+?) – "
        r"(?P<release>.+?) / (?P<disc>.+?) \(Trefferquote "
        r"(?P<score>\d+)%\)\. Episoden S(?P<season>[^ ]+) "
        r"E(?P<first>[^–]+)–E(?P<last>.+)\.$",
        r"[DiscDB] ✓ Disc detected: \g<series> – \g<release> / \g<disc> "
        r"(match \g<score>%). Episodes S\g<season> "
        r"E\g<first>–E\g<last>.",
    ),
    (
        r"^\[DiscDB\] Hinweis: Laut Community beginnt diese Disc bei Episode "
        r"(?P<first>\d+) – eingestellt ist (?P<current>\d+)\. Ggf\. "
        r"Episodenfeld anpassen\.$",
        r"[DiscDB] Note: according to the community, this disc starts at "
        r"episode \g<first> – the current setting is \g<current>. Adjust the "
        r"episode field if needed.",
    ),

    # Callback and log-view messages.
    (
        r"^Thread-Crash \((?P<kind>[^)]+)\):\n"
        r"(?P<traceback>[\s\S]+)$",
        r"Thread crash (\g<kind>):\n\g<traceback>",
    ),
    (
        r"^Fehler beim Nachbau der Views \(Schritt (?P<step>\d+)\)$",
        r"Error rebuilding views (step \g<step>)",
    ),
    (
        r"^\[Fehler\] (?P<kind>[^:]+): (?P<error>[\s\S]+?)  "
        r"\(Details im Logfile\)$",
        r"[Error] \g<kind>: \g<error>  (details in the log file)",
    ),
    (
        r"^\[Log\] (?P<count>\d+) Zeile\(n\) in die Zwischenablage kopiert\.$",
        r"[Log] \g<count> line(s) copied to the clipboard.",
    ),

    # Active scan progress and safety checks.
    (
        r"^MakeMKV arbeitet · (?P<titles>\d+) Titel gefunden · "
        r"(?P<skipped>\d+) übersprungen · (?P<elapsed>.+)$",
        r"MakeMKV is working · \g<titles> titles found · \g<skipped> skipped "
        r"· \g<elapsed>",
    ),
    (
        r"^\(Überspringe Titel < (?P<seconds>\d+)s gegen Fake-Playlists\)$",
        r"(Skipping titles < \g<seconds>s to filter fake playlists)",
    ),
    (
        r"^Sicherheitsprüfung vor der Titelanalyse für Laufwerk "
        r"(?P<drive>\d+)\.$",
        r"Safety check before title analysis for drive \g<drive>.",
    ),
    (
        r"^MakeMKV prüft Laufwerk (?P<drive>\d+) · Playlists, Kapitel und "
        r"Spuren$",
        r"MakeMKV is checking drive \g<drive> · playlists, chapters, and "
        r"tracks",
    ),
    (
        r"^\[Scan\] Zeitlimit \((?P<seconds>\d+)s\) erreicht – die Disc wurde "
        r"nicht fertig analysiert\. Tipp: 'Scan-Timeout' in den Einstellungen "
        r"erhöhen oder die Mindest-Titellänge höher setzen \(und MakeMKV "
        r"schließen\)\.$",
        r"[Scan] Time limit (\g<seconds>s) reached – disc analysis did not "
        r"finish. Tip: Increase “Scan Timeout” in Settings or raise the "
        r"minimum title length (and close MakeMKV).",
    ),
    (
        r"^\[META\] Disc-Titel laut Disc-Library: „(?P<title>[\s\S]+)“\.$",
        r"[META] Disc title reported by the disc library: “\g<title>”.",
    ),
    (
        r"^\[Menü\] Disc-Menü nennt (?P<count>\d+) Episode\(n\) – nützlich "
        r"zur Trennung von Folgen und Extras\.$",
        r"[Menu] The disc menu lists \g<count> episode(s) – useful for "
        r"separating episodes from extras.",
    ),
    (
        r"^Staffel (?P<season>\d+) aus Disc-Name erkannt\.$",
        r"Season \g<season> detected from the disc name.",
    ),
    (
        r"^Auto-Rip: nächste Disc → fortlaufend ab Episode "
        r"(?P<episode>\d+) \(vorige Disc endete bei (?P<previous>\d+)\)\.$",
        r"Automatic rip: next disc → continuing at episode \g<episode> "
        r"(previous disc ended at \g<previous>).",
    ),
    (
        r"^Disc (?P<disc>\d+): fortlaufend → Start-Episode (?P<episode>\d+) "
        r"\(vorige Disc endete bei (?P<previous>\d+)\)\.$",
        r"Disc \g<disc>: continuing → starting episode \g<episode> "
        r"(previous disc ended at \g<previous>).",
    ),
    (
        r"^Disc (?P<disc>\d+): erneut gescannt → Start-Episode "
        r"(?P<episode>\d+)\.$",
        r"Disc \g<disc>: scanned again → starting episode \g<episode>.",
    ),
    (
        r"^Disc (?P<disc>\d+) erkannt → Start-Episode (?P<episode>\d+) "
        r"\((?P<per_disc>\d+) Ep/Disc\)\.$",
        r"Disc \g<disc> detected → starting episode \g<episode> "
        r"(\g<per_disc> ep/disc).",
    ),
    (r"^(?P<count>\d+) Titel gefunden$", r"\g<count> titles found"),
    (
        r"^(?P<count>\d+) Titel wurden sicher eingelesen\.$",
        r"\g<count> titles were scanned safely.",
    ),
    (
        r"^(?P<count>\d+) Titel wurden gefunden\. Als Nächstes Auswahl, "
        r"Sprachen und Reihenfolge prüfen\.$",
        r"\g<count> titles were found. Next, review the selection, languages, "
        r"and order.",
    ),
    (
        r"^Disc: '(?P<name>[\s\S]+)' – (?P<count>\d+) Titel$",
        r"Disc: '\g<name>' – \g<count> titles",
    ),
    (
        r"^\[AniList\] Gleicher Anime: (?P<name>.+?) \(Disc "
        r"(?P<disc>\d+)\)$",
        r"[AniList] Same anime: \g<name> (Disc \g<disc>)",
    ),
    (
        r"^\[Auto\] Starte Auto-Rip der neuen Disc "
        r"\((?P<count>\d+) Episoden\)\.$",
        r"[Auto] Starting automatic rip of the new disc "
        r"(\g<count> episodes).",
    ),
    (
        r"^\[FEHLER\] Scan: (?P<error>[\s\S]+)$",
        r"[ERROR] Scan: \g<error>",
    ),
    (r"^Alle Titel angezeigt: (?P<count>\d+)$", r"Showing all titles: \g<count>"),
    (
        r"^\[Menü\] Hinweis: Disc-Menü nennt (?P<menu>\d+) Folgen, in der "
        r"Liste sind nur (?P<listed>\d+) – evtl\. wurde eine Folge zu streng "
        r"gefiltert \(„Alle Titel anzeigen“ prüfen\)\.$",
        r"[Menu] Note: the disc menu lists \g<menu> episodes, but only "
        r"\g<listed> are shown – an episode may have been filtered too "
        r"strictly (check “Show All Titles”).",
    ),
    (
        r"^\[Menü\] Disc-Menü nennt (?P<menu>\d+) Folgen – "
        r"(?P<count>\d+) abweichende\(r\) Titel als Extra aussortiert: "
        r"(?P<titles>[\s\S]+)\. \(Extras-Rip: 📦 bzw\. Specials\)$",
        r"[Menu] The disc menu lists \g<menu> episodes – \g<count> additional "
        r"title(s) were classified as extras: \g<titles>. "
        r"(Extras rip: 📦 or Specials)",
    ),

    # Menu evidence, saved order, and consensus.
    (
        r"^\[Menü\] Disc benennt (?P<playlist>\d{5}\.mpls) als Hauptfilm – "
        r"der Titel ist aber nicht in der Liste "
        r"\(Mindestlänge/Filter\?\)\.$",
        r"[Menu] The disc identifies \g<playlist> as the main feature – that "
        r"title is not in the list (minimum length/filter?).",
    ),
    (
        r"^\[Menü\] Hauptfilm laut Disc-Menü: "
        r"(?P<playlist>\d{5}\.mpls) – Titel ausgewählt "
        r"\(Authoring-Projektdatei, Prüfkette bestanden\)\.$",
        r"[Menu] Main feature according to the disc menu: \g<playlist> – "
        r"title selected (authoring project file, verification chain passed).",
    ),
    (
        r"^\[Muster\] Serien-Muster gemerkt: mpls-(?P<pattern>.+?) – stimmt "
        r"bei der nächsten Disc dieser Staffel mit\.$",
        r"[Pattern] Series pattern saved: mpls-\g<pattern> – it will be "
        r"compared with the next disc in this season.",
    ),
    (
        r"^\[Reihenfolge\] Folge manuell verschoben \(Platz "
        r"(?P<from>\d+) → (?P<to>\d+)\)\.$",
        r"[Order] Episode moved manually (position \g<from> → \g<to>).",
    ),
    (
        r"^✓ Diese Blu-ray/Disc hast du schon bearbeitet und die Reihenfolge "
        r"selbst bestätigt: diese Disc \(zuletzt (?P<date>.+?)\) – "
        r"Inhalts-Prüfung \(Gemini\) wird übersprungen\.$",
        r"✓ You have already processed this Blu-ray/disc and confirmed its "
        r"order: this disc (last processed \g<date>) – content verification "
        r"(Gemini) "
        r"will be skipped.",
    ),
    (
        r"^✓ Diese Blu-ray/Disc hast du schon bearbeitet und die Reihenfolge "
        r"selbst bestätigt: diese Disc – Inhalts-Prüfung \(Gemini\) wird "
        r"übersprungen\.$",
        r"✓ You have already processed this Blu-ray/disc and confirmed its "
        r"order: this disc – content verification (Gemini) will be skipped.",
    ),
    (
        r"^✓ Diese Blu-ray/Disc hast du schon bearbeitet und die Reihenfolge "
        r"selbst bestätigt: (?P<title>[\s\S]+?) \(zuletzt (?P<date>.+?)\) – "
        r"Inhalts-Prüfung \(Gemini\) wird übersprungen\.$",
        r"✓ You have already processed this Blu-ray/disc and confirmed its "
        r"order: \g<title> (last processed \g<date>) – content verification "
        r"(Gemini) "
        r"will be skipped.",
    ),
    (
        r"^✓ Diese Blu-ray/Disc hast du schon bearbeitet und die Reihenfolge "
        r"selbst bestätigt: (?P<title>[\s\S]+?) – Inhalts-Prüfung \(Gemini\) "
        r"wird übersprungen\.$",
        r"✓ You have already processed this Blu-ray/disc and confirmed its "
        r"order: \g<title> – content verification (Gemini) will be skipped.",
    ),
    (
        r"^✓ Diese Blu-ray/Disc hast du schon bearbeitet und die Reihenfolge "
        r"selbst bestätigt: diese Disc$",
        r"✓ You have already processed this Blu-ray/disc and confirmed its "
        r"order: this disc",
    ),
    (
        r"^✓ Diese Blu-ray/Disc hast du schon bearbeitet und die Reihenfolge "
        r"selbst bestätigt: (?P<title>[\s\S]+)$",
        r"✓ You have already processed this Blu-ray/disc and confirmed its "
        r"order: \g<title>",
    ),
    (
        r"^ℹ Diese Disc hast du schon einmal bearbeitet: diese Disc$",
        r"ℹ You have processed this disc before: this disc",
    ),
    (
        r"^ℹ Diese Disc hast du schon einmal bearbeitet: "
        r"(?P<title>[\s\S]+)$",
        r"ℹ You have processed this disc before: \g<title>",
    ),
    (r"^ \(zuletzt (?P<date>.+)\)$", r" (last processed \g<date>)"),
    (
        r"^Auto-Reihenfolge aus der versiegelten Disc-Analyse: "
        r"(?P<order>.+)$",
        r"Automatic order from the sealed disc analysis: \g<order>",
    ),
    (
        r"^Auto-Reihenfolge aus (?P<source>.+?): (?P<order>.+)$",
        r"Automatic order from \g<source>: \g<order>",
    ),
    (
        r"^der versiegelten Disc-Analyse liefert dieselbe "
        r"Reihenfolge-Hypothese\.$",
        r"The sealed disc analysis provides the same order hypothesis.",
    ),
    (
        r"^(?P<source>.+?) liefert dieselbe Reihenfolge-Hypothese\.$",
        r"\g<source> provides the same order hypothesis.",
    ),
    (
        r"^Auto-Reihenfolge nach Clip-/Segment-Nummer gesetzt: "
        r"(?P<order>.+?) \(Vermutung – mit Vorschau/VLC prüfen\)\.$",
        r"Automatic order set by clip/segment number: \g<order> "
        r"(estimate – verify with Preview/VLC).",
    ),
    (
        r"^\[Menü\] Laut Disc-Menü beginnt diese Disc bei Episode "
        r"(?P<first>\d+) – eingestellt ist (?P<current>\d+)\. Ggf\. "
        r"Episodenfeld anpassen\.$",
        r"[Menu] According to the disc menu, this disc starts at episode "
        r"\g<first> – the current setting is \g<current>. Adjust the episode "
        r"field if needed.",
    ),
    (
        r"^✓ Reihenfolge bestätigt: (?P<sources>.+?) stimmen überein "
        r"\((?P<families>\d+) unabhängige Evidenzfamilien, "
        r"(?P<share>\d+)% korrelationsbegrenztes Stimmgewicht, stabil beim "
        r"Weglassen jeder Familie\) – kein Prüfen nötig\.$",
        r"✓ Order confirmed: \g<sources> agree (\g<families> independent "
        r"evidence families, \g<share>% correlation-capped vote weight, stable "
        r"when each family is omitted) – no further review needed.",
    ),
    (
        r"^✓ Reihenfolge automatisch auf den Konsens von (?P<sources>.+?) "
        r"korrigiert: (?P<order>.+)\.$",
        r"✓ Order automatically corrected to the consensus from \g<sources>: "
        r"\g<order>.",
    ),
    (
        r"^⚠ Konsens (?P<sources>.+?): (?P<order>.+?) ließ sich nicht "
        r"anwenden – bitte prüfen\.$",
        r"⚠ Consensus from \g<sources>: \g<order> could not be applied – "
        r"review it.",
    ),
    (
        r"^⚠ Aktuelle \(gesperrte\) Reihenfolge weicht vom Konsens ab! "
        r"(?P<sources>.+?): (?P<best>.+?) – aktuell: (?P<current>.+?)\. "
        r"Bitte prüfen\.$",
        r"⚠ The current (locked) order differs from the consensus! "
        r"\g<sources>: \g<best> – current: \g<current>. Review it.",
    ),
    (
        r"^ℹ Einigkeit stammt aus der DVD-Titelfolge "
        r"\((?P<sources>.+?)\) – das belegt das Disc-Authoring, nicht die "
        r"Sendereihenfolge\. Im Zweifel erste Folge per 🖼 Vorschau ansehen "
        r"oder die Inhaltsprüfung nutzen\.$",
        r"ℹ Agreement comes from the DVD title sequence (\g<sources>) – this "
        r"supports the disc authoring order, not the broadcast order. If in "
        r"doubt, review the first episode with 🖼 Preview or use content "
        r"verification.",
    ),
    (
        r"^⚠ Einigkeit stammt nur aus Nummern-Quellen "
        r"\((?P<sources>.+?)\) – bei Discs mit Java-Menü \(BD-J\) können die "
        r"GEMEINSAM falsch liegen\. Echte Reihenfolge holen: VLC-Menü → "
        r"„🧭 Virtuelle Menüabfrage \(geführt\)…“ \(jede Folge im Disc-Menü "
        r"starten und einzeln bestätigen\)\.$",
        r"⚠ Agreement comes only from numeric sources (\g<sources>) – on "
        r"discs with a Java menu (BD-J), they can all be wrong together. Get "
        r"the actual order from VLC Menu → “🧭 Guided Virtual Menu Check…” "
        r"(start and confirm each episode individually in the disc menu).",
    ),
    (
        r"^✓ Reihenfolge wahrscheinlich korrekt \(Rang-Konsens aus "
        r"(?P<methods>\d+) Methoden, (?P<percent>\d+)% Übereinstimmung\)\.$",
        r"✓ Order is likely correct (rank consensus from \g<methods> methods, "
        r"\g<percent>% agreement).",
    ),
    (
        r"^≈ Wahrscheinlichste Reihenfolge gesetzt \(Rang-Konsens, "
        r"(?P<percent>\d+)% Übereinstimmung\): (?P<order>.+?) – im Zweifel "
        r"kurz per Vorschau prüfen\.$",
        r"≈ Most likely order applied (rank consensus, \g<percent>% "
        r"agreement): \g<order> – review briefly with Preview if in doubt.",
    ),
    (
        r"^ℹ Rang-Konsens \((?P<percent>\d+)% Übereinstimmung\) weicht von "
        r"der gesperrten Reihenfolge ab: (?P<best>.+?) – aktuell: "
        r"(?P<current>.+?)\.$",
        r"ℹ Rank consensus (\g<percent>% agreement) differs from the locked "
        r"order: \g<best> – current: \g<current>.",
    ),
    (
        r"^⚠ Reihenfolge unsicher – Methoden widersprechen sich deutlich\. "
        r"(?P<details>[\s\S]+)\. Bitte per Vorschau/VLC prüfen\.$",
        r"⚠ Order uncertain – methods conflict substantially. \g<details>. "
        r"Review with Preview/VLC.",
    ),
    (
        r"^   Wahrscheinlichster Kandidat \(gewichteter Rang-Konsens\): "
        r"(?P<order>.+)$",
        r"   Most likely candidate (weighted rank consensus): \g<order>",
    ),
    (
        r"^   Uneinigkeit betrifft nur Position\(en\) (?P<positions>.+?) – "
        r"nur diese Folge\(n\) kurz prüfen, der Rest ist einstimmig\.$",
        r"   Disagreement affects only position(s) \g<positions> – briefly "
        r"review only those episode(s); the rest are unanimous.",
    ),
    (
        r"^ℹ Reihenfolge nur durch eine Methode bestimmt "
        r"\((?P<method>.+?)\) – nicht gegengeprüft\. Im Zweifel kurz per "
        r"Vorschau/VLC prüfen\.$",
        r"ℹ Order determined by only one method (\g<method>) – not "
        r"cross-checked. Review briefly with Preview/VLC if in doubt.",
    ),

    # Diagnostic and structure-analysis output.  Payload values and paths stay
    # unchanged because they come from the bound disc or another subsystem.
    (
        r"^\[Diagnose\] Ergebnis verworfen – die gebundene Quelle ist nicht "
        r"mehr unverändert \((?P<reason>[\s\S]+)\)\.$",
        r"[Diagnostics] Result discarded – the bound source is no longer "
        r"unchanged (\g<reason>).",
    ),
    (
        r"^\[Struktur\] Ergebnis verworfen – die gebundene Quelle ist nicht "
        r"mehr unverändert \((?P<reason>[\s\S]+)\)\.$",
        r"[Structure] Result discarded – the bound source is no longer "
        r"unchanged (\g<reason>).",
    ),
    (
        r"^\[Struktur\] FEHLER: Artefakt-Commit: "
        r"(?P<error>[\s\S]+)$",
        r"[Structure] ERROR: Artifact commit: \g<error>",
    ),
    (
        r"^\[Struktur\] FEHLER: (?P<error>[\s\S]+)$",
        r"[Structure] ERROR: \g<error>",
    ),
    (
        r"^\[Struktur\] (?P<count>\d+) Episoden-Kandidaten "
        r"\(in Disc-Reihenfolge\):$",
        r"[Structure] \g<count> episode candidates (in disc order):",
    ),
    (
        r"^   (?P<index>\d+)\. (?P<playlist>.+?)  (?P<duration>.+?)  "
        r"(?P<chapters>\d+) Kapitel  Segmente: (?P<segments>[\s\S]+)$",
        r"   \g<index>. \g<playlist>  \g<duration>  \g<chapters> chapters  "
        r"segments: \g<segments>",
    ),
    (
        r"^\[Struktur\] Play-All: (?P<playlist>.+?) "
        r"\((?P<duration>.+?)\)$",
        r"[Structure] Play All: \g<playlist> (\g<duration>)",
    ),
    (
        r"^\[Struktur\] aussortiert: (?P<playlist>.+?) – "
        r"(?P<reason>.+?) \(behalten: (?P<kept>.+?)\)$",
        r"[Structure] filtered out: \g<playlist> – \g<reason> "
        r"(kept: \g<kept>)",
    ),
    (
        r"^\[Struktur\] aussortiert: (?P<playlist>.+?) – "
        r"(?P<reason>[\s\S]+)$",
        r"[Structure] filtered out: \g<playlist> – \g<reason>",
    ),
    (
        r"^\[Struktur\] Reihenfolge-Hypothese: (?P<order>.+?) "
        r"\(Methode: (?P<method>.+?), Konfidenz: "
        r"(?P<confidence>.+?)\)$",
        r"[Structure] Order hypothesis: \g<order> (method: \g<method>, "
        r"confidence: \g<confidence>)",
    ),
    (
        r"^\[Struktur\] ! (?P<note>[\s\S]+)$",
        r"[Structure] ! \g<note>",
    ),
    (
        r"^\[Struktur\] geschrieben: (?P<path>[\s\S]+)$",
        r"[Structure] written: \g<path>",
    ),

    # Voting report.
    (
        r"^\[Voting\] (?P<count>\d+) Stimmen für diese Disc:$",
        r"[Voting] \g<count> votes for this disc:",
    ),
    (
        r"^   (?P<name>.+?) \(Familie (?P<family>.+?), Gewicht "
        r"(?P<weight>[0-9.]+\*?)\): (?P<order>.+)$",
        r"   \g<name> (family \g<family>, weight \g<weight>): \g<order>",
    ),
    (
        r"^\[Voting\] Ergebnis: BESTAETIGT \(Übereinstimmung "
        r"(?P<agreement>\d+)%, Stimmgewicht (?P<weight>\d+)%, "
        r"(?P<families>\d+) Evidenzfamilien, Leave-one-family-out stabil\) – "
        r"aktuell angewandt: (?P<order>.+)$",
        r"[Voting] Result: CONFIRMED (agreement \g<agreement>%, vote weight "
        r"\g<weight>%, \g<families> evidence families, stable under "
        r"leave-one-family-out) – currently applied: \g<order>",
    ),
    (
        r"^\[Voting\] Ergebnis: BESTAETIGT \(Übereinstimmung "
        r"(?P<agreement>\d+)%, Stimmgewicht (?P<weight>\d+)%, "
        r"(?P<families>\d+) Evidenzfamilien, nicht familien-stabil\) – "
        r"aktuell angewandt: (?P<order>.+)$",
        r"[Voting] Result: CONFIRMED (agreement \g<agreement>%, vote weight "
        r"\g<weight>%, \g<families> evidence families, not family-stable) – "
        r"currently applied: \g<order>",
    ),
    (
        r"^\[Voting\] Ergebnis: WAHRSCHEINLICH \(Übereinstimmung "
        r"(?P<agreement>\d+)%, Stimmgewicht (?P<weight>\d+)%, "
        r"(?P<families>\d+) Evidenzfamilien, Leave-one-family-out stabil\) – "
        r"aktuell angewandt: (?P<order>.+)$",
        r"[Voting] Result: LIKELY (agreement \g<agreement>%, vote weight "
        r"\g<weight>%, \g<families> evidence families, stable under "
        r"leave-one-family-out) – currently applied: \g<order>",
    ),
    (
        r"^\[Voting\] Ergebnis: WAHRSCHEINLICH \(Übereinstimmung "
        r"(?P<agreement>\d+)%, Stimmgewicht (?P<weight>\d+)%, "
        r"(?P<families>\d+) Evidenzfamilien, nicht familien-stabil\) – "
        r"aktuell angewandt: (?P<order>.+)$",
        r"[Voting] Result: LIKELY (agreement \g<agreement>%, vote weight "
        r"\g<weight>%, \g<families> evidence families, not family-stable) – "
        r"currently applied: \g<order>",
    ),
    (
        r"^\[Voting\] Ergebnis: UNSICHER \(Übereinstimmung "
        r"(?P<agreement>\d+)%, Stimmgewicht (?P<weight>\d+)%, "
        r"(?P<families>\d+) Evidenzfamilien, Leave-one-family-out stabil\) – "
        r"aktuell angewandt: (?P<order>.+)$",
        r"[Voting] Result: UNCERTAIN (agreement \g<agreement>%, vote weight "
        r"\g<weight>%, \g<families> evidence families, stable under "
        r"leave-one-family-out) – currently applied: \g<order>",
    ),
    (
        r"^\[Voting\] Ergebnis: UNSICHER \(Übereinstimmung "
        r"(?P<agreement>\d+)%, Stimmgewicht (?P<weight>\d+)%, "
        r"(?P<families>\d+) Evidenzfamilien, nicht familien-stabil\) – "
        r"aktuell angewandt: (?P<order>.+)$",
        r"[Voting] Result: UNCERTAIN (agreement \g<agreement>%, vote weight "
        r"\g<weight>%, \g<families> evidence families, not family-stable) – "
        r"currently applied: \g<order>",
    ),
    (
        r"^\[Voting\] Ergebnis: UNGEPRUEFT \(Übereinstimmung "
        r"(?P<agreement>\d+)%, Stimmgewicht (?P<weight>\d+)%, "
        r"(?P<families>\d+) Evidenzfamilien, Leave-one-family-out stabil\) – "
        r"aktuell angewandt: (?P<order>.+)$",
        r"[Voting] Result: UNCHECKED (agreement \g<agreement>%, vote weight "
        r"\g<weight>%, \g<families> evidence families, stable under "
        r"leave-one-family-out) – currently applied: \g<order>",
    ),
    (
        r"^\[Voting\] Ergebnis: UNGEPRUEFT \(Übereinstimmung "
        r"(?P<agreement>\d+)%, Stimmgewicht (?P<weight>\d+)%, "
        r"(?P<families>\d+) Evidenzfamilien, nicht familien-stabil\) – "
        r"aktuell angewandt: (?P<order>.+)$",
        r"[Voting] Result: UNCHECKED (agreement \g<agreement>%, vote weight "
        r"\g<weight>%, \g<families> evidence families, not family-stable) – "
        r"currently applied: \g<order>",
    ),
    (
        r"^   Strittige Position\(en\): (?P<positions>.+?) – nur diese ggf\. "
        r"per Vorschau prüfen\.$",
        r"   Disputed position(s): \g<positions> – review only these with "
        r"Preview if needed.",
    ),

    # Order status row and title/track display.
    (
        r"^  ✓ Reihenfolge bestätigt  $",
        r"  ✓ Order Confirmed  ",
    ),
    (
        r"^  ≈ Reihenfolge wahrscheinlich korrekt  $",
        r"  ≈ Order Likely Correct  ",
    ),
    (
        r"^  ⚠ Reihenfolge unsicher  $",
        r"  ⚠ Order Uncertain  ",
    ),
    (
        r"^  · Reihenfolge ungeprüft  $",
        r"  · Order Not Checked  ",
    ),
    (
        r"^(?P<count>\d+) unabhängige Evidenzfamilien · stabil, wenn jede "
        r"Familie einzeln weggelassen wird$",
        r"\g<count> independent evidence families · stable when each family "
        r"is omitted individually",
    ),
    (
        r"^(?P<count>\d+) unabhängige Evidenzfamilien stimmen überein$",
        r"\g<count> independent evidence families agree",
    ),
    (
        r"^(?P<count>\d+) Evidenzfamilien liefern einen guten Kandidaten, "
        r"aber noch keine stabile Bestätigung\.$",
        r"\g<count> evidence families provide a strong candidate, but not yet "
        r"a stable confirmation.",
    ),
    (
        r"^Die unabhängigen Belege widersprechen sich\. Bitte nur die "
        r"markierten Folgen prüfen oder manuell festlegen\. – strittig: Folge "
        r"(?P<episodes>.+)$",
        r"Independent evidence conflicts. Review only the marked episodes or "
        r"set their order manually. – disputed: episode \g<episodes>",
    ),
    (
        r"^(?P<prefix>\[\d+\]  .+?  \d{5}\.mpls)  ◀ Hauptfilm$",
        r"\g<prefix>  ◀ Main Feature",
    ),
    (r"^Spur (?P<id>.+)$", r"Track \g<id>"),
    (
        r"^\[Spuren\] Titel (?P<title>.+?): keine Untertitel erkannt, aber "
        r"unklassifizierte Streams vorhanden: (?P<streams>[\s\S]+)$",
        r"[Tracks] Title \g<title>: no subtitles detected, but unclassified "
        r"streams are present: \g<streams>",
    ),
    (
        r"^\[Spuren\] Titel (?P<title>.+?): MakeMKV meldet für diesen Titel "
        r"tatsächlich keine Untertitel-Streams \(die Disc führt ihre "
        r"Untertitel evtl\. nur über andere Playlists\)\.$",
        r"[Tracks] Title \g<title>: MakeMKV reports no subtitle streams for "
        r"this title (the disc may expose subtitles only through other "
        r"playlists).",
    ),

    # TMDB and series metadata.  Search results, titles, years, and error text
    # are captured unchanged.
    (
        r"^\[TMDB\] Serie automatisch erkannt: (?P<title>.+?) "
        r"\((?P<year>.*?)\) – aus (?P<count>\d+) Treffern\. Falls falsch: "
        r"Knopf 'TMDB-Suche'\.$",
        r"[TMDB] Series detected automatically: \g<title> (\g<year>) – from "
        r"\g<count> results. If incorrect, use “TMDB Search.”",
    ),
    (
        r"^Lade Staffel (?P<season>\d+)…$",
        r"Loading Season \g<season>…",
    ),
    (
        r"^\[TMDB\] DVD-Reihenfolge nicht abrufbar: "
        r"(?P<error>[\s\S]+)$",
        r"[TMDB] DVD order could not be retrieved: \g<error>",
    ),
    (
        r"^\[TMDB\] DVD-Reihenfolge \((?P<count>\d+) Folgen\) für diese Serie "
        r"übernommen \(über Disc-Wechsel beibehalten\)\.$",
        r"[TMDB] DVD order (\g<count> episodes) applied to this series "
        r"(retained across disc changes).",
    ),
    (
        r"^\[TMDB\] DVD-Reihenfolge verfügbar \((?P<count>\d+) Folgen\) – "
        r"falls die Disc in DVD-Reihenfolge produziert ist: Menü "
        r"„VLC/Reihenfolge“ → „DVD-Reihenfolge \(TMDB\) verwenden“\.$",
        r"[TMDB] DVD order available (\g<count> episodes) – if the disc was "
        r"authored in DVD order: VLC → “Series: Toggle DVD Order (TMDB).”",
    ),
    (
        r"^DVD-Reihenfolge passt deutlich besser zu den Disc-Laufzeiten "
        r"\(Abweichung (?P<dvd>\d+)s statt (?P<aired>\d+)s\) – automatisch "
        r"aktiviert\. Rückgängig über Menü „VLC/Reihenfolge“\.$",
        r"DVD order matches the disc runtimes much better (difference "
        r"\g<dvd>s instead of \g<aired>s) – enabled automatically. Undo via "
        r"VLC → “Series: Toggle DVD Order (TMDB).”",
    ),
    (
        r"^DVD-Reihenfolge aktiv \((?P<count>\d+) Folgen\) – Episodentitel "
        r"folgen jetzt der DVD-Order\.$",
        r"DVD order active (\g<count> episodes) – episode titles now follow "
        r"the DVD order.",
    ),
    (
        r"^(?P<meta>[\s\S]+?)  \|  (?P<count>\d+) Episodentitel$",
        r"\g<meta>  |  \g<count> episode titles",
    ),
    (
        r"^\[Match\] uebersprungen: (?P<error>[\s\S]+)$",
        r"[Match] skipped: \g<error>",
    ),
)
