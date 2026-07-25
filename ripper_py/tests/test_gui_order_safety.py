"""Adversariale GUI-Regressionen fuer atomare Reihenfolge-Uebernahmen."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ripper_py.core.order_source_evidence import (
    OrderSourceRead, candidate_key as order_candidate_key)
from ripper_py.gui import main_window
from ripper_py.gui.main_window import RipperApp


class _Title:
    def __init__(self, tid, mpls):
        self.tid = tid
        self.mpls_nr = mpls
        self.has_mpls = True


def _titles():
    return [_Title(1, 10), _Title(2, 20), _Title(3, 30)]


def _source_read(titles, *, votes=(), auto_order=(), auto_source=""):
    values = tuple(titles)
    return OrderSourceRead(
        media_type="BD",
        candidate_key=order_candidate_key(values),
        candidate_ids=tuple(sorted(title.mpls_nr for title in values)),
        votes=tuple((str(name), tuple(order)) for name, order in votes),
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


def _sealed(titles, *, votes=(), auto_order=(), auto_source=""):
    return main_window._SealedOrderEvidence(
        main_window._ORDER_SOURCE_EVIDENCE_TOKEN,
        "BD",
        "X:\\",
        "bdmv3:" + ("a" * 64),
        "bdmv-state1:" + ("b" * 64),
        1,
        _source_read(
            titles, votes=votes, auto_order=auto_order,
            auto_source=auto_source),
    )


class _DummyWidget:
    def __init__(self, *_args, **_kwargs):
        self.destroyed = False

    def pack(self, *_args, **_kwargs):
        return self

    def title(self, *_args, **_kwargs):
        return None

    def geometry(self, *_args, **_kwargs):
        return None

    def grab_set(self, *_args, **_kwargs):
        return None

    def lift(self, *_args, **_kwargs):
        return None

    def bind(self, *_args, **_kwargs):
        return None

    def destroy(self):
        self.destroyed = True


class TestSealedEvidenceCapability(unittest.TestCase):
    def _fixture(self, root, titles):
        token = "bdmv3:" + ("a" * 64)
        state = "bdmv-state1:" + ("b" * 64)
        read = _source_read(
            titles, votes=(("Clip", (30, 10, 20)),),
            auto_order=(30, 10, 20))
        sealed = main_window._make_sealed_order_evidence(
            "BD", root, token, state, 4, read)
        app = SimpleNamespace(
            _disc_votes_cache=sealed,
            _disc_source_fingerprint=token,
            _disc_source_state=state,
            _disc_gen=4,
        )
        return app, sealed

    def test_exact_capability_and_candidate_snapshot_are_required(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "disc"
            (root / "BDMV").mkdir(parents=True)
            (root / "BDMV" / "index.bdmv").write_bytes(b"INDX")
            titles = _titles()
            app, sealed = self._fixture(str(root), titles)
            self.assertIsNotNone(sealed)
            with patch.object(
                    RipperApp, "_active_bdmv_root",
                    return_value=str(root.resolve())):
                self.assertIs(
                    sealed,
                    RipperApp._sealed_order_evidence(app, titles))
                titles[0].mpls_nr = 99
                self.assertIsNone(
                    RipperApp._sealed_order_evidence(app, titles))

    def test_generic_lookup_cannot_silently_authorize_a_subset(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "disc"
            (root / "BDMV").mkdir(parents=True)
            (root / "BDMV" / "index.bdmv").write_bytes(b"INDX")
            titles = _titles()
            app, sealed = self._fixture(str(root), titles)
            with patch.object(
                    RipperApp, "_active_bdmv_root",
                    return_value=str(root.resolve())):
                self.assertIsNone(
                    RipperApp._sealed_order_evidence(app, titles[:2]))
            self.assertIs(sealed, app._disc_votes_cache)

    def test_explicit_filter_can_derive_an_exact_subset_capability(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "disc"
            (root / "BDMV").mkdir(parents=True)
            (root / "BDMV" / "index.bdmv").write_bytes(b"INDX")
            titles = _titles()
            app, _sealed_full = self._fixture(str(root), titles)

            restricted = RipperApp._restrict_cached_order_evidence(
                app, titles[:2])

            self.assertIsNotNone(restricted)
            self.assertIs(restricted, app._disc_votes_cache)
            self.assertEqual(restricted.read.candidate_ids, (10, 20))
            self.assertEqual(
                dict(restricted.read.votes), {"Clip": (10, 20)})
            self.assertEqual(restricted.read.auto_order, (10, 20))
            with patch.object(
                    RipperApp, "_active_bdmv_root",
                    return_value=str(root.resolve())):
                self.assertIs(
                    restricted,
                    RipperApp._sealed_order_evidence(app, titles[:2]))

    def test_forged_or_wrong_capability_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "disc"
            (root / "BDMV").mkdir(parents=True)
            (root / "BDMV" / "index.bdmv").write_bytes(b"INDX")
            titles = _titles()
            app, sealed = self._fixture(str(root), titles)
            self.assertIsNotNone(sealed)
            forged = main_window._SealedOrderEvidence(
                object(), sealed.media_type, sealed.root, sealed.token,
                sealed.state, sealed.generation, sealed.read)
            for value in (SimpleNamespace(read=sealed.read), forged):
                with self.subTest(value=type(value).__name__), patch.object(
                        RipperApp, "_active_bdmv_root",
                        return_value=str(root.resolve())):
                    app._disc_votes_cache = value
                    self.assertIsNone(
                        RipperApp._sealed_order_evidence(app, titles))


class TestOrderDialogEvidenceFreshness(unittest.TestCase):
    @staticmethod
    def _app(titles, evidence):
        return SimpleNamespace(
            _title_order=[title.tid for title in titles],
            _titles={title.tid: title for title in titles},
            _disc_gen=evidence.generation,
            _disc_source_fingerprint=evidence.token,
            _disc_source_state=evidence.state,
            _populate_titles=Mock(),
            _select_title=Mock(),
            _update_ep_title=Mock(),
            _update_preview=Mock(),
            _log=Mock(),
        )

    def test_nav_apply_requires_current_generation_token_and_candidate_key(self):
        mutations = (
            ("generation", lambda app, titles: setattr(
                app, "_disc_gen", app._disc_gen + 1)),
            ("token", lambda app, titles: setattr(
                app, "_disc_source_fingerprint",
                "bdmv3:" + ("c" * 64))),
            ("candidate", lambda app, titles: setattr(
                titles[0], "mpls_nr", 99)),
        )
        for label, mutate in mutations:
            with self.subTest(label=label):
                titles = _titles()
                evidence = _sealed(titles)
                app = self._app(titles, evidence)
                mutate(app, titles)
                with patch.object(
                        RipperApp, "_sealed_order_evidence",
                        return_value=evidence):
                    RipperApp._navorder_apply(
                        app, (30, 10, 20),
                        {10: 1, 20: 2, 30: 3}, evidence)
                self.assertEqual([1, 2, 3], app._title_order)
                app._populate_titles.assert_not_called()

    def test_nav_apply_accepts_only_the_exact_still_cached_capability(self):
        titles = _titles()
        evidence = _sealed(titles)
        app = self._app(titles, evidence)
        with patch.object(
                RipperApp, "_sealed_order_evidence",
                return_value=evidence):
            RipperApp._navorder_apply(
                app, (30, 10, 20),
                {10: 1, 20: 2, 30: 3}, evidence)
        self.assertEqual([3, 1, 2], app._title_order)
        app._populate_titles.assert_called_once()

        app = self._app(titles, evidence)
        replacement = main_window._SealedOrderEvidence(
            main_window._ORDER_SOURCE_EVIDENCE_TOKEN,
            evidence.media_type, evidence.root, evidence.token,
            evidence.state, evidence.generation, evidence.read)
        with patch.object(
                RipperApp, "_sealed_order_evidence",
                return_value=replacement):
            RipperApp._navorder_apply(
                app, (30, 10, 20),
                {10: 1, 20: 2, 30: 3}, evidence)
        self.assertEqual([1, 2, 3], app._title_order)
        app._populate_titles.assert_not_called()

    def test_stale_segmap_dialog_cannot_remove_same_numbered_new_disc_titles(self):
        titles = _titles()[:2]
        titles[0].duration_secs = 100
        titles[1].duration_secs = 200
        read = _source_read(titles)
        read = OrderSourceRead(
            **{**read.__dict__,
               "segment_entries": (
                   (10, 100, 1, 0.5, "fake?", False),
                   (20, 200, 1, 0.9, "echt", False),
               )})
        evidence = main_window._SealedOrderEvidence(
            main_window._ORDER_SOURCE_EVIDENCE_TOKEN,
            "BD", "X:\\", "bdmv3:" + ("a" * 64),
            "bdmv-state1:" + ("b" * 64), 1, read)
        app = self._app(titles, evidence)
        app._disc_votes_cache = evidence
        app._bdpl_order = None
        app._bdpl_gen = 0
        callbacks = []
        window = _DummyWidget()

        def danger_button(_parent, _text, command, **_kwargs):
            callbacks.append(command)
            return _DummyWidget()

        with patch.object(
                RipperApp, "_sealed_order_evidence",
                return_value=evidence), \
             patch.object(
                 main_window.ctk, "CTkToplevel",
                 return_value=window), \
             patch.object(
                 main_window.ctk, "CTkLabel",
                 side_effect=_DummyWidget), \
             patch.object(
                 main_window.ctk, "CTkScrollableFrame",
                 side_effect=_DummyWidget), \
             patch.object(
                 main_window.ctk, "CTkFrame",
                 side_effect=_DummyWidget), \
             patch.object(
                 main_window.ultra, "danger_button",
                 side_effect=danger_button), \
             patch.object(
                 main_window.ultra, "ghost_button",
                 side_effect=_DummyWidget), \
             patch.object(
                 main_window.ultra, "subtitle",
                 return_value=None), \
             patch.object(
                 main_window.ultra, "body",
                 return_value=None), \
             patch.object(main_window.messagebox, "showinfo") as info:
            RipperApp._segmap_show(app)
            self.assertEqual(1, len(callbacks))
            # Watch-Scan auf einer neuen Disc; deren MakeMKV-Titel-IDs sind
            # wieder 1/2 und würden ohne Generation-Wache getroffen.
            app._disc_gen += 1
            callbacks[0]()

        self.assertEqual([1, 2], app._title_order)
        app._populate_titles.assert_not_called()
        self.assertTrue(window.destroyed)
        info.assert_called_once()

    def test_segmap_filter_restricts_instead_of_discarding_sealed_votes(self):
        titles = _titles()
        for title, duration in zip(titles, (100, 200, 300)):
            title.duration_secs = duration
        read = _source_read(
            titles,
            votes=(("Clip", (30, 10, 20)),),
            auto_order=(30, 10, 20),
            auto_source="sealed regression")
        read = OrderSourceRead(
            **{**read.__dict__,
               "segment_entries": (
                   (10, 100, 1, 0.1, "fake?", False),
                   (20, 200, 1, 0.8, "echt", False),
                   (30, 300, 1, 0.9, "echt", True),
               )})
        evidence = main_window._SealedOrderEvidence(
            main_window._ORDER_SOURCE_EVIDENCE_TOKEN,
            "BD", "X:\\", "bdmv3:" + ("a" * 64),
            "bdmv-state1:" + ("b" * 64), 1, read)
        app = self._app(titles, evidence)
        app._disc_votes_cache = evidence
        app._bdpl_order = (30, 10, 20)
        app._bdpl_gen = 0
        callbacks = []
        window = _DummyWidget()

        def danger_button(_parent, _text, command, **_kwargs):
            callbacks.append(command)
            return _DummyWidget()

        with patch.object(
                RipperApp, "_sealed_order_evidence",
                return_value=evidence), \
             patch.object(
                 main_window.ctk, "CTkToplevel",
                 return_value=window), \
             patch.object(
                 main_window.ctk, "CTkLabel",
                 side_effect=_DummyWidget), \
             patch.object(
                 main_window.ctk, "CTkScrollableFrame",
                 side_effect=_DummyWidget), \
             patch.object(
                 main_window.ctk, "CTkFrame",
                 side_effect=_DummyWidget), \
             patch.object(
                 main_window.ultra, "danger_button",
                 side_effect=danger_button), \
             patch.object(
                 main_window.ultra, "ghost_button",
                 side_effect=_DummyWidget), \
             patch.object(
                 main_window.ultra, "subtitle",
                 return_value=None), \
             patch.object(
                 main_window.ultra, "body",
                 return_value=None), \
             patch.object(main_window.messagebox, "showinfo") as info:
            RipperApp._segmap_show(app)
            self.assertEqual(1, len(callbacks))
            callbacks[0]()

        self.assertEqual([2, 3], app._title_order)
        app._populate_titles.assert_called_once()
        self.assertEqual((20, 30), app._disc_votes_cache.read.candidate_ids)
        self.assertEqual(
            {"Clip": (30, 20)},
            dict(app._disc_votes_cache.read.votes))
        self.assertEqual((30, 20), app._disc_votes_cache.read.auto_order)
        self.assertEqual(
            "sealed regression",
            app._disc_votes_cache.read.auto_source)
        self.assertIsNone(app._bdpl_order)
        self.assertEqual(1, app._bdpl_gen)
        self.assertTrue(window.destroyed)
        info.assert_not_called()


class TestAutomaticMenuOrderIsAtomic(unittest.TestCase):
    def _app(self):
        return SimpleNamespace(
            _order_locked=False,
            _log=Mock(),
        )

    def test_without_sealed_evidence_never_reorders_or_reads_disc(self):
        titles = _titles()
        app = self._app()
        with patch.object(RipperApp, "_sealed_order_evidence",
                          return_value=None), \
             patch.object(main_window, "read_bdmv_order_source",
                          side_effect=AssertionError("must not read source")):
            result, remember = RipperApp._apply_auto_order(app, titles)

        self.assertEqual([t.tid for t in result], [1, 2, 3])
        self.assertFalse(remember)
        self.assertFalse(app._order_locked)
        app._log.assert_not_called()

    def test_full_unique_menu_permutation_is_applied_but_not_locked(self):
        titles = _titles()
        app = self._app()
        evidence = _sealed(
            titles, votes=(("MenÃ¼", (30, 10, 20)),),
            auto_order=(30, 10, 20),
            auto_source="der versiegelten MenÃ¼-Navigation")
        with patch.object(RipperApp, "_sealed_order_evidence",
                          return_value=evidence):
            result, remember = RipperApp._apply_auto_order(app, titles)

        self.assertEqual([t.tid for t in result], [3, 1, 2])
        self.assertFalse(remember)
        self.assertFalse(app._order_locked)

    def test_playlist_zero_is_kept_in_the_full_auto_permutation(self):
        titles = [_Title(1, 0), _Title(2, 10), _Title(3, 20)]
        app = self._app()
        evidence = _sealed(
            titles, votes=(("Play-All", (20, 0, 10)),),
            auto_order=(20, 0, 10),
            auto_source="playlist zero regression")
        with patch.object(
                RipperApp, "_sealed_order_evidence",
                return_value=evidence):
            result, remember = RipperApp._apply_auto_order(app, titles)

        self.assertEqual([title.tid for title in result], [3, 1, 2])
        self.assertFalse(remember)
        self.assertFalse(app._order_locked)

    def test_title_without_playlist_prevents_partial_commit(self):
        titles = _titles()
        titles[1].has_mpls = False
        app = self._app()
        gate = Mock(side_effect=AssertionError(
            "mixed candidate set must fail before evidence lookup"))
        with patch.object(RipperApp, "_sealed_order_evidence", gate):
            result, remember = RipperApp._apply_auto_order(app, titles)

        self.assertEqual([t.tid for t in result], [1, 2, 3])
        self.assertFalse(remember)
        self.assertFalse(app._order_locked)

    def test_partial_sealed_auto_order_is_rejected_atomically(self):
        titles = _titles()
        app = self._app()
        evidence = _sealed(
            titles, votes=(("MenÃ¼", (30, 10)),),
            auto_order=(30, 10), auto_source="invalid partial")
        with patch.object(RipperApp, "_sealed_order_evidence",
                          return_value=evidence):
            result, remember = RipperApp._apply_auto_order(app, titles)

        self.assertEqual([t.tid for t in result], [1, 2, 3])
        self.assertFalse(remember)
        self.assertFalse(app._order_locked)
        app._log.assert_not_called()

    def test_conflicting_menu_read_without_auto_order_does_not_commit(self):
        titles = _titles()
        app = self._app()
        evidence = _sealed(titles)
        with patch.object(RipperApp, "_sealed_order_evidence",
                          return_value=evidence):
            result, remember = RipperApp._apply_auto_order(app, titles)

        self.assertEqual([t.tid for t in result], [1, 2, 3])
        self.assertFalse(remember)
        self.assertFalse(app._order_locked)


class TestOtherStoredOrWeakOrdersStayFull(unittest.TestCase):
    def _remember_app(self):
        titles = _titles()[:2]
        return SimpleNamespace(
            _title_order=[title.tid for title in titles],
            _titles={title.tid: title for title in titles},
            _disc_order_signature=lambda _titles: "sig",
            _txt_name=SimpleNamespace(get=lambda: "Serie"),
            _mode=SimpleNamespace(get=lambda: "Serie"),
            _disc_name="SERIE_D1",
            _disc_human_confirmed=False,
            _log=Mock(),
            _last_methods=None,
        )

    def test_remember_order_requires_exact_readback(self):
        app = self._remember_app()
        with patch("ripper_py.core.config.load_disc_orders_state",
                   side_effect=[(False, True, {}), (True, True, {})]), \
             patch("ripper_py.core.config.save_disc_orders") as save, \
             patch("ripper_py.core.config.record_seen_disc") as seen:
            result = RipperApp._remember_disc_order(app, human=True)
        self.assertFalse(result)
        save.assert_called_once()
        seen.assert_not_called()
        self.assertFalse(app._disc_human_confirmed)

    def test_remember_order_succeeds_after_exact_readback(self):
        app = self._remember_app()
        expected = [10, 20]
        with patch("ripper_py.core.config.load_disc_orders_state",
                   side_effect=[(False, True, {}),
                                (True, True, {"sig": expected})]), \
             patch("ripper_py.core.config.save_disc_orders") as save, \
             patch("ripper_py.core.config.record_seen_disc",
                   return_value={"human_confirmed": True}) as seen:
            result = RipperApp._remember_disc_order(app, human=True)
        self.assertTrue(result)
        save.assert_called_once_with({"sig": expected})
        seen.assert_called_once()
        self.assertTrue(app._disc_human_confirmed)

    def test_corrupt_order_store_is_never_overwritten(self):
        app = self._remember_app()
        with patch("ripper_py.core.config.load_disc_orders_state",
                   return_value=(True, False, {})), \
             patch("ripper_py.core.config.save_disc_orders") as save:
            self.assertFalse(RipperApp._remember_disc_order(app, human=True))
        save.assert_not_called()

    def test_late_log_failure_cannot_undo_confirmed_commit(self):
        app = self._remember_app()
        app._log = Mock(side_effect=RuntimeError("Tk closed"))
        expected = [10, 20]
        with patch("ripper_py.core.config.load_disc_orders_state",
                   side_effect=[(False, True, {}),
                                (True, True, {"sig": expected})]), \
             patch("ripper_py.core.config.save_disc_orders"), \
             patch("ripper_py.core.config.record_seen_disc"):
            self.assertTrue(RipperApp._remember_disc_order(app, human=True))

    def test_partial_saved_order_never_locks_or_appends(self):
        titles = _titles()
        app = SimpleNamespace(
            _disc_human_confirmed=True,
            _order_locked=False,
            _disc_order_signature=lambda _titles: "sig",
            _note_disc_already_seen=Mock(),
            _log=Mock(),
        )
        with patch("ripper_py.core.config.load_disc_orders",
                   return_value={"sig": [30, 10]}):
            result, applied = RipperApp._apply_saved_order(app, titles)

        self.assertEqual([t.tid for t in result], [1, 2, 3])
        self.assertFalse(applied)
        self.assertFalse(app._order_locked)
        app._note_disc_already_seen.assert_not_called()

    def test_partial_clip_order_does_not_append_missing_episode(self):
        titles = _titles()
        app = SimpleNamespace(_log=Mock())
        evidence = _sealed(
            titles, votes=(("Clip", (30, 10)),))
        with patch.object(RipperApp, "_sealed_order_evidence",
                          return_value=evidence):
            result = RipperApp._apply_clip_order(app, titles)

        self.assertEqual([t.tid for t in result], [1, 2, 3])
        app._log.assert_not_called()

    def test_clip_order_without_evidence_never_reorders_or_reads_disc(self):
        titles = _titles()
        app = SimpleNamespace(_log=Mock())
        with patch.object(RipperApp, "_sealed_order_evidence",
                          return_value=None), \
             patch.object(main_window, "read_bdmv_order_source",
                          side_effect=AssertionError("must not read source")):
            result = RipperApp._apply_clip_order(app, titles)

        self.assertEqual([t.tid for t in result], [1, 2, 3])
        app._log.assert_not_called()

    def test_disc_signature_binds_release_structure_and_ignores_order(self):
        a, b = _Title(1, 10), _Title(2, 20)
        for title, duration, segment in ((a, 1200, "101"),
                                         (b, 1300, "102")):
            title.duration_secs = duration
            title.chapters = 6
            title.size_bytes = duration * 1000
            title.seg_map = segment
        app = SimpleNamespace(_disc_name="Serie Disc 1")
        with patch.object(
                RipperApp, "_fresh_order_menu_fingerprint",
                return_value="bdmv2:menu"):
            sig = RipperApp._disc_order_signature(app, [a, b])
            self.assertTrue(sig.startswith("v3|"))
            self.assertEqual(sig, RipperApp._disc_order_signature(app, [b, a]))
            b.duration_secs += 1
            self.assertNotEqual(
                sig, RipperApp._disc_order_signature(app, [a, b]))

    def test_disc_signature_rejects_unknown_default_metadata(self):
        a, b = _Title(1, 10), _Title(2, 20)
        app = SimpleNamespace(_disc_name="")
        with patch.object(
                RipperApp, "_fresh_order_menu_fingerprint",
                return_value="bdmv2:menu"):
            self.assertEqual(
                RipperApp._disc_order_signature(app, [a, b]), "")
            app._disc_name = "Serie Disc"
            self.assertEqual(
                RipperApp._disc_order_signature(app, [a, b]), "")

    def test_disc_signature_can_use_bound_content_hash_without_label(self):
        a, b = _Title(1, 10), _Title(2, 20)
        for title, duration in ((a, 1200), (b, 1300)):
            title.duration_secs = duration
            title.size_bytes = duration * 1000
        app = SimpleNamespace(
            _disc_name="", _disc_content_hash="A1B2C3", _disc_letter="")
        with patch.object(
                RipperApp, "_fresh_order_menu_fingerprint",
                return_value="bdmv2:menu"):
            self.assertTrue(
                RipperApp._disc_order_signature(app, [a, b]).startswith("v3|"))

    def test_scoped_fresh_proof_skips_duplicate_main_thread_hash(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "disc"
            (root / "BDMV").mkdir(parents=True)
            (root / "BDMV" / "index.bdmv").write_bytes(b"INDX")
            titles = [_Title(1, 10), _Title(2, 20)]
            fingerprint = "bdmv3:" + ("a" * 64)
            app = SimpleNamespace(
                _disc_root=str(root),
                _disc_letter="",
                _expected_order_source_fingerprint=(
                    fingerprint, str(root), (10, 20)),
            )
            with patch.object(
                    RipperApp, "_active_bdmv_root",
                    return_value=str(root.resolve())), \
                 patch.object(
                    main_window, "bdmv_source_fingerprint",
                    side_effect=AssertionError("must not hash")):
                self.assertEqual(
                    fingerprint,
                    RipperApp._fresh_order_menu_fingerprint(app, titles))

    def test_malformed_scoped_fresh_proof_fails_closed_without_hash(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "disc"
            (root / "BDMV").mkdir(parents=True)
            (root / "BDMV" / "index.bdmv").write_bytes(b"INDX")
            app = SimpleNamespace(
                _disc_root=str(root),
                _disc_letter="",
                _expected_order_source_fingerprint=("bad", str(root), (10, 20)),
            )
            with patch.object(
                    RipperApp, "_active_bdmv_root",
                    return_value=str(root.resolve())), \
                 patch.object(
                    main_window, "bdmv_source_fingerprint",
                    side_effect=AssertionError("must not hash")):
                self.assertEqual(
                    "", RipperApp._fresh_order_menu_fingerprint(
                        app, [_Title(1, 10), _Title(2, 20)]))


class TestStaticBdJSignalsAreDiagnosticOnly(unittest.TestCase):
    def _app(self):
        titles = _titles()
        return SimpleNamespace(
            _mode=SimpleNamespace(get=lambda: "Serie"),
            _title_order=[t.tid for t in titles],
            _titles={t.tid: t for t in titles},
            _cfg={"SegmentOrder": "0"}, _bdpl_order=None,
            _discdb_order=None, _disc_name="",
            _txt_name=SimpleNamespace(get=lambda: ""),
            _staffel=SimpleNamespace(get=lambda: "1"),
            _ep_runtimes={}, _ep_value=lambda: 1, _log=Mock())

    def _methods(self, evidence, *, bdpl=None):
        app = self._app()
        app._bdpl_order = bdpl
        with patch.object(
                RipperApp, "_sealed_order_evidence",
                return_value=evidence), \
             patch("ripper_py.core.order_vote.load_series_patterns",
                   return_value={}), \
             patch("ripper_py.core.order_vote.runtime_method",
                   return_value=None), \
             patch.object(main_window, "read_bdmv_order_source",
                          side_effect=AssertionError("must not read source")):
            return RipperApp._compute_order_methods(app)

    def test_bdjo_registration_order_cannot_vote_alone(self):
        titles = _titles()
        read = _source_read(titles)
        read = OrderSourceRead(
            **{**read.__dict__,
               "bdjo_entries": (("00000", (30, 10, 20)),)})
        evidence = main_window._SealedOrderEvidence(
            main_window._ORDER_SOURCE_EVIDENCE_TOKEN,
            "BD", "X:\\", "bdmv3:" + ("a" * 64),
            "bdmv-state1:" + ("b" * 64), 1, read)
        methods = self._methods(evidence)
        self.assertNotIn("Men\u00fc", methods)
        self.assertNotIn("Java", methods)

    def test_bdjo_may_only_corroborate_real_static_navigation(self):
        titles = _titles()
        evidence = _sealed(
            titles, votes=(("Men\u00fc", (30, 10, 20)),))
        methods = self._methods(evidence)
        self.assertEqual(methods.get("Men\u00fc"), (30, 10, 20))
        self.assertNotIn("Java", methods)

    def test_without_evidence_no_disc_local_vote_is_emitted(self):
        self.assertEqual({}, self._methods(None))

    def test_partial_and_duplicate_sealed_votes_are_rejected(self):
        titles = _titles()
        evidence = _sealed(
            titles, votes=(
                ("Clip", (30, 10)),
                ("Men\u00fc", (30, 10, 10)),
            ))
        self.assertEqual({}, self._methods(evidence))

    def test_bdpl_subset_and_extra_are_not_consensus_votes(self):
        for value in ([30, 10], [30, 10, 20, 999]):
            with self.subTest(value=value):
                self.assertNotIn(
                    "bdpl", self._methods(None, bdpl=value))


class TestManualPlayAllOrderIsAtomic(unittest.TestCase):
    def test_partial_result_never_mutates_or_persists(self):
        titles = _titles()
        app = SimpleNamespace(
            _disc_letter="X",
            _title_order=[1, 2, 3],
            _titles={t.tid: t for t in titles},
            _order_locked=False,
            _populate_titles=Mock(),
            _select_title=Mock(),
            _update_ep_title=Mock(),
            _update_preview=Mock(),
            _log=Mock(),
            _remember_disc_order=Mock(),
            _order_consensus_check=Mock(),
        )
        evidence = _sealed(
            titles, votes=(("Play-All", (30, 10)),))
        with patch.object(RipperApp, "_sealed_order_evidence",
                          return_value=evidence), \
             patch.object(main_window.messagebox, "showinfo"):
            RipperApp._playall_order(app)

        self.assertEqual(app._title_order, [1, 2, 3])
        self.assertFalse(app._order_locked)
        app._populate_titles.assert_not_called()
        app._remember_disc_order.assert_not_called()
        app._order_consensus_check.assert_not_called()


class TestBdplFullPermutationOnly(unittest.TestCase):
    def _app(self):
        titles = _titles()
        return SimpleNamespace(
            _title_order=[1, 2, 3],
            _titles={title.tid: title for title in titles},
            _bdpl_gen=3,
            _bdpl_running=True,
            _bdpl_order=None,
            _order_locked=False,
            _disc_gen=7,
            _disc_source_fingerprint="bdmv3:" + ("a" * 64),
            _mode=SimpleNamespace(get=lambda: "Serie"),
            _log=Mock(),
            _populate_titles=Mock(),
            _select_title=Mock(),
            _update_ep_title=Mock(),
            _update_preview=Mock(),
            _order_consensus_check=Mock(),
        )

    def _proof(self, app):
        values = [app._titles[tid] for tid in app._title_order]
        return (
            "X:\\",
            app._disc_source_fingerprint,
            app._disc_gen,
            order_candidate_key(values),
            tuple(title.mpls_nr for title in values),
        )

    def test_subset_extra_duplicate_and_non_int_are_rejected(self):
        invalid = (
            [30, 10],
            [30, 10, 20, 999],
            [30, 10, 10],
            [30, 10, "20"],
        )
        for order in invalid:
            with self.subTest(order=order):
                app = self._app()
                with patch.object(
                        RipperApp, "_active_bdmv_root",
                        return_value="X:\\"):
                    RipperApp._apply_bdpl_result(
                        app, order, "", gen=3,
                        source_proof=self._proof(app))
                self.assertEqual([1, 2, 3], app._title_order)
                self.assertIsNone(app._bdpl_order)
                app._populate_titles.assert_not_called()
                app._order_consensus_check.assert_not_called()
                self.assertTrue(any(
                    "Vollpermutation" in str(call.args[0])
                    for call in app._log.call_args_list))

    def test_exact_permutation_is_applied(self):
        app = self._app()
        with patch.object(
                RipperApp, "_active_bdmv_root",
                return_value="X:\\"):
            RipperApp._apply_bdpl_result(
                app, [30, 10, 20], "", gen=3,
                source_proof=self._proof(app))
        self.assertEqual([3, 1, 2], app._title_order)
        self.assertEqual([30, 10, 20], app._bdpl_order)
        app._populate_titles.assert_called_once()
        app._order_consensus_check.assert_called_once()


class TestHomogeneousOrderIdSpace(unittest.TestCase):
    @staticmethod
    def _apply_app(titles):
        return SimpleNamespace(
            _title_order=[title.tid for title in titles],
            _titles={title.tid: title for title in titles},
            _populate_titles=Mock(),
            _select_title=Mock(),
            _update_ep_title=Mock(),
            _update_preview=Mock(),
        )

    def test_mixed_candidates_emit_no_consensus_methods(self):
        titles = _titles()
        titles[1].has_mpls = False
        app = SimpleNamespace(
            _mode=SimpleNamespace(get=lambda: "Serie"),
            _title_order=[title.tid for title in titles],
            _titles={title.tid: title for title in titles},
        )
        with patch.object(
                RipperApp, "_compute_order_methods_dvd",
                side_effect=AssertionError("mixed set is not DVD")), \
             patch.object(
                 RipperApp, "_sealed_order_evidence",
                 side_effect=AssertionError("mixed set has no evidence")):
            self.assertEqual({}, RipperApp._compute_order_methods(app))

    def test_mixed_candidates_are_rejected_by_both_apply_paths(self):
        titles = _titles()
        titles[1].has_mpls = False
        for method in (
                RipperApp._apply_mpls_order,
                RipperApp._apply_vote_order):
            with self.subTest(method=method.__name__):
                app = self._apply_app(titles)
                self.assertFalse(method(app, (30, 10, 20)))
                self.assertEqual([1, 2, 3], app._title_order)
                app._populate_titles.assert_not_called()

    def test_apply_paths_require_an_exact_full_permutation(self):
        bd_titles = _titles()
        dvd_titles = _titles()
        for title in dvd_titles:
            title.has_mpls = False
        invalid_bd = ((30, 10), (30, 10, 20, 999), (30, 10, 10))
        invalid_dvd = ((3, 1), (3, 1, 2, 999), (3, 1, 1))
        for order in invalid_bd:
            with self.subTest(kind="BD", order=order):
                app = self._apply_app(bd_titles)
                self.assertFalse(RipperApp._apply_mpls_order(app, order))
                self.assertEqual([1, 2, 3], app._title_order)
        for order in invalid_dvd:
            with self.subTest(kind="DVD", order=order):
                app = self._apply_app(dvd_titles)
                self.assertFalse(RipperApp._apply_vote_order(app, order))
                self.assertEqual([1, 2, 3], app._title_order)

    def test_mixed_candidates_are_never_persisted(self):
        titles = _titles()[:2]
        titles[1].has_mpls = False
        app = SimpleNamespace(
            _title_order=[1, 2],
            _titles={title.tid: title for title in titles},
            _disc_order_signature=Mock(
                side_effect=AssertionError("mixed set has no signature")),
        )
        with patch("ripper_py.core.config.save_disc_orders") as save:
            self.assertFalse(
                RipperApp._remember_disc_order(app, human=True))
        save.assert_not_called()
        app._disc_order_signature.assert_not_called()


class TestAniListFinalCandidateConsensus(unittest.TestCase):
    @staticmethod
    def _app(*, locked=False):
        titles = _titles()
        return SimpleNamespace(
            _title_order=[3, 2, 1],
            _titles={title.tid: title for title in titles},
            _mode=SimpleNamespace(get=lambda: "Anime"),
            _order_locked=locked,
            _disc_human_confirmed=False,
            _txt_name=Mock(),
            _txt_year=Mock(),
            _lbl_tmdb_status=Mock(),
            _log=Mock(),
            _sort_out_extras_by_metadata=Mock(),
            _sort_out_extras_by_cluster=Mock(),
            _sort_out_extras_by_chapters=Mock(),
            _check_episode_count=Mock(),
            _update_preview=Mock(),
            _start_discdb_async=Mock(),
            _start_anime_detail_enrich=Mock(),
            _render_meta_details=Mock(),
            after=Mock(),
        )

    @staticmethod
    def _entry():
        return {
            "title_english": "Regression Anime",
            "year": 2024,
            "episodes": 3,
            "duration": 24,
        }

    def test_anilist_consensus_runs_after_all_final_filters(self):
        app = self._app()
        events = []

        def _metadata():
            events.append("metadata")
            app._title_order = [3, 1]

        app._sort_out_extras_by_metadata.side_effect = _metadata
        app._sort_out_extras_by_cluster.side_effect = (
            lambda: events.append("cluster"))
        app._sort_out_extras_by_chapters.side_effect = (
            lambda: events.append("chapters"))
        app._check_episode_count.side_effect = (
            lambda: events.append("count"))
        app._order_consensus_check = Mock(
            side_effect=lambda: events.append(
                ("consensus", tuple(app._title_order))))

        RipperApp._apply_anilist_meta(app, self._entry())

        self.assertEqual(
            ["metadata", "cluster", "chapters", "count",
             ("consensus", (3, 1))],
            events)
        app._order_consensus_check.assert_called_once_with()

    def test_late_metadata_filter_preserves_locked_relative_order(self):
        titles = _titles()
        titles[0].duration_secs = 1450
        titles[1].duration_secs = 120
        titles[2].duration_secs = 1440
        app = SimpleNamespace(
            _mode=SimpleNamespace(get=lambda: "Anime"),
            _order_locked=True,
            _title_order=[3, 2, 1],
            _titles={title.tid: title for title in titles},
            _extras_order=[],
            _metadata_ref_runtime=lambda: 1440,
            _populate_titles=Mock(),
            _select_title=Mock(),
            _update_ep_title=Mock(),
            _update_preview=Mock(),
            _log=Mock(),
        )

        with patch.object(
                RipperApp, "_restrict_cached_order_evidence") as restrict:
            RipperApp._sort_out_extras_by_metadata(app)

        self.assertEqual([3, 1], app._title_order)
        kept = restrict.call_args.args[1]
        self.assertEqual([3, 1], [title.tid for title in kept])
        self.assertTrue(app._order_locked)

    def test_locked_order_is_not_reordered_by_late_anilist_consensus(self):
        app = self._app(locked=True)
        app._sort_out_extras_by_metadata.side_effect = (
            lambda: setattr(app, "_title_order", [3, 1]))
        app._compute_order_methods = Mock(return_value={
            "Play-All": (10, 30),
            "Men\u00fc": (10, 30),
            "Marken": (10, 30),
        })
        app._apply_vote_order = Mock(return_value=True)
        app._remember_disc_order = Mock()
        app._order_consensus_check = (
            lambda: RipperApp._order_consensus_check(app))
        result = {
            "confidence": "bestaetigt",
            "matches_current": False,
            "best_order": (10, 30),
            "agree": ("Play-All", "Men\u00fc", "Marken"),
            "weight_share": 1.0,
            "n_families": 3,
        }

        with patch("ripper_py.core.order_vote.load_feedback",
                   return_value={}), \
             patch("ripper_py.core.order_vote.adaptive_weights",
                   return_value={}), \
             patch("ripper_py.core.order_vote.decide_order",
                   return_value=result):
            RipperApp._apply_anilist_meta(app, self._entry())

        self.assertEqual([3, 1], app._title_order)
        app._apply_vote_order.assert_not_called()
        app._remember_disc_order.assert_not_called()
        self.assertTrue(app._order_locked)


if __name__ == "__main__":
    unittest.main(verbosity=2)
