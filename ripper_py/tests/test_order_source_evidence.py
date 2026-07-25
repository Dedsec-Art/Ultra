"""Hermetic safety tests for disc-local ordering evidence readers."""

from contextlib import ExitStack, contextmanager
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ripper_py.core import (
    bdj_scan,
    bdmv_nav,
    ifo,
    menu_static,
    mpls,
    order_source_evidence as evidence,
    order_vote,
    segments,
)
from ripper_py.core.parser import TitleInfo


def _bd_title(tid, playlist, *, duration=1200, chapters=6, size=1_000_000,
              segment="00100"):
    return TitleInfo(
        tid=tid,
        mpls_nr=playlist,
        has_mpls=True,
        duration_secs=duration,
        chapters=chapters,
        size_bytes=size,
        seg_map=segment,
        order=tid,
    )


def _dvd_title(tid, *, duration=1200, chapters=6, size=1_000_000):
    return TitleInfo(
        tid=tid,
        has_mpls=False,
        duration_secs=duration,
        chapters=chapters,
        size_bytes=size,
        order=tid,
    )


def _bd_titles():
    return (
        _bd_title(1, 10, duration=1201, segment="00101"),
        _bd_title(2, 20, duration=1202, segment="00102"),
        _bd_title(3, 30, duration=1203, segment="00103"),
    )


_BDMV_READERS = {
    "menu_type": (evidence, "detect_menu_type", ""),
    "meta_title": (evidence, "read_bdmt_title", ""),
    "menu_count": (menu_static, "bdj_episode_count", None),
    "play_all": (evidence, "episode_order_from_playall", None),
    "index": (evidence, "read_index_title_order", None),
    "bdjo": (bdmv_nav, "bdj_menu_order", None),
    "movieobject": (evidence, "read_playlist_order", None),
    "mtime": (bdj_scan, "mpls_mtime_order", None),
    "body_clip": (evidence, "order_by_body_clip", None),
    "clips": (evidence, "order_by_clips", None),
    "disc_analysis": (mpls, "analyze_disc", {}),
    "segment_analysis": (segments, "analyze", {}),
    "duration_order": (order_vote, "playall_duration_order", None),
    "item_durations": (evidence, "playlist_item_durations", None),
    "chapter_times": (evidence, "playlist_chapter_times", None),
    "chapter_order": (order_vote, "chapter_fingerprint_order", None),
    "static_menu": (menu_static, "analyze_menu_static", {}),
    "bdjo_entries": (evidence, "read_bdjo_playlists", ()),
    "segments": (evidence, "analyze_segments", ()),
}


@contextmanager
def _patched_bdmv(**overrides):
    """Replace every optional disc reader with a deterministic test double."""
    unknown = set(overrides).difference(_BDMV_READERS)
    if unknown:
        raise AssertionError(f"unknown reader override: {sorted(unknown)}")
    with ExitStack() as stack:
        mocks = {}
        for alias, (module, name, default) in _BDMV_READERS.items():
            configured = overrides.get(alias, default)
            kwargs = (
                {"side_effect": configured}
                if callable(configured) or isinstance(configured, BaseException)
                else {"return_value": configured}
            )
            mocks[alias] = stack.enter_context(
                patch.object(module, name, **kwargs))
        yield mocks


class _ExplodingIterable:
    def __iter__(self):
        raise RuntimeError("must be contained")


class _ExplodingTitle:
    @property
    def tid(self):
        raise RuntimeError("must be contained")


class TestCandidateSelection(unittest.TestCase):
    def test_series_pipeline_is_deterministic_and_returns_a_tuple(self):
        first, second = object(), object()
        source = {2: second, 1: first}
        with patch.object(
                evidence, "sort_titles",
                return_value=[first, second]) as sort_mock, patch.object(
                    evidence, "filter_series_episodes",
                    return_value=[second, first]) as filter_mock, patch.object(
                        evidence, "dedupe_titles",
                        return_value=[second]) as dedupe_mock:
            result = evidence.select_episode_candidates(source, "Serie")

        self.assertEqual(result, (second,))
        sort_mock.assert_called_once_with(source, "Serie")
        filter_mock.assert_called_once_with([first, second])
        dedupe_mock.assert_called_once_with([second, first])

    def test_anime_uses_only_the_anime_filter(self):
        title = object()
        with patch.object(
                evidence, "sort_titles", return_value=[title]), patch.object(
                    evidence, "filter_anime_episodes",
                    return_value=[title]) as anime_mock, patch.object(
                        evidence, "filter_series_episodes") as series_mock, \
                patch.object(evidence, "dedupe_titles", return_value=[title]):
            result = evidence.select_episode_candidates({1: title}, "Anime")

        self.assertEqual(result, (title,))
        anime_mock.assert_called_once_with([title])
        series_mock.assert_not_called()

    def test_invalid_input_mode_and_dependency_failure_fail_closed(self):
        self.assertEqual(evidence.select_episode_candidates([], "Serie"), ())
        self.assertEqual(evidence.select_episode_candidates({}, "Film"), ())
        with patch.object(
                evidence, "sort_titles", side_effect=RuntimeError("boom")):
            self.assertEqual(
                evidence.select_episode_candidates({1: object()}, "Serie"), ())


