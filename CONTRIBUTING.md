# Mitwirken

**Sprache:** Deutsch · [English](CONTRIBUTING.en.md)

Danke, dass du Ultra gemeinsam mit uns verbessern möchtest. Willkommen sind
Fehlerberichte, Ideen, Dokumentation, Tests und Code – auch als erster
Open-Source-Beitrag.

## Der richtige Ort

- **Fragen und offene Ideen:** [GitHub Discussions](https://github.com/Dedsec-Art/Ultra/discussions)
- **Reproduzierbare Fehler:** [Fehlermeldung erstellen](https://github.com/Dedsec-Art/Ultra/issues/new/choose)
- **Konkrete Verbesserungen:** Issue oder Diskussion verlinken und anschließend
  einen Pull Request öffnen
- **Sicherheitslücken:** ausschließlich den vertraulichen Weg aus
  [SECURITY.md](SECURITY.md) verwenden

Größere Funktionen bitte zuerst diskutieren. So können Ziel, Sicherheitsregeln
und Bedienung gemeinsam geklärt werden, bevor viel Arbeit entsteht.

## Beitrag einreichen

1. Repository forken und einen kurzen Branch erstellen, zum Beispiel
   `feature/bessere-erkennung` oder `fix/scan-abbruch`.
2. Abhängigkeiten mit `Ultra setup.bat` installieren.
3. Eine zusammenhängende Änderung umsetzen. Fehlerkorrekturen erhalten einen
   Regressionstest; sichtbare Funktionen auch passende Dokumentation.
4. Datenschutz-Scanner und vollständige Tests ausführen.
5. Einen Pull Request mit Problem, Lösung, Auswirkungen und Testergebnis
   öffnen. `Fixes #123` verwenden, wenn ein Issue geschlossen werden soll.

## Technische Leitplanken

1. Änderungen klein und nachvollziehbar halten.
2. Keine realen API-Schlüssel, Disc-Namen, Benutzerpfade, Logs oder Medien
   einchecken.
3. Unsichere Reihenfolge-Ergebnisse nicht raten: `None` ist besser als eine
   falsche Zuordnung.
4. JSON- und INI-Zustände ausschließlich atomar schreiben.
5. Audio- und Videostreams im 1:1-Workflow niemals verändern.
6. Kernfunktionen halten den „wirft nie“-Vertrag ein: Fehler abfangen und
   `None` oder einen sicheren Standard liefern, statt einen unsicheren Zustand
   weiterzugeben.
7. Zugangsdaten ausschließlich über die Oberfläche erfassen und unter Windows
   mit DPAPI speichern; keine Klartextschlüssel in Code, Beispielen oder Tests.

## Prüfung

```powershell
python tools\check_public_tree.py
python -m unittest discover -s ripper_py\tests
python -m ripper_py.tests.run_all
```

Für Fehlerkorrekturen gehört ein Regressionstest zum Änderungssatz. Tests
müssen synthetische Namen, Pfade und Schlüssel-Platzhalter verwenden.

## Prüfung und Veröffentlichung

Pull Requests werden auf Korrektheit, Lesbarkeit, Sicherheit, Datenschutz und
Leistung geprüft. Die GitHub-CI muss vollständig erfolgreich sein. Rückfragen
und Änderungswünsche sind Teil der gemeinsamen Entwicklung und werden konkret
und respektvoll formuliert.

Angenommene Beiträge werden in `main` zusammengeführt. Nutzerrelevante
Änderungen erscheinen im Änderungsprotokoll und in einem folgenden
GitHub-Release; ein bestimmter Veröffentlichungstermin kann nicht garantiert
werden. Beim Erstellen eines Releases kann GitHub die Übersicht nach Labels
für neue Funktionen, Fehlerkorrekturen, Dokumentation und Abhängigkeiten
erzeugen und die beteiligten Personen nennen.

## Datenschutz bei Commits

Vor dem ersten Commit einen gewünschten öffentlichen Anzeigenamen und die von
GitHub bereitgestellte `noreply`-Adresse repository-lokal konfigurieren.
Private E-Mail-Adressen bleiben sonst dauerhaft in der Git-Historie sichtbar.

## Pull Requests

Die Beschreibung sollte Problem, Lösung, Sicherheitsauswirkung und ausgeführte
Tests nennen. Persönliche oder vertrauliche Daten gehören weder in den Pull
Request noch in Screenshots, Anhänge oder CI-Logs.

Mit dem Einreichen bestätigst du, dass du die nötigen Rechte am Beitrag hast
und er unter der [MIT-Lizenz](LICENSE) des Projekts veröffentlicht werden darf.
Für die Zusammenarbeit gilt der [Verhaltenskodex](CODE_OF_CONDUCT.md).
