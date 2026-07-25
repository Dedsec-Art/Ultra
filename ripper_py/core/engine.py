# core/engine.py  –  Rip-Engine (MakeMKV + mkvmerge + Nachbearbeitung)
import os
import re
import queue
import time
import shutil
import threading
import subprocess
import tempfile
import stat
import uuid
import secrets
from pathlib import Path
from datetime import datetime
from typing import Callable

from .parser  import TitleInfo, StreamInfo, parse_scan_output
from .settings import write_settings, backup_settings, restore_settings
from .utils    import format_size, format_secs, check_disk_space
from .config   import (save_progress, load_progress_state, clear_progress,
                       append_history, log_error)
from .metadata import add_stats_tags
from .makemkv_log import (new_cursor, read_incremental_lines,
                          cursor_caught_up, read_log_tail)
from .recovery import current_process_start_token
from .source_binding import (normalize_bdmv_root, normalize_dvd_root,
                             iso_source_fingerprint,
                             bdmv_source_fingerprint,
                             dvd_source_fingerprint)


RIP_RETRY_COUNT = 3   # Automatisch 3x wiederholen bei Fehler


# Sprachcode-Normalisierung (deu/ger/de -> ger usw.) fuer robustes Spur-Matching
_LANG_EQUIV = {
    "deu": "ger", "ger": "ger", "de": "ger", "german": "ger",
    "fra": "fre", "fre": "fre", "fr": "fre", "french": "fre",
    "spa": "spa", "esp": "spa", "es": "spa", "spanish": "spa",
    "eng": "eng", "en": "eng", "english": "eng",
    "ita": "ita", "it": "ita", "italian": "ita",
    "jpn": "jpn", "ja": "jpn", "japanese": "jpn",
}


def _norm_lang(l: str) -> str:
    try:
        if not isinstance(l, str):
            return ""
        l = l.strip().lower()
        return _LANG_EQUIV.get(l, l)
    except Exception:
        return ""


def _pick_tracks(tracks, sel_langs, sel_indices):
    """
    Waehlt aus den Spuren der extrahierten MKV die gewuenschten aus.
    tracks      : Liste (track_id, sprachcode) in Datei-Reihenfolge
    sel_langs   : Sprachen der in der GUI gewaehlten Spuren
    sel_indices : Positionen der Auswahl (Fallback)
    POSITION zuerst = exakt deine Haekchen-Auswahl (wenn MakeMKV alle Spuren
    geliefert hat). Nur wenn dabei gewaehlte Spuren fehlen (Teil-Extraktion bei
    Seamless-Branching), wird ueber die SPRACHE gerettet.
    """
    try:
        clean_tracks = []
        seen_ids = set()
        for item in (tracks or []):
            if not isinstance(item, (list, tuple)) or len(item) < 2:
                continue
            tid, lang = item[0], item[1]
            if isinstance(tid, bool) or not isinstance(tid, int) or tid in seen_ids:
                continue
            seen_ids.add(tid)
            clean_tracks.append((tid, lang))

        indices = []
        for raw in (sel_indices or []):
            if isinstance(raw, bool) or not isinstance(raw, int):
                continue
            indices.append(raw)
        if len(set(indices)) != len(indices):
            indices = []

        by_pos = [clean_tracks[i][0] for i in indices
                  if 0 <= i < len(clean_tracks)]
        if by_pos and len(by_pos) == len(indices):
            return by_pos   # alle gewaehlten Positionen vorhanden -> exakt
        try:
            wanted = {_norm_lang(x) for x in (sel_langs or [])
                      if isinstance(x, str)}
        except Exception:
            wanted = set()
        if wanted:
            keep = [tid for (tid, lang) in clean_tracks
                    if _norm_lang(lang) in wanted]
            if keep:
                return keep
        return by_pos
    except Exception:
        return []


def _output_path_key(path) -> str:
    """Kanonischer Vergleichsschluessel fuer ein Ausgabeziel. Wirft nie."""
    try:
        p = Path(path).expanduser().resolve(strict=False)
        return os.path.normcase(os.path.normpath(str(p)))
    except Exception:
        return ""


def _output_target_snapshot(path) -> tuple[str, tuple | None]:
    """Liest Zustand und stabile Identitaet eines Zielpfads. Wirft nie.

    ``absent`` ist eine belastbare Nicht-Existenz-Aussage. Alle anderen
    Abfragefehler werden als ``unknown`` behandelt und dadurch fail-closed
    abgelehnt. Symlinks, Verzeichnisse und sonstige Nicht-Dateien sind kein
    gueltiges MKV-Ziel.
    """
    try:
        st = os.stat(str(Path(path)), follow_symlinks=False)
    except FileNotFoundError:
        return "absent", None
    except Exception:
        return "unknown", None
    try:
        if not stat.S_ISREG(st.st_mode):
            return "other", None
        # st_dev/st_ino bilden unter NTFS Volume + File-ID ab. Groesse und
        # mtime erkennen zusaetzlich eine In-Place-Aenderung derselben Datei.
        identity = (
            int(getattr(st, "st_dev", 0)),
            int(getattr(st, "st_ino", 0)),
            int(getattr(st, "st_size", -1)),
            int(getattr(st, "st_mtime_ns", 0)),
        )
        return "file", identity
    except Exception:
        return "unknown", None


class RipJob:
    """Beschreibt einen einzelnen Rip-Auftrag."""
    def __init__(self):
        self.disc_index:   int   = 0
        self.title_id:     int   = 0
        self._output_path: Path  = Path()
        self.output_expected_path: str = ""
        self.output_expected_state: str = "unset"
        self.output_expected_identity: tuple | None = None
        self.output_overwrite_confirmed: bool = False
        self.audio_sids:   list  = []   # Stream-IDs die ausgewählt wurden (Info/Anzeige)
        self.sub_sids:     list  = []
        # POSITIONEN der Auswahl in der (nach sid sortierten) Audio-/Untertitel-Liste.
        # Diese werden beim Remux auf die echten mkvmerge-Track-IDs der extrahierten
        # MKV gemappt - das ist zuverlaessig, anders als die rohen Scan-IDs.
        self.audio_indices: list = []
        self.sub_indices:   list = []
        # Sprachen der gewaehlten Spuren - fuer robuste Zuordnung beim Remux
        # (matcht ueber Sprache statt Position, falls MakeMKV weniger Spuren liefert).
        self.audio_langs:  list = []
        self.sub_langs:    list = []
        self.mode:         str   = "Film"     # Film / Serie
        self.is_extra:     bool  = False
        self.iso_path:     str   = ""         # Leer = physische Disc
        self.iso_fingerprint: str = ""         # Queue-feste ISO-Dateiidentität
        self.folder_path:  str   = ""         # lokaler BDMV-Root (MakeMKV file:)
        self.folder_fingerprint: str = ""      # Bindung gegen Inhaltsaustausch
        self.disc_media_type: str = ""          # physisch: exakt BD oder DVD
        self.disc_bdmv_root: str = ""          # physische BD: gebundener Root
        self.disc_dvd_root: str = ""            # physische DVD: gebundener Root
        self.disc_fingerprint: str = ""         # bdmv3-/dvd1-Beleg
        self.sel_string:   str   = "+sel:all"

    @property
    def output_path(self) -> Path:
        return self._output_path

    @output_path.setter
    def output_path(self, value) -> None:
        """Bindet den Job an den jetzigen Zielzustand.

        Eine erneute Zuweisung hebt eine fruehere Ueberschreib-Bestaetigung
        bewusst auf. So kann ein Job nicht unbemerkt auf einen anderen Pfad
        umgebogen werden.
        """
        try:
            self._output_path = Path(value)
        except Exception:
            self._output_path = Path()
        self.capture_output_expectation()

    def capture_output_expectation(self) -> bool:
        """Erfasst Pfad/Zustand/Identitaet erneut; wirft nie."""
        try:
            key = _output_path_key(self._output_path)
            state, identity = _output_target_snapshot(self._output_path)
            self.output_expected_path = key
            self.output_expected_state = state
            self.output_expected_identity = identity
            self.output_overwrite_confirmed = False
            return bool(key and state in ("absent", "file"))
        except Exception:
            self.output_expected_path = ""
            self.output_expected_state = "unknown"
            self.output_expected_identity = None
            self.output_overwrite_confirmed = False
            return False

    def confirm_output_overwrite(self) -> bool:
        """Bestaetigt nur die bereits erfasste, konkrete vorhandene Datei."""
        try:
            if (self.output_expected_state == "file"
                    and self.output_expected_identity is not None
                    and self.output_expected_path):
                self.output_overwrite_confirmed = True
                return True
        except Exception:
            pass
        self.output_overwrite_confirmed = False
        return False


class RipProgress:
    """Fortschritts-Informationen für die GUI."""
    def __init__(self):
        self.phase:       str   = ""    # "Rippe..." / "Remux..." / "Tags..."
        self.percent:     int   = 0
        self.speed_bps:   float = 0.0
        self.size_bytes:  int   = 0
        self.elapsed_sec: int   = 0
        self.eta_sec:     int   = 0
        self.log_line:    str   = ""    # Letzte Log-Zeile
        self.done:        bool  = False
        self.error:       str   = ""


