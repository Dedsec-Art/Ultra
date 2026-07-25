"""Sicherheits- und IPC-Tests fuer den isolierten Menuehelfer."""

import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ripper_py import ripper
from ripper_py.core import virtual_menu_helper as VMH


class _FakeProcess:
    def __init__(self, code=None):
        self.code = code

    def poll(self):
        return self.code


class _StubbornProcess(_FakeProcess):
    def __init__(self):
        super().__init__(None)
        self.terminated = False
        self.killed = False

    def wait(self, timeout=None):
        if self.code is None:
            raise TimeoutError()
        return self.code

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.killed = True
        self.code = -9


class _FakeParentWatch:
    def __init__(self, alive=True):
        self.alive = alive
        self.closed = False

    def is_alive(self):
        return self.alive

    def close(self):
        self.closed = True


class _FakeLib:
    def __init__(self):
        self.calls = []

    def libvlc_media_player_navigate(self, player, mode):
        self.calls.append((player, mode))


class _FakeFunction:
    def __init__(self, name, result, calls):
        self.name = name
        self.result = result
        self.calls = calls
        self.argtypes = None
        self.restype = None

    def __call__(self, *args):
        self.calls.append((self.name, args))
        return self.result


class _FakeLibVlc:
    def __init__(self):
        self.calls = []
        values = {
            "libvlc_new": 11,
            "libvlc_media_new_location": 22,
            "libvlc_media_add_option": None,
            "libvlc_media_player_new_from_media": 33,
            "libvlc_media_release": None,
            "libvlc_media_player_play": 0,
            "libvlc_media_player_navigate": None,
            "libvlc_media_player_stop": None,
            "libvlc_media_player_release": None,
            "libvlc_release": None,
        }
        for name, result in values.items():
            setattr(self, name, _FakeFunction(name, result, self.calls))


