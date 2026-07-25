"""Read disc-local ordering evidence without owning source validation.

Callers must place these readers inside a full before/after source-fingerprint
barrier.  The helpers themselves are pure from the GUI's point of view, never
raise, and return only complete permutations.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path

from .bdmv_nav import (analyze_segments, detect_menu_type,
                       episode_order_from_playall,
                       order_by_body_clip, order_by_clips,
                       playlist_chapter_times, playlist_item_durations,
                       read_bdjo_playlists, read_index_title_order,
                       read_playlist_order)
from .parser import (dedupe_titles, filter_anime_episodes,
                     filter_series_episodes, sort_titles)
from .utils import read_bdmt_title


@dataclass(frozen=True)
class OrderSourceRead:
    """Immutable result of one untrusted disc-tree read pass."""

    media_type: str
    candidate_key: tuple[tuple, ...]
    candidate_ids: tuple[int, ...]
    votes: tuple[tuple[str, tuple[int, ...]], ...]
    auto_order: tuple[int, ...]
    auto_source: str
    menu_episode_count: int
    meta_title: str
    menu_type: str
    navigation_order: tuple[int, ...]
    bdjo_entries: tuple[tuple[str, tuple[int, ...]], ...]
    warner_first_episode: int
    segment_entries: tuple[tuple[int, int, int, float, str, bool], ...]
    playlist_items: tuple[tuple[int, tuple[float, ...]], ...]


def select_episode_candidates(titles, mode) -> tuple:
    """Mirror the GUI's deterministic initial episode filtering; never raises."""
    try:
        if not isinstance(titles, dict) or str(mode) not in {"Serie", "Anime"}:
            return ()
        values = sort_titles(titles, str(mode))
        if str(mode) == "Anime":
            values = filter_anime_episodes(values)
        else:
            values = filter_series_episodes(values)
        return tuple(dedupe_titles(values))
    except Exception:
        return ()


def candidate_key(titles) -> tuple[tuple, ...]:
    """Bind the exact MakeMKV title metadata consumed by an evidence pass."""
    try:
        rows = []
        seen_tids = set()
        for title in tuple(titles or ()):
            tid = getattr(title, "tid", None)
            if type(tid) is not int or tid < 0 or tid in seen_tids:
                return ()
            seen_tids.add(tid)
            has_mpls = bool(getattr(title, "has_mpls", False))
            playlist = getattr(title, "mpls_nr", None) if has_mpls else -1
            if type(playlist) is not int or playlist < -1 or playlist > 99_999:
                return ()
            duration = int(getattr(title, "duration_secs", 0) or 0)
            chapters = int(getattr(title, "chapters", 0) or 0)
            size = int(getattr(title, "size_bytes", 0) or 0)
            segment = str(getattr(title, "seg_map", "") or "").strip()
            if duration < 0 or chapters < 0 or size < 0:
                return ()
            rows.append((
                tid, has_mpls, playlist, duration, chapters, size, segment))
        return tuple(sorted(rows))
    except Exception:
        return ()


def _complete(order, candidates) -> tuple[int, ...] | None:
    try:
        wanted = tuple(candidates)
        if len(wanted) < 2 or len(set(wanted)) != len(wanted):
            return None
        if isinstance(order, (str, bytes, bytearray)) or not order:
            return None
        values = tuple(order)
        if (len(values) != len(wanted)
                or any(type(value) is not int for value in values)
                or len(set(values)) != len(values)
                or set(values) != set(wanted)):
            return None
        return values
    except Exception:
        return None


def _safe_int_tuple(values) -> tuple[int, ...]:
    try:
        result = tuple(values or ())
        if any(type(value) is not int or value < 0 for value in result):
            return ()
        return result
    except Exception:
        return ()