class RipEngine:
    """
    Verwaltet den Rip-Prozess:
    1. settings.conf backup + schreiben
    2. makemkvcon rip
    3. mkvmerge remux (Track-Filterung)
    4. mkvpropedit stats tags
    5. settings.conf restore
    6. Crash-Recovery via progress.json
    """

    def __init__(self,
                 makemkv:     str,
                 mkvmerge:    str,
                 mkvpropedit: str,
                 on_progress: Callable[[RipProgress], None],
                 on_done:     Callable[[bool, str, Path], None],
                 on_log:      Callable[[str, str], None]):
        self.makemkv     = makemkv
        self.mkvmerge    = mkvmerge
        self.mkvpropedit = mkvpropedit
        self.on_progress = on_progress
        self.on_done     = on_done
        self.on_log      = on_log
        self._proc:  subprocess.Popen | None = None
        self._cancel = False
        self._thread: threading.Thread | None = None
        self._state_lock = threading.Lock()
        self._job_active = False
        self._completion_sent = False
        self._active_tmp_dir: Path | None = None
        self._active_partial_path: Path | None = None
        self._active_precommit_backup: Path | None = None
        # Gleiche --minlength wie beim Scan – sonst nummeriert MakeMKV die Titel beim
        # Rippen anders und es wird der FALSCHE Titel gerippt. Wird vom GUI gesetzt.
        self.minlength = 0
        # Statistik-Tags (Bitrate/Dauer) schreiben? Wird vom GUI gesetzt: hat der
        # Nutzer sie im Details-Panel abgewaehlt, ueberspringen wir das teure
        # Komplett-Durchlesen der Datei, statt zu rechnen und wieder zu loeschen.
        self.write_stats_tags = True
        # Tags SYNCHRON in der Engine schreiben? Das Hauptfenster setzt False
        # und erledigt sie im Hintergrund (naechster Auto-Rip startet sofort);
        # die Warteschlange (eigene Engine) bleibt beim seriellen Default.
        self.stats_inline = True
        # Optionales Laufwerks-Tempo (MakeMKV app_DriveSpeed, "0=N" MB/s). Leer
        # = Maximum (Standard). Vom GUI aus der Konfig gesetzt – hilft schwachen
        # externen USB-Laufwerken und zerkratzten Discs.
        self.drive_speed = ""
        # Optionaler ffmpeg-Pfad fuer den paketweisen Vollscan vor dem Commit.
        # Die GUI setzt ihn auf das erkannte Tool. Ohne Vollscan wird eine
        # Ausgabe fail-closed nicht als fertig committed.
        self.ffmpeg = ""

    # ── Öffentliche API ──────────────────────────────────────────────────────

    def start(self, job: RipJob) -> bool:
        """Startet genau einen Rip-Prozess. Ein paralleler Start wird abgelehnt.

        Der boolesche Rueckgabewert erlaubt GUI und Batch, einen abgelehnten
        Start sichtbar zu behandeln. Die Pruefung und Zustandsaenderung sind
        atomar, damit ``stop(); start()`` niemals zwei Jobs ueberlappt. Wirft
        nie.
        """
        try:
            with self._state_lock:
                if self._job_active:
                    return False
                self._cancel = False
                self._completion_sent = False
                self._job_active = True
                thread = threading.Thread(
                    target=self._run_safe, args=(job,), daemon=True,
                    name="ultra-rip-engine")
                self._thread = thread
            try:
                thread.start()
                return True
            except Exception as e:
                self._finish(False, f"Rip-Thread konnte nicht starten: {e}", Path())
                return False
        except Exception:
            return False

    def is_running(self) -> bool:
        """True, solange ein Job noch nicht abschliessend gemeldet wurde."""
        try:
            with self._state_lock:
                return bool(self._job_active)
        except Exception:
            return True

    def _finish(self, ok: bool, error: str, path: Path) -> bool:
        """Meldet einen Job genau einmal und gibt ihn vor dem Callback frei."""
        try:
            with self._state_lock:
                if self._completion_sent:
                    return False
                self._completion_sent = True
                self._job_active = False
                callback = self.on_done
            try:
                callback(bool(ok), str(error or ""), Path(path))
            except Exception:
                pass
            return True
        except Exception:
            return False

    def _run_safe(self, job: RipJob):
        """Schutzhülle um _run: fängt JEDEN unerwarteten Fehler ab, schreibt den
        vollständigen Traceback ins Fehler-Log und meldet sauber 'fehlgeschlagen' –
        damit die App bei einem Problem nicht still hängt/abstürzt."""
        try:
            self._run(job)
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            try:
                self._log(f"[FEHLER] Unerwarteter Abbruch beim Rippen: {e}", "Red")
            except Exception:
                pass
            try:
                from .config import log_error
                log_error("Rip-Crash:\n" + tb)
            except Exception:
                pass
            # Ein Callback-/Dateisystemfehler kann auftreten, während MakeMKV
            # oder mkvmerge noch lebt. Erst den Prozessbaum best-effort stoppen,
            # bevor die Engine einen neuen Job freigibt.
            try:
                proc = self._proc
                if proc is not None:
                    _kill_tree(proc)
            except Exception:
                pass
            finally:
                self._proc = None

            # Unerwartete Fehler haben keinen sicheren Kenntnisstand darüber,
            # ob Partial oder rohe MakeMKV-Ausgabe bereits vollständig sind.
            # Deshalb niemals löschen: Journal und Dateien bleiben für die
            # Crash-Recovery erhalten. Nur die Settings-Transaktion beenden.
            recovery_path = Path()
            try:
                partial = self._active_partial_path
                if partial is not None and Path(partial).is_file():
                    recovery_path = Path(partial)
            except Exception:
                pass
            try:
                tmp_dir = self._active_tmp_dir
                if not recovery_path.is_file() and tmp_dir is not None:
                    raws = [p for p in Path(tmp_dir).glob("*.mkv") if p.is_file()]
                    if raws:
                        recovery_path = max(raws, key=lambda p: p.stat().st_size)
            except Exception:
                pass
            try:
                self._restore_settings_safely()
            except Exception:
                pass
            try:
                kept = (str(recovery_path) if recovery_path.is_file()
                        else str(self._active_tmp_dir or ""))
                if kept:
                    self._log(f"[Recovery] Arbeitsdaten blieben erhalten: {kept}",
                              "DarkOrange")
            except Exception:
                pass
            self._active_partial_path = None
            self._active_tmp_dir = None
            try:
                self._finish(False, f"Interner Fehler: {e}", recovery_path)
            except Exception:
                pass

    def stop(self):
        """Bricht laufenden Rip ab."""
        self._cancel = True
        if self._proc:
            try:
                _kill_tree(self._proc)
            except Exception:
                pass

    # ── Interner Ablauf ──────────────────────────────────────────────────────

    def _run(self, job: RipJob):
        progress = RipProgress()
        start_time = time.time()

        # Ein nicht abgearbeiteter Recovery-Anker gehoert zu einem frueheren
        # Auftrag und darf niemals vom naechsten (insbesondere Batch-)Job
        # ueberschrieben werden. Die GUI-Recovery muss ihn zuerst sichtbar
        # sichern bzw. abschliessen.
        try:
            journal_present, journal_valid, unresolved = load_progress_state()
        except Exception:
            journal_present, journal_valid, unresolved = True, False, {}
        if journal_present:
            detail = ("vorhanden, aber ungueltig" if not journal_valid
                      else "noch nicht abgearbeitet")
            err = (f"Ein vorheriger Rip wartet noch auf Crash-Recovery "
                   f"(Journal {detail}); "
                   "neuer Auftrag wurde nicht gestartet")
            self._log(f"[FEHLER] {err}", "Red")
            self._finish(False, err, Path())
            return

        try:
            owner_process_start = current_process_start_token()
        except Exception:
            owner_process_start = None
        if not owner_process_start:
            err = ("Prozess-Startidentitaet fuer das Recovery-Journal konnte "
                   "nicht sicher ermittelt werden")
            self._log(f"[FEHLER] {err}", "Red")
            self._finish(False, err, Path())
            return

        # Der Zielzustand wurde beim Erstellen bzw. Queueing des Jobs gebunden.
        # Schon vor MakeMKV fail-closed abbrechen, wenn inzwischen eine andere
        # Datei dort liegt oder eine vorhandene Datei nicht explizit bestaetigt
        # wurde. Der atomare Commit prueft dasselbe spaeter erneut.
        try:
            final_path = Path(job.output_path)
        except Exception:
            final_path = Path()
        target_ok, target_error = self._check_output_expectation(job, final_path)
        if target_ok is not True:
            err = target_error or "Ausgabeziel ist nicht sicher gebunden"
            self._log(f"[FEHLER] {err}", "Red")
            self._finish(False, err, Path())
            return

        # 1. settings.conf Backup + schreiben
        self._log("Settings.conf sichern + schreiben...", "Gray")
        if not backup_settings():
            err = "MakeMKV-Einstellungen konnten nicht gesichert werden"
            self._log(f"[FEHLER] {err}", "Red")
            self._finish(False, err, Path())
            return
        if not write_settings(sel_string=job.sel_string,
                              drive_speed=getattr(self, "drive_speed", "")):
            err = "MakeMKV-Einstellungen konnten nicht geschrieben werden"
            self._log(f"[FEHLER] {err}", "Red")
            self._restore_settings_safely()
            self._finish(False, err, Path())
            return

        # 2. Ausgabe-Verzeichnis vorbereiten
        final_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_root = final_path.parent / "_tmp_rip"
        tmp_root.mkdir(parents=True, exist_ok=True)
        # Jeder Auftrag bekommt ein eigenes Verzeichnis. Dadurch kann ein
        # Abbruch nie die temporären Daten eines anderen Jobs löschen.
        tmp_dir = Path(tempfile.mkdtemp(prefix="job-", dir=str(tmp_root)))
        partial_path = self._new_partial_path(final_path)
        self._active_tmp_dir = tmp_dir
        self._active_partial_path = partial_path

        # Fortschritt speichern (Crash-Recovery)
        journal = {
            "started":    datetime.now().isoformat(),
            "owner_pid":  os.getpid(),
            "owner_process_start": owner_process_start,
            "owner_thread": threading.get_ident(),
            "title_id":   job.title_id,
            "disc_index": job.disc_index,
            "output":     str(final_path),
            "output_expected_state": str(getattr(
                job, "output_expected_state", "unknown")),
            "output_expected_identity": list(getattr(
                job, "output_expected_identity", None) or []),
            "tmp_dir":    str(tmp_dir),
            "partial_output": str(partial_path),
        }
        if not save_progress(journal):
            err = "Recovery-Journal konnte nicht sicher geschrieben werden"
            self._log(f"[FEHLER] {err}", "Red")
            # Ohne bestaetigten Read-back ist unbekannt, ob PROG_FILE noch zu
            # einem aelteren, nicht aufgeraeumten Job gehoert. Diesen fremden
            # Recovery-Anker niemals loeschen; nur den eben angelegten Temp-
            # Ordner und unsere Settings-Transaktion beenden.
            self._finalize_workspace(tmp_dir, clear_journal=False)
            self._finish(False, err, Path())
            return

        # Speicherplatz prüfen (3x erwartete Größe = sicher)
        ok, free = check_disk_space(tmp_dir, 30 * 1024**3)
        if not ok and free > 0:
            self._log(f"[WARN] Wenig Speicherplatz: nur {format_size(free)} frei!", "OrangeRed")

        # 3. MakeMKV rip
        self._log(f"Starte MakeMKV Rip (Titel {job.title_id})...", "Blue")
        tmp_mkv = None
        ok, tmp_mkv, err = self._do_makemkv_rip(job, tmp_dir, progress, start_time)

        if self._cancel:
            self._finalize_workspace(tmp_dir)
            self._finish(False, "Abgebrochen", Path())
            return

        if not ok:
            self._log(f"[FEHLER] MakeMKV gescheitert: {err}", "Red")
            self._finalize_workspace(tmp_dir)
            self._finish(False, err, Path())
            return

        if not tmp_mkv or not tmp_mkv.exists():
            self._log("[FEHLER] Keine MKV-Datei nach Rip gefunden!", "Red")
            self._finalize_workspace(tmp_dir)
            self._finish(False, "Keine MKV-Ausgabe gefunden", Path())
            return

        self._log(f"Rip abgeschlossen: {tmp_mkv.name} ({format_size(tmp_mkv.stat().st_size)})", "DarkGreen")

        # 4. mkvmerge remux (Track-Filterung)
        # Welche Spuren sind in der extrahierten MKV vorhanden, welche sind gewaehlt?
        # Zuordnung ueber SPRACHE (robust, auch wenn MakeMKV weniger Spuren liefert).
        vid_ids, aud_tracks, sub_tracks = self._identify(tmp_mkv)
        self._log(f"  Extrahierte MKV: {len(vid_ids)}V | {len(aud_tracks)}A | {len(sub_tracks)}S", "Gray")
        if not vid_ids or not aud_tracks:
            err = ("MKV-Prüfung fehlgeschlagen: Video- oder Audiospur konnte "
                   "nicht eindeutig erkannt werden")
            self._log(f"[FEHLER] {err}", "Red")
            self._finalize_workspace(tmp_dir)
            self._finish(False, err, Path()); return
        a_idx = job.audio_indices if job.audio_indices else list(range(len(job.audio_sids)))
        s_idx = job.sub_indices   if job.sub_indices   else list(range(len(job.sub_sids)))
        sel_audio = _pick_tracks(aud_tracks, job.audio_langs, a_idx)
        sel_subs  = _pick_tracks(sub_tracks, job.sub_langs,   s_idx)
        if not sel_audio and aud_tracks:
            # Sicherheitsnetz: NIE stumm remuxen. Greift auch bei komplett leerer
            # Auswahl (z. B. wenn die Label-Wiedererkennung auf einem anderen
            # Titel fehlschlaegt) - sonst entsteht eine MKV ohne Tonspur.
            self._log("  [!] Keine Audiospur zugeordnet (Auswahl leer oder Label/"
                      "Sprache weicht ab) - behalte ALLE vorhandenen Audiospuren.",
                      "OrangeRed")
            sel_audio = [t[0] for t in aud_tracks]

        # Werden ALLE vorhandenen Spuren behalten? Dann KEIN Remux noetig:
        # einfach die fertige MakeMKV-Datei UMBENENNEN = sofort + exakt 1:1 (bitgenau,
        # nichts wird neu geschrieben). Nur wenn du Spuren abwaehlst, wird (verlustfrei)
        # remuxt.
        all_kept = (len(sel_audio) == len(aud_tracks) and len(sel_subs) == len(sub_tracks))

        def _fast_move():
            # Noch NICHT auf den endgültigen Pfad schreiben. Eine vorhandene
            # gute Datei bleibt bis zur erfolgreichen Prüfung unangetastet.
            os.replace(str(tmp_mkv), str(partial_path))

        if all_kept:
            self._log("Alle Spuren behalten → schnelles Umbenennen (1:1, kein Neu-Schreiben).",
                      "DarkGreen")
            progress.phase = "Abschluss..."
            self.on_progress(progress)
            try:
                _fast_move()
            except Exception as e:
                self._log(f"[FEHLER] Umbenennen: {e}", "Red")
                self._finalize_workspace(tmp_dir)
                self._finish(False, str(e), Path()); return
        else:
            self._log(f"Remux (verlustfrei): behalte {len(sel_audio)} Audio + "
                      f"{len(sel_subs)} Untertitel...", "Blue")
            progress.phase = "Remux..."
            progress.percent = 0
            self.on_progress(progress)
            ok2, err2 = self._do_mkvmerge(tmp_mkv, partial_path, vid_ids, sel_audio, sel_subs,
                                          progress, start_time)
            if self._cancel:
                try:
                    partial_path.unlink(missing_ok=True)
                except Exception:
                    pass
                self._finalize_workspace(tmp_dir)
                self._finish(False, "Abgebrochen", Path())
                return
            if not ok2:
                # Die ungefilterte Quelle wäre nicht das bestellte Ergebnis und
                # wird deshalb nicht mehr fälschlich als Erfolg ausgegeben.
                self._log(f"[FEHLER] mkvmerge gescheitert: {err2}", "Red")
                try:
                    partial_path.unlink(missing_ok=True)
                except Exception:
                    pass
                self._finalize_workspace(tmp_dir)
                self._finish(False, err2 or "mkvmerge fehlgeschlagen", Path()); return

        # Prüfung VOR dem atomaren Commit. Erst eine strukturell gültige MKV mit
        # genau den erwarteten Spuranzahlen darf den endgültigen Namen erhalten.
        valid, validation_error = self._validate_output(
            partial_path,
            expected_video=len(vid_ids),
            expected_audio=len(sel_audio),
            expected_subtitles=len(sel_subs))
        if valid is not True:
            self._log(f"[FEHLER] Ausgabeprüfung: {validation_error}", "Red")
            # Auch eine unvollstaendige/unklare Datei kann bei einer schlechten
            # Disc die einzige noch untersuchbare Kopie sein. Sie wird nicht als
            # Erfolg committed, aber ebenfalls nicht vernichtet.
            self._active_partial_path = None
            self._finalize_workspace(tmp_dir, clear_journal=False)
            retained_error = (f"{validation_error}; nicht committed, Pruefdatei "
                              f"blieb erhalten unter {partial_path}")
            self._finish(False, retained_error, partial_path)
            return
        commit_ok, commit_error = self._commit_output(
            job, partial_path, final_path, journal)
        if commit_ok is not True:
            # Die Teilausgabe ist bereits vollstaendig strukturell geprueft.
            # Bei Zielkonflikt/Rechtefehler bleibt sie als Recovery-Datei
            # erhalten; eine spaet angelegte fremde Zieldatei wird nie ersetzt.
            self._active_partial_path = None
            self._finalize_workspace(tmp_dir, clear_journal=False)
            err = ("Ausgabe konnte nicht finalisiert werden; die vollstaendige "
                   f"gepruefte Datei blieb erhalten unter {partial_path}: "
                   f"{commit_error or 'Zielkonflikt'}")
            self._log(f"[FEHLER] {err}", "Red")
            self._finish(False, err, partial_path)
            return
        try:
            if not partial_path.exists():
                self._active_partial_path = None
        except Exception:
            pass

        # 5. Statistik-Tags. WICHTIG zu wissen: mkvpropedit muss dafuer die
        # GANZE Datei einmal lesen (Bitrate je Spur = alle Pakete zaehlen) –
        # bei 10 GB auf einer HDD sind das ~2 Minuten. Das ist kein Haenger.
        if final_path.exists() and Path(self.mkvpropedit).exists():
            if not getattr(self, "write_stats_tags", True):
                self._log("Statistik-Tags übersprungen (im Details-Panel "
                          "abgewählt) – spart das Komplett-Durchlesen.", "Gray")
            elif not getattr(self, "stats_inline", True):
                # Das Hauptfenster schreibt die Tags im HINTERGRUND – hier
                # nicht blockieren, der naechste Rip kann sofort starten.
                pass
            else:
                try:
                    gb = final_path.stat().st_size / (1024 ** 3)
                except Exception:
                    gb = 0.0
                self._log(f"Berechne Statistik-Tags (Bitrate/Dauer) – liest die "
                          f"ganze Datei einmal ({gb:.1f} GB, je nach Platte "
                          f"1–3 Min)...", "Gray")
                progress.phase = f"Bitraten-Tags ({gb:.1f} GB lesen)…"
                self.on_progress(progress)
                ok_st, err_st = add_stats_tags(
                    final_path, self.mkvpropedit,
                    mkvmerge=self.mkvmerge,
                    ffmpeg=getattr(self, "ffmpeg", ""))
                if not ok_st:
                    self._log(f"[WARN] Statistik-Tags fehlgeschlagen: "
                              f"{(err_st or 'unbekannt')[:200]} – die Datei "
                              f"selbst ist davon unberührt.", "OrangeRed")

        # 6./7. Settings wiederherstellen und Jobdaten nachweislich aufräumen.
        # Das Journal verschwindet nur, wenn beides erfolgreich war.
        self._finalize_workspace(tmp_dir)

        # 8. Verlauf speichern
        if final_path.exists():
            sz = final_path.stat().st_size
            elapsed = int(time.time() - start_time)
            append_history({
                "timestamp": datetime.now().isoformat(),
                "output":    str(final_path),
                "size":      sz,
                "duration":  elapsed,
            })

        progress.done    = True
        progress.percent = 100
        self.on_progress(progress)
        self._finish(True, "", final_path)

    # ── MakeMKV Rip ──────────────────────────────────────────────────────────

    def _do_makemkv_rip(self, job: RipJob, tmp_dir: Path,
                        progress: RipProgress,
                        start_time: float) -> tuple[bool, Path | None, str]:
        """Führt makemkvcon -r mkv aus. Gibt (ok, mkv_path, error) zurück."""

        log_file = tmp_dir / "makemkv.log"

        cmd_prefix = [self.makemkv, "-r", "--progress=-same"]
        # WICHTIG: dasselbe --minlength wie beim Scan mitgeben. Sonst sieht MakeMKV
        # beim Rippen mehr/andere Titel, nummeriert sie neu – und Titel-ID 0 ist
        # plötzlich ein kurzer Clip statt des Hauptfilms (Ursache für falsche Rips).
        if getattr(self, "minlength", 0) and self.minlength > 0:
            cmd_prefix.append(f"--minlength={int(self.minlength)}")

        for attempt in range(RIP_RETRY_COUNT):
            if self._cancel:
                return False, None, "Abgebrochen"
            if attempt > 0:
                self._log(f"[RETRY] Versuch {attempt+1}/{RIP_RETRY_COUNT}...", "DarkOrange")
                # Eine Teildatei des vorigen Versuchs darf weder mitwachsen noch
                # nach einem Warn-Exit als Ergebnis des neuen Versuchs gelten.
                for stale in tmp_dir.glob("*.mkv"):
                    try:
                        stale.unlink()
                    except Exception:
                        return False, None, ("Teildatei des vorigen Versuchs "
                                             "konnte nicht entfernt werden")
                time.sleep(5)

            # Bind every execution to the unchanged queued source immediately
            # before starting MakeMKV. In particular, ``disc:N`` can be
            # renumbered during a retry delay; ISO/folder contents can change.
            hash_started = time.monotonic()
            hash_last = {"time": -1.0, "percent": -1}

            def _on_iso_preflight(done, total, _phase):
                """Expose the otherwise long, full ISO safety read."""
                try:
                    if (isinstance(done, bool) or isinstance(total, bool)
                            or not isinstance(done, int)
                            or not isinstance(total, int)
                            or done < 0 or total < 0 or done > total):
                        return
                    now = time.monotonic()
                    percent = (
                        max(0, min(100, int(done * 100 / total)))
                        if total > 0 else 0)
                    final = done == total
                    if (not final and hash_last["percent"] == percent
                            and now - hash_last["time"] < 0.2):
                        return
                    hash_last["time"] = now
                    hash_last["percent"] = percent
                    elapsed = max(0.0, now - hash_started)
                    speed = done / elapsed if done > 0 and elapsed > 0 else 0.0
                    remaining = total - done
                    progress.phase = (
                        "ISO vor Rip prüfen"
                        if total <= 0 else
                        f"ISO vor Rip prüfen · {format_size(done)} von "
                        f"{format_size(total)}")
                    progress.percent = percent
                    progress.size_bytes = done
                    progress.speed_bps = speed
                    progress.elapsed_sec = int(elapsed)
                    progress.eta_sec = (
                        max(0, int(remaining / speed))
                        if speed > 0 and remaining > 0 else 0)
                    self.on_progress(progress)
                except BaseException:
                    pass

            source = makemkv_source_for_job(
                job, makemkv_path=self.makemkv,
                is_cancelled=lambda: bool(self._cancel),
                on_progress=_on_iso_preflight)
            if not source:
                if self._cancel:
                    return False, None, "Abgebrochen"
                return (False, None,
                        "Quelle ist nicht mehr eindeutig oder nicht lesbar")
            progress.phase = "MakeMKV wird gestartet…"
            progress.percent = 0
            progress.speed_bps = 0.0
            progress.size_bytes = 0
            progress.eta_sec = 0
            progress.elapsed_sec = int(time.time() - start_time)
            try:
                self.on_progress(progress)
            except Exception:
                pass
            cmd = [
                *cmd_prefix, "mkv", source, str(job.title_id), str(tmp_dir)]

            with open(log_file, "w", encoding="utf-8") as lf:
                try:
                    self._proc = subprocess.Popen(
                        cmd,
                        stdout=lf,
                        stderr=subprocess.STDOUT,
                        creationflags=0x08000000,
                    )
                except FileNotFoundError:
                    return False, None, f"MakeMKV nicht gefunden: {self.makemkv}"

            speed_history = []
            last_bytes = 0
            last_speed_time = time.time()
            log_cursor = new_cursor()
            disc_error_seen = False
            last_robot_error = ""

            def _consume_log_lines(lines):
                """Apply every newly appended robot line exactly once."""
                nonlocal disc_error_seen, last_robot_error
                for ln in (lines or []):
                    try:
                        if _has_disc_error(ln):
                            disc_error_seen = True
                        parsed_error = _makemkv_error_message(ln)
                        if parsed_error:
                            last_robot_error = parsed_error
                        pct = _makemkv_progress_percent(ln)
                        if pct is not None:
                            progress.percent = pct
                            progress.phase = "Rippe..."
                            progress.elapsed_sec = int(time.time() - start_time)
                    except Exception:
                        # Eine kaputte Robot-Zeile darf die folgenden Zeilen
                        # und vor allem den laufenden Rip nicht blockieren.
                        pass

            while self._proc.poll() is None:
                if self._cancel:
                    _kill_tree(self._proc)
                    return False, None, "Abgebrochen"

                # Nur neue Bytes lesen; eine unvollständige Schlusszeile
                # bleibt bis zum nächsten Tick als Rest im Cursor.
                lines, log_cursor = read_incremental_lines(
                    log_file, log_cursor)
                _consume_log_lines(lines)

                # Echtzeit-Dateigröße
                mkv_files = list(tmp_dir.glob("*.mkv"))
                if mkv_files:
                    sz = sum(f.stat().st_size for f in mkv_files)
                    progress.size_bytes = sz
                    now = time.time()
                    dt = now - last_speed_time
                    if dt >= 1.0:
                        bps = (sz - last_bytes) / dt
                        speed_history.append(bps)
                        if len(speed_history) > 5:
                            speed_history.pop(0)
                        progress.speed_bps = sum(speed_history) / len(speed_history)
                        last_bytes = sz
                        last_speed_time = now

                # Restzeit schaetzen (zeitbasiert: aus % und bisher verstrichener Zeit)
                progress.elapsed_sec = int(time.time() - start_time)
                if progress.percent > 1 and progress.elapsed_sec > 3:
                    total_est = progress.elapsed_sec / (progress.percent / 100.0)
                    progress.eta_sec = max(0, int(total_est - progress.elapsed_sec))

                self.on_progress(progress)
                time.sleep(0.5)

            rc = self._proc.returncode
            self._proc = None

            # MakeMKV kann zwischen dem letzten Poll und dem Exit noch Zeilen
            # schreiben. Den endlichen Rest in begrenzten Blöcken nachziehen.
            # Maximal 16 * 256 KiB nachziehen. Ein defekter/orphaned Writer,
            # der trotz beendetem Hauptprozess weiterloggt, kann den Abschluss
            # dadurch nicht endlos festhalten; der aktuelle Tail folgt unten.
            for _drain_chunk in range(16):
                before = int(log_cursor.get("offset", 0) or 0)
                lines, log_cursor = read_incremental_lines(
                    log_file, log_cursor)
                _consume_log_lines(lines)
                if cursor_caught_up(log_file, log_cursor):
                    lines, log_cursor = read_incremental_lines(
                        log_file, log_cursor, flush=True)
                    _consume_log_lines(lines)
                    break
                if int(log_cursor.get("offset", 0) or 0) <= before:
                    break

            # Nur ein begrenzter Tail dient als Absicherung bei einer kurzen
            # Dateisperre; regulär wurde jede Zeile inkrementell verarbeitet.
            log_tail = read_log_tail(log_file)

            # Auf Fehlermeldungen prüfen
            if disc_error_seen or _has_disc_error(log_tail):
                return False, None, "Disc-Lesefehler (beschädigte Disc?)"

            if rc == 0 or rc is None:
                # MKV-Datei suchen
                mkv_files = sorted(tmp_dir.glob("*.mkv"), key=lambda f: f.stat().st_size, reverse=True)
                if mkv_files:
                    return True, mkv_files[0], ""
                # Manchmal gibt makemkv exit 0 aber kein MKV -> Retry
                self._log("[WARN] Kein MKV nach Rip (Exit 0), retry...", "OrangeRed")
                continue

            # Exit != 0
            if rc == 1:
                # Kein Disc-Fehler, nur Warning -> weiter
                mkv_files = sorted(tmp_dir.glob("*.mkv"), key=lambda f: f.stat().st_size, reverse=True)
                if mkv_files:
                    return True, mkv_files[0], ""

            err_msg = f"MakeMKV Exit {rc}"
            # Neueste Meldung aus dem begrenzten Tail; liegt sie weiter zurück,
            # bleibt die inkrementell gemerkte Fehlermeldung erhalten.
            for ln in reversed(log_tail.splitlines()):
                parsed_error = _makemkv_error_message(ln)
                if parsed_error:
                    last_robot_error = parsed_error
                    break
            if last_robot_error:
                err_msg = last_robot_error
            log_error(err_msg)

        return False, None, f"Nach {RIP_RETRY_COUNT} Versuchen gescheitert"

    # ── mkvmerge Remux ───────────────────────────────────────────────────────

    def _identify(self, mkv: Path):
        """mkvmerge --identify -> (video_ids, audio_tracks, sub_tracks).
        audio_tracks/sub_tracks = Liste von (track_id, sprachcode) in Datei-Reihenfolge."""
        import json
        vids, auds, subs = [], [], []
        try:
            r = subprocess.run(
                [self.mkvmerge, "--identify", "--identification-format", "json", str(mkv)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=60, creationflags=0x08000000,
            )
            if r.returncode not in (0, 1):
                raise RuntimeError(f"mkvmerge identify Exit {r.returncode}")
            info = json.loads(r.stdout)
            if not isinstance(info, dict):
                raise ValueError("ungültige mkvmerge-Antwort")
            for tr in info.get("tracks", []):
                if not isinstance(tr, dict) or "id" not in tr:
                    continue
                t = tr.get("type")
                lang = (tr.get("properties", {}) or {}).get("language", "und")
                if t == "video":
                    vids.append(tr["id"])
                elif t == "audio":
                    auds.append((tr["id"], lang))
                elif t == "subtitles":
                    subs.append((tr["id"], lang))
        except Exception as e:
            self._log(f"  [Info] mkvmerge --identify: {e}", "Gray")
        return vids, auds, subs

    def _do_mkvmerge(self, tmp_mkv: Path, final_path: Path,
                     vid_ids, sel_audio, sel_subs,
                     progress: RipProgress, start_time: float) -> tuple[bool, str]:
        """Remuxt verlustfrei und behaelt die uebergebenen Track-IDs (Video/Audio/Untertitel)."""
        audio_ids = ",".join(str(x) for x in sel_audio)
        sub_ids   = ",".join(str(x) for x in sel_subs)

        cmd = [self.mkvmerge, "-o", str(final_path)]
        cmd += ["--video-tracks", (",".join(str(v) for v in vid_ids) or "0")]

        if sel_audio:
            cmd += ["--audio-tracks", audio_ids,
                    "--default-track-flag", f"{sel_audio[0]}:yes"]
        else:
            cmd += ["--no-audio"]

        if sel_subs:
            cmd += ["--subtitle-tracks", sub_ids]
        else:
            cmd += ["--no-subtitles"]

        cmd += [str(tmp_mkv)]

        merge_log = tmp_mkv.parent / "mkvmerge.log"
        try:
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, creationflags=0x08000000,
            )
        except FileNotFoundError:
            return False, f"mkvmerge nicht gefunden: {self.mkvmerge}"

        with open(merge_log, "w", encoding="utf-8") as lf:
            for line in self._proc.stdout:
                lf.write(line)
                m = re.search(r"Progress: (\d+)%", line)
                if m:
                    progress.percent     = int(m.group(1))
                    progress.elapsed_sec = int(time.time() - start_time)
                    self.on_progress(progress)

        rc = self._proc.wait()
        self._proc = None

        if rc == 0 and final_path.exists():
            return True, ""
        if rc == 1 and final_path.exists():   # Warnings = ok
            return True, ""

        err = ""
        if merge_log.exists():
            err = merge_log.read_text(encoding="utf-8", errors="replace")[-500:]
        return False, f"mkvmerge Exit {rc}: {err}"

    # ── Hilfsmethoden ────────────────────────────────────────────────────────

    @staticmethod
    def _check_output_expectation(job: RipJob, final_path: Path) -> tuple[bool, str]:
        """Prueft den beim Jobbau gebundenen Zielzustand. Wirft nie."""
        try:
            expected_key = str(getattr(job, "output_expected_path", "") or "")
            if not expected_key or _output_path_key(final_path) != expected_key:
                return False, "Ausgabeziel wurde nach dem Jobbau veraendert"

            expected_state = str(getattr(
                job, "output_expected_state", "unknown") or "unknown")
            current_state, current_identity = _output_target_snapshot(final_path)
            if expected_state == "absent":
                if current_state != "absent":
                    return False, ("Ausgabeziel wurde nachtraeglich belegt; "
                                   "fremde Datei bleibt unangetastet")
                return True, ""

            if expected_state == "file":
                if not bool(getattr(job, "output_overwrite_confirmed", False)):
                    return False, ("Vorhandenes Ausgabeziel wurde nicht explizit "
                                   "zum Ueberschreiben bestaetigt")
                expected_identity = getattr(
                    job, "output_expected_identity", None)
                if (current_state != "file" or expected_identity is None
                        or current_identity != expected_identity):
                    return False, ("Bestaetigtes Ausgabeziel wurde inzwischen "
                                   "geaendert; neue Datei bleibt unangetastet")
                return True, ""

            if expected_state == "other":
                return False, "Ausgabeziel ist keine regulaere Datei"
            return False, "Ausgabeziel konnte nicht sicher geprueft werden"
        except Exception:
            return False, "Ausgabeziel konnte nicht sicher geprueft werden"

    @staticmethod
    def _publish_no_clobber(source: Path, target: Path) -> tuple[bool, str]:
        """Publiziert atomar, ohne ein Ziel zu ersetzen oder Daten zu verlieren.

        Unter Windows ist ``os.rename`` auf einen bereits vorhandenen Pfad ein
        echter No-Clobber-Move. Das ist zugleich auf exFAT/NAS verfuegbar und
        vermeidet die Link+Unlink-Luecke, in der ein fremder Zielaustausch die
        letzte validierte Kopie vernichten konnte.

        Der POSIX-Fallback haelt zusaetzlich einen privaten Hardlink-Anker, bis
        der publizierte Pfad identitaetsgeprueft ist. Dadurch bleibt auch bei
        einem Race mindestens eine validierte Kopie erhalten. Wirft nie.
        """
        anchor = None
        try:
            src = Path(source)
            dst = Path(target)
            src_state, src_identity = _output_target_snapshot(src)
            if src_state != "file" or src_identity is None:
                return False, "Gepruefte Teilausgabe fehlt"
            if os.path.lexists(str(dst)):
                return False, ("Ausgabeziel wurde waehrend des Abschlusses "
                               "belegt; fremde Datei bleibt unangetastet")

            if os.name == "nt":
                # MoveFileEx ohne REPLACE_EXISTING: atomarer No-Clobber-Move.
                # Ein optionaler NTFS-Hardlink dient nur als Recovery-Anker
                # waehrend der anschliessenden Identitaetspruefung. Fehlt die
                # Hardlink-Funktion (exFAT/NAS), bleibt rename voll funktionsfaehig.
                candidate = src.with_name(
                    f".{src.name}.commit-anchor-{uuid.uuid4().hex}")
                try:
                    os.link(str(src), str(candidate), follow_symlinks=False)
                    if _output_target_snapshot(candidate)[1] == src_identity:
                        anchor = candidate
                    else:
                        candidate.unlink(missing_ok=True)
                except Exception:
                    anchor = None
                os.rename(str(src), str(dst))
            else:
                # Ein privater Anker verhindert, dass Link+Unlink bei einem
                # Zielaustausch die letzte Kopie der validierten Datei loescht.
                anchor = src.with_name(
                    f".{src.name}.commit-anchor-{uuid.uuid4().hex}")
                os.link(str(src), str(anchor), follow_symlinks=False)
                os.link(str(src), str(dst), follow_symlinks=False)
                src.unlink()

            moved_state, moved_identity = _output_target_snapshot(dst)
            source_gone = not os.path.lexists(str(src))
            if moved_state != "file" or moved_identity != src_identity or not source_gone:
                # Auf POSIX die benannte Partial aus dem Anker no-clobber
                # wiederherstellen. Ein fremdes Ziel wird nie entfernt.
                if (anchor is not None
                        and _output_target_snapshot(anchor)[1] == src_identity
                        and not os.path.lexists(str(src))):
                    try:
                        os.link(str(anchor), str(src), follow_symlinks=False)
                    except Exception:
                        pass
                return False, ("Publiziertes Ausgabeziel wurde im Commit-Rennen "
                               "ausgetauscht; validierte Datei bleibt erhalten")
            if anchor is not None:
                try:
                    anchor.unlink()
                    anchor = None
                except Exception as e:
                    # Ziel und Anker zeigen auf dieselben validierten Daten.
                    return True, ("Ziel publiziert; redundanter Sicherheitsanker "
                                  f"blieb erhalten: {e}")
            return True, ""
        except FileExistsError:
            return False, ("Ausgabeziel wurde waehrend des Abschlusses belegt; "
                           "fremde Datei bleibt unangetastet")
        except Exception as e:
            return False, f"Atomarer No-Clobber-Commit fehlgeschlagen: {e}"
        finally:
            # Nur einen eindeutig eigenen, redundanten Anker entfernen, wenn
            # entweder die benannte Partial oder das verifizierte Ziel dieselbe
            # Datei weiterhin traegt. Sonst ist er die letzte Recovery-Kopie.
            try:
                if anchor is not None and anchor.exists():
                    anchor_id = _output_target_snapshot(anchor)[1]
                    src_id = _output_target_snapshot(source)[1]
                    dst_id = _output_target_snapshot(target)[1]
                    if anchor_id is not None and anchor_id in (src_id, dst_id):
                        anchor.unlink()
            except Exception:
                pass

    @staticmethod
    def _new_precommit_backup_path(final_path: Path) -> Path:
        """Eindeutiger sichtbarer Sicherungspfad fuer bestaetigte Altdateien."""
        try:
            p = Path(final_path)
            suffix = p.suffix or ".mkv"
            stem = p.stem if p.suffix else p.name
            return p.with_name(
                f"{stem}.ultra-original-{uuid.uuid4().hex}{suffix}")
        except Exception:
            return Path()

    def _restore_claimed_target(self, backup: Path,
                                final_path: Path) -> tuple[bool, str]:
        """Stellt eine beanspruchte Altdatei ausschliesslich no-clobber her."""
        try:
            if not Path(backup).is_file():
                return False, "Sicherung der bisherigen Zieldatei fehlt"
            ok, err = self._publish_no_clobber(backup, final_path)
            if ok and not Path(backup).exists():
                self._active_precommit_backup = None
            return ok, err
        except Exception as e:
            return False, f"Bisherige Zieldatei konnte nicht restauriert werden: {e}"

    def _commit_output(self, job: RipJob, partial_path: Path,
                       final_path: Path, journal: dict) -> tuple[bool, str]:
        """Commit mit Compare-and-Swap-Semantik und ohne Datenverlust.

        Erwartet fehlendes Ziel: atomarer No-Clobber-Move.
        Bestaetigte Altdatei: erst atomar unter eindeutigem Recovery-Namen
        beanspruchen, Identitaet erneut pruefen und dann no-clobber publizieren.
        Wirft nie.
        """
        try:
            guard_ok, guard_error = self._check_output_expectation(job, final_path)
            if guard_ok is not True:
                return False, guard_error

            expected_state = str(getattr(
                job, "output_expected_state", "unknown") or "unknown")
            if expected_state == "absent":
                ok, err = self._publish_no_clobber(partial_path, final_path)
                if ok and err:
                    try:
                        self._log(f"[WARN] {err}", "OrangeRed")
                    except Exception:
                        pass
                return ok, err

            # Vor dem destruktionsfreien Claim muss dessen Recovery-Pfad im
            # bestaetigten Journal stehen. Ohne Read-back wird nichts bewegt.
            backup = self._new_precommit_backup_path(final_path)
            if not backup.name or backup.exists():
                return False, "Sicherer Recovery-Pfad fuer Altdatei fehlt"
            updated_journal = dict(journal or {})
            updated_journal["precommit_backup"] = str(backup)
            if not save_progress(updated_journal, expected=journal):
                return False, ("Recovery-Journal fuer Ziel-Transaktion konnte "
                               "nicht sicher geschrieben werden")

            self._active_precommit_backup = backup
            try:
                # Unter Windows/NTFS ersetzt os.rename kein bestehendes Ziel.
                os.rename(str(final_path), str(backup))
            except Exception as e:
                self._active_precommit_backup = None
                return False, f"Bestaetigte Altdatei konnte nicht beansprucht werden: {e}"

            moved_state, moved_identity = _output_target_snapshot(backup)
            expected_identity = getattr(job, "output_expected_identity", None)
            if moved_state != "file" or moved_identity != expected_identity:
                restored, restore_error = self._restore_claimed_target(
                    backup, final_path)
                detail = ("Zieldatei wurde im Commit-Rennen ausgetauscht; "
                          "fremde Datei wurde nicht ersetzt")
                if not restored:
                    detail += (f"; sie blieb unter {backup}; "
                               f"Restore: {restore_error}")
                return False, detail

            partial_state, validated_identity = _output_target_snapshot(
                partial_path)
            if partial_state != "file" or validated_identity is None:
                return False, "Validierte Teilausgabe ist vor dem Commit nicht pruefbar"

            # Die bestaetigte Altdatei bleibt unter ihrem eindeutigen
            # Recovery-Namen erhalten. Ein automatisches Loeschen vor oder nach
            # dem Publish wuerde wieder ein Fenster oeffnen, in dem bei einem
            # gleichzeitig belegten Ziel entweder Alt- oder Neudaten verloren
            # gehen koennten.
            published, publish_error = self._publish_no_clobber(
                partial_path, final_path)
            if not published:
                # Wenn das alte Backup noch existiert und der oeffentliche Pfad
                # frei blieb, darf es no-clobber restauriert werden. Eine spaet
                # erschienene fremde Datei gewinnt immer; die validierte Partial
                # bleibt daneben erhalten.
                restore_note = ""
                if _output_target_snapshot(backup)[0] == "file":
                    restored, restore_error = self._restore_claimed_target(
                        backup, final_path)
                    if not restored:
                        restore_note = (f"; bisherige Datei blieb unter {backup}; "
                                        f"Restore: {restore_error}")
                return False, (publish_error + restore_note)

            # _publish_no_clobber hat den linearen Commit-Punkt bereits
            # identitaetsgeprueft. Ein spaeterer Pfadtausch ist externe
            # Nach-Commit-Aktivitaet und darf keinen falschen Recovery-Pfad
            # vortaeuschen. Das absichtlich behaltene Backup ist nun geloest;
            # das Journal darf nach erfolgreicher Jobfinalisierung verschwinden.
            self._active_precommit_backup = None
            backup_note = ("Vorherige Zieldatei blieb als Sicherheitskopie "
                           f"erhalten: {backup}")
            notes = "; ".join(part for part in (
                publish_error, backup_note) if part)
            try:
                self._log(f"[INFO] {backup_note}", "DarkGreen")
            except Exception:
                pass
            if publish_error:
                try:
                    self._log(f"[WARN] {publish_error}", "OrangeRed")
                except Exception:
                    pass
            return True, notes
        except Exception as e:
            return False, f"Sicherer Ziel-Commit nicht ausfuehrbar: {e}"

    @staticmethod
    def _new_partial_path(final_path: Path) -> Path:
        """Kollisionsresistenter Teildateipfad neben dem Ziel; wirft nie."""
        try:
            p = Path(final_path)
            token = (
                f"{os.getpid()}-{threading.get_ident()}-{time.time_ns()}-"
                f"{secrets.token_hex(16)}")
            suffix = p.suffix or ".mkv"
            stem = p.stem if p.suffix else p.name
            return p.with_name(f".{stem}.{token}.partial{suffix}")
        except Exception:
            return Path()

    def _validate_output(self, mkv_path: Path, *, expected_video: int,
                         expected_audio: int,
                         expected_subtitles: int) -> tuple[bool | None, str]:
        """Prüft eine Teilausgabe vor dem atomaren Commit. Wirft nie."""
        try:
            p = Path(mkv_path)
            if not p.is_file():
                return False, "Teilausgabe fehlt"
            if p.stat().st_size <= 4:
                return False, "Teilausgabe ist leer oder unvollständig"
            with p.open("rb") as fh:
                if fh.read(4) != b"\x1a\x45\xdf\xa3":
                    return False, "Matroska/EBML-Kopf fehlt"

            videos, audios, subtitles = self._identify(p)
            actual = (len(videos), len(audios), len(subtitles))
            expected = (int(expected_video), int(expected_audio),
                        int(expected_subtitles))
            if actual != expected:
                return False, ("Spuranzahl weicht ab: "
                               f"erwartet {expected[0]}V/{expected[1]}A/"
                               f"{expected[2]}S, gefunden "
                               f"{actual[0]}V/{actual[1]}A/{actual[2]}S")
            if actual[0] < 1 or actual[1] < 1:
                return False, "Video- oder Audiospur fehlt"
            scan_ok, scan_issues = self._scan_integrity(p)
            if scan_ok is not True:
                detail = "; ".join(scan_issues or []) or "unbekannter Fehler"
                return scan_ok, f"Dateiende nicht vollstaendig verifiziert: {detail}"
            return True, ""
        except Exception as e:
            return False, f"Ausgabe nicht prüfbar: {type(e).__name__}: {e}"

    def _scan_integrity(self, mkv_path: Path):
        """Paket-Vollscan als ueberschreibbarer, nie werfender Adapter."""
        try:
            from .postprocess import packet_scan
            return packet_scan(mkv_path, getattr(self, "ffmpeg", ""))
        except Exception as e:
            return None, [f"Vollscan nicht ausfuehrbar: {type(e).__name__}"]

    def _restore_settings_safely(self) -> bool:
        """Restore ausführen und einen Fehlschlag sichtbar protokollieren."""
        try:
            ok = bool(restore_settings())
            if not ok:
                self._log("[FEHLER] MakeMKV-Einstellungen konnten nicht "
                          "wiederhergestellt werden.", "Red")
            return ok
        except Exception as e:
            try:
                self._log(f"[FEHLER] Settings-Restore: {e}", "Red")
            except Exception:
                pass
            return False

    def _finalize_workspace(self, tmp_dir: Path, *, clear_journal: bool = True) -> bool:
        """Räumt Jobdaten auf und beendet die Settings-Transaktion. Wirft nie.

        Das Fortschrittsjournal darf erst verschwinden, wenn sowohl das
        Arbeitsverzeichnis nachweislich entfernt als auch ``settings.conf``
        erfolgreich wiederhergestellt wurde. Bei Recovery-Ausgaben kann der
        Aufrufer ``clear_journal=False`` setzen.
        """
        try:
            cleanup_ok = bool(self._cleanup(tmp_dir, None))
        except Exception:
            cleanup_ok = False
        try:
            settings_ok = bool(self._restore_settings_safely())
        except Exception:
            settings_ok = False

        if not clear_journal:
            return cleanup_ok and settings_ok
        try:
            active_partial = self._active_partial_path
            partial_ok = not (active_partial is not None
                              and Path(active_partial).exists())
            if partial_ok:
                self._active_partial_path = None
        except Exception:
            partial_ok = False
        try:
            active_backup = self._active_precommit_backup
            backup_ok = not (active_backup is not None
                             and Path(active_backup).exists())
            if backup_ok:
                self._active_precommit_backup = None
        except Exception:
            backup_ok = False
        if not (cleanup_ok and settings_ok and partial_ok and backup_ok):
            try:
                self._log("[Recovery] Fortschrittsjournal bleibt erhalten; "
                          "Cleanup, Partial-Entfernung oder Settings-Restore "
                          "war unvollständig.",
                          "DarkOrange")
            except Exception:
                pass
            return False

        try:
            journal_ok = bool(clear_progress())
        except Exception:
            journal_ok = False
        if not journal_ok:
            try:
                self._log("[Recovery] Fortschrittsjournal konnte nicht entfernt "
                          "werden und bleibt für den nächsten Start aktiv.",
                          "OrangeRed")
            except Exception:
                pass
        return journal_ok

    def _log(self, msg: str, color: str = "Black"):
        self.on_log(msg, color)
        progress = RipProgress()
        progress.log_line = msg
        self.on_progress(progress)

    def _cleanup(self, tmp_dir: Path, tmp_mkv: Path | None) -> bool:
        """Löscht nur das eindeutige Jobverzeichnis und bestätigt den Erfolg."""
        try:
            p = Path(tmp_dir).resolve()
            if p.parent.name != "_tmp_rip" or not p.name.startswith("job-"):
                self._log(f"[WARN] Unsicheres Cleanup-Ziel übersprungen: {p}",
                          "OrangeRed")
                return False
            if p.exists():
                shutil.rmtree(p)
            if p.exists():
                self._log(f"[WARN] Arbeitsverzeichnis blieb erhalten: {p}",
                          "OrangeRed")
                return False
            if self._active_tmp_dir is not None:
                try:
                    if Path(self._active_tmp_dir).resolve() == p:
                        self._active_tmp_dir = None
                except Exception:
                    pass
            # Leeren Sammelordner entfernen, aber niemals Inhalte anderer Jobs.
            try:
                p.parent.rmdir()
            except OSError:
                pass
            return True
        except Exception as e:
            try:
                self._log(f"[WARN] Job-Cleanup fehlgeschlagen: {e}", "OrangeRed")
            except Exception:
                pass
            return False


