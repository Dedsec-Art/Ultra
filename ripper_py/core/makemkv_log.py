"""Bounded, incremental readers for MakeMKV's robot log.

MakeMKV appends UTF-8 robot messages while a rip is running.  Re-reading the
whole file for every GUI update makes a long rip quadratic in the log size and
can allocate an arbitrarily large string.  This module keeps a *byte* cursor,
preserves an incomplete final line, and limits every individual read.

All public helpers follow Ultra's core contract: malformed state, disappearing
files, truncation and decoding errors never escape to the caller.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path


DEFAULT_CHUNK_BYTES = 256 * 1024
MAX_REMAINDER_BYTES = 64 * 1024
DEFAULT_TAIL_BYTES = 128 * 1024


def new_cursor() -> dict:
    """Return a fresh JSON-friendly cursor."""
    return {"offset": 0, "remainder": b"", "file_id": None,
            "dropped_remainder_bytes": 0, "remainder_truncated": False}


def _positive_limit(value, default, maximum=16 * 1024 * 1024):
    try:
        number = int(value)
        if number <= 0:
            return int(default)
        return min(number, int(maximum))
    except Exception:
        return int(default)


def _file_id(st):
    try:
        return (int(getattr(st, "st_dev", 0)),
                int(getattr(st, "st_ino", 0)))
    except Exception:
        return None


def _normalise_cursor(cursor):
    try:
        raw = dict(cursor or {})
        offset = max(0, int(raw.get("offset", 0)))
        remainder = raw.get("remainder", b"")
        if isinstance(remainder, str):
            remainder = remainder.encode("utf-8", errors="replace")
        elif not isinstance(remainder, (bytes, bytearray)):
            remainder = b""
        fid = raw.get("file_id")
        if isinstance(fid, list):
            fid = tuple(fid)
        if not (isinstance(fid, tuple) and len(fid) == 2):
            fid = None
        dropped = max(0, int(raw.get("dropped_remainder_bytes", 0)))
        return {"offset": offset, "remainder": bytes(remainder),
                "file_id": fid, "dropped_remainder_bytes": dropped,
                "remainder_truncated": bool(
                    raw.get("remainder_truncated", False))}
    except Exception:
        return new_cursor()


def read_incremental_lines(path, cursor=None, *,
                           max_bytes=DEFAULT_CHUNK_BYTES,
                           max_remainder_bytes=MAX_REMAINDER_BYTES,
                           flush=False):
    """Read newly appended complete lines and return ``(lines, cursor)``.

    ``offset`` is measured in bytes, never decoded characters.  An incomplete
    UTF-8 sequence or line at EOF stays in ``remainder`` for the next call.
    If a producer writes a pathological line without a newline, only its last
    ``max_remainder_bytes`` bytes are retained.  ``flush=True`` emits the final
    partial line (used after MakeMKV has exited).

    A replaced or truncated file resets the cursor safely.  At most
    ``max_bytes`` are fetched per invocation, keeping latency and memory
    bounded even for a damaged or unexpectedly noisy log.
    """
    state = _normalise_cursor(cursor)
    lines = []
    try:
        limit = _positive_limit(max_bytes, DEFAULT_CHUNK_BYTES)
        remainder_limit = _positive_limit(
            max_remainder_bytes, MAX_REMAINDER_BYTES)
        p = Path(str(path))
        st = p.stat()
        if not stat.S_ISREG(st.st_mode):
            return lines, state

        fid = _file_id(st)
        # The pathname may have been atomically replaced with a new log.  On
        # filesystems without useful IDs, truncation still catches rotation.
        if ((state["file_id"] is not None and fid is not None
             and state["file_id"] != fid)
                or int(st.st_size) < state["offset"]):
            state = new_cursor()
        state["file_id"] = fid

        with open(p, "rb") as fh:
            fh.seek(state["offset"], os.SEEK_SET)
            chunk = fh.read(limit)
        state["offset"] += len(chunk)

        data = state["remainder"] + chunk
        parts = data.split(b"\n")
        complete = parts[:-1]
        remainder = parts[-1]
        # If the start of an overlong line was discarded earlier, its first
        # eventual fragment is not a complete trustworthy robot message.
        if complete and state["remainder_truncated"]:
            complete = complete[1:]
            state["remainder_truncated"] = False
        for raw_line in complete:
            if raw_line.endswith(b"\r"):
                raw_line = raw_line[:-1]
            lines.append(raw_line.decode("utf-8", errors="replace"))

        if len(remainder) > remainder_limit:
            dropped = len(remainder) - remainder_limit
            state["dropped_remainder_bytes"] += dropped
            remainder = remainder[-remainder_limit:]
            state["remainder_truncated"] = True
        state["remainder"] = remainder

        # flush is safe only after the writer has stopped.  Do not flush while
        # unread bytes remain because that would split a long but valid line.
        if (flush and state["offset"] >= int(st.st_size) and remainder
                and not state["remainder_truncated"]):
            raw_line = remainder[:-1] if remainder.endswith(b"\r") else remainder
            lines.append(raw_line.decode("utf-8", errors="replace"))
            state["remainder"] = b""
        elif flush and state["offset"] >= int(st.st_size):
            state["remainder"] = b""
            state["remainder_truncated"] = False
    except Exception:
        # Keep the last known-good cursor.  A transient sharing violation must
        # not duplicate already consumed messages on the next tick.
        return [], state
    return lines, state


def cursor_caught_up(path, cursor) -> bool:
    """Return whether the cursor reached the current EOF; never throws."""
    try:
        state = _normalise_cursor(cursor)
        return state["offset"] >= Path(str(path)).stat().st_size
    except Exception:
        return False


def read_log_tail(path, max_bytes=DEFAULT_TAIL_BYTES) -> str:
    """Decode at most the final ``max_bytes`` of a log.

    When seeking into the middle of a line, that partial first line is dropped
    so error parsers cannot mistake a fragment for a complete robot message.
    """
    try:
        limit = _positive_limit(max_bytes, DEFAULT_TAIL_BYTES)
        p = Path(str(path))
        st = p.stat()
        if not stat.S_ISREG(st.st_mode):
            return ""
        start = max(0, int(st.st_size) - limit)
        with open(p, "rb") as fh:
            fh.seek(start, os.SEEK_SET)
            data = fh.read(limit)
        if start and b"\n" in data:
            data = data.split(b"\n", 1)[1]
        elif start:
            return ""
        return data.decode("utf-8", errors="replace")
    except Exception:
        return ""
