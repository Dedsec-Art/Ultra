# Sicherheits- und Robustheitsanalyse – Ultra

Stand: 25.07.2026. Dieses Dokument beschreibt den verifizierten Zustand nach
der Härtung; offene Grenzen werden ausdrücklich genannt.

## Behobene Hochrisiko-Punkte

- Rip-Ausgaben entstehen in eindeutigen `.partial.mkv`-Dateien. Erst nach
  EBML-/Spurprüfung und paketweisem ffmpeg-Vollscan bis zum Dateiende werden
  sie per atomarem No-Clobber-Rename veröffentlicht. Ein gültiger Header einer
  abgeschnittenen MKV reicht damit nicht mehr für einen falschen Erfolg. Ein
  nachträglich belegtes Ziel wird nie überschrieben.
- Wurde das Überschreiben einer bestehenden Ausgabe ausdrücklich bestätigt,
  bindet der Job deren Dateiidentität. Die alte Datei wird vor dem Commit unter
  einem eindeutigen `ultra-original-*`-Namen beansprucht und bleibt auch nach
  erfolgreichem Commit als Sicherheitskopie erhalten. Dadurch gibt es weder
  ein Check-then-overwrite- noch ein Backup-Unlink-Fenster.
- Crash-Recovery entfernt nur journalisierte, gegen den Zielordner geprüfte
  Pfade. Der gesamte eindeutige Jobordner wird ohne rekursives Löschen atomar
  in einen sichtbaren Recovery-Ordner verschoben; Partial- und Legacy-Ausgaben
  erhalten kollisionsfreie Recovery-Namen. Auch eine bereits beanspruchte
  `ultra-original-*`-Datei wird per Identität geprüft und entweder no-clobber
  restauriert oder neben einem fremden Gewinner bewahrt. Ein ungelöstes
  Journal blockiert den nächsten Job. Eine zweite App-Instanz wird per
  globalem, SID-gebundenem Windows-Mutex auch sitzungsübergreifend abgewiesen.
  Vor jeder Recovery-Mutation müssen PID und Betriebssystem-Starttoken des
  Journal-Owners beweisbar tot oder verschieden sein. Ein lebender oder nicht
  eindeutig prüfbarer Owner bleibt vollständig unangetastet.
- `deep_verify` hat drei Zustände: bestanden, fehlgeschlagen und nicht
  vollständig prüfbar. Fehlende Tools und Ausnahmen werden nie mehr grün.
- Der Episoden-Split verlangt exakt alle erwarteten, gültigen MKV-Teile und
  verwendet Strukturprüfung, kollisionsfreie Zielpfade und einen
  rollbackfähigen Mehrdatei-Commit. Kurze Bumper bleiben in der echten
  Schnitt-Zeitleiste. Alle publizierten Episoden werden erneut per Identität
  geprüft. Weil mehrere Dateien nicht gemeinsam atomar committed werden
  können, bleibt die eindeutig benannte Gesamtdatei auch nach Erfolg bewusst
  als Sicherheitskopie erhalten.
- Automatische Transcode-/Normalize-Aufträge laufen über eine FIFO und gehen
  bei einem bereits aktiven Auftrag nicht mehr verloren.
- Vor Transcode-/Normalize-Commits müssen Video-, Audio- und Untertitelanzahl
  exakt zur Quelle passen. Beim Hinzufügen von Audio ist nur der ausdrücklich
  identifizierte Einzeltrack erlaubt; fremde Video-/Untertitel-/Anhangsspuren
  werden ausgeschlossen und der erwartete Audiozuwachs wird exakt geprüft.
- Transcode, Normalisierung und Audio-Hinzufügen arbeiten in exklusiven,
  gleichlokalen Staging-Ordnern. Encoder starten mit No-Clobber-Optionen;
  Quell- und Zielidentitäten werden vor und nach dem Commit geprüft. Beim
  Ersetzen bleibt die vorherige Quelle unter einem eindeutigen
  `source-preserved-*`-Namen erhalten.
- Metadaten, Cover, Statistik-Tags und längenerhaltendes Scrubbing laufen in
  einer gemeinsamen Staging-Transaktion. Erst exakter Video-/Audio-/Untertitel-
  Vergleich plus ffmpeg-Paketvollscan erlauben den No-Clobber-Commit. Auch nach
  Auto-Transcode werden die finalen Metadaten auf der tatsächlich ausgegebenen
  Datei erneut angewandt.