class TestCandidateKey(unittest.TestCase):
    def test_key_binds_metadata_and_is_independent_of_input_order(self):
        one, two, _ = _bd_titles()
        expected = (
            (1, True, 10, 1201, 6, 1_000_000, "00101"),
            (2, True, 20, 1202, 6, 1_000_000, "00102"),
        )
        self.assertEqual(evidence.candidate_key((two, one)), expected)
        self.assertEqual(
            evidence.candidate_key((_dvd_title(4),)),
            ((4, False, -1, 1200, 6, 1_000_000, ""),),
        )

    def test_duplicate_or_malformed_identity_fails_closed(self):
        valid = _bd_title(1, 10)
        cases = {
            "duplicate tid": (valid, _bd_title(1, 20)),
            "boolean tid": (SimpleNamespace(tid=True, has_mpls=False),),
            "negative tid": (_dvd_title(-1),),
            "missing playlist": (
                SimpleNamespace(tid=1, has_mpls=True),),
            "playlist below sentinel": (_bd_title(1, -2),),
            "oversized playlist": (_bd_title(1, 100_000),),
            "negative duration": (_bd_title(1, 10, duration=-1),),
            "negative chapters": (_bd_title(1, 10, chapters=-1),),
            "negative size": (_bd_title(1, 10, size=-1),),
            "exploding attribute": (_ExplodingTitle(),),
            "exploding iterable": _ExplodingIterable(),
        }
        for label, titles in cases.items():
            with self.subTest(label=label):
                self.assertEqual(evidence.candidate_key(titles), ())


class TestCompletePermutationGuard(unittest.TestCase):
    def test_accepts_only_an_exact_full_unique_integer_permutation(self):
        candidates = (10, 20, 30)
        self.assertEqual(
            evidence._complete([30, 10, 20], candidates), (30, 10, 20))
        self.assertEqual(
            evidence._complete(
                (value for value in (20, 30, 10)), candidates),
            (20, 30, 10),
        )

        rejected = (
            None,
            (),
            [30, 10],
            [30, 10, 20, 40],
            [30, 10, 10],
            [30, 10, 40],
            [30, 10, True],
            [30, 10, 20.0],
            "30,10,20",
            b"30,10,20",
            _ExplodingIterable(),
        )
        for order in rejected:
            with self.subTest(order=repr(order)):
                self.assertIsNone(evidence._complete(order, candidates))

    def test_invalid_candidate_universe_always_fails_closed(self):
        self.assertIsNone(evidence._complete([10], (10,)))
        self.assertIsNone(evidence._complete([10, 10], (10, 10)))
        self.assertIsNone(
            evidence._complete([10, 20], _ExplodingIterable()))


