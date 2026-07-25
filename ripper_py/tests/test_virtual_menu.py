"""Adversarial tests for the guided virtual Blu-ray menu trace."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from ripper_py.core.virtual_menu import (
    MAX_EVIDENCE_BYTES,
    MAX_NATIVE_EVENTS,
    VirtualMenuTrace,
    build_isolated_helper_command,
    candidate_context_matches,
    disc_signature_matches,
    discover_helper_runtime,
    parse_playlist_evidence,
    parse_selected_playlists,
    validate_trace_context,
)


NAV_51 = ("../src/libbluray/bdnav/navigation.c:369: main title "
          "(00051.mpls,): prefer known playlist")
SELECT_51 = "../src/libbluray/bluray.c:2462: Title 00051.mpls selected"
SELECT_62 = "../src/libbluray/bluray.c:2462: Title 00062.mpls selected"
SELECT_900 = "../src/libbluray/bluray.c:2462: Title 00900.mpls selected"


class TestStrictEvidenceParser(unittest.TestCase):
    def test_generic_file_scans_and_opens_are_rejected(self):
        evidence = "\n".join((
            "../src/file/file_win32.c:140: Opened WIN32 file "
            "F:\\BDMV\\PLAYLIST\\00051.mpls (x)",
            "../src/file/udf_fs.c:220: Opening UDF file "
            "/BDMV/PLAYLIST/00062.mpls...",
            "../src/libbluray/bluray.c:1: Opening UDF file 00077.mpls",
            "arbitrary Title 00088.mpls selected",
            '{"path":"/BDMV/PLAYLIST/00099.mpls"}',
        ))
        parsed = parse_playlist_evidence(evidence)
        self.assertTrue(parsed.valid)
        self.assertEqual(parsed.playlists, ())
        self.assertEqual(parse_selected_playlists(evidence), [])

    def test_real_bluray_and_navigation_selection_lines_are_accepted(self):
        real = "\n".join((
            "../src/libbluray/bluray.c:2462: Title 01313.mpls selected",
            "../src/libbluray/bluray.c:2462: Title 01334.mpls selected",
            NAV_51,
        ))
        parsed = parse_playlist_evidence(real)
        self.assertTrue(parsed.valid)
        self.assertEqual(parsed.playlists, (1313, 1334, 51))
        self.assertEqual(parsed.vlc_events, 3)

    def test_register_write_is_not_mistaken_for_selected_title(self):
        # PSR6 may change during navigation.  It is intentionally not needed
        # when the explicit "Title ... selected" line is available.
        line = ("../src/libbluray/register.c:420: bd_psr_write(): "
                "PSR6 (PLAYLIST) 0x0 -> 0x521")
        self.assertEqual(parse_selected_playlists(line), [])

    def test_native_json_object_array_and_jsonl(self):
        one = parse_playlist_evidence(
            '{"event":"BD_EVENT_PLAYLIST","playlist":62}')
        self.assertTrue(one.valid)
        self.assertEqual(one.playlists, (62,))
        array = parse_playlist_evidence(json.dumps([
            {"event": "PLAYLIST", "playlist": 51},
            {"event": "IGNORED", "playlist": 999},
            {"event": "BD_EVENT_PLAYLIST", "playlist": 62},
        ]))
        self.assertTrue(array.valid)
        self.assertEqual(array.playlists, (51, 62))
        jsonl = parse_playlist_evidence(
            '{"event":"PLAYLIST","playlist":51}\n'
            '{"event":"BD_EVENT_PLAYLIST","playlist":62}\n')
        self.assertTrue(jsonl.valid)
        self.assertEqual(jsonl.playlists, (51, 62))
        self.assertEqual(jsonl.native_events, 2)

    def test_only_exact_native_event_and_integer_playlist_are_accepted(self):
        ignored = parse_playlist_evidence(json.dumps([
            {"event": "playlist", "playlist": 51},
            {"event": "BD_EVENT_TITLE", "playlist": 62},
            {"event": "PLAYLIST", "playlist_id": 77},
        ]))
        # The last object purports to be a PLAYLIST event but has no exact
        # playlist field, so the whole evidence block fails closed.
        self.assertFalse(ignored.valid)
        self.assertEqual(ignored.playlists, ())
        for invalid in ("51", 51.0, True, -1, 100_000):
            value = json.dumps({"event": "PLAYLIST", "playlist": invalid})
            parsed = parse_playlist_evidence(value)
            self.assertFalse(parsed.valid, invalid)
            self.assertEqual(parsed.playlists, ())

    def test_playlist_zero_is_a_real_bluray_playlist(self):
        native = parse_playlist_evidence(
            '{"event":"BD_EVENT_PLAYLIST","playlist":0}')
        log = parse_playlist_evidence(
            "../src/libbluray/bluray.c:2462: "
            "Title 00000.mpls selected\n")
        self.assertTrue(native.valid)
        self.assertEqual(native.playlists, (0,))
        self.assertTrue(log.valid)
        self.assertEqual(log.playlists, (0,))

    def test_malformed_nan_infinity_and_huge_numbers_fail_closed(self):
        malformed = (
            '{"event":"PLAYLIST","playlist":',
            '{"event":"PLAYLIST","playlist":NaN}',
            '{"event":"PLAYLIST","playlist":Infinity}',
            json.dumps({"event": "PLAYLIST", "playlist": 10 ** 100}),
        )
        for evidence in malformed:
            with self.subTest(evidence=evidence[:60]):
                parsed = parse_playlist_evidence(evidence)
                self.assertFalse(parsed.valid)
                self.assertEqual(parsed.playlists, ())
                self.assertEqual(parse_selected_playlists(evidence), [])

    def test_malformed_jsonl_poison_does_not_partially_return_valid_event(self):
        evidence = (
            '{"event":"PLAYLIST","playlist":51}\n'
            '{not json}\n'
            '{"event":"PLAYLIST","playlist":62}')
        parsed = parse_playlist_evidence(evidence)
        self.assertFalse(parsed.valid)
        self.assertEqual(parsed.playlists, ())

    def test_resource_bounds_fail_closed(self):
        oversized = "x" * (MAX_EVIDENCE_BYTES + 1)
        parsed = parse_playlist_evidence(oversized)
        self.assertFalse(parsed.valid)
        self.assertEqual(parsed.playlists, ())
        too_many = json.dumps([{"event": "OTHER"}] *
                              (MAX_NATIVE_EVENTS + 1))
        parsed_many = parse_playlist_evidence(too_many)
        self.assertFalse(parsed_many.valid)

    def test_parser_never_throws_for_hostile_types(self):
        class Bad:
            def __str__(self):
                raise RuntimeError("boom")

        for evidence in (None, 1, 1.2, object(), Bad(), b"\xff"):
            result = parse_playlist_evidence(evidence)
            self.assertFalse(result.valid)
            self.assertEqual(parse_selected_playlists(evidence), [])


class TestTraceContext(unittest.TestCase):
    def test_valid_context_is_exact_and_contiguous(self):
        context = validate_trace_context("disc:abc", [62, 51], [1, 2])
        self.assertTrue(context.valid)
        self.assertEqual(context.candidate_ids, (62, 51))
        self.assertEqual(context.expected_episode_labels, (1, 2))
        self.assertTrue(disc_signature_matches("disc:abc", "disc:abc"))
        self.assertFalse(disc_signature_matches("disc:abc", "disc:def"))
        self.assertTrue(candidate_context_matches([62, 51], [51, 62]))
        self.assertTrue(validate_trace_context(
            "disc:zero", [0, 51], [1, 2]).valid)

    def test_invalid_contexts_create_no_trace(self):
        cases = (
            ("", [51, 62], None),
            (" disc ", [51, 62], None),
            ("disc", [51], None),
            ("disc", [51, 51], None),
            ("disc", [51, -1], None),
            ("disc", [51, True], None),
            ("disc", [51, 62], [0, 1]),
            ("disc", [51, 62], [1, 3]),
            ("disc", [51, 62], [2, 1]),
        )
        for signature, candidates, labels in cases:
            with self.subTest(signature=signature, candidates=candidates,
                              labels=labels):
                self.assertIsNone(VirtualMenuTrace.create(
                    signature, candidates, labels))
                direct = VirtualMenuTrace(signature, candidates, labels)
                self.assertFalse(direct.is_active)
                self.assertTrue(direct.diagnostics)

    def test_unbounded_and_hostile_iterables_fail_without_throwing(self):
        def endless():
            while True:
                yield 51

        class Broken:
            def __iter__(self):
                raise RuntimeError("boom")

        self.assertFalse(validate_trace_context("disc", endless()).valid)
        self.assertFalse(validate_trace_context("disc", Broken()).valid)
        self.assertIsNone(VirtualMenuTrace.create(None, None))


class TestGuidedTrace(unittest.TestCase):
    def setUp(self):
        self.trace = VirtualMenuTrace.create("disc:stable", [51, 62])
        self.assertIsNotNone(self.trace)

    def _record(self, episode, addition, base=""):
        checkpoint = self.trace.checkpoint(base)
        self.assertIsNotNone(checkpoint)
        return self.trace.record(episode, base + addition, checkpoint)

    def test_menu_plus_one_candidate_per_episode_finalizes_bijection(self):
        first = SELECT_900 + "\n" + SELECT_62
        self.assertTrue(self._record(1, first))
        # Repeated reports of one candidate remain one distinct candidate.
        second = (
            '{"event":"PLAYLIST","playlist":900}\n'
            '{"event":"BD_EVENT_PLAYLIST","playlist":51}\n'
            '{"event":"PLAYLIST","playlist":51}')
        self.assertTrue(self._record(2, second))
        self.assertEqual(self.trace.mapping, {1: 62, 2: 51})
        self.assertEqual(self.trace.finalize(), (62, 51))
        self.assertEqual(self.trace.finalize(), (62, 51))

    def test_multiple_candidates_are_ambiguous_and_never_partial_append(self):
        checkpoint = self.trace.checkpoint("")
        self.assertFalse(self.trace.record(
            1, SELECT_51 + "\n" + SELECT_62, checkpoint))
        self.assertEqual(self.trace.mapping, {})
        # Failed capture tokens are single-use.
        self.assertFalse(self.trace.record(1, SELECT_51, checkpoint))
        retry = self.trace.checkpoint("")
        self.assertTrue(self.trace.record(1, SELECT_51, retry))
        self.assertEqual(self.trace.mapping, {1: 51})

    def test_playlist_reuse_and_duplicate_episode_are_rejected_atomically(self):
        self.assertTrue(self._record(1, SELECT_51))
        self.assertFalse(self._record(2, SELECT_51))
        self.assertEqual(self.trace.mapping, {1: 51})
        self.assertFalse(self._record(1, SELECT_62))
        self.assertEqual(self.trace.mapping, {1: 51})
        self.assertTrue(self._record(2, SELECT_62))
        self.assertEqual(self.trace.finalize(), (51, 62))

    def test_partial_or_pending_trace_cannot_finalize(self):
        self.assertTrue(self._record(1, SELECT_51))
        self.assertIsNone(self.trace.finalize())
        checkpoint = self.trace.checkpoint("")
        self.assertIsNotNone(checkpoint)
        # Even a complete internal mapping may not bypass a currently open
        # capture; cancelling is explicit and does not alter the mapping.
        self.assertTrue(self.trace.cancel_checkpoint(checkpoint))
        checkpoint = self.trace.checkpoint("")
        self.assertTrue(self.trace.record(2, SELECT_62, checkpoint))
        pending = self.trace.checkpoint("")
        self.assertIsNone(self.trace.finalize())
        self.assertTrue(self.trace.cancel_checkpoint(pending))
        self.assertEqual(self.trace.finalize(), (51, 62))

    def test_no_candidate_capture_is_rejected(self):
        self.assertFalse(self._record(1, SELECT_900))
        self.assertEqual(self.trace.mapping, {})
        self.assertIsNone(self.trace.finalize())

    def test_checkpoint_binds_exact_log_prefix(self):
        base = "old log\n"
        checkpoint = self.trace.checkpoint(base)
        self.assertFalse(self.trace.record(1, "changed\n" + SELECT_51,
                                           checkpoint))
        self.assertEqual(self.trace.mapping, {})
        checkpoint = self.trace.checkpoint(base)
        self.assertFalse(self.trace.record(1, "old", checkpoint))
        self.assertEqual(self.trace.mapping, {})
        checkpoint = self.trace.checkpoint(base)
        self.assertTrue(self.trace.record(1, base + SELECT_51, checkpoint))

    def test_only_suffix_after_checkpoint_is_evidence(self):
        # A candidate in the old prefix must not contaminate the new capture.
        base = SELECT_62 + "\n"
        checkpoint = self.trace.checkpoint(base)
        self.assertTrue(self.trace.record(1, base + SELECT_51, checkpoint))
        self.assertEqual(self.trace.mapping, {1: 51})

    def test_native_events_drive_trace(self):
        first = '{"event":"BD_EVENT_PLAYLIST","playlist":62}'
        second = '{"event":"PLAYLIST","playlist":51}'
        self.assertTrue(self._record(1, first))
        self.assertTrue(self._record(2, second))
        self.assertEqual(self.trace.finalize(), (62, 51))

    def test_stale_signature_permanently_aborts_trace(self):
        checkpoint = self.trace.checkpoint(
            "", disc_signature="disc:stable", candidate_ids=[62, 51])
        self.assertIsNotNone(checkpoint)
        self.assertFalse(self.trace.record(
            1, SELECT_51, checkpoint,
            disc_signature="disc:other", candidate_ids=[51, 62]))
        self.assertFalse(self.trace.is_active)
        self.assertEqual(self.trace.mapping, {})
        self.assertIsNone(self.trace.finalize())

    def test_stale_candidate_set_aborts_even_after_partial_mapping(self):
        self.assertTrue(self._record(1, SELECT_51))
        self.assertFalse(self.trace.revalidate_context(
            "disc:stable", [51, 63]))
        self.assertFalse(self.trace.is_active)
        self.assertIsNone(self.trace.finalize())
        self.assertEqual(self.trace.mapping, {1: 51})

    def test_candidate_reordering_is_same_context(self):
        self.assertTrue(self.trace.revalidate_context(
            "disc:stable", [62, 51], [1, 2]))
        checkpoint = self.trace.checkpoint(
            "", disc_signature="disc:stable", candidate_ids=[62, 51])
        self.assertTrue(self.trace.record(
            1, SELECT_51, checkpoint,
            disc_signature="disc:stable", candidate_ids=[51, 62]))

    def test_malformed_capture_and_bad_public_inputs_never_throw(self):
        checkpoint = self.trace.checkpoint("")
        self.assertFalse(self.trace.record(
            1, '{"event":"PLAYLIST","playlist":NaN}', checkpoint))
        self.assertEqual(self.trace.mapping, {})
        self.assertFalse(self.trace.record(None, object(), object()))
        self.assertIsNone(self.trace.checkpoint(object()))
        self.assertFalse(self.trace.cancel_checkpoint(object()))
        self.assertIsInstance(self.trace.status(), dict)


class TestHelperCommand(unittest.TestCase):
    def test_discovery_and_isolated_command_are_pure(self):
        runtime = discover_helper_runtime(sys.executable)
        self.assertIsNotNone(runtime)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            script = root / "virtual_menu_helper.py"
            script.write_text("# fixture\n", encoding="utf-8")
            disc = root / "disc"
            disc.mkdir()
            command = build_isolated_helper_command(
                runtime, script, disc, "disc:sig", [62, 51])
            self.assertIsNotNone(command)
            self.assertEqual(command[0], runtime)
            self.assertEqual(command[1:3], ["-I", "-B"])
            self.assertIn("--emit-jsonl", command)
            self.assertIn("62,51", command)

    def test_invalid_helper_inputs_fail_closed_without_launching(self):
        self.assertIsNone(discover_helper_runtime("does-not-exist.exe"))
        self.assertIsNone(build_isolated_helper_command(
            "does-not-exist.exe", "helper.py", ".", "disc", [1, 2]))
        self.assertIsNone(build_isolated_helper_command(
            sys.executable, __file__, ".", "", [1, 2]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