- Stats, Transcode, Verifikation, Untertitel und Jellyfin sind pro Datei
  verkettet; ein Ersetzfehler behält und verarbeitet die separate Ausgabe und
  wird nicht mehr grün als vollständiger Erfolg gemeldet. PGS/OCR endet vor
  Sidecar-Download und Jellyfin-Scan.

## Quellenbindung

- `bdmv3` bindet den vollständigen nicht-medialen BDMV-Steuerbaum,
  STREAM-Namen/-Größen sowie relevante Root-Steuerdaten. `iso4` bindet die
  kanonische ISO-Dateiidentität und einen streaming berechneten
  SHA-256-Vollhash über jedes ISO-Byte.
- Der Windows-Schnellpfad hält nach einer vollständigen ISO-Lesung einen
  `GENERIC_READ`-Handle mit ausschließlich `FILE_SHARE_READ` offen. MakeMKV
  und `Mount-DiskImage` dürfen parallel lesen; neue Schreib-, Lösch- und
  Ersetzungshandles bleiben bis zur Endbestätigung blockiert. Scan und Mount
  benötigen dadurch normalerweise je eine statt je zwei Voll-Lesungen.
  Nur der eindeutige Status `unsupported` darf auf vollständige
  Vorher-/Nachher-Hashes zurückfallen; Sharing-, Zugriffs-, Identitäts- und
  unbekannte Fehler enden fail-closed.
- Scan-Evidenz wird nur übernommen, wenn der gehaltene Lease oder der
  Vorher-/Nachher-Zustand die unveränderte Quelle bestätigt. Unmittelbar vor
  jedem Rip-MakeMKV-Start und jedem Retry wird die Quelle weiterhin erneut
  geprüft; ein Wechsel beendet den Job ohne Fallback oder Rip.
- Der ISO-Vollhash veröffentlicht ausschließlich beobachtende
  `(gelesen, gesamt, phase)`-Ereignisse. Ein defekter Observer beeinflusst den
  Quellbeweis nicht; das finale `gesamt/gesamt` folgt erst auf EOF, identische
  `fstat/stat`-Identität und erfolgreichen Tokenaufbau. Abbruch oder Race
  erzeugen daher kein falsches `100 %`.

## Reihenfolge-Erkennung

- Lokale Reihenfolge-Evidenz wird einmal vollständig im Worker gelesen und als
  immutable Ergebnis an Quelle, Scan-Generation und exakte Kandidatenmenge
  versiegelt. Spätere direkte Disc-Nachlesezugriffe sind ausgeschlossen.
  Teilmengen entstehen nur über eine explizit neu versiegelte Restriktion.
- Alle Votes werden vor dem Konsens als vollständige, eindeutige Permutationen
  validiert; gemischte Nummernräume und stale Ergebnisse werden fail-closed
  verworfen. Playlist `00000.mpls` ist dabei gültig.
- Der Konsens akzeptiert ausschließlich die 13 definierten Blu-ray-Kernquellen
  plus die verifizierten Warner-/DVD-Sonderquellen. Unbekannte oder doppelte
  Quellen können weder Gewicht noch Bestätigung einschleusen.
- Play-All-, Clip- und Body-Clip-Signale ergänzen keine fehlenden Episoden mehr
  aus der Eingabereihenfolge. Teilabdeckung oder Widerspruch liefert `None`.
- DiscDB verlangt eine vollständige Bijektion. Gleichwertige Treffer mit
  unterschiedlichen Disc-/Episodenfenstern gelten als mehrdeutig.
- Der Dialog-Abgleich prüft die tatsächlich vom Hungarian-Algorithmus
  zugewiesene Paarung gegen Mindestähnlichkeit und Abstand zur Alternative.
- Auch der reine Laufzeit-Abgleich verlangt eine vollständige, plausible und
  global eindeutig optimale Zuordnung. Gibt es eine gleich gute Alternative
  oder liegt die Abweichung außerhalb der Toleranz, enthält sich die Stimme.
- Die Korrelations-Regel bleibt verbindlich: Einigkeit nur von aufsteigenden
  Nummernquellen (`Clip`, `Segment`, `bdpl`) erreicht höchstens
  `wahrscheinlich`, nie `bestätigt`.
