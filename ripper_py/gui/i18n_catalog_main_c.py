"""Reviewed English UI copy emitted by Ultra's core modules.

Only Ultra-owned status, validation, and log wording is translated here.
External tool output, media titles, paths, identifiers, and evidence-source
keys remain unchanged.  Exact entries cover complete static messages; anchored
regular expressions cover complete rendered messages with variable data.
"""

from __future__ import annotations


EXACT_TRANSLATIONS: dict[str, str] = {
    # Rip engine and transactional output handling.
    "Prozess-Startidentitaet fuer das Recovery-Journal konnte nicht sicher "
    "ermittelt werden":
        "The process start identity for the recovery journal could not be "
        "determined safely",
    "Ausgabeziel ist nicht sicher gebunden":
        "The output destination is not bound safely",
    "Settings.conf sichern + schreiben...":
        "Backing up and writing settings.conf...",
    "MakeMKV-Einstellungen konnten nicht gesichert werden":
        "MakeMKV settings could not be backed up",
    "MakeMKV-Einstellungen konnten nicht geschrieben werden":
        "MakeMKV settings could not be written",
    "Recovery-Journal konnte nicht sicher geschrieben werden":
        "The recovery journal could not be written safely",
    "[FEHLER] Prozess-Startidentitaet fuer das Recovery-Journal konnte nicht "
    "sicher ermittelt werden":
        "[ERROR] The process start identity for the recovery journal could not "
        "be determined safely",
    "[FEHLER] Ausgabeziel ist nicht sicher gebunden":
        "[ERROR] The output destination is not bound safely",
    "[FEHLER] MakeMKV-Einstellungen konnten nicht gesichert werden":
        "[ERROR] MakeMKV settings could not be backed up",
    "[FEHLER] MakeMKV-Einstellungen konnten nicht geschrieben werden":
        "[ERROR] MakeMKV settings could not be written",
    "[FEHLER] Recovery-Journal konnte nicht sicher geschrieben werden":
        "[ERROR] The recovery journal could not be written safely",
    "[FEHLER] Keine MKV-Datei nach Rip gefunden!":
        "[ERROR] No MKV file was found after ripping!",
    "Keine MKV-Ausgabe gefunden": "No MKV output was found",
    "MKV-Prüfung fehlgeschlagen: Video- oder Audiospur konnte nicht eindeutig "
    "erkannt werden":
        "MKV verification failed: the video or audio track could not be "
        "identified unambiguously",
    "[FEHLER] MKV-Prüfung fehlgeschlagen: Video- oder Audiospur konnte nicht "
    "eindeutig erkannt werden":
        "[ERROR] MKV verification failed: the video or audio track could not "
        "be identified unambiguously",
    "  [!] Keine Audiospur zugeordnet (Auswahl leer oder Label/Sprache weicht "
    "ab) - behalte ALLE vorhandenen Audiospuren.":
        "  [!] No audio track was mapped (the selection is empty or its "
        "label/language differs) - keeping ALL available audio tracks.",
    "Alle Spuren behalten → schnelles Umbenennen (1:1, kein Neu-Schreiben).":
        "Keeping all tracks → fast rename (1:1, no rewrite).",
    "Abschluss...": "Finalizing...",
    "Remux...": "Remuxing...",
    "ISO vor Rip prüfen": "Verifying ISO Before Ripping",
    "Statistik-Tags übersprungen (im Details-Panel abgewählt) – spart das "
    "Komplett-Durchlesen.":
        "Statistics tags skipped (disabled in the Details panel) – avoiding a "
        "full-file read.",
    "mkvmerge fehlgeschlagen": "mkvmerge failed",
    "Teildatei des vorigen Versuchs konnte nicht entfernt werden":
        "The partial file from the previous attempt could not be removed",
    "Quelle ist nicht mehr eindeutig oder nicht lesbar":
        "The source is no longer unambiguous or readable",
    "MakeMKV wird gestartet…": "Starting MakeMKV…",
    "Rippe...": "Ripping...",
    "Disc-Lesefehler (beschädigte Disc?)":
        "Disc read error (damaged disc?)",
    "[WARN] Kein MKV nach Rip (Exit 0), retry...":
        "[WARNING] No MKV after ripping (exit 0); retrying...",
    "ungültige mkvmerge-Antwort": "Invalid mkvmerge response",
    "Ausgabeziel wurde nach dem Jobbau veraendert":
        "The output destination changed after the job was created",
    "Ausgabeziel wurde nachtraeglich belegt; fremde Datei bleibt unangetastet":
        "The output destination was occupied later; the unrelated file was "
        "left untouched",
    "Vorhandenes Ausgabeziel wurde nicht explizit zum Ueberschreiben "
    "bestaetigt":
        "Overwriting the existing output destination was not explicitly "
        "confirmed",
    "Bestaetigtes Ausgabeziel wurde inzwischen geaendert; neue Datei bleibt "
    "unangetastet":
        "The confirmed output destination has since changed; the new file was "
        "left untouched",
    "Ausgabeziel ist keine regulaere Datei":
        "The output destination is not a regular file",
    "Gepruefte Teilausgabe fehlt": "The verified partial output is missing",
    "Ausgabeziel wurde waehrend des Abschlusses belegt; fremde Datei bleibt "
    "unangetastet":
        "The output destination was occupied during finalization; the "
        "unrelated file was left untouched",
    "Publiziertes Ausgabeziel wurde im Commit-Rennen ausgetauscht; validierte "
    "Datei bleibt erhalten":
        "The published output destination was replaced during a commit race; "
        "the validated file was preserved",
    "Sicherung der bisherigen Zieldatei fehlt":
        "The backup of the previous destination file is missing",
    "Sicherer Recovery-Pfad fuer Altdatei fehlt":
        "A safe recovery path for the previous file is missing",
    "Recovery-Journal fuer Ziel-Transaktion konnte nicht sicher geschrieben "
    "werden":
        "The recovery journal for the destination transaction could not be "
        "written safely",
    "Zieldatei wurde im Commit-Rennen ausgetauscht; fremde Datei wurde nicht "
    "ersetzt":
        "The destination file was replaced during a commit race; the unrelated "
        "file was not replaced",
    "Validierte Teilausgabe ist vor dem Commit nicht pruefbar":
        "The validated partial output cannot be verified before commit",
    "Teilausgabe fehlt": "The partial output is missing",
    "Teilausgabe ist leer oder unvollständig":
        "The partial output is empty or incomplete",
    "Matroska/EBML-Kopf fehlt": "The Matroska/EBML header is missing",
    "Video- oder Audiospur fehlt": "A video or audio track is missing",
    "unbekannter Fehler": "unknown error",
    "[FEHLER] MakeMKV-Einstellungen konnten nicht wiederhergestellt werden.":
        "[ERROR] MakeMKV settings could not be restored.",
    "[Recovery] Fortschrittsjournal bleibt erhalten; Cleanup, "
    "Partial-Entfernung oder Settings-Restore war unvollständig.":
        "[Recovery] The progress journal was retained because cleanup, "
        "partial-file removal, or settings restoration was incomplete.",
    "[Recovery] Fortschrittsjournal konnte nicht entfernt werden und bleibt "
    "für den nächsten Start aktiv.":
        "[Recovery] The progress journal could not be removed and remains "
        "active for the next start.",
    "# QUELLE ungueltig, mehrdeutig oder nicht mehr vorhanden.\n":
        "# SOURCE invalid, ambiguous, or no longer available.\n",
    "# ABGEBROCHEN durch Benutzer.\n": "# CANCELED by user.\n",

    # Adding audio and publishing the validated result.
    "mkvmerge nicht gefunden": "mkvmerge was not found",
    "Audiodatei nicht gefunden": "The audio file was not found",
    "mkvmerge-Trackdaten sind ungueltig":
        "The mkvmerge track data is invalid",
    "Audiospur-ID ist nicht eindeutig": "The audio track ID is ambiguous",
    "keine Audiospur gefunden": "No audio track was found",
    "keine Audiodateien angegeben": "No audio files were specified",
    "Audiospur nicht eindeutig": "The audio track is ambiguous",
    "MKV nicht gefunden": "The MKV file was not found",
    "Ausgabe darf nicht die Quell-MKV sein":
        "The output must not be the source MKV",
    "Ausgabe verweist auf die Quell-MKV":
        "The output points to the source MKV",
    "Ausgabedatei existiert bereits": "The output file already exists",
    "keine eindeutigen Audiospuren": "No unambiguous audio tracks",
    "Quell-MKV darf nicht als externe Audiodatei dienen":
        "The source MKV cannot be used as an external audio file",
    "Audiodateipfad nicht sicher pruefbar":
        "The audio-file path cannot be verified safely",
    "keine sicheren Audiospuren fuer mkvmerge":
        "No safely verified audio tracks are available for mkvmerge",
    "Quelle fehlt oder ist keine regulaere Datei":
        "The source is missing or is not a regular file",
    "Atomarer No-Clobber-Move wird nur unter Windows unterstuetzt":
        "Atomic no-clobber moves are supported only on Windows",
    "Zielordner fehlt": "The destination folder is missing",
    "Ziel existiert bereits": "The destination already exists",
    "Atomarer Move ist nicht identitaetsgleich verifizierbar":
        "The atomic move cannot be verified by file identity",
    "Staging-Ausgabe fehlt": "The staging output is missing",
    "Kein freier eindeutiger Ausgabename gefunden":
        "No available unambiguous output name was found",
    "Snapshot-Identität wurde verändert":
        "The snapshot identity was changed",
    "Quellpfad wurde beim Snapshot-Cleanup ausgetauscht":
        "The source path was replaced during snapshot cleanup",
    "Original nicht zurücklegbar": "The original file could not be restored",
    "Validierte Ausgabe fehlt": "The validated output is missing",
    "Quelle wurde vor dem Commit ausgetauscht":
        "The source was replaced before commit",
    "Quellpfad wurde im Commitfenster ausgetauscht":
        "The source path was replaced during the commit window",
    "Übernommene Ausgabe ist nicht identitätsgleich":
        "The published output does not have the verified identity",
    "Vorherige Quelle blieb als Recovery erhalten":
        "The previous source was retained as recovery data",
    "MKV ist keine regulaere Datei": "The MKV is not a regular file",
    "Ausgabeordner nicht gefunden": "The output folder was not found",
    "mkvmerge-Ausgabe fehlt": "The mkvmerge output is missing",
    "Vollständige Ausgabeprüfung fehlt":
        "Complete output verification is unavailable",
    "MKV ist keine reguläre Datei": "The MKV is not a regular file",
    "Staging nicht möglich": "Staging is not possible",
    "Interner Snapshot-Pfad ist belegt":
        "The internal snapshot path is occupied",
    "Quelle wurde beim Erstellen des Snapshots ausgetauscht":
        "The source was replaced while the snapshot was being created",
    "Audiospur-Vorbereitung ist nicht eindeutig":
        "Audio-track preparation is ambiguous",
    "Quell-Snapshot wurde bei der Vorbereitung verändert":
        "The source snapshot changed during preparation",
    "Quell-Snapshot wurde beim Mischen verändert":
        "The source snapshot changed during muxing",
    "Ausgabeprüfung ist nicht eindeutig":
        "Output verification is ambiguous",
    "Ausgabeprüfung fehlgeschlagen": "Output verification failed",
    "Ausgabe wurde während der Prüfung verändert":
        "The output changed during verification",
    "Quell-Snapshot wurde während der Prüfung verändert":
        "The source snapshot changed during verification",
    "Original nicht ersetzt: Quelle wurde während der Verarbeitung "
    "ausgetauscht":
        "The original was not replaced because the source was replaced during "
        "processing",
    "Ausgabe nicht übernommen": "The output was not published",
    "Quell-Snapshot blieb im Arbeitsordner erhalten":
        "The source snapshot was retained in the working folder",
    "Ausgabe nicht publiziert": "The output was not published",
    "Quelle wurde im Commitfenster verändert; validierte Ausgabe blieb separat "
    "erhalten":
        "The source changed during the commit window; the validated output was "
        "preserved separately",
    "Quelle beim Snapshot-Cleanup verändert":
        "The source changed during snapshot cleanup",

    # Metadata, track, package, and decode verification.
    "Beschreibung": "Description",
    "Originaltitel": "Original Title",
    "Laufzeit (TMDB)": "Runtime (TMDB)",
    "Serien-/Filmstatus": "Series/Movie Status",
    "Episodentitel (S..E..)": "Episode Title (S..E..)",
    "Windows-Details (.xmp-Datei)": "Windows Details (.xmp File)",
    "Spur-Namen (MakeMKV)": "Track Names (MakeMKV)",
    "Datei nicht gefunden": "The file was not found",
    "mkvpropedit nicht gefunden": "mkvpropedit was not found",
    "Metadaten sind kein Objekt": "The metadata is not an object",
    "Metadaten-Titel nicht lesbar": "The metadata title is unreadable",
    "Metadaten-Jahr nicht lesbar": "The metadata year is unreadable",
    "Datei/mkvpropedit nicht gefunden":
        "The file or mkvpropedit was not found",
    "nichts zu tun": "Nothing to do",
    "Quelle ist keine regulaere Datei":
        "The source is not a regular file",
    "Atomarer No-Clobber-Move ist nur unter Windows freigegeben":
        "Atomic no-clobber moves are enabled only on Windows",
    "No-Clobber-Move nicht verifizierbar":
        "The no-clobber move could not be verified",
    "Recovery-Quelle fehlt": "The recovery source is missing",
    "Recovery-Ziel nicht verifizierbar":
        "The recovery destination could not be verified",
    "Kein freier Recovery-Name gefunden":
        "No available recovery name was found",
    "Metadaten-Commit fehlgeschlagen": "The metadata commit failed",
    "Validierte Staging-Datei fehlt":
        "The validated staging file is missing",
    "Original nicht ersetzt: Quellidentitaet wurde veraendert":
        "The original was not replaced because the source identity changed",
    "Quellpfad wurde waehrend des Commit-Claims ausgetauscht":
        "The source path was replaced while the commit claim was held",
    "Publizierte Ausgabe stimmt nicht mit dem Staging ueberein":
        "The published output does not match the staging file",
    "Vorherige Quelle blieb im Arbeitsordner erhalten":
        "The previous source was retained in the working folder",
    "Metadaten-Transaktion fehlgeschlagen":
        "The metadata transaction failed",
    "MKV-Quelle fehlt oder ist keine regulaere Datei":
        "The MKV source is missing or is not a regular file",
    "mkvmerge und ffmpeg werden fuer die sichere Metadaten-Freigabe benoetigt":
        "mkvmerge and ffmpeg are required for safe metadata approval",
    "Reservierter Staging-Pfad ist unerwartet belegt":
        "The reserved staging path is unexpectedly occupied",
    "Quelldatei wurde waehrend der Staging-Kopie geaendert":
        "The source file changed while the staging copy was being created",
    "mkvpropedit-Fehler": "mkvpropedit error",
    "Header-Aenderungen sind kein Objekt":
        "The header changes are not an object",
    "Unveraenderte Staging-Datei nicht entfernbar":
        "The unchanged staging file could not be removed",
    "Commit nicht nachweisbar": "The commit could not be verified",
    "No-Clobber-Commit fehlgeschlagen": "No-clobber commit failed",
    "Validierung unklar": "Validation is inconclusive",
    "Keine Spuren gelesen (mkvmerge?)":
        "No tracks were read (mkvmerge?)",
    "Decode-Ausgabe nicht auswertbar":
        "The decoder output could not be evaluated",
    "Datei fehlt": "The file is missing",
    "ffmpeg fehlt – Dateiende nicht vollstaendig pruefbar":
        "ffmpeg is missing – the end of the file cannot be fully verified",
    "Ausgabedatei fehlt oder ist leer":
        "The output file is missing or empty",
    "Erwartete Audiospur-Aenderung ist ungueltig":
        "The expected audio-track change is invalid",
    "Audiospur-Zuwachs erfordert eine Quelldatei":
        "An increase in audio tracks requires a source file",
    "Quelldatei fuer Spurvergleich fehlt":
        "The source file for track comparison is missing",
    "Quellspuren nicht zuverlaessig lesbar":
        "The source tracks cannot be read reliably",
    "ffprobe fehlt – Spuren nicht geprüft":
        "ffprobe is missing – tracks were not verified",
    "ffprobe lieferte keine auswertbaren Spuren":
        "ffprobe returned no usable tracks",
    "keine Videospur": "No video track",
    "keine Audiospur": "No audio track",
    "ffmpeg fehlt – Decode-Test nicht durchgeführt":
        "ffmpeg is missing – the decode test was not run",

    # Transcoding and splitting.
    "Reservierte Ausgabe ist unerwartet belegt":
        "The reserved output is unexpectedly occupied",
    "Staging-Ausgabe fehlt oder ist keine Datei":
        "The staging output is missing or is not a file",
    "Ausgabe liegt nicht neben dem reservierten Staging":
        "The output is not next to the reserved staging file",
    "Publizierte Ausgabe nicht verifizierbar":
        "The published output could not be verified",
    "Validierte Staging-Ausgabe fehlt":
        "The validated staging output is missing",
    "Quellidentitaet ist nicht belastbar":
        "The source identity cannot be established reliably",
    "Quelle wurde waehrend der Verarbeitung veraendert":
        "The source changed during processing",
    "Original nicht ersetzt: Quellpfad wurde beim Commit ausgetauscht":
        "The original was not replaced because the source path was replaced "
        "during commit",
    "Ersetzte Ausgabe ist nicht identisch mit dem Staging":
        "The replaced output does not match the staging file",
    "Programm nicht gefunden": "The program was not found",
    "ungueltiges Zeitlimit": "Invalid time limit",
    "Zeitueberschreitung": "Timed out",
    "HandBrakeCLI nicht gefunden": "HandBrakeCLI was not found",
    "Quelldatei fehlt": "The source file is missing",
    "Zieldatei existiert bereits": "The destination file already exists",
    "ffmpeg nicht gefunden": "ffmpeg was not found",
    "No-Clobber-Verschiebung nicht verifizierbar":
        "The no-clobber move could not be verified",
    "mkvmerge fuer Strukturpruefung fehlt":
        "mkvmerge is missing for structure verification",
    "ungueltige mkvmerge-Strukturantwort":
        "Invalid mkvmerge structure response",
    "Gesamt-MKV fehlt": "The complete MKV is missing",
    "Doppelte Teildatei-Pfade": "Duplicate partial-file paths",
    "Doppelte Episoden-Zielpfade": "Duplicate episode destination paths",
    "Teil- und Zielpfade duerfen nicht identisch sein":
        "Partial-file and destination paths must not be identical",
    "Gesamt-, Teil- und Zielpfade duerfen nicht identisch sein":
        "Complete-file, partial-file, and destination paths must not be "
        "identical",
    "Zieldatei hat eine fremde Identitaet":
        "The destination file has an unrelated identity",
    "Pfad ist keine regulaere Datei": "The path is not a regular file",
    "Split-Ergebnis nicht sicher bestaetigbar; Gesamtdatei wurde "
    "zwischenzeitlich veraendert":
        "The split result could not be confirmed safely because the complete "
        "file changed in the meantime",

    # Content identification and disc diagnostics.
    "Befehl bzw. Python-Interpreter nicht gefunden.":
        "The command or Python interpreter was not found.",
    "Zeitueberschreitung beim Verfuegbarkeits-Check.":
        "The availability check timed out.",
    "tvidentify nicht gefunden": "tvidentify was not found",
    "Quelle oder Zielname ist nicht sicher":
        "The source or destination name is unsafe",
    "Ziel liegt ausserhalb des gewaehlten Ordners":
        "The destination is outside the selected folder",
    "Zielpfad nicht pruefbar":
        "The destination path could not be verified",
    "Umbenennung konnte nicht verifiziert werden":
        "The rename could not be verified",
    "Kein Serienname angegeben.": "No series name was specified.",
    "tvidentify nicht gefunden. Bitte 'pip install tvidentify' im selben "
    "Python ausfuehren oder den Pfad in den Einstellungen setzen.":
        "tvidentify was not found. Run 'pip install tvidentify' with the same "
        "Python interpreter or set its path in Settings.",
    "Alle Tool-Ergebnisse wurden wegen unsicherer oder veraenderter Dateipfade "
    "verworfen.":
        "All tool results were discarded because file paths were unsafe or "
        "changed.",
    "Keine Ergebnisse – Tools (ffmpeg/Tesseract/MKVToolNix) und Gemini-Key "
    "pruefen.":
        "No results – check the tools (ffmpeg/Tesseract/MKVToolNix) and the "
        "Gemini key.",
    "Zu wenige Episoden-Playlists erkannt – Diagnose nicht aussagekraeftig.":
        "Too few episode playlists were detected for a meaningful diagnosis.",
    "Reihenfolge je Methode (auf Episoden gefiltert):":
        "Order by method (filtered to episodes):",
    "KONSENS: ⚠ unsicher – die Methoden widersprechen sich. Per Vorschau/VLC "
    "oder Inhalt pruefen.":
        "CONSENSUS: ⚠ uncertain – the methods disagree. Verify with a preview, "
        "VLC, or content verification.",
    "Hinweis: Laufzeit-/DVD-Abgleich (TMDB) laeuft separat in Ultra.":
        "Note: Runtime/DVD matching (TMDB) runs separately in Ultra.",

    # Static and guided disc-menu analysis.
    "[Menü] ✓ Warner-Klartextmenü: Episode→Playlist steht wörtlich in den "
    ".prop-Dateien.":
        "[Menu] ✓ Warner plain-text menu: the episode-to-playlist mapping is "
        "stored literally in the .prop files.",
    "[Menü] → Keine Episoden-Struktur im Menü (wahrscheinlich Film, oder das "
    "Menü wählt die Playlist erst zur Laufzeit) – Hauptfilm über die Länge / "
    "Content-Prüfung.":
        "[Menu] → No episode structure was found in the menu (probably a movie, "
        "or the menu selects the playlist only at runtime) – identify the main "
        "feature by runtime/content verification.",
    "[Menü] → Die Playlist-Nummern im Menü sind Deko/Vorlage (decken die "
    "Episoden nicht ab) – nicht für die Reihenfolge verwertbar.":
        "[Menu] → The playlist numbers in the menu are decorative/template "
        "values (they do not cover the episodes) – they cannot be used for "
        "ordering.",
    "[Menü] Kein statisch auswertbares Menü gefunden (HDMV/verschlüsselt) – "
    "Reihenfolge über Struktur/Inhalt klären.":
        "[Menu] No statically analyzable menu was found (HDMV/encrypted) – "
        "determine the order from structure or content.",
    "Nur Struktur-/Reihenfolge-Evidenz; Identität immer am Inhalt bestätigen.":
        "Structure/order evidence only; always confirm identity from content.",
    "Keine .mpls lesbar – Dauer-Prüfungen entfallen.":
        "No readable .mpls files – runtime checks are unavailable.",
    "alle prop-Dateien einig": "All .prop files agree",
    "alle Ziel-Playlists existieren auf dieser Disc":
        "All destination playlists exist on this disc",
    "jede Playlist nur einmal verwendet": "Each playlist is used only once",
    "weder Warner-*.prop noch bluray_project.bin – Menü verrät sich nicht "
    "statisch (Fallback: Menü-Klick-Maschine/Augencheck)":
        "Neither Warner-*.prop nor bluray_project.bin reveals the menu "
        "statically (fallback: guided menu controls/visual review)",
    "VLC-Installation oder Disc-Quelle ungueltig.":
        "The VLC installation or disc source is invalid.",
    "libVLC konnte nicht initialisiert werden.":
        "libVLC could not be initialized.",
    "Disc-Menuequelle konnte nicht geoeffnet werden.":
        "The disc-menu source could not be opened.",
    "libVLC-Menueplayer konnte nicht erstellt werden.":
        "The libVLC menu player could not be created.",
    "libVLC konnte die Menuewiedergabe nicht starten.":
        "libVLC could not start menu playback.",
    "VLC-Laufzeit unvollstaendig.": "The VLC runtime is incomplete.",
    "libVLC-Navigation fehlt.": "libVLC navigation is unavailable.",
    "libVLC-Medienoptionen fehlen.": "libVLC media options are unavailable.",
    "Ungueltige Helferparameter.": "Invalid helper parameters.",
    "Hauptprozess ist nicht sicher erreichbar.":
        "The main process cannot be reached safely.",
    "Elternprozess-Watchdog konnte nicht starten.":
        "The parent-process watchdog could not start.",
    "Navigationsbefehl abgelehnt.": "The navigation command was rejected.",
    "Unbekannter Helferbefehl.": "Unknown helper command.",
    "Menuesitzung abgelaufen.": "The menu session timed out.",
    "VLC-Laufzeit oder Disc-Quelle ungueltig.":
        "The VLC runtime or disc source is invalid.",
    "Sicherer Sitzungsordner konnte nicht angelegt werden.":
        "The secure session folder could not be created.",
    "Trace-Datei konnte nicht angelegt werden.":
        "The trace file could not be created.",
    "Trace-Datei konnte nicht sicher gebunden werden.":
        "The trace file could not be bound safely.",
    "Steuerdatei konnte nicht angelegt werden.":
        "The control file could not be created.",
    "Helferkommando konnte nicht erstellt werden.":
        "The helper command could not be created.",
    "Menuehelfer konnte nicht gestartet werden.":
        "The menu helper could not be started.",
    "Menuehelfer wurde beendet.": "The menu helper stopped.",
    "Statusfehler.": "Status error.",

    # MakeMKV Java configuration.
    "MakeMKV-Konfig wird gerade von einem Rip verwendet":
        "The MakeMKV configuration is currently in use by a rip",
    "MakeMKV-Konfig nicht gefunden":
        "The MakeMKV configuration was not found",
    "MakeMKV laeuft gerade - bitte zuerst ganz schliessen, sonst ueberschreibt "
    "MakeMKV die Einstellung wieder.":
        "MakeMKV is running. Close it completely first, or MakeMKV will "
        "overwrite the setting again.",
    "Kein Java gefunden (bitte Oracle JRE 8 installieren)":
        "Java was not found (install Oracle JRE 8)",
    "MakeMKV-Konfigordner konnte nicht erstellt werden":
        "The MakeMKV configuration folder could not be created",
    "Java-Änderung konnte nicht gesichert werden":
        "The Java change could not be backed up",
    "settings.conf konnte nicht atomar geschrieben werden":
        "settings.conf could not be written atomically",

    # Manifest, cache, and identification validation.
    "boxset: kein Mapping/Objekt": "boxset: not a mapping/object",
    "boxset: 'series' fehlt oder leer": "boxset: 'series' is missing or empty",
    "boxset: 'box_id' fehlt oder leer (Cross-Disc, Contract §3.1)":
        "boxset: 'box_id' is missing or empty (cross-disc, Contract §3.1)",
    "boxset: 'total_discs' muss >= 1 sein":
        "boxset: 'total_discs' must be >= 1",
    "boxset: 'discs' fehlt oder ist leer":
        "boxset: 'discs' is missing or empty",
    "PyYAML fehlt – 'pip install pyyaml' (requirements.txt)":
        "PyYAML is missing – 'pip install pyyaml' (requirements.txt)",
    "boxset: Datei konnte nicht atomar geschrieben werden":
        "boxset: the file could not be written atomically",
    "manifest: kein Mapping/Objekt": "manifest: not a mapping/object",
    "manifest: 'box_id' fehlt (Cross-Disc, Tag-eins-Feld)":
        "manifest: 'box_id' is missing (cross-disc, day-one field)",
    "manifest: 'disc_index' muss >= 1 sein":
        "manifest: 'disc_index' must be >= 1",
    "manifest: 'total_discs' fehlt (null erlaubt, Feld nicht)":
        "manifest: 'total_discs' is missing (null is allowed; omission is not)",
    "manifest: 'total_discs' muss null oder >= 1 sein":
        "manifest: 'total_discs' must be null or >= 1",
    "manifest: 'disc_id' fehlt": "manifest: 'disc_id' is missing",
    "manifest: 'menu_type' fehlt (null erlaubt, Feld nicht)":
        "manifest: 'menu_type' is missing (null is allowed; omission is not)",
    "manifest: 'local_episode_span' braucht {hypothesis, resolved}":
        "manifest: 'local_episode_span' requires {hypothesis, resolved}",
    "manifest: local_episode_span.hypothesis muss null oder [von, bis] sein":
        "manifest: local_episode_span.hypothesis must be null or [start, end]",
    "manifest: local_episode_span.resolved muss bool sein":
        "manifest: local_episode_span.resolved must be bool",
    "manifest: 'episodes' muss eine Liste sein":
        "manifest: 'episodes' must be a list",
    "manifest: Datei konnte nicht atomar geschrieben werden":
        "manifest: the file could not be written atomically",
    "cache: kein Mapping/Objekt": "cache: not a mapping/object",
    "cache: 'cache_key' fehlt": "cache: 'cache_key' is missing",
    "cache: cache_key.playlist_segment_map_hash fehlt (INV-7)":
        "cache: cache_key.playlist_segment_map_hash is missing (INV-7)",
    "cache: cache_key.playlist_count muss >= 1 sein":
        "cache: cache_key.playlist_count must be >= 1",
    "cache: cache_key.episode_playlist_count muss >= 0 sein":
        "cache: cache_key.episode_playlist_count must be >= 0",
    "cache: 'mapping' fehlt oder ist leer":
        "cache: 'mapping' is missing or empty",
    "cache: 'verification_method' fehlt":
        "cache: 'verification_method' is missing",
    "settings: kein Mapping/Objekt – Defaults verwendet":
        "settings: not a mapping/object – defaults were used",
    "settings: ungueltige Eingabe - Defaults verwendet":
        "settings: invalid input - defaults were used",
    "boxset: ungueltige Eingabe": "boxset: invalid input",
    "manifest: ungueltige Eingabe": "manifest: invalid input",
    "cache: ungueltige Eingabe": "cache: invalid input",
    "Kandidaten fehlen.": "Candidates are missing.",
    "Kandidaten müssen ein Mapping/Objekt sein.":
        "Candidates must be a mapping/object.",
    "Kandidaten.episodes muss eine Liste sein.":
        "Candidates.episodes must be a list.",
    "Kandidaten konnten nicht gelesen werden.":
        "Candidates could not be read.",
    "Erwartungsdaten müssen ein Mapping/Objekt sein.":
        "Expected data must be a mapping/object.",
    "Erwartungsdaten sind ungültig oder unvollständig.":
        "Expected data is invalid or incomplete.",
    "Bridge-Daten müssen ein Mapping/Objekt sein.":
        "Bridge data must be a mapping/object.",
    "Bridge-Daten sind ungültig oder unvollständig.":
        "Bridge data is invalid or incomplete.",
    "Relativordnungs-Beweis ungültig oder unvollständig; keine "
    "Anker-Propagation.":
        "The relative-order proof is invalid or incomplete; anchors were not "
        "propagated.",
    "Bridge-Join passt nicht zur Kandidaten-Segment-Map.":
        "The bridge join does not match the candidate segment map.",
    "Ungültige Kandidaten- oder Erwartungsdaten – keine Identifikation "
    "durchgeführt.":
        "Invalid candidate or expected data – identification was not run.",
    "Ungültige PAL-Toleranz – Laufzeitprüfung nicht belastbar.":
        "Invalid PAL tolerance – runtime verification is unreliable.",
    "Ungültige Bridge-Daten – kein sicherer MKV-Join.":
        "Invalid bridge data – no safe MKV join.",
    "Keine Episoden-Kandidaten – nichts zu identifizieren.":
        "No episode candidates – nothing to identify.",
    "Erwartete Staffel ist ungültig.": "The expected season is invalid.",
    "PAL-Toleranz muss eine endliche Zahl in (0, 0.2] sein.":
        "PAL tolerance must be a finite number in (0, 0.2].",
    "Kein Identitäts-Anker (Content-ID) – Ordnung steht, aber nichts wird "
    "benannt. Nie raten (INV-0/INV-1).":
        "No identity anchor (content ID) – the order is known, but nothing is "
        "named. Never guess (INV-0/INV-1).",
    "Kein intern nachprüfbarer Relativordnungs-Beweis: nur direkte "
    "Content-ID-Anker bestätigt; keine Propagation.":
        "No internally verifiable relative-order proof: only direct content-ID "
        "anchors were confirmed; no propagation.",
    "Interner Identify-Eingabefehler – keine Identifikation durchgeführt.":
        "Internal identification input error – identification was not run.",
    "Interner Identify-Fehler – keine Ergebnisse übernommen.":
        "Internal identification error – no results were accepted.",

    # Optional services and helper tools.
    "Keine Jellyfin-URL konfiguriert": "No Jellyfin URL is configured",
    "Python-Paket 'requests' fehlt (pip install requests)":
        "The Python package 'requests' is missing (pip install requests)",
    "Jellyfin-Anfrage fehlgeschlagen": "The Jellyfin request failed",
    "Jellyfin-Antwort ohne gueltigen HTTP-Status":
        "The Jellyfin response has no valid HTTP status",
    "Jellyfin-Aktualisierung fehlgeschlagen":
        "The Jellyfin refresh failed",
    "subliminal nicht gefunden (pip install subliminal)":
        "subliminal was not found (pip install subliminal)",
    "subliminal fertig": "subliminal completed",
    "Videodatei fehlt": "The video file is missing",
    "keine Wunschsprachen": "No requested languages",
    "nichts fehlt": "Nothing is missing",
    "subliminal nicht gefunden": "subliminal was not found",
    "deaktiviert": "Disabled",
    "Besitzer-Lock konnte nicht verifiziert werden":
        "The owner lock could not be verified",
    "Beta/Demo-Modus": "Beta/Demo Mode",
    "Registriert": "Registered",
    "Kostenmatrix muss quadratisch und nicht leer sein.":
        "The cost matrix must be square and nonempty.",
    "  Laufzeit-Matching uebersprungen (TMDB-Episoden dieser Disc "
    "unvollstaendig).":
        "  Runtime matching skipped (TMDB episodes for this disc are "
        "incomplete).",
    "  Laufzeit-Matching uebersprungen (Episoden zu aehnlich lang -> "
    "Playlist-Reihenfolge beibehalten).":
        "  Runtime matching skipped (episode runtimes are too similar -> "
        "playlist order retained).",
    "  Laufzeit-Matching uebersprungen (optimale Zuordnung ist nicht "
    "eindeutig).":
        "  Runtime matching skipped (the optimal assignment is ambiguous).",
    "  Laufzeit-Matching uebersprungen (Laufzeiten passen nicht belastbar zum "
    "Episodenfenster).":
        "  Runtime matching skipped (runtimes do not reliably match the "
        "episode window).",
    "Laufzeit-Matching (optimale Zuordnung): Reihenfolge nach TMDB-Episoden "
    "korrigiert.":
        "Runtime matching (optimal assignment): order corrected to match TMDB "
        "episodes.",
    "keine Benachrichtigungs-URL gesetzt":
        "No notification URL is configured",
    "apprise nicht installiert (pip install apprise)":
        "apprise is not installed (pip install apprise)",
    "keine gültige Apprise-URL erkannt":
        "No valid Apprise URL was recognized",
    "Senden fehlgeschlagen": "Sending failed",
    "Keine Playlists übergeben.": "No playlists were provided.",
    "Play-All deckt nicht jeden Episoden-Body vollständig und eindeutig ab – "
    "keine Reihenfolge abgeleitet.":
        "Play All does not cover every episode body completely and "
        "unambiguously – no order was derived.",
    "VLC wurde nicht gefunden.": "VLC was not found.",
    "VLC-Auftrag wurde nicht abgeschlossen.":
        "The VLC job did not complete.",
    "VLC oder Quelle wurde nicht gefunden.":
        "VLC or the source was not found.",
    "Zieldatei existiert bereits und wurde nicht ueberschrieben.":
        "The destination file already exists and was not overwritten.",
    "MakeMKV nicht gefunden.": "MakeMKV was not found.",
    "Zeitüberschreitung – läuft evtl. schon ein MakeMKV?":
        "Timed out – is another MakeMKV instance already running?",
    "Vorheriger Watch-Auftrag hat keinen lebenden Owner":
        "The previous watched-folder job has no live owner",
    "Unbekannter Fehler": "Unknown error",
    "Queue-Reservation ohne gestarteten Auftrag":
        "Queue reservation without a started job",
    "existiert bereits – nicht überschrieben":
        "Already exists – not overwritten",
    "Kein GitHub-Token hinterlegt.": "No GitHub token is configured.",
    "Keine Dateien zum Hochladen.": "There are no files to upload.",
    "Token ungültig oder ohne Berechtigung (kein Login).":
        "The token is invalid or lacks permission (login failed).",
    "Fork konnte nicht angelegt/gefunden werden.":
        "The fork could not be created or found.",
    "Nichts geschrieben (alle Dateien schon vorhanden?).":
        "Nothing was written (do all files already exist?).",

    # Built-in preset display names and descriptions. Canonical values remain
    # German in application logic; localized choice wrappers map them back.
    "🎬 Film – Originalqualität (nichts verkleinern)":
        "🎬 Movie – Original Quality (No Compression)",
    "📺 Serie – platzsparend (GPU-komprimiert)":
        "📺 Series – Space-Saving (GPU Compressed)",
    "🎌 Anime – japanischer Ton + Untertitel":
        "🎌 Anime – Japanese Audio + Subtitles",
    "⚡ Vollautomatisch – ohne Nachfragen durchlaufen":
        "⚡ Fully Automatic – Run Without Prompts",
    "UHD-Film (verlustfrei)": "UHD Movie (Lossless)",
    "Serie klein (NVENC)": "Compact Series (NVENC)",
    "Schnell & unbeaufsichtigt": "Fast & Unattended",
    "Film-Modus · 1:1 ohne Komprimieren · gründlicher Prüf-Test nach dem Rip · "
    "erzwungene Untertitel markieren · Deutsch vor Englisch.":
        "Movie mode · 1:1 without compression · thorough verification test "
        "after ripping · mark forced subtitles · prefer German over English.",
    "Serien-Modus · nach dem Rip automatisch per Grafikkarte zu HEVC "
    "verkleinern (Original bleibt daneben liegen) · schon vorhandene Folgen "
    "überspringen.":
        "Series mode · automatically compress to HEVC with the GPU after "
        "ripping (the original remains alongside it) · skip existing episodes.",
    "Anime-Modus · japanische Tonspur zuerst · fehlende deutsche/englische "
    "Untertitel automatisch nachladen · erzwungene Untertitel markieren.":
        "Anime mode · prefer Japanese audio · automatically download missing "
        "German/English subtitles · mark forced subtitles.",
    "Keine Dialoge (unbeaufsichtigt) · startet selbst · wirft die Disc am Ende "
    "aus · überspringt Vorhandenes · Hinweiston, wenn fertig.":
        "No prompts (unattended) · starts automatically · ejects the disc when "
        "finished · skips existing files · plays a notification sound on "
        "completion.",
}