def read_bdmv_order_source(root, titles, *,
                           segment_order=True) -> OrderSourceRead | None:
    """Read all automatic BDMV-local evidence in one pass; never raises."""
    try:
        values = tuple(titles or ())
        key = candidate_key(values)
        if len(key) != len(values) or len(values) < 2:
            return None
        playlists = []
        durations = {}
        for title in values:
            if not bool(getattr(title, "has_mpls", False)):
                return None
            playlist = getattr(title, "mpls_nr", None)
            if (type(playlist) is not int
                    or not 0 <= playlist <= 99_999):
                return None
            playlists.append(playlist)
            duration = int(getattr(title, "duration_secs", 0) or 0)
            if duration > 0:
                durations[playlist] = duration
        candidates = tuple(playlists)
        if len(set(candidates)) != len(candidates):
            return None

        votes: dict[str, tuple[int, ...]] = {}
        navigation = ()
        bdjo_entries = ()
        menu_type = ""
        meta_title = ""
        menu_count = 0
        warner_first = 0
        segment_entries = ()
        playlist_items = ()

        try:
            menu_type = str(detect_menu_type(root) or "")
        except Exception:
            menu_type = ""
        try:
            meta_title = str(read_bdmt_title(root) or "").strip()
        except Exception:
            meta_title = ""
        try:
            from .menu_static import bdj_episode_count
            value = bdj_episode_count(root)
            menu_count = (
                int(value) if type(value) is int and 2 <= value <= 60 else 0)
        except Exception:
            menu_count = 0

        try:
            play_all = _complete(
                episode_order_from_playall(root, list(candidates)),
                candidates)
            if play_all:
                votes["Play-All"] = play_all
        except Exception:
            pass

        try:
            from .bdmv_nav import bdj_menu_order as _bdj_menu_order
            orders = set()
            sources = set()
            readers = (
                ("index", lambda: read_index_title_order(root)),
                ("bdjo", lambda: _bdj_menu_order(root, list(candidates))),
                ("movieobject", lambda: read_playlist_order(root)),
            )
            for source, reader in readers:
                try:
                    raw = reader()
                    if source == "movieobject":
                        navigation = _safe_int_tuple(raw)
                    value = _complete(raw, candidates)
                    if value:
                        orders.add(value)
                        sources.add(source)
                except Exception:
                    continue
            if len(orders) == 1 and sources != {"bdjo"}:
                votes["Menü"] = next(iter(orders))
        except Exception:
            pass

        try:
            from .bdj_scan import mpls_mtime_order
            value = _complete(
                mpls_mtime_order(root, list(candidates)), candidates)
            if value:
                votes["Datei-Zeit"] = value
        except Exception:
            pass
        try:
            value = _complete(
                order_by_body_clip(root, list(candidates))
                or order_by_clips(root, list(candidates)),
                candidates)
            if value:
                votes["Clip"] = value
        except Exception:
            pass

        try:
            from . import mpls as MP
            from . import segments as SG
            from .order_vote import playall_duration_order
            info = MP.analyze_disc(Path(root)) or {}
            playlists_info = info.get("playlists") or []
            analysis = None
            if playlists_info and bool(segment_order):
                analysis = SG.analyze(
                    playlists_info, expected_count=len(candidates))
                if (analysis.get("method") == "play_all"
                        and analysis.get("confidence") == "hoch"):
                    numbers = []
                    for stem in analysis.get("order") or []:
                        digits = "".join(
                            char for char in str(stem) if char.isdigit())
                        if digits:
                            numbers.append(int(digits))
                    value = _complete(numbers, candidates)
                    if value:
                        votes["Segment"] = value
            play_all_id = (
                (analysis or {}).get("play_all") or info.get("play_all"))
            if play_all_id:
                digits = "".join(
                    char for char in str(play_all_id) if char.isdigit())
                item_durations = (
                    playlist_item_durations(root, int(digits))
                    if digits else None)
                if item_durations:
                    value = _complete(
                        playall_duration_order(item_durations, durations),
                        candidates)
                    if value:
                        votes["Kapitel"] = value
                if digits:
                    marks = playlist_chapter_times(root, int(digits))
                    if marks and len(marks) >= 3:
                        episode_marks = {}
                        for playlist in candidates:
                            times = playlist_chapter_times(root, playlist)
                            if times and len(times) >= 2:
                                episode_marks[playlist] = times
                        from .order_vote import chapter_fingerprint_order
                        value = _complete(
                            chapter_fingerprint_order(
                                marks, episode_marks),
                            candidates)
                        if value:
                            votes["Marken"] = value
        except Exception:
            pass

        try:
            from .menu_static import analyze_menu_static
            static = analyze_menu_static(root) or {}
            if (static.get("geprueft")
                    and static.get("quelle") == "warner_prop"):
                entries = sorted(
                    static.get("episoden") or [],
                    key=lambda item: item["episode"])
                value = _complete(
                    tuple(item["mpls"] for item in entries), candidates)
                if value:
                    votes["Warner-Menü"] = value
                    episode_numbers = [
                        item["episode"] for item in entries
                        if type(item.get("episode")) is int]
                    if episode_numbers:
                        warner_first = int(episode_numbers[0])
        except Exception:
            pass

        try:
            raw_entries = read_bdjo_playlists(root) or []
            normalized = []
            for entry in raw_entries:
                name = str(entry.get("bdjo", "") or "")
                refs = _safe_int_tuple(entry.get("playlists"))
                if name and refs:
                    normalized.append((name, refs))
            bdjo_entries = tuple(normalized)
        except Exception:
            bdjo_entries = ()

        try:
            normalized_segments = []
            for entry in tuple(analyze_segments(root) or ()):
                playlist = entry.get("playlist")
                duration = entry.get("duration", 0)
                clips = entry.get("n_clips", 0)
                score = entry.get("seq_score", 0.0)
                verdict = str(entry.get("verdict", "") or "")
                if (type(playlist) is not int or playlist < 0
                        or type(duration) not in {int, float}
                        or type(clips) is not int or clips < 0
                        or type(score) not in {int, float}
                        or not math.isfinite(float(duration))
                        or not math.isfinite(float(score))
                        or not verdict):
                    continue
                normalized_segments.append((
                    playlist, max(0, int(duration)), clips,
                    max(0.0, min(1.0, float(score))),
                    verdict[:40], bool(entry.get("best"))))
            segment_entries = tuple(normalized_segments)
        except Exception:
            segment_entries = ()

        try:
            normalized_items = []
            for playlist in candidates:
                raw_items = playlist_item_durations(root, playlist)
                items = tuple(float(value) for value in (raw_items or ()))
                if (items and len(items) <= 1000
                        and all(math.isfinite(value) and value > 0.0
                                for value in items)):
                    normalized_items.append((playlist, items))
            playlist_items = tuple(normalized_items)
        except Exception:
            playlist_items = ()

        auto_order = ()
        auto_source = ""
        for vote_name, label in (
                ("Play-All", "der Play-All-Playlist der Disc"),
                ("Menü", "der HDMV-Menü-Navigation"),
                ("Clip", "der Clip-/Segment-Struktur")):
            if vote_name in votes:
                auto_order = votes[vote_name]
                auto_source = label
                break

        return OrderSourceRead(
            media_type="BD",
            candidate_key=key,
            candidate_ids=tuple(sorted(candidates)),
            votes=tuple(sorted(votes.items())),
            auto_order=auto_order,
            auto_source=auto_source,
            menu_episode_count=menu_count,
            meta_title=meta_title,
            menu_type=menu_type,
            navigation_order=navigation,
            bdjo_entries=bdjo_entries,
            warner_first_episode=warner_first,
            segment_entries=segment_entries,
            playlist_items=playlist_items,
        )
    except Exception:
        return None


