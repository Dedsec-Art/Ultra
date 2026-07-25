"""Headless-Vertraege der gefuehrten virtuellen Menueabfrage."""

from __future__ import annotations

import tempfile
import ast
import queue
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import unquote

import ripper_py.gui.virtual_menu_dialog as virtual_menu_dialog
from ripper_py.gui.virtual_menu_dialog import (
    SerialNavigationWorker,
    VirtualMenuContext,
    VirtualMenuDialog,
    collect_menu_context,
    commit_menu_order,
    create_user_start_checkpoint,
    menu_context_matches_memory,
    navigation_action_for_key,
    open_virtual_menu_dialog,
    read_trace_evidence,
    resolve_bluray_source,
    revalidate_menu_context,
    should_confirm_partial_close,
    stop_runtime_async,
    trace_baseline_is_quiet,
)
from ripper_py.core.virtual_menu import VirtualMenuTrace
from ripper_py.core.virtual_menu_helper import TraceSnapshot
from ripper_py.core.source_binding import bdmv_source_fingerprint


def _var(value):
    return SimpleNamespace(get=lambda: value)


def _title(tid, playlist, *, has_mpls=True):
    return SimpleNamespace(
        tid=tid,
        mpls_nr=playlist,
        has_mpls=has_mpls,
        duration_secs=2700,
        chapters=6,
        size_bytes=8_000_000_000,
        seg_map=str(playlist),
    )


class _VirtualMenuFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.disc = self.base / "Disc mit Umlaut ä #1"
        (self.disc / "BDMV" / "PLAYLIST").mkdir(parents=True)
        (self.disc / "BDMV" / "index.bdmv").write_bytes(b"INDX")
        self.vlc = self.base / "vlc.exe"
        self.vlc.write_bytes(b"MZ")

    def tearDown(self):
        self._tmp.cleanup()

    def app(self, *, playlists=(10, 20, 30), signature="v2|safe"):
        for playlist in set(playlists):
            if type(playlist) is int and 0 <= playlist <= 99_999:
                (self.disc / "BDMV" / "PLAYLIST" /
                 f"{playlist:05d}.mpls").write_bytes(
                    b"MPLS" + int(playlist).to_bytes(4, "big"))
        titles = {
            index + 1: _title(index + 1, playlist)
            for index, playlist in enumerate(playlists)
        }
        app = SimpleNamespace(
            _mode=_var("Serie"),
            _disc_type="BD",
            _disc_letter="",
            _virtual_menu_disc_root=str(self.disc),
            _vlc=str(self.vlc),
            _title_order=list(titles),
            _titles=titles,
            _order_locked=False,
            signature=signature,
        )
        app._disc_source_fingerprint = (
            bdmv_source_fingerprint(self.disc) or "")
        app._disc_order_signature = lambda _titles: app.signature
        return app


