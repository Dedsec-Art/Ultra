# Ultra

**English** · [Deutsch](README.md)

Ultra is a Windows desktop application for archiving your own DVDs and Blu-rays
with MakeMKV while preserving the selected source streams. It supports
TV-series discs, ISO and BDMV sources, conservative episode-order detection,
track selection, metadata management, and verifiable 1:1 stream preservation.

> Both the documentation and the application interface are available in
> English and German. Change the interface under **Settings → Appearance →
> Language**; the visible application updates immediately.

## Key features

- stream-preserving MakeMKV workflow that never re-encodes audio, video, or
  subtitle streams
- support for ISO, BDMV, DVD, and physical-disc sources
- weighted episode-order detection with fail-closed consensus
- visible progress during lengthy ISO checks and MakeMKV stages
- live-switchable English and German application interface
- Windows DPAPI protection for locally stored API credentials
- atomic configuration and status files
- comprehensive test runner with no pytest dependency

## Improve Ultra together

Ultra is an open community project. Contributions of every size and from every
experience level are welcome, including bug reports, new ideas, documentation,
tests, and code:

- [discuss questions and ideas with the community](https://github.com/Dedsec-Art/Ultra/discussions)
- [report a bug or request a feature](https://github.com/Dedsec-Art/Ultra/issues/new/choose)
- [submit a change as a pull request](https://github.com/Dedsec-Art/Ultra/pulls)
- read the [contribution guide](CONTRIBUTING.en.md) and the
  [Code of Conduct](CODE_OF_CONDUCT.en.md)

Accepted changes are merged into `main` after collaborative review and
successful CI checks. User-facing improvements and new features are documented
in the [changelog](CHANGELOG.en.md) and published through
[GitHub Releases](https://github.com/Dedsec-Art/Ultra/releases).
Never post credentials, personal paths, disc identifiers, complete logs, or
media files. Report security vulnerabilities privately as described in
[SECURITY.en.md](SECURITY.en.md).

## Requirements

- Windows 10 or 11
- Python 3.10 through 3.14
- [MakeMKV](https://www.makemkv.com/) and
  [MKVToolNix](https://mkvtoolnix.download/)
- optional: ffmpeg, VLC, HandBrakeCLI, and Tesseract

## Development installation

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install --require-hashes `
  --only-binary=:all: -r ripper_py\requirements.lock
.\.venv\Scripts\python.exe run_ultra.py
```

Alternatively, use the Windows launchers `Ultra setup.bat` and
`Ultra starten.bat`.

## Configuration and secrets

The local `ripper_py/ripper_config.ini` file is created on first launch and is
intentionally excluded from Git. API keys are entered through the user
interface and stored encrypted with Windows DPAPI. Configuration files, logs,
disc histories, cache files, and ripped media must never be included in
commits.

Before every commit, run:

```powershell
python tools\check_public_tree.py
python -m ripper_py.tests.run_all
```

The release scanner reports only the category, file, and line number. It never
prints the values of any detected keys.

## Tests

```powershell
python -m unittest discover -s ripper_py\tests
python -m ripper_py.tests.run_all
```

The second command is authoritative because it also discovers standalone
`test_*` functions.

## Documentation

- [User guide](ANLEITUNG.en.md)
- [Feature manual (German)](ripper_py/Ultra-Handbuch.md)
- [Security and robustness analysis (German)](ANALYSE_SICHERHEIT_ROBUSTHEIT.md)
- [UI design system (German)](UI_DESIGN_SYSTEM.md)

## Legal notice

Ultra is intended exclusively for media whose archival is lawful in the place
where it is used. Users are solely responsible for complying with copyright
law, copy-protection rules, and the license terms of external tools.

## License

Ultra is released under the [MIT License](LICENSE).
Copyright © 2026 Dedsec.