- Technisch gekoppelte Quellen bilden Evidenzfamilien. Das Gesamtgewicht einer
  Familie ist auf ihre stärkste Einzelquelle begrenzt; Kendall-Vergleiche
  zählen jedes unabhängige Familienpaar genau einmal. `bestätigt` verlangt
  mindestens zwei Familien und dieselbe Rangentscheidung bei jedem
  Leave-one-family-out-Lauf. Damit können Play-All, Marken und Kapitel oder
  Menü, Java und Warner-Menü sich nicht künstlich mehrfach bestätigen.
  Ein in einem Teillauf nur als `unsicher` entstandener Borda-Vorschlag zählt
  nicht als Stabilitätsbeleg.
- Die verworfene VLC-Player-Simulation ist aus Gewichtung und GUI-Zuführung
  entfernt; auch alte gespeicherte `Player`-Daten werden fail-closed ignoriert.
- Die virtuelle Menüabfrage ist eine menschliche Zuordnung, keine 14. Stimme.
  Ihr Abschluss liest vollständig im Worker
  `Vorher-Fingerprint → terminalen TraceSnapshot → Nachher-Fingerprint`.
  Nur identische Quelle, Kandidaten und Dialogkontext dürfen übernommen werden;
  bei Fehler oder Race wird der alte Reihenfolge-/Lockzustand exakt restauriert.
- Konsequenz: schwierige Discs werden häufiger als unsicher gemeldet. Das ist
  beabsichtigt und entspricht „lieber None als falsch“.

## Persistenz und Secrets

- JSON/INI werden über eindeutige Tempdateien im selben Ordner, `fsync` und
  `os.replace` geschrieben. Der Helfer `atomic_write_text` gibt gemäß Contract
  nichts zurück.
- MakeMKVs `settings.conf` wird transaktional und bytegenau gesichert. Auch der
  Zustand „Datei existierte vorher nicht“ wird korrekt wiederhergestellt. Eine
  Owner-Sperre verhindert, dass parallele Prozesse ihre Sicherungen und
  Wiederherstellungen gegenseitig überschreiben. Das Restore besitzt nun
  zusätzlich einen SHA-256-Commit-Beleg: Hat MakeMKV oder ein fremder Prozess
  die Datei seit dem eigenen Write geändert, werden aktuelle Datei, Backup,
  Beleg und Lock bewahrt statt fremde Änderungen zu überschreiben/löschen.
  Auch der Absenzmarker ist kanonisch an den Lock-Owner gebunden; eine später
  fremd angelegte Datei wird ohne passenden Owned-Beleg niemals gelöscht. Im
  Absenzpfad wird Ultras Datei atomar no-clobber angelegt und der Owned-Beleg
  erst nach gewonnenem Commit publiziert; ein Fremdgewinner bleibt erhalten.
- Secrets werden per Windows-DPAPI als `enc:` gespeichert. Schlägt DPAPI fehl,
  bleibt die bestehende Konfiguration unangetastet; es gibt keinen
  Klartext-Fallback.
- TMDB-Token werden im Authorization-Header übertragen. TLS-Verifikation ist
  bei TMDB und Update-Abfragen aktiv (`curl -k` wurde entfernt). Solange keine
  echte GitHub-Release-API konfiguriert ist, startet der Update-Checker keine
  sinnlose oder irreführende Netzabfrage.
- Der Jellyfin-Key steht nie mehr in Query-String oder Request-URL, sondern im
  `X-Emby-Token`-Header. Redirects sind deaktiviert und Request-Ausnahmen
  werden ohne URL-/Secret-Text auf einen festen Fehler reduziert.
- `save_config` bestätigt Erfolg erst nach exakt gleichem Read-back. Die GUI
  übernimmt neue Einstellungen und meldet „gespeichert“ nur bei diesem
  bestätigten Ergebnis; DPAPI-/Platten-/Rechtefehler bleiben sichtbar.
- Watchfolder-Zustände werden atomar als
  `stable|retry → queued → completed|failed` gespeichert. Queue-Einträge
  tragen PID und Betriebssystem-Starttoken. Nur ein beweisbar toter oder
  wiederverwendeter Owner wird als `retry` freigegeben; ein unbekannter Owner
  bleibt fail-closed. Fehlgeschlagene Abschluss-Read-backs behalten ihre
  aktive Referenz und bestätigen einen bereits publizierten Terminalzustand
  beim Retry idempotent. Ein Quell-Fingerprint
  umfasst Größe, `mtime_ns`, Datei-ID und bei BDMV zusätzlich Dateizahl,
  neuesten Zeitstempel und Baum-ID. Vorallokierte oder noch wachsende Quellen
  werden dadurch nicht allein wegen konstanter Größe freigegeben.
