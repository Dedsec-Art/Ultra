"""Reviewed English UI copy for Ultra's auxiliary windows and startup.

The German strings are the canonical runtime text.  Exact matches are
preferred; regular expressions cover only complete, already-rendered dynamic
messages.  Patterns are deliberately anchored and side-effect free so the
caller's fail-safe translation loop can always retain the German source.
"""

from __future__ import annotations


EXACT_TRANSLATIONS: dict[str, str] = {
    # Shared states and actions.
    "Wartend": "Pending",
    "Läuft": "Running",
    "Fertig": "Complete",
    "Fehler": "Error",
    "Bereit": "Ready",
    "Hinweis": "Note",
    "Erfolg": "Success",
    "Warnung": "Warning",
    "Abbrechen": "Cancel",
    "Schließen": "Close",
    "Schliessen": "Close",
    "Speichern": "Save",
    "Wählen …": "Choose…",
    "Anwenden": "Apply",
    "System": "System",
    "Hell": "Light",
    "Dunkel": "Dark",
    "Deutsch": "German",
    "Englisch": "English",

    # Batch queue.
    "▶  Alle starten": "▶  Start All",
    "⏸  Pause": "⏸  Pause",
    "■  Abbrechen": "■  Cancel",
    "Auswahl entfernen": "Remove Selection",
    "Bereit – keine Jobs in Warteschlange": "Ready — no jobs in queue",
    "Nr": "No.",
    "Name": "Name",
    "Status": "Status",
    "Fortschritt": "Progress",
    "Ausgabe": "Output",
    "Log": "Log",
    "Ungueltiger Rip-Auftrag": "Invalid rip job",
    "Ausgabeziel konnte nicht sicher geprueft werden":
        "The output destination could not be verified safely",
    "Ausgabedatei existiert bereits; Batch ueberschreibt keine Ziele":
        "The output file already exists; batch mode never overwrites destinations",
    "Ungueltiger Ausgabepfad": "Invalid output path",
    "Dieses Ausgabeziel ist bereits in der Warteschlange":
        "This output destination is already in the queue",
    "Manuell abgebrochen": "Canceled manually",
    "Alle Jobs abgeschlossen!": "All jobs completed!",
    "Aktueller Auftrag": "Current job",
    "Wird verarbeitet": "Processing",
    "ffmpeg fehlt: sicherer Paket-Vollscan nicht moeglich":
        "ffmpeg is missing: the safe full-package scan is unavailable",
    "Rip-Start abgelehnt: vorheriger Auftrag wird noch beendet":
        "Rip start rejected: the previous job is still finishing",
    "Warteschlange angehalten: Crash-Recovery des letzten Auftrags zuerst "
    "abschliessen.":
        "Queue paused: complete crash recovery for the previous job first.",
    "Angehalten – Crash-Recovery erforderlich":
        "Paused — crash recovery required",
    "Batch läuft noch. Trotzdem schließen?":
        "The batch is still running. Close anyway?",
    "Batch-Modus – Warteschlange": "Batch Mode — Queue",

    # Completion dialogs.
    "Rip abgeschlossen": "Rip Complete",
    "✓  Film gespeichert": "✓  Movie saved",
    "Episode gespeichert": "Episode Saved",
    "✓  Episode gespeichert": "✓  Episode saved",
    "OK": "OK",
    "OK – Beenden": "OK — Exit",

    # Settings: appearance and profiles.
    "Erscheinungsbild": "Appearance",
    "Design-Modus": "Theme Mode",
    "System folgt automatisch der Windows-Einstellung. Hell und Dunkel "
    "verwenden die kontrastgeprüfte warme Ultra-Palette mit Terracotta-Akzent.":
        "System follows the Windows setting automatically. Light and Dark use "
        "Ultra's contrast-tested warm palette with a terracotta accent.",
    "Oberflächen-Skalierung": "Interface Scaling",
    "Bewegung reduzieren": "Reduce Motion",
    "Unterdrückt rein dekorative Animationen; laufende Vorgänge und "
    "Fortschritt bleiben sichtbar.":
        "Suppresses decorative animation while keeping active operations and "
        "progress visible.",
    "Profile / Presets": "Profiles / Presets",
    "Ein Profil legt ein benanntes Einstellungs-Set über die aktuelle "
    "Konfiguration (z. B. „Serie klein (NVENC)“ oder „Anime-JP“). Danach unten "
    "„Speichern“ nicht vergessen.":
        "A profile applies a named set of settings over the current "
        "configuration (for example, “Small Series (NVENC)” or “Anime-JP”). "
        "Remember to select “Save” below afterward.",
    "Aktuelle als Profil …": "Save Current Settings as Profile…",

    # Settings: programs and output.
    "Programme & Pfade": "Programs & Paths",
    "MakeMKV Pfad": "MakeMKV Path",
    "mkvmerge Pfad": "mkvmerge Path",
    "mkvpropedit Pfad": "mkvpropedit Path",
    "VLC Pfad (Absicherung/Vorschau)": "VLC Path (Fallback/Preview)",
    "ffmpeg Pfad (Vorschaubilder)": "ffmpeg Path (Preview Images)",
    "Ausgabe-Ordner": "Output Folder",
    "Episoden pro Disc (für Serien-Start-Episode)":
        "Episodes per Disc (Series Starting Episode)",
    "Mindest-Titellänge Sek. beim Scan (gegen Fake-Playlists; 0 = aus)":
        "Minimum Title Length in Seconds During Scan "
        "(Filters Fake Playlists; 0 = Off)",
    "Scan-Timeout in Sekunden (große/geschützte Discs brauchen länger)":
        "Scan Timeout in Seconds (Large/Protected Discs Need Longer)",
    "Ordner-Format": "Folder Format",
    "Custom-Muster (bei Ordner-Format „Custom“)":
        "Custom Pattern (When Folder Format Is “Custom”)",
    "Sprache": "Language",
    "Die Sprache der Oberfläche wird sofort nach dem Speichern umgestellt. "
    "Fachwerte, Dateinamen und Metadaten bleiben unverändert.":
        "The interface language changes immediately after you save. "
        "Domain values, file names, and metadata remain unchanged.",
    "Schlüssel (API)": "API Keys",
    "TMDB API-Key": "TMDB API Key",
    "MakeMKV Beta-Key": "MakeMKV Beta Key",

    # Settings: behavior and drive speed.
    "Verhalten": "Behavior",
    "ISO automatisch bereitstellen": "Mount ISOs Automatically",
    "Mountet direkt geöffnete ISOs in Windows – nötig, damit die "
    "Reihenfolge-Analyse die Disc-Struktur lesen kann.":
        "Mounts directly opened ISOs in Windows so order analysis can read the "
        "disc structure.",
    "Auto-Start bei Disc-Einlage": "Auto-Start When a Disc Is Inserted",
    "Neue Disc wird automatisch eingelesen.":
        "Automatically scans a newly inserted disc.",
    "Disc nach Abschluss auswerfen": "Eject Disc When Complete",
    "Ideal für das Rippen mehrerer Discs.":
        "Ideal when ripping multiple discs.",
    "SRT aus MKV extrahieren": "Extract SRT from MKV",
    "Text-Untertitel zusätzlich als .srt ablegen.":
        "Also saves text subtitles as .srt files.",
    "Reihenfolge automatisch vom bdpl-Tool holen":
        "Get Order Automatically from the bdpl Tool",
    "Ermittelt die echte Episodenreihenfolge vor dem Auto-Rip.":
        "Determines the actual episode order before the automatic rip.",
    "Extras nach Auto-Rip als Specials (S00) mitrippen":
        "Rip Extras as Specials (S00) After the Automatic Rip",
    "Aussortierte Extras landen als Staffel 00.":
        "Filtered extras are saved as Season 00.",
    "Vorhandene Folgen im Auto-Rip überspringen":
        "Skip Existing Episodes During the Automatic Rip",
    "Bereits gerippte Episoden werden ausgelassen.":
        "Episodes that have already been ripped are skipped.",
    "Ton bei Fertigstellung": "Completion Sound",
    "Kurzer Hinweiston, wenn ein Rip fertig ist.":
        "Plays a brief alert when a rip completes.",
    "Maximum (Standard)": "Maximum (Default)",
    "Mittel – ca. 4x (ruhiger)": "Medium — Approx. 4x (Quieter)",
    "Schonend – ca. 2x (externe/zerkratzte Discs)":
        "Gentle — Approx. 2x (External/Scratched Discs)",
    "Laufwerks-Tempo (bei Leseproblemen an externen Laufwerken)":
        "Drive Speed (For Read Problems with External Drives)",
    "Standard = Maximum (schnellste Discs). Externe USB-Laufwerke oder "
    "zerkratzte Discs lesen langsamer oft ZUVERLÄSSIGER (weniger Abbrüche). "
    "Ändert nie die 1:1-Daten, nur das Lesetempo.":
        "Default = Maximum (fastest discs). External USB drives and scratched "
        "discs often read more RELIABLY at a lower speed (fewer failures). "
        "This never changes the 1:1 data, only the read speed.",

    # Settings: content verification and post-processing.
    "Inhaltsprüfung (tvidentify · Gemini)":
        "Content Verification (tvidentify · Gemini)",
    "Google-Gemini API-Key (kostenlos via AI Studio)":
        "Google Gemini API Key (Free via AI Studio)",
    "Gemini-Modell": "Gemini Model",
    "tvidentify-Befehl (leer = python -m tvidentify.batch_identifier)":
        "tvidentify Command (Blank = python -m tvidentify.batch_identifier)",
    "Automatisch nach unsicherem Auto-Rip per Inhalt prüfen":
        "Automatically Verify Content After an Uncertain Automatic Rip",
    "Gleicht unsichere Episoden anhand des Bild-/Dialoginhalts ab. Ohne "
    "Gemini-Key prüft der Anker per Untertitel-Timing (OpenSubtitles, ohne KI).":
        "Matches uncertain episodes by visual and dialogue content. Without a "
        "Gemini key, the anchor uses subtitle timing (OpenSubtitles, no AI).",
    "Vorschau-Kette nach dem Auto-Rip (offline, ohne KI)":
        "Preview Chain After the Automatic Rip (Offline, No AI)",
    "Bestätigt die Episoden-Reihenfolge über die „Nächste Folge“-Vorschau am "
    "Ende jeder Folge (v.a. Anime). Kostenlos, läuft lokal mit ffmpeg – braucht "
    "weder Internet noch einen Key.":
        "Confirms episode order from the “Next Episode” preview at the end of "
        "each episode (especially anime). Free and local through ffmpeg; no "
        "internet connection or key is required.",
    "Nachbearbeitung (Spuren · Prüfung · Auto)":
        "Post-Processing (Tracks · Verification · Automation)",
    "Forced-Untertitel automatisch flaggen":
        "Flag Forced Subtitles Automatically",
    "Erzwungene Untertitel werden markiert.":
        "Marks forced subtitles.",
    "Standard-Audiospur auf bevorzugte Sprache setzen":
        "Set the Default Audio Track to the Preferred Language",
    "Setzt die Default-Spur nach der Sprachliste unten.":
        "Sets the default track according to the language list below.",
    "Gründlicher Decode-Test nach dem Rip":
        "Thorough Decode Test After the Rip",
    "Langsam, findet aber defekte Rips zuverlässig.":
        "Slow, but reliably detects defective rips.",
    "Voll unbeaufsichtigt": "Fully Unattended",
    "Keine Dialoge beim Auto-Rip – läuft komplett durch.":
        "Runs the automatic rip to completion without dialogs.",
    "Bevorzugte Audiosprachen (Komma, erste zuerst)":
        "Preferred Audio Languages (Comma-Separated, First Has Priority)",
    "PGS→SRT-Tool (optional, Befehl/Pfad)":
        "PGS→SRT Tool (Optional, Command/Path)",

    # Settings: ordering and compression.
    "Reihenfolge & Kapitel": "Order & Chapters",
    "Härtere Reihenfolge-Analyse (Segment-Methode)":
        "Enhanced Order Analysis (Segment Method)",
    "Erkennt Seamless-Branching/Play-All-Strukturen zusätzlich zur bdpl-Methode.":
        "Detects seamless-branching and Play All structures in addition to the "
        "bdpl method.",
    "Community-Datenbank TheDiscDb abfragen":
        "Check TheDiscDb for Community Mappings",
    "Holt von Menschen geprüfte Disc→Episoden-Zuordnungen "
    "(github.com/TheDiscDb, gecacht) – stärkste Stimme im Konsens.":
        "Retrieves human-verified disc-to-episode mappings from "
        "github.com/TheDiscDb (cached), the strongest vote in the consensus.",
    "Doppelfolgen automatisch an Kapiteln trennen":
        "Automatically Split Double Episodes at Chapters",
    "Teilt zu lange Dateien (2 Folgen in 1 Titel) nach dem Rip auf.":
        "Splits overlong files (2 episodes in 1 title) after the rip.",
    "Komprimieren & Lautheit": "Compression & Loudness",
    "HandBrakeCLI-Pfad (leer = automatisch suchen)":
        "HandBrakeCLI Path (Blank = Detect Automatically)",
    "Codec (Software oder GPU)": "Codec (Software or GPU)",
    "GPU-Encoder: hevc_nvenc / av1_nvenc / h264_nvenc (NVIDIA), hevc_qsv / "
    "av1_qsv (Intel), hevc_vce (AMD) – um ein Vielfaches schneller als x265. "
    "Für NVIDIA-Karten: hevc_nvenc.":
        "GPU encoders: hevc_nvenc / av1_nvenc / h264_nvenc (NVIDIA), hevc_qsv "
        "/ av1_qsv (Intel), hevc_vce (AMD)—many times faster than x265. For "
        "NVIDIA cards, use hevc_nvenc.",
    "Qualität (CRF/CQ, kleiner = besser/größer; ~22)":
        "Quality (CRF/CQ; lower = higher quality and larger files; ~22)",
    "Encoder-Preset (slow = kleiner, langsamer)":
        "Encoder Preset (slow = Smaller, Slower)",
    "Original durch komprimierte Datei ersetzen":
        "Replace the Original with the Compressed File",
    "Sonst entsteht eine zweite Datei.":
        "Otherwise, a second file is created.",
    "Nach dem Rip automatisch komprimieren":
        "Compress Automatically After the Rip",
    "Läuft direkt nach jedem Rip (dauert!).":
        "Runs immediately after every rip (this takes time).",
    "Nach dem Rip Lautstärke angleichen (EBU R128)":
        "Normalize Volume After the Rip (EBU R128)",
    "Gleichmäßige Lautheit über alle Folgen.":
        "Provides consistent loudness across all episodes.",

    # Settings: Jellyfin, subtitles, watch folder, and notifications.
    "Jellyfin-Sofortscan": "Immediate Jellyfin Scan",
    "Jellyfin nach jedem Rip aktualisieren": "Update Jellyfin After Every Rip",
    "Stößt direkt nach dem Rip einen Bibliotheks-Scan an.":
        "Triggers a library scan immediately after the rip.",
    "Server-URL": "Server URL",
    "API-Key": "API Key",
    "Scan-Modus": "Scan Mode",
    "Pfad-Zuordnung lokal=Server (nur Modus „path“, Komma-Liste)":
        "Path Mapping local=server (Only for “path” Mode, Comma-Separated)",
    "Untertitel nachladen (subliminal)":
        "Download Subtitles (subliminal)",
    "Fehlende Untertitel nach dem Rip herunterladen":
        "Download Missing Subtitles After the Rip",
    "Lädt fehlende Sprachen per Datei-Hash (benötigt „pip install subliminal“).":
        "Downloads missing languages by file hash (requires "
        "“pip install subliminal”).",
    "Gewünschte Sprachen (Komma)": "Requested Languages (Comma-Separated)",
    "Anbieter": "Provider",
    "Benutzername (Anbieter-Konto)": "Username (Provider Account)",
    "Passwort": "Password",
    "API-Key (falls der Anbieter einen nutzt)":
        "API Key (If Required by the Provider)",
    "subliminal-Pfad (leer = automatisch suchen)":
        "subliminal Path (Blank = Detect Automatically)",
    "Watch-Folder (ISO-Überwachung)": "Watch Folder (ISO Monitoring)",
    "Ordner auf neue ISO/Disc-Ordner überwachen":
        "Monitor a Folder for New ISOs/Disc Folders",
    "Neue, fertig kopierte ISOs werden automatisch eingelesen.":
        "Automatically scans new ISOs after they have been fully copied.",
    "Überwachter Ordner": "Watched Folder",
    "Stabilitäts-Wartezeit in Sekunden (Datei fertig kopiert?)":
        "Stability Wait in Seconds (Has the File Finished Copying?)",
    "Benachrichtigung (Push)": "Push Notifications",
    "Apprise-URL(s) – Telegram/Discord/ntfy …":
        "Apprise URL(s) — Telegram/Discord/ntfy…",

    # Settings: profile dialogs and window.
    "Profil angewendet": "Profile Applied",
    "Profil": "Profile",
    "Profil speichern": "Save Profile",
    "Name des Profils:": "Profile Name:",
    "Einstellungen": "Settings",

    # Reusable Ultra workflow and status components.
    "Quelle": "Source",
    "Auswahl & Reihenfolge": "Selection & Order",
    "Rippen & prüfen": "Rip & Verify",
    "Aktueller Schritt": "Current Step",
    "Abgeschlossen": "Completed",
    "Prüfung erforderlich": "Review Required",
    "Noch nicht verfügbar": "Not Available Yet",
    "Quellenprüfung": "Source Check",
    "Noch nicht gestartet": "Not Started Yet",

    # UltraInfoBar headings generated by the virtual-menu dialogs.
    "Hinweis: Blu-ray wird geprueft": "Note: Blu-ray Is Being Verified",
    "Hinweis: Menueplayer startet": "Note: Menu Player Is Starting",
    "Fehler: Quellpruefung gestoppt": "Error: Source Check Stopped",
    "Warnung: Fernbedienungsaktion abgelehnt":
        "Warning: Remote-Control Action Rejected",
    "Hinweis: Menueplayer bereit": "Note: Menu Player Ready",
    "Warnung: Fernbedienung noch beschaeftigt":
        "Warning: Remote Control Is Still Busy",
    "Hinweis: Startauswahlen werden abgegrenzt":
        "Note: Isolating Startup Selections",
    "Hinweis: Starttrace wird abgegrenzt":
        "Note: Isolating the Startup Trace",
    "Hinweis: Trace-Startpunkt wird geprueft":
        "Note: Verifying the Trace Start Point",
    "Warnung: Befehl nicht gesendet": "Warning: Command Not Sent",
    "Warnung: Navigation fehlgeschlagen": "Warning: Navigation Failed",
    "Hinweis: Folgenauswahl wird geprueft":
        "Note: Episode Selection Is Being Verified",
    "Hinweis: Zuordnung wird abschliessend geprueft":
        "Note: Mapping Is Receiving Final Verification",
    "Erfolg: Reihenfolge gespeichert": "Success: Order Saved",
    "Fehler: Menueabfrage gestoppt": "Error: Guided Menu Check Stopped",

    # Virtual-menu context validation.
    "Die gefuehrte Abfrage ist nur im Modus Serie oder Anime verfuegbar.":
        "The guided menu check is available only in Series or Anime mode.",
    "Keine eindeutige Blu-ray-Quelle gefunden. Scanne ein Blu-ray-Laufwerk "
    "oder setze einen expliziten vorhandenen Disc-Root.":
        "No unambiguous Blu-ray source was found. Scan a Blu-ray drive or set "
        "an explicit existing disc root.",
    "VLC ist nicht eingerichtet.": "VLC is not configured.",
    "Der konfigurierte VLC-Pfad ist ungueltig.":
        "The configured VLC path is invalid.",
    "Die Titelliste ist nicht vollstaendig eingelesen.":
        "The title list has not been loaded completely.",
    "Fuer die Abfrage werden mindestens zwei Episodentitel benoetigt.":
        "The query requires at least two episode titles.",
    "Die Titelliste enthaelt ungueltige oder doppelte Titel-IDs.":
        "The title list contains invalid or duplicate title IDs.",
    "Jeder Episodentitel muss eine echte Blu-ray-Playlist besitzen.":
        "Every episode title must have a real Blu-ray playlist.",
    "Eine Episoden-Playlist hat keine gueltige MPLS-Nummer.":
        "An episode playlist has no valid MPLS number.",
    "Die Episoden-Playlists sind nicht eindeutig.":
        "The episode playlists are not unique.",
    "Die Disc kann nicht sicher gebunden werden.":
        "The disc cannot be bound safely.",
    "Der Blu-ray-Quellpfad konnte nicht sicher gebunden werden.":
        "The Blu-ray source path could not be bound safely.",
    "Der lokale Disc-Kontext konnte nicht sicher gebunden werden.":
        "The local disc context could not be bound safely.",
    "Die Blu-ray besitzt keinen gueltigen Scan-Beleg. Bitte die Quelle erneut "
    "scannen.":
        "The Blu-ray has no valid scan proof. Scan the source again.",
    "Die Disc-Generation ist nicht beweiskraeftig.":
        "The disc generation cannot serve as evidence.",
    "Der Blu-ray-Kontext konnte nicht sicher geprueft werden.":
        "The Blu-ray context could not be verified safely.",
    "Die Blu-ray hat sich seit dem Scan geaendert. Bitte die Quelle erneut "
    "scannen.":
        "The Blu-ray has changed since the scan. Scan the source again.",
    "Die Titelliste ist nicht mehr vollstaendig.":
        "The title list is no longer complete.",
    "Ein gebundener Episodentitel fehlt.":
        "A bound episode title is missing.",
    "Die Disc kann nicht sicher signiert werden.":
        "The disc cannot be signed safely.",
    "Disc-Signatur oder Kandidatenkontext ist nicht beweiskraeftig.":
        "The disc signature or candidate context cannot serve as evidence.",
    "Disc, Quelle oder Episodenkandidaten haben sich geaendert.":
        "The disc, source, or episode candidates have changed.",
    "Der Blu-ray-Kontext konnte nicht sicher finalisiert werden.":
        "The Blu-ray context could not be finalized safely.",

    # Virtual-menu opening window.
    "Virtuelle Menueabfrage": "Guided Virtual Menu Check",
    "Die Blu-ray wird sicher an ihre Menue- und Playlist-Dateien gebunden.":
        "The Blu-ray is being bound safely to its menu and playlist files.",
    "  Prueft  ": "  Checking  ",
    "    Prueft    ": "    Checking    ",
    "Blu-ray wird geprueft": "Blu-ray Is Being Verified",
    "Die vollstaendige Quellbindung laeuft im Hintergrund. Die Oberflaeche "
    "bleibt bedienbar.":
        "Complete source binding is running in the background. The interface "
        "remains available.",
    "Disc, Quelle oder Episodenkandidaten haben sich vor der Pruefung "
    "geaendert.":
        "The disc, source, or episode candidates changed before verification.",
    "Menue-, Java- und Playlist-Dateien werden im Hintergrund frisch gebunden.":
        "Menu, Java, and playlist files are being revalidated in the "
        "background.",
    "Die Blu-ray-Quellpruefung konnte nicht gestartet werden.":
        "The Blu-ray source check could not be started.",
    "Die Blu-ray-Quellpruefung konnte nicht sicher gestartet werden.":
        "The Blu-ray source check could not be started safely.",
    "Die Blu-ray-Quellpruefung hat das Zeitlimit ueberschritten.":
        "The Blu-ray source check exceeded its time limit.",
    "Ein veraltetes Ergebnis der Blu-ray-Quellpruefung wurde verworfen.":
        "An outdated Blu-ray source-check result was discarded.",
    "Disc, Quelle oder Episodenkandidaten haben sich waehrend der Pruefung "
    "geaendert.":
        "The disc, source, or episode candidates changed during verification.",
    "Die Blu-ray-Quellpruefung konnte nicht sicher abgeschlossen werden.":
        "The Blu-ray source check could not be completed safely.",
    "Der sichere Trace-Kontext konnte nicht erstellt werden.":
        "The secure trace context could not be created.",
    "Disc, Quelle oder Episodenkandidaten haben sich vor dem Playerstart "
    "geaendert.":
        "The disc, source, or episode candidates changed before the player "
        "started.",
    "Menueplayer startet": "Menu Player Is Starting",
    "Die Blu-ray ist gebunden. Der isolierte Menuehelfer wird vorbereitet.":
        "The Blu-ray is bound. The isolated menu helper is being prepared.",
    "Der Disc-Kontext hat sich beim Playerstart geaendert.":
        "The disc context changed while the player was starting.",
    "Der Disc-Kontext hat sich beim Dialogstart geaendert.":
        "The disc context changed while the dialog was opening.",
    "Die Menueabfrage konnte nicht sicher gestartet werden.":
        "The guided menu check could not be started safely.",
    "  Fehler  ": "  Error  ",
    "Quellpruefung gestoppt": "Source Check Stopped",
    "Unbekannter Fehler.": "Unknown error.",
    "Es wurde keine Reihenfolge uebernommen.": "No order was applied.",

    # Guided virtual-menu dialog.
    "Disc-Menue fernsteuern und jede Folge eindeutig ihrer Blu-ray-Playlist "
    "zuordnen.":
        "Remote-control the disc menu and map each episode unambiguously to "
        "its Blu-ray playlist.",
    "Startet": "Starting",
    "  Startet  ": "  Starting  ",
    "  Bereit  ": "  Ready  ",
    "Erfasst": "Captured",
    "  Erfasst  ": "  Captured  ",
    "Gespeichert": "Saved",
    "  Gespeichert  ": "  Saved  ",
    "Warte auf das Disc-Menue ...": "Waiting for the disc menu...",
    "Noch keine Folge erfasst": "No episode captured yet",
    "Fernbedienung": "Remote Control",
    "HDMV und BD-J ueber echte libVLC-Navigation steuern.\n"
    "Tastatur: Pfeiltasten · Enter = OK":
        "Control HDMV and BD-J through real libVLC navigation.\n"
        "Keyboard: Arrow keys · Enter = OK",
    "↑  Hoch": "↑  Up",
    "←  Links": "←  Left",
    "Rechts  →": "Right  →",
    "↓  Runter": "↓  Down",
    "Popup-Menue": "Popup Menu",
    "Gefuehrte Erfassung": "Guided Capture",
    "Warte, bis das Menue bereit ist. Danach E01 im Disc-Menue starten und "
    "die Auswahl hier erfassen.":
        "Wait until the menu is ready. Then start E01 in the disc menu and "
        "capture the selection here.",
    "E01 jetzt erfassen": "Capture E01 Now",
    "Menue sichtbar - Erfassung beginnen": "Menu Visible — Start Capture",
    "Versuch neu beginnen": "Restart Attempt",
    "Sicherheitsregel: Gespeichert wird nur die komplette, eindeutige "
    "1:1-Zuordnung aller Kandidaten.":
        "Safety rule: Only a complete, unambiguous 1:1 mapping of all "
        "candidates is saved.",
    "Der isolierte libVLC-Helfer wird vorbereitet.":
        "The isolated libVLC helper is being prepared.",
    "Fernbedienungsaktion abgelehnt": "Remote-Control Action Rejected",
    "Der Menuehelfer hat den quittierten Befehl nicht ausgefuehrt.":
        "The menu helper did not execute the acknowledged command.",
    "Disc-Menue sichtbar bestaetigen": "Confirm That the Disc Menu Is Visible",
    "1. Mit der Fernbedienung warten, bis das echte Disc-Menue sichtbar und "
    "ruhig ist.\n\n2. Dann Menue sichtbar - Erfassung beginnen waehlen. Erst "
    "danach zaehlt eine Playlist als E01.":
        "1. Use the remote control and wait until the actual disc menu is "
        "visible and idle.\n\n2. Then select Menu Visible — Start Capture. "
        "Only playlists selected after that point count as E01.",
    "Menueplayer bereit": "Menu Player Ready",
    "Spaete Startauswahlen werden erst durch Ihre ausdrueckliche Freigabe aus "
    "der E01-Erfassung ausgeschlossen.":
        "Late startup selections are excluded from the E01 capture only after "
        "your explicit confirmation.",
    "Der Menuehelfer wurde beendet.": "The menu helper stopped.",
    "Das Blu-ray-Menue war nach 30 Sekunden nicht bereit.":
        "The Blu-ray menu was not ready after 30 seconds.",
    "Der Status des Menuehelfers konnte nicht gelesen werden.":
        "The menu-helper status could not be read.",
    "Der Disc-Kontext konnte nicht erneut bestaetigt werden.":
        "The disc context could not be reconfirmed.",
    "Die Blu-ray-Quelle konnte nicht sicher geprueft werden.":
        "The Blu-ray source could not be verified safely.",
    "Die Quellpruefung konnte nicht sicher abgeschlossen werden.":
        "The source check could not be completed safely.",
    "Die Blu-ray-Quelle konnte nicht sicher bestaetigt werden.":
        "The Blu-ray source could not be confirmed safely.",
    "Der Menue-Trace konnte nicht sicher gelesen werden.":
        "The menu trace could not be read safely.",
    "Fernbedienung noch beschaeftigt": "Remote Control Is Still Busy",
    "Bitte die quittierten Menuebefehle kurz abwarten.":
        "Wait briefly for the acknowledged menu commands to complete.",
    "Der Menue-Trace wird zwischen zwei frischen Blu-ray-Pruefungen gelesen.":
        "The menu trace is being read between two fresh Blu-ray checks.",
    "Die Startbarriere konnte nicht sicher gesetzt werden.":
        "The startup barrier could not be established safely.",
    "Der Menue-Starttrace ist nicht sicher lesbar.":
        "The menu startup trace cannot be read safely.",
    "Startauswahlen werden abgegrenzt": "Isolating Startup Selections",
    "Der komplette Trace muss jetzt kurz unveraendert bleiben.":
        "The complete trace must now remain unchanged briefly.",
    "Der Menue-Trace wurde nicht ruhig. Bitte die Abfrage neu starten.":
        "The menu trace did not become idle. Restart the query.",
    "Starttrace wird abgegrenzt": "Isolating the Startup Trace",
    "Der aktuelle Trace wird zwischen zwei Blu-ray-Pruefungen gelesen.":
        "The current trace is being read between two Blu-ray checks.",
    "Die Startbarriere konnte nicht sicher abgeschlossen werden.":
        "The startup barrier could not be completed safely.",
    "Der ruhige Trace-Startpunkt konnte nicht gebunden werden.":
        "The idle trace start point could not be bound.",
    "Die erste Erfassung konnte nicht aktiviert werden.":
        "The first capture could not be activated.",
    "Nur die nach diesem Startpunkt neu ausgewaehlte Playlist wird gewertet.":
        "Only the playlist newly selected after this start point is counted.",
    "Trace-Startpunkt wird geprueft": "Verifying the Trace Start Point",
    "Der neue Startpunkt wird zwischen zwei Blu-ray-Pruefungen gelesen.":
        "The new start point is being read between two Blu-ray checks.",
    "Der naechste Erfassungsversuch konnte nicht vorbereitet werden.":
        "The next capture attempt could not be prepared.",
    "Der Trace-Startpunkt konnte nicht sicher gebunden werden.":
        "The trace start point could not be bound safely.",
    "Keine einzelne neue Kandidaten-Playlist erkannt. Der Versuch wurde "
    "verworfen; bitte zum Menue zurueckkehren und dieselbe Folge erneut starten.":
        "No single new candidate playlist was detected. The attempt was "
        "discarded; return to the menu and start the same episode again.",
    "Die Blu-ray-Quelle ist nicht mehr verfuegbar.":
        "The Blu-ray source is no longer available.",
    "Befehl nicht gesendet": "Command Not Sent",
    "Die geordnete Fernbedienungswarteschlange ist belegt.":
        "The ordered remote-control queue is busy.",
    "Navigation fehlgeschlagen": "Navigation Failed",
    "Die Aktion konnte nicht sicher gesendet werden.":
        "The action could not be sent safely.",
    "Vor dem Erfassen muessen alle Menuebefehle quittiert sein.":
        "All menu commands must be acknowledged before capture.",
    "Folgenauswahl wird geprueft": "Verifying Episode Selection",
    "Der Auswahl-Trace wird zwischen zwei Blu-ray-Pruefungen gelesen.":
        "The selection trace is being read between two Blu-ray checks.",
    "Die Folge konnte nicht sicher erfasst werden.":
        "The episode could not be captured safely.",
    "Die Playlist ist gebunden und wird fuer keine andere Folge erneut "
    "akzeptiert.":
        "The playlist is bound and will not be accepted again for another "
        "episode.",
    "Der Erfassungsversuch konnte nicht neu gestartet werden.":
        "The capture attempt could not be restarted.",
    "Zuordnung wird abschliessend geprueft":
        "Performing Final Mapping Verification",
    "Vor dem Speichern wird die komplette Blu-ray-Bindung erneut gelesen.":
        "The complete Blu-ray binding is read again before saving.",
    "Die Menuezuordnung konnte nicht abgeschlossen werden.":
        "The menu mapping could not be completed.",
    "Die vollstaendige Zuordnung konnte nicht atomar gespeichert werden. Die "
    "Reihenfolge wurde nicht gesperrt.":
        "The complete mapping could not be saved atomically. The order was "
        "not locked.",
    "Alle Folgen eindeutig zugeordnet": "All Episodes Mapped Unambiguously",
    "Die Reihenfolge wurde menschlich bestaetigt, gespeichert und gesperrt.":
        "The order was confirmed by a person, saved, and locked.",
    "Reihenfolge gespeichert": "Order Saved",
    "Die komplette 1:1-Zuordnung wird beim naechsten Einlesen dieser Disc "
    "wiederverwendet.":
        "The complete 1:1 mapping will be reused the next time this disc is "
        "scanned.",
    "Menueabfrage gestoppt": "Guided Menu Check Stopped",
    "Teilzuordnung verwerfen?": "Discard Partial Mapping?",

    # Update dialog.
    "Keine Antwort": "No response",
    "Update verfügbar!": "Update Available!",
    "🎉 Update verfügbar!": "🎉 Update available!",
    "Herunterladen": "Download",
    "Später": "Later",

    # Startup and fatal-error dialogs.
    "Ultra wird gestartet …": "Ultra is starting…",
    "Ultra läuft bereits": "Ultra Is Already Running",
    "Ultra ist bereits geöffnet. Die zweite Instanz wird beendet, damit ein "
    "laufender Rip geschützt bleibt.":
        "Ultra is already open. The second instance will close to protect the "
        "active rip.",
    "Ultra laeuft bereits; zweite Instanz beendet.":
        "Ultra is already running; the second instance was closed.",
    "CustomTkinter nicht installiert!\n\nBitte setup.bat ausführen oder:\n"
    "pip install customtkinter pillow":
        "CustomTkinter is not installed!\n\nRun setup.bat or:\n"
        "pip install customtkinter pillow",
    "FEHLER: customtkinter nicht installiert. 'pip install customtkinter'":
        "ERROR: customtkinter is not installed. 'pip install customtkinter'",
    "Import-Fehler": "Import Error",
    "Import-Fehler:": "Import Error:",
    "Kritischer Fehler": "Critical Error",
}


