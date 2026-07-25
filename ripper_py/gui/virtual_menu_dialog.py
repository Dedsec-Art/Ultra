"""Gefuehrte, fail-closed Blu-ray-Menueabfrage im Ultra-Design.

Die Dialoglogik steuert das echte Disc-Menue ueber einen isolierten
``VirtualMenuRuntime``.  Eine Folge wird erst uebernommen, wenn der Nutzer sie
explizit als E01, E02, ... gestartet hat und der gebundene libbluray-Trace
genau eine der zuvor erfassten Kandidaten-Playlists enthaelt.

Die kontextbezogenen Helfer sind absichtlich ohne Tk-Root testbar.  Sie werfen
nie und erlauben weder Teilmengen noch doppelte/geratene Playlist-IDs.
"""

from __future__ import annotations

import re
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from tkinter import messagebox
from urllib.parse import quote, unquote

from ..core.virtual_menu import (MAX_CANDIDATES, VirtualMenuTrace,
                                 parse_playlist_evidence,
                                 validate_trace_context)
from ..core.virtual_menu_helper import TraceSnapshot, VirtualMenuRuntime
from ..core.source_binding import bdmv_source_fingerprint
from . import localized_ctk as ctk
from . import i18n as I18N
from . import ultra
from . import theme as T


_DRIVE_RE = re.compile(r"^[A-Za-z]$")
_EXPLICIT_ROOT_ATTRIBUTES = ("_virtual_menu_disc_root", "_disc_root")
_POLL_MS = 300
_START_TIMEOUT_SECONDS = 30.0
_NAV_POLL_MS = 50
_BASELINE_POLL_MS = 150
_BASELINE_QUIET_SECONDS = 0.6
_BASELINE_TIMEOUT_SECONDS = 10.0
_SOURCE_VALIDATION_POLL_MS = 50
_SOURCE_VALIDATION_MAX_AGE_SECONDS = 5.0
_SOURCE_VALIDATION_TIMEOUT_SECONDS = 120.0
_REMOTE_ACTIONS = frozenset(("activate", "up", "down", "left", "right",
                             "popup"))


class SerialNavigationWorker:
    """Eine geordnete ACK-Warteschlange ohne Tk-Zugriffe im Worker-Thread."""

    _STOP = object()

    def __init__(self, navigate, max_pending=32):
        self._navigate = navigate if callable(navigate) else None
        self._commands = queue.Queue(maxsize=max(1, int(max_pending)))
        self._results = queue.Queue()
        self._closed = threading.Event()
        self._thread = threading.Thread(
            target=self._run, name="ultra-menu-navigation", daemon=True)
        self._thread.start()

    def submit(self, action) -> bool:
        try:
            value = str(action or "").casefold()
            if (value not in _REMOTE_ACTIONS or self._navigate is None
                    or self._closed.is_set()):
                return False
            self._commands.put_nowait(value)
            return True
        except Exception:
            return False

    def _run(self):
        while not self._closed.is_set():
            try:
                command = self._commands.get()
            except BaseException:
                return
            if command is self._STOP or self._closed.is_set():
                return
            try:
                ok = self._navigate(command) is True
            except BaseException:
                ok = False
            try:
                self._results.put_nowait((command, ok))
            except BaseException:
                return

    def drain_results(self) -> tuple[tuple[str, bool], ...]:
        try:
            values = []
            while True:
                try:
                    value = self._results.get_nowait()
                except queue.Empty:
                    break
                if (isinstance(value, tuple) and len(value) == 2
                        and value[0] in _REMOTE_ACTIONS
                        and type(value[1]) is bool):
                    values.append(value)
            return tuple(values)
        except Exception:
            return ()

    def close(self):
        try:
            self._closed.set()
            try:
                self._commands.put_nowait(self._STOP)
            except queue.Full:
                pass
        except Exception:
            pass


def stop_runtime_async(runtime, timeout=2.0):
    """Stoppt den Helfer best-effort, ohne den aufrufenden Tk-Thread zu warten."""
    try:
        stop = getattr(runtime, "stop", None)
        if not callable(stop):
            return None

        def _stop():
            try:
                stop(timeout=timeout)
            except BaseException:
                pass

        worker = threading.Thread(
            target=_stop, name="ultra-menu-stop", daemon=True)
        worker.start()
        return worker
    except Exception:
        return None


def read_trace_evidence(runtime):
    """Liest nur einen explizit erfolgreichen, strikt dekodierten Snapshot."""
    try:
        snapshot = runtime.trace_snapshot()
        if (not isinstance(snapshot, TraceSnapshot)
                or snapshot.ok is not True
                or not isinstance(snapshot.text, str)
                or snapshot.error):
            return None
        return snapshot.text
    except Exception:
        return None


def create_user_start_checkpoint(trace, evidence, context):
    """Bindet die Baseline erst an die ausdrueckliche Nutzerfreigabe."""
    try:
        if not isinstance(context, VirtualMenuContext):
            return None
        parsed = parse_playlist_evidence(evidence)
        if not parsed.valid:
            return None
        return trace.checkpoint(
            evidence, disc_signature=context.disc_signature,
            candidate_ids=context.candidate_ids,
            expected_episode_labels=context.episode_labels)
    except Exception:
        return None


def trace_baseline_is_quiet(previous, current, elapsed) -> bool:
    """Nur ein bytegleiches, lange genug stabiles Trace-Fenster ist ruhig."""
    try:
        return (isinstance(previous, str) and isinstance(current, str)
                and previous == current
                and float(elapsed) >= _BASELINE_QUIET_SECONDS)
    except Exception:
        return False


def navigation_action_for_key(keysym) -> str:
    """Uebersetzt nur dokumentierte Fernbedienungstasten. Wirft nie."""
    try:
        return {
            "Up": "up",
            "Down": "down",
            "Left": "left",
            "Right": "right",
            "Return": "activate",
            "KP_Enter": "activate",
        }.get(str(keysym or ""), "")
    except Exception:
        return ""


def should_confirm_partial_close(mapping, completed=False) -> bool:
    """Ob das Schliessen eine bereits erfasste Teilzuordnung verwerfen wuerde."""
    try:
        return (not bool(completed) and isinstance(mapping, dict)
                and bool(mapping))
    except Exception:
        return False


@dataclass(frozen=True)
class VirtualMenuContext:
    """Vollstaendig gebundener Kontext einer gefuehrten Menuesitzung."""

    disc_signature: str
    candidate_ids: tuple[int, ...]
    title_ids: tuple[int, ...]
    episode_labels: tuple[int, ...]
    source: str
    disc_root: str
    source_fingerprint: str
    vlc_path: str
    memory_binding: tuple


@dataclass(frozen=True)
class _VirtualMenuContextRequest:
    """Unveraenderlicher, noch nicht gehashter Start-Snapshot.

    Der Snapshot wird ausschliesslich im Tk-Thread erzeugt. Der anschliessende
    Fingerprint-Worker erhaelt daraus nur ``disc_root`` und
    ``candidate_ids``; App-, Tk- oder Titelobjekte verlassen den Hauptthread
    nicht.
    """

    candidate_ids: tuple[int, ...]
    title_ids: tuple[int, ...]
    episode_labels: tuple[int, ...]
    source: str
    disc_root: str
    vlc_path: str
    generation: int
    accepted_source_fingerprint: str
    memory_binding: tuple


def _safe_var_value(value) -> str:
    try:
        getter = getattr(value, "get", None)
        raw = getter() if callable(getter) else value
        return str(raw or "").strip()
    except Exception:
        return ""


def _bluray_root(value) -> Path | None:
    """Normalisiert nur einen expliziten, existierenden Blu-ray-Root."""
    try:
        if not isinstance(value, (str, Path)):
            return None
        raw = str(value).strip()
        if not raw or "\x00" in raw or len(raw) > 32_767:
            return None
        path = Path(raw).resolve(strict=True)
        if not path.is_dir():
            return None
        root = path.parent if path.name.casefold() == "bdmv" else path
        # Ein Windows-Laufwerkspfad ist fuer libbluray eindeutig. UNC- und
        # relative Sonderformen werden nicht geraten.
        posix = root.as_posix()
        if not re.match(r"^[A-Za-z]:/", posix):
            return None
        bdmv = root / "BDMV"
        if not bdmv.is_dir() or not (bdmv / "index.bdmv").is_file():
            return None
        return root
    except Exception:
        return None


def _root_to_mrl(root: Path) -> str:
    try:
        posix = root.as_posix().rstrip("/") + "/"
        if not re.match(r"^[A-Za-z]:/", posix):
            return ""
        # Doppelpunkt und Pfadtrenner gehoeren zur URI-Struktur. Alle anderen
        # Zeichen (Leerzeichen, Umlaute, #, ...) werden eindeutig codiert.
        return "bluray:///" + quote(posix, safe="/:")
    except Exception:
        return ""


def resolve_bluray_source(app) -> str:
    """Liefert eine belegte ``bluray:///``-MRL oder ``""``.

    Primaer gilt das aktuell gescannte Laufwerk.  Als einzige Alternative
    werden die expliziten App-Felder ``_virtual_menu_disc_root`` und
    ``_disc_root`` akzeptiert.  Ein Pfad darf auf den Disc-Root oder direkt auf
    dessen ``BDMV``-Ordner zeigen.  Es findet keine Verzeichnissuche statt.
    """
    try:
        disc_kind = str(getattr(app, "_disc_type", "") or "").strip().upper()
        if disc_kind in {"DVD", "CD"}:
            return ""

        letter = str(getattr(app, "_disc_letter", "") or "").strip().rstrip(":")
        if _DRIVE_RE.fullmatch(letter):
            root = _bluray_root(f"{letter.upper()}:\\")
            if root is not None:
                return _root_to_mrl(root)

        for attribute in _EXPLICIT_ROOT_ATTRIBUTES:
            value = getattr(app, attribute, None)
            root = _bluray_root(value)
            if root is not None:
                return _root_to_mrl(root)
        return ""
    except Exception:
        return ""