def _makemkv_progress_percent(line):
    """Parse one PRGV robot line into 0..99, otherwise ``None``."""
    try:
        if not isinstance(line, str) or not line.startswith("PRGV:"):
            return None
        parts = line[5:].split(",")
        if len(parts) < 3:
            return None
        current = int(parts[0])
        maximum = int(parts[2])
        if current < 0 or maximum <= 0:
            return None
        return max(0, min(99, int(current * 100 / maximum)))
    except Exception:
        return None


def _makemkv_error_message(line):
    """Extract a MakeMKV error-level MSG text from one complete line."""
    try:
        if (not isinstance(line, str) or not line.startswith("MSG:")
                or ",1," not in line):
            return ""
        match = re.search(r'"([^"]+)"\s*$', line)
        return match.group(1) if match else ""
    except Exception:
        return ""


def _has_disc_error(log_content: str) -> bool:
    """Erkennt Disc-Lesefehler in MakeMKV-Log; wirft nie."""
    try:
        error_patterns = (
            "read error", "drive error", "medium error",
            "disc read failed", "i/o error",
        )
        low = str(log_content or "").lower()
        return any(pattern in low for pattern in error_patterns)
    except Exception:
        return False


# ── Disc-Scan ────────────────────────────────────────────────────────────────

def _kill_tree(proc) -> None:
    """Beendet einen Prozess samt Kindprozessen hart (Windows: taskkill /T).
    makemkvcon startet Hilfsprozesse, die sonst die Pipe offen halten. Wirft nie."""
    if not proc:
        return
    try:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       creationflags=0x08000000,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=10)
    except Exception:
        pass
    try:
        proc.kill()
        proc.communicate(timeout=5)
    except Exception:
        pass