class TestBdmvEvidenceVotes(unittest.TestCase):
    def test_playlist_zero_is_a_valid_candidate_and_can_vote(self):
        titles = (
            _bd_title(1, 0),
            _bd_title(2, 1),
        )
        with _patched_bdmv(play_all=[1, 0]):
            result = evidence.read_bdmv_order_source("unused", titles)

        self.assertIsNotNone(result)
        self.assertEqual(result.candidate_ids, (0, 1))
        self.assertEqual(dict(result.votes), {"Play-All": (1, 0)})
        self.assertEqual(result.auto_order, (1, 0))

    def test_play_all_full_permutation_is_a_vote_and_auto_order(self):
        with _patched_bdmv(play_all=[30, 10, 20]):
            result = evidence.read_bdmv_order_source("unused", _bd_titles())

        self.assertIsNotNone(result)
        self.assertEqual(dict(result.votes), {"Play-All": (30, 10, 20)})
        self.assertEqual(result.auto_order, (30, 10, 20))
        self.assertEqual(
            result.auto_source, "der Play-All-Playlist der Disc")

    def test_partial_duplicate_foreign_and_non_integer_orders_never_vote(self):
        invalid_orders = (
            [30, 10],
            [30, 10, 10],
            [30, 10, 99],
            [30, 10, True],
        )
        for invalid in invalid_orders:
            with self.subTest(order=invalid), _patched_bdmv(
                    play_all=invalid,
                    index=invalid,
                    bdjo=invalid,
                    movieobject=invalid,
                    mtime=invalid,
                    body_clip=invalid):
                result = evidence.read_bdmv_order_source(
                    "unused", _bd_titles())
                self.assertIsNotNone(result)
                self.assertEqual(result.votes, ())
                self.assertEqual(result.auto_order, ())

    def test_conflicting_complete_menu_paths_suppress_the_menu_vote(self):
        with _patched_bdmv(
                index=[30, 10, 20],
                bdjo=[30, 10, 20],
                movieobject=[20, 30, 10]):
            result = evidence.read_bdmv_order_source(
                "unused", _bd_titles())

        self.assertNotIn("Menü", dict(result.votes))
        self.assertEqual(result.navigation_order, (20, 30, 10))
        self.assertEqual(result.auto_order, ())

    def test_matching_static_menu_paths_produce_one_menu_vote(self):
        with _patched_bdmv(
                index=[30, 10, 20],
                bdjo=[30, 10, 20],
                movieobject=[30, 10, 20]):
            result = evidence.read_bdmv_order_source(
                "unused", _bd_titles())

        self.assertEqual(dict(result.votes), {"Menü": (30, 10, 20)})
        self.assertEqual(result.auto_order, (30, 10, 20))
        self.assertEqual(result.auto_source, "der HDMV-Menü-Navigation")

    def test_bdjo_alone_is_diagnostic_and_never_becomes_a_vote(self):
        raw_entries = (
            {"bdjo": "00001.bdjo", "playlists": [30, 10, 20]},
            {"bdjo": "", "playlists": [10]},
            {"bdjo": "bad.bdjo", "playlists": [10, -1]},
        )
        with _patched_bdmv(
                bdjo=[30, 10, 20], bdjo_entries=raw_entries):
            result = evidence.read_bdmv_order_source(
                "unused", _bd_titles())

        self.assertEqual(result.votes, ())
        self.assertEqual(result.auto_order, ())
        self.assertEqual(result.navigation_order, ())
        self.assertEqual(
            result.bdjo_entries,
            (("00001.bdjo", (30, 10, 20)),),
        )

    def test_warner_static_order_also_requires_a_full_permutation(self):
        partial = {
            "geprueft": True,
            "quelle": "warner_prop",
            "episoden": [
                {"episode": 2, "mpls": 20},
                {"episode": 1, "mpls": 10},
            ],
        }
        with _patched_bdmv(static_menu=partial):
            result = evidence.read_bdmv_order_source(
                "unused", _bd_titles())
        self.assertNotIn("Warner-Menü", dict(result.votes))
        self.assertEqual(result.warner_first_episode, 0)

        complete = {
            "geprueft": True,
            "quelle": "warner_prop",
            "episoden": [
                {"episode": 3, "mpls": 30},
                {"episode": 1, "mpls": 10},
                {"episode": 2, "mpls": 20},
            ],
        }
        with _patched_bdmv(static_menu=complete):
            result = evidence.read_bdmv_order_source(
                "unused", _bd_titles())
        self.assertEqual(
            dict(result.votes)["Warner-Menü"], (10, 20, 30))
        self.assertEqual(result.warner_first_episode, 1)


