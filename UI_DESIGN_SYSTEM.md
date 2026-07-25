# Ultra UI-Designsystem

Stand: 25. Juli 2026

Dieses Dokument ist die verbindliche visuelle und interaktive Grundlage fuer
die Windows-Oberflaeche von Ultra. Das Design bleibt warm und eigenstaendig,
uebernimmt aber die Strukturprinzipien von Microsoft Fluent 2: semantische
Tokens, plattformtypische Typografie, eine 4-Pixel-Abstandsrampe, klare
Komponentenvarianten und sichtbare Tastaturfokusse.

## Primaerquellen

- [Fluent 2 Design Tokens](https://fluent2.microsoft.design/design-tokens):
  globale Rohwerte und semantische Alias-Tokens statt verteilter Hexwerte.
- [Fluent 2 Typografie](https://fluent2.microsoft.design/typography): Segoe UI
  Variable fuer Windows, Body 14/20, Satzschreibung und klare Hierarchie.
- [Fluent 2 Layout](https://fluent2.microsoft.design/layout): 4-Pixel-Basis,
  responsive Regionen und konsistente Naehe/Abstaende.
- [Fluent 2 Buttons](https://fluent2.microsoft.design/components/web/react/core/button/usage):
  eine primaere Aktion je Layout, neutrale Nebenaktionen und eindeutige Labels.
- [Fluent 2 Motion](https://fluent2.microsoft.design/motion): kurze,
  funktionale Bewegung und eine Option ohne dekorative Animation.
- [WCAG 2.2](https://www.w3.org/TR/WCAG22/): insbesondere 1.4.3 Kontrast,
  1.4.11 Nicht-Text-Kontrast, 2.1.1 Tastatur, 2.4.7 sichtbarer Fokus,
  2.4.11 nicht verdeckter Fokus und 2.5.8 Zielgroesse.
- [CustomTkinter Appearance Mode](https://customtkinter.tomschimansky.com/documentation/appearancemode/)
  sowie [CustomTkinter Scaling](https://customtkinter.tomschimansky.com/documentation/scaling/)
  und [CTkButton](https://customtkinter.tomschimansky.com/documentation/widgets/button/):
  System-/Light-/Dark-Modus, Widget-Zustaende und High-DPI-Unterstuetzung.

WCAG ist formal eine Web-Norm. Die messbaren Kriterien werden hier dennoch als
Mindeststandard fuer die Desktop-Oberflaeche verwendet.

## Designprinzipien

1. **Die naechste sichere Aktion ist sofort erkennbar.** Pro Ansicht gibt es
   nur eine primaere Aktion. Destruktive Aktionen stehen getrennt.
2. **Sicherheit wird nie nur durch Farbe vermittelt.** Reihenfolge-Status,
   Fehler und Warnungen enthalten immer Symbol und Klartext.
3. **Komplexitaet wird schrittweise gezeigt.** Standardablauf zuerst,
   Analysewerkzeuge und Rohdaten in einer aufklappbaren Expertenebene.
4. **Maus und Tastatur sind gleichwertig.** Jedes interaktive Element ist in
   logischer Reihenfolge per Tab erreichbar und mit Enter/Leertaste bedienbar.
5. **Light und Dark sind gleichwertige Themes.** Semantische Vordergrundfarben
   besitzen pro Modus eigene Werte; ein einzelner Statusfarbwert ist dafuer
   nicht ausreichend.
6. **Bewegung erklaert, dekoriert aber nicht.** Ein reduzierter Modus stoppt
   Pulsieren und weitere nicht notwendige Animationen.

## Tokenmodell

Quelle ist `ripper_py/gui/theme.py`. Bestehende `C_*`-Namen bleiben fuer die
Migration erhalten; neue Oberflaechen verwenden die semantischen Rollen.

### Farbe

| Rolle | Token | Verwendung |
|---|---|---|
| Fenster/Flaechen | `C_WINDOW`, `C_PAPER`, `C_CARD`, `C_CARD2` | Hierarchie ohne unnötige Linien |
| Text | `C_INK`, `C_INK2`, `C_MUTED` | Primaer, sekundaer, erklaerend |
| Primaeraktion | `C_ACCENT`, `C_ACCENT_H`, `C_ON_ACCENT` | Gefuellter Button; Weiss erreicht 5,29:1 |
| Akzentinformation | `C_ACCENT_SOFT`, `C_ACCENT_INK` | Auswahl, Info-Chip, aktive Navigation |
| Erfolg | `C_SUCCESS_SOFT`, `C_SUCCESS_INK` | Erfolgsnachricht/-Chip |
| Warnung | `C_WARN_BG`, `C_WARNING_INK` | Unklarer oder pruefbeduerftiger Zustand |
| Gefahr | `C_DANGER_SOLID`, `C_DANGER_H`, `C_DANGER_SOFT`, `C_DANGER_INK` | Abbrechen, Entfernen, Fehler |
| Fokus | `C_FOCUS` | 2-Pixel-Tastaturfokus, mindestens 3:1 |
| Quellenfortschritt | `C_PROGRESS` | ISO-/Disc-Prüfung; mindestens 3:1 zum Track in Hell/Dunkel |
| Erfolgsfortschritt | `C_SUCCESS_PROGRESS` | Abschlussbalken; mindestens 3:1 zum Track in Hell/Dunkel |
| Fortschritt auf dunkel | `C_PROGRESS_ON_DARK` | Rip-Fortschritt; 5,82:1 zum dunklen Track |

Legacy-Farbnamen bleiben nur als Kompatibilitaets-Aliase fuer alte Spezial-
Canvas-/Logpfade. Die Hauptoberflaeche verwendet fuer Status-Text `*_INK` und
fuer gefuellte Aktionen `*_SOLID` plus `C_ON_*`.

### Typografie

Windows verwendet zuerst Segoe UI Variable Text, danach Segoe UI. Serif bleibt
nur fuer die Wortmarke; Mono nur fuer Pfade, Laufzeiten und technische IDs.

| Rolle | Token | Wert |
|---|---|---:|
| Caption | `TYPE_CAPTION` | 12 |
| Body | `TYPE_BODY` | 14 |
| Body gross | `TYPE_BODY_LARGE` | 18 |
| Untertitel | `TYPE_SUBTITLE` | 20 |
| Titel | `TYPE_TITLE` | 28 |
| Grosser Titel | `TYPE_LARGE_TITLE` | 40 |

Ueberschriften und Labels verwenden Satzschreibung. Versalien mit kuenstlichem
Buchstabenabstand bleiben ausschliesslich in der Wortmarke erlaubt.

### Abstand, Radius und Groesse

- Globale Rampe: `S_2`, `S_4`, `S_6`, `S_8`, `S_10`, `S_12`, `S_16`,
  `S_20`, `S_24`, `S_28`, `S_32`, `S_40`, `S_48`, `S_56`.
- Controls: 32 px kompakt, 40 px Standard, 48 px prominent.
- WCAG-Untergrenze: 24 x 24 px; Ultra-Ziel fuer Hauptaktionen: 40 px.
- Radien: Felder 8, Buttons 10, Zeilen 10, Karten 13. Pillen nur fuer Chips.
- Bewegung: 100 ms schnell, 180 ms normal, 260 ms langsam; `ease-out`.

## Komponenten

### Button

API: `UltraButton`, `primary_button`, `ghost_button`, `subtle_button`,
`danger_button`.

| Variante | Zweck | Rest | Hover | Tastatur |
|---|---|---|---|---|
| Primary | wichtigste Aktion der Ansicht | Terracotta | dunkler | Enter/Leertaste |
| Secondary | normale Nebenaktion | Kartenflaeche + Rahmen | neutrale Flaeche | Enter/Leertaste |
| Subtle | Navigation/geringe Prioritaet | transparent | neutrale Flaeche | Enter/Leertaste |
| Danger | destruktive Aktion | Dunkelrot | dunkler | Enter/Leertaste |

Alle Varianten besitzen einen sichtbaren 2-Pixel-Fokusring. Disabled bleibt
inhaltlich benannt; wenn der Grund nicht offensichtlich ist, steht direkt am
Control ein kurzer Hilfetext. Loading behaelt Label und Fokus, deaktiviert eine
zweite Ausloesung und zeigt den Status zusaetzlich als Text.

### Eingabefeld

API: `UltraEntry` beziehungsweise `text_field`. Hoehe 40 px, dauerhaftes Label
oberhalb des Feldes, Placeholder nur als Beispiel. `set_validation("error")`
setzt den Fehlerrahmen; die konkrete Fehlermeldung bleibt als Text sichtbar.

### Switch

API: `UltraSwitch`, in `switch_row` enthalten. Leertaste schaltet um. Titel und
Erklaerung bleiben auch bei deaktiviertem Switch lesbar. Ein Switch speichert
eine Einstellung sofort; fuer eine Aktion wird stattdessen ein Button benutzt.

### Status-Chip

API: `chip(..., variant="neutral|accent|success|warning|danger")`. Ein Chip ist
nicht interaktiv. Status besteht aus Symbol plus Klartext, beispielsweise
"Warnung: Reihenfolge unsicher", nie nur aus roter/gelber/gruener Flaeche.

### WorkflowStepper

API: `WorkflowStepper`. Der dauerhaft sichtbare Kernablauf besteht aus
`Quelle → Auswahl & Reihenfolge → Rippen & prüfen`. Jeder Schritt besitzt einen
stabilen Schlüssel (`source`, `selection`, `ripping`) und genau einen der
Zustände `current`, `completed`, `attention`, `disabled`. Symbol, Ordnungszahl
und Statuswort vermitteln den Zustand redundant; Farbe allein reicht nicht.
Ein noch nicht gestarteter Rip wird nie irreführend als abgeschlossen markiert.
Nach einem verifizierten Engine-Commit wechselt der letzte Schritt auf
`completed`; bei einem neuen Auftrag wird dieser jobbezogene Zustand wieder
zurückgesetzt. Klicks wechseln nur die Ansicht und starten weder Scan noch Rip.
Renderfehler werden nicht als Erfolg gecacht, sondern beim nächsten Update
erneut versucht.

### UltraInfoBar

API: `UltraInfoBar`. Scan läuft, Scan erfolgreich, keine Titel und Scanfehler
erscheinen inline in der Quellenansicht statt als unnötige Modalfenster. Die
Leiste kennt `info`, `success`, `warning`, `error`, schreibt den Schweregrad
sichtbar aus und kann genau eine kontextbezogene Aktion sowie optional
`Schließen` anbieten. Der Text-Wrap folgt der tatsächlich verfügbaren Breite;
Aktionen liegen unter dem Text und stapeln sich in schmalen Fenstern. Dadurch
bleiben lange Scanfehler auch bei 150 % Skalierung vollständig sichtbar.

### UltraProgressStatus

API: `UltraProgressStatus.set_status(title, detail, progress, state)`. Die
Quellenansicht besitzt eine eigene Fortschrittskarte; der Rip-Balken und die
Warteschlange bleiben fachlich getrennt. Exakte Prozentwerte erscheinen nur
bei einem vollständig messbaren ISO-Lesevorgang. Dann nennt die Detailzeile
gelesene und gesamte GB, Durchsatz und – sobald belastbar – die geschätzte
Restzeit. MakeMKV-Analyse, Windows-Bereitstellung und Menü-/Playlist-Auswertung
verwenden stattdessen ausdrücklich `Läuft` und einen unbestimmten Balken.

Die sichtbaren Phasen sind:

1. ISO vor der Titelanalyse einmal vollständig prüfen und den Windows-
   Leseschutz halten;
2. Titel, Playlists, Kapitel und Spuren mit MakeMKV analysieren;
3. gehaltenen ISO-Schutz ohne erneute Voll-Lesung bestätigen;
4. ISO vor dem Windows-Mount einmal vollständig prüfen und schützen;
5. virtuelles Laufwerk bereitstellen;
6. Menü-, Playlist-, Kapitel- und Segmentbelege lesen;
7. gehaltenen ISO-Schutz abschließend bestätigen;
8. ein eigenes, weiter laufendes Windows-Aushängen, falls ein Mount verworfen
   oder abgebrochen wurde;
9. `ISO ist bereit` beziehungsweise ein ausgeschriebener Warn-/Fehlerzustand.

Nur wenn Windows beziehungsweise das Dateisystem den Schutz ausdrücklich nicht
unterstützt, benennt die Karte den `Kompatibilitätsmodus` und zeigt die
vollständige Vorher-/Nachher-Prüfung. Ein Sharing- oder Zugriffsfehler ist kein
Kompatibilitätsfall: Die Karte fordert dann zum Schließen des zugreifenden
Programms auf und übernimmt keine Scan- oder Reihenfolge-Daten.

Ein kompakter Text derselben laufenden Phase bleibt im globalen Header sichtbar,
wenn Ultra nach dem Scan bereits zur Titelauswahl wechselt. Jeder Callback ist
an Operation-ID, Quellgeneration, exakten Quellenwert und beim Mount zusätzlich
an das akzeptierte ISO-Token gebunden. Verspätete Updates dürfen daher keine
neu gewählte Quelle überschreiben. `100 %` wird erst nach erfolgreicher
abschließender Dateiidentitätsprüfung gesendet. Bei reduzierter Bewegung wird
der unbestimmte Zustand statisch mit dem Klartext `Läuft` dargestellt. Auch
die Warteschlange übernimmt Phase und Prozent aus einem unveränderlichen
Ereignis-Snapshot. Ein fehlgeschlagenes Aushängen wird nicht als Abschluss
kaschiert: Ultra behält die Ownership für einen späteren Auswurf und startet
kein wartendes zweites ISO.

### EmptyState

API: `EmptyState`. Ein leerer Verlauf zeigt Symbol, verständliche Erklärung
und eine sinnvolle Rückkehraktion. Leere Flächen oder rein technische
Nullzustände sind kein Endzustand der Oberfläche.

### Dialog

- Titel beschreibt die Entscheidung, nicht nur das Objekt.
- Primaeraktion links, Abbrechen/Schliessen daneben; Gefahr getrennt.
- Escape schliesst nur, wenn dadurch keine bereits gestartete Arbeit unbemerkt
  verworfen wird.
- Beim Oeffnen geht Fokus auf den Titel oder die sicherste sinnvolle Aktion;
  beim Schliessen zur ausloesenden Schaltflaeche zurueck.
- Modale Dialoge halten Fokus innerhalb des Dialogs.

### Geführte virtuelle Blu-ray-Menüabfrage

Der Arbeitsdialog zeigt die echte Disc-Navigation als klaren, linearen
Erfassungsvorgang. Seine Zustände sind fest benannt und werden nie nur über
Farbe vermittelt:

1. `Prüfen` – Quelle, Disc-Signatur und vollständige Kandidatenmenge werden
   geprüft; eine nicht unterstützte DVD oder unvollständige Blu-ray zeigt
   Symbol, Fehlertext und eine sichere Rückkehraktion.
2. `Menü wird gestartet` – Remote und Übernahme bleiben deaktiviert, der
   Status nennt den laufenden Start ausdrücklich.
3. `Menü sichtbar` – die Remote darf zum stabilen Disc-Menü navigieren. Die
   ausdrückliche Aktion `Menü sichtbar – Erfassung beginnen` startet eine kurze
   ruhige Trace-Baseline; vorher kann kein Start-Ereignis als E01 zählen.
4. `Bereit · Episode N von M` – Remote ist aktiv; der Hilfetext fordert dazu
   auf, genau diese Episode im echten Disc-Menü zu starten und anschließend
   zu erfassen.
5. `Erfasst · Episode N → NNNNN.mpls` – Text, Symbol und Erfolgsfarbe bestätigen
   den einzelnen Schritt; der nächste Schritt erhält den Fokus.
6. `Vollständig · M von M` – die finale, bewusst ausgelöste
   `Episode jetzt erfassen`-Aktion speichert die komplette Bijektion atomar.
   Ein Fehler, eine Dublette oder ein Disc-Wechsel führt dagegen in
   `Prüfung fehlgeschlagen` und lässt keine Teilübernahme zu.
7. `Beendet` – Helper oder Dialog wurden kontrolliert geschlossen; ein
   unvollständiger Stand wird nicht im Hintergrund gespeichert.

Der Dialog wird vor der mehrsekündigen BDMV-Prüfung vollständig aufgebaut und
sofort angezeigt. Während `Prüfen` bleibt die Fernbedienung deaktiviert, die
Oberfläche aber bedienbar. Fingerprint, Helper-Start, Remote-Kommandos und Stop
laufen außerhalb des Tk-Threads. Jeder Rückweg in die UI prüft zusätzlich
Dialog-Lebenszeit, Scan-Generation, exakten Root, Quelltoken und
Kandidatenmenge; ein verspätetes Worker-Ergebnis darf keinen geschlossenen
Dialog und keine inzwischen gewechselte Disc verändern.

Die Remote bildet `Hoch`, `Runter`, `Links`, `Rechts` und `OK` räumlich als
Steuerkreuz ab; `Popup-Menü` steht separat und eindeutig beschriftet. Jedes
Remote-Ziel ist mindestens 40 × 40 px groß, besitzt einen sichtbaren Fokus und
einen zugänglichen Textnamen. Pfeiltasten senden die vier Richtungen, Enter
aktiviert `OK`; Leertaste aktiviert das jeweils fokussierte Bedienelement.
Tab/Shift+Tab folgt Remote → Erfassen/Neu versuchen → Schließen.
Escape darf eine laufende, noch nicht übernommene Erfassung nicht kommentarlos
verwerfen. Statusmeldungen kombinieren immer Klartext und semantische
Info-/Erfolgs-/Warn-/Fehlerfarbe; Farbe allein kodiert weder Fortschritt noch
Gültigkeit.

## Zielstruktur der Hauptoberflaeche

Die moderne Shell behaelt die linke Navigation, organisiert den Kernablauf aber
als drei sichtbare, fachlich verständliche Schritte:

1. **Quelle** – Laufwerk/ISO, Discname, Scanstatus und Metadaten.
2. **Auswahl & Reihenfolge** – Titel, Belege, Ausgabe, Audio und Untertitel.
3. **Rippen & prüfen** – Fortschritt, sichere Abbruchaktion, Verifikation und Log.

Warteschlange, Verlauf und Einstellungen bleiben eigenständige Arbeitsbereiche;
dort wird der lineare Stepper ausgeblendet, damit er keine falsche Position im
Rip-Ablauf suggeriert.

Auf jeder Seite steht die Zusammenfassung oben, die primaere Aktion in einer
stabilen unteren Befehlsleiste. Das Protokoll ist standardmaessig eingeklappt,
bleibt aber jederzeit erreichbar. Der Expertenbereich enthaelt DiscDB-, bdpl-,
Playlist-, Segment- und Rohdatenwerkzeuge, ohne den Standardablauf zu belasten.

Die Reihenfolge-Ansicht zeigt immer:

- Statuswort: bestaetigt, wahrscheinlich, unsicher oder ungeprueft;
- kurze Begruendung in Alltagssprache;
- Anzahl unabhaengiger Beweisfamilien statt nur Anzahl einzelner Stimmen;
- strittige Positionen;
- Aktionen "Belege anzeigen", "Mit Vorschau pruefen" und
  "Manuell festlegen" nach Bedarf.

## Audit und umgesetzter Stand

Statische AST-Auswertung von `ripper_py/gui/main_window.py` vor der Migration:

- 429 CustomTkinter-/Ultra-Widget- und Font-Aufrufe;
- 52 direkte `CTkButton` statt Designsystem-Komponenten;
- 13 direkte `CTkEntry`;
- 37 direkte `CTkFont` ausserhalb der Font-Fabriken;
- 445 einzelne numerische Layoutwerte;
- 13 direkte Hexfarben in Widget-Aufrufen;
- mehrere klickbare Ziele mit 22 bis 28 px Hoehe;
- 15 eigene `CTkToplevel`-Dialoge, aber nur wenige explizite Escape- oder
  Fokusregeln;
- globale Shortcuts sind vorhanden, ersetzen aber keine vollstaendige
  Tab-Reihenfolge.

Die direkten Hexfarben in Video-/Thumbnail-Vorschauen sind als medienneutraler
dunkler Hintergrund vertretbar. Status-, Formular- und Aktionsfarben muessen
dagegen ueber Tokens laufen.

Nach der Migration gilt fuer `gui/main_window.py`:

- 0 direkte `ctk.CTkButton`, 0 direkte `ctk.CTkEntry` und 0 direkte
  `ctk.CTkFont`; Aktionen, Felder und Typografie laufen ueber Ultra-Rollen.
- Primaer-, Sekundaer-, Subtle- und Danger-Aktionen sind semantisch getrennt;
  der Rip-Start ist pro Ansicht die eine sichtbare Primaeraktion.
- Kleine Aktionsziele wurden auf mindestens 32 px, Standardaktionen auf 40 px
  und die prominente Rip-Leiste auf 48 px angehoben.
- Status-Texte verwenden `C_SUCCESS_INK`, `C_WARNING_INK`, `C_DANGER_INK`
  oder `C_ACCENT_INK`; kein Ergebnis wird nur ueber Farbe vermittelt.
- Die Reihenfolge-Karte zeigt Status-Chip, Erklaerung, Anzahl unabhaengiger
  Evidenzfamilien sowie Leave-one-family-out-Stabilitaet.
- Ein Drei-Schritt-`WorkflowStepper` macht Quelle, Auswahl/Reihenfolge und Rip
  dauerhaft sichtbar; Attention-/Disabled-Zustaende bleiben textlich benannt.
- `UltraInfoBar` ersetzt Scan-Status und wiederholbare Scanfehler durch
  handlungsnahe Inline-Meldungen; der Verlauf besitzt einen echten `EmptyState`.
- `UltraProgressStatus` macht lange ISO- und Disc-Phasen mit Klartext sichtbar.
  Bytegenaue ISO-Prüfungen zeigen Prozent/GB/Tempo/Restzeit; unbekannte Arbeit
  bleibt ehrlich unbestimmt. Der Header trägt die Phase über Ansichtswechsel.
- Alle Zustandsfarben der Quellen-Fortschrittskarte (`running`, `complete`,
  `warning`, `error`) erreichen in Hell und Dunkel mindestens 3:1 zum Track.
- Der dunkle Rip-Fortschritt verwendet `C_PROGRESS_ON_DARK` mit rund 5,82:1
  Kontrast zum Track. „Bewegung reduzieren“ stoppt auch die Disc-Animation,
  den laufenden Sidebar-Puls und deren jeweils exakt gebundene Timer-ID, statt
  lediglich die Einstellung zu speichern.
- System/Hell/Dunkel, 90–150 % Widget-Skalierung und reduzierte Bewegung sind
  als persistente Einstellungen verdrahtet.
- Alt+1 bis Alt+6 navigiert die sechs Hauptbereiche; harmlose Dialoge haben
  Escape-Regel und sinnvollen Startfokus. Arbeits-/Entscheidungsdialoge
  behalten bewusst ihre Schutzlogik.

## Abnahmekriterien

- Alle Funktionen sind ohne Maus erreichbar; Tab-Reihenfolge folgt der
  visuellen Leserichtung.
- Fokus bleibt sichtbar und wird weder von Sticky-Bereichen noch Dialogen
  verdeckt.
- Normaler Text erreicht 4,5:1, grosse Schrift und relevante UI-Grafik 3:1.
  Automatisierte Tests decken dabei nicht nur Kerntokens, sondern auch die
  tatsächlich eingesetzten Status-, Segment-, Vorschau- und Logfarben auf
  ihren jeweiligen Hell-/Dunkelflächen ab.
- Der Medientyp-Segmentschalter zeigt den Zustand zusätzlich als sichtbaren
  Text `✓ Ausgewählt: Film/Serie/Anime`; die Auswahl ist nicht nur farbcodiert.
- Kein relevantes Ziel ist kleiner als 24 x 24 px; Hauptaktionen sind 40 px.
- Bei 125 %, 150 % und 200 % Windows-Skalierung gehen keine Inhalte oder
  Aktionen verloren.
- Light, Dark und Windows-Hochkontrast werden manuell geprueft.
- Tastaturtest: Tab/Shift+Tab, Enter, Leertaste, Escape und alle dokumentierten
  Shortcuts.
- Abschlusstest mit NVDA: Name, Rolle, Zustand, Fortschritt und Fehlermeldungen.

CustomTkinter zeichnet mehrere Controls auf Canvas. Die neuen Klassen beheben
Tab-Fokus und Tastaturaktivierung, garantieren allein aber noch keine
vollstaendige Windows-UI-Automation- oder Screenreader-Semantik. Die
UI-Automation-Schnittstelle liefert auf diesem System für CustomTkinter keine
brauchbaren Texte und der direkte Screenshot-Aufruf endet mit `0x80004002`.
Ein nativer, read-only Fensterabzug bestätigte jedoch die sichtbare
Fortschrittskarte in Dark Mode bei 43 %. Darum bleiben ein manueller
NVDA-Test, Windows-Hochkontrast sowie 125/150/200-%-Skalierung zwingende
Release-Abnahmen auf einem Ziel-PC.