def _source_root(source: str) -> str:
    """Decode our canonical Blu-ray MRL without collapsing ``E:/`` to ``E:``."""
    try:
        prefix = "bluray:///"
        value = str(source or "")
        if not value.casefold().startswith(prefix):
            return ""
        encoded = value[len(prefix):]
        if "?" in encoded or "#" in encoded:
            return ""
        decoded = unquote(encoded)
        if ("\x00" in decoded
                or not re.match(r"^[A-Za-z]:/", decoded)):
            return ""
        # ``Path("E:")`` means the current directory on drive E, not its root.
        # Preserve the slash for a drive-root MRL; trim it only for subfolders.
        if re.fullmatch(r"[A-Za-z]:/+", decoded):
            return decoded[:2] + "/"
        return decoded.rstrip("/")
    except Exception:
        return ""


def _menu_memory_binding(app):
    """Order-insensitiver App-Snapshot ohne Disc-Hashing oder Stream-I/O."""
    try:
        mode = _safe_var_value(getattr(app, "_mode", ""))
        if mode not in ("Serie", "Anime"):
            return None
        source = resolve_bluray_source(app)
        if not source:
            return None
        vlc_raw = str(getattr(app, "_vlc", "") or "").strip()
        if not vlc_raw or "\x00" in vlc_raw:
            return None
        vlc = Path(vlc_raw).resolve(strict=True)
        if not vlc.is_file() or vlc.name.casefold() != "vlc.exe":
            return None
        order_value = getattr(app, "_title_order", None)
        titles = getattr(app, "_titles", None)
        if (not isinstance(order_value, (list, tuple))
                or not isinstance(titles, dict)
                or not 2 <= len(order_value) <= MAX_CANDIDATES):
            return None
        rows = []
        title_ids = []
        candidates = []
        for raw_tid in order_value:
            if type(raw_tid) is not int or raw_tid in title_ids:
                return None
            title = titles.get(raw_tid)
            playlist = getattr(title, "mpls_nr", None)
            if (title is None or not bool(getattr(title, "has_mpls", False))
                    or type(playlist) is not int
                    or not 0 <= playlist <= 99_999
                    or playlist in candidates):
                return None
            duration = int(getattr(title, "duration_secs", 0) or 0)
            chapters = int(getattr(title, "chapters", 0) or 0)
            size = int(getattr(title, "size_bytes", 0) or 0)
            segment = str(getattr(title, "seg_map", "") or "").strip()
            title_tid = getattr(title, "tid", None)
            if (type(title_tid) is not int or title_tid != raw_tid
                    or duration <= 0 or chapters < 0 or size <= 0):
                return None
            title_ids.append(raw_tid)
            candidates.append(playlist)
            rows.append((
                raw_tid, playlist, duration, chapters, size, segment))
        generation = getattr(app, "_disc_gen", 0)
        if type(generation) is not int or generation < 0:
            return None
        return (
            mode,
            source,
            str(vlc),
            str(getattr(app, "_disc_type", "") or "").strip().upper(),
            str(getattr(app, "_disc_letter", "") or "").strip().upper(),
            generation,
            str(getattr(app, "_disc_name", "") or "").strip().casefold(),
            str(getattr(
                app, "_disc_content_hash", "") or "").strip().upper(),
            str(getattr(
                app, "_disc_source_fingerprint", "") or "").strip(),
            str(getattr(app, "signature", "") or "").strip(),
            tuple(sorted(title_ids)),
            tuple(sorted(candidates)),
            tuple(sorted(rows)),
        )
    except Exception:
        return None


def _collect_with_reason(
        app) -> tuple[_VirtualMenuContextRequest | None, str]:
    """Erfasst den billigen Start-Snapshot, ohne BDMV-Dateien zu hashen."""
    try:
        mode = _safe_var_value(getattr(app, "_mode", ""))
        if mode not in ("Serie", "Anime"):
            return None, "Die gefuehrte Abfrage ist nur im Modus Serie oder Anime verfuegbar."

        source = resolve_bluray_source(app)
        if not source:
            return None, ("Keine eindeutige Blu-ray-Quelle gefunden. Scanne ein Blu-ray-"
                          "Laufwerk oder setze einen expliziten vorhandenen Disc-Root.")

        vlc_raw = str(getattr(app, "_vlc", "") or "").strip()
        if not vlc_raw or "\x00" in vlc_raw:
            return None, "VLC ist nicht eingerichtet."
        vlc = Path(vlc_raw).resolve(strict=True)
        if not vlc.is_file() or vlc.name.casefold() != "vlc.exe":
            return None, "Der konfigurierte VLC-Pfad ist ungueltig."

        order_value = getattr(app, "_title_order", None)
        titles = getattr(app, "_titles", None)
        if not isinstance(order_value, (list, tuple)) or not isinstance(titles, dict):
            return None, "Die Titelliste ist nicht vollstaendig eingelesen."
        if not 2 <= len(order_value) <= MAX_CANDIDATES:
            return None, "Fuer die Abfrage werden mindestens zwei Episodentitel benoetigt."

        title_ids = []
        candidates = []
        for raw_tid in order_value:
            if type(raw_tid) is not int or raw_tid in title_ids:
                return None, "Die Titelliste enthaelt ungueltige oder doppelte Titel-IDs."
            title = titles.get(raw_tid)
            if title is None or not bool(getattr(title, "has_mpls", False)):
                return None, "Jeder Episodentitel muss eine echte Blu-ray-Playlist besitzen."
            playlist = getattr(title, "mpls_nr", None)
            # 00000.mpls ist eine regulaere Blu-ray-Playlist. Fehlend wird
            # ausschliesslich ueber has_mpls=False dargestellt.
            if type(playlist) is not int or not 0 <= playlist <= 99_999:
                return None, "Eine Episoden-Playlist hat keine gueltige MPLS-Nummer."
            if playlist in candidates:
                return None, "Die Episoden-Playlists sind nicht eindeutig."
            title_ids.append(raw_tid)
            candidates.append(playlist)

        signature_func = getattr(app, "_disc_order_signature", None)
        if not callable(signature_func):
            return None, "Die Disc kann nicht sicher gebunden werden."

        disc_root = _source_root(source)
        if not disc_root:
            return None, "Der Blu-ray-Quellpfad konnte nicht sicher gebunden werden."
        memory_binding = _menu_memory_binding(app)
        if memory_binding is None:
            return None, "Der lokale Disc-Kontext konnte nicht sicher gebunden werden."
        accepted_source_fingerprint = str(memory_binding[8] or "")
        if re.fullmatch(
                r"bdmv3:[0-9a-f]{64}",
                accepted_source_fingerprint) is None:
            return None, (
                "Die Blu-ray besitzt keinen gueltigen Scan-Beleg. "
                "Bitte die Quelle erneut scannen.")
        generation = getattr(app, "_disc_gen", 0)
        if type(generation) is not int or generation < 0:
            return None, "Die Disc-Generation ist nicht beweiskraeftig."

        request = _VirtualMenuContextRequest(
            candidate_ids=tuple(candidates),
            title_ids=tuple(title_ids),
            episode_labels=tuple(range(1, len(candidates) + 1)),
            source=source,
            disc_root=disc_root,
            vlc_path=str(vlc),
            generation=generation,
            accepted_source_fingerprint=accepted_source_fingerprint,
            memory_binding=memory_binding,
        )
        return request, ""
    except Exception:
        return None, "Der Blu-ray-Kontext konnte nicht sicher geprueft werden."


def _request_matches_memory(app, request) -> bool:
    """Gueltigkeitswache fuer einen noch nicht finalisierten Start-Snapshot."""
    try:
        return (
            isinstance(request, _VirtualMenuContextRequest)
            and type(request.generation) is int
            and getattr(app, "_disc_gen", 0) == request.generation
            and bool(request.memory_binding)
            and _menu_memory_binding(app) == request.memory_binding
        )
    except Exception:
        return False


def _binding_after_signature(previous, current):
    """Erlaubt nur das bekannte, staerkende ContentHash-Upgrade.

    ``_disc_order_signature`` kann bei einem physischen Laufwerk den zuvor
    leeren TheDiscDb-ContentHash einmalig fuellen. Jede andere Aenderung
    waehrend der Signaturbildung macht den Start-Snapshot ungueltig.
    """
    try:
        if not isinstance(previous, tuple) or not isinstance(current, tuple):
            return None
        if previous == current:
            return current
        if len(previous) != 13 or len(current) != 13:
            return None
        if (previous[7] != ""
                or not isinstance(current[7], str)
                or not re.fullmatch(r"[0-9A-F]{32}", current[7])
                or previous[:7] != current[:7]
                or previous[8:] != current[8:]):
            return None
        return current
    except Exception:
        return None