# Öffentlicher Alias für die GUI (Stopp-Knopf bricht laufenden Scan ab)
kill_process_tree = _kill_tree


def _makemkv_disc_root_for_index(
        makemkv_path, disc_index, media_type="BD") -> str | None:
    """Resolve one MakeMKV index to its exact mounted BD/DVD root."""
    try:
        executable = str(makemkv_path or "").strip()
        if (not executable or isinstance(disc_index, bool)
                or not isinstance(disc_index, int) or disc_index < 0):
            return None
        ok, raw = list_drives(executable)
        if not ok:
            return None
        _titles, drives, _name = parse_scan_output(raw)
        matches = [
            drive for drive in drives
            if int(getattr(drive, "index", -1)) == disc_index
        ]
        if len(matches) != 1:
            return None
        letter = str(getattr(
            matches[0], "drive_letter", "") or "").rstrip(":").strip()
        if re.fullmatch(r"[A-Za-z]", letter) is None:
            return None
        kind = str(media_type or "").upper()
        if kind == "BD":
            return normalize_bdmv_root(f"{letter.upper()}:\\")
        if kind == "DVD":
            return normalize_dvd_root(f"{letter.upper()}:\\")
        return None
    except Exception:
        return None


def _same_local_root(left, right) -> bool:
    """Compare two already-canonical local roots with Windows semantics."""
    try:
        if not left or not right:
            return False
        return (os.path.normcase(os.path.normpath(str(left)))
                == os.path.normcase(os.path.normpath(str(right))))
    except Exception:
        return False