class TestVirtualMenuHelper(unittest.TestCase):
    def _fake_vlc(self, root):
        root = Path(root)
        root.mkdir(parents=True)
        for name in ("vlc.exe", "libvlc.dll", "libvlccore.dll"):
            (root / name).write_bytes(b"x")
        (root / "plugins").mkdir()
        return root / "vlc.exe"

    def _owned_session(self):
        result = VMH._create_owned_session()
        self.assertIsNotNone(result)
        folder, token = result
        self.assertEqual(folder, VMH._owned_session_folder(folder, token))
        self.assertNotIn(token, folder.name)
        return folder, token

    def _helper_args(self, folder, token, **overrides):
        values = {
            "vlc": "C:/VLC/vlc.exe",
            "source": "bluray:///D:/Media/Ultra/example",
            "control": str(folder / "control.json"),
            "status": str(folder / "status.json"),
            "trace": str(folder / "bd_debug.log"),
            "parent_pid": "4321",
        }
        values.update(overrides)
        return [
            "--vlc", values["vlc"],
            "--source", values["source"],
            "--control", values["control"],
            "--status", values["status"],
            "--trace", values["trace"],
            "--session-token", token,
            "--parent-pid", values["parent_pid"],
        ]

    def _trace_runtime(self, payload):
        folder, token = self._owned_session()
        trace = folder / "bd_debug.log"
        trace.write_bytes(payload)
        bound = VMH._open_bound_plain_file(trace)
        self.assertIsNotNone(bound)
        runtime = VMH.VirtualMenuRuntime()
        runtime.session_dir = folder
        runtime.session_token = token
        runtime.trace_path = trace
        runtime._trace_descriptor, runtime._trace_identity = bound
        return runtime

    def test_atomic_json_roundtrip_and_malformed_input(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "state.json"
            self.assertTrue(VMH._write_json(path, {"ok": True, "seq": 2}))
            self.assertEqual({"ok": True, "seq": 2}, VMH._read_json(path))
            path.write_text("kaputt", encoding="utf-8")
            self.assertEqual({}, VMH._read_json(path))
            path.write_bytes(b"x" * (VMH._MAX_JSON_BYTES + 1))
            self.assertEqual({}, VMH._read_json(path))

    def test_helper_command_is_argv_not_shell_string(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            vlc = self._fake_vlc(root / "vlc")
            work, token = self._owned_session()
            try:
                args = VMH.build_helper_command(
                    vlc, "bluray:///G:\\", work / "control.json",
                    work / "status.json", work / "bd_debug.log",
                    executable="C:/Python/python.exe", frozen=False,
                    parent_pid=4321, session_token=token)
                self.assertIsInstance(args, list)
                self.assertIn("--virtual-menu-helper", args)
                self.assertIn("--source", args)
                self.assertIn("bluray:///G:/", args)
                self.assertEqual(
                    args[args.index("--session-token") + 1], token)
                self.assertEqual(
                    args[args.index("--parent-pid") + 1], "4321")
                self.assertNotIn("shell=True", args)
            finally:
                VMH._remove_owned_session_folder(work, token)

    def test_created_session_roundtrips_through_helper_argv_on_8dot3_temp(self):
        work, token = self._owned_session()
        try:
            with tempfile.TemporaryDirectory() as td:
                vlc = self._fake_vlc(Path(td) / "vlc")
                args = VMH.build_helper_command(
                    vlc, "bluray:///G:/", work / "control.json",
                    work / "status.json", work / "bd_debug.log",
                    executable="C:/Python/python.exe", frozen=False,
                    parent_pid=4321, session_token=token)
            self.assertTrue(args)
            control = args[args.index("--control") + 1]
            status = args[args.index("--status") + 1]
            trace = args[args.index("--trace") + 1]
            self.assertEqual(str(work), str(Path(control).parent))
            self.assertEqual(str(work), str(Path(status).parent))
            self.assertEqual(str(work), str(Path(trace).parent))
            self.assertEqual(
                work,
                VMH._helper_session_folder(
                    control, status, trace, token))

            # Auf dem realen Windows-Testsystem ist TEMP ein 8.3-Pfad. Die
            # Langform bezeichnet dasselbe reparse-freie Verzeichnis und muss
            # anhand ihrer Dateiidentitaet ebenfalls sicher erkannt werden.
            long_work = work.resolve()
            if os.name == "nt" and "~" in tempfile.gettempdir():
                self.assertNotEqual(str(work), str(long_work))
            self.assertTrue(
                VMH._same_plain_directory(work.parent, long_work.parent))
            self.assertIsNotNone(
                VMH._owned_session_folder(long_work, token))
        finally:
            VMH._remove_owned_session_folder(work, token)

    def test_helper_command_rejects_invalid_parent_pid(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            vlc = self._fake_vlc(root / "vlc")
            self.assertEqual([], VMH.build_helper_command(
                vlc, "bluray:///G:/", root / "control.json",
                root / "status.json", root / "trace.log", parent_pid=0))

    def test_parent_watch_uses_bound_handle_and_fails_closed(self):
        kernel = SimpleNamespace(
            WaitForSingleObject=Mock(side_effect=[VMH._WAIT_TIMEOUT,
                                                  VMH._WAIT_OBJECT_0]),
            CloseHandle=Mock(return_value=1),
        )
        watch = VMH._ParentProcessWatch(kernel, 123)
        self.assertTrue(watch.is_alive())
        self.assertFalse(watch.is_alive())
        watch.close()
        kernel.CloseHandle.assert_called_once_with(123)
        self.assertFalse(watch.is_alive())

    def test_disc_mrl_is_normalized_and_ambiguous_sources_are_rejected(self):
        self.assertEqual(
            "bluray:///D:/Media/Ultra/Series%20Disc",
            VMH._valid_source(r"BLURAY:///d:\Media\Ultra\Series Disc"))
        self.assertEqual(
            "bluray:///D:/Media/Ultra/example",
            VMH._valid_source("bluray:///d:/Media%5CUltra%5Cexample"))
        self.assertEqual(
            "bluray:///D:/Media/Ultra/EXAMPLE_SERIES_DISC_1/",
            VMH._valid_source(
                "bluray:///D:/Media/Ultra/EXAMPLE_SERIES_DISC_1/"))
        self.assertEqual("dvd:///E:/", VMH._valid_source("dvd:///e:"))
        self.assertEqual("", VMH._valid_source("file:///D:/example.iso"))
        self.assertEqual("", VMH._valid_source("bluray://server/freigabe"))
        self.assertEqual("", VMH._valid_source("bluray:///D:/../Windows"))
        self.assertEqual((b":bluray-menu",), VMH._MEDIA_OPTIONS)

    def test_invalid_runtime_fails_closed(self):
        runtime = VMH.VirtualMenuRuntime.start("C:/fehlt/vlc.exe", "oops")
        self.assertFalse(runtime.is_alive())
        self.assertTrue(runtime.error)
        self.assertEqual("error", runtime.status()["state"])
        self.assertFalse(runtime.navigate("activate"))

    def test_navigation_accepts_only_fixed_allowlist(self):
        menu = VMH._LibVlcMenu.__new__(VMH._LibVlcMenu)
        menu.error = ""
        menu.instance = 1
        menu.player = 7
        menu.media = None
        menu.lib = _FakeLib()
        menu.core = object()
        menu.dll_cookie = None
        self.assertTrue(menu.navigate("left"))
        self.assertEqual([(7, VMH.NAV_ACTIONS["left"])], menu.lib.calls)
        self.assertFalse(menu.navigate("delete"))
        self.assertEqual(1, len(menu.lib.calls))

    def test_menu_option_is_bound_to_media_before_player_creation(self):
        with tempfile.TemporaryDirectory() as td:
            vlc = self._fake_vlc(Path(td) / "vlc")
            lib = _FakeLibVlc()
            with patch.object(VMH.ctypes, "CDLL", side_effect=[object(), lib]):
                menu = VMH._LibVlcMenu(
                    vlc,
                    "bluray:///D:/Media/Ultra/EXAMPLE_SERIES_DISC_1/")
            self.assertTrue(menu.ok)
            names = [name for name, _args in lib.calls]
            add_index = names.index("libvlc_media_add_option")
            player_index = names.index("libvlc_media_player_new_from_media")
            self.assertLess(add_index, player_index)
            self.assertEqual(
                (22, b":bluray-menu"), lib.calls[add_index][1])
            menu.close()

    def test_video_output_is_not_disabled(self):
        self.assertNotIn(b"--no-video", VMH._INSTANCE_OPTIONS)
        self.assertNotIn(b"--no-spu", VMH._INSTANCE_OPTIONS)
        self.assertNotIn(b"--vout=vdummy", VMH._INSTANCE_OPTIONS)

    def test_runtime_command_is_atomically_sequence_bound(self):
        with tempfile.TemporaryDirectory() as td:
            runtime = VMH.VirtualMenuRuntime()
            runtime.process = _FakeProcess(None)
            runtime.control_path = Path(td) / "control.json"
            with patch.object(runtime, "_wait_for_ack", return_value=True) as ack:
                self.assertTrue(runtime.navigate("activate"))
            command = json.loads(runtime.control_path.read_text(encoding="utf-8"))
            self.assertEqual(
                {"action": "activate", "cmd": "navigate", "seq": 1}, command)
            ack.assert_called_once_with(1, VMH._ACK_TIMEOUT_SECONDS)
            self.assertFalse(runtime.navigate("format"))

    def test_runtime_ack_is_exact_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            runtime = VMH.VirtualMenuRuntime()
            runtime.process = _FakeProcess(None)
            runtime.status_path = Path(td) / "status.json"
            VMH._write_json(runtime.status_path, {
                "ok": True, "state": "ready", "ack_seq": 4})
            self.assertTrue(runtime._wait_for_ack(4, 0.1))
            self.assertFalse(runtime._wait_for_ack(3, 0.1))
            VMH._write_json(runtime.status_path, {
                "ok": "true", "state": "ready", "ack_seq": 4})
            self.assertFalse(runtime._wait_for_ack(4, 0.1))

    def test_trace_reader_rejects_oversize_file(self):
        runtime = self._trace_runtime(
            b"x" * (VMH._MAX_TRACE_BYTES + 1))
        try:
            snapshot = runtime.trace_snapshot()
            self.assertFalse(snapshot.ok)
            self.assertEqual("overflow", snapshot.error)
            self.assertIsNone(runtime.trace_text())
        finally:
            self.assertTrue(runtime._cleanup_session())

    def test_trace_reader_rejects_invalid_utf8_even_with_valid_selected_line(self):
        runtime = self._trace_runtime(
            b"\xff../src/libbluray/bluray.c:2462: "
            b"Title 00061.mpls selected\n")
        try:
            snapshot = runtime.trace_snapshot()
            self.assertFalse(snapshot.ok)
            self.assertEqual("encoding", snapshot.error)
            self.assertIsNone(runtime.trace_text())
        finally:
            self.assertTrue(runtime._cleanup_session())

    def test_empty_trace_is_an_explicit_valid_snapshot(self):
        runtime = self._trace_runtime(b"")
        try:
            snapshot = runtime.trace_snapshot()
            self.assertTrue(snapshot.ok)
            self.assertEqual("", snapshot.text)
            self.assertEqual("", runtime.trace_text())
        finally:
            self.assertTrue(runtime._cleanup_session())

    def test_trace_reader_rejects_path_replacement(self):
        runtime = self._trace_runtime(b"trusted\n")
        replacement = runtime.session_dir / "replacement.log"
        replacement.write_bytes(b"Title 00061.mpls selected\n")
        try:
            try:
                os.replace(replacement, runtime.trace_path)
            except OSError:
                # Windows may deny replacement while our bound descriptor is
                # open; that already prevents the spoofing attempt.
                self.assertEqual("trusted\n", runtime.trace_text())
            else:
                snapshot = runtime.trace_snapshot()
                self.assertFalse(snapshot.ok)
                self.assertEqual("identity", snapshot.error)
        finally:
            replacement.unlink(missing_ok=True)
            self.assertTrue(runtime._cleanup_session())

    def test_parent_watchdog_cleans_and_calls_factored_exit_callback(self):
        folder, token = self._owned_session()
        gone = threading.Event()
        exited = threading.Event()
        codes = []

        class Parent:
            def is_alive(self):
                return not gone.is_set()

        def fake_exit(code):
            codes.append(code)
            exited.set()

        watchdog = VMH._ParentWatchdog(
            Parent(), folder, token, exit_callback=fake_exit)
        self.assertTrue(watchdog.start())
        gone.set()
        self.assertTrue(exited.wait(1.0))
        watchdog.stop()
        self.assertEqual([0], codes)
        self.assertTrue(watchdog.parent_exited)
        self.assertFalse(folder.exists())

    def test_parent_watchdog_fires_while_libvlc_init_is_blocked(self):
        folder, token = self._owned_session()
        parent = _FakeParentWatch()
        entered = threading.Event()
        release = threading.Event()
        exited = threading.Event()
        codes = []
        menu = SimpleNamespace(
            ok=True, error="", navigate=Mock(), close=Mock())

        def blocking_init(*_args):
            entered.set()
            release.wait(2.0)
            return menu

        def run_helper():
            codes.append(VMH.helper_main(
                self._helper_args(folder, token),
                _exit_callback=lambda _code: exited.set()))

        with (patch.object(VMH, "_open_parent_watch", return_value=parent),
              patch.object(VMH, "_LibVlcMenu", side_effect=blocking_init)):
            worker = threading.Thread(target=run_helper, daemon=True)
            worker.start()
            self.assertTrue(entered.wait(1.0))
            parent.alive = False
            self.assertTrue(exited.wait(1.0))
            self.assertTrue(worker.is_alive())
            self.assertFalse(folder.exists())
            release.set()
            worker.join(1.0)
        self.assertFalse(worker.is_alive())
        self.assertEqual([0], codes)
        self.assertFalse(folder.exists())
        menu.close.assert_called_once_with()

    def test_runtime_start_rolls_back_owned_session_on_control_failure(self):
        folder, token = self._owned_session()
        with tempfile.TemporaryDirectory() as td:
            vlc = self._fake_vlc(Path(td) / "vlc")
            with (patch.object(
                      VMH, "_create_owned_session",
                      return_value=(folder, token)),
                  patch.object(VMH, "_write_json", return_value=False)):
                runtime = VMH.VirtualMenuRuntime.start(
                    vlc, "bluray:///D:/Media/Ultra/example")
        self.assertTrue(runtime.error)
        self.assertFalse(folder.exists())
        self.assertIsNone(runtime.session_dir)

    def test_runtime_start_rolls_back_owned_session_on_trace_write_failure(self):
        folder, token = self._owned_session()
        with tempfile.TemporaryDirectory() as td:
            vlc = self._fake_vlc(Path(td) / "vlc")
            with (patch.object(
                      VMH, "_create_owned_session",
                      return_value=(folder, token)),
                  patch.object(
                      VMH, "atomic_write_text",
                      side_effect=OSError("write failed"))):
                runtime = VMH.VirtualMenuRuntime.start(
                    vlc, "bluray:///D:/Media/Ultra/example")
        self.assertTrue(runtime.error)
        self.assertFalse(folder.exists())
        self.assertIsNone(runtime.session_dir)

    def test_runtime_start_rolls_back_owned_session_on_build_failure(self):
        folder, token = self._owned_session()
        with tempfile.TemporaryDirectory() as td:
            vlc = self._fake_vlc(Path(td) / "vlc")
            with (patch.object(
                      VMH, "_create_owned_session",
                      return_value=(folder, token)),
                  patch.object(VMH, "build_helper_command", return_value=[])):
                runtime = VMH.VirtualMenuRuntime.start(
                    vlc, "bluray:///D:/Media/Ultra/example")
        self.assertTrue(runtime.error)
        self.assertFalse(folder.exists())
        self.assertIsNone(runtime.session_dir)

    def test_runtime_start_rolls_back_owned_session_on_popen_failure(self):
        folder, token = self._owned_session()
        with tempfile.TemporaryDirectory() as td:
            vlc = self._fake_vlc(Path(td) / "vlc")
            with (patch.object(
                      VMH, "_create_owned_session",
                      return_value=(folder, token)),
                  patch.object(
                      VMH.subprocess, "Popen",
                      side_effect=OSError("start failed"))):
                runtime = VMH.VirtualMenuRuntime.start(
                    vlc, "bluray:///D:/Media/Ultra/example")
        self.assertTrue(runtime.error)
        self.assertFalse(folder.exists())
        self.assertIsNone(runtime.session_dir)

    def test_runtime_start_never_removes_foreign_folder_on_rollback(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td) / "ultra-virtual-menu-foreign"
            folder.mkdir()
            marker = folder / "user.txt"
            marker.write_text("keep", encoding="utf-8")
            vlc = self._fake_vlc(Path(td) / "vlc")
            token = "a" * VMH._SESSION_TOKEN_LENGTH
            with (patch.object(
                      VMH, "_create_owned_session",
                      return_value=(folder, token)),
                  patch.object(VMH, "_write_json", return_value=False)):
                runtime = VMH.VirtualMenuRuntime.start(
                    vlc, "bluray:///D:/Media/Ultra/example")
            self.assertTrue(runtime.error)
            self.assertTrue(marker.is_file())
            self.assertEqual(folder, runtime.session_dir)

    def test_helper_loop_acknowledges_navigation_and_stop(self):
        root, token = self._owned_session()
        try:
            status = root / "status.json"
            menu = SimpleNamespace(
                ok=True, error="", navigate=Mock(return_value=True), close=Mock())
            commands = [
                {"seq": 0, "cmd": "idle"},
                {"seq": 1, "cmd": "navigate", "action": "right"},
                {"seq": 2, "cmd": "stop"},
            ]
            parent = _FakeParentWatch()
            with (patch.object(VMH, "_LibVlcMenu", return_value=menu),
                  patch.object(VMH, "_open_parent_watch", return_value=parent),
                  patch.object(VMH, "_read_json", side_effect=commands),
                  patch.object(VMH.time, "sleep", return_value=None)):
                code = VMH.helper_main([
                    *self._helper_args(root, token)
                ])
            self.assertEqual(0, code)
            self.assertEqual("stopping", VMH._read_json(status)["state"])
            self.assertEqual(2, VMH._read_json(status)["ack_seq"])
            self.assertTrue(root.is_dir())
            menu.navigate.assert_called_once_with("right")
            menu.close.assert_called_once_with()
            self.assertTrue(parent.closed)
        finally:
            VMH._remove_owned_session_folder(root, token)

    def test_helper_exits_and_closes_menu_when_parent_is_gone(self):
        root, token = self._owned_session()
        status = root / "status.json"
        try:
            menu = SimpleNamespace(
                ok=True, error="", navigate=Mock(), close=Mock())
            parent = _FakeParentWatch(alive=False)
            with (patch.object(VMH, "_LibVlcMenu", return_value=menu),
                  patch.object(VMH, "_open_parent_watch", return_value=parent),
                  patch.object(VMH, "_read_json") as read):
                code = VMH.helper_main([
                    *self._helper_args(root, token)
                ])
            self.assertEqual(0, code)
            self.assertFalse(root.exists())
            self.assertEqual({}, VMH._read_json(status))
            read.assert_not_called()
            menu.close.assert_not_called()
            self.assertTrue(parent.closed)
        finally:
            if root.exists():
                VMH._remove_owned_session_folder(root, token)

    def test_parent_exit_self_cleans_owned_helper_session(self):
        root, token = self._owned_session()
        status = root / "status.json"
        menu = SimpleNamespace(
            ok=True, error="", navigate=Mock(), close=Mock())
        parent = _FakeParentWatch(alive=False)
        with (patch.object(VMH, "_LibVlcMenu", return_value=menu),
              patch.object(VMH, "_open_parent_watch", return_value=parent)):
            code = VMH.helper_main(self._helper_args(root, token))
        self.assertEqual(0, code)
        self.assertFalse(root.exists())
        menu.close.assert_not_called()

    def test_invalid_parameters_preserve_pollable_status_until_parent_cleanup(self):
        root, token = self._owned_session()
        status = root / "status.json"
        try:
            code = VMH.helper_main(self._helper_args(
                root, token, source="file:///D:/not-a-disc"))
            self.assertEqual(2, code)
            self.assertTrue(root.is_dir())
            self.assertEqual("error", VMH._read_json(status)["state"])
        finally:
            self.assertTrue(
                VMH._remove_owned_session_folder(root, token))

    def test_parent_watch_open_error_preserves_pollable_status(self):
        root, token = self._owned_session()
        status = root / "status.json"
        with patch.object(VMH, "_open_parent_watch", return_value=None):
            code = VMH.helper_main(self._helper_args(root, token))
        self.assertEqual(2, code)
        self.assertEqual("error", VMH._read_json(status)["state"])
        self.assertTrue(root.is_dir())
        self.assertTrue(VMH._remove_owned_session_folder(root, token))

    def test_menu_init_error_preserves_pollable_status(self):
        root, token = self._owned_session()
        status = root / "status.json"
        parent = _FakeParentWatch()
        menu = SimpleNamespace(
            ok=False, error="init failed", navigate=Mock(), close=Mock())
        with (patch.object(VMH, "_open_parent_watch", return_value=parent),
              patch.object(VMH, "_LibVlcMenu", return_value=menu)):
            code = VMH.helper_main(self._helper_args(root, token))
        self.assertEqual(3, code)
        self.assertEqual("error", VMH._read_json(status)["state"])
        self.assertTrue(root.is_dir())
        menu.close.assert_called_once_with()
        self.assertTrue(parent.closed)
        self.assertTrue(VMH._remove_owned_session_folder(root, token))

    def test_timeout_status_remains_pollable_until_parent_cleanup(self):
        root, token = self._owned_session()
        status = root / "status.json"
        parent = _FakeParentWatch()
        menu = SimpleNamespace(
            ok=True, error="", navigate=Mock(), close=Mock())
        with (patch.object(VMH, "_open_parent_watch", return_value=parent),
              patch.object(VMH, "_LibVlcMenu", return_value=menu),
              patch.object(VMH, "_MAX_IDLE_SECONDS", 0)):
            code = VMH.helper_main(self._helper_args(root, token))
        self.assertEqual(4, code)
        self.assertEqual("timeout", VMH._read_json(status)["state"])
        self.assertTrue(root.is_dir())
        menu.close.assert_called_once_with()
        self.assertTrue(VMH._remove_owned_session_folder(root, token))

    def test_helper_rejects_wrong_token_without_writing_or_deleting(self):
        root, token = self._owned_session()
        wrong = ("0" if token[0] != "0" else "1") + token[1:]
        status = root / "status.json"
        try:
            self.assertEqual(
                2, VMH.helper_main(self._helper_args(root, wrong)))
            self.assertEqual({}, VMH._read_json(status))
            self.assertTrue(root.is_dir())
        finally:
            self.assertTrue(
                VMH._remove_owned_session_folder(root, token))

    def test_stop_escalates_to_kill_for_stuck_helper(self):
        with tempfile.TemporaryDirectory() as td:
            runtime = VMH.VirtualMenuRuntime()
            runtime.process = _StubbornProcess()
            runtime.control_path = Path(td) / "control.json"
            self.assertTrue(runtime.stop(timeout=0.01))
            self.assertTrue(runtime.process.terminated)
            self.assertTrue(runtime.process.killed)

    def test_stop_removes_only_owned_session_directory(self):
        folder, token = self._owned_session()
        runtime = VMH.VirtualMenuRuntime()
        runtime.process = _FakeProcess(0)
        runtime.session_dir = folder
        runtime.session_token = token
        runtime.control_path = folder / "control.json"
        runtime.status_path = folder / "status.json"
        runtime.trace_path = folder / "bd_debug.log"
        (folder / "cache").mkdir()
        (folder / "cache" / "state.bin").write_bytes(b"x")
        self.assertTrue(runtime.stop())
        self.assertFalse(folder.exists())
        self.assertIsNone(runtime.session_dir)

    def test_parent_reads_terminal_status_before_stop_cleans_session(self):
        folder, token = self._owned_session()
        status_path = folder / "status.json"
        VMH._write_json(status_path, {
            "ok": False, "state": "timeout", "error": "expired",
            "ack_seq": 7})
        runtime = VMH.VirtualMenuRuntime()
        runtime.process = _FakeProcess(4)
        runtime.session_dir = folder
        runtime.session_token = token
        runtime.control_path = folder / "control.json"
        runtime.status_path = status_path
        runtime.trace_path = folder / "bd_debug.log"
        self.assertEqual("timeout", runtime.status()["state"])
        self.assertTrue(runtime.stop())
        self.assertFalse(folder.exists())

    def test_close_uses_same_owned_parent_cleanup(self):
        folder, token = self._owned_session()
        runtime = VMH.VirtualMenuRuntime()
        runtime.process = _FakeProcess(0)
        runtime.session_dir = folder
        runtime.session_token = token
        self.assertTrue(runtime.close())
        self.assertFalse(folder.exists())

    def test_cleanup_rejects_unowned_directory(self):
        folder = Path(tempfile.mkdtemp(prefix="ultra-virtual-menu-"))
        try:
            marker = folder / "user.txt"
            marker.write_text("keep", encoding="utf-8")
            runtime = VMH.VirtualMenuRuntime()
            runtime.process = _FakeProcess(0)
            runtime.session_dir = folder
            runtime.session_token = "a" * VMH._SESSION_TOKEN_LENGTH
            self.assertFalse(runtime.stop())
            self.assertTrue(marker.is_file())
        finally:
            if folder.exists():
                marker.unlink(missing_ok=True)
                folder.rmdir()

    def test_foreign_prefix_directory_is_never_owned_by_name_alone(self):
        folder = Path(tempfile.mkdtemp(prefix="ultra-virtual-menu-"))
        token = "b" * VMH._SESSION_TOKEN_LENGTH
        marker = folder / "foreign.txt"
        marker.write_text("keep", encoding="utf-8")
        try:
            self.assertIsNone(VMH._owned_session_folder(folder, token))
            self.assertFalse(VMH._remove_owned_session_folder(folder, token))
            self.assertEqual("keep", marker.read_text(encoding="utf-8"))
        finally:
            marker.unlink(missing_ok=True)
            folder.rmdir()

    def test_prefix_symlink_alias_and_target_both_remain(self):
        target, token = self._owned_session()
        alias = Path(tempfile.gettempdir()) / (
            "ultra-virtual-menu-alias-" + token[:16])
        try:
            try:
                os.symlink(target, alias, target_is_directory=True)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"Verzeichnis-Symlink nicht verfuegbar: {exc}")
            self.assertIsNone(VMH._owned_session_folder(alias, token))
            self.assertFalse(VMH._remove_owned_session_folder(alias, token))
            self.assertTrue(alias.is_symlink())
            self.assertTrue(target.is_dir())
            self.assertEqual(
                token,
                (target / VMH._OWNER_MARKER_NAME).read_text(
                    encoding="ascii"))
        finally:
            try:
                if alias.is_symlink():
                    alias.unlink()
            except Exception:
                pass
            if target.exists():
                VMH._remove_owned_session_folder(target, token)

    def test_owned_folder_with_symlink_is_not_recursively_deleted(self):
        folder, token = self._owned_session()
        try:
            with tempfile.TemporaryDirectory() as td:
                target = Path(td) / "target"
                target.mkdir()
                payload = target / "keep.txt"
                payload.write_text("keep", encoding="utf-8")
                link = folder / "linked"
                try:
                    try:
                        os.symlink(target, link, target_is_directory=True)
                    except (OSError, NotImplementedError) as exc:
                        self.skipTest(
                            f"Verzeichnis-Symlink nicht verfuegbar: {exc}")
                    self.assertFalse(
                        VMH._remove_owned_session_folder(folder, token))
                    self.assertTrue(folder.is_dir())
                    self.assertEqual(
                        "keep", payload.read_text(encoding="utf-8"))
                finally:
                    try:
                        if link.is_symlink():
                            link.unlink()
                    except Exception:
                        pass
        finally:
            if folder.exists():
                self.assertTrue(
                    VMH._remove_owned_session_folder(folder, token))

    def test_exact_owned_marker_and_token_allow_cleanup(self):
        folder, token = self._owned_session()
        (folder / "state.bin").write_bytes(b"x")
        self.assertTrue(VMH._remove_owned_session_folder(folder, token))
        self.assertFalse(folder.exists())

    def test_probe_mode_publishes_status(self):
        with tempfile.TemporaryDirectory() as td:
            status = Path(td) / "status.json"
            with patch.object(
                    VMH, "probe_vlc_menu_runtime",
                    return_value={"ok": True, "error": "", "backend": "libvlc"}):
                code = VMH.helper_main([
                    "--vlc", "C:/VLC/vlc.exe", "--status", str(status),
                    "--probe"])
            self.assertEqual(0, code)
            self.assertTrue(VMH._read_json(status).get("ok"))

    def test_ripper_dispatches_helper_before_instance_mutex(self):
        with (patch.object(ripper.sys, "argv", [
                  "ripper.py", "--virtual-menu-helper", "--probe"]),
              patch.object(VMH, "helper_main", return_value=7) as helper,
              patch.object(ripper, "_acquire_single_instance",
                           side_effect=AssertionError("Mutex darf nicht laufen"))):
            self.assertEqual(7, ripper.main())
        helper.assert_called_once_with(["--probe"])


if __name__ == "__main__":
    unittest.main()