- Eigene Ausgabe-/CustomPattern-Pfade bleiben nach Normalisierung und
  Symlink-/Junction-Prüfung innerhalb des konfigurierten Ausgabeordners.

## GUI und Nebenläufigkeit

- Jellyfin- und Untertitel-Hooks laufen außerhalb des Tk-Hauptthreads.
- TMDB-Callbacks werden in Tk dispatcht; Generationen verwerfen verspätete
  Antworten älterer Suchen.
- Metadaten-Erfolg wird nur protokolliert, wenn `mkvpropedit` Erfolg meldet.
- Cleanup verwendet keine ordnerweiten Globs mehr, die Dateien anderer Jobs
  oder Nutzer löschen könnten.
- VLC-Notfallausgaben und XMP-Sidecars werden über eigene Staging-Dateien und
  No-Clobber-Commits veröffentlicht; vorhandene Dateien bleiben unangetastet.
- Ein Rip startet erst nach atomarem Read-back des Recovery-Journals. Fehlend,
  gültig vorhanden und ungültig vorhanden sind getrennte Zustände; jedes
  vorhandene Journal blockiert einen neuen Auftrag. Der erste Journal-Commit
  ist no-clobber, Updates verlangen den exakten Vorgänger, und ohne sicheren
  Prozess-Starttoken beginnt weder Settings-Mutation noch MakeMKV. Bei einem
  unerwarteten Callback-/Engine-Crash werden Prozessbaum, Raw-Datei und Partial
  fail-closed behandelt; untersuchbare Arbeitsdaten bleiben erhalten.
- Das MakeMKV-Robotlog wird während des Rips nur noch inkrementell über einen
  Byte-Cursor gelesen. UTF-8-Restzeile, Rotation/Trunkierung, Chunkgröße und
  Diagnose-Tail sind begrenzt; die frühere quadratische Volltextauswertung ist
  beseitigt.
- Die Hauptoberfläche verwendet semantische Light-/Dark-Tokens, sichtbaren
  Tastaturfokus, gemeinsame Button-/Entry-/Typorollen, System-Theme,
  UI-Skalierung und reduzierte Bewegung. Status wird immer zusätzlich als Text
  erklärt; die Reihenfolge-Ansicht nennt Evidenzfamilien und Stabilität.
  Tatsächlich verwendete Status-, Segment-, Vorschau- und Logfarben werden auf
  ihren realen Hell-/Dunkelflächen gegen 4,5:1 getestet.
  Der Medientyp-Schalter nennt die aktive Wahl zusätzlich dauerhaft als
  `✓ Ausgewählt: …`; sein Zustand hängt damit nicht allein von Farbe ab.
- Eine eigene Quellenkarte zeigt alle langen ISO-Phasen. Exakte Voll-Lesungen
  liefern Prozent/GB/Tempo/Restzeit; MakeMKV, Windows-Mount und
  Disc-Strukturauswertung bleiben ehrlich unbestimmt und heißen `Läuft`.
  Ein kompakter Headerstatus bleibt über Ansichtswechsel sichtbar. Operation,
  Disc-Generation, Quellenwert und akzeptiertes ISO-Token sperren verspätete
  Worker-Callbacks aus; Mount und dessen Vollhashes reagieren kooperativ auf
  `Stopp`.
- Ein Windows-Live-Smoke startete das echte Hauptfenster mit sichtbarer aktiver
  Ansicht und schloss es sauber. Das nach dem Lazy-Aufbau mögliche
  Ansichts-Layering ist behoben und durch einen Regressionstest abgesichert.

## Installation und Build

- `pyproject.toml` deklariert Python `>=3.10,<3.15`; Setup und Build prüfen
  denselben Vertrag vor dem ersten Paketzugriff.
- Setup installiert in `.venv`, der Portable-Build in `.build-venv`. Beide
  verwenden vollständig gepinnte Universal-Lockdateien mit SHA-256 für jede
  transitive Abhängigkeit, `--require-hashes` und `--only-binary=:all:`.
- PyInstaller ist ebenfalls gepinnt. Der Build führt kein ungepinntes
  pip-Upgrade aus, deaktiviert eine externe UPX-Abhängigkeit und protokolliert
  die eingesetzte Python-Version.