def _finalize_context_request(
        app, request, source_fingerprint) -> tuple[VirtualMenuContext | None, str]:
    """Erzeugt nach einem Worker-Hash den vollstaendig gebundenen Kontext."""
    marker = "_expected_order_source_fingerprint"
    had_marker = False
    previous_marker = None
    try:
        if (not isinstance(request, _VirtualMenuContextRequest)
                or not isinstance(source_fingerprint, str)
                or not re.fullmatch(
                    r"bdmv3:[0-9a-f]{64}", source_fingerprint)
                or source_fingerprint
                != request.accepted_source_fingerprint
                or not _request_matches_memory(app, request)):
            return None, (
                "Die Blu-ray hat sich seit dem Scan geaendert. "
                "Bitte die Quelle erneut scannen.")

        titles = getattr(app, "_titles", None)
        if not isinstance(titles, dict):
            return None, "Die Titelliste ist nicht mehr vollstaendig."
        episode_titles = []
        for title_id in request.title_ids:
            title = titles.get(title_id)
            if title is None:
                return None, "Ein gebundener Episodentitel fehlt."
            episode_titles.append(title)

        signature_func = getattr(app, "_disc_order_signature", None)
        if not callable(signature_func):
            return None, "Die Disc kann nicht sicher signiert werden."

        # main_window akzeptiert diesen engen Marker als Beleg dafuer, dass der
        # teure BDMV/JAR-Hash soeben fuer exakt Root+Kandidaten im Worker lief.
        # Dadurch ruft die Signaturbildung den Hash nicht erneut im Tk-Thread.
        had_marker = hasattr(app, marker)
        previous_marker = getattr(app, marker, None)
        setattr(app, marker, (
            source_fingerprint,
            request.disc_root,
            tuple(sorted(request.candidate_ids)),
        ))
        try:
            signature = signature_func(episode_titles)
        finally:
            if had_marker:
                setattr(app, marker, previous_marker)
            else:
                delattr(app, marker)

        validation = validate_trace_context(
            signature, request.candidate_ids, request.episode_labels)
        if not validation.valid:
            return None, (
                "Disc-Signatur oder Kandidatenkontext ist nicht beweiskraeftig.")
        current_binding = _binding_after_signature(
            request.memory_binding, _menu_memory_binding(app))
        if (current_binding is None
                or getattr(app, "_disc_gen", 0) != request.generation):
            return None, (
                "Disc, Quelle oder Episodenkandidaten haben sich geaendert.")

        return VirtualMenuContext(
            disc_signature=validation.disc_signature,
            candidate_ids=request.candidate_ids,
            title_ids=request.title_ids,
            episode_labels=validation.expected_episode_labels,
            source=request.source,
            disc_root=request.disc_root,
            source_fingerprint=source_fingerprint,
            vlc_path=request.vlc_path,
            memory_binding=current_binding,
        ), ""
    except Exception:
        try:
            if had_marker:
                setattr(app, marker, previous_marker)
            elif hasattr(app, marker):
                delattr(app, marker)
        except Exception:
            pass
        return None, "Der Blu-ray-Kontext konnte nicht sicher finalisiert werden."


def collect_menu_context(app) -> VirtualMenuContext | None:
    """Synchroner, Tk-freier Test-/Kompatibilitaetshelfer.

    Der echte Dialogstart verwendet diese Funktion absichtlich nicht: Dort
    laeuft der vollstaendige BDMV-Hash asynchron.
    """
    try:
        request, _reason = _collect_with_reason(app)
        if request is None:
            return None
        source_fingerprint = bdmv_source_fingerprint(
            request.disc_root, request.candidate_ids) or ""
        return _finalize_context_request(
            app, request, source_fingerprint)[0]
    except Exception:
        return None


def _start_fingerprint_worker(
        disc_root, candidate_ids, sequence, results, *,
        name="ultra-menu-source-check", cancel_event=None):
    """Startet genau einen Hash-Worker aus bereits kopierten Werten."""
    try:
        root = str(disc_root or "")
        candidates = tuple(candidate_ids or ())
        token = int(sequence)
        if (not root or type(sequence) is not int or token < 0
                or not candidates
                or any(type(value) is not int for value in candidates)
                or not isinstance(results, queue.Queue)
                or not isinstance(name, str) or not name
                or (cancel_event is not None
                    and not callable(getattr(
                        cancel_event, "is_set", None)))):
            return None

        def _worker():
            try:
                fingerprint = bdmv_source_fingerprint(
                    root, candidates,
                    is_cancelled=(cancel_event.is_set
                                  if cancel_event is not None else None)) or ""
            except BaseException:
                fingerprint = ""
            try:
                results.put_nowait(
                    (token, fingerprint, time.monotonic()))
            except BaseException:
                pass

        worker = threading.Thread(
            target=_worker, name=name, daemon=True)
        worker.start()
        return worker
    except Exception:
        return None


def _start_guarded_trace_worker(
        runtime, disc_root, candidate_ids, expected_fingerprint,
        sequence, results, *, name="ultra-menu-trace-check",
        cancel_event=None):
    """Liest genau einen Trace-Snapshot zwischen zwei BDMV-Vollhashes.

    Der Snapshot verlaesst den Worker erst, wenn sowohl der unmittelbar davor
    als auch der unmittelbar danach gebildete Fingerprint exakt zur beim Scan
    akzeptierten Quelle passen. Ein abweichender erster Hash liest den Trace
    gar nicht erst. Die UI bleibt waehrend beider Vollhashes frei.
    """
    try:
        root = str(disc_root or "")
        candidates = tuple(candidate_ids or ())
        expected = str(expected_fingerprint or "")
        token = int(sequence)
        if (not root or type(sequence) is not int or token < 0
                or not candidates
                or any(type(value) is not int for value in candidates)
                or re.fullmatch(r"bdmv3:[0-9a-f]{64}", expected) is None
                or not isinstance(results, queue.Queue)
                or not callable(getattr(runtime, "trace_snapshot", None))
                or not isinstance(name, str) or not name
                or (cancel_event is not None
                    and not callable(getattr(
                        cancel_event, "is_set", None)))):
            return None

        cancelled = (cancel_event.is_set
                     if cancel_event is not None else lambda: False)

        def _fingerprint():
            try:
                return bdmv_source_fingerprint(
                    root, candidates, is_cancelled=cancelled) or ""
            except BaseException:
                return ""

        def _worker():
            before = ""
            after = ""
            evidence = None
            try:
                before = _fingerprint()
                if before == expected and not cancelled():
                    evidence = read_trace_evidence(runtime)
                    # Auch ein unlesbarer Snapshot wird von der Nachpruefung
                    # umschlossen; er kann danach trotzdem nie ausgewertet
                    # oder committed werden.
                    after = _fingerprint()
            except BaseException:
                before = ""
                after = ""
                evidence = None
            try:
                results.put_nowait(
                    (token, before, evidence, after, time.monotonic()))
            except BaseException:
                pass

        worker = threading.Thread(
            target=_worker, name=name, daemon=True)
        worker.start()
        return worker
    except Exception:
        return None


def revalidate_menu_context(app, expected) -> bool:
    """Prueft Disc-Signatur, Quelle und Kandidaten vor jeder Mutation erneut."""
    try:
        if not menu_context_matches_memory(app, expected):
            return False
        fresh = bdmv_source_fingerprint(
            expected.disc_root, expected.candidate_ids) or ""
        return bool(fresh and fresh == expected.source_fingerprint)
    except Exception:
        return False


def menu_context_matches_memory(app, expected) -> bool:
    """Guenstige Hauptthread-Pruefung ohne Lesen des BDMV-Dateibaums."""
    try:
        return (isinstance(expected, VirtualMenuContext)
                and bool(expected.memory_binding)
                and _menu_memory_binding(app) == expected.memory_binding)
    except Exception:
        return False


def menu_source_available(app, expected) -> bool:
    """Günstige Existenzprüfung für Fernbedienungstasten; kein Vollhash."""
    try:
        if not isinstance(expected, VirtualMenuContext):
            return False
        return (resolve_bluray_source(app) == expected.source
                and _bluray_root(expected.disc_root) is not None)
    except Exception:
        return False


def _current_mpls_order(app) -> tuple[int, ...]:
    try:
        order = tuple(getattr(app, "_title_order", ()) or ())
        titles = getattr(app, "_titles", {})
        values = []
        for tid in order:
            title = titles.get(tid)
            playlist = getattr(title, "mpls_nr", None)
            if (title is None or not bool(getattr(title, "has_mpls", False))
                    or type(playlist) is not int):
                return ()
            values.append(playlist)
        return tuple(values)
    except Exception:
        return ()


def commit_menu_order(app, context, order, *, _fresh_source_fingerprint=None) -> bool:
    """Wendet eine vollstaendige Bijektion an und persistiert sie menschlich.

    ``_order_locked`` wird erst *nach* einem bestaetigten
    ``_remember_disc_order(human=True)`` gesetzt.  Scheitert die Persistenz,
    wird eine zuvor notwendige Umsortierung best-effort zurueckgerollt.
    """
    previous_titles = ()
    previous_order = ()
    previous_lock = False
    apply_attempted = False
    try:
        if not isinstance(context, VirtualMenuContext):
            return False
        if not isinstance(order, (list, tuple)):
            return False
        wanted = tuple(order)
        if _fresh_source_fingerprint is None:
            source_is_fresh = revalidate_menu_context(app, context)
        else:
            source_is_fresh = (
                isinstance(_fresh_source_fingerprint, str)
                and bool(_fresh_source_fingerprint)
                and _fresh_source_fingerprint == context.source_fingerprint
                and menu_context_matches_memory(app, context))
        if (len(wanted) != len(context.candidate_ids)
                or any(type(value) is not int for value in wanted)
                or len(set(wanted)) != len(wanted)
                or set(wanted) != set(context.candidate_ids)
                or not source_is_fresh):
            return False

        previous_titles = tuple(getattr(app, "_title_order", ()) or ())
        previous_order = _current_mpls_order(app)
        previous_lock = bool(getattr(app, "_order_locked", False))
        if (len(previous_order) != len(wanted)
                or set(previous_order) != set(wanted)):
            return False

        if previous_order != wanted:
            apply_order = getattr(app, "_apply_mpls_order", None)
            if not callable(apply_order):
                return False
            # Der Aufrufer-Vertrag kann nicht voraussetzen, dass ``False``
            # oder eine Exception mutationsfrei ist. Ab hier muss deshalb
            # jeder Ausgang den vorherigen Zustand exakt wiederherstellen.
            apply_attempted = True
            if not bool(apply_order(wanted)):
                raise RuntimeError("order application failed")
            if _current_mpls_order(app) != wanted:
                raise RuntimeError("order application was not exact")

        # Die Signatur ist reihenfolgeunabhaengig; Kandidaten werden als Menge
        # verglichen. Ein Disc-/Filterwechsel nach dem Anwenden faellt dennoch
        # durch diese zweite Schranke.
        if _fresh_source_fingerprint is None:
            still_current = revalidate_menu_context(app, context)
        else:
            still_current = menu_context_matches_memory(app, context)
        if not still_current:
            raise RuntimeError("stale context before persistence")

        remember = getattr(app, "_remember_disc_order", None)
        if not callable(remember):
            raise RuntimeError("persistence failed")
        marker = "_expected_order_source_fingerprint"
        had_marker = hasattr(app, marker)
        previous_marker = getattr(app, marker, None)
        try:
            setattr(app, marker, (
                context.source_fingerprint,
                context.disc_root,
                tuple(sorted(context.candidate_ids)),
            ))
            remembered = bool(remember(human=True))
        finally:
            try:
                if had_marker:
                    setattr(app, marker, previous_marker)
                else:
                    delattr(app, marker)
            except Exception:
                pass
        if not remembered:
            raise RuntimeError("persistence failed")
        setattr(app, "_order_locked", True)
        return True
    except Exception:
        if apply_attempted and previous_order:
            try:
                rollback = getattr(app, "_apply_mpls_order", None)
                if callable(rollback):
                    rollback(previous_order)
            except Exception:
                pass
            # Die Rollback-Funktion darf denselben fehlerhaften Vertrag haben:
            # auch nach False/Exception wird der lokale Ausgangszustand exakt
            # hergestellt. Keine Datei und kein Disc-Inhalt wird beruehrt.
            try:
                if previous_titles:
                    setattr(app, "_title_order", list(previous_titles))
            except Exception:
                pass
        # Zuletzt restaurieren: auch Apply/Rollback selbst duerfen den Lock
        # intern veraendert haben.
        try:
            setattr(app, "_order_locked", previous_lock)
        except Exception:
            pass
        return False