class VirtualMenuContextTests(_VirtualMenuFixture):
    def test_source_root_preserves_windows_drive_root(self):
        self.assertEqual(
            virtual_menu_dialog._source_root("bluray:///E:/"), "E:/")
        self.assertEqual(
            virtual_menu_dialog._source_root("bluray:///E:///"), "E:/")
        self.assertEqual(
            virtual_menu_dialog._source_root(
                "bluray:///D:/Disc%20mit%20Leerzeichen/"),
            "D:/Disc mit Leerzeichen")
        self.assertEqual(
            virtual_menu_dialog._source_root("bluray:///E:/?other=1"), "")

    def test_source_accepts_only_explicit_existing_bluray_root(self):
        app = self.app()
        source = resolve_bluray_source(app)
        self.assertTrue(source.startswith("bluray:///"))
        self.assertIn("%23", source)
        self.assertNotIn(" ", source)
        self.assertTrue(unquote(source).endswith("Disc mit Umlaut ä #1/"))

        # Direkt auf BDMV zeigen ist ebenfalls eindeutig.
        app._virtual_menu_disc_root = str(self.disc / "BDMV")
        self.assertEqual(resolve_bluray_source(app), source)

        app._disc_type = "DVD"
        self.assertEqual(resolve_bluray_source(app), "")

    def test_source_does_not_guess_arbitrary_path_attributes(self):
        app = self.app()
        del app._virtual_menu_disc_root
        app._source_path = str(self.disc)
        self.assertEqual(resolve_bluray_source(app), "")

        empty = self.base / "not-a-disc"
        empty.mkdir()
        app._disc_root = str(empty)
        self.assertEqual(resolve_bluray_source(app), "")

    def test_collects_complete_unique_context_including_playlist_zero(self):
        app = self.app(playlists=(0, 20, 30))
        context = collect_menu_context(app)
        self.assertIsInstance(context, VirtualMenuContext)
        self.assertEqual(context.candidate_ids, (0, 20, 30))
        self.assertEqual(context.title_ids, (1, 2, 3))
        self.assertEqual(context.episode_labels, (1, 2, 3))
        self.assertEqual(context.disc_signature, "v2|safe")
        self.assertEqual(context.vlc_path, str(self.vlc.resolve()))

    def test_rejects_incomplete_or_ambiguous_candidate_context(self):
        cases = []

        wrong_mode = self.app()
        wrong_mode._mode = _var("Film")
        cases.append(wrong_mode)

        one = self.app(playlists=(10,))
        cases.append(one)

        duplicate = self.app(playlists=(10, 10, 30))
        cases.append(duplicate)

        missing = self.app()
        missing._titles[2].has_mpls = False
        cases.append(missing)

        invalid = self.app()
        invalid._titles[2].mpls_nr = -1
        cases.append(invalid)

        no_signature = self.app(signature="")
        cases.append(no_signature)

        no_title = self.app()
        del no_title._titles[2]
        cases.append(no_title)

        for app in cases:
            with self.subTest(app=app):
                self.assertIsNone(collect_menu_context(app))

    def test_revalidation_binds_disc_source_and_candidate_set(self):
        app = self.app()
        context = collect_menu_context(app)
        self.assertTrue(revalidate_menu_context(app, context))

        # Eine reine Darstellungs-Umsortierung aendert die Kandidatenmenge nicht.
        app._title_order[:] = [3, 1, 2]
        self.assertTrue(revalidate_menu_context(app, context))

        app._titles[2].mpls_nr = 99
        self.assertFalse(revalidate_menu_context(app, context))
        app._titles[2].mpls_nr = 20

        app.signature = "v2|other-disc"
        self.assertFalse(revalidate_menu_context(app, context))

    def test_revalidation_rejects_content_swap_at_same_path(self):
        app = self.app()
        context = collect_menu_context(app)
        self.assertIsNotNone(context)

        playlist = self.disc / "BDMV" / "PLAYLIST" / "00020.mpls"
        playlist.write_bytes(b"MPLS-replaced-at-same-path")

        self.assertFalse(revalidate_menu_context(app, context))

    def test_public_context_helpers_never_raise(self):
        class Hostile:
            @property
            def _disc_type(self):
                raise RuntimeError("boom")

        self.assertEqual(resolve_bluray_source(Hostile()), "")
        self.assertIsNone(collect_menu_context(Hostile()))
        self.assertFalse(revalidate_menu_context(Hostile(), object()))

    def test_keyboard_contract_and_partial_close_guard_are_fail_closed(self):
        self.assertEqual(navigation_action_for_key("Up"), "up")
        self.assertEqual(navigation_action_for_key("Down"), "down")
        self.assertEqual(navigation_action_for_key("Left"), "left")
        self.assertEqual(navigation_action_for_key("Right"), "right")
        self.assertEqual(navigation_action_for_key("Return"), "activate")
        self.assertEqual(navigation_action_for_key("KP_Enter"), "activate")
        self.assertEqual(navigation_action_for_key("space"), "")
        self.assertEqual(navigation_action_for_key(object()), "")

        self.assertFalse(should_confirm_partial_close({}, completed=False))
        self.assertTrue(should_confirm_partial_close({1: 10}, completed=False))
        self.assertFalse(should_confirm_partial_close({1: 10}, completed=True))
        self.assertFalse(should_confirm_partial_close([], completed=False))


