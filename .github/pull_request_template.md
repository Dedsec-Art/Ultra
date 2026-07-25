## Änderung

<!-- Problem und Lösung kurz beschreiben. -->

## Bezug

<!-- Zugehöriges Issue oder Diskussion verlinken, zum Beispiel: Fixes #123. -->

## Sicherheits- und Datenschutzwirkung

<!-- Auswirkungen auf Secrets, Pfade, Logs, Medien und Netzwerkzugriffe. -->

## Nutzerwirkung und Dokumentation

<!-- Sichtbare Änderungen, Kompatibilität und angepasste Dokumentation nennen. -->

## Reihenfolge und 1:1-Garantie

<!-- Auswirkungen auf Reihenfolge-Stimmen, Konfidenz und den verlustfreien
     Workflow nennen. Bei keiner Auswirkung kurz „keine“ schreiben. -->

## Prüfung

- [ ] `python tools\check_public_tree.py`
- [ ] `python -m ripper_py.tests.run_all`
- [ ] Nicht zutreffend oder für Fehlerkorrekturen wurde ein Regressionstest
      ergänzt.
- [ ] Nicht zutreffend oder nutzerrelevante Änderungen sind dokumentiert.
- [ ] Tests und Beispiele verwenden ausschließlich synthetische Daten.
- [ ] Es wurden keine API-Schlüssel, Tokens, persönlichen Pfade, Logs,
      Disc-Kennungen oder Mediendateien aufgenommen.
- [ ] Der 1:1-Workflow lässt Video-, Audio- und Untertitelstreams byte-identisch;
      optionale Transcodes bleiben klar davon getrennt.
- [ ] Unsichere Reihenfolgen werden nicht geraten und bleiben `None` oder
      ausdrücklich „unsicher“.
