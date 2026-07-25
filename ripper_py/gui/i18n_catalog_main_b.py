"""Reviewed US-English UI copy for the latter half of ``main_window.py``.

Only complete, user-visible application text is translated here.  Values
captured from discs, paths, file names, metadata, and external tools remain
unchanged.  Dynamic translations use fully anchored regular expressions so
unreviewed text safely falls back to the German source.
"""

from __future__ import annotations


EXACT_TRANSLATIONS: dict[str, str] = {
    # Episode filtering, plausibility, and AniList.
    "⚠ Folgenzahl: ": "⚠ Episode count: ",
    "✓ Folgenzahl: ": "✓ Episode count: ",
    "✓ Plausibilität: Laufzeiten passen zur TMDB-Reihenfolge.":
        "✓ Plausibility: runtimes match the TMDB order.",
    "⚠ Plausibilität: Laufzeiten weichen ab – Reihenfolge im Disc-Menü prüfen "
    "(VLC-Menü → „Quelle prüfen“).":
        "⚠ Plausibility: runtimes differ—check the order in the disc menu "
        "(VLC menu → “Check Source”).",
    "Kein Disc-Name": "No disc name",
    "Erst eine Disc scannen.": "Scan a disc first.",
    "Bitte erst den Anime-Namen eingeben.": "Enter the anime title first.",
    "Suche auf AniList…": "Searching AniList…",
    "Kein Ergebnis auf AniList.": "No results on AniList.",
    "[AniList] Kein Treffer – bitte Name prüfen und 'AniList' nutzen.":
        "[AniList] No match—check the title and use “AniList”.",
    "Anime auswählen": "Select Anime",
    "Welcher Anime ist gemeint?": "Which anime do you mean?",
    "[AniList] Alte Auswahl verworfen – Disc, Modus oder Suchanfrage hat sich "
    "geändert.":
        "[AniList] Previous selection discarded—the disc, mode, or search "
        "query changed.",
    "AniList-Auswahl veraltet": "AniList Selection Out of Date",
    "  •  lade Episodentitel…": "  •  loading episode titles…",
    "[AniList] Keine MAL-ID → Episodentitel nicht verfügbar":
        "[AniList] No MAL ID → episode titles unavailable",
    "[Anime] Details via TMDB ergänzt (Genre, Beschreibung, Studio, Sprecher, "
    "Bewertung, Poster) – Reihenfolge/Episodentitel bleiben AniList/MAL.":
        "[Anime] Added details from TMDB (genre, description, studio, cast, "
        "rating, poster)—order and episode titles remain from AniList/MAL.",
    "⚠ Keine Episodentitel auf MAL gefunden":
        "⚠ No episode titles found on MAL",

    # Source binding and rip preparation.
    "Quelle": "Source",
    "[Quelle] Quelle fehlt oder hat sich seit dem Scan geändert; Start "
    "abgebrochen.":
        "[Source] The source is missing or changed after the scan; start "
        "canceled.",
    "Die Quelle fehlt oder hat sich seit dem Scan geändert. Bitte erneut "
    "scannen.":
        "The source is missing or changed after the scan. Scan it again.",
    "Kein Filmname / Serienname eingegeben!":
        "No movie or series title was entered.",
    "Kein Ausgabe-Ordner gewählt!": "No output folder selected.",
    "Kein Titel ausgewählt!": "No title selected.",
    "Rip bestätigen": "Confirm Rip",
    "Warteschlange": "Queue",
    "Konnte den Job nicht erstellen: ": "Could not create the job: ",
    "Rip-Quelle": "Rip Source",
    "Ausgabeziel": "Output Destination",
    "Das Ausgabeziel konnte nicht sicher geprueft werden.":
        "The output destination could not be verified safely.",
    "Datei existiert": "File Already Exists",
    "Wenig Speicherplatz": "Low Disk Space",
    "Die vorhandene Datei konnte nicht sicher zum Ueberschreiben gebunden "
    "werden.":
        "The existing file could not be bound safely for overwrite.",
    "Vorbereitung...": "Preparing…",
    "Name und Ausgabe-Ordner werden benötigt.":
        "A title and output folder are required.",
    "Kein Titel ausgewählt.": "No title selected.",
    "Auto-Rip ist für Serien/Anime gedacht (mehrere Episoden nacheinander).":
        "Auto-Rip is intended for series and anime (multiple episodes in "
        "sequence).",
    "Keine Titel vorhanden – bitte erst scannen.":
        "No titles are available—scan first.",
    "Das bdpl-Tool holt gerade noch die Episodenreihenfolge.\n"
    "Bitte 2-3 Sekunden warten und erneut auf Auto klicken.":
        "The bdpl tool is still retrieving the episode order.\n"
        "Wait 2–3 seconds, then click Auto again.",
    "Die DiscDB-Abfrage (Community-Reihenfolge) läuft gerade noch.\n"
    "Bitte 2-3 Sekunden warten und erneut auf Auto klicken.":
        "The DiscDB lookup (community order) is still running.\n"
        "Wait 2–3 seconds, then click Auto again.",
    "Reihenfolge unsicher": "Order Uncertain",
    "Die Episoden-Reihenfolge dieser Disc ist UNSICHER (die Methoden "
    "widersprechen sich oder es gibt keine disc-eigenen Signale).\n\n"
    "Trotzdem alle Episoden automatisch rippen?\n\n"
    "Empfehlung: Erst die erste Folge per 🖼 Vorschau prüfen (Details stehen im "
    "Protokoll).":
        "The episode order on this disc is UNCERTAIN (the methods conflict or "
        "there are no disc-specific signals).\n\n"
        "Rip all episodes automatically anyway?\n\n"
        "Recommendation: check the first episode with 🖼 Preview first "
        "(details are in the log).",
    "Auto-Rip starten": "Start Auto-Rip",
    " (vorhandene werden übersprungen)":
        " (existing files will be skipped)",
    "Disc fertig": "Disc Complete",
    "Bitte nächste Disc einlegen": "Insert the next disc",
    "ffmpeg ist für den Paket-Vollscan vor dem sicheren MKV-Commit "
    "erforderlich. Bitte den ffmpeg-Pfad in den Einstellungen setzen.":
        "ffmpeg is required for the full packet scan before the safe MKV "
        "commit. Set the ffmpeg path in Settings.",
    "Rip-Start konnte nicht vorbereitet werden.":
        "The rip could not be prepared.",
    "Ein vorheriger Auftrag wird noch sauber beendet. Bitte danach erneut "
    "starten.":
        "A previous job is still finishing. Try again when it completes.",
    "[STOP] Scan wird abgebrochen…": "[STOP] Canceling scan…",
    "Abbruch wird durchgeführt": "Canceling",
    "Keine neuen Disc-Daten werden übernommen. Ein Windows-Vorgang darf noch "
    "sauber zurückkehren.":
        "No new disc data will be accepted. A Windows operation may still "
        "finish safely.",
    "[STOP] ISO-Analyse wird sicher beendet – es werden keine neuen "
    "Reihenfolge-Belege übernommen.":
        "[STOP] Ending ISO analysis safely—no new order evidence will be "
        "accepted.",
    "[STOP] Komplett gestoppt – es startet kein weiterer Rip.":
        "[STOP] Fully stopped—no additional rip will start.",

    # Extras and specials.
    "Es läuft bereits ein Rip. Bitte warten.":
        "A rip is already running. Please wait.",
    "Kein Serien-/Filmname eingegeben!":
        "No series or movie title was entered.",
    "Kein Titel ausgewählt! Bitte oben einen Titel wählen (ggf. 'Alle Titel "
    "anzeigen' für Bonusmaterial).":
        "No title selected. Select a title above (use “Show All Titles” for "
        "bonus content if needed).",
    "Extra-Quelle": "Extras Source",
    "Vorbereitung (Extra)...": "Preparing extra…",
    "Extra-Name": "Extra Name",
    "Name des Extras (z.B. 'Behind the Scenes', 'Deleted Scenes'):":
        "Name of the extra (for example, “Behind the Scenes” or “Deleted "
        "Scenes”):",
    "Extra rippen": "Rip Extra",
    "Es läuft gerade ein Rip – bitte warten.":
        "A rip is currently running—please wait.",
    "Specials": "Specials",
    "Keine Extras erkannt. Extras werden beim Scan anhand der TMDB/AniList-"
    "Laufzeit aussortiert (oder über „Alle Titel anzeigen“ siehst du alles).":
        "No extras were detected. Extras are filtered during the scan using "
        "the TMDB/AniList runtime (or use “Show All Titles” to see everything).",
    "Extras als Specials rippen": "Rip Extras as Specials",
    "[Specials] Alle Extras als Specials gerippt.":
        "[Specials] All extras were ripped as specials.",
    "Specials fertig": "Specials Complete",
    "Specials-Quelle": "Specials Source",

    # Disc information and content identification.
    "Disc-Info": "Disc Information",
    "Kein Titel gewählt – bitte erst scannen.":
        "No title selected—scan first.",
    "Titel nicht gefunden.": "Title not found.",
    "Disc-Info / Qualität": "Disc Information / Quality",
    "Schließen": "Close",
    "Whisper-Episodenerkennung": "Whisper Episode Identification",
    "Dafür wird das KOSTENLOSE Tool „mkv-match.exe“ benötigt – es hat Whisper "
    "schon eingebaut, keine Installation nötig.\n\n"
    "So geht's einmalig:\n"
    "1.  mkv-match.exe aus den GitHub-Releases von „Jsakkos/mkv-episode-"
    "matcher“ herunterladen.\n"
    "2.  Auf den Desktop legen (oder in den Ultra-Ordner).\n"
    "3.  Hier erneut klicken.\n\n"
    "Es öffnet eine Weboberfläche – dort einmal ein (gratis) OpenSubtitles-"
    "Konto und deinen TMDb-Key eintragen, dann den Ausgabe-Ordner mit den "
    "gerippten Folgen scannen. Es erkennt die Episoden am Dialog und schlägt "
    "die Umbenennung vor (mit Vorschau, bevor etwas geändert wird).":
        "This requires the FREE “mkv-match.exe” tool. Whisper is built in, so "
        "no installation is needed.\n\n"
        "One-time setup:\n"
        "1.  Download mkv-match.exe from the GitHub releases for "
        "“Jsakkos/mkv-episode-matcher”.\n"
        "2.  Place it on the Desktop (or in the Ultra folder).\n"
        "3.  Click here again.\n\n"
        "A web interface will open. Enter a free OpenSubtitles account and "
        "your TMDb key once, then scan the output folder containing the ripped "
        "episodes. It identifies episodes from their dialogue and proposes "
        "renaming them (with a preview before anything changes).",
    "[Whisper] mkv-match gestartet – Weboberfläche öffnet sich im Browser "
    "(http://localhost:8001).":
        "[Whisper] mkv-match started—the web interface is opening in your "
        "browser (http://localhost:8001).",
    "Es läuft bereits eine Inhaltsprüfung. Bitte warten, bis sie fertig ist.":
        "A content check is already running. Wait for it to finish.",
    "Dafür wird ein KOSTENLOSER Google-Gemini-Key gebraucht.\n\n"
    "Den bekommst du in 1 Minute im Google AI Studio (aistudio.google.com, "
    "Schaltfläche 'Get API key'). Danach den Key in den Einstellungen unter "
    "'Inhaltsprüfung' eintragen.\n\n"
    "(Eine Schritt-für-Schritt-Anleitung liegt als tvidentify_setup.md im "
    "Projektordner.)\n\n"
    "Soll ich die Einstellungen jetzt öffnen?":
        "This requires a FREE Google Gemini key.\n\n"
        "You can get one in about a minute from Google AI Studio "
        "(aistudio.google.com, “Get API key”). Then enter the key under "
        "Content Verification in Settings.\n\n"
        "(A step-by-step guide is available as tvidentify_setup.md in the "
        "project folder.)\n\n"
        "Open Settings now?",
    "Ordner mit den gerippten Folgen wählen":
        "Select the Folder Containing the Ripped Episodes",
    "Serienname": "Series Title",
    "Inhaltsprüfung": "Content Verification",
    "Inhaltsprüfung (Gemini)": "Content Verification (Gemini)",
    "Inhaltsprüfung – Ergebnisse": "Content Verification – Results",
    "Name der Serie (für die Erkennung):":
        "Series title (for identification):",
    "Ohne Serienname geht es nicht.": "A series title is required.",
    "[Inhalt] Analyse nicht gestartet: Die Disc-Dateien sind nicht mehr "
    "unverändert gebunden.":
        "[Content] Analysis not started: the disc files are no longer bound "
        "unchanged.",
    "[Inhalt] Ergebnis verworfen: Die Disc-Dateien haben sich seit dem Start "
    "geändert.":
        "[Content] Result discarded: the disc files changed after the check "
        "started.",
    "Disc-Dateien vor Analyse verändert":
        "Disc files changed before analysis",
    "Disc-Dateien während Analyse verändert":
        "Disc files changed during analysis",

    # Content-order checks and result dialogs.
    "Unbekannter Fehler.": "Unknown error.",
    "Es konnte nichts erkannt werden.\n\n":
        "Nothing could be identified.\n\n",
    "\n\nTipp: ffmpeg, Tesseract-OCR und MKVToolNix müssen installiert sein "
    "und 'pip install tvidentify' im selben Python gelaufen sein. Details in "
    "tvidentify_setup.md.":
        "\n\nTip: ffmpeg, Tesseract OCR, and MKVToolNix must be installed, and "
        "“pip install tvidentify” must have been run with the same Python. See "
        "tvidentify_setup.md for details.",
    " Die Dritttool-Konfidenz ist nicht kalibriert.":
        " The third-party tool's confidence is not calibrated.",
    " Deshalb wird nichts gesperrt, gespeichert oder angelernt.":
        " Nothing will be locked, saved, or learned from it.",
    "Nichts ausgewählt.": "Nothing selected.",
    "Umbenennen": "Rename",
    "Duplikat von ": "Duplicate of ",
    "nicht erkannt": "not identified",
    "   (Name passt bereits)": "   (name already matches)",
    "Nichts zum Umbenennen (alle Namen passen bzw. nichts erkannt).":
        "Nothing to rename (all names already match or nothing was identified).",
    "[Inhalt] Reihenfolge bereits geklärt – Gemini-Prüfung übersprungen.":
        "[Content] Order already resolved—skipping the Gemini check.",
    "[Inhalt] Vollprüfung nicht möglich: Die aktuelle Disc-Dateikette ist "
    "unvollständig.":
        "[Content] Full verification is unavailable because the current disc "
        "file chain is incomplete.",
    "[Inhalt] Vollprüfung nicht möglich: Die Datei-Identitäten konnten nicht "
    "sicher gebunden werden.":
        "[Content] Full verification is unavailable because the file "
        "identities could not be bound safely.",
    "[Inhalt] Prüfe alle Folgen als vollständige Inhalts-Bijektion – keine "
    "Ein-Anker-Abkürzung.":
        "[Content] Checking every episode as a complete one-to-one content "
        "mapping—no single-anchor shortcut.",
    "[Untertitel] Vollzuordnung nicht verfügbar (ffprobe/Dateikette fehlt).":
        "[Subtitles] Full mapping is unavailable (ffprobe or file chain is "
        "missing).",
    "Untertitel-Vollzuordnung läuft…": "Full subtitle mapping is running…",
    "[Untertitel] Vergleiche alle Disc-Dateien mit allen Episodenreferenzen "
    "(vollständige Matrix)…":
        "[Subtitles] Comparing every disc file with every episode reference "
        "(complete matrix)…",
    "[Untertitel] Ergebnis verworfen: Die Disc-Dateien haben sich seit dem "
    "Start geändert.":
        "[Subtitles] Result discarded because the disc files changed after "
        "the check started.",
    "[Untertitel] Vollständige Timing-Bijektion: ":
        "[Subtitles] Complete one-to-one timing mapping: ",
    "Untertitel-Timing-Vollzuordnung": "Full Subtitle Timing Mapping",

    # Disc menu and preview-chain checks.
    "Disc-Menü auslesen": "Read Disc Menu",
    "Keine sicher gebundene Blu-ray-Struktur mit Menü-Dateien verfügbar. Disc, "
    "ISO oder BDMV-Ordner bitte erneut scannen.":
        "No safely bound Blu-ray structure with menu files is available. "
        "Scan the disc, ISO, or BDMV folder again.",
    "[Menü] Lese Disc-Menü automatisch aus (BDMV\\JAR)…":
        "[Menu] Reading disc menu automatically (BDMV\\JAR)…",
    "Vorschau-Kette": "Preview Chain",
    "Es läuft bereits eine Inhalts-/Ketten-Prüfung. Bitte warten, bis sie "
    "fertig ist.":
        "A content or chain check is already running. Wait for it to finish.",
    "Dafür wird ffmpeg gebraucht (in den Einstellungen bzw. im PATH). Bitte "
    "zuerst ffmpeg einrichten.":
        "This requires ffmpeg (configured in Settings or available on PATH). "
        "Set up ffmpeg first.",
    "In diesem Ordner liegen weniger als zwei MKV-Dateien.":
        "This folder contains fewer than two MKV files.",
    "🔗 Vorschau-Kette läuft…": "🔗 Preview chain is running…",
    "[Vorschau] Keine eindeutige Vorschau-Kette gefunden – diese Folgen haben "
    "keine (klar geschnittene) Nächste-Folge-Vorschau, oder das Material ist "
    "mehrdeutig.":
        "[Preview] No unambiguous preview chain was found. These episodes may "
        "not contain a clearly edited next-episode preview, or the material is "
        "ambiguous.",
    "Keine eindeutige Vorschau-Kette gefunden.\n\n"
    "Das heißt nicht, dass die Reihenfolge falsch ist – nur, dass diese Folgen "
    "keine eindeutig zuordenbare „Nächste Folge“-Vorschau haben.":
        "No unambiguous preview chain was found.\n\n"
        "This does not mean the order is wrong; it only means these episodes "
        "do not have an unambiguously assignable next-episode preview.",
    "Gefundene Abspiel-Reihenfolge:\n\n": "Detected playback order:\n\n",
    "✓ Die Vorschau-Kette bestätigt die Reihenfolge der Dateien lückenlos:\n\n":
        "✓ The preview chain confirms the complete file order:\n\n",
    "⚠ Die Vorschau-Kette widerspricht der Reihenfolge der Dateinamen!\n\n"
    "Dateien:\n":
        "⚠ The preview chain conflicts with the file-name order!\n\nFiles:\n",
    "\n\nBitte per Vorschau/Inhaltsprüfung klären.":
        "\n\nResolve this with a preview or content check.",
    "[Vorschau] Ergebnis verworfen: Disc/Dateien haben sich seit dem Start der "
    "Analyse geändert.":
        "[Preview] Result discarded because the disc or files changed after "
        "the analysis started.",
    "[Vorschau] Keine eindeutige Vorschau-Kette gefunden (kein oder "
    "uneindeutiges Vorschau-Material) – prüfe stattdessen die vollständige "
    "Untertitel-Timing-Matrix…":
        "[Preview] No unambiguous preview chain was found (no preview material "
        "or ambiguous material). Checking the complete subtitle timing matrix "
        "instead…",
    "[Vorschau] Der Beweis war eindeutig, konnte aber nicht sicher gespeichert "
    "werden. Die Reihenfolge wird deshalb nicht gesperrt.":
        "[Preview] The evidence was unambiguous but could not be saved safely. "
        "The order will not be locked.",
    "✓ [Vorschau] Die Nächste-Folge-Vorschauen bestätigen die Reihenfolge "
    "lückenlos (offline, ohne KI) – Reihenfolge verankert und sicher gemerkt.":
        "✓ [Preview] The next-episode previews confirm the complete order "
        "(offline, without AI)—the order is anchored and saved safely.",
    "Reihenfolge prüfen!": "Check the Order",
    "Die Vorschau-Kette widerspricht der gerippten Reihenfolge – Details im "
    "Protokoll.":
        "The preview chain conflicts with the ripped order. See the log for "
        "details.",

    # Single-anchor verification and safe persistence.
    "Quelle nicht sicher gebunden": "Source is not bound safely",
    "keine unabhaengige, vollstaendige Kopie":
        "no independent, complete copy",
    "[Anker] Eine sichere unabhängige Prüfkopie ließ sich nicht anlegen (z. B. "
    "zu wenig Speicher) – Ein-Anker-Prüfung übersprungen.":
        "[Anchor] A safe independent verification copy could not be created "
        "(for example, due to low disk space). Skipping the single-anchor "
        "check.",
    "⚓ Anker-Prüfung läuft (Untertitel-Timing)…":
        "⚓ Anchor check is running (subtitle timing)…",
    "keine Referenz-Untertitel gefunden (subliminal installiert? Netz?)":
        "no reference subtitles found (is subliminal installed and online?)",
    "[Anker] Ergebnis verworfen: Die Disc-Dateien haben sich geändert.":
        "[Anchor] Result discarded because the disc files changed.",
    "[Anker] Untertitel-Timing unklar": "[Anchor] Subtitle timing is unclear",
    " / Gegenprobe ": " / control ",
    " – Reihenfolge bleibt 'wahrscheinlich'.":
        "—order remains “likely.”",
    "[Anker] Ergebnis verworfen: Die Disc-Dateien haben sich seit dem Start "
    "geändert.":
        "[Anchor] Result discarded because the disc files changed after the "
        "check started.",
    "keine Erkennung": "no identification",
    "Gemini, 1 Anfrage statt aller Folgen":
        "Gemini, 1 request instead of every episode",
    "✓ [Anker] Inhalt bestätigt ": "✓ [Anchor] Content confirms ",
    " – zusammen mit der separat bewiesenen vollständigen Kette ist die Disc "
    "verankert.":
        "—together with the independently proven complete chain, the disc is "
        "anchored.",
    " – der Episodenstart ist belegt; die Reihenfolge der übrigen Dateien "
    "bleibt unbestätigt.":
        "—the starting episode is proven; the order of the remaining files "
        "remains unconfirmed.",
    "Episodenstart bestätigt": "Starting Episode Confirmed",
    " Relative Kette war bereits bewiesen.":
        " The relative chain had already been proven.",
    "Episode ": "Episode ",
    " · noch ca. ": " · about ",
    "[Auto] Nächste Episode…": "[Auto] Next episode…",

    # MakeMKV Java setup and lossless splitting.
    "MakeMKV läuft gerade. Bitte zuerst MakeMKV ganz schließen und dann erneut "
    "auf diesen Menüpunkt klicken – sonst überschreibt MakeMKV die Einstellung "
    "beim Schließen wieder.":
        "MakeMKV is currently running. Close MakeMKV completely, then select "
        "this menu item again; otherwise, MakeMKV will overwrite the setting "
        "when it closes.",
    "Es wurde kein Java gefunden.\n\nBitte ein Oracle JRE 8 installieren "
    "(java.com), dann erneut klicken. MakeMKV braucht das für die Schutz-"
    "Berechnung mancher Blu-rays.":
        "Java was not found.\n\nInstall Oracle JRE 8 (java.com), then try "
        "again. MakeMKV requires it to process protection on some Blu-rays.",
    "Gefundenes Java:\n": "Detected Java:\n",
    "Aktuell eingetragen:\n": "Currently configured:\n",
    "Soll der gefundene Pfad eingetragen werden (überschreibt)?":
        "Use the detected path (overwriting the current value)?",
    "MakeMKV: Custom-Java": "MakeMKV: Custom Java",
    "Bei MakeMKV als „Custom Java executable“ eintragen?":
        "Set this as MakeMKV's “Custom Java executable”?",
    "\n\nGespeichert in:\n": "\n\nSaved in:\n",
    "\n\nBeim nächsten MakeMKV-Start steht der Pfad im Reiter „Schutz“.":
        "\n\nThe path will appear under the “Protection” tab the next time "
        "MakeMKV starts.",
    "Nur für Serien/Anime sinnvoll.":
        "This is intended for series and anime only.",
    "Kein Titel gewählt.": "No title selected.",
    "Für diese Titelliste liegt keine unverändert versiegelte Blu-ray-Analyse "
    "vor. Bitte die Quelle neu scannen.":
        "There is no unchanged, sealed Blu-ray analysis for this title list. "
        "Scan the source again.",
    "Diese Datei hat keine getrennten Abschnitte – es gibt nichts aufzuteilen. "
    "(Dafür müsste eine lange 'Alles abspielen'-Datei mit mehreren Folgen am "
    "Stück gewählt sein.)":
        "This file has no separate sections, so there is nothing to split. "
        "(Select a long “Play All” file containing several consecutive "
        "episodes.)",
    "Keine zwei episodenlangen Abschnitte erkannt.":
        "Fewer than two episode-length sections were detected.",
    "In Episoden aufteilen": "Split into Episodes",
    "Aufteilen": "Split",
    "Aufteilen-Quelle": "Split Source",
    "Gesamt-Rip (wird danach geteilt)…":
        "Ripping complete file (it will be split afterward)…",
    "Abschnitts-Zeitleiste ist nicht belastbar":
        "Section timeline is not reliable",
    "Episodenzahl hat sich vor dem Split geaendert":
        "Episode count changed before splitting",
    "mkvmerge-Fehler": "mkvmerge error",
    "Aufteilen fertig": "Split Complete",
    "Teile in Episoden…": "Splitting into episodes…",
    "[Aufteilen] Teile die Gesamtdatei mit mkvmerge…":
        "[Split] Splitting the complete file with mkvmerge…",

    # VLC and manual verification.
    "Keine Quelle erkannt. Erst scannen oder eine ISO öffnen.":
        "No source detected. Scan a source or open an ISO first.",
    "Keine Quelle erkannt.": "No source detected.",
    "Stream konnte nicht gestartet werden (MakeMKV-Pfad prüfen).":
        "The stream could not be started. Check the MakeMKV path.",
    "[VLC] MakeMKV-Stream gestartet (entschlüsselt) – Titel-Webseite öffnet…":
        "[VLC] MakeMKV decrypted stream started; opening the title page…",
    "Der Stream-Server wurde sofort wieder beendet.\n\nHäufigste Ursachen: Port "
    "51000 ist belegt (läuft noch ein alter Stream/anderes Programm?) oder die "
    "Quelle ließ sich nicht lesen.":
        "The streaming server stopped immediately.\n\nThe most common causes "
        "are that port 51000 is in use (an old stream or another application "
        "may still be running) or the source could not be read.",
    "MakeMKV entschlüsselt die Disc/ISO.\n\nEs öffnet sich eine Webseite mit "
    "ALLEN Titeln der Disc (mit Laufzeit).\nDort einen Titel anklicken → er "
    "wird in VLC abgespielt. So siehst du,\nwelcher Titel welche Episode "
    "ist.\n\nFalls die Seite leer ist, kurz warten und neu laden (MakeMKV liest "
    "erst ein).\nBeenden über VLC-Menü → „■ MakeMKV-Stream beenden“.":
        "MakeMKV decrypts the disc or ISO.\n\nA web page opens with ALL titles "
        "on the disc and their runtimes.\nClick a title to play it in VLC. "
        "This lets you see\nwhich title contains each episode.\n\nIf the page "
        "is empty, wait briefly and reload it while MakeMKV finishes reading "
        "the source.\nStop it from the VLC menu → “■ Stop MakeMKV Stream”.",
    "[VLC] MakeMKV-Stream beendet.": "[VLC] MakeMKV stream stopped.",
    "MakeMKV-Stream": "MakeMKV Stream",
    "MakeMKV → VLC (entschlüsselt)": "MakeMKV → VLC (Decrypted)",
    "Es läuft gerade kein Stream.": "No stream is currently running.",
    "VLC nicht gefunden": "VLC Not Found",
    "VLC wurde nicht gefunden. Bitte VLC installieren oder den Pfad in den "
    "Einstellungen (Feld „VLC Pfad“) eintragen.":
        "VLC was not found. Install VLC or set its path in Settings "
        "(“VLC Path”).",
    "Noch keine fertige Datei vorhanden. Bitte erst eine Episode rippen.":
        "No completed file is available yet. Rip an episode first.",
    "VLC-Quelle": "VLC Source",
    "[VLC] Disc im Menü-Modus geöffnet – Titel-Punkt-Trick (siehe Hinweis).":
        "[VLC] Disc opened in menu mode—use the active-title marker method "
        "(see the instructions).",
    "Echte Playlist finden (VLC-Titel-Punkt)":
        "Find the Real Playlist (VLC Active-Title Marker)",
    "Virtuelle Menüabfrage": "Guided Virtual Menu Check",
    "Extras benennen": "Name Extras",
    "VLC öffnet jetzt die Disc und spielt das Menü ab. Das klappt auch bei "
    "Java/BD-J-Discs, weil VLC das Menü wirklich ausführt.\n\n"
    "So findest du die ECHTE Playlist:\n"
    "1.  Warten, bis der Hauptfilm läuft (ggf. im Menü auf Abspielen klicken).\n"
    "2.  Oben im VLC: Wiedergabe  ->  Titel.\n"
    "3.  Der Titel mit dem PUNKT davor ist der echte Film.\n"
    "4.  Merke dir seine LÄNGE – in Ultra ist das der Titel mit derselben "
    "Laufzeit (meist der längste, [1]).\n\n"
    "Das ist der zuverlässigste manuelle Weg gegen die Fake-Playlists.":
        "VLC will now open the disc and play its menu. This also works with "
        "Java/BD-J discs because VLC actually runs the menu.\n\n"
        "To find the REAL playlist:\n"
        "1.  Wait for the main feature to play (select Play in the menu if "
        "needed).\n"
        "2.  In VLC, open Playback  ->  Title.\n"
        "3.  The title with the marker beside it is the real feature.\n"
        "4.  Note its RUNTIME. In Ultra, select the title with the same runtime "
        "(usually the longest, [1]).\n\n"
        "This is the most reliable manual method for avoiding fake playlists.",
    "Aktuell sind keine Extras aussortiert.\n\nExtras erkennt Ultra beim Scan "
    "(Laufzeit/Menü). Über „Alle Titel anzeigen“ siehst du alle Titel; per ▲▼ "
    "bzw. 🎁 kannst du festlegen, was Extra ist.":
        "No extras are currently filtered.\n\nUltra detects extras during the "
        "scan using runtime and menu data. Use “Show All Titles” to see every "
        "title; use ▲▼ or 🎁 to choose which titles are extras.",
    "Trage je Extra einen Namen ein (z. B. „Making-of“, „Entfallene Szenen“, "
    "„Trailer“). Wenn du das Disc-Menü in VLC offen hast, ein Extra anspielen "
    "und auf „🛰 Was läuft?“ tippen – die passende Zeile wird markiert.":
        "Enter a name for each extra (for example, “Making Of,” “Deleted "
        "Scenes,” or “Trailer”). If the disc menu is open in VLC, play an extra "
        "and select “🛰 What's Playing?” to highlight the matching row.",
    "Was läuft?": "What's Playing?",
    "Für Extras ist kein separater sicherer Menü-Mitschnitt aktiv. Bitte das "
    "Extra über Vorschau und Laufzeit zuordnen.":
        "No separate, verified menu capture is active for extras. Identify the "
        "extra using its preview and runtime.",
    "🛰 Was läuft?": "🛰 What's Playing?",
    "💾 Namen speichern": "💾 Save Names",
    "Notfall-Rip mit VLC": "Emergency Rip with VLC",
    "Hinweis: Der VLC-Notfall-Rip ist nur ein Behelf, wenn MakeMKV gar nicht "
    "kann. Er funktioniert v. a. bei DVDs; Blu-rays mit Kopierschutz meist "
    "nicht, und es ist keine garantierte 1:1-Qualität.\n\nQuelle: ":
        "Note: VLC emergency ripping is only a fallback when MakeMKV cannot "
        "process the source at all. It works primarily with DVDs; it usually "
        "does not work with copy-protected Blu-rays, and bit-for-bit quality "
        "is not guaranteed.\n\nSource: ",
    "\nZiel: ": "\nDestination: ",
    "\n\nTrotzdem versuchen?": "\n\nTry anyway?",
    "Player-Simulation": "Player Simulation",
    "VLC-Notfall-Rip läuft… (kein Fortschrittsbalken)":
        "VLC emergency rip is running… (no progress bar)",
    "VLC-Rip fertig": "VLC Rip Complete",
    "Bereit.": "Ready.",
    "Die Folgen dieser Disc sind über die Struktur nicht sicher zu "
    "unterscheiden":
        "The episodes on this disc cannot be distinguished safely from the "
        "disc structure",
    "Die Reihenfolge stützt sich nur auf Playlist-Nummern":
        "The order is based only on playlist numbers",
    "Reihenfolge per Dialog absichern?":
        "Verify the Episode Order by Dialogue?",
    "Diese Funktion wurde entfernt: VLC kann Blu-ray-Titel nicht zuverlässig "
    "und skriptbar über das Disc-Menü anwählen. Verwende die virtuelle "
    "Menüabfrage oder die Dialog-Erkennung.":
        "This feature was removed because VLC cannot select Blu-ray titles "
        "reliably and programmatically through the disc menu. Use the guided "
        "menu check or dialogue identification instead.",

    # Experimental disc-navigation and playlist tools.
    "Die reine libbluray-Titelliste ist kein belastbarer Beleg für die Menü-"
    "Reihenfolge. Nutze stattdessen die virtuelle Menüabfrage.":
        "The raw libbluray title list is not reliable evidence of menu order. "
        "Use the guided menu check instead.",
    "Konnte die Disc-Titel über libVLC nicht lesen.\n\nMögliche Gründe: andere "
    "VLC-Version, libVLC nicht gefunden, oder die Disc/ISO ließ sich nicht "
    "öffnen. Der Ultra-Hauptworkflow ist davon unberührt.":
        "Could not read the disc titles through libVLC.\n\nPossible reasons "
        "include a different VLC version, a missing libVLC installation, or a "
        "disc or ISO that could not be opened. Ultra's main workflow is "
        "unaffected.",
    "libbluray – Disc-Reihenfolge": "libbluray – Disc Order",
    "Disc-Titel laut libVLC / libbluray\n(Reihenfolge wie im Disc-Menü)":
        "Disc titles reported by libVLC / libbluray\n(order as shown in the "
        "disc menu)",
    "Disc-Navigation": "Disc Navigation",
    "Keine unverändert versiegelte Blu-ray-Analyse für die aktuelle Titelliste "
    "verfügbar. Bitte erneut scannen.":
        "No unchanged, sealed Blu-ray analysis is available for the current "
        "title list. Scan again.",
    "Diese Disc nutzt ein BD-J / JAVA-Menü.\n\nDie Menü-Reihenfolge ist dann "
    "technisch NICHT auslesbar (kompilierter Java-Code). Nutze hier die "
    "automatische Reihenfolge + die Vorschaubilder.\n\nDer Ultra-Hauptworkflow "
    "ist davon unberührt.":
        "This disc uses a BD-J / JAVA menu.\n\nIts menu order cannot be "
        "extracted because the menu logic is compiled Java code. Use the "
        "automatic order and preview images instead.\n\nUltra's main workflow "
        "is unaffected.",
    "Konnte keine HDMV-Navigation lesen.\n\nMögliche Gründe: Java/BD-J-Menü "
    "(technisch nicht auslesbar), kein BDMV-Ordner oder geschützte Struktur. "
    "Der Ultra-Hauptworkflow ist davon unberührt.":
        "Could not read HDMV navigation.\n\nPossible reasons include a Java/"
        "BD-J menu (which cannot be read technically), a missing BDMV folder, "
        "or a protected structure. Ultra's main workflow is unaffected.",
    "Disc-Reihenfolge aus Menü-Navigation": "Disc Order from Menu Navigation",
    "Abspiel-Reihenfolge laut Disc-Menü (HDMV)":
        "Playback order from the disc menu (HDMV)",
    "Abgleich: Disc-Reihenfolge ↔ Episode ↔ TMDB-Titel ↔ mpls-Datei.":
        "Mapping: disc order ↔ episode ↔ TMDB title ↔ MPLS file.",
    "Die Disc oder Titelliste hat sich seit dem Öffnen geändert. Bitte die "
    "Navigation erneut öffnen.":
        "The disc or title list changed after this window opened. Open Disc "
        "Navigation again.",
    "Disc-Reihenfolge + Episode + Vorschau":
        "Disc Order + Episode + Preview",
    "🖼 Mit Vorschaubildern": "🖼 Show Preview Images",
    "Reihenfolge übernehmen": "Apply Order",
    "Keine unverändert versiegelte Blu-ray-Analyse verfügbar. Bitte erneut "
    "scannen.":
        "No unchanged, sealed Blu-ray analysis is available. Scan again.",
    "Keine lesbaren BDJO-Dateien gefunden (dann ist es keine BD-J-Disc). Der "
    "Ultra-Hauptworkflow ist davon unberührt.":
        "No readable BDJO files were found; this does not appear to be a BD-J "
        "disc. "
        "Ultra's main workflow is unaffected.",
    "BD-J / BDJO – Playlist-Referenzen (experimentell)":
        "BD-J / BDJO – Playlist References (Experimental)",
    "BDJO-Dateien -> referenzierte Playlists (Heuristik)":
        "BDJO Files -> Referenced Playlists (Heuristic)",
    "Pro BD-J-Titel die gefundenen Playlist-Nummern. Oft sind es alle, "
    "manchmal eine pro Episode.":
        "Playlist numbers found for each BD-J title. This is often every "
        "playlist, but sometimes one per episode.",
    "Konnte die Playlists nicht analysieren (kein BDMV/PLAYLIST gefunden oder "
    "nicht lesbar).":
        "Could not analyze the playlists (BDMV/PLAYLIST was not found or "
        "could not be read).",
    "Segment-Analyse – echte Playlists vs. Fakes (experimentell)":
        "Segment Analysis – Real vs. Fake Playlists (Experimental)",
    "Segment-Analyse": "Segment Analysis",
    "Playlist-Analyse nach GetMPLS-Prinzip":
        "Playlist Analysis Using the GetMPLS Method",
    "echt = eigene Segmente in Reihenfolge   ·   fake? = nur geteilte "
    "Segmente   ·   ★ = von MakeMKV als Titel gefunden":
        "real = unique segments in sequence   ·   fake? = shared segments "
        "only   ·   ★ = found as a title by MakeMKV",
    "   ⟵ wahrscheinlich der Hauptfilm": "   ⟵ probably the main feature",
    "Die Disc oder Titelliste hat sich seit dem Öffnen geändert. Bitte die "
    "Segment-Analyse erneut öffnen.":
        "The disc or title list changed after this window opened. Open Segment "
        "Analysis again.",
    "Nichts entfernt – es blieben keine sicheren Fakes übrig (der längste "
    "Titel/Hauptfilm ist immer geschützt).":
        "Nothing was removed because no definite fake playlists remained. The "
        "longest title or main feature is always protected.",
    "Play-All-Reihenfolge": "Play All Order",
    "Keine Titel – bitte erst scannen.": "No titles are available—scan first.",
    "Die Titelliste ist unvollständig und wurde nicht verändert.":
        "The title list is incomplete and was not changed.",
    "Nicht jeder Titel besitzt eine eindeutige Playlist; die Reihenfolge wurde "
    "nicht verändert.":
        "Not every title has a unique playlist; the order was not changed.",
    "Keine eindeutige, vollständige Episodenmenge vorhanden.":
        "There is no unambiguous, complete episode set.",
    "Keine 'Alles abspielen'-Playlist gefunden, aus der sich die Reihenfolge "
    "ableiten lässt. Die automatische Reihenfolge + Plausibilität bleibt "
    "aktiv.":
        "No “Play All” playlist was found from which the order can be derived. "
        "Automatic ordering and plausibility checks remain active.",
    "Die Play-All-Reihenfolge ist nicht vollständig und wurde nicht "
    "übernommen.":
        "The Play All order is incomplete and was not applied.",
    "Episodenreihenfolge aus der 'Alles abspielen'-Playlist übernommen:\n\n":
        "Episode order applied from the “Play All” playlist:\n\n",

    # bdpl comparison and preview images.
    "Keine sicher gebundene Blu-ray-Struktur. Erst Disc, ISO oder BDMV-Ordner "
    "scannen.":
        "No safely bound Blu-ray structure is available. Scan a disc, ISO, or "
        "BDMV folder first.",
    "bdpl nicht gefunden": "bdpl Not Found",
    "Das Tool bdpl ist nicht installiert.\n\nInstallieren mit:\n  pip install "
    "--user https://github.com/yxbh/bdpl/archive/refs/heads/main.zip":
        "The bdpl tool is not installed.\n\nInstall it with:\n  pip install "
        "--user https://github.com/yxbh/bdpl/archive/refs/heads/main.zip",
    "[bdpl] Analysiere Disc… (kann ein paar Sekunden dauern)":
        "[bdpl] Analyzing disc… (this may take a few seconds)",
    "Quelle nicht mehr unverändert: ":
        "Source is no longer unchanged: ",
    "bdpl nicht installiert": "bdpl is not installed",
    "bdpl-Fehler": "bdpl error",
    "[bdpl] Übersprungen – bestätigte/gemerkte Reihenfolge hat Vorrang.":
        "[bdpl] Skipped because a confirmed or saved order takes priority.",
    "[bdpl] Reihenfolge wird automatisch vom Tool geholt…":
        "[bdpl] Retrieving the order automatically…",
    "[bdpl] Ergebnis ist keine eindeutige Vollpermutation aller aktuellen "
    "Episoden – nicht übernommen.":
        "[bdpl] The result is not an unambiguous full permutation of all "
        "current episodes, so it was not applied.",
    "[bdpl] Tool bestätigt die aktuelle Reihenfolge.":
        "[bdpl] The tool confirms the current order.",
    "bdpl meldete einen Fehler:\n\n": "bdpl reported an error:\n\n",
    "bdpl hat keine Episoden gefunden.": "bdpl did not find any episodes.",
    "[bdpl] Reihenfolge laut Tool: ": "[bdpl] Order reported by the tool: ",
    "  (davon 1 Extra/keine Folge)":
        "  (1 is an extra, not an episode)",
    "bdpl-Gegencheck – Reihenfolge vergleichen":
        "bdpl Cross-Check – Compare Order",
    "bdpl-Gegencheck": "bdpl Cross-Check",
    "Reihenfolge-Vergleich": "Order Comparison",
    "Links die aktuelle Reihenfolge in Ultra, rechts was das bdpl-Tool aus der "
    "Disc liest. Grün = gleich, Orange = anders.":
        "Ultra's current order is on the left; the order read from the disc by "
        "bdpl is on the right. Green = same; orange = different.",
    "Folge": "Episode",
    "Aktuell (Ultra)": "Current (Ultra)",
    "bdpl hat zusätzlich als „Episode“ gezählt – das sind aber keine echten "
    "Folgen (zu kurz / nicht in der Titelliste). Sie werden ignoriert:":
        "bdpl also counted the following items as episodes, but they are not "
        "actual episodes (too short or absent from the title list) and will be "
        "ignored:",
    "✓ Beide Reihenfolgen sind identisch – sehr wahrscheinlich korrekt.":
        "✓ Both orders are identical—very likely correct.",
    "bdpl lieferte keine eindeutige Vollpermutation aller aktuellen Folgen.":
        "bdpl did not return an unambiguous full permutation of all current "
        "episodes.",
    "bdpl-Playlists passen nicht eindeutig zu den gescannten Titeln – "
    "Reihenfolge unverändert.":
        "The bdpl playlists do not map unambiguously to the scanned titles; "
        "the order is unchanged.",
    "[bdpl] Reihenfolge des Tools übernommen.":
        "[bdpl] Applied the order reported by the tool.",
    "✓ bdpl-Reihenfolge übernehmen": "✓ Apply bdpl Order",
    "Vorschau (ffmpeg)": "Preview (ffmpeg)",
    "Für Vorschaubilder wird ffmpeg benötigt.\n\nffmpeg von ffmpeg.org "
    "herunterladen und entweder in den PATH legen oder den Pfad in den "
    "Einstellungen (Feld „ffmpeg Pfad“) eintragen.":
        "Preview images require ffmpeg.\n\nDownload ffmpeg from ffmpeg.org and "
        "either add it to PATH or set its path in Settings (“ffmpeg Path”).",
    "Vorschau": "Preview",
    "Konnte kein Vorschaubild erzeugen.\n\nBei geschützten Blu-rays muss "
    "MakeMKVs Entschlüsselung (libmmbd) für „System“ aktiv sein (MakeMKV → "
    "Einstellungen → Integration). Bei DVDs/ISO klappt es evtl. nicht. Der "
    "Ultra-Hauptworkflow ist davon unberührt.":
        "Could not create a preview image.\n\nFor protected Blu-rays, MakeMKV "
        "decryption (libmmbd) must be enabled for “System” under MakeMKV → "
        "Preferences → Integration. It may not work with DVDs or ISOs. "
        "Ultra's main workflow is unaffected.",

    # Verification, metadata, subtitles, and post-processing.
    "KEIN Audio in der Datei": "NO audio in the file",
    "Rip-Verifikation": "Rip Verification",
    "Rip-Verifikation (gründlich)": "Rip Verification (Thorough)",
    "Metadaten-Ziel fehlt": "Metadata destination is missing",
    "Datei wird bereits schreibend bearbeitet":
        "The file is already being modified",
    "Ungueltiges Transaktionsergebnis": "Invalid transaction result",
    "[Details] Metadaten auf der finalen Nachbearbeitungsdatei verifiziert.":
        "[Details] Metadata verified on the final post-processed file.",
    "[Spuren] nichts anzupassen (Titel/Flags schon korrekt).":
        "[Tracks] Nothing to adjust (names and flags are already correct).",
    "; geplant, nicht angewendet: ": "; planned but not applied: ",
    "[Untertitel] PGS→SRT läuft…": "[Subtitles] PGS→SRT is running…",
    "[Untertitel] PGS→SRT fertig.": "[Subtitles] PGS→SRT complete.",
    "Bitraten-Tags: übersprungen – die automatische Nachbearbeitung ersetzt "
    "die Datei gleich; die finale Datei wird danach geprüft und getaggt.":
        "Bitrate tags skipped because automatic post-processing will replace "
        "the file shortly; the final file will be verified and tagged "
        "afterward.",
    "✓ Bitraten-Tags zusammen mit den Metadaten sicher geschrieben.":
        "✓ Bitrate tags and metadata were written safely.",
    "[Verifikation] Gründlicher Decode-Test läuft (kann dauern)…":
        "[Verification] Thorough decode test is running (this may take a "
        "while)…",
    "[Verifikation] ✓ Decode-Test ohne Fehler.":
        "[Verification] ✓ Decode test completed without errors.",
    "Mögliche Probleme mit der Datei:\n\n":
        "Potential problems with the file:\n\n",
    "[Verifikation] ⚠ Decode-Test: ":
        "[Verification] ⚠ Decode test: ",
    "[Verifikation] Nicht vollständig prüfbar: ":
        "[Verification] Could not verify completely: ",
    "Es läuft bereits eine Verarbeitung.":
        "A processing job is already running.",
    "Komprimieren": "Compress",
    "MKV zum Komprimieren wählen": "Select an MKV to Compress",
    "Alle Dateien": "All Files",
    "Für diese Datei laufen gerade noch die Bitraten-Tags im Hintergrund – "
    "bitte kurz warten (Meldung „✓ Bitraten-Tags“ im Protokoll).":
        "Bitrate tags are still being written to this file in the background. "
        "Wait briefly for the “✓ Bitrate tags” message in the log.",
    "Lautstärke": "Loudness",
    "MKV für Lautstärke-Angleich wählen":
        "Select an MKV for Loudness Matching",
    "[Nachbearbeitung] Quelle ist nicht sicher lesbar; Auftrag nicht gestartet.":
        "[Post-Processing] The source cannot be read safely; the job was not "
        "started.",
    "[Komprimieren] HandBrakeCLI nicht gefunden – Pfad in den Einstellungen "
    "setzen.":
        "[Compress] HandBrakeCLI was not found. Set its path in Settings.",
    "Quelle wurde vor dem Komprimieren ausgetauscht":
        "Source was replaced before compression",
    "Kein sicheres Transcode-Staging": "No safe transcode staging area",
    "Komprimierte Ausgabe nicht freigegeben: ":
        "Compressed output was not approved: ",
    "Validiertes Komprimat konnte nicht publiziert werden":
        "Validated compressed output could not be published",
    "Original nicht ersetzt": "Original was not replaced",
    "Commit mit Hinweis": "Commit completed with a warning",
    "Ausgabe blieb separat": "Output was kept as a separate file",
    "[HDR] ⚠ Nach dem Komprimieren kein HDR mehr erkannt (Dolby Vision "
    "übersteht das oft nicht).":
        "[HDR] ⚠ HDR was no longer detected after compression (Dolby Vision "
        "often does not survive this process).",
    " (separate Datei)": " (separate file)",
    "Komprimieren fehlgeschlagen": "Compression failed",
    "[Lautheit] ffmpeg nicht gefunden.": "[Loudness] ffmpeg was not found.",
    "Quelle wurde vor der Lautheitsanpassung ausgetauscht":
        "Source was replaced before loudness adjustment",
    "Kein sicheres Normalize-Staging": "No safe normalization staging area",
    "Normalisierte Ausgabe unvollstaendig":
        "Normalized output is incomplete",
    "Normalisierte Ausgabe nicht freigegeben: ":
        "Normalized output was not approved: ",
    "Validierte Lautheitsausgabe konnte nicht publiziert werden":
        "Validated loudness output could not be published",
    "Normalisierte Datei nicht ersetzt": "Normalized file was not replaced",
    "Lautstärke fehlgeschlagen": "Loudness adjustment failed",
    "[Lautheit] Gleiche Lautstärke an (EBU R128) …":
        "[Loudness] Matching loudness (EBU R128)…",
    "Lautstärke angeglichen": "Loudness matched",
    "nichts geändert": "nothing changed",
    "Finaldatei wurde zwischenzeitlich ausgetauscht":
        "Final file was replaced in the meantime",
    "; Hinweise: ": "; warnings: ",
    "Nachbearbeitung mit Hinweisen":
        "Post-Processing Completed with Warnings",
    "Nachbearbeitung fertig": "Post-Processing Complete",
    "[Nachbearbeitung] Finalpfad wurde ausgetauscht; weitere Schreibschritte "
    "unterbleiben.":
        "[Post-Processing] The final path was replaced; no further write "
        "operations will be performed.",
    "Audiospuren": "Audio Tracks",
    "MKV wählen (Ziel)": "Select Destination MKV",
    "Audiodateien wählen (mehrere möglich)":
        "Select Audio Files (Multiple Selection Allowed)",
    "Audiospuren hinzufügen": "Add Audio Tracks",
    "Sprache:": "Language:",
    "Automatisch synchronisieren (empfohlen)":
        "Synchronize Automatically (Recommended)",
    "Erste neue Spur als Standard-Ton setzen":
        "Set the First New Track as Default Audio",
    "Original-MKV ersetzen (sonst neue Datei)":
        "Replace the Original MKV (Otherwise Create a New File)",
    "Hinzufügen": "Add",
    "[Audio] mkvmerge fehlt – nichts verändert.":
        "[Audio] mkvmerge is missing; nothing was changed.",
    "[Audio] ffmpeg fehlt – der notwendige Paket-Vollscan ist nicht möglich; "
    "nichts verändert.":
        "[Audio] ffmpeg is missing, so the required full packet scan cannot "
        "run; nothing was changed.",
    "[Audio] Keine gültigen Audiodateien.":
        "[Audio] No valid audio files.",
    "[Audio] Mische verlustfrei (mkvmerge) …":
        "[Audio] Muxing losslessly with mkvmerge…",
    "Audiospuren hinzugefügt": "Audio Tracks Added",
    "Vorschaubilder": "Preview Images",
    "Für Standbilder wird ffmpeg benötigt (wie bei der Vorschau).":
        "Still images require ffmpeg, as does Preview.",
    "Kontaktabzug – alle Episoden der Disc":
        "Contact Sheet – All Episodes on the Disc",
    "Kontaktabzug": "Contact Sheet",

    # Completion hooks and rip outcome.
    "[STOP] Rip abgebrochen.": "[STOP] Rip canceled.",
    "Rip fehlgeschlagen": "Rip Failed",
    "Rip-Fehler": "Rip Error",
    "Extra fertig": "Extra Complete",
    "Rip abgeschlossen": "Rip Complete",
    "[Bild] Kein TMDB-Poster – Standbild als Cover eingebettet.":
        "[Image] No TMDB poster was available; embedded a still image as the "
        "cover.",
    "Bette Metadaten sicher ein…": "Embedding metadata safely…",
    "Episodentitel": "Episode Title",
    "Keine Details gespeichert (alle abgewählt).":
        "No details were saved (all options were cleared).",
    "Header-Felder entfernt (Details-Auswahl).":
        "Removed header fields according to the Details selection.",
    "„Erstellt mit“-Angabe aus dem Header entfernt (längenerhaltend, 1:1 "
    "bleibt).":
        "Removed the “Writing Application” value from the header without "
        "changing its length; bit-for-bit stream integrity is preserved.",
    "[Details] „Erstellt mit“ nicht gefunden/entfernt – Datei unverändert "
    "gelassen.":
        "[Details] “Writing Application” was not found or could not be removed; "
        "the file was left unchanged.",
    "Virtuelle ISO ausgeworfen": "Virtual ISO Ejected",
    "Disc ausgeworfen": "Disc Ejected",
    "[Auto] Hänge die Extras als Specials (S00) an…":
        "[Auto] Appending extras as specials (S00)…",
    "Rip fertig": "Rip Complete",
    "Ungueltiger Metadaten-Plan": "Invalid metadata plan",

    # Disc changes, source selection, and history.
    "Auswerfen nicht möglich – es läuft gerade ein Rip/Scan. Erst stoppen (⏹).":
        "Cannot eject while a rip or scan is running. Stop it first (⏹).",
    "[BDMV] Ordnerquelle geschlossen – Ansicht geleert; Dateien blieben "
    "unverändert.":
        "[BDMV] Folder source closed and the view cleared; files remain "
        "unchanged.",
    "[ISO] Werfe ISO aus (Bereitstellung aushängen)…":
        "[ISO] Ejecting ISO (unmounting)…",
    "[ISO] Aushängen fehlgeschlagen – die ISO wird noch benutzt "
    "(Explorer-Fenster offen? VLC?).":
        "[ISO] Unmount failed because the ISO is still in use (an Explorer "
        "window or VLC may be open).",
    "[ISO] Ausgeworfen": "[ISO] Ejected",
    " (war nicht gemountet)": " (was not mounted)",
    "Laufwerksbuchstabe nicht ermittelt.":
        "Could not determine the drive letter.",
    "Virtuelle ISO ausgehängt": "Virtual ISO Unmounted",
    "ISO-Datei öffnen": "Open ISO File",
    "ISO-Dateien": "ISO Files",
    "Blu-ray-Ordner wählen (Disc-Root oder BDMV)":
        "Select Blu-ray Folder (Disc Root or BDMV)",
    "Blu-ray-Ordner": "Blu-ray Folder",
    "Der Ordner ist keine eindeutige lokale Blu-ray-Struktur.\n\nWähle den "
    "Disc-Ordner mit BDMV\\index.bdmv oder direkt den BDMV-Ordner.":
        "The folder is not an unambiguous local Blu-ray structure.\n\nSelect "
        "the disc folder containing BDMV\\index.bdmv or select the BDMV folder "
        "directly.",
    "Der Ordner konnte nicht sicher geöffnet werden.":
        "The folder could not be opened safely.",
    "Ausgabe-Ordner wählen": "Select Output Folder",
    "Schon bearbeitete Discs": "Previously Processed Discs",
    "Noch keine Disc erfasst.\n": "No discs have been recorded yet.\n",
    "Datei: ": "File: ",
    "Konnte die Liste nicht anzeigen.": "Could not display the list.",

    # TheDiscDb contribution workflow.
    "Kein Serienname – bitte oben eintragen.":
        "No series title—enter one above.",
    "Zu wenige Episoden-Titel (mind. 2).":
        "Too few episode titles (at least 2 are required).",
    "Bitte zuerst eine Disc scannen.": "Scan a disc first.",
    "(kein Name)": "(no name)",
    "Bei TheDiscDb eintragen & hochladen":
        "Submit to TheDiscDb",
    "✓ Reihenfolge bestätigt": "✓ Order Confirmed",
    "⚠ Reihenfolge noch NICHT bestätigt – erst per VLC/Vorschau prüfen!":
        "⚠ Order is NOT confirmed yet—check it with VLC or Preview first.",
    "Zuordnung, die hochgeladen wird:":
        "Mapping to be uploaded:",
    "Release-Bezeichnung:": "Release Name:",
    "UPC / EAN-Nummer:": "UPC / EAN:",
    "Ziffern unter dem Barcode auf der Hülle (optional)":
        "Digits below the barcode on the case (optional)",
    "aus der amazon.de-Adresse: /dp/XXXXXXXXXX (optional)":
        "From the amazon.de URL: /dp/XXXXXXXXXX (optional)",
    "JSON-Dateien konnten nicht sicher gespeichert werden.":
        "The JSON files could not be saved safely.",
    "tmdb.json konnte nicht sicher gespeichert werden.":
        "tmdb.json could not be saved safely.",
    "Gespeichert": "Saved",
    "☁  Zum Fork hochladen": "☁  Upload to Fork",
    "📁  Nur lokal speichern": "📁  Save Locally Only",
    "TheDiscDb-Beitrag": "TheDiscDb Contribution",
    "Zu wenige Episoden-Titel für einen Beitrag.":
        "Too few episode titles for a contribution.",
    "Reihenfolge noch nicht bestätigt": "Order Not Yet Confirmed",
    "Die aktuelle Reihenfolge ist noch NICHT als sicher bestätigt (kein "
    "Konsens/Inhalts-Check/Mitschnitt).\n\nEin Beitrag sollte korrekt sein. "
    "Trotzdem exportieren?":
        "The current order has NOT been confirmed as safe (no consensus, "
        "content check, or capture).\n\nA contribution should be accurate. "
        "Export it anyway?",
    "Konnte keinen Datensatz erzeugen (Serienname/Jahr fehlt?).":
        "Could not create a data record. The series title or year may be "
        "missing.",
    "metadata.json konnte nicht sicher gespeichert werden.":
        "metadata.json could not be saved safely.",
    "release.json konnte nicht sicher gespeichert werden.":
        "release.json could not be saved safely.",
    "Disc-JSON konnte nicht sicher gespeichert werden.":
        "The disc JSON could not be saved safely.",
    "TheDiscDb-Beitrag erstellt": "TheDiscDb Contribution Created",
    "Direkt über deinen GitHub-Account hochladen?":
        "Upload Directly Through Your GitHub Account?",
    "GitHub-Token (einmalig)": "GitHub Token (One-Time Setup)",
    "Dein GitHub-Token einfügen (fine-grained, Zugriff auf deinen Fork: "
    "Contents + Pull requests = Read/Write).\n\nErstellen: https://github.com/"
    "settings/tokens?type=beta\n\nWird verschlüsselt gespeichert (nur auf "
    "diesem PC).":
        "Paste your GitHub token (fine-grained, with Contents and Pull "
        "requests set to Read and write for your fork).\n\nCreate one at: "
        "https://github.com/settings/tokens?type=beta\n\nIt will be stored "
        "encrypted on this PC only.",
    "Öffentlichen Pull-Request absenden?":
        "Submit a Public Pull Request?",
    "Es wird jetzt ein ÖFFENTLICHER Pull-Request bei TheDiscDb/data geöffnet – "
    "mit deinem GitHub-Konto und öffentlich sichtbar.\n\nFortfahren?":
        "Ultra will now open a PUBLIC pull request against TheDiscDb/data "
        "using your GitHub account. It will be publicly visible.\n\nContinue?",
    "[TheDiscDb] Lade über GitHub hoch (Fork → Dateien → Pull-Request)…":
        "[TheDiscDb] Uploading through GitHub (fork → files → pull request)…",
    "Upload fehlgeschlagen": "Upload Failed",
    "Der direkte Upload hat nicht geklappt:\n\n":
        "The direct upload failed:\n\n",
    "\n\nDer lokale Beitrags-Ordner wurde trotzdem erstellt – du kannst ihn "
    "manuell hochladen.\n\nHäufigste Ursache: der GitHub-Token darf nicht "
    "forken/schreiben (am zuverlässigsten: klassischer Token mit Scope "
    "'public_repo').\n\nJetzt einen ANDEREN Token eingeben?":
        "\n\nThe local contribution folder was still created, so you can "
        "upload it manually.\n\nThe most common cause is a GitHub token that "
        "cannot fork or write. A classic token with the “public_repo” scope is "
        "the most reliable option.\n\nEnter a DIFFERENT token now?",
    "Token zurückgesetzt": "Token Reset",
    "Hochgeladen ✓": "Uploaded ✓",
    "  – zuletzt ": "  – last seen ",
    "Der gespeicherte Token wurde entfernt. Starte den Upload einfach noch "
    "einmal ueber Tools -> 'Reihenfolge mit der Community teilen' - dann fragt "
    "das Programm den neuen Token ab.":
        "The saved token was removed. Start the upload again from Tools → "
        "“Share Order with the Community”; Ultra will ask for a new token.",

    # Drive information, help, and recovery.
    "Laufwerk-Info": "Drive Information",
    "Bitte warten, bis der aktuelle Rip fertig ist.":
        "Wait for the current rip to finish.",
    "[Laufwerk] Frage Modell/Firmware/LibreDrive bei MakeMKV ab…":
        "[Drive] Querying MakeMKV for model, firmware, and LibreDrive status…",
    "Konnte die Laufwerks-Info nicht abfragen.\n\n":
        "Could not retrieve drive information.\n\n",
    "\n\nTipp: Eine Disc einlegen und erneut versuchen.":
        "\n\nTip: insert a disc and try again.",
    "unbekannt": "unknown",
    "aktiv (von MakeMKV gemeldet)": "active (reported by MakeMKV)",
    "LibreDrive: nicht ermittelbar – am zuverlässigsten mit eingelegter Disc "
    "erneut abfragen.":
        "LibreDrive: could not determine status. For the most reliable result, "
        "insert a disc and query again.",
    "im Namen nicht enthalten": "not included in the name",
    "Log-Datei": "Log File",
    "Noch keine Logdatei vorhanden.": "No log file exists yet.",
    "Datei nicht gefunden.": "File not found.",
    "Hilfe": "Help",
    "Alle Werkzeuge (Datei · Disc · Tools · VLC) findest du\n"
    "über den „⋯“-Button oben rechts im Header.\n\n"
    "Tastenkürzel:\n"
    "  Alt+1…6   → Bereiche Quelle bis Einstellungen\n"
    "  F5        → Disc scannen\n"
    "  Ctrl+O    → ISO öffnen\n"
    "  Ctrl+D    → Ausgabe-Ordner\n"
    "  Ctrl+E    → Disc auswerfen\n"
    "  Ctrl+,    → Einstellungen\n":
        "All tools (File · Disc · Tools · VLC) are available\n"
        "from the “⋯” button in the upper-right corner of the header.\n\n"
        "Keyboard shortcuts:\n"
        "  Alt+1…6   → Sections from Source through Settings\n"
        "  F5        → Scan disc\n"
        "  Ctrl+O    → Open ISO\n"
        "  Ctrl+D    → Output folder\n"
        "  Ctrl+E    → Eject disc\n"
        "  Ctrl+,    → Settings\n",
    "[Recovery] MakeMKV-Einstellungen wiederhergestellt.":
        "[Recovery] MakeMKV settings restored.",
    "[Recovery] MakeMKV-Einstellungen konnten nicht wiederhergestellt werden.":
        "[Recovery] MakeMKV settings could not be restored.",
    "[Recovery] Der journalisierte Rip-Prozess läuft noch. Arbeitsdaten und "
    "Journal bleiben unangetastet.":
        "[Recovery] The journaled rip process is still running. Work data and "
        "the journal will remain untouched.",
    "[Recovery] Eigentümer des Journals ist nicht sicher prüfbar (altes oder "
    "unvollständiges Journal). Aus Sicherheitsgründen wird nichts verändert.":
        "[Recovery] The journal owner cannot be verified safely (the journal "
        "is old or incomplete). Nothing will be changed.",
    "Recovery nicht automatisch möglich": "Automatic Recovery Unavailable",
    "Der ursprüngliche Rip-Prozess lässt sich nicht eindeutig identifizieren. "
    "Ultra verändert deshalb weder Arbeitsdaten noch Journal. Bitte "
    "sicherstellen, dass keine ältere Ultra-Instanz läuft, und die Recovery-"
    "Dateien manuell prüfen.":
        "The original rip process cannot be identified unambiguously. Ultra "
        "will not change the work data or journal. Make sure no older Ultra "
        "instance is running, then inspect the recovery files manually.",
    "[Recovery] Vom Nutzer vertagt; Journal und Arbeitsdaten bleiben "
    "unverändert.":
        "[Recovery] Recovery postponed by the user; the journal and work data "
        "remain unchanged.",
    "Journal enthaelt keine sicheren Ausgabepfade":
        "Journal contains no safe output paths",
    "[Recovery] Alter gemeinsamer Temp-Root wird aus Sicherheitsgründen nicht "
    "rekursiv verändert.":
        "[Recovery] The old shared temporary root will not be modified "
        "recursively for safety.",
    "[Recovery] Unsicherer Original-Backup-Eintrag wurde nicht verändert.":
        "[Recovery] An unsafe original-backup entry was not changed.",
    "[Recovery] Original-Backup hat nicht mehr die journalisierte "
    "Dateiidentität; bleibt unangetastet.":
        "[Recovery] The original backup no longer has the journaled file "
        "identity and will remain untouched.",
    "Restaurierte Originaldatei nicht verifizierbar":
        "Restored original file could not be verified",
    "[Recovery] Bisherige Zieldatei sicher wiederhergestellt.":
        "[Recovery] Previous destination file restored safely.",
    "Gesichertes Original nicht verifizierbar":
        "Preserved original could not be verified",
    "[Recovery] Journalisiertes Original-Backup und Ausgabeziel fehlen; "
    "Journal bleibt erhalten.":
        "[Recovery] The journaled original backup and output destination are "
        "both missing; the journal will be retained.",
    "[Recovery] Fortschrittsjournal konnte nicht entfernt werden; Recovery "
    "bleibt aktiv.":
        "[Recovery] The progress journal could not be removed; recovery "
        "remains active.",
    "[Recovery] Journal bleibt erhalten, damit das Aufräumen beim nächsten "
    "Start erneut versucht wird.":
        "[Recovery] The journal will be retained so cleanup can be attempted "
        "again at the next start.",
    "Beenden": "Exit",
    "Rip läuft noch. Wirklich beenden?":
        "A rip is still running. Exit anyway?",
}


