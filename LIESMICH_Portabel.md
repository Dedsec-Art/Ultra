# Ultra – portabel bauen

Ziel: das komplette Programm in **einem Ordner**, den du auf einen anderen PC
kopieren kannst. Auf dem anderen PC brauchst du dann **nur MakeMKV** (und am
besten MKVToolNix + ffmpeg) – sonst nichts, **kein Python**.

---

## Weg 1 (empfohlen): self-contained .exe-Ordner

1. Auf **diesem** PC (hier ist Python installiert) die Datei
   **`Portabel_bauen.bat`** doppelklicken.
2. Sie erzeugt `.build-venv`, installiert ausschließlich die vollständig
   gepinnten und SHA-256-geprüften Pakete aus
   `ripper_py\requirements-build.lock` und baut alles zusammen.
3. Ergebnis: der Ordner **`Ultra\`**.
4. Diesen ganzen Ordner auf den anderen PC kopieren (USB-Stick o. Ä.).
5. Dort **`Ultra.exe`** starten. Fertig.

> In diesem Ordner ist Python schon eingebaut – auf dem Ziel-PC muss nichts
> installiert werden außer den externen Rip-Programmen (siehe unten).

---

## Weg 2 (Alternative): aus dem Quellcode starten

Falls auf dem anderen PC **Python 3.10–3.14** vorhanden ist, den vollständigen
Projektordner kopieren und einmal **`Ultra setup.bat`** ausführen. Das Skript
legt eine isolierte `.venv` an; danach startet **`Ultra starten.bat`**.

Ungepinnte globale `pip install`-Aufrufe sind bewusst nicht mehr der
unterstützte Installationsweg.

---

## Externe Programme auf dem Ziel-PC

| Programm | nötig? | wofür |
|---|---|---|
| **MakeMKV** | **Pflicht** | Disc/ISO einlesen & rippen |
| **MKVToolNix** | **Pflicht** | mkvmerge/mkvpropedit (Remux, Tags, Audiospuren) |
| **ffmpeg** | empfohlen | Vorschau, Prüfung, Auto-Sync, Cover-Standbild |
| HandBrakeCLI | optional | Komprimieren |
| Tesseract-OCR | optional | PGS→SRT / tvidentify |
| VLC | optional | Notfall-Rip / Vorschau |

Tipp: Wenn du diese Programme nicht extra installieren willst, kannst du
`mkvmerge.exe`, `mkvpropedit.exe` und `ffmpeg.exe` einfach **mit in den
portablen Ordner** legen und ihre Pfade in den Einstellungen eintragen –
dann ist wirklich alles beisammen (MakeMKV ausgenommen).

---

## Einstellungen wandern mit

Ultra speichert seine `ripper_config.ini` **neben der .exe** – die
Einstellungen bleiben also im portablen Ordner und ziehen mit um.

---

## Wenn der Build hakt

PyInstaller kann beim ersten Mal kleine Anpassungen brauchen (fehlendes Modul
o. Ä.). Schick mir einfach die letzten Zeilen, die `Portabel_bauen.bat` anzeigt
– dann ergänze ich die passende Option. Oder ich baue es direkt mit dir
zusammen auf deinem PC.