class VirtualMenuOpeningDialog(ctk.CTkToplevel):
    """Sichtbare, abbrechbare Startpruefung ohne Datei-I/O im Tk-Thread."""

    def __init__(self, parent, request):
        super().__init__(parent)
        if not isinstance(request, _VirtualMenuContextRequest):
            raise ValueError("invalid virtual-menu context request")
        self._app = parent
        self._request = request
        self._closed = False
        self._failed = False
        self._sequence = 1
        self._results = queue.Queue()
        self._poll_after = None
        self._started_at = 0.0
        self._runtime = None
        self._fingerprint_cancel = threading.Event()

        self.title("Virtuelle Menueabfrage")
        self.geometry("560x300")
        self.resizable(False, False)
        self.configure(fg_color=T.C_WINDOW)
        self.transient(parent)
        try:
            self.grab_set()
        except Exception:
            pass
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _event: self.close())

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        paper = ctk.CTkFrame(
            self, fg_color=T.C_PAPER, corner_radius=0)
        paper.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        paper.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(paper, fg_color="transparent")
        header.grid(
            row=0, column=0, sticky="ew", padx=T.S_24,
            pady=(T.S_20, T.S_12))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header, text="Virtuelle Menueabfrage",
            font=ultra.title(), text_color=T.C_INK_HEAD, anchor="w"
        ).grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(
            header,
            text=("Die Blu-ray wird sicher an ihre Menue- und "
                  "Playlist-Dateien gebunden."),
            font=ultra.body(), text_color=T.C_INK2, anchor="w"
        ).grid(row=1, column=0, sticky="ew", pady=(T.S_2, 0))
        self._phase_chip = ultra.chip(
            header, "  Prueft  ", variant="warning")
        self._phase_chip.grid(
            row=0, column=1, rowspan=2, sticky="e",
            padx=(T.S_12, 0))

        self._info = ultra.UltraInfoBar(
            paper, severity="info", title="Blu-ray wird geprueft",
            message=("Die vollstaendige Quellbindung laeuft im Hintergrund. "
                     "Die Oberflaeche bleibt bedienbar."),
            wraplength=470)
        self._info.grid(
            row=1, column=0, sticky="ew", padx=T.S_24,
            pady=(0, T.S_12))

        self._progress = ctk.CTkProgressBar(
            paper, mode="indeterminate", height=8, corner_radius=99,
            fg_color=T.C_BORDER_SOFT, progress_color=T.C_ACCENT)
        self._progress.grid(
            row=2, column=0, sticky="ew", padx=T.S_24)
        self._progress.start()

        footer = ctk.CTkFrame(paper, fg_color="transparent")
        footer.grid(
            row=3, column=0, sticky="ew", padx=T.S_24,
            pady=(T.S_16, T.S_20))
        footer.grid_columnconfigure(0, weight=1)
        self._detail = ctk.CTkLabel(
            footer,
            text=(f"{len(request.candidate_ids)} Episoden-Playlists "
                  "werden frisch geprueft."),
            font=ultra.caption_font(), text_color=T.C_MUTED, anchor="w")
        self._detail.grid(row=0, column=0, sticky="ew")
        self._close_button = ultra.UltraButton(
            footer, variant="subtle", text="Abbrechen",
            command=self.close, width=112)
        self._close_button.grid(
            row=0, column=1, sticky="e", padx=(T.S_12, 0))

        self.after(40, self._start_validation)
        self.after(80, self._center)

    def _center(self):
        try:
            self.update_idletasks()
            parent = self._app
            x = parent.winfo_x() + max(
                0, (parent.winfo_width() - self.winfo_width()) // 2)
            y = parent.winfo_y() + max(
                0, (parent.winfo_height() - self.winfo_height()) // 2)
            self.geometry(f"+{x}+{y}")
        except Exception:
            pass

    def _set_info(self, severity, title, message):
        try:
            self._info.set_message(
                severity=severity, title=title, message=message,
                dismissible=False)
        except Exception:
            pass

    def _start_validation(self):
        try:
            if self._closed or self._failed or self._started_at:
                return
            if not _request_matches_memory(self._app, self._request):
                self._fail(
                    "Disc, Quelle oder Episodenkandidaten haben sich "
                    "vor der Pruefung geaendert.")
                return
            self._started_at = time.monotonic()
            self._set_info(
                "info", "Blu-ray wird geprueft",
                "Menue-, Java- und Playlist-Dateien werden im "
                "Hintergrund frisch gebunden.")
            worker = _start_fingerprint_worker(
                self._request.disc_root,
                self._request.candidate_ids,
                self._sequence,
                self._results,
                name="ultra-menu-open-source-check",
                cancel_event=self._fingerprint_cancel)
            if worker is None:
                self._fail(
                    "Die Blu-ray-Quellpruefung konnte nicht gestartet werden.")
                return
            self._poll_after = self.after(
                _SOURCE_VALIDATION_POLL_MS, self._poll_validation)
        except Exception:
            self._fail(
                "Die Blu-ray-Quellpruefung konnte nicht sicher gestartet werden.")

    def _poll_validation(self):
        self._poll_after = None
        try:
            if self._closed or self._failed:
                return
            try:
                sequence, fingerprint, finished_at = (
                    self._results.get_nowait())
            except queue.Empty:
                if (not self._started_at
                        or time.monotonic() - self._started_at
                        > _SOURCE_VALIDATION_TIMEOUT_SECONDS):
                    self._fail(
                        "Die Blu-ray-Quellpruefung hat das Zeitlimit "
                        "ueberschritten.")
                    return
                self._poll_after = self.after(
                    _SOURCE_VALIDATION_POLL_MS, self._poll_validation)
                return
            if sequence != self._sequence:
                self._fail(
                    "Ein veraltetes Ergebnis der Blu-ray-Quellpruefung "
                    "wurde verworfen.")
                return
            if (not isinstance(fingerprint, str) or not fingerprint
                    or time.monotonic() - float(finished_at)
                    > _SOURCE_VALIDATION_MAX_AGE_SECONDS
                    or not _request_matches_memory(
                        self._app, self._request)):
                self._fail(
                    "Disc, Quelle oder Episodenkandidaten haben sich "
                    "waehrend der Pruefung geaendert.")
                return
            self._complete_open(fingerprint)
        except Exception:
            self._fail(
                "Die Blu-ray-Quellpruefung konnte nicht sicher "
                "abgeschlossen werden.")

    def _complete_open(self, fingerprint):
        runtime = None
        dialog = None
        try:
            if self._closed or self._failed:
                return
            context, reason = _finalize_context_request(
                self._app, self._request, fingerprint)
            if context is None:
                self._fail(reason)
                return
            trace = VirtualMenuTrace.create(
                context.disc_signature, context.candidate_ids,
                context.episode_labels)
            if trace is None:
                self._fail(
                    "Der sichere Trace-Kontext konnte nicht erstellt werden.")
                return
            if not menu_context_matches_memory(self._app, context):
                self._fail(
                    "Disc, Quelle oder Episodenkandidaten haben sich "
                    "vor dem Playerstart geaendert.")
                return

            self._set_info(
                "info", "Menueplayer startet",
                "Die Blu-ray ist gebunden. Der isolierte "
                "Menuehelfer wird vorbereitet.")
            runtime = VirtualMenuRuntime.start(
                context.vlc_path, context.source)
            self._runtime = runtime
            if (runtime is None
                    or not menu_context_matches_memory(
                        self._app, context)):
                if runtime is not None:
                    stop_runtime_async(runtime, timeout=1.0)
                self._runtime = None
                self._fail(
                    "Der Disc-Kontext hat sich beim Playerstart geaendert.")
                return

            try:
                self._progress.stop()
            except Exception:
                pass
            try:
                self.grab_release()
            except Exception:
                pass
            try:
                self.withdraw()
            except Exception:
                pass

            dialog = VirtualMenuDialog(
                self._app, context, runtime, trace)
            if not menu_context_matches_memory(self._app, context):
                try:
                    dialog.shutdown_for_parent_exit()
                except Exception:
                    stop_runtime_async(runtime, timeout=1.0)
                self._runtime = None
                self._fail(
                    "Der Disc-Kontext hat sich beim Dialogstart geaendert.")
                return
            setattr(self._app, "_virtual_menu_dialog", dialog)
            self._runtime = None
            self._closed = True
            self._cancel_callbacks()
            try:
                self.destroy()
            except Exception:
                pass
        except Exception:
            if dialog is not None:
                try:
                    dialog.shutdown_for_parent_exit()
                except Exception:
                    if runtime is not None:
                        stop_runtime_async(runtime, timeout=1.0)
            elif runtime is not None:
                stop_runtime_async(runtime, timeout=1.0)
            self._runtime = None
            try:
                self.deiconify()
            except Exception:
                pass
            self._fail(
                "Die Menueabfrage konnte nicht sicher gestartet werden.")

    def _cancel_callbacks(self):
        try:
            self._sequence += 1
            self._fingerprint_cancel.set()
            callback = self._poll_after
            self._poll_after = None
            if callback is not None:
                try:
                    self.after_cancel(callback)
                except Exception:
                    pass
        except Exception:
            pass

    def _fail(self, message):
        try:
            if self._closed or self._failed:
                return
            self._failed = True
            self._cancel_callbacks()
            try:
                self.deiconify()
            except Exception:
                pass
            try:
                self._progress.stop()
                self._progress.set(0)
            except Exception:
                pass
            try:
                self._phase_chip.configure(
                    text="  Fehler  ", fg_color=T.C_DANGER_SOFT,
                    text_color=T.C_DANGER_INK)
            except Exception:
                pass
            self._set_info(
                "error", "Quellpruefung gestoppt",
                message or "Unbekannter Fehler.")
            try:
                self._detail.configure(
                    text="Es wurde keine Reihenfolge uebernommen.")
                self._close_button.configure(text="Schliessen")
            except Exception:
                pass
        except Exception:
            pass

    def close(self):
        try:
            if self._closed:
                return
            self._closed = True
            self._cancel_callbacks()
            try:
                self._progress.stop()
            except Exception:
                pass
            if self._runtime is not None:
                stop_runtime_async(self._runtime, timeout=1.0)
                self._runtime = None
            try:
                if getattr(self._app, "_virtual_menu_dialog", None) is self:
                    setattr(self._app, "_virtual_menu_dialog", None)
            except Exception:
                pass
            try:
                self.grab_release()
            except Exception:
                pass
            self.destroy()
        except Exception:
            try:
                self.destroy()
            except Exception:
                pass

    def shutdown_for_parent_exit(self):
        """Bricht auch eine noch laufende Hash-Pruefung prompt-frei ab."""
        try:
            self.close()
        except Exception:
            pass


class VirtualMenuDialog(ctk.CTkToplevel):
    """Modale, gefuehrte Fernbedienung fuer eine Blu-ray-Seriendisc."""

    def __init__(self, parent, context, runtime, trace):
        super().__init__(parent)
        self._app = parent
        self._context = context
        self._runtime = runtime
        self._trace = trace
        self._checkpoint = None
        self._episode = 1
        self._helper_ready = False
        self._ready = False
        self._closed = False
        self._completed = False
        self._failed = False
        self._baseline_active = False
        self._baseline_evidence = ""
        self._baseline_playlists = ()
        self._baseline_quiet_since = 0.0
        self._baseline_started_at = 0.0
        self._controls_enabled = False
        self._nav_pending = 0
        self._stop_started = False
        self._poll_after = None
        self._nav_after = None
        self._baseline_after = None
        self._transition_after = None
        self._validation_after = None
        self._validation_pending = False
        self._validation_seq = 0
        self._validation_started_at = 0.0
        self._validation_results = queue.Queue()
        self._validation_continuation = None
        self._validation_cancel = None
        self._validation_kind = ""
        self._started_at = time.monotonic()
        self._remote_buttons = []
        self._navigation = SerialNavigationWorker(runtime.navigate)

        self.title("Virtuelle Menueabfrage")
        self.geometry("920x720")
        self.minsize(780, 640)
        self.configure(fg_color=T.C_WINDOW)
        self.transient(parent)
        try:
            self.grab_set()
        except Exception:
            pass
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _event: self.close())
        self.bind("<KeyRelease>", self._key_navigation, add="+")

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        paper = ctk.CTkFrame(self, fg_color=T.C_PAPER, corner_radius=0)
        paper.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        paper.grid_columnconfigure(0, weight=1)
        paper.grid_rowconfigure(3, weight=1)

        self._build_header(paper)
        self._build_status(paper)
        self._build_progress(paper)
        self._build_workspace(paper)
        self._build_footer(paper)

        self._set_phase("starting")
        self._set_controls(False)
        self.after(40, self._focus_first)
        self._schedule_poll(80)
        self._schedule_navigation_poll(50)
        self.after(80, self._center)

    def _build_header(self, parent):
        header = ctk.CTkFrame(parent, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=T.S_24,
                    pady=(T.S_20, T.S_12))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header, text="Virtuelle Menueabfrage",
            font=ultra.title(), text_color=T.C_INK_HEAD, anchor="w"
        ).grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(
            header,
            text=("Disc-Menue fernsteuern und jede Folge eindeutig ihrer "
                  "Blu-ray-Playlist zuordnen."),
            font=ultra.body(), text_color=T.C_INK2, anchor="w"
        ).grid(row=1, column=0, sticky="ew", pady=(T.S_2, 0))
        chips = ctk.CTkFrame(header, fg_color="transparent")
        chips.grid(row=0, column=1, rowspan=2, sticky="e", padx=(T.S_12, 0))
        ultra.chip(
            chips, f"{len(self._context.candidate_ids)} Folgen",
            variant="neutral").pack(side="left", padx=(0, T.S_8))
        self._phase_chip = ultra.chip(chips, "Startet", variant="warning")
        self._phase_chip.pack(side="left")

    def _build_status(self, parent):
        self._info = ultra.UltraInfoBar(
            parent, severity="info", title="Menueplayer startet",
            message="Der isolierte libVLC-Helfer wird vorbereitet.",
            wraplength=760)
        self._info.grid(row=1, column=0, sticky="ew", padx=T.S_24,
                        pady=(0, T.S_12))

    def _build_progress(self, parent):
        card = ultra.card(parent)
        card.grid(row=2, column=0, sticky="ew", padx=T.S_24,
                  pady=(0, T.S_12))
        card.grid_columnconfigure(0, weight=1)
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=T.S_16,
                 pady=(T.S_12, T.S_8))
        top.grid_columnconfigure(0, weight=1)
        self._step_label = ctk.CTkLabel(
            top, text="Warte auf das Disc-Menue ...", font=ultra.body("bold"),
            text_color=T.C_INK, anchor="w")
        self._step_label.grid(row=0, column=0, sticky="ew")
        self._count_label = ctk.CTkLabel(
            top, text=f"0 / {len(self._context.candidate_ids)} erfasst",
            font=ultra.caption_font("bold"), text_color=T.C_MUTED, anchor="e")
        self._count_label.grid(row=0, column=1, sticky="e")
        self._progress = ctk.CTkProgressBar(
            card, height=8, corner_radius=99, fg_color=T.C_BORDER_SOFT,
            progress_color=T.C_ACCENT)
        self._progress.grid(row=1, column=0, sticky="ew", padx=T.S_16)
        self._progress.set(0)
        self._mapping_label = ctk.CTkLabel(
            card, text="Noch keine Folge erfasst", font=ultra.mono(11),
            text_color=T.C_INK2, anchor="w", justify="left")
        self._mapping_label.grid(row=2, column=0, sticky="ew", padx=T.S_16,
                                 pady=(T.S_8, T.S_12))

    def _build_workspace(self, parent):
        workspace = ctk.CTkFrame(parent, fg_color="transparent")
        workspace.grid(row=3, column=0, sticky="nsew", padx=T.S_24,
                       pady=(0, T.S_12))
        workspace.grid_columnconfigure(0, weight=1, uniform="menu_cols")
        workspace.grid_columnconfigure(1, weight=1, uniform="menu_cols")
        workspace.grid_rowconfigure(0, weight=1)

        remote = ultra.card(workspace)
        remote.grid(row=0, column=0, sticky="nsew", padx=(0, T.S_6))
        remote.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(remote, text="Fernbedienung", font=ultra.subtitle(),
                     text_color=T.C_INK_HEAD, anchor="w").grid(
                         row=0, column=0, sticky="ew", padx=T.S_16,
                         pady=(T.S_16, T.S_2))
        ctk.CTkLabel(
            remote,
            text=("HDMV und BD-J ueber echte libVLC-Navigation steuern.\n"
                  "Tastatur: Pfeiltasten · Enter = OK"),
            font=ultra.caption_font(), text_color=T.C_INK2, anchor="w",
            wraplength=340, justify="left").grid(
                row=1, column=0, sticky="ew", padx=T.S_16)

        pad = ctk.CTkFrame(remote, fg_color="transparent")
        pad.grid(row=2, column=0, pady=T.S_12)
        for column in range(3):
            pad.grid_columnconfigure(column, weight=1)
        self._remote_button(pad, "↑  Hoch", "up", 0, 1)
        self._remote_button(pad, "←  Links", "left", 1, 0)
        self._remote_button(pad, "OK", "activate", 1, 1, primary=True)
        self._remote_button(pad, "Rechts  →", "right", 1, 2)
        self._remote_button(pad, "↓  Runter", "down", 2, 1)
        popup = ultra.UltraButton(
            remote, variant="secondary", text="Popup-Menue",
            command=lambda: self._navigate("popup"), height=T.CONTROL_HEIGHT_MD)
        popup.grid(row=3, column=0, sticky="ew", padx=T.S_16,
                   pady=(0, T.S_16))
        self._remote_buttons.append(popup)

        guide = ultra.card(workspace)
        guide.grid(row=0, column=1, sticky="nsew", padx=(T.S_6, 0))
        guide.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(guide, text="Gefuehrte Erfassung", font=ultra.subtitle(),
                     text_color=T.C_INK_HEAD, anchor="w").grid(
                         row=0, column=0, sticky="ew", padx=T.S_16,
                         pady=(T.S_16, T.S_2))
        self._instruction = ctk.CTkLabel(
            guide,
            text=("Warte, bis das Menue bereit ist. Danach E01 im Disc-Menue "
                  "starten und die Auswahl hier erfassen."),
            font=ultra.body(), text_color=T.C_INK2, anchor="nw", justify="left",
            wraplength=340)
        self._instruction.grid(row=1, column=0, sticky="nsew", padx=T.S_16,
                               pady=(T.S_8, T.S_12))
        self._capture_button = ultra.UltraButton(
            guide, variant="primary", text="E01 jetzt erfassen",
            command=self._capture, height=T.CONTROL_HEIGHT_LG)
        self._begin_button = ultra.UltraButton(
            guide, variant="primary",
            text="Menue sichtbar - Erfassung beginnen",
            command=self._begin_capture, height=T.CONTROL_HEIGHT_LG)
        self._begin_button.grid(row=2, column=0, sticky="ew", padx=T.S_16)
        self._capture_button.grid(row=3, column=0, sticky="ew", padx=T.S_16,
                                  pady=(T.S_8, 0))
        self._retry_button = ultra.UltraButton(
            guide, variant="secondary", text="Versuch neu beginnen",
            command=self._retry, height=T.CONTROL_HEIGHT_MD)
        self._retry_button.grid(row=4, column=0, sticky="ew", padx=T.S_16,
                                pady=(T.S_8, T.S_16))

    def _build_footer(self, parent):
        footer = ctk.CTkFrame(parent, fg_color="transparent")
        footer.grid(row=4, column=0, sticky="ew", padx=T.S_24,
                    pady=(0, T.S_20))
        footer.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            footer,
            text=("Sicherheitsregel: Gespeichert wird nur die komplette, eindeutige "
                  "1:1-Zuordnung aller Kandidaten."),
            font=ultra.caption_font(), text_color=T.C_MUTED, anchor="w"
        ).grid(row=0, column=0, sticky="ew")
        self._close_button = ultra.UltraButton(
            footer, variant="subtle", text="Schliessen", command=self.close,
            width=112)
        self._close_button.grid(row=0, column=1, sticky="e", padx=(T.S_12, 0))

    def _remote_button(self, parent, text, action, row, column, primary=False):
        button = ultra.UltraButton(
            parent, variant="primary" if primary else "secondary", text=text,
            command=lambda value=action: self._navigate(value), width=104,
            height=T.CONTROL_HEIGHT_LG)
        button.grid(row=row, column=column, padx=T.S_4, pady=T.S_4, sticky="ew")
        self._remote_buttons.append(button)

    def _focus_first(self):
        try:
            self._close_button.focus_set()
        except Exception:
            pass

    def _key_navigation(self, event=None):
        try:
            action = navigation_action_for_key(getattr(event, "keysym", ""))
            if action and self._helper_ready and not self._completed:
                self._navigate(action)
                return "break"
        except Exception:
            pass
        return None

    def _center(self):
        try:
            self.update_idletasks()
            parent = self._app
            x = parent.winfo_x() + max(0, (parent.winfo_width() - self.winfo_width()) // 2)
            y = parent.winfo_y() + max(0, (parent.winfo_height() - self.winfo_height()) // 2)
            self.geometry(f"+{x}+{y}")
        except Exception:
            pass

    def _set_phase(self, phase):
        try:
            styles = {
                "starting": ("Startet", T.C_WARN_BG, T.C_WARNING_INK),
                "ready": ("Bereit", T.C_ACCENT_SOFT, T.C_ACCENT_INK),
                "captured": ("Erfasst", T.C_SUCCESS_SOFT, T.C_SUCCESS_INK),
                "complete": ("Gespeichert", T.C_SUCCESS_SOFT, T.C_SUCCESS_INK),
                "error": ("Fehler", T.C_DANGER_SOFT, T.C_DANGER_INK),
            }
            text, surface, ink = styles.get(str(phase), styles["starting"])
            self._phase_chip.configure(text=f"  {text}  ", fg_color=surface,
                                       text_color=ink)
        except Exception:
            pass

    def _set_info(self, severity, title, message):
        try:
            self._info.set_message(
                severity=severity, title=title, message=message,
                dismissible=False)
        except Exception:
            pass

    def _set_controls(self, enabled):
        try:
            self._controls_enabled = bool(enabled)
            base = (self._controls_enabled and not self._completed
                    and not self._closed and not self._failed
                    and not self._validation_pending)
            remote_state = (
                "normal" if base and self._helper_ready
                and not self._baseline_active else "disabled")
            for button in self._remote_buttons:
                button.configure(state=remote_state)
            begin_state = (
                "normal" if base and self._helper_ready and not self._ready
                and not self._baseline_active and self._nav_pending == 0
                else "disabled")
            capture_state = (
                "normal" if base and self._ready and self._nav_pending == 0
                else "disabled")
            self._begin_button.configure(state=begin_state)
            self._capture_button.configure(state=capture_state)
            self._retry_button.configure(state=capture_state)
        except Exception:
            pass

    def _schedule_navigation_poll(self, delay=_NAV_POLL_MS):
        try:
            if not self._closed:
                self._nav_after = self.after(
                    max(20, int(delay)), self._poll_navigation_results)
        except Exception:
            self._nav_after = None

    def _poll_navigation_results(self):
        self._nav_after = None
        try:
            if self._closed:
                return
            failed_action = ""
            for action, ok in self._navigation.drain_results():
                self._nav_pending = max(0, self._nav_pending - 1)
                if not ok:
                    failed_action = action
            self._set_controls(self._controls_enabled)
            if failed_action and not self._failed:
                self._set_info(
                    "warning", "Fernbedienungsaktion abgelehnt",
                    "Der Menuehelfer hat den quittierten Befehl nicht ausgefuehrt.")
            self._schedule_navigation_poll()
        except Exception:
            if not self._closed:
                self._schedule_navigation_poll()

    def _schedule_poll(self, delay=_POLL_MS):
        try:
            if not self._closed and not self._completed and not self._failed:
                self._poll_after = self.after(max(20, int(delay)), self._poll)
        except Exception:
            self._poll_after = None

    def _poll(self):
        self._poll_after = None
        try:
            if self._closed or self._completed:
                return
            status = self._runtime.status()
            state = str(status.get("state", "") or "").casefold()
            if status.get("ok") is True and state == "ready":
                if not self._helper_ready:
                    self._helper_ready = True
                    self._set_phase("ready")
                    self._step_label.configure(
                        text="Disc-Menue sichtbar bestaetigen")
                    self._instruction.configure(
                        text=("1. Mit der Fernbedienung warten, bis das echte "
                              "Disc-Menue sichtbar und ruhig ist.\n\n"
                              "2. Dann Menue sichtbar - Erfassung beginnen "
                              "waehlen. Erst danach zaehlt eine Playlist als E01."))
                    self._set_info(
                        "info", "Menueplayer bereit",
                        "Spaete Startauswahlen werden erst durch Ihre ausdrueckliche "
                        "Freigabe aus der E01-Erfassung ausgeschlossen.")
                    self._set_controls(True)
                self._schedule_poll()
                return
            if state in ("error", "timeout", "stopping", "parent-exited"):
                runtime_error = status.get("error")
                self._fail(
                    (I18N.raw_text(runtime_error) if runtime_error
                     else "Der Menuehelfer wurde beendet."))
                return
            if time.monotonic() - self._started_at >= _START_TIMEOUT_SECONDS:
                self._fail("Das Blu-ray-Menue war nach 30 Sekunden nicht bereit.")
                return
            self._schedule_poll()
        except Exception:
            self._fail("Der Status des Menuehelfers konnte nicht gelesen werden.")

    def _live_context_ok(self) -> bool:
        try:
            if not revalidate_menu_context(self._app, self._context):
                self._fail("Disc, Quelle oder Episodenkandidaten haben sich geaendert.")
                return False
            return True
        except Exception:
            self._fail("Der Disc-Kontext konnte nicht erneut bestaetigt werden.")
            return False

    def _validate_source_async(
            self, continuation, title, message, *, _trace_runtime=None) -> bool:
        """Hash/Trace im Worker; App-/Tk-Zustand nur an den Raendern lesen.

        Mit ``_trace_runtime`` wird genau ein Snapshot strikt zwischen zwei
        Vollfingerprints gelesen. Ohne Runtime bleibt dies die einfache
        Quellpruefung fuer den abschliessenden Commit.
        """
        try:
            if (self._closed or self._completed or self._failed
                    or self._validation_pending
                    or not callable(continuation)):
                return False
            if not menu_context_matches_memory(self._app, self._context):
                self._fail("Disc, Quelle oder Episodenkandidaten haben sich geaendert.")
                return False
            self._validation_pending = True
            self._validation_seq += 1
            sequence = self._validation_seq
            self._validation_started_at = time.monotonic()
            self._validation_continuation = continuation
            self._validation_kind = (
                "trace" if _trace_runtime is not None else "source")
            results = self._validation_results
            disc_root = self._context.disc_root
            candidates = self._context.candidate_ids
            cancel_event = threading.Event()
            self._validation_cancel = cancel_event
            self._set_controls(self._controls_enabled)
            self._set_info("info", title, message)

            if self._validation_kind == "trace":
                worker = _start_guarded_trace_worker(
                    _trace_runtime, disc_root, candidates,
                    self._context.source_fingerprint,
                    sequence, results,
                    name="ultra-menu-trace-check",
                    cancel_event=cancel_event)
            else:
                worker = _start_fingerprint_worker(
                    disc_root, candidates, sequence, results,
                    name="ultra-menu-source-check",
                    cancel_event=cancel_event)
            if worker is None:
                raise RuntimeError("source validation worker did not start")
            self._validation_after = self.after(
                _SOURCE_VALIDATION_POLL_MS,
                self._poll_source_validation)
            return True
        except Exception:
            self._validation_pending = False
            self._validation_continuation = None
            self._validation_kind = ""
            self._fail("Die Blu-ray-Quelle konnte nicht sicher geprueft werden.")
            return False

    def _poll_source_validation(self):
        self._validation_after = None
        try:
            if self._closed or self._completed or self._failed:
                return
            try:
                result = self._validation_results.get_nowait()
            except queue.Empty:
                if (time.monotonic() - self._validation_started_at
                        > _SOURCE_VALIDATION_TIMEOUT_SECONDS):
                    self._validation_pending = False
                    self._validation_continuation = None
                    self._validation_kind = ""
                    self._fail(
                        "Die Blu-ray-Quellpruefung hat das Zeitlimit ueberschritten.")
                    return
                self._validation_after = self.after(
                    _SOURCE_VALIDATION_POLL_MS,
                    self._poll_source_validation)
                return
            if (not isinstance(result, tuple) or not result
                    or type(result[0]) is not int):
                raise RuntimeError("invalid source validation result")
            sequence = result[0]
            if sequence != self._validation_seq:
                self._validation_after = self.after(
                    _SOURCE_VALIDATION_POLL_MS,
                    self._poll_source_validation)
                return
            kind = str(getattr(self, "_validation_kind", "") or "")
            if kind == "trace":
                if len(result) != 5:
                    raise RuntimeError("invalid guarded trace result")
                _sequence, before, evidence, after, finished_at = result
                valid_result = (
                    isinstance(before, str)
                    and before == self._context.source_fingerprint
                    and isinstance(after, str)
                    and after == before
                    and isinstance(evidence, str))
                callback_args = (evidence, after)
            elif kind == "source":
                if len(result) != 3:
                    raise RuntimeError("invalid source fingerprint result")
                _sequence, fingerprint, finished_at = result
                valid_result = (
                    isinstance(fingerprint, str)
                    and bool(fingerprint)
                    and fingerprint == self._context.source_fingerprint)
                callback_args = (fingerprint,)
            else:
                raise RuntimeError("unknown source validation operation")
            continuation = self._validation_continuation
            self._validation_continuation = None
            self._validation_pending = False
            self._validation_cancel = None
            self._validation_kind = ""
            self._set_controls(self._controls_enabled)
            if (not valid_result
                    or time.monotonic() - float(finished_at)
                    > _SOURCE_VALIDATION_MAX_AGE_SECONDS
                    or not menu_context_matches_memory(
                        self._app, self._context)):
                self._fail(
                    "Disc, Quelle oder Episodenkandidaten haben sich geaendert.")
                return
            if not callable(continuation):
                self._fail(
                    "Die Quellpruefung konnte nicht sicher abgeschlossen werden.")
                return
            continuation(*callback_args)
        except Exception:
            self._validation_pending = False
            self._validation_continuation = None
            self._validation_kind = ""
            self._fail("Die Blu-ray-Quelle konnte nicht sicher bestaetigt werden.")

    def _read_trace_async(self, continuation, title, message) -> bool:
        """Liest einen Trace nur innerhalb einer asynchronen A/A-Quellklammer."""
        try:
            return self._validate_source_async(
                continuation, title, message,
                _trace_runtime=self._runtime)
        except Exception:
            self._fail("Der Menue-Trace konnte nicht sicher gelesen werden.")
            return False

    def _trace_context(self) -> dict:
        return {
            "disc_signature": self._context.disc_signature,
            "candidate_ids": self._context.candidate_ids,
            "expected_episode_labels": self._context.episode_labels,
        }

    def _begin_capture(self):
        """Setzt die erste Baseline erst nach ausdruecklicher Nutzerfreigabe."""
        try:
            if (self._closed or self._completed or self._failed
                    or not self._helper_ready or self._ready
                    or self._baseline_active or self._validation_pending):
                return
            if self._nav_pending:
                self._set_info(
                    "warning", "Fernbedienung noch beschaeftigt",
                    "Bitte die quittierten Menuebefehle kurz abwarten.")
                return
            self._read_trace_async(
                self._begin_capture_validated,
                "Blu-ray wird geprueft",
                "Der Menue-Trace wird zwischen zwei frischen Blu-ray-Pruefungen gelesen.")
        except Exception:
            self._fail("Die Startbarriere konnte nicht sicher gesetzt werden.")

    def _begin_capture_validated(self, evidence, _fresh_fingerprint):
        try:
            if (self._closed or self._completed or self._failed
                    or not self._helper_ready or self._ready
                    or self._baseline_active or self._nav_pending):
                return
            parsed = parse_playlist_evidence(evidence)
            if not parsed.valid:
                self._fail("Der Menue-Starttrace ist nicht sicher lesbar.")
                return
            self._baseline_active = True
            self._baseline_evidence = evidence
            self._baseline_playlists = parsed.playlists
            self._baseline_quiet_since = time.monotonic()
            self._baseline_started_at = self._baseline_quiet_since
            self._set_controls(True)
            self._set_info(
                "info", "Startauswahlen werden abgegrenzt",
                "Der komplette Trace muss jetzt kurz unveraendert bleiben.")
            self._baseline_after = self.after(
                _BASELINE_POLL_MS, self._baseline_tick)
        except Exception:
            self._fail("Die Startbarriere konnte nicht sicher gesetzt werden.")

    def _baseline_tick(self):
        self._baseline_after = None
        try:
            if (self._closed or self._completed or self._failed
                    or not self._baseline_active):
                return
            now = time.monotonic()
            if now - self._baseline_started_at > _BASELINE_TIMEOUT_SECONDS:
                self._fail(
                    "Der Menue-Trace wurde nicht ruhig. Bitte die Abfrage neu starten.")
                return
            self._read_trace_async(
                self._baseline_tick_validated,
                "Starttrace wird abgegrenzt",
                "Der aktuelle Trace wird zwischen zwei Blu-ray-Pruefungen gelesen.")
        except Exception:
            self._fail("Die Startbarriere konnte nicht sicher abgeschlossen werden.")

    def _baseline_tick_validated(self, evidence, _fresh_fingerprint):
        try:
            if (self._closed or self._completed or self._failed
                    or not self._baseline_active):
                return
            now = time.monotonic()
            if now - self._baseline_started_at > _BASELINE_TIMEOUT_SECONDS:
                self._fail(
                    "Der Menue-Trace wurde nicht ruhig. Bitte die Abfrage neu starten.")
                return
            parsed = parse_playlist_evidence(evidence)
            if not parsed.valid:
                self._fail("Der Menue-Starttrace ist nicht sicher lesbar.")
                return
            # Jedes neue Trace-Byte verlaengert die Drain-Phase. Dadurch liegt
            # auch eine spaete Startauswahl vollstaendig im Baseline-Prefix.
            if evidence != self._baseline_evidence:
                self._baseline_evidence = evidence
                self._baseline_playlists = parsed.playlists
                self._baseline_quiet_since = now
            if not trace_baseline_is_quiet(
                    self._baseline_evidence, evidence,
                    now - self._baseline_quiet_since):
                self._baseline_after = self.after(
                    _BASELINE_POLL_MS, self._baseline_tick)
                return
            token = create_user_start_checkpoint(
                self._trace, self._baseline_evidence, self._context)
            if token is None:
                self._fail("Der ruhige Trace-Startpunkt konnte nicht gebunden werden.")
                return
            self._baseline_active = False
            self._ready = True
            if not self._activate_attempt(token):
                self._fail("Die erste Erfassung konnte nicht aktiviert werden.")
        except Exception:
            self._fail("Die Startbarriere konnte nicht sicher abgeschlossen werden.")

    def _activate_attempt(self, token, announce=True):
        try:
            if (self._closed or self._completed or self._failed
                    or token is None):
                return False
            self._checkpoint = token
            self._set_phase("ready")
            self._step_label.configure(
                text=f"Schritt {self._episode} von {len(self._context.episode_labels)} · E{self._episode:02d}")
            self._instruction.configure(
                text=(f"1. Mit der Fernbedienung im Disc-Menue E{self._episode:02d} "
                      "starten.\n\n2. Kurz warten, bis die Folge laeuft.\n\n"
                      f"3. Dann E{self._episode:02d} jetzt erfassen waehlen."))
            self._capture_button.configure(
                text=f"E{self._episode:02d} jetzt erfassen")
            if announce:
                self._set_info(
                    "info", f"E{self._episode:02d} ist bereit",
                    "Nur die nach diesem Startpunkt neu ausgewaehlte Playlist wird gewertet.")
            self._set_controls(True)
            return True
        except Exception:
            return False

    def _prepare_attempt(self, announce=True, ambiguous=False):
        try:
            self._transition_after = None
            if (self._closed or self._completed or self._failed
                    or not self._ready or self._validation_pending):
                return False
            if not menu_context_matches_memory(self._app, self._context):
                self._fail(
                    "Disc, Quelle oder Episodenkandidaten haben sich geaendert.")
                return False
            return self._read_trace_async(
                lambda evidence, fingerprint: self._prepare_attempt_validated(
                    evidence, fingerprint, announce=announce,
                    ambiguous=ambiguous),
                "Trace-Startpunkt wird geprueft",
                "Der neue Startpunkt wird zwischen zwei Blu-ray-Pruefungen gelesen.")
        except Exception:
            self._fail("Der naechste Erfassungsversuch konnte nicht vorbereitet werden.")
            return False

    def _prepare_attempt_validated(
            self, evidence, _fresh_fingerprint, *, announce=True,
            ambiguous=False):
        try:
            if (self._closed or self._completed or self._failed
                    or not self._ready):
                return False
            token = self._trace.checkpoint(evidence, **self._trace_context())
            if token is None:
                self._fail("Der Trace-Startpunkt konnte nicht sicher gebunden werden.")
                return False
            activated = self._activate_attempt(token, announce=announce)
            if activated and ambiguous:
                self._set_info(
                    "warning", f"E{self._episode:02d} nicht eindeutig",
                    "Keine einzelne neue Kandidaten-Playlist erkannt. Der Versuch "
                    "wurde verworfen; bitte zum Menue zurueckkehren und dieselbe "
                    "Folge erneut starten.")
            return activated
        except Exception:
            self._fail("Der naechste Erfassungsversuch konnte nicht vorbereitet werden.")
            return False

    def _navigate(self, action):
        try:
            # Navigation mutiert keine Reihenfolgedaten. Die starke Disc-
            # Revalidierung bleibt an Start/Record/Finalize; damit blockiert
            # ein Tastendruck den Tk-Thread nicht durch Disc-I/O oder ACK-Wait.
            if (not self._helper_ready or self._completed or self._closed
                    or self._failed or self._baseline_active
                    or self._validation_pending):
                return
            if not menu_source_available(self._app, self._context):
                self._fail("Die Blu-ray-Quelle ist nicht mehr verfuegbar.")
                return
            if not self._navigation.submit(action):
                self._set_info(
                    "warning", "Befehl nicht gesendet",
                    "Die geordnete Fernbedienungswarteschlange ist belegt.")
                return
            self._nav_pending += 1
            self._set_controls(self._controls_enabled)
        except Exception:
            self._set_info("warning", "Navigation fehlgeschlagen",
                           "Die Aktion konnte nicht sicher gesendet werden.")

    def _capture(self):
        try:
            if (not self._ready or self._completed or self._checkpoint is None
                    or self._validation_pending):
                return
            if self._nav_pending:
                self._set_info(
                    "warning", "Fernbedienung noch beschaeftigt",
                    "Vor dem Erfassen muessen alle Menuebefehle quittiert sein.")
                return
            self._read_trace_async(
                self._capture_validated,
                "Folgenauswahl wird geprueft",
                "Der Auswahl-Trace wird zwischen zwei Blu-ray-Pruefungen gelesen.")
        except Exception:
            self._fail("Die Folge konnte nicht sicher erfasst werden.")

    def _capture_validated(self, evidence, _fresh_fingerprint):
        try:
            if (not self._ready or self._completed or self._failed
                    or self._closed or self._checkpoint is None
                    or self._nav_pending):
                return
            self._set_controls(False)
            checkpoint = self._checkpoint
            self._checkpoint = None
            if not self._trace.record(
                    self._episode, evidence, checkpoint, **self._trace_context()):
                # Der alte Checkpoint ist laut Core-Vertrag verbraucht. Zuerst
                # einen frischen binden, danach die Warnung sichtbar setzen.
                self._prepare_attempt(announce=False, ambiguous=True)
                return

            captured = self._episode
            self._episode += 1
            self._render_mapping()
            self._set_phase("captured")
            self._set_info(
                "success", f"E{captured:02d} eindeutig erfasst",
                "Die Playlist ist gebunden und wird fuer keine andere Folge erneut akzeptiert.")
            if self._trace.is_complete:
                self._finish()
                return
            self._transition_after = self.after(500, self._prepare_attempt)
        except Exception:
            self._fail("Die Folge konnte nicht sicher erfasst werden.")

    def _retry(self):
        try:
            if self._completed or self._failed or self._nav_pending:
                return
            if not menu_context_matches_memory(self._app, self._context):
                self._fail(
                    "Disc, Quelle oder Episodenkandidaten haben sich geaendert.")
                return
            if self._checkpoint is not None:
                self._trace.cancel_checkpoint(self._checkpoint)
            self._checkpoint = None
            self._prepare_attempt()
        except Exception:
            self._fail("Der Erfassungsversuch konnte nicht neu gestartet werden.")

    def _render_mapping(self):
        try:
            mapping = self._trace.mapping
            total = len(self._context.episode_labels)
            count = len(mapping)
            self._progress.set(count / total if total else 0)
            self._count_label.configure(text=f"{count} / {total} erfasst")
            text = "  ·  ".join(
                f"E{episode:02d} = {mapping[episode]:05d}.mpls"
                for episode in sorted(mapping))
            self._mapping_label.configure(text=text or "Noch keine Folge erfasst")
        except Exception:
            pass

    def _finish(self):
        try:
            if self._validation_pending:
                return
            self._validate_source_async(
                self._finish_validated,
                "Zuordnung wird abschliessend geprueft",
                "Vor dem Speichern wird die komplette Blu-ray-Bindung erneut gelesen.")
        except Exception:
            self._fail("Die Menuezuordnung konnte nicht abgeschlossen werden.")

    def _finish_validated(self, fresh_fingerprint):
        try:
            if self._closed or self._completed or self._failed:
                return
            order = self._trace.finalize(**self._trace_context())
            if order is None or not commit_menu_order(
                    self._app, self._context, order,
                    _fresh_source_fingerprint=fresh_fingerprint):
                self._fail(
                    "Die vollstaendige Zuordnung konnte nicht atomar gespeichert werden. "
                    "Die Reihenfolge wurde nicht gesperrt.")
                return
            self._completed = True
            self._set_controls(False)
            self._set_phase("complete")
            self._step_label.configure(text="Alle Folgen eindeutig zugeordnet")
            self._instruction.configure(
                text="Die Reihenfolge wurde menschlich bestaetigt, gespeichert und gesperrt.")
            self._set_info(
                "success", "Reihenfolge gespeichert",
                "Die komplette 1:1-Zuordnung wird beim naechsten Einlesen dieser Disc wiederverwendet.")
            self._stop_helper_async(timeout=2.0)
        except Exception:
            self._fail("Die Menuezuordnung konnte nicht abgeschlossen werden.")

    def _cancel_callbacks(self):
        try:
            self._validation_seq += 1
            cancel_event = self._validation_cancel
            self._validation_cancel = None
            if cancel_event is not None:
                cancel_event.set()
            self._validation_pending = False
            self._validation_continuation = None
            self._validation_kind = ""
            for name in ("_poll_after", "_nav_after", "_baseline_after",
                         "_transition_after", "_validation_after"):
                callback = getattr(self, name, None)
                setattr(self, name, None)
                if callback is not None:
                    try:
                        self.after_cancel(callback)
                    except Exception:
                        pass
        except Exception:
            pass

    def _stop_helper_async(self, timeout=2.0):
        try:
            if self._stop_started:
                return
            self._stop_started = True
            self._navigation.close()
            stop_runtime_async(self._runtime, timeout=timeout)
        except Exception:
            pass

    def _fail(self, message):
        try:
            if self._closed or self._failed:
                return
            self._failed = True
            self._baseline_active = False
            self._ready = False
            # Besonders wichtig nach einem erfolgreichen Zwischenschritt: der
            # 500-ms-Uebergang darf einen fehlgeschlagenen Dialog nie erneut
            # in den Ready-Zustand versetzen.
            self._cancel_callbacks()
            self._set_controls(False)
            self._set_phase("error")
            self._set_info(
                "error", "Menueabfrage gestoppt",
                message or "Unbekannter Fehler.")
            if self._checkpoint is not None:
                self._trace.cancel_checkpoint(self._checkpoint)
            self._checkpoint = None
            self._stop_helper_async(timeout=1.5)
        except Exception:
            pass

    def close(self):
        # Bei unbekanntem Zustand oder einer nicht darstellbaren Rueckfrage
        # bleibt der Dialog offen. Eine Teilzuordnung wird nie still verworfen.
        try:
            if self._closed:
                return
            mapping = self._trace.mapping
            confirm = should_confirm_partial_close(mapping, self._completed)
        except Exception:
            return
        if confirm:
            try:
                discard = messagebox.askyesno(
                    "Teilzuordnung verwerfen?",
                    (f"{len(mapping)} Folge(n) wurden bereits erfasst, aber noch "
                     "nicht gespeichert. Soll die Menueabfrage wirklich geschlossen "
                     "und diese Teilzuordnung verworfen werden?"),
                    parent=self)
                if discard is not True:
                    return
            except Exception:
                return
        try:
            self._closed = True
            self._cancel_callbacks()
            if self._checkpoint is not None:
                try:
                    self._trace.cancel_checkpoint(self._checkpoint)
                except Exception:
                    pass
            self._checkpoint = None
            self._stop_helper_async(timeout=2.0)
            try:
                if getattr(self._app, "_virtual_menu_dialog", None) is self:
                    setattr(self._app, "_virtual_menu_dialog", None)
            except Exception:
                pass
            try:
                self.grab_release()
            except Exception:
                pass
            self.destroy()
        except Exception:
            # Nach bestaetigtem Verwerfen (oder ohne Teilstand) darf ein
            # defektes Tk-Kindfenster best-effort geschlossen werden.
            try:
                self.destroy()
            except Exception:
                pass

    def shutdown_for_parent_exit(self):
        """Prompt-freies, nicht blockierendes Aufraeumen beim App-Beenden."""
        try:
            if self._closed:
                self._stop_helper_async(timeout=0.5)
                return
            self._closed = True
            self._cancel_callbacks()
            if self._checkpoint is not None:
                try:
                    self._trace.cancel_checkpoint(self._checkpoint)
                except Exception:
                    pass
            self._checkpoint = None
            self._stop_helper_async(timeout=0.5)
            try:
                if getattr(self._app, "_virtual_menu_dialog", None) is self:
                    setattr(self._app, "_virtual_menu_dialog", None)
            except Exception:
                pass
            try:
                self.grab_release()
            except Exception:
                pass
            try:
                self.destroy()
            except Exception:
                pass
        except Exception:
            pass


def open_virtual_menu_dialog(app):
    """Startet genau eine sichtbare, asynchrone Menue-Quellpruefung."""
    dialog = None
    try:
        existing = getattr(app, "_virtual_menu_dialog", None)
        if existing is not None and bool(existing.winfo_exists()):
            existing.lift()
            existing.focus_force()
            return existing

        request, reason = _collect_with_reason(app)
        if request is None:
            messagebox.showwarning("Virtuelle Menueabfrage", reason, parent=app)
            return None
        dialog = VirtualMenuOpeningDialog(app, request)
        setattr(app, "_virtual_menu_dialog", dialog)
        return dialog
    except Exception:
        if dialog is not None:
            try:
                dialog.shutdown_for_parent_exit()
            except Exception:
                pass
        try:
            messagebox.showerror(
                "Virtuelle Menueabfrage",
                "Die Menueabfrage konnte nicht sicher gestartet werden.", parent=app)
        except Exception:
            pass
        return None


__all__ = [
    "VirtualMenuContext",
    "VirtualMenuDialog",
    "VirtualMenuOpeningDialog",
    "SerialNavigationWorker",
    "collect_menu_context",
    "commit_menu_order",
    "create_user_start_checkpoint",
    "menu_context_matches_memory",
    "menu_source_available",
    "navigation_action_for_key",
    "open_virtual_menu_dialog",
    "read_trace_evidence",
    "resolve_bluray_source",
    "revalidate_menu_context",
    "should_confirm_partial_close",
    "stop_runtime_async",
    "trace_baseline_is_quiet",
]
