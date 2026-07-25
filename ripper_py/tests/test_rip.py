#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests fuer core/rip.py – MakeMKV-Wrapper mit injizierbarem Runner (kein
Laufwerk, kein MakeMKV noetig). Kern: INV-6 (Neustart rippt nichts doppelt).

Ausfuehren:  python tests/test_rip.py   (oder pytest)
"""
import os
import sys
import tempfile
from unittest import mock
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parents[0] / "core"))

import rip                  # noqa: E402


class _FakeRunner:
    """Zeichnet Aufrufe auf und simuliert MakeMKV-Seiteneffekte."""

    def __init__(self, rc=0, make_backup=None, make_files=True,
                 partial_on_failure=False):
        self.calls = []
        self.rc = rc
        self.make_backup = make_backup      # Pfad, unter dem BDMV entstehen soll
        self.make_files = make_files
        self.partial_on_failure = partial_on_failure

    def __call__(self, cmd, timeout_s):
        self.calls.append((list(cmd), timeout_s))
        if self.rc == 0 and "backup" in cmd and self.make_backup:
            pl = Path(self.make_backup) / "BDMV" / "PLAYLIST"
            pl.mkdir(parents=True, exist_ok=True)
            (pl / "00001.mpls").write_bytes(b"MPLS0200")
        if (self.rc == 0 or self.partial_on_failure) and "mkv" in cmd and self.make_files:
            dest = Path(cmd[-1])
            tid = cmd[-2]
            dest.mkdir(parents=True, exist_ok=True)
            content = (b"\x1a\x45\xdf\xa3ebml\x18\x53\x80\x67payload"
                       + b"x" * (64 * 1024)
                       if self.rc == 0
                       else b"\x1a\x45")
            (dest / f"title_t{int(tid):02d}.mkv").write_bytes(content)
        return self.rc, "TINFO:0,2,0,\"ok\"" if self.rc == 0 else "MSG: Fehler"


def _fake_exe(td):
    exe = Path(td) / "makemkvcon64.exe"
    exe.write_bytes(b"stub")
    return str(exe)


def _fixture_validator(path):
    """Die MakeMKV-Fixture ist kein echter Container; Vollscan separat testen."""
    return rip._valid_mkv(path), "Fixture-Struktur ungueltig"


def _rip_titles(*args, **kwargs):
    kwargs.setdefault("validator", _fixture_validator)
    return rip.rip_titles(*args, **kwargs)


def test_find_makemkvcon_explicit():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        assert rip.find_makemkvcon(exe) == exe
    # Standardpfade ausblenden, damit der Negativfall auch auf einem Rechner
    # mit installiertem MakeMKV wirklich geprueft wird.
    with mock.patch.object(rip, "_MAKEMKV_PATHS", ()):
        assert rip.find_makemkvcon("C:/gibt/es/nicht.exe") is None


def test_backup_and_idempotence():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        dest = Path(td) / "backup"
        runner = _FakeRunner(make_backup=dest)
        r1 = rip.backup("disc:0", dest, exe=exe, runner=runner)
        assert r1["ok"] and not r1["skipped"]
        assert (dest / rip.BACKUP_MARKER).exists()
        assert len(runner.calls) == 1
        assert "--decrypt" in runner.calls[0][0]
        # Neustart: fertiges Backup wird uebersprungen, kein zweiter Lauf (INV-6)
        r2 = rip.backup("disc:0", dest, exe=exe, runner=runner)
        assert r2["ok"] and r2["skipped"]
        assert len(runner.calls) == 1


def test_backup_failure_no_marker():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        dest = Path(td) / "backup"
        runner = _FakeRunner(rc=1)
        r = rip.backup("disc:0", dest, exe=exe, runner=runner)
        assert not r["ok"] and not (dest / rip.BACKUP_MARKER).exists()


def test_rip_titles_only_skips_verified_completion():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        dest = Path(td) / "rips"
        dest.mkdir()
        # Eine vorhandene Datei ohne Completion-Marker ist nicht vertrauenswuerdig.
        (dest / "title_t00.mkv").write_bytes(b"teilweise")
        runner = _FakeRunner()
        titles = [{"tid": 0, "out_name": "title_t00.mkv"},
                  {"tid": 1, "out_name": "title_t01.mkv"}]
        r = _rip_titles("disc:0", titles, dest, exe=exe,
                        runner=runner, minlength=1200)
        by = {x["tid"]: x["status"] for x in r["results"]}
        assert not r["ok"] and by == {0: "failed", 1: "ripped"}
        assert len(runner.calls) == 1
        assert any(a.startswith("--minlength=") for a in runner.calls[0][0])
        assert (dest / "title_t00.mkv").read_bytes() == b"teilweise"
        assert not (dest / ("title_t00.mkv" + rip.RIP_MARKER_SUFFIX)).exists()

        # Nach expliziter Bereinigung darf nur der fehlende Titel laufen.
        (dest / "title_t00.mkv").unlink()
        r2 = _rip_titles("disc:0", titles, dest, exe=exe, runner=runner)
        assert r2["ok"]
        assert {x["tid"]: x["status"] for x in r2["results"]} == {
            0: "ripped", 1: "skipped"}
        assert len(runner.calls) == 2
        r3 = _rip_titles("disc:0", titles, dest, exe=exe, runner=runner)
        assert r3["ok"] and all(
            x["status"] == "skipped" for x in r3["results"])
        assert len(runner.calls) == 2


def test_rip_failure_reported():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        runner = _FakeRunner(rc=1)
        r = _rip_titles("disc:0", [{"tid": 0, "out_name": "t.mkv"}],
                        Path(td) / "out", exe=exe, runner=runner)
        assert not r["ok"] and r["results"][0]["status"] == "failed"
        assert r["results"][0]["error"]


def test_partial_failure_is_cleaned_and_reripped():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        dest = Path(td) / "out"
        bad = _FakeRunner(rc=1, partial_on_failure=True)
        title = [{"tid": 0, "out_name": "title_t00.mkv"}]
        first = _rip_titles("disc:0", title, dest, exe=exe, runner=bad)
        assert not first["ok"] and first["results"][0]["status"] == "failed"
        assert not (dest / "title_t00.mkv").exists()
        assert not (dest / ("title_t00.mkv" + rip.RIP_MARKER_SUFFIX)).exists()
        assert not list(dest.glob("*.partial"))

        good = _FakeRunner()
        second = _rip_titles("disc:0", title, dest, exe=exe, runner=good)
        assert second["ok"] and second["results"][0]["status"] == "ripped"
        assert len(good.calls) == 1


def test_changed_completed_mkv_bleibt_fail_closed_erhalten():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        dest = Path(td) / "out"
        runner = _FakeRunner()
        title = [{"tid": 0, "out_name": "title_t00.mkv"}]
        assert _rip_titles("disc:0", title, dest, exe=exe, runner=runner)["ok"]
        changed = b"\x1a\x45\xdf\xa3ebml\x18\x53\x80\x67veraendert"
        (dest / "title_t00.mkv").write_bytes(changed)
        again = _rip_titles("disc:0", title, dest, exe=exe, runner=runner)
        assert not again["ok"] and again["results"][0]["status"] == "failed"
        assert (dest / "title_t00.mkv").read_bytes() == changed
        assert len(runner.calls) == 1


def test_completion_marker_bindet_den_vollstaendigen_datei_hash():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        dest = Path(td) / "out"
        runner = _FakeRunner()
        title = [{"tid": 0, "out_name": "title_t00.mkv"}]
        first = _rip_titles(
            "disc:0", title, dest, exe=exe, runner=runner)
        assert first["ok"]
        target = dest / "title_t00.mkv"
        before = target.stat()
        replacement = bytearray(target.read_bytes())
        replacement[-1] = (replacement[-1] + 1) % 256
        target.write_bytes(bytes(replacement))
        os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))

        again = _rip_titles(
            "disc:0", title, dest, exe=exe, runner=runner)

        assert not again["ok"]
        assert again["results"][0]["status"] == "failed"
        assert len(runner.calls) == 1


def test_fehlgeschlagener_paketvalidator_verhindert_commit():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        dest = Path(td) / "out"
        result = rip.rip_titles(
            "disc:0", [{"tid": 0, "out_name": "title_t00.mkv"}], dest,
            exe=exe, runner=_FakeRunner(),
            validator=lambda _path: (False, "Paket-Vollscan fehlgeschlagen"))

        assert not result["ok"]
        assert "Paket-Vollscan" in result["results"][0]["error"]
        assert not (dest / "title_t00.mkv").exists()
        assert not (dest / ("title_t00.mkv" + rip.RIP_MARKER_SUFFIX)).exists()


def test_existing_marker_and_target_are_preserved():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        dest = Path(td) / "out"
        dest.mkdir()
        target = dest / "title_t00.mkv"
        marker = dest / (target.name + rip.RIP_MARKER_SUFFIX)
        target.write_bytes(b"fremde-mkv")
        marker.write_text("fremder-marker", encoding="utf-8")
        runner = _FakeRunner()

        result = _rip_titles(
            "disc:0", [{"tid": 0, "out_name": target.name}], dest,
            exe=exe, runner=runner)

        assert not result["ok"] and runner.calls == []
        assert target.read_bytes() == b"fremde-mkv"
        assert marker.read_text(encoding="utf-8") == "fremder-marker"


def test_target_created_during_runner_is_not_overwritten():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        dest = Path(td) / "out"
        target = dest / "title_t00.mkv"
        base = _FakeRunner()

        def raced_runner(cmd, timeout_s):
            result = base(cmd, timeout_s)
            target.write_bytes(b"race-winner")
            return result

        result = _rip_titles(
            "disc:0", [{"tid": 0, "out_name": target.name}], dest,
            exe=exe, runner=raced_runner)

        assert not result["ok"]
        assert target.read_bytes() == b"race-winner"
        stages = list(dest.glob(".rip-*.partial/title_t00.mkv"))
        assert len(stages) == 1 and rip._valid_mkv(stages[0])


def test_marker_created_during_publish_is_not_overwritten():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        dest = Path(td) / "out"
        marker = dest / ("title_t00.mkv" + rip.RIP_MARKER_SUFFIX)
        real_move = rip._move_no_replace

        def raced_move(source, target):
            if Path(target) == marker:
                marker.write_text("race-marker", encoding="utf-8")
            return real_move(source, target)

        with mock.patch.object(rip, "_move_no_replace", side_effect=raced_move):
            result = _rip_titles(
                "disc:0", [{"tid": 0, "out_name": "title_t00.mkv"}], dest,
                exe=exe, runner=_FakeRunner())

        assert not result["ok"]
        assert marker.read_text(encoding="utf-8") == "race-marker"
        assert (dest / "title_t00.mkv").is_file()


def test_duplicate_output_names_fail_before_runner():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        runner = _FakeRunner()
        result = _rip_titles("disc:0", [
            {"tid": 0, "out_name": "TITLE_T00.mkv"},
            {"tid": 1, "out_name": "title_t00.mkv"},
        ], Path(td) / "out", exe=exe, runner=runner)

        assert not result["ok"] and runner.calls == []
        assert all(item["status"] == "failed" for item in result["results"])


def test_truncated_ebml_is_not_marked_complete():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)

        def truncated_runner(cmd, _timeout_s):
            stage = Path(cmd[-1])
            stage.mkdir(parents=True, exist_ok=True)
            # EBML- und Segment-Magic allein sind noch kein kompletter Container.
            (stage / "title_t00.mkv").write_bytes(
                b"\x1a\x45\xdf\xa3\x18\x53\x80\x67xxxx")
            return 0, "ok"

        dest = Path(td) / "out"
        result = _rip_titles(
            "disc:0", [{"tid": 0, "out_name": "title_t00.mkv"}], dest,
            exe=exe, runner=truncated_runner)

        assert not result["ok"]
        assert not (dest / "title_t00.mkv").exists()
        assert not (dest / ("title_t00.mkv" + rip.RIP_MARKER_SUFFIX)).exists()


def test_malformed_tid_minlength_and_names_do_not_run():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        runner = _FakeRunner()
        dest = Path(td) / "out"
        bad_min = _rip_titles(
            "disc:0", [{"tid": 0, "out_name": "title_t00.mkv"}], dest,
            exe=exe, runner=runner, minlength="12.5")
        assert not bad_min["ok"] and runner.calls == []

        bad_titles = _rip_titles("disc:0", [
            {"tid": "x", "out_name": "title_tx.mkv"},
            {"tid": True, "out_name": "title_t01.mkv"},
            {"tid": 2.5, "out_name": "title_t02.mkv"},
            {"tid": 3, "out_name": "../ausbruch.mkv"},
            {"tid": 4, "out_name": "CON.mkv"},
            {"tid": 5, "out_name": "ungueltig?.mkv"},
            {"tid": 6, "out_name": "punkt.mkv."},
        ], dest, exe=exe, runner=runner)
        assert not bad_titles["ok"]
        assert all(item["status"] == "failed" for item in bad_titles["results"])
        assert runner.calls == []


def test_backup_marker_is_atomic_and_verified():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        dest = Path(td) / "backup"
        runner = _FakeRunner(make_backup=dest)
        original = rip._manifest.atomic_write_text
        with mock.patch.object(rip._manifest, "atomic_write_text", wraps=original) as write:
            result = rip.backup("disc:0", dest, exe=exe, runner=runner)
        assert result["ok"] and write.call_count == 1

    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        dest = Path(td) / "backup"
        runner = _FakeRunner(make_backup=dest)
        with mock.patch.object(rip._manifest, "atomic_write_text", return_value=None):
            result = rip.backup("disc:0", dest, exe=exe, runner=runner)
        assert not result["ok"]
        assert "Marker" in result["error"]


def test_public_functions_never_throw_on_malformed_inputs():
    class Exploding:
        def __str__(self):
            raise RuntimeError("boom")

        def __fspath__(self):
            raise RuntimeError("boom")

        def __bool__(self):
            raise RuntimeError("boom")

    bad = Exploding()
    with mock.patch.object(rip, "_MAKEMKV_PATHS", ()):
        assert rip.find_makemkvcon(bad) is None
        assert rip.info(bad, exe=bad)[0] is False
        assert rip.backup(bad, bad, exe=bad)["ok"] is False
        assert _rip_titles(bad, bad, bad, exe=bad)["ok"] is False
        assert rip.write_rip_manifest(bad, bad, bad, bad, bad) == []


def test_manifest_write_does_not_report_silent_noop():
    with tempfile.TemporaryDirectory() as td:
        with mock.patch.object(rip._manifest, "atomic_write_text", return_value=None):
            written = rip.write_rip_manifest(
                td, "disc:0", {"ok": True}, {"results": []}, "TINFO:x")
        assert written == []
        assert not (Path(td) / "rip_manifest.json").exists()


def test_info_and_manifest():
    with tempfile.TemporaryDirectory() as td:
        exe = _fake_exe(td)
        runner = _FakeRunner()
        ok, raw = rip.info("disc:0", exe=exe, runner=runner)
        assert ok and "TINFO" in raw
        written = rip.write_rip_manifest(td, "disc:0",
                                         {"ok": True}, {"results": []}, raw)
        assert "rip_manifest.json" in written
        assert (Path(td) / "makemkv_info.json").exists()


# ── Eingebauter Runner (ohne pytest) ──────────────────────────────────────────

def _run():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS  {t.__name__}")
            passed += 1
        except Exception as e:
            print(f"  FAIL  {t.__name__}: {type(e).__name__}: {e}")
            failed += 1
    print(f"\n{passed} bestanden, {failed} fehlgeschlagen, {len(tests)} gesamt")
    return failed == 0


if __name__ == "__main__":
    sys.exit(0 if _run() else 1)
