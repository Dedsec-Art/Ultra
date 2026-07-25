## Änderung / Change

<!-- Problem und Lösung kurz beschreiben. / Briefly describe the problem and solution. -->

## Bezug / Related work

<!-- Issue oder Diskussion verlinken, z. B. Fixes #123. / Link the related issue or discussion. -->

## Sicherheits- und Datenschutzwirkung / Security and privacy impact

<!-- Auswirkungen auf Secrets, Pfade, Logs, Medien und Netzwerkzugriffe. /
     Describe effects on secrets, paths, logs, media, and network access. -->

## Nutzerwirkung und Dokumentation / User impact and documentation

<!-- Sichtbare Änderungen, Kompatibilität und Dokumentation nennen. /
     Describe visible changes, compatibility, and updated documentation. -->

## Reihenfolge und 1:1-Garantie / Ordering and 1:1 guarantee

<!-- Auswirkungen auf Reihenfolge-Stimmen, Konfidenz und den verlustfreien
     Workflow nennen. Bei keiner Auswirkung „keine“ schreiben. /
     Describe effects on ordering votes, confidence, and the lossless workflow.
     Write “none” when the change has no effect. -->

## Prüfung / Verification

- [ ] `python tools\check_public_tree.py`
- [ ] `python -m ripper_py.tests.run_all`
- [ ] Nicht zutreffend oder für Fehlerkorrekturen wurde ein Regressionstest
      ergänzt. / Not applicable, or a regression test was added for a bug fix.
- [ ] Nicht zutreffend oder nutzerrelevante Änderungen sind dokumentiert.
      / Not applicable, or user-facing changes are documented.
- [ ] Tests und Beispiele verwenden ausschließlich synthetische Daten. /
      Tests and examples use synthetic data only.
- [ ] Es wurden keine API-Schlüssel, Tokens, persönlichen Pfade, Logs,
      Disc-Kennungen oder Mediendateien aufgenommen. / No API keys, tokens,
      personal paths, logs, disc identifiers, or media files were included.
- [ ] Der 1:1-Workflow lässt Video-, Audio- und Untertitelstreams byte-identisch;
      optionale Transcodes bleiben klar davon getrennt. / The 1:1 workflow keeps
      video, audio, and subtitle streams byte-identical; optional transcodes
      remain clearly separate.
- [ ] Unsichere Reihenfolgen werden nicht geraten und bleiben `None` oder
      ausdrücklich „unsicher“. / Uncertain orders are not guessed and remain
      `None` or explicitly marked as uncertain.
