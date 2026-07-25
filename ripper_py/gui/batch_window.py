# gui/batch_window.py  –  Batch-Modus / Warteschlange (Ultra-Design)
#
# BatchPanel: einbettbares Warteschlangen-Panel (CTkFrame) – wird im
# Hauptfenster als View „Warteschlange" angezeigt.
# BatchWindow: duennes Toplevel um das Panel (Kompatibilitaet, falls die
# Warteschlange als eigenes Fenster gebraucht wird).
import threading
import math
from pathlib import Path
from dataclasses import dataclass
from . import localized_ctk as ctk
from . import localized_tk as tk

from ..core.engine  import RipEngine, RipJob, RipProgress
from ..core.config import load_progress
from . import ultra
from . import theme as T
from . import i18n as I18N


@dataclass
class BatchEntry:
    job:        RipJob
    label:      str
    status:     str = "Wartend"     # Wartend | Läuft | Fertig | Fehler
    progress:   float = 0.0
    phase:      str = ""
    error:      str = ""
    out_path:   Path | None = None


class BatchPanel(ctk.CTkFrame):
    """
    Warteschlange für mehrere Rips – als einbettbares Panel.
    Verwaltet eine EIGENE Engine-Queue (Callbacks des Hauptfensters bleiben unberuehrt).
    """

    def __init__(self, parent, engine: RipEngine, on_change=None):
        super().__init__(parent, fg_color="transparent")

        self._engine   = engine
        self._queue:   list[BatchEntry] = []
        self._running  = False
        self._current: BatchEntry | None = None
        self._lock     = threading.Lock()
        self._on_change = on_change          # informiert z.B. den Sidebar-Badge
        self._log_lines: list[tuple[str, str]] = []

        self._build_ui()
        I18N.register_refresher(self)
        self._refresh_loop()

    # ── UI ───────────────────────────────────────────────────────────────────

    def _build_ui(self):
        # Toolbar
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.pack(fill="x", pady=(0, 8))

        ultra.primary_button(toolbar, "▶  Alle starten", self._start_all,
                            width=140).pack(side="left", padx=(0, 6))
        ultra.ghost_button(toolbar, "⏸  Pause", self._pause,
                          width=100).pack(side="left", padx=(0, 6))
        ultra.danger_button(toolbar, "■  Abbrechen", self._stop,
                           width=124).pack(side="left", padx=(0, 6))
        ultra.UltraButton(
            toolbar, variant="subtle", text="Auswahl entfernen",
            command=self._remove_selected, width=148,
            text_color=T.C_DANGER_INK).pack(side="left")
        ultra.ghost_button(toolbar, "⬇", lambda: self._move(1),
                          width=40).pack(side="right")
        ultra.ghost_button(toolbar, "⬆", lambda: self._move(-1),
                          width=40).pack(side="right", padx=(0, 4))

        # Status + Fortschritt aktueller Job
        self._lbl_status = ctk.CTkLabel(self, text="Bereit – keine Jobs in Warteschlange",
                                        anchor="w", font=ultra.ui(12),
                                        text_color=T.C_INK2)
        self._lbl_status.pack(fill="x", pady=(0, 4))

        self._pbar = ctk.CTkProgressBar(self, height=8, corner_radius=99,
                                        progress_color=T.C_ACCENT,
                                        fg_color=T.C_BORDER_SOFT)
        self._pbar.pack(fill="x", pady=(0, 10))
        self._pbar.set(0)

        # Queue-Tabelle (Karte)
        frame = ultra.card(self)
        frame.pack(fill="both", expand=True)

        cols = ("Nr", "Name", "Status", "Fortschritt", "Ausgabe")
        self._tree_frame = tk.Frame(frame, bg=T.pick(T.C_CARD))
        self._tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        vsb = tk.Scrollbar(self._tree_frame, orient="vertical")
        vsb.pack(side="right", fill="y")

        import tkinter.ttk as ttk
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass

        self._tv = ttk.Treeview(self._tree_frame, columns=cols,
                                show="headings", yscrollcommand=vsb.set,
                                style="Batch.Treeview")
        self.apply_theme()   # Styles + Zeilenfarben passend zum Modus
        self._tv.pack(fill="both", expand=True)
        vsb.config(command=self._tv.yview)

        widths = {"Nr": 44, "Name": 260, "Status": 90, "Fortschritt": 100, "Ausgabe": 280}
        for c in cols:
            self._tv.heading(c, text=I18N.translate_text(c))
            self._tv.column(c, width=widths.get(c, 100), anchor="w")

        # Log-Bereich
        lg = ultra.card(self)
        lg.pack(fill="x", pady=(10, 0))
        ultra.section_label(lg, "Log").pack(anchor="w", padx=12, pady=(8, 0))
        self._log = ctk.CTkTextbox(lg, height=92, fg_color="transparent",
                                   text_color=T.C_INK2,
                                   font=ultra.mono(10))
        self._log.pack(fill="x", padx=8, pady=(0, 8))

    def apply_theme(self):
        """Faerbt die ttk-Tabelle passend zum aktuellen Hell/Dunkel-Modus.
        (ttk/tk verstehen keine CTk-Farbtupel – daher T.pick().)"""
        import tkinter.ttk as ttk
        style = ttk.Style()
        style.configure("Batch.Treeview",
                        background=T.pick(T.C_CARD), foreground=T.pick(T.C_INK),
                        fieldbackground=T.pick(T.C_CARD), rowheight=36,
                        borderwidth=0, font=(T.FONT_UI, T.TYPE_CAPTION))
        style.configure("Batch.Treeview.Heading",
                        background=T.pick(T.C_SIDEBAR),
                        foreground=T.pick(T.C_INK2),
                        borderwidth=0, font=(T.FONT_UI, 9, "bold"))
        style.map("Batch.Treeview",
                  background=[("selected", T.pick(T.C_ACCENT_SOFT))],
                  foreground=[("selected", T.pick(T.C_ACCENT_INK))])
        try:
            self._tree_frame.configure(bg=T.pick(T.C_CARD))
        except Exception:
            pass
        # Zeilen-Farben (warm, hell wie dunkel lesbar)
        self._tv.tag_configure("running", background=T.pick(T.C_ACCENT_SOFT),
                               foreground=T.pick(T.C_ACCENT_INK))
        self._tv.tag_configure("done",    background=T.pick(T.C_SUCCESS_SOFT),
                               foreground=T.pick(T.C_INK))
        self._tv.tag_configure("error",
                               background=T.pick(("#F6DED8", "#4A2A24")),
                               foreground=T.pick(T.C_DANGER_INK))
        self._tv.tag_configure("waiting", background=T.pick(T.C_CARD),
                               foreground=T.pick(T.C_INK))

    # ── Queue-Management ──────────────────────────────────────────────────────

    def add_job(self, job: RipJob, label: str) -> BatchEntry:
        """Fügt Job zur Warteschlange hinzu."""
        with self._lock:
            if not isinstance(job, RipJob):
                raise ValueError("Ungueltiger Rip-Auftrag")
            # Beim Queueing neu erfassen: zwischen GUI-Jobbau und Klick kann
            # das Ziel belegt worden sein. Batch ersetzt grundsaetzlich nichts.
            if not job.capture_output_expectation():
                raise ValueError("Ausgabeziel konnte nicht sicher geprueft werden")
            if job.output_expected_state != "absent":
                raise ValueError(
                    "Ausgabedatei existiert bereits; Batch ueberschreibt keine Ziele")
            target_key = str(job.output_expected_path or "")
            if not target_key:
                raise ValueError("Ungueltiger Ausgabepfad")
            if any(str(getattr(e.job, "output_expected_path", "") or "")
                   == target_key for e in self._queue):
                raise ValueError(
                    "Dieses Ausgabeziel ist bereits in der Warteschlange")
            entry = BatchEntry(job=job, label=str(label or job.output_path.name))
            self._queue.append(entry)
        self._refresh_ui()
        return entry

    def queue_count(self) -> int:
        with self._lock:
            return len(self._queue)

    def _remove_selected(self):
        sel = self._tv.selection()
        if not sel:
            return
        with self._lock:
            to_remove = []
            for iid in sel:
                idx = self._tv.index(iid)
                if 0 <= idx < len(self._queue):
                    e = self._queue[idx]
                    if e.status not in ("Läuft",):
                        to_remove.append(e)
            for e in to_remove:
                self._queue.remove(e)
        self._refresh_ui()

    def _move(self, direction: int):
        """Job in der Warteschlange nach oben/unten verschieben."""
        sel = self._tv.selection()
        if not sel:
            return
        with self._lock:
            idx = self._tv.index(sel[0])
            new_idx = idx + direction
            if 0 <= new_idx < len(self._queue):
                self._queue[idx], self._queue[new_idx] = (
                    self._queue[new_idx], self._queue[idx])
        self._refresh_ui()

    # ── Start/Stopp ───────────────────────────────────────────────────────────

    def _start_all(self):
        if self._running:
            return
        self._running = True
        threading.Thread(target=self._run_queue, daemon=True).start()

    def _pause(self):
        self._running = False

    def _stop(self):
        self._running = False
        self._engine.stop()
        if self._current:
            self._current.status = "Fehler"
            self._current.error  = "Manuell abgebrochen"

    def is_running(self) -> bool:
        return self._running

    def _run_queue(self):
        while self._running:
            with self._lock:
                next_e = next((e for e in self._queue if e.status == "Wartend"), None)

            if not next_e:
                self._running = False
                self.after(0, lambda: self._lbl_status.configure(
                    text="Alle Jobs abgeschlossen!",
                    text_color=T.C_SUCCESS_INK))
                break

            self._current = next_e
            next_e.status = "Läuft"
            self.after(0, self._refresh_ui)
            self._log_line(f"Starte: {next_e.label}")

            # Engine direkt synchron aufrufen (Wrapper)
            done_event = threading.Event()
            result_holder = [False, ""]

            def _on_done(ok, err, path):
                result_holder[0] = ok
                result_holder[1] = err
                if path:
                    next_e.out_path = path
                done_event.set()

            def _on_prog(p: RipProgress):
                try:
                    raw_percent = getattr(p, "percent", 0.0)
                    percent = (
                        float(raw_percent)
                        if (not isinstance(raw_percent, bool)
                            and isinstance(raw_percent, (int, float))
                            and math.isfinite(float(raw_percent)))
                        else 0.0)
                    percent = max(0.0, min(100.0, percent))
                    phase = str(
                        getattr(p, "phase", "") or "").strip()[:160]
                except Exception:
                    percent, phase = 0.0, ""
                next_e.progress = percent
                next_e.phase = phase
                label = str(next_e.label or "Aktueller Auftrag")

                def _render_progress(
                        entry=next_e, value=percent,
                        phase_text=phase, job_label=label):
                    try:
                        if self._current is not entry:
                            return
                        self._pbar.set(value / 100.0)
                        active_phase = phase_text or "Wird verarbeitet"
                        self._lbl_status.configure(
                            text=I18N.localized_text(
                                I18N.raw_text(job_label),
                                I18N.raw_text(" · "),
                                I18N.reviewed_text_or_raw(active_phase),
                                I18N.raw_text(
                                    f" · {value:.0f} %")),
                            text_color=T.C_INK2)
                    except Exception:
                        pass

                self.after(0, _render_progress)

            # Engine-Callbacks patchen
            self._engine.on_progress = _on_prog
            self._engine.on_done     = _on_done
            ffmpeg = str(getattr(self._engine, "ffmpeg", "") or "").strip()
            if not ffmpeg or not Path(ffmpeg).is_file():
                result_holder[0] = False
                result_holder[1] = (
                    "ffmpeg fehlt: sicherer Paket-Vollscan nicht moeglich")
                done_event.set()
            elif not self._engine.start(next_e.job):
                result_holder[0] = False
                result_holder[1] = ("Rip-Start abgelehnt: vorheriger Auftrag "
                                    "wird noch beendet")
                done_event.set()

            done_event.wait()   # Warten bis Job fertig

            if result_holder[0]:
                next_e.status = "Fertig"
                self._log_line(f"Fertig: {next_e.label}")
                recovery_pending = False
            else:
                next_e.status = "Fehler"
                next_e.error  = result_holder[1]
                self._log_line(f"Fehler bei {next_e.label}: {result_holder[1][:80]}")
                try:
                    recovery_pending = bool(load_progress())
                except Exception:
                    # Ein nicht lesbarer Journalzustand ist ebenfalls kein
                    # sicherer Ausgangspunkt fuer den naechsten Auftrag.
                    recovery_pending = True

            self._current = None
            self.after(0, self._refresh_ui)
            if recovery_pending:
                self._running = False
                self._log_line(
                    "Warteschlange angehalten: Crash-Recovery des letzten "
                    "Auftrags zuerst abschliessen.")
                self.after(0, lambda: self._lbl_status.configure(
                    text="Angehalten – Crash-Recovery erforderlich",
                    text_color=T.C_WARN_TX))
                break

    # ── UI-Refresh ────────────────────────────────────────────────────────────

    def _refresh_ui(self):
        self._tv.delete(*self._tv.get_children())
        with self._lock:
            for i, e in enumerate(self._queue, 1):
                pct  = f"{e.progress:.0f}%"
                tags = {"Läuft": "running", "Fertig": "done",
                        "Fehler": "error"}.get(e.status, "waiting")
                out  = str(e.out_path.name) if e.out_path else ""
                self._tv.insert("", "end",
                                values=(
                                    i, e.label,
                                    I18N.translate_text(e.status), pct, out),
                                tags=(tags,))
        total  = len(self._queue)
        done   = sum(1 for e in self._queue if e.status in ("Fertig", "Fehler"))
        errors = sum(1 for e in self._queue if e.status == "Fehler")
        current = self._current
        if current is not None and current.status == "Läuft":
            phase = str(current.phase or "Wird verarbeitet")
            self._lbl_status.configure(
                text=I18N.localized_text(
                    I18N.raw_text(current.label),
                    I18N.raw_text(" · "),
                    I18N.reviewed_text_or_raw(phase),
                    I18N.raw_text(
                        f" · {current.progress:.0f} %")),
                text_color=T.C_INK2)
        else:
            self._lbl_status.configure(
                text=f"Jobs: {total}  |  Fertig: {done}  |  Fehler: {errors}",
                text_color=T.C_INK2)
        if self._on_change:
            try:
                self._on_change()
            except Exception:
                pass

    def _refresh_loop(self):
        """Alle 500ms UI aktualisieren (für laufende Fortschrittsanzeige)."""
        if self._current:
            self._refresh_ui()
        self.after(500, self._refresh_loop)

    def _log_line(self, msg: str):
        def _do():
            try:
                import datetime
                ts = datetime.datetime.now().strftime("%H:%M:%S")
                self._log_lines.append((ts, str(msg)))
                if len(self._log_lines) > 2000:
                    del self._log_lines[:500]
                self._log.configure(state="normal")
                self._log.insert(
                    "end", f"[{ts}] {I18N.translate_text(msg)}\n")
                self._log.see("end")
                self._log.configure(state="disabled")
            except BaseException:
                pass
        self.after(0, _do)

    def _render_log(self):
        """Render canonical queue messages in the current UI language."""
        try:
            self._log.configure(state="normal")
            self._log.delete("1.0", "end")
            for ts, message in self._log_lines:
                self._log.insert(
                    "end",
                    f"[{ts}] {I18N.translate_text(message)}\n")
            self._log.see("end")
            self._log.configure(state="disabled")
        except BaseException:
            pass

    def _refresh_language(self):
        """Refresh native ttk headings and canonical status presentation."""
        try:
            for column in ("Nr", "Name", "Status", "Fortschritt", "Ausgabe"):
                self._tv.heading(
                    column, text=I18N.translate_text(column))
            self._refresh_ui()
            self._render_log()
        except BaseException:
            pass

    def destroy(self):
        I18N.unregister_refresher(self)
        try:
            return super().destroy()
        except BaseException:
            return None

    def shutdown_guard(self) -> bool:
        """True = darf geschlossen werden (fragt bei laufendem Batch nach)."""
        if self._running:
            import tkinter.messagebox as mb
            if not mb.askyesno("Schließen", "Batch läuft noch. Trotzdem schließen?"):
                return False
            self._running = False
            self._engine.stop()
        return True


class BatchWindow(ctk.CTkToplevel):
    """Kompatibilitaets-Wrapper: Warteschlange als eigenes Fenster."""

    def __init__(self, parent, engine: RipEngine):
        super().__init__(parent)
        self.title("Batch-Modus – Warteschlange")
        self.geometry("820x560")
        self.configure(fg_color=T.C_PAPER)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Escape>", lambda _event: self._on_close())
        self.panel = BatchPanel(self, engine)
        self.panel.pack(fill="both", expand=True, padx=14, pady=14)

    # Weiterleitungen (alte Aufrufer nutzten diese direkt am Fenster)
    def add_job(self, job: RipJob, label: str) -> BatchEntry:
        return self.panel.add_job(job, label)

    def _on_close(self):
        if self.panel.shutdown_guard():
            self.destroy()
