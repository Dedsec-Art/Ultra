"""Crash-safe watch-folder discovery and state transitions.

An ISO or an unpacked Blu-ray is offered only after a complete filesystem
fingerprint has remained unchanged for the configured interval.  The
fingerprint covers size, nanosecond timestamps, filesystem identity and, for a
BDMV tree, file count/newest timestamp plus a metadata tree hash.  This avoids
the classic false positive where a copy keeps the same total size while files
are still being replaced or added.

Persistent source records use the explicit state machine
``stable|retry -> queued -> completed|failed``.  A queued record carries the
PID and operating-system start token of its owner.  After a proven owner death
it moves to ``retry``; an unknown owner remains queued (fail closed).  Failed
records can be deliberately queued again.  JSON is published with
:func:`config.atomic_write_text` to
``WATCH_STATE_FILE`` and verified by read-back.  Every public entry point is
defensive and follows Ultra's "never throw" contract.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import stat
import threading
import time
from pathlib import Path

try:  # Paketimport (App/Tests)
    from .config import WATCH_STATE_FILE, atomic_write_text
    from .recovery import current_process_start_token, journal_owner_state
except ImportError:  # Legacy: core/ liegt direkt auf sys.path (test_new_tools)
    from config import WATCH_STATE_FILE, atomic_write_text
    from recovery import current_process_start_token, journal_owner_state


VIDEO_EXTS = {".mkv", ".mp4", ".m2ts", ".ts", ".avi"}
DISC_IMAGE_EXTS = {".iso", ".img", ".bin", ".nrg"}
STATE_VERSION = 3
SOURCE_STATES = frozenset(
    {"stable", "retry", "queued", "completed", "failed"})
_FINGERPRINT_FIELDS = (
    "size", "mtime_ns", "file_id", "file_count", "newest_mtime_ns",
    "tree_id",
)
_STATE_LOCK = threading.RLock()
_MAX_TERMINAL_RECORDS = 1000


def _safe_int(value, default=0):
    try:
        if isinstance(value, bool):
            return int(default)
        return int(value)
    except Exception:
        return int(default)


def _safe_time(value=None):
    try:
        number = time.time() if value is None else float(value)
        return number if math.isfinite(number) else time.time()
    except Exception:
        return time.time()


def _canonical(path):
    try:
        value = os.path.abspath(os.path.normpath(str(path)))
        return os.path.normcase(value)
    except Exception:
        return str(path or "")


def _stat_file_id(st):
    try:
        return "%d:%d" % (int(getattr(st, "st_dev", 0)),
                          int(getattr(st, "st_ino", 0)))
    except Exception:
        return "0:0"


def _bdmv_directory(path):
    """Resolve both ``Disc/BDMV`` and a directly supplied ``BDMV`` folder."""
    try:
        p = Path(str(path))
        if not p.is_dir():
            return None
        direct_index = p / "index.bdmv"
        nested = p / "BDMV"
        nested_index = nested / "index.bdmv"
        if direct_index.is_file():
            return p
        if nested_index.is_file():
            return nested
    except Exception:
        pass
    return None


# -- Classification -------------------------------------------------------

def classify_path(p):
    """Return ``iso``, ``bdmv``, ``video`` or ``other``; never throws."""
    try:
        path = Path(str(p))
        suffix = path.suffix.lower()
        if suffix in DISC_IMAGE_EXTS:
            return "iso"
        if suffix in VIDEO_EXTS:
            return "video"
        if _bdmv_directory(path) is not None:
            return "bdmv"
    except Exception:
        pass
    return "other"


def signature(path, size):
    """Legacy path/size key retained for old state-file migration."""
    try:
        return f"{str(path)}|{int(size) if size else 0}"
    except Exception:
        return "|0"


def source_signature(source):
    """Return a v2 identity for a candidate/fingerprint, or ``""``."""
    try:
        if not isinstance(source, dict) or not source.get("path"):
            return ""
        fingerprint = {
            key: (str(source.get(key, "")) if key in ("file_id", "tree_id")
                  else _safe_int(source.get(key, 0)))
            for key in _FINGERPRINT_FIELDS
        }
        payload = {"path": _canonical(source.get("path")),
                   "kind": str(source.get("kind", "")),
                   "fingerprint": fingerprint}
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=True,
                         separators=(",", ":")).encode("ascii")
        return "v2:" + hashlib.sha256(raw).hexdigest()
    except Exception:
        return ""


# -- Filesystem snapshots -------------------------------------------------

def _iso_snapshot(path):
    try:
        p = Path(str(path))
        st = p.stat()
        if not stat.S_ISREG(st.st_mode):
            return None
        mtime_ns = _safe_int(getattr(st, "st_mtime_ns", 0))
        out = {
            "path": str(p), "kind": "iso", "size": _safe_int(st.st_size),
            "mtime": float(st.st_mtime), "mtime_ns": mtime_ns,
            "file_id": _stat_file_id(st), "file_count": 1,
            "newest_mtime_ns": mtime_ns, "tree_id": "",
        }
        out["signature"] = source_signature(out)
        return out if out["signature"] else None
    except Exception:
        return None


def _bdmv_snapshot(source_path):
    """Snapshot all regular files and directories below the actual BDMV."""
    try:
        source = Path(str(source_path))
        bdmv = _bdmv_directory(source)
        if bdmv is None:
            return None
        root_st = bdmv.stat()
        if not stat.S_ISDIR(root_st.st_mode):
            return None

        total_size = 0
        file_count = 0
        newest = _safe_int(getattr(root_st, "st_mtime_ns", 0))
        tree = hashlib.sha256()
        walk_errors = []

        def _walk_error(error):
            walk_errors.append(error)

        for dir_name, dir_names, file_names in os.walk(
                bdmv, topdown=True, followlinks=False, onerror=_walk_error):
            base = Path(dir_name)
            # Symlinked directories could leave the watched source; exclude
            # them and make the tree definition deterministic.
            kept_dirs = []
            for name in sorted(dir_names, key=str.casefold):
                child = base / name
                try:
                    if not child.is_symlink():
                        kept_dirs.append(name)
                except Exception as exc:
                    walk_errors.append(exc)
            dir_names[:] = kept_dirs

            dst = base.stat()
            rel_dir = str(base.relative_to(bdmv)).replace("\\", "/") or "."
            d_mtime = _safe_int(getattr(dst, "st_mtime_ns", 0))
            newest = max(newest, d_mtime)
            tree.update(("D\0%s\0%s\0%d\n" %
                         (rel_dir, _stat_file_id(dst), d_mtime)).encode(
                             "utf-8", errors="surrogatepass"))

            for name in sorted(file_names, key=str.casefold):
                child = base / name
                if child.is_symlink():
                    continue
                fst = child.stat()
                if not stat.S_ISREG(fst.st_mode):
                    continue
                size = _safe_int(fst.st_size)
                mtime_ns = _safe_int(getattr(fst, "st_mtime_ns", 0))
                rel = str(child.relative_to(bdmv)).replace("\\", "/")
                total_size += size
                file_count += 1
                newest = max(newest, mtime_ns)
                tree.update(("F\0%s\0%s\0%d\0%d\n" %
                             (rel, _stat_file_id(fst), size,
                              mtime_ns)).encode("utf-8",
                                                errors="surrogatepass"))

        if walk_errors or file_count <= 0:
            return None
        # Read root metadata once more.  A mutation of the BDMV root during
        # traversal invalidates this observation; the next poll starts fresh.
        root_after = bdmv.stat()
        if (_stat_file_id(root_after) != _stat_file_id(root_st)
                or _safe_int(getattr(root_after, "st_mtime_ns", 0))
                != _safe_int(getattr(root_st, "st_mtime_ns", 0))):
            return None

        mtime_ns = _safe_int(getattr(root_after, "st_mtime_ns", 0))
        out = {
            "path": str(source), "kind": "bdmv", "size": total_size,
            "mtime": float(root_after.st_mtime), "mtime_ns": mtime_ns,
            "file_id": _stat_file_id(root_after), "file_count": file_count,
            "newest_mtime_ns": newest, "tree_id": tree.hexdigest(),
            "bdmv_path": str(bdmv),
        }
        out["signature"] = source_signature(out)
        return out if out["signature"] else None
    except Exception:
        return None


def scan_folder(folder):
    """List stable-observable disc sources below or at ``folder``.

    Accepted BDMV layouts are ``folder/BDMV/index.bdmv`` (the folder itself is
    the source), ``folder/Disc/BDMV/index.bdmv`` (an enclosing disc folder),
    and a direct ``.../BDMV`` path.  Inaccessible/racing candidates are omitted
    rather than represented by a misleading zero-size snapshot.
    """
    out = []
    try:
        root = Path(str(folder))
        if not root.exists():
            return out

        root_kind = classify_path(root)
        paths = [root] if root_kind in ("iso", "bdmv") else []
        if not paths and root.is_dir():
            paths = sorted(root.iterdir(), key=lambda p: p.name.casefold())

        seen = set()
        for child in paths:
            kind = classify_path(child)
            item = (_iso_snapshot(child) if kind == "iso"
                    else _bdmv_snapshot(child) if kind == "bdmv" else None)
            if not item:
                continue
            key = _canonical(item["path"])
            if key in seen:
                continue
            seen.add(key)
            out.append(item)
    except Exception:
        return []
    return out


# -- Stability ------------------------------------------------------------

def _fingerprint(value):
    try:
        if isinstance(value, dict):
            return {
                key: (str(value.get(key, ""))
                      if key in ("file_id", "tree_id")
                      else _safe_int(value.get(key, 0)))
                for key in _FINGERPRINT_FIELDS
            }
        return {"size": _safe_int(value), "mtime_ns": 0, "file_id": "",
                "file_count": 0, "newest_mtime_ns": 0, "tree_id": ""}
    except Exception:
        return {"size": 0, "mtime_ns": 0, "file_id": "", "file_count": 0,
                "newest_mtime_ns": 0, "tree_id": ""}


def is_stable(entry_prev, size_now, now, min_stable_s):
    """Return ``(is_stable, new_observation)`` for a size or candidate dict."""
    current = _fingerprint(size_now)
    observed = _safe_time(now)
    try:
        threshold = max(0.0, float(min_stable_s))
        if not math.isfinite(threshold):
            threshold = 30.0
    except Exception:
        threshold = 30.0
    try:
        previous = dict(entry_prev or {})
        unchanged = _fingerprint(previous) == current
        first_seen = float(previous.get("first_seen", observed))
        if not math.isfinite(first_seen) or observed < first_seen:
            unchanged = False
        if not unchanged:
            first_seen = observed
        new_entry = dict(current)
        new_entry["first_seen"] = first_seen
        new_entry["last_seen"] = observed
        return bool(unchanged and observed - first_seen >= threshold), new_entry
    except Exception:
        new_entry = dict(current)
        new_entry.update({"first_seen": observed, "last_seen": observed})
        return False, new_entry


def select_new(candidates, processed):
    """Legacy processed-filter helper, retained for API compatibility."""
    out = []
    try:
        known = processed or set()
        for candidate in candidates or []:
            if not isinstance(candidate, dict):
                continue
            old_sig = signature(candidate.get("path"), candidate.get("size", 0))
            new_sig = candidate.get("signature") or source_signature(candidate)
            if (old_sig in known or new_sig in known
                    or str(candidate.get("path")) in known):
                continue
            out.append(candidate)
    except Exception:
        return []
    return out


# -- Persistent state -----------------------------------------------------

def empty_state():
    return {"version": STATE_VERSION, "observations": {}, "sources": {},
            "processed": []}


def _source_record(candidate, status, now):
    record = {key: candidate.get(key) for key in (
        "path", "kind", "size", "mtime", "mtime_ns", "file_id",
        "file_count", "newest_mtime_ns", "tree_id", "bdmv_path")
              if key in candidate}
    record.update({"signature": candidate.get("signature")
                   or source_signature(candidate),
                   "status": status, "stable_at": now, "updated_at": now,
                   "attempts": 0, "error": ""})
    return record


def normalize_state(state):
    """Sanitise v2 state and migrate the old ``sizes/processed`` layout."""
    try:
        raw = dict(state or {})
        out = empty_state()
        observations = raw.get("observations", raw.get("sizes", {}))
        if isinstance(observations, dict):
            for path, entry in observations.items():
                if not isinstance(entry, dict) or not str(path):
                    continue
                clean = _fingerprint(entry)
                clean["first_seen"] = _safe_time(entry.get("first_seen"))
                clean["last_seen"] = _safe_time(entry.get("last_seen",
                                                           clean["first_seen"]))
                out["observations"][_canonical(path)] = clean

        processed = raw.get("processed", [])
        if isinstance(processed, (list, tuple, set)):
            out["processed"] = sorted({str(item) for item in processed
                                       if isinstance(item, str) and item})

        sources = raw.get("sources", {})
        if isinstance(sources, dict):
            for sig, record in sources.items():
                if not isinstance(record, dict):
                    continue
                status_value = str(record.get("status", ""))
                source_sig = str(record.get("signature") or sig)
                if status_value not in SOURCE_STATES or not source_sig:
                    continue
                clean = dict(record)
                clean["signature"] = source_sig
                clean["status"] = status_value
                clean["attempts"] = max(0, _safe_int(clean.get("attempts", 0)))
                clean["error"] = str(clean.get("error", ""))[:2000]
                if status_value == "queued":
                    owner_pid = _safe_int(clean.get("owner_pid", 0))
                    owner_start = clean.get("owner_process_start")
                    if owner_pid > 0:
                        clean["owner_pid"] = owner_pid
                    else:
                        clean.pop("owner_pid", None)
                    if isinstance(owner_start, str) and owner_start.strip():
                        clean["owner_process_start"] = owner_start.strip()
                    else:
                        clean.pop("owner_process_start", None)
                else:
                    clean.pop("owner_pid", None)
                    clean.pop("owner_process_start", None)
                out["sources"][source_sig] = clean
        return out
    except Exception:
        return empty_state()


def _state_path(path=None):
    try:
        value = WATCH_STATE_FILE if path is None else path
        if not isinstance(value, (str, os.PathLike)):
            return None
        return Path(value)
    except Exception:
        return None


def _load_state_checked(path=None):
    try:
        target = _state_path(path)
        if target is None:
            return empty_state(), False
        if not target.exists():
            return empty_state(), True
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return empty_state(), False
        # A future schema must not be silently downgraded and overwritten.
        version = _safe_int(data.get("version", 1), 1)
        if version > STATE_VERSION:
            return empty_state(), False
        return normalize_state(data), True
    except Exception:
        return empty_state(), False


def load_state(path=None):
    """Load and validate state; malformed/missing data yields an empty state."""
    state, _ok = _load_state_checked(path)
    return state


def _prune_state(state):
    try:
        normal = normalize_state(state)
        terminal = [(sig, record) for sig, record in normal["sources"].items()
                    if record.get("status") in ("completed", "failed")]
        if len(terminal) > _MAX_TERMINAL_RECORDS:
            terminal.sort(key=lambda pair: _safe_time(
                pair[1].get("updated_at", 0)))
            remove_count = len(terminal) - _MAX_TERMINAL_RECORDS
            for sig, _record in terminal[:remove_count]:
                normal["sources"].pop(sig, None)
        return normal
    except Exception:
        return normalize_state(state)


def save_state(state, path=None):
    """Atomically save normalised state and confirm an exact read-back."""
    try:
        target = _state_path(path)
        if target is None:
            return False
        clean = _prune_state(state)
        atomic_write_text(target, json.dumps(clean, ensure_ascii=False,
                                             indent=2, sort_keys=True))
        read_back, valid = _load_state_checked(target)
        return bool(valid and read_back == clean)
    except Exception:
        return False


def reconcile_queued(state, *, query=None, now=None):
    """Move only *provably* orphaned queued records into ``retry``.

    Live and indeterminate owner checks both preserve ``queued``.  Only a dead
    process or a reused PID releases a reservation.  The function writes
    nothing itself and follows the public never-throw contract.
    """
    normal = normalize_state(state)
    try:
        changed_at = _safe_time(now)
        for sig, raw_record in list(normal["sources"].items()):
            if raw_record.get("status") != "queued":
                continue
            if journal_owner_state(raw_record, query=query) is not False:
                continue
            record = dict(raw_record)
            record["status"] = "retry"
            record["updated_at"] = changed_at
            record["retry_at"] = changed_at
            record["error"] = (
                "Vorheriger Watch-Auftrag hat keinen lebenden Owner")
            record.pop("owner_pid", None)
            record.pop("owner_process_start", None)
            normal["sources"][sig] = record
        return normal
    except Exception:
        return normal


def scan_for_ready(folder, state, *, now=None, min_stable_s=30):
    """Observe sources and return records in ``stable`` or ``retry`` state."""
    observed_at = _safe_time(now)
    try:
        new_state = normalize_state(state)
        observations = dict(new_state["observations"])
        sources = dict(new_state["sources"])
        legacy_processed = set(new_state["processed"])
        ready = []
        seen_paths = set()

        for candidate in scan_folder(folder):
            path_key = _canonical(candidate["path"])
            seen_paths.add(path_key)
            old_sig = signature(candidate["path"], candidate["size"])
            stable, observation = is_stable(
                observations.get(path_key), candidate, observed_at,
                min_stable_s)
            observations[path_key] = observation
            if old_sig in legacy_processed:
                continue
            if not stable:
                continue

            source_sig = candidate.get("signature") or source_signature(candidate)
            if not source_sig:
                continue
            record = sources.get(source_sig)
            if record is None:
                record = _source_record(candidate, "stable", observed_at)
                sources[source_sig] = record
            if record.get("status") in ("stable", "retry"):
                item = dict(candidate)
                item["signature"] = source_sig
                item["watch_status"] = record.get("status")
                ready.append(item)

        # Removed/inaccessible candidates must earn a fresh stable interval if
        # they return. This is fail-closed and bounds observation-state growth.
        new_state["observations"] = {
            key: value for key, value in observations.items()
            if key in seen_paths
        }
        new_state["sources"] = sources
        return ready, _prune_state(new_state)
    except Exception:
        return [], normalize_state(state)


def scan_persistent(folder, *, now=None, min_stable_s=30, state_file=None):
    """Load, scan and atomically persist in one process-local transaction.

    A corrupt existing state fails closed: no source is returned and the bad
    file is not overwritten, preventing accidental duplicate jobs.
    """
    try:
        with _STATE_LOCK:
            state, valid = _load_state_checked(state_file)
            if not valid:
                return [], state
            state = reconcile_queued(state, now=now)
            ready, state = scan_for_ready(folder, state, now=now,
                                          min_stable_s=min_stable_s)
            if not save_state(state, state_file):
                return [], state
            return ready, state
    except Exception:
        return [], empty_state()


def _resolve_source(state, source, size=None):
    try:
        sources = state.get("sources", {})
        if isinstance(source, dict):
            sig = str(source.get("signature") or source_signature(source))
            return sig if sig in sources else ""
        value = str(source or "")
        if value in sources:
            return value
        path_key = _canonical(value)
        matches = []
        for sig, record in sources.items():
            if _canonical(record.get("path")) != path_key:
                continue
            if size is not None and _safe_int(record.get("size", -1), -1) != _safe_int(size, -2):
                continue
            matches.append((float(record.get("updated_at", 0) or 0), sig))
        matches.sort(reverse=True)
        return matches[0][1] if matches else ""
    except Exception:
        return ""


def transition(state, source, new_status, *, error="", now=None, size=None,
               owner_pid=None, owner_process_start=None):
    """Apply a valid state transition and return a new state.

    Invalid/ambiguous transitions return the normalised original unchanged.
    """
    current_state = normalize_state(state)
    try:
        target = str(new_status)
        if target not in SOURCE_STATES or target == "stable":
            return current_state
        sig = _resolve_source(current_state, source, size=size)
        if not sig:
            return current_state
        record = dict(current_state["sources"][sig])
        old = record.get("status")
        allowed = {
            "stable": {"queued"},
            "retry": {"queued"},
            "queued": {"completed", "failed"},
            "failed": {"queued"},
            "completed": set(),
        }
        if target == old:
            return current_state
        if target not in allowed.get(old, set()):
            return current_state

        changed_at = _safe_time(now)
        record["status"] = target
        record["updated_at"] = changed_at
        record[target + "_at"] = changed_at
        if target == "queued":
            pid = (_safe_int(owner_pid) if owner_pid is not None
                   else _safe_int(os.getpid()))
            token = (owner_process_start if owner_process_start is not None
                     else current_process_start_token())
            if (pid <= 0 or not isinstance(token, str)
                    or not token.strip()):
                return current_state
            record["attempts"] = max(0, _safe_int(record.get("attempts", 0))) + 1
            record["error"] = ""
            record["owner_pid"] = pid
            record["owner_process_start"] = token.strip()
        elif target == "failed":
            record["error"] = str(error or "Unbekannter Fehler")[:2000]
            record.pop("owner_pid", None)
            record.pop("owner_process_start", None)
        elif target == "completed":
            record["error"] = ""
            record.pop("owner_pid", None)
            record.pop("owner_process_start", None)
        current_state["sources"][sig] = record
        return current_state
    except Exception:
        return current_state


def mark_queued(state, source, *, now=None, size=None, owner_pid=None,
                owner_process_start=None):
    return transition(state, source, "queued", now=now, size=size,
                      owner_pid=owner_pid,
                      owner_process_start=owner_process_start)


def mark_completed(state, source, *, now=None, size=None):
    return transition(state, source, "completed", now=now, size=size)


def mark_failed(state, source, error="", *, now=None, size=None):
    return transition(state, source, "failed", error=error, now=now,
                      size=size)


def transition_persistent(source, new_status, *, error="", now=None,
                          size=None, state_file=None, owner_pid=None,
                          owner_process_start=None):
    """Load, transition and atomically save; return ``(state, saved)``."""
    try:
        with _STATE_LOCK:
            state, valid = _load_state_checked(state_file)
            if not valid:
                return state, False
            changed = transition(state, source, new_status, error=error,
                                 now=now, size=size, owner_pid=owner_pid,
                                 owner_process_start=owner_process_start)
            # A rejected transition must not be reported as a successful state
            # change. Terminal transitions are the narrow exception: when a
            # previous atomic publish succeeded but its read-back failed, the
            # next retry may confirm that exact terminal status idempotently.
            if changed == state:
                sig = _resolve_source(state, source, size=size)
                record = state.get("sources", {}).get(sig, {}) if sig else {}
                confirmed = (str(new_status) in ("completed", "failed")
                             and record.get("status") == str(new_status))
                return state, bool(confirmed)
            if save_state(changed, state_file):
                return changed, True
            # Close the publish/read-back ambiguity with one fresh checked
            # read. Never infer success from the in-memory changed value.
            reloaded, valid = _load_state_checked(state_file)
            if valid and str(new_status) in ("completed", "failed"):
                sig = _resolve_source(reloaded, source, size=size)
                record = (reloaded.get("sources", {}).get(sig, {})
                          if sig else {})
                if record.get("status") == str(new_status):
                    return reloaded, True
            return changed, False
    except Exception:
        return empty_state(), False


def release_queue_persistent(source, *, error="", now=None, size=None,
                             state_file=None):
    """Release this process' uncertain queue reservation into ``retry``.

    This is used after dispatch was cancelled because queue publication could
    not be confirmed. A source already in a non-queued state is safe. A queued
    source is released only when its owner is this live process or is provably
    dead/reused; an unknown owner remains blocked. The result is confirmed by
    read-back and the function never throws.
    """
    try:
        with _STATE_LOCK:
            state, valid = _load_state_checked(state_file)
            if not valid:
                return state, False
            sig = _resolve_source(state, source, size=size)
            if not sig:
                return state, False
            record = dict(state.get("sources", {}).get(sig, {}))
            status = record.get("status")
            if status in ("stable", "retry", "completed", "failed"):
                return state, True
            if status != "queued":
                return state, False
            owner_state = journal_owner_state(record)
            if owner_state is None:
                return state, False
            if owner_state is True:
                current_token = current_process_start_token()
                if (record.get("owner_pid") != os.getpid()
                        or not isinstance(current_token, str)
                        or record.get("owner_process_start") != current_token):
                    return state, False

            changed_at = _safe_time(now)
            record["status"] = "retry"
            record["updated_at"] = changed_at
            record["retry_at"] = changed_at
            record["error"] = str(
                error or "Queue-Reservation ohne gestarteten Auftrag")[:2000]
            record.pop("owner_pid", None)
            record.pop("owner_process_start", None)
            changed = normalize_state(state)
            changed["sources"][sig] = record
            if save_state(changed, state_file):
                return changed, True
            reloaded, valid = _load_state_checked(state_file)
            if valid:
                resolved = _resolve_source(reloaded, source, size=size)
                if (resolved and reloaded.get("sources", {}).get(
                        resolved, {}).get("status") == "retry"):
                    return reloaded, True
            return changed, False
    except Exception:
        return empty_state(), False


def mark_processed(state, path, size):
    """Backward-compatible alias for old callers.

    A matching v2 stable item is moved through ``queued`` to ``completed``.
    If no unambiguous v2 item exists, only the legacy path/size key is added.
    New integrations should call :func:`mark_queued` before dispatch and
    :func:`mark_completed` or :func:`mark_failed` from the job callback.
    """
    normal = normalize_state(state)
    try:
        sig = _resolve_source(normal, path, size=size)
        if sig:
            queued = mark_queued(normal, sig)
            if queued == normal:
                return normal
            completed = mark_completed(queued, sig)
            return completed if completed != queued else queued
        processed = set(normal.get("processed", []))
        processed.add(signature(path, size))
        normal["processed"] = sorted(processed)
    except Exception:
        pass
    return normal