def makemkv_source_for_job(
        job, *, makemkv_path=None, is_cancelled=None,
        on_progress=None) -> str | None:
    """Resolve exactly one MakeMKV source for a rip job. Never raises.

    Folder jobs are freshly validated and always use ``file:``. An invalid or
    stale folder therefore cannot silently fall back to ``disc:0``.
    """
    try:
        folder = str(getattr(job, "folder_path", "") or "").strip()
        iso = str(getattr(job, "iso_path", "") or "").strip()
        if folder and iso:
            return None
        if folder:
            if (str(getattr(job, "iso_fingerprint", "") or "")
                    or str(getattr(job, "disc_media_type", "") or "")
                    or str(getattr(job, "disc_bdmv_root", "") or "")
                    or str(getattr(job, "disc_dvd_root", "") or "")
                    or str(getattr(job, "disc_fingerprint", "") or "")):
                return None
            root = normalize_bdmv_root(folder)
            expected = str(getattr(job, "folder_fingerprint", "") or "")
            current = (bdmv_source_fingerprint(
                root, is_cancelled=is_cancelled) if root else None)
            if not root or not expected or current != expected:
                return None
            return f"file:{os.path.normpath(root)}"
        if iso:
            if (str(getattr(job, "folder_fingerprint", "") or "")
                    or str(getattr(job, "disc_media_type", "") or "")
                    or str(getattr(job, "disc_bdmv_root", "") or "")
                    or str(getattr(job, "disc_dvd_root", "") or "")
                    or str(getattr(job, "disc_fingerprint", "") or "")):
                return None
            expected = str(getattr(job, "iso_fingerprint", "") or "")
            current = iso_source_fingerprint(
                iso, is_cancelled=is_cancelled,
                on_progress=on_progress, phase="rip_preflight")
            if (re.fullmatch(r"iso4:[0-9a-f]{64}", expected) is None
                    or current != expected):
                return None
            return f"iso:{os.path.normpath(iso)}"
        index = getattr(job, "disc_index", None)
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            return None
        if (str(getattr(job, "folder_fingerprint", "") or "")
                or str(getattr(job, "iso_fingerprint", "") or "")):
            return None
        media_type = str(
            getattr(job, "disc_media_type", "") or "").strip().upper()
        if media_type not in {"BD", "DVD"}:
            return None
        bdmv_root_raw = str(getattr(job, "disc_bdmv_root", "") or "")
        dvd_root_raw = str(getattr(job, "disc_dvd_root", "") or "")
        disc_expected = str(getattr(job, "disc_fingerprint", "") or "")
        if ((media_type == "BD"
                and (not bdmv_root_raw or dvd_root_raw
                     or re.fullmatch(
                         r"bdmv3:[0-9a-f]{64}",
                         disc_expected) is None))
                or (media_type == "DVD"
                    and (not dvd_root_raw or bdmv_root_raw
                         or re.fullmatch(
                             r"dvd1:[0-9a-f]{64}",
                             disc_expected) is None))):
            return None
        disc_root = (
            normalize_bdmv_root(bdmv_root_raw)
            if media_type == "BD"
            else normalize_dvd_root(dvd_root_raw))
        # MakeMKV-Indizes sind nicht stabil: ein gemountetes ISO oder ein
        # weiteres Laufwerk kann ``disc:N`` neu nummerieren. Den Index
        # deshalb vor UND nach dem Vollbaum-Fingerprint an denselben
        # Laufwerksroot binden. Ohne MakeMKV-Beleg kein physischer Rip.
        mapped_before = _makemkv_disc_root_for_index(
            makemkv_path, index, media_type)
        if (not disc_root
                or not _same_local_root(mapped_before, disc_root)):
            return None
        disc_current = (
            bdmv_source_fingerprint(
                disc_root, is_cancelled=is_cancelled)
            if media_type == "BD"
            else dvd_source_fingerprint(
                disc_root, is_cancelled=is_cancelled))
        mapped_after = _makemkv_disc_root_for_index(
            makemkv_path, index, media_type)
        if (disc_current != disc_expected
                or not _same_local_root(mapped_after, disc_root)):
            return None
        return f"disc:{index}"
    except Exception:
        return None


