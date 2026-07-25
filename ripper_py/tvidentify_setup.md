# Inhaltsbasierte Episodenerkennung (tvidentify · Gemini) – Einrichtung

Diese Funktion erkennt Folgen **am Inhalt**: Sie liest die Untertitel der gerippten
MKV-Dateien (PGS per OCR oder vorhandenes SRT) und lässt ein KI-Modell (Google
Gemini) anhand des Dialogs bestimmen, welche Staffel/Folge es ist. Damit lässt sich
die Reihenfolge **unabhängig von Laufzeit und Disc-Reihenfolge** absichern – ideal
für die Fälle, in denen Ultra „Reihenfolge unsicher" meldet.

Ultra ruft dafür das freie Tool **tvidentify** auf
(https://github.com/ram-nat/tvidentify, MIT-Lizenz). Einmal eingerichtet, läuft alles
automatisch oder per Menü.

---

## 1. Voraussetzungen installieren (einmalig)

Alles ist kostenlos. Reihenfolge egal.

### a) tvidentify (ins selbe Python wie Ultra)

Wichtig: Es muss **dasselbe Python** sein, mit dem du `run_ultra.py` startest.

```bat
python -m pip install tvidentify
```

Tipp: Wenn du Ultra z. B. mit `py run_ultra.py` startest, dann auch
`py -m pip install tvidentify` nehmen.

### b) ffmpeg (enthält ffprobe)

- Download: https://www.gyan.dev/ffmpeg/builds/ (Paket „release full") oder https://ffmpeg.org
- Entpacken, den Ordner `...\bin\` in die **PATH**-Umgebungsvariable aufnehmen.
- Test im neuen Terminal: `ffmpeg -version` muss etwas ausgeben.

### c) Tesseract-OCR (für Bild-Untertitel / PGS)

- Windows-Installer: https://github.com/UB-Mannheim/tesseract/wiki
- Bei der Installation das **englische** Sprachpaket mitnehmen (Standard).
- Installationsordner (z. B. `C:\Program Files\Tesseract-OCR`) in **PATH** aufnehmen.
- Test: `tesseract --version`.

### d) MKVToolNix (mkvmerge / mkvextract)

- Hast du wahrscheinlich schon (Ultra nutzt `mkvmerge`).
- Sonst: https://mkvtoolnix.download/ – Installationsordner in **PATH** aufnehmen.

> Hinweis: tvidentify nutzt standardmäßig die OCR-Engine **Tesseract** (von Ultra so
> voreingestellt). Die alternative Engine „ollama/glm-ocr" ist genauer, braucht aber
> einen laufenden Ollama-Server – für den Anfang nicht nötig.

---

## 2. Kostenlosen Gemini-API-Key holen

1. Auf https://aistudio.google.com gehen und mit einem Google-Konto anmelden.
2. Oben/links auf **„Get API key"** klicken.
3. **„Create API key"** wählen, den Schlüssel (beginnt meist mit `AIza…`) kopieren.

Das Gratis-Kontingent von Gemini (Modell **gemini-2.5-flash**) reicht für die
Episodenerkennung locker, weil pro Folge nur wenig Untertiteltext geschickt wird.
Es entstehen **keine Kosten**, solange du im Gratis-Tarif bleibst. (Kontingente/Preise
können sich ändern.)

---

## 3. Key in Ultra eintragen

1. Ultra starten → Menü **Datei → Einstellungen** (oder `Strg+,`).
2. Abschnitt **„🧠 INHALTSPRÜFUNG (tvidentify · Gemini)"**:
   - **Google-Gemini API-Key**: den kopierten Schlüssel einfügen.
   - **Gemini-Modell**: `gemini-flash-latest` (Standard — Alias, zeigt immer auf das
     aktuelle Flash-Modell; feste Versionsnamen wie `gemini-2.5-flash` schaltet Google
     irgendwann ab). Wer es noch genauer mag, kann z. B. `gemini-3.1-pro-preview` eintragen.
   - **tvidentify-Befehl**: leer lassen (dann wird `python -m tvidentify.batch_identifier`
     mit dem Ultra-Python genutzt). Nur ausfüllen, wenn du eine separate Installation
     oder eine `tvidentify.exe` verwenden willst.
   - **Automatisch nach unsicherem Auto-Rip prüfen**: anhaken, wenn die Prüfung
     selbstständig laufen soll (siehe unten).
3. **Speichern**.

---

## 4. Benutzen

### Manuell (jederzeit, auf einen fertigen Ordner)

Menü **Tools → „🧠 Folgen per Inhalt prüfen (tvidentify · Gemini)…"**
→ den Staffel-Ordner mit den gerippten MKVs wählen
→ Ultra liest die Untertitel, fragt Gemini und zeigt eine Liste:
`aktuelle Datei → erkannte SxxEyy`.
Für jede Abweichung kannst du **„Umbenennen anwenden"** klicken (Vorschau zuerst,
vorhandene Dateien werden nie überschrieben).

### Automatisch (nur bei „unsicher")

Ist die Option in den Einstellungen aktiv, prüft Ultra **nach dem Auto-Rip einer
Disc** die Folgen per Inhalt – aber **nur**, wenn die Reihenfolge-Diagnose vorher
„unsicher" gemeldet hat. Bei bestätigter Reihenfolge passiert nichts (spart Zeit/Key).
Die Vorschau zum Umbenennen erscheint, sobald die Erkennung fertig ist; der
Disc-Wechsel wird dabei nicht blockiert.

---

## 5. Problemlösung

| Meldung / Symptom | Ursache & Lösung |
|---|---|
| „tvidentify nicht gefunden" | `pip install tvidentify` lief nicht im selben Python. Erneut mit demselben Interpreter installieren – oder in den Einstellungen unter **tvidentify-Befehl** den vollen Pfad/Befehl setzen. |
| Bei gebündelter `.exe`-Version | `python -m …` funktioniert dort nicht. tvidentify in ein normales Python installieren und unter **tvidentify-Befehl** z. B. `python -m tvidentify.batch_identifier` mit vollem Python-Pfad oder die `tvidentify`-Konsolen­anwendung eintragen. |
| „Not all required tools are available" | ffmpeg, Tesseract oder MKVToolNix fehlen im **PATH**. Terminal neu öffnen und `ffmpeg -version`, `tesseract --version` testen. |
| Nichts erkannt / leere Liste | Die MKVs haben evtl. keinen brauchbaren (englischen) Untertitel-Track, oder die OCR-Qualität ist zu niedrig. tvidentify sucht automatisch eine englische Spur; sonst die erste. |
| Dauert lange | OCR + KI brauchen pro Folge etwas Zeit (Minuten bei vielen Folgen). Läuft im Hintergrund. |
| Kostet das was? | Nein, im Gemini-Gratis-Tarif. Nur wenn du bewusst einen bezahlten Anbieter/Key wählst. |

---

## Technische Notizen

- Aufruf-Schema (intern):
  `tvidentify <Ordner> --series-name "<Name>" --provider google --model gemini-2.5-flash --ocr-engine tesseract --output-dir <temp> --offset 3 --scan-duration 5 --max-frames 10`
- Der Key wird als Umgebungsvariable `GOOGLE_API_KEY` an den Subprozess übergeben –
  er steht nur in der Ultra-Konfiguration, nicht im Klartext in Logs.
- tvidentify erkennt am Dateigröße-Muster automatisch die Episoden-Dateien und
  überspringt Duplikate.
- Quelle/Lizenz: ram-nat/tvidentify (MIT). PGS-Parsing basiert auf EzraBC/pgsreader.