REGEX_TRANSLATIONS: tuple[tuple[str, str], ...] = (
    # Rip engine.
    (
        r"^\[RETRY\] Versuch (?P<attempt>\d+)/(?P<total>\d+)\.\.\.$",
        r"[RETRY] Attempt \g<attempt>/\g<total>...",
    ),
    (
        r"^ISO vor Rip prüfen · (?P<done>[\s\S]+) von "
        r"(?P<total>[\s\S]+)$",
        r"Verifying ISO before ripping · \g<done> of \g<total>",
    ),
    (
        r"^Bitraten-Tags \((?P<size>[\d.,]+) GB lesen\)…$",
        r"Bitrate tags (reading \g<size> GB)…",
    ),
    (
        r"^Rip-Thread konnte nicht starten: (?P<error>[\s\S]*)$",
        r"Rip thread could not start: \g<error>",
    ),
    (
        r"^\[FEHLER\] Unerwarteter Abbruch beim Rippen: "
        r"(?P<error>[\s\S]*)$",
        r"[ERROR] Unexpected interruption while ripping: \g<error>",
    ),
    (
        r"^\[Recovery\] Arbeitsdaten blieben erhalten: (?P<path>[\s\S]+)$",
        r"[Recovery] Working data was retained: \g<path>",
    ),
    (
        r"^Interner Fehler: (?P<error>[\s\S]*)$",
        r"Internal error: \g<error>",
    ),
    (
        r"^Ein vorheriger Rip wartet noch auf Crash-Recovery \(Journal "
        r"vorhanden, aber ungueltig\); neuer Auftrag wurde nicht gestartet$",
        r"A previous rip is awaiting crash recovery (the journal exists but "
        r"is invalid); the new job was not started",
    ),
    (
        r"^Ein vorheriger Rip wartet noch auf Crash-Recovery \(Journal noch "
        r"nicht abgearbeitet\); neuer Auftrag wurde nicht gestartet$",
        r"A previous rip is awaiting crash recovery (the journal has not yet "
        r"been processed); the new job was not started",
    ),
    (
        r"^\[WARN\] Wenig Speicherplatz: nur (?P<size>[\s\S]+) frei!$",
        r"[WARNING] Low disk space: only \g<size> free!",
    ),
    (
        r"^Starte MakeMKV Rip \(Titel (?P<title_id>[\s\S]+)\)\.\.\.$",
        r"Starting MakeMKV rip (title \g<title_id>)...",
    ),
    (
        r"^\[FEHLER\] MakeMKV gescheitert: (?P<error>[\s\S]*)$",
        r"[ERROR] MakeMKV failed: \g<error>",
    ),
    (
        r"^Rip abgeschlossen: (?P<file>[\s\S]+) "
        r"\((?P<size>[^\r\n()]*)\)$",
        r"Rip completed: \g<file> (\g<size>)",
    ),
    (
        r"^  Extrahierte MKV: (?P<file>[\s\S]+)$",
        r"  Extracted MKV: \g<file>",
    ),
    (
        r"^\[FEHLER\] Umbenennen: (?P<error>[\s\S]*)$",
        r"[ERROR] Rename failed: \g<error>",
    ),
    (
        r"^Remux \(verlustfrei\): behalte (?P<audio>\d+) Audio \+ "
        r"(?P<subtitles>\d+) Untertitel\.\.\.$",
        r"Remuxing (lossless): keeping \g<audio> audio + \g<subtitles> "
        r"subtitle tracks...",
    ),
    (
        r"^\[FEHLER\] mkvmerge gescheitert: (?P<error>[\s\S]*)$",
        r"[ERROR] mkvmerge failed: \g<error>",
    ),
    (
        r"^\[FEHLER\] Ausgabeprüfung: (?P<error>[\s\S]*)$",
        r"[ERROR] Output verification: \g<error>",
    ),
    (
        r"^(?P<error>[\s\S]+); nicht committed, Pruefdatei blieb erhalten "
        r"unter (?P<path>[\s\S]+)$",
        r"\g<error>; not committed; the verification file was retained at "
        r"\g<path>",
    ),
    (
        r"^Ausgabe konnte nicht finalisiert werden; die vollstaendige "
        r"gepruefte Datei blieb erhalten unter (?P<path>[\s\S]+): "
        r"(?P<error>[\s\S]*)$",
        r"The output could not be finalized; the complete verified file was "
        r"retained at \g<path>: \g<error>",
    ),
    (
        r"^\[FEHLER\] Ausgabe konnte nicht finalisiert werden; die "
        r"vollstaendige gepruefte Datei blieb erhalten unter "
        r"(?P<path>[\s\S]+): (?P<error>[\s\S]*)$",
        r"[ERROR] The output could not be finalized; the complete verified "
        r"file was retained at \g<path>: \g<error>",
    ),
    (
        r"^Berechne Statistik-Tags \(Bitrate/Dauer\) – liest die ganze Datei "
        r"einmal \((?P<size>[\d.,]+) GB, je nach Platte 1–3 Min\)\.\.\.$",
        r"Calculating statistics tags (bitrate/runtime) – reading the entire "
        r"file once (\g<size> GB, approximately 1–3 minutes depending on the "
        r"drive)...",
    ),
    (
        r"^\[WARN\] Statistik-Tags fehlgeschlagen: (?P<error>[\s\S]*) – die "
        r"Datei selbst ist davon unberührt\.$",
        r"[WARNING] Statistics tags failed: \g<error> – the file itself is "
        r"unaffected.",
    ),
    (
        r"^MakeMKV nicht gefunden: (?P<path>[\s\S]+)$",
        r"MakeMKV was not found: \g<path>",
    ),
    (
        r"^mkvmerge nicht gefunden: (?P<path>[\s\S]+)$",
        r"mkvmerge was not found: \g<path>",
    ),
    (
        r"^  \[Info\] mkvmerge --identify: (?P<detail>[\s\S]*)$",
        r"  [Info] mkvmerge --identify: \g<detail>",
    ),
    (
        r"^Ziel publiziert; redundanter Sicherheitsanker blieb erhalten: "
        r"(?P<error>[\s\S]*)$",
        r"Destination published; the redundant safety anchor was retained: "
        r"\g<error>",
    ),
    (
        r"^Atomarer No-Clobber-Commit fehlgeschlagen: (?P<error>[\s\S]*)$",
        r"Atomic no-clobber commit failed: \g<error>",
    ),
    (
        r"^Bisherige Zieldatei konnte nicht restauriert werden: "
        r"(?P<error>[\s\S]*)$",
        r"The previous destination file could not be restored: \g<error>",
    ),
    (
        r"^Bestaetigte Altdatei konnte nicht beansprucht werden: "
        r"(?P<error>[\s\S]*)$",
        r"The confirmed previous file could not be claimed: \g<error>",
    ),
    (
        r"^(?P<error>[\s\S]+); bisherige Datei blieb unter "
        r"(?P<path>[\s\S]+); Restore: (?P<restore_error>[\s\S]*)$",
        r"\g<error>; the previous file was retained at \g<path>; restore: "
        r"\g<restore_error>",
    ),
    (
        r"^Vorherige Zieldatei blieb als Sicherheitskopie erhalten: "
        r"(?P<path>[\s\S]+)$",
        r"The previous destination file was retained as a safety backup: "
        r"\g<path>",
    ),
    (
        r"^\[INFO\] Vorherige Zieldatei blieb als Sicherheitskopie erhalten: "
        r"(?P<path>[\s\S]+)$",
        r"[INFO] The previous destination file was retained as a safety "
        r"backup: \g<path>",
    ),
    (
        r"^Sicherer Ziel-Commit nicht ausfuehrbar: (?P<error>[\s\S]*)$",
        r"Safe destination commit could not be performed: \g<error>",
    ),
    (
        r"^Spuranzahl weicht ab: erwartet (?P<expected_v>\d+)V/"
        r"(?P<expected_a>\d+)A/(?P<expected_s>\d+)S, gefunden "
        r"(?P<actual_v>\d+)V/(?P<actual_a>\d+)A/(?P<actual_s>\d+)S$",
        r"Track count differs: expected \g<expected_v>V/\g<expected_a>A/"
        r"\g<expected_s>S, found \g<actual_v>V/\g<actual_a>A/\g<actual_s>S",
    ),
    (
        r"^Dateiende nicht vollstaendig verifiziert: ffmpeg fehlt – "
        r"Dateiende nicht vollstaendig pruefbar$",
        r"The end of the file was not fully verified: ffmpeg is missing – "
        r"the end of the file cannot be fully verified",
    ),
    (
        r"^Dateiende nicht vollstaendig verifiziert: Paket-Vollscan: "
        r"(?P<detail>[\s\S]*)$",
        r"The end of the file was not fully verified: full packet scan: "
        r"\g<detail>",
    ),
    (
        r"^Dateiende nicht vollstaendig verifiziert: Paket-Vollscan nicht "
        r"ausfuehrbar: (?P<error>[\s\S]*)$",
        r"The end of the file was not fully verified: full packet scan could "
        r"not be run: \g<error>",
    ),
    (
        r"^Dateiende nicht vollstaendig verifiziert: (?P<detail>[\s\S]*)$",
        r"The end of the file was not fully verified: \g<detail>",
    ),
    (
        r"^Ausgabe nicht prüfbar: (?P<error>[\s\S]*)$",
        r"The output could not be verified: \g<error>",
    ),
    (
        r"^Ausgabe nicht pruefbar: (?P<error>[\s\S]*)$",
        r"The output could not be verified: \g<error>",
    ),
    (
        r"^Vollscan nicht ausfuehrbar: (?P<error>[\s\S]*)$",
        r"Full scan could not be run: \g<error>",
    ),
    (
        r"^\[FEHLER\] Settings-Restore: (?P<error>[\s\S]*)$",
        r"[ERROR] Settings restore: \g<error>",
    ),
    (
        r"^\[WARN\] Unsicheres Cleanup-Ziel übersprungen: "
        r"(?P<path>[\s\S]+)$",
        r"[WARNING] Unsafe cleanup destination skipped: \g<path>",
    ),
    (
        r"^\[WARN\] Arbeitsverzeichnis blieb erhalten: (?P<path>[\s\S]+)$",
        r"[WARNING] Working directory retained: \g<path>",
    ),
    (
        r"^\[WARN\] Job-Cleanup fehlgeschlagen: (?P<error>[\s\S]*)$",
        r"[WARNING] Job cleanup failed: \g<error>",
    ),
    (
        r"^# TIMEOUT \((?P<seconds>[\d.]+)s\) bei (?P<source>[^\r\n]+) – "
        r"MakeMKV antwortet nicht \(laeuft MakeMKV evtl\. noch und sperrt die "
        r"Engine\?\)\.\n(?P<raw>[\s\S]*)$",
        r"# TIMEOUT (\g<seconds>s) for \g<source> – MakeMKV is not responding "
        r"(is another MakeMKV process still running and locking the engine?)."
        r"\n\g<raw>",
    ),
    (
        r"^\[FEHLER\] (?P<detail>[\s\S]+)$",
        r"[ERROR] \g<detail>",
    ),
    (
        r"^\[WARN\] (?P<detail>[\s\S]+)$",
        r"[WARNING] \g<detail>",
    ),

    # Add-audio transaction.
    (
        r"^(?P<count>\d+) Audiospuren gefunden; Datei ist ohne Spurauswahl "
        r"nicht eindeutig$",
        r"\g<count> audio tracks found; the file is ambiguous without a track "
        r"selection",
    ),
    (
        r"^Audiospur nicht identifizierbar: (?P<error>[\s\S]*)$",
        r"The audio track could not be identified: \g<error>",
    ),
    (
        r"^(?P<file>[^:\r\n]+): Audiospur nicht eindeutig$",
        r"\g<file>: The audio track is ambiguous",
    ),
    (
        r"^(?P<file>[^:\r\n]+): Audiospur-ID ist nicht eindeutig$",
        r"\g<file>: The audio track ID is ambiguous",
    ),
    (
        r"^(?P<file>[^:\r\n]+): keine Audiospur gefunden$",
        r"\g<file>: No audio track was found",
    ),
    (
        r"^(?P<file>[^:\r\n]+): Audiodatei nicht gefunden$",
        r"\g<file>: The audio file was not found",
    ),
    (
        r"^(?P<file>[^:\r\n]+): mkvmerge-Trackdaten sind ungueltig$",
        r"\g<file>: The mkvmerge track data is invalid",
    ),
    (
        r"^(?P<file>[^:\r\n]+): (?P<count>\d+) Audiospuren gefunden; Datei "
        r"ist ohne Spurauswahl nicht eindeutig$",
        r"\g<file>: \g<count> audio tracks found; the file is ambiguous "
        r"without a track selection",
    ),
    (
        r"^Audiodatei (?P<index>\d+) ist ungueltig$",
        r"Audio file \g<index> is invalid",
    ),
    (
        r"^Datei (?P<index>\d+): (?P<error>[\s\S]*)$",
        r"File \g<index>: \g<error>",
    ),
    (
        r"^Audiodateien nicht pruefbar: (?P<error>[\s\S]*)$",
        r"Audio files could not be verified: \g<error>",
    ),
    (
        r"^Ausgabepfad nicht pruefbar: (?P<error>[\s\S]*)$",
        r"The output path could not be verified: \g<error>",
    ),
    (
        r"^No-Clobber-Move: (?P<error>[\s\S]*)$",
        r"No-clobber move: \g<error>",
    ),
    (
        r"^Publikation: (?P<error>[\s\S]*)$",
        r"Publishing: \g<error>",
    ),
    (
        r"^Recovery: (?P<error>[\s\S]*)$",
        r"Recovery: \g<error>",
    ),
    (
        r"^Snapshot nicht entfernbar: (?P<error>[\s\S]*)$",
        r"The snapshot could not be removed: \g<error>",
    ),
    (
        r"^Snapshot-Cleanup: (?P<error>[\s\S]*)$",
        r"Snapshot cleanup: \g<error>",
    ),
    (
        r"^Quellpfad wurde beim Snapshot-Cleanup ausgetauscht; "
        r"(?P<error>[\s\S]*)$",
        r"The source path was replaced during snapshot cleanup; \g<error>",
    ),
    (
        r"^Original nicht zurücklegbar; (?P<error>[\s\S]*)$",
        r"The original file could not be restored; \g<error>",
    ),
    (
        r"^Quelle konnte nicht sicher geclaimt werden: "
        r"(?P<error>[\s\S]*)$",
        r"The source could not be claimed safely: \g<error>",
    ),
    (
        r"^Validierte Ausgabe nicht übernommen: (?P<error>[\s\S]*)$",
        r"The validated output was not published: \g<error>",
    ),
    (
        r"^Vorherige Quelle blieb als Recovery erhalten: "
        r"(?P<detail>[\s\S]*)$",
        r"The previous source was retained as recovery data: \g<detail>",
    ),
    (
        r"^Commit: (?P<error>[\s\S]*)$",
        r"Commit: \g<error>",
    ),
    (
        r"^(?P<error>[\s\S]+); ungeprüfte Ausgabe bewahrt: "
        r"(?P<file>[^\r\n]+)$",
        r"\g<error>; unverified output retained: \g<file>",
    ),
    (
        r"^(?P<error>[\s\S]+); Merge bewahrt: (?P<file>[^\r\n]+)$",
        r"\g<error>; merged output retained: \g<file>",
    ),
    (
        r"^Ausgabe nicht publizierbar: (?P<error>[\s\S]*)$",
        r"The output could not be published: \g<error>",
    ),
    (
        r"^Quell-Snapshot nicht möglich: (?P<error>[\s\S]*)$",
        r"The source snapshot could not be created: \g<error>",
    ),
    (
        r"^Audiospur-Vorbereitung: (?P<error>[\s\S]*)$",
        r"Audio-track preparation: \g<error>",
    ),
    (
        r"^Ausgabeprüfung: (?P<error>[\s\S]*)$",
        r"Output verification: \g<error>",
    ),
    (
        r"^Quell-Snapshot blieb im Arbeitsordner erhalten: "
        r"(?P<detail>[\s\S]*)$",
        r"The source snapshot was retained in the working folder: \g<detail>",
    ),
    (
        r"^Add-Audio-Transaktion: (?P<error>[\s\S]*)$",
        r"Add-audio transaction: \g<error>",
    ),

    # Metadata and post-processing.
    (
        r"^Statistik-Tags nicht speicherbar: (?P<error>[\s\S]*)$",
        r"Statistics tags could not be saved: \g<error>",
    ),
    (
        r"^Metadaten nicht prüfbar: (?P<error>[\s\S]*)$",
        r"Metadata could not be verified: \g<error>",
    ),
    (
        r"^Metadaten-Tags nicht erstellbar: (?P<error>[\s\S]*)$",
        r"Metadata tags could not be created: \g<error>",
    ),
    (
        r"^Temporäre Tag-Datei: (?P<error>[\s\S]*)$",
        r"Temporary tag file: \g<error>",
    ),
    (
        r"^Metadaten nicht speicherbar: (?P<error>[\s\S]*)$",
        r"Metadata could not be saved: \g<error>",
    ),
    (
        r"^Header nicht bereinigbar: (?P<error>[\s\S]*)$",
        r"The header could not be sanitized: \g<error>",
    ),
    (
        r"^Recovery nicht publizierbar: (?P<error>[\s\S]*)$",
        r"Recovery data could not be published: \g<error>",
    ),
    (
        r"^vorherige Quelle bewahrt: (?P<file>[^\r\n]+)$",
        r"previous source retained: \g<file>",
    ),
    (
        r"^validierte Ausgabe separat: (?P<file>[^\r\n]+)$",
        r"validated output retained separately: \g<file>",
    ),
    (
        r"^Sicherung fehlgeschlagen: (?P<error>[\s\S]*)$",
        r"Backup failed: \g<error>",
    ),
    (
        r"^Original nicht beanspruchbar: (?P<error>[\s\S]*)$",
        r"The original could not be claimed: \g<error>",
    ),
    (
        r"^Validierte Ausgabe nicht publizierbar: (?P<error>[\s\S]*)$",
        r"The validated output could not be published: \g<error>",
    ),
    (
        r"^Vorherige Quelle blieb im Arbeitsordner erhalten: "
        r"(?P<detail>[\s\S]*)$",
        r"The previous source was retained in the working folder: \g<detail>",
    ),
    (
        r"^Commit nicht moeglich: (?P<error>[\s\S]*)$",
        r"Commit could not be completed: \g<error>",
    ),
    (
        r"^Metadaten-Transaktion: (?P<error>[\s\S]*)$",
        r"Metadata transaction: \g<error>",
    ),
    (
        r"^Metadaten-Transaktion fehlgeschlagen; verifizierte Staging-Datei "
        r"blieb erhalten: (?P<path>[\s\S]+)$",
        r"Metadata transaction failed; the verified staging file was retained: "
        r"\g<path>",
    ),
    (
        r"^(?P<error>[\s\S]+); verifizierte Staging-Datei blieb erhalten: "
        r"(?P<path>[\s\S]+)$",
        r"\g<error>; the verified staging file was retained: \g<path>",
    ),
    (
        r"^(?P<error>[\s\S]+); Staging-Datei konnte nicht entfernt werden: "
        r"(?P<path>[\s\S]+)$",
        r"\g<error>; the staging file could not be removed: \g<path>",
    ),
    (
        r"^Staging-Kopie fehlgeschlagen: (?P<error>[\s\S]*)$",
        r"Staging copy failed: \g<error>",
    ),
    (
        r"^Staging-Datei nicht synchronisierbar: (?P<error>[\s\S]*)$",
        r"The staging file could not be synchronized: \g<error>",
    ),
    (
        r"^Staging-Datei nicht freigegeben: (?P<error>[\s\S]*)$",
        r"The staging file was not approved: \g<error>",
    ),
    (
        r"^Metadaten: mkvpropedit-Fehler$",
        r"Metadata: mkvpropedit error",
    ),
    (
        r"^Metadaten: (?P<error>[\s\S]*)$",
        r"Metadata: \g<error>",
    ),
    (
        r"^Statistik-Tags: mkvpropedit-Fehler$",
        r"Statistics tags: mkvpropedit error",
    ),
    (
        r"^Statistik-Tags: (?P<error>[\s\S]*)$",
        r"Statistics tags: \g<error>",
    ),
    (
        r"^Header-Bereinigung: mkvpropedit-Fehler$",
        r"Header sanitization: mkvpropedit error",
    ),
    (
        r"^Header-Bereinigung: (?P<error>[\s\S]*)$",
        r"Header sanitization: \g<error>",
    ),
    (
        r"^Titel -> (?P<title>[\s\S]+)$",
        r"Title -> \g<title>",
    ),
    (
        r"^Standard-Audio -> (?P<track>[\s\S]+)$",
        r"Default audio -> \g<track>",
    ),
    (
        r"^Paket-Vollscan: (?P<detail>[\s\S]*)$",
        r"Full packet scan: \g<detail>",
    ),
    (
        r"^Paket-Vollscan nicht ausfuehrbar: (?P<error>[\s\S]*)$",
        r"Full packet scan could not be run: \g<error>",
    ),
    (
        r"^Audio erwartet (?P<expected>\d+), gefunden (?P<actual>\d+)$",
        r"Audio expected \g<expected>, found \g<actual>",
    ),
    (
        r"^Video erwartet (?P<expected>\d+), gefunden (?P<actual>\d+)$",
        r"Video expected \g<expected>, found \g<actual>",
    ),
    (
        r"^Untertitel erwartet (?P<expected>\d+), gefunden "
        r"(?P<actual>\d+)$",
        r"Subtitles expected \g<expected>, found \g<actual>",
    ),
    (
        r"^Spurverlust oder unerwartete Spuraenderung: "
        r"(?P<detail>[\s\S]*)$",
        r"Track loss or unexpected track change: \g<detail>",
    ),
    (
        r"^ffprobe fehlgeschlagen \(Exit (?P<code>-?\d+)\)$",
        r"ffprobe failed (exit \g<code>)",
    ),
    (
        r"^ffprobe abgebrochen: (?P<error>[\s\S]*)$",
        r"ffprobe stopped: \g<error>",
    ),
    (
        r"^Decode-Fehler: (?P<error>[\s\S]*)$",
        r"Decode error: \g<error>",
    ),
    (
        r"^Decode-Test fehlgeschlagen \(Exit (?P<code>-?\d+)\)$",
        r"Decode test failed (exit \g<code>)",
    ),
    (
        r"^Decode-Test abgebrochen: (?P<error>[\s\S]*)$",
        r"Decode test stopped: \g<error>",
    ),
    (
        r"^Verifikation nicht möglich: (?P<error>[\s\S]*)$",
        r"Verification could not be completed: \g<error>",
    ),

    # Transcode and split transactions.
    (
        r"^Staging nicht moeglich: (?P<error>[\s\S]*)$",
        r"Staging is not possible: \g<error>",
    ),
    (
        r"^Original nicht ersetzt: (?P<error>[\s\S]*)$",
        r"The original was not replaced: \g<error>",
    ),
    (
        r"^Vorherige Quelle konnte nicht sicher separat bewahrt werden: "
        r"(?P<error>[\s\S]*)$",
        r"The previous source could not be retained separately and safely: "
        r"\g<error>",
    ),
    (
        r"^Ausgabe nicht lesbar: (?P<error>[\s\S]*)$",
        r"The output is unreadable: \g<error>",
    ),
    (
        r"^(?P<exception>[A-Za-z_][A-Za-z0-9_.]*): "
        r"No-Clobber-Verschiebung nicht verifizierbar$",
        r"\g<exception>: The no-clobber move could not be verified",
    ),
    (
        r"^mkvmerge erzeugte (?P<actual>\d+) statt (?P<expected>\d+) Teilen$",
        r"mkvmerge split output count: \g<actual>; expected \g<expected>",
    ),
    (
        r"^mkvmerge identify Exit (?P<code>-?\d+)$",
        r"mkvmerge identify exit \g<code>",
    ),
    (
        r"^Struktur nicht pruefbar: (?P<error>[\s\S]*)$",
        r"The structure could not be verified: \g<error>",
    ),
    (
        r"^Teildatei fehlt oder ist leer: (?P<file>[^\r\n]+)$",
        r"The partial file is missing or empty: \g<file>",
    ),
    (
        r"^Teildatei ohne EBML-Kopf: (?P<file>[^\r\n]+)$",
        r"Partial file without an EBML header: \g<file>",
    ),
    (
        r"^Teildatei ohne Matroska-Segment: (?P<file>[^\r\n]+)$",
        r"Partial file without a Matroska segment: \g<file>",
    ),
    (
        r"^Teildatei (?P<file>[^:\r\n]+): mkvmerge fuer Strukturpruefung "
        r"fehlt$",
        r"Partial file \g<file>: mkvmerge is missing for structure "
        r"verification",
    ),
    (
        r"^Teildatei (?P<file>[^:\r\n]+): ungueltige "
        r"mkvmerge-Strukturantwort$",
        r"Partial file \g<file>: invalid mkvmerge structure response",
    ),
    (
        r"^Teildatei (?P<file>[^:\r\n]+): Video- oder Audiospur fehlt$",
        r"Partial file \g<file>: a video or audio track is missing",
    ),
    (
        r"^Teildatei (?P<file>[^:\r\n]+): Dateiende nicht vollstaendig "
        r"verifiziert: (?P<detail>[\s\S]*)$",
        r"Partial file \g<file>: the end of the file was not fully verified: "
        r"\g<detail>",
    ),
    (
        r"^Teildatei (?P<file>[^:\r\n]+): Struktur nicht pruefbar: "
        r"(?P<error>[\s\S]*)$",
        r"Partial file \g<file>: the structure could not be verified: "
        r"\g<error>",
    ),
    (
        r"^Teildatei (?P<file>[^:\r\n]+): (?P<error>[\s\S]*)$",
        r"Partial file \g<file>: \g<error>",
    ),
    (
        r"^Teildateien nicht prüfbar: (?P<error>[\s\S]*)$",
        r"Partial files could not be verified: \g<error>",
    ),
    (
        r"^Zieldatei existiert bereits: (?P<file>[^\r\n]+)$",
        r"The destination file already exists: \g<file>",
    ),
    (
        r"^Teildatei wurde waehrend Commit veraendert: "
        r"(?P<file>[^\r\n]+)$",
        r"The partial file changed during commit: \g<file>",
    ),
    (
        r"^Episoden-Zieldatei wurde waehrend Commit ersetzt: "
        r"(?P<file>[^\r\n]+)$",
        r"The episode destination file was replaced during commit: \g<file>",
    ),
    (
        r"^Episoden konnten nicht übernommen werden: (?P<error>[\s\S]+); "
        r"Rollback unvollständig: (?P<rollback>[\s\S]+)$",
        r"Episodes could not be published: \g<error>; rollback incomplete: "
        r"\g<rollback>",
    ),
    (
        r"^Episoden konnten nicht übernommen werden: (?P<error>[\s\S]*)$",
        r"Episodes could not be published: \g<error>",
    ),
    (
        r"^Split-Ergebnis nicht sicher bestaetigbar; Gesamtdatei blieb "
        r"erhalten: (?P<detail>[\s\S]+)$",
        r"The split result could not be confirmed safely; the complete file "
        r"was retained: \g<detail>",
    ),
    (
        r"^(?P<count>\d+) Episoden erstellt; Gesamtdatei blieb als "
        r"Sicherheitskopie erhalten: (?P<file>[^\r\n]+)$",
        r"\g<count> episodes created; the complete file was retained as a "
        r"safety backup: \g<file>",
    ),
    (
        r"^Split-Commit nicht möglich: (?P<error>[\s\S]*)$",
        r"Split commit could not be completed: \g<error>",
    ),

    # Identification and report lines.
    (
        r"^Ordner nicht gefunden: (?P<path>[\s\S]+)$",
        r"Folder not found: \g<path>",
    ),
    (
        r"^Temp-Ordner nicht erstellbar: (?P<error>[\s\S]*)$",
        r"The temporary folder could not be created: \g<error>",
    ),
    (
        r"^Ungueltige Tool-Option: (?P<error>[\s\S]*)$",
        r"Invalid tool option: \g<error>",
    ),
    (
        r"^Tool-Umgebung nicht erstellbar: (?P<error>[\s\S]*)$",
        r"The tool environment could not be created: \g<error>",
    ),
    (
        r"^Zeitueberschreitung nach (?P<seconds>[\d.]+)s\.$",
        r"Timed out after \g<seconds>s.",
    ),
    (
        r"^Kein BDMV-Ordner unter: (?P<path>[\s\S]+)$",
        r"No BDMV folder under: \g<path>",
    ),
    (
        r"^Kein PLAYLIST-Ordner in: (?P<path>[\s\S]+)$",
        r"No PLAYLIST folder in: \g<path>",
    ),
    (
        r"^Keine lesbaren \.mpls in: (?P<path>[\s\S]+)$",
        r"No readable .mpls files in: \g<path>",
    ),
    (
        r"^Disc-Reihenfolge-Diagnose   \((?P<path>[\s\S]+)\)$",
        r"Disc Order Diagnosis   (\g<path>)",
    ),
    (
        r"^Menue-Typ: unbekannt   ·   Playlists gesamt: (?P<count>\d+)$",
        r"Menu type: unknown   ·   Total playlists: \g<count>",
    ),
    (
        r"^Menue-Typ: (?P<type>[\s\S]+)   ·   Playlists gesamt: "
        r"(?P<count>\d+)$",
        r"Menu type: \g<type>   ·   Total playlists: \g<count>",
    ),
    (
        r"^Erkannte Episoden \((?P<count>\d+)\):$",
        r"Detected episodes (\g<count>):",
    ),
    (
        r"^   (?P<method>.{1,40}) —  "
        r"\(nicht verfuegbar/unvollstaendig\)$",
        r"   \g<method> —  (unavailable/incomplete)",
    ),
    (
        r"^KONSENS: ✓ bestaetigt durch (?P<methods>[\s\S]+) -> "
        r"(?P<order>[\s\S]+)$",
        r"CONSENSUS: ✓ confirmed by \g<methods> -> \g<order>",
    ),
    (
        r"^KONSENS: ℹ nicht gegengeprueft(?P<method>[^–]*) – nur eine/keine "
        r"Methode lieferte eine vollstaendige Reihenfolge\.$",
        r"CONSENSUS: ℹ not cross-checked\g<method> – only one or no method "
        r"provided a complete order.",
    ),
    (
        r"^\[Diagnose-Fehler\] (?P<error>[\s\S]*)$",
        r"[Diagnosis Error] \g<error>",
    ),

    # Static-menu report and validation details.
    (
        r"^\[Menü\] Kein BDMV unter (?P<path>[\s\S]+) gefunden\.$",
        r"[Menu] No BDMV folder was found under \g<path>.",
    ),
    (
        r"^   Episode (?P<episode>\d+): (?P<playlist>\d+)\.mpls$",
        r"   Episode \g<episode>: \g<playlist>.mpls",
    ),
    (
        r"^\[Menü\] ✓ Disney/20th-Menü: Hauptfilm ist "
        r"(?P<playlist>\d+)\.mpls \((?P<minutes>\d+) min\)\.$",
        r"[Menu] ✓ Disney/20th menu: the main feature is "
        r"\g<playlist>.mpls (\g<minutes> min).",
    ),
    (
        r"^\[Menü\] BD-J-Java-Menü(?P<studio>[^:]*)\: "
        r"(?P<jars>\d+) JAR\(s\), (?P<classes>\d+) Klassen automatisch "
        r"ausgelesen\.$",
        r"[Menu] BD-J Java menu\g<studio>: \g<jars> JAR(s), "
        r"\g<classes> classes read automatically.",
    ),
    (
        r"^\[Menü\] → Menü nennt eindeutig (?P<count>\d+) Episode\(n\) "
        r"\(Episoden-Auswahlgrafiken ep1_1…ep1_(?P<graphic_count>\d+)\)\.$",
        r"[Menu] → The menu identifies \g<count> episode(s) unambiguously "
        r"(episode-selection graphics ep1_1…ep1_\g<graphic_count>).",
    ),
    (
        r"^\[Menü\] → Menü nennt eindeutig (?P<count>\d+) Episode\(n\) "
        r"\((?P<source>[\s\S]+)\)\.$",
        r"[Menu] → The menu identifies \g<count> episode(s) unambiguously "
        r"(\g<source>).",
    ),
    (
        r"^\[Menü\] → Episode-Buttons dynamisch generiert \(nur "
        r"(?P<buttons>[\s\S]+) explizit\) – keine verlässliche Folgenzahl "
        r"ableitbar\.$",
        r"[Menu] → Episode buttons were generated dynamically (only these are "
        r"explicit: \g<buttons>) – no reliable episode count can be derived.",
    ),
    (
        r"^\[Menü\] → Menü referenziert die Episoden-Playlists direkt: "
        r"(?P<playlists>[\s\S]+)\.$",
        r"[Menu] → The menu directly references the episode playlists: "
        r"\g<playlists>.",
    ),
    (
        r"^\[Menü\] Analyse-Fehler: (?P<error>[\s\S]*)$",
        r"[Menu] Analysis error: \g<error>",
    ),
    (
        r"^kein BDMV unter (?P<path>[\s\S]+)$",
        r"No BDMV folder under \g<path>",
    ),
    (
        r"^vollständig abgedeckt: (?P<covered>[\s\S]+) \(beste: "
        r"(?P<best>[\s\S]+)\)$",
        r"fully covered: \g<covered> (best: \g<best>)",
    ),
    (
        r"^fehlend: (?P<playlists>[\s\S]+)$",
        r"missing: \g<playlists>",
    ),
    (
        r"^alle im Episodenfenster \((?P<range>[\d-]+) min\)$",
        r"all within the episode window (\g<range> min)",
    ),
    (
        r"^außerhalb: (?P<playlists>[\s\S]+)$",
        r"outside the range: \g<playlists>",
    ),
    (
        r"^doppelt: (?P<playlists>[\s\S]+)$",
        r"duplicates: \g<playlists>",
    ),
    (
        r"^Episodennummern nicht lückenlos: (?P<episodes>[\s\S]+)$",
        r"Episode numbers are not contiguous: \g<episodes>",
    ),
    (
        r"^(?P<count>\d+) Eintrag/Einträge FPL_MainFeature$",
        r"FPL_MainFeature entries: \g<count>",
    ),
    (
        r"^Narrative-Fassung weicht (?P<seconds>[\d.]+)s vom Hauptfilm ab\.$",
        r"The narrative version differs from the main feature by "
        r"\g<seconds>s.",
    ),
    (
        r"^libVLC-Ladefehler: (?P<error>[\s\S]*)$",
        r"libVLC loading error: \g<error>",
    ),
    (
        r"^Helferfehler: (?P<error>[\s\S]*)$",
        r"Helper error: \g<error>",
    ),
    (
        r"^Menuehelfer konnte nicht starten: (?P<error>[\s\S]*)$",
        r"The menu helper could not start: \g<error>",
    ),

    # MakeMKV Java configuration.
    (
        r"^app_Java bereits gesetzt: (?P<path>[\s\S]+)$",
        r"app_Java is already set: \g<path>",
    ),
    (
        r"^Java-Pfad existiert nicht: (?P<path>[\s\S]+)$",
        r"The Java path does not exist: \g<path>",
    ),
    (
        r"^Atomarer Settings-Write fehlgeschlagen: (?P<error>[\s\S]*)$",
        r"Atomic settings write failed: \g<error>",
    ),
    (
        r"^app_Java gesetzt auf:\n(?P<path>[\s\S]+)$",
        r"app_Java set to:\n\g<path>",
    ),
    (
        r"^Fehler: (?P<error>[\s\S]*)$",
        r"Error: \g<error>",
    ),

    # Manifest and cache validation. Schema identifiers remain canonical.
    (
        r"^boxset: '(?P<field>[^']+)' muss eine Zahl sein$",
        r"boxset: '\g<field>' must be a number",
    ),
    (
        r"^boxset: 'ordering_source' muss eines von (?P<choices>[\s\S]+) "
        r"sein$",
        r"boxset: 'ordering_source' must be one of \g<choices>",
    ),
    (
        r"^boxset discs\[(?P<index>\d+)\]: kein Mapping/Objekt$",
        r"boxset discs[\g<index>]: not a mapping/object",
    ),
    (
        r"^boxset discs\[(?P<index>\d+)\]: 'id' fehlt$",
        r"boxset discs[\g<index>]: 'id' is missing",
    ),
    (
        r"^boxset discs\[(?P<index>\d+)\]: 'disc_index' muss >= 1 sein$",
        r"boxset discs[\g<index>]: 'disc_index' must be >= 1",
    ),
    (
        r"^boxset discs\[(?P<index>\d+)\]: 'disc_index' "
        r"(?P<disc>\d+) doppelt$",
        r"boxset discs[\g<index>]: duplicate 'disc_index' \g<disc>",
    ),
    (
        r"^boxset discs\[(?P<index>\d+)\]: 'season' muss >= 0 sein$",
        r"boxset discs[\g<index>]: 'season' must be >= 0",
    ),
    (
        r"^boxset discs\[(?P<index>\d+)\]: 'episode_offset' oder 'episodes' "
        r"nötig$",
        r"boxset discs[\g<index>]: 'episode_offset' or 'episodes' is required",
    ),
    (
        r"^boxset discs\[(?P<index>\d+)\]: 'episode_offset' muss >= 1 sein$",
        r"boxset discs[\g<index>]: 'episode_offset' must be >= 1",
    ),
    (
        r"^boxset discs\[(?P<index>\d+)\]: 'episodes' muss eine Liste "
        r"positiver Zahlen sein$",
        r"boxset discs[\g<index>]: 'episodes' must be a list of positive "
        r"numbers",
    ),
    (
        r"^boxset discs\[(?P<index>\d+)\]: 'episodes' enthält Duplikate$",
        r"boxset discs[\g<index>]: 'episodes' contains duplicates",
    ),
    (
        r"^boxset: (?P<path>[\s\S]+) nicht lesbar: (?P<error>[\s\S]*)$",
        r"boxset: \g<path> could not be read: \g<error>",
    ),
    (
        r"^boxset: nicht serialisierbar: (?P<error>[\s\S]*)$",
        r"boxset: not serializable: \g<error>",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: kein Mapping/Objekt$",
        r"manifest episodes[\g<index>]: not a mapping/object",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: Feld '(?P<field>[^']+)' "
        r"fehlt \(Tag-eins-Schema, Contract §3\)$",
        r"manifest episodes[\g<index>]: field '\g<field>' is missing "
        r"(day-one schema, Contract §3)",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: 'source_file' muss null "
        r"\(vor bridge\) oder Dateiname sein$",
        r"manifest episodes[\g<index>]: 'source_file' must be null (before "
        r"bridge) or a file name",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: 'playlist' muss auf \.mpls "
        r"enden$",
        r"manifest episodes[\g<index>]: 'playlist' must end in .mpls",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: 'segment_map' muss "
        r"kommagetrennte Clip-Nummern enthalten \(INV-7\)$",
        r"manifest episodes[\g<index>]: 'segment_map' must contain "
        r"comma-separated clip numbers (INV-7)",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: '(?P<field>[^']+)' muss >= 0 "
        r"sein$",
        r"manifest episodes[\g<index>]: '\g<field>' must be >= 0",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: 'hypothesis' muss null oder "
        r"\{season, episode\} sein$",
        r"manifest episodes[\g<index>]: 'hypothesis' must be null or "
        r"{season, episode}",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: 'confidence' muss null oder "
        r"0\.\.1 sein$",
        r"manifest episodes[\g<index>]: 'confidence' must be null or 0..1",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: 'sources_agree' muss eine "
        r"Liste sein$",
        r"manifest episodes[\g<index>]: 'sources_agree' must be a list",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: unbekannter status "
        r"'(?P<status>[^']*)'$",
        r"manifest episodes[\g<index>]: unknown status '\g<status>'",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: status=flagged verlangt "
        r"flag_reason aus Contract §1$",
        r"manifest episodes[\g<index>]: status=flagged requires flag_reason "
        r"under Contract §1",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: status=rejected verlangt "
        r"reject_reason aus Contract §1$",
        r"manifest episodes[\g<index>]: status=rejected requires reject_reason "
        r"under Contract §1",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: flag_reason gesetzt, aber "
        r"status != flagged$",
        r"manifest episodes[\g<index>]: flag_reason is set, but "
        r"status != flagged",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: reject_reason gesetzt, aber "
        r"status != rejected$",
        r"manifest episodes[\g<index>]: reject_reason is set, but "
        r"status != rejected",
    ),
    (
        r"^manifest episodes\[(?P<index>\d+)\]: status=confirmed verlangt "
        r"hypothesis \+ confidence$",
        r"manifest episodes[\g<index>]: status=confirmed requires hypothesis "
        r"+ confidence",
    ),
    (
        r"^manifest: '(?P<field>[^']+)' muss bool sein "
        r"\(Cross-Disc-Naht\)$",
        r"manifest: '\g<field>' must be bool (cross-disc seam)",
    ),
    (
        r"^manifest: (?P<path>[\s\S]+) nicht lesbar: (?P<error>[\s\S]*)$",
        r"manifest: \g<path> could not be read: \g<error>",
    ),
    (
        r"^manifest: nicht serialisierbar: (?P<error>[\s\S]*)$",
        r"manifest: not serializable: \g<error>",
    ),
    (
        r"^cache: cache_key\.(?P<field>[A-Za-z0-9_]+) fehlt$",
        r"cache: cache_key.\g<field> is missing",
    ),
    (
        r"^cache: cache_key\.ordering_source muss eines von "
        r"(?P<choices>[\s\S]+) sein$",
        r"cache: cache_key.ordering_source must be one of \g<choices>",
    ),
    (
        r"^cache mapping\['(?P<playlist>[^']+)'\]: Schlüssel muss auf \.mpls "
        r"enden$",
        r"cache mapping['\g<playlist>']: the key must end in .mpls",
    ),
    (
        r"^cache mapping\['(?P<playlist>[^']+)'\]: 'type' muss "
        r"episode\|play_all sein$",
        r"cache mapping['\g<playlist>']: 'type' must be episode|play_all",
    ),
    (
        r"^cache mapping\['(?P<playlist>[^']+)'\]: type=episode verlangt "
        r"'episode' >= 1$",
        r"cache mapping['\g<playlist>']: type=episode requires 'episode' >= 1",
    ),
    (
        r"^INV-5: verification_method '(?P<method>[^']+)' ist nicht "
        r"Content-ID-verifiziert – Cache-Schreiben verweigert$",
        r"INV-5: verification_method '\g<method>' is not content-ID verified – "
        r"cache write refused",
    ),
    (
        r"^settings: (?P<path>[\s\S]+) nicht lesbar: (?P<error>[\s\S]*)$",
        r"settings: \g<path> could not be read: \g<error>",
    ),
    (
        r"^settings: content_id_threshold muss in \(0, 1\] liegen – Default "
        r"(?P<default>[\d.]+)$",
        r"settings: content_id_threshold must be in (0, 1] – default "
        r"\g<default>",
    ),
    (
        r"^settings: pal_tolerance muss in \(0, 0\.2\] liegen – Default "
        r"(?P<default>[\d.]+)$",
        r"settings: pal_tolerance must be in (0, 0.2] – default \g<default>",
    ),

    # Identify diagnostics.
    (
        r"^Kandidaten enthalten doppelte Playlist (?P<playlist>[\s\S]+)\.$",
        r"Candidates contain duplicate playlist \g<playlist>.",
    ),
    (
        r"^Kandidat (?P<index>\d+) ist ungültig\.$",
        r"Candidate \g<index> is invalid.",
    ),
    (
        r"^Fehlbestand: (?P<found>\d+) gefunden, (?P<expected>\d+) erwartet – "
        r"mögliche versteckte/Arc-Episode, Kapitel-Split prüfen "
        r"\(Brief §7\.3/§7\.4\)\.$",
        r"Missing candidates: \g<found> found, \g<expected> expected – check "
        r"for a hidden/arc episode or chapter split (Brief §7.3/§7.4).",
    ),
    (
        r"^Mehr Kandidaten \((?P<found>\d+)\) als erwartet "
        r"\((?P<expected>\d+)\) – Struktur und Constraint widersprechen "
        r"sich\.$",
        r"More candidates (\g<found>) than expected (\g<expected>) – the "
        r"structure and constraint conflict.",
    ),
    (
        r"^Anker für (?P<playlist>[\s\S]+) ignoriert "
        r"\(kein Episoden-Kandidat\)\.$",
        r"Anchor for \g<playlist> ignored (not an episode candidate).",
    ),
    (
        r"^Anker (?P<playlist>[\s\S]+) ist ungültig\.$",
        r"Anchor \g<playlist> is invalid.",
    ),
    (
        r"^Anker (?P<playlist>[\s\S]+) meldet Staffel (?P<actual>[\s\S]+), "
        r"erwartet (?P<expected>[\s\S]+)\.$",
        r"Anchor \g<playlist> reports season \g<actual>; expected "
        r"\g<expected>.",
    ),
    (
        r"^Anker (?P<playlist>[\s\S]+) meldet Episode (?P<episode>[\s\S]+) "
        r"außerhalb des erwarteten Fensters (?P<window>[\s\S]+)\.$",
        r"Anchor \g<playlist> reports episode \g<episode> outside the expected "
        r"window \g<window>.",
    ),
    (
        r"^Anker (?P<first>[\s\S]+) und (?P<second>[\s\S]+) melden dieselbe "
        r"Episode S(?P<season>\d+)E(?P<episode>\d+)\.$",
        r"Anchors \g<first> and \g<second> report the same episode "
        r"S\g<season>E\g<episode>.",
    ),
    (
        r"^(?P<playlist>[^:\r\n]+): Laufzeit (?P<actual>[\d.]+) s passt "
        r"nicht zu erwarteten (?P<expected>[\d.]+) s "
        r"\(±(?P<tolerance>\d+) %\)\.$",
        r"\g<playlist>: runtime \g<actual> s does not match the expected "
        r"\g<expected> s (±\g<tolerance> %).",
    ),
    (
        r"^(?P<playlist>[^:\r\n]+): Segment-Map mehrdeutig – kein sicherer "
        r"MKV-Join \(INV-2\)\.$",
        r"\g<playlist>: segment map is ambiguous – no safe MKV join (INV-2).",
    ),
    (
        r"^(?P<playlist>[^:\r\n]+): keine MKV über die Segment-Map joinbar "
        r"\(INV-2\)\.$",
        r"\g<playlist>: no MKV can be joined through the segment map (INV-2).",
    ),
    (
        r"^identify-Artefakte: (?P<error>[\s\S]*)$",
        r"Identification artifacts: \g<error>",
    ),

    # Optional integrations, order hints, and VLC fallback.
    (
        r"^Jellyfin benachrichtigt \(HTTP (?P<status>\d+)\)$",
        r"Jellyfin notified (HTTP \g<status>)",
    ),
    (
        r"^Jellyfin-Redirect blockiert \(HTTP (?P<status>\d+)\)$",
        r"Jellyfin redirect blocked (HTTP \g<status>)",
    ),
    (
        r"^Jellyfin antwortete HTTP (?P<status>\d+)$",
        r"Jellyfin returned HTTP \g<status>",
    ),
    (
        r"^(?P<count>\d+) Untertitel geladen$",
        r"\g<count> subtitles downloaded",
    ),
    (
        r"^Film nicht gefunden: '(?P<title>[\s\S]*)'$",
        r"Movie not found: '\g<title>'",
    ),
    (
        r"^Serie nicht gefunden: '(?P<title>[\s\S]*)'$",
        r"Series not found: '\g<title>'",
    ),
    (
        r"^Identische Body-Segmente bei: (?P<playlists>[\s\S]+) → "
        r"Reihenfolge dort nicht eindeutig \(Branching\)\.$",
        r"Identical body segments in: \g<playlists> → the order is ambiguous "
        r"there (branching).",
    ),
    (
        r"^Aufgelöste Episoden \((?P<resolved>\d+)\) < erwartet "
        r"\((?P<expected>\d+)\) → evtl\. Kapitel-Split nötig "
        r"\(Doppelfolgen pro Playlist\)\.$",
        r"Resolved episodes (\g<resolved>) < expected (\g<expected>) → a "
        r"chapter split may be required (multiple episodes per playlist).",
    ),
    (
        r"^\[VLC\] Notfall-Rip: (?P<source>[\s\S]+) -> "
        r"(?P<destination>[\s\S]+)$",
        r"[VLC] Emergency rip: \g<source> -> \g<destination>",
    ),
    (
        r"^VLC fehlgeschlagen \(Exit (?P<code>-?\d+)\)\. Arbeitsdatei: "
        r"(?P<path>[\s\S]+)$",
        r"VLC failed (exit \g<code>). Working file: \g<path>",
    ),
    (
        r"^VLC fehlgeschlagen \(Exit (?P<code>-?\d+)\)\."
        r"(?P<suffix>[\s\S]*)$",
        r"VLC failed (exit \g<code>).\g<suffix>",
    ),
    (
        r"^VLC-Ausgabe ist nicht vollstaendig verifiziert: "
        r"(?P<error>[\s\S]*?)\. Arbeitsdatei: (?P<path>[\s\S]+)$",
        r"The VLC output was not fully verified: \g<error>. Working file: "
        r"\g<path>",
    ),
    (
        r"^VLC-Ausgabe ist nicht vollstaendig verifiziert: "
        r"(?P<error>[\s\S]*?)\.(?P<suffix>[\s\S]*)$",
        r"The VLC output was not fully verified: \g<error>.\g<suffix>",
    ),
    (
        r"^Ziel ist waehrend des Rips erschienen; es wurde nicht "
        r"ueberschrieben\. Gepruefte Ausgabe: (?P<path>[\s\S]+)$",
        r"The destination appeared during the rip and was not overwritten. "
        r"Verified output: \g<path>",
    ),
    (
        r"^Ziel ist waehrend des Rips erschienen; es wurde nicht "
        r"ueberschrieben\.(?P<suffix>[\s\S]*)$",
        r"The destination appeared during the rip and was not overwritten."
        r"\g<suffix>",
    ),
    (
        r"^(?P<error>[\s\S]+)\. Arbeitsdatei: (?P<path>[\s\S]+)$",
        r"\g<error>. Working file: \g<path>",
    ),
    (
        r"^ Arbeitsdatei: (?P<path>[\s\S]+)$",
        r" Working file: \g<path>",
    ),
    (
        r"^ Gepruefte Ausgabe: (?P<path>[\s\S]+)$",
        r" Verified output: \g<path>",
    ),
    (
        r"^VLC-Thread konnte nicht starten: (?P<error>[\s\S]*)$",
        r"VLC thread could not start: \g<error>",
    ),
    (
        r"^curl Fehler: (?P<error>[\s\S]*)$",
        r"curl error: \g<error>",
    ),
    (
        r"^Pull-Request: (?P<error>[\s\S]*)$",
        r"Pull request: \g<error>",
    ),
)