class VirtualMenuCommitTests(_VirtualMenuFixture):
    def _with_commit_hooks(self, app, *, persist=True, apply=True):
        app.apply_calls = []
        app.remember_calls = []

        def _apply(order):
            app.apply_calls.append(tuple(order))
            if not apply:
                return False
            by_playlist = {
                title.mpls_nr: tid for tid, title in app._titles.items()
            }
            new_order = [by_playlist[value] for value in order]
            if new_order == app._title_order:
                return False
            app._title_order = new_order
            return True

        def _remember(**kwargs):
            app.remember_calls.append(dict(kwargs))
            return persist

        app._apply_mpls_order = _apply
        app._remember_disc_order = _remember
        return app

    def test_complete_bijection_is_applied_persisted_then_locked(self):
        app = self._with_commit_hooks(self.app())
        context = collect_menu_context(app)

        self.assertTrue(commit_menu_order(app, context, (30, 10, 20)))
        self.assertEqual(app._title_order, [3, 1, 2])
        self.assertEqual(app.apply_calls, [(30, 10, 20)])
        self.assertEqual(app.remember_calls, [{"human": True}])
        self.assertTrue(app._order_locked)

    def test_already_correct_order_is_still_persisted_before_lock(self):
        app = self._with_commit_hooks(self.app())
        context = collect_menu_context(app)

        self.assertTrue(commit_menu_order(app, context, (10, 20, 30)))
        self.assertEqual(app.apply_calls, [])
        self.assertEqual(app.remember_calls, [{"human": True}])
        self.assertTrue(app._order_locked)

    def test_persistence_failure_does_not_lock_and_rolls_back(self):
        app = self._with_commit_hooks(self.app(), persist=False)
        context = collect_menu_context(app)

        self.assertFalse(commit_menu_order(app, context, (30, 10, 20)))
        self.assertFalse(app._order_locked)
        self.assertEqual(app._title_order, [1, 2, 3])
        self.assertEqual(app.apply_calls, [(30, 10, 20), (10, 20, 30)])
        self.assertEqual(app.remember_calls, [{"human": True}])

    def test_partial_duplicate_or_foreign_order_never_mutates(self):
        for order in ((30, 10), (30, 30, 10), (30, 10, 99), "30,10,20"):
            app = self._with_commit_hooks(self.app())
            context = collect_menu_context(app)
            with self.subTest(order=order):
                self.assertFalse(commit_menu_order(app, context, order))
                self.assertEqual(app._title_order, [1, 2, 3])
                self.assertFalse(app._order_locked)
                self.assertEqual(app.apply_calls, [])
                self.assertEqual(app.remember_calls, [])

    def test_apply_failure_never_persists_or_locks(self):
        app = self._with_commit_hooks(self.app(), apply=False)
        context = collect_menu_context(app)

        self.assertFalse(commit_menu_order(app, context, (30, 10, 20)))
        self.assertEqual(app.remember_calls, [])
        self.assertFalse(app._order_locked)

    def test_mutating_false_apply_restores_exact_order_and_lock(self):
        app = self.app()
        context = collect_menu_context(app)
        calls = []
        app._remember_disc_order = Mock()

        def broken_apply(order):
            calls.append(tuple(order))
            # Sowohl der erste Apply als auch der Rollback luegen ueber ihren
            # Ausgang und hinterlassen absichtlich einen falschen Zustand.
            app._title_order = [3, 1, 2] if len(calls) == 1 else [2, 3, 1]
            app._order_locked = True
            return False

        app._apply_mpls_order = broken_apply

        self.assertFalse(commit_menu_order(app, context, (30, 10, 20)))
        self.assertEqual(calls, [(30, 10, 20), (10, 20, 30)])
        self.assertEqual(app._title_order, [1, 2, 3])
        self.assertFalse(app._order_locked)
        app._remember_disc_order.assert_not_called()

    def test_mutating_raising_apply_restores_exact_order_and_prior_lock(self):
        app = self.app()
        app._order_locked = True
        context = collect_menu_context(app)
        calls = []
        app._remember_disc_order = Mock()

        def broken_apply(order):
            calls.append(tuple(order))
            app._title_order = [3, 1, 2] if len(calls) == 1 else [2, 3, 1]
            app._order_locked = False
            raise RuntimeError("mutated before failure")

        app._apply_mpls_order = broken_apply

        self.assertFalse(commit_menu_order(app, context, (30, 10, 20)))
        self.assertEqual(calls, [(30, 10, 20), (10, 20, 30)])
        self.assertEqual(app._title_order, [1, 2, 3])
        self.assertTrue(app._order_locked)
        app._remember_disc_order.assert_not_called()


