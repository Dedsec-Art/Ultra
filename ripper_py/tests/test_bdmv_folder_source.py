"""Contracts for explicit local BDMV folder sources."""

from __future__ import annotations

import tempfile
import unittest
import os
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from ripper_py.core import source_binding
from ripper_py.core.engine import (RipJob, makemkv_scan_sources,
                                   makemkv_source_for_job)
from ripper_py.core.order_source_evidence import (
    OrderSourceRead, candidate_key as order_candidate_key)
from ripper_py.core.source_binding import (bdmv_source_fingerprint,
                                           bdmv_source_state,
                                           acquire_iso_source_lease,
                                           acquire_iso_source_lease_status,
                                           close_iso_source_lease,
                                           dvd_source_fingerprint,
                                           dvd_source_state,
                                           iso_source_fingerprint,
                                           iso_source_lease_matches,
                                           normalize_bdmv_root,
                                           normalize_dvd_root)
from ripper_py.gui import main_window
from ripper_py.gui.main_window import (RipperApp, _build_scan_source_binding,
                                       _build_scan_source_seed,
                                       _make_sealed_order_evidence,
                                       _run_bdmv_operation_sealed,
                                       _scan_source_binding_matches)


class _Var:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class _ImmediateThread:
    def __init__(self, target=None, **_kwargs):
        self.target = target

    def start(self):
        if self.target:
            self.target()


class BdmvFolderSourceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "Series Disc"
        playlist = self.root / "BDMV" / "PLAYLIST"
        stream = self.root / "BDMV" / "STREAM"
        playlist.mkdir(parents=True)
        stream.mkdir(parents=True)
        (self.root / "BDMV" / "CLIPINF").mkdir(parents=True)
        (self.root / "BDMV" / "JAR").mkdir(parents=True)
        (self.root / "BDMV" / "BDJO").mkdir(parents=True)
        (self.root / "AACS").mkdir(parents=True)
        (self.root / "CERTIFICATE").mkdir(parents=True)
        (self.root / "MAKEMKV" / "CMAP").mkdir(parents=True)
        (self.root / "BDMV" / "index.bdmv").write_bytes(b"INDX0200")
        (playlist / "00010.mpls").write_bytes(b"MPLS-ten")
        (playlist / "00020.mpls").write_bytes(b"MPLS-twenty")
        (self.root / "BDMV" / "CLIPINF" / "00001.clpi").write_bytes(
            b"CLPI-one")
        (stream / "00001.m2ts").write_bytes(b"media-not-read")
        (self.root / "BDMV" / "JAR" / "00000.jar").write_bytes(b"JAR-CODE-A")
        (self.root / "BDMV" / "JAR" / "menu_base.prop").write_bytes(
            b"EP01=00010")
        (self.root / "BDMV" / "BDJO" / "00000.bdjo").write_bytes(b"BDJO-A")
        (self.root / "AACS" / "Unit_Key_RO.inf").write_bytes(b"AACS-A")
        (self.root / "CERTIFICATE" / "id.bdmv").write_bytes(b"CERT-A")
        (self.root / "MAKEMKV" / "discattd.dat").write_bytes(b"DISC-A")
        (self.root / "MAKEMKV" / "CMAP" / "00010.cmap").write_bytes(
            b"CMAP-A")

    def tearDown(self):
        self._tmp.cleanup()

    def _bound_app(self, **overrides):
        token = bdmv_source_fingerprint(self.root)
        state = bdmv_source_state(self.root)
        values = {
            "_disc_root": str(self.root.resolve()),
            "_disc_letter": "",
            "_disc_type": "BD",
            "_disc_gen": 7,
            "_disc_source_fingerprint": token,
            "_disc_source_state": state,
            "_disc_source_state_check": None,
            "_drive_var": _Var(f"folder:{self.root.resolve()}"),
        }
        values["_accepted_scan_binding"] = _build_scan_source_binding(
            values["_drive_var"].get(), values["_disc_gen"], token)
        values.update(overrides)
        return SimpleNamespace(**values)

    def _sealed_evidence(self, app, titles, *, votes=(),
                         auto_order=(), auto_source=""):
        values = tuple(titles)
        read = OrderSourceRead(
            media_type="BD",
            candidate_key=order_candidate_key(values),
            candidate_ids=tuple(sorted(
                int(title.mpls_nr) for title in values)),
            votes=tuple(
                (str(name), tuple(order)) for name, order in votes),
            auto_order=tuple(auto_order),
            auto_source=str(auto_source),
            menu_episode_count=0,
            meta_title="",
            menu_type="",
            navigation_order=(),
            bdjo_entries=(),
            warner_first_episode=0,
            segment_entries=(),
            playlist_items=(),
        )
        return _make_sealed_order_evidence(
            "BD", str(self.root.resolve()),
            app._disc_source_fingerprint, app._disc_source_state,
            app._disc_gen, read)

    def test_active_bdmv_root_requires_exact_live_folder_binding(self):
        app = self._bound_app()
        expected = str(self.root.resolve())
        self.assertEqual(expected, RipperApp._active_bdmv_root(app))

        app._disc_gen += 1
        self.assertIsNone(RipperApp._active_bdmv_root(app))
        app._disc_gen -= 1
        app._drive_var.value = "disc:0"
        self.assertIsNone(RipperApp._active_bdmv_root(app))
        app._drive_var.value = f"folder:{expected}"
        app._disc_root = str(self.root.parent.resolve())
        self.assertIsNone(RipperApp._active_bdmv_root(app))
        app._disc_root = expected
        app._disc_source_fingerprint = "bdmv3:" + ("0" * 64)
        self.assertIsNone(RipperApp._active_bdmv_root(app))

    def test_active_bdmv_root_never_hashes_on_tk_thread(self):
        app = self._bound_app()
        with mock.patch(
                "ripper_py.gui.main_window.bdmv_source_fingerprint",
                side_effect=AssertionError("UI must not hash")):
            self.assertEqual(
                str(self.root.resolve()),
                RipperApp._active_bdmv_root(app))

    def test_active_bdmv_root_keeps_bound_disc_and_mounted_iso(self):
        expected = str(self.root.resolve())
        token = "bdmv3:" + ("a" * 64)
        disc = SimpleNamespace(
            _accepted_scan_binding=_build_scan_source_binding("disc:2", 4),
            _disc_gen=4, _drive_var=_Var("disc:2"),
            _disc_letter="X", _disc_type="BD",
            _disc_source_fingerprint=token,
            _disc_source_state=bdmv_source_state(self.root),
            _disc_source_state_check=None,
            _order_source_scan_proof=(token, expected, 4, "disc", "2"))
        with mock.patch(
                "ripper_py.gui.main_window.normalize_bdmv_root",
                return_value=expected):
            self.assertEqual(expected, RipperApp._active_bdmv_root(disc))
            disc._order_source_scan_proof = None
            self.assertIsNone(RipperApp._active_bdmv_root(disc))
            disc._order_source_scan_proof = (
                token, expected, 4, "disc", "2")

        iso = Path(self._tmp.name) / "disc.iso"
        iso.write_bytes(b"ISO")
        binding = _build_scan_source_binding(f"iso:{iso}", 5)
        self.assertIsNotNone(binding)
        mounted = SimpleNamespace(
            _accepted_scan_binding=binding,
            _disc_gen=5, _drive_var=_Var(binding.drive_value),
            _disc_letter="Y", _disc_type="BD",
            _disc_source_fingerprint=token,
            _disc_source_state=bdmv_source_state(self.root),
            _disc_source_state_check=None,
            _order_source_scan_proof=(
                token, expected, 5, "iso", binding.canonical))
        with mock.patch(
                "ripper_py.gui.main_window.normalize_bdmv_root",
                return_value=expected):
            self.assertEqual(expected, RipperApp._active_bdmv_root(mounted))
            mounted._disc_source_fingerprint = "bdmv3:" + ("b" * 64)
            self.assertIsNone(RipperApp._active_bdmv_root(mounted))
            mounted._disc_source_fingerprint = token
        mounted._drive_var.value = "disc:0"
        self.assertIsNone(RipperApp._active_bdmv_root(mounted))

    def test_root_normalization_is_explicit_local_and_case_stable(self):
        expected = str(self.root.resolve())
        self.assertEqual(normalize_bdmv_root(self.root), expected)
        self.assertEqual(normalize_bdmv_root(self.root / "BDMV"), expected)
        self.assertIsNone(normalize_bdmv_root(self.root.parent))
        self.assertIsNone(normalize_bdmv_root(r"\\server\share\Disc"))
        self.assertIsNone(normalize_bdmv_root("relative/Disc"))
        self.assertIsNone(normalize_bdmv_root(None))

    def test_fingerprint_is_fresh_and_candidate_bound(self):
        first = bdmv_source_fingerprint(self.root, (10, 20))
        second = bdmv_source_fingerprint(self.root, (20, 10))
        self.assertTrue(first and first.startswith("bdmv3:"))
        self.assertEqual(first, second)

        (self.root / "BDMV" / "PLAYLIST" / "00020.mpls").write_bytes(
            b"replacement")
        self.assertNotEqual(
            first, bdmv_source_fingerprint(self.root, (10, 20)))
        self.assertIsNone(bdmv_source_fingerprint(self.root, (10, 99)))

    def test_menu_code_bytes_are_bound_even_with_same_size_and_mtime(self):
        first = bdmv_source_fingerprint(self.root, (10, 20))
        self.assertTrue(first)
        for relative, replacement in (
                (Path("JAR") / "00000.jar", b"JAR-CODE-B"),
                (Path("BDJO") / "00000.bdjo", b"BDJO-B")):
            path = self.root / "BDMV" / relative
            original = path.read_bytes()
            original_stat = path.stat()
            self.assertEqual(len(original), len(replacement))
            path.write_bytes(replacement)
            os.utime(path, ns=(original_stat.st_atime_ns,
                               original_stat.st_mtime_ns))
            changed = bdmv_source_fingerprint(self.root, (10, 20))
            self.assertTrue(changed)
            self.assertNotEqual(first, changed)
            path.write_bytes(original)
            os.utime(path, ns=(original_stat.st_atime_ns,
                               original_stat.st_mtime_ns))

    def test_data_driven_menu_resources_are_also_bound(self):
        first = bdmv_source_fingerprint(self.root, (10, 20))
        path = self.root / "BDMV" / "JAR" / "menu_base.prop"
        original_stat = path.stat()
        path.write_bytes(b"EP01=00020")
        os.utime(path, ns=(original_stat.st_atime_ns,
                           original_stat.st_mtime_ns))
        changed = bdmv_source_fingerprint(self.root, (10, 20))
        self.assertTrue(first and changed)
        self.assertNotEqual(first, changed)

    def test_clipinf_bytes_are_bound_even_with_same_size_and_mtime(self):
        first = bdmv_source_fingerprint(self.root, (10, 20))
        path = self.root / "BDMV" / "CLIPINF" / "00001.clpi"
        original_stat = path.stat()
        path.write_bytes(b"CLPI-two")
        os.utime(path, ns=(original_stat.st_atime_ns,
                           original_stat.st_mtime_ns))
        changed = bdmv_source_fingerprint(self.root, (10, 20))
        self.assertTrue(first and changed)
        self.assertNotEqual(first, changed)

    def test_makemkv_and_certificate_source_data_are_bound(self):
        first = bdmv_source_fingerprint(self.root, (10, 20))
        for relative, replacement in (
                (Path("AACS") / "Unit_Key_RO.inf", b"AACS-B"),
                (Path("MAKEMKV") / "CMAP" / "00010.cmap", b"CMAP-B"),
                (Path("CERTIFICATE") / "id.bdmv", b"CERT-B")):
            path = self.root / relative
            original = path.read_bytes()
            original_stat = path.stat()
            path.write_bytes(replacement)
            os.utime(path, ns=(original_stat.st_atime_ns,
                               original_stat.st_mtime_ns))
            changed = bdmv_source_fingerprint(self.root, (10, 20))
            self.assertTrue(first and changed)
            self.assertNotEqual(first, changed)
            path.write_bytes(original)
            os.utime(path, ns=(original_stat.st_atime_ns,
                               original_stat.st_mtime_ns))

    def test_control_membership_race_fails_closed(self):
        original = source_binding._read_bound_file
        injected = False

        def raced_read(path, limit, expected_identity=None):
            nonlocal injected
            if not injected:
                injected = True
                (self.root / "BDMV" / "JAR" / "late.prop").write_bytes(
                    b"EP02=00020")
            return original(path, limit, expected_identity)

        with mock.patch.object(
                source_binding, "_read_bound_file", side_effect=raced_read):
            self.assertIsNone(
                source_binding.bdmv_source_fingerprint(
                    self.root, (10, 20)))

    def test_stream_membership_race_fails_closed(self):
        original = source_binding._read_bound_file
        injected = False

        def raced_read(path, limit, expected_identity=None):
            nonlocal injected
            if not injected:
                injected = True
                (self.root / "BDMV" / "STREAM" / "00002.m2ts").write_bytes(
                    b"late-media")
            return original(path, limit, expected_identity)

        with mock.patch.object(
                source_binding, "_read_bound_file", side_effect=raced_read):
            self.assertIsNone(
                source_binding.bdmv_source_fingerprint(
                    self.root, (10, 20)))

    def test_makemkv_membership_race_fails_closed(self):
        original = source_binding._read_bound_file
        injected = False

        def raced_read(path, limit, expected_identity=None):
            nonlocal injected
            if not injected:
                injected = True
                (self.root / "MAKEMKV" / "CMAP" / "late.cmap").write_bytes(
                    b"LATE")
            return original(path, limit, expected_identity)

        with mock.patch.object(
                source_binding, "_read_bound_file", side_effect=raced_read):
            self.assertIsNone(
                source_binding.bdmv_source_fingerprint(
                    self.root, (10, 20)))

    def test_human_order_signature_changes_with_menu_resources(self):
        titles = [
            SimpleNamespace(
                tid=1, mpls_nr=10, has_mpls=True, duration_secs=1200,
                chapters=6, size_bytes=1_000_000, seg_map="1"),
            SimpleNamespace(
                tid=2, mpls_nr=20, has_mpls=True, duration_secs=1300,
                chapters=6, size_bytes=2_000_000, seg_map="2"),
        ]
        app = SimpleNamespace(
            _disc_name="Series Disc",
            _disc_root=str(self.root.resolve()),
            _disc_letter="", _disc_content_hash="", _disc_gen=4,
            _drive_var=_Var(f"folder:{self.root.resolve()}"))
        first_token = bdmv_source_fingerprint(self.root)
        app._disc_source_fingerprint = first_token
        app._disc_source_state = bdmv_source_state(self.root)
        app._disc_source_state_check = None
        app._accepted_scan_binding = _build_scan_source_binding(
            app._drive_var.get(), app._disc_gen, first_token)
        app._order_source_scan_proof = (
            first_token, str(self.root.resolve()), app._disc_gen,
            "folder", str(self.root.resolve()))
        first = RipperApp._disc_order_signature(app, titles)
        self.assertTrue(first.startswith("v3|"))

        path = self.root / "BDMV" / "JAR" / "menu_base.prop"
        path.write_bytes(b"EP01=00020")
        second_token = bdmv_source_fingerprint(self.root)
        app._disc_source_fingerprint = second_token
        app._disc_source_state = bdmv_source_state(self.root)
        app._disc_source_state_check = None
        app._accepted_scan_binding = _build_scan_source_binding(
            app._drive_var.get(), app._disc_gen, second_token)
        app._order_source_scan_proof = (
            second_token, str(self.root.resolve()), app._disc_gen,
            "folder", str(self.root.resolve()))
        second = RipperApp._disc_order_signature(app, titles)
        self.assertTrue(second.startswith("v3|"))
        self.assertNotEqual(first, second)

    def test_empty_makemkv_disc_name_still_has_bound_order_signature(self):
        titles = [
            SimpleNamespace(
                tid=1, mpls_nr=10, has_mpls=True, duration_secs=1200,
                chapters=6, size_bytes=1_000_000, seg_map="1"),
            SimpleNamespace(
                tid=2, mpls_nr=20, has_mpls=True, duration_secs=1300,
                chapters=6, size_bytes=2_000_000, seg_map="2"),
        ]
        app = self._bound_app(
            _disc_name="", _disc_content_hash="")
        with mock.patch(
                "ripper_py.gui.main_window.bdmv_source_fingerprint",
                side_effect=AssertionError("UI must not hash")):
            signature = RipperApp._disc_order_signature(app, titles)
        self.assertTrue(signature.startswith("v3|"))

    def test_folder_root_reaches_auto_clip_and_all_disc_votes(self):
        titles = [
            SimpleNamespace(
                tid=1, mpls_nr=10, has_mpls=True, duration_secs=1200),
            SimpleNamespace(
                tid=2, mpls_nr=20, has_mpls=True, duration_secs=1300),
        ]
        app = self._bound_app(
            _mode=_Var("Serie"),
            _title_order=[1, 2],
            _titles={1: titles[0], 2: titles[1]},
            _disc_votes_cache=None,
            _cfg={"SegmentOrder": "0"},
            _bdpl_order=None,
            _discdb_order=None,
            _disc_name="",
            _txt_name=_Var(""),
            _staffel=_Var("1"),
            _ep_runtimes={},
            _ep_value=lambda: 1,
            _log=mock.Mock(),
        )
        evidence = self._sealed_evidence(
            app, titles,
            votes=(
                ("Play-All", (20, 10)),
                ("Men\u00fc", (20, 10)),
                ("Datei-Zeit", (20, 10)),
                ("Clip", (20, 10)),
            ),
            auto_order=(20, 10),
            auto_source="der versiegelten Play-All-Playlist")
        self.assertIsNotNone(evidence)
        app._disc_votes_cache = evidence
        with mock.patch.object(
                main_window, "read_bdmv_order_source",
                side_effect=AssertionError("UI must not read disc")):
            ordered, remembered = RipperApp._apply_auto_order(app, titles)
        self.assertEqual([2, 1], [title.tid for title in ordered])
        self.assertFalse(remembered)

        with mock.patch.object(
                main_window, "read_bdmv_order_source",
                side_effect=AssertionError("UI must not read disc")):
            clipped = RipperApp._apply_clip_order(app, titles)
        self.assertEqual([2, 1], [title.tid for title in clipped])

        with mock.patch.object(
                main_window, "read_bdmv_order_source",
                side_effect=AssertionError("UI must not read disc")), \
             mock.patch(
                 "ripper_py.core.order_vote.load_series_patterns",
                 return_value={}), \
             mock.patch(
                 "ripper_py.core.order_vote.runtime_method",
                 return_value=None):
            methods = RipperApp._compute_order_methods(app)
        self.assertEqual((20, 10), methods["Play-All"])
        self.assertEqual((20, 10), methods["Men\u00fc"])
        self.assertEqual((20, 10), methods["Datei-Zeit"])
        self.assertEqual((20, 10), methods["Clip"])

    def test_visible_order_tools_receive_the_bound_folder_root(self):
        root = str(self.root.resolve())
        titles = {
            1: SimpleNamespace(
                tid=1, mpls_nr=10, has_mpls=True, duration_secs=1200),
            2: SimpleNamespace(
                tid=2, mpls_nr=20, has_mpls=True, duration_secs=1300),
        }
        app = self._bound_app(
            _title_order=[1, 2],
            _titles=titles,
            _disc_name="",
            _mode=_Var("Serie"),
            _cfg={"UseBdplOrder": "1"},
            _order_locked=False,
            _log=mock.Mock(),
            _log_vote_report=mock.Mock(),
            _populate_titles=mock.Mock(),
            _select_title=mock.Mock(),
            _update_ep_title=mock.Mock(),
            _update_preview=mock.Mock(),
            _remember_disc_order=mock.Mock(),
            _bdpl_show_compare=mock.Mock(),
            _apply_bdpl_result=mock.Mock(),
            after=lambda _delay, callback: callback(),
        )

        diagnose = mock.Mock(return_value=["ok"])
        with mock.patch(
                "ripper_py.gui.main_window.threading.Thread",
                _ImmediateThread), mock.patch(
                "ripper_py.core.diagnose.diagnose_disc", diagnose):
            RipperApp._diagnose_order(app)
        diagnose.assert_called_once_with(root)

        structure = mock.Mock(return_value={"ok": False, "errors": [],
                                            "written": []})
        with mock.patch(
                "ripper_py.gui.main_window.threading.Thread",
                _ImmediateThread), mock.patch(
                "ripper_py.core.analyze.analyze_bdmv", structure):
            RipperApp._analyze_structure(app)
        self.assertEqual(root, structure.call_args.args[0])
        self.assertEqual("Series Disc",
                         structure.call_args.kwargs["disc_id"])

        menu = mock.Mock(return_value=["ok"])
        with mock.patch(
                "ripper_py.gui.main_window.threading.Thread",
                _ImmediateThread), mock.patch(
                "ripper_py.core.menu_static.diagnose_menu", menu):
            RipperApp._menu_inspect(app)
        self.assertEqual(root, menu.call_args.args[0])

        evidence = self._sealed_evidence(
            app, list(titles.values()))
        self.assertIsNotNone(evidence)
        app._disc_votes_cache = evidence
        with mock.patch.object(
                main_window, "read_bdmv_order_source",
                side_effect=AssertionError("UI must not read disc")), \
             mock.patch.object(main_window.messagebox, "showinfo"):
            RipperApp._segmap_show(app)
            RipperApp._bdjo_show(app)

        with mock.patch.object(
                main_window, "read_bdmv_order_source",
                side_effect=AssertionError("UI must not read disc")), \
             mock.patch(
                 "ripper_py.gui.main_window.messagebox.showinfo"):
            RipperApp._playall_order(app)
        app._remember_disc_order.assert_not_called()

        bdpl_run = mock.Mock(return_value=([], "no result"))
        app._find_bdpl = mock.Mock(return_value="bdpl.exe")
        app._run_bdpl_order = bdpl_run
        with mock.patch(
                "ripper_py.gui.main_window.threading.Thread",
                _ImmediateThread):
            RipperApp._bdpl_check(app)
        bdpl_run.assert_called_once_with(str(Path(root) / "BDMV"))

        bdpl_run.reset_mock()
        with mock.patch(
                "ripper_py.gui.main_window.threading.Thread",
                _ImmediateThread):
            RipperApp._start_bdpl_order_async(app)
        bdpl_run.assert_called_once_with(str(Path(root) / "BDMV"))

    def test_menu_code_oversize_and_symlink_fail_closed(self):
        jar = self.root / "BDMV" / "JAR" / "oversize.jar"
        with jar.open("wb") as handle:
            handle.truncate(128 * 1024 * 1024 + 1)
        self.assertIsNone(bdmv_source_fingerprint(self.root, (10, 20)))
        jar.unlink()

        target = self.root / "outside.jar"
        target.write_bytes(b"outside")
        link = self.root / "BDMV" / "JAR" / "linked.jar"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is unavailable on this Windows setup")
        self.assertIsNone(bdmv_source_fingerprint(self.root, (10, 20)))

    def test_playlist_directory_link_outside_root_fails_closed(self):
        linked_root = Path(self._tmp.name) / "Linked Disc"
        bdmv = linked_root / "BDMV"
        bdmv.mkdir(parents=True)
        (bdmv / "index.bdmv").write_bytes(b"INDX0200")
        outside = Path(self._tmp.name) / "Outside Playlists"
        outside.mkdir()
        (outside / "00010.mpls").write_bytes(b"MPLS-outside")
        try:
            (bdmv / "PLAYLIST").symlink_to(
                outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks are unavailable on this Windows setup")
        self.assertIsNone(bdmv_source_fingerprint(linked_root, (10,)))

    def test_full_fingerprint_binds_stream_layout_without_media_reads(self):
        first = bdmv_source_fingerprint(self.root)
        self.assertTrue(first)
        stream = self.root / "BDMV" / "STREAM" / "00001.m2ts"
        stream.write_bytes(b"different-size-layout")
        self.assertNotEqual(first, bdmv_source_fingerprint(self.root))

    def _dvd_root(self):
        root = Path(self._tmp.name) / "DVD Disc"
        video_ts = root / "VIDEO_TS"
        video_ts.mkdir(parents=True, exist_ok=True)
        (video_ts / "VIDEO_TS.IFO").write_bytes(b"DVD-INDEX")
        (video_ts / "VIDEO_TS.BUP").write_bytes(b"DVD-BACKUP")
        (video_ts / "VTS_01_0.IFO").write_bytes(b"TITLE-IFO")
        (video_ts / "VTS_01_1.VOB").write_bytes(b"media-layout")
        return root

    def test_dvd_fingerprint_binds_control_bytes_and_vob_layout(self):
        root = self._dvd_root()
        first = dvd_source_fingerprint(root)
        self.assertTrue(first and first.startswith("dvd1:"))
        first_state = dvd_source_state(root)
        self.assertTrue(first_state.startswith("dvd-state1:"))
        self.assertEqual(normalize_dvd_root(root / "VIDEO_TS"), str(root.resolve()))

        vob = root / "VIDEO_TS" / "VTS_01_1.VOB"
        original_stat = vob.stat()
        original = vob.read_bytes()
        vob.write_bytes(b"x" * len(original))
        os.utime(vob, ns=(
            original_stat.st_atime_ns,
            original_stat.st_mtime_ns + 1_000_000_000))
        self.assertEqual(first, dvd_source_fingerprint(root))
        self.assertNotEqual(first_state, dvd_source_state(root))
        vob.write_bytes(original + b"x")
        self.assertNotEqual(first, dvd_source_fingerprint(root))

        vob.write_bytes(original)
        (root / "VIDEO_TS" / "VTS_01_0.IFO").write_bytes(b"changed-control")
        self.assertNotEqual(first, dvd_source_fingerprint(root))

    def test_dvd_order_signature_uses_exact_scan_fingerprint(self):
        root = self._dvd_root()
        canonical = str(root.resolve())
        token = dvd_source_fingerprint(root)
        titles = [
            SimpleNamespace(
                tid=1, has_mpls=False, duration_secs=1200,
                chapters=6, size_bytes=1_000_000, seg_map=""),
            SimpleNamespace(
                tid=2, has_mpls=False, duration_secs=1300,
                chapters=6, size_bytes=2_000_000, seg_map=""),
        ]
        app = SimpleNamespace(
            _disc_name="", _disc_content_hash="", _disc_gen=4,
            _drive_var=_Var("disc:3"),
            _accepted_scan_binding=_build_scan_source_binding("disc:3", 4),
            _disc_type="DVD", _disc_letter="Y",
            _disc_dvd_root=canonical,
            _disc_source_fingerprint=token,
            _disc_source_state=dvd_source_state(root),
            _disc_source_state_check=None,
            _order_source_scan_proof=(token, canonical, 4, "disc", "3"),
        )

        def normalize(value):
            text = str(value or "")
            return (canonical if text == canonical
                    or text.upper().startswith("Y:") else None)

        with mock.patch(
                "ripper_py.gui.main_window.normalize_dvd_root",
                side_effect=normalize):
            first = RipperApp._disc_order_signature(app, titles)
            self.assertTrue(first.startswith("v3|"))
            app._disc_source_fingerprint = "dvd1:" + ("0" * 64)
            self.assertEqual("", RipperApp._disc_order_signature(app, titles))
            app._order_source_scan_proof = (
                app._disc_source_fingerprint, canonical, 4, "disc", "3")
            second = RipperApp._disc_order_signature(app, titles)
            self.assertTrue(second.startswith("v3|"))
            self.assertNotEqual(first, second)

    def test_engine_uses_only_file_source_and_never_disc_zero_fallback(self):
        token = bdmv_source_fingerprint(self.root)
        job = RipJob()
        job.disc_index = 0
        job.folder_path = str(self.root)
        job.folder_fingerprint = token
        self.assertEqual(
            makemkv_source_for_job(job), f"file:{self.root.resolve()}")
        self.assertEqual(
            makemkv_scan_sources(0, folder_path=str(self.root)),
            (f"file:{self.root.resolve()}",))
        self.assertIsNone(makemkv_source_for_job(
            job, is_cancelled=lambda: True))

        job.folder_fingerprint = ""
        self.assertIsNone(makemkv_source_for_job(job))
        job.folder_fingerprint = token
        job.iso_path = r"C:\disc.iso"
        self.assertIsNone(makemkv_source_for_job(job))
        self.assertIsNone(makemkv_scan_sources(
            0, r"C:\disc.iso", str(self.root)))

    def test_queued_iso_is_revalidated_in_rip_worker(self):
        iso = Path(self._tmp.name) / "disc.iso"
        iso.write_bytes(b"ISO-A")
        token = iso_source_fingerprint(iso)
        self.assertTrue(token and token.startswith("iso4:"))
        job = RipJob()
        job.iso_path = str(iso)
        job.iso_fingerprint = token
        self.assertEqual(makemkv_source_for_job(job), f"iso:{iso}")
        job.iso_fingerprint = "iso3:" + token.split(":", 1)[1]
        self.assertIsNone(makemkv_source_for_job(job))
        job.iso_fingerprint = token

        original_stat = iso.stat()
        iso.write_bytes(b"ISO-B")
        os.utime(iso, ns=(original_stat.st_atime_ns,
                          original_stat.st_mtime_ns))
        self.assertIsNone(makemkv_source_for_job(job))
        iso.unlink()
        self.assertIsNone(makemkv_source_for_job(job))

    def test_iso_job_forwards_progress_with_rip_preflight_phase(self):
        iso = Path(self._tmp.name) / "progress-forwarding.iso"
        iso.write_bytes(b"ISO")
        token = "iso4:" + ("a" * 64)
        observer = mock.Mock()
        cancelled = mock.Mock(return_value=False)
        job = RipJob()
        job.iso_path = str(iso)
        job.iso_fingerprint = token

        with mock.patch(
                "ripper_py.core.engine.iso_source_fingerprint",
                return_value=token) as fingerprint:
            source = makemkv_source_for_job(
                job,
                is_cancelled=cancelled,
                on_progress=observer,
            )

        self.assertEqual(source, f"iso:{iso}")
        fingerprint.assert_called_once_with(
            str(iso),
            is_cancelled=cancelled,
            on_progress=observer,
            phase="rip_preflight",
        )

    def test_iso_fingerprint_hashes_every_payload_byte(self):
        iso = Path(self._tmp.name) / "full-hash.iso"
        iso.write_bytes(b"A" * (2 * 1024 * 1024))
        original_stat = iso.stat()
        before = iso_source_fingerprint(iso)
        self.assertTrue(before and before.startswith("iso4:"))

        # 256 KiB liegt ausserhalb der frueheren 64-KiB-Stichproben
        # (Anfang/Mitte/Ende). Groesse, File-ID und mtime bleiben gleich.
        with iso.open("r+b") as handle:
            handle.seek(256 * 1024)
            handle.write(b"B" * 4096)
            handle.flush()
            os.fsync(handle.fileno())
        os.utime(iso, ns=(original_stat.st_atime_ns,
                          original_stat.st_mtime_ns))

        after = iso_source_fingerprint(iso)
        self.assertTrue(after and after.startswith("iso4:"))
        self.assertNotEqual(before, after)

    @unittest.skipUnless(os.name == "nt", "Windows sharing lease")
    def test_iso_lease_matches_full_hash_and_blocks_mutation_until_close(self):
        iso = Path(self._tmp.name) / "leased.iso"
        replacement = Path(self._tmp.name) / "replacement.iso"
        iso.write_bytes(b"lease-payload")
        replacement.write_bytes(b"replacement")
        lease = acquire_iso_source_lease(iso)
        self.assertIsNotNone(lease)
        token = lease.token
        self.assertEqual(iso_source_fingerprint(iso), token)
        self.assertTrue(iso_source_lease_matches(lease, iso, token))

        # Parallel readers such as MakeMKV remain allowed.
        self.assertEqual(b"lease-payload", iso.read_bytes())
        with self.assertRaises(OSError):
            with iso.open("r+b") as handle:
                handle.write(b"X")
        with self.assertRaises(OSError):
            os.replace(replacement, iso)
        self.assertEqual(b"lease-payload", iso.read_bytes())

        close_iso_source_lease(lease)
        self.assertFalse(iso_source_lease_matches(lease, iso, token))
        with iso.open("r+b") as handle:
            handle.write(b"X")
        os.replace(replacement, iso)
        self.assertEqual(b"replacement", iso.read_bytes())

    @unittest.skipUnless(os.name == "nt", "Windows sharing lease")
    def test_cancelled_iso_lease_never_finishes_and_releases_handle(self):
        iso = Path(self._tmp.name) / "cancelled-lease.iso"
        size = source_binding._ISO_HASH_CHUNK + 1
        iso.write_bytes(b"A" * size)
        events = []
        calls = 0

        def _cancel():
            nonlocal calls
            calls += 1
            return calls >= 3

        lease = acquire_iso_source_lease(
            iso, is_cancelled=_cancel,
            on_progress=lambda *event: events.append(event),
            phase="lease:cancel")

        self.assertIsNone(lease)
        self.assertTrue(events)
        self.assertFalse(any(
            done == total for done, total, _phase in events))
        # Failure/cancellation must not leak the write-denying handle.
        with iso.open("r+b") as handle:
            handle.write(b"B")

    @unittest.skipUnless(os.name == "nt", "Windows sharing lease")
    def test_iso_lease_rejects_an_already_open_writer(self):
        iso = Path(self._tmp.name) / "writer-open.iso"
        iso.write_bytes(b"writer")

        with iso.open("r+b"):
            self.assertIsNone(acquire_iso_source_lease(iso))
            lease, status = acquire_iso_source_lease_status(iso)
            self.assertIsNone(lease)
            self.assertEqual("sharing_conflict", status)

        lease, status = acquire_iso_source_lease_status(iso)
        self.assertIsNotNone(lease)
        self.assertEqual("ok", status)
        close_iso_source_lease(lease)

    @unittest.skipUnless(os.name == "nt", "Windows sharing lease")
    def test_unexpected_windows_lease_error_is_never_unsupported(self):
        iso = Path(self._tmp.name) / "lease-error.iso"
        iso.write_bytes(b"lease")
        with mock.patch(
                "ctypes.WinDLL",
                side_effect=RuntimeError("unexpected API failure")):
            handle, status = source_binding._open_windows_read_lease(iso)
        self.assertIsNone(handle)
        self.assertEqual("lease_error", status)

    def test_malformed_or_closed_iso_lease_never_matches(self):
        self.assertFalse(iso_source_lease_matches(
            object(), r"C:\disc.iso", "iso4:" + ("a" * 64)))
        close_iso_source_lease(object())

    def test_only_explicitly_unsupported_lease_allows_hash_fallback(self):
        self.assertTrue(main_window._iso_lease_fallback_allowed(
            "unsupported"))
        for status in (
                "sharing_conflict", "access_error", "lease_error",
                "invalid_source", "source_changed", "cancelled", "", None,
                object()):
            with self.subTest(status=status):
                self.assertFalse(
                    main_window._iso_lease_fallback_allowed(status))

    def test_iso_mount_preserves_ownership_before_letter_appears(self):
        from ripper_py.core import isomount

        iso = Path(self._tmp.name) / "delayed-letter.iso"
        iso.write_bytes(b"ISO")
        with mock.patch.object(
                isomount, "_ps", return_value=(0, "MOUNTED|")):
            self.assertEqual(("", True), isomount.ensure_mounted(iso))
        with mock.patch.object(
                isomount, "_ps", return_value=(0, "EXISTING|x")):
            self.assertEqual(("X", False), isomount.ensure_mounted(iso))

    def test_app_close_cancels_mount_before_wait_and_owned_dismount(self):
        cancel = source_binding.threading.Event()
        io_done = mock.Mock()

        def _wait(**_kwargs):
            self.assertTrue(cancel.is_set())
            return True

        io_done.wait.side_effect = _wait
        dismount = mock.Mock()

        def _dismount(path):
            self.assertTrue(cancel.is_set())
            io_done.wait.assert_called_once_with(timeout=50.0)
            self.assertEqual(r"C:\disc.iso", path)
            return True

        dismount.side_effect = _dismount
        app = SimpleNamespace(
            _ripping=False,
            _batch_panel=None,
            _iso_mount_cancel_event=cancel,
            _iso_mount_io_done_event=io_done,
            _stream_proc=None,
            _disc_poll_active=True,
            _virtual_menu_dialog=None,
            _iso_mounted_by_us=r"C:\disc.iso",
            _cfg={},
            _mode=_Var("Serie"),
            _staffel=_Var("1"),
            _disc_num=_Var("1"),
            _ep_value=lambda: 1,
            _int_var=lambda var, default: int(var.get() or default),
            state=lambda: "normal",
            wm_geometry=lambda: "1280x800",
            destroy=mock.Mock(),
        )
        with (mock.patch(
                "ripper_py.core.isomount.dismount", dismount),
              mock.patch(
                "ripper_py.gui.main_window.restore_settings"),
              mock.patch(
                "ripper_py.gui.main_window.save_config")):
            RipperApp._on_close(app)

        self.assertTrue(cancel.is_set())
        dismount.assert_called_once_with(r"C:\disc.iso")
        app.destroy.assert_called_once_with()

    def test_iso_fingerprint_reports_monotone_verified_progress(self):
        iso = Path(self._tmp.name) / "progress.iso"
        chunk = source_binding._ISO_HASH_CHUNK
        size = (2 * chunk) + 17
        iso.write_bytes(b"A" * size)
        events = []

        token = iso_source_fingerprint(
            iso,
            on_progress=lambda done, total, phase: events.append(
                (done, total, phase)),
            phase="scan:first",
        )

        self.assertTrue(token and token.startswith("iso4:"))
        self.assertGreaterEqual(len(events), 4)
        self.assertEqual((0, size, "scan:first"), events[0])
        self.assertEqual((size, size, "scan:first"), events[-1])
        self.assertEqual(1, sum(done == total for done, total, _ in events))
        self.assertTrue(all(total == size for _, total, _ in events))
        self.assertTrue(all(phase == "scan:first"
                            for _, _, phase in events))
        positions = [done for done, _, _ in events]
        self.assertEqual(positions, sorted(positions))
        self.assertTrue(any(0 < done < size for done in positions))

    def test_empty_iso_reports_zero_only_after_successful_seal(self):
        iso = Path(self._tmp.name) / "empty-progress.iso"
        iso.write_bytes(b"")
        events = []

        token = iso_source_fingerprint(
            iso, on_progress=lambda *event: events.append(event),
            phase="empty")

        self.assertTrue(token and token.startswith("iso4:"))
        self.assertEqual([(0, 0, "empty")], events)

    def test_iso_fingerprint_with_failing_observer_keeps_same_token(self):
        iso = Path(self._tmp.name) / "observer.iso"
        iso.write_bytes(b"observer-payload")
        expected = iso_source_fingerprint(iso)
        self.assertTrue(expected and expected.startswith("iso4:"))

        def failing_observer(_done, _total, _phase):
            raise RuntimeError("observer failed")

        self.assertEqual(
            expected,
            iso_source_fingerprint(iso, on_progress=failing_observer),
        )
        self.assertEqual(
            expected,
            iso_source_fingerprint(iso, on_progress="not-callable"),
        )

    def test_iso_fingerprint_does_not_report_final_progress_on_race(self):
        iso = Path(self._tmp.name) / "raced-progress.iso"
        iso.write_bytes(b"A" * (source_binding._ISO_HASH_CHUNK + 1))
        events = []
        real_fstat = os.fstat
        calls = 0

        def raced_fstat(fd):
            nonlocal calls
            info = real_fstat(fd)
            calls += 1
            if calls != 2:
                return info
            return SimpleNamespace(
                st_dev=info.st_dev,
                st_ino=info.st_ino,
                st_mode=info.st_mode,
                st_size=info.st_size,
                st_mtime_ns=info.st_mtime_ns + 1,
                st_file_attributes=getattr(info, "st_file_attributes", 0),
            )

        with mock.patch("ripper_py.core.source_binding.os.fstat",
                        side_effect=raced_fstat):
            token = iso_source_fingerprint(
                iso,
                on_progress=lambda done, total, phase: events.append(
                    (done, total, phase)),
            )

        self.assertIsNone(token)
        self.assertGreaterEqual(calls, 2)
        self.assertTrue(events)
        self.assertEqual(0, events[0][0])
        self.assertFalse(any(done == total for done, total, _ in events))

    def test_iso_fingerprint_cancellation_fails_closed(self):
        iso = Path(self._tmp.name) / "cancel.iso"
        iso.write_bytes(b"A" * (5 * 1024 * 1024))
        token = iso_source_fingerprint(iso)
        self.assertTrue(token and token.startswith("iso4:"))
        calls = 0

        def cancel_during_stream():
            nonlocal calls
            calls += 1
            return calls >= 3

        self.assertIsNone(iso_source_fingerprint(
            iso, is_cancelled=cancel_during_stream))
        self.assertGreaterEqual(calls, 3)
        self.assertIsNone(iso_source_fingerprint(
            iso, is_cancelled="not-callable"))
        self.assertIsNone(iso_source_fingerprint(
            iso, is_cancelled=lambda: (_ for _ in ()).throw(
                RuntimeError("cancel callback failed"))))
        job = RipJob()
        job.iso_path = str(iso)
        job.iso_fingerprint = token
        self.assertIsNone(makemkv_source_for_job(
            job, is_cancelled=lambda: True))

    def test_iso_fingerprint_cancelled_progress_never_reaches_final(self):
        iso = Path(self._tmp.name) / "cancel-progress.iso"
        size = source_binding._ISO_HASH_CHUNK + 1
        iso.write_bytes(b"A" * size)
        events = []
        calls = 0

        def cancel_during_stream():
            nonlocal calls
            calls += 1
            return calls >= 3

        token = iso_source_fingerprint(
            iso,
            is_cancelled=cancel_during_stream,
            on_progress=lambda done, total, phase: events.append(
                (done, total, phase)),
            phase="scan:cancel",
        )

        self.assertIsNone(token)
        self.assertGreaterEqual(calls, 3)
        self.assertTrue(events)
        self.assertEqual((0, size, "scan:cancel"), events[0])
        self.assertTrue(any(0 < done < size for done, _, _ in events))
        self.assertFalse(any(done == total for done, total, _ in events))

    def test_iso_ui_binding_defers_byte_check_to_rip_worker(self):
        iso = Path(self._tmp.name) / "scan.iso"
        iso.write_bytes(b"ISO-A")
        binding = _build_scan_source_binding(f"iso:{iso}", 3)
        self.assertIsNotNone(binding)
        self.assertTrue(binding.token.startswith("iso4:"))
        self.assertTrue(_scan_source_binding_matches(
            binding, f"iso:{iso}", 3))

        original_stat = iso.stat()
        iso.write_bytes(b"ISO-B")
        os.utime(iso, ns=(original_stat.st_atime_ns,
                          original_stat.st_mtime_ns))
        # Der Tk-Guard prueft absichtlich nur Pfad/Generation. Der Rip-Worker
        # muss den vollstaendigen ISO-Inhalt gegen den Queue-Token binden.
        self.assertTrue(_scan_source_binding_matches(
            binding, f"iso:{iso}", 3))
        job = RipJob()
        job.iso_path = binding.canonical
        job.iso_fingerprint = binding.token
        self.assertIsNone(makemkv_source_for_job(job))

    def test_iso_mount_evidence_requires_final_exact_image_letter_mapping(self):
        iso = Path(self._tmp.name) / "mounted.iso"
        iso.write_bytes(b"ISO-A")
        binding = _build_scan_source_binding(f"iso:{iso}", 5)
        self.assertIsNotNone(binding)
        titles = (
            SimpleNamespace(
                tid=1, has_mpls=True, mpls_nr=10,
                duration_secs=1200, chapters=6,
                size_bytes=1_000_000, seg_map="00101"),
            SimpleNamespace(
                tid=2, has_mpls=True, mpls_nr=20,
                duration_secs=1300, chapters=6,
                size_bytes=2_000_000, seg_map="00102"),
        )
        source_read = OrderSourceRead(
            media_type="BD",
            candidate_key=order_candidate_key(titles),
            candidate_ids=(10, 20),
            votes=(("Play-All", (20, 10)),),
            auto_order=(20, 10),
            auto_source="Play-All",
            menu_episode_count=0,
            meta_title="",
            menu_type="HDMV",
            navigation_order=(20, 10),
            bdjo_entries=(),
            warner_first_episode=0,
            segment_entries=(),
            playlist_items=(),
        )
        source_token = bdmv_source_fingerprint(self.root)
        source_state = bdmv_source_state(self.root)
        canonical_root = str(self.root.resolve())
        widget = SimpleNamespace(configure=lambda **_kwargs: None)

        cases = (
            ("X", False, False, True, True, True, False),
            ("Y", False, False, True, False, False, False),
            # Mount-DiskImage attached successfully before Get-Volume exposed
            # its letter. The compatibility retry must retain our ownership.
            ("X", False, True, True, True, True, True),
            # If the letter still does not appear, the attachment is ours and
            # must be removed instead of leaking after "mount failed".
            ("", False, True, True, False, True, True),
            # A valid content hash is tentatively assigned before the final
            # candidate-snapshot guard.  Its rollback must be fail-closed.
            ("X", True, True, True, False, True, False),
            # Failed Windows cleanup must preserve ownership and suppress a
            # pending second ISO instead of claiming a safe dismount.
            ("X", True, True, False, False, True, False),
        )
        for (final_letter, candidate_changes,
             mounted_now, cleanup_ok, should_accept,
             lease_available, delayed_owner) in cases:
            with self.subTest(
                    final_letter=final_letter,
                    candidate_changes=candidate_changes,
                    cleanup_ok=cleanup_ok,
                    lease_available=lease_available,
                    delayed_owner=delayed_owner):
                rebuild = mock.Mock()
                start_bdpl = mock.Mock()
                dismount = mock.Mock(return_value=cleanup_ok)
                key_calls = {"count": 0}
                started_threads = []

                def _immediate_thread(*_args, **kwargs):
                    started_threads.append(kwargs)
                    return _ImmediateThread(**kwargs)

                def _candidate_key(_titles):
                    key_calls["count"] += 1
                    if candidate_changes and key_calls["count"] >= 2:
                        return (("changed", False, -1),)
                    return source_read.candidate_key

                mounted_letters = [final_letter]
                if mounted_now and not should_accept:
                    mounted_letters.append("" if cleanup_ok else "X")
                ensure_mounted = mock.Mock(
                    side_effect=(
                        [("", True), (final_letter, False)]
                        if delayed_owner else None),
                    return_value=("X", mounted_now))

                app = SimpleNamespace(
                    _iso_mount_running=False,
                    _pending_iso_mount=(
                        "next.iso" if not cleanup_ok else ""),
                    _accepted_scan_binding=binding,
                    _disc_gen=5,
                    _mode=_Var("Serie"),
                    _titles={title.tid: title for title in titles},
                    _cfg={"SegmentOrder": "0"},
                    _lbl_disc_status=widget,
                    _drive_var=_Var(binding.drive_value),
                    _disc_letter="",
                    _disc_type="",
                    _disc_root="",
                    _disc_dvd_root="",
                    _disc_source_fingerprint="",
                    _disc_source_state="",
                    _disc_source_state_check=None,
                    _disc_content_hash="",
                    _disc_is_virtual=False,
                    _disc_votes_cache=None,
                    _menu_episode_count=0,
                    _order_source_scan_proof=None,
                    _iso_mounted_by_us="",
                    _order_locked=False,
                    _log=mock.Mock(),
                    _rebuild_title_list=rebuild,
                    _start_bdpl_order_async=start_bdpl,
                    after=lambda _delay, callback: callback(),
                )
                with (mock.patch(
                        "ripper_py.gui.main_window.threading.Thread",
                        side_effect=_immediate_thread),
                      mock.patch(
                        "ripper_py.gui.main_window."
                        "acquire_iso_source_lease_status",
                        side_effect=(
                            acquire_iso_source_lease_status
                            if lease_available
                            else lambda *_args, **_kwargs:
                            (None, "unsupported"))),
                      mock.patch(
                        "ripper_py.gui.main_window.iso_source_fingerprint",
                        return_value=binding.token) as iso_fingerprint,
                      mock.patch(
                        "ripper_py.core.isomount.ensure_mounted",
                        ensure_mounted),
                      mock.patch(
                        "ripper_py.core.isomount.get_mounted_letter",
                        side_effect=mounted_letters) as mounted_letter,
                      mock.patch(
                        "ripper_py.core.isomount.dismount",
                        dismount),
                      mock.patch(
                        "ripper_py.gui.main_window.normalize_bdmv_root",
                        return_value=canonical_root),
                      mock.patch(
                        "ripper_py.gui.main_window.normalize_dvd_root",
                        return_value=None),
                      mock.patch(
                        "ripper_py.gui.main_window.bdmv_source_fingerprint",
                        return_value=source_token),
                      mock.patch(
                        "ripper_py.gui.main_window.bdmv_source_state",
                        return_value=source_state),
                      mock.patch(
                        "ripper_py.gui.main_window.select_episode_candidates",
                        return_value=titles),
                      mock.patch(
                        "ripper_py.gui.main_window.order_candidate_key",
                        side_effect=_candidate_key),
                      mock.patch(
                        "ripper_py.gui.main_window.read_bdmv_order_source",
                        return_value=source_read),
                      mock.patch(
                        "ripper_py.core.disc_hash.content_hash_from_disc",
                        return_value="A" * 32)):
                    RipperApp._mount_iso_async(app, binding.canonical)

                self.assertEqual(
                    (1 if not final_letter
                     else 2 if mounted_now and not should_accept else 1),
                    mounted_letter.call_count)
                for call in mounted_letter.call_args_list:
                    self.assertEqual(
                        mock.call(binding.canonical), call)
                self.assertEqual(
                    2 if delayed_owner else 1,
                    ensure_mounted.call_count)
                if lease_available and os.name == "nt":
                    # A live Windows lease replaces both mount full hashes.
                    self.assertEqual(
                        1 if delayed_owner and final_letter else 0,
                        iso_fingerprint.call_count)
                else:
                    self.assertEqual(2, iso_fingerprint.call_count)
                self.assertFalse(app._iso_mount_running)
                if should_accept:
                    self.assertEqual("X", app._disc_letter)
                    self.assertEqual("A" * 32, app._disc_content_hash)
                    self.assertIsNotNone(app._disc_votes_cache)
                    rebuild.assert_called_once()
                    start_bdpl.assert_called_once()
                    if mounted_now:
                        self.assertEqual(
                            binding.canonical,
                            app._iso_mounted_by_us)
                else:
                    self.assertEqual("", app._disc_letter)
                    self.assertEqual("", app._disc_content_hash)
                    self.assertIsNone(app._disc_votes_cache)
                    rebuild.assert_not_called()
                    start_bdpl.assert_not_called()
                if mounted_now and not should_accept:
                    dismount.assert_called_once_with(binding.canonical)
                    self.assertEqual(2, len(started_threads))
                else:
                    dismount.assert_not_called()
                    self.assertEqual(1, len(started_threads))
                if not cleanup_ok:
                    self.assertEqual(
                        binding.canonical, app._iso_mounted_by_us)
                    self.assertEqual("", app._pending_iso_mount)

    def test_queued_physical_bluray_is_revalidated_in_rip_worker(self):
        token = bdmv_source_fingerprint(self.root)
        job = RipJob()
        job.disc_index = 2
        job.disc_media_type = "BD"
        job.disc_bdmv_root = str(self.root)
        job.disc_fingerprint = token
        with mock.patch(
                "ripper_py.core.engine._makemkv_disc_root_for_index",
                return_value=str(self.root.resolve())) as resolver:
            self.assertEqual(
                makemkv_source_for_job(
                    job, makemkv_path="makemkvcon64.exe"),
                "disc:2")
        self.assertEqual(resolver.call_count, 2)
        self.assertIsNone(makemkv_source_for_job(job))

        (self.root / "BDMV" / "index.bdmv").write_bytes(b"swapped")
        with mock.patch(
                "ripper_py.core.engine._makemkv_disc_root_for_index",
                return_value=str(self.root.resolve())):
            self.assertIsNone(makemkv_source_for_job(
                job, makemkv_path="makemkvcon64.exe"))

    def test_queued_physical_bluray_rejects_makemkv_index_renumbering(self):
        token = bdmv_source_fingerprint(self.root)
        job = RipJob()
        job.disc_index = 2
        job.disc_media_type = "BD"
        job.disc_bdmv_root = str(self.root)
        job.disc_fingerprint = token
        with mock.patch(
                "ripper_py.core.engine._makemkv_disc_root_for_index",
                side_effect=[
                    str(self.root.resolve()),
                    "Z:\\different-disc",
                ]):
            self.assertIsNone(makemkv_source_for_job(
                job, makemkv_path="makemkvcon64.exe"))

    def test_queued_physical_dvd_is_revalidated_in_rip_worker(self):
        root = self._dvd_root()
        token = dvd_source_fingerprint(root)
        job = RipJob()
        job.disc_index = 3
        job.disc_media_type = "DVD"
        job.disc_dvd_root = str(root)
        job.disc_fingerprint = token
        with mock.patch(
                "ripper_py.core.engine._makemkv_disc_root_for_index",
                return_value=str(root.resolve())):
            self.assertEqual(
                makemkv_source_for_job(
                    job, makemkv_path="makemkvcon64.exe"),
                "disc:3")

        (root / "VIDEO_TS" / "VIDEO_TS.IFO").write_bytes(b"other-dvd")
        with mock.patch(
                "ripper_py.core.engine._makemkv_disc_root_for_index",
                return_value=str(root.resolve())):
            self.assertIsNone(makemkv_source_for_job(
                job, makemkv_path="makemkvcon64.exe"))

    def test_source_binding_fields_cannot_be_mixed(self):
        token = bdmv_source_fingerprint(self.root)
        job = RipJob()
        job.folder_path = str(self.root)
        job.folder_fingerprint = token
        job.iso_fingerprint = "iso4:" + "0" * 64
        self.assertIsNone(makemkv_source_for_job(job))

    def test_fingerprint_cancellation_fails_closed(self):
        self.assertIsNone(bdmv_source_fingerprint(
            self.root, is_cancelled=lambda: True))
        self.assertIsNone(bdmv_source_fingerprint(
            self.root, is_cancelled="not-callable"))

    def test_background_bdmv_reader_is_byte_sealed_before_and_after(self):
        token = bdmv_source_fingerprint(self.root)
        calls = []

        ok, value, reason = _run_bdmv_operation_sealed(
            self.root, token, lambda: calls.append("read") or [20, 10])
        self.assertTrue(ok)
        self.assertEqual([20, 10], value)
        self.assertEqual("", reason)
        self.assertEqual(["read"], calls)

        target = self.root / "BDMV" / "index.bdmv"

        def mutate_during_read():
            target.write_bytes(b"INDX0201")
            return [20, 10]

        ok, value, reason = _run_bdmv_operation_sealed(
            self.root, token, mutate_during_read)
        self.assertFalse(ok)
        self.assertIsNone(value)
        self.assertEqual("quelle_geaendert", reason)

    def test_folder_seed_and_ui_guards_do_not_hash_on_main_thread(self):
        token = bdmv_source_fingerprint(self.root)
        with mock.patch(
                "ripper_py.gui.main_window.bdmv_source_fingerprint",
                side_effect=AssertionError("UI must not hash")):
            seed = _build_scan_source_seed(f"folder:{self.root}", 7)
            self.assertIsNotNone(seed)
            self.assertEqual(seed.kind, "folder")
            self.assertEqual(seed.token, "")
            accepted = _build_scan_source_binding(
                f"folder:{self.root}", 7, token)
            self.assertTrue(_scan_source_binding_matches(
                accepted, f"folder:{self.root}", 7))

    def test_start_scan_queues_folder_hash_in_worker(self):
        widget = SimpleNamespace(configure=lambda **_kwargs: None)
        drive_var = _Var(f"folder:{self.root}")
        app = SimpleNamespace(
            _ripping=False,
            _scan_thread=None,
            _drive_var=drive_var,
            _auto_continue=True,
            _disc_gen=9,
            _accepted_scan_binding=None,
            _order_source_scan_proof=None,
            _lbl_disc_status=widget,
            _btn_scan=widget,
            _drive_menu=widget,
            _btn_drive_scan=widget,
            _btn_stop=widget,
            _engine=SimpleNamespace(minlength=0),
            _cfg={},
            _makemkv="makemkvcon64.exe",
            _set_source_info=lambda *_args, **_kwargs: None,
            _log=lambda *_args, **_kwargs: None,
            _draw_disc=lambda **_kwargs: None,
            _spin_disc=lambda: None,
            after=lambda *_args, **_kwargs: None,
        )
        with (mock.patch(
                "ripper_py.gui.main_window.bdmv_source_fingerprint",
                side_effect=AssertionError("UI must not hash")),
              mock.patch(
                "ripper_py.gui.main_window.threading.Thread") as thread):
            thread.return_value.start.return_value = None
            self.assertTrue(RipperApp._start_scan(app))
            thread.assert_called_once()
            thread.return_value.start.assert_called_once_with()

    def _iso_scan_app(self, iso):
        widget = SimpleNamespace(configure=lambda **_kwargs: None)
        completed = []
        errors = []
        app = SimpleNamespace(
            _ripping=False,
            _scan_thread=None,
            _drive_var=_Var(f"iso:{iso}"),
            _auto_continue=True,
            _disc_gen=9,
            _accepted_scan_binding=None,
            _order_source_scan_proof=None,
            _lbl_disc_status=widget,
            _btn_scan=widget,
            _drive_menu=widget,
            _btn_drive_scan=widget,
            _btn_stop=widget,
            _engine=SimpleNamespace(minlength=0),
            _cfg={},
            _mode=_Var("Serie"),
            _makemkv="makemkvcon64.exe",
            _set_source_info=lambda *_args, **_kwargs: None,
            _log=lambda *_args, **_kwargs: None,
            _draw_disc=lambda **_kwargs: None,
            _spin_disc=lambda: None,
            after=lambda delay, callback: (
                callback() if int(delay) == 0 else None),
            _on_scan_done=lambda *args, **kwargs: completed.append(
                (args, kwargs)),
            _on_scan_error=lambda error: errors.append(str(error)),
            _on_scan_cancelled=lambda: errors.append("cancelled"),
        )
        return app, completed, errors

    def test_iso_scan_sharing_conflict_fails_closed_without_hash_fallback(self):
        iso = Path(self._tmp.name) / "scan-conflict.iso"
        iso.write_bytes(b"small-iso-fixture")
        app, completed, errors = self._iso_scan_app(iso)

        with (mock.patch(
                "ripper_py.gui.main_window.threading.Thread",
                _ImmediateThread),
              mock.patch(
                "ripper_py.gui.main_window."
                "acquire_iso_source_lease_status",
                return_value=(None, "sharing_conflict")),
              mock.patch(
                "ripper_py.gui.main_window.iso_source_fingerprint"
                ) as iso_fingerprint,
              mock.patch(
                "ripper_py.gui.main_window.scan_disc") as scan_disc):
            self.assertTrue(RipperApp._start_scan(app))

        iso_fingerprint.assert_not_called()
        scan_disc.assert_not_called()
        self.assertEqual([], completed)
        self.assertEqual(1, len(errors))
        self.assertIn("schreibend oder exklusiv", errors[0])

    @unittest.skipUnless(os.name == "nt", "Windows sharing lease")
    def test_iso_scan_retries_without_lease_when_makemkv_rejects_it(self):
        iso = Path(self._tmp.name) / "scan-compatibility.iso"
        iso.write_bytes(b"small-iso-fixture")
        token = iso_source_fingerprint(iso)
        app, completed, errors = self._iso_scan_app(iso)
        scan_disc = mock.Mock(
            side_effect=((False, "sharing rejected"), (True, "SCAN")))

        with (mock.patch(
                "ripper_py.gui.main_window.threading.Thread",
                _ImmediateThread),
              mock.patch(
                "ripper_py.gui.main_window.scan_disc",
                scan_disc),
              mock.patch(
                "ripper_py.gui.main_window.parse_scan_output",
                return_value=(
                    {1: SimpleNamespace(tid=1)}, [], "Disc")),
              mock.patch(
                "ripper_py.gui.main_window.iso_source_fingerprint",
                return_value=token) as final_fingerprint):
            self.assertTrue(RipperApp._start_scan(app))

        self.assertEqual(2, scan_disc.call_count)
        final_fingerprint.assert_called_once()
        self.assertEqual([], errors)
        self.assertEqual(1, len(completed))
        with iso.open("r+b") as handle:
            handle.write(b"X")

    @unittest.skipUnless(os.name == "nt", "Windows sharing lease")
    def test_iso_scan_uses_one_leased_full_read_and_releases_it(self):
        iso = Path(self._tmp.name) / "scan-fast.iso"
        iso.write_bytes(b"small-iso-fixture")
        widget = SimpleNamespace(configure=lambda **_kwargs: None)
        completed = []
        errors = []
        app = SimpleNamespace(
            _ripping=False,
            _scan_thread=None,
            _drive_var=_Var(f"iso:{iso}"),
            _auto_continue=True,
            _disc_gen=9,
            _accepted_scan_binding=None,
            _order_source_scan_proof=None,
            _lbl_disc_status=widget,
            _btn_scan=widget,
            _drive_menu=widget,
            _btn_drive_scan=widget,
            _btn_stop=widget,
            _engine=SimpleNamespace(minlength=0),
            _cfg={},
            _mode=_Var("Serie"),
            _makemkv="makemkvcon64.exe",
            _set_source_info=lambda *_args, **_kwargs: None,
            _log=lambda *_args, **_kwargs: None,
            _draw_disc=lambda **_kwargs: None,
            _spin_disc=lambda: None,
            after=lambda delay, callback: (
                callback() if int(delay) == 0 else None),
            _on_scan_done=lambda *args, **kwargs: completed.append(
                (args, kwargs)),
            _on_scan_error=lambda error: errors.append(str(error)),
            _on_scan_cancelled=lambda: errors.append("cancelled"),
        )

        with (mock.patch(
                "ripper_py.gui.main_window.threading.Thread",
                _ImmediateThread),
              mock.patch(
                "ripper_py.gui.main_window.scan_disc",
                return_value=(True, "SCAN")),
              mock.patch(
                "ripper_py.gui.main_window.parse_scan_output",
                return_value=(
                    {1: SimpleNamespace(tid=1)}, [], "Disc")),
              mock.patch(
                "ripper_py.gui.main_window.iso_source_fingerprint",
                side_effect=AssertionError(
                    "leased scan must not perform a second full hash"))):
            self.assertTrue(RipperApp._start_scan(app))

        self.assertEqual([], errors)
        self.assertEqual(1, len(completed))
        binding = completed[0][0][3]
        self.assertTrue(binding.token.startswith("iso4:"))
        # The scan worker must release its write-denying lease before handing
        # the accepted result to Tk.
        with iso.open("r+b") as handle:
            handle.write(b"X")

    def _physical_scan_app(self):
        widget = SimpleNamespace(configure=lambda **_kwargs: None)
        completed = []
        errors = []
        app = SimpleNamespace(
            _ripping=False,
            _scan_thread=None,
            _drive_var=_Var("disc:2"),
            _auto_continue=True,
            _disc_gen=9,
            _accepted_scan_binding=None,
            _order_source_scan_proof=None,
            _lbl_disc_status=widget,
            _btn_scan=widget,
            _drive_menu=widget,
            _btn_drive_scan=widget,
            _btn_stop=widget,
            _engine=SimpleNamespace(minlength=0),
            _cfg={},
            _makemkv="makemkvcon64.exe",
            _set_source_info=lambda *_args, **_kwargs: None,
            _log=lambda *_args, **_kwargs: None,
            _draw_disc=lambda **_kwargs: None,
            _spin_disc=lambda: None,
            after=lambda delay, callback: (
                callback() if int(delay) == 0 else None),
            _on_scan_done=lambda *args, **kwargs: completed.append(
                (args, kwargs)),
            _on_scan_error=lambda error: errors.append(str(error)),
            _on_scan_cancelled=lambda: errors.append("cancelled"),
        )
        return app, completed, errors

    def test_physical_scan_binds_same_disc_before_and_after(self):
        app, completed, errors = self._physical_scan_app()
        token = "bdmv3:" + ("a" * 64)
        drive = SimpleNamespace(
            index=2, drive_letter="X", is_present=True,
            disc_type="BD", is_virtual=False)

        def parsed(raw):
            return (({}, [drive], "") if raw == "DRIVES"
                    else ({1: SimpleNamespace(tid=1)}, [drive], "Disc"))

        with (mock.patch(
                "ripper_py.gui.main_window.threading.Thread",
                _ImmediateThread),
              mock.patch(
                "ripper_py.gui.main_window.list_drives",
                return_value=(True, "DRIVES")),
              mock.patch(
                "ripper_py.gui.main_window.scan_disc",
                return_value=(True, "SCAN")),
              mock.patch(
                "ripper_py.gui.main_window.parse_scan_output",
                side_effect=parsed),
              mock.patch(
                "ripper_py.gui.main_window.normalize_bdmv_root",
                return_value=str(self.root.resolve())),
              mock.patch(
                "ripper_py.gui.main_window.bdmv_source_fingerprint",
                side_effect=(token, token)) as fingerprint):
            self.assertTrue(RipperApp._start_scan(app))

        self.assertEqual(errors, [])
        self.assertEqual(fingerprint.call_count, 2)
        self.assertEqual(len(completed), 1)
        kwargs = completed[0][1]
        self.assertEqual(
            kwargs["order_source_proof"],
            ("BD", str(self.root.resolve()), token))
        self.assertTrue(kwargs["source_state"].startswith("bdmv-state1:"))

    def test_physical_dvd_scan_binds_same_disc_before_and_after(self):
        app, completed, errors = self._physical_scan_app()
        token = "dvd1:" + ("a" * 64)
        root = str(self._dvd_root().resolve())
        drive = SimpleNamespace(
            index=2, drive_letter="X", is_present=True,
            disc_type="DVD", is_virtual=False)

        def parsed(raw):
            return (({}, [drive], "") if raw == "DRIVES"
                    else ({1: SimpleNamespace(tid=1)}, [drive], "DVD"))

        with (mock.patch(
                "ripper_py.gui.main_window.threading.Thread",
                _ImmediateThread),
              mock.patch(
                "ripper_py.gui.main_window.list_drives",
                return_value=(True, "DRIVES")),
              mock.patch(
                "ripper_py.gui.main_window.scan_disc",
                return_value=(True, "SCAN")),
              mock.patch(
                "ripper_py.gui.main_window.parse_scan_output",
                side_effect=parsed),
              mock.patch(
                "ripper_py.gui.main_window.normalize_bdmv_root",
                return_value=None),
              mock.patch(
                "ripper_py.gui.main_window.normalize_dvd_root",
                return_value=root),
              mock.patch(
                "ripper_py.gui.main_window.dvd_source_fingerprint",
                side_effect=(token, token)) as fingerprint):
            self.assertTrue(RipperApp._start_scan(app))

        self.assertEqual(errors, [])
        self.assertEqual(fingerprint.call_count, 2)
        self.assertEqual(
            completed[0][1]["order_source_proof"],
            ("DVD", root, token))
        self.assertTrue(
            completed[0][1]["source_state"].startswith("dvd-state1:"))

    def test_physical_scan_rejects_disc_swap_between_hashes(self):
        app, completed, errors = self._physical_scan_app()
        first = "bdmv3:" + ("a" * 64)
        second = "bdmv3:" + ("b" * 64)
        drive = SimpleNamespace(
            index=2, drive_letter="X", is_present=True,
            disc_type="BD", is_virtual=False)

        def parsed(raw):
            return (({}, [drive], "") if raw == "DRIVES"
                    else ({1: SimpleNamespace(tid=1)}, [drive], "Disc"))

        with (mock.patch(
                "ripper_py.gui.main_window.threading.Thread",
                _ImmediateThread),
              mock.patch(
                "ripper_py.gui.main_window.list_drives",
                return_value=(True, "DRIVES")),
              mock.patch(
                "ripper_py.gui.main_window.scan_disc",
                return_value=(True, "SCAN")),
              mock.patch(
                "ripper_py.gui.main_window.parse_scan_output",
                side_effect=parsed),
              mock.patch(
                "ripper_py.gui.main_window.normalize_bdmv_root",
                return_value=str(self.root.resolve())),
              mock.patch(
                "ripper_py.gui.main_window.bdmv_source_fingerprint",
                side_effect=(first, second))):
            self.assertTrue(RipperApp._start_scan(app))

        self.assertEqual(completed, [])
        self.assertTrue(any("während des Scans geändert" in e
                            for e in errors))

    def test_order_signature_reuses_worker_verified_folder_token(self):
        token = bdmv_source_fingerprint(self.root)
        accepted = _build_scan_source_binding(
            f"folder:{self.root}", 7, token)
        titles = [
            SimpleNamespace(has_mpls=True, mpls_nr=10),
            SimpleNamespace(has_mpls=True, mpls_nr=20),
        ]
        app = SimpleNamespace(
            _disc_root=str(self.root.resolve()),
            _disc_letter="",
            _disc_gen=7,
            _disc_source_fingerprint=token,
            _disc_source_state=bdmv_source_state(self.root),
            _disc_source_state_check=None,
            _accepted_scan_binding=accepted,
            _drive_var=_Var(f"folder:{self.root.resolve()}"),
        )
        with mock.patch(
                "ripper_py.gui.main_window.bdmv_source_fingerprint",
                side_effect=AssertionError("UI must not hash")):
            self.assertEqual(
                token, RipperApp._fresh_order_menu_fingerprint(app, titles))

    def test_physical_order_key_requires_and_reuses_worker_proof(self):
        token = bdmv_source_fingerprint(self.root)
        accepted = _build_scan_source_binding("disc:2", 7)
        titles = [
            SimpleNamespace(has_mpls=True, mpls_nr=10),
            SimpleNamespace(has_mpls=True, mpls_nr=20),
        ]
        app = SimpleNamespace(
            _disc_root="",
            _disc_letter="X",
            _disc_type="BD",
            _disc_gen=7,
            _disc_source_fingerprint=token,
            _disc_source_state=bdmv_source_state(self.root),
            _disc_source_state_check=None,
            _accepted_scan_binding=accepted,
            _drive_var=_Var("disc:2"),
            _order_source_scan_proof=(
                token, str(self.root.resolve()), 7, "disc", "2"),
        )

        def normalize(value):
            text = str(value or "")
            return (str(self.root.resolve())
                    if text == str(self.root.resolve())
                    or text.upper().startswith("X:")
                    else None)

        with (mock.patch(
                "ripper_py.gui.main_window.normalize_bdmv_root",
                side_effect=normalize),
              mock.patch(
                "ripper_py.gui.main_window.bdmv_source_fingerprint",
                side_effect=AssertionError("UI must not hash"))):
            self.assertEqual(
                token, RipperApp._fresh_order_menu_fingerprint(app, titles))
            app._order_source_scan_proof = None
            self.assertEqual(
                "", RipperApp._fresh_order_menu_fingerprint(app, titles))

    def test_gui_job_binding_keeps_exact_scanned_folder(self):
        token = bdmv_source_fingerprint(self.root)
        canonical = str(self.root.resolve())
        app = SimpleNamespace(
            _drive_var=_Var(f"folder:{canonical}"),
            _disc_root=canonical,
            _disc_source_fingerprint=token,
            _disc_source_state=bdmv_source_state(self.root),
            _disc_source_state_check=None,
            _disc_gen=7,
        )
        app._accepted_scan_binding = _build_scan_source_binding(
            app._drive_var.get(), app._disc_gen, token)
        job = RipJob()
        self.assertTrue(RipperApp._bind_current_job_source(app, job))
        self.assertEqual(job.folder_path, str(self.root.resolve()))
        self.assertEqual(job.folder_fingerprint, token)
        self.assertEqual(job.iso_path, "")
        self.assertEqual(job.iso_fingerprint, "")
        self.assertEqual(job.disc_bdmv_root, "")
        self.assertEqual(job.disc_fingerprint, "")

        (self.root / "BDMV" / "index.bdmv").write_bytes(b"swapped")
        stale = RipJob()
        self.assertFalse(RipperApp._bind_current_job_source(app, stale))
        self.assertEqual(stale.folder_path, "")

    def test_gui_to_worker_iso_binding_is_complete_and_fresh(self):
        iso = Path(self._tmp.name) / "queue.iso"
        iso.write_bytes(b"ISO-A")
        binding = _build_scan_source_binding(f"iso:{iso}", 8)
        app = SimpleNamespace(
            _drive_var=_Var(binding.drive_value),
            _disc_gen=8,
            _accepted_scan_binding=binding,
        )
        job = RipJob()
        job.folder_path = "stale"
        job.folder_fingerprint = "stale"
        job.disc_bdmv_root = "stale"
        job.disc_fingerprint = "stale"
        self.assertTrue(RipperApp._bind_current_job_source(app, job))
        self.assertEqual(job.iso_path, binding.canonical)
        self.assertEqual(job.iso_fingerprint, binding.token)
        self.assertEqual(job.folder_path, "")
        self.assertEqual(job.disc_bdmv_root, "")
        self.assertEqual(
            makemkv_source_for_job(job),
            f"iso:{binding.canonical}")

        original_stat = iso.stat()
        iso.write_bytes(b"ISO-B")
        os.utime(iso, ns=(original_stat.st_atime_ns,
                          original_stat.st_mtime_ns))
        self.assertIsNone(makemkv_source_for_job(job))

    def test_gui_to_worker_physical_bd_binding_is_complete_and_fresh(self):
        token = bdmv_source_fingerprint(self.root)
        root = str(self.root.resolve())
        binding = _build_scan_source_binding("disc:2", 9)
        app = SimpleNamespace(
            _drive_var=_Var("disc:2"),
            _disc_gen=9,
            _accepted_scan_binding=binding,
            _disc_type="BD",
            _disc_letter="X",
            _disc_source_fingerprint=token,
            _disc_source_state=bdmv_source_state(self.root),
            _disc_source_state_check=None,
            _order_source_scan_proof=(token, root, 9, "disc", "2"),
        )
        with mock.patch(
                "ripper_py.gui.main_window.normalize_bdmv_root",
                return_value=root):
            job = RipJob()
            self.assertTrue(RipperApp._bind_current_job_source(app, job))
        self.assertEqual(job.disc_index, 2)
        self.assertEqual(job.disc_media_type, "BD")
        self.assertEqual(job.disc_bdmv_root, root)
        self.assertEqual(job.disc_dvd_root, "")
        self.assertEqual(job.disc_fingerprint, token)
        self.assertEqual(job.iso_path, "")
        self.assertEqual(job.folder_path, "")
        with mock.patch(
                "ripper_py.core.engine._makemkv_disc_root_for_index",
                return_value=root):
            self.assertEqual(makemkv_source_for_job(
                job, makemkv_path="makemkvcon64.exe"), "disc:2")

        (self.root / "BDMV" / "index.bdmv").write_bytes(b"swapped")
        with mock.patch(
                "ripper_py.core.engine._makemkv_disc_root_for_index",
                return_value=root):
            self.assertIsNone(makemkv_source_for_job(
                job, makemkv_path="makemkvcon64.exe"))

    def test_gui_to_worker_physical_dvd_binding_is_complete_and_fresh(self):
        dvd_root = self._dvd_root()
        token = dvd_source_fingerprint(dvd_root)
        root = str(dvd_root.resolve())
        binding = _build_scan_source_binding("disc:3", 10)
        app = SimpleNamespace(
            _drive_var=_Var("disc:3"),
            _disc_gen=10,
            _accepted_scan_binding=binding,
            _disc_type="DVD",
            _disc_letter="Y",
            _disc_dvd_root=root,
            _disc_source_fingerprint=token,
            _disc_source_state=dvd_source_state(dvd_root),
            _disc_source_state_check=None,
            _order_source_scan_proof=(token, root, 10, "disc", "3"),
        )
        with mock.patch(
                "ripper_py.gui.main_window.normalize_dvd_root",
                return_value=root):
            job = RipJob()
            self.assertTrue(RipperApp._bind_current_job_source(app, job))
        self.assertEqual(job.disc_index, 3)
        self.assertEqual(job.disc_media_type, "DVD")
        self.assertEqual(job.disc_dvd_root, root)
        self.assertEqual(job.disc_bdmv_root, "")
        self.assertEqual(job.disc_fingerprint, token)
        with mock.patch(
                "ripper_py.core.engine._makemkv_disc_root_for_index",
                return_value=root):
            self.assertEqual(makemkv_source_for_job(
                job, makemkv_path="makemkvcon64.exe"), "disc:3")

        (dvd_root / "VIDEO_TS" / "VIDEO_TS.IFO").write_bytes(b"swapped")
        with mock.patch(
                "ripper_py.core.engine._makemkv_disc_root_for_index",
                return_value=root):
            self.assertIsNone(makemkv_source_for_job(
                job, makemkv_path="makemkvcon64.exe"))

    def test_gui_rejects_unknown_physical_media_type(self):
        binding = _build_scan_source_binding("disc:4", 11)
        app = SimpleNamespace(
            _drive_var=_Var("disc:4"),
            _disc_gen=11,
            _accepted_scan_binding=binding,
            _disc_type="",
        )
        self.assertFalse(
            RipperApp._bind_current_job_source(app, RipJob()))

    def test_scan_completion_rejects_source_switches_and_clears_binding(self):
        token = bdmv_source_fingerprint(self.root)
        binding = _build_scan_source_binding(
            f"folder:{self.root}", 11, token)
        self.assertIsNotNone(binding)

        other = Path(self._tmp.name) / "Other Disc"
        (other / "BDMV" / "PLAYLIST").mkdir(parents=True)
        (other / "BDMV" / "index.bdmv").write_bytes(b"OTHER")
        (other / "BDMV" / "PLAYLIST" / "00010.mpls").write_bytes(b"OTHER")

        iso = Path(self._tmp.name) / "other.iso"
        iso.write_bytes(b"ISO")
        changed_values = (
            "disc:0",
            f"iso:{iso}",
            f"folder:{other}",
        )
        for changed in changed_values:
            with self.subTest(changed=changed):
                self.assertFalse(_scan_source_binding_matches(binding, changed, 11))
                widget = SimpleNamespace(configure=lambda **_kwargs: None)
                logs = []
                app = SimpleNamespace(
                    _btn_scan=widget,
                    _btn_drive_scan=widget,
                    _btn_stop=widget,
                    _drive_menu=widget,
                    _lbl_disc_status=widget,
                    _drive_var=_Var(changed),
                    _disc_gen=11,
                    _ripping=False,
                    _scan_proc=object(),
                    _titles={},
                    _title_order=[],
                    _order_locked=False,
                    _disc_root="",
                    _disc_source_fingerprint="",
                    _disc_letter="",
                    _disc_type="",
                    _disc_content_hash="",
                    _disc_is_virtual=False,
                    _accepted_scan_binding=None,
                    _draw_disc=lambda **_kwargs: None,
                    _finish_watch_scan=lambda *_args, **_kwargs: None,
                    _log=lambda message, *_args: logs.append(message),
                )
                accepted = RipperApp._on_scan_done(
                    app, {1: SimpleNamespace(tid=1)}, [], "Disc A", binding)
                self.assertFalse(accepted)
                self.assertEqual(app._titles, {})
                self.assertEqual(app._title_order, [])
                self.assertIsNone(app._accepted_scan_binding)
                self.assertEqual(app._disc_root, "")
                stale_job = RipJob()
                self.assertFalse(
                    RipperApp._bind_current_job_source(app, stale_job))
                self.assertEqual(stale_job.folder_path, "")
                self.assertTrue(any("verworfen" in line for line in logs))

    def test_production_wiring_contains_folder_scan_and_safe_close(self):
        text = Path(__file__).parents[1].joinpath(
            "gui", "main_window.py").read_text(encoding="utf-8")
        self.assertIn("command=self._open_bdmv_folder", text)
        self.assertIn("folder_path=folder_path", text)
        self.assertIn('if drive_val.startswith("folder:"):', text)
        self.assertIn(
            "source_seed = _build_scan_source_seed(drive_val, 0)", text)
        self.assertIn("is_cancelled=_cancelled", text)
        self.assertIn("finish_token != worker_binding.token", text)
        self.assertIn("Dateien blieben unverändert", text)


if __name__ == "__main__":
    unittest.main()
