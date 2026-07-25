# Mitwirken

## Arbeitsweise

1. Änderungen klein und nachvollziehbar halten.
2. Keine realen API-Schlüssel, Disc-Namen, Benutzerpfade, Logs oder Medien
   einchecken.
3. Unsichere Reihenfolge-Ergebnisse nicht raten: `None` ist besser als eine
   falsche Zuordnung.
4. JSON- und INI-Zustände ausschließlich atomar schreiben.
5. Audio- und Videostreams im 1:1-Workflow niemals verändern.

## Prüfung

```powershell
python tools\check_public_tree.py
python -m unittest discover -s ripper_py\tests
python -m ripper_py.tests.run_all
```

Für Fehlerkorrekturen gehört ein Regressionstest zum Änderungssatz. Tests
müssen synthetische Namen, Pfade und Schlüssel-Platzhalter verwenden.

## Datenschutz bei Commits

Vor dem ersten Commit einen gewünschten öffentlichen Anzeigenamen und die von
GitHub bereitgestellte `noreply`-Adresse repository-lokal konfigurieren.
Private E-Mail-Adressen bleiben sonst dauerhaft in der Git-Historie sichtbar.

## Pull Requests

Die Beschreibung sollte Problem, Lösung, Sicherheitsauswirkung und ausgeführte
Tests nennen. Persönliche oder vertrauliche Daten gehören weder in den Pull
Request noch in Screenshots, Anhänge oder CI-Logs.