REGEX_TRANSLATIONS: tuple[tuple[str, str], ...] = (
    # Batch queue.
    (
        r"^Starte: (?P<label>[\s\S]+)$",
        r"Starting: \g<label>",
    ),
    (
        r"^Fertig: (?P<label>[\s\S]+)$",
        r"Completed: \g<label>",
    ),
    (
        r"^Fehler bei (?P<label>.+): ffmpeg fehlt: sicherer "
        r"Paket-Vollscan nicht moeglich$",
        r"Error for \g<label>: ffmpeg is missing: the safe full-package scan "
        r"is unavailable",
    ),
    (
        r"^Fehler bei (?P<label>.+): Rip-Start abgelehnt: vorheriger Auftrag "
        r"wird noch beendet$",
        r"Error for \g<label>: rip start rejected: the previous job is still "
        r"finishing",
    ),
    (
        r"^Fehler bei (?P<label>.+): (?P<error>[\s\S]*)$",
        r"Error for \g<label>: \g<error>",
    ),
    (
        r"^Jobs: (?P<total>\d+)  \|  Fertig: (?P<done>\d+)  \|  "
        r"Fehler: (?P<errors>\d+)$",
        r"Jobs: \g<total>  |  Complete: \g<done>  |  Errors: \g<errors>",
    ),
    (
        r"^Aktueller Auftrag · Wird verarbeitet · (?P<percent>\d+) %$",
        r"Current job · Processing · \g<percent> %",
    ),
    (
        r"^(?P<label>.+) · Wird verarbeitet · (?P<percent>\d+) %$",
        r"\g<label> · Processing · \g<percent> %",
    ),

    # Completion and profile dialogs.
    (
        r"^Größe: (?P<size>[\s\S]+)$",
        r"Size: \g<size>",
    ),
    (
        r"^Audio: (?P<tracks>[\s\S]+)$",
        r"Audio: \g<tracks>",
    ),
    (
        r"^Untertitel: (?P<tracks>[\s\S]+)$",
        r"Subtitles: \g<tracks>",
    ),
    (
        r"^▶  Weiter E(?P<episode>\d+)$",
        r"▶  Continue E\g<episode>",
    ),
    (
        r"^◎  Nächste Disc \((?P<disc>\d+)\)$",
        r"◎  Next Disc (\g<disc>)",
    ),
    (
        r"^Profil „(?P<name>[\s\S]+)“ wurde übernommen\.\n"
        r"Mit „Speichern“ wird es dauerhaft\.$",
        r"Profile “\g<name>” was applied.\nSelect “Save” to make it permanent.",
    ),
    (
        r"^Profil konnte nicht angewendet werden: (?P<error>[\s\S]*)$",
        r"Profile could not be applied: \g<error>",
    ),
    (
        r"^Profil konnte nicht gespeichert werden: (?P<error>[\s\S]*)$",
        r"Profile could not be saved: \g<error>",
    ),

    # Complete, already-rendered WorkflowStepper labels.
    (
        r"^(?P<symbol>[^\r\n])  (?P<number>\d+)  Quelle\n"
        r"    Aktueller Schritt$",
        r"\g<symbol>  \g<number>  Source\n    Current Step",
    ),
    (
        r"^(?P<symbol>[^\r\n])  (?P<number>\d+)  Quelle\n"
        r"    Abgeschlossen$",
        r"\g<symbol>  \g<number>  Source\n    Completed",
    ),
    (
        r"^(?P<symbol>[^\r\n])  (?P<number>\d+)  Quelle\n"
        r"    Prüfung erforderlich$",
        r"\g<symbol>  \g<number>  Source\n    Review Required",
    ),
    (
        r"^(?P<symbol>[^\r\n])  (?P<number>\d+)  Quelle\n"
        r"    Noch nicht verfügbar$",
        r"\g<symbol>  \g<number>  Source\n    Not Available Yet",
    ),
    (
        r"^(?P<symbol>[^\r\n])  (?P<number>\d+)  Auswahl & Reihenfolge\n"
        r"    Aktueller Schritt$",
        r"\g<symbol>  \g<number>  Selection & Order\n    Current Step",
    ),
    (
        r"^(?P<symbol>[^\r\n])  (?P<number>\d+)  Auswahl & Reihenfolge\n"
        r"    Abgeschlossen$",
        r"\g<symbol>  \g<number>  Selection & Order\n    Completed",
    ),
    (
        r"^(?P<symbol>[^\r\n])  (?P<number>\d+)  Auswahl & Reihenfolge\n"
        r"    Prüfung erforderlich$",
        r"\g<symbol>  \g<number>  Selection & Order\n    Review Required",
    ),
    (
        r"^(?P<symbol>[^\r\n])  (?P<number>\d+)  Auswahl & Reihenfolge\n"
        r"    Noch nicht verfügbar$",
        r"\g<symbol>  \g<number>  Selection & Order\n    Not Available Yet",
    ),
    (
        r"^(?P<symbol>[^\r\n])  (?P<number>\d+)  Rippen & prüfen\n"
        r"    Aktueller Schritt$",
        r"\g<symbol>  \g<number>  Rip & Verify\n    Current Step",
    ),
    (
        r"^(?P<symbol>[^\r\n])  (?P<number>\d+)  Rippen & prüfen\n"
        r"    Abgeschlossen$",
        r"\g<symbol>  \g<number>  Rip & Verify\n    Completed",
    ),
    (
        r"^(?P<symbol>[^\r\n])  (?P<number>\d+)  Rippen & prüfen\n"
        r"    Prüfung erforderlich$",
        r"\g<symbol>  \g<number>  Rip & Verify\n    Review Required",
    ),
    (
        r"^(?P<symbol>[^\r\n])  (?P<number>\d+)  Rippen & prüfen\n"
        r"    Noch nicht verfügbar$",
        r"\g<symbol>  \g<number>  Rip & Verify\n    Not Available Yet",
    ),

    # Dynamic UltraInfoBar headings.
    (
        r"^Hinweis: E(?P<episode>\d{2}) ist bereit$",
        r"Note: E\g<episode> Is Ready",
    ),
    (
        r"^Warnung: E(?P<episode>\d{2}) nicht eindeutig$",
        r"Warning: E\g<episode> Is Ambiguous",
    ),
    (
        r"^Erfolg: E(?P<episode>\d{2}) eindeutig erfasst$",
        r"Success: E\g<episode> Captured Unambiguously",
    ),
    (
        r"^Hinweis: (?P<title>[\s\S]+)$",
        r"Note: \g<title>",
    ),
    (
        r"^Erfolg: (?P<title>[\s\S]+)$",
        r"Success: \g<title>",
    ),
    (
        r"^Warnung: (?P<title>[\s\S]+)$",
        r"Warning: \g<title>",
    ),
    (
        r"^Fehler: (?P<title>[\s\S]+)$",
        r"Error: \g<title>",
    ),

    # Virtual-menu counts and guided-capture copy.
    (
        r"^(?P<count>\d+) Episoden-Playlists werden frisch geprueft\.$",
        r"\g<count> episode playlists are being reverified.",
    ),
    (
        r"^(?P<count>\d+) Folgen$",
        r"\g<count> Episodes",
    ),
    (
        r"^  (?P<count>\d+) Folgen  $",
        r"  \g<count> Episodes  ",
    ),
    (
        r"^(?P<captured>\d+) / (?P<total>\d+) erfasst$",
        r"\g<captured> / \g<total> captured",
    ),
    (
        r"^Schritt (?P<step>\d+) von (?P<total>\d+) · "
        r"E(?P<episode>\d{2})$",
        r"Step \g<step> of \g<total> · E\g<episode>",
    ),
    (
        r"^1\. Mit der Fernbedienung im Disc-Menue E(?P<episode>\d{2}) "
        r"starten\.\n\n2\. Kurz warten, bis die Folge laeuft\.\n\n"
        r"3\. Dann E(?P=episode) jetzt erfassen waehlen\.$",
        r"1. Start E\g<episode> in the disc menu with the remote control."
        r"\n\n2. Wait briefly for the episode to begin."
        r"\n\n3. Then select Capture E\g<episode> Now.",
    ),
    (
        r"^E(?P<episode>\d{2}) jetzt erfassen$",
        r"Capture E\g<episode> Now",
    ),
    (
        r"^E(?P<episode>\d{2}) ist bereit$",
        r"E\g<episode> Is Ready",
    ),
    (
        r"^E(?P<episode>\d{2}) nicht eindeutig$",
        r"E\g<episode> Is Ambiguous",
    ),
    (
        r"^E(?P<episode>\d{2}) eindeutig erfasst$",
        r"E\g<episode> Captured Unambiguously",
    ),
    (
        r"^(?P<count>\d+) Folge\(n\) wurden bereits erfasst, aber noch nicht "
        r"gespeichert\. Soll die Menueabfrage wirklich geschlossen und diese "
        r"Teilzuordnung verworfen werden\?$",
        r"\g<count> episode(s) have already been captured but not saved. "
        r"Close the guided menu check and discard this partial mapping?",
    ),

    # Update and startup dialogs.
    (
        r"^Aktuelle Version: (?P<version>[\s\S]+)$",
        r"Current version: \g<version>",
    ),
    (
        r"^Neue Version:     (?P<version>[\s\S]+)$",
        r"New version:     \g<version>",
    ),
    (
        r"^Ultra konnte nicht gestartet werden:\n\n(?P<error>[\s\S]*)$",
        r"Ultra could not be started:\n\n\g<error>",
    ),
)