## Legacy-Schnittstelle

- Der nicht von der GUI verwendete öffentliche Wrapper `core/rip.py::rip_titles`
  ist ebenfalls fail-closed: Unmarkierte/veränderte MKVs und fremde
  Completion-Marker werden weder gelöscht noch überschrieben.
- Windows-kanonisch doppelte Zielnamen werden vor dem ersten MakeMKV-Aufruf
  abgelehnt. Ziel und JSON-Marker werden getrennt atomar und no-clobber
  publiziert; Race-Gewinner bleiben erhalten.
- Ein bloßer oder trunkierter EBML-Kopf gilt nicht mehr als fertige MKV. Bei
  jedem Commit sind Container-/Spurprüfung und ffmpeg-Paketvollscan Pflicht.
  Completion-Marker der Version 2 binden zusätzlich SHA-256 der stabil
  gelesenen Datei; gleiche Größe und zurückgesetzte Dateizeit genügen nicht.
  Bei einem späten Zielkonflikt bleibt die validierte Stage untersuchbar.

## Verifikation

Vollständiger Lauf (TestCases und freie `test_*`-Funktionen):

```powershell
python -m ripper_py.tests.run_all
```

Vor jedem Abschlusslauf wird der vollständige `ripper_py`-Baum samt benötigten
Root-Vertragsdateien in eine neue `C:\tmp\ultra-verify-*`-Kopie übernommen und
dort mit `ast.parse` geprüft.

Die endgültigen Zahlen dieses Modernisierungs-Passes werden ausschließlich
aus dem letzten frischen Release-Gate übernommen; historische Zwischenstände
in älteren Abschnitten sind keine aktuelle Abnahme.

Endgültiges Release-Gate vom 25.07.2026:

- AST: **146/146** Python-Dateien gültig
- `python -m unittest discover -s ripper_py/tests`: **902/902** bestanden
- `python -m ripper_py.tests.run_all`: **1086/1086** bestanden
- fokussierte ISO-/Lease-/Mount-Suite: **64/64** bestanden
- direkte `CTkButton` / `CTkEntry` / `CTkFont` in `main_window.py`: **0/0/0**
- Conflict-Marker-Prüfung grün; vollständiger Lauf aus frischer Kopie
- Read-only-Test der realen episodischen Backup-Quelle: Reihenfolge bestätigt,
  BDMV-/State-/Metadatenzustand vorher/nachher identisch, keine Schreiboperation
- Windows-Live-Smoke der Hauptoberfläche bestanden

## Ehrlich offene Grenzen

- Ein reales episodisches BDMV-Backup wurde read-only mit MakeMKV und der
  Produktions-Reihenfolgeerkennung geprüft. Physische Blu-ray/DVD, ein echter
  Rip, Film, bewusster Abbruch und beschädigte Disc bleiben als
  Hardware-/Praxisabnahme offen.
- Die 1:1-Garantie ist für die Containeroperationen konzeptionell und mit
  synthetischen Fixtures getestet; ein automatisierter Stream-Hashvergleich an
  mehreren echten Rips bleibt als Release-Test sinnvoll.
- `gui/main_window.py` ist weiterhin sehr groß. Die sicherheitskritischen
  Abläufe sind gehärtet, eine spätere Aufteilung in Controller/Services würde
  Wartbarkeit und isolierte GUI-Tests weiter verbessern.
- CustomTkinter-Canvas-Controls lassen sich auch nach dem erfolgreichen
  Hauptfenster-Live-Smoke nicht vollständig auf Screenreader-Semantik beweisen.
  NVDA, Windows-Hochkontrast und 125/150/200-%-Skalierung bleiben manuelle
  Release-Abnahmen. Nur die automatische Aufnahme des Direct3D-VLC-
  Menüfensters scheiterte lokal mit `0x80004002`.
- Der Update-Checker enthält noch keine echte Projekt-Repository-URL und ist
  daher funktional nicht als Release-Kanal konfiguriert; er bleibt bis dahin
  bewusst inaktiv.
- Sicherheitskopien nach ausdrücklich bestätigtem Überschreiben und nach einem
  Episoden-Split werden nicht automatisch gelöscht. Das kostet Speicherplatz,
  vermeidet aber den letzten nicht atomar lösbaren Mehrdatei-/Cleanup-Race.