def read_dvd_order_source(root, titles) -> OrderSourceRead | None:
    """Read DVD IFO ordering evidence for one exact title set; never raises."""
    try:
        values = tuple(titles or ())
        key = candidate_key(values)
        if len(key) != len(values) or len(values) < 2:
            return None
        tids = []
        mkv = {}
        for title in values:
            if bool(getattr(title, "has_mpls", False)):
                return None
            tid = getattr(title, "tid", None)
            if type(tid) is not int or tid < 0:
                return None
            tids.append(tid)
            mkv[tid] = (
                int(getattr(title, "duration_secs", 0) or 0),
                int(getattr(title, "chapters", 0) or 0),
            )
        candidates = tuple(tids)
        if len(set(candidates)) != len(candidates):
            return None
        votes = {}
        try:
            from .ifo import dvd_votes
            for name, order in (dvd_votes(root, mkv) or {}).items():
                value = _complete(order, candidates)
                if value:
                    votes[str(name)] = value
        except Exception:
            pass
        return OrderSourceRead(
            media_type="DVD",
            candidate_key=key,
            candidate_ids=tuple(sorted(candidates)),
            votes=tuple(sorted(votes.items())),
            auto_order=(),
            auto_source="",
            menu_episode_count=0,
            meta_title="",
            menu_type="",
            navigation_order=(),
            bdjo_entries=(),
            warner_first_episode=0,
            segment_entries=(),
            playlist_items=(),
        )
    except Exception:
        return None


__all__ = [
    "OrderSourceRead",
    "candidate_key",
    "read_bdmv_order_source",
    "read_dvd_order_source",
    "select_episode_candidates",
]
