"""Fail-closed model for a guided Blu-ray menu trace.

The module deliberately does *not* try to understand arbitrary ``.mpls``
file-open messages.  Evidence is accepted only from native JSON/JSONL
``BD_EVENT_PLAYLIST`` events or from libbluray selection/navigation lines.

Typical use::

    trace = VirtualMenuTrace.create(signature, [62, 51, 53])
    checkpoint = trace.checkpoint(current_log)
    # The user starts episode 1 in the real disc menu.
    trace.record(1, updated_log, checkpoint)
    ...
    order = trace.finalize()       # (62, 51, 53), or None

All public entry points are defensive and return an empty/default result on
bad input.  No partial mapping is committed after an ambiguous capture.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


# Bounds are intentionally exported so callers can size/rotate their helper
# logs without relying on private implementation details.
MAX_EVIDENCE_BYTES = 16 * 1024 * 1024
MAX_EVIDENCE_LINES = 100_000
MAX_NATIVE_EVENTS = 8_192
MAX_CANDIDATES = 256
MAX_PLAYLIST_ID = 99_999
MAX_SIGNATURE_BYTES = 512
MAX_DIAGNOSTICS = 256

_NATIVE_PLAYLIST_EVENTS = frozenset(("BD_EVENT_PLAYLIST", "PLAYLIST"))
_NAV_MAIN_TITLE_RE = re.compile(
    r"(?:^|[/\\])navigation\.c:\d+:[^\r\n]*?"
    r"\bmain\s+title\s*\(\s*(\d{1,5})\.mpls\b",
    re.IGNORECASE,
)
_BLURAY_SELECTED_TITLE_RE = re.compile(
    r"(?:^|[/\\])bluray\.c:\d+:[^\r\n]*?"
    r"\btitle\s+(\d{1,5})\.mpls\s+selected\b",
    re.IGNORECASE,
)
_PYTHON_NAME_RE = re.compile(
    r"python(?:w)?(?:3(?:\.\d+)?)?(?:\.exe)?\Z", re.IGNORECASE)


@dataclass(frozen=True)
class TraceDiagnostic:
    """One bounded, machine-readable audit entry."""

    code: str
    message: str
    episode: int | None = None
    playlist: int | None = None

    def as_dict(self) -> dict:
        """Return a JSON-friendly copy.  The stored fields are primitives."""
        try:
            return {
                "code": self.code,
                "message": self.message,
                "episode": self.episode,
                "playlist": self.playlist,
            }
        except Exception:
            return {"code": "diagnostic_error", "message": "unavailable"}


@dataclass(frozen=True)
class EvidenceResult:
    """Strict parser result; ``valid=False`` must never be used as evidence."""

    valid: bool = False
    playlists: tuple[int, ...] = ()
    native_events: int = 0
    vlc_events: int = 0
    diagnostics: tuple[TraceDiagnostic, ...] = ()

    @property
    def distinct_playlists(self) -> tuple[int, ...]:
        """Playlist IDs in first-seen order, without duplicates."""
        try:
            return tuple(dict.fromkeys(self.playlists))
        except Exception:
            return ()


@dataclass(frozen=True)
class ContextValidation:
    """Normalized trace context, including failure diagnostics."""

    valid: bool = False
    disc_signature: str = ""
    candidate_ids: tuple[int, ...] = ()
    expected_episode_labels: tuple[int, ...] = ()
    diagnostics: tuple[TraceDiagnostic, ...] = ()


@dataclass(frozen=True)
class MenuCheckpoint:
    """Opaque token binding a capture to one session and one log prefix."""

    session_id: str
    ordinal: int
    prefix_size: int
    prefix_sha256: str


def _diag(code: str, message: str, *, episode=None, playlist=None):
    try:
        return TraceDiagnostic(str(code), str(message), episode, playlist)
    except Exception:
        return TraceDiagnostic("diagnostic_error", "unavailable")


def _bounded_tuple(value, limit: int) -> tuple | None:
    """Materialize an iterable without allowing an unbounded generator."""
    try:
        if isinstance(value, (str, bytes, bytearray, dict)):
            return None
        iterator = iter(value)
        out = []
        for _ in range(limit + 1):
            try:
                item = next(iterator)
            except StopIteration:
                return tuple(out)
            out.append(item)
        return None
    except Exception:
        return None


def _strict_playlist_id(value) -> int | None:
    try:
        if type(value) is not int:
            return None
        # 00000.mpls ist laut Blu-ray-Dateinamensraum eine reale Playlist.
        # `has_mpls` im MakeMKV-Modell unterscheidet sie von "unbekannt".
        if not 0 <= value <= MAX_PLAYLIST_ID:
            return None
        return value
    except Exception:
        return None


def _strict_episode_label(value) -> int | None:
    try:
        if type(value) is not int or value <= 0 or value > MAX_CANDIDATES:
            return None
        return value
    except Exception:
        return None


def _strict_signature(value) -> str | None:
    try:
        if type(value) is not str or not value or value != value.strip():
            return None
        raw = value.encode("utf-8", errors="strict")
        if not raw or len(raw) > MAX_SIGNATURE_BYTES:
            return None
        if any(ord(char) < 0x20 or ord(char) == 0x7F for char in value):
            return None
        return value
    except Exception:
        return None


def validate_trace_context(
        disc_signature,
        candidate_ids,
        expected_episode_labels=None) -> ContextValidation:
    """Validate and normalize a complete guided-trace context.

    Candidate IDs are exact MPLS numbers in the range 00000..99999.  The
    episode labels must
    be exactly ``1..N`` and ``N`` must equal the number of candidates.
    Invalid members are never silently dropped.
    """
    diagnostics = []
    try:
        signature = _strict_signature(disc_signature)
        if signature is None:
            diagnostics.append(_diag(
                "invalid_disc_signature",
                "Disc signature must be a non-empty bounded string."))

        raw_candidates = _bounded_tuple(candidate_ids, MAX_CANDIDATES)
        candidates = ()
        if raw_candidates is None:
            diagnostics.append(_diag(
                "invalid_candidates", "Candidate list is invalid or too large."))
        else:
            normalized = tuple(_strict_playlist_id(v) for v in raw_candidates)
            if any(v is None for v in normalized):
                diagnostics.append(_diag(
                    "invalid_candidate_id",
                    "Every candidate must be an integer playlist ID."))
            elif len(normalized) < 2:
                diagnostics.append(_diag(
                    "too_few_candidates", "At least two candidates are required."))
            elif len(set(normalized)) != len(normalized):
                diagnostics.append(_diag(
                    "duplicate_candidates", "Candidate IDs must be unique."))
            else:
                candidates = normalized

        if expected_episode_labels is None:
            labels = tuple(range(1, len(candidates) + 1)) if candidates else ()
        else:
            raw_labels = _bounded_tuple(
                expected_episode_labels, MAX_CANDIDATES)
            labels = () if raw_labels is None else raw_labels
            if raw_labels is None:
                diagnostics.append(_diag(
                    "invalid_episode_labels",
                    "Episode labels are invalid or too large."))

        if candidates:
            expected = tuple(range(1, len(candidates) + 1))
            if (any(_strict_episode_label(v) is None for v in labels)
                    or tuple(labels) != expected):
                diagnostics.append(_diag(
                    "noncontiguous_episode_labels",
                    "Episode labels must be exactly contiguous 1..N."))
                labels = ()

        valid = signature is not None and bool(candidates) and bool(labels) \
            and not diagnostics
        return ContextValidation(
            valid=valid,
            disc_signature=signature or "",
            candidate_ids=candidates if valid else (),
            expected_episode_labels=tuple(labels) if valid else (),
            diagnostics=tuple(diagnostics),
        )
    except Exception:
        return ContextValidation(
            diagnostics=(_diag("context_error", "Context validation failed."),))


def disc_signature_matches(expected, current) -> bool:
    """Exact, defensive disc-signature comparison."""
    try:
        left = _strict_signature(expected)
        right = _strict_signature(current)
        return left is not None and right is not None and left == right
    except Exception:
        return False


def candidate_context_matches(expected, current) -> bool:
    """Compare two bounded candidate sets without trusting their order."""
    try:
        left = _bounded_tuple(expected, MAX_CANDIDATES)
        right = _bounded_tuple(current, MAX_CANDIDATES)
        if left is None or right is None or len(left) < 2 or len(right) < 2:
            return False
        if any(_strict_playlist_id(v) is None for v in left + right):
            return False
        if len(set(left)) != len(left) or len(set(right)) != len(right):
            return False
        return len(left) == len(right) and set(left) == set(right)
    except Exception:
        return False


def _evidence_bytes(evidence) -> tuple[bytes | None, TraceDiagnostic | None]:
    try:
        if type(evidence) is bytes:
            raw = evidence
            # Native helper output and libbluray logs are ASCII/UTF-8.  An
            # undecodable stream is not suitable for strict evidence.
            raw.decode("utf-8", errors="strict")
        elif type(evidence) is str:
            if len(evidence) > MAX_EVIDENCE_BYTES:
                return None, _diag(
                    "evidence_too_large", "Evidence exceeds the byte limit.")
            raw = evidence.encode("utf-8", errors="strict")
        else:
            return None, _diag(
                "invalid_evidence_type", "Evidence must be str or bytes.")
        if len(raw) > MAX_EVIDENCE_BYTES:
            return None, _diag(
                "evidence_too_large", "Evidence exceeds the byte limit.")
        if raw.count(b"\n") + (1 if raw else 0) > MAX_EVIDENCE_LINES:
            return None, _diag(
                "too_many_evidence_lines", "Evidence exceeds the line limit.")
        return raw, None
    except Exception:
        return None, _diag("invalid_evidence", "Evidence could not be decoded.")


def _json_loads_strict(text: str):
    def reject_constant(_value):
        raise ValueError("non-finite JSON number")
    return json.loads(text, parse_constant=reject_constant)


def _native_events(node, diagnostics: list[TraceDiagnostic]):
    """Return (valid, playlists, matching_event_count) for a JSON node."""
    try:
        if isinstance(node, dict):
            nodes = (node,)
        elif isinstance(node, list):
            if len(node) > MAX_NATIVE_EVENTS:
                diagnostics.append(_diag(
                    "too_many_native_events", "Native event limit exceeded."))
                return False, [], 0
            nodes = tuple(node)
        else:
            diagnostics.append(_diag(
                "invalid_native_shape", "Native evidence must be an object or array."))
            return False, [], 0

        playlists = []
        matching = 0
        for item in nodes:
            if not isinstance(item, dict):
                diagnostics.append(_diag(
                    "invalid_native_event", "Every native event must be an object."))
                return False, [], matching
            event = item.get("event")
            if event not in _NATIVE_PLAYLIST_EVENTS:
                continue
            matching += 1
            if matching > MAX_NATIVE_EVENTS:
                diagnostics.append(_diag(
                    "too_many_native_events", "Native event limit exceeded."))
                return False, [], matching
            playlist = _strict_playlist_id(item.get("playlist"))
            if playlist is None:
                diagnostics.append(_diag(
                    "invalid_native_playlist",
                    "Playlist event has no valid integer playlist ID."))
                return False, [], matching
            playlists.append(playlist)
        return True, playlists, matching
    except Exception:
        diagnostics.append(_diag(
            "native_parse_error", "Native event parsing failed."))
        return False, [], 0


def _parse_vlc_line(line: str) -> tuple[int, ...]:
    """Parse only libbluray navigation/selection source lines."""
    try:
        out = []
        for pattern in (_NAV_MAIN_TITLE_RE, _BLURAY_SELECTED_TITLE_RE):
            for match in pattern.finditer(line):
                playlist = _strict_playlist_id(int(match.group(1)))
                if playlist is not None:
                    out.append(playlist)
        return tuple(out)
    except Exception:
        return ()


def parse_playlist_evidence(evidence) -> EvidenceResult:
    """Parse actual selected-playlist evidence, never generic file opens.

    Supported native forms are one JSON object, an array of JSON objects, or
    JSONL.  Supported VLC evidence is restricted to libbluray's explicit
    ``navigation.c: ... main title (NNNNN.mpls`` and
    ``bluray.c: ... Title NNNNN.mpls selected`` messages.  Malformed
    purported JSON invalidates the complete capture.
    """
    try:
        raw, problem = _evidence_bytes(evidence)
        if raw is None:
            return EvidenceResult(diagnostics=(problem,) if problem else ())
        if not raw:
            return EvidenceResult(valid=True)
        text = raw.decode("utf-8", errors="strict")
        diagnostics: list[TraceDiagnostic] = []
        stripped = text.strip()

        # A complete JSON document gets one strict parse.  This supports
        # pretty-printed arrays without mistaking their inner lines for VLC.
        if stripped.startswith(("{", "[")):
            try:
                node = _json_loads_strict(stripped)
            except Exception:
                node = None
            else:
                valid, playlists, matching = _native_events(node, diagnostics)
                return EvidenceResult(
                    valid=valid,
                    playlists=tuple(playlists) if valid else (),
                    native_events=matching if valid else 0,
                    diagnostics=tuple(diagnostics),
                )

        playlists = []
        native_count = 0
        vlc_count = 0
        valid = True
        for line_number, line in enumerate(text.splitlines(), 1):
            item = line.strip()
            if not item:
                continue
            if item.startswith(("{", "[")):
                try:
                    node = _json_loads_strict(item)
                except Exception:
                    diagnostics.append(_diag(
                        "malformed_native_json",
                        f"Malformed JSON/JSONL event at line {line_number}."))
                    valid = False
                    continue
                ok, found, count = _native_events(node, diagnostics)
                if not ok:
                    valid = False
                else:
                    playlists.extend(found)
                    native_count += count
                if native_count > MAX_NATIVE_EVENTS:
                    diagnostics.append(_diag(
                        "too_many_native_events", "Native event limit exceeded."))
                    valid = False
                    break
                continue

            found = _parse_vlc_line(line)
            if found:
                playlists.extend(found)
                vlc_count += len(found)
                if vlc_count > MAX_NATIVE_EVENTS:
                    diagnostics.append(_diag(
                        "too_many_vlc_events", "VLC event limit exceeded."))
                    valid = False
                    break

        if not valid:
            return EvidenceResult(valid=False, diagnostics=tuple(diagnostics))
        return EvidenceResult(
            valid=True,
            playlists=tuple(playlists),
            native_events=native_count,
            vlc_events=vlc_count,
            diagnostics=tuple(diagnostics),
        )
    except Exception:
        return EvidenceResult(
            diagnostics=(_diag("evidence_parse_error", "Evidence parsing failed."),))


def parse_selected_playlists(evidence) -> list[int]:
    """Compatibility helper returning distinct selections or ``[]``."""
    try:
        result = parse_playlist_evidence(evidence)
        return list(result.distinct_playlists) if result.valid else []
    except Exception:
        return []


class VirtualMenuTrace:
    """Atomic, context-bound guided menu trace.

    The normal factory is :meth:`create`.  Direct construction is also safe:
    an invalid context creates an inert instance with diagnostics instead of
    raising from ``__init__``.
    """

    def __init__(self, disc_signature=None, candidate_ids=None,
                 expected_episode_labels=None):
        self._active = False
        self._disc_signature = ""
        self._candidate_ids: tuple[int, ...] = ()
        self._candidate_set: frozenset[int] = frozenset()
        self._episode_labels: tuple[int, ...] = ()
        self._mapping: dict[int, int] = {}
        self._diagnostics: list[TraceDiagnostic] = []
        self._session_id = ""
        self._checkpoint_ordinal = 0
        self._pending: MenuCheckpoint | None = None
        self._finalized_order: tuple[int, ...] | None = None
        try:
            context = validate_trace_context(
                disc_signature, candidate_ids, expected_episode_labels)
            self._extend_diagnostics(context.diagnostics)
            if not context.valid:
                return
            self._disc_signature = context.disc_signature
            self._candidate_ids = context.candidate_ids
            self._candidate_set = frozenset(context.candidate_ids)
            self._episode_labels = context.expected_episode_labels
            self._session_id = uuid.uuid4().hex
            self._active = bool(self._session_id)
            self._add_diagnostic(
                "trace_started",
                f"Trace bound to {len(self._candidate_ids)} candidates.")
        except Exception:
            self._add_diagnostic("trace_init_error", "Trace initialization failed.")

    @classmethod
    def create(cls, disc_signature=None, candidate_ids=None,
               expected_episode_labels=None):
        """Return a usable trace or ``None`` for an invalid context."""
        try:
            instance = cls(
                disc_signature, candidate_ids, expected_episode_labels)
            return instance if instance.is_active else None
        except Exception:
            return None

    def _add_diagnostic(self, code, message, *, episode=None, playlist=None):
        try:
            if len(self._diagnostics) < MAX_DIAGNOSTICS:
                self._diagnostics.append(_diag(
                    code, message, episode=episode, playlist=playlist))
        except Exception:
            pass

    def _extend_diagnostics(self, values):
        try:
            for value in values or ():
                if len(self._diagnostics) >= MAX_DIAGNOSTICS:
                    break
                if isinstance(value, TraceDiagnostic):
                    self._diagnostics.append(value)
        except Exception:
            pass

    @property
    def is_active(self) -> bool:
        try:
            return bool(self._active)
        except Exception:
            return False

    @property
    def disc_signature(self) -> str:
        try:
            return self._disc_signature
        except Exception:
            return ""

    @property
    def candidate_ids(self) -> tuple[int, ...]:
        try:
            return tuple(self._candidate_ids)
        except Exception:
            return ()

    @property
    def expected_episode_labels(self) -> tuple[int, ...]:
        try:
            return tuple(self._episode_labels)
        except Exception:
            return ()

    @property
    def mapping(self) -> dict[int, int]:
        try:
            return dict(self._mapping)
        except Exception:
            return {}

    @property
    def diagnostics(self) -> tuple[TraceDiagnostic, ...]:
        try:
            return tuple(self._diagnostics)
        except Exception:
            return ()

    @property
    def is_complete(self) -> bool:
        try:
            return (set(self._mapping) == set(self._episode_labels)
                    and set(self._mapping.values()) == self._candidate_set
                    and len(self._mapping) == len(self._candidate_ids))
        except Exception:
            return False

    def status(self) -> dict:
        """Bounded JSON-friendly state for an audit/status panel."""
        try:
            return {
                "active": self.is_active,
                "complete": self.is_complete,
                "disc_signature": self.disc_signature,
                "candidate_ids": list(self.candidate_ids),
                "expected_episode_labels": list(self.expected_episode_labels),
                "mapping": self.mapping,
                "pending_checkpoint": self._pending is not None,
                "diagnostics": [item.as_dict() for item in self.diagnostics],
            }
        except Exception:
            return {
                "active": False,
                "complete": False,
                "mapping": {},
                "diagnostics": [],
            }

    def _invalidate(self, code, message):
        try:
            self._active = False
            self._pending = None
            self._add_diagnostic(code, message)
        except Exception:
            self._active = False

    def revalidate_context(self, disc_signature, candidate_ids,
                           expected_episode_labels=None) -> bool:
        """Revalidate live disc/candidates; mismatch permanently aborts trace."""
        try:
            context = validate_trace_context(
                disc_signature, candidate_ids, expected_episode_labels)
            if not context.valid:
                self._extend_diagnostics(context.diagnostics)
                self._invalidate(
                    "context_revalidation_failed",
                    "Live trace context is invalid; trace was aborted.")
                return False
            matches = (
                disc_signature_matches(
                    self._disc_signature, context.disc_signature)
                and candidate_context_matches(
                    self._candidate_ids, context.candidate_ids)
                and context.expected_episode_labels == self._episode_labels
            )
            if not matches:
                self._invalidate(
                    "stale_trace_context",
                    "Disc signature, candidates, or episode labels changed.")
                return False
            return self.is_active
        except Exception:
            self._invalidate(
                "context_revalidation_error", "Context revalidation failed.")
            return False

    def _optional_context_ok(self, disc_signature, candidate_ids,
                             expected_episode_labels) -> bool:
        try:
            supplied = (disc_signature is not None or candidate_ids is not None
                        or expected_episode_labels is not None)
            if not supplied:
                return self.is_active
            if disc_signature is None or candidate_ids is None:
                self._invalidate(
                    "incomplete_live_context",
                    "A live context must include signature and candidates.")
                return False
            return self.revalidate_context(
                disc_signature, candidate_ids, expected_episode_labels)
        except Exception:
            self._invalidate("live_context_error", "Live context check failed.")
            return False

    def checkpoint(self, evidence="", *, disc_signature=None,
                   candidate_ids=None, expected_episode_labels=None):
        """Bind a new episode capture to the exact current evidence prefix."""
        try:
            if not self.is_active or self._finalized_order is not None:
                self._add_diagnostic(
                    "checkpoint_inactive", "Cannot checkpoint an inactive trace.")
                return None
            if not self._optional_context_ok(
                    disc_signature, candidate_ids, expected_episode_labels):
                return None
            raw, problem = _evidence_bytes(evidence)
            if raw is None:
                if problem:
                    self._extend_diagnostics((problem,))
                return None
            self._checkpoint_ordinal += 1
            token = MenuCheckpoint(
                session_id=self._session_id,
                ordinal=self._checkpoint_ordinal,
                prefix_size=len(raw),
                prefix_sha256=hashlib.sha256(raw).hexdigest(),
            )
            if self._pending is not None:
                self._add_diagnostic(
                    "checkpoint_superseded",
                    "Previous unused checkpoint was superseded.")
            self._pending = token
            self._add_diagnostic(
                "checkpoint_created",
                f"Capture checkpoint {token.ordinal} created.")
            return token
        except Exception:
            self._add_diagnostic("checkpoint_error", "Checkpoint failed.")
            return None

    def cancel_checkpoint(self, checkpoint=None) -> bool:
        """Cancel the current capture without changing any episode mapping."""
        try:
            if self._pending is None:
                return False
            if checkpoint is not None and checkpoint != self._pending:
                return False
            self._pending = None
            self._add_diagnostic("checkpoint_cancelled", "Capture was cancelled.")
            return True
        except Exception:
            return False

    def record(self, episode_label, evidence, checkpoint, *,
               disc_signature=None, candidate_ids=None,
               expected_episode_labels=None) -> bool:
        """Atomically record one episode from evidence since ``checkpoint``.

        Exactly one *distinct* candidate playlist must have been selected.
        Repeated reports of that same playlist are harmless; menu/bonus
        playlists outside the candidate set are ignored.  A used playlist,
        duplicate episode, ambiguous capture, malformed evidence, or stale
        context leaves the mapping unchanged.
        """
        try:
            if not self.is_active or self._finalized_order is not None:
                self._add_diagnostic(
                    "record_inactive", "Cannot record into an inactive trace.")
                return False
            if not self._optional_context_ok(
                    disc_signature, candidate_ids, expected_episode_labels):
                return False
            if type(checkpoint) is not MenuCheckpoint \
                    or self._pending is None or checkpoint != self._pending:
                self._add_diagnostic(
                    "invalid_checkpoint", "Checkpoint is stale or foreign.")
                return False

            # A capture token is single-use even when the capture fails.  The
            # user must explicitly checkpoint again before another attempt.
            self._pending = None

            episode = _strict_episode_label(episode_label)
            if episode is None or episode not in self._episode_labels:
                self._add_diagnostic(
                    "unexpected_episode", "Episode label is outside 1..N.")
                return False
            if episode in self._mapping:
                self._add_diagnostic(
                    "duplicate_episode", "Episode was already recorded.",
                    episode=episode)
                return False

            raw, problem = _evidence_bytes(evidence)
            if raw is None:
                if problem:
                    self._extend_diagnostics((problem,))
                return False
            if len(raw) < checkpoint.prefix_size:
                self._add_diagnostic(
                    "evidence_truncated", "Evidence became shorter after checkpoint.")
                return False
            prefix = raw[:checkpoint.prefix_size]
            if hashlib.sha256(prefix).hexdigest() != checkpoint.prefix_sha256:
                self._add_diagnostic(
                    "evidence_prefix_changed",
                    "Evidence prefix changed after checkpoint.")
                return False

            parsed = parse_playlist_evidence(raw[checkpoint.prefix_size:])
            self._extend_diagnostics(parsed.diagnostics)
            if not parsed.valid:
                self._add_diagnostic(
                    "capture_parse_failed", "Capture evidence is invalid.",
                    episode=episode)
                return False

            hits = tuple(dict.fromkeys(
                playlist for playlist in parsed.playlists
                if playlist in self._candidate_set))
            if not hits:
                self._add_diagnostic(
                    "no_candidate_selected",
                    "Capture contains no candidate playlist.", episode=episode)
                return False
            if len(hits) != 1:
                self._add_diagnostic(
                    "ambiguous_candidate_selection",
                    "Capture contains multiple distinct candidate playlists.",
                    episode=episode)
                return False
            playlist = hits[0]
            if playlist in self._mapping.values():
                self._add_diagnostic(
                    "playlist_reused", "Candidate playlist was already used.",
                    episode=episode, playlist=playlist)
                return False

            # The only state mutation is deliberately last and atomic at the
            # Python object level; all guards above have already passed.
            updated = dict(self._mapping)
            updated[episode] = playlist
            self._mapping = updated
            self._add_diagnostic(
                "episode_recorded", "Episode selection recorded.",
                episode=episode, playlist=playlist)
            return True
        except Exception:
            self._add_diagnostic(
                "record_error", "Episode capture failed without mutation.")
            return False

    def record_episode(self, episode_label, evidence, checkpoint, **context):
        """Readable alias for :meth:`record`."""
        try:
            return self.record(episode_label, evidence, checkpoint, **context)
        except Exception:
            return False

    def finalize(self, *, disc_signature=None, candidate_ids=None,
                 expected_episode_labels=None) -> tuple[int, ...] | None:
        """Return the episode-order tuple only for a complete exact bijection."""
        try:
            if not self.is_active:
                return None
            if not self._optional_context_ok(
                    disc_signature, candidate_ids, expected_episode_labels):
                return None
            if self._pending is not None:
                self._add_diagnostic(
                    "capture_pending", "Cannot finalize with a pending capture.")
                return None
            if self._finalized_order is not None:
                return tuple(self._finalized_order)
            if not self.is_complete:
                self._add_diagnostic(
                    "trace_incomplete",
                    "Every episode and candidate must be mapped exactly once.")
                return None
            order = tuple(self._mapping[label] for label in self._episode_labels)
            if (len(order) != len(self._candidate_ids)
                    or len(set(order)) != len(order)
                    or set(order) != self._candidate_set):
                self._add_diagnostic(
                    "bijection_failed", "Final mapping is not an exact bijection.")
                return None
            self._finalized_order = order
            self._add_diagnostic(
                "trace_finalized", "Complete menu trace finalized.")
            return tuple(order)
        except Exception:
            self._add_diagnostic("finalize_error", "Trace finalization failed.")
            return None


# Descriptive alias for callers preferring the domain-specific name.
GuidedMenuTrace = VirtualMenuTrace


def discover_helper_runtime(explicit=None) -> str | None:
    """Find a real Python runtime suitable for an isolated helper.

    No executable is launched.  If ``explicit`` is supplied and invalid,
    discovery fails closed instead of silently selecting a different runtime.
    """
    try:
        if explicit is not None:
            candidates: Iterable = (explicit,)
        else:
            candidates = (
                sys.executable,
                shutil.which("python3"),
                shutil.which("python"),
            )
        for value in candidates:
            if not isinstance(value, (str, Path)):
                continue
            text = str(value)
            if not text or len(text) > 32_767:
                continue
            path = Path(text).resolve(strict=True)
            if path.is_file() and _PYTHON_NAME_RE.fullmatch(path.name):
                return str(path)
        return None
    except Exception:
        return None


def build_isolated_helper_command(
        runtime,
        helper_script,
        disc_root,
        disc_signature,
        candidate_ids,
        expected_episode_labels=None) -> list[str] | None:
    """Build (but never execute) an argument-safe isolated helper command."""
    try:
        python = discover_helper_runtime(runtime)
        if python is None:
            return None
        context = validate_trace_context(
            disc_signature, candidate_ids, expected_episode_labels)
        if not context.valid:
            return None
        if not isinstance(helper_script, (str, Path)):
            return None
        script = Path(helper_script).resolve(strict=True)
        if not script.is_file() or script.suffix.lower() != ".py":
            return None
        if not isinstance(disc_root, (str, Path)):
            return None
        root = Path(disc_root).resolve(strict=True)
        if not root.is_dir():
            return None
        if any(len(str(path)) > 32_767 for path in (script, root)):
            return None
        return [
            python,
            "-I",
            "-B",
            str(script),
            "--disc-root",
            str(root),
            "--disc-signature",
            context.disc_signature,
            "--candidate-playlists",
            ",".join(str(value) for value in context.candidate_ids),
            "--episode-labels",
            ",".join(str(value)
                     for value in context.expected_episode_labels),
            "--emit-jsonl",
        ]
    except Exception:
        return None


__all__ = [
    "ContextValidation",
    "EvidenceResult",
    "GuidedMenuTrace",
    "MAX_CANDIDATES",
    "MAX_EVIDENCE_BYTES",
    "MAX_EVIDENCE_LINES",
    "MAX_NATIVE_EVENTS",
    "MAX_PLAYLIST_ID",
    "MenuCheckpoint",
    "TraceDiagnostic",
    "VirtualMenuTrace",
    "build_isolated_helper_command",
    "candidate_context_matches",
    "disc_signature_matches",
    "discover_helper_runtime",
    "parse_playlist_evidence",
    "parse_selected_playlists",
    "validate_trace_context",
]