REGEX_TRANSLATIONS: tuple[tuple[str, str], ...] = (
    # Dynamic episode filtering and metadata.
    (
        r"^\[Extras\] (?P<count>\d+) Titel als Extra aussortiert "
        r"\(passen nicht zur TMDB/AniList-Laufzeit (?P<minutes>\d+) min\): "
        r"(?P<names>[\s\S]+)$",
        r"[Extras] Filtered \g<count> titles as extras because they do not "
        r"match the TMDB/AniList runtime of \g<minutes> min: \g<names>",
    ),
    (
        r"^\[Extras\] (?P<count>\d+) Recap/Bonus-Titel aussortiert "
        r"\(deutlich kuerzer & kleiner als die Folgen\): (?P<names>[\s\S]+)"
        r"\. Ueber 'Alle Titel anzeigen' wieder einblendbar\.$",
        r"[Extras] Filtered \g<count> recap/bonus titles because they are "
        r"substantially shorter and smaller than the episodes: \g<names>. "
        r"Use “Show All Titles” to display them again.",
    ),
    (
        r"^\[Extras\] (?P<count>\d+) Titel mit abweichender Kapitelzahl "
        r"aussortiert: (?P<info>[\s\S]+)\. Über „Alle Titel anzeigen“ wieder "
        r"einblendbar\.$",
        r"[Extras] Filtered \g<count> titles with a different chapter count: "
        r"\g<info>. Use “Show All Titles” to display them again.",
    ),
    (
        r"^(?P<count>\d+) Folge\(n\) erkannt$",
        r"\g<count> episode(s) detected",
    ),
    (
        r"^(?P<count>\d+) Extra\(s\) aussortiert$",
        r"\g<count> extra(s) filtered",
    ),
    (
        r"^(?P<count>\d+) schon im Zielordner$",
        r"\g<count> already in the destination folder",
    ),
    (
        r"^⚠ (?P<found>\d+) Folge\(n\) erkannt$",
        r"⚠ \g<found> episode(s) detected",
    ),
    (
        r"^⚠ (?P<found>\d+) Folge\(n\) erkannt, (?P<extras>\d+) Extra\(s\) "
        r"aussortiert$",
        r"⚠ \g<found> episode(s) detected, \g<extras> extra(s) filtered",
    ),
    (
        r"^⚠ (?P<found>\d+) Folge\(n\) erkannt, (?P<existing>\d+) schon im "
        r"Zielordner$",
        r"⚠ \g<found> episode(s) detected, \g<existing> already in the "
        r"destination folder",
    ),
    (
        r"^⚠ (?P<found>\d+) Folge\(n\) erkannt, (?P<extras>\d+) Extra\(s\) "
        r"aussortiert, (?P<existing>\d+) schon im Zielordner$",
        r"⚠ \g<found> episode(s) detected, \g<extras> extra(s) filtered, "
        r"\g<existing> already in the destination folder",
    ),
    (
        r"^✓ Folgenzahl: (?P<found>\d+) Folge\(n\) erkannt\.$",
        r"✓ Episode count: \g<found> episode(s) detected.",
    ),
    (
        r"^✓ Folgenzahl: (?P<found>\d+) Folge\(n\) erkannt, "
        r"(?P<extras>\d+) Extra\(s\) aussortiert\.$",
        r"✓ Episode count: \g<found> episode(s) detected, \g<extras> extra(s) "
        r"filtered.",
    ),
    (
        r"^✓ Folgenzahl: (?P<found>\d+) Folge\(n\) erkannt, "
        r"(?P<existing>\d+) schon im Zielordner\.$",
        r"✓ Episode count: \g<found> episode(s) detected, \g<existing> already "
        r"in the destination folder.",
    ),
    (
        r"^✓ Folgenzahl: (?P<found>\d+) Folge\(n\) erkannt, "
        r"(?P<extras>\d+) Extra\(s\) aussortiert, (?P<existing>\d+) schon im "
        r"Zielordner\.$",
        r"✓ Episode count: \g<found> episode(s) detected, \g<extras> extra(s) "
        r"filtered, \g<existing> already in the destination folder.",
    ),
    (
        r"^⚠ Folgenzahl: (?P<found>\d+) Folge\(n\) erkannt - erwartet "
        r"~(?P<expected>\d+)/Disc\. Wenn das die letzte Disc ist, ist das ok; "
        r"sonst fehlt evtl\. eine Folge\.$",
        r"⚠ Episode count: \g<found> episode(s) detected—"
        r"expected about \g<expected>/disc. If this is the last disc, that is "
        r"fine; otherwise, an episode may be missing.",
    ),
    (
        r"^⚠ Folgenzahl: (?P<found>\d+) Folge\(n\) erkannt, "
        r"(?P<extras>\d+) Extra\(s\) aussortiert - erwartet "
        r"~(?P<expected>\d+)/Disc\. Wenn das die letzte Disc ist, ist das ok; "
        r"sonst fehlt evtl\. eine Folge\.$",
        r"⚠ Episode count: \g<found> episode(s) detected, \g<extras> extra(s) "
        r"filtered—expected about \g<expected>/disc. If this is the last disc, "
        r"that is fine; otherwise, an episode may be missing.",
    ),
    (
        r"^⚠ Folgenzahl: (?P<found>\d+) Folge\(n\) erkannt, "
        r"(?P<existing>\d+) schon im Zielordner - erwartet "
        r"~(?P<expected>\d+)/Disc\. Wenn das die letzte Disc ist, ist das ok; "
        r"sonst fehlt evtl\. eine Folge\.$",
        r"⚠ Episode count: \g<found> episode(s) detected, \g<existing> already "
        r"in the destination folder—expected about \g<expected>/disc. If this "
        r"is the last disc, that is fine; otherwise, an episode may be missing.",
    ),
    (
        r"^⚠ Folgenzahl: (?P<found>\d+) Folge\(n\) erkannt, "
        r"(?P<extras>\d+) Extra\(s\) aussortiert, (?P<existing>\d+) schon im "
        r"Zielordner - erwartet ~(?P<expected>\d+)/Disc\. Wenn das die letzte "
        r"Disc ist, ist das ok; sonst fehlt evtl\. eine Folge\.$",
        r"⚠ Episode count: \g<found> episode(s) detected, \g<extras> extra(s) "
        r"filtered, \g<existing> already in the destination folder—expected "
        r"about \g<expected>/disc. If this is the last disc, that is fine; "
        r"otherwise, an episode may be missing.",
    ),
    (
        r"^⚠ Folgenzahl: (?P<found>\d+) Folge\(n\) erkannt - mehr als "
        r"~(?P<expected>\d+)/Disc\. Evtl\. ist noch ein Extra dabei "
        r"\('Alle Titel anzeigen' pruefen\)\.$",
        r"⚠ Episode count: \g<found> episode(s) detected—"
        r"more than about \g<expected>/disc. An extra may still be included "
        r"(check “Show All Titles”).",
    ),
    (
        r"^⚠ Folgenzahl: (?P<found>\d+) Folge\(n\) erkannt, "
        r"(?P<extras>\d+) Extra\(s\) aussortiert - mehr als "
        r"~(?P<expected>\d+)/Disc\. Evtl\. ist noch ein Extra dabei "
        r"\('Alle Titel anzeigen' pruefen\)\.$",
        r"⚠ Episode count: \g<found> episode(s) detected, \g<extras> extra(s) "
        r"filtered—more than about \g<expected>/disc. An extra may still be "
        r"included (check “Show All Titles”).",
    ),
    (
        r"^⚠ Folgenzahl: (?P<found>\d+) Folge\(n\) erkannt, "
        r"(?P<existing>\d+) schon im Zielordner - mehr als "
        r"~(?P<expected>\d+)/Disc\. Evtl\. ist noch ein Extra dabei "
        r"\('Alle Titel anzeigen' pruefen\)\.$",
        r"⚠ Episode count: \g<found> episode(s) detected, \g<existing> already "
        r"in the destination folder—more than about \g<expected>/disc. An "
        r"extra may still be included (check “Show All Titles”).",
    ),
    (
        r"^⚠ Folgenzahl: (?P<found>\d+) Folge\(n\) erkannt, "
        r"(?P<extras>\d+) Extra\(s\) aussortiert, (?P<existing>\d+) schon im "
        r"Zielordner - mehr als ~(?P<expected>\d+)/Disc\. Evtl\. ist noch ein "
        r"Extra dabei \('Alle Titel anzeigen' pruefen\)\.$",
        r"⚠ Episode count: \g<found> episode(s) detected, \g<extras> extra(s) "
        r"filtered, \g<existing> already in the destination folder—more than "
        r"about \g<expected>/disc. An extra may still be included (check “Show "
        r"All Titles”).",
    ),
    (
        r"^ - erwartet ~(?P<count>\d+)/Disc\. Wenn das die letzte Disc ist, "
        r"ist das ok; sonst fehlt evtl\. eine Folge\.$",
        r" - expected about \g<count>/disc. If this is the last disc, that is "
        r"fine; otherwise, an episode may be missing.",
    ),
    (
        r"^ - mehr als ~(?P<count>\d+)/Disc\. Evtl\. ist noch ein Extra dabei "
        r"\('Alle Titel anzeigen' pruefen\)\.$",
        r" - more than about \g<count>/disc. An extra may still be included "
        r"(check “Show All Titles”).",
    ),
    (
        r"^✓ Reihenfolge plausibel \((?P<count>\d+) Folgen geprüft\)$",
        r"✓ Order is plausible (\g<count> episodes checked)",
    ),
    (
        r"^⚠ Reihenfolge prüfen – Abweichung (?P<time>\d+:\d{2}) min$",
        r"⚠ Check the order—difference: \g<time> min",
    ),
    (
        r"^Disc-Name erkannt: '(?P<name>[\s\S]*?)' "
        r"\((?P<year>[^()]*)\)$",
        r"Disc name detected: '\g<name>' (\g<year>)",
    ),
    (
        r"^\[AniList\] Anime automatisch erkannt: (?P<title>[\s\S]+?) "
        r"\((?P<year>[^()]*)\) – aus (?P<count>\d+) Treffern\. Falls falsch: "
        r"Knopf 'AniList'\.$",
        r"[AniList] Automatically identified anime: \g<title> (\g<year>) from "
        r"\g<count> matches. If incorrect, use the “AniList” button.",
    ),
    (
        r"^✓ AniList: (?P<title>[\s\S]+) \((?P<year>[^()]*)\)$",
        r"✓ AniList: \g<title> (\g<year>)",
    ),
    (
        r"^✓ AniList: (?P<title>[\s\S]+) \((?P<year>[^()]*)\)  •  "
        r"(?P<count>\d+) Episoden$",
        r"✓ AniList: \g<title> (\g<year>)  •  \g<count> episodes",
    ),
    (
        r"^✓ AniList: (?P<title>[\s\S]+) \((?P<year>[^()]*)\)  •  "
        r"lade Episodentitel…$",
        r"✓ AniList: \g<title> (\g<year>)  •  loading episode titles…",
    ),
    (
        r"^✓ AniList: (?P<title>[\s\S]+) \((?P<year>[^()]*)\)  •  "
        r"(?P<count>\d+) Episoden  •  lade Episodentitel…$",
        r"✓ AniList: \g<title> (\g<year>)  •  \g<count> episodes  •  loading "
        r"episode titles…",
    ),
    (
        r"^\[AniList\] ✓ AniList: (?P<title>[\s\S]+) "
        r"\((?P<year>[^()]*)\)$",
        r"[AniList] ✓ AniList: \g<title> (\g<year>)",
    ),
    (
        r"^\[AniList\] ✓ AniList: (?P<title>[\s\S]+) "
        r"\((?P<year>[^()]*)\)  •  (?P<count>\d+) Episoden$",
        r"[AniList] ✓ AniList: \g<title> (\g<year>)  •  \g<count> episodes",
    ),
    (
        r"^  •  (?P<count>\d+) Episoden$",
        r"  •  \g<count> episodes",
    ),
    (
        r"^Lade Episodentitel… (?P<loaded>\d+)/(?P<total>[^/\r\n]+)$",
        r"Loading episode titles… \g<loaded>/\g<total>",
    ),
    (
        r"^\[Jikan\] Episodentitel nicht geladen: (?P<error>[\s\S]+)$",
        r"[Jikan] Episode titles were not loaded: \g<error>",
    ),
    (
        r"^✓ (?P<count>\d+) Episodentitel geladen \(MAL\)$",
        r"✓ Loaded \g<count> episode titles (MAL)",
    ),
    (
        r"^\[Jikan\] (?P<count>\d+) Episodentitel geladen$",
        r"[Jikan] Loaded \g<count> episode titles",
    ),

    # Rip setup and automatic runs.
    (
        r"^\[Auto\] Übersprungen \(existiert bereits\): (?P<name>[\s\S]+)$",
        r"[Auto] Skipped (already exists): \g<name>",
    ),
    (
        r"^\[Auto\] Uebersprungen, Ziel existiert bereits: "
        r"(?P<name>[\s\S]+)$",
        r"[Auto] Skipped because the destination already exists: \g<name>",
    ),
    (
        r"^'(?P<name>[\s\S]+)' existiert bereits\.\nÜberschreiben\?$",
        r"'\g<name>' already exists.\nOverwrite it?",
    ),
    (
        r"^\[Auto\] GESTOPPT: nur (?P<free>[\s\S]+?) frei, benoetigt "
        r"~(?P<needed>[\s\S]+?)\. Platz schaffen und Auto-Rip erneut starten\.$",
        r"[Auto] STOPPED: only \g<free> free; about \g<needed> required. Free "
        r"up space and start Auto-Rip again.",
    ),
    (
        r"^Nur (?P<free>[\s\S]+?) frei – benötigt werden ca\. "
        r"(?P<needed>[\s\S]+?)\.\nTrotzdem rippen\?$",
        r"Only \g<free> is free; approximately \g<needed> is required.\nRip "
        r"anyway?",
    ),
    (
        r"^Ausgabe: (?P<path>[^\r\n]+)\n\nAudio: (?P<audio>[^\r\n]*)\n"
        r"Untertitel: (?P<subs>[^\r\n]*)\n\nJetzt rippen\?$",
        r"Output: \g<path>\n\nAudio: \g<audio>\nSubtitles: \g<subs>\n\nRip "
        r"now?",
    ),
    (
        r"^Starte Rip: (?P<name>[\s\S]+)$",
        r"Starting rip: \g<name>",
    ),
    (
        r"^Konnte den Job nicht erstellen: (?P<error>[\s\S]+)$",
        r"Could not create the job: \g<error>",
    ),
    (
        r"^\[Warteschlange\] hinzugefügt: (?P<label>[\s\S]+)$",
        r"[Queue] Added: \g<label>",
    ),
    (
        r"^Für alle (?P<count>\d+) Episoden werden ca\. "
        r"(?P<needed>[\s\S]+?) benötigt, aber nur (?P<free>[\s\S]+?) sind "
        r"frei\.\n\nTrotzdem starten\?$",
        r"All \g<count> episodes require approximately \g<needed>, but only "
        r"\g<free> is free.\n\nStart anyway?",
    ),
    (
        r"^(?P<count>\d+) Episoden ab der aktuellen Auswahl automatisch "
        r"nacheinander rippen\?\n(?P<space>[^\r\n]*)\n\nDie jetzt gewählten "
        r"Audio- und Untertitel-Spuren werden für alle Episoden übernommen\.$",
        r"Automatically rip \g<count> episodes in sequence starting with the "
        r"current selection?\n\g<space>\n\nThe currently selected audio and "
        r"subtitle tracks will be used for every episode.",
    ),
    (
        r"^\[Auto\] Starte Auto-Rip für (?P<count>\d+) Episoden "
        r"\(vorhandene werden übersprungen\)…$",
        r"[Auto] Starting Auto-Rip for \g<count> episodes (existing files will "
        r"be skipped)…",
    ),
    (
        r"^\[Auto\] Starte Auto-Rip für (?P<count>\d+) Episoden…$",
        r"[Auto] Starting Auto-Rip for \g<count> episodes…",
    ),
    (
        r"^\[Auto\] Alle Episoden dieser Disc erledigt "
        r"\((?P<count>\d+) bereits vorhanden, übersprungen\)\.$",
        r"[Auto] All episodes on this disc are complete (\g<count> already "
        r"existed and were skipped).",
    ),
    (
        r"^\[Auto\] Alle Episoden dieser Disc erledigt\.$",
        r"[Auto] All episodes on this disc are complete.",
    ),
    (
        r"^Disc ausgeworfen \((?P<drive>[^()]*)\)\.$",
        r"Disc ejected (\g<drive>).",
    ),
    (
        r"^Episode (?P<current>\d+)/(?P<total>\d+)$",
        r"Episode \g<current>/\g<total>",
    ),
    (
        r"^ · noch ca\. (?P<time>[\s\S]+)$",
        r" · about \g<time> remaining",
    ),
    (
        r"^\[Episode (?P<current>\d+)/(?P<total>\d+) · noch ca\. "
        r"(?P<episode_eta>[^\]]+)\]   (?P<phase>[\s\S]+?)   "
        r"(?P<percent>\d+)%   –   noch ca\. (?P<eta>[\s\S]+)$",
        r"[Episode \g<current>/\g<total> · about \g<episode_eta> remaining]   "
        r"\g<phase>   \g<percent>%   –   about \g<eta> remaining",
    ),
    (
        r"^\[Episode (?P<current>\d+)/(?P<total>\d+) · noch ca\. "
        r"(?P<episode_eta>[^\]]+)\]   (?P<phase>[\s\S]+)$",
        r"[Episode \g<current>/\g<total> · about \g<episode_eta> remaining]   "
        r"\g<phase>",
    ),
    (
        r"^(?P<phase>[\s\S]+?)   (?P<percent>\d+)%   –   noch ca\. "
        r"(?P<eta>[\s\S]+)$",
        r"\g<phase>   \g<percent>%   –   about \g<eta> remaining",
    ),
    (
        r"^(?P<phase>[\s\S]+?)   –   noch ca\. (?P<eta>[\s\S]+)$",
        r"\g<phase>   –   about \g<eta> remaining",
    ),
    (
        r"^\[FEHLER\] Rip-Start abgelehnt: (?P<error>[\s\S]+)$",
        r"[ERROR] Rip start rejected: \g<error>",
    ),
    (
        r"^Als Extra rippen nach:\n(?P<path>[\s\S]+)\n\nJetzt rippen\?$",
        r"Rip as an extra to:\n\g<path>\n\nRip now?",
    ),
    (
        r"^Starte Extra-Rip: (?P<name>[\s\S]+)$",
        r"Starting extra rip: \g<name>",
    ),
    (
        r"^(?P<count>\d+) Extra\(s\) als S00-Specials \(Staffel 00\) rippen\?"
        r"\n\nDie Audio-/Untertitelspuren werden je Extra automatisch gewählt\.$",
        r"Rip \g<count> extra(s) as S00 specials (Season 00)?\n\nAudio and "
        r"subtitle tracks will be selected automatically for each extra.",
    ),
    (
        r"^\[Specials\] Starte (?P<count>\d+) Extra\(s\) als S00…$",
        r"[Specials] Starting \g<count> extra(s) as S00…",
    ),
    (
        r"^\[Specials\] Starte S00E(?P<episode>\d{2}): (?P<name>[\s\S]+)$",
        r"[Specials] Starting S00E\g<episode>: \g<name>",
    ),
    (
        r"^\[Specials\] Fehler beim Start: (?P<error>[\s\S]+)$",
        r"[Specials] Start error: \g<error>",
    ),

    # Disc info and content identification.
    (
        r"^Konnte Infos nicht anzeigen: (?P<error>[\s\S]+)$",
        r"Could not display information: \g<error>",
    ),
    (
        r"^mkv-match wurde gestartet\. Die Weboberfläche öffnet sich gleich im "
        r"Browser \(http://localhost:8001\)\.\n\nScanne dort deinen Ausgabe-"
        r"Ordner:\n(?P<path>[\s\S]+?)\n\nDas Tool erkennt jede Folge am "
        r"gesprochenen Dialog \(Whisper\) und benennt sie korrekt – unabhängig "
        r"von Länge und Reihenfolge\.$",
        r"mkv-match has started. The web interface will open shortly in your "
        r"browser (http://localhost:8001).\n\nScan your output folder there:\n"
        r"\g<path>\n\nThe tool identifies each episode from spoken dialogue "
        r"(Whisper) and names it correctly, regardless of runtime or order.",
    ),
    (
        r"^\[Inhalt\] Prüfe Folgen per Gemini \((?P<model>[^()]*)\) in: "
        r"(?P<folder>[\s\S]+?) … das kann je nach Anzahl ein paar Minuten "
        r"dauern\.$",
        r"[Content] Checking episodes with Gemini (\g<model>) in: \g<folder> … "
        r"This may take a few minutes depending on the number of files.",
    ),
    (
        r"^\[Inhalt\] Keine Erkennung möglich: (?P<error>[\s\S]+)$",
        r"[Content] Identification failed: \g<error>",
    ),
    (
        r"^\[Inhalt\] (?P<usable>\d+) von (?P<total>\d+) Datei\(en\) erkannt\.$",
        r"[Content] Identified \g<usable> of \g<total> file(s).",
    ),
    (
        r"^\[Inhalt\] Anzeige-Fehler: (?P<error>[\s\S]+)$",
        r"[Content] Display error: \g<error>",
    ),
    (
        r"^\[Dialog\] Keine Reihenfolge-Stimme: Die Inhaltspruefung war nicht "
        r"vollstaendig/eindeutig \((?P<reason>[\s\S]+)\)\.$",
        r"[Dialogue] No order vote: the content check was incomplete or "
        r"ambiguous (\g<reason>).",
    ),
    (
        r"^\[Dialog\] Die Disc beginnt laut Inhalt bei Episode "
        r"(?P<detected>\d+); eingestellt war (?P<configured>\d+)\. Bitte "
        r"Episodenstart pruefen\.$",
        r"[Dialogue] Content indicates that the disc starts with episode "
        r"\g<detected>, but \g<configured> is configured. Check the starting "
        r"episode.",
    ),
    (
        r"^\[Dialog\] Vollstaendige Inhalts-Bijektion: "
        r"(?P<mapping>[\s\S]+)$",
        r"[Dialogue] Complete one-to-one content mapping: \g<mapping>",
    ),
    (
        r"^\[Dialog\] (?P<label>[\s\S]+?) ergibt (?P<order>[\s\S]+?), aber es "
        r"fehlt ein freigegebener, familien-stabiler Beweis\. Die Dritttool-"
        r"Konfidenz ist nicht kalibriert\. Deshalb wird nichts gesperrt, "
        r"gespeichert oder angelernt\.$",
        r"[Dialogue] \g<label> produces \g<order>, but no approved evidence "
        r"remains stable when any evidence family is omitted. The third-party "
        r"tool's confidence is not calibrated. Nothing will be locked, saved, "
        r"or learned from it.",
    ),
    (
        r"^✓ \[Dialog\] (?P<label>[\s\S]+?) und unabhaengige Disc-Belege "
        r"bestaetigen dieselbe vollstaendige Reihenfolge\. Sie wurde sicher "
        r"gemerkt\.$",
        r"✓ [Dialogue] \g<label> and independent disc evidence confirm the "
        r"same complete order. It was saved safely.",
    ),
    (
        r"^Erkannte Folgen für: (?P<series>[\s\S]+)$",
        r"Identified episodes for: \g<series>",
    ),
    (
        r"^Ordner: (?P<folder>[\s\S]+)$",
        r"Folder: \g<folder>",
    ),
    (
        r"^•  (?P<name>[\s\S]+?)   →   ⚠ Duplikat von "
        r"(?P<duplicate>[\s\S]+)$",
        r"•  \g<name>   →   ⚠ Duplicate of \g<duplicate>",
    ),
    (
        r"^•  (?P<name>[\s\S]+?)   →   ⚠ nicht erkannt$",
        r"•  \g<name>   →   ⚠ not identified",
    ),
    (
        r"^✓ (?P<name>[\s\S]+?)   →   "
        r"S(?P<season>\d{2})E(?P<episode>\d{2})   "
        r"\(Name passt bereits\)$",
        r"✓ \g<name>   →   S\g<season>E\g<episode>   "
        r"(name already matches)",
    ),
    (
        r"^Umbenennen anwenden \((?P<count>\d+)\)$",
        r"Apply Renaming (\g<count>)",
    ),
    (
        r"^\[Inhalt\] Umbenannt: (?P<source>[\s\S]+?) → "
        r"(?P<target>[\s\S]+)$",
        r"[Content] Renamed: \g<source> → \g<target>",
    ),
    (
        r"^(?P<count>\d+) Datei\(en\) umbenennen\?\n\nVorhandene Zieldateien "
        r"werden NICHT überschrieben\.$",
        r"Rename \g<count> file(s)?\n\nExisting destination files will NOT be "
        r"overwritten.",
    ),
    (
        r"^\[Inhalt\] Nicht umbenannt: (?P<name>[^:\r\n]+): "
        r"(?P<error>[\s\S]+)$",
        r"[Content] Not renamed: \g<name>: \g<error>",
    ),
    (
        r"^\[Inhalt\] Fehler bei (?P<path>[\s\S]+?): (?P<error>[\s\S]+)$",
        r"[Content] Error processing \g<path>: \g<error>",
    ),
    (
        r"^(?P<count>\d+) Datei\(en\) umbenannt\.$",
        r"Renamed \g<count> file(s).",
    ),
    (
        r"^\[Untertitel\] Keine eindeutige Vollzuordnung "
        r"\((?P<reason>[\s\S]+)\)\. Es wird nichts geraten oder gespeichert\.$",
        r"[Subtitles] No unambiguous full mapping (\g<reason>). Nothing will "
        r"be guessed or saved.",
    ),
    (
        r"^\[Menü\] Ergebnis verworfen – die gebundene Quelle ist nicht mehr "
        r"unverändert \((?P<reason>[\s\S]+)\)\.$",
        r"[Menu] Result discarded because the bound source is no longer "
        r"unchanged (\g<reason>).",
    ),
    (
        r"^(?P<count>\d+) Folgen gefunden – die Analyse dauert etwa "
        r"(?P<minimum>\d+)–(?P<maximum>\d+) Minuten im Hintergrund\. Trotzdem "
        r"starten\?$",
        r"\g<count> episodes found. Background analysis will take about "
        r"\g<minimum>–\g<maximum> minutes. Start anyway?",
    ),
    (
        r"^\[Vorschau\] Prüfe (?P<count>\d+) Folgen in: "
        r"(?P<folder>[\s\S]+?) … \(offline, dauert ein paar Minuten\)$",
        r"[Preview] Checking \g<count> episodes in: \g<folder> … (offline; "
        r"this will take a few minutes)",
    ),
    (
        r"^\[Vorschau\] Gefundene Abspiel-Reihenfolge: (?P<order>[\s\S]+)$",
        r"[Preview] Detected playback order: \g<order>",
    ),
    (
        r"^Gefundene Abspiel-Reihenfolge:\n\n(?P<order>[\s\S]+)$",
        r"Detected playback order:\n\n\g<order>",
    ),
    (
        r"^✓ \[Vorschau\] Kette bestätigt die Datei-Reihenfolge lückenlos: "
        r"(?P<order>[\s\S]+)$",
        r"✓ [Preview] Chain confirms the complete file order: \g<order>",
    ),
    (
        r"^✓ Die Vorschau-Kette bestätigt die Reihenfolge der Dateien "
        r"lückenlos:\n\n(?P<order>[\s\S]+)$",
        r"✓ The preview chain confirms the complete file order:\n\n\g<order>",
    ),
    (
        r"^⚠ \[Vorschau\] Kette widerspricht den Datei-namen! Dateien: "
        r"(?P<files>[\s\S]+?) – Kette: (?P<chain>[\s\S]+)$",
        r"⚠ [Preview] Chain conflicts with the file names. Files: \g<files>—"
        r"chain: \g<chain>",
    ),
    (
        r"^⚠ Die Vorschau-Kette widerspricht der Reihenfolge der Dateinamen!"
        r"\n\nDateien:\n(?P<files>[\s\S]+?)\n\nKette:\n"
        r"(?P<chain>[\s\S]+?)\n\nBitte per Vorschau/Inhaltsprüfung klären\.$",
        r"⚠ The preview chain conflicts with the file-name order!"
        r"\n\nFiles:\n\g<files>\n\nChain:\n\g<chain>\n\nResolve this with "
        r"a preview or content check.",
    ),
    (
        r"^⚠ \[Vorschau\] Die Vorschau-Kette widerspricht der gerippten "
        r"Reihenfolge! Gerippt: (?P<ripped>[\s\S]+?) – Kette: "
        r"(?P<chain>[\s\S]+)\. Bitte prüfen!$",
        r"⚠ [Preview] The preview chain conflicts with the ripped order. "
        r"Ripped: \g<ripped>—chain: \g<chain>. Check the order.",
    ),
    (
        r"^\[Vorschau\] Prüfe die Reihenfolge offline über die Nächste-Folge-"
        r"Vorschau \((?P<count>\d+) Folgen, dauert ein paar Minuten im "
        r"Hintergrund\)…$",
        r"[Preview] Checking the order offline using next-episode previews "
        r"(\g<count> episodes; this will take a few minutes in the background)…",
    ),
    (
        r"^⚠ \[Vorschau\] Die Vorschau-Kette widerspricht der gerippten "
        r"Reihenfolge! Gerippt: (?P<ripped>[\s\S]+?) – Vorschau: "
        r"(?P<preview>[\s\S]+)\. Bitte prüfen!$",
        r"⚠ [Preview] The preview chain conflicts with the ripped order. "
        r"Ripped: \g<ripped>—preview: \g<preview>. Check the order.",
    ),
    (
        r"^\[Anker\] Prüfe EINE Folge per Inhalt \((?P<name>[\s\S]+)\) – ein "
        r"Treffer bestätigt nur deren Episodennummer, nicht die relative "
        r"Reihenfolge der übrigen Dateien\.$",
        r"[Anchor] Checking ONE episode by content (\g<name>). A match confirms "
        r"only its episode number, not the relative order of the remaining "
        r"files.",
    ),
    (
        r"^\[Anker\] Prüfe EINE Folge per Untertitel-Timing "
        r"\((?P<name>[\s\S]+), ohne KI\) – ein Treffer bestätigt nur deren "
        r"Episodennummer\.$",
        r"[Anchor] Checking ONE episode by subtitle timing (\g<name>, without "
        r"AI). A match confirms only its episode number.",
    ),
    (
        r"^kein/zu kurzer Untertitel-Stream in der MKV "
        r"\((?P<count>\d+) Einblendungen\)$",
        r"no subtitle stream, or too few subtitles in the MKV "
        r"(\g<count> entries)",
    ),
    (
        r"^Untertitel-Timing \((?P<match>\d+)% Treffer, Gegenprobe "
        r"(?P<control>\d+)%\)$",
        r"Subtitle timing (\g<match>% match; control \g<control>%)",
    ),
    (
        r"^⚠ \[Anker\] Untertitel-Timing widerspricht: die Datei passt besser "
        r"zur NACHBAR-Episode \((?P<control>\d+)% vs\. (?P<match>\d+)%\) – die "
        r"Reihenfolge dieser Disc stimmt vermutlich nicht! Bitte prüfen "
        r"\(⋯ → „Folgen per Inhalt prüfen“\)\.$",
        r"⚠ [Anchor] Subtitle timing conflicts: the file matches the ADJACENT "
        r"episode better (\g<control>% vs. \g<match>%). This disc's order is "
        r"probably incorrect. Check it using ⋯ → “Verify Episodes by Content”.",
    ),
    (
        r"^\[Anker\] Inhaltsprüfung lieferte kein Ergebnis "
        r"\((?P<error>[\s\S]+)\) – Reihenfolge bleibt 'wahrscheinlich'\.$",
        r"[Anchor] The content check returned no result (\g<error>); the order "
        r"remains “likely.”",
    ),
    (
        r"^⚠ \[Anker\] Inhalt widerspricht! Erwartet "
        r"S(?P<expected_season>\d{2})E(?P<expected_episode>\d{2}), erkannt "
        r"S(?P<found_season>\d{2})E(?P<found_episode>\d{2}) – die Reihenfolge "
        r"dieser Disc stimmt vermutlich NICHT\. Prüfe jetzt alle Folgen…$",
        r"⚠ [Anchor] Content conflict. Expected S\g<expected_season>E"
        r"\g<expected_episode>, identified S\g<found_season>E"
        r"\g<found_episode>. This disc's order is probably INCORRECT. Check "
        r"all episodes now…",
    ),
    (
        r"^Anker S(?P<season>\d{2})E(?P<episode>\d{2}) passt\.$",
        r"Anchor S\g<season>E\g<episode> matches.",
    ),
    (
        r"^(?P<count>\d+) Episoden erkannt \((?P<minutes>[\s\S]+)\)\.\n\n"
        r"Die Datei wird EINMAL komplett gerippt und danach an diesen Grenzen "
        r"verlustfrei in einzelne Episoden geteilt\. Die Gesamtdatei bleibt "
        r"anschließend bewusst als Sicherheitskopie erhalten\.\n\nStarten\?$",
        r"\g<count> episodes detected (\g<minutes>).\n\nThe file will be ripped "
        r"once in full, then split losslessly into individual episodes at "
        r"these boundaries. The complete file will deliberately be retained "
        r"as a backup.\n\nStart?",
    ),
    (
        r"^Gefundenes Java:\n(?P<found>[^\r\n]+)\n\nAktuell eingetragen:\n"
        r"(?P<current>[^\r\n]+)\n\nSoll der gefundene Pfad eingetragen werden "
        r"\(überschreibt\)\?$",
        r"Detected Java:\n\g<found>\n\nCurrently configured:\n\g<current>\n\n"
        r"Use the detected path and overwrite the current value?",
    ),
    (
        r"^Gefundenes Java:\n(?P<found>[^\r\n]+)\n\nBei MakeMKV als „Custom "
        r"Java executable“ eintragen\?$",
        r"Detected Java:\n\g<found>\n\nSet this as MakeMKV's “Custom Java "
        r"executable”?",
    ),
    (
        r"^app_Java gesetzt auf:\n(?P<java>[\s\S]+?)\n\nGespeichert in:\n"
        r"(?P<settings>[\s\S]+?)\n\nBeim nächsten MakeMKV-Start steht der Pfad "
        r"im Reiter „Schutz“\.$",
        r"app_Java set to:\n\g<java>\n\nSaved in:\n\g<settings>\n\nThe path "
        r"will appear under the “Protection” tab the next time MakeMKV starts.",
    ),
    (
        r"^(?P<info>[\s\S]+?)\n\nGespeichert in:\n(?P<path>[\s\S]+?)\n\n"
        r"Beim nächsten MakeMKV-Start steht der Pfad im Reiter „Schutz“\.$",
        r"\g<info>\n\nSaved in:\n\g<path>\n\nThe path will appear under the "
        r"“Protection” tab the next time MakeMKV starts.",
    ),
    (
        r"^\[Aufteilen\] Rippe Gesamtdatei, teile danach in "
        r"(?P<count>\d+) Episoden…$",
        r"[Split] Ripping the complete file, then splitting it into "
        r"\g<count> episodes…",
    ),
    (
        r"^\[MakeMKV\] Custom-Java gesetzt: (?P<path>[\s\S]+)$",
        r"[MakeMKV] Custom Java set to: \g<path>",
    ),
    (
        r"^Fehler: (?P<error>[\s\S]+)$",
        r"Error: \g<error>",
    ),
    (
        r"^\[Aufteilen\] Fertig – (?P<message>[\s\S]+)\.$",
        r"[Split] Complete—\g<message>.",
    ),
    (
        r"^\[Aufteilen\] Fehlgeschlagen: (?P<message>[\s\S]+)$",
        r"[Split] Failed: \g<message>",
    ),
    (
        r"^Aufteilen fehlgeschlagen:\n(?P<message>[\s\S]+)$",
        r"Split failed:\n\g<message>",
    ),
    (
        r"^\[VLC\] Ergebnis-Vorschau: (?P<name>[\s\S]+)$",
        r"[VLC] Output preview: \g<name>",
    ),
    (
        r"^\[VLC\] Quelle in VLC geöffnet \((?P<target>[\s\S]+)\)\. Im VLC "
        r"unter „Wiedergabe → Titel“ die Episoden durchsehen\.$",
        r"[VLC] Source opened in VLC (\g<target>). In VLC, use Playback → "
        r"Title to review the episodes.",
    ),
    (
        r"^\[Virtuelles Menü\] Dialog konnte nicht geöffnet werden: "
        r"(?P<error>[\s\S]+)$",
        r"[Virtual Menu] Could not open the dialog: \g<error>",
    ),
    (
        r"^Die geführte Menüabfrage konnte nicht geöffnet werden\.\n\n"
        r"(?P<error>[\s\S]+)$",
        r"The guided menu check could not be opened.\n\n\g<error>",
    ),
    (
        r"^Titel (?P<title>\d+)$",
        r"Title \g<title>",
    ),
    (
        r"^\[Extras\] VLC spielt (?P<playlist>\d{5})\.mpls – das ist keiner "
        r"der aussortierten Extras \(evtl\. eine Folge oder Menü-Playlist\)\.$",
        r"[Extras] VLC is playing \g<playlist>.mpls, which is not one of the "
        r"filtered extras (it may be an episode or menu playlist).",
    ),
    (
        r"^\[Extras\] (?P<count>\d+) Extra-Name\(n\) für diese Disc "
        r"gespeichert\.$",
        r"[Extras] Saved \g<count> extra name(s) for this disc.",
    ),
    (
        r"^\[Extras\] Dialog-Fehler: (?P<error>[\s\S]+)$",
        r"[Extras] Dialog error: \g<error>",
    ),
    (
        r"^Hinweis: Der VLC-Notfall-Rip ist nur ein Behelf, wenn MakeMKV gar "
        r"nicht kann\. Er funktioniert v\. a\. bei DVDs; Blu-rays mit "
        r"Kopierschutz meist nicht, und es ist keine garantierte 1:1-Qualität\."
        r"\n\nQuelle: (?P<source>[\s\S]+?)\nZiel: (?P<target>[\s\S]+?)"
        r"\n\nTrotzdem versuchen\?$",
        r"Note: VLC emergency ripping is only a fallback when MakeMKV cannot "
        r"process the source at all. It works primarily with DVDs; it usually "
        r"does not work with copy-protected Blu-rays, and bit-for-bit quality "
        r"is not guaranteed.\n\nSource: \g<source>\nDestination: \g<target>"
        r"\n\nTry anyway?",
    ),
    (
        r"^\[VLC\] Notfall-Rip gestartet → (?P<name>[\s\S]+)$",
        r"[VLC] Emergency rip started → \g<name>",
    ),
    (
        r"^\[VLC\] Notfall-Rip fertig: (?P<name>[\s\S]+)$",
        r"[VLC] Emergency rip complete: \g<name>",
    ),
    (
        r"^\[VLC\] Notfall-Rip fehlgeschlagen: (?P<error>[\s\S]+)$",
        r"[VLC] Emergency rip failed: \g<error>",
    ),
    (
        r"^Die Folgen dieser Disc sind über die Struktur nicht sicher zu "
        r"unterscheiden\.\n\nDie sicherste Lösung ist die INHALTS-Erkennung: "
        r"Sie hört den Dialog jeder Folge und ordnet sie der richtigen Episode "
        r"zu – unabhängig von Länge und Reihenfolge\. Am besten NACH dem Rippen "
        r"auf dem Ausgabe-Ordner laufen lassen; sie benennt die Dateien dann "
        r"korrekt\.\n\nInhaltsprüfung \(Gemini\) jetzt öffnen\?$",
        r"The episodes on this disc cannot be distinguished safely from the "
        r"disc structure.\n\nThe safest solution is CONTENT identification. "
        r"It listens to each episode's dialogue and maps it to the correct "
        r"episode, regardless of runtime or order. Run it on the output folder "
        r"after ripping for best results; it will then name the files "
        r"correctly.\n\nOpen Content Verification (Gemini) now?",
    ),
    (
        r"^Die Folgen dieser Disc sind über die Struktur nicht sicher zu "
        r"unterscheiden\.\n\nDie sicherste Lösung ist die INHALTS-Erkennung: "
        r"Sie hört den Dialog jeder Folge und ordnet sie der richtigen Episode "
        r"zu – unabhängig von Länge und Reihenfolge\. Am besten NACH dem Rippen "
        r"auf dem Ausgabe-Ordner laufen lassen; sie benennt die Dateien dann "
        r"korrekt\.\n\nWhisper-Erkennung jetzt öffnen\?$",
        r"The episodes on this disc cannot be distinguished safely from the "
        r"disc structure.\n\nThe safest solution is CONTENT identification. "
        r"It listens to each episode's dialogue and maps it to the correct "
        r"episode, regardless of runtime or order. Run it on the output folder "
        r"after ripping for best results; it will then name the files "
        r"correctly.\n\nOpen Whisper identification now?",
    ),
    (
        r"^Die Reihenfolge stützt sich nur auf Playlist-Nummern\.\n\nDie "
        r"sicherste Lösung ist die INHALTS-Erkennung: Sie hört den Dialog jeder "
        r"Folge und ordnet sie der richtigen Episode zu – unabhängig von Länge "
        r"und Reihenfolge\. Am besten NACH dem Rippen auf dem Ausgabe-Ordner "
        r"laufen lassen; sie benennt die Dateien dann korrekt\.\n\n"
        r"Inhaltsprüfung \(Gemini\) jetzt öffnen\?$",
        r"The order is based only on playlist numbers.\n\nThe safest solution "
        r"is CONTENT identification. It listens to each episode's dialogue and "
        r"maps it to the correct episode, regardless of runtime or order. Run "
        r"it on the output folder after ripping for best results; it will then "
        r"name the files correctly.\n\nOpen Content Verification (Gemini) now?",
    ),
    (
        r"^Die Reihenfolge stützt sich nur auf Playlist-Nummern\.\n\nDie "
        r"sicherste Lösung ist die INHALTS-Erkennung: Sie hört den Dialog jeder "
        r"Folge und ordnet sie der richtigen Episode zu – unabhängig von Länge "
        r"und Reihenfolge\. Am besten NACH dem Rippen auf dem Ausgabe-Ordner "
        r"laufen lassen; sie benennt die Dateien dann korrekt\.\n\n"
        r"Whisper-Erkennung jetzt öffnen\?$",
        r"The order is based only on playlist numbers.\n\nThe safest solution "
        r"is CONTENT identification. It listens to each episode's dialogue and "
        r"maps it to the correct episode, regardless of runtime or order. Run "
        r"it on the output folder after ripping for best results; it will then "
        r"name the files correctly.\n\nOpen Whisper identification now?",
    ),
    (
        r"^Navigation gelesen \((?P<count>\d+) Playlists\), aber keine passt zu "
        r"den gefundenen Titeln\.\nReihenfolge laut Disc: "
        r"(?P<order>[\s\S]*)$",
        r"Read navigation (\g<count> playlists), but none matches the detected "
        r"titles.\nOrder reported by the disc: \g<order>",
    ),
    (
        r"^Titel (?P<number>\d+)\n(?P<playlist>\d{5})\.mpls$",
        r"Title \g<number>\n\g<playlist>.mpls",
    ),
    (
        r"^\[Navigation\] Reihenfolge aus Disc-Menü übernommen "
        r"\((?P<count>\d+) Titel\)\.$",
        r"[Navigation] Applied the order from the disc menu "
        r"(\g<count> titles).",
    ),
    (
        r"^\[Navigation\] Übernehmen fehlgeschlagen: (?P<error>[\s\S]+)$",
        r"[Navigation] Could not apply the order: \g<error>",
    ),
    (
        r"^\[Segment-Analyse\] (?P<count>\d+) Fake-Playlist\(s\) aus der "
        r"Titelliste entfernt \(Hauptfilm geschützt\)\.$",
        r"[Segment Analysis] Removed \g<count> fake playlist(s) from the title "
        r"list (main feature protected).",
    ),
    (
        r"^(?P<head>[★ ] \d{5}\.mpls\s+\d+:\d{2}\s+\d+ Seg\.\s+Seq\s+"
        r"\d+%\s+)\[echt\?\](?P<crown>[\s\S]*)$",
        r"\g<head>[real?]\g<crown>",
    ),
    (
        r"^Fakes aus Titelliste entfernen \((?P<count>\d+)\)$",
        r"Remove Fake Playlists from Title List (\g<count>)",
    ),
    (
        r"^\[Play-All\] Episodenreihenfolge aus der Disc-Play-All übernommen "
        r"\((?P<count>\d+) Episoden, noch nicht menschlich bestätigt\)\.$",
        r"[Play All] Applied episode order from the disc's Play All playlist "
        r"(\g<count> episodes; not yet confirmed by a person).",
    ),
    (
        r"^\[bdpl\] Auto-Reihenfolge übersprungen: (?P<error>[\s\S]+)$",
        r"[bdpl] Automatic ordering skipped: \g<error>",
    ),
    (
        r"^\[bdpl\] Reihenfolge automatisch vom Tool übernommen: "
        r"(?P<order>[\s\S]+)$",
        r"[bdpl] Applied the order automatically from the tool: \g<order>",
    ),
    (
        r"^\[bdpl\] Fehler: (?P<error>[\s\S]+)$",
        r"[bdpl] Error: \g<error>",
    ),
    (
        r"^bdpl meldete einen Fehler:\n\n(?P<error>[\s\S]+)$",
        r"bdpl reported an error:\n\n\g<error>",
    ),
    (
        r"^  \(davon (?P<count>\d+) Extra/keine Folge\)$",
        r"  (\g<count> are extras, not episodes)",
    ),
    (
        r"^   (?P<playlist>\d{5})\.mpls   –  Extra, keine Folge$",
        r"   \g<playlist>.mpls   –  extra, not an episode",
    ),
    (
        r"^✓ Reihenfolge der echten Folgen ist identisch\. bdpl hat nur "
        r"(?P<count>\d+) Extra\(s\) mitgezählt – die werden ignoriert\.$",
        r"✓ The actual episode order is identical. bdpl also counted "
        r"\g<count> extra(s), which will be ignored.",
    ),
    (
        r"^⚠ (?P<count>\d+) Unterschied\(e\) in der Folgen-Reihenfolge\. Prüfe "
        r"per Vorschau/VLC, welche stimmt\.$",
        r"⚠ \g<count> difference(s) in episode order. Use Preview or VLC to "
        r"determine which order is correct.",
    ),
    (
        r"^\[Vorschau\] Erzeuge Standbild aus Playlist "
        r"(?P<playlist>\d+) bei (?P<seconds>\d+)s…$",
        r"[Preview] Creating a still image from playlist \g<playlist> at "
        r"\g<seconds>s…",
    ),
    (
        r"^Bild wurde erzeugt:\n(?P<path>[\s\S]+?)\n\n"
        r"\(Anzeige fehlgeschlagen: (?P<error>[\s\S]+)\)$",
        r"Image created:\n\g<path>\n\n(Display failed: \g<error>)",
    ),
    (
        r"^'(?P<name>[\s\S]+)' ist (?P<actual>[\s\S]+?) lang, erwartet wären "
        r"~(?P<expected>[\s\S]+?)\. Die Datei könnte unvollständig sein\.$",
        r"'\g<name>' is \g<actual> long; expected approximately \g<expected>. "
        r"The file may be incomplete.",
    ),
    (
        r"^\[Verifikation\] ✓ Laufzeit ok \((?P<runtime>[\s\S]+)\)\.$",
        r"[Verification] ✓ Runtime is valid (\g<runtime>).",
    ),
    (
        r"^Audio (?P<actual>\d+)/(?P<expected>\d+)$",
        r"Audio \g<actual>/\g<expected>",
    ),
    (
        r"^Untertitel (?P<actual>\d+)/(?P<expected>\d+)$",
        r"Subtitles \g<actual>/\g<expected>",
    ),
    (
        r"^\[Verifikation\] ✓ Spuren ok \((?P<audio>\d+) Audio, "
        r"(?P<subtitles>\d+) Untertitel\)\.$",
        r"[Verification] ✓ Tracks are valid (\g<audio> audio, "
        r"\g<subtitles> subtitles).",
    ),
    (
        r"^Metadaten-Worker: (?P<error>[\s\S]+)$",
        r"Metadata worker: \g<error>",
    ),
    (
        r"^Metadaten-Worker nicht startbar: (?P<error>[\s\S]+)$",
        r"Could not start metadata worker: \g<error>",
    ),
    (
        r"^Metadaten-Plan nicht startbar: (?P<error>[\s\S]+)$",
        r"Could not start metadata plan: \g<error>",
    ),
    (
        r"^\[Details\] Finale Metadaten konnten nicht gespeichert werden: "
        r"(?P<error>[\s\S]+)$",
        r"[Details] Final metadata could not be saved: \g<error>",
    ),
    (
        r"^\[Spuren\] Fehlgeschlagen: (?P<error>[\s\S]+?); geplant, nicht "
        r"angewendet: (?P<planned>[\s\S]+)$",
        r"[Tracks] Failed: \g<error>; planned but not applied: \g<planned>",
    ),
    (
        r"^\[Spuren\] Fehlgeschlagen: (?P<error>[\s\S]+)$",
        r"[Tracks] Failed: \g<error>",
    ),
    (
        r"^\[Spuren\] (?P<message>[\s\S]+)$",
        r"[Tracks] \g<message>",
    ),
    (
        r"^\[Untertitel\] Abschluss-Hook: (?P<error>[\s\S]+)$",
        r"[Subtitles] Completion hook: \g<error>",
    ),
    (
        r"^\[Untertitel\] PGS→SRT-Fehler \(Exit (?P<code>-?\d+)\): "
        r"(?P<detail>[\s\S]+)$",
        r"[Subtitles] PGS→SRT error (exit \g<code>): \g<detail>",
    ),
    (
        r"^\[Untertitel\] PGS→SRT-Fehler: (?P<error>[\s\S]+)$",
        r"[Subtitles] PGS→SRT error: \g<error>",
    ),
    (
        r"^\[Untertitel\] PGS→SRT-Startfehler: (?P<error>[\s\S]+)$",
        r"[Subtitles] Could not start PGS→SRT: \g<error>",
    ),
    (
        r"^\[Nachbearbeitung\] Abschluss-Hook: (?P<error>[\s\S]+)$",
        r"[Post-Processing] Completion hook: \g<error>",
    ),
    (
        r"^Bitraten-Tags laufen im Hintergrund \((?P<size>[0-9.]+) GB lesen\) "
        r"– der nächste Rip startet sofort\.$",
        r"Bitrate tags are being generated in the background (reading "
        r"\g<size> GB); the next rip will start immediately.",
    ),
    (
        r"^\[WARN\] Bitraten-Tags fehlgeschlagen: (?P<error>[\s\S]+?) – die "
        r"Datei selbst ist ok\.$",
        r"[WARNING] Bitrate tags failed: \g<error>. The file itself is valid.",
    ),
    (
        r"^abgebrochen: (?P<error>[\s\S]+)$",
        r"canceled: \g<error>",
    ),
    (
        r"^\[Verifikation\] ⚠ Decode-Test: (?P<issues>[\s\S]+)$",
        r"[Verification] ⚠ Decode test: \g<issues>",
    ),
    (
        r"^Ausgabe nicht pruefbar: (?P<error>[\s\S]+)$",
        r"Output could not be verified: \g<error>",
    ),
    (
        r"^\[Nachbearbeitung\] Eingereiht \((?P<count>\d+)\): "
        r"(?P<name>[\s\S]+)$",
        r"[Post-Processing] Queued (\g<count>): \g<name>",
    ),
    (
        r"^\[Komprimieren\] (?P<name>[\s\S]+?) → (?P<codec>[^()\r\n]+) "
        r"\(HDR=ja\), CRF (?P<quality>[^,\r\n]+), Preset "
        r"(?P<preset>[\s\S]+?) … das dauert\.$",
        r"[Compress] \g<name> → \g<codec> (HDR=yes), CRF \g<quality>, Preset "
        r"\g<preset> … This will take a while.",
    ),
    (
        r"^\[Komprimieren\] (?P<name>[\s\S]+?) → (?P<codec>[^()\r\n]+) "
        r"\(HDR=nein\), CRF (?P<quality>[^,\r\n]+), Preset "
        r"(?P<preset>[\s\S]+?) … das dauert\.$",
        r"[Compress] \g<name> → \g<codec> (HDR=no), CRF \g<quality>, Preset "
        r"\g<preset> … This will take a while.",
    ),
    (
        r"^\[Komprimieren\] Fehlgeschlagen: (?P<error>[\s\S]+)$",
        r"[Compress] Failed: \g<error>",
    ),
    (
        r"^\[Komprimieren\] Ausgabe blieb separat "
        r"\((?P<path>[\s\S]+)\)$",
        r"[Compress] Output was kept as a separate file (\g<path>)",
    ),
    (
        r"^\[Komprimieren\] (?P<message>[\s\S]+?) "
        r"\((?P<path>[A-Za-z]:\\[\s\S]+)\)$",
        r"[Compress] \g<message> (\g<path>)",
    ),
    (
        r"^; Teilausgabe bleibt: (?P<path>[\s\S]+)$",
        r"; partial output retained: \g<path>",
    ),
    (
        r"^\[Lautheit\] Fehlgeschlagen: (?P<error>[\s\S]+)$",
        r"[Loudness] Failed: \g<error>",
    ),
    (
        r"^\[Lautheit\] Ausgabe blieb separat \((?P<path>[\s\S]+)\)$",
        r"[Loudness] Output was kept as a separate file (\g<path>)",
    ),
    (
        r"^\[Lautheit\] (?P<message>[\s\S]+?) "
        r"\((?P<path>[A-Za-z]:\\[\s\S]+)\)$",
        r"[Loudness] \g<message> (\g<path>)",
    ),
    (
        r"^\[Nachbearbeitung\] Fertig: komprimiert "
        r"(?P<before>\d+)→(?P<after>\d+) MB \(separate Datei\)$",
        r"[Post-Processing] Complete: compressed \g<before>→\g<after> MB "
        r"(separate file)",
    ),
    (
        r"^\[Nachbearbeitung\] Fertig: komprimiert "
        r"(?P<before>\d+)→(?P<after>\d+) MB$",
        r"[Post-Processing] Complete: compressed \g<before>→\g<after> MB",
    ),
    (
        r"^\[Nachbearbeitung\] Fertig: Lautstärke angeglichen "
        r"\(separate Datei\)$",
        r"[Post-Processing] Complete: loudness matched (separate file)",
    ),
    (
        r"^\[Nachbearbeitung\] Fertig: Lautstärke angeglichen$",
        r"[Post-Processing] Complete: loudness matched",
    ),
    (
        r"^\[Nachbearbeitung\] Fertig: komprimiert "
        r"(?P<before>\d+)→(?P<after>\d+) MB; Lautstärke angeglichen$",
        r"[Post-Processing] Complete: compressed \g<before>→\g<after> MB; "
        r"loudness matched",
    ),
    (
        r"^\[Nachbearbeitung\] Fertig: nichts geändert$",
        r"[Post-Processing] Complete: nothing changed",
    ),
    (
        r"^\[Nachbearbeitung\] Fertig: nichts geändert; Hinweise: "
        r"(?P<warnings>[\s\S]+)$",
        r"[Post-Processing] Complete: nothing changed; warnings: \g<warnings>",
    ),
    (
        r"^\[Nachbearbeitung\] Fertig: komprimiert "
        r"(?P<before>\d+)→(?P<after>\d+) MB; Hinweise: "
        r"(?P<warnings>[\s\S]+)$",
        r"[Post-Processing] Complete: compressed \g<before>→\g<after> MB; "
        r"warnings: \g<warnings>",
    ),
    (
        r"^\[Nachbearbeitung\] Fertig: Lautstärke angeglichen; Hinweise: "
        r"(?P<warnings>[\s\S]+)$",
        r"[Post-Processing] Complete: loudness matched; warnings: \g<warnings>",
    ),
    (
        r"^(?P<name>[^:\r\n]+): nichts geändert$",
        r"\g<name>: nothing changed",
    ),
    (
        r"^(?P<name>[^:\r\n]+): komprimiert "
        r"(?P<before>\d+)→(?P<after>\d+) MB$",
        r"\g<name>: compressed \g<before>→\g<after> MB",
    ),
    (
        r"^(?P<name>[^:\r\n]+): komprimiert "
        r"(?P<before>\d+)→(?P<after>\d+) MB \(separate Datei\)$",
        r"\g<name>: compressed \g<before>→\g<after> MB (separate file)",
    ),
    (
        r"^(?P<name>[^:\r\n]+): Lautstärke angeglichen$",
        r"\g<name>: loudness matched",
    ),
    (
        r"^(?P<name>[^:\r\n]+): Lautstärke angeglichen "
        r"\(separate Datei\)$",
        r"\g<name>: loudness matched (separate file)",
    ),
    (
        r"^(?P<name>[^:\r\n]+): (?P<result>[\s\S]+?); Hinweise: "
        r"(?P<warnings>[\s\S]+)$",
        r"\g<name>: \g<result>; warnings: \g<warnings>",
    ),
    (
        r"^\[Nachbearbeitung\] Abbruch: (?P<error>[\s\S]+)$",
        r"[Post-Processing] Canceled: \g<error>",
    ),
    (
        r"^\[Nachbearbeitung\] Fertig: (?P<result>[\s\S]+)$",
        r"[Post-Processing] Complete: \g<result>",
    ),
    (
        r"^\[Nachbearbeitung\] Quelle fehlt, übersprungen: "
        r"(?P<name>[\s\S]+)$",
        r"[Post-Processing] Source is missing; skipped: \g<name>",
    ),
    (
        r"^\[Nachbearbeitung\] Warteschlange: (?P<error>[\s\S]+)$",
        r"[Post-Processing] Queue: \g<error>",
    ),
    (
        r"^(?P<count>\d+) Audiodatei\(en\) hinzufügen zu: "
        r"(?P<name>[\s\S]+)$",
        r"Add \g<count> audio file(s) to: \g<name>",
    ),
    # Audio addition and contact sheets.
    (
        r"^\[Audio\] Füge (?P<count>\d+) Spur\(en\) zu "
        r"(?P<name>[\s\S]+) hinzu …$",
        r"[Audio] Adding \g<count> track(s) to \g<name> …",
    ),
    (
        r"^\[Audio\] (?P<name>[\s\S]+?): Versatz (?P<delay>[+-]\d+) ms "
        r"\(Sicherheit (?P<confidence>[0-9.]+)\)$",
        r"[Audio] \g<name>: offset \g<delay> ms (confidence \g<confidence>)",
    ),
    (
        r"^\[Audio\] ⚠ (?P<name>[\s\S]+?): geringe Sync-Sicherheit – bitte "
        r"kurz prüfen\.$",
        r"[Audio] ⚠ \g<name>: low sync confidence—perform a quick check.",
    ),
    (
        r"^\[Audio\] (?P<name>[\s\S]+?): Auto-Sync nicht möglich "
        r"\(Delay 0\)\.$",
        r"[Audio] \g<name>: automatic sync unavailable (offset 0).",
    ),
    (
        r"^\[Audio\] Geprüft fertig: (?P<name>[\s\S]+?) "
        r"\(\+(?P<count>\d+) Spur\(en\)\)\.$",
        r"[Audio] Verified and complete: \g<name> (+\g<count> track(s)).",
    ),
    (
        r"^\[Audio\] Hinweis: (?P<message>[\s\S]+)$",
        r"[Audio] Note: \g<message>",
    ),
    (
        r"^Ausgabe bewahrt: (?P<name>[\s\S]+)$",
        r"Output retained: \g<name>",
    ),
    (
        r"^Original bewahrt: (?P<name>[\s\S]+)$",
        r"Original retained: \g<name>",
    ),
    (
        r"^\[Audio\] Sicher abgebrochen: (?P<error>[\s\S]+?); Ausgabe "
        r"bewahrt: (?P<output>[\s\S]+?); Original bewahrt: "
        r"(?P<original>[\s\S]+)$",
        r"[Audio] Canceled safely: \g<error>; output retained: \g<output>; "
        r"original retained: \g<original>",
    ),
    (
        r"^\[Audio\] Sicher abgebrochen: (?P<error>[\s\S]+?); Ausgabe "
        r"bewahrt: (?P<output>[\s\S]+)$",
        r"[Audio] Canceled safely: \g<error>; output retained: \g<output>",
    ),
    (
        r"^\[Audio\] Sicher abgebrochen: (?P<error>[\s\S]+?); Original "
        r"bewahrt: (?P<original>[\s\S]+)$",
        r"[Audio] Canceled safely: \g<error>; original retained: \g<original>",
    ),
    (
        r"^\[Audio\] Sicher abgebrochen: (?P<error>[\s\S]+)$",
        r"[Audio] Canceled safely: \g<error>",
    ),
    (
        r"^\[Audio\] Abbruch: (?P<error>[\s\S]+)$",
        r"[Audio] Canceled: \g<error>",
    ),
    (
        r"^\[Audio\] Worker nicht startbar: (?P<error>[\s\S]+)$",
        r"[Audio] Could not start worker: \g<error>",
    ),
    (
        r"^(?P<name>[^:\r\n]+): \+(?P<count>\d+) Spur\(en\)$",
        r"\g<name>: +\g<count> track(s)",
    ),
    (
        r"^Erzeuge (?P<count>\d+) Standbilder… \(läuft im Hintergrund, kann "
        r"etwas dauern\)$",
        r"Creating \g<count> still images… (running in the background; this "
        r"may take a while)",
    ),
    (
        r"^(?P<done>\d+)/(?P<total>\d+) Standbilder erzeugt…$",
        r"Created \g<done>/\g<total> still images…",
    ),
    (
        r"^Fertig: (?P<done>\d+)/(?P<total>\d+) Standbilder\.$",
        r"Complete: \g<done>/\g<total> still images.",
    ),
    (
        r"^   –   noch ca\. (?P<time>[\s\S]+)$",
        r"   –   about \g<time> remaining",
    ),
    (
        r"^Untertitel nachgeladen: (?P<count>\d+) "
        r"\((?P<message>[\s\S]+)\)$",
        r"Downloaded subtitles: \g<count> (\g<message>)",
    ),
    (
        r"^Untertitel: (?P<message>[\s\S]+)$",
        r"Subtitles: \g<message>",
    ),
    (
        r"^Untertitel-Hook übersprungen: (?P<error>[\s\S]+)$",
        r"Subtitle hook skipped: \g<error>",
    ),

    # Final rip result and automatic continuation.
    (
        r"^\[Wiederholung\] Rip fehlgeschlagen \((?P<error>[\s\S]*)\) – "
        r"versuche es automatisch noch einmal…$",
        r"[Retry] Rip failed (\g<error>); trying again automatically…",
    ),
    (
        r"^\[FEHLER\] Rip gescheitert \(auch nach Wiederholung\): "
        r"(?P<error>[\s\S]+)$",
        r"[ERROR] Rip failed even after retry: \g<error>",
    ),
    (
        r"^\[RETTUNG\] Die nicht als Ziel freigegebene Pruefdatei wurde nicht "
        r"geloescht: (?P<path>[\s\S]+)$",
        r"[RECOVERY] The verification file that was not approved as the "
        r"destination was retained: \g<path>",
    ),
    (
        r"^Extra fertig: (?P<name>[\s\S]+)$",
        r"Extra complete: \g<name>",
    ),
    (
        r"^\[Details\] Extra-Metadaten: (?P<error>[\s\S]+)$",
        r"[Details] Extra metadata: \g<error>",
    ),
    (
        r"^\[Specials\] Fertig: (?P<name>[\s\S]+)$",
        r"[Specials] Complete: \g<name>",
    ),
    (
        r"^\[Details\] Special-Metadaten: (?P<error>[\s\S]+)$",
        r"[Details] Special metadata: \g<error>",
    ),
    (
        r"^Rip abgeschlossen: (?P<name>[\s\S]+)$",
        r"Rip complete: \g<name>",
    ),
    (
        r"^(?P<count>\d+) Episoden$",
        r"\g<count> episodes",
    ),
    (
        r"^\[Details\] Metadaten konnten nicht gespeichert werden: "
        r"(?P<error>[\s\S]+)$",
        r"[Details] Metadata could not be saved: \g<error>",
    ),
    (
        r"^Details gespeichert \((?P<count>\d+) Felder\): "
        r"(?P<fields>[\s\S]+)$",
        r"Saved details (\g<count> fields): \g<fields>",
    ),
    (
        r"^Virtuelle ISO ausgeworfen \((?P<drive>[^()]*)\)\.$",
        r"Virtual ISO ejected (\g<drive>).",
    ),
    (
        r"^\[Auto\] Nächste Episode… Episode (?P<current>\d+)/"
        r"(?P<total>\d+) · noch ca\. (?P<time>[\s\S]+)$",
        r"[Auto] Next episode… Episode \g<current>/\g<total> · about "
        r"\g<time> remaining",
    ),
    (
        r"^\[Auto\] Nächste Episode… (?P<note>[\s\S]+)$",
        r"[Auto] Next episode… \g<note>",
    ),
    (
        r"^ \((?P<count>\d+) bereits vorhanden, übersprungen\)$",
        r" (\g<count> already existed and were skipped)",
    ),
    (
        r"^\[Auto\] Alle Episoden dieser Disc fertig "
        r"\((?P<count>\d+) bereits vorhanden, übersprungen\)!$",
        r"[Auto] All episodes on this disc are complete (\g<count> already "
        r"existed and were skipped)!",
    ),
    (
        r"^\[Auto\] Alle Episoden dieser Disc fertig!$",
        r"[Auto] All episodes on this disc are complete!",
    ),
    (
        r"^Alle Episoden gerippt: (?P<folder>[\s\S]+)$",
        r"All episodes ripped: \g<folder>",
    ),
    (
        r"^Bitte Disc (?P<disc>\d+) einlegen…$",
        r"Insert disc \g<disc>…",
    ),
    (
        r"^Warte auf Disc (?P<disc>\d+) – Episode startet bei "
        r"(?P<episode>\d+)$",
        r"Waiting for disc \g<disc>—starts with episode \g<episode>",
    ),

    # Eject, folders, and processed-disc history.
    (
        r"^Auswerfen fehlgeschlagen \((?P<drive>[^()]*)\) – Laufwerk in "
        r"Benutzung\? \(Rip/Scan läuft, Explorer-Fenster offen\?\)$",
        r"Eject failed (\g<drive>). The drive may be in use by a running rip "
        r"or scan, or by an open Explorer window.",
    ),
    (
        r"^\[ISO\] Ausgeworfen \(war nicht gemountet\) – aus der "
        r"Laufwerksliste entfernt, Ansicht geleert\.$",
        r"[ISO] Ejected (was not mounted)—removed from the drive list and "
        r"cleared the view.",
    ),
    (
        r"^\[ISO\] Ausgeworfen – aus der Laufwerksliste entfernt, Ansicht "
        r"geleert\.$",
        r"[ISO] Ejected—removed from the drive list and cleared the view.",
    ),
    (
        r"^Diese Blu-rays/DVDs hast du schon bearbeitet "
        r"\((?P<count>\d+) Stück\)\.\n✓ = von dir selbst bestätigt "
        r"\(VLC/manuell\) → keine automatische Gemini-Prüfung mehr\.\n$",
        r"You have already processed these Blu-rays and DVDs "
        r"(\g<count> total).\n✓ = confirmed by you in VLC or manually; "
        r"automatic Gemini checks are no longer needed.\n",
    ),
    (
        r"^Datei: (?P<path>[\s\S]+)$",
        r"File: \g<path>",
    ),

    # TheDiscDb contribution and upload.
    (
        r"^Beitrag: (?P<name>[\s\S]+?) – Staffel (?P<season>\d+), Disc "
        r"(?P<disc>\d+)$",
        r"Contribution: \g<name>—Season \g<season>, Disc \g<disc>",
    ),
    (
        r"^wird zum Ordner „season-(?P<season>\d+)-blu-ray“$",
        r"Will use the folder “season-\g<season>-blu-ray”",
    ),
    (
        r"^Erzeugt: metadata\.json · release\.json · "
        r"disc(?P<disc1>\d{2})\.json \(mit ContentHash\) · "
        r"disc(?P<disc2>\d{2})-summary\.txt · cover\.jpg · tmdb\.json\n"
        r"Vollständiger Eintrag – kein Zusatztool nötig\. "
        r"\(GlobalDiscId vergibt der TheDiscDb-Server\.\)$",
        r"Creates: metadata.json · release.json · disc\g<disc1>.json (with "
        r"ContentHash) · disc\g<disc2>-summary.txt · cover.jpg · tmdb.json\n"
        r"Complete entry—no additional tool required. (TheDiscDb assigns the "
        r"GlobalDiscId.)",
    ),
    (
        r"^\[TheDiscDb\] Lokal gespeichert → (?P<path>[\s\S]+)$",
        r"[TheDiscDb] Saved locally → \g<path>",
    ),
    (
        r"^Beitrag lokal gespeichert:\n(?P<path>[\s\S]+?)\n\nOrdner öffnen\?$",
        r"Contribution saved locally:\n\g<path>\n\nOpen the folder?",
    ),
    (
        r"^\[TheDiscDb\] Dialog-Fehler: (?P<error>[\s\S]+)$",
        r"[TheDiscDb] Dialog error: \g<error>",
    ),
    (
        r"^\[TheDiscDb\] Beitrag exportiert \((?P<count>\d+) Folgen\) → "
        r"(?P<folder>[\s\S]+)$",
        r"[TheDiscDb] Exported contribution (\g<count> episodes) → \g<folder>",
    ),
    (
        r"^So reichst du diesen Beitrag bei TheDiscDb ein\n"
        r"===============================================\n\n"
        r"Voraussetzung: ein \(kostenloses\) GitHub-Konto\.\n\n"
        r"1\. Gehe zu  https://github\.com/TheDiscDb/data\n"
        r"2\. Klicke oben rechts auf 'Fork' \(erstellt deine eigene Kopie\)\.\n"
        r"3\. In deinem Fork: navigiere in den Ordner  data/series/\n"
        r"4\. Lade die Dateien aus diesem Ordner an die passende Stelle:\n"
        r"     data/series/(?P<series>[^\r\n]+)/metadata\.json\n"
        r"     data/series/(?P=series)/(?P<release>[^\r\n]+)/release\.json\n"
        r"     data/series/(?P=series)/(?P=release)/disc"
        r"(?P<disc>\d{2})\.json\n"
        r"   \(Existiert die Serie schon, NUR die disc(?P=disc)\.json in den\n"
        r"    passenden Release-Ordner legen\.\)\n"
        r"5\. Committe die Änderung und klicke 'Contribute' -> "
        r"'Open pull request'\.\n"
        r"6\. Kurz beschreiben \(welche Disc\) und absenden\. Die Betreiber "
        r"prüfen\n"
        r"   und übernehmen es dann\.\n\n"
        r"Fertig – danach findet jeder mit dieser Disc die Reihenfolge "
        r"automatisch\.\n"
        r"Es werden nur die Zuordnungen geteilt, keine Videos, keine "
        r"persönlichen Daten\.\n$",
        r"How to submit this contribution to TheDiscDb\n"
        r"=============================================\n\n"
        r"Requirement: a free GitHub account.\n\n"
        r"1. Go to  https://github.com/TheDiscDb/data\n"
        r"2. Select “Fork” in the upper-right corner to create your own copy.\n"
        r"3. In your fork, navigate to  data/series/\n"
        r"4. Upload the files from this folder to the matching location:\n"
        r"     data/series/\g<series>/metadata.json\n"
        r"     data/series/\g<series>/\g<release>/release.json\n"
        r"     data/series/\g<series>/\g<release>/disc\g<disc>.json\n"
        r"   (If the series already exists, add ONLY disc\g<disc>.json to the\n"
        r"    matching release folder.)\n"
        r"5. Commit the change, then select “Contribute” → "
        r"“Open pull request.”\n"
        r"6. Briefly describe the disc and submit it. The maintainers will\n"
        r"   review and merge it.\n\n"
        r"Done. Afterward, anyone with this disc can detect the order "
        r"automatically.\n"
        r"Only mappings are shared—never videos or personal data.\n",
    ),
    (
        r"^Disc (?P<disc>\d+)$",
        r"Disc \g<disc>",
    ),
    (
        r"^Ordner erstellt \(im TheDiscDb-Format\):\n"
        r"(?P<base>[\s\S]+?)\n\nEnthält:\n"
        r"• (?P<series>[^\r\n]+)/metadata\.json\n"
        r"• (?P=series)/(?P<release>[^\r\n]+)/disc(?P<disc>\d{2})\.json "
        r"\((?P<count>\d+) Folgen\)\n"
        r"• ANLEITUNG\.txt \(Schritt für Schritt zum Einreichen\)\n\n"
        r"Kurz: github\.com/TheDiscDb/data forken, Dateien einfügen, "
        r"Pull-Request öffnen\. Details in der ANLEITUNG\.\n\n"
        r"Ordner jetzt öffnen\?$",
        r"Folder created in TheDiscDb format:\n\g<base>\n\nContains:\n"
        r"• \g<series>/metadata.json\n"
        r"• \g<series>/\g<release>/disc\g<disc>.json (\g<count> episodes)\n"
        r"• ANLEITUNG.txt (step-by-step submission instructions)\n\n"
        r"In short: fork github.com/TheDiscDb/data, add the files, and open a "
        r"pull request. See ANLEITUNG.txt for details.\n\nOpen the folder now?",
    ),
    (
        r"^Jetzt direkt über deinen GitHub-Account hochladen\?\n\nDas Programm "
        r"forkt TheDiscDb/data, lädt NUR die nötigen Dateien hoch "
        r"\((?P<count>\d+) Folgen\) und öffnet einen öffentlichen Pull-Request\."
        r"\n\nNein = nur der lokale Ordner \(manuell hochladen\)\.$",
        r"Upload directly through your GitHub account now?\n\nUltra will fork "
        r"TheDiscDb/data, upload ONLY the required files (\g<count> episodes), "
        r"and open a public pull request.\n\nNo = create only the local folder "
        r"for manual upload.",
    ),
    (
        r"^\[TheDiscDb\] ✓ Pull-Request geöffnet: (?P<url>[\s\S]+)$",
        r"[TheDiscDb] ✓ Pull request opened: \g<url>",
    ),
    (
        r"^Fertig! Dein Beitrag ist hochgeladen und der Pull-Request ist "
        r"offen:\n\n(?P<url>[\s\S]+?)\n\nIm Browser öffnen\?$",
        r"Complete. Your contribution was uploaded and the pull request is "
        r"open:\n\n\g<url>\n\nOpen it in your browser?",
    ),
    (
        r"^\[TheDiscDb\] Upload fehlgeschlagen: (?P<error>[\s\S]+)$",
        r"[TheDiscDb] Upload failed: \g<error>",
    ),

    # Drive information and crash recovery.
    (
        r"^\[Laufwerk\] (?P<model>[\s\S]+)$",
        r"[Drive] \g<model>",
    ),
    (
        r"^Modell:    (?P<model>[^\r\n]+)\n"
        r"Firmware:  (?P<firmware>[^\r\n]+)\n"
        r"MakeMKV:   (?P<version>[^\r\n]+)\n"
        r"LibreDrive: nicht ermittelbar – am zuverlässigsten mit eingelegter "
        r"Disc erneut abfragen\.\n\n"
        r"— Wichtig zum „Treiber“ —\n"
        r"Für optische Laufwerke gibt es KEINEN besseren Windows-Treiber "
        r"\(Windows nutzt den generischen\)\. Entscheidend ist LibreDrive – "
        r"das ist KEIN separater Download, sondern steckt in MakeMKV\.\n\n"
        r"LibreDrive aktualisieren = MakeMKV aktualisieren:\n"
        r"• Neueste MakeMKV-Version installieren \(bringt die aktuellste "
        r"LibreDrive-/AACS-Laufzeit mit\)\.\n"
        r"• Der kostenlose Beta-Key läuft alle ~60 Tage ab – bei Lizenz-"
        r"Meldungen den aktuellen Key von makemkv\.com holen und in den "
        r"Einstellungen eintragen\.\n\n"
        r"Dein Laufwerk ist ein von der Ripping-Community empfohlenes Modell – "
        r"für schwache externe/Slim-Laufwerke hilft zusätzlich "
        r"„Laufwerks-Tempo: Schonend“ in den Einstellungen\.$",
        r"Model:     \g<model>\n"
        r"Firmware:  \g<firmware>\n"
        r"MakeMKV:   \g<version>\n"
        r"LibreDrive: status unavailable. For the most reliable result, insert "
        r"a disc and query again.\n\n"
        r"— About Drivers —\n"
        r"There is no better Windows driver for optical drives; Windows uses "
        r"its generic driver. LibreDrive is what matters. It is NOT a separate "
        r"download; it is built into MakeMKV.\n\n"
        r"To update LibreDrive, update MakeMKV:\n"
        r"• Install the latest MakeMKV version, which includes the latest "
        r"LibreDrive and AACS runtime.\n"
        r"• The free beta key expires about every 60 days. If a license "
        r"message appears, get the current key from makemkv.com and enter it "
        r"in Settings.\n\n"
        r"Your drive is a model recommended by the ripping community. For "
        r"lower-powered external or slim drives, the “Drive Speed: Gentle” "
        r"setting may also help.",
    ),
    (
        r"^Modell:    (?P<model>[^\r\n]+)\n"
        r"Firmware:  (?P<firmware>[^\r\n]+)\n"
        r"MakeMKV:   (?P<version>[^\r\n]+)\n"
        r"✓ LibreDrive: aktiv \(von MakeMKV gemeldet\)\n\n"
        r"— Wichtig zum „Treiber“ —\n"
        r"Für optische Laufwerke gibt es KEINEN besseren Windows-Treiber "
        r"\(Windows nutzt den generischen\)\. Entscheidend ist LibreDrive – "
        r"das ist KEIN separater Download, sondern steckt in MakeMKV\.\n\n"
        r"LibreDrive aktualisieren = MakeMKV aktualisieren:\n"
        r"• Neueste MakeMKV-Version installieren \(bringt die aktuellste "
        r"LibreDrive-/AACS-Laufzeit mit\)\.\n"
        r"• Der kostenlose Beta-Key läuft alle ~60 Tage ab – bei Lizenz-"
        r"Meldungen den aktuellen Key von makemkv\.com holen und in den "
        r"Einstellungen eintragen\.\n\n"
        r"Dein Laufwerk ist ein von der Ripping-Community empfohlenes Modell – "
        r"für schwache externe/Slim-Laufwerke hilft zusätzlich "
        r"„Laufwerks-Tempo: Schonend“ in den Einstellungen\.$",
        r"Model:     \g<model>\n"
        r"Firmware:  \g<firmware>\n"
        r"MakeMKV:   \g<version>\n"
        r"✓ LibreDrive: active (reported by MakeMKV)\n\n"
        r"— About Drivers —\n"
        r"There is no better Windows driver for optical drives; Windows uses "
        r"its generic driver. LibreDrive is what matters. It is NOT a separate "
        r"download; it is built into MakeMKV.\n\n"
        r"To update LibreDrive, update MakeMKV:\n"
        r"• Install the latest MakeMKV version, which includes the latest "
        r"LibreDrive and AACS runtime.\n"
        r"• The free beta key expires about every 60 days. If a license "
        r"message appears, get the current key from makemkv.com and enter it "
        r"in Settings.\n\n"
        r"Your drive is a model recommended by the ripping community. For "
        r"lower-powered external or slim drives, the “Drive Speed: Gentle” "
        r"setting may also help.",
    ),
    (
        r"^Modell:    (?P<model>[^\r\n]+)\n"
        r"Firmware:  (?P<firmware>[^\r\n]+)\n"
        r"MakeMKV:   (?P<version>[^\r\n]+)\n"
        r"(?P<libre>[^\r\n]+)\n\n"
        r"— Wichtig zum „Treiber“ —\n"
        r"Für optische Laufwerke gibt es KEINEN besseren Windows-Treiber "
        r"\(Windows nutzt den generischen\)\. Entscheidend ist LibreDrive – "
        r"das ist KEIN separater Download, sondern steckt in MakeMKV\.\n\n"
        r"LibreDrive aktualisieren = MakeMKV aktualisieren:\n"
        r"• Neueste MakeMKV-Version installieren \(bringt die aktuellste "
        r"LibreDrive-/AACS-Laufzeit mit\)\.\n"
        r"• Der kostenlose Beta-Key läuft alle ~60 Tage ab – bei Lizenz-"
        r"Meldungen den aktuellen Key von makemkv\.com holen und in den "
        r"Einstellungen eintragen\.\n\n"
        r"Dein Laufwerk ist ein von der Ripping-Community empfohlenes Modell – "
        r"für schwache externe/Slim-Laufwerke hilft zusätzlich "
        r"„Laufwerks-Tempo: Schonend“ in den Einstellungen\.$",
        r"Model:     \g<model>\n"
        r"Firmware:  \g<firmware>\n"
        r"MakeMKV:   \g<version>\n"
        r"\g<libre>\n\n"
        r"— About Drivers —\n"
        r"There is no better Windows driver for optical drives; Windows uses "
        r"its generic driver. LibreDrive is what matters. It is NOT a separate "
        r"download; it is built into MakeMKV.\n\n"
        r"To update LibreDrive, update MakeMKV:\n"
        r"• Install the latest MakeMKV version, which includes the latest "
        r"LibreDrive and AACS runtime.\n"
        r"• The free beta key expires about every 60 days. If a license "
        r"message appears, get the current key from makemkv.com and enter it "
        r"in Settings.\n\n"
        r"Your drive is a model recommended by the ripping community. For "
        r"lower-powered external or slim drives, the “Drive Speed: Gentle” "
        r"setting may also help.",
    ),
    (
        r"^Konnte die Logdatei nicht öffnen: (?P<error>[\s\S]+)$",
        r"Could not open the log file: \g<error>",
    ),
    (
        r"^Konnte die Laufwerks-Info nicht abfragen\.\n\n"
        r"(?P<error>[\s\S]+?)\n\nTipp: Eine Disc einlegen und erneut "
        r"versuchen\.$",
        r"Could not retrieve drive information.\n\n\g<error>\n\nTip: insert a "
        r"disc and try again.",
    ),
    (
        r"^\[Recovery\] Nicht ausführbar: (?P<error>[\s\S]+)$",
        r"[Recovery] Could not run: \g<error>",
    ),
    (
        r"^Beim letzten Start wurde ein Rip unterbrochen:\n"
        r"(?P<output>[\s\S]+?)\n\nErneut versuchen\? \(Vorhandene "
        r"MKV-Arbeitsdaten werden als Recovery-Dateien gesichert\.\)$",
        r"A rip was interrupted during the previous session:\n"
        r"\g<output>\n\nTry again? Existing MKV work data will be preserved as "
        r"recovery files.",
    ),
    (
        r"^Arbeitsverzeichnis nicht sicherbar: (?P<path>[\s\S]+)$",
        r"Could not preserve work directory: \g<path>",
    ),
    (
        r"^\[Recovery\] Gesamtes Arbeitsverzeichnis gesichert: "
        r"(?P<name>[\s\S]+)$",
        r"[Recovery] Preserved the complete work directory: \g<name>",
    ),
    (
        r"^\[Recovery\] Unsicherer Temp-Pfad nicht entfernt: "
        r"(?P<path>[\s\S]+)$",
        r"[Recovery] Unsafe temporary path was not removed: \g<path>",
    ),
    (
        r"^\[Recovery\] Unsicherer Partial-Pfad nicht verändert: "
        r"(?P<path>[\s\S]+)$",
        r"[Recovery] Unsafe partial-output path was not changed: \g<path>",
    ),
    (
        r"^Teilausgabe nicht sicherbar: (?P<path>[\s\S]+)$",
        r"Could not preserve partial output: \g<path>",
    ),
    (
        r"^\[Recovery\] MKV-Teilausgabe gesichert: (?P<name>[\s\S]+)$",
        r"[Recovery] Preserved partial MKV output: \g<name>",
    ),
    (
        r"^Alte Teilausgabe nicht sicherbar: (?P<path>[\s\S]+)$",
        r"Could not preserve old partial output: \g<path>",
    ),
    (
        r"^\[Recovery\] Unsichere alte Teildatei gesichert als "
        r"(?P<name>[\s\S]+)\.$",
        r"[Recovery] Preserved unsafe old partial file as \g<name>.",
    ),
    (
        r"^Originaldatei nicht restaurierbar: (?P<path>[\s\S]+)$",
        r"Could not restore original file: \g<path>",
    ),
    (
        r"^Original-Backup nicht sicherbar: (?P<path>[\s\S]+)$",
        r"Could not preserve original backup: \g<path>",
    ),
    (
        r"^\[Recovery\] Bisherige Zieldatei sichtbar gesichert: "
        r"(?P<name>[\s\S]+)$",
        r"[Recovery] Preserved the previous destination file visibly as: "
        r"\g<name>",
    ),
    (
        r"^\[Recovery\] Settings-Restore fehlgeschlagen: "
        r"(?P<error>[\s\S]+)$",
        r"[Recovery] Settings restore failed: \g<error>",
    ),
    (
        r"^\[Recovery\] Aufräumen unvollständig: (?P<error>[\s\S]+)$",
        r"[Recovery] Cleanup incomplete: \g<error>",
    ),
    (
        r"^\[Recovery\] Letzter Rip: (?P<output>[\s\S]*?) – Disc einlegen/"
        r"scannen und erneut rippen\.$",
        r"[Recovery] Previous rip: \g<output>—insert or scan the disc and rip "
        r"again.",
    ),
)