class VirtualMenuLifecycleTests(_VirtualMenuFixture):
    def _validation_harness(self):
        app = self.app()
        context = collect_menu_context(app)
        dialog = SimpleNamespace(
            _app=app,
            _context=context,
            _closed=False,
            _completed=False,
            _failed=False,
            _validation_pending=False,
            _validation_seq=0,
            _validation_results=queue.Queue(),
            _validation_continuation=None,
            _validation_cancel=None,
            _validation_after=None,
            _controls_enabled=True,
            _set_controls=Mock(),
            _set_info=Mock(),
            _fail=Mock(),
        )
        dialog.after = Mock(return_value=17)
        dialog._poll_source_validation = (
            lambda: VirtualMenuDialog._poll_source_validation(dialog))
        return app, context, dialog

    def test_source_validation_hash_runs_off_calling_thread(self):
        app, context, dialog = self._validation_harness()
        entered = threading.Event()
        release = threading.Event()
        calls = []
        continuation = Mock()

        def slow_fingerprint(root, candidates, **_kwargs):
            calls.append((root, candidates, threading.current_thread().name))
            entered.set()
            release.wait(1.0)
            return context.source_fingerprint

        with patch(
                "ripper_py.gui.virtual_menu_dialog.bdmv_source_fingerprint",
                side_effect=slow_fingerprint):
            started = time.monotonic()
            self.assertTrue(VirtualMenuDialog._validate_source_async(
                dialog, continuation, "Pruefung", "Bitte warten"))
            self.assertLess(time.monotonic() - started, 0.2)
            self.assertTrue(entered.wait(1.0))
            self.assertTrue(dialog._validation_pending)
            release.set()
            deadline = time.monotonic() + 1.0
            while dialog._validation_results.empty() and time.monotonic() < deadline:
                time.sleep(0.01)
            VirtualMenuDialog._poll_source_validation(dialog)

        self.assertEqual(
            [(context.disc_root, context.candidate_ids,
              "ultra-menu-source-check")], calls)
        continuation.assert_called_once_with(context.source_fingerprint)
        dialog._fail.assert_not_called()

    def test_source_validation_rechecks_main_memory_before_continuation(self):
        app, context, dialog = self._validation_harness()
        continuation = Mock()
        with patch(
                "ripper_py.gui.virtual_menu_dialog.bdmv_source_fingerprint",
                return_value=context.source_fingerprint):
            self.assertTrue(VirtualMenuDialog._validate_source_async(
                dialog, continuation, "Pruefung", "Bitte warten"))
            deadline = time.monotonic() + 1.0
            while dialog._validation_results.empty() and time.monotonic() < deadline:
                time.sleep(0.01)
        app._titles[2].duration_secs += 1
        VirtualMenuDialog._poll_source_validation(dialog)
        continuation.assert_not_called()
        dialog._fail.assert_called_once()

    def test_trace_snapshot_is_bracketed_by_two_worker_full_hashes(self):
        _app, context, dialog = self._validation_harness()
        events = []
        entered = threading.Event()
        release = threading.Event()
        hash_count = 0

        class Runtime:
            def trace_snapshot(self):
                events.append(("trace", threading.current_thread().name))
                return TraceSnapshot(
                    True, "Title 00010.mpls selected\n", "")

        dialog._runtime = Runtime()
        dialog._validate_source_async = (
            lambda continuation, title, message, **kwargs:
            VirtualMenuDialog._validate_source_async(
                dialog, continuation, title, message, **kwargs))
        continuation = Mock()

        def fingerprint(_root, _candidates, **_kwargs):
            nonlocal hash_count
            hash_count += 1
            events.append((f"hash-{hash_count}",
                           threading.current_thread().name))
            if hash_count == 1:
                entered.set()
                release.wait(1.0)
            return context.source_fingerprint

        with patch.object(
                virtual_menu_dialog, "bdmv_source_fingerprint",
                side_effect=fingerprint):
            started = time.monotonic()
            self.assertTrue(VirtualMenuDialog._read_trace_async(
                dialog, continuation, "Pruefung", "Bitte warten"))
            self.assertLess(time.monotonic() - started, 0.2)
            self.assertTrue(entered.wait(1.0))
            release.set()
            deadline = time.monotonic() + 1.0
            while (dialog._validation_results.empty()
                   and time.monotonic() < deadline):
                time.sleep(0.01)
            VirtualMenuDialog._poll_source_validation(dialog)

        self.assertEqual(events, [
            ("hash-1", "ultra-menu-trace-check"),
            ("trace", "ultra-menu-trace-check"),
            ("hash-2", "ultra-menu-trace-check"),
        ])
        continuation.assert_called_once_with(
            "Title 00010.mpls selected\n",
            context.source_fingerprint)
        dialog._fail.assert_not_called()

    def test_trace_source_aba_attempt_fails_terminally_before_commit(self):
        _app, context, dialog = self._validation_harness()
        later_a = context.source_fingerprint
        temporary_b = "bdmv3:" + ("f" * 64)
        fingerprints = iter((later_a, temporary_b, later_a))
        calls = []
        continuation = Mock()

        class Runtime:
            def trace_snapshot(self):
                return TraceSnapshot(
                    True, "Title 00030.mpls selected\n", "")

        dialog._runtime = Runtime()
        dialog._validate_source_async = (
            lambda continuation, title, message, **kwargs:
            VirtualMenuDialog._validate_source_async(
                dialog, continuation, title, message, **kwargs))

        def fail(message):
            dialog._failed = True
            calls.append(str(message))

        dialog._fail = Mock(side_effect=fail)

        with patch.object(
                virtual_menu_dialog, "bdmv_source_fingerprint",
                side_effect=lambda *_args, **_kwargs: next(fingerprints)) as hasher:
            self.assertTrue(VirtualMenuDialog._read_trace_async(
                dialog, continuation, "Pruefung", "Bitte warten"))
            deadline = time.monotonic() + 1.0
            while (dialog._validation_results.empty()
                   and time.monotonic() < deadline):
                time.sleep(0.01)
            VirtualMenuDialog._poll_source_validation(dialog)
            # Das spaetere A darf den bereits terminal verworfenen B-Snapshot
            # nicht durch einen zweiten Versuch wieder legitimieren.
            self.assertFalse(VirtualMenuDialog._read_trace_async(
                dialog, continuation, "Pruefung", "Bitte warten"))

        self.assertEqual(hasher.call_count, 2)
        continuation.assert_not_called()
        self.assertTrue(dialog._failed)
        self.assertEqual(len(calls), 1)

    def test_initial_collection_never_hashes_or_builds_disc_signature(self):
        app = self.app()
        app._disc_order_signature = Mock(
            side_effect=AssertionError("signature must be deferred"))
        with patch.object(
                virtual_menu_dialog, "bdmv_source_fingerprint",
                side_effect=AssertionError("hash must be deferred")):
            request, reason = virtual_menu_dialog._collect_with_reason(app)

        self.assertIsNotNone(request)
        self.assertEqual(reason, "")
        self.assertEqual(request.candidate_ids, (10, 20, 30))
        self.assertEqual(request.generation, 0)
        app._disc_order_signature.assert_not_called()

    def test_open_returns_visible_loader_without_running_hash_on_caller(self):
        app = self.app()
        loader = SimpleNamespace()
        app._disc_order_signature = Mock(
            side_effect=AssertionError("signature must be deferred"))
        with patch.object(
                virtual_menu_dialog, "bdmv_source_fingerprint",
                side_effect=AssertionError("hash must be deferred")) as hasher, \
                patch.object(
                    virtual_menu_dialog, "VirtualMenuOpeningDialog",
                    return_value=loader) as opening:
            started = time.monotonic()
            result = open_virtual_menu_dialog(app)
            elapsed = time.monotonic() - started

        self.assertIs(result, loader)
        self.assertIs(app._virtual_menu_dialog, loader)
        self.assertLess(elapsed, 0.2)
        opening.assert_called_once()
        hasher.assert_not_called()
        app._disc_order_signature.assert_not_called()

    def test_initial_loader_hashes_only_immutable_values_in_worker(self):
        app = self.app()
        request, reason = virtual_menu_dialog._collect_with_reason(app)
        self.assertEqual(reason, "")
        entered = threading.Event()
        release = threading.Event()
        calls = []
        opening = SimpleNamespace(
            _app=app,
            _request=request,
            _closed=False,
            _failed=False,
            _started_at=0.0,
            _sequence=4,
            _results=queue.Queue(),
            _poll_after=None,
            _fingerprint_cancel=threading.Event(),
            _set_info=Mock(),
            _fail=Mock(),
            after=Mock(return_value=91),
            _poll_validation=Mock(),
        )

        def slow_fingerprint(root, candidates, **_kwargs):
            calls.append((
                root, candidates, threading.current_thread().name))
            entered.set()
            release.wait(1.0)
            return "bdmv3:" + ("a" * 64)

        with patch.object(
                virtual_menu_dialog, "bdmv_source_fingerprint",
                side_effect=slow_fingerprint):
            started = time.monotonic()
            virtual_menu_dialog.VirtualMenuOpeningDialog._start_validation(
                opening)
            self.assertLess(time.monotonic() - started, 0.2)
            self.assertTrue(entered.wait(1.0))
            release.set()
            deadline = time.monotonic() + 1.0
            while (opening._results.empty()
                   and time.monotonic() < deadline):
                time.sleep(0.01)

        self.assertEqual(
            [(request.disc_root, request.candidate_ids,
              "ultra-menu-open-source-check")], calls)
        opening._set_info.assert_called_once()
        self.assertEqual(opening._poll_after, 91)
        opening._fail.assert_not_called()

    def test_initial_loader_rejects_stale_generation_before_transition(self):
        app = self.app()
        request, _reason = virtual_menu_dialog._collect_with_reason(app)
        app._disc_gen = 1
        opening = SimpleNamespace(
            _app=app,
            _request=request,
            _closed=False,
            _failed=False,
            _sequence=7,
            _results=queue.Queue(),
            _poll_after=None,
            _started_at=time.monotonic(),
            _complete_open=Mock(),
            _fail=Mock(),
            after=Mock(return_value=92),
        )
        opening._results.put_nowait((
            7, "bdmv3:" + ("b" * 64), time.monotonic()))

        virtual_menu_dialog.VirtualMenuOpeningDialog._poll_validation(
            opening)

        opening._complete_open.assert_not_called()
        opening._fail.assert_called_once()

    def test_initial_loader_ignores_result_after_close(self):
        app = self.app()
        request, _reason = virtual_menu_dialog._collect_with_reason(app)
        opening = SimpleNamespace(
            _app=app,
            _request=request,
            _closed=True,
            _failed=False,
            _sequence=8,
            _results=queue.Queue(),
            _poll_after=93,
            _started_at=time.monotonic(),
            _complete_open=Mock(),
            _fail=Mock(),
        )
        opening._results.put_nowait((
            8, "bdmv3:" + ("c" * 64), time.monotonic()))

        virtual_menu_dialog.VirtualMenuOpeningDialog._poll_validation(
            opening)

        opening._complete_open.assert_not_called()
        opening._fail.assert_not_called()

    def test_initial_loader_rejects_stale_worker_sequence(self):
        app = self.app()
        request, _reason = virtual_menu_dialog._collect_with_reason(app)
        opening = SimpleNamespace(
            _app=app,
            _request=request,
            _closed=False,
            _failed=False,
            _sequence=9,
            _results=queue.Queue(),
            _poll_after=None,
            _started_at=time.monotonic(),
            _complete_open=Mock(),
            _fail=Mock(),
        )
        opening._results.put_nowait((
            8, "bdmv3:" + ("c" * 64), time.monotonic()))

        virtual_menu_dialog.VirtualMenuOpeningDialog._poll_validation(
            opening)

        opening._complete_open.assert_not_called()
        opening._fail.assert_called_once()

    def test_context_signature_reuses_worker_proof_without_second_hash(self):
        app = self.app()
        request, _reason = virtual_menu_dialog._collect_with_reason(app)
        observed = []

        def signature(titles):
            proof = getattr(
                app, "_expected_order_source_fingerprint", None)
            observed.append((tuple(title.tid for title in titles), proof))
            if proof is None:
                virtual_menu_dialog.bdmv_source_fingerprint(
                    request.disc_root, request.candidate_ids)
            return "v3|safe"

        app._disc_order_signature = signature
        fingerprint = request.accepted_source_fingerprint
        with patch.object(
                virtual_menu_dialog, "bdmv_source_fingerprint",
                side_effect=AssertionError("unexpected second hash")):
            context, reason = (
                virtual_menu_dialog._finalize_context_request(
                    app, request, fingerprint))

        self.assertIsInstance(context, VirtualMenuContext)
        self.assertEqual(reason, "")
        self.assertEqual(context.source_fingerprint, fingerprint)
        self.assertEqual(
            observed,
            [((1, 2, 3), (
                fingerprint, request.disc_root, (10, 20, 30)))])
        self.assertFalse(hasattr(
            app, "_expected_order_source_fingerprint"))

    def test_context_rejects_fresh_disc_that_differs_from_scan_proof(self):
        app = self.app()
        request, _reason = virtual_menu_dialog._collect_with_reason(app)
        playlist = self.disc / "BDMV" / "PLAYLIST" / "00020.mpls"
        playlist.write_bytes(b"changed-after-scan")
        fresh = bdmv_source_fingerprint(
            self.disc, request.candidate_ids)
        self.assertNotEqual(
            fresh, request.accepted_source_fingerprint)

        context, reason = virtual_menu_dialog._finalize_context_request(
            app, request, fresh)

        self.assertIsNone(context)
        self.assertIn("seit dem Scan", reason)

    def test_context_allows_only_content_hash_upgrade_during_signature(self):
        app = self.app()
        app._disc_content_hash = ""
        request, _reason = virtual_menu_dialog._collect_with_reason(app)

        def signature(_titles):
            app._disc_content_hash = "A" * 32
            return "v3|safe"

        app._disc_order_signature = signature
        context, reason = virtual_menu_dialog._finalize_context_request(
            app, request, request.accepted_source_fingerprint)

        self.assertIsInstance(context, VirtualMenuContext)
        self.assertEqual(reason, "")
        self.assertEqual(context.memory_binding[7], "A" * 32)
        self.assertTrue(menu_context_matches_memory(app, context))

    def test_context_rejects_other_mutation_during_signature(self):
        app = self.app()
        request, _reason = virtual_menu_dialog._collect_with_reason(app)

        def signature(_titles):
            app._titles[2].duration_secs += 1
            return "v3|safe"

        app._disc_order_signature = signature
        context, reason = virtual_menu_dialog._finalize_context_request(
            app, request, request.accepted_source_fingerprint)

        self.assertIsNone(context)
        self.assertIn("geaendert", reason)

    def test_memory_binding_allows_presentation_order_only(self):
        app, context, _dialog = self._validation_harness()
        self.assertTrue(menu_context_matches_memory(app, context))
        app._title_order[:] = [3, 1, 2]
        self.assertTrue(menu_context_matches_memory(app, context))
        app._titles[2].size_bytes += 1
        self.assertFalse(menu_context_matches_memory(app, context))

    def test_navigation_worker_returns_immediately_and_preserves_ack_order(self):
        release = threading.Event()
        finished = threading.Event()
        calls = []

        def navigate(action):
            calls.append(action)
            if action == "right":
                release.wait(1.0)
            if action == "activate":
                finished.set()
            return True

        worker = SerialNavigationWorker(navigate)
        started = time.monotonic()
        self.assertTrue(worker.submit("right"))
        self.assertTrue(worker.submit("activate"))
        self.assertLess(time.monotonic() - started, 0.2)
        release.set()
        self.assertTrue(finished.wait(1.0))
        deadline = time.monotonic() + 1.0
        results = ()
        while time.monotonic() < deadline and len(results) < 2:
            results += worker.drain_results()
            if len(results) < 2:
                time.sleep(0.01)
        worker.close()
        self.assertEqual(calls, ["right", "activate"])
        self.assertEqual(results, (("right", True), ("activate", True)))

    def test_async_stop_never_waits_on_calling_thread(self):
        entered = threading.Event()
        release = threading.Event()

        class Runtime:
            def stop(self, timeout=0):
                entered.set()
                release.wait(1.0)
                return True

        started = time.monotonic()
        worker = stop_runtime_async(Runtime(), timeout=0.5)
        self.assertLess(time.monotonic() - started, 0.2)
        self.assertIsNotNone(worker)
        self.assertTrue(entered.wait(1.0))
        release.set()
        worker.join(1.0)
        self.assertFalse(worker.is_alive())

    def test_trace_evidence_accepts_only_explicit_success_snapshot(self):
        valid = SimpleNamespace(
            trace_snapshot=lambda: TraceSnapshot(True, "", ""))
        malformed = SimpleNamespace(
            trace_snapshot=lambda: TraceSnapshot(False, "", "encoding"))
        legacy = SimpleNamespace(trace_text=lambda: "Title 00061.mpls selected")
        self.assertEqual("", read_trace_evidence(valid))
        self.assertIsNone(read_trace_evidence(malformed))
        self.assertIsNone(read_trace_evidence(legacy))

    def test_user_start_checkpoint_excludes_late_helper_start_selection(self):
        context = collect_menu_context(self.app())
        trace = VirtualMenuTrace.create(
            context.disc_signature, context.candidate_ids,
            context.episode_labels)
        startup = (
            "../src/libbluray/bluray.c:2462: "
            "Title 00020.mpls selected\n")
        checkpoint = create_user_start_checkpoint(trace, startup, context)
        self.assertIsNotNone(checkpoint)
        evidence = startup + (
            "../src/libbluray/bluray.c:2462: "
            "Title 00010.mpls selected\n")
        self.assertTrue(trace.record(
            1, evidence, checkpoint,
            disc_signature=context.disc_signature,
            candidate_ids=context.candidate_ids,
            expected_episode_labels=context.episode_labels))
        self.assertEqual(trace.mapping, {1: 10})

    def test_baseline_requires_full_trace_to_remain_unchanged(self):
        old = "helper ready\n"
        late = old + "Title 00020.mpls selected\n"
        self.assertFalse(trace_baseline_is_quiet(old, late, 2.0))
        self.assertFalse(trace_baseline_is_quiet(late, late, 0.59))
        self.assertTrue(trace_baseline_is_quiet(late, late, 0.60))

    def test_user_start_checkpoint_fails_closed_on_malformed_trace(self):
        context = collect_menu_context(self.app())
        trace = VirtualMenuTrace.create(
            context.disc_signature, context.candidate_ids,
            context.episode_labels)
        self.assertIsNone(create_user_start_checkpoint(
            trace, '{"event":"BD_EVENT_PLAYLIST",', context))

    def test_failure_cancels_transition_before_it_can_rearm_ready(self):
        source = (Path(__file__).resolve().parents[1] / "gui" /
                  "virtual_menu_dialog.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        methods = {node.name: node for node in ast.walk(tree)
                   if isinstance(node, ast.FunctionDef)}
        fail_calls = [node.func.attr for node in ast.walk(methods["_fail"])
                      if isinstance(node, ast.Call)
                      and isinstance(node.func, ast.Attribute)]
        self.assertIn("_cancel_callbacks", fail_calls)
        self.assertIn("_stop_helper_async", fail_calls)
        prepare_names = [node.attr for node in ast.walk(methods["_prepare_attempt"])
                         if isinstance(node, ast.Attribute)]
        self.assertIn("_failed", prepare_names)


if __name__ == "__main__":
    unittest.main()
