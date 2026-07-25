# gui/main_window.py  –  CustomTkinter Hauptfenster
import re
import math
import os
import inspect
import shutil
import stat
import time
import threading
import uuid
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog

from . import localized_ctk as ctk
from . import localized_tk as tk

from ..core import config as cfg_mod
from ..core.config    import load_config, save_config, log_startup, log_error
from ..core.utils     import (detect_makemkv, detect_mkvmerge, detect_mkvpropedit,
                               AUDIO_PRIO, GERMAN_CODES, ENGLISH_CODES,
                               strip_disc_markers, safe_filename, format_size, format_secs,
                               build_output_path, check_disk_space, detect_disc_number,
                               detect_season_number, read_bdmt_title)
from ..core.parser    import (parse_scan_output, sort_titles, filter_anime_episodes,
                               filter_series_episodes, dedupe_titles,
                               get_audio_streams, get_subtitle_streams,
                               auto_select_audio, auto_select_subs, _best_stream,
                               TitleInfo, StreamInfo)
from ..core.engine    import (scan_disc, list_drives, RipEngine, RipJob, RipProgress,
                               eject_disc, kill_process_tree)
from ..core.source_binding import (normalize_bdmv_root, normalize_dvd_root,
                                   acquire_iso_source_lease_status,
                                   close_iso_source_lease,
                                   iso_source_fingerprint,
                                   iso_source_lease_matches,
                                   bdmv_source_fingerprint,
                                   bdmv_source_state,
                                   dvd_source_fingerprint,
                                   dvd_source_state)
from ..core.order_source_evidence import (
    OrderSourceRead, candidate_key as order_candidate_key,
    read_bdmv_order_source, read_dvd_order_source,
    select_episode_candidates)
from ..core.settings  import write_settings, backup_settings, restore_settings, has_backup
from ..core.tmdb      import TmdbFetcher, build_metadata_dict, download_poster
from ..core.metadata  import (create_xmp_sidecar, register_mkv_shell_extension,
                               apply_metadata_transaction)
from ..core.notify    import show_toast as _show_toast
from ..core.vlc_helper import (detect_vlc, vlc_play, vlc_rip_async,
                                makemkv_stream_start, makemkv_stream_stop)
from ..core.thumbs     import (detect_ffmpeg, detect_ffprobe, probe_duration,
                                probe_stream_counts, grab_bluray_thumb, grab_file_thumb)
from .dialogs         import FilmDoneDialog, SerieDoneDialog, SettingsDialog


# Prozesslokale Herkunftsmarke: frei gelieferte Dict-Felder wie
# ``verified_ground_truth='preview_chain'`` sind kein Beweis. Nur die intern
# erfolgreich abgeschlossenen Pruefpfade koennen diese nicht serialisierbare
# Identitaet unmittelbar vor der zentralen Schreibbarriere setzen.
_ORDER_PROOF_TOKEN = object()
_ORDER_SOURCE_EVIDENCE_TOKEN = object()


@dataclass(frozen=True)
class _ScanSourceBinding:
    """Immutable source identity carried from scan start to completion."""

    kind: str
    canonical: str
    token: str
    generation: int

    @property
    def drive_value(self) -> str:
        try:
            prefix = {"disc": "disc:", "iso": "iso:", "folder": "folder:"}.get(
                self.kind, "")
            return prefix + self.canonical if prefix else ""
        except Exception:
            return ""


@dataclass(frozen=True)
class _SourceActivityContext:
    """Identity of exactly one visible source operation."""

    serial: int
    generation: int
    drive_value: str
    accepted_token: str = ""


def _callable_accepts_keyword(callback, keyword) -> bool:
    """Return False only when a callable's signature rejects the keyword.

    An unknown signature stays on the modern call path.  In particular, an
    internal ``TypeError`` raised by the handler must never trigger a second,
    context-free invocation.
    """
    try:
        parameters = inspect.signature(callback).parameters
        parameter = parameters.get(str(keyword or ""))
        if parameter is not None:
            return parameter.kind is not inspect.Parameter.POSITIONAL_ONLY
        return any(
            item.kind is inspect.Parameter.VAR_KEYWORD
            for item in parameters.values())
    except Exception:
        return True


def _source_activity_context_matches(app, context) -> bool:
    """Fail-closed guard for delayed worker-to-Tk progress updates."""
    try:
        if not isinstance(context, _SourceActivityContext):
            return False
        if getattr(app, "_source_activity_context", None) != context:
            return False
        if (isinstance(context.serial, bool)
                or not isinstance(context.serial, int)
                or context.serial < 1):
            return False
        if int(getattr(app, "_disc_gen", -1)) != context.generation:
            return False
        if str(app._drive_var.get() or "") != context.drive_value:
            return False
        if context.accepted_token:
            accepted = getattr(app, "_accepted_scan_binding", None)
            if (not isinstance(accepted, _ScanSourceBinding)
                    or accepted.drive_value != context.drive_value
                    or accepted.generation != context.generation
                    or accepted.token != context.accepted_token):
                return False
        return True
    except Exception:
        return False


def _iso_progress_view(done, total, elapsed) -> tuple[float | None, str]:
    """Build truthful ISO progress copy from exact byte counters; never raises."""
    try:
        if (isinstance(done, bool) or isinstance(total, bool)
                or not isinstance(done, int) or not isinstance(total, int)
                or done < 0 or total <= 0 or done > total):
            if (isinstance(done, int) and not isinstance(done, bool)
                    and done > 0):
                return None, f"{format_size(done)} gelesen"
            return None, "Fortschritt wird ermittelt"
        fraction = done / total
        detail = f"{format_size(done)} von {format_size(total)} gelesen"
        seconds = float(elapsed)
        if (math.isfinite(seconds) and seconds >= 0.25 and done > 0):
            speed = done / seconds
            if speed > 0:
                detail += f" · {format_size(speed)}/s"
                remaining = total - done
                if remaining > 0:
                    detail += (
                        f" · noch ca. {format_secs(int(remaining / speed))}")
        return fraction, detail
    except Exception:
        return None, "Fortschritt wird ermittelt"


@dataclass(frozen=True)
class _SealedOrderEvidence:
    """Disc-local order data proven by a full before/after fingerprint."""

    capability: object
    media_type: str
    root: str
    token: str
    state: str
    generation: int
    read: OrderSourceRead


def _iso_source_token(path) -> str | None:
    """Full-content ISO identity shared with the rip worker; never raises."""
    try:
        return iso_source_fingerprint(path)
    except Exception:
        return None


def _iso_lease_fallback_allowed(status) -> bool:
    """Allow the weaker double-hash path only for explicit incompatibility."""
    try:
        return str(status or "") == "unsupported"
    except BaseException:
        return False


def _build_scan_source_binding(drive_value, generation,
                               known_folder_token="") -> _ScanSourceBinding | None:
    """Create a binding from a UI token and an already-proven folder token.

    BDMV hashing is intentionally never hidden in this helper because callers
    commonly run on Tk's main thread. The scan/rip workers produce and verify
    folder tokens explicitly. Never raises.
    """
    try:
        value = str(drive_value or "")
        gen = int(generation)
        if gen < 0:
            return None
        if value.startswith("folder:"):
            root = normalize_bdmv_root(value[7:]) or ""
            token = str(known_folder_token or "")
            if not root or not token:
                return None
            return _ScanSourceBinding("folder", root, token, gen)
        if value.startswith("iso:"):
            raw = value[4:].strip()
            token = _iso_source_token(raw)
            if not token:
                return None
            canonical = str(Path(raw).resolve(strict=True))
            return _ScanSourceBinding("iso", canonical, token, gen)
        if value.startswith("disc:"):
            index = int(value[5:])
            if index < 0:
                return None
            return _ScanSourceBinding("disc", str(index), f"disc1:{index}", gen)
        return None
    except Exception:
        return None


def _build_scan_source_seed(
        drive_value,
        generation,
) -> _ScanSourceBinding | None:
    """Canonicalize a scan source without hashing large media on the UI thread."""
    try:
        value = str(drive_value or "")
        gen = int(generation)
        if gen < 0:
            return None
        if value.startswith("folder:"):
            root = normalize_bdmv_root(value[7:]) or ""
            return (_ScanSourceBinding("folder", root, "", gen)
                    if root else None)
        if value.startswith("iso:"):
            raw = value[4:].strip()
            canonical = str(Path(raw).resolve(strict=True))
            if not Path(canonical).is_file():
                return None
            return _ScanSourceBinding("iso", canonical, "", gen)
        return _build_scan_source_binding(value, gen)
    except Exception:
        return None


def _scan_source_binding_matches(expected, drive_value, generation) -> bool:
    """Compare UI identity without repeating a full folder/ISO hash.

    Bytes are verified in scan/rip workers.  This main-thread guard checks
    only canonical path/index, generation and the accepted non-empty token.
    It never raises.
    """
    try:
        if not isinstance(expected, _ScanSourceBinding):
            return False
        value = str(drive_value or "")
        gen = int(generation)
        if gen != expected.generation or not expected.token:
            return False
        if expected.kind == "folder" and value.startswith("folder:"):
            if re.fullmatch(
                    r"bdmv3:[0-9a-f]{64}", expected.token) is None:
                return False
            current = normalize_bdmv_root(value[7:]) or ""
            return current == expected.canonical
        if expected.kind == "iso" and value.startswith("iso:"):
            if re.fullmatch(
                    r"iso4:[0-9a-f]{64}", expected.token) is None:
                return False
            current = str(Path(value[4:].strip()).resolve(strict=True))
            return current == expected.canonical and Path(current).is_file()
        if expected.kind == "disc" and value.startswith("disc:"):
            index = int(value[5:])
            return (index >= 0
                    and expected.token == f"disc1:{index}"
                    and str(index) == expected.canonical)
        return False
    except Exception:
        return False


def _metadata_picker_context_is_current(
        app, disc_generation, request_generation,
        generation_attribute, expected_mode) -> bool:
    """Bind a long-lived metadata picker to one disc and one search request."""
    try:
        if generation_attribute not in {"_tmdb_gen", "_anilist_gen"}:
            return False
        if (type(disc_generation) is not int
                or type(request_generation) is not int
                or disc_generation < 0 or request_generation < 0):
            return False
        mode = str(app._mode.get() or "")
        return (
            int(getattr(app, "_disc_gen", -1)) == disc_generation
            and int(getattr(app, generation_attribute, -1))
            == request_generation
            and mode == str(expected_mode or "")
        )
    except Exception:
        return False


def _run_bdmv_operation_sealed(root, expected_token, operation,
                               *, is_cancelled=None):
    """Run one background reader only across one unchanged BDMV source.

    The full byte-level source token is checked before and after ``operation``.
    The helper never raises and returns ``(ok, result, reason)``.
    """
    try:
        canonical = normalize_bdmv_root(root)
        token = str(expected_token or "")
        if (not canonical
                or re.fullmatch(r"bdmv3:[0-9a-f]{64}", token) is None
                or not callable(operation)):
            return False, None, "ungueltige_quellbindung"
        if callable(is_cancelled) and bool(is_cancelled()):
            return False, None, "abgebrochen"
        before = bdmv_source_fingerprint(
            canonical, is_cancelled=is_cancelled)
        if before != token:
            return False, None, "quelle_geaendert"
        result = operation()
        if callable(is_cancelled) and bool(is_cancelled()):
            return False, None, "abgebrochen"
        after = bdmv_source_fingerprint(
            canonical, is_cancelled=is_cancelled)
        if after != token:
            return False, None, "quelle_geaendert"
        return True, result, ""
    except Exception as exc:
        return False, None, f"{type(exc).__name__}: {exc}"[-300:]


def _make_sealed_order_evidence(media_type, root, token, state,
                                generation, source_read):
    """Create the process-local capability for one stable source read."""
    try:
        kind = str(media_type or "").upper()
        if kind not in {"BD", "DVD"} or not isinstance(
                source_read, OrderSourceRead):
            return None
        canonical = (
            normalize_bdmv_root(root) if kind == "BD"
            else normalize_dvd_root(root))
        token_pattern = (
            r"bdmv3:[0-9a-f]{64}" if kind == "BD"
            else r"dvd1:[0-9a-f]{64}")
        state_pattern = (
            r"bdmv-state1:[0-9a-f]{64}" if kind == "BD"
            else r"dvd-state1:[0-9a-f]{64}")
        gen = int(generation)
        ids = tuple(
            row[2] if kind == "BD" else row[0]
            for row in source_read.candidate_key)
        if kind == "BD":
            if any(
                    len(row) < 3
                    or row[1] is not True
                    or type(row[2]) is not int
                    or not 0 <= row[2] <= 99_999
                    for row in source_read.candidate_key):
                return None
        elif any(
                len(row) < 3
                or row[1] is not False
                or row[2] != -1
                or type(row[0]) is not int
                or row[0] < 0
                for row in source_read.candidate_key):
            return None
        wanted = set(ids)
        if (len(wanted) != len(ids)
                or tuple(sorted(ids))
                != tuple(source_read.candidate_ids)):
            return None
        for name, order in source_read.votes:
            if (not isinstance(name, str) or not name
                    or len(order) != len(ids)
                    or any(type(value) is not int for value in order)
                    or len(set(order)) != len(order)
                    or set(order) != wanted):
                return None
        if source_read.auto_order and (
                len(source_read.auto_order) != len(ids)
                or any(type(value) is not int
                       for value in source_read.auto_order)
                or len(set(source_read.auto_order))
                != len(source_read.auto_order)
                or set(source_read.auto_order) != wanted):
            return None
        if (not canonical or gen < 0 or source_read.media_type != kind
                or re.fullmatch(token_pattern, str(token or "")) is None
                or re.fullmatch(state_pattern, str(state or "")) is None
                or len(source_read.candidate_ids) < 2
                or len(source_read.candidate_key) < 2):
            return None
        return _SealedOrderEvidence(
            _ORDER_SOURCE_EVIDENCE_TOKEN, kind, canonical, str(token),
            str(state), gen, source_read)
    except Exception:
        return None


def _sealed_order_evidence_matches(evidence, media_type, root, token, state,
                                   generation, titles) -> bool:
    """Check the capability and exact candidate snapshot without disc I/O."""
    try:
        if (not isinstance(evidence, _SealedOrderEvidence)
                or evidence.capability is not _ORDER_SOURCE_EVIDENCE_TOKEN):
            return False
        kind = str(media_type or "").upper()
        canonical = (
            normalize_bdmv_root(root) if kind == "BD"
            else normalize_dvd_root(root) if kind == "DVD" else None)
        return (
            evidence.media_type == kind
            and bool(canonical)
            and os.path.normcase(os.path.normpath(evidence.root))
            == os.path.normcase(os.path.normpath(canonical))
            and evidence.token == str(token or "")
            and evidence.state == str(state or "")
            and evidence.generation == int(generation)
            and evidence.read.candidate_key == order_candidate_key(titles)
        )
    except Exception:
        return False


def _restrict_sealed_order_evidence(evidence, titles):
    """Derive a capability for an exact subset without reopening the source."""
    try:
        if (not isinstance(evidence, _SealedOrderEvidence)
                or evidence.capability is not _ORDER_SOURCE_EVIDENCE_TOKEN):
            return None
        values = tuple(titles or ())
        key = order_candidate_key(values)
        if len(values) < 2 or len(key) != len(values):
            return None
        original_rows = set(evidence.read.candidate_key)
        if not set(key).issubset(original_rows):
            return None
        if evidence.media_type == "BD":
            ids = tuple(getattr(title, "mpls_nr", None) for title in values)
            if (any(not bool(getattr(title, "has_mpls", False))
                    for title in values)
                    or any(type(value) is not int
                           or not 0 <= value <= 99_999
                           for value in ids)):
                return None
        elif evidence.media_type == "DVD":
            ids = tuple(getattr(title, "tid", None) for title in values)
            if (any(bool(getattr(title, "has_mpls", False))
                    for title in values)
                    or any(type(value) is not int or value < 0
                           for value in ids)):
                return None
        else:
            return None
        wanted = set(ids)
        if len(wanted) != len(ids):
            return None

        def _filtered(order):
            original = tuple(order or ())
            if any(type(value) is not int for value in original):
                return ()
            seq = tuple(value for value in original if value in wanted)
            return (seq if len(seq) == len(ids)
                    and len(set(seq)) == len(seq)
                    and set(seq) == wanted else ())

        votes = []
        for name, order in evidence.read.votes:
            value = _filtered(order)
            if value:
                votes.append((name, value))
        auto_order = _filtered(evidence.read.auto_order)
        read = replace(
            evidence.read,
            candidate_key=key,
            candidate_ids=tuple(sorted(ids)),
            votes=tuple(sorted(votes)),
            auto_order=auto_order,
            auto_source=(
                evidence.read.auto_source if auto_order else ""),
            playlist_items=tuple(
                item for item in evidence.read.playlist_items
                if item[0] in wanted),
        )
        return _SealedOrderEvidence(
            _ORDER_SOURCE_EVIDENCE_TOKEN,
            evidence.media_type, evidence.root, evidence.token,
            evidence.state, evidence.generation, read)
    except Exception:
        return None


def _make_order_proof(kind, snap):
    """Prozesslokale Capability, gebunden an Beweisart, Disc und Ordnung."""
    try:
        proof = str(kind or "")
        sig = str((snap or {}).get("sig") or "")
        order = tuple(int(value) for value in ((snap or {}).get("order") or []))
        if (proof not in {"preview_chain", "content_consensus",
                          "relative_chain_anchor"}
                or not sig or len(order) < 2 or len(set(order)) != len(order)
                or any(value < 0 for value in order)):
            return None
        return (_ORDER_PROOF_TOKEN, proof, sig, order)
    except Exception:
        return None


def _atomic_artifact_text(path, content: str) -> bool:
    """Atomar schreiben und Ergebnis nachprüfen. Wirft nie."""
    try:
        target = Path(path)
        cfg_mod.atomic_write_text(target, str(content))
        return (target.is_file()
                and target.read_text(encoding="utf-8") == str(content))
    except Exception:
        return False


def _recovery_destination(output, label, *, directory=False):
    """Unvorhersagbarer sichtbarer Recovery-Pfad neben dem Ziel. Wirft nie."""
    try:
        target = Path(output)
        base = (target.stem if target.suffix else target.name)[:100] or "rip"
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        token = uuid.uuid4().hex[:12]
        suffix = "" if directory else ".mkv"
        return target.with_name(
            f"{base}.recovery-{label}-{stamp}-{token}{suffix}")
    except Exception:
        return None


def _move_recovery_no_clobber(source, destination) -> bool:
    """Verschiebt eine Recovery-Datei/-Mappe ohne vorhandene Ziele zu ersetzen.

    Unter Windows ersetzt ``os.rename`` nie ein vorhandenes Ziel. Fuer Dateien
    auf anderen Testplattformen garantiert Hardlink+Unlink denselben
    No-Clobber-Vertrag. Der Erfolg wird nachgeprueft. Wirft nie.
    """
    try:
        src = Path(source)
        dst = Path(destination)
        if not src.exists() or dst.exists():
            return False
        if os.name == "nt" or src.is_dir():
            os.rename(str(src), str(dst))
        else:
            os.link(str(src), str(dst))
            src.unlink()
        return dst.exists() and not src.exists()
    except Exception:
        return False


def _recovery_file_identity(path):
    """Identitaet einer echten, nicht verlinkten Recovery-Datei. Wirft nie."""
    try:
        st = os.stat(str(Path(path)), follow_symlinks=False)
        if not stat.S_ISREG(st.st_mode):
            return None
        return (int(getattr(st, "st_dev", 0)),
                int(getattr(st, "st_ino", 0)),
                int(getattr(st, "st_size", -1)),
                int(getattr(st, "st_mtime_ns", 0)))
    except Exception:
        return None


def _journal_file_identity(value):
    """Validiert die serialisierte Engine-Dateiidentitaet. Wirft nie."""
    try:
        if not isinstance(value, (list, tuple)) or len(value) != 4:
            return None
        if any(isinstance(item, bool) or not isinstance(item, int)
               for item in value):
            return None
        identity = tuple(value)
        if identity[2] < 0 or identity[3] < 0:
            return None
        return identity
    except Exception:
        return None


def _validated_precommit_backup(output, raw_path):
    """Akzeptiert nur den exakt von ``RipEngine`` erzeugten Backup-Namensraum."""
    try:
        output = Path(output).resolve(strict=False)
        candidate = Path(str(raw_path or ""))
        if not candidate.is_absolute():
            return None
        resolved = candidate.resolve(strict=False)
        if resolved.parent != output.parent:
            return None
        suffix = output.suffix or ".mkv"
        stem = output.stem if output.suffix else output.name
        pattern = (re.escape(stem) + r"\.ultra-original-[0-9a-f]{32}"
                   + re.escape(suffix))
        if re.fullmatch(pattern, resolved.name, re.IGNORECASE) is None:
            return None
        return resolved
    except Exception:
        return None


# Farben/Design zentral in gui/theme.py + gui/ultra.py (Ultra-Bausteine).
from .theme import (C_BLUE, C_ORANGE, C_GRAY, C_GOLD, C_TEAL,
                    C_BLUE_H, C_ORANGE_H, C_TEAL_H,
                    C_CARD, C_CARD2, C_HEAD,
                    C_WINDOW, C_PAPER, C_SIDEBAR, C_BORDER, C_BORDER_SOFT,
                    C_HOVER, C_INK, C_INK_HEAD, C_INK2, C_MUTED,
                    C_ACCENT, C_ACCENT_H, C_ACCENT_SOFT, C_ACCENT_BORDER,
                    C_ACCENT_INK, C_SUCCESS, C_SUCCESS_SOFT,
                    C_WARN_BG, C_WARN_TX, C_DARK, C_DARK2, C_WHITE_70,
                    C_FIELD, init_fonts, letterspace, pick, log_tags)
from . import ultra
from . import theme as ultra_theme
from . import preferences as UI_PREFS
from . import i18n as I18N


def show_toast(title, message, duration=5):
    """Localized facade for Ultra's native toast notifications."""
    try:
        return _show_toast(
            I18N.translate_text(title), I18N.translate_text(message),
            duration=duration)
    except BaseException:
        return None


class RipperApp(ctk.CTk):

    def __init__(self):
        try:
            startup_cfg = load_config()
        except BaseException:
            startup_cfg = {}
        if not isinstance(startup_cfg, dict):
            startup_cfg = {}
        I18N.set_language(startup_cfg.get("Language", "de"),
                          refresh=False)
        super().__init__()
        # Fenster verstecken, solange die Oberflaeche gebaut wird: sonst sieht
        # man beim Start halb fertige Widgets aufblitzen und Layout-Spruenge
        # (Aufbau-Artefakte). Am Ende von __init__ wird das fertig gerechnete
        # Fenster in EINEM Schritt angezeigt.
        self.withdraw()
        self.title("Ultra")
        self.geometry("1360x900")
        self.minsize(1180, 740)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        # Feste Breite der linken Steuerungsspalte (px). Der Log-/Vorschaubereich rechts
        # fuellt den Rest – so sieht es auch im Vollbild gut aus (keine gestreckten Felder).
        self._left_width = 680

        # App-Zustand
        self._cfg         = startup_cfg
        # Bedienhilfen vor dem Widget-Aufbau anwenden. Ungültige Altwerte
        # werden in gui/preferences.py defensiv auf System/100 %/aus gesetzt.
        try:
            ctk.set_widget_scaling(UI_PREFS.scaling_factor(
                self._cfg.get("UIScaling", "100")))
        except Exception:
            pass
        ultra_theme.set_reduced_motion(UI_PREFS.enabled(
            self._cfg.get("ReducedMotion", "0")))
        # Gemerkte Fenstergroesse/-position wiederherstellen (falls plausibel);
        # der Maximiert-Zustand folgt beim Anzeigen (_show_window_initial).
        self._restore_window_geometry()
        self._titles: dict[int, TitleInfo] = {}
        self._title_order: list[int] = []      # Sortierte TID-Liste
        self._audio_streams: list[StreamInfo] = []
        self._sub_streams:   list[StreamInfo] = []
        self._disc_name      = ""
        self._disc_index     = 0
        self._mode           = ctk.StringVar(value=self._cfg.get("LastMode", "Film"))
        self._staffel        = ctk.StringVar(value=self._cfg.get("LastStaffel", "01"))
        # BEWUSST StringVar statt IntVar: customtkinters CTkEntry ruft bei
        # jeder Aenderung intern textvariable.get() – eine IntVar wirft dann
        # TclError, sobald das Feld beim Tippen kurz LEER ist, und der
        # laufende Callback (z.B. der Disc-Scan, der die erkannte Disc-Nummer
        # setzen will) stirbt mittendrin. Ein leerer String ist harmlos;
        # gelesen wird ausschliesslich robust ueber _ep_value()/_int_var().
        self._ep             = ctk.StringVar(value=str(int(self._cfg.get("LastEp", "1") or 1)))
        self._disc_num       = ctk.StringVar(value=str(int(self._cfg.get("LastDisc", "1") or 1)))
        self._ep_titles: dict[int, str] = {}
        self._ep_texts: dict[int, str] = {}   # Titel + Overview für Dialog-Matching
        self._ep_runtimes: dict[int, int] = {}
        self._anilist_result: dict | None = None   # gespeichertes AniList-Ergebnis
        self._ripping        = False
        self._workflow_rip_completed = False  # nur nach belegtem Job-Abschluss
        self._auto_rip       = False   # Auto-Modus: alle Episoden nacheinander ohne Nachfrage
        self._auto_continue  = False   # Auto-Modus: nach Disc-Wechsel weiter rippen (Auswahl behalten)
        self._auto_after_id  = None    # ID des geplanten Auto-Timers (zum Abbrechen beim Stopp)
        self._bdpl_running   = False   # läuft gerade ein bdpl-Reihenfolge-Check?
        self._bdpl_order     = []      # zuletzt vom bdpl-Tool gelieferte Reihenfolge (mpls)
        self._bdpl_gen       = 0       # Generation, damit alte bdpl-Ergebnisse verfallen
        self._discdb_order   = None    # TheDiscDb: mpls-Reihenfolge dieser Disc (Community)
        self._discdb_map     = {}      # TheDiscDb: {mpls: (Staffel, Episode)}
        self._discdb_running = False   # läuft gerade eine DiscDB-Abfrage?
        self._discdb_gen     = 0       # Generation, damit alte DiscDB-Ergebnisse verfallen
        self._iso_mounted_by_us = ""   # von UNS gemountete ISO (beim Beenden aushängen)
        self._iso_mount_running = False
        self._pending_iso_mount = ""
        self._iso_mount_cancel_event = None
        self._iso_mount_io_done_event = None
        self._ref_runtime    = 0       # Referenz-Episodenlaufzeit (Sek.) aus TMDB/AniList
        self._extras_order   = []      # als Extra aussortierte Titel (tids), für Anzeige
        self._order_locked   = False   # Reihenfolge vom Nutzer/Cache bestätigt -> Tools nicht überschreiben
        self._order_confidence = "ungeprueft"   # Konsens-Ergebnis (fuer die Ampel)
        self._order_uncertain: list = []        # strittige Positionen (1-basiert)
        self._order_vote_summary: dict = {}     # Familien/Stabilität für UI/Report
        self._activity_text  = ""      # Header-Anzeige laufender Hintergrund-Pruefungen
        self._source_activity_serial = 0
        self._source_activity_context = None
        self._source_activity_active = False
        self._source_activity_text = ""
        self._log_lines: list = []     # Log-Puffer (fuer Filter + fruehe Zeilen)
        self._log_text  = None         # Log-Widget entsteht erst mit der Rip-View
        self._log_filter = ""          # aktiver Log-Filter (Kleinbuchstaben)
        self._disc_human_confirmed = False  # du hast diese Disc selbst bestätigt (VLC/manuell) -> keine Gemini-Prüfung
        self._specials_active = False  # läuft gerade die Specials-Kette?
        self._specials_queue  = []     # tids der Extras, die als S00 gerippt werden
        self._specials_idx    = 0
        self._specials_then_next = False  # nach Specials direkt nächste Disc anfordern (Auto)
        self._split_active    = False  # lange Datei nach dem Rip in Episoden aufteilen?
        self._split_durs      = []     # Abschnitts-Dauern (Sek.) für das Aufteilen
        self._split_count     = 0      # echte Episoden (kurze Bumper zaehlen nicht)
        self._split_season    = 1
        self._split_base_ep   = 1
        self._tc_running      = False  # genau ein Transcode/Normalize-Job aktiv
        self._tc_queue: list  = []     # weitere Auto-Jobs gehen nicht verloren
        self._is_extra_rip   = False   # aktueller Rip ist ein Extra (kein Episoden-Schema)
        self._stream_proc    = None    # laufender MakeMKV-Streaming-Prozess (für VLC)
        self._disc_letter    = ""      # Laufwerksbuchstabe der aktuellen Disc (zum Auswerfen)
        self._disc_type      = ""      # Disc-Typ (BD/DVD) der aktuellen Disc (für VLC-MRL)
        self._disc_root      = ""      # expliziter BDMV-Root einer Ordnerquelle
        self._disc_dvd_root  = ""      # physische DVD: gebundener VIDEO_TS-Root
        self._disc_source_fingerprint = ""  # frisch gelesene Ordnerbindung
        self._disc_source_state = ""   # schneller Metadaten-Siegel gegen Tausch
        self._disc_source_state_check = None
        self._accepted_scan_binding = None  # nur exakt abgeschlossene Scan-Quelle
        self._order_source_scan_proof = None  # Worker-Beleg für BD-Order-Key
        self._disc_content_hash = ""   # optionaler TheDiscDb-Größenhash
        self._scan_thread: threading.Thread | None = None
        self._scan_proc = None            # laufender makemkvcon-Scan (per Stopp killbar)
        self._scan_cancelled = False      # True = Scan wurde vom Benutzer abgebrochen
        self._disc_is_virtual = False     # aktuelle Quelle ist eine gemountete ISO
        self._saved_audio_labels: list[str] | None = None
        self._saved_sub_labels:   list[str] | None = None
        # Sprachen der Auswahl als Rückfall, falls Labels je Titel abweichen
        # (Bitrate/Default-Flag/„deu" vs. „ger") – sonst fällt eine Spur still weg.
        self._saved_audio_langs:  list[str] | None = None
        self._saved_sub_langs:    list[str] | None = None
        self._last_mkv: Path | None = None
        self._tmdb_meta: dict = {}
        # Details-Panel: vom Nutzer abgewaehlte Metadaten-Felder (persistent)
        self._meta_exclude: set = {k for k in
                                   (self._cfg.get("MetaExclude", "") or "").split(",")
                                   if k.strip()}

        # Tools detektieren
        self._makemkv     = self._cfg.get("MakeMKVPath") or detect_makemkv()
        self._mkvmerge    = self._cfg.get("MkvMergePath") or detect_mkvmerge()
        self._mkvpropedit = self._cfg.get("MkvPropPath") or detect_mkvpropedit(self._mkvmerge)
        self._vlc         = self._cfg.get("VlcPath") or detect_vlc()   # VLC als Absicherung
        self._ffmpeg      = self._cfg.get("FfmpegPath") or detect_ffmpeg()  # für Vorschaubilder
        self._ffprobe     = detect_ffprobe(self._ffmpeg)   # für Rip-Verifikation
        self._thumb_imgs  = []         # hält PhotoImage-Referenzen (sonst GC)

        # Auto-Rip: Fortschritt (Episode x/y) und „Vorhandene überspringen"
        self._auto_total        = 0
        self._auto_done         = 0
        self._auto_t0           = 0.0
        self._auto_skip_existing = False
        self._auto_skipped       = 0
        self._last_count_summary = None
        # Ein-Anker-Prüfung: erste fertig gerippte Folge der AKTUELLEN Disc.
        # Sie prüft nur den absoluten Episodenstart; eine volle relative
        # Reihenfolge braucht separat eine lückenlose Inhalts-/Vorschaukette.
        self._anchor_first_mkv  = None
        # Alle fertigen Folgen der AKTUELLEN Disc (fuer die Vorschau-Kette)
        self._disc_ripped_files: list = []

        # Persistentes Logfile (frische Datei pro Sitzung)
        self._log_file = cfg_mod.APP_DIR / "ripper_session.log"
        try:
            import datetime as _dt
            self._log_file.write_text(
                f"=== Ultra-Sitzung {_dt.datetime.now():%Y-%m-%d %H:%M:%S} ===\n",
                encoding="utf-8")
        except Exception:
            pass
        # Sonst STILLE Fehler in GUI-Callbacks (Button-Handler etc.) ins Logfile
        # schreiben, statt sie unsichtbar verschwinden zu lassen.
        try:
            self.report_callback_exception = self._log_callback_exception
        except Exception:
            pass
        # Auch Abstürze in HINTERGRUND-Threads (Rip, Komprimieren, Audio, …) ins
        # Fehler-Log schreiben, statt sie still verschwinden zu lassen.
        try:
            import threading as _thr, traceback as _tb
            def _thread_excepthook(args):
                try:
                    log_error("Thread-Crash (%s):\n%s" % (
                        getattr(args.exc_type, "__name__", "?"),
                        "".join(_tb.format_exception(
                            args.exc_type, args.exc_value, args.exc_traceback))))
                except Exception:
                    pass
            _thr.excepthook = _thread_excepthook
        except Exception:
            pass

        # TMDB
        self._disc_gen = 0       # verwirft alle asynchronen Ergebnisse alter Discs
        self._anilist_gen = 0    # verwirft auch aeltere Suchen derselben Disc
        self._tmdb_gen = 0       # verwirft verspätete Antworten älterer Suchen
        self._tmdb = TmdbFetcher(self._cfg.get("TmdbApiKey", ""))

        # RipEngine
        self._engine = RipEngine(
            makemkv=self._makemkv,
            mkvmerge=self._mkvmerge,
            mkvpropedit=self._mkvpropedit,
            on_progress=self._on_rip_progress,
            on_done=self._on_rip_done,
            on_log=self._log,
        )
        self._engine.ffmpeg = self._ffmpeg
        # Statistik-Tags nur berechnen, wenn nicht im Details-Panel abgewaehlt
        # (das Berechnen liest die GANZE Datei -> abgewaehlt = Zeit sparen)
        self._sync_stats_flag()
        # Tags laufen im HINTERGRUND (der naechste Auto-Rip startet sofort,
        # frueher blockierten sie ~2 Min je Episode); die Warteschlange nutzt
        # ihre eigene Engine und bleibt seriell.
        self._engine.stats_inline = False
        self._stats_busy: set = set()
        self._metadata_busy: set = set()
        self._metadata_stats_done: set = set()
        self._pending_final_metadata: dict = {}
        # Laufwerks-Tempo an die Engine (leer = Maximum). Hilft schwachen
        # externen USB-Laufwerken / zerkratzten Discs.
        self._engine.drive_speed = str(self._cfg.get("RipSpeed", "") or "")

        # Theme – Ultra (warm/Terracotta) in Hell ODER Dunkel (cfg "Theme").
        mode = UI_PREFS.normalize_theme(self._cfg.get("Theme", "system"))
        ctk.set_appearance_mode(mode)
        ctk.set_default_color_theme("blue")
        self._apply_ultra_theme()

        # GUI aufbauen
        self._build_ui()
        log_startup("Ultra (Python) gestartet")

        # Einmalig Registry-Eintrag für MKV Details-Tab
        self.after(2000, self._register_mkv_shell)

        # Standby-Waechter: verhindert, dass Windows MITTEN im Rip in den
        # Ruhezustand geht (Puls-Prinzip, siehe core/powerguard.py).
        self.after(5000, self._keep_awake_tick)

        # Zustaende der Start-Dienste. Die zugehoerigen TIMER (Crash-Recovery,
        # Disc-Scan, Laufwerks-Poll, Watch-Folder, Status-Schleife) startet
        # ERST _build_remaining_views(), wenn alle Views fertig gebaut sind –
        # so trifft kein Callback auf ein noch nicht existierendes Widget.
        self._disc_poll_active  = True
        self._last_drive_state  = set()   # Merkt sich welche Discs zuletzt da waren
        self._watch_state: dict = {}
        self._watch_active_source = None
        self._watch_pending_result = None
        self._watch_uncertain_queue = None

        # Jetzt erst anzeigen (Gegenstueck zum withdraw() ganz oben): Layout einmal
        # durchrechnen, dann einblenden. WICHTIG: deiconify() NICHT direkt
        # aufrufen — customtkinters mainloop() versteckt das Fenster unter
        # Windows selbst noch einmal (Titelleistenfarbe setzen) und zeigt es
        # danach NUR wieder an, wenn withdraw() nie aufgerufen wurde. Ein
        # after(0, ...) laeuft als allererstes IM mainloop, also sicher danach.
        self.update_idletasks()
        self.after(0, self._show_window_initial)

    # ── Fenster-Gedaechtnis (Groesse/Position/Maximiert) ─────────────────────

    def _restore_window_geometry(self):
        """Stellt die zuletzt gemerkte Fenstergroesse/-position wieder her,
        wenn sie plausibel auf den aktuellen Bildschirm passt (Monitor kann
        seit dem letzten Mal weggefallen sein). Wirft nie."""
        try:
            geom = str(self._cfg.get("WinGeom", "") or "")
            m = re.match(r"^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$", geom)
            if not m:
                return
            w, h, x, y = (int(g) for g in m.groups())
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            if (w < 900 or h < 600 or x < -w + 120 or x > sw - 120
                    or y < -30 or y > sh - 120):
                return
            self.wm_geometry(geom)
        except Exception:
            pass

    def _show_window_initial(self):
        """Zeigt das fertig gebaute Fenster (Gegenstueck zum withdraw() im
        Konstruktor) und stellt den gemerkten Maximiert-Zustand her. Wirft nie."""
        try:
            self.deiconify()
            if str(self._cfg.get("WinZoomed", "0")) == "1":
                self.state("zoomed")
            # ersten Anstrich SOFORT erzwingen – sonst verdraengen die
            # Nachbau-Schritte (_build_remaining_views) das Zeichnen und der
            # Nutzer sieht erst spaet etwas.
            self.update_idletasks()
        except Exception:
            try:
                self.deiconify()
            except Exception:
                pass

    # ── CTk-Zeichen-Flushes waehrend der Bauphase aussetzen ─────────────────
    #
    # customtkinter beendet JEDES Zeichnen von OptionMenu/Scrollbar mit
    # canvas.update_idletasks() – das erzwingt ein Layout der GESAMTEN bisher
    # gebauten Oberflaeche. Beim Massen-Aufbau des Fensters ist das quadratisch
    # teuer (im Profil >1,2 s NUR dafuer). Fuer die Bauphase wird der Aufruf
    # auf dem CTk-Canvas neutralisiert und danach wiederhergestellt (Hover-/
    # Farbwechsel im Betrieb sollen ja sofort sichtbar bleiben).

    @staticmethod
    def _suspend_ctk_flushes():
        try:
            from customtkinter.windows.widgets.core_rendering import CTkCanvas
            if not hasattr(CTkCanvas, "_ultra_orig_flush"):
                CTkCanvas._ultra_orig_flush = CTkCanvas.update_idletasks
            CTkCanvas.update_idletasks = lambda self: None
        except Exception:
            pass

    @staticmethod
    def _resume_ctk_flushes():
        try:
            from customtkinter.windows.widgets.core_rendering import CTkCanvas
            orig = getattr(CTkCanvas, "_ultra_orig_flush", None)
            if orig is not None:
                CTkCanvas.update_idletasks = orig
        except Exception:
            pass

    # ── GUI aufbauen ──────────────────────────────────────────────────────────

    def _build_ui(self):
        """Ultra-Shell: Sidebar (Navigation) + Header (Kontext-Aktionen) + Views.
        Alle Funktions-Widgets der alten Oberflaeche existieren weiter (gleiche
        Attributnamen) – sie sind nur in die Ultra-Views einsortiert."""
        self._suspend_ctk_flushes()  # Bauphase: keine erzwungenen Layout-Flushes
        init_fonts(self)            # Ultra-Schriften (Hanken Grotesk/IBM Plex Mono …)
        self._build_menu()          # Popup-Menüs + Tastenkürzel (keine native Leiste)

        self.configure(fg_color=C_WINDOW)

        shell = ctk.CTkFrame(self, fg_color=C_PAPER, corner_radius=0)
        shell.pack(fill="both", expand=True)
        shell.rowconfigure(0, weight=1)
        shell.columnconfigure(0, weight=0)
        shell.columnconfigure(1, weight=0)
        shell.columnconfigure(2, weight=1)

        self._sidebar = ctk.CTkFrame(shell, width=252, corner_radius=0,
                                     fg_color=C_SIDEBAR)
        self._sidebar.grid(row=0, column=0, sticky="nsew")
        self._sidebar.grid_propagate(False)
        ctk.CTkFrame(shell, width=1, corner_radius=0,
                     fg_color=C_BORDER).grid(row=0, column=1, sticky="ns")

        main = ctk.CTkFrame(shell, fg_color=C_PAPER, corner_radius=0)
        main.grid(row=0, column=2, sticky="nsew")
        main.rowconfigure(2, weight=1)
        main.columnconfigure(0, weight=1)

        self._VIEW_META = {
            "source":   ("Quelle vorbereiten", "Disc oder ISO erkennen und Metadaten prüfen"),
            "titles":   ("Titel auswählen", "Reihenfolge, Sprachen und Ausgabe kontrollieren"),
            "ripping":  ("Aktiver Rip", "Fortschritt und technische Details"),
            "queue":    ("Warteschlange", "Aufträge sicher nacheinander ausführen"),
            "history":  ("Verlauf", "Abgeschlossene und geprüfte Rips"),
            "settings": ("Einstellungen", "Darstellung, Werkzeuge und Verhalten"),
        }
        self._views: dict = {}
        self._hdr_actions: dict = {}

        self._build_sidebar(self._sidebar)
        self._build_header(main)

        # Sichtbarer Hauptablauf nach Fluent-Prinzip: Navigation und fachlicher
        # Fortschritt sind getrennt. Klicks wechseln nur die Ansicht und lösen
        # niemals Scan/Rip oder Datenänderungen aus.
        self._workflow_wrap = ctk.CTkFrame(
            main, fg_color=C_PAPER, corner_radius=0)
        self._workflow_wrap.grid(row=1, column=0, sticky="ew")
        self._workflow = ultra.WorkflowStepper(
            self._workflow_wrap,
            callbacks={
                "source": lambda: self._show_view("source"),
                "selection": lambda: self._show_view("titles"),
                "ripping": lambda: self._show_view("ripping"),
            })
        self._workflow.pack(fill="x", padx=ultra_theme.S_24,
                            pady=(ultra_theme.S_8, ultra_theme.S_8))
        ctk.CTkFrame(self._workflow_wrap, height=1,
                     fg_color=C_BORDER_SOFT, corner_radius=0).pack(fill="x")
        self._workflow_state_cache = None

        self._views_wrap = ctk.CTkFrame(main, fg_color="transparent")
        self._views_wrap.grid(row=2, column=0, sticky="nsew")
        self._views_wrap.rowconfigure(0, weight=1)
        self._views_wrap.columnconfigure(0, weight=1)

        # Schneller gefuehlter Start: NUR die Quelle-Ansicht sofort bauen und
        # anzeigen; die restlichen fuenf Views zieht _build_remaining_views()
        # direkt danach gestaffelt nach (je eine pro Ereignisschleifen-Runde).
        self._build_view_source()
        self._current_view = ""
        self._show_view("source")
        # 150 ms Abstand: so laeuft der Nachbau NICHT mehr innerhalb von
        # customtkinters internem update() beim mainloop-Start (dort waere ein
        # fruehes Fenster-Schliessen heikel), sondern in der echten Schleife.
        self.after(150, self._build_remaining_views)

    def _build_remaining_views(self):
        """Baut die restlichen Views GESTAFFELT, nachdem das Fenster mit der
        Quelle-Ansicht bereits sichtbar ist. Erst wenn ALLES steht, starten
        die Start-Dienste (Crash-Recovery, Disc-Scan, Poll, Status-Schleife)
        – so trifft kein Callback auf ein noch nicht gebautes Widget."""
        builders = [self._build_view_titles, self._build_view_rip,
                    self._build_view_queue, self._build_view_history,
                    self._build_view_settings]

        def _step(i=0):
            try:
                if not self.winfo_exists():
                    return                  # Fenster wird gerade geschlossen
            except Exception:
                return
            try:
                if i < len(builders):
                    builders[i]()
                    # zwischen den Schritten zeichnen lassen (UI bleibt lebendig)
                    self.update_idletasks()
                    self.after(15, lambda: _step(i + 1))
                    return
                # Alles gebaut -> CTk-Flushes wiederherstellen, Nachzuegler
                # und Start-Dienste
                self._resume_ctk_flushes()
                # Jede nachgeladene View wird per ``grid`` zunächst zur
                # obersten Ebene. Die vor dem Lazy-Build gewählte Ansicht
                # deshalb explizit wieder nach vorn holen; sonst bleibt der
                # Arbeitsbereich sichtbar leer, obwohl die Source-Karte
                # vollständig gebaut ist.
                current = str(
                    getattr(self, "_current_view", "") or "source")
                selected = self._views.get(current)
                if selected is not None:
                    selected.tkraise()
                self.update_idletasks()     # EIN gesammelter Layout-Flush
                self._render_log()          # frueh gepufferte Log-Zeilen zeigen
                self._on_mode_change()      # Serie-Felder je nach Modus
                self.after(200, self._check_crash_recovery)
                self.after(500, self._start_scan)
                self.after(900, self._update_nav_state)
                self.after(5000, self._poll_drives)
                self.after(15000, self._watch_tick)
            except Exception:
                # Ein View-Bauer darf den Start nicht komplett verhindern –
                # Fehler landen im Fehler-Log (report_callback_exception).
                try:
                    log_error("Fehler beim Nachbau der Views (Schritt %d)" % i)
                except Exception:
                    pass
                try:
                    if i < len(builders):
                        self.after(10, lambda: _step(i + 1))
                except Exception:
                    pass

        _step()

    # ── Ultra-Shell: Sidebar ──────────────────────────────────────────────────

    def _build_sidebar(self, sb):
        inner = ctk.CTkFrame(sb, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=ultra_theme.S_16,
                   pady=(ultra_theme.S_16, ultra_theme.S_12))

        self._wordmark = ultra.wordmark(inner)
        self._wordmark.pack(fill="x", padx=ultra_theme.S_4,
                            pady=(ultra_theme.S_2, ultra_theme.S_20))

        self._nav = {}

        def nav(key, icon, text, cmd):
            nb = ultra.NavButton(inner, icon, text, cmd)
            nb.pack(fill="x", pady=ultra_theme.S_2)
            self._nav[key] = nb

        nav("source",  "◎", "Quelle",        lambda: self._show_view("source"))
        nav("titles",  "▤", "Titel",         lambda: self._show_view("titles"))
        nav("ripping", "✦", "Aktiver Rip",   lambda: self._show_view("ripping"))
        nav("queue",   "☰", "Warteschlange", lambda: self._show_view("queue"))
        nav("history", "◷", "Verlauf",       lambda: self._show_view("history"))

        ctk.CTkFrame(inner, fg_color="transparent").pack(fill="both", expand=True)

        nb = ultra.NavButton(inner, "⚙", "Einstellungen",
                            lambda: self._show_view("settings"))
        nb.pack(fill="x", pady=(2, 10))
        self._nav["settings"] = nb

        # ── Laufwerks-Karte (Design: Status-Punkt · Laufwerk · Disc-Label) ──
        card = ultra.card(inner)
        card.pack(fill="x")
        row1 = ctk.CTkFrame(card, fg_color="transparent")
        row1.pack(fill="x", padx=10, pady=(9, 2))
        self._drive_dot = tk.Canvas(row1, width=10, height=10,
                                    highlightthickness=0, bg=pick(C_CARD))
        self._drive_dot_id = self._drive_dot.create_oval(2, 2, 8, 8,
                                                         fill=pick(C_GRAY),
                                                         outline="")
        self._drive_dot.pack(side="left")
        ctk.CTkLabel(row1, text="Laufwerk", font=ultra.ui(10, "bold"),
                     text_color=C_INK2).pack(side="left", padx=(6, 0))
        ultra.subtle_button(row1, "Auswerfen", self._eject, width=88,
                           height=ultra_theme.CONTROL_HEIGHT_SM,
                           font_size=ultra_theme.TYPE_CAPTION).pack(side="right")

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=10, pady=(0, 9))
        self._disc_canvas = tk.Canvas(body, width=70, height=70,
                                      bg=self._theme_bg(), highlightthickness=0)
        self._disc_canvas.pack(side="left")
        self._disc_angle        = 0
        self._disc_anim_running = False
        self._disc_anim_after_id = None
        self._draw_disc(spinning=True)
        self._spin_disc()          # durchgehende Blu-ray-Animation

        drv = ctk.CTkFrame(body, fg_color="transparent")
        drv.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self._drive_var = ctk.StringVar(value="disc:0")
        drow = ctk.CTkFrame(drv, fg_color="transparent")
        drow.pack(fill="x", pady=(6, 0))
        self._drive_menu = ctk.CTkOptionMenu(
            drow, variable=self._drive_var, values=["disc:0"],
            localize_values=False, width=116,
            height=ultra_theme.CONTROL_HEIGHT_MD,
            corner_radius=7, fg_color=C_FIELD, button_color=C_ACCENT,
            button_hover_color=C_BLUE_H, text_color=C_INK,
            font=ultra.mono(10), dropdown_fg_color=C_PAPER,
            dropdown_text_color=C_INK, dropdown_hover_color=C_ACCENT_SOFT,
            command=self._on_drive_change)
        self._drive_menu.pack(side="left", fill="x", expand=True)
        # Scan-Knopf DIREKT in der Laufwerks-Zeile: das oben gewaehlte Laufwerk
        # bzw. die gewaehlte ISO selbst einlesen. Ersetzt den frueheren
        # „Keine Disc – ISO oeffnen?"-Popup: kein Nachfragen mehr, der Nutzer
        # scannt selbst, wann er will.
        self._btn_drive_scan = ultra.ghost_button(
            drow, "Scannen", self._start_scan, width=96,
            height=ultra_theme.CONTROL_HEIGHT_MD,
            font_size=ultra_theme.TYPE_CAPTION)
        self._btn_drive_scan.pack(side="left", padx=(6, 0))
        self._lbl_drive_disc = ctk.CTkLabel(drv, text="Keine Disc",
                                            font=ultra.mono(9),
                                            text_color=C_INK2, anchor="w")
        self._lbl_drive_disc.pack(fill="x", pady=(4, 0))

    # ── Ultra-Shell: Header ───────────────────────────────────────────────────

    def _build_header(self, parent):
        h = ctk.CTkFrame(parent, height=80, fg_color=C_PAPER, corner_radius=0)
        h.grid(row=0, column=0, sticky="ew")
        h.grid_propagate(False)
        h.columnconfigure(2, weight=1)

        self._btn_back = ultra.UltraButton(
            h, variant="subtle", text="‹  Zurück", width=92,
            height=ultra_theme.CONTROL_HEIGHT_MD,
            font=ultra.body("bold"),
            command=lambda: self._show_view("source"))
        self._btn_back.grid(row=0, column=0, padx=(ultra_theme.S_24, 0),
                            pady=ultra_theme.S_20)
        self._btn_back.grid_remove()

        tt = ctk.CTkFrame(h, fg_color="transparent")
        tt.grid(row=0, column=1, sticky="w", padx=(ultra_theme.S_16, 0),
                pady=ultra_theme.S_12)
        self._lbl_view_title = ctk.CTkLabel(tt, text="Quelle",
                                            font=ultra.subtitle(),
                                            text_color=C_INK_HEAD, anchor="w")
        self._lbl_view_title.pack(anchor="w")
        self._lbl_view_sub = ctk.CTkLabel(tt, text="",
                                          font=ultra.caption_font(),
                                          text_color=C_INK2, anchor="w")
        self._lbl_view_sub.pack(anchor="w")

        right = ctk.CTkFrame(h, fg_color="transparent")
        right.grid(row=0, column=3, sticky="e", padx=(0, ultra_theme.S_24))
        # Aktivitaets-Anzeige laufender Hintergrund-Pruefungen (Vorschau-Kette,
        # Anker, Inhaltspruefung) – den Text setzt _update_nav_state.
        self._hdr_activity = ctk.CTkLabel(right, text="",
                                          font=ultra.caption_font("bold"),
                                          text_color=C_ACCENT_INK)
        self._hdr_activity.pack(side="left", padx=(0, 10))
        self._hdr_slot = ctk.CTkFrame(right, fg_color="transparent")
        self._hdr_slot.pack(side="left")

        # Persistent: Stopp (Scan & Rip sind aus jeder View abbrechbar) + Menü
        self._btn_stop = ultra.UltraButton(
            right, variant="danger", text="■  Stopp", width=96,
            height=ultra_theme.CONTROL_HEIGHT_MD, state="disabled",
            font=ultra.body("bold"), command=self._stop_rip)
        self._btn_stop.pack(side="left", padx=(8, 0))

        self._btn_dark = ultra.UltraButton(
            right, variant="subtle",
            text="☀  Hell" if ctk.get_appearance_mode() == "Dark" else "◐  Dunkel",
            width=104, height=ultra_theme.CONTROL_HEIGHT_MD,
            font=ultra.caption_font("bold"), command=self._toggle_dark)
        self._btn_dark.pack(side="left", padx=(8, 0))

        self._btn_menu = ultra.UltraButton(
            right, variant="secondary", text="⋯  Werkzeuge", width=122,
            height=ultra_theme.CONTROL_HEIGHT_MD,
            font=ultra.caption_font("bold"), command=self._post_app_menu)
        self._btn_menu.pack(side="left", padx=(8, 0))

        # 1px-Trennlinie unter dem Header
        ctk.CTkFrame(h, height=1, fg_color=C_BORDER_SOFT,
                     corner_radius=0).place(relx=0, rely=1.0, relwidth=1.0,
                                            anchor="sw")

    def _post_app_menu(self):
        """Öffnet das Werkzeuge-Menü (alle Datei/Disc/Tools/VLC-Funktionen)."""
        try:
            w = self._btn_menu
            x = w.winfo_rootx() + w.winfo_width()
            y = w.winfo_rooty() + w.winfo_height() + 4
            self._app_menu.tk_popup(x - 240, y)
        finally:
            try:
                self._app_menu.grab_release()
            except Exception:
                pass

    # ── Ultra-Shell: View-Umschaltung & Status ───────────────────────────────

    def _show_view(self, name: str):
        if name not in self._views:
            return
        self._current_view = name
        # Unsichtbare Views aus der Geometrie nehmen (grid_remove): alle sechs
        # Views liegen in derselben Grid-Zelle uebereinander, und beim Fenster-
        # Vergroessern layoutet tk sonst JEDE davon bei jedem Pixel neu, obwohl
        # nur eine zu sehen ist. Das machte das Resizen traege und flackernd.
        # grid() stellt die gemerkten Grid-Optionen unveraendert wieder her.
        for k, v in self._views.items():
            if k == name:
                v.grid()
            else:
                v.grid_remove()
        self._views[name].tkraise()
        title, sub = self._VIEW_META.get(name, (name, ""))
        self._lbl_view_title.configure(text=title)
        self._lbl_view_sub.configure(text=sub)
        for k, nb in self._nav.items():
            nb.set_active(k == name)
        for fr in self._hdr_actions.values():
            fr.pack_forget()
        fr = self._hdr_actions.get(name)
        if fr is not None:
            fr.pack(side="left")
        if name == "titles":
            self._btn_back.grid()
            # Details-Panel auffrischen (TMDB-Abgleich kann sich geaendert haben)
            try:
                self._render_meta_details()
            except Exception:
                pass
        else:
            self._btn_back.grid_remove()
        if name == "history":
            self._render_history()
        if name == "settings":
            self._rebuild_settings_panel()
        self._update_workflow_stepper()

    def _update_workflow_stepper(self):
        """Aktualisiert den sichtbaren Drei-Schritt-Ablauf ohne Fachlogik.
        Queue/Verlauf/Einstellungen sind Werkbereiche außerhalb des linearen
        Rip-Ablaufs; dort wird der Stepper ausgeblendet. Wirft nie."""
        try:
            wrap = getattr(self, "_workflow_wrap", None)
            stepper = getattr(self, "_workflow", None)
            if wrap is None or stepper is None:
                return
            view = str(getattr(self, "_current_view", "") or "")
            if view not in ("source", "titles", "ripping"):
                wrap.grid_remove()
                return
            wrap.grid()
            has_titles = len(getattr(self, "_title_order", []) or []) >= 1
            scanning = bool(
                (getattr(self, "_scan_thread", None)
                 and self._scan_thread.is_alive())
                or getattr(self, "_iso_mount_running", False))
            ripping = bool(getattr(self, "_ripping", False))
            confidence = str(getattr(
                self, "_order_confidence", "ungeprueft") or "ungeprueft")

            if scanning or view == "source":
                source_state = "current"
            elif has_titles:
                source_state = "completed"
            else:
                # Eine direkt geoeffnete Titel-/Rip-Ansicht ohne Scan-Ergebnis
                # darf den gesamten Ablauf nicht als inaktiv darstellen.
                source_state = "attention"
            if not has_titles:
                selection_state = "disabled"
            elif confidence == "unsicher":
                selection_state = "attention"
            elif view == "titles":
                selection_state = "current"
            elif view == "ripping" or ripping:
                selection_state = "completed"
            else:
                # Gefundene Titel sind noch keine vom Nutzer gepruefte Auswahl.
                # Beim Zurueckkehren zur Quelle bleibt der naechste Schritt
                # deshalb als notwendige Pruefung sichtbar und anklickbar.
                selection_state = "attention"
            # Der letzte Schritt ist erst nach einem belegten Abschluss wirklich
            # ``completed``. Vor dem Start waere das gruen markierte
            # "Abgeschlossen" sachlich falsch; der Rip-CTA in der Titelauswahl
            # bleibt der eindeutige Einstieg.
            if ripping:
                ripping_state = "current"
            elif bool(getattr(self, "_workflow_rip_completed", False)):
                ripping_state = "completed"
            else:
                ripping_state = "disabled"
            state = (source_state, selection_state, ripping_state)
            if state == getattr(self, "_workflow_state_cache", None):
                return
            if stepper.update_states(state):
                # Erst ein bestaetigtes Render-Ergebnis cachen; bei einem
                # transienten Tk-Fehler wird derselbe Zustand erneut versucht.
                self._workflow_state_cache = state
        except Exception:
            pass

    def _set_source_info(self, severity, title, message, *,
                         action_text="", action=None, dismissible=False):
        """Zeigt/aktualisiert die Inline-Infoleiste der Quellenansicht.
        Fehlende/früh noch nicht gebaute Widgets werden ignoriert. Wirft nie."""
        try:
            bar = getattr(self, "_source_info", None)
            if bar is None:
                return False
            bar.set_message(
                severity=severity, title=title, message=message,
                action_text=action_text, action=action,
                dismissible=dismissible)
            if not bar.winfo_manager():
                before = getattr(self, "_source_hero", None)
                if before is not None:
                    bar.pack(fill="x", pady=(4, 12), before=before)
                else:
                    bar.pack(fill="x", pady=(4, 12))
            else:
                bar.pack_configure(fill="x", pady=(4, 12))
            return True
        except Exception:
            return False

    def _begin_source_activity(
            self, drive_value, generation, title, detail="",
            *, accepted_token=""):
        """Start one source-bound visual operation on the Tk thread."""
        try:
            serial = int(getattr(
                self, "_source_activity_serial", 0) or 0) + 1
            context = _SourceActivityContext(
                serial=serial, generation=int(generation),
                drive_value=str(drive_value or ""),
                accepted_token=str(accepted_token or ""))
            self._source_activity_serial = serial
            self._source_activity_context = context
            self._source_activity_active = True
            self._source_activity_text = str(title or "Quellenprüfung")
            widget = getattr(self, "_source_progress", None)
            if widget is not None:
                widget.set_status(
                    title=str(title or "Quellenprüfung"),
                    detail=detail or "", progress=None, state="running")
            header = getattr(self, "_hdr_activity", None)
            if header is not None:
                header.configure(text=self._source_activity_text)
            return context
        except Exception:
            return None

    def _set_source_activity(
            self, context, title, detail="", progress=None,
            state="running") -> bool:
        """Apply one already marshalled worker update if its source is current."""
        try:
            if not _source_activity_context_matches(self, context):
                return False
            fraction = ultra.UltraProgressStatus._fraction(progress)
            clean_title = str(title or "Quellenprüfung")
            header_text = clean_title
            if fraction is not None:
                header_text += f" · {int(round(fraction * 100))} %"
            self._source_activity_active = (
                ultra.normalize_source_progress_state(state) == "running")
            self._source_activity_text = (
                header_text if self._source_activity_active else "")
            widget = getattr(self, "_source_progress", None)
            if widget is not None and not widget.set_status(
                    title=clean_title, detail=detail or "",
                    progress=fraction, state=state):
                return False
            header = getattr(self, "_hdr_activity", None)
            if header is not None:
                header.configure(text=self._source_activity_text)
            return True
        except Exception:
            return False

    def _post_source_activity(
            self, context, title, detail="", progress=None,
            state="running") -> bool:
        """Queue a source update from any worker without touching widgets."""
        try:
            self.after(
                0, lambda c=context, t=title, d=detail, p=progress, s=state:
                RipperApp._set_source_activity(
                    self,
                    c, t, detail=d, progress=p, state=s))
            return True
        except BaseException:
            return False

    def _retire_source_activity(
            self, context, title, detail="", state="warning") -> bool:
        """Close only the still-owned visual slot, even after source expiry."""
        try:
            if (not isinstance(context, _SourceActivityContext)
                    or getattr(
                        self, "_source_activity_context", None) != context):
                return False
            widget = getattr(self, "_source_progress", None)
            rendered = True
            if widget is not None:
                rendered = bool(widget.set_status(
                    title=str(title or "Quellenprüfung"),
                    detail=detail or "", progress=None, state=state))
            self._source_activity_active = False
            self._source_activity_text = ""
            self._source_activity_context = None
            header = getattr(self, "_hdr_activity", None)
            if header is not None:
                header.configure(text="")
            return rendered
        except Exception:
            try:
                if getattr(
                        self, "_source_activity_context", None) == context:
                    self._source_activity_context = None
                    self._source_activity_active = False
                    self._source_activity_text = ""
            except Exception:
                pass
            return False

    def _hold_source_activity(
            self, context, title, detail="", progress=None) -> bool:
        """Keep an owned teardown visible even after its source went stale.

        Source replacement may invalidate the accepted binding while Windows
        still has to dismount a virtual drive.  This owner-only update cannot
        overwrite a newer operation, but keeps the old operation visibly busy
        until its cleanup barrier has actually completed.
        """
        try:
            if (not isinstance(context, _SourceActivityContext)
                    or getattr(
                        self, "_source_activity_context", None) != context):
                return False
            fraction = ultra.UltraProgressStatus._fraction(progress)
            clean_title = str(title or "Quellenprüfung")
            header_text = clean_title
            if fraction is not None:
                header_text += f" · {int(round(fraction * 100))} %"
            widget = getattr(self, "_source_progress", None)
            if widget is not None and not widget.set_status(
                    title=clean_title, detail=detail or "",
                    progress=fraction, state="running"):
                return False
            self._source_activity_active = True
            self._source_activity_text = header_text
            header = getattr(self, "_hdr_activity", None)
            if header is not None:
                header.configure(text=header_text)
            return True
        except Exception:
            return False

    def _finish_source_activity(
            self, context, title, detail="", state="complete") -> bool:
        """Finish exactly one operation; delayed callbacks become stale."""
        try:
            if not _source_activity_context_matches(self, context):
                return False
            return RipperApp._retire_source_activity(
                self, context, title, detail=detail, state=state)
        except Exception:
            return False

    def _iso_hash_progress_callback(self, context, title):
        """Create a throttled, source-bound callback for a full ISO read."""
        started = time.monotonic()
        last = {"time": -1.0}

        def _observe(done, total, _phase):
            try:
                now = time.monotonic()
                final = (
                    isinstance(done, int) and not isinstance(done, bool)
                    and isinstance(total, int) and not isinstance(total, bool)
                    and total >= 0 and done == total)
                initial = done == 0
                if (not initial and not final
                        and now - float(last["time"]) < 0.2):
                    return
                last["time"] = now
                fraction, detail = _iso_progress_view(
                    done, total, now - started)
                RipperApp._post_source_activity(
                    self,
                    context, title, detail=detail,
                    progress=fraction, state="running")
            except BaseException:
                pass

        return _observe

    def _update_nav_state(self):
        """Zyklische Aktualisierung: Sidebar-Badges, Laufwerkskarte, Kennzahlen,
        Titel-Zusammenfassung und grosse Rip-Prozentanzeige. Greift NICHT in die
        Ablauflogik ein – liest nur den aktuellen Zustand."""
        try:
            n = len(self._title_order)
            self._nav["titles"].set_badge(str(n) if n else None)
            bp = getattr(self, "_batch_panel", None)
            q = bp.queue_count() if bp is not None else 0
            self._nav["queue"].set_badge(str(q) if q else None)
            self._nav["ripping"].set_dot(bool(self._ripping))

            # Kennzahlen (Quelle)
            self._stat_titles.configure(text=str(n) if n else "0")
            try:
                self._stat_size.configure(text=self._compute_disc_size())
            except Exception:
                pass
            drv = self._drive_var.get()
            if drv.startswith("iso:"):
                self._stat_drive.configure(text="ISO")
            elif drv.startswith("folder:"):
                self._stat_drive.configure(text="Ordner")
            elif self._disc_letter:
                self._stat_drive.configure(text=f"{self._disc_letter}:")
            else:
                self._stat_drive.configure(text=drv.replace("disc:", "LW "))

            # Laufwerkskarte
            scanning = bool(
                (self._scan_thread and self._scan_thread.is_alive())
                or getattr(self, "_iso_mount_running", False))
            color = C_ACCENT if scanning else (C_SUCCESS if self._titles
                                               else pick(C_GRAY))
            self._drive_dot.itemconfigure(self._drive_dot_id, fill=color)
            raw_disc = (self._disc_name or "").strip()
            disc = raw_disc or "Keine Disc"
            self._lbl_drive_disc.configure(
                text=disc[:24] + ("…" if len(disc) > 24 else ""),
                localize=not bool(raw_disc))

            # Titel-Zusammenfassung (Sticky-Leiste)
            try:
                sel = self._cb_title.get() or "—"
            except Exception:
                sel = "—"
            self._sum_sel.configure(
                text=sel[:70] + ("…" if len(sel) > 70 else ""),
                localize=sel.rstrip().endswith("◀ Hauptfilm"))

            # Aktiver Rip: grosse Prozent + Statuszeile
            try:
                pct = int(round(self._progressbar.get() * 100))
            except Exception:
                pct = 0
            self._lbl_rip_pct.configure(text=f"{pct}%")
            if self._ripping:
                state = "Rip läuft"
            elif scanning:
                state = "Disc wird analysiert"
            else:
                state = "Bereit"
            self._lbl_rip_state.configure(text=state)

            # Laufende Hintergrund-Pruefungen im Header anzeigen
            if getattr(self, "_source_activity_active", False):
                act = str(
                    getattr(self, "_source_activity_text", "") or "")
            else:
                act = str(getattr(self, "_activity_text", "") or "")
                if not getattr(self, "_tvid_running", False):
                    act = ""
            self._hdr_activity.configure(text=act)

            # Reihenfolge-Ampel in der Titel-Ansicht auffrischen
            self._update_order_chip()
            self._update_workflow_stepper()
        except Exception:
            pass
        self.after(700, self._update_nav_state)

    def _compute_disc_size(self) -> str:
        """TATSAECHLICHE Groesse der Quelle fuer die Kennzahl „Disc-Größe“.

        Wichtig: die Summe aller Titel-Groessen waere FALSCH – Blu-ray-Playlists
        teilen sich m2ts-Segmente (Play-All enthaelt z.B. alle Episoden noch
        einmal), dieselben Daten wuerden mehrfach gezaehlt und die Anzeige laege
        weit ueber der echten ISO-/Disc-Groesse.

        Reihenfolge: ISO-Dateigroesse -> Volume-Groesse des Laufwerks ->
        groesster Einzeltitel als Untergrenze. Gecacht, damit die Statusschleife
        nicht staendig aufs (optische) Laufwerk zugreift. Wirft nie."""
        try:
            drv = self._drive_var.get()
            key = (drv, self._disc_letter, len(self._titles))
            cache = getattr(self, "_disc_size_cache", None)
            if cache and cache[0] == key:
                return cache[1]

            text = "–"
            if drv.startswith("iso:"):
                p = Path(drv[4:])
                if p.is_file():
                    text = format_size(p.stat().st_size)
            elif self._disc_letter:
                try:
                    import shutil
                    total = shutil.disk_usage(f"{self._disc_letter}:\\").total
                    if total > 0:
                        text = format_size(total)
                except Exception:
                    pass
            if text == "–" and self._titles:
                mx = max((t.size_bytes or 0) for t in self._titles.values())
                if mx:
                    text = "≥ " + format_size(mx)

            self._disc_size_cache = (key, text)
            return text
        except Exception:
            return "–"

    # ── Profile (Schnellzugriff in „Quelle") ─────────────────────────────────

    def _preset_names(self):
        names, _localized = self._preset_choices()
        return names

    def _preset_choices(self):
        try:
            from ..core import presets as P
            custom = P.load_presets(cfg_mod.APP_DIR / "presets.json")
            names = P.list_presets(P.merged(custom)) or ["–"]
            localized = set(P.BUILTIN_PRESETS) - set(custom)
            return names, localized
        except Exception:
            return ["–"], set()

    def _on_preset_selected(self, name):
        """Zeigt unter der Profil-Auswahl im Klartext, WAS das Profil einstellt
        (die Namen allein sagen nicht alles). Wirft nie."""
        try:
            from ..core import presets as P
            lbl = getattr(self, "_lbl_preset_info", None)
            if lbl is None:
                return
            info = P.describe_preset(name)
            if not info and name and name != "–":
                # benutzerdefiniertes Profil: die geaenderten Schluessel zeigen
                store = P.merged(P.load_presets(cfg_mod.APP_DIR / "presets.json"))
                pr = P.get_preset(store, name)
                if pr:
                    info = "Eigenes Profil · setzt: " + ", ".join(sorted(pr))
            lbl.configure(text=info)
        except Exception:
            pass

    def _apply_quick_preset(self):
        name = self._preset_var.get()
        if not name or name == "–":
            return
        try:
            from ..core import presets as P
            store  = P.merged(P.load_presets(cfg_mod.APP_DIR / "presets.json"))
            preset = P.get_preset(store, name)
            if not preset:
                return
            name = P.resolve_name(name)     # alte Namen auf neue mappen
            self._cfg = P.apply_preset(self._cfg, preset)
            self._cfg["LastPreset"] = name
            save_config(self._cfg)
            # Modus aus dem Profil in die Oberflaeche uebernehmen
            if "LastMode" in preset:
                self._mode.set(preset["LastMode"])
                self._on_mode_change()
            info = P.describe_preset(name)
            self._log(f"Profil „{name}“ angewendet."
                      + (f" – {info}" if info else ""), "DarkCyan")
        except Exception as e:
            self._log(f"Profil konnte nicht angewendet werden: {e}", "Red")

    # ── View: Quelle ─────────────────────────────────────────────────────────

    def _build_view_source(self):
        view = ctk.CTkFrame(self._views_wrap, fg_color="transparent")
        view.grid(row=0, column=0, sticky="nsew")
        self._views["source"] = view

        scroll = ctk.CTkScrollableFrame(view, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=ultra_theme.S_24,
                    pady=(ultra_theme.S_8, ultra_theme.S_12))

        # Verbindliche, nicht blockierende Zustandsmeldung. Sie ergänzt die
        # kompakte Hero-Zeile und ersetzt Scan-Fehler-Popups durch eine klare
        # nächste Aktion im Arbeitsbereich.
        self._source_info = ultra.UltraInfoBar(
            scroll, severity="info", title="Quelle",
            message="", action_text="", dismissible=False)
        self._source_info.pack(fill="x", pady=(4, 12))
        self._source_info.pack_forget()

        # ── Hero-Karte: Cover + Disc-Infos + Kennzahlen + Modus ─────────────
        hero = ultra.card(scroll, radius=18)
        self._source_hero = hero
        hero.pack(fill="x", pady=(4, 12))
        hw = ctk.CTkFrame(hero, fg_color="transparent")
        hw.pack(fill="x", padx=ultra_theme.S_20, pady=ultra_theme.S_20)

        cov = ctk.CTkFrame(hw, fg_color=C_CARD2, corner_radius=13,
                           border_width=1, border_color=C_BORDER,
                           width=140, height=203)
        cov.pack(side="left", anchor="n")
        cov.pack_propagate(False)
        self._cover_label = ctk.CTkLabel(cov, text="VIA TMDB", width=132,
                                         height=196, font=ultra.ui(10, "bold"),
                                         text_color=C_MUTED)
        self._cover_label.pack(expand=True, padx=3, pady=3)

        info = ctk.CTkFrame(hw, fg_color="transparent")
        info.pack(side="left", fill="both", expand=True, padx=(18, 0))

        self._lbl_disc_status = ctk.CTkLabel(info, text="Warte auf Disc...",
                                             font=ultra.caption_font("bold"),
                                             text_color=C_ACCENT_INK, anchor="w")
        self._lbl_disc_status.pack(anchor="w")
        self._lbl_disc_name = ctk.CTkLabel(info, text="Keine Disc",
                                           font=ultra.title(),
                                           text_color=C_INK_HEAD, anchor="w",
                                           wraplength=620, justify="left")
        self._lbl_disc_name.pack(anchor="w", pady=(0, 8))

        self._source_progress = ultra.UltraProgressStatus(
            info, title_text="Quellenprüfung",
            detail="Bereit zum sicheren Einlesen einer Disc, ISO oder eines Ordners.",
            progress=0.0, state="idle")
        self._source_progress.pack(fill="x", pady=(2, 10))

        stats = ctk.CTkFrame(info, fg_color="transparent")
        stats.pack(anchor="w", pady=(2, 0))
        f1, self._stat_titles = ultra.stat_cell(stats, "Titel gefunden", "0")
        f1.pack(side="left")
        ultra.vdivider(stats).pack(side="left", fill="y", padx=16)
        f2, self._stat_size = ultra.stat_cell(stats, "Disc-Größe", "–")
        f2.pack(side="left")
        ultra.vdivider(stats).pack(side="left", fill="y", padx=16)
        f3, self._stat_drive = ultra.stat_cell(stats, "Laufwerk", "–")
        f3.pack(side="left")

        seg_row = ctk.CTkFrame(info, fg_color="transparent")
        seg_row.pack(anchor="w", fill="x", pady=(14, 0))
        ctk.CTkLabel(seg_row, text="Medientyp",
                     font=ultra.caption_font("bold"),
                     text_color=C_MUTED).pack(anchor="w")
        self._mode_seg = ctk.CTkSegmentedButton(
            seg_row, values=["Film", "Serie", "Anime"],
            variable=self._mode,
            command=lambda _v: self._on_mode_change(),
            height=ultra_theme.CONTROL_HEIGHT_MD, corner_radius=10,
            font=ultra.body("bold"),
            fg_color=C_CARD2,
            text_color=C_INK,
            unselected_color=C_CARD2, unselected_hover_color=C_HOVER,
            selected_color=ultra_theme.C_ACCENT_BORDER,
            selected_hover_color=ultra_theme.C_ACCENT_SOFT)
        self._mode_seg.pack(side="left")
        self._mode_state_label = ultra.chip(
            seg_row, f"✓ Ausgewählt: {self._mode.get()}",
            variant="accent", font_size=11)
        self._mode_state_label.pack(side="left", padx=(10, 0))

        # ── Titel & Metadaten ───────────────────────────────────────────────
        ultra.section_label(scroll, "Titel & Metadaten").pack(
            anchor="w", padx=4, pady=(6, 4))
        meta_card = ultra.card(scroll)
        meta_card.pack(fill="x", pady=(0, 12))
        meta = ctk.CTkFrame(meta_card, fg_color="transparent")
        meta.pack(fill="x", padx=14, pady=12)
        meta.columnconfigure(1, weight=1)

        ctk.CTkLabel(meta, text="Name", font=ultra.ui(12), text_color=C_INK2
                     ).grid(row=0, column=0, sticky="w", padx=(0, 12), pady=4)
        name_row = ctk.CTkFrame(meta, fg_color="transparent")
        name_row.grid(row=0, column=1, sticky="ew", pady=3)
        name_row.columnconfigure(0, weight=1)
        self._txt_name = ultra.text_field(
            name_row, placeholder_text="Filmtitel / Serienname")
        self._txt_name.grid(row=0, column=0, sticky="ew")
        self._btn_tmdb_film = ultra.UltraButton(
            name_row, variant="secondary", text="TMDB durchsuchen", width=156,
            height=ultra_theme.CONTROL_HEIGHT_MD, font=ultra.body("bold"),
            command=self._fetch_tmdb_film)
        self._btn_tmdb_film.grid(row=0, column=1, padx=(6, 0))

        ctk.CTkLabel(meta, text="Jahr", font=ultra.ui(12), text_color=C_INK2
                     ).grid(row=1, column=0, sticky="w", padx=(0, 12), pady=4)
        year_row = ctk.CTkFrame(meta, fg_color="transparent")
        year_row.grid(row=1, column=1, sticky="ew", pady=3)
        self._txt_year = ultra.text_field(year_row, placeholder_text="2024",
                                         width=88)
        self._txt_year.pack(side="left")
        ultra.subtle_button(year_row, "Vom Disc-Namen übernehmen",
                           self._auto_fill_from_disc, width=210,
                           height=ultra_theme.CONTROL_HEIGHT_MD,
                           font_size=ultra_theme.TYPE_CAPTION).pack(
                               side="left", padx=(ultra_theme.S_8, 0))

        # Staffel / Ep / Disc (Serie) – gleiche Zeile wie Jahr
        self._serie_frame = ctk.CTkFrame(year_row, fg_color="transparent")
        self._serie_frame.pack(side="left", padx=(16, 0))
        ctk.CTkLabel(self._serie_frame, text="Staffel:", font=ultra.ui(12),
                     text_color=C_INK2).pack(side="left", padx=6)
        self._txt_staffel = ultra.text_field(
            self._serie_frame, textvariable=self._staffel, width=56)
        self._txt_staffel.pack(side="left")
        ctk.CTkLabel(self._serie_frame, text="Episode:", font=ultra.ui(12),
                     text_color=C_INK2).pack(side="left", padx=(12, 4))
        self._txt_ep = ultra.text_field(
            self._serie_frame, textvariable=self._ep, width=56)
        self._txt_ep.pack(side="left")
        ctk.CTkLabel(self._serie_frame, text="Disc:", font=ultra.ui(12),
                     text_color=C_INK2).pack(side="left", padx=(12, 4))
        self._txt_disc = ultra.text_field(
            self._serie_frame, textvariable=self._disc_num, width=56)
        self._txt_disc.pack(side="left")

        # Episodentitel
        self._lbl_ep_title = ctk.CTkLabel(meta, text="EP-Titel",
                                          font=ultra.ui(12), text_color=C_INK2)
        self._lbl_ep_title.grid(row=3, column=0, sticky="w", padx=(0, 12), pady=4)
        self._ep_title_row = ctk.CTkFrame(meta, fg_color="transparent")
        self._ep_title_row.grid(row=3, column=1, sticky="ew", pady=4)
        self._ep_title_row.columnconfigure(0, weight=1)
        self._txt_ep_title = ultra.text_field(
            self._ep_title_row, placeholder_text="Optionaler Episodentitel")
        self._txt_ep_title.grid(row=0, column=0, sticky="ew")
        self._btn_ep_load = ultra.UltraButton(
            self._ep_title_row, variant="secondary",
            text="Episodentitel laden", width=176,
            height=ultra_theme.CONTROL_HEIGHT_MD, font=ultra.body("bold"),
            command=self._fetch_tmdb_series)
        self._btn_ep_load.grid(row=0, column=1, padx=(6, 0))

        self._lbl_tmdb_status = ctk.CTkLabel(meta, text="", text_color=C_INK2,
                                             font=ultra.ui(11), anchor="w",
                                             wraplength=560, justify="left")
        self._lbl_tmdb_status.grid(row=4, column=0, columnspan=2,
                                   sticky="ew", pady=2)

        # Binds für Pfad-Vorschau
        for w in (self._txt_name, self._txt_year, self._txt_ep_title):
            w.bind("<KeyRelease>", lambda e: self._update_preview())
        self._mode.trace_add("write", lambda *_: self._update_preview())
        self._ep.trace_add("write",   lambda *_: (self._update_ep_title(),
                                                  self._update_preview()))
        self._staffel.trace_add("write", lambda *_: self._update_preview())

        # ── Info-Karten: Ausgabeordner · Profil ────────────────────────────
        cards = ctk.CTkFrame(scroll, fg_color="transparent")
        cards.pack(fill="x")
        cards.columnconfigure(0, weight=3)
        cards.columnconfigure(1, weight=2)

        out_card = ultra.card(cards)
        out_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        ultra.section_label(out_card, "Ausgabeordner").pack(anchor="w", padx=14,
                                                           pady=(10, 2))
        out_row = ctk.CTkFrame(out_card, fg_color="transparent")
        out_row.pack(fill="x", padx=14, pady=(0, 12))
        out_row.columnconfigure(0, weight=1)
        self._txt_out = ultra.text_field(out_row,
                                        placeholder_text=r"D:\Media\Ultra",
                                        font=ultra.mono(ultra_theme.TYPE_CAPTION))
        self._txt_out.grid(row=0, column=0, sticky="ew")
        self._txt_out.insert(0, self._cfg.get("OutputFolder", ""))
        ultra.ghost_button(out_row, "Wählen …", self._browse_out, width=104,
                          height=ultra_theme.CONTROL_HEIGHT_MD,
                          font_size=ultra_theme.TYPE_CAPTION).grid(
                              row=0, column=1, padx=(ultra_theme.S_8, 0))

        prof_card = ultra.card(cards)
        prof_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        ultra.section_label(prof_card, "Profil").pack(anchor="w", padx=14,
                                                     pady=(10, 2))
        prow = ctk.CTkFrame(prof_card, fg_color="transparent")
        prow.pack(fill="x", padx=14, pady=(0, 4))
        prow.columnconfigure(0, weight=1)
        try:
            from ..core.presets import resolve_name as _p_resolve
            _last = _p_resolve(self._cfg.get("LastPreset", ""))
        except Exception:
            _last = self._cfg.get("LastPreset", "")
        _preset_names, _localized_presets = self._preset_choices()
        self._preset_var = ctk.StringVar(value=_last or "–")
        self._preset_menu = ctk.CTkOptionMenu(
            prow, variable=self._preset_var, values=_preset_names,
            localize_values=_localized_presets,
            height=ultra_theme.CONTROL_HEIGHT_MD, corner_radius=8,
            fg_color=C_FIELD,
            button_color=C_ACCENT, button_hover_color=C_BLUE_H,
            text_color=C_INK, font=ultra.ui(12),
            dropdown_fg_color=C_PAPER, dropdown_text_color=C_INK,
            dropdown_hover_color=C_ACCENT_SOFT,
            command=self._on_preset_selected)
        self._preset_menu.grid(row=0, column=0, sticky="ew")
        ultra.ghost_button(prow, "Anwenden", self._apply_quick_preset,
                          width=104, height=ultra_theme.CONTROL_HEIGHT_MD,
                          font_size=ultra_theme.TYPE_CAPTION).grid(
                              row=0, column=1, padx=(ultra_theme.S_8, 0))
        # Klartext: WAS stellt das gewaehlte Profil ein? (statt Namensraetsel)
        self._lbl_preset_info = ctk.CTkLabel(
            prof_card, text="", anchor="w", justify="left", wraplength=360,
            font=ultra.ui(10), text_color=C_MUTED)
        self._lbl_preset_info.pack(fill="x", padx=14, pady=(0, 10))
        self._on_preset_selected(self._preset_var.get())

        # Pfad-Vorschau
        self._lbl_preview = ctk.CTkLabel(scroll, text="", text_color=C_MUTED,
                                         font=ultra.mono(9), anchor="w",
                                         wraplength=780, justify="left")
        self._lbl_preview.pack(fill="x", padx=4, pady=(8, 4))

        # Header-Aktionen: eine klare Hauptaktion; Auswerfen bleibt dauerhaft
        # in der Laufwerkskarte erreichbar.
        fr = ctk.CTkFrame(self._hdr_slot, fg_color="transparent")
        self._hdr_actions["source"] = fr
        self._btn_iso = ultra.ghost_button(
            fr, "ISO öffnen", self._open_iso, width=112,
            height=ultra_theme.CONTROL_HEIGHT_MD)
        self._btn_iso.pack(side="left")
        self._btn_scan = ultra.primary_button(
            fr, "Titel einlesen", self._start_scan, width=144,
            height=ultra_theme.CONTROL_HEIGHT_MD)
        self._btn_scan.pack(side="left", padx=(8, 0))

    # ── View: Titel-Auswahl ──────────────────────────────────────────────────

    def _build_view_titles(self):
        view = ctk.CTkFrame(self._views_wrap, fg_color="transparent")
        view.grid(row=0, column=0, sticky="nsew")
        self._views["titles"] = view
        view.rowconfigure(0, weight=1)
        view.columnconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(view, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew",
                    padx=ultra_theme.S_24, pady=(ultra_theme.S_8, 0))

        # Werkzeug-Zeile (Vorschau · Folge verschieben · alle Titel)
        tools = ctk.CTkFrame(scroll, fg_color="transparent")
        tools.pack(fill="x", pady=(4, 8))
        ultra.ghost_button(tools, "🖼  Vorschau", self._preview_thumb,
                          width=120, height=ultra_theme.CONTROL_HEIGHT_MD,
                          font_size=ultra_theme.TYPE_CAPTION).pack(side="left")
        ultra.ghost_button(tools, "▲", lambda: self._move_title(-1),
                          width=44, height=ultra_theme.CONTROL_HEIGHT_MD,
                          font_size=ultra_theme.TYPE_CAPTION).pack(
                              side="left", padx=(8, 0))
        ultra.ghost_button(tools, "▼", lambda: self._move_title(1),
                          width=44, height=ultra_theme.CONTROL_HEIGHT_MD,
                          font_size=ultra_theme.TYPE_CAPTION).pack(
                              side="left", padx=(4, 0))
        ctk.CTkLabel(tools, text="Folge verschieben", text_color=C_MUTED,
                     font=ultra.ui(11)).pack(side="left", padx=(6, 0))
        self._show_all = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(tools, text="Alle Titel anzeigen",
                        variable=self._show_all,
                        command=self._rebuild_title_list,
                        checkbox_width=ultra_theme.TARGET_MIN,
                        checkbox_height=ultra_theme.TARGET_MIN,
                        font=ultra.ui(12), text_color=C_INK2,
                        fg_color=C_ACCENT, hover_color=C_BLUE_H,
                        border_color=C_BORDER).pack(side="right")

        # Titel-Karte
        tcard = ultra.card(scroll)
        tcard.pack(fill="x", pady=(0, 12))
        ultra.section_label(tcard, "Gewählter Titel").pack(anchor="w", padx=14,
                                                pady=(10, 2))
        self._cb_title = ctk.CTkComboBox(
            tcard, values=[], command=self._on_title_change, state="readonly",
            localize_values=False,
            height=ultra_theme.CONTROL_HEIGHT_MD, corner_radius=8,
            fg_color=C_FIELD,
            border_color=C_BORDER, button_color=C_ACCENT,
            button_hover_color=C_BLUE_H, text_color=C_INK, font=ultra.mono(11),
            dropdown_fg_color=C_PAPER, dropdown_text_color=C_INK,
            dropdown_hover_color=C_ACCENT_SOFT, dropdown_font=ultra.mono(11))
        self._cb_title.pack(fill="x", padx=14, pady=(2, 8))

        # ── Interaktive Übersicht: ALLE Titel auf einen Blick ──────────────
        # Folgen zum Anklicken (waehlt den Titel), Extras mit Namensfeld direkt
        # daneben (wird pro Disc gemerkt). Das Dropdown oben bleibt der Motor;
        # diese Liste haelt sich ueber _refresh_title_overview() synchron.
        ultra.section_label(tcard, "Übersicht – alle Titel (Extras hier benennen)"
                           ).pack(anchor="w", padx=14, pady=(2, 2))
        self._title_overview = ctk.CTkScrollableFrame(
            tcard, height=196, fg_color="transparent")
        self._title_overview.pack(fill="x", padx=8, pady=(0, 12))
        ultra.isolate_wheel(self._title_overview)

        # Audio / Untertitel (zwei Spalten wie im Design)
        tracks_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        tracks_frame.pack(fill="x", pady=(0, 8))
        tracks_frame.columnconfigure(0, weight=1)
        tracks_frame.columnconfigure(1, weight=1)

        aud_f = ultra.card(tracks_frame)
        aud_f.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        ultra.section_label(aud_f, "Audiospuren").pack(anchor="w", padx=14,
                                                      pady=(10, 2))
        self._audio_scroll = ctk.CTkScrollableFrame(aud_f, height=150,
                                                    fg_color="transparent")
        self._audio_scroll.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self._audio_checks: list[ctk.BooleanVar] = []

        sub_f = ultra.card(tracks_frame)
        sub_f.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        ultra.section_label(sub_f, "Untertitel").pack(anchor="w", padx=14,
                                                     pady=(10, 2))
        self._sub_scroll = ctk.CTkScrollableFrame(sub_f, height=150,
                                                  fg_color="transparent")
        self._sub_scroll.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self._sub_checks: list[ctk.BooleanVar] = []

        # Mausrad-Isolation: die Sprachlisten liegen IM Seiten-Scrollbereich –
        # ohne Isolation scrollen beide gleichzeitig (Seite springt mit).
        ultra.isolate_wheel(self._audio_scroll)
        ultra.isolate_wheel(self._sub_scroll)

        # ── Details-Karte: was wird gespeichert? (TMDB-Abgleich) ────────────
        dcard = ultra.card(scroll)
        dcard.pack(fill="x", pady=(0, 8))
        dhead = ctk.CTkFrame(dcard, fg_color="transparent")
        dhead.pack(fill="x", padx=14, pady=(10, 2))
        ultra.section_label(dhead, "Details – wird in die MKV gespeichert"
                           ).pack(side="left")
        ultra.subtle_button(
            dhead, "Alle wiederherstellen", self._meta_restore_all, width=164,
            height=ultra_theme.CONTROL_HEIGHT_SM,
            font_size=ultra_theme.TYPE_CAPTION).pack(side="right")
        self._lbl_meta_count = ctk.CTkLabel(dhead, text="", font=ultra.ui(11),
                                            text_color=C_MUTED)
        self._lbl_meta_count.pack(side="right", padx=(0, 8))
        self._meta_rows = ctk.CTkFrame(dcard, fg_color="transparent")
        self._meta_rows.pack(fill="x", padx=10, pady=(2, 4))
        # 1:1-Garantie-Hinweis + dynamische Warnung (falls Komprimieren aktiv)
        self._lbl_meta_lock = ctk.CTkLabel(
            dcard, text="", anchor="w", justify="left", wraplength=820,
            font=ultra.ui(11), text_color=C_INK2)
        self._lbl_meta_lock.pack(fill="x", padx=14, pady=(0, 10))
        self._render_meta_details()

        # ── Sticky-Zusammenfassung (unten) ──────────────────────────────────
        bar = ctk.CTkFrame(view, fg_color=C_PAPER, corner_radius=0)
        bar.grid(row=1, column=0, sticky="ew")
        ctk.CTkFrame(bar, height=1, fg_color=C_BORDER,
                     corner_radius=0).pack(fill="x")
        # Reihenfolge-Ampel: macht das Konsens-Ergebnis direkt in der Ansicht
        # sichtbar (bisher stand es nur im Protokoll). Einblenden/Text setzt
        # _update_order_chip() ueber die Status-Schleife.
        self._order_status_row = ctk.CTkFrame(bar, fg_color="transparent")
        self._order_status_copy = ctk.CTkFrame(
            self._order_status_row, fg_color="transparent")
        self._order_status_copy.pack(side="left", fill="x", expand=True)
        self._order_chip = ultra.chip(
            self._order_status_copy, "Reihenfolge ungeprüft",
            variant="neutral", font_size=ultra_theme.TYPE_CAPTION)
        self._order_chip.pack(anchor="w")
        self._order_chip_detail = ctk.CTkLabel(
            self._order_status_copy, text="", anchor="w", justify="left",
            wraplength=620, font=ultra.caption_font(), text_color=C_INK2)
        self._order_chip_detail.pack(anchor="w", pady=(ultra_theme.S_4, 0))
        self._order_actions = ctk.CTkFrame(
            self._order_status_row, fg_color="transparent")
        self._order_actions.pack(side="right", padx=(ultra_theme.S_16, 0))
        self._btn_chk_preview = ultra.ghost_button(
            self._order_actions, "Vorschau prüfen",
            self._preview_uncertain, width=132,
            height=ultra_theme.CONTROL_HEIGHT_SM,
            font_size=ultra_theme.TYPE_CAPTION)
        self._btn_chk_content = ultra.ghost_button(
            self._order_actions, "Inhalt prüfen…",
            self._tvidentify_check_folder, width=126,
            height=ultra_theme.CONTROL_HEIGHT_SM,
            font_size=ultra_theme.TYPE_CAPTION)
        self._btn_chk_vote = ultra.ghost_button(
            self._order_actions, "Belege anzeigen",
            self._show_vote_report_view, width=132,
            height=ultra_theme.CONTROL_HEIGHT_SM,
            font_size=ultra_theme.TYPE_CAPTION)
        self._order_chip_state = None

        inner = ctk.CTkFrame(bar, fg_color="transparent")
        inner.pack(fill="x", padx=22, pady=10)
        self._sticky_inner = inner   # Anker fuer pack(before=…) der Ampel

        sel_wrap = ctk.CTkFrame(inner, fg_color="transparent")
        sel_wrap.pack(side="left", fill="x", expand=True)
        self._sum_sel = ctk.CTkLabel(sel_wrap, text="—",
                                     font=ultra.ui(14, "bold"),
                                     text_color=C_INK, anchor="w")
        self._sum_sel.pack(anchor="w")
        ctk.CTkLabel(sel_wrap, text=letterspace("GEWÄHLTER TITEL"),
                     font=ultra.ui(9, "bold"), text_color=C_MUTED,
                     anchor="w").pack(anchor="w")

        self._btn_extras = ultra.UltraButton(
            inner, variant="secondary", text="Extras rippen",
            command=self._rip_extras, width=128,
            height=ultra_theme.CONTROL_HEIGHT_LG, font=ultra.body("bold"))
        self._btn_extras.pack(side="left", padx=(6, 0))
        self._btn_auto = ultra.UltraButton(
            inner, variant="secondary", text="Alle Episoden automatisch",
            command=self._start_auto_rip, width=218,
            height=ultra_theme.CONTROL_HEIGHT_LG, font=ultra.body("bold"))
        self._btn_auto.pack(side="left", padx=(6, 0))
        self._btn_rip = ultra.UltraButton(
            inner, variant="primary", text="Rip starten",
            command=self._start_rip, width=168,
            height=ultra_theme.CONTROL_HEIGHT_LG, font=ultra.body("bold"))
        self._btn_rip.pack(side="left", padx=(10, 0))

        # Header-Aktion (Titel): Zur Warteschlange
        fr = ctk.CTkFrame(self._hdr_slot, fg_color="transparent")
        self._hdr_actions["titles"] = fr
        ultra.ghost_button(fr, "☰  Zur Warteschlange", self._add_to_batch,
                          width=170).pack(side="left")

    # ── Details-Panel (TMDB-Abgleich, abwaehlbare Felder) ────────────────────

    def _collect_meta_fields(self):
        """Sammelt GENAU die Eigenschaften, die beim Rip gespeichert wuerden
        (gleiche Logik wie die Einbettung in _on_rip_done): TMDB-/AniList-Meta
        + Episodentitel + Cover + Gesamtbitrate + Windows-Sidecar.
        Liefert [(key, label, wert_als_text, wert_ist_ui_text)] – nur Felder
        MIT Wert. Externe Metadaten werden niemals lokalisiert."""
        from ..core.metadata import META_FIELD_LABELS
        out = []
        try:
            meta = dict(self._tmdb_meta) if self._tmdb_meta else {}
            localizable_meta_values = set()
            if not meta.get("title"):
                meta["title"] = self._txt_name.get().strip()
            if not meta.get("year"):
                meta["year"] = self._txt_year.get().strip()
            if (self._mode.get() == "Anime" and self._anilist_result
                    and not self._tmdb_meta):
                from ..core.anilist import best_title
                meta["title"] = best_title(self._anilist_result)
                meta["year"]  = self._anilist_result.get("year", "")
                eps = self._anilist_result.get("episodes")
                if eps:
                    meta["overview"] = f"{eps} Episoden"
                    localizable_meta_values.add("overview")
            for key, label in META_FIELD_LABELS:
                val = meta.get(key)
                if isinstance(val, list):
                    val = ", ".join(str(v) for v in val if v)
                val = str(val or "").strip()
                if val:
                    out.append((
                        key, label, val, key in localizable_meta_values))
            # Spezial-Bausteine
            if self._mode.get() in ("Serie", "Anime"):
                ep_t = self._txt_ep_title.get().strip()
                try:
                    ep_str = (f"S{int(self._staffel.get() or '1'):02d}"
                              f"E{int(self._ep_value()):02d}")
                except Exception:
                    ep_str = ""
                if ep_t or ep_str:
                    out.append(("episode_title", "Episodentitel",
                                f"{ep_str} – {ep_t}".strip(" –"), False))
            if (self._tmdb_meta or {}).get("poster_path"):
                out.append(("cover", "Cover-Bild",
                            "TMDB-Poster (Attachment)", True))
            else:
                out.append(("cover", "Cover-Bild",
                            "Standbild aus dem Video (Attachment)", True))
            out.append(("bitrate", "Gesamtbitrate",
                        "wird nach dem Rip berechnet (BPS-Tag)", True))
            out.append(("windows_sidecar", "Windows-Details",
                        ".xmp-Datei neben der MKV (Explorer/Adobe)", True))
            # Technische Herkunft: schreibt Ultra/MakeMKV SELBST in den
            # Header – hier abwaehlbar, dann wird sie nach dem Rip entfernt.
            out.append(("tool_info", "Erstellt-mit-Programm",
                        "MakeMKV/mkvmerge („Writing/Muxing application“ im "
                        "Header)", True))
            out.append(("encode_date", "Kodier-Datum",
                        "Erstellungszeitpunkt im Video-Header (DateUTC)", True))
            out.append(("track_names", "Spur-Namen",
                        "von MakeMKV vergebene Namen je Audio-/Untertitelspur",
                        True))
            out.append(("stats_tags", "Track-Statistik",
                        "BPS/Frames je Spur inkl. Tool-Angabe (automatisch)",
                        True))
        except Exception:
            pass
        return out

    def _render_meta_details(self):
        """Baut die Details-Karte neu: je Feld eine Zeile mit ✕ zum Entfernen.
        Entfernte Felder werden beim Rip NICHT gespeichert (persistent)."""
        try:
            for w in self._meta_rows.winfo_children():
                w.destroy()
            fields = self._collect_meta_fields()
            excl = self._meta_exclude
            shown = 0
            for key, label, val, localize_value in fields:
                if key in excl:
                    continue
                shown += 1
                row = ctk.CTkFrame(self._meta_rows, fg_color="transparent")
                row.pack(fill="x", pady=1)
                ultra.UltraButton(
                    row, variant="subtle", text="✕", width=32,
                    height=ultra_theme.CONTROL_HEIGHT_SM,
                    text_color=ultra_theme.C_DANGER_INK,
                    font=ultra.caption_font("bold"),
                    command=lambda k=key: self._meta_exclude_field(k)
                ).pack(side="left")
                ctk.CTkLabel(row, text=label, width=150, anchor="w",
                             font=ultra.ui(12, "bold"),
                             text_color=C_INK).pack(side="left", padx=(6, 8))
                vtxt = val if len(val) <= 90 else val[:90] + "…"
                ctk.CTkLabel(row, text=vtxt, anchor="w", justify="left",
                             font=ultra.ui(12), text_color=C_INK2,
                             localize=localize_value).pack(
                                 side="left", fill="x", expand=True)
            if shown == 0:
                ctk.CTkLabel(self._meta_rows,
                             text="Keine Details ausgewählt – es wird nur die "
                                  "reine 1:1-MKV gespeichert.",
                             font=ultra.ui(12), text_color=C_MUTED
                             ).pack(anchor="w", padx=6, pady=4)
            removed = sum(1 for k, _l, _v in fields if k in excl)
            self._lbl_meta_count.configure(
                text=f"{shown} Felder aktiv" + (f" · {removed} entfernt"
                                                if removed else ""))
            # 1:1-Hinweis + Warnung, falls verlustbehaftete Automatik aktiv ist
            warn = []
            if str(self._cfg.get("AutoTranscode", "0")) == "1":
                warn.append("„Nach dem Rip automatisch komprimieren“")
            if str(self._cfg.get("AutoNormalize", "0")) == "1":
                warn.append("„Lautstärke angleichen“")
            if warn:
                self._lbl_meta_lock.configure(
                    text="⚠ 1:1 NICHT garantiert: " + " und ".join(warn)
                         + " ist aktiviert – das verändert den Inhalt. In den "
                           "Einstellungen ausschalten für bitgenaue Rips.",
                    text_color=C_ORANGE)
            else:
                self._lbl_meta_lock.configure(
                    text="🔒 1:1-Garantie: Video, Audio und Untertitel bleiben "
                         "byte-identisch zur Disc. Alle Details oben liegen nur "
                         "im Container-Kopf (mkvpropedit) bzw. als .xmp-Datei "
                         "daneben – am Inhalt ändert sich nichts.",
                    text_color=C_INK2)
        except Exception:
            pass

    def _sync_stats_flag(self):
        """Engine-Schalter: Statistik-Tags (teures Komplett-Durchlesen) nur
        berechnen, wenn sie NICHT im Details-Panel abgewaehlt sind. Wirft nie."""
        try:
            self._engine.write_stats_tags = (
                "stats_tags" not in getattr(self, "_meta_exclude", set()))
        except Exception:
            pass

    def _meta_exclude_field(self, key: str):
        """✕ geklickt: Feld dauerhaft von der Speicherung ausschliessen."""
        try:
            self._meta_exclude.add(str(key))
            self._cfg["MetaExclude"] = ",".join(sorted(self._meta_exclude))
            save_config(self._cfg)
            self._render_meta_details()
            self._sync_stats_flag()
        except Exception:
            pass

    def _meta_restore_all(self):
        """Alle entfernten Felder wieder aktivieren."""
        try:
            self._meta_exclude.clear()
            self._cfg["MetaExclude"] = ""
            save_config(self._cfg)
            self._render_meta_details()
            self._sync_stats_flag()
        except Exception:
            pass

    # ── View: Aktiver Rip ────────────────────────────────────────────────────

    def _build_view_rip(self):
        view = ctk.CTkFrame(self._views_wrap, fg_color="transparent")
        view.grid(row=0, column=0, sticky="nsew")
        self._views["ripping"] = view
        view.rowconfigure(1, weight=1)
        view.columnconfigure(0, weight=1)

        # Dunkles Status-Panel (Design-Token oklch 0.27 0.014 60)
        dark = ctk.CTkFrame(view, fg_color=C_DARK, corner_radius=18)
        dark.grid(row=0, column=0, sticky="ew", padx=ultra_theme.S_24,
                  pady=(ultra_theme.S_8, ultra_theme.S_12))
        dtop = ctk.CTkFrame(dark, fg_color="transparent")
        dtop.pack(fill="x", padx=20, pady=(16, 6))
        left = ctk.CTkFrame(dtop, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)
        self._lbl_rip_state = ctk.CTkLabel(left, text="Bereit",
                                           font=ultra.caption_font("bold"),
                                           text_color=C_WHITE_70, anchor="w")
        self._lbl_rip_state.pack(anchor="w")
        self._lbl_phase = ctk.CTkLabel(left, text="Bereit.",
                                       font=ultra.ui(ultra_theme.TYPE_BODY_LARGE,
                                                    "bold"),
                                       text_color="#FFFFFF", anchor="w",
                                       wraplength=620, justify="left")
        self._lbl_phase.pack(anchor="w")
        self._lbl_rip_pct = ctk.CTkLabel(dtop, text="0%",
                                         font=ultra.mono(
                                             ultra_theme.TYPE_LARGE_TITLE,
                                             "bold"),
                                         text_color="#FFFFFF")
        self._lbl_rip_pct.pack(side="right", padx=(10, 0))

        self._progressbar = ctk.CTkProgressBar(dark, height=10,
                                               corner_radius=99,
                                               progress_color=(
                                                   ultra_theme.C_PROGRESS_ON_DARK),
                                               fg_color=C_DARK2)
        self._progressbar.pack(fill="x", padx=20, pady=(4, 8))
        self._progressbar.set(0)

        self._lbl_speed = ctk.CTkLabel(dark, text="", anchor="w",
                                       font=ultra.mono(11),
                                       text_color=C_WHITE_70)
        self._lbl_speed.pack(fill="x", padx=20, pady=(0, 14))

        # Protokoll-Karte
        logc = ultra.card(view)
        logc.grid(row=1, column=0, sticky="nsew", padx=ultra_theme.S_24,
                  pady=(0, ultra_theme.S_16))
        logc.rowconfigure(1, weight=1)
        logc.columnconfigure(0, weight=1)
        head = ctk.CTkFrame(logc, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 0))
        ultra.section_label(head, "Protokoll").pack(side="left")
        # Filter: zeigt nur Zeilen mit diesem Text (z.B. "[Voting]", "[Anker]")
        self._log_filter_var = ctk.StringVar()
        _flt = ultra.text_field(
            head, textvariable=self._log_filter_var,
            placeholder_text="Protokoll filtern…", width=220,
            height=ultra_theme.CONTROL_HEIGHT_SM,
            font=ultra.caption_font())
        _flt.pack(side="left", padx=(10, 0))
        _flt.bind("<KeyRelease>",
                  lambda e: self._set_log_filter(self._log_filter_var.get()))
        ultra.subtle_button(
            head, "Log-Datei", self._open_log_file, width=92,
            height=ultra_theme.CONTROL_HEIGHT_SM,
            font_size=ultra_theme.TYPE_CAPTION).pack(side="right")
        ultra.subtle_button(
            head, "Kopieren", self._copy_log, width=84,
            height=ultra_theme.CONTROL_HEIGHT_SM,
            font_size=ultra_theme.TYPE_CAPTION).pack(
                side="right", padx=(0, ultra_theme.S_4))
        ultra.subtle_button(
            head, "Leeren", self._clear_log, width=76,
            height=ultra_theme.CONTROL_HEIGHT_SM,
            font_size=ultra_theme.TYPE_CAPTION).pack(
                side="right", padx=(0, ultra_theme.S_4))

        self._log_text = ctk.CTkTextbox(logc, font=ultra.mono(10), wrap="word",
                                        state="disabled", corner_radius=10,
                                        fg_color="transparent",
                                        text_color=C_INK)
        self._log_text.grid(row=1, column=0, sticky="nsew", padx=8,
                            pady=(2, 8))

        # Tag-Farben passend zum aktuellen Hell/Dunkel-Modus
        self._apply_log_tags()

    # ── View: Warteschlange ──────────────────────────────────────────────────

    def _build_view_queue(self):
        from .batch_window import BatchPanel
        view = ctk.CTkFrame(self._views_wrap, fg_color="transparent")
        view.grid(row=0, column=0, sticky="nsew")
        self._views["queue"] = view

        # EIGENE Engine, damit die Warteschlange NICHT die Callbacks des
        # Hauptfensters ueberschreibt (Verhalten wie frueher BatchWindow).
        batch_engine = RipEngine(
            makemkv=self._makemkv, mkvmerge=self._mkvmerge,
            mkvpropedit=self._mkvpropedit,
            on_progress=lambda p: None,
            on_done=lambda ok, err, path: None,
            on_log=lambda m, c="": None,
        )
        batch_engine.ffmpeg = self._ffmpeg
        try:
            batch_engine.minlength = int(self._cfg.get("MinLength", "0") or 0)
        except Exception:
            pass
        self._batch_panel = BatchPanel(view, batch_engine)
        self._batch_panel.pack(fill="both", expand=True, padx=22, pady=(8, 12))
        self._batch_win = self._batch_panel   # Kompatibilitaets-Alias

        fr = ctk.CTkFrame(self._hdr_slot, fg_color="transparent")
        self._hdr_actions["queue"] = fr
        ultra.ghost_button(fr, "➕  Aktuelle Auswahl", self._add_to_batch,
                          width=160).pack(side="left")

    # ── View: Verlauf ────────────────────────────────────────────────────────

    def _build_view_history(self):
        view = ctk.CTkFrame(self._views_wrap, fg_color="transparent")
        view.grid(row=0, column=0, sticky="nsew")
        self._views["history"] = view
        self._hist_scroll = ctk.CTkScrollableFrame(view, fg_color="transparent")
        self._hist_scroll.pack(fill="both", expand=True, padx=22, pady=(6, 12))

    def _render_history(self):
        from ..core.config import load_history
        for w in self._hist_scroll.winfo_children():
            try:
                w.destroy()
            except Exception:
                pass
        try:
            hist = load_history()
        except Exception:
            hist = []
        if not hist:
            empty = ultra.EmptyState(
                self._hist_scroll, icon="◷",
                title="Noch keine Rips im Verlauf",
                message=("Sobald eine Datei vollständig geprüft wurde, "
                         "erscheint sie hier mit Größe und Laufzeit."),
                primary_text="Zur Quelle",
                primary_action=lambda: self._show_view("source"))
            empty.pack(fill="x", expand=True, pady=54)
            return
        for e in reversed(hist[-80:]):
            ts   = str(e.get("timestamp", "?"))[:19].replace("T", "   ")
            name = Path(str(e.get("output", "?"))).name
            sz   = format_size(e.get("size", 0))
            dur  = format_secs(e.get("duration", 0))
            row = ultra.card(self._hist_scroll)
            row.pack(fill="x", pady=4)
            ri = ctk.CTkFrame(row, fg_color="transparent")
            ri.pack(fill="x", padx=14, pady=10)
            ctk.CTkLabel(ri, text="✓", width=30, font=ultra.ui(15, "bold"),
                         text_color=ultra_theme.C_SUCCESS_INK).pack(side="left")
            mid = ctk.CTkFrame(ri, fg_color="transparent")
            mid.pack(side="left", fill="x", expand=True, padx=(8, 0))
            ctk.CTkLabel(mid, text=name, font=ultra.ui(13, "bold"),
                         text_color=C_INK, anchor="w",
                         localize=False).pack(anchor="w")
            ctk.CTkLabel(mid, text=ts, font=ultra.ui(10), text_color=C_MUTED,
                         anchor="w", localize=False).pack(anchor="w")
            right = ctk.CTkFrame(ri, fg_color="transparent")
            right.pack(side="right")
            ctk.CTkLabel(right, text=sz, font=ultra.mono(12, "bold"),
                         text_color=C_INK, anchor="e",
                         localize=False).pack(anchor="e")
            ctk.CTkLabel(right, text=dur, font=ultra.mono(10),
                         text_color=C_MUTED, anchor="e",
                         localize=False).pack(anchor="e")

    # ── View: Einstellungen ──────────────────────────────────────────────────

    def _build_view_settings(self):
        view = ctk.CTkFrame(self._views_wrap, fg_color="transparent")
        view.grid(row=0, column=0, sticky="nsew")
        self._views["settings"] = view
        self._settings_wrap = ctk.CTkFrame(view, fg_color="transparent")
        self._settings_wrap.pack(fill="both", expand=True, padx=22, pady=(6, 8))
        self._settings_panel = None

        fr = ctk.CTkFrame(self._hdr_slot, fg_color="transparent")
        self._hdr_actions["settings"] = fr
        ultra.ghost_button(fr, "settings.conf", self._open_settings_conf,
                          width=116).pack(side="left")
        ultra.primary_button(fr, "💾  Speichern", self._save_settings_clicked,
                            width=130).pack(side="left", padx=(8, 0))

    def _rebuild_settings_panel(self):
        from .dialogs import SettingsPanel
        if self._settings_panel is not None:
            try:
                self._settings_panel.destroy()
            except Exception:
                pass
        self._settings_panel = SettingsPanel(self._settings_wrap, self._cfg,
                                             self._save_settings_from_panel)
        self._settings_panel.pack(fill="both", expand=True)

    def _save_settings_clicked(self):
        if self._settings_panel is not None:
            self._settings_panel.save()

    def _save_settings_from_panel(self, new_cfg):
        """Speichert Einstellungen aus dem Panel (View ODER Dialog)."""
        previous_language = UI_PREFS.normalize_language(
            self._cfg.get("Language", "de"))
        candidate = dict(self._cfg)
        candidate.update(new_cfg)
        candidate["Language"] = UI_PREFS.normalize_language(
            candidate.get("Language", "de"))
        if not save_config(candidate):
            self._log("Einstellungen konnten nicht verifiziert gespeichert "
                      "werden; die bisherige Konfiguration bleibt aktiv.", "Red")
            try:
                messagebox.showerror(
                    "Einstellungen nicht gespeichert",
                    "Die Konfigurationsdatei konnte nicht sicher geschrieben "
                    "und zurückgelesen werden. Die bisherigen Einstellungen "
                    "bleiben aktiv. Bitte freien Speicherplatz und "
                    "Dateiberechtigungen prüfen.")
            except Exception:
                pass
            return False
        self._cfg = candidate
        current_language = UI_PREFS.normalize_language(
            self._cfg.get("Language", "de"))
        I18N.set_language(current_language)
        self._makemkv     = self._cfg.get("MakeMKVPath") or detect_makemkv()
        self._mkvmerge    = self._cfg.get("MkvMergePath") or detect_mkvmerge()
        self._mkvpropedit = self._cfg.get("MkvPropPath") or detect_mkvpropedit(self._mkvmerge)
        self._ffmpeg      = self._cfg.get("FfmpegPath") or detect_ffmpeg()
        self._ffprobe     = detect_ffprobe(self._ffmpeg)
        # Werkzeugpfade muessen sofort auch in der bereits laufenden Engine
        # ankommen. Sonst meldet der naechste Rip trotz erfolgreich
        # gespeichertem Einstellungsdialog weiterhin "ffmpeg fehlt" und die
        # Aenderung wird erst nach einem Neustart wirksam.
        try:
            self._engine.makemkv = self._makemkv
            self._engine.mkvmerge = self._mkvmerge
            self._engine.mkvpropedit = self._mkvpropedit
            self._engine.ffmpeg = self._ffmpeg
            self._engine.drive_speed = str(
                self._cfg.get("RipSpeed", "") or "")
        except Exception:
            pass
        self._replace_tmdb_fetcher(self._cfg.get("TmdbApiKey", ""))
        # Hell/Dunkel gemaess Auswahl anwenden (inkl. Canvas/Menü/Protokoll)
        self._apply_appearance()
        # Ausgabefeld in „Quelle" synchron halten
        try:
            out = self._cfg.get("OutputFolder", "")
            if out and out != self._txt_out.get().strip():
                self._txt_out.delete(0, "end")
                self._txt_out.insert(0, out)
                self._update_preview()
        except Exception:
            pass
        # Profil-Liste könnte sich geändert haben
        try:
            names, localized = self._preset_choices()
            self._preset_menu.configure(
                values=names, localize_values=localized)
        except Exception:
            pass
        if current_language != previous_language:
            try:
                self._render_log()
            except Exception:
                pass
            self._log(
                "Oberflächensprache geändert. Bereits sichtbare Bereiche "
                "wurden aktualisiert.", "DarkGreen")
        else:
            self._log("Einstellungen gespeichert.", "DarkGreen")
        return True

    # ── Watch-Folder ─────────────────────────────────────────────────────────

    def _watch_tick(self):
        """Überwacht den Watch-Folder (WatchEnabled=1): fertig kopierte ISOs
        werden automatisch als Quelle geladen und eingelesen. Defensiv –
        stört den normalen Ablauf nie."""
        try:
            # Nach einem nicht bestaetigten Queue-Publish blockieren wir neue
            # Quellen, bis der persistente Zustand beweisbar stable/retry ist
            # oder unsere eigene Reservation sicher freigegeben wurde.
            uncertain = getattr(self, "_watch_uncertain_queue", None)
            if isinstance(uncertain, dict):
                from ..core import watchfolder as WF
                state, released = WF.release_queue_persistent(
                    uncertain,
                    error="Scan vor sicherer Queue-Bestaetigung abgebrochen")
                self._watch_state = state
                if released:
                    self._watch_uncertain_queue = None
                else:
                    self.after(15000, self._watch_tick)
                    return
            # Ein Abschluss, dessen Zustandsdatei beim letzten Versuch nicht
            # sicher geschrieben werden konnte, hat Vorrang vor jeder neuen
            # Quelle. Die Reservation bleibt bis zum bestätigten Read-back.
            pending = getattr(self, "_watch_pending_result", None)
            if (isinstance(pending, tuple) and len(pending) == 2
                    and isinstance(getattr(self, "_watch_active_source", None),
                                   dict)):
                RipperApp._finish_watch_scan(
                    self, bool(pending[0]), str(pending[1] or ""))
                if getattr(self, "_watch_pending_result", None) is not None:
                    self.after(15000, self._watch_tick)
                    return
            busy = (self._ripping
                    or bool(self._scan_thread and self._scan_thread.is_alive())
                    or getattr(self, "_iso_mount_running", False))
            if str(self._cfg.get("WatchEnabled", "0")) == "1" and not busy:
                folder = (self._cfg.get("WatchFolder", "") or "").strip()
                if folder and Path(folder).is_dir():
                    try:
                        stable = int(self._cfg.get("WatchStableSecs", "30") or 30)
                    except (ValueError, TypeError):
                        stable = 30
                    from ..core import watchfolder as WF
                    # Beobachtung und Zustandsdatei sind eine atomare Einheit.
                    # Eine kaputte/gesperrte Datei liefert fail-closed nichts.
                    ready, self._watch_state = WF.scan_persistent(
                        folder, min_stable_s=stable)
                    if ready:
                        src = ready[0]
                        if src["kind"] == "iso":
                            self._log(f"[Watch] Neue ISO erkannt: "
                                      f"{Path(src['path']).name} – wird eingelesen…",
                                      "DarkCyan")
                            self._drive_var.set(f"iso:{src['path']}")
                            vals = list(self._drive_menu.cget("values"))
                            if f"iso:{src['path']}" not in vals:
                                vals.append(f"iso:{src['path']}")
                                self._drive_menu.configure(values=vals)
                            # Erst ein wirklich gestarteter Scan darf stable ->
                            # queued wechseln. Bei Startablehnung bleibt die
                            # Quelle fuer den naechsten Tick retry-faehig.
                            if self._start_scan():
                                state, saved = WF.transition_persistent(
                                    src, "queued")
                                self._watch_state = state
                                if saved:
                                    self._watch_active_source = dict(src)
                                    self._watch_pending_result = None
                                else:
                                    # Ohne dauerhafte Queue-Reservation darf
                                    # kein unbeaufsichtigter Scan/Auto-Rip
                                    # weiterlaufen. Abbrechen, Zustand bleibt
                                    # stable und kann nach Behebung erneut an.
                                    self._scan_cancelled = True
                                    try:
                                        if self._scan_proc is not None:
                                            kill_process_tree(self._scan_proc)
                                            self._scan_proc = None
                                    except Exception:
                                        pass
                                    state, released = WF.release_queue_persistent(
                                        src, error="Scan vor sicherer Queue-"
                                        "Bestaetigung abgebrochen")
                                    self._watch_state = state
                                    if not released:
                                        self._watch_uncertain_queue = dict(src)
                                    suffix = ("Quelle ist wieder retry-fähig."
                                              if released else
                                              "Reservation bleibt bis zur "
                                              "sicheren Klärung blockiert.")
                                    self._log(
                                        "[Watch] Scan abgebrochen: Der Queue-"
                                        "Zustand konnte nicht sicher gespeichert "
                                        f"werden; {suffix}", "Red")
                        else:
                            self._log(f"[Watch] Neuer Disc-Ordner erkannt: "
                                      f"{Path(src['path']).name} (BDMV). Direkte "
                                      f"Ordner sind erkannt, werden aber wegen "
                                      f"fehlender Windows-Mount-/Menüidentität "
                                      f"nicht automatisch gerippt.", "DarkOrange")
                            # Einmalig und nachvollziehbar als fehlgeschlagen
                            # erfassen, statt die Meldung alle 5 s zu wiederholen.
                            state, queued = WF.transition_persistent(src, "queued")
                            if queued:
                                self._watch_active_source = dict(src)
                                self._watch_pending_result = None
                                self._finish_watch_scan(
                                    False,
                                    "BDMV-Ordner benoetigt manuelle Quelle")
                                state = self._watch_state
                            else:
                                state, released = WF.release_queue_persistent(
                                    src, error="BDMV-Queue konnte nicht sicher "
                                    "bestaetigt werden")
                                if not released:
                                    self._watch_uncertain_queue = dict(src)
                            self._watch_state = state
        except Exception:
            pass
        self.after(15000, self._watch_tick)

    # ── ISO automatisch bereitstellen (asynchron) ────────────────────────────

    def _mount_iso_async(self, iso_p: str):
        """Stellt eine direkt geoeffnete ISO im HINTERGRUND in Windows bereit.
        Bei Erfolg: Laufwerksbuchstabe + Disc-Typ setzen und die komplette
        Reihenfolge-Kette (Titelliste, Stimmen, bdpl, Konsens) erneut auf der
        echten Disc-Struktur laufen lassen. Wirft nie, blockiert nie."""
        mount_activity = None
        mount_cancel = None
        try:
            if not iso_p:
                return
            if getattr(self, "_iso_mount_running", False):
                # Nur der neueste, inzwischen erfolgreich gescannte ISO-Wunsch
                # muss nach dem laufenden Versuch nachgeholt werden.
                self._pending_iso_mount = str(iso_p)
                return
            accepted_snapshot = getattr(
                self, "_accepted_scan_binding", None)
            if (not isinstance(accepted_snapshot, _ScanSourceBinding)
                    or accepted_snapshot.kind != "iso"):
                return
            self._iso_mount_running = True
            mount_generation = int(getattr(self, "_disc_gen", 0) or 0)
            mount_cancel = threading.Event()
            self._iso_mount_cancel_event = mount_cancel
            mount_activity = RipperApp._begin_source_activity(
                self, accepted_snapshot.drive_value, mount_generation,
                "ISO wird für die Reihenfolge vorbereitet",
                "Die Abbilddatei und ihre Disc-Struktur werden sicher geprüft.",
                accepted_token=accepted_snapshot.token)
            try:
                self._btn_stop.configure(state="normal")
                self._spin_disc()
            except Exception:
                pass
            try:
                mode_snapshot = str(self._mode.get() or "")
            except Exception:
                mode_snapshot = ""
            candidate_snapshot = select_episode_candidates(
                dict(getattr(self, "_titles", {}) or {}), mode_snapshot)
            candidate_snapshot_key = order_candidate_key(candidate_snapshot)
            segment_order_enabled = str(
                self._cfg.get("SegmentOrder", "1")) == "1"
            mount_runtime = {"letter": "", "mounted_now": False}
            mount_lease = {"value": None}
            mount_io_done = threading.Event()
            mount_io_done.set()
            self._iso_mount_io_done_event = mount_io_done
            cleanup_done = threading.Event()
            cleanup_done.set()
            cleanup_started = {"value": False}
            cleanup_result = {"ok": None}
            cleanup_status_shown = {"value": False}

            def _close_mount_lease():
                lease = mount_lease.get("value")
                mount_lease["value"] = None
                close_iso_source_lease(lease)

            def _ensure_and_remember_mount():
                """Mount once and register ownership before any UI callback."""
                letter_value, owned_value = "", False
                # Clear first: shutdown either observes this in-flight window
                # and waits, or sets cancellation before our next check.
                mount_io_done.clear()
                if mount_cancel.is_set():
                    mount_io_done.set()
                    return "", bool(mount_runtime.get("mounted_now"))
                try:
                    from ..core.isomount import ensure_mounted
                    letter_value, owned_value = ensure_mounted(iso_p)
                except Exception:
                    letter_value, owned_value = "", False
                finally:
                    if owned_value:
                        # This worker created the Windows attachment. Record it
                        # immediately, not only in the delayed Tk commit, so
                        # application shutdown can always dismount it.
                        mount_runtime["mounted_now"] = True
                        self._iso_mounted_by_us = iso_p
                    mount_runtime["letter"] = str(letter_value or "")
                    mount_io_done.set()
                return (
                    str(letter_value or ""),
                    bool(mount_runtime.get("mounted_now")))

            def _request_dismount():
                """Queue owned PowerShell cleanup without blocking Tk."""
                if (not mount_runtime.get("mounted_now")
                        or cleanup_started["value"]):
                    return
                _close_mount_lease()
                cleanup_started["value"] = True
                cleanup_done.clear()
                mount_runtime["mounted_now"] = False
                # Track ownership during the whole asynchronous teardown.  If
                # the app closes before the daemon thread returns, shutdown
                # can still retry the exact image instead of leaking it.
                self._iso_mounted_by_us = iso_p

                def _cleanup():
                    try:
                        from ..core.isomount import (
                            dismount, get_mounted_letter)
                        removed = bool(dismount(iso_p))
                        remaining = str(
                            get_mounted_letter(iso_p) or "").strip()
                        cleanup_result["ok"] = (
                            removed and not remaining)
                    except Exception:
                        cleanup_result["ok"] = False
                    finally:
                        cleanup_done.set()

                try:
                    threading.Thread(
                        target=_cleanup, daemon=True).start()
                except Exception:
                    cleanup_result["ok"] = False
                    cleanup_done.set()

            def _render_mount_result(result, error_detail=""):
                """Render the terminal state after all owned cleanup."""
                if result == "success":
                    RipperApp._finish_source_activity(
                        self, mount_activity,
                        "ISO ist bereit",
                        "Disc-Struktur und Reihenfolge-Belege sind "
                        "sicher gebunden.",
                        state="complete")
                elif result == "cancelled":
                    RipperApp._finish_source_activity(
                        self, mount_activity,
                        "ISO-Analyse abgebrochen",
                        "Es wurden keine neuen Reihenfolge-Belege "
                        "übernommen.",
                        state="warning")
                elif result == "mount_failed":
                    RipperApp._finish_source_activity(
                        self, mount_activity,
                        "Windows konnte die ISO nicht bereitstellen",
                        "Der Scan bleibt nutzbar; Disc-Menü- und "
                        "Strukturstimmen sind eingeschränkt.",
                        state="warning")
                elif result == "proof_failed":
                    RipperApp._finish_source_activity(
                        self, mount_activity,
                        "ISO-Struktur nicht sicher bestätigt",
                        "Die Reihenfolge-Belege wurden verworfen; "
                        "bitte erneut scannen.",
                        state="error")
                elif result == "source_changed":
                    RipperApp._finish_source_activity(
                        self, mount_activity,
                        "ISO-Datei hat sich geändert",
                        "Die Analyse wurde verworfen; bitte die "
                        "Quelle erneut scannen.",
                        state="error")
                elif result == "source_locked":
                    RipperApp._finish_source_activity(
                        self, mount_activity,
                        "ISO-Datei ist nicht sicher sperrbar",
                        "Ein anderes Programm greift schreibend oder exklusiv "
                        "auf die ISO zu. Bitte dieses Programm schließen und "
                        "erneut scannen.",
                        state="error")
                elif result == "stale":
                    RipperApp._retire_source_activity(
                        self, mount_activity,
                        "ISO-Analyse verworfen",
                        "Die ausgewählte Quelle hat sich geändert.",
                        state="warning")
                elif result == "cleanup_failed":
                    RipperApp._retire_source_activity(
                        self, mount_activity,
                        "Virtuelles Laufwerk noch eingebunden",
                        "Windows konnte die ISO nicht sicher aushängen. "
                        "Sie bleibt für einen späteren Auswurf vorgemerkt.",
                        state="error")
                else:
                    RipperApp._finish_source_activity(
                        self, mount_activity,
                        "ISO-Analyse fehlgeschlagen",
                        (I18N.raw_text(error_detail)
                         if error_detail else
                         "Der Hintergrundvorgang wurde sicher beendet."),
                        state="error")

            def _release_mount_slot(result, error_detail=""):
                """Finalize after the owned cleanup attempt has completed."""
                try:
                    if not cleanup_done.is_set():
                        if not cleanup_status_shown["value"]:
                            cleanup_status_shown["value"] = True
                            RipperApp._hold_source_activity(
                                self, mount_activity,
                                "Virtuelles Laufwerk wird sicher ausgehängt",
                                "Windows schließt die ISO-Verbindung; "
                                "anschließend wird der Vorgang beendet.")
                        self.after(
                            200,
                            lambda r=result, d=error_detail:
                            _release_mount_slot(r, d))
                        return
                    cleanup_failed = (
                        cleanup_started["value"]
                        and cleanup_result["ok"] is not True)
                    if cleanup_failed:
                        # Ownership must survive a failed cleanup so Eject or
                        # app shutdown can retry it.  Starting another pending
                        # ISO here would make that leaked mount ambiguous.
                        self._iso_mounted_by_us = iso_p
                        self._pending_iso_mount = ""
                        try:
                            self._log(
                                "[ISO] Windows konnte das virtuelle Laufwerk "
                                "nicht sicher aushängen. Kein weiteres ISO "
                                "wird automatisch bereitgestellt.",
                                "Red")
                        except Exception:
                            pass
                        result = "cleanup_failed"
                    elif (cleanup_started["value"]
                          and getattr(self, "_iso_mounted_by_us", "")
                          == iso_p):
                        self._iso_mounted_by_us = ""
                    _render_mount_result(result, error_detail)
                    self._iso_mount_running = False
                    if (getattr(self, "_iso_mount_cancel_event", None)
                            is mount_cancel):
                        self._iso_mount_cancel_event = None
                    pending = (
                        "" if cleanup_failed else str(getattr(
                            self, "_pending_iso_mount", "") or ""))
                    self._pending_iso_mount = ""
                    if pending:
                        RipperApp._mount_iso_async(self, pending)
                        return
                    try:
                        scanning = bool(
                            self._scan_thread
                            and self._scan_thread.is_alive())
                        if not self._ripping and not scanning:
                            self._btn_stop.configure(state="disabled")
                        if not self._ripping:
                            self._draw_disc(spinning=False)
                    except Exception:
                        pass
                except Exception:
                    # A destroyed window needs no further UI ownership,
                    # but must not leave the process-level busy bit stuck.
                    try:
                        self._iso_mount_running = False
                    except Exception:
                        pass

            def _work():
                letter, mounted_now = "", False
                failure_reason = ""
                order_source_proof = None
                source_content_hash = ""
                source_state = ""
                sealed_order_evidence = None
                RipperApp._post_source_activity(
                    self, mount_activity,
                    "ISO wird vor dem Bereitstellen geprüft",
                    detail=("Einmalige Vollprüfung; anschließend bleibt die "
                            "ISO während Mount und Strukturlesung geschützt."),
                    progress=None, state="running")
                observer = RipperApp._iso_hash_progress_callback(
                    self, mount_activity,
                    "ISO wird vor dem Bereitstellen geprüft")
                lease, lease_status = acquire_iso_source_lease_status(
                    iso_p, is_cancelled=mount_cancel.is_set,
                    on_progress=observer,
                    phase="mount_lease")
                mount_lease["value"] = lease
                iso_before = str(
                    getattr(lease, "token", "") or "")
                if lease is not None and not iso_before:
                    _close_mount_lease()
                    lease = None
                if (not iso_before
                        and _iso_lease_fallback_allowed(lease_status)
                        and not mount_cancel.is_set()):
                    RipperApp._post_source_activity(
                        self, mount_activity,
                        "ISO wird im Kompatibilitätsmodus geprüft",
                        detail=("Die sichere Windows-Lesesperre ist nicht "
                                "verfügbar; vollständige Doppelprüfung."),
                        progress=None, state="running")
                    iso_before = iso_source_fingerprint(
                        iso_p, is_cancelled=mount_cancel.is_set,
                        on_progress=observer,
                        phase="mount_preflight") or ""
                if mount_cancel.is_set():
                    failure_reason = "cancelled"
                elif (not iso_before
                      and not _iso_lease_fallback_allowed(lease_status)):
                    # A sharing/access/identity failure must not silently
                    # downgrade to the weaker double-hash proof.
                    failure_reason = "source_locked"
                elif iso_before != accepted_snapshot.token:
                    failure_reason = "source_changed"
                if (iso_before == accepted_snapshot.token
                        and not mount_cancel.is_set()):
                    RipperApp._post_source_activity(
                        self, mount_activity,
                        "ISO wird in Windows bereitgestellt",
                        detail=("Windows bindet das Abbild als virtuelles "
                                "Laufwerk ein."),
                        progress=None, state="running")
                    letter, mounted_now = _ensure_and_remember_mount()
                    if (not letter
                            and mount_lease.get("value") is not None
                            and not mount_cancel.is_set()):
                        # Some Windows filter drivers require delete-sharing
                        # while mounting. Release only the lease, retain its
                        # full pre-token, then use the proven legacy sandwich.
                        _close_mount_lease()
                        lease = None
                        RipperApp._post_source_activity(
                            self, mount_activity,
                            "Windows-Mount im Kompatibilitätsmodus",
                            detail=("Die ISO bleibt durch vollständige Vorher-/"
                                    "Nachher-Prüfung sicher gebunden."),
                            progress=None, state="running")
                        letter, mounted_now = _ensure_and_remember_mount()
                if letter and not mount_cancel.is_set():
                    RipperApp._post_source_activity(
                        self, mount_activity,
                        "Reihenfolge-Belege werden gelesen",
                        detail=("Menü-, Playlist-, Kapitel- und "
                                "Segmentinformationen werden geprüft."),
                        progress=None, state="running")
                    try:
                        raw_root = f"{str(letter).rstrip(':')}:\\"
                        bdmv_root = normalize_bdmv_root(raw_root)
                        dvd_root = (
                            normalize_dvd_root(raw_root)
                            if not bdmv_root else None)
                        order_kind = (
                            "BD" if bdmv_root
                            else "DVD" if dvd_root else "")
                        order_root = bdmv_root or dvd_root
                        if order_root and order_kind:
                            state_before = (
                                bdmv_source_state(
                                    order_root,
                                    is_cancelled=mount_cancel.is_set)
                                if order_kind == "BD"
                                else dvd_source_state(
                                    order_root,
                                    is_cancelled=mount_cancel.is_set)) or ""
                            token_before = (
                                bdmv_source_fingerprint(
                                    order_root,
                                    is_cancelled=mount_cancel.is_set)
                                if order_kind == "BD"
                                else dvd_source_fingerprint(
                                    order_root,
                                    is_cancelled=mount_cancel.is_set)) or ""
                            source_read = None
                            if (len(candidate_snapshot) >= 2
                                    and len(candidate_snapshot_key)
                                    == len(candidate_snapshot)):
                                source_read = (
                                    read_bdmv_order_source(
                                        order_root, candidate_snapshot,
                                        segment_order=segment_order_enabled)
                                    if order_kind == "BD"
                                    else read_dvd_order_source(
                                        order_root, candidate_snapshot))
                            if order_kind == "BD":
                                try:
                                    from ..core.disc_hash import (
                                        content_hash_from_disc)
                                    source_content_hash = str(
                                        content_hash_from_disc(order_root)
                                        or "").strip().upper()
                                except Exception:
                                    source_content_hash = ""
                            token_after = (
                                bdmv_source_fingerprint(
                                    order_root,
                                    is_cancelled=mount_cancel.is_set)
                                if order_kind == "BD"
                                else dvd_source_fingerprint(
                                    order_root,
                                    is_cancelled=mount_cancel.is_set)) or ""
                            state_after = (
                                bdmv_source_state(
                                    order_root,
                                    is_cancelled=mount_cancel.is_set)
                                if order_kind == "BD"
                                else dvd_source_state(
                                    order_root,
                                    is_cancelled=mount_cancel.is_set)) or ""
                            if (token_before and token_after
                                    and token_before == token_after
                                    and state_before and state_after
                                    and state_before == state_after):
                                source_state = state_after
                                order_source_proof = (
                                    order_kind, order_root, token_after)
                                sealed_order_evidence = (
                                    _make_sealed_order_evidence(
                                        order_kind, order_root, token_after,
                                        source_state, mount_generation,
                                        source_read))
                    except Exception:
                        order_source_proof = None
                if (letter and not mount_cancel.is_set()
                        and not order_source_proof):
                    failure_reason = "proof_failed"
                iso_after = ""
                if (letter and order_source_proof
                        and not mount_cancel.is_set()):
                    active_lease = mount_lease.get("value")
                    if active_lease is not None:
                        RipperApp._post_source_activity(
                            self, mount_activity,
                            "ISO-Schutz wird abschließend bestätigt",
                            detail=("Während Mount und Strukturprüfung waren "
                                    "Schreiben und Ersetzen gesperrt."),
                            progress=None, state="running")
                        iso_after = (
                            iso_before
                            if iso_source_lease_matches(
                                active_lease, iso_p, iso_before,
                                is_cancelled=mount_cancel.is_set)
                            else "")
                    else:
                        RipperApp._post_source_activity(
                            self, mount_activity,
                            "ISO wird abschließend bestätigt",
                            detail=("Vollständige Sicherheitsprüfung · "
                                    "Schritt 2 von 2"),
                            progress=None, state="running")
                        iso_after = iso_source_fingerprint(
                            iso_p, is_cancelled=mount_cancel.is_set,
                            on_progress=(
                                RipperApp._iso_hash_progress_callback(
                                    self, mount_activity,
                                    "ISO wird abschließend bestätigt")),
                            phase="mount_final") or ""
                elif mount_cancel.is_set() and mounted_now:
                    _request_dismount()
                    mounted_now = False
                    letter = ""
                _close_mount_lease()
                lease = None
                mounted_letter_after = ""
                if letter and iso_after and not mount_cancel.is_set():
                    try:
                        # ``ensure_mounted`` only proves the mapping at the
                        # start of the analysis.  A concurrent unmount/mount
                        # can otherwise leave the same drive letter pointing
                        # at another image while the selected ISO itself stays
                        # byte-identical.  Re-query the exact accepted
                        # ImagePath as the final worker-side proof immediately
                        # before the Tk commit.
                        from ..core.isomount import get_mounted_letter
                        mounted_letter_after = str(
                            get_mounted_letter(
                                accepted_snapshot.canonical) or ""
                        ).rstrip(":").strip().upper()
                    except Exception:
                        mounted_letter_after = ""
                expected_letter = str(
                    letter or "").rstrip(":").strip().upper()
                if mount_cancel.is_set():
                    failure_reason = "cancelled"
                elif failure_reason == "source_locked":
                    pass
                elif iso_before != accepted_snapshot.token:
                    failure_reason = "source_changed"
                elif (letter and order_source_proof
                      and iso_after != accepted_snapshot.token):
                    failure_reason = "source_changed"
                elif (letter and (not expected_letter
                                  or mounted_letter_after
                                  != expected_letter)):
                    failure_reason = "proof_failed"
                if failure_reason:
                    order_source_proof = None
                    sealed_order_evidence = None
                    source_state = ""
                    source_content_hash = ""

                def _commit_mount_result():
                    if mount_cancel.is_set():
                        _request_dismount()
                        return "cancelled"
                    # Quelle inzwischen gewechselt? Dann Ergebnis verwerfen.
                    if (getattr(self, "_accepted_scan_binding", None)
                            != accepted_snapshot
                            or not _scan_source_binding_matches(
                                accepted_snapshot,
                                self._drive_var.get(),
                                getattr(self, "_disc_gen", -1))
                            or int(getattr(
                                self, "_disc_gen", 0) or 0)
                            != mount_generation):
                        _request_dismount()
                        return "stale"
                    if failure_reason == "source_changed":
                        _request_dismount()
                        self._log(
                            "[ISO] Die ISO-Datei hat sich während der "
                            "Bereitstellung geändert; Ergebnis verworfen.",
                            "Red")
                        return "source_changed"
                    if failure_reason == "source_locked":
                        _request_dismount()
                        self._log(
                            "[ISO] Die Datei konnte nicht gegen Änderungen "
                            "geschützt werden. Bitte andere Programme mit "
                            "Schreibzugriff schließen und erneut scannen.",
                            "Red")
                        return "source_locked"
                    if not letter:
                        # ``Mount-DiskImage`` may have attached successfully
                        # before Windows exposes a volume letter. We still own
                        # that attachment and must not leak it on this failure.
                        _request_dismount()
                        self._log("[ISO] Bereitstellen fehlgeschlagen – die "
                                  "Reihenfolge-Stimmen sind eingeschränkt. "
                                  "Tipp: ISO in Windows mounten (Rechtsklick → "
                                  "Bereitstellen) und erneut scannen.",
                                  "DarkOrange")
                        return "mount_failed"
                    if (failure_reason == "proof_failed"
                            or not order_source_proof):
                        _request_dismount()
                        self._log(
                            "[ISO] Die ISO-Datei oder ihre gemountete Struktur "
                            "war während der Bindung nicht unverändert. "
                            "Ergebnis verworfen; bitte erneut scannen.",
                            "Red")
                        return "proof_failed"
                    self._disc_letter = letter
                    self._disc_is_virtual = True
                    self._disc_votes_cache = None
                    self._menu_episode_count = 0
                    if re.fullmatch(
                            r"[0-9A-F]{32}",
                            str(source_content_hash or "")):
                        self._disc_content_hash = source_content_hash
                    binding_valid = True
                    try:
                        proof_kind, proof_root, proof_token = (
                            order_source_proof)
                        current_root = (
                            normalize_bdmv_root(
                                f"{str(letter).rstrip(':')}:\\")
                            if proof_kind == "BD"
                            else normalize_dvd_root(
                                f"{str(letter).rstrip(':')}:\\")
                            if proof_kind == "DVD" else None)
                        token_pattern = (
                            r"bdmv3:[0-9a-f]{64}"
                            if proof_kind == "BD"
                            else r"dvd1:[0-9a-f]{64}")
                        state_pattern = (
                            r"bdmv-state1:[0-9a-f]{64}"
                            if proof_kind == "BD"
                            else r"dvd-state1:[0-9a-f]{64}")
                        if (not current_root
                                or current_root != proof_root
                                or re.fullmatch(
                                    token_pattern,
                                    str(proof_token or "")) is None
                                or re.fullmatch(
                                    state_pattern,
                                    str(source_state or "")) is None):
                            raise ValueError("unstable ISO structure")
                        self._disc_type = proof_kind
                        self._disc_source_fingerprint = str(proof_token)
                        self._disc_source_state = str(source_state)
                        self._disc_source_state_check = None
                        self._disc_dvd_root = (
                            current_root if proof_kind == "DVD" else "")
                        self._order_source_scan_proof = (
                            str(proof_token), current_root,
                            mount_generation, "iso",
                            accepted_snapshot.canonical)
                        current_candidates = select_episode_candidates(
                            dict(getattr(self, "_titles", {}) or {}),
                            mode_snapshot)
                        if (order_candidate_key(current_candidates)
                                != candidate_snapshot_key):
                            raise ValueError("title snapshot changed")
                        if _sealed_order_evidence_matches(
                                sealed_order_evidence, proof_kind,
                                current_root, proof_token, source_state,
                                mount_generation, current_candidates):
                            self._disc_votes_cache = (
                                sealed_order_evidence)
                            self._menu_episode_count = int(
                                sealed_order_evidence.read
                                .menu_episode_count or 0)
                    except Exception:
                        binding_valid = False
                        self._disc_source_fingerprint = ""
                        self._disc_source_state = ""
                        self._disc_source_state_check = None
                        self._order_source_scan_proof = None
                        self._disc_dvd_root = ""
                        self._disc_content_hash = ""
                        self._disc_votes_cache = None
                        self._menu_episode_count = 0
                    if not binding_valid:
                        self._disc_letter = ""
                        self._disc_type = ""
                        self._disc_is_virtual = False
                        _request_dismount()
                        self._log(
                            "[ISO] Die abschließende Strukturprüfung ist "
                            "fehlgeschlagen; Ergebnis verworfen.", "Red")
                        return "proof_failed"
                    if mounted_now:
                        self._iso_mounted_by_us = iso_p
                    # Disc-Typ anhand der Ordnerstruktur bestimmen
                    try:
                        if Path(f"{letter}:/BDMV").is_dir():
                            self._disc_type = "BD"
                        elif Path(f"{letter}:/VIDEO_TS").is_dir():
                            self._disc_type = "DVD"
                    except Exception:
                        pass
                    self._log(f"[ISO] In Windows bereitgestellt ({letter}:) – "
                              f"Reihenfolge-Analyse läuft jetzt auf der echten "
                              f"Disc-Struktur.", "DarkGreen")
                    # Ordnungs-Kette erneut ausfuehren (Stimmen + Konsens),
                    # sofern der Nutzer nicht schon manuell gesperrt hat.
                    try:
                        if self._titles and not getattr(self, "_order_locked",
                                                        False):
                            self._rebuild_title_list()
                        if self._disc_type == "BD":
                            self._start_bdpl_order_async()
                    except Exception:
                        pass
                    return "success"

                def _done():
                    result = "error"
                    try:
                        result = _commit_mount_result()
                    except BaseException as exc:
                        _request_dismount()
                        self._disc_letter = ""
                        self._disc_type = ""
                        self._disc_is_virtual = False
                        self._disc_source_fingerprint = ""
                        self._disc_source_state = ""
                        self._disc_source_state_check = None
                        self._order_source_scan_proof = None
                        self._disc_dvd_root = ""
                        self._disc_content_hash = ""
                        self._disc_votes_cache = None
                        self._menu_episode_count = 0
                        try:
                            self._log(
                                f"[ISO] Abschlussfehler: {str(exc)[:200]}",
                                "Red")
                        except Exception:
                            pass
                        result = "error"
                    finally:
                        _release_mount_slot(result)

                self.after(0, _done)

            def _work_guarded():
                try:
                    _work()
                except BaseException as exc:
                    _close_mount_lease()
                    if mount_runtime.get("mounted_now"):
                        _request_dismount()
                    try:
                        message = str(exc or "Unbekannter Hintergrundfehler")
                    except Exception:
                        message = "Unbekannter Hintergrundfehler"

                    def _failed():
                        try:
                            self._log(
                                f"[ISO] Hintergrundfehler: {message[:200]}",
                                "Red")
                        except Exception:
                            pass
                        _release_mount_slot("error", message[:240])

                    try:
                        self.after(0, _failed)
                    except Exception:
                        pass

            threading.Thread(target=_work_guarded, daemon=True).start()
        except Exception:
            self._iso_mount_running = False
            if (getattr(self, "_iso_mount_cancel_event", None)
                    is mount_cancel):
                self._iso_mount_cancel_event = None
            RipperApp._finish_source_activity(
                self, mount_activity, "ISO-Analyse fehlgeschlagen",
                "Die ISO konnte nicht für die Reihenfolge vorbereitet werden.",
                state="error")

    # ── TheDiscDb (Community-Disc-Mapping) ───────────────────────────────────

    def _start_discdb_async(self):
        """Fragt TheDiscDb (thediscdb.com, GitHub-Datensatz) im HINTERGRUND nach
        einem von Menschen gepflegten Disc→Episoden-Mapping (DiscDbEnabled=1).
        Ergebnis wird als staerkste Stimme in den Reihenfolge-Konsens gehaengt
        (_discdb_order) und liefert zusaetzlich das Episodenfenster der Disc.
        Vollstaendig defensiv – ohne Netz/Match passiert einfach nichts."""
        try:
            if str(self._cfg.get("DiscDbEnabled", "1")) != "1":
                return
            if self._mode.get() not in ("Serie", "Anime"):
                return
            if getattr(self, "_discdb_running", False):
                return
            if getattr(self, "_discdb_order", None):
                return                      # schon ein Ergebnis fuer diese Disc
            # Namens-VARIANTEN sammeln – TheDiscDb-Ordner heissen meist nach dem
            # englischen Titel. Fuer Anime deshalb zusaetzlich die AniList-Titel
            # (englisch/romaji/nativ) mitgeben, fuer Serien den Feld-/Disc-Namen.
            names = [self._txt_name.get().strip(),
                     strip_disc_markers(self._disc_name or "")]
            try:
                al = getattr(self, "_anilist_result", None) or {}
                names += [al.get("title_english", ""), al.get("title_romaji", ""),
                          al.get("title_native", "")]
            except Exception:
                pass
            names = [n for n in names if n and n.strip()]
            if not names or len(self._title_order) < 2:
                return
            durs = {}
            dvd_mode = False
            for tid in self._title_order:
                t = self._titles.get(tid)
                if t is not None and getattr(t, "has_mpls", False):
                    pl = getattr(t, "mpls_nr", None)
                    d  = int(getattr(t, "duration_secs", 0) or 0)
                    if (type(pl) is int
                            and 0 <= pl <= 99_999 and d > 0):
                        durs[pl] = d
            if len(durs) < 2:
                # DVD-Modus (keine Playlists): Dauer-Match ueber Titel-IDs –
                # TheDiscDb enthaelt auch DVD-Releases, deren Episoden-Dauern
                # reichen fuer eine streng bijektive Zuordnung.
                durs = {}
                for tid in self._title_order:
                    t = self._titles.get(tid)
                    if t is None or getattr(t, "has_mpls", False):
                        continue
                    d = int(getattr(t, "duration_secs", 0) or 0)
                    if d > 0:
                        durs[int(tid)] = d
                dvd_mode = len(durs) >= 2
            if len(durs) < 2:
                return
            year = self._txt_year.get().strip()
            tmdb_id = str(getattr(self, "_dvd_order_series_id", "") or "")
            gen = self._discdb_gen
            self._discdb_running = True
            self._log("[DiscDB] Suche Community-Mapping für diese Disc…", "Gray")

            def _work():
                res = None
                try:
                    from ..core import discdb
                    res = discdb.find_disc(names, year, durs, tmdb_id=tmdb_id,
                                           dvd=dvd_mode)
                except Exception:
                    res = None

                def _done():
                    if gen != self._discdb_gen:
                        return              # Disc wurde inzwischen gewechselt
                    self._discdb_running = False
                    if res:
                        self._discdb_order = tuple(res["order"])
                        self._discdb_map   = dict(res["map"])
                        self._log(f"[DiscDB] ✓ Disc erkannt: {res['series']} – "
                                  f"{res['release']} / {res['disc']} "
                                  f"(Trefferquote {int(res['score'] * 100)}%). "
                                  f"Episoden S{res['season']} "
                                  f"E{res['ep_min']}–E{res['ep_max']}.",
                                  "DarkGreen")
                        try:
                            if int(res["ep_min"]) != int(self._ep_value()):
                                self._log(f"[DiscDB] Hinweis: Laut Community beginnt "
                                          f"diese Disc bei Episode {res['ep_min']} – "
                                          f"eingestellt ist {self._ep_value()}. "
                                          f"Ggf. Episodenfeld anpassen.", "DarkOrange")
                        except Exception:
                            pass
                        # Konsens mit der neuen, starken Stimme neu bewerten
                        self._order_consensus_check()
                    else:
                        self._log("[DiscDB] Kein Community-Eintrag für diese Disc "
                                  "gefunden (oder kein Netz).", "Gray")
                self.after(0, _done)

            threading.Thread(target=_work, daemon=True).start()
        except Exception:
            pass

    # ── Hell/Dunkel-Modus ────────────────────────────────────────────────────

    def _apply_log_tags(self):
        """Protokoll-Tagfarben passend zum aktuellen Modus setzen."""
        try:
            for tag, col in log_tags().items():
                self._log_text._textbox.tag_configure(tag, foreground=col)
        except Exception:
            pass

    def _toggle_dark(self):
        """Mond-/Sonnen-Knopf im Header: sofort umschalten + merken."""
        dark_now = ctk.get_appearance_mode() == "Dark"
        self._cfg["Theme"] = "light" if dark_now else "dark"
        try:
            save_config(self._cfg)
        except Exception:
            pass
        # Offenes Einstellungs-Formular synchron halten (sonst wuerde dessen
        # "Speichern" den Modus wieder zuruecksetzen)
        try:
            sp = getattr(self, "_settings_panel", None)
            if sp is not None and hasattr(sp, "_theme_var"):
                sp._theme_var.set("Hell" if dark_now else "Dunkel")
        except Exception:
            pass
        self._apply_appearance()

    def _apply_appearance(self):
        """Wendet cfg['Theme'] an (hell/dunkel) und zieht die Nicht-CTk-Widgets
        nach: Canvases (Disc, Punkte, Wortmarke), Popup-Menü, Protokoll-Tags,
        Warteschlangen-Tabelle. CTk-Widgets wechseln ueber die Farbtupel selbst."""
        mode = UI_PREFS.normalize_theme(self._cfg.get("Theme", "system"))
        ctk.set_appearance_mode(mode)
        try:
            ctk.set_widget_scaling(UI_PREFS.scaling_factor(
                self._cfg.get("UIScaling", "100")))
        except Exception:
            pass
        ultra_theme.set_reduced_motion(UI_PREFS.enabled(
            self._cfg.get("ReducedMotion", "0")))
        try:
            if ultra_theme.reduced_motion():
                self._stop_disc_animation()
            else:
                self._spin_disc()
        except Exception:
            pass

        # Header-Knopf-Symbol
        try:
            self._btn_dark.configure(
                text=("☀  Hell" if ctk.get_appearance_mode() == "Dark"
                      else "◐  Dunkel"))
        except Exception:
            pass
        # tk.Canvas-Hintergruende (verstehen keine CTk-Farbtupel)
        try:
            self._disc_canvas.configure(bg=self._theme_bg())
            self._draw_disc(spinning=not ultra_theme.reduced_motion())
        except Exception:
            pass
        try:
            self._drive_dot.configure(bg=pick(C_CARD))
        except Exception:
            pass
        try:
            for nb in self._nav.values():
                nb.refresh_theme()
        except Exception:
            pass
        try:
            cv = getattr(self._wordmark, "_wm_canvas", None)
            if cv is not None:
                cv.configure(bg=pick(C_SIDEBAR))
        except Exception:
            pass
        # Popup-Menü mit Modus-Farben neu aufbauen (Shortcuts bleiben gleich)
        try:
            self._build_menu()
        except Exception:
            pass
        # Protokoll-Tagfarben + Warteschlangen-Tabelle
        self._apply_log_tags()
        try:
            bp = getattr(self, "_batch_panel", None)
            if bp is not None:
                bp.apply_theme()
        except Exception:
            pass

    def _build_menu(self):
        """Alle Datei/Disc/Tools/VLC-Funktionen als Popup-Menü. Das Ultra-Design
        hat keine native Menüleiste – das Menü öffnet über den „⋯"-Button im
        Header; alle Tastenkürzel bleiben erhalten."""
        def _m():
            return tk.Menu(self, tearoff=0,
                           bg=pick(C_FIELD), fg=pick(C_INK),
                           activebackground=pick(C_ACCENT_SOFT),
                           activeforeground=pick(C_ACCENT_INK),
                           relief="flat", borderwidth=6)
        menu = _m()
        self._app_menu = menu
        file_m = _m()
        menu.add_cascade(label="Datei", menu=file_m)
        file_m.add_command(label="ISO öffnen...",      command=self._open_iso,    accelerator="Ctrl+O")
        file_m.add_command(label="Blu-ray-Ordner öffnen...",
                           command=self._open_bdmv_folder,
                           accelerator="Ctrl+Shift+O")
        file_m.add_command(label="Ausgabe-Ordner...",   command=self._browse_out,  accelerator="Ctrl+D")
        file_m.add_separator()
        file_m.add_command(label="Einstellungen...",    command=self._show_settings, accelerator="Ctrl+,")
        file_m.add_separator()
        file_m.add_command(label="Beenden",             command=self._on_close,    accelerator="Alt+F4")

        disc_m = _m()
        menu.add_cascade(label="Disc", menu=disc_m)
        disc_m.add_command(label="Erneut scannen",      command=self._start_scan,  accelerator="F5")
        disc_m.add_command(label="Disc auswerfen",      command=self._eject,       accelerator="Ctrl+E")

        tools_m = _m()
        menu.add_cascade(label="Tools", menu=tools_m)
        tools_m.add_command(label="Rip-Verlauf",        command=self._show_history)
        tools_m.add_command(label="💿 Schon bearbeitete Discs (gesehen/bestätigt)",
                            command=self._show_seen_discs)
        tools_m.add_command(label="🖼 Kontaktabzug (alle Episoden)", command=self._contact_sheet)
        tools_m.add_command(label="📊 Disc-Info / Qualität (gewählter Titel)",
                            command=self._show_disc_info)
        tools_m.add_command(label="🏷 Extras benennen (Namen aus dem VLC-Menü)…",
                            command=self._name_extras_dialog)
        tools_m.add_command(label="🎁 Aussortierte Extras als Specials (S00) rippen",
                            command=self._rip_specials_start)
        tools_m.add_command(label="✂ Lange Datei in Episoden aufteilen (Play-All)",
                            command=self._split_into_episodes)
        tools_m.add_command(label="🗣 Episoden per Dialog erkennen (Whisper, kostenlos)",
                            command=self._whisper_match)
        tools_m.add_command(label="🧠 Folgen per Inhalt prüfen (tvidentify · Gemini)…",
                            command=self._tvidentify_check_folder)
        tools_m.add_command(label="🔗 Reihenfolge per Vorschau-Kette prüfen (offline)…",
                            command=self._preview_chain_check_folder)
        tools_m.add_command(label="🧩 Disc-Menü auslesen (BD-J/JAR, Warner, Disney)…",
                            command=self._menu_inspect)
        tools_m.add_command(label="🗜 Datei komprimieren (HandBrake)…",
                            command=self._transcode_tool)
        tools_m.add_command(label="🔊 Lautstärke angleichen (EBU R128)…",
                            command=self._normalize_tool)
        tools_m.add_command(label="➕ Audiospuren hinzufügen (auto-sync)…",
                            command=self._add_audio_tool)
        tools_m.add_separator()
        tools_m.add_command(label="➕ Zur Warteschlange hinzufügen (aktuelle Auswahl)",
                            command=self._add_to_batch)
        tools_m.add_command(label="📋 Warteschlange öffnen",
                            command=self._open_batch)
        tools_m.add_separator()
        tools_m.add_command(label="🛡 MakeMKV: Custom-Java für Schutz setzen",
                            command=self._set_makemkv_java)
        tools_m.add_separator()
        tools_m.add_command(label="🤝 Bei TheDiscDb eintragen & hochladen (komplett, mit Hash)…",
                            command=self._discdb_contribute_dialog)
        tools_m.add_command(label="🖴 Laufwerk-Info (Modell · Firmware · LibreDrive)",
                            command=self._show_drive_info)
        tools_m.add_command(label="📄 Log-Datei öffnen",   command=self._open_log_file)
        tools_m.add_command(label="settings.conf öffnen", command=self._open_settings_conf)

        # VLC-Absicherung
        vlc_m = _m()
        menu.add_cascade(label="VLC", menu=vlc_m)
        vlc_m.add_command(label="🔓 Quelle entschlüsselt in VLC (MakeMKV-Stream)", command=self._vlc_stream_source)
        vlc_m.add_command(label="■ MakeMKV-Stream beenden",                command=self._vlc_stream_stop)
        vlc_m.add_separator()
        vlc_m.add_command(label="▶ Ergebnis prüfen (letzte MKV in VLC)", command=self._vlc_check_result)
        vlc_m.add_command(label="🔎 Quelle prüfen (Disc/ISO direkt in VLC)", command=self._vlc_check_source)
        vlc_m.add_command(label="🎯 Echte Playlist in VLC prüfen (Titel-Punkt-Trick)",
                          command=self._vlc_titlecheck)
        vlc_m.add_command(label="🧭 Virtuelle Menüabfrage (geführt)…",
                          command=self._virtual_menu_query)
        vlc_m.add_separator()
        vlc_m.add_command(label="🆘 Notfall-Rip mit VLC…",                command=self._vlc_fallback_rip)
        vlc_m.add_separator()
        vlc_m.add_command(label="🧪 Disc-Reihenfolge aus Menü-Navigation lesen (HDMV, experimentell)",
                          command=self._navorder_show)
        vlc_m.add_command(label="🧪 BD-J: Playlists aus BDJO-Dateien lesen (experimentell)",
                          command=self._bdjo_show)
        vlc_m.add_command(label="🧪 Echte Playlists finden (Segment-Analyse, experimentell)",
                          command=self._segmap_show)
        vlc_m.add_command(label="🧪 Serien: Episodenreihenfolge aus Play-All (automatisch)",
                          command=self._playall_order)
        vlc_m.add_command(label="📀 Serien: DVD-Reihenfolge (TMDB) ein/aus",
                          command=self._toggle_dvd_order)
        vlc_m.add_command(label="🩺 Disc-Reihenfolge diagnostizieren (ohne Rippen)",
                          command=self._diagnose_order)
        vlc_m.add_command(label="🧩 Disc-Struktur analysieren (Kandidaten + Manifest, ohne Rippen)",
                          command=self._analyze_structure)
        vlc_m.add_separator()
        vlc_m.add_command(label="🔬 Mit bdpl-Tool gegenchecken (Reihenfolge vergleichen)",
                          command=self._bdpl_check)
        # 🤖 Player-Simulation ENTFERNT (abgeschlossenes Experiment): VLC
        # bietet keinen skriptbaren Titel-Zugriff fuer Blu-rays (RC `title_n`
        # und MRL `#N` werden ignoriert, es spielt immer der Haupttitel), und
        # jede Headless-Instanz startet via libmmbd einen MakeMKV-Prozess,
        # der das Laufwerk fuer echte Scans blockieren kann (600-s-Timeout).
        # Der 🛰-Mitschnitt ist der verlaessliche Weg. Details: LIESMICH.

        # Tastenkürzel
        self.bind("<Control-o>", lambda e: self._open_iso())
        self.bind("<Control-Shift-O>", lambda e: self._open_bdmv_folder())
        self.bind("<Control-d>", lambda e: self._browse_out())
        self.bind("<Control-comma>", lambda e: self._show_settings())
        self.bind("<F5>",        lambda e: self._start_scan())
        self.bind("<Control-e>", lambda e: self._eject())
        self.bind("<F1>",        lambda e: self._show_help())
        # Direkte, merkbare Navigation für Tastaturnutzer. Die Ziffern folgen
        # exakt der sichtbaren Reihenfolge in der Sidebar.
        self.bind("<Alt-Key-1>", lambda e: self._show_view("source"))
        self.bind("<Alt-Key-2>", lambda e: self._show_view("titles"))
        self.bind("<Alt-Key-3>", lambda e: self._show_view("ripping"))
        self.bind("<Alt-Key-4>", lambda e: self._show_view("queue"))
        self.bind("<Alt-Key-5>", lambda e: self._show_view("history"))
        self.bind("<Alt-Key-6>", lambda e: self._show_view("settings"))

    # ── Hilfsmethoden ─────────────────────────────────────────────────────────

    def _theme_bg(self) -> str:
        # passt zur Karten-Fläche C_CARD, damit das Disc-Canvas nahtlos einblendet
        return C_CARD[1] if ctk.get_appearance_mode() == "Dark" else C_CARD[0]

    def _theme_fg(self) -> str:
        return C_INK[1] if ctk.get_appearance_mode() == "Dark" else C_INK[0]

    def _log(self, msg: str, color: str = "Black"):
        """Schreibt ins Log-Textfeld (thread-safe via after()) und in die Logdatei."""
        import datetime
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        # Persistentes Logfile (für spätere Fehlersuche) – wirft nie
        try:
            lf = getattr(self, "_log_file", None)
            if lf:
                with open(lf, "a", encoding="utf-8", errors="replace") as fh:
                    fh.write(f"[{ts}] {msg}\n")
        except Exception:
            pass

        def _do():
            try:
                display_msg = str(I18N.render_text(msg) or "")
                # Zeilen-Puffer: Grundlage fuer den Filter UND faengt Zeilen
                # auf, die anfallen, bevor die Rip-View (mit dem Log-Feld)
                # im gestaffelten Start gebaut wurde.
                self._log_lines.append((ts, msg, color))
                if len(self._log_lines) > 5000:
                    del self._log_lines[:1000]
                if self._log_text is None:
                    return
                source_line = f"[{ts}] {msg}"
                display_line = f"[{ts}] {display_msg}"
                if (self._log_filter
                        and self._log_filter not in source_line.lower()
                        and self._log_filter not in display_line.lower()):
                    return                    # aktiver Filter blendet aus
                self._log_text.configure(state="normal")
                self._log_text._textbox.insert(
                    "end", display_line + "\n", color)
                self._log_text._textbox.see("end")
                self._log_text.configure(state="disabled")
            except Exception:
                pass
        self.after(0, _do)

    def _log_callback_exception(self, exc, val, tb):
        """Tk-Callback-Fehlerbehandlung: schreibt den vollen Traceback ins Logfile und
        einen kurzen Hinweis ins Log-Feld – damit sonst stille Abstuerze in
        Button-/Event-Handlern sichtbar und nachvollziehbar werden. Wirft nie."""
        import traceback
        try:
            text = "".join(traceback.format_exception(exc, val, tb))
        except Exception:
            text = f"{exc}: {val}"
        try:
            lf = getattr(self, "_log_file", None)
            if lf:
                with open(lf, "a", encoding="utf-8", errors="replace") as fh:
                    fh.write("\n[UNERWARTETER FEHLER in GUI-Callback]\n" + text + "\n")
        except Exception:
            pass
        try:
            self._log(f"[Fehler] {type(val).__name__}: {val}  (Details im Logfile)", "Red")
        except Exception:
            pass

    def _clear_log(self):
        self._log_lines = []
        try:
            self._log_text.configure(state="normal")
            self._log_text.delete("0.0", "end")
            self._log_text.configure(state="disabled")
        except Exception:
            pass

    def _render_log(self):
        """Baut das Log-Feld aus dem Zeilen-Puffer neu auf (mit Filter)."""
        try:
            if self._log_text is None:
                return
            flt = self._log_filter
            self._log_text.configure(state="normal")
            self._log_text._textbox.delete("1.0", "end")
            for ts, msg, tag in self._log_lines:
                source_line = f"[{ts}] {msg}"
                line = f"[{ts}] {I18N.render_text(msg)}"
                if (flt and flt not in source_line.lower()
                        and flt not in line.lower()):
                    continue
                self._log_text._textbox.insert("end", line + "\n", tag)
            self._log_text._textbox.see("end")
            self._log_text.configure(state="disabled")
        except Exception:
            pass

    def _set_log_filter(self, text):
        """Filter-Eingabe uebernehmen und Log neu rendern (leer = alles)."""
        self._log_filter = str(text or "").strip().lower()
        self._render_log()

    def _copy_log(self):
        """Kopiert den (gefilterten) Log-Inhalt in die Zwischenablage."""
        try:
            flt = self._log_filter
            lines = []
            for ts, message, _tag in self._log_lines:
                source_line = f"[{ts}] {message}"
                line = f"[{ts}] {I18N.render_text(message)}"
                if (not flt or flt in source_line.lower()
                        or flt in line.lower()):
                    lines.append(line)
            self.clipboard_clear()
            self.clipboard_append("\n".join(lines))
            self._log(f"[Log] {len(lines)} Zeile(n) in die Zwischenablage "
                      f"kopiert.", "Gray")
        except Exception:
            pass

    def _update_preview(self):
        """Aktualisiert Pfad-Vorschau unter dem Ausgabe-Feld."""
        try:
            name    = self._txt_name.get().strip()
            year    = self._txt_year.get().strip()
            season  = int(self._staffel.get() or "1")
            ep      = self._ep_value()
            title   = self._txt_ep_title.get().strip()
            mode    = self._mode.get()
            out     = self._txt_out.get().strip()
            cfg_tmp = dict(self._cfg)
            cfg_tmp["OutputFolder"] = out
            if name:
                p = build_output_path(cfg_tmp, name, year, season, ep, title, mode)
                self._lbl_preview.configure(text=f"→ {p}", localize=False)
            else:
                self._lbl_preview.configure(text="")
        except Exception:
            pass

    @staticmethod
    def _mix_col(c1, c2, t):
        t = 0.0 if t < 0 else 1.0 if t > 1 else t
        return "#%02x%02x%02x" % tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))

    def _draw_disc(self, spinning: bool = False):
        """Zeichnet eine 3D-anmutende, animierte Blu-ray-Disc (elliptisch gekippt,
        Blauverlauf + rotierender Schimmer)."""
        c = self._disc_canvas
        c.delete("all")
        cx, cy = 35, 36
        rx, ry = 30, 21                     # elliptisch = leicht gekippt -> 3D-Wirkung
        angle = self._disc_angle

        # Schlagschatten darunter (Tiefe)
        c.create_oval(cx-rx, cy-ry+6, cx+rx, cy+ry+7, fill="#04060b", outline="")

        # Disc-Körper: konzentrische Ellipsen mit Blu-ray-Blauverlauf
        edge   = (10, 28, 78)               # tiefes Blau außen
        midcol = (46, 130, 220)             # helles Blau (Reflexband)
        inner  = (12, 30, 62)               # dunkler zur Nabe
        steps  = 16
        for i in range(steps):
            t  = i / (steps - 1)
            er = rx * (1 - t * 0.98)
            eY = ry * (1 - t * 0.98)
            col = (self._mix_col(edge, midcol, t / 0.5) if t < 0.5
                   else self._mix_col(midcol, inner, (t - 0.5) / 0.5))
            c.create_oval(cx-er, cy-eY, cx+er, cy+eY, fill=col, outline="")

        # feine Daten-Spur-Ringe
        for rr in (0.86, 0.72, 0.58, 0.44):
            c.create_oval(cx-rx*rr, cy-ry*rr, cx+rx*rr, cy+ry*rr,
                          outline="#1c3c70", width=1)

        # EINE zusammenhängende, weiche Lichtsichel, die smooth rotiert – statt
        # mehrerer einzelner Striche. Wirkt wie Licht, das über eine sich drehende,
        # glänzende Disc wandert. Aus vielen dünnen Bögen mit Helligkeitsverlauf.
        bb  = (cx - rx + 2, cy - ry + 2, cx + rx - 2, cy + ry - 2)
        bb2 = (cx - rx + 5, cy - ry + 4, cx + rx - 5, cy + ry - 4)
        span = 130                       # Breite der Lichtsichel (Grad)
        seg  = 18
        step = span / seg
        dark = (16, 38, 86)              # Disc-Blau -> Sichel läuft weich aus
        for k in range(seg):
            t = k / (seg - 1)
            inten = math.sin(math.pi * t) ** 1.3        # Mitte hell, Ränder weich
            a0 = (angle + t * span) % 360
            c.create_arc(*bb, start=a0, extent=step + 1.5, style=tk.ARC,
                         outline=self._mix_col(dark, (212, 240, 255), inten), width=2)
            # sehr dezente zweite Reflexion gegenüber (glänziger Look, nicht aufdringlich)
            c.create_arc(*bb2, start=(a0 + 180) % 360, extent=step + 1.5, style=tk.ARC,
                         outline=self._mix_col(dark, (150, 185, 225), inten * 0.4),
                         width=1)

        # Nabe / Mittelloch
        hx, hy = 8, 6
        c.create_oval(cx-hx-3, cy-hy-3, cx+hx+3, cy+hy+3,
                      fill="#0a1730", outline="#2f63ad", width=1)
        c.create_oval(cx-hx, cy-hy, cx+hx, cy+hy,
                      fill=self._theme_bg(), outline="#3f7ed0")

    def _stop_disc_animation(self):
        """Stoppt genau eine geplante Disc-Schleife und zeichnet statisch."""
        try:
            after_id = getattr(self, "_disc_anim_after_id", None)
            if after_id is not None:
                self.after_cancel(after_id)
        except Exception:
            pass
        self._disc_anim_after_id = None
        self._disc_anim_running = False
        try:
            self._draw_disc(spinning=False)
        except Exception:
            pass

    def _spin_disc(self):
        """Startet die Dauer-Animation der Blu-ray (idempotent – nur eine Schleife)."""
        if ultra_theme.reduced_motion():
            self._stop_disc_animation()
            return
        if (getattr(self, "_disc_anim_running", False)
                or getattr(self, "_disc_anim_after_id", None) is not None):
            return
        self._disc_anim_running = True
        self._animate_disc()

    def _animate_disc(self):
        """Endlosschleife: dreht die Blu-ray dauerhaft – schnell beim Arbeiten,
        ruhig im Leerlauf (dort halb so viele Neuzeichnungen bei gleicher
        Drehgeschwindigkeit); minimiert wird gar nicht gezeichnet."""
        try:
            # Der gerade ausgefuehrte Callback ist nicht mehr abbrechbar. Nur
            # die nachfolgende Planung wird als aktuelle ID gespeichert.
            self._disc_anim_after_id = None
            if not getattr(self, "_disc_anim_running", False):
                return
            if ultra_theme.reduced_motion():
                self._stop_disc_animation()
                return
            busy = (
                self._ripping
                or (self._scan_thread and self._scan_thread.is_alive())
                or getattr(self, "_iso_mount_running", False))
            self._disc_angle = (self._disc_angle + (13 if busy else 6)) % 360
            try:
                minimized = (self.state() == "iconic")
            except Exception:
                minimized = False
            if not minimized:
                self._draw_disc(spinning=True)
            self._disc_anim_after_id = self.after(
                40 if busy else 160, self._animate_disc)
        except Exception:
            self._disc_anim_running = False
            self._disc_anim_after_id = None

    # ── Disc-Scan ─────────────────────────────────────────────────────────────

    def _reset_scan_state(self):
        """Verwirft ALLE Daten einer vorher geöffneten ISO/Disc, damit ein neuer
        Scan wirklich frisch ist (kein Hängenbleiben an der alten ISO)."""
        self._disc_gen = int(getattr(self, "_disc_gen", 0) or 0) + 1
        # Ein laufender Mount darf nur bis zum nächsten sicheren Abbruchpunkt
        # auslaufen; ein noch nicht gestarteter Wunsch ist sofort veraltet.
        self._pending_iso_mount = ""
        try:
            cancel = getattr(self, "_iso_mount_cancel_event", None)
            if getattr(self, "_iso_mount_running", False) and cancel is not None:
                cancel.set()
        except Exception:
            pass
        self._anilist_gen = int(getattr(self, "_anilist_gen", 0) or 0) + 1
        self._anime_enrich_running = False
        self._invalidate_tmdb_requests()
        self._titles = {}
        self._title_order = []
        self._ref_runtime = 0
        self._extras_order = []
        self._order_locked = False
        self._workflow_rip_completed = False
        try:
            self._cb_title.configure(values=[])
            self._cb_title.set("")
        except Exception:
            pass
        # Audio-/Untertitel-Listen komplett leeren
        for scroll in (getattr(self, "_audio_scroll", None),
                       getattr(self, "_sub_scroll", None)):
            if scroll is not None:
                for w in scroll.winfo_children():
                    try:
                        w.destroy()
                    except Exception:
                        pass
        self._audio_checks  = []
        self._sub_checks    = []
        self._audio_streams = []
        self._sub_streams   = []
        # Disc-Infos zurücksetzen
        self._disc_letter = ""
        self._disc_type   = ""
        self._disc_root   = ""
        self._disc_dvd_root = ""
        self._disc_source_fingerprint = ""
        self._disc_source_state = ""
        self._disc_source_state_check = None
        self._accepted_scan_binding = None
        self._order_source_scan_proof = None
        self._expected_order_source_fingerprint = None
        self._disc_content_hash = ""
        try:
            self._lbl_disc_name.configure(
                text="Keine Disc", localize=True)
        except Exception:
            pass

        # Metadaten der vorigen Disc/ISO verwerfen, damit der NEUE Titel frisch
        # erkannt + gesucht wird (sonst bleibt Name/Poster/TMDB der alten ISO stehen).
        for entry in (getattr(self, "_txt_name", None),
                      getattr(self, "_txt_year", None),
                      getattr(self, "_txt_ep_title", None)):
            if entry is not None:
                try:
                    entry.delete(0, "end")
                except Exception:
                    pass
        self._tmdb_meta      = {}
        self._anilist_result = None
        self._ep_titles      = {}
        self._ep_texts       = {}
        self._ep_runtimes    = {}
        self._ep_titles_aired   = {}      # Sicherung der Sende-Reihenfolge (Umschalter)
        self._ep_runtimes_aired = {}
        self._dvd_order        = None     # DVD-Reihenfolge (TMDB Episode-Group Typ 3)
        self._dvd_order_active = False    # True = DVD- statt Sende-Reihenfolge (pro Disc)
        self._order_confidence = "ungeprueft"   # Konsens-Check: bestaetigt/unsicher/ungeprueft
        self._order_vote_summary = {}
        self._order_uncertain  = []             # strittige Positionen (Ampel)
        self._last_methods     = None           # nie Feedback der vorigen Disc
        self._menu_episode_count = 0            # Folgenzahl laut Disc-Menü
        # TheDiscDb-Ergebnis der VORIGEN Disc verwerfen (neue Generation)
        self._discdb_order = None
        self._discdb_map   = {}
        self._discdb_gen   = getattr(self, "_discdb_gen", 0) + 1
        # Der Worker der alten Generation darf diesen Slot nicht länger für
        # die neue Disc blockieren; sein Callback prüft die Generation.
        self._discdb_running = False
        self._bdpl_order   = None
        self._bdpl_running = False
        self._bdpl_gen     = getattr(self, "_bdpl_gen", 0) + 1
        self._player_sim_order = None
        # Disc-Stimmen-Cache der vorigen Disc verwerfen
        self._disc_votes_cache = None
        # Persistente Praeferenz ueber mehrere Discs DERSELBEN Serie hinweg – nur EINMAL
        # initialisieren, NICHT bei jedem Scan zuruecksetzen (sonst ginge die Wahl beim
        # Disc-Wechsel verloren).
        if not hasattr(self, "_dvd_order_pref"):
            self._dvd_order_pref      = False   # vom Nutzer gewaehlte DVD-Order
            self._dvd_order_series_id = None    # TMDB-Serie, fuer die die Praeferenz gilt
        self._last_count_summary = None
        try:
            # Poster entfernen OHNE customtkinter-UserWarning: configure(image="")
            # warnt („not CTkImage"), configure(image=None) laesst das alte Bild
            # auf dem inneren tk-Label stehen. Deshalb: CTk-Referenz auf None
            # setzen und das innere tk-Label direkt leeren.
            self._cover_label._image = None
            self._cover_label._label.configure(image="")
            self._cover_label.configure(text="")
            self._cover_label._ctk_image = None
        except Exception:
            pass
        for lbl in (getattr(self, "_lbl_tmdb_status", None),
                    getattr(self, "_lbl_preview", None)):
            if lbl is not None:
                try:
                    lbl.configure(text="")
                except Exception:
                    pass

    def _start_scan(self):
        if self._ripping:
            messagebox.showwarning("Rippen läuft", "Bitte warten bis der aktuelle Rip abgeschlossen ist.")
            return False
        if self._scan_thread and self._scan_thread.is_alive():
            return False

        # Die explizite Ordnerquelle wird vor jedem Zustandswechsel frisch
        # gebunden. Ungueltig darf sie niemals in den physischen disc:0-Pfad
        # fallen.
        try:
            drive_val = str(self._drive_var.get() or "")
        except Exception:
            return False
        source_seed = _build_scan_source_seed(drive_val, 0)
        if source_seed is None:
            messagebox.showerror(
                "Quelle", "Die gewählte Quelle ist nicht mehr eindeutig lesbar. "
                "Bitte die Quelle erneut auswählen.")
            return False
        drive_val = source_seed.drive_value
        self._drive_var.set(drive_val)
        folder_path = (source_seed.canonical
                       if source_seed.kind == "folder" else "")

        # Auswahl merken – im Auto-Disc-Wechsel NICHT zurücksetzen (Einstellungen übernehmen)
        if not self._auto_continue:
            self._saved_audio_labels = None
            self._saved_sub_labels   = None
            self._saved_audio_langs  = None
            self._saved_sub_langs    = None
            self._reset_scan_state()   # alte ISO-/Disc-Daten verwerfen -> echter Neuscan
        else:
            # Auch der automatische Disc-Wechsel braucht zwingend eine neue
            # Quellgeneration; nur die gewählten Spurpräferenzen bleiben.
            RipperApp._invalidate_bound_source(self)

        scan_binding = _ScanSourceBinding(
            source_seed.kind, source_seed.canonical, source_seed.token,
            int(getattr(self, "_disc_gen", 0) or 0))
        # Während ein neuer Scan läuft, darf auch im Auto-Discwechsel kein Job
        # mehr die zuvor akzeptierte Quelle wiederverwenden.
        self._accepted_scan_binding = None
        self._order_source_scan_proof = None
        scan_activity = RipperApp._begin_source_activity(
            self,
            scan_binding.drive_value, scan_binding.generation,
            "Quelle wird vorbereitet",
            "Sicherheitsprüfung und Analyse werden gestartet.")

        self._lbl_disc_status.configure(text="Scanne...", text_color=C_ORANGE)
        self._set_source_info(
            "info", "Disc wird analysiert",
            "Titel, Spuren und Reihenfolge-Belege werden eingelesen. "
            "Du kannst den Scan jederzeit mit „Stopp“ abbrechen.")
        self._btn_scan.configure(state="disabled")
        try:
            self._drive_menu.configure(state="disabled")
        except Exception:
            pass
        try:
            self._btn_drive_scan.configure(state="disabled")
        except Exception:
            pass
        self._btn_stop.configure(state="normal")     # Scan ist jetzt abbrechbar
        self._scan_cancelled = False
        self._scan_proc = None
        self._anchor_first_mkv = None   # Anker gilt immer nur je Disc
        self._disc_ripped_files = []    # Vorschau-Kette: Dateien je Disc
        self._last_methods = None        # auch beim Auto-Disc-Wechsel trennen
        self._log("Starte Disc-Scan...", "Blue")
        self._draw_disc(spinning=True)
        self.after(50, self._spin_disc)

        # Laufwerk ermitteln
        disc_idx  = 0
        iso_path  = ""
        if drive_val.startswith("iso:"):
            iso_path = drive_val[4:]
        elif drive_val.startswith("disc:"):
            disc_idx = int(drive_val.split(":")[1])

        self._disc_index = disc_idx

        # Mindest-Titellänge (Sek.) gegen „Fake-Playlist"-Schutz: überspringt die
        # tausenden kurzen Müll-Playlists -> deutlich schnellerer Scan.
        try:
            minlen = int(self._cfg.get("MinLength", "0") or 0)
        except (ValueError, TypeError):
            minlen = 0
        # Der Rip MUSS dieselbe --minlength nutzen wie dieser Scan, sonst nummeriert
        # MakeMKV die Titel beim Rippen anders -> falscher Titel. Engine merkt sie sich.
        try:
            self._engine.minlength = minlen
        except Exception:
            pass

        # Scan-Timeout (Sek.) PRO Quelle. Grosse/geschuetzte Blu-rays (BD+ via Java)
        # brauchen oft deutlich laenger als 90 s zum Analysieren – sonst bricht der Scan
        # ab und meldet faelschlich "Keine Titel". Default 600 s, ueber ScanTimeout in
        # den Einstellungen erhoehbar (z.B. fuer 4K-UHD).
        try:
            scan_to = int(self._cfg.get("ScanTimeout", "600") or 600)
        except (ValueError, TypeError):
            scan_to = 600
        try:
            scan_mode = str(self._mode.get() or "")
        except Exception:
            scan_mode = ""
        segment_order_enabled = str(
            self._cfg.get("SegmentOrder", "1")) == "1"

        _reg = lambda p: setattr(self, "_scan_proc", p)
        _cancelled = lambda: self._scan_cancelled

        def _queue_scan_error(error):
            try:
                if isinstance(error, (I18N.RawText, I18N.LocalizedText)):
                    message = error
                else:
                    message = str(error or "Unbekannter Scan-Fehler")
            except Exception:
                message = "Unbekannter Scan-Fehler"
            def _deliver(e=message, c=scan_activity):
                try:
                    handler = getattr(self, "_on_scan_error", None)
                    if not callable(handler):
                        return
                    if _callable_accepts_keyword(
                            handler, "source_activity"):
                        handler(e, source_activity=c)
                    else:
                        # Headless compatibility doubles may expose only the
                        # legacy one-argument observer.
                        handler(e)
                except Exception:
                    pass
            try:
                self.after(0, _deliver)
            except Exception:
                pass

        def _queue_scan_cancelled():
            def _deliver(c=scan_activity):
                try:
                    handler = getattr(self, "_on_scan_cancelled", None)
                    if not callable(handler):
                        return
                    if _callable_accepts_keyword(
                            handler, "source_activity"):
                        handler(source_activity=c)
                    else:
                        handler()
                except Exception:
                    pass
            try:
                self.after(0, _deliver)
            except Exception:
                pass

        # Live-Fortschritt: zaehlt waehrend des Scans gefundene/uebersprungene Titel und
        # aktualisiert die Statuszeile GEDROSSELT (~2-3x/s), damit die tausenden
        # Ausgabezeilen mancher Schutz-Discs die Oberflaeche NICHT fluten (kein Einfrieren).
        import time as _t
        _scan_prog = {
            "titles": 0, "skipped": 0, "last": 0.0,
            "started": _t.monotonic(),
        }
        def _on_scan_line(ln):
            try:
                if ("wurde als Titel" in ln) or ("added as title" in ln):
                    _scan_prog["titles"] += 1
                elif ("übersprungen" in ln) or ("uebersprungen" in ln) or ("skipped" in ln):
                    _scan_prog["skipped"] += 1
                now = _t.monotonic()
                if now - _scan_prog["last"] >= 0.4:
                    _scan_prog["last"] = now
                    tt = _scan_prog["titles"]; ss = _scan_prog["skipped"]
                    elapsed = max(
                        0, int(_t.monotonic() - _scan_prog["started"]))
                    RipperApp._post_source_activity(
                        self,
                        scan_activity,
                        "Titel und Spuren werden analysiert",
                        detail=(
                            f"MakeMKV arbeitet · {tt} Titel gefunden · "
                            f"{ss} übersprungen · {format_secs(elapsed)}"),
                        progress=None, state="running")
            except Exception:
                pass

        def _scan():
            iso_lease = None
            try:
                worker_binding = scan_binding
                if folder_path:
                    RipperApp._post_source_activity(
                        self,
                        scan_activity, "Ordnerquelle wird sicher geprüft",
                        detail=("Sicherheitsprüfung vor der Titelanalyse · "
                                "Schritt 1 von 2"))
                    start_token = bdmv_source_fingerprint(
                        folder_path, is_cancelled=_cancelled) or ""
                    if self._scan_cancelled:
                        _queue_scan_cancelled()
                        return
                    if not start_token:
                        _queue_scan_error(
                            "Die Ordnerquelle konnte nicht vollständig "
                            "und eindeutig gebunden werden.")
                        return
                    worker_binding = _ScanSourceBinding(
                        "folder", folder_path, start_token,
                        scan_binding.generation)
                elif iso_path:
                    RipperApp._post_source_activity(
                        self,
                        scan_activity, "ISO wird vollständig geprüft",
                        detail=("Einmalige Vollprüfung; anschließend bleibt "
                                "die ISO während der Analyse schreibgeschützt."))
                    observer = RipperApp._iso_hash_progress_callback(
                        self,
                        scan_activity, "ISO wird vollständig geprüft")
                    iso_lease, lease_status = acquire_iso_source_lease_status(
                        iso_path, is_cancelled=_cancelled,
                        on_progress=observer,
                        phase="scan_lease")
                    start_token = (
                        str(getattr(iso_lease, "token", "") or "")
                        if iso_lease is not None else "")
                    if iso_lease is not None and not start_token:
                        close_iso_source_lease(iso_lease)
                        iso_lease = None
                    if (not start_token
                            and _iso_lease_fallback_allowed(lease_status)
                            and not self._scan_cancelled):
                        # Nicht-Windows oder ein Dateisystem ohne Lease-
                        # Semantik: bewährter Vorher/Nachher-Vollhash.
                        RipperApp._post_source_activity(
                            self,
                            scan_activity,
                            "ISO wird im Kompatibilitätsmodus geprüft",
                            detail=("Die sichere Windows-Lesesperre ist nicht "
                                    "verfügbar; vollständige Doppelprüfung."))
                        start_token = iso_source_fingerprint(
                            iso_path, is_cancelled=_cancelled,
                            on_progress=observer,
                            phase="scan_preflight") or ""
                    if self._scan_cancelled:
                        _queue_scan_cancelled()
                        return
                    if (not start_token
                            and not _iso_lease_fallback_allowed(
                                lease_status)):
                        _queue_scan_error(
                            "Die ISO-Datei ist durch ein anderes Programm "
                            "schreibend oder exklusiv geöffnet und kann nicht "
                            "sicher geschützt werden. Bitte dieses Programm "
                            "schließen und erneut scannen.")
                        return
                    if not start_token:
                        _queue_scan_error(
                            "Die ISO-Datei konnte nicht vollständig "
                            "und eindeutig gebunden werden.")
                        return
                    worker_binding = _ScanSourceBinding(
                        "iso", str(Path(iso_path).resolve(strict=True)),
                        start_token, scan_binding.generation)

                # ISO: direkt scannen – großzügiges Timeout (10 Min), da komplexe
                # Blu-rays mit vielen Segmenten mehrere Minuten zum Analysieren brauchen.
                if iso_path or folder_path:
                    RipperApp._post_source_activity(
                        self,
                        scan_activity,
                        "Titel und Spuren werden analysiert",
                        detail="MakeMKV liest Playlists, Kapitel und Spuren.",
                        progress=None, state="running")
                    self.after(0, lambda: self._log(
                        "Blu-ray-Quelle wird analysiert – das kann bei großen Discs "
                        "mehrere Minuten dauern, bitte warten… (mit Stopp abbrechbar)", "DarkCyan"))
                    if minlen > 0:
                        self.after(0, lambda: self._log(
                            f"(Überspringe Titel < {minlen}s gegen Fake-Playlists)", "Gray"))
                    ok, raw = scan_disc(self._makemkv, 0, iso_path=iso_path,
                                        folder_path=folder_path, timeout=scan_to,
                                        minlength=minlen, on_line=_on_scan_line,
                                        on_proc=_reg, is_cancelled=_cancelled)
                    if (not ok and iso_path and iso_lease is not None
                            and not self._scan_cancelled):
                        # A third-party filesystem/filter may require broader
                        # sharing for MakeMKV. Release the lease and retry once
                        # with the proven legacy before/after hash sandwich.
                        close_iso_source_lease(iso_lease)
                        iso_lease = None
                        _scan_prog["titles"] = 0
                        _scan_prog["skipped"] = 0
                        RipperApp._post_source_activity(
                            self,
                            scan_activity,
                            "MakeMKV-Scan im Kompatibilitätsmodus",
                            detail=("Die ISO wird weiterhin vollständig vor "
                                    "und nach der Analyse geprüft."),
                            progress=None, state="running")
                        ok, raw = scan_disc(
                            self._makemkv, 0, iso_path=iso_path,
                            timeout=scan_to, minlength=minlen,
                            on_line=_on_scan_line, on_proc=_reg,
                            is_cancelled=_cancelled)
                    if self._scan_cancelled:
                        _queue_scan_cancelled(); return
                    if not ok:
                        _queue_scan_error(
                            I18N.reviewed_text_or_raw(raw)); return
                    t, d, n = parse_scan_output(raw)
                    source_content_hash = ""
                    sealed_order_evidence = None
                    if folder_path:
                        RipperApp._post_source_activity(
                            self,
                            scan_activity, "Ordnerquelle wird bestätigt",
                            detail=("Sicherheitsprüfung nach der Titelanalyse · "
                                    "Schritt 2 von 2"),
                            progress=None, state="running")
                        # ContentHash ausschliesslich im Scan-Worker und vor
                        # dem abschliessenden Vollbaum-Fingerprint berechnen.
                        try:
                            from ..core.disc_hash import (
                                content_hash_from_disc)
                            source_content_hash = str(
                                content_hash_from_disc(folder_path)
                                or "").strip().upper()
                        except Exception:
                            source_content_hash = ""
                        source_read = read_bdmv_order_source(
                            folder_path,
                            select_episode_candidates(t, scan_mode),
                            segment_order=segment_order_enabled)
                        state_before = bdmv_source_state(
                            folder_path, is_cancelled=_cancelled) or ""
                        finish_token = (
                            bdmv_source_fingerprint(
                                folder_path,
                                is_cancelled=_cancelled) or "")
                        if self._scan_cancelled:
                            _queue_scan_cancelled()
                            return
                        if (not finish_token
                                or finish_token != worker_binding.token):
                            _queue_scan_error(
                                "Die Ordnerquelle hat sich während des "
                                "Scans geändert; das Ergebnis wurde verworfen.")
                            return
                        state_after = bdmv_source_state(
                            folder_path, is_cancelled=_cancelled) or ""
                        if self._scan_cancelled:
                            _queue_scan_cancelled()
                            return
                        if (not state_before or not state_after
                                or state_before != state_after):
                            _queue_scan_error(
                                "Die Ordnerquelle konnte nach dem Scan "
                                "nicht stabil versiegelt werden.")
                            return
                        source_state = state_after
                        sealed_order_evidence = _make_sealed_order_evidence(
                            "BD", folder_path, finish_token, source_state,
                            worker_binding.generation, source_read)
                    elif iso_path:
                        if iso_lease is not None:
                            RipperApp._post_source_activity(
                                self,
                                scan_activity,
                                "ISO-Schutz wird bestätigt",
                                detail=("Während der gesamten MakeMKV-Analyse "
                                        "waren Schreiben und Ersetzen gesperrt."),
                                progress=None, state="running")
                            finish_token = (
                                worker_binding.token
                                if iso_source_lease_matches(
                                    iso_lease, iso_path,
                                    worker_binding.token,
                                    is_cancelled=_cancelled)
                                else "")
                            close_iso_source_lease(iso_lease)
                            iso_lease = None
                        else:
                            RipperApp._post_source_activity(
                                self,
                                scan_activity,
                                "ISO wird unverändert bestätigt",
                                detail=("Sicherheitsprüfung nach der "
                                        "Titelanalyse · Schritt 2 von 2"),
                                progress=None, state="running")
                            finish_token = iso_source_fingerprint(
                                iso_path, is_cancelled=_cancelled,
                                on_progress=(
                                    RipperApp._iso_hash_progress_callback(
                                        self,
                                        scan_activity,
                                        "ISO wird unverändert bestätigt")),
                                phase="scan_final") or ""
                        if self._scan_cancelled:
                            _queue_scan_cancelled()
                            return
                        if (not finish_token
                                or finish_token != worker_binding.token):
                            _queue_scan_error(
                                "Die ISO-Datei hat sich während des Scans "
                                "geändert; das Ergebnis wurde verworfen.")
                            return
                        source_state = ""
                    else:
                        source_state = ""
                    self.after(
                        0, lambda b=worker_binding, h=source_content_hash,
                        s=source_state, evidence=sealed_order_evidence:
                        self._on_scan_done(
                            t, d, n, b, source_content_hash=h,
                            source_state=s,
                            sealed_order_evidence=evidence,
                            source_activity=scan_activity))
                    return

                # Physische ODER virtuelle Disc (gemountete ISO erscheint als Laufwerk):
                # zuerst das gewaehlte Laufwerk, dann AUTOMATISCH die anderen
                # (disc:0..9) - die Disc/das virtuelle Laufwerk liegt oft nicht auf disc:0.
                pre_scan_drives = []
                try:
                    RipperApp._post_source_activity(
                        self,
                        scan_activity, "Eingelegte Disc wird geprüft",
                        detail="Laufwerke und Disc-Struktur werden erkannt.",
                        progress=None, state="running")
                    listed, drive_raw = list_drives(self._makemkv)
                    if listed:
                        _unused_titles, pre_scan_drives, _unused_name = (
                            parse_scan_output(drive_raw))
                except Exception:
                    pre_scan_drives = []
                order = [disc_idx] + [i for i in range(10) if i != disc_idx]
                titles, drives, disc_name, found = {}, [], "", disc_idx
                last_err = None
                timed_out = False
                pre_disc_proofs = {}
                for idx in order:
                    if self._scan_cancelled:
                        _queue_scan_cancelled(); return
                    try:
                        before_drive = next(
                            (drive for drive in pre_scan_drives
                             if int(getattr(drive, "index", -1)) == idx),
                            None)
                        before_letter = str(getattr(
                            before_drive, "drive_letter", "") or "").rstrip(":")
                        before_bdmv_root = normalize_bdmv_root(
                            f"{before_letter}:\\" if before_letter else "")
                        before_dvd_root = (
                            normalize_dvd_root(
                                f"{before_letter}:\\")
                            if before_letter and not before_bdmv_root
                            else None)
                    except Exception:
                        before_bdmv_root = None
                        before_dvd_root = None
                    before_kind = (
                        "BD" if before_bdmv_root
                        else "DVD" if before_dvd_root else "")
                    before_root = before_bdmv_root or before_dvd_root
                    if before_root and before_kind:
                        RipperApp._post_source_activity(
                            self,
                            scan_activity, "Disc-Struktur wird gebunden",
                            detail=("Sicherheitsprüfung vor der Titelanalyse "
                                    f"für Laufwerk {idx}."),
                            progress=None, state="running")
                        before_token = (
                            bdmv_source_fingerprint(
                                before_root, is_cancelled=_cancelled)
                            if before_kind == "BD"
                            else dvd_source_fingerprint(
                                before_root, is_cancelled=_cancelled)) or ""
                        if self._scan_cancelled:
                            _queue_scan_cancelled()
                            return
                        if not before_token:
                            _queue_scan_error(
                                "Die Blu-ray konnte vor dem Scan nicht "
                                "eindeutig gebunden werden.")
                            return
                        pre_disc_proofs[idx] = (
                            before_kind, before_root, before_token)
                    # Gewaehltes Laufwerk: volles Timeout. Andere Indizes (oft LEERE
                    # Laufwerke, z.B. ein DVD-Brenner ohne Disc) nur kurz antesten, damit
                    # der Scan sich daran NICHT minutenlang aufhaengt.
                    idx_to = scan_to if idx == disc_idx else min(scan_to, 30)
                    RipperApp._post_source_activity(
                        self,
                        scan_activity,
                        "Titel und Spuren werden analysiert",
                        detail=(f"MakeMKV prüft Laufwerk {idx} · "
                                "Playlists, Kapitel und Spuren"),
                        progress=None, state="running")
                    ok, raw = scan_disc(self._makemkv, idx, "", timeout=idx_to,
                                        minlength=minlen, on_line=_on_scan_line,
                                        on_proc=_reg, is_cancelled=_cancelled)
                    if "# TIMEOUT" in raw:
                        timed_out = True
                    if not ok:
                        last_err = raw
                        continue
                    t, d, n = parse_scan_output(raw)
                    if d and not drives:
                        drives = d            # Laufwerksliste merken
                    if t:                     # Titel gefunden -> dieses Laufwerk nehmen
                        titles, disc_name, found = t, n, idx
                        break
                if self._scan_cancelled:
                    _queue_scan_cancelled(); return
                if not titles and timed_out:
                    self.after(0, lambda to=scan_to: self._log(
                        f"[Scan] Zeitlimit ({to}s) erreicht – die Disc wurde nicht fertig "
                        f"analysiert. Tipp: 'Scan-Timeout' in den Einstellungen erhöhen oder "
                        f"die Mindest-Titellänge höher setzen (und MakeMKV schließen).",
                        "OrangeRed"))
                if not titles and last_err and not drives:
                    _queue_scan_error(
                        I18N.reviewed_text_or_raw(last_err)); return
                order_source_proof = None
                source_content_hash = ""
                source_state = ""
                sealed_order_evidence = None
                if titles:
                    try:
                        found_drive = next(
                            (drive for drive in drives
                             if int(getattr(drive, "index", -1)) == found),
                            None)
                        if found_drive is None:
                            found_drive = next(
                                (drive for drive in pre_scan_drives
                                 if int(getattr(drive, "index", -1)) == found),
                                None)
                        letter = str(getattr(
                            found_drive, "drive_letter", "") or "").rstrip(":")
                        order_bdmv_root = normalize_bdmv_root(
                            f"{letter}:\\" if letter else "")
                        order_dvd_root = (
                            normalize_dvd_root(f"{letter}:\\")
                            if letter and not order_bdmv_root else None)
                    except Exception:
                        order_bdmv_root = None
                        order_dvd_root = None
                    order_kind = (
                        "BD" if order_bdmv_root
                        else "DVD" if order_dvd_root else "")
                    order_root = order_bdmv_root or order_dvd_root
                    before_proof = pre_disc_proofs.get(found)
                    if order_root and order_kind:
                        RipperApp._post_source_activity(
                            self,
                            scan_activity,
                            "Reihenfolge-Belege werden gelesen",
                            detail=("Menü-, Playlist-, Kapitel- und "
                                    "Segmentinformationen werden geprüft."),
                            progress=None, state="running")
                        episode_candidates = select_episode_candidates(
                            titles, scan_mode)
                        source_read = (
                            read_bdmv_order_source(
                                order_root, episode_candidates,
                                segment_order=segment_order_enabled)
                            if order_kind == "BD"
                            else read_dvd_order_source(
                                order_root, episode_candidates))
                        if order_kind == "BD":
                            try:
                                from ..core.disc_hash import (
                                    content_hash_from_disc)
                                source_content_hash = str(
                                    content_hash_from_disc(order_root)
                                    or "").strip().upper()
                            except Exception:
                                source_content_hash = ""
                            state_before = bdmv_source_state(
                                order_root,
                                is_cancelled=_cancelled) or ""
                            order_token = bdmv_source_fingerprint(
                                order_root, is_cancelled=_cancelled) or ""
                            state_after = bdmv_source_state(
                                order_root,
                                is_cancelled=_cancelled) or ""
                        else:
                            state_before = dvd_source_state(
                                order_root,
                                is_cancelled=_cancelled) or ""
                            order_token = dvd_source_fingerprint(
                                order_root, is_cancelled=_cancelled) or ""
                            state_after = dvd_source_state(
                                order_root,
                                is_cancelled=_cancelled) or ""
                        if self._scan_cancelled:
                            _queue_scan_cancelled()
                            return
                        if (before_proof is None
                                or before_proof[0] != order_kind
                                or before_proof[1] != order_root
                                or before_proof[2] != order_token):
                            _queue_scan_error(
                                "Die Blu-ray hat sich während des Scans "
                                "geändert; das Ergebnis wurde verworfen.")
                            return
                        if order_token:
                            if (not state_before or not state_after
                                    or state_before != state_after):
                                _queue_scan_error(
                                    "Die Disc konnte nach dem Scan nicht "
                                    "stabil versiegelt werden.")
                                return
                            source_state = state_after
                            order_source_proof = (
                                order_kind, order_root, order_token)
                            sealed_order_evidence = (
                                _make_sealed_order_evidence(
                                    order_kind, order_root, order_token,
                                    source_state, scan_binding.generation,
                                    source_read))
                        else:
                            self.after(0, lambda: self._log(
                                "[Quelle] Disc-Struktur konnte nicht sicher "
                                "gebunden werden; gespeicherte Reihenfolgen "
                                "bleiben für diesen Scan deaktiviert.",
                                "DarkOrange"))
                    elif before_proof is not None:
                        _queue_scan_error(
                            "Die Blu-ray ist während des Scans nicht mehr "
                            "eindeutig erreichbar; Ergebnis verworfen.")
                        return
                completion_binding = _ScanSourceBinding(
                    "disc", str(found), f"disc1:{found}", scan_binding.generation)

                def _complete_disc_scan(t=titles, d=drives, n=disc_name,
                                        ix=found, start=scan_binding,
                                        bound=completion_binding,
                                        source_proof=order_source_proof,
                                        content_hash=source_content_hash,
                                        state=source_state,
                                        evidence=sealed_order_evidence):
                    completion_activity = scan_activity
                    try:
                        # Nur die unveränderte Startauswahl darf der automatische
                        # Laufwerks-Fallback auf den tatsächlich gefundenen Index
                        # umstellen. Eine Nutzeränderung wird nie überschrieben.
                        if str(self._drive_var.get() or "") == start.drive_value:
                            self._drive_var.set(bound.drive_value)
                            self._disc_index = ix
                            if bound.drive_value != start.drive_value:
                                completion_activity = (
                                    RipperApp._begin_source_activity(
                                        self,
                                        bound.drive_value, bound.generation,
                                        "Disc-Analyse wird abgeschlossen",
                                        "Das erkannte Laufwerk wird sicher übernommen."))
                    except Exception:
                        pass
                    self._on_scan_done(
                        t, d, n, bound,
                        order_source_proof=source_proof,
                        source_content_hash=content_hash,
                        source_state=state,
                        sealed_order_evidence=evidence,
                        source_activity=completion_activity)

                self.after(0, _complete_disc_scan)
            except Exception as ex:
                _queue_scan_error(I18N.raw_text(ex))
            finally:
                close_iso_source_lease(iso_lease)

        self._scan_thread = threading.Thread(target=_scan, daemon=True)
        self._scan_thread.start()
        return True

    def _finish_watch_scan(self, success: bool, error: str = ""):
        """Schliesst genau den persistent gequeueten Watch-Scan ab. Wirft nie."""
        try:
            src = getattr(self, "_watch_active_source", None)
            if not isinstance(src, dict):
                self._watch_pending_result = None
                return
            from ..core import watchfolder as WF
            target = "completed" if success else "failed"
            state, saved = WF.transition_persistent(
                src, target, error=str(error or "")[:2000])
            self._watch_state = state
            if saved:
                self._watch_active_source = None
                self._watch_pending_result = None
            else:
                # Referenz erst nach bestaetigtem Read-back freigeben. Der
                # naechste Watch-Tick wiederholt exakt diesen Abschluss.
                self._watch_pending_result = (bool(success), str(error or ""))
                self._log("[Watch] Abschlusszustand konnte nicht sicher "
                          "gespeichert werden; wird erneut versucht.", "Red")
        except Exception:
            try:
                if isinstance(getattr(self, "_watch_active_source", None), dict):
                    safe_success = True if success is True else False
                    safe_error = error if isinstance(error, str) else ""
                    self._watch_pending_result = (safe_success, safe_error)
            except Exception:
                pass

    def _on_scan_done(self, titles: dict, drives: list, disc_name: str,
                      scan_binding=None, *, order_source_proof=None,
                      source_content_hash="", source_state="",
                      sealed_order_evidence=None, source_activity=None):
        if (source_activity is not None
                and not _source_activity_context_matches(
                    self, source_activity)):
            RipperApp._retire_source_activity(
                self, source_activity, "Scan-Ergebnis verworfen",
                "Die ausgewählte Quelle hat sich während der Analyse geändert.",
                state="warning")
            return False
        self._btn_scan.configure(state="normal")
        try:
            self._drive_menu.configure(state="normal")
        except Exception:
            pass
        try:
            self._btn_drive_scan.configure(state="normal")
        except Exception:
            pass
        if not self._ripping:
            self._btn_stop.configure(state="disabled")   # Scan fertig -> Stopp aus
        self._scan_proc = None
        self._draw_disc(spinning=False)
        current_generation = int(getattr(self, "_disc_gen", 0) or 0)
        try:
            current_drive = str(self._drive_var.get() or "")
        except Exception:
            current_drive = ""
        if not _scan_source_binding_matches(
                scan_binding, current_drive, current_generation):
            RipperApp._finish_source_activity(
                self,
                source_activity, "Scan-Ergebnis verworfen",
                "Die ausgewählte Quelle hat sich während der Analyse geändert.",
                state="error")
            self._titles = {}
            self._title_order = []
            self._order_locked = False
            self._disc_root = ""
            self._disc_dvd_root = ""
            self._disc_source_fingerprint = ""
            self._disc_source_state = ""
            self._disc_source_state_check = None
            self._disc_letter = ""
            self._disc_type = ""
            self._disc_content_hash = ""
            self._disc_is_virtual = False
            self._accepted_scan_binding = None
            self._order_source_scan_proof = None
            self._expected_order_source_fingerprint = None
            self._disc_votes_cache = None
            self._finish_watch_scan(False, "Scan-Quelle wurde während des Scans geändert")
            self._log("[Scan] Quelle oder Scan-Generation hat sich geändert; "
                      "Ergebnis wird vollständig verworfen.", "Red")
            try:
                self._lbl_disc_status.configure(
                    text="Scan-Ergebnis verworfen – Quelle geändert",
                    text_color=ultra_theme.C_DANGER_INK)
            except Exception:
                pass
            return False

        cur_drive = scan_binding.drive_value
        folder_root = (scan_binding.canonical
                       if scan_binding.kind == "folder" else "")
        folder_fingerprint = (scan_binding.token
                              if scan_binding.kind == "folder" else "")
        if scan_binding.kind == "disc":
            self._disc_index = int(scan_binding.canonical)
        self._titles = titles
        self._accepted_scan_binding = scan_binding if titles else None
        self._finish_watch_scan(bool(titles),
                                "Keine lesbaren Titel gefunden" if not titles else "")

        # Laufwerke aktualisieren
        drive_vals = [f"disc:{d.index}" for d in drives if d.is_present]
        drive_vals += [f"disc:{d.index}" for d in drives if not d.is_present]
        if not drive_vals:
            drive_vals = ["disc:0"]
        # Explizite Datei-/Ordnerquelle im Menü behalten.
        if cur_drive.startswith(("iso:", "folder:")) and cur_drive not in drive_vals:
            drive_vals = drive_vals + [cur_drive]
        self._drive_menu.configure(values=drive_vals)

        # Laufwerksbuchstaben + Disc-Typ der aktuellen Disc merken (Auswerfen / VLC)
        self._disc_letter = ""
        self._disc_type   = ""
        self._disc_root   = ""
        self._disc_dvd_root = ""
        self._disc_source_fingerprint = ""
        self._disc_source_state = ""
        self._disc_source_state_check = None
        self._order_source_scan_proof = None
        self._disc_votes_cache = None
        content_hash = str(source_content_hash or "").strip().upper()
        self._disc_content_hash = (
            content_hash if re.fullmatch(r"[0-9A-F]{32}", content_hash)
            else "")
        state_token = str(source_state or "").strip()
        self._disc_source_state = (
            state_token if re.fullmatch(
                r"(?:bdmv|dvd)-state1:[0-9a-f]{64}", state_token)
            else "")
        self._disc_source_state_check = None
        self._disc_is_virtual = False
        _src_is_iso = cur_drive.startswith("iso:")
        _src_is_folder = cur_drive.startswith("folder:")
        if _src_is_folder:
            self._disc_root = folder_root
            self._disc_source_fingerprint = folder_fingerprint
            if not self._disc_source_state:
                self._accepted_scan_binding = None
            self._order_source_scan_proof = (
                folder_fingerprint, folder_root,
                scan_binding.generation, "folder",
                scan_binding.canonical)
            self._disc_type = "BD"
        elif not _src_is_iso:
            for d in drives:
                if d.index == self._disc_index and d.drive_letter:
                    self._disc_letter = d.drive_letter
                    self._disc_type   = d.disc_type
                    self._disc_is_virtual = getattr(d, "is_virtual", False)
                    break
        else:
            # ISO-Quelle: NIEMALS den Buchstaben eines physischen Laufwerks
            # uebernehmen (Bug: zeigte auf das leere BD-Laufwerk E:, wodurch
            # ALLE Reihenfolge-Stimmen ins Leere liefen). Stattdessen die ISO
            # automatisch in Windows bereitstellen (ASYNCHRON – PowerShell darf
            # die Oberflaeche nicht blockieren); danach laeuft die komplette
            # Reihenfolge-Kette erneut auf der echten Disc-Struktur.
            try:
                if str(self._cfg.get("AutoMountIso", "1")) == "1":
                    self._mount_iso_async(self._drive_var.get()[4:])
            except Exception:
                pass

        if scan_binding.kind == "disc" and self._disc_letter:
            try:
                proof_kind, proof_root, proof_token = order_source_proof
                current_root = (
                    normalize_bdmv_root(
                        f"{self._disc_letter.rstrip(':')}:\\")
                    if proof_kind == "BD"
                    else normalize_dvd_root(
                        f"{self._disc_letter.rstrip(':')}:\\")
                    if proof_kind == "DVD" else None)
                expected_prefix = (
                    r"bdmv3:[0-9a-f]{64}"
                    if proof_kind == "BD"
                    else r"dvd1:[0-9a-f]{64}")
                if (current_root
                        and proof_kind in {"BD", "DVD"}
                        and ((normalize_bdmv_root(proof_root)
                              if proof_kind == "BD"
                              else normalize_dvd_root(proof_root))
                             == current_root)
                        and re.fullmatch(
                            expected_prefix, str(proof_token or ""))):
                    self._disc_type = proof_kind
                    self._disc_source_fingerprint = str(proof_token)
                    self._disc_dvd_root = (
                        current_root if proof_kind == "DVD" else "")
                    expected_state_prefix = (
                        "bdmv-state1:" if proof_kind == "BD"
                        else "dvd-state1:")
                    if not self._disc_source_state.startswith(
                            expected_state_prefix):
                        raise ValueError("missing disc state seal")
                    self._order_source_scan_proof = (
                        str(proof_token), current_root,
                        scan_binding.generation, "disc",
                        scan_binding.canonical)
            except Exception:
                self._disc_source_fingerprint = ""
                self._disc_source_state = ""
                self._disc_source_state_check = None
                self._order_source_scan_proof = None

        # Disc-Typ über die ORDNERSTRUKTUR korrigieren: eine gemountete Blu-ray-ISO
        # meldet sich bei Windows als „DVD-ROM" – aber ein BDMV-Ordner = Blu-ray!
        # (Sonst öffnet VLC fälschlich dvd:// statt bluray://.)
        if self._disc_letter:
            try:
                if Path(f"{self._disc_letter}:/BDMV").is_dir():
                    self._disc_type = "BD"
                elif Path(f"{self._disc_letter}:/VIDEO_TS").is_dir():
                    self._disc_type = "DVD"
            except Exception:
                pass

        # Automatische Disc-Stimmen stammen ausschließlich aus dem Paket, das
        # der Scan-Worker zwischen zwei identischen Vollfingerprints gelesen hat.
        current_evidence = None
        try:
            evidence_titles = select_episode_candidates(
                titles, str(self._mode.get() or ""))
            evidence_root = (
                self._disc_root if _src_is_folder
                else normalize_bdmv_root(
                    f"{self._disc_letter.rstrip(':')}:\\")
                if self._disc_type == "BD" and self._disc_letter
                else self._disc_dvd_root
                if self._disc_type == "DVD" else None)
            if _sealed_order_evidence_matches(
                    sealed_order_evidence, self._disc_type, evidence_root,
                    self._disc_source_fingerprint,
                    self._disc_source_state,
                    scan_binding.generation, evidence_titles):
                self._disc_votes_cache = sealed_order_evidence
                current_evidence = sealed_order_evidence
                self._menu_episode_count = int(
                    sealed_order_evidence.read.menu_episode_count or 0)
        except Exception:
            self._disc_votes_cache = None

        # Menü-Typ erkennen und anzeigen (Laufwerk oder expliziter BDMV-Root)
        menu_root = RipperApp._active_bdmv_root(self)
        if menu_root and current_evidence is not None:
            try:
                mtype = current_evidence.read.menu_type
                if mtype == "BD-J":
                    self._log("Disc-Menü: BD-J / Java – Menü-Reihenfolge nicht "
                              "auslesbar (Auto-Reihenfolge + Vorschau nutzen).", "DarkOrange")
                elif mtype == "HDMV":
                    self._log("Disc-Menü: HDMV – Reihenfolge über das VLC-Menue "
                              "auslesbar (Disc-Reihenfolge aus Menue-Navigation).", "DarkCyan")
            except Exception:
                pass

        if not titles:
            RipperApp._finish_source_activity(
                self,
                source_activity, "Keine lesbaren Titel gefunden",
                "Die Quelle wurde geprüft, lieferte aber keine übernehmbaren Titel.",
                state="warning")
            self._lbl_disc_status.configure(
                text="Keine Titel gefunden",
                text_color=ultra_theme.C_DANGER_INK)
            self._log("[FEHLER] Keine Titel auf Disc gefunden.", "Red")
            self._set_source_info(
                "warning", "Keine lesbaren Titel gefunden",
                "Prüfe das gewählte Laufwerk oder öffne eine ISO und starte "
                "den Scan erneut.", action_text="Erneut scannen",
                action=self._start_scan, dismissible=True)
            if self._auto_continue:
                self._auto_continue = False
                self._auto_rip = False
                self._btn_auto.configure(state="normal")
                self._log("[Auto] Keine Disc/Titel erkannt – Auto-Rip gestoppt.", "Red")
                return
            # KEIN blockierender Popup mehr. Stattdessen ein Hinweis in der
            # Statuszeile + Protokoll – der Nutzer waehlt oben das Laufwerk
            # bzw. „◎ ISO oeffnen" und startet den Scan selbst ueber den
            # „🔍 Scannen"-Knopf direkt in der Laufwerks-Zeile.
            if not self._drive_var.get().startswith(("iso:", "folder:")):
                self._lbl_disc_status.configure(
                    text="Keine Disc im Laufwerk – Laufwerk/ISO wählen und „🔍 Scannen“",
                    text_color=C_ORANGE)
                self._log("Keine (lesbare) Disc im Laufwerk gefunden. Oben das "
                          "richtige Laufwerk wählen oder „◎ ISO öffnen“, dann "
                          "„🔍 Scannen“ klicken.", "DarkOrange")
            return

        # MakeMKV liefert bei ``file:``-BDMV-Scans häufig keinen Disc-Namen.
        # Der bereits kanonische, worker-geprüfte Ordnername ist ein stabiler
        # sichtbarer Fallback ohne Dateisystemzugriff im Tk-Thread.
        if not str(disc_name or "").strip() and _src_is_folder:
            disc_name = Path(folder_root).name
        # Disc-Name setzen
        self._disc_name = disc_name
        mode = self._mode.get()

        # Staffel ZUERST erkennen (wird für den fortlaufenden Zähler unten gebraucht)
        # Offizieller Disc-Titel aus der Disc-Library (BDMV\META\DL): meist
        # sauberer als das Volume-Label (echte Schreibweise, Staffel-Angabe).
        meta_title = ""
        try:
            if current_evidence is not None:
                meta_title = str(
                    current_evidence.read.meta_title or "").strip()
            if meta_title:
                self._log(f"[META] Disc-Titel laut Disc-Library: "
                          f"„{meta_title}“.", "Gray")
        except Exception:
            meta_title = ""

        # BD-J-Menue-Kontrolle: manche Serien-Discs verraten ihre Folgenzahl
        # in den Menue-JARs (btn_Episode_01..0N). Nur bei EINDEUTIGEM Treffer
        # als unabhaengige Kontrolle loggen (hilft, Episoden von Extras/Play-All
        # zu trennen). Schweigt bei dynamisch generierten Buttons.
        try:
            if mode in ("Serie", "Anime") and current_evidence is not None:
                mc = int(current_evidence.read.menu_episode_count or 0)
                if mc:
                    self._menu_episode_count = mc
                    self._log(f"[Menü] Disc-Menü nennt {mc} Episode(n) – "
                              f"nützlich zur Trennung von Folgen und Extras.",
                              "Gray")
        except Exception:
            pass

        detected_season = (detect_season_number(disc_name or "")
                           or (detect_season_number(meta_title)
                               if meta_title else None))
        if detected_season and mode in ("Serie", "Anime"):
            self._staffel.set(f"{detected_season:02d}")
            self._log(f"Staffel {detected_season} aus Disc-Name erkannt.", "DarkCyan")
        elif mode in ("Serie", "Anime") and not self._auto_continue:
            self._staffel.set("01")
            self._log("Keine Staffel im Disc-Namen erkannt → Staffel 01.", "DarkCyan")

        # Disc-Nummer + Start-Episode (Volume-Label, sonst META-Titel)
        detected_disc = (detect_disc_number(disc_name or "")
                         or (detect_disc_number(meta_title)
                             if meta_title else None))
        cur_series = strip_disc_markers(meta_title or disc_name or "")
        try:
            ep_per_disc = int(self._cfg.get("EpPerDisc", "6"))
        except (ValueError, TypeError):
            ep_per_disc = 6
        if mode in ("Serie", "Anime") and self._auto_continue:
            # Auto-Rip Disc-Wechsel: IMMER fortlaufend ab letzter Episode + 1.
            # Das ist die verlässlichste Quelle – unabhängig davon, ob die neue Disc
            # eine erkennbare Disc-Nummer hat oder nicht (behebt „Reihenfolge ignoriert").
            try:
                ch_end = int(self._cfg.get("ChainEnd", "0") or 0)
            except (ValueError, TypeError):
                ch_end = 0
            if ch_end > 0:
                self._ep.set(ch_end + 1)
            self._disc_num.set(detected_disc if detected_disc
                               else self._int_var(self._disc_num, 1) + 1)
            self._log(f"Auto-Rip: nächste Disc → fortlaufend ab Episode "
                      f"{self._ep_value()} (vorige Disc endete bei {ch_end}).", "DarkCyan")
        elif detected_disc and mode in ("Serie", "Anime"):
            self._disc_num.set(detected_disc)
            # FORTLAUFEND: lag die vorige Disc derselben Serie/Staffel direkt davor,
            # bei (letzte Episode + 1) weitermachen – unabhängig von Folgen-pro-Disc.
            ch_series = self._cfg.get("ChainSeries", "")
            ch_season = self._cfg.get("ChainSeason", "")
            try:
                ch_disc  = int(self._cfg.get("ChainDisc", "0") or 0)
                ch_start = int(self._cfg.get("ChainStart", "0") or 0)
                ch_end   = int(self._cfg.get("ChainEnd", "0") or 0)
            except (ValueError, TypeError):
                ch_disc = ch_start = ch_end = 0
            same = (bool(cur_series) and bool(ch_series)
                    and cur_series.lower() == ch_series.lower()
                    and self._staffel.get() == ch_season)
            if same and detected_disc == ch_disc + 1 and ch_end > 0:
                new_ep = ch_end + 1
                self._log(f"Disc {detected_disc}: fortlaufend → Start-Episode {new_ep} "
                          f"(vorige Disc endete bei {ch_end}).", "DarkCyan")
            elif same and detected_disc == ch_disc and ch_start > 0:
                new_ep = ch_start   # dieselbe Disc erneut gescannt
                self._log(f"Disc {detected_disc}: erneut gescannt → Start-Episode {new_ep}.", "DarkCyan")
            else:
                new_ep = (detected_disc - 1) * ep_per_disc + 1
                self._log(f"Disc {detected_disc} erkannt → Start-Episode {new_ep} "
                          f"({ep_per_disc} Ep/Disc).", "DarkCyan")
            self._ep.set(new_ep)
        elif mode in ("Serie", "Anime") and not self._auto_continue:
            self._disc_num.set(1)
            self._ep.set(1)
            self._log("Keine Disc-/Part-Nummer erkannt → Disc 1, Start-Episode 1.", "DarkCyan")

        # Name nur setzen wenn Feld leer (hält AniList/TMDB-Titel über Disc-Wechsel).
        # Quelle: offizieller META-Titel (Disc-Library) vor Volume-Label;
        # bei ISO ohne Disc-Label der ISO-Dateiname.
        if not self._txt_name.get().strip():
            src_name = meta_title or disc_name or ""
            drive_val = self._drive_var.get()
            if not src_name.strip() and drive_val.startswith("iso:"):
                src_name = Path(drive_val[4:]).stem   # ISO-Dateiname ohne .iso
            elif not src_name.strip() and drive_val.startswith("folder:"):
                src_name = Path(drive_val[7:]).name
            if src_name.strip():
                clean = strip_disc_markers(src_name)
                # Scene-/Qualitäts-Tags entfernen (für saubere TMDB-Suche bei ISO-Namen)
                clean = re.sub(
                    r'(?i)\b(1080p|720p|2160p|480p|4k|uhd|x264|x265|h ?264|h ?265|hevc|'
                    r'web ?dl|webrip|bluray|brrip|bdrip|dvdrip|hdrip|remux|imax|'
                    r'aac|ac3|dts|hdr10|hdr|repack|proper|multi|german|english)\b', " ", clean)
                # Release-Jahr ziehen und entfernen (nur plausible Jahre <= akt. Jahr +1,
                # damit Titel wie "Blade Runner 2049" nicht zerschnitten werden).
                cur_year = time.localtime().tm_year
                ym = re.search(r'\b(19|20)\d{2}\b', clean)
                year_found = ""
                if ym and 1900 <= int(ym.group(0)) <= cur_year + 1:
                    year_found = ym.group(0)
                    clean = re.sub(r'\b' + year_found + r'\b', " ", clean)
                clean = re.sub(r'[\(\[\{]\s*[\)\]\}]', " ", clean)   # leere Klammern
                clean = re.sub(r'\s{2,}', " ", clean).strip(" .-_()[]{}")
                self._txt_name.delete(0, "end")
                self._txt_name.insert(0, clean)
                if year_found and not self._txt_year.get().strip():
                    self._txt_year.delete(0, "end")
                    self._txt_year.insert(0, year_found)

        self._lbl_disc_name.configure(
            text=disc_name or "Unbekannte Disc",
            localize=not bool(disc_name))
        self._lbl_disc_status.configure(
            text=f"{len(titles)} Titel gefunden",
            text_color=ultra_theme.C_SUCCESS_INK)
        RipperApp._finish_source_activity(
            self,
            source_activity, "Quellenprüfung abgeschlossen",
            f"{len(titles)} Titel wurden sicher eingelesen.",
            state="complete")
        self._set_source_info(
            "success", "Quelle erfolgreich eingelesen",
            f"{len(titles)} Titel wurden gefunden. Als Nächstes Auswahl, "
            "Sprachen und Reihenfolge prüfen.",
            action_text="Titel prüfen",
            action=lambda: self._show_view("titles"), dismissible=True)
        self._log(f"Disc: '{disc_name}' – {len(titles)} Titel", "DarkGreen")

        # Titelliste aktualisieren (beruecksichtigt den Schalter "Alle Titel anzeigen")
        self._rebuild_title_list()

        # Ultra: nach erfolgreichem Einlesen zur Titel-Auswahl springen
        try:
            if self._current_view == "source":
                self._show_view("titles")
        except Exception:
            pass

        # Reihenfolge automatisch vom bdpl-Tool holen (Serie/Anime, im Hintergrund).
        # Der Auto-Rip wartet darauf, bevor er startet.
        self._start_bdpl_order_async()

        # TheDiscDb (Community-Mapping) im Hintergrund abfragen (DiscDbEnabled=1)
        self._start_discdb_async()

        # Fortlaufenden Zähler merken: Serie/Staffel/Disc + letzte Episode dieser Disc,
        # damit die NÄCHSTE Disc derselben Serie automatisch korrekt weiterzählt.
        if mode in ("Serie", "Anime") and self._title_order:
            chain_series = strip_disc_markers(disc_name or "") or self._txt_name.get().strip()
            count = len(self._title_order)
            self._cfg["ChainSeries"] = chain_series
            self._cfg["ChainSeason"] = self._staffel.get()
            self._cfg["ChainDisc"]   = str(self._int_var(self._disc_num, 1))
            self._cfg["ChainStart"]  = str(self._ep_value())
            self._cfg["ChainEnd"]    = str(self._ep_value() + count - 1)
            try:
                save_config(self._cfg)
            except Exception:
                pass

        # Metadaten automatisch suchen
        name = self._txt_name.get().strip()
        if name:
            if mode == "Anime":
                if self._anilist_result:
                    # Disc-Wechsel: AniList-Ergebnis wiederverwenden, kein neuer Suche nötig
                    self._log(
                        f"[AniList] Gleicher Anime: {name} (Disc {self._int_var(self._disc_num, 1)})",
                        "DarkGreen")
                    # auch hier Extras anhand AniList-Laufzeit aussortieren
                    self._sort_out_extras_by_metadata()
                    self._sort_out_extras_by_cluster()
                    self._sort_out_extras_by_chapters()
                    self._check_episode_count()
                else:
                    self.after(500, lambda: self._fetch_anilist(auto=True))
            elif self._cfg.get("TmdbApiKey"):
                self.after(500, self._auto_tmdb)
        self._update_preview()

        # Auto-Rip nach Disc-Wechsel fortsetzen: kurz warten bis Episodentitel
        # geladen sind, dann automatisch weiter rippen (Auswahl wurde übernommen).
        if self._auto_continue:
            self._auto_continue = False
            self._log("[Auto] Neue Disc gescannt – Auto-Rip startet gleich…", "DarkCyan")
            self._auto_after_id = self.after(3500, self._resume_auto_rip)

    def _resume_auto_rip(self):
        """Setzt den Auto-Rip nach einem Disc-Wechsel auf der neuen Disc fort."""
        if not self._auto_rip:
            return
        # Erst die bdpl-Reihenfolge abwarten, damit in der RICHTIGEN Reihenfolge
        # gerippt wird (bdpl läuft im Hintergrund, max. ~2 Min mit Timeout).
        if getattr(self, "_bdpl_running", False):
            self._auto_after_id = self.after(600, self._resume_auto_rip)
            return
        # Ebenso die TheDiscDb-Antwort abwarten (staerkste Stimme, HTTP-Timeout
        # begrenzt die Wartezeit) – sonst koennte der Auto-Rip losrennen, bevor
        # das Community-Mapping die Reihenfolge korrigieren kann.
        if getattr(self, "_discdb_running", False):
            self._auto_after_id = self.after(600, self._resume_auto_rip)
            return
        vals = self._cb_title.cget("values")
        if not vals:
            self._auto_rip = False
            self._btn_auto.configure(state="normal")
            self._log("[Auto] Keine Titel auf neuer Disc – gestoppt.", "Red")
            return
        # ersten Titel der neuen Disc wählen, dann automatisch rippen
        self._cb_title.set(vals[0])
        self._on_title_change(vals[0])
        # Fortschritt für die neue Disc neu zählen
        self._auto_total = len(vals)
        self._auto_done  = 0
        self._auto_t0    = time.time()
        self._log(f"[Auto] Starte Auto-Rip der neuen Disc ({self._auto_total} Episoden).", "Blue")
        self._start_rip()

    def _alert_sound(self):
        """Spielt einen kurzen, deutlichen Hinweiston (Windows). Läuft im Thread,
        blockiert nichts und wirft nie. Fällt auf den Tkinter-Systemton zurück."""
        def _beep():
            try:
                import winsound
                for _ in range(2):
                    winsound.Beep(880, 220)
                    winsound.Beep(660, 220)
            except Exception:
                try:
                    self.bell()
                except Exception:
                    pass
        threading.Thread(target=_beep, daemon=True).start()

    def _ask_next_disc(self):
        """Auto-Rip: aktuelle Disc fertig + ausgeworfen -> nächste Disc anfordern.
        Mit 'Weiter' wird die neue Disc gescannt und mit denselben Einstellungen
        automatisch weitergerippt; 'Fertig' beendet den Auto-Lauf."""
        # Voll unbeaufsichtigt (#5): kein Dialog – nächste Disc/ISO automatisch
        # abwarten und mit denselben Einstellungen weiterrippen.
        if str(self._cfg.get("UnattendedMode", "0")) == "1":
            self._auto_continue   = True
            self._auto_rip        = True
            self._unattended_await = True
            self._log("[Auto] Unbeaufsichtigt – warte auf nächste Disc/ISO…", "Blue")
            show_toast("Disc fertig", "Warte auf nächste Disc…")
            return
        self._alert_sound()    # akustisches Signal: bitte nächste Disc einlegen
        win = ctk.CTkToplevel(self)
        win.title("Nächste Disc")
        win.geometry("440x210")
        win.grab_set()
        win.lift()
        win.attributes("-topmost", True)
        ctk.CTkLabel(win, text="Disc fertig und ausgeworfen.",
                     font=ultra.subtitle()).pack(pady=(22, 8))
        ctk.CTkLabel(
            win,
            text="Bitte die nächste Disc einlegen und auf Weiter klicken.\n"
                 "Alle Einstellungen (Spuren, Ausgabe, Serie) werden übernommen.",
            justify="center").pack(pady=4)

        btns = ctk.CTkFrame(win, fg_color="transparent")
        btns.pack(pady=20)

        def _weiter():
            win.destroy()
            self._auto_continue = True      # Auswahl behalten + nach Scan weiter rippen
            self._auto_rip      = True
            self._btn_rip.configure(state="disabled")
            self._btn_auto.configure(state="disabled")
            self._log("[Auto] Nächste Disc – starte Scan…", "Blue")
            self._start_scan()

        def _fertig():
            win.destroy()
            self._auto_rip      = False
            self._auto_continue = False
            self._btn_auto.configure(state="normal")
            self._log("[Auto] Auto-Rip beendet.", "DarkGreen")
            show_toast("Auto-Rip fertig", "Alle Discs gerippt")

        ultra.primary_button(
            btns, "▶ Weiter (nächste Disc)", _weiter, width=200
        ).pack(side="left", padx=6)
        ultra.ghost_button(
            btns, "Fertig", _fertig, width=110
        ).pack(side="left", padx=6)
        win.protocol("WM_DELETE_WINDOW", _fertig)

    def _on_scan_error(self, err: str, *, source_activity=None):
        if (source_activity is not None
                and not _source_activity_context_matches(
                    self, source_activity)):
            RipperApp._retire_source_activity(
                self, source_activity, "Veralteter Scan beendet",
                "Die Anzeige gehört nicht mehr zur ausgewählten Quelle.",
                state="warning")
            return False
        raw_error = isinstance(err, I18N.RawText)
        try:
            error_text = str(err or "Unbekannter Scan-Fehler")
        except Exception:
            error_text = "Unbekannter Scan-Fehler"
            raw_error = False
        short_error = (
            I18N.raw_text(error_text[:240])
            if raw_error else error_text[:240])
        detailed_error = (
            I18N.raw_text(error_text[:360])
            if raw_error else error_text[:360])
        RipperApp._finish_source_activity(
            self,
            source_activity, "Quellenprüfung fehlgeschlagen",
            short_error, state="error")
        self._finish_watch_scan(False, error_text)
        self._btn_scan.configure(state="normal")
        try:
            self._drive_menu.configure(state="normal")
        except Exception:
            pass
        try:
            self._btn_drive_scan.configure(state="normal")
        except Exception:
            pass
        if not self._ripping:
            self._btn_stop.configure(state="disabled")
        self._scan_proc = None
        self._draw_disc(spinning=False)
        self._lbl_disc_status.configure(
            text="Scan-Fehler", text_color=ultra_theme.C_DANGER_INK)
        self._set_source_info(
            "error", "Quelle konnte nicht gelesen werden",
            detailed_error,
            action_text="Erneut versuchen", action=self._start_scan,
            dismissible=True)
        self._log(f"[FEHLER] Scan: {error_text[:200]}", "Red")
        return True

    def _on_scan_cancelled(self, *, source_activity=None):
        """Scan wurde per Stopp abgebrochen – UI sauber zurücksetzen."""
        if (source_activity is not None
                and not _source_activity_context_matches(
                    self, source_activity)):
            RipperApp._retire_source_activity(
                self, source_activity, "Veralteter Scan beendet",
                "Die Anzeige gehört nicht mehr zur ausgewählten Quelle.",
                state="warning")
            return False
        RipperApp._finish_source_activity(
            self,
            source_activity, "Scan abgebrochen",
            "Es wurden keine neuen Disc-Daten übernommen.", state="warning")
        self._finish_watch_scan(False, "Vom Nutzer abgebrochen")
        self._scan_proc = None
        self._scan_cancelled = False
        self._btn_scan.configure(state="normal")
        try:
            self._drive_menu.configure(state="normal")
        except Exception:
            pass
        try:
            self._btn_drive_scan.configure(state="normal")
        except Exception:
            pass
        self._btn_stop.configure(state="disabled")
        self._draw_disc(spinning=False)
        self._lbl_disc_status.configure(text="Scan abgebrochen", text_color=C_ORANGE)
        self._set_source_info(
            "warning", "Scan abgebrochen",
            "Es wurden keine neuen Disc-Daten übernommen.",
            action_text="Neu starten", action=self._start_scan,
            dismissible=True)
        self._log("[STOP] Scan abgebrochen.", "Red")
        return True

    def _rebuild_title_list(self):
        """
        Baut die Titelliste neu auf. Schalter 'Alle Titel anzeigen':
        - AUS (Standard): sortieren + Extras/Play-All filtern + Duplikate entfernen.
        - AN: ALLE Playlists der Disc unveraendert anzeigen (du waehlst selbst).
        """
        if not self._titles:
            return
        mode = self._mode.get()
        sorted_t = sort_titles(self._titles, mode)
        show_all = bool(self._show_all.get()) if hasattr(self, "_show_all") else False
        used_saved    = False
        if not show_all:
            if mode == "Anime":
                sorted_t = filter_anime_episodes(sorted_t)
            elif mode == "Serie":
                sorted_t = filter_series_episodes(sorted_t)
            if mode in ("Serie", "Anime"):
                sorted_t = dedupe_titles(sorted_t)
                # Segment-map/duplicate filtering may only restrict the
                # worker-sealed universe; it cannot create fresh evidence.
                RipperApp._restrict_cached_order_evidence(
                    self, sorted_t)
                # Reihenfolge nach Verlässlichkeit gestaffelt bestimmen:
                # 1) früher gemerkte Reihenfolge dieser Disc hat IMMER Vorrang
                #    (einmal gelöst = für immer richtig).
                sorted_t, used_saved = self._apply_saved_order(sorted_t)
                if not used_saved:
                    # 2) automatisch aus der Disc selbst: Play-All-Playlist →
                    #    HDMV-Menü-Navigation → erste m2ts-Clip-Nummer (Vermutung).
                    #    remember_auto=True nur bei sicherer disc-eigener Quelle.
                    sorted_t, _not_persisted = self._apply_auto_order(
                        sorted_t)
        self._title_order = [t.tid for t in sorted_t]
        self._populate_titles(sorted_t)
        if sorted_t:
            self._select_title(sorted_t[0].tid)
        # Film-Modus: benannten Hauptfilm aus der Menü-Statik holen (Disney/20th)
        self._menu_static_film_check()
        # Folgenzahl aus dem Disc-Menü anwenden (Extras-Trennung, konservativ)
        self._apply_menu_episode_count()
        # Erst die endgültige Kandidatenmenge abstimmen. Sonst könnte ein
        # später als Extra erkannter Titel zuvor in einen Konsens geraten.
        self._order_consensus_check()
        n = len(self._title_order)
        if show_all:
            self._log(f"Alle Titel angezeigt: {n}", "DarkCyan")

    def _apply_menu_episode_count(self):
        """Wendet die Folgenzahl aus dem Disc-Menü an (menu_static: Episoden-
        Grafiken/Buttons): stehen MEHR Episoden-Kandidaten in der Liste, als
        das Menü Folgen nennt, werden die am schlechtesten passenden (größter
        Laufzeit-Abstand zum Median) als Extras aussortiert.

        SEHR konservativ – greift nur, wenn ALLE Wachen bestehen:
        die behaltenen Titel bilden ein enges Laufzeit-Cluster (±20 %) UND
        jeder aussortierte liegt KLAR daneben. Über „Alle Titel anzeigen"
        jederzeit wiederherstellbar. Wirft nie."""
        try:
            mc = int(getattr(self, "_menu_episode_count", 0) or 0)
            if mc < 2 or self._mode.get() not in ("Serie", "Anime"):
                return
            if hasattr(self, "_show_all") and bool(self._show_all.get()):
                return
            order = [t for t in self._title_order if t in self._titles]
            n = len(order)
            if n < mc:
                self._log(f"[Menü] Hinweis: Disc-Menü nennt {mc} Folgen, in "
                          f"der Liste sind nur {n} – evtl. wurde eine Folge zu "
                          f"streng gefiltert („Alle Titel anzeigen“ prüfen).",
                          "DarkOrange")
                return
            if n == mc:
                return                      # Zahl passt -> nichts zu tun
            durs = {t: int(getattr(self._titles[t], "duration_secs", 0) or 0)
                    for t in order}
            med = sorted(durs.values())[len(durs) // 2]
            if med <= 0:
                return
            keep = set(sorted(order, key=lambda t: abs(durs[t] - med))[:mc])
            drop = [t for t in order if t not in keep]
            # Wachen: behaltene eng am Median, aussortierte klar daneben
            if any(abs(durs[t] - med) > 0.2 * med for t in keep):
                return
            if any(abs(durs[t] - med) <= 0.2 * med for t in drop):
                return
            keep_in_order = [t for t in order if t in keep]
            self._extras_order = list(dict.fromkeys(
                [t for t in (self._extras_order or []) if t in self._titles]
                + drop))
            self._title_order = keep_in_order
            self._disc_votes_cache = _restrict_sealed_order_evidence(
                getattr(self, "_disc_votes_cache", None),
                [self._titles[tid] for tid in keep_in_order
                 if tid in self._titles])
            self._bdpl_order = None
            self._bdpl_gen = int(
                getattr(self, "_bdpl_gen", 0) or 0) + 1
            self._populate_titles([self._titles[t] for t in keep_in_order])
            self._select_title(keep_in_order[0])
            self._update_ep_title()
            self._update_preview()
            names = ", ".join(
                f"{int(getattr(self._titles[t], 'mpls_nr', 0)):05d}"
                for t in drop)
            self._log(f"[Menü] Disc-Menü nennt {mc} Folgen – "
                      f"{len(drop)} abweichende(r) Titel als Extra "
                      f"aussortiert: {names}. (Extras-Rip: 📦 bzw. Specials)",
                      "DarkCyan")
        except Exception:
            pass

    def _invalidate_bound_source(self):
        """Atomically revoke every result tied to the accepted source.

        This is intentionally broader than clearing a vote cache: once even
        the cheap state seal differs, no accepted binding, asynchronous vote
        or remembered per-disc result may remain usable.  A fresh scan is
        required.  Never raises.
        """
        try:
            self._disc_gen = int(
                getattr(self, "_disc_gen", 0) or 0) + 1
            cancel = getattr(self, "_iso_mount_cancel_event", None)
            if getattr(self, "_iso_mount_running", False) and cancel is not None:
                try:
                    cancel.set()
                except Exception:
                    pass
            self._bdpl_gen = int(
                getattr(self, "_bdpl_gen", 0) or 0) + 1
            self._discdb_gen = int(
                getattr(self, "_discdb_gen", 0) or 0) + 1
            self._accepted_scan_binding = None
            self._order_source_scan_proof = None
            self._expected_order_source_fingerprint = None
            self._disc_source_fingerprint = ""
            self._disc_source_state = ""
            self._disc_source_state_check = None
            self._disc_votes_cache = None
            self._disc_content_hash = ""
            self._bdpl_order = None
            self._bdpl_running = False
            self._discdb_order = None
            self._discdb_map = {}
            self._discdb_running = False
            self._player_sim_order = None
            self._menu_episode_count = 0
            self._last_methods = None
            self._order_vote_summary = {}
            self._order_uncertain = []
            self._order_confidence = "ungeprueft"
            self._disc_human_confirmed = False
            self._order_locked = False
        except Exception:
            pass

    def _bdmv_state_is_current(self, root, *, force=False) -> bool:
        """Cheap whole-tree metadata guard used on the Tk thread."""
        try:
            expected = str(
                getattr(self, "_disc_source_state", "") or "")
            if re.fullmatch(
                    r"bdmv-state1:[0-9a-f]{64}", expected) is None:
                return False
            canonical = normalize_bdmv_root(root)
            if not canonical:
                return False
            now = time.monotonic()
            cached = getattr(self, "_disc_source_state_check", None)
            if (not force and isinstance(cached, tuple) and len(cached) == 4
                    and cached[0] == canonical
                    and cached[1] == expected
                    and now - float(cached[3]) <= 0.25):
                return cached[2] is True
            current = bdmv_source_state(canonical)
            matches = bool(current and current == expected)
            self._disc_source_state_check = (
                canonical, expected, matches, now)
            if not matches:
                RipperApp._invalidate_bound_source(self)
            return matches
        except Exception:
            return False

    def _active_bdmv_root(self):
        """Return the BDMV disc root for the exactly accepted scan source.

        The resolver is deliberately cheap: it reuses the immutable binding
        produced by the scan worker and never fingerprints a BDMV tree on
        Tk's main thread. A changed generation, UI source token, folder root,
        or worker token fails closed. It never raises.
        """
        try:
            accepted = getattr(self, "_accepted_scan_binding", None)
            if not isinstance(accepted, _ScanSourceBinding):
                return None
            generation = int(getattr(self, "_disc_gen", -1))
            try:
                drive_value = str(self._drive_var.get() or "")
            except Exception:
                return None
            if (accepted.generation != generation
                    or accepted.drive_value != drive_value
                    or not _scan_source_binding_matches(
                        accepted, drive_value, generation)):
                return None

            if accepted.kind == "folder":
                root = str(getattr(self, "_disc_root", "") or "")
                token = str(
                    getattr(self, "_disc_source_fingerprint", "") or "")
                if (root != accepted.canonical
                        or token != accepted.token
                        or not re.fullmatch(
                            r"bdmv3:[0-9a-f]{64}", accepted.token)):
                    return None
                return (root if RipperApp._bdmv_state_is_current(
                    self, root) else None)

            if accepted.kind not in {"disc", "iso"}:
                return None
            if str(getattr(self, "_disc_type", "") or "").upper() == "DVD":
                return None
            letter = str(
                getattr(self, "_disc_letter", "") or "").rstrip(":").strip()
            if not re.fullmatch(r"[A-Za-z]", letter):
                return None
            root = normalize_bdmv_root(f"{letter}:\\")
            proof = getattr(self, "_order_source_scan_proof", None)
            if (not root or not isinstance(proof, tuple)
                    or len(proof) != 5):
                return None
            token, proof_root, proof_generation, proof_kind, proof_source = (
                proof)
            if (not re.fullmatch(
                        r"bdmv3:[0-9a-f]{64}", str(token or ""))
                    or str(getattr(
                        self, "_disc_source_fingerprint", "") or "")
                    != str(token)
                    or normalize_bdmv_root(proof_root) != root
                    or int(proof_generation) != generation
                    or str(proof_kind) != accepted.kind
                    or str(proof_source) != accepted.canonical):
                return None
            return (root if RipperApp._bdmv_state_is_current(
                self, root) else None)
        except Exception:
            return None

    def _active_dvd_root(self):
        """Return the exactly scan-bound physical or mounted-ISO DVD root."""
        try:
            accepted = getattr(self, "_accepted_scan_binding", None)
            if (not isinstance(accepted, _ScanSourceBinding)
                    or accepted.kind not in {"disc", "iso"}):
                return None
            generation = int(getattr(self, "_disc_gen", -1))
            drive_value = str(self._drive_var.get() or "")
            if (accepted.generation != generation
                    or accepted.drive_value != drive_value
                    or not _scan_source_binding_matches(
                        accepted, drive_value, generation)
                    or str(getattr(
                        self, "_disc_type", "") or "").upper() != "DVD"):
                return None
            letter = str(
                getattr(self, "_disc_letter", "") or "").rstrip(":").strip()
            if re.fullmatch(r"[A-Za-z]", letter) is None:
                return None
            root = normalize_dvd_root(f"{letter}:\\")
            stored_root = normalize_dvd_root(str(
                getattr(self, "_disc_dvd_root", "") or ""))
            proof = getattr(self, "_order_source_scan_proof", None)
            if (not root or stored_root != root
                    or not isinstance(proof, tuple) or len(proof) != 5):
                return None
            token, proof_root, proof_generation, proof_kind, proof_source = (
                proof)
            if (re.fullmatch(
                        r"dvd1:[0-9a-f]{64}", str(token or "")) is None
                    or str(getattr(
                        self, "_disc_source_fingerprint", "") or "")
                    != str(token)
                    or normalize_dvd_root(proof_root) != root
                    or int(proof_generation) != generation
                    or str(proof_kind) != accepted.kind
                    or str(proof_source) != accepted.canonical):
                return None
            return (root if RipperApp._dvd_state_is_current(
                self, root) else None)
        except Exception:
            return None

    def _dvd_state_is_current(self, root, *, force=False) -> bool:
        """Cheap whole-tree metadata guard for the accepted DVD."""
        try:
            expected = str(
                getattr(self, "_disc_source_state", "") or "")
            if re.fullmatch(
                    r"dvd-state1:[0-9a-f]{64}", expected) is None:
                return False
            canonical = normalize_dvd_root(root)
            if not canonical:
                return False
            now = time.monotonic()
            cached = getattr(self, "_disc_source_state_check", None)
            if (not force and isinstance(cached, tuple) and len(cached) == 4
                    and cached[0] == canonical
                    and cached[1] == expected
                    and now - float(cached[3]) <= 0.25):
                return cached[2] is True
            current = dvd_source_state(canonical)
            matches = bool(current and current == expected)
            self._disc_source_state_check = (
                canonical, expected, matches, now)
            if not matches:
                RipperApp._invalidate_bound_source(self)
            return matches
        except Exception:
            return False

    def _restrict_cached_order_evidence(self, titles):
        """Keep sealed disc evidence aligned with a deterministic title subset."""
        try:
            restricted = _restrict_sealed_order_evidence(
                getattr(self, "_disc_votes_cache", None), tuple(titles or ()))
            if restricted is not None:
                self._disc_votes_cache = restricted
            return restricted
        except Exception:
            return None

    def _sealed_order_evidence(self, titles):
        """Return only the exact scan-sealed evidence for ``titles``."""
        try:
            values = tuple(titles or ())
            if len(values) < 2:
                return None
            flags = tuple(
                bool(getattr(title, "has_mpls", False))
                for title in values)
            if all(flags):
                kind = "BD"
                root = RipperApp._active_bdmv_root(self)
            elif not any(flags):
                kind = "DVD"
                root = RipperApp._active_dvd_root(self)
            else:
                return None
            evidence = getattr(self, "_disc_votes_cache", None)
            if not root or not _sealed_order_evidence_matches(
                    evidence, kind, root,
                    getattr(self, "_disc_source_fingerprint", ""),
                    getattr(self, "_disc_source_state", ""),
                    getattr(self, "_disc_gen", 0), values):
                return None
            return evidence
        except Exception:
            return None

    def _order_dialog_evidence_is_current(self, evidence) -> bool:
        """Validate a dialog's captured evidence at action time.

        Long-lived modal dialogs survive asynchronous watch scans.  MakeMKV
        title IDs commonly restart at zero on the next disc, so comparing
        only those IDs can apply an old menu result to a new source.  Require
        the original process-local capability plus its exact generation,
        source token, state and candidate metadata immediately before every
        dialog action.  Never raises.
        """
        try:
            if (not isinstance(evidence, _SealedOrderEvidence)
                    or evidence.capability is not _ORDER_SOURCE_EVIDENCE_TOKEN
                    or evidence.generation != int(
                        getattr(self, "_disc_gen", -1))
                    or evidence.token != str(getattr(
                        self, "_disc_source_fingerprint", "") or "")
                    or evidence.state != str(getattr(
                        self, "_disc_source_state", "") or "")):
                return False
            current_titles = tuple(
                self._titles[tid] for tid in self._title_order
                if tid in self._titles)
            if (len(current_titles) != len(self._title_order)
                    or evidence.read.candidate_key
                    != order_candidate_key(current_titles)):
                return False
            # This also revalidates the accepted root and its cheap whole-tree
            # state seal, and requires the exact still-cached capability.
            return (RipperApp._sealed_order_evidence(
                self, current_titles) is evidence)
        except Exception:
            return False

    def _menu_static_film_check(self):
        """Film-Modus: fragt die statische Menü-Analyse (core/menu_static) nach
        dem BENANNTEN Hauptfilm (Disney/20th Century: FPL_MainFeature in der
        Authoring-Projektdatei). Manche Discs verstecken den echten Hauptfilm
        zwischen Dutzenden Playlists – der benannte Eintrag ist eindeutig.
        Läuft im Hintergrund, wählt bei bestandener Prüfkette den Titel aus.
        Wirft nie."""
        try:
            if self._mode.get() != "Film":
                return
            root = RipperApp._active_bdmv_root(self)
            if not root:
                return
            if len(self._title_order) < 2:
                return
            gen = getattr(self, "_discdb_gen", 0)     # Disc-Wechsel-Wache
            disc_generation = int(
                getattr(self, "_disc_gen", 0) or 0)
            mode_snapshot = str(self._mode.get() or "")
            title_key_snapshot = order_candidate_key([
                self._titles[tid] for tid in self._title_order
                if tid in self._titles])
            expected_token = str(
                getattr(self, "_disc_source_fingerprint", "") or "")
            if re.fullmatch(
                    r"bdmv3:[0-9a-f]{64}", expected_token) is None:
                return

            def _work():
                res = None
                try:
                    from ..core.menu_static import analyze_menu_static
                    ok, value, _reason = _run_bdmv_operation_sealed(
                        root, expected_token,
                        lambda: analyze_menu_static(root))
                    res = value if ok else None
                except Exception:
                    res = None

                def _done():
                    try:
                        if gen != getattr(self, "_discdb_gen", 0):
                            return                     # inzwischen andere Disc
                        if (disc_generation != int(getattr(
                                self, "_disc_gen", -1))
                                or str(self._mode.get() or "")
                                != mode_snapshot
                                or order_candidate_key([
                                    self._titles[tid]
                                    for tid in self._title_order
                                    if tid in self._titles])
                                != title_key_snapshot):
                            return
                        if (str(getattr(
                                self, "_disc_source_fingerprint", "") or "")
                                != expected_token
                                or RipperApp._active_bdmv_root(self) != root):
                            return
                        if (not res or not res.get("geprueft")
                                or res.get("quelle") != "disney_bin"):
                            return
                        haupt = next((e for e in res.get("benannte") or []
                                      if e.get("name") == "FPL_MainFeature"),
                                     None)
                        if not haupt:
                            return
                        mpls = int(haupt.get("mpls", -1))
                        tid = None
                        for t_id in self._title_order:
                            t = self._titles.get(t_id)
                            if (t is not None
                                    and getattr(t, "has_mpls", False)
                                    and int(getattr(t, "mpls_nr", -1)) == mpls):
                                tid = t_id
                                break
                        if tid is None:
                            self._log(f"[Menü] Disc benennt {mpls:05d}.mpls als "
                                      f"Hauptfilm – der Titel ist aber nicht in "
                                      f"der Liste (Mindestlänge/Filter?).",
                                      "DarkOrange")
                            return
                        self._select_title(tid)
                        self._log(f"[Menü] Hauptfilm laut Disc-Menü: "
                                  f"{mpls:05d}.mpls – Titel ausgewählt "
                                  f"(Authoring-Projektdatei, Prüfkette "
                                  f"bestanden).", "DarkGreen")
                    except Exception:
                        pass
                self.after(0, _done)

            threading.Thread(target=_work, daemon=True).start()
        except Exception:
            pass

    def _fresh_order_menu_fingerprint(self, ep_list) -> str:
        """Bindet eine BD-Ordnung frisch an MPLS und ausgeführten BD-J-Code."""
        try:
            values = list(ep_list or [])
            if not values:
                return ""
            flags = [bool(getattr(title, "has_mpls", False)) for title in values]
            if not any(flags):
                root = RipperApp._active_dvd_root(self)
                token = str(
                    getattr(self, "_disc_source_fingerprint", "") or "")
                return (token if root and re.fullmatch(
                    r"dvd1:[0-9a-f]{64}", token) else "")
            if not all(flags):
                return ""
            candidates = []
            for title in values:
                number = getattr(title, "mpls_nr", None)
                if type(number) is not int or not 0 <= number <= 99_999:
                    return ""
                candidates.append(number)
            if len(set(candidates)) != len(candidates):
                return ""

            root = RipperApp._active_bdmv_root(self)
            if not root:
                return ""
            proof = getattr(
                self, "_expected_order_source_fingerprint", None)
            if proof is not None:
                if (not isinstance(proof, tuple) or len(proof) != 3
                        or not isinstance(proof[0], str)
                        or not re.fullmatch(r"bdmv3:[0-9a-f]{64}", proof[0])
                        or normalize_bdmv_root(proof[1]) != root
                        or tuple(proof[2]) != tuple(sorted(candidates))):
                    return ""
                # Der Dialog hat unmittelbar zuvor exakt diesen Root und diese
                # Kandidaten im isolierten Fingerprint-Worker frisch gelesen.
                # Der eng begrenzte Marker verhindert einen weiteren
                # mehrsekündigen JAR-Tree-Hash im Tk-Hauptthread.
                return proof[0]
            accepted = getattr(self, "_accepted_scan_binding", None)
            if (isinstance(accepted, _ScanSourceBinding)
                    and accepted.kind == "folder"
                    and accepted.canonical == root
                    and accepted.generation == int(
                        getattr(self, "_disc_gen", 0) or 0)
                    and re.fullmatch(r"bdmv3:[0-9a-f]{64}", accepted.token)
                    and str(getattr(
                        self, "_disc_source_fingerprint", "") or "")
                    == accepted.token
                    and str(self._drive_var.get() or "")
                    == accepted.drive_value):
                # Der Scan-Worker hat denselben vollständigen Quellbaum direkt
                # vor und nach MakeMKV geprüft. Innerhalb dieses Scan-Zustands
                # ist der unveränderliche Token der sichere, nicht blockierende
                # Order-Key; der Rip-Worker prüft ihn vor Zugriff erneut frisch.
                return accepted.token
            scan_proof = getattr(self, "_order_source_scan_proof", None)
            if (isinstance(scan_proof, tuple) and len(scan_proof) == 5
                    and isinstance(accepted, _ScanSourceBinding)):
                token, proof_root, proof_generation, proof_kind, proof_source = (
                    scan_proof)
                current_generation = int(
                    getattr(self, "_disc_gen", 0) or 0)
                current_drive = str(self._drive_var.get() or "")
                if (re.fullmatch(r"bdmv3:[0-9a-f]{64}", str(token or ""))
                        and normalize_bdmv_root(proof_root) == root
                        and int(proof_generation) == current_generation
                        and str(proof_kind) == accepted.kind
                        and str(proof_source) == accepted.canonical
                        and _scan_source_binding_matches(
                            accepted, current_drive, current_generation)):
                    return str(token)
            # Kein mehrsekündiger BDMV-Hash darf als versteckter Fallback auf
            # dem Tk-Hauptthread laufen. Ohne Worker-Beleg bleibt die
            # gespeicherte Reihenfolge bewusst deaktiviert (None statt geraten).
            return ""
        except Exception:
            return ""

    def _disc_order_signature(self, ep_list):
        """Reihenfolge-unabhängiger v3-Fingerprint der konkreten Disc-Struktur.

        Discname+MPLS-Menge allein kollidiert zwischen Releases/Pressungen und
        könnte dann eine fremde gespeicherte Ordnung sperren. Deshalb bindet
        die Kennung Playlist/Titel-ID, Dauer, Kapitel, Größe und Segment-Map.
        Wirft nie; bei unbrauchbaren Daten leere Kennung statt einer breiten
        Kollisionsklasse.
        """
        try:
            import hashlib
            name = (getattr(self, "_disc_name", "") or "").strip().casefold()
            content_hash = str(getattr(
                self, "_disc_content_hash", "") or "").strip().upper()
            rows = []
            for title in (ep_list or []):
                has_mpls = bool(getattr(title, "has_mpls", False))
                ident = ("bd", int(getattr(title, "mpls_nr", 0))) if has_mpls \
                    else ("dvd", int(getattr(title, "tid", 0)))
                duration = int(getattr(title, "duration_secs", 0) or 0)
                chapters = int(getattr(title, "chapters", 0) or 0)
                size = int(getattr(title, "size_bytes", 0) or 0)
                segment = str(getattr(title, "seg_map", "") or "").strip()
                if ident[1] < 0 or duration < 0 or chapters < 0 or size < 0:
                    return ""
                rows.append((ident[0], ident[1], duration, chapters,
                             size, segment))
                # Eine Signatur aus blossen Defaultwerten (Titel 0/1, sonst
                # alles unbekannt) kann zwischen beliebigen Discs kollidieren.
                # Dauer und Groesse muessen fuer jeden Kandidaten belegt sein.
                if duration <= 0 or size <= 0:
                    return ""
            menu_fingerprint = RipperApp._fresh_order_menu_fingerprint(
                self, ep_list)
            if not menu_fingerprint:
                return ""
            # bdmv3 bindet bereits den vollständigen relevanten BDMV-Baum.
            # Damit bleibt eine ``file:``-Ordnerquelle auch dann eindeutig,
            # wenn MakeMKV keinen Disc-Namen und die STREAM-Struktur keinen
            # TheDiscDb-ContentHash liefert. Kein Dateisystem-I/O hier.
            has_bound_control = bool(re.fullmatch(
                r"(?:bdmv3|dvd1):[0-9a-f]{64}",
                str(menu_fingerprint)))
            if ((not name and not content_hash and not has_bound_control)
                    or len(rows) < 2
                    or len(set(rows)) != len(rows)):
                return ""
            payload = repr(
                (name, content_hash, menu_fingerprint,
                 tuple(sorted(rows)))).encode("utf-8")
            return "v3|" + hashlib.sha256(payload).hexdigest()
        except Exception:
            return ""

    def _remember_disc_order(self, human=False, verified=False):
        """Speichert die aktuelle Reihenfolge (mpls-Folge) unter der Disc-Kennung,
        damit dieselbe Disc beim nächsten Scan automatisch richtig sortiert wird.
        human=True: der Nutzer hat sie selbst bestätigt (geführte Menüabfrage /
        manuelles Verschieben) -> Disc wird als bestätigt markiert.
        verified=True: familien-stabiler Mehrfamilien-Konsens. Automatische
        Einzelquellen/Hypothesen dürfen diese Schreibbarriere nicht passieren.
        Wirft nie."""
        committed = False
        try:
            if not (bool(human) or bool(verified)):
                return False
            current = tuple(self._title_order or ())
            if (len(current) < 2
                    or len(set(current)) != len(current)
                    or any(tid not in self._titles for tid in current)):
                return False
            eps = [self._titles[tid] for tid in current]
            flags = tuple(
                bool(getattr(title, "has_mpls", False))
                for title in eps)
            # A candidate set is either entirely BD (playlist IDs) or entirely
            # DVD (MakeMKV title IDs).  Persisting only the BD part of a mixed
            # set would silently turn a partial order into apparent truth.
            if any(flags) and not all(flags):
                return False
            if all(flags):
                order = [getattr(title, "mpls_nr", None) for title in eps]
                if any(
                        type(value) is not int
                        or not 0 <= value <= 99_999
                        for value in order):
                    return False
            else:
                order = [getattr(title, "tid", None) for title in eps]
                if any(
                        type(value) is not int or value < 0
                        for value in order):
                    return False
            if (len(order) != len(eps)
                    or len(set(order)) != len(order)):
                return False
            from ..core.config import (load_disc_orders_state,
                                       save_disc_orders, record_seen_disc)
            sig = self._disc_order_signature(eps)
            if not sig:
                return False
            present, valid, d = load_disc_orders_state()
            if not valid or not isinstance(d, dict):
                try:
                    self._log("[Reihenfolge] Vorhandener Speicher ist nicht "
                              "lesbar; er bleibt unverändert.", "Red")
                except Exception:
                    pass
                return False
            d[sig] = order
            save_disc_orders(d)
            # atomic_write_text hat bewusst keinen Rueckgabewert. Nur ein
            # exakter Read-back bestaetigt die dauerhafte Speicherung.
            stored_present, stored_valid, stored = load_disc_orders_state()
            if (not stored_present or not stored_valid
                    or not isinstance(stored, dict)
                    or stored.get(sig) != order):
                try:
                    self._log("[Reihenfolge] Speichern nicht bestaetigt; "
                              "Reihenfolge bleibt entsperrt.", "Red")
                except Exception:
                    pass
                return False
            # Ab diesem exakten Read-back ist der Kern-Commit abgeschlossen.
            # UI-Logs und Lern-/Seen-Nebeneffekte dürfen ihn nicht nachträglich
            # in einen scheinbaren Fehlschlag verwandeln.
            committed = True
            # Disc als „bearbeitet" merken (neben dem Programm, seen_discs.json);
            # bei menschlicher Bestätigung dauerhaft als bestätigt markieren.
            try:
                title = (self._txt_name.get().strip()
                         or getattr(self, "_disc_name", "") or "")
                record_seen_disc(sig, title=title,
                                 disc_type=self._mode.get(),
                                 disc_name=getattr(self, "_disc_name", ""),
                                 human_confirmed=True if human else None)
                if human:
                    self._disc_human_confirmed = True
            except Exception:
                pass
            try:
                self._log(
                    "Reihenfolge für diese Disc gemerkt – beim nächsten Einlegen "
                    "wird sie automatisch gesetzt.", "DarkGreen")
            except Exception:
                pass

            # Serien-Muster-Gedaechtnis: generalisierbares Muster (auf-/absteigend)
            # fuer FOLGE-Discs derselben Serie/Staffel als schwache Stimme merken.
            try:
                from ..core import order_vote as OV
                pat = OV.derive_pattern(order)
                if pat:
                    key = OV.series_key(
                        strip_disc_markers(self._disc_name or "")
                        or self._txt_name.get().strip(),
                        self._staffel.get())
                    if key:
                        path = cfg_mod.APP_DIR / "series_patterns.json"
                        pats = OV.load_series_patterns(path)
                        pats[key] = {"pattern": pat, "count": len(order)}
                        OV.save_series_patterns(path, pats)
                        self._log(f"[Muster] Serien-Muster gemerkt: mpls-{pat} – "
                                  f"stimmt bei der nächsten Disc dieser Staffel mit.",
                                  "Gray")
            except Exception:
                pass
            # Lern-Feedback: die FINALE Reihenfolge ist das Urteil darueber,
            # welche Stimmen recht hatten – Gewichte werden mit jeder geloesten
            # Disc treffsicherer (order_feedback.json, sanft geklemmt).
            try:
                from ..core import order_vote as OV
                lm = getattr(self, "_last_methods", None)
                if lm and len(lm) >= 2:
                    fpath = cfg_mod.APP_DIR / "order_feedback.json"
                    store = OV.record_feedback(OV.load_feedback(fpath), lm, order)
                    OV.save_feedback(fpath, store)
                    self._last_methods = None   # nur EINMAL je Loesung verbuchen
            except Exception:
                pass
            return True
        except Exception:
            return committed

    def _move_title(self, delta):
        """Verschiebt die aktuell gewählte Folge um eine Position (delta=-1 hoch,
        +1 runter). Repopuliert, hält die Auswahl auf der Folge und merkt die neue
        Reihenfolge pro Disc. Notnagel, wenn die Automatik mal danebenliegt. Wirft nie."""
        try:
            vals = list(self._cb_title.cget("values"))
            sel  = self._cb_title.get()
            if not vals or sel not in vals:
                return
            i = vals.index(sel)
            j = i + delta
            if i >= len(self._title_order) or j < 0 or j >= len(self._title_order):
                return
            self._title_order[i], self._title_order[j] = (
                self._title_order[j], self._title_order[i])
            ordered = [self._titles[t] for t in self._title_order if t in self._titles]
            self._populate_titles(ordered)
            newvals = list(self._cb_title.cget("values"))
            if 0 <= j < len(newvals):
                self._cb_title.set(newvals[j])
                self._on_title_change(newvals[j])
            self._update_ep_title()
            self._update_preview()
            self._order_locked = True
            self._remember_disc_order(human=True)
            self._log(f"[Reihenfolge] Folge manuell verschoben (Platz {i + 1} → {j + 1}).",
                      "DarkCyan")
        except Exception:
            pass

    def _apply_saved_order(self, sorted_t):
        """Wendet eine zuvor gemerkte Reihenfolge für diese Disc an, falls vorhanden.
        Rückgabe: (liste, True/False ob angewendet). Wirft nie."""
        # jede Sortierung neu bewerten: nur bestätigte Discs setzen das Flag
        self._disc_human_confirmed = False
        try:
            if len(sorted_t) < 2:
                return sorted_t, False
            from ..core.config import load_disc_orders
            d = load_disc_orders()
            if not d:
                return sorted_t, False
            sig = self._disc_order_signature(sorted_t)
            if not sig:
                return sorted_t, False
            order = d.get(sig)
            if not order:
                return sorted_t, False
            key_to_t = {}
            has_mpls = [bool(getattr(t, "has_mpls", False)) for t in sorted_t]
            if any(has_mpls):
                if not all(has_mpls):
                    return sorted_t, False
                for t in sorted_t:
                    key_to_t.setdefault(int(getattr(t, "mpls_nr", -1)), t)
            else:
                # DVD-Modus: gemerkte Reihenfolge besteht aus Titel-IDs
                for t in sorted_t:
                    key_to_t.setdefault(int(getattr(t, "tid", -1)), t)
            seq = tuple(order)
            if (len(key_to_t) != len(sorted_t) or len(seq) != len(sorted_t)
                    or len(set(seq)) != len(seq)
                    or set(seq) != set(key_to_t)):
                return sorted_t, False
            new_t = [key_to_t[key] for key in seq]
            if len(new_t) == len(sorted_t):
                self._note_disc_already_seen(sig)   # „schon bearbeitet" + Bestätigt-Flag
                if [t.tid for t in new_t] != [t.tid for t in sorted_t]:
                    self._log("Gemerkte Reihenfolge für diese Disc automatisch "
                              "gesetzt.", "DarkGreen")
                self._order_locked = True
                return new_t, True
            return sorted_t, False
        except Exception:
            return sorted_t, False

    def _note_disc_already_seen(self, sig):
        """Meldet im Protokoll, dass diese Disc schon bearbeitet wurde, und setzt
        self._disc_human_confirmed, wenn du sie damals selbst bestätigt hast
        (dann läuft keine automatische Gemini-Prüfung mehr). Wirft nie."""
        try:
            from ..core.config import load_seen_discs
            e = (load_seen_discs() or {}).get(str(sig or ""))
            if not e:
                return
            title = e.get("title") or e.get("disc_name") or "diese Disc"
            when = e.get("last_seen") or e.get("first_seen") or ""
            if e.get("human_confirmed"):
                self._disc_human_confirmed = True
                self._log(f"✓ Diese Blu-ray/Disc hast du schon bearbeitet und die "
                          f"Reihenfolge selbst bestätigt: {title}"
                          + (f" (zuletzt {when})" if when else "")
                          + " – Inhalts-Prüfung (Gemini) wird übersprungen.",
                          "DarkGreen")
            else:
                self._log(f"ℹ Diese Disc hast du schon einmal bearbeitet: {title}"
                          + (f" (zuletzt {when})" if when else "") + ".",
                          "DarkCyan")
        except Exception:
            pass

    def _apply_auto_order(self, sorted_t):
        """Apply only the source hypothesis sealed by the scan worker.

        No disc file is read here.  Without an exact full-fingerprint envelope
        for this title snapshot, the current order is retained.  The result is
        a hypothesis only and is neither locked nor remembered.
        """
        try:
            if len(sorted_t) < 2:
                return sorted_t, False
            mpls_to_t = {}
            ep_pls = []
            for t in sorted_t:
                if not getattr(t, "has_mpls", False):
                    continue
                pl = getattr(t, "mpls_nr", None)
                if (type(pl) is not int
                        or not 0 <= pl <= 99_999):
                    continue
                mpls_to_t.setdefault(pl, t)
                ep_pls.append(pl)
            if (len(ep_pls) != len(sorted_t) or len(ep_pls) < 2
                    or len(set(ep_pls)) != len(ep_pls)
                    or len(mpls_to_t) != len(ep_pls)):
                return sorted_t, False
            def _build(ordered):
                """Baut nur aus einer vollen, eindeutigen Episodenpermutation."""
                try:
                    if isinstance(ordered, (str, bytes, bytearray)):
                        return None
                    seq = tuple(ordered)
                    if (len(seq) != len(ep_pls)
                            or any(type(value) is not int for value in seq)
                            or len(set(seq)) != len(seq)
                            or set(seq) != set(ep_pls)):
                        return None
                    new_t = [mpls_to_t[pl] for pl in seq]
                    return new_t if len(new_t) == len(sorted_t) else None
                except Exception:
                    return None

            def _commit(new_t, ordered, quelle):
                if [t.tid for t in new_t] != [t.tid for t in sorted_t]:
                    self._log(f"Auto-Reihenfolge aus {quelle}: "
                              + " → ".join(f"{pl:05d}" for pl in ordered), "DarkGreen")
                else:
                    self._log(f"{quelle} liefert dieselbe Reihenfolge-Hypothese.",
                              "DarkCyan")

            evidence = RipperApp._sealed_order_evidence(self, sorted_t)
            if evidence is None or evidence.media_type != "BD":
                return sorted_t, False
            ordered = tuple(evidence.read.auto_order or ())
            new_t = _build(ordered)
            if new_t is None:
                return sorted_t, False
            _commit(
                new_t, ordered,
                evidence.read.auto_source or "der versiegelten Disc-Analyse")
            return new_t, False
        except Exception:
            return sorted_t, False

    def _apply_clip_order(self, sorted_t):
        """Apply the already sealed Clip vote; never reads the source here."""
        try:
            if len(sorted_t) < 2:
                return sorted_t
            mpls_to_t = {}
            ep_pls = []
            for t in sorted_t:
                if not getattr(t, "has_mpls", False):
                    continue
                pl = getattr(t, "mpls_nr", None)
                if (type(pl) is not int
                        or not 0 <= pl <= 99_999):
                    continue
                mpls_to_t.setdefault(pl, t)
                ep_pls.append(pl)
            if (len(ep_pls) != len(sorted_t) or len(ep_pls) < 2
                    or len(set(ep_pls)) != len(ep_pls)
                    or len(mpls_to_t) != len(ep_pls)):
                return sorted_t
            evidence = RipperApp._sealed_order_evidence(self, sorted_t)
            ordered = (
                dict(evidence.read.votes).get("Clip")
                if evidence is not None and evidence.media_type == "BD"
                else None)
            if not ordered:
                return sorted_t
            seq = tuple(ordered)
            if (len(seq) != len(ep_pls)
                    or any(type(value) is not int for value in seq)
                    or len(set(seq)) != len(seq)
                    or set(seq) != set(ep_pls)):
                return sorted_t
            new_t = [mpls_to_t[pl] for pl in seq]
            if [t.tid for t in new_t] != [t.tid for t in sorted_t]:
                self._log("Auto-Reihenfolge nach Clip-/Segment-Nummer gesetzt: "
                          + " → ".join(f"{pl:05d}" for pl in seq)
                          + " (Vermutung – mit Vorschau/VLC prüfen).", "DarkCyan")
            return new_t
        except Exception:
            return sorted_t

    def _compute_order_methods(self) -> dict:
        """Berechnet die Episodenreihenfolge mit mehreren UNABHÄNGIGEN Methoden und
        gibt {Methodenname: (mpls-Tupel)} fuer alle zurueck, die eine VOLLSTAENDIGE
        Reihenfolge liefern (alle Episoden genau einmal). Grundlage des Konsens-/
        Robustheits-Checks. Wirft nie."""
        methods = {}
        try:
            if self._mode.get() not in ("Serie", "Anime"):
                return methods
            if (len(self._title_order) < 2
                    or len(set(self._title_order))
                    != len(self._title_order)
                    or any(tid not in self._titles
                           for tid in self._title_order)):
                return methods
            current_titles = [
                self._titles[tid] for tid in self._title_order]
            flags = tuple(
                bool(getattr(title, "has_mpls", False))
                for title in current_titles)
            # Do not reinterpret a mixed BD/DVD candidate snapshot as the
            # playlist-only subset.  Every voice must cover one complete,
            # homogeneous ID space.
            if any(flags) and not all(flags):
                return methods
            if not any(flags):
                return self._compute_order_methods_dvd()
            ep_pls = []
            for title in current_titles:
                pl = getattr(title, "mpls_nr", None)
                if (type(pl) is not int
                        or not 0 <= pl <= 99_999):
                    return methods
                ep_pls.append(pl)
            n = len(ep_pls)
            if n < 2 or len(set(ep_pls)) != n:
                return methods
            ep_set = set(ep_pls)

            def _full(order):
                """Nur akzeptieren, wenn die Reihenfolge GENAU die Episodenmenge abdeckt."""
                if (not order
                        or isinstance(order, (str, bytes, bytearray))):
                    return None
                try:
                    seq = tuple(order)
                except Exception:
                    return None
                return (seq if len(seq) == n
                        and all(type(value) is int for value in seq)
                        and len(set(seq)) == len(seq)
                        and set(seq) == ep_set else None)

            # Disc-local readers ran once in the scan worker between two full
            # byte fingerprints.  Consensus may only consume that capability;
            # it must never reopen mutable BDMV files on the Tk thread.
            evidence = RipperApp._sealed_order_evidence(
                self, current_titles)
            if evidence is not None and evidence.media_type == "BD":
                for name, order in evidence.read.votes:
                    full = _full(order)
                    if full:
                        methods[name] = full
                first_episode = int(
                    evidence.read.warner_first_episode or 0)
                if (first_episode > 1
                        and first_episode != self._ep_value()):
                    self._log(
                        f"[Menü] Laut Disc-Menü beginnt diese Disc bei "
                        f"Episode {first_episode} – eingestellt ist "
                        f"{self._ep_value()}. Ggf. Episodenfeld anpassen.",
                        "DarkOrange")

            bd = _full(getattr(self, "_bdpl_order", None))
            if bd:
                methods["bdpl"] = bd

            # TheDiscDb: von Menschen gepflegtes Disc-Mapping (staerkste Stimme)
            dd = _full(getattr(self, "_discdb_order", None))
            if dd:
                methods["DiscDB"] = dd

            # Serien-Muster-Gedaechtnis: bei frueheren Discs DERSELBEN Serie/
            # Staffel geloestes Muster (aufsteigend/absteigend) als schwache Stimme
            try:
                from ..core import order_vote as OV
                key = OV.series_key(
                    strip_disc_markers(self._disc_name or "")
                    or self._txt_name.get().strip(),
                    self._staffel.get())
                if key:
                    pat = OV.load_series_patterns(
                        cfg_mod.APP_DIR / "series_patterns.json").get(key)
                    if pat:
                        full = _full(OV.pattern_vote(ep_pls, pat.get("pattern")))
                        if full:
                            methods["Muster"] = full
            except Exception:
                pass

            # Laufzeit-Abgleich (TMDB/AniList) als eigenstaendige, unabhaengige
            # Stimme: ordnet Playlists den Episoden-Laufzeiten zu (Ungarische
            # Methode) – mit strengen Wachen (vollstaendiges Fenster, Mindest-
            # abstand, Fit-Toleranz). Liefert nur bei Verlaesslichkeit etwas.
            try:
                from ..core.order_vote import runtime_method
                durs = {}
                for tid in self._title_order:
                    t = self._titles.get(tid)
                    if t is not None and getattr(t, "has_mpls", False):
                        pl = getattr(t, "mpls_nr", None)
                        d  = int(getattr(t, "duration_secs", 0) or 0)
                        if (type(pl) is int
                                and 0 <= pl <= 99_999 and d > 0):
                            durs[pl] = d
                rt = {int(e): int(v) for e, v in (self._ep_runtimes or {}).items() if v}
                full = _full(runtime_method(durs, rt, self._ep_value()))
                if full:
                    methods["Laufzeit"] = full
            except Exception:
                pass
        except Exception:
            pass
        return methods

    def _compute_order_methods_dvd(self) -> dict:
        """DVD-Zweig des Konsens-Checks: DVDs haben keine mpls-Playlists, die
        Stimmen sind hier deshalb ueber die MakeMKV-Titel-IDs (tid) verschluesselt.
        Quellen: IFO-Titeltabelle („DVD-Menü", TT_SRPT), physische Lage auf der
        Disc („DVD-Lage"), TheDiscDb (Dauer-Match), TMDB/AniList-Laufzeit und
        das Serien-Muster-Gedaechtnis. Gibt {} zurueck, wenn die Disc doch
        Playlists hat oder zu wenige Titel da sind. Wirft nie."""
        methods = {}
        try:
            if (len(self._title_order) < 2
                    or len(set(self._title_order))
                    != len(self._title_order)
                    or any(tid not in self._titles
                           for tid in self._title_order)):
                return methods
            tids, durs = [], {}
            for tid in self._title_order:
                t = self._titles.get(tid)
                if t is None:
                    continue
                if getattr(t, "has_mpls", False):
                    return methods          # Misch-/BD-Disc -> kein DVD-Zweig
                tids.append(tid)
                d = int(getattr(t, "duration_secs", 0) or 0)
                if d > 0:
                    durs[tid] = d
            n = len(tids)
            if n < 2:
                return methods
            ep_set = set(tids)

            def _full(order):
                """Nur akzeptieren, wenn die Reihenfolge GENAU die Titelmenge abdeckt."""
                if (not order
                        or isinstance(order, (str, bytes, bytearray))):
                    return None
                try:
                    seq = tuple(order)
                except Exception:
                    return None
                return (seq if len(seq) == n
                        and all(type(value) is int for value in seq)
                        and len(set(seq)) == len(seq)
                        and set(seq) == ep_set else None)

            current_titles = [
                self._titles[tid] for tid in self._title_order
                if tid in self._titles]
            evidence = RipperApp._sealed_order_evidence(
                self, current_titles)
            if evidence is not None and evidence.media_type == "DVD":
                for name, order in evidence.read.votes:
                    full = _full(order)
                    if full:
                        methods[name] = full

            # TheDiscDb: im DVD-Modus liefert der Dauer-Match direkt Titel-IDs
            dd = _full(getattr(self, "_discdb_order", None))
            if dd:
                methods["DiscDB"] = dd

            # Serien-Muster-Gedaechtnis (auf-/absteigend) auf Titel-IDs angewandt
            try:
                from ..core import order_vote as OV
                key = OV.series_key(
                    strip_disc_markers(self._disc_name or "")
                    or self._txt_name.get().strip(),
                    self._staffel.get())
                if key:
                    pat = OV.load_series_patterns(
                        cfg_mod.APP_DIR / "series_patterns.json").get(key)
                    if pat:
                        full = _full(OV.pattern_vote(tids, pat.get("pattern")))
                        if full:
                            methods["Muster"] = full
            except Exception:
                pass

            # TMDB/AniList-Laufzeit-Abgleich – braucht keine Playlists, nur die
            # Titel-Dauern (strenge Wachen in runtime_method bleiben aktiv).
            try:
                from ..core.order_vote import runtime_method
                rt = {int(e): int(v) for e, v in (self._ep_runtimes or {}).items() if v}
                full = _full(runtime_method(durs, rt, self._ep_value()))
                if full:
                    methods["Laufzeit"] = full
            except Exception:
                pass
        except Exception:
            pass
        return methods

    def _apply_mpls_order(self, mpls_order) -> bool:
        """Sortiert _title_order nach einer exakten mpls-Vollpermutation,
        aktualisiert die Anzeige. Gibt True zurueck, wenn wirklich umsortiert wurde.
        Loest selbst KEINEN Konsens-Check aus (kein _rebuild_title_list). Wirft nie."""
        previous_order = ()
        try:
            current = tuple(self._title_order or ())
            previous_order = current
            if (len(current) < 2
                    or len(set(current)) != len(current)
                    or any(tid not in self._titles for tid in current)
                    or isinstance(mpls_order, (str, bytes, bytearray))):
                return False
            titles = [self._titles[tid] for tid in current]
            if any(
                    not bool(getattr(title, "has_mpls", False))
                    for title in titles):
                return False
            mpls_to_tid = {}
            for tid, title in zip(current, titles):
                number = getattr(title, "mpls_nr", None)
                if (type(number) is not int
                        or not 0 <= number <= 99_999
                        or number in mpls_to_tid):
                    return False
                mpls_to_tid[number] = tid
            try:
                sequence = tuple(mpls_order)
            except Exception:
                return False
            if (len(sequence) != len(current)
                    or any(type(value) is not int for value in sequence)
                    or len(set(sequence)) != len(sequence)
                    or set(sequence) != set(mpls_to_tid)):
                return False
            new_order = [mpls_to_tid[number] for number in sequence]
            if new_order == list(current):
                return False
            self._title_order = new_order
            ordered = [self._titles[tid] for tid in new_order if tid in self._titles]
            self._populate_titles(ordered)
            if new_order:
                self._select_title(new_order[0])
            self._update_ep_title()
            self._update_preview()
            return True
        except Exception:
            # Auch ein UI-Refresh-Fehler nach der Zuweisung darf keine
            # halb angewandte Reihenfolge hinterlassen.
            try:
                if previous_order:
                    self._title_order = list(previous_order)
                    previous_titles = [
                        self._titles[tid] for tid in previous_order
                        if tid in self._titles]
                    self._populate_titles(previous_titles)
                    self._select_title(previous_order[0])
                    self._update_ep_title()
                    self._update_preview()
            except Exception:
                pass
            return False

    def _apply_vote_order(self, order) -> bool:
        """Wendet eine Konsens-Reihenfolge an – auf Blu-rays sind das mpls-
        Nummern (-> _apply_mpls_order), im DVD-Modus (kein Titel hat eine
        Playlist) direkt MakeMKV-Titel-IDs. Wirft nie."""
        previous_order = ()
        try:
            current = tuple(self._title_order or ())
            previous_order = current
            if (len(current) < 2
                    or len(set(current)) != len(current)
                    or any(tid not in self._titles for tid in current)
                    or isinstance(order, (str, bytes, bytearray))):
                return False
            flags = tuple(
                bool(getattr(self._titles[tid], "has_mpls", False))
                for tid in current)
            if any(flags) and not all(flags):
                return False
            if all(flags):
                return self._apply_mpls_order(order)
            try:
                sequence = tuple(order)
            except Exception:
                return False
            if (len(sequence) != len(current)
                    or any(type(value) is not int for value in sequence)
                    or len(set(sequence)) != len(sequence)
                    or set(sequence) != set(current)):
                return False
            new_order = list(sequence)
            if new_order == list(current):
                return False
            self._title_order = new_order
            ordered = [self._titles[t] for t in new_order if t in self._titles]
            self._populate_titles(ordered)
            if new_order:
                self._select_title(new_order[0])
            self._update_ep_title()
            self._update_preview()
            return True
        except Exception:
            try:
                if previous_order:
                    self._title_order = list(previous_order)
                    previous_titles = [
                        self._titles[tid] for tid in previous_order
                        if tid in self._titles]
                    self._populate_titles(previous_titles)
                    self._select_title(previous_order[0])
                    self._update_ep_title()
                    self._update_preview()
            except Exception:
                pass
            return False

    def _order_consensus_check(self):
        """Robustheits-Check: vergleicht die Reihenfolge mehrerer UNABHAENGIGER Methoden
        (core.order_consensus). Bei klarer Mehrheit -> 'bestaetigt'; weicht die aktuelle,
        NICHT gesperrte Reihenfolge davon ab, wird automatisch korrigiert. Widerspruch ->
        'unsicher' + Warnung. Setzt self._order_confidence. Wirft nie."""
        try:
            if self._mode.get() not in ("Serie", "Anime"):
                return
            if hasattr(self, "_show_all") and bool(self._show_all.get()):
                return
            self._order_uncertain = []      # strittige Positionen (fuer Ampel)
            # Von dir selbst bestätigte Disc (VLC/manuell) -> als sicher behandeln,
            # keine „unsicher"-Warnung und keine automatische Inhalts-Prüfung.
            if getattr(self, "_disc_human_confirmed", False):
                self._order_confidence = "bestaetigt"
                self._order_vote_summary = {
                    "confidence": "bestaetigt", "human_confirmed": True,
                    "n_families": 0, "family_stable": True,
                }
                return
            methods = self._compute_order_methods()
            cur = tuple(int(getattr(self._titles[tid], "mpls_nr", -1))
                        for tid in self._title_order
                        if tid in self._titles and getattr(self._titles[tid], "has_mpls", False))
            has_mpls_titles = any(
                getattr(self._titles.get(t), "has_mpls", False)
                for t in self._title_order if t in self._titles)
            if not has_mpls_titles:
                # DVD-Modus: Stimmen und aktuelle Reihenfolge sind ueber
                # MakeMKV-Titel-IDs verschluesselt (DVDs haben keine mpls).
                cur = tuple(tid for tid in self._title_order if tid in self._titles)

            # DVD ganz ohne Stimmen: IFO-Tabelle
            # nicht lesbar/mehrdeutig (z.B. alle Folgen exakt gleich lang),
            # Laufzeiten zu aehnlich, kein DiscDB-Treffer. Statt stumm die
            # Disc-Titelreihenfolge zu uebernehmen, wird der Fall EHRLICH als
            # 'unsicher' markiert – damit warnt das Protokoll UND die
            # automatische Inhaltspruefung (Gemini/tvidentify) springt nach
            # dem Auto-Rip an.
            if not methods and not has_mpls_titles and len(self._title_order) >= 2:
                self._order_confidence = "unsicher"
                self._order_vote_summary = {
                    "confidence": "unsicher", "n_families": 0,
                    "family_stable": False,
                }
                self._log("⚠ DVD: keine verwertbaren Reihenfolge-Signale "
                          "(IFO-Titeltabelle mehrdeutig/nicht lesbar, Laufzeiten "
                          "zu ähnlich, kein DiscDB-Treffer). Die Folgen stehen "
                          "in DISC-Titelreihenfolge – ob „E01“ wirklich die "
                          "erste Folge ist, kann die Disc selbst nicht belegen.",
                          "OrangeRed")
                self._log("   Empfehlung: erste Folge per 🖼 Vorschau ansehen "
                          "(und ggf. mit ▲▼ verschieben – wird gemerkt) oder "
                          "die Inhaltsprüfung nutzen (⋯ → „Folgen per Inhalt "
                          "prüfen“). Bei aktivierter Option läuft sie nach dem "
                          "Auto-Rip automatisch.", "DarkOrange")
                return

            from ..core.order_vote import (decide_order, adaptive_weights,
                                           load_feedback, uncertain_positions)
            # Stimmen fuer das spaetere Lern-Feedback merken (final geloeste
            # Reihenfolgen verfeinern die Gewichte kuenftiger Discs).
            self._last_methods = dict(methods)
            weights = adaptive_weights(
                load_feedback(cfg_mod.APP_DIR / "order_feedback.json"))
            res = decide_order(methods, cur, weights=weights)
            self._order_confidence = res["confidence"]
            self._order_vote_summary = dict(res)

            def _fmt(o):
                if has_mpls_titles:
                    return " → ".join(f"{p:05d}" for p in o)
                return " → ".join(f"T{p:02d}" for p in o)   # DVD: Titel-IDs

            if res["confidence"] == "bestaetigt":
                agree = ", ".join(res["agree"])
                share = int(round(res.get("weight_share", 0) * 100))
                families = int(res.get("n_families", 0) or 0)
                if res["matches_current"]:
                    # Ein bestätigter Disc-Konsens muss auch dann vor einer
                    # später eintreffenden schwächeren Laufzeit-Heuristik
                    # geschützt sein, wenn keine Umsortierung nötig war.
                    self._order_locked = True
                    self._remember_disc_order(verified=True)
                    self._log(f"✓ Reihenfolge bestätigt: {agree} stimmen überein "
                              f"({families} unabhängige Evidenzfamilien, "
                              f"{share}% korrelationsbegrenztes Stimmgewicht, "
                              "stabil beim Weglassen jeder Familie) – kein "
                              "Prüfen nötig.",
                              "DarkGreen")
                elif not getattr(self, "_order_locked", False) and res["best_order"]:
                    # Klare (gewichtete) Mehrheit weicht ab und Reihenfolge ist
                    # NICHT gesperrt -> automatisch auf den Konsens korrigieren.
                    if self._apply_vote_order(res["best_order"]):
                        self._order_locked = True
                        self._remember_disc_order(verified=True)
                        self._log(f"✓ Reihenfolge automatisch auf den Konsens von {agree} "
                                  f"korrigiert: {_fmt(res['best_order'])}.", "DarkGreen")
                    else:
                        self._log(f"⚠ Konsens {agree}: {_fmt(res['best_order'])} ließ sich nicht "
                                  f"anwenden – bitte prüfen.", "OrangeRed")
                else:
                    self._log(f"⚠ Aktuelle (gesperrte) Reihenfolge weicht vom Konsens ab! "
                              f"{agree}: {_fmt(res['best_order'])} – aktuell: {_fmt(cur)}. "
                              f"Bitte prüfen.", "OrangeRed")
            elif res["confidence"] == "wahrscheinlich":
                # Keine exakte Mehrheit, aber hohe Kern-Einigkeit (Kendall) ->
                # gewichteter Rang-Konsens (Borda). Vorsichtiger als 'bestaetigt':
                # anwenden ja (wenn nicht gesperrt), aber NICHT sperren/merken.
                pct = int(round(res.get("kendall", 0) * 100))
                if res.get("numeric_only"):
                    # Korrelations-Fall: die einigen Quellen bestaetigen sich
                    # nicht unabhaengig, sie folgen alle derselben Nummerierung.
                    if any(nm.startswith("DVD-") for nm in res.get("agree", [])):
                        # DVD: Titelfolge + Presswerk-Lage folgen beide dem
                        # Authoring – ob die Disc wirklich in Sendereihenfolge
                        # authoret wurde, kann nur der INHALT belegen.
                        self._log("ℹ Einigkeit stammt aus der DVD-Titelfolge "
                                  f"({', '.join(res.get('agree', []))}) – das belegt "
                                  "das Disc-Authoring, nicht die Sendereihenfolge. "
                                  "Im Zweifel erste Folge per 🖼 Vorschau ansehen "
                                  "oder die Inhaltsprüfung nutzen.", "DarkOrange")
                    else:
                        # Bei manchen BD-J-Discs sind Clip und bdpl nur einig,
                        # weil
                        # BEIDE nach Playlist-Nummer sortieren.
                        self._log("⚠ Einigkeit stammt nur aus Nummern-Quellen "
                                  f"({', '.join(res.get('agree', []))}) – bei Discs mit "
                                  "Java-Menü (BD-J) können die GEMEINSAM falsch liegen. "
                                  "Echte Reihenfolge holen: VLC-Menü → „🧭 Virtuelle "
                                  "Menüabfrage (geführt)…“ (jede Folge im Disc-Menü "
                                  "starten und einzeln bestätigen).",
                                  "DarkOrange")
                    # (Das VLC-Player-Experiment wurde entfernt – VLC kann
                    # keine Titel anwaehlen.) Stattdessen die INHALTS-Erkennung
                    # anbieten: sie identifiziert jede Folge am Dialog und ist
                    # der verlaessliche Weg bei ununterscheidbarer Struktur.
                    self._offer_content_check("nummern")
                if res["matches_current"]:
                    self._log(f"✓ Reihenfolge wahrscheinlich korrekt (Rang-Konsens aus "
                              f"{res['n_methods']} Methoden, {pct}% Übereinstimmung).",
                              "DarkGreen")
                elif not getattr(self, "_order_locked", False) and res["best_order"]:
                    if self._apply_vote_order(res["best_order"]):
                        self._log(f"≈ Wahrscheinlichste Reihenfolge gesetzt (Rang-Konsens, "
                                  f"{pct}% Übereinstimmung): {_fmt(res['best_order'])} – "
                                  f"im Zweifel kurz per Vorschau prüfen.", "DarkCyan")
                else:
                    self._log(f"ℹ Rang-Konsens ({pct}% Übereinstimmung) weicht von der "
                              f"gesperrten Reihenfolge ab: {_fmt(res['best_order'])} – "
                              f"aktuell: {_fmt(cur)}.", "DarkOrange")
            elif res["confidence"] == "unsicher":
                detail = "  ·  ".join(f"{n}: {_fmt(o)}" for n, o in methods.items())
                self._log(f"⚠ Reihenfolge unsicher – Methoden widersprechen sich deutlich. "
                          f"{detail}. Bitte per Vorschau/VLC prüfen.", "OrangeRed")
                if res.get("suggestion"):
                    self._log(f"   Wahrscheinlichster Kandidat (gewichteter Rang-Konsens): "
                              f"{_fmt(res['suggestion'])}", "DarkOrange")
                # Positionsgenau: oft ist nur ein Teil strittig – dann reicht
                # es, GENAU diese Folgen kurz per Vorschau zu pruefen.
                try:
                    upos = uncertain_positions(methods)
                    if upos and len(upos) < len(cur):
                        self._order_uncertain = list(upos)   # fuer die Ampel
                        pl = ", ".join(str(p) for p in upos)
                        self._log(f"   Uneinigkeit betrifft nur Position(en) {pl} "
                                  f"– nur diese Folge(n) kurz prüfen, der Rest "
                                  f"ist einstimmig.", "DarkOrange")
                except Exception:
                    pass
                # Struktur widerspruechlich -> Inhalts-Erkennung anbieten.
                self._offer_content_check("unsicher")
            elif methods:
                only = res["agree"][0] if res["agree"] else next(iter(methods))
                self._log(f"ℹ Reihenfolge nur durch eine Methode bestimmt ({only}) – nicht "
                          f"gegengeprüft. Im Zweifel kurz per Vorschau/VLC prüfen.", "DarkOrange")
        except Exception:
            pass

    def _diagnose_order(self):
        """Zeigt im Log, welche Reihenfolge jede unabhaengige Methode fuer die aktuelle
        Disc liefert (index.bdmv, Menue, Play-All, Body-Clip, First-Clip) plus Konsens –
        OHNE zu rippen. Laeuft im Hintergrund. Wirft nie."""
        root = RipperApp._active_bdmv_root(self)
        if not root:
            messagebox.showinfo(
                "Reihenfolge-Diagnose",
                "Keine sicher gebundene Blu-ray-Struktur verfügbar. "
                "Disc, ISO oder BDMV-Ordner bitte erneut scannen.")
            return
        expected_token = str(
            getattr(self, "_disc_source_fingerprint", "") or "")
        generation = int(getattr(self, "_disc_gen", 0) or 0)
        if re.fullmatch(
                r"bdmv3:[0-9a-f]{64}", expected_token) is None:
            return
        self._log("[Diagnose] Analysiere Disc-Reihenfolge (ohne Rippen)…", "DarkCyan")

        def _work():
            from ..core.diagnose import diagnose_disc
            ok, value, reason = _run_bdmv_operation_sealed(
                root, expected_token, lambda: diagnose_disc(root))
            lines = (value if ok else [
                "[Diagnose] Ergebnis verworfen – die gebundene Quelle "
                f"ist nicht mehr unverändert ({reason})."])

            def _done():
                if (generation != int(getattr(self, "_disc_gen", 0) or 0)
                        or str(getattr(
                            self, "_disc_source_fingerprint", "") or "")
                        != expected_token
                        or RipperApp._active_bdmv_root(self) != root):
                    return
                for line in lines:
                    self._log(line, "DarkCyan")
                if ok:
                    # Danach: kompletter Voting-Report der neuen Konsenslogik.
                    self.after(80, self._log_vote_report)

            self.after(0, _done)

        threading.Thread(target=_work, daemon=True).start()

    def _analyze_structure(self):
        """Struktur-Analyse (core/analyze.py, Pipeline Phase 1a): bildet Episoden-
        Kandidaten fuer die aktuelle Disc/ISO (Dauer-Prior, Duplikat-Aussonderung,
        Play-All-Erkennung, Segment-Maps) und schreibt disc_manifest.json +
        playlist_candidates.json nach output/<disc_id>/ – OHNE zu rippen.
        Laeuft im Hintergrund. Wirft nie."""
        root = RipperApp._active_bdmv_root(self)
        if not root:
            messagebox.showinfo(
                "Struktur-Analyse",
                "Keine sicher gebundene Blu-ray-Struktur verfügbar. "
                "Disc, ISO oder BDMV-Ordner bitte erneut scannen.")
            return
        expected_token = str(
            getattr(self, "_disc_source_fingerprint", "") or "")
        generation = int(getattr(self, "_disc_gen", 0) or 0)
        if re.fullmatch(
                r"bdmv3:[0-9a-f]{64}", expected_token) is None:
            return
        self._log("[Struktur] Bilde Episoden-Kandidaten (ohne Rippen)…", "DarkCyan")

        def _work():
            def _analyze_bound_source():
                from ..core import analyze as _analyze
                raw = (getattr(self, "_disc_name", "")
                       or Path(root).name or "DISC")
                disc_id = "".join(ch if ch.isalnum() or ch in "._- " else "_"
                                  for ch in str(raw)).strip() or "DISC"
                out_dir = cfg_mod.APP_DIR / "output" / disc_id
                # Erst ausschliesslich lesen. Artefakte duerfen erst NACH dem
                # abschliessenden Quell-Fingerprint geschrieben werden.
                res = _analyze.analyze_bdmv(
                    root, disc_id=disc_id, out_dir=None)
                return res, out_dir

            ok, value, reason = _run_bdmv_operation_sealed(
                root, expected_token, _analyze_bound_source)

            def _done():
                if (generation != int(getattr(self, "_disc_gen", 0) or 0)
                        or str(getattr(
                            self, "_disc_source_fingerprint", "") or "")
                        != expected_token
                        or RipperApp._active_bdmv_root(self) != root):
                    return
                if not ok:
                    lines = [
                        "[Struktur] Ergebnis verworfen – die gebundene Quelle "
                        f"ist nicht mehr unverändert ({reason})."]
                else:
                    try:
                        import json
                        from ..core import manifest as _manifest
                        res, out_dir = value
                        if res.get("ok"):
                            out_dir = Path(out_dir)
                            manifest_path = out_dir / "disc_manifest.json"
                            candidate_path = (
                                out_dir / "playlist_candidates.json")
                            errors = _manifest.save_disc_manifest(
                                res.get("manifest"), manifest_path)
                            res["errors"] += list(errors or ())
                            if not errors:
                                res["written"].append(str(manifest_path))
                            try:
                                _manifest.atomic_write_text(
                                    candidate_path,
                                    json.dumps(
                                        res.get("candidates"),
                                        ensure_ascii=False, indent=2))
                                stored = json.loads(candidate_path.read_text(
                                    encoding="utf-8"))
                                if stored != res.get("candidates"):
                                    raise ValueError(
                                        "Verifikation fehlgeschlagen")
                                res["written"].append(str(candidate_path))
                            except Exception as exc:
                                res["errors"].append(
                                    "playlist_candidates.json: "
                                    f"{type(exc).__name__}: {exc}")
                            res["ok"] = not res["errors"]
                    except Exception as exc:
                        res = {
                            "ok": False,
                            "errors": [
                                "Artefakt-Commit: "
                                f"{type(exc).__name__}: {exc}"],
                            "written": [],
                        }

                    lines = []
                    if not res.get("ok"):
                        lines += [
                            f"[Struktur] FEHLER: {e}"
                            for e in res.get("errors", ())]
                    else:
                        c = res["candidates"]

                        def _mins(s):
                            s = int(s or 0)
                            return f"{s // 60:d}:{s % 60:02d} min"

                        lines.append(
                            f"[Struktur] {len(c['episodes'])} Episoden-"
                            f"Kandidaten (in Disc-Reihenfolge):")
                        for i, p in enumerate(c["episodes"], 1):
                            lines.append(
                                f"   {i}. {p['playlist']}  "
                                f"{_mins(p['duration_s'])}  "
                                f"{p['chapters']} Kapitel  "
                                f"Segmente: {p['segment_map']}")
                        for p in c["play_all"]:
                            lines.append(
                                f"[Struktur] Play-All: {p['playlist']} "
                                f"({_mins(p['duration_s'])})")
                        for r in c["rejected"]:
                            if r["reason"] == "structural_playlist":
                                continue
                            extra = (
                                f" (behalten: {r['kept']})"
                                if r.get("kept") else "")
                            lines.append(
                                f"[Struktur] aussortiert: {r['playlist']} – "
                                f"{r['reason']}{extra}")
                        lines.append(
                            "[Struktur] Reihenfolge-Hypothese: "
                            f"{' → '.join(c['order'])} "
                            f"(Methode: {c['order_method']}, "
                            f"Konfidenz: {c['order_confidence']})")
                        lines.append(
                            "[Struktur] Hinweis: nur ORDNUNG, keine "
                            "Identitaet – welche Folge welche ist, klaert "
                            "erst die Content-ID.")
                        for note in c["notes"]:
                            lines.append(f"[Struktur] ! {note}")
                        for written in res["written"]:
                            lines.append(
                                f"[Struktur] geschrieben: {written}")
                for line in lines:
                    self._log(line, "DarkCyan")

            self.after(0, _done)

        threading.Thread(target=_work, daemon=True).start()

    def _log_vote_report(self):
        """Voller Reihenfolge-Report: jede Stimme mit (gelerntem) Gewicht und
        Reihenfolge, Konsens-Ergebnis und strittige Positionen – auf einen
        Blick nachvollziehbar, WARUM die Reihenfolge so ist. Wirft nie."""
        try:
            methods = self._compute_order_methods()
            if not methods:
                self._log("[Voting] Keine Reihenfolge-Stimmen verfügbar "
                          "(DVD/keine mpls oder Disc nicht bereitgestellt).",
                          "DarkOrange")
                return
            from ..core.order_vote import (decide_order, adaptive_weights,
                                           load_feedback, uncertain_positions,
                                           DEFAULT_WEIGHTS, EVIDENCE_FAMILIES)
            weights = adaptive_weights(
                load_feedback(cfg_mod.APP_DIR / "order_feedback.json"))
            cur = tuple(int(getattr(self._titles[tid], "mpls_nr", -1))
                        for tid in self._title_order
                        if tid in self._titles
                        and getattr(self._titles[tid], "has_mpls", False))
            dvd_mode = not cur
            if dvd_mode:
                # DVD-Modus: Stimmen/Reihenfolge laufen ueber Titel-IDs
                cur = tuple(tid for tid in self._title_order if tid in self._titles)
            res = decide_order(methods, cur, weights=weights)

            def _fmt(o):
                if dvd_mode:
                    return " → ".join(f"T{p:02d}" for p in o)
                return " → ".join(f"{p:05d}" for p in o)

            self._log(f"[Voting] {len(methods)} Stimmen für diese Disc:",
                      "DarkCyan")
            for name in sorted(methods,
                               key=lambda x: -weights.get(x, 1.0)):
                w = weights.get(name, 1.0)
                learned = ("*" if abs(w - DEFAULT_WEIGHTS.get(name, 1.0)) > 0.001
                           else "")
                family = EVIDENCE_FAMILIES.get(name, "unbekannt")
                self._log(f"   {name} (Familie {family}, Gewicht {w}{learned}): "
                          f"{_fmt(methods[name])}", "DarkCyan")
            pct = int(round(res.get("kendall", 0) * 100))
            family_text = (
                f"{int(res.get('n_families', 0) or 0)} Evidenzfamilien, "
                + ("Leave-one-family-out stabil" if res.get("family_stable")
                   else "nicht familien-stabil"))
            self._log(f"[Voting] Ergebnis: {res['confidence'].upper()} "
                      f"(Übereinstimmung {pct}%, Stimmgewicht "
                      f"{int(round(res.get('weight_share', 0) * 100))}%, "
                      f"{family_text}) – "
                      f"aktuell angewandt: {_fmt(cur) if cur else '–'}",
                      "DarkGreen" if res["confidence"] in ("bestaetigt",
                                                           "wahrscheinlich")
                      else "DarkOrange")
            upos = uncertain_positions(methods)
            if upos and cur and len(upos) < len(cur):
                self._log("   Strittige Position(en): "
                          + ", ".join(str(p) for p in upos)
                          + " – nur diese ggf. per Vorschau prüfen.",
                          "DarkOrange")
            if any(abs(weights.get(nm, 1.0) - DEFAULT_WEIGHTS.get(nm, 1.0)) > 0.001
                   for nm in methods):
                self._log("   (* = Gewicht durch Lern-Feedback deiner "
                          "gelösten Discs angepasst)", "Gray")
        except Exception:
            pass

    # ── Reihenfolge-Ampel (Titel-Ansicht) ────────────────────────────────────

    def _update_order_chip(self):
        """Zeigt das Konsens-Ergebnis (bestätigt / wahrscheinlich / unsicher /
        ungeprüft) als Ampel-Chip in der Titel-Ansicht, samt strittiger
        Positionen und passender Aktions-Knöpfe. Wirft nie."""
        row = getattr(self, "_order_status_row", None)
        if row is None:
            return
        try:
            conf  = getattr(self, "_order_confidence", "ungeprueft")
            human = bool(getattr(self, "_disc_human_confirmed", False))
            up    = tuple(getattr(self, "_order_uncertain", None) or ())
            summary = dict(getattr(self, "_order_vote_summary", {}) or {})
            families = max(0, int(summary.get("n_families", 0) or 0))
            stable = bool(summary.get("family_stable", False))
            numeric_only = bool(summary.get("numeric_only", False))
            show  = (self._mode.get() in ("Serie", "Anime")
                     and len(self._title_order) >= 2)
            state = (show, conf, human, up, families, stable, numeric_only)
            if state == getattr(self, "_order_chip_state", None):
                return                        # nichts geaendert -> kein Layout-Zappeln
            self._order_chip_state = state
            if not show:
                row.pack_forget()
                return
            if human:
                txt, fg, bg = ("✓ Reihenfolge bestätigt",
                               ultra_theme.C_SUCCESS_INK, C_SUCCESS_SOFT)
                detail = "Diese Reihenfolge wurde von dir manuell bestätigt."
            elif conf == "bestaetigt":
                txt, fg, bg = ("✓ Reihenfolge bestätigt",
                               ultra_theme.C_SUCCESS_INK, C_SUCCESS_SOFT)
                detail = (f"{families} unabhängige Evidenzfamilien · "
                          "stabil, wenn jede Familie einzeln weggelassen wird"
                          if stable else
                          f"{families} unabhängige Evidenzfamilien stimmen überein")
            elif conf == "wahrscheinlich":
                txt, fg, bg = ("≈ Reihenfolge wahrscheinlich korrekt",
                               C_ACCENT_INK, C_ACCENT_SOFT)
                if numeric_only:
                    detail = ("Die Einigkeit stammt aus korrelierten Nummernquellen; "
                              "eine Inhalts- oder Menüprüfung bleibt sinnvoll.")
                else:
                    detail = (f"{families} Evidenzfamilien liefern einen guten "
                              "Kandidaten, aber noch keine stabile Bestätigung.")
            elif conf == "unsicher":
                txt = "⚠ Reihenfolge unsicher"
                if up:
                    txt += " – strittig: Folge " + ", ".join(str(p) for p in up)
                fg, bg = C_WARN_TX, C_WARN_BG
                detail = ("Die unabhängigen Belege widersprechen sich. Bitte nur "
                          "die markierten Folgen prüfen oder manuell festlegen.")
            else:
                txt, fg, bg = "· Reihenfolge ungeprüft", C_INK2, C_CARD2
                detail = "Noch nicht genug belastbare Belege für eine Aussage."
            self._order_chip.configure(text=f"  {txt}  ",
                                       text_color=fg, fg_color=bg)
            self._order_chip_detail.configure(text=detail)
            for b in (self._btn_chk_preview, self._btn_chk_content,
                      self._btn_chk_vote):
                b.pack_forget()
            if not human and conf in ("unsicher", "ungeprueft"):
                self._btn_chk_preview.pack(side="left", padx=(10, 0))
                self._btn_chk_content.pack(side="left", padx=(6, 0))
            self._btn_chk_vote.pack(side="left", padx=(10, 0))
            row.pack(fill="x", padx=ultra_theme.S_24,
                     pady=(ultra_theme.S_12, ultra_theme.S_4),
                     before=self._sticky_inner)
        except Exception:
            pass

    def _preview_uncertain(self):
        """Ampel-Aktion: springt zur ersten STRITTIGEN Folge (sonst zur
        ersten) und öffnet die Vorschau – der schnellste Weg, eine unsichere
        Reihenfolge selbst zu verifizieren. Wirft nie."""
        try:
            vals = list(self._cb_title.cget("values"))
            if not vals:
                return
            up = [p for p in (getattr(self, "_order_uncertain", None) or [])
                  if 1 <= p <= len(vals)]
            pos = up[0] if up else 1
            self._cb_title.set(vals[pos - 1])
            self._on_title_change(vals[pos - 1])
            self._preview_thumb()
        except Exception:
            pass

    def _show_vote_report_view(self):
        """Ampel-Aktion „Warum?": voller Voting-Report ins Protokoll und
        dorthin springen (das Protokoll wohnt in der Aktiver-Rip-Ansicht)."""
        try:
            self._log_vote_report()
            self._show_view("ripping")
        except Exception:
            pass

    def _populate_titles(self, titles: list[TitleInfo]):
        """Füllt die Titel-Combobox."""
        ep   = self._ep_value()
        mode = self._mode.get()
        # Für Film: längste Laufzeit = Hauptfilm; deutlich kürzere = Extra (Kennzeichnung)
        main_dur = 0
        if mode == "Film" and titles:
            main_dur = max((getattr(t, "duration_secs", 0) or 0) for t in titles)
        vals = []
        for i, t in enumerate(titles):
            dur  = t.duration or "?"
            size = format_size(t.size_bytes)
            ep_suffix = ""
            if mode in ("Serie", "Anime"):
                ep_nr = ep + i
                ep_suffix = f"  E{ep_nr:02d}"
                # Episodentitel aus TMDB
                if ep_nr in self._ep_titles:
                    ep_suffix += f" – {self._ep_titles[ep_nr]}"
            elif mode == "Film" and main_dur > 0:
                d = getattr(t, "duration_secs", 0) or 0
                if d >= 0.95 * main_dur:
                    ep_suffix = "  ◀ Hauptfilm"
                elif d < 0.5 * main_dur:
                    ep_suffix = "  (Extra)"
            vals.append(f"[{i+1}]  {dur}  {size}  {t.mpls_nr:05d}.mpls{ep_suffix}")
        self._cb_title.configure(
            values=vals,
            localize_values={
                value for value in vals
                if value.rstrip().endswith("◀ Hauptfilm")})
        if vals:
            self._cb_title.set(vals[0])
        self._refresh_title_overview()

    def _refresh_title_overview(self):
        """Baut die interaktive Titel-Übersicht neu: Folgen (anklickbar) plus
        Extras mit Inline-Namensfeld. Liest _title_order (Folgen) und
        _extras_order (Extras) direkt. Wirft nie."""
        box = getattr(self, "_title_overview", None)
        if box is None:
            return
        try:
            for w in box.winfo_children():
                w.destroy()
            eps = [t for t in self._title_order if t in self._titles]
            extras = [t for t in getattr(self, "_extras_order", [])
                      if t in self._titles]
            if not eps and not extras:
                ctk.CTkLabel(box, text="Noch keine Titel – erst „Titel einlesen“.",
                             text_color=C_MUTED, font=ultra.ui(11)).pack(
                                 anchor="w", padx=10, pady=8)
                return
            mode = self._mode.get()
            ep0 = self._ep_value()
            # aktuell im Dropdown gewaehlter Index (fuer die Markierung)
            try:
                cur_idx = list(self._cb_title.cget("values")).index(
                    self._cb_title.get())
            except Exception:
                cur_idx = -1
            from ..core.config import load_extra_names
            sig = self._extra_names_key()
            saved = load_extra_names().get(sig, {}) if sig else {}

            for i, tid in enumerate(eps):
                t = self._titles[tid]
                mpls = int(getattr(t, "mpls_nr", 0) or 0)
                sel = (i == cur_idx)
                row = ctk.CTkFrame(box, corner_radius=8,
                                   fg_color=C_ACCENT_SOFT if sel else C_CARD2)
                row.pack(fill="x", padx=4, pady=2)
                role = ""
                if mode in ("Serie", "Anime"):
                    epn = ep0 + i
                    role = f"E{epn:02d}"
                    if epn in self._ep_titles:
                        role += f" · {self._ep_titles[epn]}"
                elif mode == "Film":
                    role = "◀ Hauptfilm" if i == 0 else ""
                left = f"{i+1:>2}.  {t.duration or '?'}  ·  {mpls:05d}.mpls"
                ultra.UltraButton(
                    row, variant="subtle", text=left, anchor="w", height=32,
                    text_color=C_ACCENT_INK if sel else C_INK,
                    font=ultra.mono(11),
                    command=lambda ix=i: self._overview_select(ix)
                ).pack(side="left", fill="x", expand=True, padx=(4, 0))
                if role:
                    ctk.CTkLabel(row, text=role, font=ultra.ui(11, "bold"),
                                 text_color=C_ACCENT_INK).pack(side="right",
                                                               padx=10)

            if extras:
                ctk.CTkLabel(box, text=letterspace("EXTRAS – NAME EINTRAGEN"),
                             font=ultra.ui(9, "bold"), text_color=C_MUTED,
                             anchor="w").pack(anchor="w", padx=10, pady=(8, 2))
                for tid in extras:
                    t = self._titles[tid]
                    mpls = int(getattr(t, "mpls_nr", 0) or 0)
                    row = ctk.CTkFrame(box, fg_color=C_CARD2, corner_radius=8)
                    row.pack(fill="x", padx=4, pady=2)
                    ctk.CTkLabel(row, text=f"{t.duration or '?'}  ·  {mpls:05d}",
                                 width=140, anchor="w", font=ultra.mono(11),
                                 text_color=C_INK2).pack(side="left",
                                                         padx=(10, 6), pady=6)
                    var = ctk.StringVar(value=saved.get(str(mpls), ""))
                    e = ultra.text_field(
                        row, textvariable=var,
                        placeholder_text="z. B. Making-of…",
                        height=ultra_theme.CONTROL_HEIGHT_MD,
                        font=ultra.caption_font())
                    e.pack(side="left", fill="x", expand=True, padx=(0, 6))
                    e.bind("<FocusOut>",
                           lambda ev, m=mpls, v=var: self._save_one_extra_name(m, v.get()))
                    e.bind("<Return>",
                           lambda ev, m=mpls, v=var: self._save_one_extra_name(m, v.get()))
                    ultra.UltraButton(
                        row, variant="subtle", text="🖼", width=34,
                        height=32, corner_radius=7,
                        command=lambda ti=tid: self._preview_extra(ti)
                    ).pack(side="right", padx=(0, 8))
        except Exception:
            pass

    def _overview_select(self, idx):
        """Klick auf eine Folge in der Übersicht: wählt sie (über dieselbe
        Logik wie das Dropdown) und markiert die Zeile. Wirft nie."""
        try:
            vals = list(self._cb_title.cget("values"))
            if 0 <= idx < len(vals):
                self._cb_title.set(vals[idx])
                self._on_title_change(vals[idx])
            self._refresh_title_overview()
        except Exception:
            pass

    def _save_one_extra_name(self, mpls, name):
        """Speichert EINEN Extra-Namen (pro Disc, per mpls). Wirft nie."""
        try:
            from ..core.config import load_extra_names, save_extra_names
            sig = self._extra_names_key()
            if not sig or not mpls:
                return
            store = load_extra_names()
            d = dict(store.get(sig, {}))
            nm = (name or "").strip()
            if nm:
                d[str(int(mpls))] = nm
            else:
                d.pop(str(int(mpls)), None)
            if d:
                store[sig] = d
            else:
                store.pop(sig, None)
            save_extra_names(store)
        except Exception:
            pass

    def _preview_extra(self, tid):
        """🖼 in der Extra-Zeile: Vorschaubild dieses Extras (zum Erkennen,
        was es ist, bevor man den Namen einträgt). Wirft nie."""
        try:
            self._select_title(tid)
            self._preview_thumb()
        except Exception:
            pass

    def _on_title_change(self, choice: str):
        """Reagiert auf Titelauswahl in der Combobox."""
        vals = self._cb_title.cget("values")
        if not vals or choice not in vals:
            return
        idx = vals.index(choice)
        if 0 <= idx < len(self._title_order):
            self._select_title(self._title_order[idx])

        # Bei Serie/Anime: Episode aus Combobox-Text lesen und _ep setzen
        # Format: "[1]  0:23:42  4.5 GB  00009.mpls  E03 – Titel"
        if self._mode.get() in ("Serie", "Anime"):
            import re
            m = re.search(r'\bE(\d+)\b', choice)
            if m:
                ep_num = int(m.group(1))
                # _ep setzen löst automatisch _update_ep_title() + _update_preview() aus
                self._ep.set(ep_num)

    def _select_title(self, tid: int):
        """Wählt einen Titel aus und befüllt Audio/Sub-Listboxen."""
        t = self._titles.get(tid)
        if not t:
            return

        audio_s = sorted(get_audio_streams(t), key=lambda s: s.sid)
        sub_s   = sorted(get_subtitle_streams(t), key=lambda s: s.sid)
        self._audio_streams = audio_s
        self._sub_streams   = sub_s

        # Auto-Auswahl ermitteln.
        # Vorrang: 1) Auswahl aus dieser Sitzung (über Episoden hinweg),
        #          2) zuletzt genutzte Sprachen aus der Config (sitzungsübergreifend),
        #          3) Standard (beste deutsche + englische Spur / deutsche Untertitel).
        if self._saved_audio_labels is not None:
            auto_a_idx = {i for i, s in enumerate(audio_s) if s.label in self._saved_audio_labels}
            # Rückfall über die SPRACHE: Labels können je Titel abweichen
            # (Bitrate/Default-Flag/„deu" vs. „ger"). Ohne diesen Rückfall fiel
            # die Spur still weg -> MKV ohne Ton (siehe docs/decisions.md D-012).
            if not auto_a_idx and getattr(self, "_saved_audio_langs", None):
                for lang in self._saved_audio_langs:
                    bi = _best_stream(audio_s, {lang}, AUDIO_PRIO)
                    if bi is not None:
                        auto_a_idx.add(bi)
        else:
            last_a = [l for l in self._cfg.get("LastAudioLangs", "").split(",") if l]
            auto_a_idx = set()
            for lang in last_a:                       # beste Spur je gemerkter Sprache
                bi = _best_stream(audio_s, {lang}, AUDIO_PRIO)
                if bi is not None:
                    auto_a_idx.add(bi)
            if not auto_a_idx:                        # Fallback: Standard
                auto_a_idx = set(auto_select_audio(audio_s, GERMAN_CODES, ENGLISH_CODES, AUDIO_PRIO))

        if self._saved_sub_labels is not None:
            auto_s_idx = {i for i, s in enumerate(sub_s) if s.label in self._saved_sub_labels}
            if not auto_s_idx and getattr(self, "_saved_sub_langs", None):
                auto_s_idx = {i for i, s in enumerate(sub_s)
                              if s.lang in self._saved_sub_langs}
        else:
            last_s = [l for l in self._cfg.get("LastSubLangs", "").split(",") if l]
            if last_s:                                # alle Untertitel der gemerkten Sprachen
                auto_s_idx = {i for i, s in enumerate(sub_s) if s.lang in last_s}
            else:
                auto_s_idx = set(auto_select_subs(sub_s, GERMAN_CODES))

        # Audio-Checkboxen neu aufbauen
        for w in self._audio_scroll.winfo_children():
            w.destroy()
        self._audio_checks = []
        for i, s in enumerate(audio_s):
            var = ctk.BooleanVar(value=(i in auto_a_idx))
            label = s.label or f"Spur {s.sid}"
            cb = ctk.CTkCheckBox(self._audio_scroll, text=label, variable=var,
                                  localize=not bool(s.label),
                                  font=ultra.caption_font(),
                                  checkbox_width=ultra_theme.TARGET_MIN,
                                  checkbox_height=ultra_theme.TARGET_MIN)
            cb.pack(anchor="w", padx=4, pady=1)
            self._audio_checks.append(var)
        if not audio_s:
            ctk.CTkLabel(self._audio_scroll,
                         text="Keine Audiospuren auf diesem Titel gefunden.",
                         font=ultra.caption_font(),
                         text_color=C_MUTED).pack(anchor="w", padx=6, pady=6)

        # Untertitel-Checkboxen neu aufbauen
        for w in self._sub_scroll.winfo_children():
            w.destroy()
        self._sub_checks = []
        for i, s in enumerate(sub_s):
            var = ctk.BooleanVar(value=(i in auto_s_idx))
            label = s.label or f"Spur {s.sid}"
            cb = ctk.CTkCheckBox(self._sub_scroll, text=label, variable=var,
                                  localize=not bool(s.label),
                                  font=ultra.caption_font(),
                                  checkbox_width=ultra_theme.TARGET_MIN,
                                  checkbox_height=ultra_theme.TARGET_MIN)
            cb.pack(anchor="w", padx=4, pady=1)
            self._sub_checks.append(var)
        if not sub_s:
            ctk.CTkLabel(self._sub_scroll,
                         text="Keine Untertitel auf diesem Titel gefunden.",
                         font=ultra.caption_font(),
                         text_color=C_MUTED).pack(anchor="w", padx=6, pady=6)
            # Einmalige Diagnose je Titel: was meldet MakeMKV wirklich?
            # (Hilft, falls eine exotische Lokalisierung/Codec-Kennung die
            # Erkennung umgeht – dann bitte die Log-Zeile melden.)
            try:
                if not hasattr(self, "_sub_diag_logged"):
                    self._sub_diag_logged = set()
                if tid not in self._sub_diag_logged:
                    self._sub_diag_logged.add(tid)
                    others = [st for st in t.streams.values()
                              if st not in audio_s
                              and getattr(st, "type_code", 0) != 6201
                              and "video" not in st.type_name.lower()]
                    if others:
                        kinds = ", ".join(sorted(
                            f"{getattr(st, 'type_code', 0) or '?'}|"
                            f"{st.type_name or st.codec_id or st.codec or '?'}"
                            for st in others))
                        self._log(f"[Spuren] Titel {tid}: keine Untertitel erkannt, aber "
                                  f"unklassifizierte Streams vorhanden: {kinds}", "Gray")
                    else:
                        self._log(f"[Spuren] Titel {tid}: MakeMKV meldet für diesen Titel "
                                  f"tatsächlich keine Untertitel-Streams (die Disc führt "
                                  f"ihre Untertitel evtl. nur über andere Playlists).",
                                  "Gray")
            except Exception:
                pass

        # Mausrad-Isolation auf die NEU erzeugten Checkboxen erneut binden
        # (sonst scrollt die Seite mit, sobald man ueber den Sprachlisten dreht)
        try:
            ultra.isolate_wheel(self._audio_scroll)
            ultra.isolate_wheel(self._sub_scroll)
        except Exception:
            pass

    def _on_mode_change(self):
        """Film/Serie/Anime-Modus wechseln."""
        mode = self._mode.get()
        # Antworten und bereits offene Picker des vorherigen Metadatenmodus
        # dürfen den neuen Modus nicht nachträglich überschreiben.
        RipperApp._invalidate_tmdb_requests(self)
        self._anilist_gen = int(
            getattr(self, "_anilist_gen", 0) or 0) + 1
        self._anime_enrich_running = False
        try:
            # Expliziter Textindikator: Der aktive Zustand bleibt auch dann
            # eindeutig, wenn Segmentflaechen/Farben nicht wahrgenommen werden.
            self._mode_state_label.configure(
                text=f"  ✓ Ausgewählt: {mode}  ")
        except Exception:
            pass
        is_serie = mode in ("Serie", "Anime")
        # Serie-Felder ein/ausblenden
        if is_serie:
            self._serie_frame.pack(side="left", padx=(16, 0))
            self._lbl_ep_title.grid()
            self._ep_title_row.grid()
        else:
            self._serie_frame.pack_forget()
            self._lbl_ep_title.grid_remove()
            self._ep_title_row.grid_remove()
        # Button zwischen TMDB (Film/Serie) und AniList (Anime) wechseln
        if mode == "Anime":
            self._btn_tmdb_film.configure(
                text="🔍 AniList",
                fg_color=C_TEAL, hover_color=C_TEAL_H,
                text_color=ultra_theme.C_ON_ACCENT, border_width=0,
                command=self._fetch_anilist,
            )
        else:
            self._btn_tmdb_film.configure(
                text="🔍 TMDB-Suche",
                fg_color=C_BLUE, hover_color=C_BLUE_H,
                text_color=ultra_theme.C_ON_ACCENT, border_width=0,
                command=self._fetch_tmdb_film,
            )
        if self._titles:
            # Volle Sortier-/Auto-Reihenfolge-Kette anwenden (gemerkt → Play-All →
            # HDMV-Menü → Clip), damit auch ein Moduswechsel die korrekte
            # Episodenreihenfolge bekommt – nicht nur die naive mpls-Sortierung.
            self._rebuild_title_list()
        self._update_preview()

    # ── TMDB ─────────────────────────────────────────────────────────────────

    def _invalidate_tmdb_requests(self):
        """Bricht alte Requests ab und macht bereits gequeue-te Antworten alt."""
        try:
            old = getattr(self, "_tmdb", None)
            if old is not None:
                old.cancel()
        except Exception:
            pass
        self._tmdb_gen = int(getattr(self, "_tmdb_gen", 0) or 0) + 1
        return self._tmdb_gen

    def _replace_tmdb_fetcher(self, api_key):
        """Alte Suche abbrechen und eine neue Ergebnis-Generation beginnen."""
        RipperApp._invalidate_tmdb_requests(self)
        self._tmdb = TmdbFetcher(api_key or "")
        return self._tmdb, self._tmdb_gen

    def _tmdb_dispatch(self, generation, callback, *args):
        """TMDB-Callback sicher in Tk ausführen; alte Antworten verwerfen."""
        try:
            def _deliver():
                if generation == getattr(self, "_tmdb_gen", -1):
                    callback(*args)
            self.after(0, _deliver)
        except Exception:
            pass

    def _disc_dispatch(self, generation, callback, *args):
        """GUI-Dispatch fuer alle Antworten, die genau zu einer Disc gehoeren."""
        try:
            def _deliver():
                if generation == getattr(self, "_disc_gen", -1):
                    callback(*args)
            self.after(0, _deliver)
        except Exception:
            pass

    def _fetch_tmdb_film(self):
        key  = self._cfg.get("TmdbApiKey", "")
        name = self._txt_name.get().strip()
        if not key:
            messagebox.showinfo(
                "TMDB API-Key fehlt",
                "Bitte zuerst den TMDB API-Key in den Einstellungen eintragen.\n\n"
                "Die Einstellungen öffnen sich jetzt automatisch."
            )
            self._show_settings()
            return
        if not name:
            messagebox.showwarning("TMDB", "Kein Name eingegeben.")
            return
        self._lbl_tmdb_status.configure(text="Suche...", text_color=C_ORANGE)
        fetcher, generation = self._replace_tmdb_fetcher(key)
        fetcher.fetch_movie_async(
            strip_disc_markers(name), self._txt_year.get().strip(),
            on_success=lambda result, details: self._tmdb_dispatch(
                generation, self._on_tmdb_film_ok, result, details),
            on_error=lambda error: self._tmdb_dispatch(
                generation, self._on_tmdb_error, error),
        )

    def _on_tmdb_film_ok(self, result, details):
        meta = build_metadata_dict(result, details, "Film")
        self._tmdb_meta = meta
        self.after(0, lambda: self._apply_tmdb_meta(meta))

    def _fetch_tmdb_series(self, auto: bool = False):
        key  = self._cfg.get("TmdbApiKey", "")
        name = self._txt_name.get().strip()
        if not key:
            if auto:
                self._log("[TMDB] Kein API-Key – Serien-Erkennung übersprungen.", "Orange")
                return
            messagebox.showinfo(
                "TMDB API-Key fehlt",
                "Bitte zuerst den TMDB API-Key in den Einstellungen eintragen.\n\n"
                "Die Einstellungen öffnen sich jetzt automatisch."
            )
            self._show_settings()
            return
        if not name:
            if auto:
                return
            messagebox.showwarning("TMDB", "Kein Serienname eingegeben.")
            return
        self._lbl_tmdb_status.configure(text="Suche Serie…", text_color=C_ORANGE)
        fetcher, generation = self._replace_tmdb_fetcher(key)
        fetcher.fetch_series_results_async(
            strip_disc_markers(name), self._txt_year.get().strip(),
            on_results=lambda results: self._tmdb_dispatch(
                generation, self._show_series_picker, results, auto),
            on_error=lambda error: self._tmdb_dispatch(
                generation, self._on_tmdb_error, error),
        )

    def _best_series_match(self, results: list):
        """Wählt aus mehreren TMDB-Serien-Treffern den plausibelsten – nach
        Namens-Gleichheit, Jahr und TMDB-Relevanz (Reihenfolge/Popularität).
        Gibt das beste Ergebnis-Dict zurück. Wirft nie."""
        try:
            import re
            def _norm(s):
                return re.sub(r'[^a-z0-9]', '', (s or '').lower())
            nname = _norm(strip_disc_markers(self._txt_name.get().strip()))
            year  = self._txt_year.get().strip()
            best, best_score = results[0], -1.0
            for i, r in enumerate(results):
                title  = r.get("name") or ""
                otitle = r.get("original_name") or ""
                ry     = (r.get("first_air_date") or "")[:4]
                score  = 0.0
                if nname and (_norm(title) == nname or _norm(otitle) == nname):
                    score += 100                          # exakter Namenstreffer
                elif nname and (nname in _norm(title) or _norm(title) in nname):
                    score += 40                           # teilweiser Treffer
                if year and ry == year:
                    score += 30                           # Jahr passt
                score += max(0, 12 - i)                   # TMDB-Relevanz (Reihenfolge)
                score += min(20.0, float(r.get("popularity") or 0) / 50.0)
                if score > best_score:
                    best, best_score = r, score
            return best
        except Exception:
            return results[0] if results else None

    def _show_series_picker(self, results: list, auto: bool = False):
        """Auswahl-Dialog für mehrere TMDB-Serien-Treffer. Im Auto-Modus (auto=True)
        wird ohne Dialog automatisch die beste Übereinstimmung gewählt."""
        if not results:
            self._lbl_tmdb_status.configure(
                text="Serie nicht gefunden.",
                text_color=ultra_theme.C_DANGER_INK)
            if auto:
                self._log("[TMDB] Serie nicht gefunden – bitte Name prüfen und 'TMDB-Suche' nutzen.",
                          "Orange")
            return
        if len(results) == 1:
            self._load_series_episodes(results[0])
            return
        if auto:
            best = self._best_series_match(results)
            if best is not None:
                title = best.get("name") or best.get("original_name") or "?"
                yr    = (best.get("first_air_date") or "")[:4]
                self._log(f"[TMDB] Serie automatisch erkannt: {title} ({yr}) – aus "
                          f"{len(results)} Treffern. Falls falsch: Knopf 'TMDB-Suche'.",
                          "DarkGreen")
                self._load_series_episodes(best)
                return

        win = ctk.CTkToplevel(self)
        win.title("Serie auswählen")
        win.geometry("540x420")
        win.grab_set()
        win.lift()

        ctk.CTkLabel(win, text="Welche Serie ist gemeint?",
                     font=ultra.subtitle()).pack(pady=(14, 6))

        scroll = ctk.CTkScrollableFrame(win, height=280)
        scroll.pack(fill="both", expand=True, padx=12, pady=6)

        picker_disc_generation = int(
            getattr(self, "_disc_gen", 0) or 0)
        picker_request_generation = int(
            getattr(self, "_tmdb_gen", 0) or 0)

        def _pick(r):
            win.destroy()
            if not _metadata_picker_context_is_current(
                    self, picker_disc_generation,
                    picker_request_generation, "_tmdb_gen", "Serie"):
                self._log(
                    "[TMDB] Alte Auswahl verworfen – Disc, Modus oder "
                    "Suchanfrage hat sich geändert.", "DarkOrange")
                messagebox.showinfo(
                    "TMDB-Auswahl veraltet",
                    "Disc, Modus oder Suchanfrage hat sich seit dem Öffnen "
                    "geändert. Bitte die Suche erneut öffnen.")
                return
            self._load_series_episodes(
                r,
                expected_disc_generation=picker_disc_generation,
                expected_request_generation=picker_request_generation)

        for r in results:
            title    = r.get("name") or r.get("original_name") or "?"
            year_raw = (r.get("first_air_date") or "")[:4]
            overview = (r.get("overview") or "")[:100]
            label    = f"{title}  ({year_raw})"
            if overview:
                label += f"\n  {overview}"
            btn = ultra.UltraButton(
                scroll, variant="secondary", text=label, anchor="w", height=50,
                localize=False,
                command=lambda rv=r: _pick(rv),
            )
            btn.pack(fill="x", pady=3, padx=4)

        ultra.ghost_button(win, "Abbrechen", win.destroy, width=120).pack(pady=8)
        win.bind("<Escape>", lambda _event: win.destroy())

    def _load_series_episodes(
            self, tv_result: dict, *,
            expected_disc_generation=None,
            expected_request_generation=None):
        """Lädt Episodentitel für eine ausgewählte Serie."""
        if ((expected_disc_generation is not None
                or expected_request_generation is not None)
                and not _metadata_picker_context_is_current(
                    self, expected_disc_generation,
                    expected_request_generation, "_tmdb_gen", "Serie")):
            return False
        season = int(self._staffel.get() or "1")
        self._lbl_tmdb_status.configure(
            text=f"Lade Staffel {season}…", text_color=C_ORANGE)
        generation = getattr(self, "_tmdb_gen", 0)
        fetcher = self._tmdb
        fetcher.fetch_series_episodes_async(
            tv_result, season,
            on_success=lambda result, details, season_data, eps, runtimes:
                self._tmdb_dispatch(generation, self._on_tmdb_series_ok,
                                    result, details, season_data, eps, runtimes),
            on_error=lambda error: self._tmdb_dispatch(
                generation, self._on_tmdb_error, error),
        )

    def _on_tmdb_series_ok(self, result, details, season_data, eps, runtimes):
        self._ep_titles   = eps
        self._ep_runtimes = runtimes
        # Volltexte behalten: kurze Episodentitel allein unterscheiden Folgen
        # kaum. Dialog-/Transkript-Matching braucht Titel + Inhaltsangabe.
        self._ep_texts = {}
        try:
            for item in (season_data or {}).get("episodes", []) or []:
                number = int(item.get("episode_number", 0) or 0)
                if number <= 0:
                    continue
                title = str(item.get("name") or eps.get(number) or "").strip()
                overview = str(item.get("overview") or "").strip()
                text = " — ".join(part for part in (title, overview) if part)
                if text:
                    self._ep_texts[number] = text
        except Exception:
            self._ep_texts = {}
        # Sende-Reihenfolge sichern (für den DVD-Reihenfolge-Umschalter) und
        # DVD-Reihenfolge (falls vorhanden) im Hintergrund nachladen.
        self._ep_titles_aired   = dict(eps)
        self._ep_runtimes_aired = dict(runtimes)
        # DVD-Order-Präferenz über mehrere Discs DERSELBEN Serie beibehalten:
        # gleiche TMDB-Serie -> zuvor gewählte DVD-Order wieder aktivieren;
        # andere Serie -> Präferenz zurücksetzen (Sende-Reihenfolge).
        tv_id = result.get("id")
        same_series = (tv_id is not None
                       and tv_id == getattr(self, "_dvd_order_series_id", None))
        if not same_series:
            self._dvd_order_pref = False
        self._dvd_order_series_id = tv_id
        self._dvd_order_active = bool(getattr(self, "_dvd_order_pref", False))
        try:
            if tv_id and getattr(self, "_tmdb", None):
                generation = getattr(self, "_tmdb_gen", 0)
                self._tmdb.fetch_dvd_order_async(
                    tv_id,
                    on_success=lambda order: self._tmdb_dispatch(
                        generation, self._on_dvd_order, order),
                    on_error=lambda error: self._tmdb_dispatch(
                        generation, self._log,
                        f"[TMDB] DVD-Reihenfolge nicht abrufbar: {error}", "Gray"),
                )
        except Exception:
            pass
        meta = build_metadata_dict(result, details, "Serie")
        if not details:
            # Detail-Abruf (Genre/Regie/Schauspieler/Studio/Land) kam nicht an –
            # NICHT stumm bleiben, sonst wirken Serien-Details "verschwunden".
            self._log("[TMDB] Hinweis: Der Detail-Abruf (Genre, Schauspieler, "
                      "Studio, …) lieferte nichts – Details unvollständig. "
                      "🔍 TMDB-Suche einfach erneut ausführen.", "DarkOrange")
        self._tmdb_meta = meta
        self.after(0, lambda: self._apply_tmdb_meta(meta, eps))

    def _on_dvd_order(self, order):
        """Übernimmt die im Hintergrund geholte DVD-Reihenfolge (oder None). Schaltet
        nichts automatisch um – meldet nur, dass sie verfügbar ist (Menü-Umschalter).
        Ist die DVD-Reihenfolge bereits aktiv (Disc-Wechsel), wird sie neu angewandt."""
        try:
            self._dvd_order = order or None
            if not self._dvd_order:
                return
            n = len(self._dvd_order)
            if self._dvd_order_active:
                self._log(f"[TMDB] DVD-Reihenfolge ({n} Folgen) für diese Serie übernommen "
                          f"(über Disc-Wechsel beibehalten).", "DarkCyan")
                self._apply_active_episode_set()
            elif self._maybe_auto_dvd_order():
                pass   # automatisch umgeschaltet (Laufzeiten passen klar besser)
            else:
                self._log(f"[TMDB] DVD-Reihenfolge verfügbar ({n} Folgen) – falls die "
                          f"Disc in DVD-Reihenfolge produziert ist: Menü „VLC/Reihenfolge“ "
                          f"→ „DVD-Reihenfolge (TMDB) verwenden“.", "DarkCyan")
        except Exception:
            pass

    def _maybe_auto_dvd_order(self) -> bool:
        """Schaltet automatisch auf DVD-Reihenfolge, wenn deren Episodenlaufzeiten
        DEUTLICH besser zu den Disc-Titeln passen als die Sende-Reihenfolge. Nur wenn
        AutoDvdOrder aktiv ist und beide Laufzeit-Mengen vollstaendig vorliegen. Gibt
        True zurueck, wenn umgeschaltet wurde. Konservativ; wirft nie."""
        try:
            if str(self._cfg.get("AutoDvdOrder", "1")) not in ("1", "true", "True"):
                return False
            if self._mode.get() != "Serie" or not self._dvd_order:
                return False
            ep_tids = [tid for tid in self._title_order if tid in self._titles]
            durs = [int(getattr(self._titles[t], "duration_secs", 0) or 0) for t in ep_tids]
            durs = [d for d in durs if d > 0]
            n = len(durs)
            if n < 2:
                return False
            start = int(self._ep_value())
            window = range(start, start + n)
            aired_rts = [self._ep_runtimes_aired.get(e) for e in window]
            _dvd_titles, dvd_runtimes = self._build_dvd_episode_dicts()
            dvd_rts = [dvd_runtimes.get(e) for e in window]
            if any(r is None for r in aired_rts) or any(r is None for r in dvd_rts):
                return False   # ohne vollstaendige Laufzeiten kein verlaesslicher Vergleich
            from ..core.ep_match import runtime_fit_cost
            aired_fit = runtime_fit_cost(durs, aired_rts)
            dvd_fit   = runtime_fit_cost(durs, dvd_rts)
            if aired_fit is None or dvd_fit is None:
                return False
            # 'deutlich besser': hoechstens halbe Restabweichung UND >= 60 s/Folge Gewinn.
            if dvd_fit * 2 <= aired_fit and (aired_fit - dvd_fit) >= 60 * n:
                self._dvd_order_active = True
                self._dvd_order_pref   = True
                self._log(f"DVD-Reihenfolge passt deutlich besser zu den Disc-Laufzeiten "
                          f"(Abweichung {dvd_fit}s statt {aired_fit}s) – automatisch aktiviert. "
                          f"Rückgängig über Menü „VLC/Reihenfolge“.", "DarkGreen")
                self._apply_active_episode_set()
                return True
            return False
        except Exception:
            return False

    def _build_dvd_episode_dicts(self):
        """Baut aus self._dvd_order zwei Dicts (seq -> Titel) und (seq -> Laufzeit_s).
        Laufzeiten ohne Wert werden ausgelassen. Wirft nie."""
        titles, runtimes = {}, {}
        try:
            for e in (self._dvd_order or []):
                seq = int(e.get("seq", 0))
                if seq <= 0:
                    continue
                titles[seq] = e.get("name") or f"Episode {seq}"
                rt = e.get("runtime_secs")
                if rt:
                    runtimes[seq] = int(rt)
        except Exception:
            pass
        return titles, runtimes

    def _apply_active_episode_set(self):
        """Setzt _ep_titles/_ep_runtimes je nach _dvd_order_active auf DVD- oder
        Sende-Reihenfolge und frischt Titelliste, Episodentitel und Plausibilität auf.
        Komplett abgesichert – bei Problemen bleibt alles unverändert."""
        try:
            if self._dvd_order_active:
                titles, runtimes = self._build_dvd_episode_dicts()
                if not titles:
                    self._dvd_order_active = False
                    self._log("[TMDB] Keine nutzbare DVD-Reihenfolge – bleibe bei Sende-Reihenfolge.",
                              "Orange")
                    return
                self._ep_titles, self._ep_runtimes = titles, runtimes
                self._log(f"DVD-Reihenfolge aktiv ({len(titles)} Folgen) – Episodentitel "
                          f"folgen jetzt der DVD-Order.", "DarkGreen")
            else:
                self._ep_titles   = dict(self._ep_titles_aired)
                self._ep_runtimes = dict(self._ep_runtimes_aired)
                self._log("Sende-Reihenfolge aktiv (Standard).", "DarkGreen")
            # Reihenfolge ggf. per Laufzeit nachziehen (respektiert _order_locked),
            # dann Anzeige aktualisieren.
            try:
                if not getattr(self, "_order_locked", False):
                    from ..core.ep_match import reorder_by_runtime
                    new_order, _mlog = reorder_by_runtime(
                        self._title_order, self._titles, self._ep_runtimes, self._ep_value())
                    if new_order:
                        self._title_order = new_order
            except Exception:
                pass
            sorted_t = [self._titles[tid] for tid in self._title_order if tid in self._titles]
            if sorted_t:
                self._populate_titles(sorted_t)
            self._update_ep_title()
            self._show_plausibility()
            self._check_episode_count()
            self._update_preview()
        except Exception:
            pass

    def _toggle_dvd_order(self):
        """Menü: schaltet zwischen Sende- und DVD-Reihenfolge um. Discs sind oft in
        DVD-Order produziert, die von der Sendereihenfolge abweicht – dann passen mit
        dieser Option die Episodentitel/-nummern zur Disc."""
        if self._mode.get() not in ("Serie",):
            messagebox.showinfo("DVD-Reihenfolge",
                                "Das gilt nur für Serien (TMDB).")
            return
        if not getattr(self, "_dvd_order", None):
            messagebox.showinfo(
                "DVD-Reihenfolge",
                "Für diese Serie hat TMDB keine eigene DVD-Reihenfolge hinterlegt "
                "(oder sie wurde noch nicht geladen). Es bleibt bei der Sende-Reihenfolge.")
            return
        self._dvd_order_active = not self._dvd_order_active
        # Wahl für weitere Discs DERSELBEN Serie merken (persistent über Disc-Wechsel).
        self._dvd_order_pref = self._dvd_order_active
        self._apply_active_episode_set()

    def _on_tmdb_error(self, err: str):
        self.after(0, lambda: self._lbl_tmdb_status.configure(
            text=I18N.localized_text(
                "TMDB: ", I18N.reviewed_text_or_raw(err)),
            text_color=ultra_theme.C_DANGER_INK))
        self._log(f"[TMDB] {err}", "Red")

    def _apply_tmdb_meta(self, meta: dict, eps: dict | None = None):
        # Name nur setzen wenn TMDB Antwort hat (niemals überschreiben mit leerem)
        if meta.get("title"):
            self._txt_name.delete(0, "end")
            self._txt_name.insert(0, meta["title"])
        if meta.get("year") and not self._txt_year.get().strip():
            self._txt_year.insert(0, meta["year"])
        status = f"{meta.get('title','')} ({meta.get('year','')})"
        if meta.get("rating"):
            status += f"  ⭐ {meta['rating']}"
        if eps:
            status += f"  |  {len(eps)} Episodentitel"
            # Laufzeit-Matching (episode_matcher): Disc-Titel den richtigen TMDB-Episoden
            # zuordnen und Reihenfolge ggf. korrigieren. Komplett abgesichert -
            # bei jedem Problem bleibt die bisherige Reihenfolge erhalten.
            try:
                if getattr(self, "_order_locked", False):
                    # Bestätigte/disc-eigene Reihenfolge (gemerkt, Play-All, Menü,
                    # bdpl oder manuell) hat Vorrang – Laufzeit-Abgleich nicht drüber.
                    self._log("[Match] Laufzeit-Abgleich übersprungen – "
                              "gesicherte Reihenfolge hat Vorrang.", "Gray")
                else:
                    from ..core.ep_match import reorder_by_runtime
                    new_order, _mlog = reorder_by_runtime(
                        self._title_order, self._titles, self._ep_runtimes, self._ep_value())
                    for _ln in _mlog:
                        self._log(_ln, "DarkCyan")
                    if new_order:
                        self._title_order = new_order
            except Exception as _e:
                self._log(f"[Match] uebersprungen: {_e}", "Gray")
            # Extras anhand der TMDB-Episodenlaufzeit aussortieren (konservativ)
            self._sort_out_extras_by_metadata()
            self._sort_out_extras_by_cluster()
            self._sort_out_extras_by_chapters()
            # Combobox mit Episodentiteln aktualisieren – _title_order (bereits gefiltert/sortiert)
            sorted_t = [self._titles[tid] for tid in self._title_order if tid in self._titles]
            if sorted_t:
                self._populate_titles(sorted_t)
            # EP-Titel-Feld sofort befüllen
            self._update_ep_title()
            # Plausibilitäts-Check: Laufzeiten in Reihenfolge vs. TMDB-Episoden
            self._show_plausibility()
            self._check_episode_count()
            # Die Laufzeit-Stimme existiert erst nach den Metadaten. Deshalb
            # den Konsens jetzt auf der final gefilterten Kandidatenmenge neu
            # bewerten, statt den Scan-Zwischenstand stehen zu lassen.
            self._order_consensus_check()
        self._lbl_tmdb_status.configure(
            text=status, text_color=ultra_theme.C_SUCCESS_INK)
        self._log(f"[TMDB] {status}", "DarkGreen")
        # Poster laden
        if meta.get("poster_path"):
            generation = int(getattr(self, "_disc_gen", 0) or 0)
            threading.Thread(
                target=self._load_poster,
                args=(meta["poster_path"], generation), daemon=True).start()
        self._update_preview()
        # TheDiscDb erneut versuchen: mit dem sauberen TMDB-Titel matcht die
        # Seriensuche zuverlaessiger (laeuft nur, wenn noch kein Ergebnis da ist).
        try:
            self.after(300, self._start_discdb_async)
        except Exception:
            pass
        # Details-Panel mit den frischen TMDB-Werten fuellen
        try:
            self._render_meta_details()
        except Exception:
            pass

    def _metadata_ref_runtime(self):
        """Referenz-Episodenlaufzeit in Sekunden aus TMDB (Serie) bzw. AniList (Anime).
        Gibt 0 zurück, wenn keine verlässliche Quelle vorhanden ist. Wirft nie."""
        try:
            mode = self._mode.get()
            if mode == "Anime":
                d = (self._anilist_result or {}).get("duration") if self._anilist_result else None
                return int(d) * 60 if d else 0
            if mode == "Serie":
                rts = sorted(v for v in (self._ep_runtimes or {}).values() if v)
                return int(rts[len(rts) // 2]) if rts else 0
        except Exception:
            pass
        return 0

    def _sort_out_extras_by_metadata(self):
        """Sortiert Extras aus der Episodenliste – anhand der ECHTEN Episodenlaufzeit
        von TMDB (Serie) bzw. AniList (Anime). Konservativ: entfernt nur Titel, die
        klar zu kurz oder zu lang sind, und behält immer mindestens eine Folge.
        Über „Alle Titel anzeigen" wieder herstellbar. Wirft nie."""
        try:
            if self._mode.get() not in ("Serie", "Anime") or not self._title_order:
                return
            if hasattr(self, "_show_all") and bool(self._show_all.get()):
                return  # bei „Alle Titel anzeigen" nichts wegfiltern
            ref = self._metadata_ref_runtime()
            self._ref_runtime = ref
            if ref <= 0:
                return
            lo, hi = ref * 0.55, ref * 1.8
            eps, extras = [], []
            for tid in self._title_order:
                t = self._titles.get(tid)
                d = int(getattr(t, "duration_secs", 0)) if t else 0
                if d and (d < lo or d > hi):
                    extras.append(tid)
                else:
                    eps.append(tid)
            if not extras or not eps:
                return
            self._extras_order = list(dict.fromkeys(
                [t for t in (self._extras_order or []) if t in self._titles] + extras))
            self._title_order = eps
            ordered = [self._titles[tid] for tid in eps if tid in self._titles]
            RipperApp._restrict_cached_order_evidence(self, ordered)
            self._populate_titles(ordered)
            if eps:
                self._select_title(eps[0])
            self._update_ep_title()
            self._update_preview()
            names = ", ".join(
                f"{int(getattr(self._titles[t], 'mpls_nr', 0)):05d}"
                for t in extras if t in self._titles)
            self._log(f"[Extras] {len(extras)} Titel als Extra aussortiert "
                      f"(passen nicht zur TMDB/AniList-Laufzeit {ref // 60} min): {names}",
                      "DarkCyan")
        except Exception:
            pass

    def _sort_out_extras_by_cluster(self):
        """Zusatz-Filter fuer Recap-/Bonus-Titel, die die reine Laufzeit-Pruefung
        ueberleben (z.B. 'Recap 7.5' mit ~21 statt ~24 min). Solche Titel sind
        sowohl deutlich KUERZER als auch deutlich KLEINER (Recaps reduzieren
        Bildmaterial und komprimieren stark) als die echten Folgen – und es gibt
        mehr Kandidaten als laut Disc Folgen erwartet werden. Sehr konservativ:
        greift nur, wenn alle Signale zusammenpassen und danach mindestens die
        erwartete Folgenzahl uebrig bleibt. Ueber 'Alle Titel anzeigen' wieder
        herstellbar. Wirft nie."""
        try:
            if self._mode.get() not in ("Serie", "Anime") or not self._title_order:
                return
            if hasattr(self, "_show_all") and bool(self._show_all.get()):
                return
            order = [t for t in self._title_order if t in self._titles]
            if len(order) < 4:
                return
            try:
                ep_per_disc = int(self._cfg.get("EpPerDisc", "6"))
            except Exception:
                ep_per_disc = 6
            if ep_per_disc <= 0 or len(order) <= ep_per_disc:
                return  # nicht mehr Titel als erwartete Folgen -> nichts aussortieren
            durs  = sorted(int(getattr(self._titles[t], "duration_secs", 0)) for t in order)
            sizes = sorted(int(getattr(self._titles[t], "size_bytes", 0))   for t in order)
            med_dur  = durs[len(durs) // 2]
            med_size = sizes[len(sizes) // 2]
            if med_dur <= 0 or med_size <= 0:
                return
            eps, extras = [], []
            for tid in order:
                t = self._titles[tid]
                d = int(getattr(t, "duration_secs", 0))
                s = int(getattr(t, "size_bytes", 0))
                short = 0 < d < med_dur * 0.93     # > 7 % kuerzer als die Folgen
                small = 0 < s < med_size * 0.80    # > 20 % kleiner (Recap komprimiert stark)
                if short and small:
                    extras.append(tid)
                else:
                    eps.append(tid)
            # nur eingreifen, wenn echte Ausreisser gefunden wurden UND danach noch
            # mindestens die erwartete Folgenzahl uebrig bleibt (sonst Finger weg).
            if not extras or len(eps) < ep_per_disc:
                return
            self._extras_order = list(dict.fromkeys(
                [t for t in (self._extras_order or []) if t in self._titles] + extras))
            self._title_order = eps
            ordered = [self._titles[tid] for tid in eps if tid in self._titles]
            RipperApp._restrict_cached_order_evidence(self, ordered)
            self._populate_titles(ordered)
            if eps:
                self._select_title(eps[0])
            self._update_ep_title()
            self._update_preview()
            names = ", ".join(
                f"{int(getattr(self._titles[t], 'mpls_nr', 0)):05d}"
                for t in extras if t in self._titles)
            self._log(f"[Extras] {len(extras)} Recap/Bonus-Titel aussortiert "
                      f"(deutlich kuerzer & kleiner als die Folgen): {names}. "
                      f"Ueber 'Alle Titel anzeigen' wieder einblendbar.", "DarkCyan")
        except Exception:
            pass

    def _sort_out_extras_by_chapters(self):
        """Zusatz-Filter: Titel mit stark abweichender KAPITELZAHL aussortieren.
        Echte Folgen EINER Serie haben nahezu gleiche Kapitelstruktur (Recap/OP/
        Part A/B/ED …) – ein Extra/Featurette/Play-All, das laufzeitmaessig wie
        eine Folge aussieht, faellt oft durch eine ganz andere Kapitelzahl auf
        (z. B. 2 oder 35 statt 8). Nutzt core.parser.chapter_outlier_tids (streng:
        klarer Cluster noetig, genug Folgen bleiben uebrig). Über „Alle Titel
        anzeigen" wiederherstellbar. Wirft nie."""
        try:
            if self._mode.get() not in ("Serie", "Anime") or not self._title_order:
                return
            if hasattr(self, "_show_all") and bool(self._show_all.get()):
                return
            from ..core.parser import chapter_outlier_tids
            cand = [self._titles[t] for t in self._title_order if t in self._titles]
            outliers = set(chapter_outlier_tids(cand))
            outliers &= set(self._title_order)
            if not outliers:
                return
            eps = [t for t in self._title_order if t not in outliers]
            if len(eps) < 2:
                return
            self._extras_order = list(dict.fromkeys(
                [t for t in (self._extras_order or []) if t in self._titles]
                + [t for t in self._title_order if t in outliers]))
            self._title_order = eps
            ordered = [
                self._titles[t] for t in eps if t in self._titles]
            RipperApp._restrict_cached_order_evidence(self, ordered)
            self._populate_titles(ordered)
            self._select_title(eps[0])
            self._update_ep_title()
            self._update_preview()
            info = ", ".join(
                f"{int(getattr(self._titles[t], 'mpls_nr', 0)):05d}"
                f"({int(getattr(self._titles[t], 'chapters', 0))} Kap.)"
                for t in outliers if t in self._titles)
            self._log(f"[Extras] {len(outliers)} Titel mit abweichender "
                      f"Kapitelzahl aussortiert: {info}. Über „Alle Titel "
                      f"anzeigen“ wieder einblendbar.", "DarkCyan")
        except Exception:
            pass

    def _count_existing_episodes(self, found):
        """Zaehlt, wie viele der erkannten Folgen schon als Datei im Ausgabe-
        Ordner liegen (fuer 'schon vorhanden'-Hinweis). Nutzt die Episodentitel
        fuer exakte Dateinamen. Gibt 0 bei Unsicherheit zurueck. Wirft nie."""
        try:
            name = self._txt_name.get().strip()
            out  = self._txt_out.get().strip()
            if not name or not out or found <= 0:
                return 0
            mode   = self._mode.get()
            season = int(self._staffel.get() or "1")
            year   = self._txt_year.get().strip()
            start  = int(self._ep_value())
            cfg_tmp = dict(self._cfg)
            cfg_tmp["OutputFolder"] = out
            n = 0
            for i in range(found):
                ep_nr = start + i
                ep_t  = self._ep_titles.get(ep_nr, "")
                try:
                    p = build_output_path(cfg_tmp, name, year, season, ep_nr, ep_t, mode)
                    if Path(p).exists():
                        n += 1
                except Exception:
                    continue
            return n
        except Exception:
            return 0

    def _check_episode_count(self):
        """Prueft nach dem Erkennen, ob die Folgenzahl plausibel ist: vergleicht
        gefundene Folgen mit der Erwartung (Folgen/Disc), zaehlt automatisch
        aussortierte Extras und bereits vorhandene Ziel-Dateien. Meldet eine
        Warnung bei Abweichung. Loggt nur bei Aenderung (kein Spam). Wirft nie."""
        try:
            if self._mode.get() not in ("Serie", "Anime"):
                return
            eps = [t for t in self._title_order if t in self._titles]
            found = len(eps)
            if found == 0:
                return
            extras = len([t for t in getattr(self, "_extras_order", [])
                          if t in self._titles])
            try:
                epd = int(self._cfg.get("EpPerDisc", "6"))
            except Exception:
                epd = 0
            existing = self._count_existing_episodes(found)
            parts = [f"{found} Folge(n) erkannt"]
            if extras:
                parts.append(f"{extras} Extra(s) aussortiert")
            if existing > 0:
                parts.append(f"{existing} schon im Zielordner")
            summary = ", ".join(parts)
            if getattr(self, "_last_count_summary", None) == summary:
                return
            self._last_count_summary = summary
            warn = epd > 0 and found != epd
            if warn:
                if found < epd:
                    hint = (f" - erwartet ~{epd}/Disc. Wenn das die letzte Disc ist, "
                            f"ist das ok; sonst fehlt evtl. eine Folge.")
                else:
                    hint = (f" - mehr als ~{epd}/Disc. Evtl. ist noch ein Extra dabei "
                            f"('Alle Titel anzeigen' pruefen).")
                self._lbl_disc_status.configure(text="⚠ " + summary, text_color=C_ORANGE)
                self._log("⚠ Folgenzahl: " + summary + hint, "OrangeRed")
            else:
                self._log("✓ Folgenzahl: " + summary + ".", "DarkGreen")
        except Exception:
            pass

    def _show_plausibility(self):
        """Vergleicht die Laufzeiten (in aktueller Reihenfolge) mit den TMDB-
        Episodenlaufzeiten und meldet, ob die Reihenfolge plausibel ist. Fängt grobe
        Abweichungen ab (z.B. ein Special an falscher Stelle oder vertauschte,
        unterschiedlich lange Folgen). Bei gleich langen Folgen sagt es „plausibel“ –
        eine echte Vertauschung gleich langer Folgen kann kein Längen-Check erkennen."""
        if not self._ep_runtimes or not self._title_order:
            return
        start = self._ep_value()
        diffs = []
        for i, tid in enumerate(self._title_order):
            t = self._titles.get(tid)
            if not t:
                continue
            rt = self._ep_runtimes.get(start + i)
            if rt:
                diffs.append(abs(int(t.duration_secs) - int(rt)))
        if not diffs:
            return
        worst = max(diffs)
        if worst <= 150:   # bis ~2,5 Min Abweichung = ok (TMDB rundet auf Minuten)
            self._lbl_disc_status.configure(
                text=f"✓ Reihenfolge plausibel ({len(diffs)} Folgen geprüft)",
                text_color=ultra_theme.C_SUCCESS_INK)
            self._log("✓ Plausibilität: Laufzeiten passen zur TMDB-Reihenfolge.", "DarkGreen")
        else:
            self._lbl_disc_status.configure(
                text=f"⚠ Reihenfolge prüfen – Abweichung {worst // 60}:{worst % 60:02d} min",
                text_color=C_ORANGE)
            self._log("⚠ Plausibilität: Laufzeiten weichen ab – Reihenfolge im Disc-Menü "
                      "prüfen (VLC-Menü → „Quelle prüfen“).", "OrangeRed")

    def _auto_fill_from_disc(self):
        """Füllt Name + Jahr automatisch aus dem Disc-Namen (Strip-Markers) und startet TMDB."""
        # Business logic must use canonical state, never a localized label.
        disc = str(self._disc_name or "").strip()
        if not disc:
            messagebox.showinfo("Kein Disc-Name", "Erst eine Disc scannen.")
            return
        clean = strip_disc_markers(disc)
        # Jahr aus Disc-Namen extrahieren (z.B. "Film 2023" oder "Film.2023")
        import re
        year_match = re.search(r'\b(19|20)\d{2}\b', clean)
        year = year_match.group(0) if year_match else ""
        name = re.sub(r'\b(19|20)\d{2}\b', "", clean).strip(" .-_")

        self._txt_name.delete(0, "end")
        self._txt_name.insert(0, name)
        self._txt_year.delete(0, "end")
        if year:
            self._txt_year.insert(0, year)
        self._log(f"Disc-Name erkannt: '{name}' ({year or '?'})", "DarkCyan")
        self._update_preview()
        # Direkt TMDB starten
        self.after(200, self._auto_tmdb)

    def _auto_tmdb(self):
        mode = self._mode.get()
        if mode == "Film":
            self._fetch_tmdb_film()
        elif mode == "Anime":
            self._fetch_anilist(auto=True)
        else:
            self._fetch_tmdb_series(auto=True)

    # ── AniList (Anime) ───────────────────────────────────────────────────────

    def _fetch_anilist(self, auto: bool = False):
        """Sucht den eingegebenen Anime-Namen auf AniList (kein API-Key nötig).
        Im Auto-Modus (auto=True) wird die beste Übereinstimmung ohne Dialog gewählt."""
        name = self._txt_name.get().strip()
        if not name:
            if auto:
                return
            messagebox.showwarning("AniList", "Bitte erst den Anime-Namen eingeben.")
            return
        self._lbl_tmdb_status.configure(text="Suche auf AniList…", text_color=C_ORANGE)
        from ..core.anilist import search_anime_async
        disc_generation = int(getattr(self, "_disc_gen", 0) or 0)
        self._anilist_gen = int(getattr(self, "_anilist_gen", 0) or 0) + 1
        search_generation = self._anilist_gen

        def _if_current(callback, *args):
            def _deliver():
                if search_generation == getattr(self, "_anilist_gen", -1):
                    callback(*args)
            self._disc_dispatch(disc_generation, _deliver)

        search_anime_async(
            name,
            on_success=lambda results: _if_current(
                self._show_anime_picker, results, auto),
            on_error=lambda error: _if_current(self._on_tmdb_error, error),
        )

    def _best_anime_match(self, results: list):
        """Wählt aus mehreren AniList/MAL-Treffern den plausibelsten – nach
        Namens-Gleichheit (romaji/english/native), Jahr und Suchrelevanz
        (AniList sortiert bereits per SEARCH_MATCH). Wirft nie."""
        try:
            import re
            from ..core.anilist import best_title
            def _norm(s):
                return re.sub(r'[^a-z0-9]', '', (s or '').lower())
            nname = _norm(strip_disc_markers(self._txt_name.get().strip()))
            year  = self._txt_year.get().strip()
            best, best_score = results[0], -1.0
            for i, r in enumerate(results):
                cands = [best_title(r), r.get("title_romaji"),
                         r.get("title_english"), r.get("title_native")]
                score = 0.0
                if nname and any(_norm(t) == nname for t in cands if t):
                    score += 100
                elif nname and any((nname in _norm(t) or _norm(t) in nname)
                                   for t in cands if t):
                    score += 40
                if year and str(r.get("year") or "") == year:
                    score += 30
                score += max(0, 12 - i)                   # AniList-Relevanz
                if score > best_score:
                    best, best_score = r, score
            return best
        except Exception:
            return results[0] if results else None

    def _show_anime_picker(self, results: list, auto: bool = False):
        """Zeigt einen Auswahl-Dialog wenn mehrere Anime-Treffer gefunden wurden.
        Im Auto-Modus (auto=True) wird ohne Dialog die beste Übereinstimmung gewählt."""
        if not results:
            self._lbl_tmdb_status.configure(
                text="Kein Ergebnis auf AniList.",
                text_color=ultra_theme.C_DANGER_INK)
            if auto:
                self._log("[AniList] Kein Treffer – bitte Name prüfen und 'AniList' nutzen.", "Orange")
            return
        if len(results) == 1:
            self._apply_anilist_meta(results[0])
            return
        if auto:
            from ..core.anilist import best_title
            best = self._best_anime_match(results)
            if best is not None:
                self._log(f"[AniList] Anime automatisch erkannt: {best_title(best)} "
                          f"({best.get('year','?')}) – aus {len(results)} Treffern. "
                          f"Falls falsch: Knopf 'AniList'.", "DarkGreen")
                self._apply_anilist_meta(best)
                return

        # Picker-Dialog
        win = ctk.CTkToplevel(self)
        win.title("Anime auswählen")
        win.geometry("540x420")
        win.grab_set()
        win.lift()

        ctk.CTkLabel(win, text="Welcher Anime ist gemeint?",
                     font=ultra.subtitle()).pack(pady=(14, 6))

        scroll = ctk.CTkScrollableFrame(win, height=280)
        scroll.scroll_to_bottom = False
        scroll.pack(fill="both", expand=True, padx=12, pady=6)

        chosen = [None]
        picker_disc_generation = int(
            getattr(self, "_disc_gen", 0) or 0)
        picker_request_generation = int(
            getattr(self, "_anilist_gen", 0) or 0)

        def _pick(entry):
            chosen[0] = entry
            win.destroy()
            if not _metadata_picker_context_is_current(
                    self, picker_disc_generation,
                    picker_request_generation, "_anilist_gen", "Anime"):
                self._log(
                    "[AniList] Alte Auswahl verworfen – Disc, Modus oder "
                    "Suchanfrage hat sich geändert.", "DarkOrange")
                messagebox.showinfo(
                    "AniList-Auswahl veraltet",
                    "Disc, Modus oder Suchanfrage hat sich seit dem Öffnen "
                    "geändert. Bitte die Suche erneut öffnen.")
                return
            self._apply_anilist_meta(
                entry,
                expected_disc_generation=picker_disc_generation,
                expected_request_generation=picker_request_generation)

        from ..core.anilist import best_title
        for r in results:
            title   = best_title(r)
            romaji  = r.get("title_romaji", "")
            year    = r.get("year", "?")
            eps     = r.get("episodes") or "?"
            fmt     = r.get("format", "")
            label   = f"{title}  ({year})  •  {fmt}  •  {eps} Ep."
            if romaji and romaji != title:
                label += f"\n  ↳ {romaji}"
            btn = ultra.UltraButton(
                scroll, variant="secondary", text=label, anchor="w", height=46,
                localize=False,
                command=lambda e=r: _pick(e),
            )
            btn.pack(fill="x", pady=3, padx=4)

        ultra.ghost_button(win, "Abbrechen", win.destroy, width=120).pack(pady=8)
        win.bind("<Escape>", lambda _event: win.destroy())

    def _apply_anilist_meta(
            self, entry: dict, *,
            expected_disc_generation=None,
            expected_request_generation=None):
        """Übernimmt AniList-Metadaten in die Eingabefelder und startet Episodentitel-Abruf."""
        if ((expected_disc_generation is not None
                or expected_request_generation is not None)
                and not _metadata_picker_context_is_current(
                    self, expected_disc_generation,
                    expected_request_generation, "_anilist_gen", "Anime")):
            return False
        from ..core.anilist import best_title
        title   = best_title(entry)
        year    = entry.get("year", "")
        eps     = entry.get("episodes")
        mal_id  = entry.get("id_mal")

        # Ergebnis merken für Disc-Wechsel
        self._anilist_result = entry

        # Felder befüllen
        self._txt_name.delete(0, "end")
        self._txt_name.insert(0, title)
        self._txt_year.delete(0, "end")
        if year:
            self._txt_year.insert(0, year)

        status = f"✓ AniList: {title} ({year})"
        if eps:
            status += f"  •  {eps} Episoden"
        self._lbl_tmdb_status.configure(
            text=status, text_color=ultra_theme.C_SUCCESS_INK)
        self._log(f"[AniList] {status}", "DarkGreen")
        # Extras anhand der AniList-Episodenlaufzeit aussortieren (konservativ)
        self._sort_out_extras_by_metadata()
        self._sort_out_extras_by_cluster()
        self._sort_out_extras_by_chapters()
        self._check_episode_count()
        self._update_preview()
        # Die drei Filter schraenken Kandidaten und versiegelte Disc-Evidenz
        # gemeinsam ein. Erst jetzt darf der Konsens auf der finalen Menge
        # bewertet werden. Eine bereits gesperrte Reihenfolge bleibt dabei
        # relativ unveraendert; _order_consensus_check wendet dann nichts an.
        self._order_consensus_check()

        # Episodentitel von Jikan (MAL) laden
        if mal_id:
            self._lbl_tmdb_status.configure(
                text=status + "  •  lade Episodentitel…", text_color=C_ORANGE)
            self._fetch_anilist_episodes(mal_id, eps)
        else:
            self._log("[AniList] Keine MAL-ID → Episodentitel nicht verfügbar", "Orange")

        # TheDiscDb erneut versuchen: mit den AniList-Titelvarianten (englisch/
        # romaji/nativ) matcht die Seriensuche auch bei Anime zuverlaessig
        # (laeuft nur, wenn fuer diese Disc noch kein Ergebnis vorliegt).
        try:
            self.after(300, self._start_discdb_async)
        except Exception:
            pass
        # Anime-Detail-Anreicherung: AniList kennt KEINE Genres/Beschreibung/
        # Studios – TMDB fuehrt die meisten Animes als TV-Serie. Die Details
        # werden im Hintergrund ergaenzt; Episodentitel und REIHENFOLGE
        # bleiben AniList/MAL (TMDB liefert hier nur die Info-Felder).
        try:
            self._start_anime_detail_enrich(
                [title, entry.get("title_english", ""),
                 entry.get("title_romaji", "")], year)
        except Exception:
            pass
        # Details-Panel mit den frischen AniList-Werten fuellen
        try:
            self._render_meta_details()
        except Exception:
            pass

    def _start_anime_detail_enrich(self, names, year):
        """Holt fuer einen Anime die DETAIL-Felder (Genre, Beschreibung,
        Studio, Sprecher, Bewertung, Poster) von TMDB – asynchron und nur,
        wenn noch keine TMDB-Metadaten vorliegen. Titel/Jahr aus AniList
        werden NICHT ueberschrieben. Wirft nie."""
        try:
            if getattr(self, "_anime_enrich_running", False):
                return
            if self._tmdb_meta:
                return
            key = self._cfg.get("TmdbApiKey", "")
            names = [n.strip() for n in (names or []) if n and str(n).strip()]
            names = list(dict.fromkeys(names))
            if not key or not names:
                return
            self._anime_enrich_running = True
            generation = int(getattr(self, "_disc_gen", 0) or 0)
            self._anime_enrich_generation = generation

            def _work():
                meta = None
                try:
                    from ..core.tmdb import (search_tv, get_tv_details,
                                             build_metadata_dict)
                    for nm in names:
                        r = search_tv(key, nm, str(year or ""))
                        if r:
                            d = get_tv_details(key, r.get("id"))
                            meta = build_metadata_dict(r, d, "Serie")
                            if meta.get("title"):
                                break
                except Exception:
                    meta = None

                def _done():
                    if (generation != getattr(self, "_disc_gen", -1)
                            or generation != getattr(
                                self, "_anime_enrich_generation", -2)):
                        return
                    self._anime_enrich_running = False
                    if not meta or not meta.get("title") or self._tmdb_meta:
                        return
                    # AniList fuehrt bei Titel/Jahr – nur Detail-Felder ergaenzen
                    keep_title = self._txt_name.get().strip()
                    keep_year  = self._txt_year.get().strip()
                    if keep_title:
                        meta["title"] = keep_title
                    if keep_year:
                        meta["year"] = keep_year
                    self._tmdb_meta = meta
                    self._log("[Anime] Details via TMDB ergänzt (Genre, "
                              "Beschreibung, Studio, Sprecher, Bewertung, "
                              "Poster) – Reihenfolge/Episodentitel bleiben "
                              "AniList/MAL.", "DarkGreen")
                    try:
                        if meta.get("poster_path"):
                            threading.Thread(target=self._load_poster,
                                             args=(meta["poster_path"], generation),
                                             daemon=True).start()
                    except Exception:
                        pass
                    try:
                        self._render_meta_details()
                    except Exception:
                        pass
                self.after(0, _done)

            threading.Thread(target=_work, daemon=True).start()
        except Exception:
            pass

    def _fetch_anilist_episodes(self, mal_id: int, total_eps: int | None):
        """Lädt Episodentitel von Jikan (MyAnimeList) asynchron."""
        from ..core.anilist import fetch_episode_titles_async
        disc_generation = int(getattr(self, "_disc_gen", 0) or 0)
        request_generation = int(
            getattr(self, "_anilist_gen", 0) or 0)

        def _dispatch_if_current(callback, *args):
            def _deliver():
                if _metadata_picker_context_is_current(
                        self, disc_generation, request_generation,
                        "_anilist_gen", "Anime"):
                    callback(*args)
            self._disc_dispatch(disc_generation, _deliver)

        def _on_progress(loaded, total):
            _dispatch_if_current(
                lambda: self._lbl_tmdb_status.configure(
                    text=f"Lade Episodentitel… {loaded}/{total or '?'}",
                    text_color=C_ORANGE))

        def _on_success(titles: dict):
            _dispatch_if_current(self._on_anilist_episodes, titles)

        def _on_error(err: str):
            _dispatch_if_current(
                self._log,
                f"[Jikan] Episodentitel nicht geladen: {err}", "Orange")

        fetch_episode_titles_async(
            mal_id, total_eps,
            on_success=_on_success,
            on_error=_on_error,
            on_progress=_on_progress,
        )

    def _on_anilist_episodes(self, titles: dict[int, str]):
        """Episodentitel geladen – in Combobox + EP-Titel-Feld eintragen."""
        if not titles:
            self._lbl_tmdb_status.configure(
                text="⚠ Keine Episodentitel auf MAL gefunden", text_color=C_ORANGE)
            return

        self._ep_titles = titles

        # Combobox aktualisieren (zeigt jetzt Episodentitel)
        if self._title_order:
            sorted_t = [self._titles[tid] for tid in self._title_order
                        if tid in self._titles]
            if sorted_t:
                self._populate_titles(sorted_t)

        # EP-Titel-Feld sofort befüllen
        self._update_ep_title()

        n = len(titles)
        self._lbl_tmdb_status.configure(
            text=f"✓ {n} Episodentitel geladen (MAL)",
            text_color=ultra_theme.C_SUCCESS_INK)
        self._log(f"[Jikan] {n} Episodentitel geladen", "DarkGreen")
        self._check_episode_count()

    def _load_poster(self, poster_path: str, generation=None):
        import tempfile
        if generation is None:
            generation = int(getattr(self, "_disc_gen", 0) or 0)
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as fh:
            tmp = Path(fh.name)
        if download_poster(poster_path, tmp):
            try:
                if generation != getattr(self, "_disc_gen", -1):
                    return
                from PIL import Image, ImageTk
                with Image.open(tmp) as opened:
                    img = opened.resize((130, 195)).copy()
                ctk_img = ctk.CTkImage(img, size=(130, 195))
                def _apply():
                    self._cover_label.configure(image=ctk_img, text="")
                    self._cover_label._ctk_image = ctk_img
                self._disc_dispatch(generation, _apply)
            except Exception:
                pass
            finally:
                try:
                    tmp.unlink()
                except Exception:
                    pass
        else:
            try:
                tmp.unlink(missing_ok=True)
            except Exception:
                pass

    # ── Rip starten ──────────────────────────────────────────────────────────

    def _bind_current_job_source(self, job) -> bool:
        """Bindet einen Job exakt an die aktuell gescannte Quelle. Wirft nie."""
        try:
            if not isinstance(job, RipJob):
                return False
            drive_val = str(self._drive_var.get() or "")
            accepted = getattr(self, "_accepted_scan_binding", None)
            generation = int(getattr(self, "_disc_gen", 0) or 0)
            if (not isinstance(accepted, _ScanSourceBinding)
                    or not _scan_source_binding_matches(
                        accepted, drive_val, generation)):
                return False
            current_binding = accepted
            # Ein Job darf nie Felder einer vorherigen/anderen Quellenart
            # mitschleppen. Erst nach exakter Bindungsprüfung neu befüllen.
            job.iso_path = ""
            job.iso_fingerprint = ""
            job.folder_path = ""
            job.folder_fingerprint = ""
            job.disc_media_type = ""
            job.disc_bdmv_root = ""
            job.disc_dvd_root = ""
            job.disc_fingerprint = ""
            if drive_val.startswith("folder:"):
                root = current_binding.canonical
                expected_root = str(getattr(self, "_disc_root", "") or "")
                expected_token = str(getattr(
                    self, "_disc_source_fingerprint", "") or "")
                current_token = current_binding.token
                if (not root or root != expected_root or not expected_token
                        or current_token != expected_token
                        or RipperApp._active_bdmv_root(self) != root
                        or not RipperApp._bdmv_state_is_current(
                            self, root, force=True)):
                    return False
                job.folder_path = root
                job.folder_fingerprint = expected_token
                job.disc_index = 0
                return True
            if drive_val.startswith("iso:"):
                iso = current_binding.canonical
                token = current_binding.token
                if (not iso
                        or not re.fullmatch(
                            r"iso4:[0-9a-f]{64}", str(token or ""))):
                    return False
                job.iso_path = iso
                job.iso_fingerprint = token
                job.disc_index = 0
                return True
            if drive_val.startswith("disc:"):
                index = int(drive_val[5:])
                if index < 0:
                    return False
                job.disc_index = index
                media_type = str(getattr(
                    self, "_disc_type", "") or "").upper()
                if media_type not in {"BD", "DVD"}:
                    return False
                job.disc_media_type = media_type
                if media_type == "BD":
                    root = RipperApp._active_bdmv_root(self)
                    token = str(getattr(
                        self, "_disc_source_fingerprint", "") or "")
                    if (not root
                            or not re.fullmatch(
                                r"bdmv3:[0-9a-f]{64}", token)
                            or not RipperApp._bdmv_state_is_current(
                                self, root, force=True)):
                        return False
                    job.disc_bdmv_root = root
                    job.disc_fingerprint = token
                else:
                    root = RipperApp._active_dvd_root(self)
                    token = str(getattr(
                        self, "_disc_source_fingerprint", "") or "")
                    if (not root
                            or not re.fullmatch(
                                r"dvd1:[0-9a-f]{64}", token)
                            or not RipperApp._dvd_state_is_current(
                                self, root, force=True)):
                        return False
                    job.disc_dvd_root = root
                    job.disc_fingerprint = token
                return True
            return False
        except Exception:
            return False

    def _source_binding_failed(self, title="Quelle"):
        """Einheitlicher fail-closed Hinweis ohne Quellmutation. Wirft nie."""
        try:
            self._log("[Quelle] Quelle fehlt oder hat sich seit dem Scan geändert; "
                      "Start abgebrochen.", "Red")
            if not getattr(self, "_auto_rip", False):
                messagebox.showerror(
                    title, "Die Quelle fehlt oder hat sich seit dem Scan geändert. "
                    "Bitte erneut scannen.")
        except Exception:
            pass

    def _remember_langs(self, aud_sel, sub_sel):
        """Merkt die gewählten Audio-/Untertitel-Sprachen in der Config, damit sie
        beim nächsten Scan (auch nach Neustart) vorausgewählt werden."""
        a_langs = [self._audio_streams[i].lang for i in aud_sel if i < len(self._audio_streams)]
        s_langs = [self._sub_streams[i].lang   for i in sub_sel if i < len(self._sub_streams)]
        # Reihenfolge erhalten, Duplikate raus, leere Codes ignorieren
        def _uniq(seq):
            out = []
            for x in seq:
                if x and x not in out:
                    out.append(x)
            return out
        self._cfg["LastAudioLangs"] = ",".join(_uniq(a_langs))
        self._cfg["LastSubLangs"]   = ",".join(_uniq(s_langs))
        try:
            save_config(self._cfg)
        except Exception:
            pass

    def _start_rip(self):
        name = self._txt_name.get().strip()
        if not name:
            messagebox.showerror("Fehler", "Kein Filmname / Serienname eingegeben!")
            return
        out  = self._txt_out.get().strip()
        if not out:
            messagebox.showerror("Fehler", "Kein Ausgabe-Ordner gewählt!")
            return

        # Welcher Titel?
        vals = self._cb_title.cget("values")
        sel  = self._cb_title.get()
        if not vals or not sel:
            messagebox.showerror("Fehler", "Kein Titel ausgewählt!")
            return
        try:
            tid_idx = vals.index(sel)
            tid = self._title_order[tid_idx]
        except (ValueError, IndexError):
            tid = self._title_order[0] if self._title_order else 0

        # Ausgewählte Tracks aus Checkboxen lesen
        aud_sel = [i for i, v in enumerate(self._audio_checks) if v.get()]
        sub_sel = [i for i, v in enumerate(self._sub_checks)   if v.get()]

        # Auswahl für nächste Episode merken (Label + Sprache als Rückfall)
        self._saved_audio_labels = [self._audio_streams[i].label for i in aud_sel if i < len(self._audio_streams)]
        self._saved_sub_labels   = [self._sub_streams[i].label   for i in sub_sel if i < len(self._sub_streams)]
        self._saved_audio_langs  = [self._audio_streams[i].lang  for i in aud_sel if i < len(self._audio_streams)]
        self._saved_sub_langs    = [self._sub_streams[i].lang    for i in sub_sel if i < len(self._sub_streams)]

        # Gewählte Sprachen sitzungsübergreifend merken (Vorauswahl beim nächsten Mal)
        self._remember_langs(aud_sel, sub_sel)

        # Laufzeit des gerippten Titels merken (für Gesamtbitrate-Berechnung)
        _t = self._titles.get(tid)
        self._last_rip_dur_secs = _t.duration_secs if _t else 0

        # Stream-IDs (0-basiert für mkvmerge)
        audio_sids = [self._audio_streams[i].sid for i in aud_sel if i < len(self._audio_streams)]
        sub_sids   = [self._sub_streams[i].sid   for i in sub_sel if i < len(self._sub_streams)]

        # Ausgabepfad
        mode   = self._mode.get()
        season = int(self._staffel.get() or "1")
        ep     = self._ep_value()
        ep_t   = self._txt_ep_title.get().strip()
        year   = self._txt_year.get().strip()

        cfg_tmp = dict(self._cfg)
        cfg_tmp["OutputFolder"] = out
        out_path = build_output_path(cfg_tmp, name, year, season, ep, ep_t, mode)

        # Auto-Modus + „Vorhandene überspringen": existiert die Datei schon,
        # nicht rippen, sondern direkt zur nächsten Episode weitergehen.
        if (self._auto_rip and getattr(self, "_auto_skip_existing", False)
                and out_path.exists()):
            self._log(f"[Auto] Übersprungen (existiert bereits): {out_path.name}", "DarkCyan")
            self._skip_to_next_auto()
            return

        # Doppelt-Erkennung: Auto-Rip ueberschreibt nie unbeaufsichtigt.
        job = RipJob()
        job.output_path = out_path
        if not self._bind_current_job_source(job):
            self._source_binding_failed("Rip-Quelle")
            return
        if job.output_expected_state == "file" and self._auto_rip:
            self._log(f"[Auto] Uebersprungen, Ziel existiert bereits: "
                      f"{out_path.name}", "OrangeRed")
            self._skip_to_next_auto()
            return
        if job.output_expected_state not in ("absent", "file"):
            messagebox.showerror(
                "Ausgabeziel", "Das Ausgabeziel konnte nicht sicher geprueft werden.")
            return
        if job.output_expected_state == "file" and not self._auto_rip:
            if not messagebox.askyesno("Datei existiert",
                                        f"'{out_path.name}' existiert bereits.\nÜberschreiben?"):
                return

        # Speicherplatz: dynamisch gegen die ECHTE Titelgroesse pruefen.
        # Werden Spuren abgewaehlt, laeuft ein Remux: Roh-MKV und Ausgabe
        # existieren kurz GLEICHZEITIG -> Faktor 2.2. Bleiben alle Spuren,
        # wird nur verschoben (rename) -> Faktor 1.15 reicht.
        all_kept = (len(aud_sel) == len(self._audio_streams)
                    and len(sub_sel) == len(self._sub_streams))
        factor = 1.15 if all_kept else 2.2
        needed = 10 * 1024**3
        if _t and _t.size_bytes > 0:
            needed = max(needed, int(_t.size_bytes * factor))
        ok, free = check_disk_space(out_path, needed)
        if not ok and free > 0:
            if self._auto_rip:
                # Unbeaufsichtigt gegen eine volle Platte weiterzurippen
                # erzeugt nur kaputte Dateien -> Auto-Modus beenden.
                self._auto_rip = False
                self._log(f"[Auto] GESTOPPT: nur {format_size(free)} frei, "
                          f"benoetigt ~{format_size(needed)}. Platz schaffen "
                          f"und Auto-Rip erneut starten.", "Red")
                return
            if not messagebox.askyesno("Wenig Speicherplatz",
                                       f"Nur {format_size(free)} frei – benötigt werden "
                                       f"ca. {format_size(needed)}.\nTrotzdem rippen?"):
                return

        # Bestätigung (im Auto-Modus übersprungen)
        if not self._auto_rip:
            aud_labels = [self._audio_streams[i].label for i in aud_sel] or ["–"]
            sub_labels = [self._sub_streams[i].label   for i in sub_sel] or ["–"]
            confirm = messagebox.askyesno(
                "Rip bestätigen",
                f"Ausgabe: {out_path}\n\nAudio: {' | '.join(aud_labels)}\nUntertitel: {' | '.join(sub_labels)}\n\nJetzt rippen?"
            )
            if not confirm:
                return

        # Das Ueberschreibziel wird gebunden, bevor die UI in den laufenden
        # Zustand wechselt. Ein abgelehnter Start hinterlaesst so keine
        # gesperrten Bedienelemente.
        if (job.output_expected_state == "file"
                and not job.confirm_output_overwrite()):
            messagebox.showerror(
                "Ausgabeziel", "Die vorhandene Datei konnte nicht sicher "
                "zum Ueberschreiben gebunden werden.")
            return

        # UI-Zustand
        self._workflow_rip_completed = False
        self._ripping = True
        self._btn_rip.configure(state="disabled")
        self._btn_auto.configure(state="disabled")
        self._btn_stop.configure(state="normal")
        self._progressbar.set(0)
        self._lbl_phase.configure(text="Vorbereitung...")
        self._log(f"Starte Rip: {out_path.name}", "Blue")

        # Job aufbauen
        job.disc_index = self._disc_index
        job.title_id   = tid
        job.audio_sids = audio_sids
        job.sub_sids   = sub_sids
        # Positionen der Auswahl (werden im Remux auf echte Track-IDs gemappt)
        job.audio_indices = aud_sel
        job.sub_indices   = sub_sel
        # Sprachen der Auswahl (robuste Zuordnung ueber Sprache im Remux)
        job.audio_langs = [self._audio_streams[i].lang for i in aud_sel if i < len(self._audio_streams)]
        job.sub_langs   = [self._sub_streams[i].lang   for i in sub_sel if i < len(self._sub_streams)]
        job.mode       = mode

        # Für Wiederholung bei Fehler + Spuren-Verifikation merken
        self._last_job        = job
        self._rip_retried     = False
        self._expected_audio  = len(audio_sids)
        self._expected_sub    = len(sub_sids)

        # Engine starten
        self._launch_engine_job(job)

        # Ultra: zur „Aktiver Rip"-View wechseln (Fortschritt + Protokoll)
        try:
            self._show_view("ripping")
        except Exception:
            pass

    # ── Batch / Warteschlange ─────────────────────────────────────────────────

    def _build_current_job(self):
        """Baut aus dem aktuellen GUI-Zustand einen RipJob (wie _start_rip) und gibt
        (job, out_path, label) zurueck – oder None bei fehlender Eingabe. Fuer die
        Warteschlange: startet nichts und zeigt keine Bestaetigungsdialoge. Wirft nie
        unkontrolliert (nur Hinweis-Box bei fehlender Eingabe)."""
        try:
            name = self._txt_name.get().strip()
            out  = self._txt_out.get().strip()
            if not name or not out:
                messagebox.showerror("Warteschlange", "Name und Ausgabe-Ordner werden benötigt.")
                return None
            vals = self._cb_title.cget("values")
            sel  = self._cb_title.get()
            if not vals or not sel:
                messagebox.showerror("Warteschlange", "Kein Titel ausgewählt.")
                return None
            try:
                tid = self._title_order[list(vals).index(sel)]
            except (ValueError, IndexError):
                tid = self._title_order[0] if self._title_order else 0

            aud_sel = [i for i, v in enumerate(self._audio_checks) if v.get()]
            sub_sel = [i for i, v in enumerate(self._sub_checks)   if v.get()]
            audio_sids = [self._audio_streams[i].sid for i in aud_sel if i < len(self._audio_streams)]
            sub_sids   = [self._sub_streams[i].sid   for i in sub_sel if i < len(self._sub_streams)]

            mode   = self._mode.get()
            season = int(self._staffel.get() or "1")
            ep     = self._ep_value()
            ep_t   = self._txt_ep_title.get().strip()
            year   = self._txt_year.get().strip()
            cfg_tmp = dict(self._cfg)
            cfg_tmp["OutputFolder"] = out
            out_path = build_output_path(cfg_tmp, name, year, season, ep, ep_t, mode)

            job = RipJob()
            job.disc_index    = self._disc_index
            job.title_id      = tid
            job.output_path   = out_path
            job.audio_sids    = audio_sids
            job.sub_sids      = sub_sids
            job.audio_indices = aud_sel
            job.sub_indices   = sub_sel
            job.audio_langs = [self._audio_streams[i].lang for i in aud_sel if i < len(self._audio_streams)]
            job.sub_langs   = [self._sub_streams[i].lang   for i in sub_sel if i < len(self._sub_streams)]
            job.mode        = mode
            if not self._bind_current_job_source(job):
                self._source_binding_failed("Warteschlange")
                return None
            return job, out_path, out_path.name
        except Exception as e:
            messagebox.showerror(
                "Warteschlange",
                I18N.localized_text(
                    "Konnte den Job nicht erstellen: ",
                    I18N.raw_text(e)))
            return None

    def _open_batch(self):
        """Zeigt die Warteschlangen-View (Ultra) und gibt das Panel zurueck.
        Das Panel hat eine EIGENE Rip-Engine, damit es NICHT die Callbacks des
        Hauptfensters ueberschreibt (Verhalten wie das fruehere Batch-Fenster)."""
        self._show_view("queue")
        return self._batch_panel

    def _add_to_batch(self):
        """Fuegt den aktuell konfigurierten Rip (gewaehlter Titel + Spuren) der
        Warteschlange hinzu und oeffnet sie."""
        info = self._build_current_job()
        if not info:
            return
        job, _out_path, label = info
        bw = self._open_batch()
        try:
            bw.add_job(job, label)
            self._log(f"[Warteschlange] hinzugefügt: {label}", "DarkCyan")
        except Exception as e:
            messagebox.showerror(
                "Warteschlange", I18N.reviewed_text_or_raw(e))

    def _start_auto_rip(self):
        """Auto-Modus: rippt alle Episoden ab dem aktuell gewählten Titel
        nacheinander automatisch – ohne Nachfrage. Spur-Auswahl wird übernommen."""
        if self._ripping:
            return
        mode = self._mode.get()
        if mode not in ("Serie", "Anime"):
            messagebox.showinfo(
                "Auto-Rip",
                "Auto-Rip ist für Serien/Anime gedacht (mehrere Episoden nacheinander).")
            return
        if not self._title_order:
            messagebox.showerror("Fehler", "Keine Titel vorhanden – bitte erst scannen.")
            return
        if getattr(self, "_bdpl_running", False):
            messagebox.showinfo(
                "Auto-Rip",
                "Das bdpl-Tool holt gerade noch die Episodenreihenfolge.\n"
                "Bitte 2-3 Sekunden warten und erneut auf Auto klicken.")
            return
        if getattr(self, "_discdb_running", False):
            messagebox.showinfo(
                "Auto-Rip",
                "Die DiscDB-Abfrage (Community-Reihenfolge) läuft gerade noch.\n"
                "Bitte 2-3 Sekunden warten und erneut auf Auto klicken.")
            return
        # Sicherheits-Gate: Bei UNSICHERER Reihenfolge nicht stillschweigend
        # eine ganze Staffel falsch benennen – einmal nachfragen (im
        # unbeaufsichtigten Modus bewusst uebersprungen).
        if (getattr(self, "_order_confidence", "") == "unsicher"
                and str(self._cfg.get("UnattendedMode", "0")) != "1"):
            if not messagebox.askyesno(
                    "Reihenfolge unsicher",
                    "Die Episoden-Reihenfolge dieser Disc ist UNSICHER "
                    "(die Methoden widersprechen sich oder es gibt keine "
                    "disc-eigenen Signale).\n\n"
                    "Trotzdem alle Episoden automatisch rippen?\n\n"
                    "Empfehlung: Erst die erste Folge per 🖼 Vorschau prüfen "
                    "(Details stehen im Protokoll)."):
                return
        vals = self._cb_title.cget("values")
        cur  = self._cb_title.get()
        start_idx = vals.index(cur) if (vals and cur in vals) else 0
        total = len(vals) - start_idx
        if total < 1:
            return

        # Platzbedarf für alle Episoden ab Auswahl schätzen und prüfen
        needed = 0
        for i in range(start_idx, len(self._title_order)):
            try:
                needed += self._titles[self._title_order[i]].size_bytes or 0
            except Exception:
                pass
        out = self._txt_out.get().strip()
        space_line = ""
        if needed > 0 and out:
            try:
                ok_space, free = check_disk_space(Path(out), needed)
            except Exception:
                ok_space, free = True, 0
            space_line = f"\nGeschätzter Platzbedarf: ~{format_size(needed)}"
            if free:
                space_line += f"  (frei: {format_size(free)})"
            if not ok_space:
                if not messagebox.askyesno(
                        "Wenig Speicherplatz",
                        f"Für alle {total} Episoden werden ca. {format_size(needed)} benötigt, "
                        f"aber nur {format_size(free)} sind frei.\n\nTrotzdem starten?"):
                    return

        if not messagebox.askyesno(
                "Auto-Rip starten",
                f"{total} Episoden ab der aktuellen Auswahl automatisch nacheinander rippen?\n"
                f"{space_line}\n\n"
                f"Die jetzt gewählten Audio- und Untertitel-Spuren werden für alle Episoden übernommen."):
            return

        # Vorhandene überspringen: per Dauer-Einstellung (Standard: ja). Kein
        # Nachfragen mehr – in den Einstellungen abschaltbar.
        self._auto_skip_existing = (self._cfg.get("SkipExisting", "1") == "1")
        self._auto_skipped = 0

        # Spur-Auswahl jetzt festhalten, damit sie ab Episode 1 übernommen wird
        aud_sel = [i for i, v in enumerate(self._audio_checks) if v.get()]
        sub_sel = [i for i, v in enumerate(self._sub_checks)   if v.get()]
        self._saved_audio_labels = [self._audio_streams[i].label for i in aud_sel if i < len(self._audio_streams)]
        self._saved_sub_labels   = [self._sub_streams[i].label   for i in sub_sel if i < len(self._sub_streams)]
        self._saved_audio_langs  = [self._audio_streams[i].lang  for i in aud_sel if i < len(self._audio_streams)]
        self._saved_sub_langs    = [self._sub_streams[i].lang    for i in sub_sel if i < len(self._sub_streams)]
        self._auto_rip   = True
        self._auto_total = total
        self._auto_done  = 0
        self._auto_t0    = time.time()
        skip_txt = " (vorhandene werden übersprungen)" if self._auto_skip_existing else ""
        self._log(f"[Auto] Starte Auto-Rip für {total} Episoden{skip_txt}…", "Blue")
        self._start_rip()

    def _auto_resume_episode(self):
        """Startet die nächste Auto-Episode – aber nur, wenn nicht gestoppt wurde."""
        self._auto_after_id = None
        if self._auto_rip:
            self._start_rip()

    def _skip_to_next_auto(self):
        """Auto-Modus: aktuelle (bereits vorhandene) Episode überspringen und
        zur nächsten weitergehen – ohne zu rippen. Verhält sich wie ein
        abgeschlossener Rip, nur ohne Datei-Erzeugung."""
        self._auto_done += 1
        self._auto_skipped = getattr(self, "_auto_skipped", 0) + 1
        vals = self._cb_title.cget("values")
        cur  = self._cb_title.get()
        has_next = bool(vals) and cur in vals and (vals.index(cur) + 1) < len(vals)
        if has_next and self._auto_rip:
            self._next_episode()
            self._auto_after_id = self.after(150, self._auto_resume_episode)
            return
        # Disc fertig (alles vorhanden/gerippt)
        _sk = getattr(self, "_auto_skipped", 0)
        _tally = f" ({_sk} übersprungen)" if _sk else ""
        self._log(f"[Auto] Alle Episoden dieser Disc erledigt{_tally}.", "DarkGreen")
        if self._disc_letter:
            if self._eject_current():
                self._log(f"Disc ausgeworfen ({self._disc_letter}:).", "DarkCyan")
        show_toast("Disc fertig", "Bitte nächste Disc einlegen")
        self._ask_next_disc()

    def _auto_progress_note(self):
        """Liefert 'Episode x/y · noch ca. mm:ss' für den laufenden Auto-Lauf."""
        try:
            if not self._auto_rip or self._auto_total <= 0:
                return ""
            cur = min(self._auto_done + 1, self._auto_total)
            fragments = [
                "Episode ",
                I18N.raw_text(f"{cur}/{self._auto_total}"),
            ]
            if self._auto_done > 0 and self._auto_t0 > 0:
                avg = (time.time() - self._auto_t0) / self._auto_done
                remain = avg * (self._auto_total - self._auto_done)
                if remain > 0:
                    fragments.extend((
                        " · noch ca. ",
                        I18N.raw_text(format_secs(int(remain))),
                    ))
            return I18N.localized_text(*fragments)
        except Exception:
            return ""

    def _launch_engine_job(self, job) -> bool:
        """Startet einen GUI-Rip oder setzt den Zustand bei Busy sauber zurueck."""
        launch_error = ""
        self._workflow_rip_completed = False
        try:
            ffmpeg = str(getattr(self._engine, "ffmpeg", "") or "").strip()
            if not ffmpeg or not (Path(ffmpeg).is_file() or shutil.which(ffmpeg)):
                launch_error = ("ffmpeg ist für den Paket-Vollscan vor dem "
                                "sicheren MKV-Commit erforderlich. Bitte den "
                                "ffmpeg-Pfad in den Einstellungen setzen.")
            elif self._engine.start(job):
                self._spin_disc()
                self._update_workflow_stepper()
                return True
        except Exception:
            launch_error = "Rip-Start konnte nicht vorbereitet werden."
        self._ripping = False
        self._auto_rip = False
        self._auto_continue = False
        self._specials_active = False
        self._specials_then_next = False
        self._split_active = False
        try:
            self._btn_rip.configure(state="normal")
            self._btn_auto.configure(state="normal")
            self._btn_extras.configure(state="normal")
            self._btn_stop.configure(state="disabled")
            self._draw_disc(spinning=False)
        except Exception:
            pass
        self._update_workflow_stepper()
        if not launch_error:
            launch_error = ("Ein vorheriger Auftrag wird noch sauber beendet. "
                            "Bitte danach erneut starten.")
        self._log(f"[FEHLER] Rip-Start abgelehnt: {launch_error}", "Red")
        return False

    def _stop_rip(self):
        """STOPP = wirklich alles stoppen: Auto-Lauf aus, geplante Timer abbrechen,
        laufenden Rip-Prozess hart beenden. Kein weiterer Rip startet danach."""
        # 1) Auto-Lauf sofort entschärfen (vor Rückfragen, damit kein Timer mehr zündet)
        self._auto_rip      = False
        self._auto_continue = False
        self._bdpl_running  = False    # evtl. laufenden bdpl-Check nicht mehr abwarten
        self._bdpl_gen      = getattr(self, "_bdpl_gen", 0) + 1  # altes Ergebnis verfällt
        if self._auto_after_id is not None:
            try:
                self.after_cancel(self._auto_after_id)
            except Exception:
                pass
            self._auto_after_id = None
        # 2) laufenden Rip-Prozess hart beenden
        self._engine.stop()
        # 2b) laufenden SCAN abbrechen (makemkvcon samt Hilfsprozessen killen)
        if self._scan_thread and self._scan_thread.is_alive():
            self._scan_cancelled = True
            if self._scan_proc is not None:
                kill_process_tree(self._scan_proc)
                self._scan_proc = None
            self._log("[STOP] Scan wird abgebrochen…", "Red")
        # 2c) auch die nachgelagerte ISO-/Reihenfolgeanalyse beenden. Ein
        # bereits laufender Windows-Mount-Aufruf kann erst nach seiner
        # begrenzten Rückkehr auf den Abbruch reagieren; die UI sagt das offen.
        mount_stopping = False
        if getattr(self, "_iso_mount_running", False):
            try:
                cancel = getattr(self, "_iso_mount_cancel_event", None)
                if cancel is not None:
                    cancel.set()
                    mount_stopping = True
                self._pending_iso_mount = ""
                context = getattr(self, "_source_activity_context", None)
                RipperApp._set_source_activity(
                    self, context, "Abbruch wird durchgeführt",
                    detail=("Keine neuen Disc-Daten werden übernommen. "
                            "Ein Windows-Vorgang darf noch sauber zurückkehren."),
                    progress=None, state="running")
            except Exception:
                pass
        # 3) UI zurücksetzen
        self._btn_stop.configure(state="disabled")
        self._btn_rip.configure(state="normal")
        self._btn_auto.configure(state="normal")
        self._btn_scan.configure(state="normal")
        try:
            self._btn_drive_scan.configure(state="normal")
        except Exception:
            pass
        if mount_stopping:
            self._log(
                "[STOP] ISO-Analyse wird sicher beendet – es werden keine "
                "neuen Reihenfolge-Belege übernommen.", "Red")
        else:
            self._log(
                "[STOP] Komplett gestoppt – es startet kein weiterer Rip.",
                "Red")

    def _rip_extras(self):
        """Rippt den aktuell gewählten Titel als EXTRA in den Unterordner 'Extras'
        (z.B. <Ausgabe>/<Name>/Extras/<Extra-Name>.mkv) – ohne Episodennummerierung.
        Die gewählten Audio-/Untertitelspuren werden übernommen."""
        if self._ripping:
            messagebox.showwarning("Läuft", "Es läuft bereits ein Rip. Bitte warten.")
            return
        name = self._txt_name.get().strip()
        out  = self._txt_out.get().strip()
        if not name:
            messagebox.showerror("Fehler", "Kein Serien-/Filmname eingegeben!")
            return
        if not out:
            messagebox.showerror("Fehler", "Kein Ausgabe-Ordner gewählt!")
            return
        vals = self._cb_title.cget("values")
        sel  = self._cb_title.get()
        if not vals or not sel:
            messagebox.showerror("Fehler", "Kein Titel ausgewählt! Bitte oben einen Titel wählen "
                                            "(ggf. 'Alle Titel anzeigen' für Bonusmaterial).")
            return
        try:
            tid = self._title_order[vals.index(sel)]
        except (ValueError, IndexError):
            tid = self._title_order[0] if self._title_order else 0

        # Name des Extras abfragen (Vorschlag aus EP-Titel-Feld)
        default_name = self._txt_ep_title.get().strip() or "Extra"
        extra_name = simpledialog.askstring(
            "Extra-Name",
            "Name des Extras (z.B. 'Behind the Scenes', 'Deleted Scenes'):",
            initialvalue=default_name, parent=self)
        if not extra_name or not extra_name.strip():
            return
        extra_name = extra_name.strip()

        aud_sel = [i for i, v in enumerate(self._audio_checks) if v.get()]
        sub_sel = [i for i, v in enumerate(self._sub_checks)   if v.get()]
        audio_sids = [self._audio_streams[i].sid for i in aud_sel if i < len(self._audio_streams)]
        sub_sids   = [self._sub_streams[i].sid   for i in sub_sel if i < len(self._sub_streams)]

        self._remember_langs(aud_sel, sub_sel)   # Sprachwahl merken

        _t = self._titles.get(tid)
        self._last_rip_dur_secs = _t.duration_secs if _t else 0

        cfg_tmp = dict(self._cfg)
        cfg_tmp["OutputFolder"] = out
        # is_extra=True -> <Ausgabe>/<Name>/Extras/<Extra-Name>.mkv
        out_path = build_output_path(cfg_tmp, name, "", 1, 1, extra_name, "Serie", is_extra=True)

        job = RipJob()
        job.output_path = out_path
        if not self._bind_current_job_source(job):
            self._source_binding_failed("Extra-Quelle")
            return
        if job.output_expected_state not in ("absent", "file"):
            messagebox.showerror(
                "Ausgabeziel", "Das Ausgabeziel konnte nicht sicher geprueft werden.")
            return
        if job.output_expected_state == "file":
            if not messagebox.askyesno("Datei existiert",
                                        f"'{out_path.name}' existiert bereits.\nÜberschreiben?"):
                return
        if not messagebox.askyesno(
                "Extra rippen",
                f"Als Extra rippen nach:\n{out_path}\n\nJetzt rippen?"):
            return

        # UI-Zustand
        self._is_extra_rip = True
        self._ripping = True
        self._btn_rip.configure(state="disabled")
        self._btn_auto.configure(state="disabled")
        self._btn_extras.configure(state="disabled")
        self._btn_stop.configure(state="normal")
        self._progressbar.set(0)
        self._lbl_phase.configure(text="Vorbereitung (Extra)...")
        self._log(f"Starte Extra-Rip: {out_path.name}", "Blue")

        # Job aufbauen (wie normaler Rip, aber Extras-Pfad, keine Episodennummer)
        if (job.output_expected_state == "file"
                and not job.confirm_output_overwrite()):
            messagebox.showerror(
                "Ausgabeziel", "Die vorhandene Datei konnte nicht sicher "
                "zum Ueberschreiben gebunden werden.")
            return
        job.disc_index   = self._disc_index
        job.title_id     = tid
        job.audio_sids   = audio_sids
        job.sub_sids     = sub_sids
        job.audio_indices = aud_sel
        job.sub_indices   = sub_sel
        job.audio_langs  = [self._audio_streams[i].lang for i in aud_sel if i < len(self._audio_streams)]
        job.sub_langs    = [self._sub_streams[i].lang   for i in sub_sel if i < len(self._sub_streams)]
        job.mode         = "Serie"
        self._launch_engine_job(job)

    # ── Extras als Specials (S00) ─────────────────────────────────────────────

    def _rip_specials_start(self, auto=False):
        """Rippt die aussortierten Extras nacheinander als S00-Specials (Staffel 00).
        auto=True: vom Auto-Lauf aufgerufen (keine Rückfragen). Wirft nie."""
        try:
            if self._ripping and not auto:
                messagebox.showinfo("Specials", "Es läuft gerade ein Rip – bitte warten.")
                return
            extras = [t for t in getattr(self, "_extras_order", []) if t in self._titles]
            name = self._txt_name.get().strip()
            out  = self._txt_out.get().strip()
            if not extras:
                if not auto:
                    messagebox.showinfo(
                        "Specials",
                        "Keine Extras erkannt. Extras werden beim Scan anhand der "
                        "TMDB/AniList-Laufzeit aussortiert (oder über „Alle Titel anzeigen“ "
                        "siehst du alles).")
                return
            if not name or not out:
                if not auto:
                    messagebox.showerror("Fehler", "Name und Ausgabe-Ordner werden benötigt.")
                return
            if not auto:
                if not messagebox.askyesno(
                        "Extras als Specials rippen",
                        f"{len(extras)} Extra(s) als S00-Specials (Staffel 00) rippen?\n\n"
                        "Die Audio-/Untertitelspuren werden je Extra automatisch gewählt."):
                    return
            self._specials_queue = extras
            self._specials_idx   = 0
            self._specials_active = True
            self._log(f"[Specials] Starte {len(extras)} Extra(s) als S00…", "Blue")
            self._rip_next_special()
        except Exception:
            self._specials_active = False

    def _rip_next_special(self):
        """Rippt das nächste Extra der Specials-Kette oder schließt sie ab. Wirft nie."""
        try:
            if not self._specials_active:
                return
            if self._specials_idx >= len(self._specials_queue):
                self._specials_active = False
                self._log("[Specials] Alle Extras als Specials gerippt.", "DarkGreen")
                show_toast("Specials fertig", f"{len(self._specials_queue)} Extra(s)")
                if getattr(self, "_specials_then_next", False):
                    self._specials_then_next = False
                    if self._disc_letter and self._eject_current():
                        self._log(f"Disc ausgeworfen ({self._disc_letter}:).", "DarkCyan")
                    show_toast("Disc fertig", "Bitte nächste Disc einlegen")
                    self._ask_next_disc()
                else:
                    self._btn_rip.configure(state="normal")
                    self._btn_auto.configure(state="normal")
                    self._btn_extras.configure(state="normal")
                    self._btn_stop.configure(state="disabled")
                    self._draw_disc(spinning=False)
                return
            tid = self._specials_queue[self._specials_idx]
            self._rip_special_title(tid, self._specials_idx + 1)
        except Exception:
            self._specials_active = False

    def _rip_special_title(self, tid, num):
        """Baut und startet den Rip eines Extras als S00E{num}. Wirft nie."""
        try:
            self._select_title(tid)   # lädt Spuren + Auto-Auswahl
            aud_sel = [i for i, v in enumerate(self._audio_checks) if v.get()]
            sub_sel = [i for i, v in enumerate(self._sub_checks)   if v.get()]
            audio_sids = [self._audio_streams[i].sid for i in aud_sel if i < len(self._audio_streams)]
            sub_sids   = [self._sub_streams[i].sid   for i in sub_sel if i < len(self._sub_streams)]
            name = self._txt_name.get().strip()
            out  = self._txt_out.get().strip()
            year = self._txt_year.get().strip()
            _t = self._titles.get(tid)
            self._last_rip_dur_secs = _t.duration_secs if _t else 0
            cfg_tmp = dict(self._cfg); cfg_tmp["OutputFolder"] = out
            # Staffel 0 -> S00E{num}: Jellyfin erkennt S00 als Specials.
            # Selbst vergebener Extra-Name (aus dem VLC-Menü) statt „Extra NN“.
            ep_title = self._extra_name_for(tid, f"Extra {num:02d}")
            out_path = build_output_path(cfg_tmp, name, year, 0, num, ep_title, "Serie")
            job = RipJob()
            job.output_path = out_path
            if not self._bind_current_job_source(job):
                self._source_binding_failed("Specials-Quelle")
                self._specials_active = False
                return
            self._ripping = True
            self._is_extra_rip = False
            self._btn_rip.configure(state="disabled")
            self._btn_auto.configure(state="disabled")
            self._btn_extras.configure(state="disabled")
            self._btn_stop.configure(state="normal")
            self._progressbar.set(0)
            self._lbl_phase.configure(text=f"Special {num}…")
            self._log(f"[Specials] Starte S00E{num:02d}: {out_path.name}", "Blue")
            job.disc_index   = self._disc_index
            job.title_id     = tid
            job.output_path  = out_path
            job.audio_sids   = audio_sids
            job.sub_sids     = sub_sids
            job.audio_indices = aud_sel
            job.sub_indices   = sub_sel
            job.audio_langs  = [self._audio_streams[i].lang for i in aud_sel if i < len(self._audio_streams)]
            job.sub_langs    = [self._sub_streams[i].lang   for i in sub_sel if i < len(self._sub_streams)]
            job.mode         = "Serie"
            self._last_job       = job
            self._rip_retried    = False
            self._expected_audio = len(audio_sids)
            self._expected_sub   = len(sub_sids)
            self._launch_engine_job(job)
        except Exception as e:
            self._log(f"[Specials] Fehler beim Start: {e}", "Red")
            self._specials_active = False
            self._ripping = False

    # ── Disc-Info / Qualität (BDInfo-Stil, aus den Stream-Daten) ──────────────

    def _show_disc_info(self):
        """Zeigt Qualitäts-/Stream-Infos des gewählten Titels: Auflösung, Codec,
        FPS, Bitrate sowie alle Audio-/Untertitelspuren – damit du siehst, dass du
        die beste Qualität erwischst. Wirft nie."""
        try:
            vals = self._cb_title.cget("values")
            sel  = self._cb_title.get()
            if not vals or not sel:
                messagebox.showinfo("Disc-Info", "Kein Titel gewählt – bitte erst scannen.")
                return
            try:
                tid = self._title_order[vals.index(sel)]
            except (ValueError, IndexError):
                tid = self._title_order[0] if self._title_order else None
            t = self._titles.get(tid) if tid is not None else None
            if not t:
                messagebox.showinfo("Disc-Info", "Titel nicht gefunden.")
                return
            vids = [s for s in t.streams.values()
                    if "video" in (s.type_name or "").lower() or s.resolution]
            auds = get_audio_streams(t)
            subs = get_subtitle_streams(t)

            def _reslabel(res):
                try:
                    w = int(str(res).lower().split("x")[0].strip())
                except Exception:
                    return ""
                if w >= 3840: return "4K UHD"
                if w >= 1920: return "Full HD"
                if w >= 1280: return "HD"
                return "SD"

            win = ctk.CTkToplevel(self)
            win.title("Disc-Info / Qualität")
            win.geometry("560x560")
            win.lift(); win.attributes("-topmost", True)
            win.after(400, lambda: win.attributes("-topmost", False))
            ctk.CTkLabel(win, text=f"{t.mpls_nr:05d}.mpls   ·   {t.duration or '?'}   ·   "
                                   f"{format_size(t.size_bytes)}",
                         font=ultra.subtitle(), localize=False).pack(
                             pady=(14, 6), padx=14, anchor="w")

            box = ctk.CTkScrollableFrame(win, fg_color=C_CARD2, height=440)
            box.pack(fill="both", expand=True, padx=14, pady=(0, 8))

            def _section(title):
                ctk.CTkLabel(box, text=title, font=ultra.caption_font("bold"),
                             text_color=C_HEAD, anchor="w").pack(fill="x", padx=8, pady=(8, 2))

            def _row(text, color=None):
                kw = {"text_color": color} if color else {}
                ctk.CTkLabel(box, text="   " + text, anchor="w", justify="left",
                             wraplength=500, localize=False, **kw).pack(
                                 fill="x", padx=8, pady=1)

            _section("🎞  VIDEO")
            if vids:
                for s in vids:
                    rl = _reslabel(s.resolution)
                    parts = [p for p in (s.resolution,
                                         f"({rl})" if rl else "",
                                         s.codec_l or s.codec or s.codec_id,
                                         (s.fps + " fps") if s.fps else "",
                                         s.bitrate, s.aspect) if p]
                    _row("  ·  ".join(parts),
                         ultra_theme.C_SUCCESS_INK
                         if rl in ("4K UHD", "Full HD") else None)
            else:
                _row("—")

            _section(f"🔊  AUDIO ({len(auds)})")
            for s in auds:
                _row(s.label or (s.lang_name or s.lang or "?"))
            if not auds:
                _row("—")

            _section(f"💬  UNTERTITEL ({len(subs)})")
            for s in subs:
                _row(s.label or (s.lang_name or s.lang or "?"))
            if not subs:
                _row("—")

            ultra.ghost_button(
                win, "Schließen", win.destroy, width=120
            ).pack(pady=8)
            win.bind("<Escape>", lambda _event: win.destroy())
        except Exception as e:
            messagebox.showinfo("Disc-Info", f"Konnte Infos nicht anzeigen: {e}")

    # ── Whisper-Episodenerkennung (kostenlos, mkv-match.exe) ──────────────────

    def _find_mkvmatch(self):
        """Sucht die kostenlose mkv-match.exe an üblichen Orten. None, wenn nicht da."""
        import shutil, os
        cands = []
        p = self._cfg.get("MkvMatchPath", "")
        if p:
            cands.append(p)
        w = shutil.which("mkv-match")
        if w:
            cands.append(w)
        home = os.path.expanduser("~")
        for d in (str(cfg_mod.APP_DIR), os.path.join(home, "Desktop"),
                  os.path.join(home, "Downloads"), os.path.dirname(self._txt_out.get().strip() or "")):
            if d:
                cands.append(os.path.join(d, "mkv-match.exe"))
        for c in cands:
            try:
                if c and os.path.exists(c):
                    return c
            except Exception:
                continue
        return None

    def _whisper_match(self):
        """Startet die kostenlose Whisper-Episodenerkennung (mkv-match.exe). Erkennt
        Episoden am Dialog und benennt die fertigen MKVs um. Läuft eigenständig in
        der Weboberfläche des Tools. Wirft nie."""
        import subprocess
        exe = self._find_mkvmatch()
        if not exe:
            messagebox.showinfo(
                "Whisper-Episodenerkennung",
                "Dafür wird das KOSTENLOSE Tool „mkv-match.exe“ benötigt – es hat Whisper "
                "schon eingebaut, keine Installation nötig.\n\n"
                "So geht's einmalig:\n"
                "1.  mkv-match.exe aus den GitHub-Releases von „Jsakkos/mkv-episode-matcher“ "
                "herunterladen.\n"
                "2.  Auf den Desktop legen (oder in den Ultra-Ordner).\n"
                "3.  Hier erneut klicken.\n\n"
                "Es öffnet eine Weboberfläche – dort einmal ein (gratis) OpenSubtitles-Konto "
                "und deinen TMDb-Key eintragen, dann den Ausgabe-Ordner mit den gerippten "
                "Folgen scannen. Es erkennt die Episoden am Dialog und schlägt die "
                "Umbenennung vor (mit Vorschau, bevor etwas geändert wird).")
            return
        try:
            subprocess.Popen([exe], creationflags=0x08000000)
            self._log("[Whisper] mkv-match gestartet – Weboberfläche öffnet sich im Browser "
                      "(http://localhost:8001).", "DarkCyan")
            messagebox.showinfo(
                "Whisper-Episodenerkennung",
                "mkv-match wurde gestartet. Die Weboberfläche öffnet sich gleich im Browser "
                "(http://localhost:8001).\n\n"
                f"Scanne dort deinen Ausgabe-Ordner:\n{self._txt_out.get().strip() or 'D:/Media/Ultra'}\n\n"
                "Das Tool erkennt jede Folge am gesprochenen Dialog (Whisper) und benennt sie "
                "korrekt – unabhängig von Länge und Reihenfolge.")
        except Exception as e:
            messagebox.showerror(
                "Whisper-Episodenerkennung", I18N.raw_text(e))

    # ── Inhaltsbasierte Episodenerkennung (tvidentify · Gemini) ───────────────

    def _tvid_cfg(self):
        """Liest die tvidentify/Gemini-Einstellungen aus der Config. Wirft nie."""
        g = self._cfg.get
        return {
            "key":      (g("GoogleApiKey", "") or "").strip(),
            "model":    (g("TvIdentifyModel", "gemini-2.5-flash") or "").strip() or "gemini-2.5-flash",
            "provider": (g("TvIdentifyProvider", "google") or "").strip() or "google",
            "ocr":      (g("TvIdentifyOcr", "tesseract") or "").strip() or "tesseract",
            "cmd":      (g("TvIdentifyCmd", "") or "").strip(),
        }

    def _tvid_default_folder(self):
        """Bester Startordner: Staffel-Ordner der zuletzt gerippten MKV, sonst Ausgabe."""
        try:
            lm = getattr(self, "_last_mkv", None)
            if lm and Path(lm).parent.exists():
                return str(Path(lm).parent)
        except Exception:
            pass
        out = self._txt_out.get().strip()
        try:
            return out if out and Path(out).is_dir() else ""
        except Exception:
            return ""

    def _tvidentify_check_folder(self):
        """Manuelles Werkzeug: prueft die Folgen in einem Ordner per Inhalt
        (Untertitel-OCR + Gemini) und schlaegt korrekte Episodennummern vor.
        Laeuft im Hintergrund. Wirft nie."""
        if getattr(self, "_tvid_running", False):
            messagebox.showinfo("Inhaltsprüfung",
                                "Es läuft bereits eine Inhaltsprüfung. Bitte warten, "
                                "bis sie fertig ist.")
            return
        tv = self._tvid_cfg()
        if not tv["key"]:
            if messagebox.askyesno(
                "Inhaltsprüfung (Gemini)",
                "Dafür wird ein KOSTENLOSER Google-Gemini-Key gebraucht.\n\n"
                "Den bekommst du in 1 Minute im Google AI Studio "
                "(aistudio.google.com, Schaltfläche 'Get API key'). Danach den Key "
                "in den Einstellungen unter 'Inhaltsprüfung' eintragen.\n\n"
                "(Eine Schritt-für-Schritt-Anleitung liegt als tvidentify_setup.md "
                "im Projektordner.)\n\n"
                "Soll ich die Einstellungen jetzt öffnen?"):
                self._show_settings()
            return
        start = self._tvid_default_folder()
        folder = filedialog.askdirectory(
            title="Ordner mit den gerippten Folgen wählen",
            initialdir=(start or None))
        if not folder:
            return
        series = self._txt_name.get().strip()
        if not series:
            series = (simpledialog.askstring(
                "Serienname", "Name der Serie (für die Erkennung):",
                parent=self) or "").strip()
        if not series:
            messagebox.showinfo("Inhaltsprüfung", "Ohne Serienname geht es nicht.")
            return
        self._run_tvidentify(folder, series, manual=True)

    def _run_tvidentify(self, folder, series, manual=False,
                        order_context=None):
        """Startet tvidentify im Hintergrund-Thread; zeigt danach die Ergebnisse.
        Wirft nie."""
        from ..core import tv_identify as tvid
        safe_order_context = None
        if order_context is not None:
            try:
                snap = dict((order_context or {}).get("snapshot") or {})
                content_context = (order_context or {}).get("content_context")
                files = self._validated_content_files(
                    content_context, snap.get("order") or [],
                    snap.get("sig") or "")
                if (len(files) < 2
                        or len(files) != len(snap.get("order") or [])):
                    self._log("[Inhalt] Analyse nicht gestartet: Die Disc-"
                              "Dateien sind nicht mehr unverändert gebunden.",
                              "DarkOrange")
                    return False
                safe_order_context = {
                    "snapshot": snap,
                    "content_context": content_context,
                }
            except Exception:
                return False
        tv = self._tvid_cfg()
        self._tvid_running = True
        self._activity_text = "🧠 Inhaltsprüfung läuft…"
        self._log(f"[Inhalt] Prüfe Folgen per Gemini ({tv['model']}) in: {folder} … "
                  f"das kann je nach Anzahl ein paar Minuten dauern.", "DarkCyan")

        def _work():
            try:
                if (safe_order_context is not None
                        and not self._validated_content_files(
                            safe_order_context["content_context"],
                            safe_order_context["snapshot"].get("order") or [],
                            safe_order_context["snapshot"].get("sig") or "")):
                    res = {"ok": False, "results": [],
                           "error": "Disc-Dateien vor Analyse verändert"}
                else:
                    res = tvid.identify_folder(
                        folder, series, api_key=tv["key"], model=tv["model"],
                        provider=tv["provider"], cmd_override=tv["cmd"],
                        ocr_engine=tv["ocr"])
                if (safe_order_context is not None
                        and not self._validated_content_files(
                            safe_order_context["content_context"],
                            safe_order_context["snapshot"].get("order") or [],
                            safe_order_context["snapshot"].get("sig") or "")):
                    res = {"ok": False, "results": [],
                           "error": "Disc-Dateien während Analyse verändert"}
            except Exception as e:
                res = {"ok": False, "results": [],
                       "error": f"{type(e).__name__}: {e}", "stdout": "", "stderr": ""}
            self.after(0, lambda: self._tvidentify_done(
                folder, series, res, manual, safe_order_context))

        threading.Thread(target=_work, daemon=True).start()
        return True

    def _tvidentify_done(self, folder, series, res, manual,
                         order_context=None):
        """UI-Thread-Callback: Ergebnisse melden/anzeigen. Wirft nie."""
        self._tvid_running = False
        try:
            if (order_context is not None
                    and not self._validated_content_files(
                        (order_context or {}).get("content_context"),
                        ((order_context or {}).get("snapshot") or {}).get(
                            "order") or [],
                        ((order_context or {}).get("snapshot") or {}).get(
                            "sig") or "")):
                self._log("[Inhalt] Ergebnis verworfen: Die Disc-Dateien "
                          "haben sich seit dem Start geändert.", "DarkOrange")
                return
            if not res.get("ok"):
                err = (res.get("error", "") or "Unbekannter Fehler.")
                self._log(f"[Inhalt] Keine Erkennung möglich: {err[:200]}", "OrangeRed")
                if manual:
                    messagebox.showwarning(
                        "Inhaltsprüfung",
                        I18N.localized_text(
                            "Es konnte nichts erkannt werden.\n\n",
                            I18N.reviewed_text_or_raw(err[:600]),
                            "\n\nTipp: ffmpeg, Tesseract-OCR und MKVToolNix "
                            "müssen installiert sein und 'pip install "
                            "tvidentify' im selben Python gelaufen sein. "
                            "Details in tvidentify_setup.md."))
                return
            results = res.get("results", [])
            usable = [r for r in results
                      if r.get("season") is not None and r.get("episode") is not None]
            self._log(f"[Inhalt] {len(usable)} von {len(results)} Datei(en) erkannt.",
                      "DarkGreen")
            if order_context:
                self._apply_tvidentify_order(results, order_context)
            # Ein automatischer/unbeaufsichtigter Lauf darf keinen modalen
            # Ergebnisdialog in den naechsten Disc-Wechsel stellen. Seine
            # belastbare Aussage landet im Voting/Protokoll; die manuelle
            # Pruefung zeigt weiterhin die Umbenenn-Vorschau.
            if manual:
                self._show_tvidentify_results(folder, series, results)
        except Exception as e:
            self._log(f"[Inhalt] Anzeige-Fehler: {type(e).__name__}: {e}", "OrangeRed")

    def _apply_tvidentify_order(self, results, context):
        """Bindet eine VOLLSTAENDIGE tvidentify-Bijektion als Dialog-Stimme
        an den Disc-Snapshot. Ein Dritttool-Ergebnis bestaetigt nie allein;
        gespeichert wird nur ein familien-stabiler Konsens mit mindestens
        einer unabhaengigen zweiten Evidenzfamilie. Wirft nie."""
        try:
            from ..core.tv_identify import derive_content_order
            snap = dict((context or {}).get("snapshot") or {})
            files = self._validated_content_files(
                (context or {}).get("content_context"),
                snap.get("order") or [], snap.get("sig") or "")
            if len(files) != len(snap.get("order") or []):
                return False
            evidence = derive_content_order(
                files, snap.get("order") or [], results,
                expected_season=snap.get("staffel"),
                expected_start=snap.get("start_episode"))
            if not evidence.get("ok"):
                self._log(
                    "[Dialog] Keine Reihenfolge-Stimme: Die Inhaltspruefung "
                    "war nicht vollstaendig/eindeutig "
                    f"({evidence.get('reason') or 'unbekannt'}).",
                    "DarkOrange")
                return False
            mapping = " · ".join(
                f"{Path(item['file']).name} = E{int(item['episode']):02d}"
                for item in evidence.get("assignments", []))
            self._log("[Dialog] Vollstaendige Inhalts-Bijektion: " + mapping,
                      "DarkCyan")
            if evidence.get("expected_window_matches") is False:
                self._log(
                    f"[Dialog] Die Disc beginnt laut Inhalt bei Episode "
                    f"{evidence.get('start_episode')}; eingestellt war "
                    f"{snap.get('start_episode')}. Bitte Episodenstart pruefen.",
                    "DarkOrange")
            return self._apply_dialog_order_vote(
                evidence.get("order"), snap,
                label=("Dialog/Inhalt (kalibrierte Treffer)"
                       if evidence.get("calibrated") else
                       "Dialog/Inhalt (ohne kalibrierte Tool-Konfidenz)"),
                allow_confirm=bool(evidence.get("calibrated")))
        except Exception:
            return False

    def _apply_dialog_order_vote(self, dialog_order, snap, *, label="Dialog",
                                 allow_confirm=True):
        """Fuegt eine semantische Vollpermutation dem gespeicherten
        Struktur-Snapshot hinzu. Nur ein bestaetigter, familien-stabiler
        Konsens MIT Dialog darf lernen/speichern. Wirft nie."""
        try:
            from ..core.order_vote import decide_order
            current = tuple(int(x) for x in (snap.get("order") or []))
            dialog = tuple(int(x) for x in (dialog_order or []))
            if (len(current) < 2 or len(dialog) != len(current)
                    or len(set(dialog)) != len(dialog)
                    or set(dialog) != set(current)):
                return False
            methods = dict(snap.get("methods") or {})
            methods["Dialog"] = dialog
            result = decide_order(methods, current)
            best = tuple(result.get("best_order") or ())
            agrees = set(result.get("agree") or [])
            proven = bool(
                allow_confirm
                and result.get("confidence") == "bestaetigt"
                and result.get("family_stable")
                and int(result.get("n_families", 0) or 0) >= 2
                and "Dialog" in agrees
                and best == dialog)
            if not proven:
                shown = " → ".join(str(x) for x in dialog)
                calibration_note = (
                    " Die Dritttool-Konfidenz ist nicht kalibriert."
                    if not allow_confirm else "")
                self._log(
                    f"[Dialog] {label} ergibt {shown}, aber es fehlt ein "
                    "freigegebener, familien-stabiler Beweis."
                    + calibration_note + " Deshalb "
                    "wird nichts gesperrt, gespeichert oder angelernt.",
                    "DarkOrange")
                return False

            verified = dict(snap)
            verified["order"] = list(best)
            verified["methods"] = methods
            verified["verified_ground_truth"] = "content_consensus"
            verified["_verified_order_proof"] = _make_order_proof(
                "content_consensus", verified)
            if not self._persist_confirmed_order(verified):
                return False
            self._log(
                f"✓ [Dialog] {label} und unabhaengige Disc-Belege bestaetigen "
                "dieselbe vollstaendige Reihenfolge. Sie wurde sicher gemerkt.",
                "DarkGreen")

            # Nur dieselbe noch aktive Disc im UI umsortieren. Ein spaetes
            # Thread-Ergebnis darf niemals die inzwischen eingelegte naechste
            # Disc veraendern.
            eps = [self._titles[tid] for tid in self._title_order
                   if tid in self._titles]
            if (len(eps) >= 2 and verified.get("sig")
                    and self._disc_order_signature(eps) == verified["sig"]):
                self._apply_vote_order(best)
                self._order_confidence = "bestaetigt"
                self._order_vote_summary = dict(result)
                self._order_locked = True
                self._update_order_chip()
            return True
        except Exception:
            return False

    def _show_tvidentify_results(self, folder, series, results):
        """Ergebnis-Dialog mit Vorschau + optionalem Umbenennen (nur nach Klick)."""
        from ..core import tv_identify as tvid
        win = ctk.CTkToplevel(self)
        win.title("Inhaltsprüfung – Ergebnisse")
        win.geometry("760x540")
        win.transient(self)
        try:
            win.after(120, win.lift)
        except Exception:
            pass
        ctk.CTkLabel(win, text=f"Erkannte Folgen für: {series}",
                     font=ultra.subtitle()).pack(
                         anchor="w", padx=16, pady=(12, 2))
        ctk.CTkLabel(win, text=f"Ordner: {folder}", text_color=C_GRAY,
                     anchor="w").pack(fill="x", padx=16)
        scroll = ctk.CTkScrollableFrame(win, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=10, pady=8)

        rows = []   # (BooleanVar, src_path, dst_name, source_identity)
        for r in results:
            cur = r.get("file", "") or "?"
            s, e = r.get("season"), r.get("episode")
            if s is None or e is None:
                if r.get("duplicate_of"):
                    note = "Duplikat von " + str(r["duplicate_of"])
                else:
                    note = r.get("error") or "nicht erkannt"
                ctk.CTkLabel(scroll, text=f"•  {cur}   →   ⚠ {note}", anchor="w",
                             text_color=C_GRAY).pack(fill="x", padx=8, pady=3)
                continue
            ext = Path(cur).suffix or ".mkv"
            dst = tvid.plex_name(series, s, e, ext)
            same = (dst == cur)
            line = ctk.CTkFrame(scroll, fg_color=C_CARD2, corner_radius=8)
            line.pack(fill="x", padx=4, pady=3)
            txt = f"{cur}   →   S{s:02d}E{e:02d}"
            if same:
                ctk.CTkLabel(line, text="✓ " + txt + "   (Name passt bereits)",
                             anchor="w",
                             text_color=ultra_theme.C_SUCCESS_INK).pack(
                                 side="left", padx=10, pady=6)
            else:
                var = ctk.BooleanVar(value=True)
                ctk.CTkCheckBox(line, text="", width=24, variable=var,
                                checkbox_width=ultra_theme.TARGET_MIN,
                                checkbox_height=ultra_theme.TARGET_MIN).pack(
                                    side="left", padx=(10, 0))
                ctk.CTkLabel(line, text=txt, anchor="w").pack(
                    side="left", padx=8, pady=6)
                src_path = r.get("path") or str(Path(folder) / cur)
                identity = r.get("source_identity")
                if isinstance(identity, dict):
                    rows.append((var, src_path, dst, identity))

        bar = ctk.CTkFrame(win, fg_color="transparent")
        bar.pack(fill="x", padx=12, pady=(0, 10))

        def _apply():
            todo = [(sp, dn, ident)
                    for (v, sp, dn, ident) in rows if v.get()]
            if not todo:
                messagebox.showinfo("Umbenennen", "Nichts ausgewählt.")
                return
            if not messagebox.askyesno(
                "Umbenennen",
                f"{len(todo)} Datei(en) umbenennen?\n\n"
                "Vorhandene Zieldateien werden NICHT überschrieben."):
                return
            done = 0
            for sp, dn, ident in todo:
                try:
                    src_name = Path(sp).name
                    ok, err, renamed = tvid.rename_identified_file(
                        folder, sp, dn, ident)
                    if ok:
                        done += 1
                        self._log(
                            f"[Inhalt] Umbenannt: {src_name} → "
                            f"{Path(renamed).name}", "DarkGreen")
                    else:
                        self._log(
                            f"[Inhalt] Nicht umbenannt: {src_name}: {err}",
                            "DarkOrange")
                except Exception as ex:
                    self._log(f"[Inhalt] Fehler bei {sp}: {ex}", "OrangeRed")
            messagebox.showinfo("Umbenennen", f"{done} Datei(en) umbenannt.")
            win.destroy()

        if rows:
            ultra.primary_button(
                bar, f"Umbenennen anwenden ({len(rows)})", _apply, width=240
            ).pack(side="left")
        else:
            ctk.CTkLabel(bar, text="Nichts zum Umbenennen (alle Namen passen bzw. "
                         "nichts erkannt).", text_color=C_GRAY).pack(side="left", padx=4)
        ultra.ghost_button(
            bar, "Schließen", win.destroy, width=120
        ).pack(side="right")
        win.bind("<Escape>", lambda _event: win.destroy())

    def _bind_content_files(self, files, source_ids=None, disc_sig=""):
        """Bindet Analyse-Dateien unveraenderlich an Pfad+Dateiidentitaet.

        Spaete Thread-Ergebnisse duerfen dadurch weder Dateien einer neu
        eingelegten Disc noch inzwischen ersetzte MKVs mit einem alten
        Reihenfolge-Snapshot kombinieren. Liefert None bei jeder Unsicherheit.
        """
        try:
            from ..core.transcode import file_identity
            if isinstance(files, (str, bytes, bytearray)):
                return None
            paths, identities, seen = [], [], set()
            seen_identities = set()
            for raw_path in (files or []):
                path = Path(raw_path).resolve(strict=True)
                key = os.path.normcase(str(path))
                identity = file_identity(path)
                if (path.suffix.casefold() != ".mkv" or identity is None
                        or key in seen or identity in seen_identities):
                    # Zwei Pfade auf dasselbe Dateiobjekt (Hardlinks) sind
                    # keine zwei unabhaengigen Episoden.
                    return None
                seen.add(key)
                seen_identities.add(identity)
                paths.append(str(path))
                identities.append(identity)
            if len(paths) < 1:
                return None
            bound_ids = ()
            if source_ids is not None:
                if isinstance(source_ids, (str, bytes, bytearray)):
                    return None
                bound_ids = tuple(int(value) for value in source_ids)
                if (len(bound_ids) != len(paths)
                        or len(set(bound_ids)) != len(bound_ids)
                        or any(value < 0 for value in bound_ids)):
                    return None
            return {
                "files": tuple(paths),
                "identities": tuple(identities),
                "source_ids": bound_ids,
                "disc_sig": str(disc_sig or ""),
            }
        except Exception:
            return None

    def _validated_content_files(self, context, source_ids=None, disc_sig=None):
        """Loest nur eine noch unveraenderte interne Dateibindung auf."""
        try:
            from ..core.transcode import file_identity
            if not isinstance(context, dict):
                return []
            files = tuple(context.get("files") or ())
            identities = tuple(context.get("identities") or ())
            if len(files) < 1 or len(files) != len(identities):
                return []
            if source_ids is not None:
                expected_ids = tuple(int(value) for value in source_ids)
                if tuple(context.get("source_ids") or ()) != expected_ids:
                    return []
            if (disc_sig is not None
                    and str(context.get("disc_sig") or "") != str(disc_sig or "")):
                return []
            for path, expected in zip(files, identities):
                if file_identity(path) != expected:
                    return []
            return list(files)
        except Exception:
            return []

    def _maybe_auto_tvidentify(self, season_folder):
        """Auto-Hook nach dem Auto-Rip einer Disc (falls Option + Gemini-Key):
          - Mit Key: ALLE Folgen per Inhalt als vollständige Bijektion prüfen.
          - Ohne Key: vollständige Untertitel-Timing-Matrix versuchen;
            optional davor die Offline-Vorschau-Kette.

        Ein einzelner Anker bestätigt nur das Episodenfenster, niemals die
        relative Permutation der ganzen Disc.
        Läuft im Hintergrund, blockiert den Disc-Wechsel nicht. Wirft nie."""
        try:
            if str(self._cfg.get("TvIdentify", "0")) != "1":
                return
            if self._mode.get() not in ("Serie", "Anime"):
                return
            # Bereits geklärte Reihenfolge (gesperrt/gespeichert/von dir
            # bestätigt) -> keine automatische Gemini-Prüfung.
            if getattr(self, "_order_locked", False) or \
                    getattr(self, "_disc_human_confirmed", False):
                self._log("[Inhalt] Reihenfolge bereits geklärt – Gemini-Prüfung "
                          "übersprungen.", "DarkGreen")
                return
            conf = getattr(self, "_order_confidence", "")
            if conf not in ("unsicher", "wahrscheinlich", "ungeprueft"):
                return
            if getattr(self, "_tvid_running", False):
                return
            series = self._txt_name.get().strip()
            folder = str(season_folder or "")
            if not series or not folder or not Path(folder).is_dir():
                return
            tv = self._tvid_cfg()
            auto_ok = str(self._cfg.get("TvIdentify", "0")) == "1"
            snap = self._order_snapshot(series)
            files = [f for f in getattr(self, "_disc_ripped_files", [])
                     if Path(f).is_file()]
            if len(files) != len(snap.get("order") or []) or len(files) < 2:
                self._log("[Inhalt] Vollprüfung nicht möglich: Die aktuelle "
                          "Disc-Dateikette ist unvollständig.", "DarkOrange")
                return
            content_context = self._bind_content_files(
                files, snap.get("order") or [], snap.get("sig") or "")
            if content_context is None:
                self._log("[Inhalt] Vollprüfung nicht möglich: Die Datei-"
                          "Identitäten konnten nicht sicher gebunden werden.",
                          "DarkOrange")
                return
            files = self._validated_content_files(
                content_context, snap.get("order") or [],
                snap.get("sig") or "")
            if len(files) != len(snap.get("order") or []):
                return

            # Ein aktivierter KI-Weg prüft bewusst JEDE Datei. Die Resultate
            # werden danach nur als eine semantische Evidenzfamilie gezählt.
            if auto_ok and tv["key"]:
                self._log("[Inhalt] Prüfe alle Folgen als vollständige "
                          "Inhalts-Bijektion – keine Ein-Anker-Abkürzung.",
                          "DarkCyan")
                self._run_tvidentify(
                    folder, series, manual=False,
                    order_context={"snapshot": snap,
                                   "content_context": content_context})
                return

            # Kostenloser Offline-Weg: Vorschau-Kette für relative Ordnung;
            # wenn sie nichts Eindeutiges liefert, folgt die volle
            # Untertitel-Timing-Zuordnung gegen das Episodenfenster.
            if (str(self._cfg.get("PreviewChain", "1")) == "1"
                    and len(files) >= 2 and getattr(self, "_ffmpeg", "")):
                self._run_preview_chain(files, series, snap)
            else:
                self._run_full_subtitle_order(
                    files, series, snap, content_context)
        except Exception:
            pass

    def _run_full_subtitle_order(self, files, series, snap,
                                 content_context=None):
        """Kostenlose Vollzuordnung: Untertitel-Cue-Zeiten jeder MKV gegen
        jede Episode des erwarteten Fensters. Die Score-Matrix läuft im
        Hintergrund; nur eine vollständige Zeilen-/Spalten-/Globalmargen-
        Bijektion wird zur Dialog-Stimme. Wirft nie."""
        try:
            ffprobe = getattr(self, "_ffprobe", "")
            source_ids = [int(x) for x in (snap.get("order") or [])]
            context = content_context or self._bind_content_files(
                files, source_ids, snap.get("sig") or "")
            files = self._validated_content_files(
                context, source_ids, snap.get("sig") or "")
            if (not ffprobe or len(files) < 2
                    or len(files) != len(source_ids)
                    or len(set(source_ids)) != len(source_ids)):
                self._log("[Untertitel] Vollzuordnung nicht verfügbar "
                          "(ffprobe/Dateikette fehlt).", "DarkOrange")
                return
            season = int(snap.get("staffel") or 0)
            start = int(snap.get("start_episode") or 0)
            if season < 0 or start <= 0:
                return
            self._tvid_running = True
            self._activity_text = "Untertitel-Vollzuordnung läuft…"
            self._log("[Untertitel] Vergleiche alle Disc-Dateien mit allen "
                      "Episodenreferenzen (vollständige Matrix)…", "DarkCyan")

            def _work():
                evidence = {"ok": False, "reason": "runner_fehler"}
                try:
                    from ..core import sub_fingerprint as SF
                    mkv_times = {}
                    for source_id, path in zip(source_ids, files):
                        if self._validated_content_files(
                                context, source_ids,
                                snap.get("sig") or "") != files:
                            evidence = {"ok": False,
                                        "reason": "dateien_veraendert"}
                            break
                        times = SF.probe_sub_times(ffprobe, path)
                        if self._validated_content_files(
                                context, source_ids,
                                snap.get("sig") or "") != files:
                            evidence = {"ok": False,
                                        "reason": "dateien_veraendert"}
                            break
                        if len(times) < SF.MIN_CUES:
                            evidence = {"ok": False,
                                        "reason": "zu_wenige_datei_cues"}
                            break
                        mkv_times[source_id] = times
                    else:
                        refs = {}
                        for episode in range(start, start + len(files)):
                            if self._validated_content_files(
                                    context, source_ids,
                                    snap.get("sig") or "") != files:
                                evidence = {"ok": False,
                                            "reason": "dateien_veraendert"}
                                break
                            times = SF.fetch_reference_times(
                                series, season, episode)
                            if len(times) < SF.MIN_CUES:
                                evidence = {"ok": False,
                                            "reason": "referenz_fehlt"}
                                break
                            refs[episode] = times
                        else:
                            if self._validated_content_files(
                                    context, source_ids,
                                    snap.get("sig") or "") == files:
                                evidence = SF.match_episode_order(
                                    mkv_times, refs)
                            else:
                                evidence = {"ok": False,
                                            "reason": "dateien_veraendert"}
                except Exception:
                    evidence = {"ok": False, "reason": "runner_fehler"}
                self.after(0, lambda: self._full_subtitle_order_done(
                    evidence, snap, context))

            threading.Thread(target=_work, daemon=True).start()
        except Exception:
            self._tvid_running = False

    def _full_subtitle_order_done(self, evidence, snap,
                                  content_context=None):
        """UI-Callback der vollständigen Timing-Zuordnung. Wirft nie."""
        self._tvid_running = False
        try:
            files = self._validated_content_files(
                content_context, snap.get("order") or [],
                snap.get("sig") or "")
            if len(files) != len(snap.get("order") or []):
                self._log("[Untertitel] Ergebnis verworfen: Die Disc-Dateien "
                          "haben sich seit dem Start geändert.", "DarkOrange")
                return False
            if not (evidence or {}).get("ok"):
                self._log("[Untertitel] Keine eindeutige Vollzuordnung "
                          f"({(evidence or {}).get('reason') or 'unklar'}). "
                          "Es wird nichts geraten oder gespeichert.",
                          "DarkOrange")
                return False
            scores = " · ".join(
                f"E{int(item['episode']):02d} {int(float(item['score']) * 100)}%"
                for item in (evidence.get("assignments") or []))
            self._log("[Untertitel] Vollständige Timing-Bijektion: " + scores,
                      "DarkCyan")
            return self._apply_dialog_order_vote(
                evidence.get("order"), snap,
                label="Untertitel-Timing-Vollzuordnung")
        except Exception:
            return False

    # ── Disc-Menü auslesen (BD-J-JARs automatisch entpacken + analysieren) ───

    def _menu_inspect(self):
        """Öffnet die Menü-JARs der eingelegten Disc AUTOMATISCH (JAR = ZIP,
        kein WinRAR nötig) und schreibt im Klartext ins Protokoll, was drin
        steht: Warner-Klartexttabelle, Disney-Hauptfilm, BD-J-Episodenzahl,
        Playlist-Referenzen – und sagt ehrlich, was verwertbar ist. Läuft im
        Hintergrund. Wirft nie."""
        root = RipperApp._active_bdmv_root(self)
        if not root:
            messagebox.showinfo(
                "Disc-Menü auslesen",
                "Keine sicher gebundene Blu-ray-Struktur mit Menü-Dateien "
                "verfügbar. Disc, ISO oder BDMV-Ordner bitte erneut scannen.")
            return
        expected_token = str(
            getattr(self, "_disc_source_fingerprint", "") or "")
        generation = int(getattr(self, "_disc_gen", 0) or 0)
        title_key_snapshot = order_candidate_key([
            self._titles[tid] for tid in self._title_order
            if tid in self._titles])
        durs_snapshot = {}
        for tid in tuple(self._title_order):
            title = self._titles.get(tid)
            try:
                playlist = getattr(title, "mpls_nr", None)
                duration = int(getattr(
                    title, "duration_secs", 0) or 0)
            except Exception:
                continue
            if (title is not None
                    and bool(getattr(title, "has_mpls", False))
                    and type(playlist) is int
                    and 0 <= playlist <= 99_999
                    and duration > 0):
                durs_snapshot[playlist] = duration
        if re.fullmatch(
                r"bdmv3:[0-9a-f]{64}", expected_token) is None:
            return
        self._log("[Menü] Lese Disc-Menü automatisch aus (BDMV\\JAR)…", "DarkCyan")

        def _work():
            def _inspect_bound_source():
                from ..core.menu_static import diagnose_menu
                return diagnose_menu(
                    root, dict(durs_snapshot) or None)

            ok, value, reason = _run_bdmv_operation_sealed(
                root, expected_token, _inspect_bound_source)
            lines = (value if ok else [
                "[Menü] Ergebnis verworfen – die gebundene Quelle "
                f"ist nicht mehr unverändert ({reason})."])

            def _done():
                if (generation != int(getattr(self, "_disc_gen", 0) or 0)
                        or str(getattr(
                            self, "_disc_source_fingerprint", "") or "")
                        != expected_token
                        or order_candidate_key([
                            self._titles[tid]
                            for tid in self._title_order
                            if tid in self._titles])
                        != title_key_snapshot
                        or RipperApp._active_bdmv_root(self) != root):
                    return
                for line in lines:
                    self._log(line, "DarkCyan")

            self.after(0, _done)

        threading.Thread(target=_work, daemon=True).start()

    # ── Vorschau-Kette (Anime: „naechste Folge"-Vorschau belegt die Ordnung) ─

    def _preview_chain_check_folder(self):
        """Manuelles Werkzeug (Tools-Menü): prüft einen Ordner mit fertig
        gerippten Folgen offline per Vorschau-Kette – ideal, um die Erkennung
        an einer Staffel zu testen, deren Reihenfolge man kennt. Vergleicht
        die gefundene Kette mit der SxxEyy-Reihenfolge der Dateinamen.
        Läuft im Hintergrund. Wirft nie."""
        if getattr(self, "_tvid_running", False):
            messagebox.showinfo("Vorschau-Kette",
                                "Es läuft bereits eine Inhalts-/Ketten-Prüfung. "
                                "Bitte warten, bis sie fertig ist.")
            return
        ffmpeg  = getattr(self, "_ffmpeg", "")
        ffprobe = getattr(self, "_ffprobe", "")
        if not ffmpeg:
            messagebox.showwarning(
                "Vorschau-Kette",
                "Dafür wird ffmpeg gebraucht (in den Einstellungen bzw. im "
                "PATH). Bitte zuerst ffmpeg einrichten.")
            return
        start = self._tvid_default_folder()
        folder = filedialog.askdirectory(
            title="Ordner mit den gerippten Folgen wählen",
            initialdir=(start or None))
        if not folder:
            return
        mkvs = sorted(Path(folder).glob("*.mkv"))
        # Erwartete Reihenfolge aus den Dateinamen (SxxEyy); Dateien ohne
        # Muster werden mitgeprüft, aber ohne Soll-Vergleich.
        def _se(p):
            m = re.search(r"S(\d{1,2})E(\d{1,3})", p.name, re.IGNORECASE)
            return (int(m.group(1)), int(m.group(2))) if m else None
        with_se = [p for p in mkvs if _se(p)]
        if len(with_se) >= 2:
            files = sorted(with_se, key=_se)
            expected = [p.name for p in files]
        elif len(mkvs) >= 2:
            files, expected = list(mkvs), None     # nur Kette melden
        else:
            messagebox.showinfo(
                "Vorschau-Kette",
                "In diesem Ordner liegen weniger als zwei MKV-Dateien.")
            return
        if len(files) > 16:
            if not messagebox.askyesno(
                "Vorschau-Kette",
                f"{len(files)} Folgen gefunden – die Analyse dauert etwa "
                f"{len(files)}–{2 * len(files)} Minuten im Hintergrund. "
                f"Trotzdem starten?"):
                return

        self._tvid_running = True
        self._activity_text = "🔗 Vorschau-Kette läuft…"
        self._log(f"[Vorschau] Prüfe {len(files)} Folgen in: {folder} … "
                  f"(offline, dauert ein paar Minuten)", "DarkCyan")

        def _work():
            order = None
            try:
                from ..core import preview_chain as PC
                fmap = {}
                for p in files:
                    dur = int(probe_duration(ffprobe, str(p)) or 0) \
                        if ffprobe else 0
                    fmap[p.name] = (str(p), dur)
                order = PC.chain_for_files(ffmpeg, fmap)
            except Exception:
                order = None

            def _done():
                self._tvid_running = False
                try:
                    if order is None:
                        self._log("[Vorschau] Keine eindeutige Vorschau-Kette "
                                  "gefunden – diese Folgen haben keine (klar "
                                  "geschnittene) Nächste-Folge-Vorschau, oder "
                                  "das Material ist mehrdeutig.", "DarkOrange")
                        messagebox.showinfo(
                            "Vorschau-Kette",
                            "Keine eindeutige Vorschau-Kette gefunden.\n\n"
                            "Das heißt nicht, dass die Reihenfolge falsch ist – "
                            "nur, dass diese Folgen keine eindeutig zuordenbare "
                            "„Nächste Folge“-Vorschau haben.")
                        return
                    kette = " → ".join(order)
                    if expected is None:
                        self._log(f"[Vorschau] Gefundene Abspiel-Reihenfolge: "
                                  f"{kette}", "DarkCyan")
                        messagebox.showinfo(
                            "Vorschau-Kette",
                            "Gefundene Abspiel-Reihenfolge:\n\n" + kette)
                    elif list(order) == expected:
                        self._log(f"✓ [Vorschau] Kette bestätigt die Datei-"
                                  f"Reihenfolge lückenlos: {kette}", "DarkGreen")
                        messagebox.showinfo(
                            "Vorschau-Kette",
                            "✓ Die Vorschau-Kette bestätigt die Reihenfolge "
                            "der Dateien lückenlos:\n\n" + kette)
                    else:
                        self._log(f"⚠ [Vorschau] Kette widerspricht den Datei-"
                                  f"namen! Dateien: {' → '.join(expected)} – "
                                  f"Kette: {kette}", "OrangeRed")
                        messagebox.showwarning(
                            "Vorschau-Kette",
                            "⚠ Die Vorschau-Kette widerspricht der Reihenfolge "
                            "der Dateinamen!\n\nDateien:\n"
                            + " → ".join(expected) + "\n\nKette:\n" + kette
                            + "\n\nBitte per Vorschau/Inhaltsprüfung klären.")
                except Exception:
                    pass
            self.after(0, _done)

        threading.Thread(target=_work, daemon=True).start()

    def _run_preview_chain(self, files, series, snap):
        """Offline-Bestätigung der Reihenfolge über die NÄCHSTE-FOLGE-VORSCHAU
        (core/preview_chain): das Ende jeder gerippten Folge wird per Bild-
        Fingerprint gegen den Hauptteil aller anderen gehalten. Verketten sich
        die Folgen genau in der gerippten Reihenfolge, ist die Ordnung belegt
        – ohne KI, ohne Netz, nur ffmpeg + CPU. Wirft nie."""
        try:
            ffmpeg  = getattr(self, "_ffmpeg", "")
            ffprobe = getattr(self, "_ffprobe", "")
            context = self._bind_content_files(
                files, snap.get("order") or [], snap.get("sig") or "")
            bound_files = self._validated_content_files(
                context, snap.get("order") or [], snap.get("sig") or "")
            if (not ffmpeg or len(bound_files) < 2
                    or len(bound_files) != len(snap.get("order") or [])):
                return
            expected = [Path(f).name for f in bound_files]
            if len(set(expected)) != len(expected):
                return
            self._tvid_running = True          # dieselbe Einfach-Sperre
            self._activity_text = "🔗 Vorschau-Kette läuft…"
            self._log(f"[Vorschau] Prüfe die Reihenfolge offline über die "
                      f"Nächste-Folge-Vorschau ({len(files)} Folgen, dauert "
                      f"ein paar Minuten im Hintergrund)…", "DarkCyan")

            def _work():
                order = None
                try:
                    from ..core import preview_chain as PC
                    fmap = {}
                    for f in bound_files:
                        p = Path(f)
                        dur = int(probe_duration(ffprobe, str(p)) or 0) \
                            if ffprobe else 0
                        fmap[p.name] = (str(p), dur)
                    order = PC.chain_for_files(ffmpeg, fmap)
                except Exception:
                    order = None
                self.after(0, lambda: self._preview_chain_done(
                    order, expected, series, snap,
                    str(Path(bound_files[0]).parent), context))

            threading.Thread(target=_work, daemon=True).start()
        except Exception:
            self._tvid_running = False

    def _preview_chain_done(self, order, expected, series, snap, folder,
                            content_context=None):
        """UI-Callback der Vorschau-Kette. Wirft nie."""
        self._tvid_running = False
        try:
            files = self._validated_content_files(
                content_context, snap.get("order") or [],
                snap.get("sig") or "")
            expected_names = [Path(path).name for path in files]
            if (len(files) < 2
                    or len(files) != len(snap.get("order") or [])
                    or expected_names != list(expected or [])):
                self._log(
                    "[Vorschau] Ergebnis verworfen: Disc/Dateien haben sich "
                    "seit dem Start der Analyse geändert.", "DarkOrange")
                return False
            tv = self._tvid_cfg()
            auto_ok = str(self._cfg.get("TvIdentify", "0")) == "1"
            if order is None:
                self._log("[Vorschau] Keine eindeutige Vorschau-Kette gefunden "
                          "(kein oder uneindeutiges Vorschau-Material) – "
                          "prüfe stattdessen die vollständige "
                          "Untertitel-Timing-Matrix…",
                          "DarkOrange")
                if len(files) == len(snap.get("order") or []):
                    self._run_full_subtitle_order(
                        files, series, snap, content_context)
                return False
            if list(order) == list(expected):
                verified = dict(snap)
                verified["relative_order_verified"] = True
                verified["verified_ground_truth"] = "preview_chain"
                verified["_verified_order_proof"] = _make_order_proof(
                    "preview_chain", verified)
                if not self._persist_confirmed_order(verified):
                    self._log(
                        "[Vorschau] Der Beweis war eindeutig, konnte aber "
                        "nicht sicher gespeichert werden. Die Reihenfolge "
                        "wird deshalb nicht gesperrt.", "OrangeRed")
                    return False
                self._log("✓ [Vorschau] Die Nächste-Folge-Vorschauen bestätigen "
                          "die Reihenfolge lückenlos (offline, ohne KI) – "
                          "Reihenfolge verankert und sicher gemerkt.",
                          "DarkGreen")
                try:
                    eps = [self._titles[tid] for tid in self._title_order
                           if tid in self._titles]
                    if (len(eps) >= 2 and snap.get("sig")
                            and self._disc_order_signature(eps) == snap["sig"]):
                        self._order_confidence = "bestaetigt"
                        self._order_locked = True
                except Exception:
                    pass
                return True
            self._log("⚠ [Vorschau] Die Vorschau-Kette widerspricht der "
                      "gerippten Reihenfolge! Gerippt: "
                      + " → ".join(expected) + " – Kette: "
                      + " → ".join(order) + ". Bitte prüfen!", "OrangeRed")
            try:
                show_toast("Reihenfolge prüfen!",
                           "Die Vorschau-Kette widerspricht der gerippten "
                           "Reihenfolge – Details im Protokoll.")
            except Exception:
                pass
            if auto_ok and tv["key"] and Path(folder).is_dir():
                self._run_tvidentify(
                    folder, series, manual=False,
                    order_context={"snapshot": snap,
                                   "content_context": content_context})
            else:
                if len(files) == len(snap.get("order") or []):
                    self._run_full_subtitle_order(
                        files, series, snap, content_context)
            return False
        except Exception:
            return False

    # ── Ein-Anker-Prüfung (bestätigt nur das Episodenfenster) ────────────────

    def _order_snapshot(self, series) -> dict:
        """Haelt Kennung/Reihenfolge/Stimmen der AKTUELLEN Disc fest – die
        Inhalts-Pruefungen laufen im Hintergrund, und wenn ihr Ergebnis
        eintrifft, kann laengst die naechste Disc eingelegt sein. Wirft nie."""
        try:
            eps = [self._titles[tid] for tid in self._title_order
                   if tid in self._titles]
            order = [int(getattr(t, "mpls_nr", 0)) for t in eps
                     if getattr(t, "has_mpls", False)]
            if len(order) < 2:
                order = [int(getattr(t, "tid", 0)) for t in eps]
            vote = dict(getattr(self, "_order_vote_summary", {}) or {})
            return {
                "sig":       (self._disc_order_signature(eps)
                              if len(eps) >= 2 else ""),
                "order":     order,
                "methods":   dict(getattr(self, "_last_methods", None) or {}),
                "series":    series,
                "staffel":   self._staffel.get(),
                "start_episode": self._ep_value(),
                "mode":      self._mode.get(),
                "disc_name": getattr(self, "_disc_name", ""),
                "pattern_name": (strip_disc_markers(self._disc_name or "")
                                 or series),
                # Relative Ordnung und absolutes Episodenfenster sind zwei
                # getrennte Beweise. Ein einzelner Inhaltsanker darf diese
                # Felder niemals still zu einem Gesamtbeweis verschmelzen.
                "relative_confidence": getattr(
                    self, "_order_confidence", "ungeprueft"),
                "family_stable": bool(vote.get("family_stable", False)),
                "n_families": int(vote.get("n_families", 0) or 0),
                "numeric_only": bool(vote.get("numeric_only", False)),
            }
        except Exception:
            return {"series": series}

    def _run_anchor_check(self, series, snap=None):
        """Prüft nur die ERSTE gerippte Folge dieser Disc per Inhalt. Stimmt
        sie mit ihrem Dateinamen (SxxEyy) überein, ist ausschließlich das
        absolute Episodenfenster verankert. Die relative Permutation bleibt
        unverändert, solange sie nicht bereits separat vollständig bewiesen
        wurde. Stimmt der Anker nicht, folgt die volle Ordner-Prüfung.

        Zwei Wege: mit Gemini-Key liest tvidentify die Folge (OCR + KI);
        OHNE Key vergleicht der Untertitel-Timing-Abgleich (sub_fingerprint)
        die Einblendezeiten der MKV mit einer OpenSubtitles-Referenz –
        komplett ohne KI. Wirft nie."""
        try:
            first = getattr(self, "_anchor_first_mkv", None)
            self._anchor_first_mkv = None            # gilt nur einmal je Disc
            if not first:
                return
            first = Path(first)
            if not first.is_file():
                return
            m = re.search(r"S(\d{1,2})E(\d{1,3})", first.name, re.IGNORECASE)
            if not m:
                return                                # kein SxxEyy im Namen
            exp_s, exp_e = int(m.group(1)), int(m.group(2))
            if snap is None:
                snap = self._order_snapshot(series)
            disc_files = list(getattr(self, "_disc_ripped_files", []) or [])
            try:
                first_key = os.path.normcase(str(first.resolve()))
                disc_keys = {os.path.normcase(str(Path(path).resolve()))
                             for path in disc_files}
            except Exception:
                return
            if first_key not in disc_keys:
                disc_files.insert(0, str(first))
            content_context = self._bind_content_files(
                disc_files, snap.get("order") or [], snap.get("sig") or "")
            bound_files = self._validated_content_files(
                content_context, snap.get("order") or [], snap.get("sig") or "")
            try:
                bound_keys = {os.path.normcase(str(Path(path).resolve()))
                              for path in bound_files}
            except Exception:
                return
            if first_key not in bound_keys:
                return

            tv = self._tvid_cfg()
            if tv["key"]:
                self._run_anchor_gemini(
                    first, exp_s, exp_e, snap, series, tv, content_context)
            else:
                self._run_anchor_subs(
                    first, exp_s, exp_e, snap, series, content_context)
        except Exception:
            pass

    def _run_anchor_gemini(self, first, exp_s, exp_e, snap, series, tv,
                           content_context=None):
        """Anker-Weg 1: tvidentify (OCR + Gemini) auf GENAU einer Datei."""
        try:
            import shutil
            import tempfile
            from ..core.transcode import file_identity
            # Das externe Werkzeug bekommt eine EIGENSTAENDIGE Kopie. Ein
            # Hardlink waere ein schreibbarer Alias auf die bitgenaue Original-
            # MKV und koennte sie bei In-place-Aenderungen beschaedigen.
            tmp = None
            try:
                # Exklusiv/atomar erzeugt: Ein vorbestehender Nutzerordner darf
                # niemals geleert oder durch unser Cleanup entfernt werden.
                tmp = Path(tempfile.mkdtemp(
                    prefix=".ultra_anker_", dir=str(first.parent)))
                dst = tmp / first.name
                source_identity = file_identity(first)
                if source_identity is None:
                    raise OSError("Quelle nicht sicher gebunden")
                shutil.copyfile(str(first), str(dst))
                if (file_identity(first) != source_identity
                        or file_identity(dst) is None
                        or dst.stat().st_size != first.stat().st_size
                        or os.path.samefile(str(first), str(dst))):
                    raise OSError("keine unabhaengige, vollstaendige Kopie")
            except Exception:
                if tmp is not None:
                    shutil.rmtree(tmp, ignore_errors=True)
                self._log("[Anker] Eine sichere unabhängige Prüfkopie ließ "
                          "sich nicht anlegen (z. B. zu wenig Speicher) – "
                          "Ein-Anker-Prüfung übersprungen.", "DarkOrange")
                return

            self._tvid_running = True
            self._activity_text = "⚓ Anker-Prüfung läuft (Gemini)…"
            self._log(f"[Anker] Prüfe EINE Folge per Inhalt ({first.name}) – "
                      f"ein Treffer bestätigt nur deren Episodennummer, nicht "
                      f"die relative Reihenfolge der übrigen Dateien.",
                      "DarkCyan")

            def _work():
                from ..core import tv_identify as tvid
                try:
                    res = tvid.identify_folder(
                        str(tmp), series, api_key=tv["key"], model=tv["model"],
                        provider=tv["provider"], cmd_override=tv["cmd"],
                        ocr_engine=tv["ocr"])
                except Exception as e:
                    res = {"ok": False, "results": [],
                           "error": f"{type(e).__name__}: {e}"}
                finally:
                    if tmp is not None:
                        shutil.rmtree(tmp, ignore_errors=True)
                self.after(0, lambda: self._anchor_done(
                    res, (exp_s, exp_e), snap, str(first.parent),
                    content_context))

            threading.Thread(target=_work, daemon=True).start()
        except Exception:
            self._tvid_running = False

    def _run_anchor_subs(self, first, exp_s, exp_e, snap, series,
                         content_context=None):
        """Anker-Weg 2 (ohne Gemini-Key): Untertitel-TIMING-Abgleich.
        Die Einblendezeiten der gerippten MKV (auch Bild-Untertitel, kein OCR)
        werden mit OpenSubtitles-Referenzen der erwarteten Episode UND einer
        Nachbar-Episode (Gegenprobe) verglichen. Braucht subliminal + ffprobe;
        fehlt eines davon, wird still uebersprungen. Wirft nie."""
        try:
            ffprobe = getattr(self, "_ffprobe", "")
            if not ffprobe:
                return
            self._tvid_running = True
            self._activity_text = "⚓ Anker-Prüfung läuft (Untertitel-Timing)…"
            self._log(f"[Anker] Prüfe EINE Folge per Untertitel-Timing "
                      f"({first.name}, ohne KI) – ein Treffer bestätigt nur "
                      f"deren Episodennummer.", "DarkCyan")

            def _work():
                verdict, score, ctrl = "unklar", 0.0, 0.0
                grund = ""
                try:
                    from ..core import sub_fingerprint as SF
                    mkv_times = SF.probe_sub_times(ffprobe, first)
                    if len(mkv_times) < SF.MIN_CUES:
                        grund = ("kein/zu kurzer Untertitel-Stream in der MKV "
                                 f"({len(mkv_times)} Einblendungen)")
                    else:
                        ref = SF.fetch_reference_times(series, exp_s, exp_e)
                        if len(ref) < SF.MIN_CUES:
                            grund = ("keine Referenz-Untertitel gefunden "
                                     "(subliminal installiert? Netz?)")
                        else:
                            ctrl_ref = SF.fetch_reference_times(
                                series, exp_s, exp_e + 1)
                            verdict, score, ctrl = SF.decide_anchor(
                                mkv_times, ref, ctrl_ref)
                except Exception as e:
                    grund = f"{type(e).__name__}: {e}"

                def _done():
                    self._tvid_running = False
                    try:
                        if not self._validated_content_files(
                                content_context, snap.get("order") or [],
                                snap.get("sig") or ""):
                            self._log("[Anker] Ergebnis verworfen: Die Disc-"
                                      "Dateien haben sich geändert.",
                                      "DarkOrange")
                            return
                        pct, cpct = int(score * 100), int(ctrl * 100)
                        if verdict == "bestaetigt":
                            self._anchor_success(
                                snap, exp_s, exp_e,
                                quelle=f"Untertitel-Timing ({pct}% Treffer, "
                                       f"Gegenprobe {cpct}%)")
                        elif verdict == "widerspruch":
                            self._log(
                                f"⚠ [Anker] Untertitel-Timing widerspricht: "
                                f"die Datei passt besser zur NACHBAR-Episode "
                                f"({cpct}% vs. {pct}%) – die Reihenfolge dieser "
                                f"Disc stimmt vermutlich nicht! Bitte prüfen "
                                f"(⋯ → „Folgen per Inhalt prüfen“).",
                                "OrangeRed")
                        else:
                            reason = (
                                I18N.localized_text(
                                    I18N.raw_text(" ("),
                                    I18N.reviewed_text_or_raw(grund),
                                    I18N.raw_text(")"))
                                if grund else
                                I18N.localized_text(
                                    I18N.raw_text(f" ({pct}%"),
                                    " / Gegenprobe ",
                                    I18N.raw_text(f"{cpct}%)")))
                            self._log(
                                I18N.localized_text(
                                    "[Anker] Untertitel-Timing unklar",
                                    reason,
                                    " – Reihenfolge bleibt "
                                    "'wahrscheinlich'."),
                                "DarkOrange")
                    except Exception:
                        pass
                self.after(0, _done)

            threading.Thread(target=_work, daemon=True).start()
        except Exception:
            self._tvid_running = False

    def _anchor_done(self, res, expected, snap, folder,
                     content_context=None):
        """UI-Callback der Ein-Anker-Prüfung. Wirft nie."""
        self._tvid_running = False
        try:
            files = self._validated_content_files(
                content_context, snap.get("order") or [],
                snap.get("sig") or "")
            if not files:
                self._log("[Anker] Ergebnis verworfen: Die Disc-Dateien "
                          "haben sich seit dem Start geändert.", "DarkOrange")
                return
            exp_s, exp_e = expected
            got = None
            for r in (res or {}).get("results", []):
                if r.get("season") is not None and r.get("episode") is not None:
                    got = (int(r["season"]), int(r["episode"]))
                    break
            if not (res or {}).get("ok") or got is None:
                err = (res or {}).get("error", "") or "keine Erkennung"
                self._log(f"[Anker] Inhaltsprüfung lieferte kein Ergebnis "
                          f"({str(err)[:160]}) – Reihenfolge bleibt "
                          f"'wahrscheinlich'.", "DarkOrange")
                return
            if got == (exp_s, exp_e):
                self._anchor_success(snap, exp_s, exp_e,
                                     quelle="Gemini, 1 Anfrage statt aller Folgen")
                return
            self._log(f"⚠ [Anker] Inhalt widerspricht! Erwartet "
                      f"S{exp_s:02d}E{exp_e:02d}, erkannt S{got[0]:02d}E{got[1]:02d} "
                      f"– die Reihenfolge dieser Disc stimmt vermutlich NICHT. "
                      f"Prüfe jetzt alle Folgen…", "OrangeRed")
            series = snap.get("series", "")
            if series and Path(folder).is_dir():
                self._run_tvidentify(
                    folder, series, manual=False,
                    order_context={"snapshot": snap,
                                   "content_context": content_context})
        except Exception:
            pass

    def _anchor_success(self, snap, exp_s, exp_e, quelle=""):
        """Gemeinsamer Erfolgs-Pfad aller Anker-Wege.

        Ein Anker beweist die Identität genau einer Datei und damit höchstens
        den absoluten Episodenstart. Nur wenn ``snap`` zusätzlich eine separat
        bewiesene vollständige relative Kette trägt, darf gespeichert werden.
        Wirft nie.
        """
        try:
            relative_verified = bool(snap.get("relative_order_verified"))
            self._log(
                I18N.localized_text(
                    "✓ [Anker] Inhalt bestätigt ",
                    I18N.raw_text(f"S{exp_s:02d}E{exp_e:02d}"),
                    I18N.localized_text(
                        I18N.raw_text(" ("),
                        I18N.reviewed_text_or_raw(quelle),
                        I18N.raw_text(")"))
                    if quelle else "",
                    " – zusammen mit der separat bewiesenen vollständigen "
                    "Kette ist die Disc verankert."
                    if relative_verified else
                    " – der Episodenstart ist belegt; die Reihenfolge der "
                    "übrigen Dateien bleibt unbestätigt."),
                "DarkGreen" if relative_verified else "DarkCyan")
            try:
                show_toast(
                    "Episodenstart bestätigt",
                    f"Anker S{exp_s:02d}E{exp_e:02d} passt."
                    + (" Relative Kette war bereits bewiesen."
                       if relative_verified else ""))
            except Exception:
                pass
            if not relative_verified:
                return False
            prior_kind = str(snap.get("verified_ground_truth") or "")
            if snap.get("_verified_order_proof") != _make_order_proof(
                    prior_kind, snap):
                # Ein frei gesetztes ``relative_order_verified``-Feld ist kein
                # Herkunftsnachweis. Nur ein bereits intern belegter Kettenpfad
                # darf mit einem Anker kombiniert werden.
                return False
            verified = dict(snap)
            verified["verified_ground_truth"] = (
                verified.get("verified_ground_truth") or "relative_chain_anchor")
            if verified["verified_ground_truth"] != "relative_chain_anchor":
                verified["verified_ground_truth"] = "relative_chain_anchor"
            verified["_verified_order_proof"] = _make_order_proof(
                "relative_chain_anchor", verified)
            if not self._persist_confirmed_order(verified):
                return False
            # Liegt DIESELBE Disc noch ein, gilt sie ab sofort als bestätigt.
            eps = [self._titles[tid] for tid in self._title_order
                   if tid in self._titles]
            if (len(eps) >= 2 and snap.get("sig")
                    and self._disc_order_signature(eps) == snap["sig"]):
                self._order_confidence = "bestaetigt"
                self._order_locked = True
            return True
        except Exception:
            return False

    def _persist_confirmed_order(self, snap):
        """Trägt eine INHALTLICH bestätigte Reihenfolge in alle Gedächtnisse
        ein: Disc-Gedächtnis (nächstes Einlegen sortiert sofort richtig),
        seen_discs, Serien-Muster und Lern-Feedback. Arbeitet auf einem
        SNAPSHOT, weil beim Eintreffen des Ergebnisses evtl. schon die
        nächste Disc läuft. Wirft nie."""
        committed = False
        try:
            from ..core.config import (load_disc_orders_state,
                                       save_disc_orders, record_seen_disc)
            from ..core import order_vote as OV
            proof = str(snap.get("verified_ground_truth") or "")
            if (snap.get("_verified_order_proof") != _make_order_proof(
                        proof, snap)
                    or proof not in {"preview_chain", "content_consensus",
                                     "relative_chain_anchor"}):
                # Zentrale Write-Barriere: Hypothesen, Einzelanker und bloss
                # wahrscheinliche Ordnungen dürfen weder Disc-Gedächtnis noch
                # Lerngewichte vergiften.
                return False
            sig   = str(snap.get("sig") or "")
            order = [int(x) for x in (snap.get("order") or [])]
            if (not sig or len(order) < 2 or len(set(order)) != len(order)
                    or any(x < 0 for x in order)):
                return False
            _present, valid, d = load_disc_orders_state()
            if not valid or not isinstance(d, dict):
                try:
                    self._log("[Reihenfolge] Vorhandener Speicher ist nicht "
                              "lesbar; er bleibt unverändert.", "Red")
                except Exception:
                    pass
                return False
            d[sig] = order
            save_disc_orders(d)
            # atomic_write_text hat laut Projektvertrag absichtlich keinen
            # Rueckgabewert. Persistenz gilt deshalb erst nach einem exakten
            # Read-back als bestaetigt; sonst darf die UI nicht sperren.
            stored_present, stored_valid, stored = load_disc_orders_state()
            if (not stored_present or not stored_valid
                    or not isinstance(stored, dict)
                    or stored.get(sig) != order):
                try:
                    self._log("[Reihenfolge] Speichern nicht bestaetigt; "
                              "Reihenfolge bleibt entsperrt.", "Red")
                except Exception:
                    pass
                return False
            committed = True
            try:
                record_seen_disc(sig, title=snap.get("series", ""),
                                 disc_type=snap.get("mode", ""),
                                 disc_name=snap.get("disc_name", ""))
            except Exception:
                pass
            pat = OV.derive_pattern(order)
            if pat:
                key = OV.series_key(snap.get("pattern_name", ""),
                                    snap.get("staffel", ""))
                if key:
                    path = cfg_mod.APP_DIR / "series_patterns.json"
                    pats = OV.load_series_patterns(path)
                    pats[key] = {"pattern": pat, "count": len(order)}
                    OV.save_series_patterns(path, pats)
            lm = snap.get("methods") or {}
            if len(lm) >= 2:
                fpath = cfg_mod.APP_DIR / "order_feedback.json"
                store = OV.record_feedback(OV.load_feedback(fpath), lm, order)
                OV.save_feedback(fpath, store)
            return True
        except Exception:
            return committed

    # ── MakeMKV: Custom-Java (app_Java) für BD+/Schutz setzen ─────────────────

    def _set_makemkv_java(self):
        """Findet ein passendes Java (am besten JRE 8) und trägt es bei MakeMKV
        unter „Custom Java executable“ (app_Java) ein – nötig für manche
        BD+/AACS-geschützten Discs. Wirft nie."""
        try:
            from ripper_py.core.makemkv_java import (
                set_makemkv_java, find_java_for_makemkv, get_current_java,
                makemkv_running, makemkv_settings_path)

            if makemkv_running():
                messagebox.showwarning(
                    "MakeMKV: Custom-Java",
                    "MakeMKV läuft gerade. Bitte zuerst MakeMKV ganz schließen "
                    "und dann erneut auf diesen Menüpunkt klicken – sonst "
                    "überschreibt MakeMKV die Einstellung beim Schließen wieder.")
                return

            current = get_current_java()
            java = find_java_for_makemkv()
            if not java:
                messagebox.showwarning(
                    "MakeMKV: Custom-Java",
                    "Es wurde kein Java gefunden.\n\n"
                    "Bitte ein Oracle JRE 8 installieren (java.com), dann erneut "
                    "klicken. MakeMKV braucht das für die Schutz-Berechnung "
                    "mancher Blu-rays.")
                return

            msg = "Gefundenes Java:\n" + java + "\n\n"
            if current:
                msg += "Aktuell eingetragen:\n" + current + "\n\n"
                msg += "Soll der gefundene Pfad eingetragen werden (überschreibt)?"
            else:
                msg += "Bei MakeMKV als „Custom Java executable“ eintragen?"
            if not messagebox.askyesno("MakeMKV: Custom-Java", msg):
                return

            ok, info = set_makemkv_java(java_path=java, only_if_missing=False,
                                        skip_if_running=True)
            if ok:
                self._log("[MakeMKV] Custom-Java gesetzt: " + java, "DarkGreen")
                sp = makemkv_settings_path()
                messagebox.showinfo(
                    "MakeMKV: Custom-Java",
                    info + "\n\nGespeichert in:\n" + str(sp) +
                    "\n\nBeim nächsten MakeMKV-Start steht der Pfad im "
                    "Reiter „Schutz“.")
            else:
                messagebox.showwarning("MakeMKV: Custom-Java", info)
        except Exception as e:
            try:
                messagebox.showerror(
                    "MakeMKV: Custom-Java", I18N.raw_text(e))
            except Exception:
                pass

    # ── Lange Datei in Episoden aufteilen (Play-All/Kapitel) ──────────────────

    def _split_into_episodes(self):
        """Für den seltenen Fall, dass ALLE Folgen in EINER langen Playlist/Datei
        liegen (statt getrennter Episoden-Playlists): rippt die Datei einmal komplett
        und teilt sie danach exakt an den Abschnitts-Grenzen (PlayItems) in einzelne
        Episoden auf. Wirft nie."""
        try:
            if self._ripping:
                messagebox.showinfo("Aufteilen", "Es läuft gerade ein Rip – bitte warten.")
                return
            if self._mode.get() not in ("Serie", "Anime"):
                messagebox.showinfo("Aufteilen", "Nur für Serien/Anime sinnvoll.")
                return
            vals = self._cb_title.cget("values")
            sel  = self._cb_title.get()
            if not vals or not sel:
                messagebox.showinfo("Aufteilen", "Kein Titel gewählt.")
                return
            try:
                tid = self._title_order[vals.index(sel)]
            except (ValueError, IndexError):
                tid = self._title_order[0] if self._title_order else None
            t = self._titles.get(tid) if tid is not None else None
            if not t:
                messagebox.showinfo("Aufteilen", "Titel nicht gefunden.")
                return
            current_titles = [
                self._titles[current_tid]
                for current_tid in self._title_order
                if current_tid in self._titles]
            evidence = RipperApp._sealed_order_evidence(
                self, current_titles)
            if evidence is None or evidence.media_type != "BD":
                messagebox.showinfo(
                    "Aufteilen",
                    "Für diese Titelliste liegt keine unverändert versiegelte "
                    "Blu-ray-Analyse vor. Bitte die Quelle neu scannen.")
                return
            try:
                durs = dict(evidence.read.playlist_items).get(
                    int(getattr(t, "mpls_nr", -1)))
            except Exception:
                durs = None
            if not durs or len(durs) < 2:
                messagebox.showinfo(
                    "Aufteilen",
                    "Diese Datei hat keine getrennten Abschnitte – es gibt nichts "
                    "aufzuteilen. (Dafür müsste eine lange 'Alles abspielen'-Datei "
                    "mit mehreren Folgen am Stück gewählt sein.)")
                return
            # Bumper zaehlen nicht als Episode, bleiben aber zwingend in der
            # kumulierten Original-Zeitleiste. Ein blosses Herausfiltern wuerde
            # alle nachfolgenden Schnittpunkte verschieben.
            from ..core.split import build_split_plan
            split_plan = build_split_plan(durs, 300)
            if split_plan is None:
                messagebox.showinfo("Aufteilen",
                                    "Keine zwei episodenlangen Abschnitte erkannt.")
                return
            _bounds, episode_count = split_plan
            episode_durs = [float(d) for d in durs if float(d) >= 300]
            name = self._txt_name.get().strip()
            out  = self._txt_out.get().strip()
            if not name or not out:
                messagebox.showerror("Fehler", "Name und Ausgabe-Ordner werden benötigt.")
                return
            mins = ", ".join(f"{int(d)//60}:{int(d)%60:02d}"
                             for d in episode_durs)
            if not messagebox.askyesno(
                    "In Episoden aufteilen",
                    f"{episode_count} Episoden erkannt ({mins}).\n\n"
                    "Die Datei wird EINMAL komplett gerippt und danach an diesen "
                    "Grenzen verlustfrei in einzelne Episoden geteilt. Die "
                    "Gesamtdatei bleibt anschließend bewusst als "
                    "Sicherheitskopie erhalten.\n\nStarten?"):
                return
            # Whole-Rip vorbereiten
            self._split_durs    = list(durs)
            self._split_count   = episode_count
            self._split_season  = int(self._staffel.get() or "1")
            self._split_base_ep = self._ep_value()
            self._split_active  = True

            aud_sel = [i for i, v in enumerate(self._audio_checks) if v.get()]
            sub_sel = [i for i, v in enumerate(self._sub_checks)   if v.get()]
            audio_sids = [self._audio_streams[i].sid for i in aud_sel if i < len(self._audio_streams)]
            sub_sids   = [self._sub_streams[i].sid   for i in sub_sel if i < len(self._sub_streams)]
            self._last_rip_dur_secs = t.duration_secs or 0
            master_token = f"{os.getpid()}-{time.time_ns()}"
            whole = Path(out) / (
                f"{safe_filename(name)}_GESAMT-Sicherheitskopie-"
                f"{master_token}.mkv")
            job = RipJob()
            job.output_path = whole
            if not self._bind_current_job_source(job):
                self._source_binding_failed("Aufteilen-Quelle")
                return

            self._ripping = True
            self._btn_rip.configure(state="disabled")
            self._btn_auto.configure(state="disabled")
            self._btn_extras.configure(state="disabled")
            self._btn_stop.configure(state="normal")
            self._progressbar.set(0)
            self._lbl_phase.configure(text="Gesamt-Rip (wird danach geteilt)…")
            self._log(f"[Aufteilen] Rippe Gesamtdatei, teile danach in "
                      f"{episode_count} Episoden…", "Blue")

            job.disc_index   = self._disc_index
            job.title_id     = tid
            job.output_path  = whole
            job.audio_sids   = audio_sids
            job.sub_sids     = sub_sids
            job.audio_indices = aud_sel
            job.sub_indices   = sub_sel
            job.audio_langs  = [self._audio_streams[i].lang for i in aud_sel if i < len(self._audio_streams)]
            job.sub_langs    = [self._sub_streams[i].lang   for i in sub_sel if i < len(self._sub_streams)]
            job.mode         = "Serie"
            self._last_job       = job
            self._rip_retried    = False
            self._expected_audio = len(audio_sids)
            self._expected_sub   = len(sub_sids)
            self._launch_engine_job(job)
        except Exception as e:
            self._split_active = False
            self._ripping = False
            messagebox.showerror("Aufteilen", f"Fehler: {e}")

    def _do_split(self, whole_mkv):
        """Teilt die fertige Gesamtdatei mit mkvmerge an den Abschnitts-Grenzen in
        einzelne Episoden und benennt sie S{Staffel}E{Folge}. Läuft im Thread."""
        durs   = list(self._split_durs)
        episode_count = int(getattr(self, "_split_count", 0) or 0)
        season = self._split_season
        base   = self._split_base_ep
        name   = self._txt_name.get().strip()
        out    = self._txt_out.get().strip()
        year   = self._txt_year.get().strip()
        ep_titles = dict(getattr(self, "_ep_titles", {}) or {})
        cfg_snapshot = dict(getattr(self, "_cfg", {}) or {})
        self._split_active = False

        def _hms(s):
            s = float(s)
            return f"{int(s//3600):02d}:{int((s%3600)//60):02d}:{int(s%60):02d}.{int((s*1000)%1000):03d}"

        def _work():
            ok, msg = False, ""
            parts = []
            try:
                from ..core.split import build_split_plan
                split_plan = build_split_plan(durs, 300)
                if split_plan is None:
                    raise ValueError("Abschnitts-Zeitleiste ist nicht belastbar")
                raw_bounds, planned_count = split_plan
                if episode_count != planned_count:
                    raise ValueError("Episodenzahl hat sich vor dem Split geaendert")
                bounds = [_hms(value) for value in raw_bounds]
                split_token = f"{os.getpid()}-{threading.get_ident()}-{time.time_ns()}"
                base_out = str(Path(whole_mkv).with_name(
                    f".{safe_filename(name)}.{split_token}.teil.mkv"))
                cmd = [self._mkvmerge, "-o", base_out,
                       "--split", "timestamps:" + ",".join(bounds), str(whole_mkv)]
                import subprocess
                r = subprocess.run(cmd, capture_output=True, text=True,
                                   creationflags=0x08000000, timeout=3600)
                if r.returncode not in (0, 1):
                    msg = (r.stderr or r.stdout or "mkvmerge-Fehler")[-300:]
                else:
                    # entstandene Teile -001,-002,… den Episoden zuordnen
                    stem = Path(base_out).stem
                    parts = sorted(Path(out).glob(stem + "-*.mkv"))
                    cfg_tmp = dict(cfg_snapshot)
                    cfg_tmp["OutputFolder"] = out
                    destinations = []
                    for i in range(episode_count):
                        ep_n = base + i
                        dst = build_output_path(
                            cfg_tmp, name, year, season, ep_n,
                            ep_titles.get(ep_n, ""), "Serie")
                        destinations.append(dst)
                    from ..core.split import commit_split_parts
                    ok, msg = commit_split_parts(
                        parts, destinations, whole_mkv,
                        mkvmerge=self._mkvmerge, ffmpeg=self._ffmpeg)
            except Exception as e:
                msg = str(e)[-300:]
            finally:
                if not ok:
                    # Nur eindeutig zu diesem Split gehörende Staging-Dateien.
                    for part in parts:
                        try:
                            part.unlink(missing_ok=True)
                        except Exception:
                            pass

            def _fin():
                self._ripping = False
                self._btn_rip.configure(state="normal")
                self._btn_auto.configure(state="normal")
                self._btn_extras.configure(state="normal")
                self._btn_stop.configure(state="disabled")
                self._draw_disc(spinning=False)
                if ok:
                    self._log(f"[Aufteilen] Fertig – {msg}.", "DarkGreen")
                    show_toast("Aufteilen fertig", msg)
                else:
                    self._log(f"[Aufteilen] Fehlgeschlagen: {msg}", "Red")
                    messagebox.showwarning("Aufteilen", f"Aufteilen fehlgeschlagen:\n{msg}")
            self.after(0, _fin)

        self._lbl_phase.configure(text="Teile in Episoden…")
        self._log("[Aufteilen] Teile die Gesamtdatei mit mkvmerge…", "DarkCyan")
        threading.Thread(target=_work, daemon=True).start()

    # ── VLC-Absicherung ──────────────────────────────────────────────────────

    def _folder_vlc_target(self) -> str:
        """Liefert nur für die unveränderte Ordnerquelle eine Blu-ray-MRL."""
        try:
            if not str(self._drive_var.get() or "").startswith("folder:"):
                return ""
            probe = RipJob()
            if not self._bind_current_job_source(probe):
                return ""
            from .virtual_menu_dialog import resolve_bluray_source
            return resolve_bluray_source(self)
        except Exception:
            return ""

    def _vlc_stream_source(self):
        """MakeMKV entschlüsselt die Quelle und stellt sie als Stream bereit; VLC
        spielt sie ab – funktioniert auch bei kopiergeschützten Discs (VLC allein
        nicht). So kannst du sehen, welcher Titel welche Episode ist."""
        if not self._vlc_available():
            return
        drive_val = self._drive_var.get()
        if drive_val.startswith("iso:"):
            source = f"iso:{drive_val[4:]}"
        elif drive_val.startswith("folder:"):
            probe = RipJob()
            if not self._bind_current_job_source(probe):
                self._source_binding_failed("MakeMKV-Stream")
                return
            source = f"file:{probe.folder_path}"
        elif drive_val.startswith("disc:"):
            source = f"disc:{self._disc_index}"
        else:
            messagebox.showinfo("MakeMKV-Stream", "Keine Quelle erkannt. "
                                "Erst scannen oder eine ISO öffnen.")
            return
        if self._stream_proc:                       # alten Stream beenden
            makemkv_stream_stop(self._stream_proc)
            self._stream_proc = None
        self._stream_proc = makemkv_stream_start(self._makemkv, source)
        if not self._stream_proc:
            messagebox.showerror("MakeMKV-Stream", "Stream konnte nicht gestartet werden "
                                                   "(MakeMKV-Pfad prüfen).")
            return
        self._log("[VLC] MakeMKV-Stream gestartet (entschlüsselt) – Titel-Webseite öffnet…", "DarkCyan")
        import webbrowser

        def _open_page():
            # Stirbt der Server sofort (Port 51000 belegt, Quelle nicht lesbar),
            # waere die Webseite kommentarlos leer -> stattdessen klar melden.
            p = self._stream_proc
            if p is not None and p.poll() is not None:
                self._stream_proc = None
                messagebox.showerror(
                    "MakeMKV-Stream",
                    "Der Stream-Server wurde sofort wieder beendet.\n\n"
                    "Häufigste Ursachen: Port 51000 ist belegt (läuft noch ein alter "
                    "Stream/anderes Programm?) oder die Quelle ließ sich nicht lesen.")
                return
            # MakeMKVs Stream-Webseite listet ALLE Titel der Disc auf; ein Klick
            # spielt den (entschlüsselten) Titel in VLC ab.
            webbrowser.open("http://127.0.0.1:51000/")
        self.after(3000, _open_page)
        messagebox.showinfo(
            "MakeMKV → VLC (entschlüsselt)",
            "MakeMKV entschlüsselt die Disc/ISO.\n\n"
            "Es öffnet sich eine Webseite mit ALLEN Titeln der Disc (mit Laufzeit).\n"
            "Dort einen Titel anklicken → er wird in VLC abgespielt. So siehst du,\n"
            "welcher Titel welche Episode ist.\n\n"
            "Falls die Seite leer ist, kurz warten und neu laden (MakeMKV liest erst ein).\n"
            "Beenden über VLC-Menü → „■ MakeMKV-Stream beenden“.")

    def _vlc_stream_stop(self):
        if self._stream_proc:
            makemkv_stream_stop(self._stream_proc)
            self._stream_proc = None
            self._log("[VLC] MakeMKV-Stream beendet.", "Gray")
        else:
            messagebox.showinfo("MakeMKV-Stream", "Es läuft gerade kein Stream.")

    def _vlc_available(self) -> bool:
        if self._vlc and Path(self._vlc).exists():
            return True
        messagebox.showwarning(
            "VLC nicht gefunden",
            "VLC wurde nicht gefunden. Bitte VLC installieren oder den Pfad in den "
            "Einstellungen (Feld „VLC Pfad“) eintragen.")
        return False

    def _vlc_check_result(self):
        """Letzte gerippte MKV in VLC abspielen – zum Prüfen, ob die Episode stimmt."""
        if not self._vlc_available():
            return
        if not self._last_mkv or not Path(self._last_mkv).exists():
            messagebox.showinfo("VLC", "Noch keine fertige Datei vorhanden. "
                                       "Bitte erst eine Episode rippen.")
            return
        ok, err = vlc_play(self._vlc, str(self._last_mkv))
        if ok:
            self._log(f"[VLC] Ergebnis-Vorschau: {Path(self._last_mkv).name}", "DarkCyan")
        else:
            messagebox.showerror(
                "VLC", I18N.reviewed_text_or_raw(err))

    def _vlc_check_source(self):
        """Disc/ISO DIREKT in VLC öffnen. Da MakeMKVs Entschlüsselung (libmmbd) für
        VLC aktiv ist, spielt VLC auch geschützte Blu-rays ab. Über „Wiedergabe →
        Titel“ siehst du, welcher Titel welche Episode ist."""
        if not self._vlc_available():
            return
        drive_val = self._drive_var.get()
        dt = (getattr(self, "_disc_type", "") or "").upper()
        if drive_val.startswith("iso:"):
            iso = drive_val[4:]
            iso_uri = iso.replace("\\", "/")   # URIs brauchen Vorwaerts-Slashes
            # Bei BD-ISO als Blu-ray öffnen (libmmbd entschlüsselt), sonst direkt
            target = f"bluray:///{iso_uri}" if dt == "BD" else iso
        elif drive_val.startswith("folder:"):
            target = self._folder_vlc_target()
            if not target:
                self._source_binding_failed("VLC-Quelle")
                return
        elif self._disc_letter:
            letter = self._disc_letter.rstrip(":")
            if dt == "BD":
                target = f"bluray:///{letter}:\\"
            elif dt == "DVD":
                target = f"dvd:///{letter}:\\"
            else:
                target = f"{letter}:\\"
        else:
            messagebox.showinfo("VLC", "Keine Quelle erkannt. Erst scannen oder eine ISO öffnen.")
            return
        ok, err = vlc_play(self._vlc, target, extra_args=["--vout=direct3d9"])
        if ok:
            self._log(f"[VLC] Quelle in VLC geöffnet ({target}). "
                      "Im VLC unter „Wiedergabe → Titel“ die Episoden durchsehen.", "DarkCyan")
        else:
            messagebox.showerror(
                "VLC", I18N.reviewed_text_or_raw(err))

    def _vlc_titlecheck(self):
        """Öffnet die Disc in VLC im Menü-/Disc-Modus. VLC führt das Menü selbst aus
        (auch BD-J/Java!) und spielt den echten Film. Über Wiedergabe -> Titel zeigt
        VLC den laufenden Titel mit einem PUNKT = die echte Playlist. Bester manueller
        Weg gegen Fake-Playlists (Screen-Pass-Schutz)."""
        if not self._vlc_available():
            return
        drive_val = self._drive_var.get()
        dt = (getattr(self, "_disc_type", "") or "").upper()
        if drive_val.startswith("iso:"):
            iso = drive_val[4:]
            # DVD-ISO NICHT als bluray:// oeffnen (falsches Modul) – VLC spielt
            # die ISO direkt inkl. DVD-Menue. BD-ISO als URI mit /-Slashes.
            if dt == "DVD":
                target = iso
            else:
                iso_uri = iso.replace("\\", "/")
                target = f"bluray:///{iso_uri}"
        elif drive_val.startswith("folder:"):
            target = self._folder_vlc_target()
            if not target:
                self._source_binding_failed("VLC-Menü")
                return
        elif self._disc_letter:
            letter = self._disc_letter.rstrip(":")
            # Standard = Blu-ray; nur echtes DVD (VIDEO_TS, kein BDMV) -> dvd://
            is_dvd = False
            try:
                is_dvd = (Path(f"{letter}:/VIDEO_TS").is_dir()
                          and not Path(f"{letter}:/BDMV").is_dir())
            except Exception:
                is_dvd = (dt == "DVD")
            target = f"dvd:///{letter}:\\" if is_dvd else f"bluray:///{letter}:\\"
        else:
            messagebox.showinfo("VLC", "Keine Quelle erkannt. Erst scannen oder eine ISO öffnen.")
            return
        # direct3d9: DX11 kann das BD-J-Menue-Overlay (YUVA) nicht blenden
        # ("blending YUVA to DX11 failed"-Spam, Menue unsichtbar).
        ok, err = vlc_play(self._vlc, target, extra_args=["--vout=direct3d9"])
        if not ok:
            messagebox.showerror(
                "VLC", I18N.reviewed_text_or_raw(err))
            return
        self._log("[VLC] Disc im Menü-Modus geöffnet – Titel-Punkt-Trick (siehe Hinweis).",
                  "DarkCyan")
        messagebox.showinfo(
            "Echte Playlist finden (VLC-Titel-Punkt)",
            "VLC öffnet jetzt die Disc und spielt das Menü ab. Das klappt auch bei "
            "Java/BD-J-Discs, weil VLC das Menü wirklich ausführt.\n\n"
            "So findest du die ECHTE Playlist:\n"
            "1.  Warten, bis der Hauptfilm läuft (ggf. im Menü auf Abspielen klicken).\n"
            "2.  Oben im VLC: Wiedergabe  ->  Titel.\n"
            "3.  Der Titel mit dem PUNKT davor ist der echte Film.\n"
            "4.  Merke dir seine LÄNGE – in Ultra ist das der Titel mit derselben "
            "Laufzeit (meist der längste, [1]).\n\n"
            "Das ist der zuverlässigste manuelle Weg gegen die Fake-Playlists.")

    def _virtual_menu_query(self):
        """Öffnet die streng geführte Menüabfrage. Dieser UI-Callback wirft nie."""
        try:
            from .virtual_menu_dialog import open_virtual_menu_dialog
            open_virtual_menu_dialog(self)
        except BaseException as exc:
            try:
                self._log(f"[Virtuelles Menü] Dialog konnte nicht geöffnet werden: {exc}",
                          "DarkOrange")
            except BaseException:
                pass
            try:
                messagebox.showerror(
                    "Virtuelle Menüabfrage",
                    "Die geführte Menüabfrage konnte nicht geöffnet werden.\n\n"
                    f"{exc}")
            except BaseException:
                pass
        return None

    def _vlc_capture(self):
        """Kompatibilitätsname: leitet Altaufrufe ausschließlich zum sicheren Dialog."""
        return self._virtual_menu_query()

    # ── Extras benennen (Namen aus dem VLC-Menü übernehmen + merken) ─────────

    def _extra_names_key(self):
        """Disc-Signatur, unter der die Extra-Namen gespeichert werden
        (dieselbe Kennung wie das Reihenfolge-Gedächtnis). '' wenn unklar."""
        try:
            eps = [self._titles[tid] for tid in self._title_order
                   if tid in self._titles]
            extras = [self._titles[tid] for tid in getattr(self, "_extras_order", [])
                      if tid in self._titles]
            allt = eps + [t for t in extras if t not in eps]
            return self._disc_order_signature(allt) if allt else ""
        except Exception:
            return ""

    def _name_extras_dialog(self):
        """Dialog: aussortierte Extras selbst benennen. Optional per VLC-Menü
        identifizieren – VLC liest mit, welche Playlist gerade läuft, und die
        passende Zeile wird markiert. Namen werden PRO DISC gespeichert und
        beim Extra-Rip als Dateiname verwendet (S00E.. „<Name>“). Wirft nie."""
        try:
            from ..core.config import load_extra_names, save_extra_names
            extras = [t for t in getattr(self, "_extras_order", [])
                      if t in self._titles]
            if not extras:
                messagebox.showinfo(
                    "Extras benennen",
                    "Aktuell sind keine Extras aussortiert.\n\n"
                    "Extras erkennt Ultra beim Scan (Laufzeit/Menü). Über "
                    "„Alle Titel anzeigen“ siehst du alle Titel; per ▲▼ bzw. "
                    "🎁 kannst du festlegen, was Extra ist.")
                return
            sig = self._extra_names_key()
            saved = (load_extra_names().get(sig, {}) if sig else {})

            win = ctk.CTkToplevel(self)
            win.title("Extras benennen")
            win.geometry("640x560")
            win.transient(self)
            win.after(200, lambda: (win.lift(), win.attributes("-topmost", True),
                                    win.after(500, lambda: win.attributes("-topmost", False))))
            ctk.CTkLabel(win, text="Extras benennen",
                         font=ultra.subtitle()).pack(
                             anchor="w", padx=16, pady=(14, 2))
            ctk.CTkLabel(
                win, text="Trage je Extra einen Namen ein (z. B. „Making-of“, "
                          "„Entfallene Szenen“, „Trailer“). Wenn du das Disc-Menü "
                          "in VLC offen hast, ein Extra anspielen und auf „🛰 Was "
                          "läuft?“ tippen – die passende Zeile wird markiert.",
                justify="left", wraplength=600, text_color=C_INK2).pack(
                    anchor="w", padx=16, pady=(0, 8))

            scroll = ctk.CTkScrollableFrame(win, fg_color="transparent")
            scroll.pack(fill="both", expand=True, padx=10, pady=4)
            rows = []   # (tid, mpls, entry, frame)
            for tid in extras:
                t = self._titles[tid]
                raw_mpls = getattr(t, "mpls_nr", None)
                mpls = (
                    raw_mpls
                    if (bool(getattr(t, "has_mpls", False))
                        and type(raw_mpls) is int
                        and 0 <= raw_mpls <= 99_999)
                    else None)
                dur = int(getattr(t, "duration_secs", 0) or 0)
                row = ctk.CTkFrame(scroll, fg_color=C_CARD2, corner_radius=8)
                row.pack(fill="x", padx=4, pady=3)
                info = (f"{mpls:05d}.mpls"
                        if mpls is not None else f"Titel {tid}") + \
                       f"   ·   {dur//60}:{dur%60:02d} min"
                ctk.CTkLabel(row, text=info, width=170, anchor="w",
                             font=ultra.mono(11), text_color=C_INK).pack(
                                 side="left", padx=(10, 6), pady=8)
                var = ctk.StringVar(
                    value=saved.get(str(mpls), "")
                    if mpls is not None else "")
                e = ultra.text_field(
                    row, textvariable=var,
                    placeholder_text="Name des Extras…")
                e.pack(side="left", fill="x", expand=True, padx=(0, 10))
                rows.append((tid, mpls, var, row))

            logf = getattr(self, "_vlc_debug_log", "")

            def _whats_playing():
                # letzte gespielte .mpls aus dem BD_DEBUG-Mitschnitt lesen
                played = []
                try:
                    txt = Path(logf).read_text(encoding="utf-8", errors="replace")
                    for m in re.finditer(r'(\d{5})\.mpls', txt):
                        played.append(int(m.group(1)))
                except Exception:
                    played = []
                if not played:
                    messagebox.showinfo(
                        "Was läuft?",
                        "Für Extras ist kein separater sicherer Menü-Mitschnitt aktiv. "
                        "Bitte das Extra über Vorschau und Laufzeit zuordnen.")
                    return
                cur = played[-1]
                hit = False
                for tid, mpls, var, row in rows:
                    if mpls == cur:
                        row.configure(fg_color=C_ACCENT_SOFT)
                        hit = True
                    else:
                        row.configure(fg_color=C_CARD2)
                if not hit:
                    self._log(f"[Extras] VLC spielt {cur:05d}.mpls – das ist "
                              f"keiner der aussortierten Extras (evtl. eine "
                              f"Folge oder Menü-Playlist).", "DarkOrange")

            def _save():
                names = {}
                for tid, mpls, var, row in rows:
                    nm = var.get().strip()
                    if nm and mpls is not None:
                        names[str(mpls)] = nm
                store = load_extra_names()
                if sig:
                    if names:
                        store[sig] = names
                    else:
                        store.pop(sig, None)
                    save_extra_names(store)
                self._log(f"[Extras] {len(names)} Extra-Name(n) für diese Disc "
                          f"gespeichert.", "DarkGreen")
                win.destroy()

            bar = ctk.CTkFrame(win, fg_color="transparent")
            bar.pack(fill="x", padx=12, pady=(4, 12))
            ultra.ghost_button(
                bar, "🛰 Was läuft?", _whats_playing, width=130
            ).pack(side="left")
            ultra.primary_button(
                bar, "💾 Namen speichern", _save, width=180
            ).pack(side="left", padx=6)
            ultra.ghost_button(
                bar, "Schließen", win.destroy, width=100
            ).pack(side="right")
            win.bind("<Escape>", lambda _event: win.destroy())
        except Exception as e:
            try:
                self._log(f"[Extras] Dialog-Fehler: {e}", "Red")
            except Exception:
                pass

    def _extra_name_for(self, tid, fallback):
        """Gemerkter Extra-Name dieses Titels (per Disc-Signatur+mpls) oder
        der Fallback. Wirft nie."""
        try:
            from ..core.config import load_extra_names
            sig = self._extra_names_key()
            if not sig:
                return fallback
            t = self._titles.get(tid)
            mpls = int(getattr(t, "mpls_nr", 0) or 0) if t else 0
            nm = load_extra_names().get(sig, {}).get(str(mpls), "")
            return nm.strip() or fallback
        except Exception:
            return fallback

    def _vlc_fallback_rip(self):
        """Notfall-Rip per VLC (Behelf, v.a. DVD; Blu-ray mit Schutz meist nicht)."""
        if not self._vlc_available():
            return
        name = self._txt_name.get().strip() or "Film"
        out  = self._txt_out.get().strip()
        if not out:
            messagebox.showerror("Fehler", "Kein Ausgabe-Ordner gewählt!")
            return
        drive_val = self._drive_var.get()
        if drive_val.startswith("iso:"):
            source = drive_val[4:]
        elif drive_val.startswith("folder:"):
            source = self._folder_vlc_target()
            if not source:
                self._source_binding_failed("VLC-Notfall-Rip")
                return
        elif self._disc_letter:
            # Blu-ray-Disc als bluray:// oeffnen, nur echtes DVD als dvd://
            letter = self._disc_letter.rstrip(":")
            is_dvd = False
            try:
                is_dvd = (Path(f"{letter}:/VIDEO_TS").is_dir()
                          and not Path(f"{letter}:/BDMV").is_dir())
            except Exception:
                is_dvd = True   # im Zweifel DVD (der dokumentierte Hauptfall)
            source = f"dvd:///{letter}:" if is_dvd else f"bluray:///{letter}:"
        else:
            messagebox.showinfo("VLC", "Keine Quelle erkannt.")
            return
        out_path = Path(out) / f"{safe_filename(name)}_VLC.mkv"
        # Der Notfallpfad ueberschreibt nie eine fruehere/gute Ausgabe.
        base_out = out_path
        counter = 2
        while out_path.exists():
            out_path = base_out.with_name(
                f"{base_out.stem}_{counter}{base_out.suffix}")
            counter += 1
        if not messagebox.askyesno(
                "Notfall-Rip mit VLC",
                I18N.localized_text(
                    "Hinweis: Der VLC-Notfall-Rip ist nur ein Behelf, wenn "
                    "MakeMKV gar nicht kann. Er funktioniert v. a. bei DVDs; "
                    "Blu-rays mit Kopierschutz meist nicht, und es ist keine "
                    "garantierte 1:1-Qualität.\n\nQuelle: ",
                    I18N.raw_text(source),
                    "\nZiel: ",
                    I18N.raw_text(out_path),
                    "\n\nTrotzdem versuchen?")):
            return
        self._log(f"[VLC] Notfall-Rip gestartet → {out_path.name}", "Blue")
        self._lbl_phase.configure(text="VLC-Notfall-Rip läuft… (kein Fortschrittsbalken)")

        def _done(ok, err):
            def _do():
                if ok:
                    self._last_mkv = out_path
                    self._log(f"[VLC] Notfall-Rip fertig: {out_path.name}", "DarkGreen")
                    show_toast("VLC-Rip fertig", out_path.name)
                else:
                    self._log(f"[VLC] Notfall-Rip fehlgeschlagen: {err}", "Red")
                    messagebox.showwarning(
                        "VLC", I18N.reviewed_text_or_raw(err))
                self._lbl_phase.configure(text="Bereit.")
            self.after(0, _do)

        vlc_rip_async(self._vlc, source, out_path, _done,
                      on_log=lambda m: self._log(m, "Gray"),
                      mkvmerge=getattr(self, "_mkvmerge", ""),
                      ffmpeg=getattr(self, "_ffmpeg", ""))

    # ── Inhalts-Erkennung anbieten (bei ununterscheidbarer Struktur) ─────────

    def _offer_content_check(self, grund: str):
        """Bietet die INHALTS-Erkennung (Whisper/tvidentify) an, wenn die
        Disc-Struktur die Reihenfolge nicht sicher hergibt – der verlaessliche
        Weg bei gleich langen, strukturell ununterscheidbaren Folgen. Einmal
        pro Disc, nie während eines Rips. Die Tools erkennen jede Folge am
        Dialog und benennen sie NACH dem Rippen korrekt (unabhängig davon, in
        welcher Reihenfolge gerippt wurde). Wirft nie."""
        try:
            if getattr(self, "_ripping", False) or getattr(self, "_auto_rip", False):
                return
            if self._mode.get() not in ("Serie", "Anime"):
                return
            # Reihenfolge bereits gesperrt (gespeichert/von dir bestätigt) ->
            # kein Gemini-/Inhalts-Angebot mehr (Wunsch: einmal geklärt = nie
            # wieder nachfragen).
            if getattr(self, "_order_locked", False) or \
                    getattr(self, "_disc_human_confirmed", False):
                return
            key = (RipperApp._active_bdmv_root(self)
                   or getattr(self, "_disc_letter", ""),
                   self._txt_name.get().strip())
            done = getattr(self, "_content_offered", set())
            if key in done:
                return
            done.add(key)
            self._content_offered = done
            has_gemini = bool((self._cfg.get("GoogleApiKey", "") or "").strip())
            hinweis = ("Die Folgen dieser Disc sind über die Struktur nicht "
                       "sicher zu unterscheiden" if grund == "unsicher" else
                       "Die Reihenfolge stützt sich nur auf Playlist-Nummern")
            if not messagebox.askyesno(
                    "Reihenfolge per Dialog absichern?",
                    f"{hinweis}.\n\nDie sicherste Lösung ist die INHALTS-"
                    f"Erkennung: Sie hört den Dialog jeder Folge und ordnet sie "
                    f"der richtigen Episode zu – unabhängig von Länge und "
                    f"Reihenfolge. Am besten NACH dem Rippen auf dem "
                    f"Ausgabe-Ordner laufen lassen; sie benennt die Dateien "
                    f"dann korrekt.\n\n"
                    f"{'Inhaltsprüfung (Gemini)' if has_gemini else 'Whisper-Erkennung'} "
                    f"jetzt öffnen?"):
                return
            if has_gemini:
                self._tvidentify_check_folder()
            else:
                self._whisper_match()
        except Exception:
            pass

    # ── Player-Simulation (EXPERIMENTELL, isoliert) ──────────────────────────

    def _offer_player_sim(self):
        """Retired: VLC cannot select Blu-ray menu titles reproducibly."""
        return

    def _player_sim_run(self, skip_confirm: bool = False):
        """Explain why the former experimental route is disabled."""
        try:
            messagebox.showinfo(
                "Player-Simulation",
                "Diese Funktion wurde entfernt: VLC kann Blu-ray-Titel nicht "
                "zuverlässig und skriptbar über das Disc-Menü anwählen. "
                "Verwende die virtuelle Menüabfrage oder die Dialog-Erkennung.")
        except Exception:
            pass

    def _player_sim_show(self, order, err, ep_pls):
        """Ignore results from obsolete callers; never mutates ordering."""
        return

    # ── libbluray (EXPERIMENTELL, isoliert) ──────────────────────────────────

    def _libbluray_order(self):
        """Retired: libbluray title enumeration is not menu execution order."""
        try:
            messagebox.showinfo(
                "libbluray",
                "Die reine libbluray-Titelliste ist kein belastbarer Beleg "
                "für die Menü-Reihenfolge. Nutze stattdessen die virtuelle "
                "Menüabfrage.")
        except Exception:
            pass

    def _libbluray_show(self, titles):
        if not titles:
            messagebox.showwarning(
                "libbluray",
                "Konnte die Disc-Titel über libVLC nicht lesen.\n\n"
                "Mögliche Gründe: andere VLC-Version, libVLC nicht gefunden, oder die "
                "Disc/ISO ließ sich nicht öffnen. Der Ultra-Hauptworkflow ist davon unberührt.")
            return
        rows = [t for t in titles if t.get("duration_secs", 0) >= 300] or titles
        win = ctk.CTkToplevel(self)
        win.title("libbluray – Disc-Reihenfolge")
        win.geometry("440x480")
        win.grab_set(); win.lift()
        ctk.CTkLabel(win, text="Disc-Titel laut libVLC / libbluray\n(Reihenfolge wie im Disc-Menü)",
                     font=ultra.subtitle(), justify="left").pack(
                         pady=(12, 6), padx=12, anchor="w")
        scroll = ctk.CTkScrollableFrame(win, height=320)
        scroll.pack(fill="both", expand=True, padx=12, pady=4)
        for n, t in enumerate(rows, 1):
            d = t.get("duration_secs", 0)
            ctk.CTkLabel(scroll, anchor="w",
                         text=f"{n:2d}.   {d // 60}:{d % 60:02d}   {t.get('name', '') or ''}",
                         localize=False).pack(
                             fill="x", padx=4, pady=1)
        btns = ctk.CTkFrame(win, fg_color="transparent"); btns.pack(pady=10)
        ultra.ghost_button(
            btns, "Schließen", win.destroy, width=100
        ).pack(side="left", padx=6)
        win.bind("<Escape>", lambda _event: win.destroy())

    def _apply_bluray_order(self, rows):
        """Obsolete compatibility hook; never changes the title order."""
        return False

    # ── Disc-Reihenfolge aus HDMV-Navigation (experimentell, isoliert) ────────

    def _navorder_show(self):
        """Liest die echte Abspiel-Reihenfolge der Playlists aus der HDMV-Navigation
        (MovieObject.bdmv) der GEMOUNTETEN Disc und zeigt sie an. Ändert nichts –
        außer auf Knopfdruck die Anzeige-Reihenfolge der Titel. Wirft nie."""
        current_titles = [
            self._titles[tid] for tid in self._title_order
            if tid in self._titles]
        evidence = RipperApp._sealed_order_evidence(
            self, current_titles)
        if evidence is None or evidence.media_type != "BD":
            messagebox.showinfo(
                "Disc-Navigation",
                "Keine unverändert versiegelte Blu-ray-Analyse für die "
                "aktuelle Titelliste verfügbar. Bitte erneut scannen.")
            return
        # Menü-Typ vorab erkennen und klar melden
        mtype = evidence.read.menu_type
        if mtype == "BD-J":
            messagebox.showinfo(
                "Disc-Navigation",
                "Diese Disc nutzt ein BD-J / JAVA-Menü.\n\n"
                "Die Menü-Reihenfolge ist dann technisch NICHT auslesbar (kompilierter "
                "Java-Code). Nutze hier die automatische Reihenfolge + die Vorschaubilder.\n\n"
                "Der Ultra-Hauptworkflow ist davon unberührt.")
            return
        order = tuple(evidence.read.navigation_order or ())
        if not order:
            messagebox.showinfo(
                "Disc-Navigation",
                "Konnte keine HDMV-Navigation lesen.\n\nMögliche Gründe: Java/BD-J-Menü "
                "(technisch nicht auslesbar), kein BDMV-Ordner oder geschützte Struktur. "
                "Der Ultra-Hauptworkflow ist davon unberührt.")
            return
        # Nur Playlists behalten, die auch als Titel vorhanden sind (filtert Trailer/Menüs)
        present = {}
        for tid in self._title_order:
            t = self._titles.get(tid)
            playlist = getattr(t, "mpls_nr", None)
            if (t is None or not bool(getattr(t, "has_mpls", False))
                    or type(playlist) is not int
                    or not 0 <= playlist <= 99_999
                    or playlist in present):
                continue
            present[playlist] = tid
        ep_pls = [pl for pl in order if pl in present]
        if not ep_pls:
            messagebox.showinfo(
                "Disc-Navigation",
                f"Navigation gelesen ({len(order)} Playlists), aber keine passt zu den "
                f"gefundenen Titeln.\nReihenfolge laut Disc: "
                + ", ".join(f"{p:05d}" for p in order[:15]) + "…")
            return

        win = ctk.CTkToplevel(self)
        win.title("Disc-Reihenfolge aus Menü-Navigation")
        win.geometry("520x520")
        win.grab_set(); win.lift()
        ctk.CTkLabel(win, text="Abspiel-Reihenfolge laut Disc-Menü (HDMV)",
                     font=ultra.subtitle()).pack(pady=(12, 2), padx=12, anchor="w")
        ctk.CTkLabel(win, text="Abgleich: Disc-Reihenfolge ↔ Episode ↔ TMDB-Titel ↔ mpls-Datei.",
                     text_color=C_GRAY).pack(padx=12, anchor="w")
        scroll = ctk.CTkScrollableFrame(win, height=340)
        scroll.pack(fill="both", expand=True, padx=12, pady=8)
        base_ep = self._ep_value()
        mode    = self._mode.get()
        for n, pl in enumerate(ep_pls):
            t = self._titles.get(present[pl])
            dur = getattr(t, "duration", "?") if t else "?"
            if mode in ("Serie", "Anime"):
                ep_no  = base_ep + n
                ep_t   = self._ep_titles.get(ep_no, "")
                ep_lbl = f"E{ep_no:02d}" + (f" – {ep_t}" if ep_t else "")
            else:
                ep_lbl = f"Titel {n + 1}"
            ctk.CTkLabel(scroll, anchor="w", justify="left",
                         text=f"{n + 1:2d}.  {ep_lbl}    [{pl:05d}.mpls · {dur}]"
                         ).pack(fill="x", padx=4, pady=1)
        # Disc-Reihenfolge MIT Vorschaubildern (Wunsch: Reihenfolge + Bild kombiniert)
        def _grid_in_navorder():
            if not RipperApp._order_dialog_evidence_is_current(
                    self, evidence):
                messagebox.showinfo(
                    "Disc-Navigation",
                    "Die Disc oder Titelliste hat sich seit dem Öffnen "
                    "geändert. Bitte die Navigation erneut öffnen.")
                win.destroy()
                return
            base_ep = self._ep_value()
            mode    = self._mode.get()
            items = []
            for i, pl in enumerate(ep_pls):
                t = self._titles.get(present[pl])
                if not t:
                    continue
                if mode in ("Serie", "Anime"):
                    ep_no = base_ep + i
                    ep_t  = self._ep_titles.get(ep_no, "")
                    lbl = f"E{ep_no:02d}" + (f" – {ep_t}" if ep_t else "") + f"\n{pl:05d}.mpls"
                else:
                    lbl = f"Titel {i + 1}\n{pl:05d}.mpls"
                items.append((t, lbl, mode not in ("Serie", "Anime")))
            self._render_thumb_grid("Disc-Reihenfolge + Episode + Vorschau", items)

        btns = ctk.CTkFrame(win, fg_color="transparent"); btns.pack(pady=10)
        ultra.ghost_button(
            btns, "🖼 Mit Vorschaubildern", _grid_in_navorder, width=180
        ).pack(side="left", padx=6)
        if (len(ep_pls) == len(self._title_order)
                and len(set(ep_pls)) == len(ep_pls)
                and set(ep_pls) == set(present)):
            ultra.primary_button(
                btns, "Reihenfolge übernehmen",
                lambda: (
                    self._navorder_apply(
                        ep_pls, present, evidence), win.destroy()),
                width=200
            ).pack(side="left", padx=6)
        ultra.ghost_button(
            btns, "Schließen", win.destroy, width=100
        ).pack(side="left", padx=6)
        win.bind("<Escape>", lambda _event: win.destroy())

    def _navorder_apply(self, ep_pls, present, source_evidence=None):
        """Ordnet self._title_order nach der Navigations-Reihenfolge (exakt per
        Playlist-Nummer). Best-effort; bei Problemen bleibt alles unverändert."""
        try:
            if (not self._title_order
                    or not RipperApp._order_dialog_evidence_is_current(
                        self, source_evidence)):
                return
            seq = tuple(ep_pls or ())
            if (len(seq) != len(self._title_order)
                    or len(set(seq)) != len(seq)
                    or set(seq) != set(present)
                    or set(present.values()) != set(self._title_order)):
                return
            new_order = [present[pl] for pl in seq]
            self._title_order = new_order
            ordered = [self._titles[tid] for tid in new_order if tid in self._titles]
            self._populate_titles(ordered)
            self._select_title(new_order[0])
            self._update_ep_title()
            self._update_preview()
            self._log(f"[Navigation] Reihenfolge aus Disc-Menü übernommen "
                      f"({len(ep_pls)} Titel).", "DarkGreen")
        except Exception as e:
            self._log(f"[Navigation] Übernehmen fehlgeschlagen: {e}", "Red")

    # ── BD-J / BDJO-Leser (experimentell, isoliert) ───────────────────────────

    def _bdjo_show(self):
        """EXPERIMENTELL: zeigt die Playlist-Referenzen aus den BDJO-Dateien (BD-J).
        Die Referenzen sind Diagnose, keine ausgeführte Menüreihenfolge."""
        current_titles = [
            self._titles[tid] for tid in self._title_order
            if tid in self._titles]
        evidence = RipperApp._sealed_order_evidence(
            self, current_titles)
        if evidence is None or evidence.media_type != "BD":
            messagebox.showinfo(
                "BD-J / BDJO",
                "Keine unverändert versiegelte Blu-ray-Analyse verfügbar. "
                "Bitte erneut scannen.")
            return
        data = tuple(evidence.read.bdjo_entries or ())
        if not data:
            messagebox.showinfo(
                "BD-J / BDJO",
                "Keine lesbaren BDJO-Dateien gefunden (dann ist es keine BD-J-Disc). "
                "Der Ultra-Hauptworkflow ist davon unberührt.")
            return
        win = ctk.CTkToplevel(self)
        win.title("BD-J / BDJO – Playlist-Referenzen (experimentell)")
        win.geometry("560x560")
        win.grab_set(); win.lift()
        ctk.CTkLabel(win, text="BDJO-Dateien -> referenzierte Playlists (Heuristik)",
                     font=ultra.subtitle()).pack(pady=(12, 2), padx=12, anchor="w")
        ctk.CTkLabel(win, text="Pro BD-J-Titel die gefundenen Playlist-Nummern. "
                               "Oft sind es alle, manchmal eine pro Episode.",
                     text_color=C_GRAY, wraplength=520, justify="left").pack(padx=12, anchor="w")
        scroll = ctk.CTkScrollableFrame(win, height=360)
        scroll.pack(fill="both", expand=True, padx=12, pady=8)
        for bdjo_name, playlists in data:
            pls = tuple(playlists)
            txt = ", ".join(f"{p:05d}" for p in pls[:20]) or "—"
            ctk.CTkLabel(scroll, anchor="w", justify="left",
                         text=f"{bdjo_name}.bdjo   ->   {txt}",
                         localize=False).pack(
                             fill="x", padx=4, pady=1)

        btns = ctk.CTkFrame(win, fg_color="transparent"); btns.pack(pady=10)
        ultra.ghost_button(
            btns, "Schließen", win.destroy, width=100
        ).pack(side="left", padx=6)
        win.bind("<Escape>", lambda _event: win.destroy())

    # ── Segment-Analyse (GetMPLS-Prinzip, experimentell) ──────────────────────

    def _segmap_show(self):
        """EXPERIMENTELL: analysiert alle Playlists über ihre m2ts-Segmente und
        unterscheidet echte Inhalte von Fake-Playlists. Zeigt die Analyse und kann
        die erkannten Fakes auf Knopfdruck aus der Titelliste entfernen."""
        current_titles = [
            self._titles[tid] for tid in self._title_order
            if tid in self._titles]
        evidence = RipperApp._sealed_order_evidence(
            self, current_titles)
        if evidence is None or evidence.media_type != "BD":
            messagebox.showinfo("Segment-Analyse",
                                "Keine unverändert versiegelte Blu-ray-Analyse "
                                "verfügbar. Bitte erneut scannen.")
            return
        data = [
            {
                "playlist": row[0], "duration": row[1],
                "n_clips": row[2], "seq_score": row[3],
                "verdict": row[4], "best": row[5],
            }
            for row in tuple(evidence.read.segment_entries or ())
        ]
        if not data:
            messagebox.showinfo("Segment-Analyse",
                                "Konnte die Playlists nicht analysieren "
                                "(kein BDMV/PLAYLIST gefunden oder nicht lesbar).")
            return
        present = set()
        for t in self._titles.values():
            present.add(int(getattr(t, "mpls_nr", -1)))
        verdict_map = {e["playlist"]: e["verdict"] for e in data}
        # Welche aktuell gelisteten Titel sind laut Analyse Fakes?
        fake_tids = [tid for tid in self._title_order
                     if verdict_map.get(int(getattr(self._titles.get(tid), "mpls_nr", -1)), "")
                     == "fake?"]

        win = ctk.CTkToplevel(self)
        win.title("Segment-Analyse – echte Playlists vs. Fakes (experimentell)")
        win.geometry("660x600")
        win.grab_set(); win.lift()
        ctk.CTkLabel(win, text="Playlist-Analyse nach GetMPLS-Prinzip",
                     font=ultra.subtitle()).pack(pady=(12, 2), padx=12, anchor="w")
        ctk.CTkLabel(win, text="echt = eigene Segmente in Reihenfolge   ·   fake? = nur geteilte "
                               "Segmente   ·   ★ = von MakeMKV als Titel gefunden",
                     text_color=C_GRAY, wraplength=620, justify="left").pack(padx=12, anchor="w")
        scroll = ctk.CTkScrollableFrame(win, height=440)
        scroll.pack(fill="both", expand=True, padx=12, pady=8)
        col = {
            "echt": ultra_theme.C_SUCCESS_INK,
            "echt?": ultra_theme.C_WARNING_INK,
            "fake?": ultra_theme.C_DANGER_INK,
            "leer": ultra_theme.C_MUTED,
        }
        for e in data:
            star  = "★" if e["playlist"] in present else "   "
            crown = "   ⟵ wahrscheinlich der Hauptfilm" if e.get("best") else ""
            dur   = e["duration"]
            seq   = int(e.get("seq_score", 0) * 100)
            ctk.CTkLabel(
                scroll, anchor="w", justify="left",
                text=f"{star} {e['playlist']:05d}.mpls   {dur // 60:3d}:{dur % 60:02d}   "
                     f"{e['n_clips']} Seg.   Seq {seq:3d}%   [{e['verdict']}]{crown}",
                text_color=(ultra_theme.C_ACCENT_INK if e.get("best")
                            else col.get(e["verdict"], ultra_theme.C_MUTED)),
                font=ultra.body("bold") if e.get("best") else None).pack(
                    fill="x", padx=4, pady=1)
        def _remove_fakes():
            if not RipperApp._order_dialog_evidence_is_current(
                    self, evidence):
                messagebox.showinfo(
                    "Segment-Analyse",
                    "Die Disc oder Titelliste hat sich seit dem Öffnen "
                    "geändert. Bitte die Segment-Analyse erneut öffnen.")
                win.destroy()
                return
            # SICHERUNG: den längsten Titel (= Hauptfilm) NIE entfernen
            keep, best = None, -1
            for tid in self._title_order:
                t = self._titles.get(tid)
                d = getattr(t, "duration_secs", 0) if t else 0
                if d > best:
                    best, keep = d, tid
            removed = [tid for tid in fake_tids
                       if tid in self._title_order and tid != keep]
            if not removed:
                messagebox.showinfo(
                    "Segment-Analyse",
                    "Nichts entfernt – es blieben keine sicheren Fakes übrig "
                    "(der längste Titel/Hauptfilm ist immer geschützt).")
                return
            rem = set(removed)
            self._title_order = [tid for tid in self._title_order if tid not in rem]
            self._bdpl_order = None
            self._bdpl_gen = int(
                getattr(self, "_bdpl_gen", 0) or 0) + 1
            ordered = [self._titles[tid] for tid in self._title_order if tid in self._titles]
            # Die Segmentanalyse darf nur aus dem bereits versiegelten
            # Kandidatenraum ableiten.  Dadurch bleiben unabhängige Stimmen
            # für die nachweislich verbliebene Teilmenge nutzbar.
            RipperApp._restrict_cached_order_evidence(self, ordered)
            self._populate_titles(ordered)
            if self._title_order:
                self._select_title(self._title_order[0])
            self._update_ep_title()
            self._update_preview()
            self._log(f"[Segment-Analyse] {len(removed)} Fake-Playlist(s) aus der "
                      f"Titelliste entfernt (Hauptfilm geschützt).", "DarkGreen")
            win.destroy()

        btns = ctk.CTkFrame(win, fg_color="transparent"); btns.pack(pady=10)
        if fake_tids:
            ultra.danger_button(
                btns, f"Fakes aus Titelliste entfernen ({len(fake_tids)})",
                _remove_fakes, width=280
            ).pack(side="left", padx=6)
        ultra.ghost_button(
            btns, "Schließen", win.destroy, width=120
        ).pack(side="left", padx=6)
        win.bind("<Escape>", lambda _event: win.destroy())

    def _playall_order(self):
        """AUTOMATISCH für Serien: ordnet die Episoden nach der 'Alles abspielen'-
        Playlist der Disc – ganz ohne eine Folge anzuschauen."""
        if not self._title_order:
            messagebox.showinfo("Play-All-Reihenfolge", "Keine Titel – bitte erst scannen.")
            return
        mpls_to_tid = {}
        ep_pls = []
        for tid in self._title_order:
            t = self._titles.get(tid)
            if not t:
                messagebox.showinfo(
                    "Play-All-Reihenfolge",
                    "Die Titelliste ist unvollständig und wurde nicht verändert.")
                return
            pl = getattr(t, "mpls_nr", None)
            if (not bool(getattr(t, "has_mpls", False))
                    or type(pl) is not int
                    or not 0 <= pl <= 99_999):
                messagebox.showinfo(
                    "Play-All-Reihenfolge",
                    "Nicht jeder Titel besitzt eine eindeutige Playlist; "
                    "die Reihenfolge wurde nicht verändert.")
                return
            mpls_to_tid[pl] = tid
            ep_pls.append(pl)
        if (len(ep_pls) != len(self._title_order) or len(ep_pls) < 2
                or len(set(ep_pls)) != len(ep_pls)
                or len(mpls_to_tid) != len(ep_pls)):
            messagebox.showinfo(
                "Play-All-Reihenfolge",
                "Keine eindeutige, vollständige Episodenmenge vorhanden.")
            return
        current_titles = [
            self._titles[tid] for tid in self._title_order
            if tid in self._titles]
        evidence = RipperApp._sealed_order_evidence(
            self, current_titles)
        ordered = (
            dict(evidence.read.votes).get("Play-All")
            if evidence is not None and evidence.media_type == "BD"
            else None)
        try:
            ordered = tuple(ordered) if ordered is not None else None
        except Exception:
            ordered = None
        if (not ordered or len(ordered) != len(ep_pls)
                or len(set(ordered)) != len(ordered)
                or set(ordered) != set(ep_pls)):
            messagebox.showinfo(
                "Play-All-Reihenfolge",
                "Keine 'Alles abspielen'-Playlist gefunden, aus der sich die Reihenfolge "
                "ableiten lässt. Die automatische Reihenfolge + Plausibilität bleibt aktiv.")
            return
        new_order = [mpls_to_tid[pl] for pl in ordered]
        if (len(new_order) != len(self._title_order)
                or len(set(new_order)) != len(new_order)):
            messagebox.showinfo(
                "Play-All-Reihenfolge",
                "Die Play-All-Reihenfolge ist nicht vollständig und wurde nicht übernommen.")
            return
        self._title_order = new_order
        ordered_t = [self._titles[tid] for tid in new_order if tid in self._titles]
        self._populate_titles(ordered_t)
        if new_order:
            self._select_title(new_order[0])
        self._update_ep_title()
        self._update_preview()
        self._log(f"[Play-All] Episodenreihenfolge aus der Disc-Play-All übernommen "
                  f"({len(ordered)} Episoden, noch nicht menschlich bestätigt).",
                  "DarkGreen")
        self._order_consensus_check()
        messagebox.showinfo(
            "Play-All-Reihenfolge",
            I18N.localized_text(
                "Episodenreihenfolge aus der 'Alles "
                "abspielen'-Playlist übernommen:\n\n",
                I18N.raw_text(
                    "  ->  ".join(f"{p:05d}" for p in ordered))))

    # ── bdpl-Gegencheck ──────────────────────────────────────────────────────

    def _find_bdpl(self):
        """Sucht die bdpl.exe (im Python-Scripts-Ordner) oder gibt None zurück."""
        import shutil, sysconfig, sys, os
        cands = []
        w = shutil.which("bdpl")
        if w:
            cands.append(w)
        for scheme in ("nt_user", "nt"):
            try:
                d = sysconfig.get_path("scripts", scheme)
                if d:
                    cands.append(os.path.join(d, "bdpl.exe"))
            except Exception:
                pass
        cands.append(os.path.join(os.path.dirname(sys.executable), "Scripts", "bdpl.exe"))
        for c in cands:
            try:
                if c and os.path.exists(c):
                    return c
            except Exception:
                continue
        return None

    def _bdpl_check(self):
        """Lässt das externe Tool bdpl die Disc analysieren und zeigt dessen
        Episodenreihenfolge NEBEN der aktuellen Reihenfolge des Rippers. Mit einem
        Knopf lässt sich die bdpl-Reihenfolge übernehmen. Komplett isoliert."""
        root = RipperApp._active_bdmv_root(self)
        if not root:
            messagebox.showinfo("bdpl-Gegencheck",
                                "Keine sicher gebundene Blu-ray-Struktur. "
                                "Erst Disc, ISO oder BDMV-Ordner scannen.")
            return
        if not self._title_order:
            messagebox.showinfo("bdpl-Gegencheck", "Keine Titel – bitte erst scannen.")
            return
        exe = self._find_bdpl()
        if not exe:
            messagebox.showinfo(
                "bdpl nicht gefunden",
                "Das Tool bdpl ist nicht installiert.\n\n"
                "Installieren mit:\n"
                "  pip install --user "
                "https://github.com/yxbh/bdpl/archive/refs/heads/main.zip")
            return
        bdmv = str(Path(root) / "BDMV")
        expected_token = str(
            getattr(self, "_disc_source_fingerprint", "") or "")
        generation = int(getattr(self, "_disc_gen", 0) or 0)
        current_titles = [
            self._titles[tid] for tid in self._title_order
            if tid in self._titles]
        title_key_snapshot = order_candidate_key(current_titles)
        raw_candidates = tuple(
            getattr(title, "mpls_nr", None)
            for title in current_titles
            if bool(getattr(title, "has_mpls", False)))
        if any(type(value) is not int
               or not 0 <= value <= 99_999
               for value in raw_candidates):
            return
        candidates = raw_candidates
        if (len(candidates) != len(current_titles)
                or len(candidates) < 2
                or len(set(candidates)) != len(candidates)
                or len(title_key_snapshot) != len(candidates)):
            return
        if re.fullmatch(
                r"bdmv3:[0-9a-f]{64}", expected_token) is None:
            return
        self._log("[bdpl] Analysiere Disc… (kann ein paar Sekunden dauern)", "DarkCyan")

        def _work():
            ok, value, reason = _run_bdmv_operation_sealed(
                root, expected_token,
                lambda: self._run_bdpl_order(bdmv))
            if (ok and isinstance(value, tuple) and len(value) == 2):
                order, err = value
            else:
                order, err = (
                    [], "Quelle nicht mehr unverändert: " + reason)

            def _done():
                if (generation != int(getattr(self, "_disc_gen", 0) or 0)
                        or str(getattr(
                            self, "_disc_source_fingerprint", "") or "")
                        != expected_token
                        or order_candidate_key([
                            self._titles[tid]
                            for tid in self._title_order
                            if tid in self._titles])
                        != title_key_snapshot
                        or RipperApp._active_bdmv_root(self) != root):
                    return
                self._bdpl_show_compare(
                    order, err,
                    (generation, expected_token,
                     title_key_snapshot, candidates))

            self.after(0, _done)

        threading.Thread(target=_work, daemon=True).start()

    def _run_bdpl_order(self, bdmv):
        """Ruft das bdpl-Tool auf und gibt (mpls_reihenfolge, fehler) zurück.
        Blockiert – nur in einem Hintergrund-Thread aufrufen. Wirft nie."""
        import subprocess, json
        exe = self._find_bdpl()
        if not exe:
            return [], "bdpl nicht installiert"
        try:
            r = subprocess.run([exe, "scan", bdmv, "--stdout", "--compact"],
                               capture_output=True, text=True, timeout=120,
                               creationflags=0x08000000)
            if r.returncode != 0:
                return [], (r.stderr or r.stdout or "bdpl-Fehler")[-300:]
            data = json.loads(r.stdout)
            order = []
            for e in sorted(data.get("episodes", []), key=lambda e: e.get("episode", 0)):
                nr = re.sub(r"[^0-9]", "", str(e.get("playlist", "")).split(".")[0])
                if nr:
                    order.append(int(nr))
            return order, ""
        except Exception as ex:
            return [], str(ex)[-300:]

    def _start_bdpl_order_async(self):
        """AUTOMATISCH nach dem Scan (Serie/Anime): holt die Episodenreihenfolge im
        Hintergrund vom bdpl-Tool und übernimmt sie. Schaltbar über UseBdplOrder.
        Komplett isoliert, blockiert die Oberfläche nicht. Wirft nie."""
        try:
            if self._mode.get() not in ("Serie", "Anime"):
                return
            if getattr(self, "_order_locked", False):
                self._log("[bdpl] Übersprungen – bestätigte/gemerkte Reihenfolge hat Vorrang.",
                          "Gray")
                return
            if str(self._cfg.get("UseBdplOrder", "1")) not in ("1", "true", "True"):
                return
            root = RipperApp._active_bdmv_root(self)
            if not root or not self._title_order:
                return
            # `_active_bdmv_root` hat DVD und veraltete Quellen bereits
            # fail-closed ausgeschlossen.
            if not self._find_bdpl():
                return
            bdmv = str(Path(root) / "BDMV")
            expected_token = str(
                getattr(self, "_disc_source_fingerprint", "") or "")
            if re.fullmatch(
                    r"bdmv3:[0-9a-f]{64}", expected_token) is None:
                return
            current_titles = []
            candidates = []
            for tid in tuple(self._title_order):
                title = self._titles.get(tid)
                if title is None or not bool(
                        getattr(title, "has_mpls", False)):
                    return
                playlist = getattr(title, "mpls_nr", None)
                if (type(playlist) is not int
                        or not 0 <= playlist <= 99_999):
                    return
                current_titles.append(title)
                candidates.append(playlist)
            if (len(candidates) < 2
                    or len(set(candidates)) != len(candidates)):
                return
            title_key = order_candidate_key(current_titles)
            if len(title_key) != len(candidates):
                return
            disc_generation = int(
                getattr(self, "_disc_gen", 0) or 0)
            self._bdpl_gen = getattr(self, "_bdpl_gen", 0) + 1
            gen = self._bdpl_gen
            self._bdpl_running = True
            self._log("[bdpl] Reihenfolge wird automatisch vom Tool geholt…", "DarkCyan")

            def _work():
                ok, value, reason = _run_bdmv_operation_sealed(
                    root, expected_token,
                    lambda: self._run_bdpl_order(bdmv))
                if (ok and isinstance(value, tuple) and len(value) == 2):
                    order, err = value
                else:
                    order, err = (
                        [], "Quelle nicht mehr unverändert: " + reason)
                proof = (
                    root, expected_token, disc_generation,
                    title_key, tuple(candidates))
                self.after(
                    0, lambda: self._apply_bdpl_result(
                        order, err, gen, proof))

            threading.Thread(target=_work, daemon=True).start()
        except Exception:
            self._bdpl_running = False

    def _apply_bdpl_result(self, order, err, gen=None, source_proof=None):
        """Übernimmt die vom bdpl-Tool gelieferte Reihenfolge automatisch. Wirft nie."""
        # Veraltetes Ergebnis (zwischenzeitlich neuer Scan)? -> ignorieren.
        if gen is None or gen != getattr(self, "_bdpl_gen", 0):
            return
        self._bdpl_running = False
        try:
            if (not isinstance(source_proof, tuple)
                    or len(source_proof) != 5
                    or RipperApp._active_bdmv_root(self) != source_proof[0]
                    or str(getattr(
                        self, "_disc_source_fingerprint", "") or "")
                    != source_proof[1]
                    or int(getattr(
                        self, "_disc_gen", -1))
                    != source_proof[2]):
                return
            if getattr(self, "_order_locked", False):
                return   # bestätigte/gemerkte Reihenfolge nicht überschreiben
            if err or not order:
                if err:
                    self._log(f"[bdpl] Auto-Reihenfolge übersprungen: {err}", "Gray")
                return
            if self._mode.get() not in ("Serie", "Anime"):
                return
            current_titles = []
            mpls_to_t = {}
            for tid in self._title_order:
                t = self._titles.get(tid)
                if t is None or not bool(getattr(t, "has_mpls", False)):
                    return
                nr = getattr(t, "mpls_nr", None)
                if (type(nr) is not int
                        or not 0 <= nr <= 99_999
                        or nr in mpls_to_t):
                    return
                current_titles.append(t)
                mpls_to_t[nr] = t
            current_key = order_candidate_key(current_titles)
            candidates = tuple(mpls_to_t)
            if (current_key != source_proof[3]
                    or candidates != source_proof[4]):
                return
            try:
                eps = tuple(order)
            except Exception:
                eps = ()
            if (len(eps) != len(candidates)
                    or any(type(nr) is not int for nr in eps)
                    or len(set(eps)) != len(eps)
                    or set(eps) != set(candidates)):
                self._log(
                    "[bdpl] Ergebnis ist keine eindeutige Vollpermutation "
                    "aller aktuellen Episoden – nicht übernommen.", "Gray")
                return
            new_order = [mpls_to_t[nr].tid for nr in eps]
            self._bdpl_order = list(eps)
            if new_order == self._title_order:
                self._log("[bdpl] Tool bestätigt die aktuelle Reihenfolge.", "DarkGreen")
                self._order_consensus_check()
                return
            self._title_order = new_order
            ordered_t = [self._titles[tid] for tid in new_order if tid in self._titles]
            self._populate_titles(ordered_t)
            if new_order:
                self._select_title(new_order[0])
            self._update_ep_title()
            self._update_preview()
            self._log("[bdpl] Reihenfolge automatisch vom Tool übernommen: "
                      + " → ".join(f"{n:05d}" for n in eps), "DarkGreen")
            self._order_consensus_check()
        except Exception:
            pass

    def _bdpl_show_compare(self, bdpl_order, err, source_proof=None):
        """Zeigt aktuelle Reihenfolge ↔ bdpl-Reihenfolge nebeneinander."""
        if err:
            self._log(f"[bdpl] Fehler: {err}", "Red")
            messagebox.showwarning("bdpl-Gegencheck", f"bdpl meldete einen Fehler:\n\n{err}")
            return
        if not bdpl_order:
            messagebox.showinfo("bdpl-Gegencheck",
                                "bdpl hat keine Episoden gefunden.")
            return
        # aktuelle Reihenfolge (mpls) des Rippers
        cur = []
        for tid in self._title_order:
            t = self._titles.get(tid)
            if t and getattr(t, "has_mpls", False):
                cur.append(int(getattr(t, "mpls_nr", 0)))
        # bdpl zählt manchmal zu kurze Bonus-Playlists als "Episode". Echte Folgen
        # sind die, die Ultra auch als Titel hat – danach aufteilen:
        cur_set = set(cur)
        try:
            raw_order = tuple(bdpl_order)
        except Exception:
            raw_order = ()
        valid_full = (
            len(raw_order) == len(cur)
            and all(type(value) is int for value in raw_order)
            and len(set(raw_order)) == len(raw_order)
            and set(raw_order) == cur_set)
        bdpl_eps = (
            list(raw_order) if valid_full
            else [n for n in raw_order if n in cur_set])
        bdpl_extra = [n for n in raw_order if n not in cur_set]
        self._log(
            I18N.localized_text(
                "[bdpl] Reihenfolge laut Tool: ",
                I18N.raw_text(
                    " → ".join(f"{n:05d}" for n in bdpl_order)),
                f"  (davon {len(bdpl_extra)} Extra/keine Folge)"
                if bdpl_extra else ""),
            "DarkGreen")

        win = ctk.CTkToplevel(self)
        win.title("bdpl-Gegencheck – Reihenfolge vergleichen")
        win.geometry("560x520")
        win.lift(); win.attributes("-topmost", True)
        win.after(400, lambda: win.attributes("-topmost", False))
        ctk.CTkLabel(win, text="Reihenfolge-Vergleich",
                     font=ultra.subtitle()).pack(pady=(14, 2), padx=14, anchor="w")
        ctk.CTkLabel(win, text="Links die aktuelle Reihenfolge in Ultra, rechts was das "
                               "bdpl-Tool aus der Disc liest. Grün = gleich, Orange = anders.",
                     justify="left", wraplength=520, text_color=C_GRAY).pack(padx=14, anchor="w")

        head = ctk.CTkFrame(win, fg_color="transparent"); head.pack(fill="x", padx=14, pady=(10, 0))
        ctk.CTkLabel(head, text="Folge", width=60,
                     font=ultra.caption_font("bold")).pack(side="left")
        ctk.CTkLabel(head, text="Aktuell (Ultra)", width=180,
                     font=ultra.caption_font("bold")).pack(side="left")
        ctk.CTkLabel(head, text="bdpl-Tool", width=180,
                     font=ultra.caption_font("bold")).pack(side="left")

        body = ctk.CTkScrollableFrame(win, fg_color=C_CARD2, height=240)
        body.pack(fill="both", expand=True, padx=14, pady=8)
        ep_start = self._ep_value()
        # NUR echte Folgen vergleichen (cur ↔ bdpl_eps). Beides ist dieselbe Menge,
        # evtl. andere Reihenfolge.
        n = max(len(cur), len(bdpl_eps))
        diffs = 0
        for i in range(n):
            a = cur[i] if i < len(cur) else None
            b = bdpl_eps[i] if i < len(bdpl_eps) else None
            same = (a is not None and a == b)
            if not same:
                diffs += 1
            col = ultra_theme.C_SUCCESS_INK if same else C_ORANGE
            row = ctk.CTkFrame(body, fg_color="transparent"); row.pack(fill="x", pady=1)
            ctk.CTkLabel(row, text=f"E{ep_start + i:02d}", width=60).pack(side="left")
            ctk.CTkLabel(row, text=(f"{a:05d}.mpls" if a is not None else "—"),
                         width=180, text_color=col).pack(side="left")
            ctk.CTkLabel(row, text=(f"{b:05d}.mpls" if b is not None else "—"),
                         width=180, text_color=col).pack(side="left")

        # Extras, die bdpl fälschlich als Episode gezählt hat, klar getrennt zeigen.
        if bdpl_extra:
            ctk.CTkLabel(win, text="bdpl hat zusätzlich als „Episode“ gezählt – das sind aber "
                                   "keine echten Folgen (zu kurz / nicht in der Titelliste). "
                                   "Sie werden ignoriert:",
                         justify="left", wraplength=520, text_color=C_GRAY).pack(padx=14, anchor="w")
            ebox = ctk.CTkFrame(win, fg_color=C_CARD2); ebox.pack(fill="x", padx=14, pady=(2, 4))
            for nr in bdpl_extra:
                ctk.CTkLabel(ebox, text=f"   {nr:05d}.mpls   –  Extra, keine Folge",
                             anchor="w", text_color=C_ORANGE).pack(fill="x", padx=6, pady=1)

        if diffs == 0 and not bdpl_extra:
            ctk.CTkLabel(win, text="✓ Beide Reihenfolgen sind identisch – sehr wahrscheinlich korrekt.",
                         text_color=ultra_theme.C_SUCCESS_INK,
                         wraplength=520).pack(padx=14, pady=(0, 4))
        elif diffs == 0:
            ctk.CTkLabel(win, text="✓ Reihenfolge der echten Folgen ist identisch. bdpl hat nur "
                                   f"{len(bdpl_extra)} Extra(s) mitgezählt – die werden ignoriert.",
                         text_color=ultra_theme.C_SUCCESS_INK,
                         wraplength=520).pack(padx=14, pady=(0, 4))
        else:
            ctk.CTkLabel(win, text=f"⚠ {diffs} Unterschied(e) in der Folgen-Reihenfolge. "
                                   "Prüfe per Vorschau/VLC, welche stimmt.",
                         text_color=C_ORANGE, wraplength=520).pack(padx=14, pady=(0, 4))

        def _apply():
            if not valid_full:
                messagebox.showinfo("bdpl-Gegencheck",
                                    "bdpl lieferte keine eindeutige "
                                    "Vollpermutation aller aktuellen Folgen.")
                return
            if (not isinstance(source_proof, tuple)
                    or len(source_proof) != 4
                    or int(getattr(self, "_disc_gen", -1))
                    != source_proof[0]
                    or str(getattr(
                        self, "_disc_source_fingerprint", "") or "")
                    != source_proof[1]
                    or order_candidate_key([
                        self._titles[tid]
                        for tid in self._title_order
                        if tid in self._titles])
                    != source_proof[2]):
                return
            mpls_to_t = {}
            for t in (self._titles.get(tid) for tid in self._title_order):
                if t is not None:
                    mpls_to_t.setdefault(int(getattr(t, "mpls_nr", -1)), t)
            if (tuple(mpls_to_t) != source_proof[3]
                    or set(mpls_to_t) != set(raw_order)):
                messagebox.showwarning("bdpl-Gegencheck",
                                       "bdpl-Playlists passen nicht eindeutig zu den "
                                       "gescannten Titeln – Reihenfolge unverändert.")
                return
            new_order = [mpls_to_t[nr].tid for nr in raw_order]
            self._title_order = new_order
            ordered_t = [self._titles[tid] for tid in new_order if tid in self._titles]
            self._populate_titles(ordered_t)
            if new_order:
                self._select_title(new_order[0])
            self._update_ep_title()
            self._update_preview()
            self._bdpl_order = list(raw_order)
            self._log("[bdpl] Reihenfolge des Tools übernommen.", "DarkGreen")
            self._order_consensus_check()
            win.destroy()

        btns = ctk.CTkFrame(win, fg_color="transparent"); btns.pack(pady=10)
        if valid_full:
            ultra.primary_button(
                btns, "✓ bdpl-Reihenfolge übernehmen", _apply, width=240
            ).pack(side="left", padx=6)
        ultra.ghost_button(
            btns, "Schließen", win.destroy, width=110
        ).pack(side="left", padx=6)
        win.bind("<Escape>", lambda _event: win.destroy())

    # ── Vorschaubild (ffmpeg) ────────────────────────────────────────────────

    def _preview_thumb(self):
        """Zeigt ein Standbild des aktuell gewählten Titels (über ffmpeg, exakte
        MPLS-Playlist) – damit erkennst du sofort, welche Episode das ist."""
        if not self._ffmpeg or not Path(self._ffmpeg).exists():
            messagebox.showinfo(
                "Vorschau (ffmpeg)",
                "Für Vorschaubilder wird ffmpeg benötigt.\n\n"
                "ffmpeg von ffmpeg.org herunterladen und entweder in den PATH legen oder "
                "den Pfad in den Einstellungen (Feld „ffmpeg Pfad“) eintragen.")
            return
        vals = self._cb_title.cget("values")
        sel = self._cb_title.get()
        if not vals or not sel:
            messagebox.showinfo("Vorschau", "Kein Titel ausgewählt.")
            return
        try:
            tid = self._title_order[vals.index(sel)]
        except (ValueError, IndexError):
            tid = self._title_order[0] if self._title_order else None
        t = self._titles.get(tid) if tid is not None else None
        if not t:
            messagebox.showinfo("Vorschau", "Titel nicht gefunden.")
            return
        dur = t.duration_secs or 0
        at = max(30, min(180, int(dur * 0.25))) if dur else 120
        import tempfile
        out_png = str(Path(tempfile.gettempdir()) / f"ripper_thumb_{tid}.png")
        drive_val = self._drive_var.get()
        dt = (getattr(self, "_disc_type", "") or "").upper()
        self._log(f"[Vorschau] Erzeuge Standbild aus Playlist {t.mpls_nr} bei {at}s…", "DarkCyan")

        def _work():
            ok = False
            try:
                if dt == "BD" and self._disc_letter:
                    ok = grab_bluray_thumb(self._ffmpeg, self._disc_letter, t.mpls_nr, out_png, at, width=960)
                elif drive_val.startswith("iso:"):
                    ok = grab_file_thumb(self._ffmpeg, drive_val[4:], out_png, at, width=960)
                elif self._disc_letter:
                    ok = grab_file_thumb(self._ffmpeg, f"{self._disc_letter}:\\", out_png, at, width=960)
            except Exception:
                ok = False
            self.after(0, lambda: self._show_thumb(out_png, ok, sel))

        threading.Thread(target=_work, daemon=True).start()

    def _show_thumb(self, png, ok, caption):
        if not ok or not Path(png).exists():
            messagebox.showwarning(
                "Vorschau",
                "Konnte kein Vorschaubild erzeugen.\n\n"
                "Bei geschützten Blu-rays muss MakeMKVs Entschlüsselung (libmmbd) für "
                "„System“ aktiv sein (MakeMKV → Einstellungen → Integration). Bei DVDs/ISO "
                "klappt es evtl. nicht. Der Ultra-Hauptworkflow ist davon unberührt.")
            return
        try:
            img = tk.PhotoImage(file=png)
        except Exception as e:
            messagebox.showinfo("Vorschau",
                                 f"Bild wurde erzeugt:\n{png}\n\n(Anzeige fehlgeschlagen: {e})")
            return
        self._thumb_imgs.append(img)   # Referenz halten, sonst weg (GC)

        # Beschriftung aufteilen: großer Titel (E18 – …) + technische Zeile
        title_line, tech_line = caption, ""
        m = re.search(r'(E\d+.*)$', caption)
        if m:
            title_line = m.group(1).strip()
            tech_line  = caption[:m.start()].strip()
        else:
            mm = re.search(r'\.mpls\s*(.*)$', caption)
            if mm and mm.group(1).strip():
                title_line = mm.group(1).strip()
                tech_line  = caption[:mm.start()].strip()

        win = ctk.CTkToplevel(self)
        win.title("Vorschau")
        win.configure(fg_color="#0b0e13")
        win.lift()
        win.attributes("-topmost", True)
        win.after(400, lambda: win.attributes("-topmost", False))

        outer = ctk.CTkFrame(win, fg_color="transparent")
        outer.pack(fill="both", expand=True, padx=22, pady=18)

        # Kopfzeile: großer Episodentitel + dezente technische Zeile
        ctk.CTkLabel(outer, text=title_line or "Vorschau",
                     font=ultra.subtitle(),
                     text_color="#eef3f9", anchor="w", justify="left",
                     wraplength=920,
                     localize=(
                         not bool(title_line)
                         or title_line in {"◀ Hauptfilm", "(Extra)"})).pack(
                             anchor="w")
        if tech_line:
            ctk.CTkLabel(outer, text=tech_line,
                         font=ultra.mono(),
                         text_color="#7d8aa0", anchor="w",
                         localize=False).pack(anchor="w", pady=(2, 10))
        else:
            ctk.CTkLabel(outer, text="", height=6).pack()

        # Bildkarte mit feinem Rahmen
        card = ctk.CTkFrame(outer, corner_radius=18, fg_color="#161b24",
                            border_width=1, border_color="#2a3340")
        card.pack(pady=(2, 14))
        tk.Label(card, image=img, bg="#161b24", bd=0,
                 highlightthickness=0).pack(padx=12, pady=12)

        ultra.ghost_button(
            outer, "Schließen", win.destroy, width=130, height=36
        ).pack()
        win.bind("<Escape>", lambda _event: win.destroy())

    # ── Rip-Verifikation (ffprobe) ────────────────────────────────────────────

    def _verify_rip(self, mkv_path, after_stats=None,
                    postprod_complete=False, run_post=True):
        """Vergleicht die Laufzeit der fertigen MKV mit der Quell-Laufzeit (ffprobe).
        Warnt, wenn die Datei deutlich zu kurz ist (abgebrochener/unvollständiger
        Rip). Komplett isoliert – wirft nie und blockiert den Auto-Lauf nicht."""
        try:
            src = getattr(self, "_last_rip_dur_secs", 0) or 0
            path = Path(mkv_path)
            if self._ffprobe and path.exists():
                if src > 0:
                    actual = probe_duration(self._ffprobe, path)
                    if actual > 0:
                        tol = max(60, src * 0.05)   # Toleranz: 60s oder 5 %
                        if actual < src - tol:
                            msg = (f"'{path.name}' ist {format_secs(int(actual))} lang, "
                                   f"erwartet wären ~{format_secs(int(src))}. "
                                   "Die Datei könnte unvollständig sein.")
                            self._log(f"[Verifikation] ⚠ {msg}", "Red")
                            if not self._auto_rip:
                                messagebox.showwarning("Rip-Verifikation", msg)
                        else:
                            self._log(
                                f"[Verifikation] ✓ Laufzeit ok "
                                f"({format_secs(int(actual))}).", "DarkGreen")
                self._verify_tracks(path)
                self._log_hdr(path)
        except Exception:
            pass
        finally:
            if run_post:
                try:
                    self._post_rip_stats_async(
                        mkv_path, after_write=after_stats,
                        postprod_complete=postprod_complete)
                except Exception:
                    pass

    def _verify_tracks(self, mkv_path):
        """Prüft per ffprobe, ob die gewählte Anzahl Audio-/Untertitelspuren in der
        fertigen Datei steckt. Warnt, wenn welche fehlen. Wirft nie."""
        try:
            exp_a = int(getattr(self, "_expected_audio", 0) or 0)
            exp_s = int(getattr(self, "_expected_sub", 0) or 0)
            if not self._ffprobe or (exp_a <= 0 and exp_s <= 0):
                return
            n_a, n_s = probe_stream_counts(self._ffprobe, mkv_path)
            if n_a < 0:
                return
            problems = []
            if n_a == 0:
                # Immer melden, auch wenn keine Audio-Erwartung gesetzt war -
                # eine Episode ohne Tonspur ist nie gewollt (D-012).
                problems.append("KEIN Audio in der Datei")
            elif exp_a > 0 and n_a < exp_a:
                problems.append(f"Audio {n_a}/{exp_a}")
            if exp_s > 0 and n_s < exp_s:
                problems.append(f"Untertitel {n_s}/{exp_s}")
            if problems:
                msg = ("In '" + Path(mkv_path).name + "' fehlen Spuren: "
                       + ", ".join(problems) + ".")
                self._log(f"[Verifikation] ⚠ {msg}", "Red")
                if not self._auto_rip:
                    messagebox.showwarning("Rip-Verifikation", msg)
            else:
                self._log(f"[Verifikation] ✓ Spuren ok ({n_a} Audio, {n_s} Untertitel).",
                          "DarkGreen")
        except Exception:
            pass

    def _run_metadata_transaction_async(self, plan, on_complete) -> bool:
        """Fuehrt einen vorbereiteten Metadaten-Plan ausserhalb des Tk-Threads
        aus und liefert das Ergebnis exakt einmal zurueck.

        Dieselbe Datei darf waehrenddessen weder eine zweite Metadaten-
        Transaktion noch Statistik-Tags erhalten. ``after``-Fehler verwenden
        denselben Never-throw-Fallback wie der PGS-Abschluss. Wirft nie.
        """
        delivered = False
        delivery_lock = threading.Lock()
        key = ""
        busy = None

        def _deliver(result):
            nonlocal delivered
            try:
                with delivery_lock:
                    if delivered:
                        return
                    delivered = True
                if busy is not None and key:
                    try:
                        busy.discard(key)
                    except Exception:
                        pass
                try:
                    on_complete(*result)
                except Exception as e:
                    try:
                        self._log(f"[Details] Abschluss-Hook: {e}",
                                  "DarkOrange")
                    except Exception:
                        pass
            except Exception:
                pass

        def _dispatch(result):
            try:
                self.after(0, lambda r=result: _deliver(r))
            except Exception:
                _deliver(result)

        try:
            if not callable(on_complete) or not isinstance(plan, dict):
                return False
            safe_plan = dict(plan)
            key = str(Path(safe_plan.get("mkv_path", "")))
            if not key:
                _dispatch((False, "Metadaten-Ziel fehlt", {}))
                return False
            busy = getattr(self, "_metadata_busy", None)
            if not isinstance(busy, set):
                busy = set()
                self._metadata_busy = busy
            stats_busy = getattr(self, "_stats_busy", set())
            if key in busy or key in stats_busy:
                _dispatch((False, "Datei wird bereits schreibend bearbeitet", {}))
                return False
            busy.add(key)

            def _work():
                try:
                    transaction_plan = dict(safe_plan)
                    recalc_bitrate = bool(transaction_plan.pop(
                        "_recalculate_total_bitrate", False))
                    if recalc_bitrate:
                        bitrate = 0
                        try:
                            media = Path(transaction_plan["mkv_path"])
                            duration = probe_duration(
                                getattr(self, "_ffprobe", ""), media) or 0
                            if duration > 0:
                                bitrate = int(media.stat().st_size * 8 / duration)
                        except Exception:
                            bitrate = 0
                        # Lieber kein BPS-Tag als die Bitrate der alten,
                        # inzwischen ersetzten Datei zu behaupten.
                        transaction_plan["total_bitrate"] = bitrate
                    result = apply_metadata_transaction(**transaction_plan)
                    if not isinstance(result, tuple) or len(result) != 3:
                        result = (False, "Ungueltiges Transaktionsergebnis", {})
                except Exception as e:
                    result = (False,
                              f"Metadaten-Worker: {type(e).__name__}: {e}", {})
                _dispatch(result)

            try:
                threading.Thread(
                    target=_work, daemon=True,
                    name="ultra-metadata-transaction").start()
            except Exception as e:
                _dispatch((False,
                           f"Metadaten-Worker nicht startbar: "
                           f"{type(e).__name__}: {e}", {}))
                return False
            return True
        except Exception as e:
            _dispatch((False,
                       f"Metadaten-Plan nicht startbar: {type(e).__name__}: {e}",
                       {}))
            return False

    def _mark_metadata_stats_complete(self, mkv_path) -> None:
        """Merkt transaktional bereits geschriebene Stats defensiv."""
        try:
            done = getattr(self, "_metadata_stats_done", None)
            if not isinstance(done, set):
                done = set()
                self._metadata_stats_done = done
            done.add(str(Path(mkv_path)))
        except Exception:
            pass

    def _apply_pending_final_metadata_async(self, original_path, final_path,
                                            transformed, on_complete) -> bool:
        """Wendet den Metadatenplan nach Auto-Transcode/Normalize erneut auf
        die tatsaechlich finale Datei an. Attachments und globale Tags, die
        HandBrake nicht garantiert uebernimmt, gehen so nicht verloren.
        Wirft nie; ``on_complete`` laeuft exakt einmal.
        """
        completed = False
        complete_lock = threading.Lock()

        def _finish():
            nonlocal completed
            try:
                with complete_lock:
                    if completed:
                        return
                    completed = True
                if callable(on_complete):
                    on_complete()
            except Exception:
                pass

        try:
            pending_all = getattr(self, "_pending_final_metadata", None)
            key = str(Path(original_path))
            pending = (pending_all.pop(key, None)
                       if isinstance(pending_all, dict) else None)
            if not isinstance(pending, dict):
                _finish()
                return False
            raw_plan = pending.get("plan")
            if not isinstance(raw_plan, dict):
                _finish()
                return False
            plan = dict(raw_plan)
            poster = plan.get("poster_path")

            def _cleanup_poster():
                try:
                    if poster and Path(poster).is_file():
                        Path(poster).unlink()
                except Exception:
                    pass

            if not transformed and pending.get("initial_ok") is True:
                _cleanup_poster()
                _finish()
                return False

            final_media = Path(final_path)
            plan["mkv_path"] = final_media
            plan["add_statistics"] = bool(getattr(
                getattr(self, "_engine", None), "write_stats_tags", False))
            try:
                recalc_bitrate = int(plan.get("total_bitrate", 0) or 0) > 0
            except Exception:
                recalc_bitrate = False
            if recalc_bitrate:
                plan["_recalculate_total_bitrate"] = True

            def _done(ok, err, details):
                try:
                    if ok:
                        if isinstance(details, dict) and details.get("statistics"):
                            self._mark_metadata_stats_complete(final_media)
                        if pending.get("write_xmp"):
                            create_xmp_sidecar(
                                final_media, plan.get("embed_meta", {}),
                                episode_title=plan.get("episode_title", ""),
                                episode_str=plan.get("episode_str", ""))
                        self._log("[Details] Metadaten auf der finalen "
                                  "Nachbearbeitungsdatei verifiziert.",
                                  "DarkGreen")
                    else:
                        self._log("[Details] Finale Metadaten konnten nicht "
                                  f"gespeichert werden: "
                                  f"{(err or 'unbekannt')[:180]}",
                                  "OrangeRed")
                except Exception:
                    pass
                finally:
                    _cleanup_poster()
                    _finish()

            return self._run_metadata_transaction_async(plan, _done)
        except Exception:
            _finish()
            return False

    def _discard_pending_final_metadata(self, original_path) -> None:
        """Verwirft nur den eigenen noch offenen Plan und dessen Temp-Poster."""
        try:
            pending_all = getattr(self, "_pending_final_metadata", None)
            pending = (pending_all.pop(str(Path(original_path)), None)
                       if isinstance(pending_all, dict) else None)
            plan = pending.get("plan", {}) if isinstance(pending, dict) else {}
            poster = plan.get("poster_path") if isinstance(plan, dict) else None
            if poster and Path(poster).is_file():
                Path(poster).unlink()
        except Exception:
            pass

    # ── Nachbearbeitung der fertigen MKV (Spuren / Untertitel / Deep-Verify) ──

    def _postprocess_tracks(self, mkv_path, after_pgs=None):
        """Nachbearbeitung per mkvpropedit (schnell): Default-/leeren Segment-Titel
        (z.B. „Folge 1") auf den korrekten Dateinamen setzen – das läuft IMMER, damit
        kein Platzhalter-Titel in der Datei bleibt. Zusätzlich (je nach Option)
        Forced-Untertitel flaggen (#2) und Standard-Audiospur setzen (#4). Optional
        danach PGS→SRT. ``after_pgs`` wird erst nach dessen Abschluss aufgerufen,
        damit weitere Sidecar-/Jellyfin-Schritte den finalen Dateisatz sehen.
        Läuft auch im Auto-Modus. Wirft nie."""
        try:
            do_forced = str(self._cfg.get("ForceSubFlag", "1")) == "1"
            do_audio  = str(self._cfg.get("AudioCleanup", "1")) == "1"
            if Path(self._mkvpropedit).exists():
                from ..core import postprocess as pp
                prefer = pp.parse_prefer_langs(self._cfg.get("PreferAudioLang", ""))
                try:
                    desired = Path(mkv_path).stem
                except Exception:
                    desired = ""
                ok, changes, err = pp.curate_tracks(
                    mkv_path, self._mkvmerge, self._mkvpropedit,
                    set_forced=do_forced, set_default_audio=do_audio,
                    prefer_langs=prefer, desired_title=desired)
                if ok and changes:
                    self._log("[Spuren] " + "; ".join(changes), "DarkGreen")
                elif ok:
                    self._log("[Spuren] nichts anzupassen (Titel/Flags schon korrekt).",
                              "Gray")
                elif err:
                    planned = ("; geplant, nicht angewendet: "
                               + "; ".join(changes)) if changes else ""
                    self._log(f"[Spuren] Fehlgeschlagen: {err[:160]}{planned}",
                              "DarkOrange")
        except Exception:
            pass
        # WICHTIG: Statistik-Tags (BPS/Dauer) schreibt bereits die Engine im
        # Hintergrund-Thread. NICHT hier nochmal aufrufen – '--add-track-statistics-
        # tags' liest die GANZE Datei durch und würde die Oberfläche bei grossen
        # Filmen minutenlang einfrieren (sah aus wie ein Absturz).
        # MakeMKV-/Remux-Reste entfernen, sodass nur die fertige MKV bleibt.
        try:
            self._cleanup_rip_leftovers(mkv_path)
        except Exception:
            pass
        try:
            self._maybe_pgs_to_srt(mkv_path, on_complete=after_pgs)
        except Exception:
            if callable(after_pgs):
                try:
                    after_pgs()
                except Exception:
                    pass

    def _cleanup_rip_leftovers(self, mkv_path):
        """Legacy-Hook ohne dateinamensbasiertes Loeschen. Wirft nie.

        Tempdateien werden von ihrem jeweiligen Erzeuger ueber eindeutige,
        journalisierte Pfade entfernt. Aus einem fertigen MKV-Namen darf weder
        auf eine fremde ``*.tags.xml`` noch auf einen recoverbaren Gesamt-Rip
        geschlossen werden.
        """
        return None

    def _maybe_pgs_to_srt(self, mkv_path, on_complete=None):
        """Optional (#2): externes PGS→SRT-Tool auf die fertige MKV anwenden, falls in
        den Einstellungen ein Befehl/Pfad hinterlegt ist. Platzhalter {input} wird
        durch den Dateipfad ersetzt, sonst angehängt. ``on_complete`` wird genau
        einmal nach Erfolg/Fehler oder sofort bei deaktivierter Option aufgerufen.
        Läuft im Hintergrund. Wirft nie."""
        completed = False

        def _complete():
            nonlocal completed
            if completed:
                return
            completed = True
            if callable(on_complete):
                try:
                    on_complete()
                except Exception as e:
                    try:
                        self._log(f"[Untertitel] Abschluss-Hook: {e}",
                                  "DarkOrange")
                    except Exception:
                        pass

        cmd = (self._cfg.get("PgsToSrtCmd", "") or "").strip()
        if not cmd:
            _complete()
            return
        import os, shlex, subprocess
        try:
            parts = shlex.split(cmd, posix=(os.name != "nt"))
        except Exception:
            parts = [cmd]
        if not parts:
            _complete()
            return
        if any("{input}" in p for p in parts):
            args = [p.replace("{input}", str(mkv_path)) for p in parts]
        else:
            args = parts + [str(mkv_path)]
        self._log("[Untertitel] PGS→SRT läuft…", "DarkCyan")

        def _work():
            message = ""
            color = "DarkOrange"
            try:
                result = subprocess.run(
                    args, capture_output=True, text=True, timeout=3600,
                    creationflags=0x08000000)
                if result.returncode == 0:
                    message = "[Untertitel] PGS→SRT fertig."
                    color = "DarkGreen"
                else:
                    detail = (result.stderr or result.stdout
                              or f"Exit {result.returncode}")[-180:]
                    message = (f"[Untertitel] PGS→SRT-Fehler "
                               f"(Exit {result.returncode}): {detail}")
            except Exception as e:
                message = (f"[Untertitel] PGS→SRT-Fehler: "
                           f"{type(e).__name__}: {e}")

            def _finished():
                try:
                    self._log(message, color)
                finally:
                    _complete()

            try:
                self.after(0, _finished)
            except Exception:
                # Tk kann waehrend des Prozessendes verschwinden. Der Abschluss-
                # Contract gilt trotzdem: State/Queue duerfen nicht dauerhaft
                # gesperrt bleiben. Die defensiven Folge-Hooks werfen selbst nie.
                _complete()

        try:
            threading.Thread(target=_work, daemon=True).start()
        except Exception as e:
            try:
                self._log(f"[Untertitel] PGS→SRT-Startfehler: {e}",
                          "DarkOrange")
            finally:
                _complete()

    def _post_rip_stats_async(self, mkv_path, after_write=None,
                              postprod_complete=False):
        """Bitraten-Tags NACH dem Rip im Hintergrund schreiben – früher
        blockierte das ~2 Min je Episode den Start des nächsten Auto-Rips
        (Laufwerk untätig). Danach, seriell im selben Ablauf, der optionale
        Decode-Test. Bei automatischer Nachbearbeitung wird dieser Abschluss
        bis zur wirklich finalen Datei vertagt. ``after_write`` startet erst,
        nachdem kein mkvpropedit-Schreibzugriff mehr läuft. Wirft nie."""
        try:
            mkv_path = Path(mkv_path)
            deep = str(self._cfg.get("DeepVerify", "0")) == "1"
            write_stats = bool(getattr(self._engine, "write_stats_tags", True))
            auto_post = (not postprod_complete and
                         (str(self._cfg.get("AutoTranscode", "0")) == "1"
                          or str(self._cfg.get("AutoNormalize", "0")) == "1"))

            def _ready():
                if callable(after_write):
                    try:
                        after_write()
                    except Exception as e:
                        self._log(f"[Nachbearbeitung] Abschluss-Hook: {e}",
                                  "DarkOrange")

            metadata_key = str(mkv_path)
            if metadata_key in getattr(self, "_metadata_busy", set()):
                # Defensive Fremdaufrufe warten ebenfalls; der normale Ablauf
                # erreicht diese Stelle ohnehin erst nach dem Metadaten-Commit.
                def _retry_after_metadata():
                    try:
                        if metadata_key in getattr(self, "_metadata_busy", set()):
                            self.after(100, _retry_after_metadata)
                        else:
                            self._post_rip_stats_async(
                                mkv_path, after_write=after_write,
                                postprod_complete=postprod_complete)
                    except Exception:
                        _ready()
                try:
                    self.after(100, _retry_after_metadata)
                except Exception:
                    _ready()
                return

            if not mkv_path.exists():
                return
            if auto_post:
                if write_stats:
                    self._log("Bitraten-Tags: übersprungen – die automatische "
                              "Nachbearbeitung ersetzt die Datei gleich; die "
                              "finale Datei wird danach geprüft und getaggt.",
                              "Gray")
                return
            stats_done = getattr(self, "_metadata_stats_done", set())
            if isinstance(stats_done, set) and metadata_key in stats_done:
                stats_done.discard(metadata_key)
                self._log("✓ Bitraten-Tags zusammen mit den Metadaten sicher "
                          "geschrieben.", "DarkGreen")
                _ready()
                if deep:
                    self._deep_verify(mkv_path)
                return
            if not write_stats:
                _ready()
                if deep:
                    self._deep_verify(mkv_path)
                return
            self._stats_busy.add(str(mkv_path))
            try:
                gb = mkv_path.stat().st_size / (1024 ** 3)
            except Exception:
                gb = 0.0
            self._log(f"Bitraten-Tags laufen im Hintergrund ({gb:.1f} GB "
                      f"lesen) – der nächste Rip startet sofort.", "Gray")

            def _work():
                t0 = time.time()
                try:
                    from ..core.metadata import add_stats_tags
                    ok, err = add_stats_tags(
                        mkv_path, self._mkvpropedit,
                        mkvmerge=getattr(self, "_mkvmerge", ""),
                        ffmpeg=getattr(self, "_ffmpeg", ""))
                except Exception as e:
                    ok, err = False, str(e)

                def _done():
                    self._stats_busy.discard(str(mkv_path))
                    secs = int(time.time() - t0)
                    if ok:
                        self._log(f"✓ Bitraten-Tags geschrieben "
                                  f"({secs // 60}:{secs % 60:02d}) – "
                                  f"{mkv_path.name}", "DarkGreen")
                    else:
                        self._log(f"[WARN] Bitraten-Tags fehlgeschlagen: "
                                  f"{(err or 'unbekannt')[:160]} – die Datei "
                                  f"selbst ist ok.", "OrangeRed")
                    _ready()
                    if deep:
                        self._deep_verify(mkv_path)
                self.after(0, _done)

            threading.Thread(target=_work, daemon=True).start()
        except Exception:
            pass

    def _deep_verify(self, mkv_path):
        """Gründlicher Decode-Test (#3): ffmpeg dekodiert die Datei komplett und meldet
        Korruption; ffprobe prüft Bild+Ton. Läuft im Hintergrund (langsam). Wirft nie."""
        ff = getattr(self, "_ffmpeg", "") or ""
        fp = getattr(self, "_ffprobe", "") or ""
        self._log("[Verifikation] Gründlicher Decode-Test läuft (kann dauern)…", "DarkCyan")

        def _work():
            try:
                from ..core import postprocess as pp
                ok, issues = pp.deep_verify(mkv_path, ff, fp)
            except Exception as e:
                ok, issues = None, [f"abgebrochen: {type(e).__name__}: {e}"]

            def _show():
                def _issue_message(prefix, separator):
                    fragments = [prefix]
                    for index, issue in enumerate(issues or []):
                        if index:
                            fragments.append(I18N.raw_text(separator))
                        fragments.append(
                            I18N.reviewed_text_or_raw(issue))
                    return I18N.localized_text(*fragments)

                if ok is True:
                    self._log("[Verifikation] ✓ Decode-Test ohne Fehler.", "DarkGreen")
                elif ok is False:
                    self._log(
                        _issue_message(
                            "[Verifikation] ⚠ Decode-Test: ", "; "),
                        "Red")
                    if not self._auto_rip:
                        messagebox.showwarning(
                            "Rip-Verifikation (gründlich)",
                            _issue_message(
                                "Mögliche Probleme mit der Datei:\n\n",
                                "\n"))
                else:
                    self._log(
                        _issue_message(
                            "[Verifikation] Nicht vollständig prüfbar: ",
                            "; "),
                        "DarkOrange")
            self.after(0, _show)

        threading.Thread(target=_work, daemon=True).start()

    # ── Push-Benachrichtigung (Apprise) ───────────────────────────────────────

    def _notify(self, title, body):
        """Optionale Push-Benachrichtigung via Apprise (Telegram/Discord/ntfy…).
        Läuft im Hintergrund; wenn keine URL gesetzt/Apprise fehlt, passiert nichts."""
        urls = (self._cfg.get("NotifyApprise", "") or "").strip()
        if not urls:
            return

        def _work():
            try:
                from ..core.notifications import send_notification
                ok, info = send_notification(
                    urls, I18N.translate_text(title),
                    I18N.translate_text(body))
                if not ok and "keine" not in info.lower():
                    self.after(0, lambda: self._log(f"[Push] {info}", "DarkOrange"))
            except Exception:
                pass

        threading.Thread(target=_work, daemon=True).start()

    # ── HDR / Dolby Vision erkennen ────────────────────────────────────────────

    def _log_hdr(self, mkv_path):
        """Erkennt das HDR-Format der fertigen Datei (ffprobe) und loggt es. Wirft nie."""
        try:
            fp = getattr(self, "_ffprobe", "") or ""
            if not fp or not Path(mkv_path).exists():
                return
            import subprocess
            from ..core import postprocess as pp
            r = subprocess.run(
                [fp, "-v", "quiet", "-show_streams", "-of", "json", str(mkv_path)],
                capture_output=True, text=True, timeout=60, creationflags=0x08000000)
            label = pp.detect_hdr(r.stdout or "")
            if label:
                self._last_hdr = label
                self._log(f"[HDR] Bildformat: {label}",
                          "DarkGreen" if pp.is_hdr(label) else "Gray")
        except Exception:
            pass

    def _src_is_hdr(self, path):
        """True, wenn die Datei HDR/Dolby Vision ist (ffprobe). Wirft nie."""
        try:
            fp = getattr(self, "_ffprobe", "") or ""
            if not fp or not Path(path).exists():
                return False
            import subprocess
            from ..core import postprocess as pp
            r = subprocess.run(
                [fp, "-v", "quiet", "-show_streams", "-of", "json", str(path)],
                capture_output=True, text=True, timeout=60, creationflags=0x08000000)
            return pp.is_hdr(pp.detect_hdr(r.stdout or ""))
        except Exception:
            return False

    # ── Komprimieren (HandBrake) / Lautstärke angleichen (ffmpeg) ──────────────

    def _transcode_tool(self):
        """Tools: fertige MKV komprimieren (HandBrake). Datei wählen, Hintergrund."""
        if getattr(self, "_tc_running", False):
            messagebox.showinfo("Komprimieren", "Es läuft bereits eine Verarbeitung.")
            return
        f = filedialog.askopenfilename(
            title="MKV zum Komprimieren wählen",
            initialdir=(self._tvid_default_folder() or None),
            filetypes=[("MKV", "*.mkv"), ("Alle Dateien", "*.*")])
        if f and str(Path(f)) in getattr(self, "_stats_busy", set()):
            messagebox.showinfo("Komprimieren",
                                "Für diese Datei laufen gerade noch die "
                                "Bitraten-Tags im Hintergrund – bitte kurz "
                                "warten (Meldung „✓ Bitraten-Tags“ im Protokoll).")
            return
        if f:
            self._start_transcode_job(Path(f), do_transcode=True, do_normalize=False)

    def _normalize_tool(self):
        """Tools: Lautstärke einer MKV angleichen (EBU R128). Datei wählen, Hintergrund."""
        if getattr(self, "_tc_running", False):
            messagebox.showinfo("Lautstärke", "Es läuft bereits eine Verarbeitung.")
            return
        f = filedialog.askopenfilename(
            title="MKV für Lautstärke-Angleich wählen",
            initialdir=(self._tvid_default_folder() or None),
            filetypes=[("MKV", "*.mkv"), ("Alle Dateien", "*.*")])
        if f and str(Path(f)) in getattr(self, "_stats_busy", set()):
            messagebox.showinfo("Lautstärke",
                                "Für diese Datei laufen gerade noch die "
                                "Bitraten-Tags im Hintergrund – bitte kurz "
                                "warten (Meldung „✓ Bitraten-Tags“ im Protokoll).")
            return
        if f:
            self._start_transcode_job(Path(f), do_transcode=False, do_normalize=True)

    def _validate_postprod_output(self, path, source_path=None,
                                  expected_audio_delta=0):
        """Integritaetswache vor jedem destruktiven Nachbearbeitungs-Commit."""
        try:
            from ..core.postprocess import validate_media_output
            return validate_media_output(
                path, getattr(self, "_mkvmerge", ""),
                getattr(self, "_ffmpeg", ""), source_path=source_path,
                expected_audio_delta=expected_audio_delta)
        except Exception as e:
            return False, f"Ausgabe nicht pruefbar: {type(e).__name__}: {e}"

    def _start_transcode_job(self, src, *, do_transcode, do_normalize,
                             finalize_rip=False):
        """Komprimieren und/oder Lautheit im Hintergrund. Ersetzt optional das
        Original, stellt danach Titel/Statistik-Tags wieder her, benachrichtigt.
        Wirft nie."""
        from ..core import transcode as tc
        src = Path(src)
        if not src.exists():
            return
        if getattr(self, "_tc_running", False):
            # Auto-Rips können schneller fertig werden als HandBrake. Gleiche
            # Datei zusammenführen, sonst FIFO einreihen – niemals still verlieren.
            for i, queued in enumerate(self._tc_queue):
                queued_src, queued_tc, queued_nm = queued[:3]
                queued_finalize = bool(queued[3]) if len(queued) > 3 else False
                if queued_src == src:
                    self._tc_queue[i] = (
                        src, bool(queued_tc or do_transcode),
                        bool(queued_nm or do_normalize),
                        bool(queued_finalize or finalize_rip))
                    return
            self._tc_queue.append((src, bool(do_transcode), bool(do_normalize),
                                   bool(finalize_rip)))
            self._log(f"[Nachbearbeitung] Eingereiht ({len(self._tc_queue)}): "
                      f"{src.name}", "DarkCyan")
            return
        replace = str(self._cfg.get("TranscodeReplace", "0")) == "1"
        codec   = (self._cfg.get("TranscodeCodec", "x265") or "x265").strip()
        try:
            quality = int(self._cfg.get("TranscodeQuality", "22") or 22)
        except Exception:
            quality = 22
        preset  = (self._cfg.get("TranscodePreset", "medium") or "medium").strip()
        hb = tc.find_handbrake(self._cfg.get("HandBrakePath", ""))
        ff = getattr(self, "_ffmpeg", "") or ""
        job_source_identity = tc.file_identity(src)
        if job_source_identity is None:
            try:
                self._log("[Nachbearbeitung] Quelle ist nicht sicher lesbar; "
                          "Auftrag nicht gestartet.", "OrangeRed")
            except Exception:
                pass
            return
        self._tc_running = True

        def _prog(p):
            self.after(0, lambda: self._progressbar.set(min(1.0, max(0.0, p / 100.0))))

        def _work():
            cur = src
            cur_identity = job_source_identity
            msgs = []
            warnings = []
            try:
                if do_transcode:
                    if not hb:
                        warnings.append("HandBrakeCLI fehlt")
                        self.after(0, lambda: self._log(
                            "[Komprimieren] HandBrakeCLI nicht gefunden – Pfad in den "
                            "Einstellungen setzen.", "OrangeRed"))
                    else:
                        transcode_source = Path(cur)
                        transcode_identity = tc.file_identity(transcode_source)
                        if (transcode_identity is None
                                or transcode_identity != cur_identity):
                            raise RuntimeError(
                                "Quelle wurde vor dem Komprimieren ausgetauscht")
                        hdr = self._src_is_hdr(transcode_source)
                        work_dir, dst, stage_error = \
                            tc.reserve_staging_output(
                                transcode_source, "transcode")
                        if dst is None:
                            raise RuntimeError(stage_error or
                                               "Kein sicheres Transcode-Staging")
                        self.after(0, lambda: self._log(
                            f"[Komprimieren] {cur.name} → {codec} "
                            f"(HDR={'ja' if hdr else 'nein'}), CRF {quality}, "
                            f"Preset {preset} … das dauert.", "DarkCyan"))
                        ok, e = tc.transcode_file(hb, transcode_source, dst, codec=codec,
                                                  quality=quality, preset=preset, hdr=hdr,
                                                  on_progress=_prog)
                        if ok and dst.exists() and dst.stat().st_size > 0:
                            valid, validation_error = \
                                self._validate_postprod_output(
                                    dst, transcode_source)
                            if not valid:
                                warnings.append("Komprimat unvollstaendig")
                                raise RuntimeError(
                                    "Komprimierte Ausgabe nicht freigegeben: "
                                    + str(validation_error)
                                    + f"; Staging bleibt erhalten: {dst}")
                            preferred = transcode_source.with_name(
                                transcode_source.stem + ".tc.mkv")
                            committed, final_output, commit_info = \
                                tc.commit_validated_output(
                                    dst, transcode_source,
                                    transcode_identity, replace=replace,
                                    separate_path=preferred)
                            final_identity = tc.file_identity(final_output)
                            if final_output is None or final_identity is None:
                                raise RuntimeError(
                                    commit_info or
                                    "Validiertes Komprimat konnte nicht publiziert werden")
                            cur = Path(final_output)
                            cur_identity = final_identity
                            tc.release_staging_directory(work_dir)
                            separate = cur != transcode_source
                            if not committed or commit_info:
                                warnings.append("Original nicht ersetzt"
                                                if replace and separate
                                                else "Commit mit Hinweis")
                                self.after(0, lambda info=commit_info,
                                           path=cur: self._log(
                                    "[Komprimieren] "
                                    + (info or "Ausgabe blieb separat")
                                    + f" ({path})", "OrangeRed"))
                            if hdr and not self._src_is_hdr(cur):
                                self.after(0, lambda: self._log(
                                    "[HDR] ⚠ Nach dem Komprimieren kein HDR mehr erkannt "
                                    "(Dolby Vision übersteht das oft nicht).", "OrangeRed"))
                            o = int(transcode_identity[2])
                            n = cur.stat().st_size
                            msgs.append(
                                f"komprimiert {o // (1024**2)}→{n // (1024**2)} MB"
                                + (" (separate Datei)" if separate else ""))
                        else:
                            warnings.append("Komprimieren fehlgeschlagen")
                            tc.release_staging_directory(work_dir)
                            self.after(0, lambda e=e: self._log(
                                f"[Komprimieren] Fehlgeschlagen: {e}"
                                + (f"; Teilausgabe bleibt: {dst}"
                                   if dst.exists() else ""), "OrangeRed"))

                if do_normalize:
                    if not ff:
                        warnings.append("ffmpeg fehlt")
                        self.after(0, lambda: self._log(
                            "[Lautheit] ffmpeg nicht gefunden.", "OrangeRed"))
                    else:
                        normalize_source = Path(cur)
                        normalize_identity = tc.file_identity(normalize_source)
                        if (normalize_identity is None
                                or normalize_identity != cur_identity):
                            raise RuntimeError(
                                "Quelle wurde vor der Lautheitsanpassung ausgetauscht")
                        work_dir, dst, stage_error = \
                            tc.reserve_staging_output(
                                normalize_source, "normalize")
                        if dst is None:
                            raise RuntimeError(stage_error or
                                               "Kein sicheres Normalize-Staging")
                        self.after(0, lambda: self._log(
                            "[Lautheit] Gleiche Lautstärke an (EBU R128) …", "DarkCyan"))
                        ok, e = tc.normalize_file(
                            ff, normalize_source, dst, on_progress=_prog)
                        if ok and dst.exists() and dst.stat().st_size > 0:
                            valid, validation_error = \
                                self._validate_postprod_output(
                                    dst, normalize_source)
                            if not valid:
                                warnings.append("Normalisierte Ausgabe unvollstaendig")
                                raise RuntimeError(
                                    "Normalisierte Ausgabe nicht freigegeben: "
                                    + str(validation_error)
                                    + f"; Staging bleibt erhalten: {dst}")
                            preferred = normalize_source.with_name(
                                normalize_source.stem + ".norm.mkv")
                            committed, final_output, commit_info = \
                                tc.commit_validated_output(
                                    dst, normalize_source,
                                    normalize_identity, replace=True,
                                    separate_path=preferred)
                            final_identity = tc.file_identity(final_output)
                            if final_output is None or final_identity is None:
                                raise RuntimeError(
                                    commit_info or
                                    "Validierte Lautheitsausgabe konnte nicht publiziert werden")
                            cur = Path(final_output)
                            cur_identity = final_identity
                            tc.release_staging_directory(work_dir)
                            separate = cur != normalize_source
                            if not committed or commit_info:
                                warnings.append("Normalisierte Datei nicht ersetzt"
                                                if separate else
                                                "Commit mit Hinweis")
                                self.after(0, lambda info=commit_info,
                                           path=cur: self._log(
                                    "[Lautheit] "
                                    + (info or "Ausgabe blieb separat")
                                    + f" ({path})", "DarkOrange"))
                            msgs.append("Lautstärke angeglichen"
                                        + (" (separate Datei)" if separate else ""))
                        else:
                            warnings.append("Lautstärke fehlgeschlagen")
                            tc.release_staging_directory(work_dir)
                            self.after(0, lambda e=e: self._log(
                                f"[Lautheit] Fehlgeschlagen: {e}"
                                + (f"; Teilausgabe bleibt: {dst}"
                                   if dst.exists() else ""), "OrangeRed"))
            except Exception as ex:
                warnings.append(f"Abbruch: {type(ex).__name__}")
                self.after(0, lambda ex=ex: self._log(
                    f"[Nachbearbeitung] Abbruch: {ex}", "OrangeRed"))
            finally:
                final_path = Path(cur)
                final_expected_identity = cur_identity
                done = "; ".join(msgs) or "nichts geändert"
                def _finished_ui():
                    self._progressbar.set(0)
                    final_is_unchanged = (
                        tc.file_identity(final_path) == final_expected_identity)
                    if not final_is_unchanged:
                        warnings.append("Finaldatei wurde zwischenzeitlich ausgetauscht")
                    color = "DarkOrange" if warnings else "DarkGreen"
                    suffix = ("; Hinweise: " + ", ".join(warnings)
                              if warnings else "")
                    self._log(f"[Nachbearbeitung] Fertig: {done}{suffix}", color)
                    self._notify(
                        "Nachbearbeitung mit Hinweisen" if warnings
                        else "Nachbearbeitung fertig",
                        f"{src.name}: {done}{suffix}")

                    if not final_is_unchanged:
                        # Keine Metadaten- oder Track-Edits auf einer Datei, die
                        # nicht mehr die gerade validierte Ausgabe ist.
                        RipperApp._discard_pending_final_metadata(self, src)
                        self._log(
                            "[Nachbearbeitung] Finalpfad wurde ausgetauscht; "
                            "weitere Schreibschritte unterbleiben.", "OrangeRed")
                        self._tc_running = False
                        self._start_next_transcode_job()
                        return

                    def _after_final_tracks():
                        # Die Job-Sperre umfasst auch Track-Edits und optionales
                        # PGS/OCR. So kann dieselbe Datei nicht parallel erneut
                        # verarbeitet werden, bevor der Abschluss-Hook läuft.
                        self._tc_running = False
                        if finalize_rip:
                            self._verify_rip(
                                final_path,
                                after_stats=lambda p=final_path:
                                self._post_finish_extras(p),
                                postprod_complete=True)
                        self._start_next_transcode_job()

                    def _continue_with_final_tracks():
                        self._postprocess_tracks(
                            final_path, after_pgs=_after_final_tracks)

                    if finalize_rip:
                        # HandBrake garantiert weder globale Matroska-Tags
                        # noch Cover-Attachments. Der urspruengliche Plan wird
                        # deshalb erst auf der tatsaechlichen Endausgabe erneut
                        # verifiziert committed; die Job-Sperre bleibt aktiv.
                        RipperApp._apply_pending_final_metadata_async(
                            self, src, final_path, bool(msgs),
                            _continue_with_final_tracks)
                    else:
                        _continue_with_final_tracks()
                self.after(0, _finished_ui)

        threading.Thread(target=_work, daemon=True).start()

    def _start_next_transcode_job(self):
        """Startet den nächsten gültigen FIFO-Job. Nur im Tk-Thread aufrufen."""
        try:
            if self._tc_running:
                return
            while self._tc_queue:
                queued = self._tc_queue.pop(0)
                src, do_tc, do_nm = queued[:3]
                finalize_rip = bool(queued[3]) if len(queued) > 3 else False
                if Path(src).is_file():
                    self._start_transcode_job(
                        src, do_transcode=do_tc, do_normalize=do_nm,
                        finalize_rip=finalize_rip)
                    return
                self._log(f"[Nachbearbeitung] Quelle fehlt, übersprungen: "
                          f"{Path(src).name}", "DarkOrange")
        except Exception as e:
            self._log(f"[Nachbearbeitung] Warteschlange: {e}", "OrangeRed")

    def _maybe_auto_postprod(self, mkv_path):
        """Nach dem Rip optional automatisch komprimieren/normalisieren (Hintergrund).
        Wirft nie."""
        try:
            do_tc = str(self._cfg.get("AutoTranscode", "0")) == "1"
            do_nm = str(self._cfg.get("AutoNormalize", "0")) == "1"
            if (do_tc or do_nm) and Path(mkv_path).exists():
                self._start_transcode_job(Path(mkv_path), do_transcode=do_tc,
                                          do_normalize=do_nm,
                                          finalize_rip=True)
        except Exception:
            pass

    # ── Audiospuren hinzufügen (mehrere + Auto-Sync) ──────────────────────────

    def _add_audio_tool(self):
        """Tools: eine oder mehrere externe Tonspuren verlustfrei in eine MKV mixen,
        optional automatisch synchronisiert. Wirft nie."""
        if getattr(self, "_aa_running", False):
            messagebox.showinfo("Audiospuren", "Es läuft bereits eine Verarbeitung.")
            return
        from ..core import addaudio as aa
        mkv = filedialog.askopenfilename(
            title="MKV wählen (Ziel)",
            initialdir=(self._tvid_default_folder() or None),
            filetypes=[("MKV", "*.mkv"), ("Alle Dateien", "*.*")])
        if not mkv:
            return
        files = filedialog.askopenfilenames(
            title="Audiodateien wählen (mehrere möglich)",
            initialdir=str(Path(mkv).parent),
            filetypes=[("Audio/Video", "*.ac3 *.eac3 *.dts *.dtshd *.flac *.aac "
                        "*.mka *.m4a *.wav *.mkv *.mp3 *.thd *.truehd *.opus"),
                       ("Alle Dateien", "*.*")])
        if not files:
            return

        win = ctk.CTkToplevel(self)
        win.title("Audiospuren hinzufügen")
        win.geometry("660x540")
        win.transient(self)
        try:
            win.after(120, win.lift)
        except Exception:
            pass
        ctk.CTkLabel(win, text=f"{len(files)} Audiodatei(en) hinzufügen zu: {Path(mkv).name}",
                     font=ultra.body("bold")).pack(
                         anchor="w", padx=16, pady=(12, 4))
        scroll = ctk.CTkScrollableFrame(win, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=10, pady=6)
        rows = []
        for f in files:
            fr = ctk.CTkFrame(scroll, fg_color=C_CARD2, corner_radius=8)
            fr.pack(fill="x", padx=4, pady=3)
            ctk.CTkLabel(
                fr, text=Path(f).name, anchor="w", width=280,
                localize=False).pack(
                side="left", padx=8, pady=6)
            ctk.CTkLabel(fr, text="Sprache:").pack(side="left")
            lang_v = ctk.StringVar(value=aa.guess_lang(f))
            ultra.text_field(fr, textvariable=lang_v, width=64).pack(
                side="left", padx=(2, 8))
            ctk.CTkLabel(fr, text="Name:").pack(side="left")
            name_v = ctk.StringVar(value="")
            ultra.text_field(fr, textvariable=name_v, width=168).pack(
                side="left", padx=2)
            rows.append((f, lang_v, name_v))

        sync_v = ctk.BooleanVar(value=True)
        def_v  = ctk.BooleanVar(value=False)
        repl_v = ctk.BooleanVar(value=False)
        for txt, var in [("Automatisch synchronisieren (empfohlen)", sync_v),
                         ("Erste neue Spur als Standard-Ton setzen", def_v),
                         ("Original-MKV ersetzen (sonst neue Datei)", repl_v)]:
            ctk.CTkCheckBox(
                win, text=txt, variable=var,
                checkbox_width=ultra_theme.TARGET_MIN,
                checkbox_height=ultra_theme.TARGET_MIN).pack(
                    anchor="w", padx=18, pady=2)

        bar = ctk.CTkFrame(win, fg_color="transparent")
        bar.pack(fill="x", padx=12, pady=10)

        def _go():
            meta = [{"file": f, "lang": (lv.get().strip() or "und"),
                     "name": nv.get().strip()} for (f, lv, nv) in rows]
            sync = sync_v.get(); repl = repl_v.get(); firstdef = def_v.get()
            win.destroy()
            self._start_add_audio(mkv, meta, sync, repl, firstdef)

        ultra.primary_button(
            bar, "Hinzufügen", _go, width=160
        ).pack(side="left")
        ultra.ghost_button(
            bar, "Abbrechen", win.destroy, width=120
        ).pack(side="right")
        win.bind("<Escape>", lambda _event: win.destroy())

    def _start_add_audio(self, mkv, files_meta, auto_sync, replace, first_default):
        """Identitätsgebundene Add-Audio-Transaktion im Hintergrund. Wirft nie."""
        from ..core import addaudio as aa

        def _safe_ui(callback):
            try:
                self.after(0, callback)
                return True
            except Exception:
                return False

        def _safe_log(message, color="Black"):
            def _write():
                try:
                    self._log(str(message), color)
                except Exception:
                    pass
            _safe_ui(_write)

        try:
            mkv = Path(mkv)
            if aa.file_identity(mkv) is None or getattr(self, "_aa_running", False):
                return
            mm = self._mkvmerge
            ff = getattr(self, "_ffmpeg", "") or ""
            fp = getattr(self, "_ffprobe", "") or ""
            if not aa._resolve_tool(mm):
                self._log("[Audio] mkvmerge fehlt – nichts verändert.", "OrangeRed")
                return
            if not aa._resolve_tool(ff):
                self._log("[Audio] ffmpeg fehlt – der notwendige Paket-Vollscan "
                          "ist nicht möglich; nichts verändert.", "OrangeRed")
                return
            raw_meta = [dict(item) for item in files_meta
                        if isinstance(item, dict)]
            if not raw_meta:
                self._log("[Audio] Keine gültigen Audiodateien.", "OrangeRed")
                return
            self._aa_running = True
            self._log(f"[Audio] Füge {len(raw_meta)} Spur(en) zu {mkv.name} hinzu …",
                      "DarkCyan")
        except Exception:
            return

        prepared_count = [0]

        def _prepare(snapshot, items):
            prepared_meta, prepare_error = aa.prepare_additions(mm, items)
            if not prepared_meta:
                return [], prepare_error
            try:
                total = int(probe_duration(fp, snapshot)) if fp else 0
            except Exception:
                total = 0
            additions = []
            for index, fm in enumerate(prepared_meta):
                delay = 0
                if auto_sync and ff:
                    d, confidence = aa.find_offset_ms(
                        ff, str(snapshot), fm["file"], total_secs=total)
                    name = Path(fm["file"]).name
                    if d is not None:
                        delay = d
                        color = "DarkGreen" if confidence > 0.4 else "DarkOrange"
                        _safe_log(
                            f"[Audio] {name}: Versatz {d:+d} ms "
                            f"(Sicherheit {confidence:.2f})", color)
                        if confidence <= 0.4:
                            _safe_log(
                                f"[Audio] ⚠ {name}: geringe Sync-Sicherheit – bitte "
                                "kurz prüfen.", "OrangeRed")
                    else:
                        _safe_log(
                            f"[Audio] {name}: Auto-Sync nicht möglich (Delay 0).",
                            "DarkOrange")
                additions.append({
                    "file": fm["file"], "track_id": fm["track_id"],
                    "lang": fm.get("lang", "und"), "name": fm.get("name", ""),
                    "delay_ms": delay,
                    "default": bool(first_default and index == 0)})
            prepared_count[0] = len(additions)
            _safe_log("[Audio] Mische verlustfrei (mkvmerge) …", "DarkCyan")
            return additions, ""

        def _validate(output, snapshot):
            try:
                return self._validate_postprod_output(
                    output, source_path=snapshot,
                    expected_audio_delta=prepared_count[0])
            except Exception as exc:
                return False, f"{type(exc).__name__}: {exc}"

        def _progress(percent):
            def _set():
                try:
                    self._progressbar.set(min(1.0, float(percent) / 100.0))
                except Exception:
                    pass
            _safe_ui(_set)

        def _work():
            try:
                ok, error, details = aa.add_audio_transaction(
                    mm, mkv, raw_meta, replace=bool(replace),
                    prepare=_prepare, validator=_validate,
                    on_progress=_progress)
                details = details if isinstance(details, dict) else {}
                final_raw = details.get("final_path") or ""
                final = Path(final_raw) if final_raw else None
                if ok and final is not None:
                    count = prepared_count[0]
                    _safe_log(
                        f"[Audio] Geprüft fertig: {final.name} "
                        f"(+{count} Spur(en)).", "DarkGreen")
                    def _notice():
                        try:
                            self._notify("Audiospuren hinzugefügt",
                                         f"{final.name}: +{count} Spur(en)")
                        except Exception:
                            pass
                    _safe_ui(_notice)
                    if error:
                        _safe_log(f"[Audio] Hinweis: {error}", "DarkOrange")
                    return

                recovery = details.get("output_recovery") or final_raw
                original = details.get("source_recovery") or ""
                suffixes = []
                if recovery:
                    suffixes.append(f"Ausgabe bewahrt: {Path(recovery).name}")
                if original:
                    suffixes.append(f"Original bewahrt: {Path(original).name}")
                suffix = ("; " + "; ".join(suffixes)) if suffixes else ""
                _safe_log(f"[Audio] Sicher abgebrochen: {error or 'unbekannter Fehler'}"
                          f"{suffix}", "OrangeRed")
            except Exception as exc:
                _safe_log(f"[Audio] Abbruch: {type(exc).__name__}: {exc}",
                          "OrangeRed")
            finally:
                self._aa_running = False
                _safe_ui(lambda: self._progressbar.set(0))

        try:
            threading.Thread(target=_work, daemon=True,
                             name="ultra-addaudio-transaction").start()
        except Exception as exc:
            self._aa_running = False
            _safe_log(f"[Audio] Worker nicht startbar: {exc}", "OrangeRed")

    # ── Kontaktabzug: Standbilder ALLER Episoden als Raster ───────────────────

    def _render_thumb_grid(self, win_title, items):
        """Zeigt Standbilder einer Titel-Liste als Raster – Reihenfolge = items-Reihenfolge.
        items: Liste von (TitleInfo, Label-Text[, Label-ist-UI-Text]).
        Gemeinsame Basis für Kontaktabzug UND „Disc-Reihenfolge mit Bildern".
        Läuft im Hintergrund, wirft nie."""
        if not self._ffmpeg or not Path(self._ffmpeg).exists():
            messagebox.showinfo("Vorschaubilder",
                                "Für Standbilder wird ffmpeg benötigt (wie bei der Vorschau).")
            return
        if not items:
            return
        normalized_items = []
        try:
            for item in items:
                title, label = item[0], item[1]
                localize_label = bool(item[2]) if len(item) > 2 else False
                normalized_items.append((title, label, localize_label))
        except Exception:
            return
        if not normalized_items:
            return
        dt        = (getattr(self, "_disc_type", "") or "").upper()
        drive_val = self._drive_var.get()

        win = ctk.CTkToplevel(self)
        win.title(win_title)
        win.geometry("1180x780")
        win.configure(fg_color="#0f141c")
        win.lift()
        ctk.CTkLabel(win, text=win_title,
                     font=ultra.ui(ultra_theme.TYPE_BODY_LARGE, "bold"),
                     text_color=ultra_theme.color_for_mode(
                         ultra_theme.C_INK_HEAD, True)).pack(pady=(14, 2))
        info = ctk.CTkLabel(win, text=f"Erzeuge {len(normalized_items)} Standbilder… "
                                      f"(läuft im Hintergrund, kann etwas dauern)",
                            font=ultra.body(),
                            text_color=ultra_theme.color_for_mode(
                                ultra_theme.C_MUTED, True))
        info.pack(pady=(0, 8))
        grid = ctk.CTkScrollableFrame(win, fg_color="transparent")
        grid.pack(fill="both", expand=True, padx=12, pady=8)

        import tempfile
        cols = 3

        def _place(idx, png, label, localize_label):
            try:
                img = tk.PhotoImage(file=png)
                self._thumb_imgs.append(img)   # Referenz halten
                cell = ctk.CTkFrame(grid, corner_radius=14, fg_color=C_CARD)
                r, c = divmod(idx, cols)
                cell.grid(row=r, column=c, padx=10, pady=10, sticky="nsew")
                holder = ctk.CTkFrame(cell, corner_radius=10, fg_color="#0b0e13")
                holder.pack(padx=8, pady=(8, 4))
                tk.Label(holder, image=img, bg="#0b0e13", bd=0,
                         highlightthickness=0).pack(padx=4, pady=4)
                ctk.CTkLabel(cell, text=label,
                             font=ultra.body("bold"),
                             text_color=C_HEAD,
                             localize=localize_label).pack(pady=(0, 8))
            except Exception:
                pass

        def _work():
            done = 0
            for n, (t, label, localize_label) in enumerate(normalized_items):
                out_png = str(Path(tempfile.gettempdir()) / f"ripper_cs_{t.tid}.png")
                at = max(30, min(180, int((t.duration_secs or 0) * 0.25))) or 120
                ok = False
                try:
                    if dt == "BD" and self._disc_letter:
                        ok = grab_bluray_thumb(self._ffmpeg, self._disc_letter,
                                               t.mpls_nr, out_png, at, width=360)
                    elif drive_val.startswith("iso:"):
                        ok = grab_file_thumb(self._ffmpeg, drive_val[4:], out_png, at, width=360)
                    elif self._disc_letter:
                        ok = grab_file_thumb(self._ffmpeg, f"{self._disc_letter}:\\",
                                             out_png, at, width=360)
                except Exception:
                    ok = False
                if ok:
                    done += 1
                    self.after(
                        0, lambda nn=n, p=out_png, l=label,
                        ll=localize_label: _place(nn, p, l, ll))
                self.after(0, lambda d=done, tot=len(normalized_items):
                           info.configure(text=f"{d}/{tot} Standbilder erzeugt…"))
            self.after(0, lambda: info.configure(
                text=f"Fertig: {done}/{len(normalized_items)} Standbilder."))

        threading.Thread(target=_work, daemon=True).start()

    def _contact_sheet(self):
        """Standbilder aller Titel in der aktuellen Reihenfolge – Gegenkontrolle."""
        if not self._title_order:
            messagebox.showinfo("Kontaktabzug", "Keine Titel – bitte erst scannen.")
            return
        base_ep = self._ep_value()
        mode    = self._mode.get()
        items = []
        for i, tid in enumerate(self._title_order):
            t = self._titles.get(tid)
            if not t:
                continue
            label = (f"E{base_ep + i:02d}" if mode in ("Serie", "Anime")
                     else f"Titel {i + 1}")
            items.append((t, label, mode == "Film"))
        self._render_thumb_grid("Kontaktabzug – alle Episoden der Disc", items)

    # ── Rip-Callbacks ─────────────────────────────────────────────────────────

    def _on_rip_progress(self, p: RipProgress):
        # RipEngine aktualisiert ein langlebiges RipProgress-Objekt. Ein Tk-
        # Callback darf deshalb nicht erst später dieselbe mutable Referenz
        # lesen, sonst kann z. B. die ISO-Prüfung schon als MakeMKV-Phase
        # erscheinen. Nur skalare Werte dieses exakten Ereignisses capturen.
        try:
            snapshot = {
                "log_line": str(getattr(p, "log_line", "") or ""),
                "percent": max(
                    0, min(100, int(getattr(p, "percent", 0) or 0))),
                "phase": str(getattr(p, "phase", "") or ""),
                "eta_sec": max(
                    0, int(getattr(p, "eta_sec", 0) or 0)),
                "speed_bps": max(
                    0.0, float(getattr(p, "speed_bps", 0.0) or 0.0)),
                "size_bytes": max(
                    0, int(getattr(p, "size_bytes", 0) or 0)),
                "elapsed_sec": max(
                    0, int(getattr(p, "elapsed_sec", 0) or 0)),
            }
        except Exception:
            return False

        def _do(values=snapshot):
            if values["log_line"]:
                return
            self._progressbar.set(values["percent"] / 100)
            phase_fragments = [
                I18N.reviewed_text_or_raw(values["phase"])]
            if values["percent"] > 0:
                phase_fragments.append(
                    I18N.raw_text(f"   {values['percent']}%"))
            if values["eta_sec"] > 0:
                phase_fragments.append(
                    f"   –   noch ca. {format_secs(values['eta_sec'])}")
            if self._auto_rip:
                _an = self._auto_progress_note()
                if _an:
                    phase_fragments[0:0] = [
                        I18N.raw_text("["),
                        I18N.reviewed_text_or_raw(_an),
                        I18N.raw_text("]   "),
                    ]
            self._lbl_phase.configure(
                text=I18N.localized_text(*phase_fragments))
            speed_str = ""
            if values["speed_bps"] > 0:
                mb_s = values["speed_bps"] / (1024 * 1024)
                speed_str = f"{mb_s:.1f} MB/s"
            if values["size_bytes"] > 0:
                speed_str += (
                    f"  |  {format_size(values['size_bytes'])}")
            if values["elapsed_sec"] > 0:
                speed_str += (
                    f"  |  {format_secs(values['elapsed_sec'])}")
            self._lbl_speed.configure(text=speed_str)
        try:
            self.after(0, _do)
            return True
        except Exception:
            return False

    def _apply_ultra_theme(self):
        """Ultra-Design (warm, Terracotta) global auf customtkinter anwenden:
        Fensterhintergrund + akzentgetriebene Standard-Widgets (Buttons,
        Fortschritt, Checkbox, Switch, Slider, Segmented, OptionMenu). Defensiv –
        fehlende Theme-Schluessel werden uebersprungen, wirft nie."""
        try:
            from .theme import (C_BLUE, C_BLUE_H, C_WINDOW, C_PAPER, C_SIDEBAR,
                                C_BORDER, C_INK)
        except Exception:
            return
        acc, acc_h = C_BLUE, C_BLUE_H
        try:
            self.configure(fg_color=C_WINDOW)
        except Exception:
            pass
        tm = getattr(ctk, "ThemeManager", None)
        th = getattr(tm, "theme", None) if tm else None
        if not th:
            return
        def setk(widget, key, value):
            try:
                if widget in th and key in th[widget]:
                    th[widget][key] = value
            except Exception:
                pass
        setk("CTk", "fg_color", list(C_WINDOW))
        setk("CTkToplevel", "fg_color", list(C_WINDOW))
        setk("CTkFrame", "fg_color", list(C_PAPER))
        setk("CTkFrame", "top_fg_color", list(C_SIDEBAR))
        setk("CTkFrame", "border_color", list(C_BORDER))
        setk("CTkLabel", "text_color", list(C_INK))
        setk("CTkButton", "fg_color", [acc, acc])
        setk("CTkButton", "hover_color", [acc_h, acc_h])
        setk("CTkButton", "border_color", list(C_BORDER))
        setk("CTkProgressBar", "progress_color", [acc, acc])
        setk("CTkCheckBox", "fg_color", [acc, acc])
        setk("CTkCheckBox", "hover_color", [acc_h, acc_h])
        setk("CTkRadioButton", "fg_color", [acc, acc])
        setk("CTkRadioButton", "hover_color", [acc_h, acc_h])
        setk("CTkSwitch", "progress_color", [acc, acc])
        setk("CTkSlider", "button_color", [acc, acc])
        setk("CTkSlider", "button_hover_color", [acc_h, acc_h])
        setk("CTkSegmentedButton", "text_color", list(C_INK))
        setk("CTkSegmentedButton", "fg_color", list(C_CARD2))
        setk("CTkSegmentedButton", "unselected_color", list(C_CARD2))
        setk("CTkSegmentedButton", "unselected_hover_color", list(C_HOVER))
        setk("CTkSegmentedButton", "selected_color", list(
            ultra_theme.C_ACCENT_BORDER))
        setk("CTkSegmentedButton", "selected_hover_color", list(
            ultra_theme.C_ACCENT_SOFT))
        setk("CTkOptionMenu", "fg_color", [acc, acc])
        setk("CTkOptionMenu", "button_color", [acc_h, acc_h])
        setk("CTkOptionMenu", "button_hover_color", [acc_h, acc_h])
        setk("CTkComboBox", "button_color", [acc, acc])
        setk("CTkComboBox", "button_hover_color", [acc_h, acc_h])
        setk("CTkScrollableFrame", "label_fg_color", list(C_SIDEBAR))

    def _post_finish_extras(self, mkv_path):
        """Nach erfolgreichem Rip optional Jellyfin sofort aktualisieren
        und fehlende Untertitel-Sprachen per Datei-Hash nachladen. Beides
        konfig-gesteuert und vollständig defensiv. Netzwerk- und Tool-Aufrufe
        laufen nie im Tk-Hauptthread."""
        cfg = dict(getattr(self, "_cfg", {}) or {})
        target = Path(mkv_path)
        mkvmerge = (getattr(self, "_mkvmerge", "")
                    or getattr(self, "mkvmerge", ""))

        def _ui_log(message, color):
            try:
                self.after(0, lambda m=message, c=color: self._log(m, c))
            except Exception:
                pass

        def _work():
            # Erst Sidecars laden, dann den Medienserver aktualisieren, damit
            # dessen Scan den wirklich finalen Dateisatz sieht.
            try:
                from ..core import subtitles_dl
                ok, n, msg = subtitles_dl.download_after_rip(
                    cfg, target, mkvmerge)
                if ok and n:
                    _ui_log(f"Untertitel nachgeladen: {n} ({msg})", "DarkGreen")
                elif ok is False:
                    _ui_log(f"Untertitel: {msg}", "DarkOrange")
            except Exception as e:
                _ui_log(f"Untertitel-Hook übersprungen: {e}", "Gray")
            try:
                from ..core import jellyfin
                ok, msg = jellyfin.refresh_after_rip(cfg, target)
                if ok:
                    _ui_log(f"Jellyfin aktualisiert: {msg}", "DarkGreen")
                elif ok is False:
                    _ui_log(f"Jellyfin: {msg}", "Orange")
            except Exception as e:
                _ui_log(f"Jellyfin-Hook übersprungen: {e}", "Gray")

        threading.Thread(target=_work, daemon=True,
                         name="ultra-post-finish").start()

    def _on_rip_done(self, ok: bool, err: str, mkv_path: Path):
        def _do():
            self._ripping = False
            self._btn_rip.configure(state="normal")
            self._btn_auto.configure(state="normal")
            self._btn_extras.configure(state="normal")
            self._btn_stop.configure(state="disabled")
            self._draw_disc(spinning=False)

            if not ok:
                self._workflow_rip_completed = False
                self._update_workflow_stepper()
                is_stop = bool(err and "abgebroch" in err.lower())
                try:
                    recovery_path = (Path(mkv_path) if mkv_path
                                     and Path(mkv_path).is_file() else None)
                except Exception:
                    recovery_path = None
                # Automatische Wiederholung bei ECHTEM Fehler (nicht bei Stopp), genau 1x.
                # Eine bereits vollstaendig gepruefte Recovery-Datei darf nicht
                # durch einen neuen Disc-Lauf verdoppelt oder vergessen werden.
                if (not is_stop and recovery_path is None
                        and not getattr(self, "_rip_retried", False)
                        and getattr(self, "_last_job", None) is not None):
                    self._rip_retried = True
                    self._log(f"[Wiederholung] Rip fehlgeschlagen ({(err or '')[:80]}) – "
                              "versuche es automatisch noch einmal…", "Orange")
                    self._ripping = True
                    self._btn_rip.configure(state="disabled")
                    self._btn_auto.configure(state="disabled")
                    self._btn_stop.configure(state="normal")
                    self._spin_disc()
                    self._update_workflow_stepper()
                    self.after(1500, lambda: self._launch_engine_job(
                        self._last_job))
                    return
                self._auto_rip = False   # Auto-Modus bei Fehler/Abbruch beenden
                self._auto_continue = False
                self._is_extra_rip = False
                self._specials_active = False
                self._specials_then_next = False
                self._split_active = False
                self._btn_auto.configure(state="normal")
                restore_settings()
                # Bei bewusstem Stopp keine Fehler-Popup-Meldung zeigen
                if is_stop:
                    self._log("[STOP] Rip abgebrochen.", "Red")
                else:
                    self._log(f"[FEHLER] Rip gescheitert (auch nach Wiederholung): {err}", "Red")
                    if recovery_path is not None:
                        self._log("[RETTUNG] Die nicht als Ziel freigegebene "
                                  "Pruefdatei wurde nicht geloescht: "
                                  f"{recovery_path}",
                                  "DarkOrange")
                    self._notify("Rip fehlgeschlagen", (err or "")[:300])
                    if str(self._cfg.get("UnattendedMode", "0")) != "1":
                        messagebox.showerror(
                            "Rip-Fehler",
                            I18N.reviewed_text_or_raw(err))
                return

            # ``ok`` kommt erst nach dem verifizierten, atomaren Engine-Commit.
            # Nachgelagerte Metadatenarbeit setzt _ripping unten voruebergehend
            # erneut und haelt den Schritt bis zu ihrem Ende auf "Aktuell".
            self._workflow_rip_completed = True
            self._update_workflow_stepper()

            # ── Extra-Rip: einfacher Abschluss (keine Episodennummer, kein Auto) ──
            if self._is_extra_rip:
                self._is_extra_rip = False
                self._log(f"Extra fertig: {mkv_path.name}", "DarkGreen")
                if Path(self._mkvpropedit).exists():
                    meta_ok, meta_err, _meta_info = yield {
                        "mkv_path": mkv_path,
                        "mkvpropedit": self._mkvpropedit,
                        "mkvmerge": self._mkvmerge,
                        "ffmpeg": self._ffmpeg,
                        "embed_meta": {"title": mkv_path.stem},
                        "add_statistics": bool(getattr(
                            getattr(self, "_engine", None),
                            "write_stats_tags", False)),
                    }
                    if meta_ok and _meta_info.get("statistics"):
                        RipperApp._mark_metadata_stats_complete(self, mkv_path)
                    if not meta_ok:
                        self._log(f"[Details] Extra-Metadaten: "
                                  f"{(meta_err or 'unbekannt')[:160]}",
                                  "DarkOrange")
                show_toast("Extra fertig", mkv_path.name)
                return

            # ── Specials-Kette: dieses Extra (S00) fertig -> nächstes ────────
            if getattr(self, "_specials_active", False):
                self._log(f"[Specials] Fertig: {mkv_path.name}", "DarkGreen")
                self._last_mkv = mkv_path
                if Path(self._mkvpropedit).exists():
                    meta_ok, meta_err, _meta_info = yield {
                        "mkv_path": mkv_path,
                        "mkvpropedit": self._mkvpropedit,
                        "mkvmerge": self._mkvmerge,
                        "ffmpeg": self._ffmpeg,
                        "embed_meta": {"title": mkv_path.stem},
                        "add_statistics": bool(getattr(
                            getattr(self, "_engine", None),
                            "write_stats_tags", False)),
                    }
                    if meta_ok and _meta_info.get("statistics"):
                        RipperApp._mark_metadata_stats_complete(self, mkv_path)
                    if not meta_ok:
                        self._log(f"[Details] Special-Metadaten: "
                                  f"{(meta_err or 'unbekannt')[:160]}",
                                  "DarkOrange")
                self._verify_rip(mkv_path, postprod_complete=True)
                self._specials_idx += 1
                self.after(800, self._rip_next_special)
                return

            # ── Gesamt-Rip fertig -> in Episoden aufteilen ───────────────────
            if getattr(self, "_split_active", False):
                self._verify_rip(mkv_path, run_post=False)
                self._do_split(mkv_path)
                return

            self._log(f"Rip abgeschlossen: {mkv_path.name}", "DarkGreen")
            self._last_mkv = mkv_path

            # Disc als „bearbeitet" merken (Serie UND Film) – neben dem Programm
            # in seen_discs.json. Upsert: mehrfach je Episode = nur last_seen neu.
            try:
                from ..core.config import record_seen_disc
                eps = [self._titles[t] for t in self._title_order
                       if t in self._titles]
                sig = (self._disc_order_signature(eps) if eps
                       else (getattr(self, "_disc_name", "") or ""))
                if str(sig).strip("|").strip():
                    record_seen_disc(sig,
                                     title=(self._txt_name.get().strip()
                                            or getattr(self, "_disc_name", "")),
                                     disc_type=self._mode.get(),
                                     disc_name=getattr(self, "_disc_name", ""))
            except Exception:
                pass

            # Metadaten einbetten
            if Path(self._mkvpropedit).exists():
                _mode    = self._mode.get()
                _ep      = self._ep_value()
                _season  = int(self._staffel.get() or "1")
                _ep_t    = self._txt_ep_title.get().strip()
                _ep_str  = f"S{_season:02d}E{_ep:02d}" if _mode in ("Serie", "Anime") else ""

                # Minimal-Meta aufbauen (klappt auch ohne TMDB)
                meta_to_embed = dict(self._tmdb_meta) if self._tmdb_meta else {}
                if not meta_to_embed.get("title"):
                    meta_to_embed["title"] = self._txt_name.get().strip()
                if not meta_to_embed.get("year"):
                    meta_to_embed["year"] = self._txt_year.get().strip()

                # Für Anime: AniList-Ergebnis als Basis
                if _mode == "Anime" and self._anilist_result and not self._tmdb_meta:
                    from ..core.anilist import best_title
                    meta_to_embed["title"] = best_title(self._anilist_result)
                    meta_to_embed["year"]  = self._anilist_result.get("year", "")
                    eps = self._anilist_result.get("episodes")
                    if eps:
                        meta_to_embed["overview"] = f"{eps} Episoden"

                # Details-Panel anwenden: vom Nutzer entfernte Felder werden
                # NICHT gespeichert (Auswahl ist persistent, MetaExclude).
                _excl = set(getattr(self, "_meta_exclude", set()) or set())
                if _excl:
                    from ..core.metadata import filter_meta
                    meta_to_embed = filter_meta(meta_to_embed, _excl)
                    if "episode_title" in _excl:
                        _ep_t, _ep_str = "", ""

                # Gesamtbitrate = Dateigröße × 8 ÷ ECHTE Laufzeit. Ist die Quell-
                # Laufzeit 0/unbekannt, holen wir die echte Dauer per ffprobe – so ist
                # die Gesamtbitrate nie 0 und zählt Video+Audio, nicht nur Audio.
                total_bps = 0
                try:
                    dur = getattr(self, "_last_rip_dur_secs", 0) or 0
                    if dur <= 0 and getattr(self, "_ffprobe", "") and mkv_path.exists():
                        dur = probe_duration(self._ffprobe, mkv_path) or 0
                    if dur > 0 and mkv_path.exists():
                        total_bps = int(mkv_path.stat().st_size * 8 / dur)
                except Exception:
                    total_bps = 0
                if "bitrate" in _excl:
                    total_bps = 0

                # Cover/Thumbnail als MKV-Attachment einbetten – damit JEDE Datei ein
                # Bild hat (ohne zusätzliche Datei im Ordner): TMDB-Poster wenn
                # vorhanden, sonst ein Standbild aus dem Video (ffmpeg, ~20 % Laufzeit).
                _poster_file = None
                try:
                    import tempfile
                    if "cover" in _excl:
                        raise RuntimeError("Cover vom Nutzer abgewählt")
                    _pp = (self._tmdb_meta or {}).get("poster_path")
                    if _pp:
                        with tempfile.NamedTemporaryFile(
                                suffix=".jpg", delete=False) as fh:
                            _pf = Path(fh.name)
                        if download_poster(_pp, _pf):
                            _poster_file = _pf
                        else:
                            _pf.unlink(missing_ok=True)
                    if (not _poster_file) and getattr(self, "_ffmpeg", "") and mkv_path.exists():
                        _at = 120
                        try:
                            _d = getattr(self, "_last_rip_dur_secs", 0) or 0
                            if _d <= 0 and getattr(self, "_ffprobe", ""):
                                _d = probe_duration(self._ffprobe, mkv_path) or 0
                            if _d > 0:
                                _at = max(30, int(_d * 0.2))
                        except Exception:
                            _at = 120
                        from ..core.thumbs import grab_file_thumb
                        with tempfile.NamedTemporaryFile(
                                suffix=".jpg", delete=False) as fh:
                            _pf = Path(fh.name)
                        if grab_file_thumb(self._ffmpeg, mkv_path, _pf, at_sec=_at, width=600):
                            _poster_file = _pf
                            self._log("[Bild] Kein TMDB-Poster – Standbild als Cover "
                                      "eingebettet.", "Gray")
                        else:
                            _pf.unlink(missing_ok=True)
                except Exception:
                    _poster_file = None

                # Einbetten und alle ausgewaehlten Header-Bereinigungen teilen
                # sich EINE Staging-Kopie. Das Original wird erst nach exaktem
                # Spurvergleich und ffmpeg-Paket-Vollscan atomar ersetzt.
                _del_title = ("title" in _excl and not _ep_t
                              and not meta_to_embed.get("title"))
                _own_tags = (any(meta_to_embed.get(k) for k in
                                 ("year", "genre", "overview", "director",
                                  "cast", "rating", "tagline", "studio",
                                  "country", "original_title", "runtime",
                                  "status", "tmdb_id"))
                             or bool(_ep_t) or total_bps > 0)
                _clear_globals = ("tool_info" in _excl and not _own_tags)
                _need_header_scrub = (
                    _del_title or _clear_globals or "encode_date" in _excl
                    or "track_names" in _excl or "stats_tags" in _excl)
                _header_edits = None
                if _need_header_scrub:
                    _header_edits = {
                        "delete_title": _del_title,
                        "delete_date": ("encode_date" in _excl),
                        "clear_track_names": ("track_names" in _excl),
                        "delete_stats": ("stats_tags" in _excl),
                        "clear_global_tags": _clear_globals,
                        "video_tracks": 1,
                        "audio_tracks": int(
                            getattr(self, "_expected_audio", 0) or 0),
                        "sub_tracks": int(
                            getattr(self, "_expected_sub", 0) or 0),
                    }

                _metadata_auto_post = (
                    str(self._cfg.get("AutoTranscode", "0")) == "1"
                    or str(self._cfg.get("AutoNormalize", "0")) == "1")
                _metadata_plan = {
                    "mkv_path": mkv_path,
                    "mkvpropedit": self._mkvpropedit,
                    "mkvmerge": getattr(self, "_mkvmerge", ""),
                    "ffmpeg": getattr(self, "_ffmpeg", ""),
                    "embed_meta": meta_to_embed,
                    "poster_path": _poster_file,
                    "episode_title": _ep_t,
                    "episode_str": _ep_str,
                    "total_bitrate": total_bps,
                    "header_edits": _header_edits,
                    "scrub_writing": ("tool_info" in _excl),
                    "add_statistics": (
                        bool(getattr(getattr(self, "_engine", None),
                                     "write_stats_tags", False))
                        and not _metadata_auto_post),
                }
                if _metadata_auto_post:
                    pending = getattr(self, "_pending_final_metadata", None)
                    if not isinstance(pending, dict):
                        pending = {}
                        self._pending_final_metadata = pending
                    pending[str(mkv_path)] = {
                        "plan": dict(_metadata_plan),
                        "write_xmp": ("windows_sidecar" not in _excl),
                    }

                self._log("Bette Metadaten sicher ein…", "Gray")
                _meta_ok, _meta_err, _metadata_info = yield _metadata_plan
                if _metadata_auto_post:
                    try:
                        self._pending_final_metadata[str(mkv_path)][
                            "initial_ok"] = bool(_meta_ok)
                    except Exception:
                        pass
                if _meta_ok and _metadata_info.get("statistics"):
                    RipperApp._mark_metadata_stats_complete(self, mkv_path)
                _had_cover = _poster_file is not None and _meta_ok
                try:
                    if (not _metadata_auto_post and _poster_file
                            and _poster_file.exists()):
                        _poster_file.unlink()
                except Exception:
                    pass

                # Transparenz: WELCHE Details wurden bei DIESER Datei wirklich
                # gespeichert? (Gilt fuer Filme UND Serien/Anime gleichermassen –
                # pro Episode nachvollziehbar im Protokoll.)
                try:
                    if not _meta_ok:
                        self._log("[Details] Metadaten konnten nicht gespeichert "
                                  f"werden: {(_meta_err or 'unbekannt')[:180]}",
                                  "OrangeRed")
                    else:
                        from ..core.metadata import META_FIELD_LABELS
                        parts = [lbl for k, lbl in META_FIELD_LABELS
                                 if meta_to_embed.get(k)]
                        if _ep_t:
                            parts.append("Episodentitel")
                        if _had_cover:
                            parts.append("Cover")
                        if total_bps > 0:
                            parts.append("Gesamtbitrate")
                        if parts:
                            self._log(f"Details gespeichert ({len(parts)} Felder): "
                                      + ", ".join(parts) + ".", "DarkGreen")
                        else:
                            self._log("Keine Details gespeichert (alle abgewählt).",
                                      "Gray")
                except Exception:
                    pass

                # Windows-Details: .xmp-Sidecar neben die MKV schreiben (gleiche,
                # bereits GEFILTERTE Felder wie oben). Der Windows Explorer hat
                # fuer MKV keinen eigenen Eigenschaften-Leser – ueber die
                # XMP-Datei (und die eingebetteten Matroska-Tags) sind die
                # Details in Windows/Adobe-Programmen und in Jellyfin sichtbar.
                if _meta_ok and "windows_sidecar" not in _excl:
                    try:
                        if create_xmp_sidecar(mkv_path, meta_to_embed,
                                              episode_title=_ep_t,
                                              episode_str=_ep_str):
                            self._log("Windows-Details geschrieben "
                                      f"({mkv_path.name}.xmp).", "Gray")
                    except Exception:
                        pass

                # Die technischen Herkunftsfelder wurden bereits innerhalb
                # derselben verifizierten Staging-Transaktion entfernt.
                try:
                    if _meta_ok and _metadata_info.get("header"):
                        self._log("Header-Felder entfernt (Details-Auswahl).",
                                  "Gray")
                    if "tool_info" in _excl:
                        n_p = (_metadata_info.get("writing_apps", 0)
                               if _meta_ok else 0)
                        if n_p:
                            self._log("„Erstellt mit“-Angabe aus dem Header "
                                      "entfernt (längenerhaltend, 1:1 bleibt).",
                                      "Gray")
                        elif _meta_ok:
                            self._log("[Details] „Erstellt mit“ nicht gefunden/"
                                      "entfernt – Datei unverändert gelassen.",
                                      "Gray")
                except Exception:
                    pass

            auto_post = (str(self._cfg.get("AutoTranscode", "0")) == "1"
                         or str(self._cfg.get("AutoNormalize", "0")) == "1")

            # Zuerst die aktuelle Datei lesen/pruefen. Schreibende Stats und
            # Netzwerk-Hooks laufen entweder seriell danach oder – bei Auto-
            # Transcode – erst auf dessen wirklich finaler Ausgabe.
            if auto_post:
                self._verify_rip(mkv_path)
                self._maybe_auto_postprod(mkv_path)
            else:
                final_path = Path(mkv_path)

                def _after_final_tracks():
                    self._verify_rip(
                        final_path,
                        after_stats=lambda p=final_path:
                        self._post_finish_extras(p))

                # Spuren/PGS zuerst abschliessen. Erst danach schreiben wir
                # Statistiken, laden Sidecars und lassen Jellyfin scannen.
                self._postprocess_tracks(
                    final_path, after_pgs=_after_final_tracks)

            # Toast-Benachrichtigung
            show_toast("Rip abgeschlossen", mkv_path.name)

            mode = self._mode.get()

            # Disc/virtuelle ISO auswerfen bei normalem (Nicht-Auto-)Rip.
            # Virtuelle ISOs (gemountete Images) werden IMMER ausgeworfen, damit keine
            # alten Mounts liegenbleiben; echte Discs nur bei aktivem AutoEject.
            # Im Auto-Modus übernimmt das die Auto-Logik unten (erst am Disc-Ende).
            if not self._auto_rip and self._disc_letter:
                if self._cfg.get("AutoEject") == "1" or self._disc_is_virtual:
                    what = ("Virtuelle ISO ausgeworfen" if self._disc_is_virtual
                            else "Disc ausgeworfen")
                    if self._eject_current():
                        self._log(f"{what} ({self._disc_letter}:).", "DarkCyan")

            # ── Auto-Modus: ohne Nachfrage zur nächsten Episode ──────────────
            if self._auto_rip:
                self._auto_done += 1   # diese Episode ist fertig
                if getattr(self, "_anchor_first_mkv", None) is None:
                    # erste fertige Folge dieser Disc = Anker fuer die
                    # Ein-Anker-Inhaltspruefung am Disc-Ende
                    self._anchor_first_mkv = mkv_path
                try:
                    self._disc_ripped_files.append(str(mkv_path))
                except Exception:
                    pass
                vals = self._cb_title.cget("values")
                cur  = self._cb_title.get()
                has_next = bool(vals) and cur in vals and (vals.index(cur) + 1) < len(vals)
                if has_next:
                    # Während der kurzen Pause: Rippen/Auto gesperrt, aber Stopp möglich
                    self._btn_rip.configure(state="disabled")
                    self._btn_auto.configure(state="disabled")
                    self._btn_stop.configure(state="normal")
                    self._next_episode()          # Episode +1 und nächsten Titel wählen
                    note = self._auto_progress_note()
                    self._log(
                        I18N.localized_text(
                            "[Auto] Nächste Episode…",
                            I18N.raw_text(" ") if note else "",
                            note),
                        "DarkCyan")
                    # Über einen Wrapper starten, der bei Stopp abbricht
                    self._auto_after_id = self.after(1200, self._auto_resume_episode)
                    return
                # Alle Episoden der Disc fertig -> ggf. Extras als Specials, dann nächste Disc
                _sk = getattr(self, "_auto_skipped", 0)
                _tally = f" ({_sk} bereits vorhanden, übersprungen)" if _sk else ""
                self._log(f"[Auto] Alle Episoden dieser Disc fertig{_tally}!", "DarkGreen")
                self._notify("Disc fertig", f"Alle Episoden gerippt: {mkv_path.parent.name}")
                # Bei unsicherer Reihenfolge optional per Inhalt (Gemini) gegenprüfen.
                try:
                    self._maybe_auto_tvidentify(mkv_path.parent)
                except Exception:
                    pass
                if (str(self._cfg.get("RipSpecials", "0")) == "1"
                        and [t for t in getattr(self, "_extras_order", []) if t in self._titles]):
                    self._specials_then_next = True
                    self._log("[Auto] Hänge die Extras als Specials (S00) an…", "DarkCyan")
                    self._rip_specials_start(auto=True)
                    return
                if self._disc_letter:
                    if self._eject_current():
                        self._log(f"Disc ausgeworfen ({self._disc_letter}:).", "DarkCyan")
                show_toast("Disc fertig", "Bitte nächste Disc einlegen")
                self._ask_next_disc()
                return

            # Abschluss-Dialog
            if str(self._cfg.get("NotifySound", "1")) in ("1", "true", "True"):
                self._alert_sound()    # kurzer Hinweiston: Rip fertig
            self._notify("Rip fertig", mkv_path.name)
            aud_labels = [s.label for i, s in enumerate(self._audio_streams)
                          if i < len(self._audio_checks) and self._audio_checks[i].get()]
            sub_labels = [s.label for i, s in enumerate(self._sub_streams)
                          if i < len(self._sub_checks) and self._sub_checks[i].get()]

            # Unbeaufsichtigt (#5): keinen Abschluss-Dialog zeigen.
            if str(self._cfg.get("UnattendedMode", "0")) == "1":
                show_toast("Rip fertig", mkv_path.name)
                return
            if mode in ("Serie", "Anime"):
                next_ep   = self._ep_value() + 1
                next_disc = self._int_var(self._disc_num, 1) + 1
                dlg = SerieDoneDialog(
                    self, mkv_path, next_ep, aud_labels, sub_labels,
                    on_next=self._next_episode,
                    on_done=lambda: None,
                    next_disc=next_disc,
                    on_next_disc=self._next_disc,
                )
            else:
                FilmDoneDialog(self, mkv_path, aud_labels, sub_labels)

        _initial = object()

        def _metadata_ui_busy(value):
            """Haelt die Rip-Bedienung bis zum Metadaten-Commit gesperrt."""
            try:
                self._ripping = bool(value)
            except Exception:
                pass
            state = "disabled" if value else "normal"
            for name in ("_btn_rip", "_btn_auto", "_btn_extras"):
                try:
                    getattr(self, name).configure(state=state)
                except Exception:
                    pass
            try:
                self._btn_stop.configure(state="disabled")
            except Exception:
                pass
            self._update_workflow_stepper()

        def _start_flow():
            flow = _do()

            def _advance(result=_initial):
                if result is not _initial:
                    _metadata_ui_busy(False)
                try:
                    plan = next(flow) if result is _initial else flow.send(result)
                except StopIteration:
                    return
                except Exception as e:
                    try:
                        self._log(f"[Details] Abschluss-Sequenz: {e}",
                                  "OrangeRed")
                    except Exception:
                        pass
                    _metadata_ui_busy(False)
                    return
                if not isinstance(plan, dict):
                    _advance((False, "Ungueltiger Metadaten-Plan", {}))
                    return
                _metadata_ui_busy(True)
                self._run_metadata_transaction_async(plan, _advance)

            _advance()

        self.after(0, _start_flow)

    def _next_episode(self):
        """Weiter mit nächster Episode."""
        self._ep.set(self._ep_value() + 1)
        # Nächsten Titel in der Liste wählen
        vals = self._cb_title.cget("values")
        cur  = self._cb_title.get()
        if vals and cur in vals:
            next_idx = vals.index(cur) + 1
            if next_idx < len(vals):
                self._cb_title.set(vals[next_idx])
                self._on_title_change(vals[next_idx])
        self._update_ep_title()
        self._update_preview()

    def _next_disc(self):
        """Nächste Disc einlegen – Disc-Nummer hochzählen, Episode berechnen."""
        new_disc = self._int_var(self._disc_num, 1) + 1
        self._disc_num.set(new_disc)
        ep_per_disc = int(self._cfg.get("EpPerDisc", "6"))
        new_ep = (new_disc - 1) * ep_per_disc + 1
        self._ep.set(new_ep)
        self._lbl_disc_status.configure(
            text=f"Bitte Disc {new_disc} einlegen…", text_color=C_ORANGE)
        self._log(
            f"Warte auf Disc {new_disc} – Episode startet bei {new_ep}", "DarkCyan")
        self._update_preview()

    def _int_var(self, var, default: int = 1) -> int:
        """IntVar ROBUST lesen: Während des Tippens ist das Eingabefeld kurz
        leer – tkinters IntVar-get() wirft dann TclError („expected
        floating-point number but got ''“). Liefert stattdessen den Default.
        Wirft nie."""
        try:
            return int(var.get())
        except Exception:
            return int(default)

    def _ep_value(self, default: int = 1) -> int:
        """Episodennummer robust lesen (leeres Feld → Default)."""
        return self._int_var(self._ep, default)

    def _update_ep_title(self):
        ep = self._ep_value()
        if ep in self._ep_titles:
            self._txt_ep_title.delete(0, "end")
            self._txt_ep_title.insert(0, self._ep_titles[ep])

    # ── Laufwerke ─────────────────────────────────────────────────────────────

    def _poll_drives(self):
        """Überwacht Disc-Einlage (alle 5 Sek). Löst nur bei NEUER Disc einen Scan aus."""
        if not self._disc_poll_active:
            return

        def _check():
            ok, raw = list_drives(self._makemkv)
            if ok:
                _, drives, _ = parse_scan_output(raw)
                self.after(0, lambda: self._update_drives(drives))

        threading.Thread(target=_check, daemon=True).start()
        self.after(5000, self._poll_drives)

    def _update_drives(self, drives):
        """Aktualisiert Laufwerk-Menü. Startet Auto-Scan NUR wenn neue Disc erscheint."""
        present = [d for d in drives if d.is_present]
        vals    = [f"disc:{d.index}" for d in present] or ["disc:0"]
        cur = self._drive_var.get()
        # Eine explizite ISO-/Ordnerquelle im Menü BEHALTEN – die automatische
        # Laufwerksabfrage darf sie nicht entfernen oder umstellen.
        if cur.startswith(("iso:", "folder:")):
            if cur not in vals:
                vals = vals + [cur]
            self._drive_menu.configure(values=vals)
            # Auswahl NICHT auf ein physisches Laufwerk zurücksetzen
        else:
            self._drive_menu.configure(values=vals)
            if vals and cur not in vals:
                self._drive_var.set(vals[0])

        # Disc-Zustand vergleichen (Laufwerk-Index als ID)
        current_state = {d.index for d in present}
        new_discs     = current_state - self._last_drive_state
        self._last_drive_state = current_state

        # Auto-Scan wenn NEUE Disc eingelegt wurde (AutoStart) – oder im
        # unbeaufsichtigten Modus, wenn auf die nächste Disc gewartet wird (#5).
        _await = getattr(self, "_unattended_await", False)
        if (self._cfg.get("AutoStart") == "1" or _await) and new_discs and not self._ripping:
            if not (self._scan_thread and self._scan_thread.is_alive()):
                self._unattended_await = False
                self.after(1000, self._start_scan)

    def _on_drive_change(self, val):
        self._start_scan()

    def _eject_current(self) -> bool:
        """Wirft die AKTUELLE Quelle aus: physische Disc per Auswurf-Befehl,
        gemountete ISO (virtuelles Laufwerk) per Abbild-Aushängen – der
        normale Auswurf-Befehl greift bei virtuellen Laufwerken nämlich nicht.
        Synchron (kann kurz blockieren); für die Auto-/Abschluss-Pfade.
        Wirft nie."""
        try:
            letter = (self._disc_letter or "").rstrip(":").strip()
            if not letter:
                return False
            if getattr(self, "_disc_is_virtual", False):
                from ..core.isomount import dismount_letter
                return dismount_letter(letter)
            return eject_disc(letter)
        except Exception:
            return False

    def _clear_disc_ui(self):
        """Nach dem MANUELLEN Auswerfen: alle Daten der Disc aus der
        Oberflaeche raeumen (Titelliste, Cover, Metadaten, Disc-Name,
        Kennzahlen) – die Disc ist weg, also bleibt auch nichts Altes
        stehen. Wirft nie."""
        try:
            self._reset_scan_state()      # Titel/Cover/Metadaten/Felder leeren
            self._disc_name = ""          # Laufwerkskarte zeigt „Keine Disc"
            try:
                self._lbl_disc_status.configure(text="Warte auf Disc...",
                                                text_color=pick(C_GRAY))
            except Exception:
                pass
            try:
                self._update_preview()
            except Exception:
                pass
        except Exception:
            pass

    def _eject(self):
        drive_val = self._drive_var.get()
        if (self._ripping
                or (self._scan_thread and self._scan_thread.is_alive())
                or getattr(self, "_iso_mount_running", False)):
            self._log("Auswerfen nicht möglich – es läuft gerade ein Rip/Scan. "
                      "Erst stoppen (⏹).", "DarkOrange")
            return
        if drive_val.startswith("folder:"):
            # Ein lokaler Backup-Ordner wird nur aus Ultra geschlossen. Auf dem
            # Datenträger wird nichts ausgehängt, verschoben oder gelöscht.
            try:
                vals = [v for v in self._drive_menu.cget("values")
                        if v != drive_val]
                if not vals:
                    vals = ["disc:0"]
                self._drive_menu.configure(values=vals)
                self._drive_var.set(next(
                    (v for v in vals if v.startswith("disc:")), vals[0]))
            except Exception:
                pass
            self._clear_disc_ui()
            self._log("[BDMV] Ordnerquelle geschlossen – Ansicht geleert; "
                      "Dateien blieben unverändert.", "Gray")
            return
        if drive_val.startswith("iso:"):
            # ISO „auswerfen“ = Bereitstellung aushaengen (egal, WER gemountet
            # hat – der Auswurf-Knopf ist eine ausdrueckliche Nutzeraktion) und
            # die ISO aus der Laufwerksliste nehmen. ASYNC, damit ein haengender
            # PowerShell-Aufruf die Oberflaeche nicht einfriert.
            iso_p = drive_val[4:]
            self._log("[ISO] Werfe ISO aus (Bereitstellung aushängen)…", "Gray")

            def _dm():
                ok = True
                was_mounted = False
                try:
                    from ..core.isomount import get_mounted_letter, dismount
                    was_mounted = bool(get_mounted_letter(iso_p))
                    if was_mounted:
                        dismount(iso_p)
                        # Erfolg WIRKLICH pruefen – PowerShell meldet auch bei
                        # „haengt noch in Benutzung“ gern Erfolg.
                        ok = not get_mounted_letter(iso_p)
                except Exception:
                    ok = False

                def _done():
                    if not ok:
                        self._log("[ISO] Aushängen fehlgeschlagen – die ISO wird "
                                  "noch benutzt (Explorer-Fenster offen? VLC?).",
                                  "Orange")
                        return
                    if getattr(self, "_iso_mounted_by_us", "") == iso_p:
                        self._iso_mounted_by_us = ""
                    self._disc_letter = ""
                    self._disc_is_virtual = False
                    # ISO aus der Laufwerksliste entfernen und zurueck auf ein
                    # physisches Laufwerk schalten
                    try:
                        vals = [v for v in self._drive_menu.cget("values")
                                if v != drive_val]
                        if not vals:
                            vals = ["disc:0"]
                        self._drive_menu.configure(values=vals)
                        first = next((v for v in vals if v.startswith("disc:")),
                                     vals[0])
                        self._drive_var.set(first)
                    except Exception:
                        pass
                    self._clear_disc_ui()   # Titel/Cover/Daten der ISO raeumen
                    self._log("[ISO] Ausgeworfen"
                              + ("" if was_mounted else " (war nicht gemountet)")
                              + " – aus der Laufwerksliste entfernt, Ansicht "
                              + "geleert.", "Gray")
                self.after(0, _done)

            threading.Thread(target=_dm, daemon=True).start()
            return
        if drive_val.startswith("disc:"):
            idx = int(drive_val.split(":")[1])

            def _ej():
                # Laufwerksliste + Auswurf laufen im HINTERGRUND (makemkvcon
                # und PowerShell koennen Sekunden brauchen – kein UI-Freeze).
                letter, virtual = "", False
                try:
                    ok, raw = list_drives(self._makemkv)
                    if ok:
                        _, drives, _ = parse_scan_output(raw)
                        for d in drives:
                            if d.index == idx and d.drive_letter:
                                letter  = d.drive_letter
                                virtual = bool(getattr(d, "is_virtual", False))
                                break
                except Exception:
                    pass
                ejected = False
                if letter:
                    if virtual:
                        # Gemountete ISO: Abbild AUSHAENGEN – der normale
                        # Auswurf-Befehl greift bei virtuellen Laufwerken nicht.
                        try:
                            from ..core.isomount import dismount_letter
                            ejected = dismount_letter(letter)
                        except Exception:
                            ejected = False
                    else:
                        ejected = eject_disc(letter)

                def _done():
                    if not letter:
                        self._log("Laufwerksbuchstabe nicht ermittelt.", "Gray")
                        return
                    if ejected:
                        if (self._disc_letter or "").upper() == letter.upper():
                            self._disc_letter = ""
                            self._disc_is_virtual = False
                        self._clear_disc_ui()   # Titel/Cover/Daten raeumen
                        self._log(("Virtuelle ISO ausgehängt" if virtual
                                   else "Disc ausgeworfen")
                                  + f" ({letter}:) – Ansicht geleert.", "Gray")
                    else:
                        self._log(f"Auswerfen fehlgeschlagen ({letter}:) – "
                                  f"Laufwerk in Benutzung? (Rip/Scan läuft, "
                                  f"Explorer-Fenster offen?)", "Orange")
                self.after(0, _done)

            threading.Thread(target=_ej, daemon=True).start()
            return
        self._log("Laufwerksbuchstabe nicht ermittelt.", "Gray")

    # ── Weitere Aktionen ──────────────────────────────────────────────────────

    def _open_iso(self):
        path = filedialog.askopenfilename(
            title="ISO-Datei öffnen",
            filetypes=[("ISO-Dateien", "*.iso"), ("Alle Dateien", "*.*")]
        )
        if path:
            self._drive_var.set(f"iso:{path}")
            drive_vals = list(self._drive_menu.cget("values")) + [f"iso:{path}"]
            self._drive_menu.configure(values=drive_vals)
            self._start_scan()

    def _open_bdmv_folder(self):
        """Wählt einen lokalen, bereits entschlüsselten Blu-ray-Ordner. Wirft nie."""
        try:
            path = filedialog.askdirectory(
                title="Blu-ray-Ordner wählen (Disc-Root oder BDMV)")
            if not path:
                return False
            root = normalize_bdmv_root(path)
            if not root:
                messagebox.showerror(
                    "Blu-ray-Ordner",
                    "Der Ordner ist keine eindeutige lokale Blu-ray-Struktur.\n\n"
                    "Wähle den Disc-Ordner mit BDMV\\index.bdmv oder direkt "
                    "den BDMV-Ordner.")
                return False
            token = f"folder:{root}"
            values = list(self._drive_menu.cget("values"))
            if token not in values:
                values.append(token)
            self._drive_menu.configure(values=values)
            self._drive_var.set(token)
            return bool(self._start_scan())
        except Exception:
            messagebox.showerror(
                "Blu-ray-Ordner", "Der Ordner konnte nicht sicher geöffnet werden.")
            return False

    def _browse_out(self):
        path = filedialog.askdirectory(title="Ausgabe-Ordner wählen")
        if path:
            self._txt_out.delete(0, "end")
            self._txt_out.insert(0, path)
            self._cfg["OutputFolder"] = path
            save_config(self._cfg)
            self._update_preview()

    def _show_settings(self):
        """Einstellungen als View im Ultra-Design öffnen."""
        self._show_view("settings")

    def _show_history(self):
        """Verlauf als View im Ultra-Design öffnen."""
        self._show_view("history")

    def _show_seen_discs(self):
        """Zeigt die schon bearbeiteten Discs (neben dem Programm gespeichert,
        seen_discs.json): Titel, Typ, wann zuletzt, und ob von dir bestätigt.
        Wirft nie."""
        try:
            from ..core.config import load_seen_discs, SEEN_FILE
            data = load_seen_discs()
            win = tk.Toplevel(self)
            win.title("Schon bearbeitete Discs")
            win.geometry("640x460")
            try:
                win.configure(bg=self._theme_bg())
            except Exception:
                pass
            head = ("Diese Blu-rays/DVDs hast du schon bearbeitet "
                    f"({len(data)} Stück).\n"
                    "✓ = von dir selbst bestätigt (VLC/manuell) → keine "
                    "automatische Gemini-Prüfung mehr.\n")
            ctk.CTkLabel(win, text=head, justify="left",
                         font=ultra.body()).pack(anchor="w", padx=12, pady=(10, 4))
            box = tk.Text(win, wrap="none", height=20,
                          font=("Consolas", 10), relief="flat")
            box.pack(fill="both", expand=True, padx=12, pady=(0, 8))
            if not data:
                box.insert("end", "Noch keine Disc erfasst.\n")
            else:
                def _key(kv):
                    return kv[1].get("last_seen", "") or ""
                for sig, e in sorted(data.items(), key=_key, reverse=True):
                    mark = "✓" if e.get("human_confirmed") else " "
                    title = e.get("title") or e.get("disc_name") or "?"
                    typ = e.get("type", "")
                    when = e.get("last_seen", "")
                    box.insert(
                        "end",
                        I18N.localized_text(
                            I18N.raw_text(f"[{mark}] {title}"),
                            I18N.localized_text(
                                I18N.raw_text("  ("),
                                I18N.reviewed_text_or_raw(typ),
                                I18N.raw_text(")"))
                            if typ else "",
                            "  – zuletzt " if when else "",
                            I18N.raw_text(when),
                            I18N.raw_text("\n")))
            box.configure(state="disabled")
            ctk.CTkLabel(win, text=f"Datei: {SEEN_FILE}", justify="left",
                         font=ultra.mono(), text_color=C_MUTED
                         ).pack(anchor="w", padx=12, pady=(0, 8))
        except Exception:
            try:
                messagebox.showinfo("Schon bearbeitete Discs",
                                    "Konnte die Liste nicht anzeigen.")
            except Exception:
                pass

    def _discdb_build_artifacts(self, release_title, upc="", asin="", region="B"):
        """Baut alle TheDiscDb-Dateien (metadata/release/disc + cover/tmdb) aus dem
        aktuellen Scan + den Formularwerten. -> (art_dict, None) oder (None, fehler).
        Wirft nie unkontrolliert."""
        try:
            from ..core.discdb import (build_contribution, build_series_metadata,
                                       build_release, build_summary, _slugify,
                                       _slug)
            import json
            name = self._txt_name.get().strip()
            year = self._txt_year.get().strip()
            if not name:
                return None, "Kein Serienname – bitte oben eintragen."
            try:
                season = int(self._staffel.get() or "1")
            except Exception:
                season = 1
            start_ep = self._ep_value(1)
            episodes = []
            for tid in self._title_order:
                t = self._titles.get(tid)
                if t is None or not getattr(t, "has_mpls", False):
                    continue
                mpls = int(getattr(t, "mpls_nr", -1))
                if not 0 <= mpls <= 99_999:
                    continue
                episodes.append({
                    "season": season, "episode": start_ep + len(episodes),
                    "mpls": mpls, "dur": int(getattr(t, "duration_secs", 0) or 0),
                    "chapters": int(getattr(t, "chapters", 0) or 0),
                    "segment_map": str(getattr(t, "seg_map", "") or "").strip(),
                    "size_bytes": int(getattr(t, "size_bytes", 0) or 0),
                    "tracks": self._discdb_tracks_for_title(t),
                    "comment": str(getattr(t, "out_name", "") or ""),
                })
            if len(episodes) < 2:
                return None, "Zu wenige Episoden-Titel (mind. 2)."
            tmdb = str(getattr(self, "_dvd_order_series_id", "") or "")
            imdb = str(getattr(self, "_imdb_id", "") or "")
            plot = str(getattr(self, "_series_plot", "") or "")
            disc_no = self._int_var(self._disc_num, 1)
            disc_label = getattr(self, "_disc_name", "") or f"Disc {disc_no}"
            ep_titles = dict(getattr(self, "_ep_titles", {}) or {})
            slug = _slugify(name, year)
            cover_bytes, tmdb_json, tinfo = self._discdb_fetch_media(tmdb)
            image_url = f"Series/{slug}/cover.jpg" if cover_bytes else ""
            rel_title = (release_title or "").strip() or f"Season {season} Blu-ray"
            rel_slug = _slug(rel_title)
            meta = build_series_metadata(
                name, year, tmdb, imdb, plot=plot,
                release_date=tinfo.get("release_date", ""),
                image_url=image_url, runtime_minutes=tinfo.get("runtime", 0))
            rel = build_release(name, year, rel_title, region=(region or "").strip(),
                                upc=(upc or "").strip(), asin=(asin or "").strip())
            # ContentHash direkt aus der eingelegten Disc berechnen (exakt wie
            # Import Buddy, verifiziert) -> vollständiger Eintrag ohne Fremdtool.
            chash = ""
            try:
                from ..core import disc_hash as _dh
                drv = getattr(self, "_disc_letter", "") or ""
                if drv:
                    chash = _dh.content_hash_from_disc(drv + ":\\") or ""
            except Exception:
                chash = ""
            disc = build_contribution(disc_label, episodes, ep_titles,
                                      disc_index=disc_no,
                                      disc_name=f"Season {season}, Disc {disc_no}",
                                      content_hash=chash)
            # discNN-summary.txt im vollen Format (Betreuer-Pflichtfelder)
            sum_items = [{
                "name": ep_titles.get(e["episode"], "") or "Episode %d" % e["episode"],
                "mpls": e["mpls"], "duration_secs": e["dur"],
                "chapters": e["chapters"], "size_bytes": e["size_bytes"],
                "segment_map": e["segment_map"], "season": e["season"],
                "episode": e["episode"],
                "file_name": "%s.S%02d.E%02d.mkv" % (name, e["season"], e["episode"]),
            } for e in episodes]
            summary_txt = build_summary(sum_items)
            folder = f"{name} ({year})".strip() if year else name
            gh = [
                {"path": f"data/series/{folder}/metadata.json",
                 "content": json.dumps(meta, ensure_ascii=False, indent=2),
                 "overwrite": False},
                {"path": f"data/series/{folder}/{rel_slug}/release.json",
                 "content": json.dumps(rel, ensure_ascii=False, indent=2),
                 "overwrite": False},
                {"path": f"data/series/{folder}/{rel_slug}/disc{disc_no:02d}.json",
                 "content": json.dumps(disc, ensure_ascii=False, indent=2),
                 "overwrite": True},
                {"path": f"data/series/{folder}/{rel_slug}/disc{disc_no:02d}-summary.txt",
                 "content": summary_txt, "overwrite": True},
            ]
            if cover_bytes:
                gh.append({"path": f"data/series/{folder}/cover.jpg",
                           "content": cover_bytes, "overwrite": False})
            if tmdb_json:
                gh.append({"path": f"data/series/{folder}/tmdb.json",
                           "content": tmdb_json, "overwrite": False})
            return ({"meta": meta, "rel": rel, "disc": disc, "cover": cover_bytes,
                     "tmdb_json": tmdb_json, "summary": summary_txt,
                     "folder": folder, "rel_slug": rel_slug,
                     "disc_no": disc_no, "gh": gh, "n_eps": len(episodes),
                     "name": name, "year": year,
                     "base_name": f"thediscdb_beitrag_{slug}"}, None)
        except Exception as e:
            return None, f"{type(e).__name__}: {e}"

    def _discdb_contribute_dialog(self):
        """Einfacher, deutscher Beitrags-Dialog: zeigt Serie + verifizierte
        Reihenfolge, fragt nur die paar Zusatzfelder (Release-Name, UPC, ASIN,
        Region) und hat EINEN Knopf zum Hochladen in den Fork. Wirft nie."""
        try:
            if self._mode.get() not in ("Serie", "Anime"):
                messagebox.showinfo("TheDiscDb", "Nur für Serien/Anime sinnvoll.")
                return
            if not self._title_order:
                messagebox.showinfo("TheDiscDb", "Bitte zuerst eine Disc scannen.")
                return
            name = self._txt_name.get().strip() or "(kein Name)"
            try:
                season = int(self._staffel.get() or "1")
            except Exception:
                season = 1
            disc_no = self._int_var(self._disc_num, 1)
            locked = getattr(self, "_order_locked", False) or \
                getattr(self, "_disc_human_confirmed", False)

            win = tk.Toplevel(self)
            win.title("Bei TheDiscDb eintragen & hochladen")
            win.geometry("640x640")
            try:
                win.configure(bg=self._theme_bg())
            except Exception:
                pass

            ctk.CTkLabel(win, text=f"Beitrag: {name} – Staffel {season}, Disc {disc_no}",
                         font=ultra.subtitle()).pack(
                anchor="w", padx=16, pady=(14, 2))
            status = ("✓ Reihenfolge bestätigt" if locked
                      else "⚠ Reihenfolge noch NICHT bestätigt – erst per VLC/"
                           "Vorschau prüfen!")
            ctk.CTkLabel(win, text=status,
                         text_color=(ultra_theme.C_SUCCESS_INK
                                     if locked else C_ORANGE),
                         font=ultra.body()).pack(anchor="w", padx=16)

            ctk.CTkLabel(win, text="Zuordnung, die hochgeladen wird:",
                         font=ultra.body("bold")).pack(
                anchor="w", padx=16, pady=(10, 2))
            box = tk.Text(win, height=8, wrap="none", font=("Consolas", 10),
                          relief="flat")
            box.pack(fill="x", padx=16)
            i = 0
            for tid in self._title_order:
                t = self._titles.get(tid)
                if t is None or not getattr(t, "has_mpls", False):
                    continue
                i += 1
                box.insert("end", "  %05d.mpls   →   S%02dE%02d\n"
                           % (int(getattr(t, "mpls_nr", 0)), season,
                              self._ep_value(1) + i - 1))
            box.configure(state="disabled")

            form = ctk.CTkFrame(win, fg_color="transparent")
            form.pack(fill="x", padx=16, pady=(12, 4))

            def _row(r, label, default="", hint=""):
                ctk.CTkLabel(form, text=label, anchor="w", width=150,
                             font=ultra.caption_font()).grid(
                    row=r, column=0, sticky="w", pady=4)
                e = ultra.text_field(form, width=280)
                if default:
                    e.insert(0, default)
                e.grid(row=r, column=1, sticky="w", pady=4)
                if hint:
                    ctk.CTkLabel(form, text=hint, text_color=C_MUTED,
                                 font=ultra.caption_font()).grid(
                        row=r + 1, column=1, sticky="w")
                return e

            e_rel = _row(0, "Release-Bezeichnung:", f"Season {season} Blu-ray",
                         "wird zum Ordner „season-%s-blu-ray“" % season)
            e_upc = _row(2, "UPC / EAN-Nummer:", "",
                         "Ziffern unter dem Barcode auf der Hülle (optional)")
            e_asin = _row(4, "ASIN (Amazon):", "",
                          "aus der amazon.de-Adresse: /dp/XXXXXXXXXX (optional)")
            ctk.CTkLabel(form, text="Region:", anchor="w", width=150,
                         font=ultra.caption_font()).grid(
                             row=6, column=0, sticky="w", pady=4)
            region_var = tk.StringVar(value="B")
            ctk.CTkOptionMenu(form, values=["B", "A", "C", "Free"],
                              variable=region_var, width=100).grid(
                row=6, column=1, sticky="w", pady=4)

            ctk.CTkLabel(win, text="Erzeugt: metadata.json · release.json · "
                         "disc%02d.json (mit ContentHash) · disc%02d-summary.txt "
                         "· cover.jpg · tmdb.json\n"
                         "Vollständiger Eintrag – kein Zusatztool nötig. "
                         "(GlobalDiscId vergibt der TheDiscDb-Server.)"
                         % (disc_no, disc_no),
                         justify="left", text_color=C_MUTED,
                         font=ultra.caption_font()).pack(
                             anchor="w", padx=16, pady=(8, 4))

            bar = ctk.CTkFrame(win, fg_color="transparent")
            bar.pack(fill="x", padx=16, pady=12)

            def _vals():
                return (e_rel.get(), e_upc.get(), e_asin.get(), region_var.get())

            def _do_upload():
                rel, upc, asin, region = _vals()
                art, err = self._discdb_build_artifacts(rel, upc, asin, region)
                if err:
                    messagebox.showwarning("TheDiscDb", err)
                    return
                win.destroy()
                self._discdb_direct_upload(art["gh"], art["name"], art["year"],
                                           art["n_eps"], skip_first_ask=True)

            def _do_local():
                rel, upc, asin, region = _vals()
                art, err = self._discdb_build_artifacts(rel, upc, asin, region)
                if err:
                    messagebox.showwarning("TheDiscDb", err)
                    return
                import json
                out = self._txt_out.get().strip() or str(Path.home())
                base = Path(out) / art["base_name"]
                d = base / art["folder"] / art["rel_slug"]
                d.mkdir(parents=True, exist_ok=True)
                writes_ok = all((
                    _atomic_artifact_text(
                        base / art["folder"] / "metadata.json",
                        json.dumps(art["meta"], ensure_ascii=False, indent=2)),
                    _atomic_artifact_text(
                        d / "release.json",
                        json.dumps(art["rel"], ensure_ascii=False, indent=2)),
                    _atomic_artifact_text(
                        d / f"disc{art['disc_no']:02d}.json",
                        json.dumps(art["disc"], ensure_ascii=False, indent=2)),
                ))
                if not writes_ok:
                    messagebox.showerror(
                        "TheDiscDb", "JSON-Dateien konnten nicht sicher gespeichert werden.")
                    return
                (d / f"disc{art['disc_no']:02d}-summary.txt").write_text(
                    art.get("summary", ""), encoding="utf-8")
                if art["cover"]:
                    (base / art["folder"] / "cover.jpg").write_bytes(art["cover"])
                if art["tmdb_json"]:
                    if not _atomic_artifact_text(
                            base / art["folder"] / "tmdb.json",
                            art["tmdb_json"]):
                        messagebox.showerror(
                            "TheDiscDb", "tmdb.json konnte nicht sicher gespeichert werden.")
                        return
                win.destroy()
                self._log(f"[TheDiscDb] Lokal gespeichert → {base}", "DarkGreen")
                if messagebox.askyesno("Gespeichert",
                                       f"Beitrag lokal gespeichert:\n{base}\n\n"
                                       "Ordner öffnen?"):
                    try:
                        import subprocess
                        subprocess.Popen(["explorer", str(base)])
                    except Exception:
                        pass

            ultra.primary_button(
                bar, "☁  Zum Fork hochladen", _do_upload, width=200
            ).pack(side="left")
            ultra.ghost_button(
                bar, "📁  Nur lokal speichern", _do_local, width=180
            ).pack(side="left", padx=8)
            ultra.ghost_button(
                bar, "Abbrechen", win.destroy, width=110
            ).pack(side="right")
            win.bind("<Escape>", lambda _event: win.destroy())
        except Exception as e:
            self._log(f"[TheDiscDb] Dialog-Fehler: {e}", "OrangeRed")

    def _discdb_tracks_for_title(self, t):
        """Baut TheDiscDb-Tracks (Video/Audio/Untertitel) aus den Stream-Infos
        eines Titels – echte Daten aus dem MakeMKV-Scan. Wirft nie."""
        try:
            from ..core.discdb import build_tracks
            from ..core.parser import _ch_label
            streams = []
            for s in sorted(getattr(t, "streams", {}).values(),
                            key=lambda x: getattr(x, "sid", 0)):
                tc = getattr(s, "type_code", 0)
                tn = (getattr(s, "type_name", "") or "").lower()
                if tc == 6201 or "video" in tn:
                    kind = "Video"
                elif tc == 6202 or "audio" in tn:
                    kind = "Audio"
                elif tc == 6203 or "subtitle" in tn or "untertitel" in tn:
                    kind = "Subtitles"
                else:
                    continue
                d = {"index": getattr(s, "sid", 0), "kind": kind,
                     "name": (getattr(s, "codec_l", "") or getattr(s, "codec", "")
                              or getattr(s, "codec_id", "")),
                     "lang_code": getattr(s, "lang", ""),
                     "language": getattr(s, "lang_name", "")}
                if kind == "Video":
                    d["resolution"] = getattr(s, "resolution", "")
                    d["aspect"] = getattr(s, "aspect", "")
                elif kind == "Audio":
                    ch = getattr(s, "channels", "")
                    d["audio_type"] = _ch_label(ch) if ch else ""
                streams.append(d)
            return build_tracks(streams)
        except Exception:
            return []

    def _discdb_fetch_media(self, tmdb_id):
        """Holt Cover (Poster als JPEG-Bytes) und die rohe tmdb.json der Serie,
        plus (runtime, release_date) für die Metadaten. Wirft nie.
        -> (cover_bytes|None, tmdb_json_str|None, info_dict)."""
        cover, tj, info = None, None, {"runtime": 0, "release_date": ""}
        try:
            import urllib.request
            import json as _json
            key = (self._cfg.get("TmdbApiKey", "") or "").strip()
            poster = (getattr(self, "_tmdb_meta", {}) or {}).get("poster_path", "")
            if key and str(tmdb_id or "").strip():
                url = ("https://api.themoviedb.org/3/tv/%s?api_key=%s"
                       % (tmdb_id, key))
                with urllib.request.urlopen(url, timeout=20) as r:
                    data = _json.loads(r.read().decode("utf-8", "replace"))
                tj = _json.dumps(data, ensure_ascii=False, indent=2)
                if not poster:
                    poster = data.get("poster_path", "") or ""
                rt = data.get("episode_run_time") or []
                if rt:
                    info["runtime"] = int(rt[0])
                fa = data.get("first_air_date") or ""
                if fa:
                    info["release_date"] = "%sT00:00:00Z" % fa
            if poster:
                purl = "https://image.tmdb.org/t/p/original" + poster
                req = urllib.request.Request(
                    purl, headers={"User-Agent": "Ultra/2.0"})
                with urllib.request.urlopen(req, timeout=25) as r:
                    cover = r.read()
        except Exception:
            pass
        return cover, tj, info

    def _export_discdb_contribution(self):
        """Exportiert die aktuell (bestätigte) Reihenfolge als TheDiscDb-
        tauglichen JSON-Beitrag – so wird aus dem Konsumenten ein Beitragender
        und die Community-Datenbank wächst. Wirft nie."""
        try:
            if self._mode.get() not in ("Serie", "Anime"):
                messagebox.showinfo("TheDiscDb-Beitrag",
                                    "Nur für Serien/Anime sinnvoll.")
                return
            if not self._title_order:
                messagebox.showinfo("TheDiscDb-Beitrag",
                                    "Keine Titel – bitte erst scannen.")
                return
            try:
                season = int(self._staffel.get() or "1")
            except Exception:
                season = 1
            start_ep = self._ep_value(1)
            episodes = []
            for tid in self._title_order:
                t = self._titles.get(tid)
                if t is None or not getattr(t, "has_mpls", False):
                    continue
                mpls = int(getattr(t, "mpls_nr", -1))
                dur  = int(getattr(t, "duration_secs", 0) or 0)
                if 0 <= mpls <= 99_999:
                    # reiche Felder (SegmentMap, Groesse) mitgeben – naeher am
                    # echten TheDiscDb-Schema; Fingerabdruecke werden bewusst
                    # NICHT erfunden (nur deren Scan-Tool kann sie berechnen).
                    episodes.append({
                        "season": season, "episode": start_ep + len(episodes),
                        "mpls": mpls, "dur": dur,
                        "segment_map": str(getattr(t, "seg_map", "") or "").strip(),
                        "size_bytes": int(getattr(t, "size_bytes", 0) or 0),
                        "tracks": self._discdb_tracks_for_title(t),
                        "comment": str(getattr(t, "out_name", "") or ""),
                    })
            if len(episodes) < 2:
                messagebox.showinfo("TheDiscDb-Beitrag",
                                    "Zu wenige Episoden-Titel für einen Beitrag.")
                return
            if not getattr(self, "_order_locked", False):
                if not messagebox.askyesno(
                        "Reihenfolge noch nicht bestätigt",
                        "Die aktuelle Reihenfolge ist noch NICHT als sicher "
                        "bestätigt (kein Konsens/Inhalts-Check/Mitschnitt).\n\n"
                        "Ein Beitrag sollte korrekt sein. Trotzdem exportieren?"):
                    return
            from ..core.discdb import (build_contribution, build_series_metadata,
                                       build_release, _slugify, _slug)
            name = self._txt_name.get().strip()
            year = self._txt_year.get().strip()
            tmdb = str(getattr(self, "_dvd_order_series_id", "") or "")
            imdb = str(getattr(self, "_imdb_id", "") or "")
            plot = str(getattr(self, "_series_plot", "") or "")
            disc_no = self._int_var(self._disc_num, 1)
            disc_label = getattr(self, "_disc_name", "") or f"Disc {disc_no}"
            ep_titles = dict(getattr(self, "_ep_titles", {}) or {})
            # Release = physische Box; Disc = eine Scheibe darin. Namen an der
            # TheDiscDb-Konvention ("Season 3, Disc 1" / "season-3-blu-ray").
            release_title = f"Season {season} Blu-ray"
            disc_human = f"Season {season}, Disc {disc_no}"
            slug = _slugify(name, year)
            # Cover-Bild + rohe tmdb.json besorgen (wie echte Einträge sie führen)
            cover_bytes, tmdb_json, tinfo = self._discdb_fetch_media(tmdb)
            image_url = f"Series/{slug}/cover.jpg" if cover_bytes else ""
            meta = build_series_metadata(
                name, year, tmdb, imdb, plot=plot,
                release_date=tinfo.get("release_date", ""),
                image_url=image_url,
                runtime_minutes=tinfo.get("runtime", 0))
            rel  = build_release(name, year, release_title, region="B")
            disc = build_contribution(disc_label, episodes, ep_titles,
                                      disc_index=disc_no, disc_name=disc_human)
            if not meta or not disc:
                messagebox.showwarning("TheDiscDb-Beitrag",
                                       "Konnte keinen Datensatz erzeugen "
                                       "(Serienname/Jahr fehlt?).")
                return
            # ECHTE TheDiscDb-Ordnerstruktur nachbauen, damit die Einreichung
            # 1:1 passt: <Serie (Jahr)>/metadata.json
            #            <Serie (Jahr)>/<release>/release.json + discNN.json
            import json
            out = self._txt_out.get().strip() or str(Path.home())
            folder_series = f"{name} ({year})".strip() if year else name
            release = _slug(release_title) or "blu-ray"
            base = Path(out) / f"thediscdb_beitrag_{_slugify(name, year)}"
            (base / folder_series / release).mkdir(parents=True, exist_ok=True)
            if not _atomic_artifact_text(
                    base / folder_series / "metadata.json",
                    json.dumps(meta, ensure_ascii=False, indent=2)):
                messagebox.showerror(
                    "TheDiscDb-Beitrag", "metadata.json konnte nicht sicher gespeichert werden.")
                return
            if cover_bytes:
                (base / folder_series / "cover.jpg").write_bytes(cover_bytes)
            if tmdb_json:
                if not _atomic_artifact_text(
                        base / folder_series / "tmdb.json", tmdb_json):
                    messagebox.showerror(
                        "TheDiscDb-Beitrag", "tmdb.json konnte nicht sicher gespeichert werden.")
                    return
            if rel:
                if not _atomic_artifact_text(
                        base / folder_series / release / "release.json",
                        json.dumps(rel, ensure_ascii=False, indent=2)):
                    messagebox.showerror(
                        "TheDiscDb-Beitrag", "release.json konnte nicht sicher gespeichert werden.")
                    return
            if not _atomic_artifact_text(
                    base / folder_series / release / f"disc{disc_no:02d}.json",
                    json.dumps(disc, ensure_ascii=False, indent=2)):
                messagebox.showerror(
                    "TheDiscDb-Beitrag", "Disc-JSON konnte nicht sicher gespeichert werden.")
                return
            (base / "ANLEITUNG.txt").write_text(
                "So reichst du diesen Beitrag bei TheDiscDb ein\n"
                "===============================================\n\n"
                "Voraussetzung: ein (kostenloses) GitHub-Konto.\n\n"
                "1. Gehe zu  https://github.com/TheDiscDb/data\n"
                "2. Klicke oben rechts auf 'Fork' (erstellt deine eigene Kopie).\n"
                "3. In deinem Fork: navigiere in den Ordner  data/series/\n"
                "4. Lade die Dateien aus diesem Ordner an die passende Stelle:\n"
                f"     data/series/{folder_series}/metadata.json\n"
                f"     data/series/{folder_series}/{release}/release.json\n"
                f"     data/series/{folder_series}/{release}/disc{disc_no:02d}.json\n"
                "   (Existiert die Serie schon, NUR die disc"
                f"{disc_no:02d}.json in den\n"
                "    passenden Release-Ordner legen.)\n"
                "5. Committe die Änderung und klicke 'Contribute' -> "
                "'Open pull request'.\n"
                "6. Kurz beschreiben (welche Disc) und absenden. Die Betreiber "
                "prüfen\n   und übernehmen es dann.\n\n"
                "Fertig – danach findet jeder mit dieser Disc die Reihenfolge "
                "automatisch.\n"
                "Es werden nur die Zuordnungen geteilt, keine Videos, keine "
                "persönlichen Daten.\n", encoding="utf-8")
            self._log(f"[TheDiscDb] Beitrag exportiert ({len(episodes)} Folgen) "
                      f"→ {base.name}", "DarkGreen")
            # Direkt-Upload über den GitHub-Account anbieten (nur die nötigen
            # Dateien, Fork + Pull-Request). Bei Erfolg/Übernahme: fertig.
            gh_files = [
                {"path": f"data/series/{folder_series}/metadata.json",
                 "content": json.dumps(meta, ensure_ascii=False, indent=2),
                 "overwrite": False},
                {"path": f"data/series/{folder_series}/{release}/disc{disc_no:02d}.json",
                 "content": json.dumps(disc, ensure_ascii=False, indent=2),
                 "overwrite": True},
            ]
            if rel:
                gh_files.insert(1, {
                    "path": f"data/series/{folder_series}/{release}/release.json",
                    "content": json.dumps(rel, ensure_ascii=False, indent=2),
                    "overwrite": False})
            # Cover (binär) + tmdb.json mit hochladen – wie echte Einträge
            if cover_bytes:
                gh_files.append({
                    "path": f"data/series/{folder_series}/cover.jpg",
                    "content": cover_bytes, "overwrite": False})
            if tmdb_json:
                gh_files.append({
                    "path": f"data/series/{folder_series}/tmdb.json",
                    "content": tmdb_json, "overwrite": False})
            if self._discdb_direct_upload(gh_files, name, year, len(episodes)):
                return
            if messagebox.askyesno(
                    "TheDiscDb-Beitrag erstellt",
                    f"Ordner erstellt (im TheDiscDb-Format):\n{base}\n\n"
                    f"Enthält:\n"
                    f"• {folder_series}/metadata.json\n"
                    f"• {folder_series}/{release}/disc{disc_no:02d}.json "
                    f"({len(episodes)} Folgen)\n"
                    f"• ANLEITUNG.txt (Schritt für Schritt zum Einreichen)\n\n"
                    f"Kurz: github.com/TheDiscDb/data forken, Dateien einfügen, "
                    f"Pull-Request öffnen. Details in der ANLEITUNG.\n\n"
                    f"Ordner jetzt öffnen?"):
                try:
                    import subprocess
                    subprocess.Popen(["explorer", str(base)])
                except Exception:
                    pass
        except Exception:
            pass

    def _discdb_direct_upload(self, gh_files, name, year, n_eps,
                              skip_first_ask=False):
        """Bietet den DIREKTEN Upload über den GitHub-Token des Nutzers an:
        Fork → nur die nötigen Dateien → Pull-Request. Vor dem (öffentlichen)
        Absenden wird ausdrücklich nachgefragt. Läuft im Hintergrund.
        skip_first_ask: aus dem neuen Dialog (Knopf = schon „ja").
        -> True, wenn der Upload-Weg genommen wurde (kein lokaler Ordner-Dialog
        mehr nötig). Wirft nie."""
        try:
            if not skip_first_ask and not messagebox.askyesno(
                    "Direkt über deinen GitHub-Account hochladen?",
                    "Jetzt direkt über deinen GitHub-Account hochladen?\n\n"
                    "Das Programm forkt TheDiscDb/data, lädt NUR die nötigen "
                    f"Dateien hoch ({n_eps} Folgen) und öffnet einen öffentlichen "
                    "Pull-Request.\n\nNein = nur der lokale Ordner (manuell "
                    "hochladen)."):
                return False
            token = (self._cfg.get("GithubToken", "") or "").strip()
            if not token:
                token = simpledialog.askstring(
                    "GitHub-Token (einmalig)",
                    "Dein GitHub-Token einfügen (fine-grained, Zugriff auf deinen "
                    "Fork: Contents + Pull requests = Read/Write).\n\n"
                    "Erstellen: https://github.com/settings/tokens?type=beta\n\n"
                    "Wird verschlüsselt gespeichert (nur auf diesem PC).",
                    show="*")
                if not token or not token.strip():
                    return False
                token = token.strip()
                self._cfg["GithubToken"] = token
                try:
                    save_config(self._cfg)
                except Exception:
                    pass
            if not messagebox.askyesno(
                    "Öffentlichen Pull-Request absenden?",
                    "Es wird jetzt ein ÖFFENTLICHER Pull-Request bei "
                    "TheDiscDb/data geöffnet – mit deinem GitHub-Konto und "
                    "öffentlich sichtbar.\n\nFortfahren?"):
                return True
            self._log("[TheDiscDb] Lade über GitHub hoch (Fork → Dateien → "
                      "Pull-Request)…", "DarkCyan")
            pr_title = (f"Add {name} ({year}) disc mapping").strip()
            pr_body = ("Playlist→episode mapping generated from my own disc with "
                       "Ultra. Mapping verified. Disc fingerprints "
                       "(ContentHash/GlobalDiscId) and full track lists are not "
                       "included and can be enriched by maintainers.")

            def _work():
                try:
                    from ..core import github_upload as ghu
                    res = ghu.contribute(token, gh_files, pr_title=pr_title,
                                         pr_body=pr_body)
                except Exception as e:
                    res = {"ok": False, "pr_url": None,
                           "errors": [f"{type(e).__name__}: {e}"]}
                self.after(0, lambda: self._discdb_upload_done(res))

            threading.Thread(target=_work, daemon=True).start()
            return True
        except Exception:
            return False

    def _discdb_upload_done(self, res):
        """Zeigt das Ergebnis des Direkt-Uploads. Wirft nie."""
        try:
            if res.get("ok"):
                url = res.get("pr_url") or ""
                self._log(f"[TheDiscDb] ✓ Pull-Request geöffnet: {url}",
                          "DarkGreen")
                if url and messagebox.askyesno(
                        "Hochgeladen ✓",
                        f"Fertig! Dein Beitrag ist hochgeladen und der "
                        f"Pull-Request ist offen:\n\n{url}\n\nIm Browser öffnen?"):
                    try:
                        import webbrowser
                        webbrowser.open(url)
                    except Exception:
                        pass
            else:
                errs = "\n".join(res.get("errors") or ["unbekannter Fehler"])
                self._log(f"[TheDiscDb] Upload fehlgeschlagen: {errs}",
                          "OrangeRed")
                if messagebox.askyesno(
                        "Upload fehlgeschlagen",
                        I18N.localized_text(
                            "Der direkte Upload hat nicht geklappt:\n\n",
                            I18N.raw_text(errs),
                            "\n\nDer lokale Beitrags-Ordner wurde trotzdem "
                            "erstellt – du kannst ihn manuell hochladen.\n\n"
                            "Häufigste Ursache: der GitHub-Token darf nicht "
                            "forken/schreiben (am zuverlässigsten: klassischer "
                            "Token mit Scope 'public_repo').\n\nJetzt einen "
                            "ANDEREN Token eingeben?")):
                    self._cfg["GithubToken"] = ""     # erzwingt Neu-Eingabe
                    try:
                        save_config(self._cfg)
                    except Exception:
                        pass
                    messagebox.showinfo(
                        "Token zurückgesetzt",
                        "Der gespeicherte Token wurde entfernt. Starte den "
                        "Upload einfach noch einmal ueber Tools -> "
                        "'Reihenfolge mit der Community teilen' - dann fragt "
                        "das Programm den neuen Token ab.")
        except Exception:
            pass

    def _show_drive_info(self):
        """Fragt MakeMKV nach Modell, Firmware und LibreDrive-Status des
        Laufwerks und zeigt sie – plus ehrliche Hinweise (LibreDrive ist kein
        separater Treiber, sondern Teil von MakeMKV). Läuft im Hintergrund,
        blockiert die Oberfläche nicht. Wirft nie."""
        try:
            if getattr(self, "_ripping", False):
                messagebox.showinfo("Laufwerk-Info",
                                    "Bitte warten, bis der aktuelle Rip fertig ist.")
                return
            idx = 0
            dv = self._drive_var.get()
            if dv.startswith("disc:"):
                try:
                    idx = int(dv.split(":")[1])
                except Exception:
                    idx = 0
            self._log("[Laufwerk] Frage Modell/Firmware/LibreDrive bei MakeMKV ab…",
                      "DarkCyan")

            def _work():
                from ..core.driveinfo import query_drive_info
                info = query_drive_info(self._makemkv, idx)
                self.after(0, lambda: self._show_drive_info_dialog(info))

            threading.Thread(target=_work, daemon=True).start()
        except Exception:
            pass

    def _show_drive_info_dialog(self, info: dict):
        """Ergebnis der Laufwerks-Abfrage anzeigen. Wirft nie."""
        try:
            if not info.get("ok"):
                messagebox.showwarning(
                    "Laufwerk-Info",
                    "Konnte die Laufwerks-Info nicht abfragen.\n\n"
                    + (info.get("error", "") or "Unbekannter Fehler.")
                    + "\n\nTipp: Eine Disc einlegen und erneut versuchen.")
                return
            model = info.get("model", "") or "unbekannt"
            fw    = info.get("firmware", "")
            ver   = info.get("makemkv_ver", "")
            if info.get("raw_libre"):
                libre = info.get("libredrive", "") or "aktiv (von MakeMKV gemeldet)"
                libre_line = f"✓ LibreDrive: {libre}"
            else:
                libre_line = ("LibreDrive: nicht ermittelbar – am zuverlässigsten "
                              "mit eingelegter Disc erneut abfragen.")
            self._log(f"[Laufwerk] {model}"
                      + (f" · Firmware {fw}" if fw else "")
                      + (f" · MakeMKV {ver}" if ver else ""), "DarkGreen")
            messagebox.showinfo(
                "Laufwerk-Info",
                f"Modell:    {model}\n"
                f"Firmware:  {fw or 'im Namen nicht enthalten'}\n"
                f"MakeMKV:   {ver or 'unbekannt'}\n"
                f"{libre_line}\n\n"
                "— Wichtig zum „Treiber“ —\n"
                "Für optische Laufwerke gibt es KEINEN besseren Windows-Treiber "
                "(Windows nutzt den generischen). Entscheidend ist LibreDrive – "
                "das ist KEIN separater Download, sondern steckt in MakeMKV.\n\n"
                "LibreDrive aktualisieren = MakeMKV aktualisieren:\n"
                "• Neueste MakeMKV-Version installieren (bringt die aktuellste "
                "LibreDrive-/AACS-Laufzeit mit).\n"
                "• Der kostenlose Beta-Key läuft alle ~60 Tage ab – bei "
                "Lizenz-Meldungen den aktuellen Key von makemkv.com holen und "
                "in den Einstellungen eintragen.\n\n"
                "Dein Laufwerk ist ein von der Ripping-Community empfohlenes "
                "Modell – für schwache externe/Slim-Laufwerke hilft zusätzlich "
                "„Laufwerks-Tempo: Schonend“ in den Einstellungen.")
        except Exception:
            pass

    def _open_log_file(self):
        import subprocess
        try:
            if self._log_file.exists():
                subprocess.Popen(["notepad", str(self._log_file)])
            else:
                messagebox.showinfo("Log-Datei", "Noch keine Logdatei vorhanden.")
        except Exception as e:
            messagebox.showinfo("Log-Datei", f"Konnte die Logdatei nicht öffnen: {e}")

    def _open_settings_conf(self):
        import subprocess
        from ..core.settings import get_settings_path
        p = get_settings_path()
        if p.exists():
            subprocess.Popen(["notepad", str(p)])
        else:
            messagebox.showinfo("settings.conf", "Datei nicht gefunden.")

    def _show_help(self):
        messagebox.showinfo("Hilfe",
                            "Alle Werkzeuge (Datei · Disc · Tools · VLC) findest du\n"
                            "über den „⋯“-Button oben rechts im Header.\n\n"
                            "Tastenkürzel:\n"
                            "  Alt+1…6   → Bereiche Quelle bis Einstellungen\n"
                            "  F5        → Disc scannen\n"
                            "  Ctrl+O    → ISO öffnen\n"
                            "  Ctrl+D    → Ausgabe-Ordner\n"
                            "  Ctrl+E    → Disc auswerfen\n"
                            "  Ctrl+,    → Einstellungen\n")

    def _register_mkv_shell(self):
        try:
            register_mkv_shell_extension()
        except Exception:
            pass

    def _check_crash_recovery(self):
        """Absturz-Recovery mit aeusserer Never-throw-Grenze."""
        try:
            RipperApp._check_crash_recovery_impl(self)
        except Exception as e:
            try:
                self._log(f"[Recovery] Nicht ausführbar: "
                          f"{type(e).__name__}: {e}", "Red")
            except Exception:
                pass

    def _check_crash_recovery_impl(self):
        from ..core.config import load_progress, clear_progress
        prog = load_progress()
        if not isinstance(prog, dict):
            prog = {}
        if not prog:
            # Sehr früher Prozessabbruch: Settings-Transaktion kann bereits
            # existieren, obwohl das Fortschrittsjournal noch nicht geschrieben war.
            try:
                if has_backup():
                    if restore_settings():
                        self._log("[Recovery] MakeMKV-Einstellungen "
                                  "wiederhergestellt.", "Gray")
                    else:
                        self._log("[Recovery] MakeMKV-Einstellungen konnten "
                                  "nicht wiederhergestellt werden.", "Red")
            except Exception:
                pass
            return
        # PID allein ist nicht ausreichend (Windows kann ihn wiederverwenden).
        # Vor JEGLICHER Recovery-Mutation muss deshalb bewiesen sein, dass der
        # urspruengliche Prozess tot ist oder eine andere Startidentitaet hat.
        from ..core.recovery import journal_owner_state
        owner_state = journal_owner_state(prog)
        if owner_state is True:
            self._log("[Recovery] Der journalisierte Rip-Prozess läuft noch. "
                      "Arbeitsdaten und Journal bleiben unangetastet.",
                      "DarkOrange")
            return
        if owner_state is None:
            self._log("[Recovery] Eigentümer des Journals ist nicht sicher "
                      "prüfbar (altes oder unvollständiges Journal). Aus "
                      "Sicherheitsgründen wird nichts verändert.", "Red")
            try:
                messagebox.showwarning(
                    "Recovery nicht automatisch möglich",
                    "Der ursprüngliche Rip-Prozess lässt sich nicht eindeutig "
                    "identifizieren. Ultra verändert deshalb weder Arbeitsdaten "
                    "noch Journal. Bitte sicherstellen, dass keine ältere "
                    "Ultra-Instanz läuft, und die Recovery-Dateien manuell "
                    "prüfen.")
            except Exception:
                pass
            return
        ans = messagebox.askyesno(
            "Crash-Recovery",
            f"Beim letzten Start wurde ein Rip unterbrochen:\n"
            f"{prog.get('output', '?')}\n\n"
            f"Erneut versuchen? (Vorhandene MKV-Arbeitsdaten werden als "
            f"Recovery-Dateien gesichert.)"
        )
        if not ans:
            self._log("[Recovery] Vom Nutzer vertagt; Journal und Arbeitsdaten "
                      "bleiben unverändert.", "DarkOrange")
            return
        # Eine MKV-Arbeitsdatei kann trotz eines spaeteren Callback-/GUI-Crashs
        # bereits vollstaendig sein. Das ganze job-* Verzeichnis wird deshalb in
        # EINEM Rename aus dem aktiven Namespace genommen. So kann auch eine erst
        # im letzten Moment erschienene Datei nie zwischen Snapshot und rmtree
        # verloren gehen. Es wird hier bewusst gar nichts rekursiv geloescht.
        cleanup_ok = True
        try:
            output_raw = str(prog.get("output", "") or "").strip()
            tmp_raw = str(prog.get("tmp_dir", "") or "").strip()
            if not output_raw or not tmp_raw:
                raise ValueError("Journal enthaelt keine sicheren Ausgabepfade")
            output = Path(output_raw).resolve()
            tmp = Path(tmp_raw).resolve()
            legacy_root = (tmp.name == "_tmp_rip"
                           and tmp.parent == output.parent)
            job_dir = (tmp.parent.name == "_tmp_rip"
                       and tmp.parent.parent == output.parent
                       and tmp.name.startswith("job-"))
            # Alte Journale nannten nur den gemeinsamen _tmp_rip-Root. Diesen
            # rekursiv zu leeren waere bei mehreren/lebenden Jobs zu breit.
            # Nur moderne, eindeutig journalisierte job-* Verzeichnisse duerfen
            # automatisch angefasst werden.
            safe_tmp = job_dir
            if legacy_root and tmp.exists():
                cleanup_ok = False
                self._log("[Recovery] Alter gemeinsamer Temp-Root wird aus "
                          "Sicherheitsgründen nicht rekursiv verändert.", "Red")
            if safe_tmp and tmp.is_dir():
                recovered_dir = _recovery_destination(
                    output, "work", directory=True)
                if (recovered_dir is None
                        or not _move_recovery_no_clobber(tmp, recovered_dir)):
                    raise OSError(f"Arbeitsverzeichnis nicht sicherbar: {tmp}")
                self._log(f"[Recovery] Gesamtes Arbeitsverzeichnis gesichert: "
                          f"{recovered_dir.name}", "DarkOrange")
            elif tmp.exists() and not safe_tmp and not legacy_root:
                cleanup_ok = False
                self._log(f"[Recovery] Unsicherer Temp-Pfad nicht entfernt: "
                          f"{tmp}", "Red")

            partial_raw = str(prog.get("partial_output", "") or "").strip()
            if partial_raw:
                partial = Path(partial_raw).resolve()
                safe_partial = (partial.parent == output.parent
                                and partial.name.startswith(".")
                                and ".partial" in partial.name)
                if partial.exists() and not safe_partial:
                    cleanup_ok = False
                    self._log("[Recovery] Unsicherer Partial-Pfad nicht "
                              f"verändert: {partial}", "Red")
                elif safe_partial and partial.is_file():
                    recovered = _recovery_destination(output, "partial")
                    if (recovered is None
                            or not _move_recovery_no_clobber(partial, recovered)):
                        raise OSError(f"Teilausgabe nicht sicherbar: {partial}")
                    self._log(f"[Recovery] MKV-Teilausgabe gesichert: "
                              f"{recovered.name}", "DarkOrange")
            elif output.is_file() and not prog.get("precommit_backup"):
                # Alte Versionen schrieben während des Remux direkt aufs Ziel.
                # Nach einem Crash wird diese Datei recoverbar umbenannt.
                quarantined = _recovery_destination(output, "legacy")
                if (quarantined is None
                        or not _move_recovery_no_clobber(output, quarantined)):
                    raise OSError(f"Alte Teilausgabe nicht sicherbar: {output}")
                self._log(f"[Recovery] Unsichere alte Teildatei gesichert als "
                          f"{quarantined.name}.", "DarkOrange")

            # Bei einem bestaetigten Overwrite beansprucht die Engine die alte
            # Zieldatei vor dem finalen No-Clobber-Commit unter einem
            # journalisierten UUID-Namen. Ein Crash darf dieses Original weder
            # vergessen noch mit dem Journal unsichtbar machen.
            precommit_raw = str(
                prog.get("precommit_backup", "") or "").strip()
            if precommit_raw:
                precommit = _validated_precommit_backup(
                    output, precommit_raw)
                expected_identity = _journal_file_identity(
                    prog.get("output_expected_identity"))
                if precommit is None or expected_identity is None:
                    cleanup_ok = False
                    self._log(
                        "[Recovery] Unsicherer Original-Backup-Eintrag wurde "
                        "nicht verändert.", "Red")
                elif os.path.lexists(str(precommit)):
                    if _recovery_file_identity(precommit) != expected_identity:
                        cleanup_ok = False
                        self._log(
                            "[Recovery] Original-Backup hat nicht mehr die "
                            "journalisierte Dateiidentität; bleibt unangetastet.",
                            "Red")
                    elif not os.path.lexists(str(output)):
                        if not _move_recovery_no_clobber(precommit, output):
                            raise OSError(
                                f"Originaldatei nicht restaurierbar: {precommit}")
                        if _recovery_file_identity(output) != expected_identity:
                            raise OSError(
                                "Restaurierte Originaldatei nicht verifizierbar")
                        self._log(
                            "[Recovery] Bisherige Zieldatei sicher "
                            "wiederhergestellt.", "DarkGreen")
                    else:
                        # Das Ziel kann bereits die neue validierte Ausgabe oder
                        # ein Race-Gewinner sein. Es wird nie ersetzt; das alte
                        # Original bekommt einen klaren sichtbaren Recovery-Namen.
                        kept_original = _recovery_destination(
                            output, "original")
                        if (kept_original is None
                                or not _move_recovery_no_clobber(
                                    precommit, kept_original)):
                            raise OSError(
                                f"Original-Backup nicht sicherbar: {precommit}")
                        if (_recovery_file_identity(kept_original)
                                != expected_identity):
                            raise OSError(
                                "Gesichertes Original nicht verifizierbar")
                        self._log(
                            f"[Recovery] Bisherige Zieldatei sichtbar gesichert: "
                            f"{kept_original.name}", "DarkOrange")
                elif not os.path.lexists(str(output)):
                    # Weder die bestaetigte Altdatei noch ein finales Ziel ist
                    # nachweisbar. Das Journal bleibt als Diagnoseanker bestehen.
                    cleanup_ok = False
                    self._log(
                        "[Recovery] Journalisiertes Original-Backup und "
                        "Ausgabeziel fehlen; Journal bleibt erhalten.", "Red")
        except Exception as e:
            cleanup_ok = False
            self._log(f"[Recovery] Aufräumen unvollständig: {e}", "Red")
        settings_ok = True
        try:
            if has_backup():
                if restore_settings():
                    self._log("[Recovery] MakeMKV-Einstellungen wiederhergestellt.",
                              "Gray")
                else:
                    settings_ok = False
                    self._log("[Recovery] MakeMKV-Einstellungen konnten nicht "
                              "wiederhergestellt werden.", "Red")
        except Exception as e:
            settings_ok = False
            self._log(f"[Recovery] Settings-Restore fehlgeschlagen: {e}", "Red")
        journal_cleared = False
        if cleanup_ok and settings_ok:
            journal_cleared = bool(clear_progress())
            if not journal_cleared:
                self._log("[Recovery] Fortschrittsjournal konnte nicht entfernt "
                          "werden; Recovery bleibt aktiv.", "Red")
        else:
            self._log("[Recovery] Journal bleibt erhalten, damit das "
                      "Aufräumen beim nächsten Start erneut versucht wird.",
                      "DarkOrange")
        if journal_cleared:
            self._log(f"[Recovery] Letzter Rip: {prog.get('output', '')} – "
                      f"Disc einlegen/scannen und erneut rippen.", "DarkOrange")

    def _on_close(self):
        if self._ripping:
            if not messagebox.askyesno("Beenden", "Rip läuft noch. Wirklich beenden?"):
                return
            self._engine.stop()
        # Laufende Warteschlange (eigene Engine) ebenfalls absichern
        try:
            bp = getattr(self, "_batch_panel", None)
            if bp is not None and not bp.shutdown_guard():
                return
        except Exception:
            pass
        # Stop the ISO worker before inspecting mount ownership.  A running
        # Mount-DiskImage call may finish just after the user closes the
        # window; wait for that bounded call so its newly created attachment
        # is registered and can be dismounted below.
        try:
            mount_cancel = getattr(self, "_iso_mount_cancel_event", None)
            if mount_cancel is not None:
                mount_cancel.set()
            mount_io_done = getattr(
                self, "_iso_mount_io_done_event", None)
            if mount_io_done is not None:
                mount_io_done.wait(timeout=50.0)
        except Exception:
            pass
        if self._stream_proc:                 # laufenden MakeMKV-Stream beenden
            makemkv_stream_stop(self._stream_proc)
            self._stream_proc = None
        self._disc_poll_active = False
        # Der isolierte Menueplayer darf weder beim normalen App-Ende noch bei
        # einem defekten Kinddialog weiterlaufen. shutdown_for_parent_exit()
        # wartet nicht auf ACK/Prozessende; der Helper ueberwacht zusaetzlich
        # das feste Windows-Prozesshandle dieses Hauptprozesses.
        try:
            menu_dialog = getattr(self, "_virtual_menu_dialog", None)
            if menu_dialog is not None:
                shutdown = getattr(menu_dialog, "shutdown_for_parent_exit", None)
                if callable(shutdown):
                    shutdown()
                else:
                    runtime = getattr(menu_dialog, "_runtime", None)
                    stop = getattr(runtime, "stop", None)
                    if callable(stop):
                        threading.Thread(
                            target=lambda: stop(timeout=0.5),
                            name="ultra-menu-close", daemon=True).start()
                self._virtual_menu_dialog = None
        except BaseException:
            pass
        # Von uns bereitgestellte ISO wieder aushaengen
        try:
            if getattr(self, "_iso_mounted_by_us", ""):
                from ..core.isomount import dismount
                dismount(self._iso_mounted_by_us)
        except Exception:
            pass
        restore_settings()   # Sicherheitshalber
        # Fenstergroesse/-position/Maximiert fuer den naechsten Start merken
        try:
            zoomed = (self.state() == "zoomed")
            self._cfg["WinZoomed"] = "1" if zoomed else "0"
            if not zoomed and self.state() == "normal":
                self._cfg["WinGeom"] = self.wm_geometry()
        except Exception:
            pass
        self._cfg["LastMode"]    = self._mode.get()
        self._cfg["LastStaffel"] = self._staffel.get()
        self._cfg["LastEp"]      = str(self._ep_value())
        self._cfg["LastDisc"]    = str(self._int_var(self._disc_num, 1))
        save_config(self._cfg)
        self.destroy()

    def _keep_awake_tick(self):
        """Alle 30 s: laeuft ein Rip (oder die Warteschlange), Windows'
        Leerlauf-Zaehler zuruecksetzen, damit der PC nicht mitten im Rip
        in den Standby geht. Puls statt Dauerzustand: vergisst nichts,
        haelt nach einem Absturz nichts fest. Bildschirm darf ausgehen."""
        try:
            busy = bool(self._ripping)
            if not busy:
                bp = getattr(self, "_batch_panel", None)
                busy = bool(bp is not None and bp.is_running())
            if busy:
                from ..core.powerguard import pulse_awake
                pulse_awake()
        except Exception:
            pass
        try:
            self.after(30000, self._keep_awake_tick)
        except Exception:
            pass

    def _check_disk_space(self, path, required):
        from ..core.utils import check_disk_space
        return check_disk_space(path, required)

    # Alias für engine
    def check_disk_space(self, path, required):
        return self._check_disk_space(path, required)