def makemkv_scan_sources(disc_index: int, iso_path: str = "",
                         folder_path: str = "") -> tuple[str, ...] | None:
    """Build an unambiguous ordered MakeMKV scan source list. Never raises."""
    try:
        iso = str(iso_path or "").strip()
        folder = str(folder_path or "").strip()
        if folder and iso:
            return None
        if folder:
            root = normalize_bdmv_root(folder)
            return (f"file:{os.path.normpath(root)}",) if root else None
        if iso:
            normalized = os.path.normpath(iso)
            return (f"iso:{normalized}", f"file:{normalized}")
        if (isinstance(disc_index, bool) or not isinstance(disc_index, int)
                or disc_index < 0):
            return None
        return (f"disc:{disc_index}",)
    except Exception:
        return None


def scan_disc(makemkv: str, disc_index: int,
              iso_path: str = "",
              on_line: Callable[[str], None] | None = None,
              timeout: int = 90,
              minlength: int = 0,
              on_proc=None,
              is_cancelled=None,
              folder_path: str = "") -> tuple[bool, str]:
    """
    Führt makemkvcon -r info aus und gibt (ok, raw_output) zurück.
    on_line: optional Callback für Echtzeit-Zeilen.
    timeout: max. Sekunden pro Quelle. Für ISO/Blu-ray großzügig wählen –
    komplexe Discs mit vielen Segmenten brauchen mehrere Minuten zum Analysieren.
    minlength: Mindest-Titellänge in Sekunden (--minlength). >0 überspringt die
    tausenden kurzen Fake-Playlists mancher Schutz-Discs -> viel schnellerer Scan.
    on_proc: Callback(Popen) – bekommt den laufenden makemkvcon-Prozess (zum Abbrechen).
    is_cancelled: Callable()->bool – True bricht den Scan ab (Prozess wird gekillt).
    """
    # Quellen: ISO zuerst als iso:, dann als file: (Fallback – manche MakeMKV-
    # Setups lesen ISO-Images nur über file:). Physische/virtuelle Disc: disc:N.
    sources = makemkv_scan_sources(disc_index, iso_path, folder_path)
    if not sources:
        return False, "# QUELLE ungueltig, mehrdeutig oder nicht mehr vorhanden.\n"

    raw = ""
    rc  = None
    for source in sources:
        if is_cancelled and is_cancelled():
            return False, "# ABGEBROCHEN durch Benutzer.\n"
        cmd = [makemkv, "-r", "--noscan"]
        if minlength and minlength > 0:
            cmd.append(f"--minlength={int(minlength)}")
        cmd += ["info", source]
        try:
            p = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
                creationflags=0x08000000,
            )
        except FileNotFoundError:
            return False, f"MakeMKV nicht gefunden: {makemkv}"
        if on_proc:
            try:
                on_proc(p)        # Prozess registrieren -> per Stopp killbar
            except Exception:
                pass

        # Ausgabe LIVE zeilenweise lesen (Reader-Thread + Queue): so ist der
        # Fortschritt sofort sichtbar (on_line) und Timeout/Abbruch greifen jederzeit.
        # makemkvcon startet Hilfsprozesse, die die Pipe offen halten -> bei Timeout/
        # Abbruch wird der KOMPLETTE Prozessbaum hart beendet.
        outq: "queue.Queue" = queue.Queue()

        def _reader(pipe, qq):
            try:
                for line in iter(pipe.readline, ""):
                    qq.put(line)
            except Exception:
                pass
            finally:
                qq.put(None)      # EOF-Marker

        rt = threading.Thread(target=_reader, args=(p.stdout, outq), daemon=True)
        rt.start()

        lines = []
        deadline  = time.time() + max(5, int(timeout))
        timed_out = False
        user_cancel = False
        while True:
            if is_cancelled and is_cancelled():
                user_cancel = True
                break
            if time.time() > deadline:
                timed_out = True
                break
            try:
                item = outq.get(timeout=0.3)
            except queue.Empty:
                if p.poll() is not None:     # Prozess fertig + Queue leer -> durch
                    break
                continue
            if item is None:                 # EOF vom Reader
                break
            lines.append(item)
            if on_line:
                try:
                    on_line(item.rstrip("\r\n"))
                except Exception:
                    pass

        if timed_out or user_cancel:
            _kill_tree(p)
        else:
            try:
                p.wait(timeout=5)
            except Exception:
                _kill_tree(p)
        rc  = p.returncode if p.returncode is not None else -1
        raw = "".join(lines)

        if user_cancel:
            return False, "# ABGEBROCHEN durch Benutzer.\n"
        if timed_out:
            raw = (f"# TIMEOUT ({timeout}s) bei {source} – MakeMKV antwortet nicht "
                   f"(laeuft MakeMKV evtl. noch und sperrt die Engine?).\n") + raw
        if "TINFO:" in raw:        # Titel gefunden -> diese Quelle passt
            break

    # Roh-Scan zur Diagnose ablegen (immer, auch ISO)
    try:
        dbg = Path(__file__).resolve().parents[2] / "debug_scan.txt"
        dbg.write_text(f"# SOURCES: {sources}\n# RC: {rc}\n\n" + raw,
                       encoding="utf-8", errors="replace")
    except Exception:
        pass
    # Erfolg nur bei tatsächlich gefundenen Titeln und beendetem MakeMKV-Lauf.
    # Ein Timeout/leerer Fehler-Output darf nie als grüner Scan weiterlaufen.
    ok_scan = (not timed_out and rc in (0, 1) and "TINFO:" in raw)
    return bool(ok_scan), raw