class TestBdmvDiagnosticNormalization(unittest.TestCase):
    def test_segment_entries_are_bounded_typed_and_invalid_rows_are_dropped(self):
        long_verdict = "x" * 80
        raw = (
            {
                "playlist": 10, "duration": 12.9, "n_clips": 2,
                "seq_score": 1.5, "verdict": long_verdict, "best": 1,
            },
            {
                "playlist": 20, "duration": -7, "n_clips": 0,
                "seq_score": -0.25, "verdict": "low", "best": 0,
            },
            {
                "playlist": True, "duration": 1, "n_clips": 1,
                "seq_score": 0.5, "verdict": "bool-id",
            },
            {
                "playlist": 30, "duration": float("nan"), "n_clips": 1,
                "seq_score": 0.5, "verdict": "nan",
            },
            {
                "playlist": 30, "duration": 1, "n_clips": -1,
                "seq_score": 0.5, "verdict": "negative-clips",
            },
            {
                "playlist": 30, "duration": 1, "n_clips": 1,
                "seq_score": float("inf"), "verdict": "infinite",
            },
            {
                "playlist": 30, "duration": 1, "n_clips": 1,
                "seq_score": 0.5, "verdict": "",
            },
        )
        with _patched_bdmv(segments=raw):
            result = evidence.read_bdmv_order_source(
                "unused", _bd_titles())

        self.assertEqual(
            result.segment_entries,
            (
                (10, 12, 2, 1.0, "x" * 40, True),
                (20, 0, 0, 0.0, "low", False),
            ),
        )

    def test_playlist_items_keep_only_finite_positive_bounded_lists(self):
        by_playlist = {
            10: [1, 2.5, 3],
            20: [1, 0, 3],
            30: [1] * 1001,
        }
        with _patched_bdmv(
                item_durations=lambda _root, playlist:
                by_playlist[playlist]):
            result = evidence.read_bdmv_order_source(
                "unused", _bd_titles())

        self.assertEqual(
            result.playlist_items,
            ((10, (1.0, 2.5, 3.0)),),
        )

    def test_malformed_diagnostic_collections_fail_closed_without_raising(self):
        class BadFloat:
            def __float__(self):
                raise RuntimeError("bad duration")

        with _patched_bdmv(
                segments=[{"playlist": 10}],
                item_durations=lambda _root, _playlist: [BadFloat()]):
            result = evidence.read_bdmv_order_source(
                "unused", _bd_titles())

        self.assertIsNotNone(result)
        self.assertEqual(result.segment_entries, ())
        self.assertEqual(result.playlist_items, ())


class TestNeverThrowContracts(unittest.TestCase):
    def test_all_optional_bdmv_readers_may_fail_independently(self):
        failures = {
            alias: RuntimeError(f"{alias} failed")
            for alias in _BDMV_READERS
        }
        with _patched_bdmv(**failures):
            result = evidence.read_bdmv_order_source(
                object(), _bd_titles())

        self.assertIsNotNone(result)
        self.assertEqual(result.media_type, "BD")
        self.assertEqual(result.candidate_ids, (10, 20, 30))
        self.assertEqual(result.votes, ())
        self.assertEqual(result.auto_order, ())
        self.assertEqual(result.segment_entries, ())
        self.assertEqual(result.playlist_items, ())

    def test_invalid_bdmv_title_sets_return_none(self):
        cases = (
            (),
            (_bd_title(1, 10),),
            (_bd_title(1, 10), _dvd_title(2)),
            (_bd_title(1, 10), _bd_title(2, 10)),
            (_ExplodingTitle(), _bd_title(2, 20)),
            _ExplodingIterable(),
        )
        for titles in cases:
            with self.subTest(titles=repr(titles)):
                self.assertIsNone(
                    evidence.read_bdmv_order_source("unused", titles))


class TestDvdEvidence(unittest.TestCase):
    def test_dvd_votes_keep_only_exact_full_permutations(self):
        titles = (_dvd_title(1), _dvd_title(2), _dvd_title(3))
        raw_votes = {
            "valid": [3, 1, 2],
            "partial": [3, 1],
            "duplicate": [3, 1, 1],
            "foreign": [3, 1, 99],
            "boolean": [3, 1, True],
        }
        with patch.object(ifo, "dvd_votes", return_value=raw_votes):
            result = evidence.read_dvd_order_source("unused", titles)

        self.assertIsNotNone(result)
        self.assertEqual(result.media_type, "DVD")
        self.assertEqual(result.candidate_ids, (1, 2, 3))
        self.assertEqual(result.votes, (("valid", (3, 1, 2)),))
        self.assertEqual(result.auto_order, ())

    def test_dvd_reader_exception_is_contained(self):
        titles = (_dvd_title(1), _dvd_title(2))
        with patch.object(
                ifo, "dvd_votes", side_effect=RuntimeError("boom")):
            result = evidence.read_dvd_order_source("unused", titles)
        self.assertIsNotNone(result)
        self.assertEqual(result.votes, ())

    def test_invalid_dvd_title_sets_return_none_without_raising(self):
        cases = (
            (),
            (_dvd_title(1),),
            (_dvd_title(1), _bd_title(2, 20)),
            (_dvd_title(1), _dvd_title(1)),
            (_ExplodingTitle(), _dvd_title(2)),
            _ExplodingIterable(),
        )
        for titles in cases:
            with self.subTest(titles=repr(titles)):
                self.assertIsNone(
                    evidence.read_dvd_order_source("unused", titles))


if __name__ == "__main__":
    unittest.main(verbosity=2)