def list_drives(makemkv: str) -> tuple[bool, str]:
    """Listet alle Laufwerke via makemkvcon -r --noscan info disc:9999."""
    cmd = [makemkv, "-r", "--noscan", "info", "disc:9999"]
    try:
        r = subprocess.run(
            cmd, capture_output=True, text=True, timeout=15,
            encoding="utf-8", errors="replace",
            creationflags=0x08000000,
        )
        return True, r.stdout + r.stderr
    except FileNotFoundError:
        return False, f"MakeMKV nicht gefunden: {makemkv}"
    except Exception as e:
        return False, str(e)


def eject_disc(drive_letter: str) -> bool:
    """Wirft Disc aus. drive_letter z.B. 'D' oder 'D:'."""
    import ctypes
    letter = (drive_letter or "").rstrip(":").strip()
    if not letter:
        return False
    try:
        # Windows: CreateFile + IOCTL_STORAGE_EJECT_MEDIA
        GENERIC_READ  = 0x80000000
        FILE_SHARE_RW = 0x3
        OPEN_EXISTING = 3
        IOCTL_EJECT   = 0x2D4808
        k32 = ctypes.windll.kernel32
        k32.CreateFileW.restype = ctypes.c_void_p
        h = k32.CreateFileW(
            f"\\\\.\\{letter}:", GENERIC_READ,
            FILE_SHARE_RW, None, OPEN_EXISTING, 0, None
        )
        if h is None or h == ctypes.c_void_p(-1).value:
            return False
        bytes_ret = ctypes.c_ulong(0)
        # Rueckgabe EHRLICH pruefen: bei virtuellen ISO-Laufwerken schlaegt
        # der Auswurf-Befehl gern fehl – frueher meldete die Funktion trotzdem
        # True, und das Protokoll behauptete "ausgeworfen", obwohl nichts
        # passiert war. Virtuelle Laufwerke haengt isomount.dismount_letter()
        # aus (siehe GUI _eject).
        ok = k32.DeviceIoControl(
            ctypes.c_void_p(h), IOCTL_EJECT, None, 0, None, 0,
            ctypes.byref(bytes_ret), None
        )
        k32.CloseHandle(ctypes.c_void_p(h))
        return bool(ok)
    except Exception:
        return False
