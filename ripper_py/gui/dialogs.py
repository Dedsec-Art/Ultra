# gui/dialogs.py  –  Abschluss-Popups + Einstellungen (Ultra-Design)
#
# SettingsPanel: einbettbares Einstellungs-Formular (View „Einstellungen").
# SettingsDialog: Kompatibilitaets-Wrapper als Toplevel um das Panel.
from tkinter import filedialog
from pathlib import Path

from . import localized_ctk as ctk
from . import localized_tk as tk

from ..core.utils import format_size
from . import ultra
from . import theme as T
from . import preferences as UI_PREFS

# Legacy-Aliase (alte Aufrufer/Imports)
C_BLUE   = T.C_ACCENT
C_BLUE_H = T.C_ACCENT_H
C_GRAY   = T.C_MUTED
C_CARD   = T.C_CARD
C_CARD2  = T.C_CARD2
C_HEAD   = T.C_HEAD


class FilmDoneDialog(ctk.CTkToplevel):
    """Abschluss-Popup für Filme: zeigt gespeicherte Infos, nur OK-Button."""
    def __init__(self, parent, mkv_path: Path, audio_tracks: list[str], sub_tracks: list[str]):
        super().__init__(parent)
        self.title("Rip abgeschlossen")
        self.resizable(False, False)
        self.configure(fg_color=T.C_PAPER)
        self.grab_set()
        self.lift()
        self.focus_force()

        sz = format_size(mkv_path.stat().st_size) if mkv_path.exists() else "?"

        f = ctk.CTkFrame(self, fg_color="transparent")
        f.pack(padx=24, pady=18, fill="both", expand=True)

        ctk.CTkLabel(f, text="✓  Film gespeichert", font=ultra.subtitle(),
                     text_color=T.C_SUCCESS_INK).pack(anchor="w")
        ctk.CTkLabel(f, text=mkv_path.name, wraplength=430, justify="left",
                     font=ultra.mono(11), text_color=T.C_INK,
                     localize=False).pack(anchor="w", pady=(8, 0))
        ctk.CTkLabel(f, text=f"Größe: {sz}", font=ultra.ui(12),
                     text_color=T.C_INK2).pack(anchor="w")

        if audio_tracks:
            ctk.CTkLabel(f, text="Audio: " + "  |  ".join(audio_tracks),
                         wraplength=430, justify="left", font=ultra.ui(11),
                         text_color=T.C_INK2).pack(anchor="w")
        if sub_tracks:
            ctk.CTkLabel(f, text="Untertitel: " + "  |  ".join(sub_tracks),
                         wraplength=430, justify="left", font=ultra.ui(11),
                         text_color=T.C_INK2).pack(anchor="w")

        self._btn_ok = ultra.primary_button(f, "OK", self.destroy, width=110)
        self._btn_ok.pack(pady=(16, 0))
        self.bind("<Escape>", lambda _event: self.destroy())
        self.after(50, self._btn_ok.focus_set)
        self._center(parent)

    def _center(self, parent):
        self.update_idletasks()
        pw = parent.winfo_x() + parent.winfo_width() // 2
        ph = parent.winfo_y() + parent.winfo_height() // 2
        w, h = self.winfo_width(), self.winfo_height()
        self.geometry(f"+{pw - w//2}+{ph - h//2}")


class SerieDoneDialog(ctk.CTkToplevel):
    """
    Abschluss-Popup für Serien/Anime:
    - 'OK – Beenden': schliesst
    - 'Weiter mit Episode N': ruft on_next() auf
    - 'Nächste Disc (Disc N)': ruft on_next_disc() auf (optional)
    """
    def __init__(self, parent, mkv_path: Path, next_ep: int,
                 audio_tracks: list[str], sub_tracks: list[str],
                 on_next, on_done, next_disc: int | None = None,
                 on_next_disc=None):
        super().__init__(parent)
        self.title("Episode gespeichert")
        self.resizable(False, False)
        self.configure(fg_color=T.C_PAPER)
        self.grab_set()
        self.lift()
        self.focus_force()
        self._on_next      = on_next
        self._on_done      = on_done
        self._on_next_disc = on_next_disc

        sz = format_size(mkv_path.stat().st_size) if mkv_path.exists() else "?"

        f = ctk.CTkFrame(self, fg_color="transparent")
        f.pack(padx=24, pady=18, fill="both", expand=True)

        ctk.CTkLabel(f, text="✓  Episode gespeichert",
                     font=ultra.subtitle(),
                     text_color=T.C_SUCCESS_INK).pack(anchor="w")
        ctk.CTkLabel(f, text=mkv_path.name, wraplength=430, justify="left",
                     font=ultra.mono(11), text_color=T.C_INK,
                     localize=False).pack(anchor="w", pady=(8, 0))
        ctk.CTkLabel(f, text=f"Größe: {sz}", font=ultra.ui(12),
                     text_color=T.C_INK2).pack(anchor="w")
        if audio_tracks:
            ctk.CTkLabel(f, text="Audio: " + "  |  ".join(audio_tracks),
                         wraplength=430, font=ultra.ui(11),
                         text_color=T.C_INK2).pack(anchor="w")
        if sub_tracks:
            ctk.CTkLabel(f, text="Untertitel: " + "  |  ".join(sub_tracks),
                         wraplength=430, font=ultra.ui(11),
                         text_color=T.C_INK2).pack(anchor="w")

        btn_frame = ctk.CTkFrame(f, fg_color="transparent")
        btn_frame.pack(fill="x", pady=(16, 0))

        ultra.ghost_button(btn_frame, "OK – Beenden", self._done,
                          width=130).pack(side="left", padx=(0, 6))
        self._btn_next = ultra.primary_button(
            btn_frame, f"▶  Weiter E{next_ep}", self._next, width=150)
        self._btn_next.pack(side="left", padx=(0, 6))

        if next_disc is not None and on_next_disc is not None:
            ultra.ghost_button(btn_frame, f"◎  Nächste Disc ({next_disc})",
                              self._disc, width=180,
                              text_color=T.C_ACCENT_INK).pack(side="left")

        self.bind("<Escape>", lambda _event: self._done())
        self.after(50, self._btn_next.focus_set)
        self._center(parent)

    def _next(self):
        self.destroy()
        self._on_next()

    def _disc(self):
        self.destroy()
        if self._on_next_disc:
            self._on_next_disc()

    def _done(self):
        self.destroy()
        self._on_done()

    def _center(self, parent):
        self.update_idletasks()
        pw = parent.winfo_x() + parent.winfo_width() // 2
        ph = parent.winfo_y() + parent.winfo_height() // 2
        w, h = max(self.winfo_width(), 460), self.winfo_height()
        self.geometry(f"+{pw - w//2}+{ph - h//2}")


# ══════════════════════════════════════════════════════════════════════════════
#  Einstellungen
# ══════════════════════════════════════════════════════════════════════════════

class SettingsPanel(ctk.CTkFrame):
    """Einbettbares Einstellungs-Formular mit ALLEN Konfigurationsoptionen –
    inklusive der Ultra-Werkzeuge (GPU-Encoding, Jellyfin, Untertitel-Download,
    Watch-Folder, Reihenfolge/Kapitel, Profile)."""

    def __init__(self, parent, cfg: dict, on_save):
        super().__init__(parent, fg_color="transparent")
        self._cfg     = dict(cfg)
        self._on_save = on_save
        self._cfg_vars = {}
        self._build_ui()

    # ── Bausteine ─────────────────────────────────────────────────────────────

    def _card(self, title):
        c = ultra.card(self._scroll)
        c.pack(fill="x", pady=(0, 12))
        ultra.section_label(c, title).pack(anchor="w", padx=16, pady=(12, 2))
        return c

    def _row(self, parent, label, key, placeholder="", secret=False):
        ctk.CTkLabel(parent, text=label, anchor="w", font=ultra.body(),
                     text_color=T.C_INK).pack(fill="x", padx=16, pady=(6, 0))
        var = ctk.StringVar(value=self._cfg.get(key, ""))
        e = ultra.text_field(parent, textvariable=var,
                            placeholder_text=placeholder,
                            font=ultra.mono(T.TYPE_CAPTION),
                            show="•" if secret else "")
        e.pack(fill="x", padx=16, pady=(0, 2))
        self._cfg_vars[key] = var
        return e

    def _browse_row(self, parent, label, key, directory=True):
        ctk.CTkLabel(parent, text=label, anchor="w", font=ultra.body(),
                     text_color=T.C_INK).pack(fill="x", padx=16, pady=(6, 0))
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 2))
        var = ctk.StringVar(value=self._cfg.get(key, ""))
        ultra.text_field(row, textvariable=var,
                        font=ultra.mono(T.TYPE_CAPTION)).pack(
            side="left", fill="x", expand=True)

        def _pick():
            p = (filedialog.askdirectory(title=label) if directory
                 else filedialog.askopenfilename(title=label))
            if p:
                var.set(p)
        ultra.ghost_button(row, "Wählen …", _pick, width=104,
                          height=T.CONTROL_HEIGHT_MD,
                          font_size=T.TYPE_CAPTION).pack(side="left",
                                                        padx=(8, 0))
        self._cfg_vars[key] = var

    def _switch(self, parent, title, subtitle, key, default="0"):
        # default = Wert, wenn der Schluessel noch nie gespeichert wurde –
        # MUSS zum Code-Default des Features passen (z.B. PreviewChain "1"),
        # sonst zeigt der Schalter faelschlich "aus" an.
        var = ctk.BooleanVar(value=str(self._cfg.get(key, default)) == "1")
        ultra.switch_row(parent, title, subtitle, var).pack(
            fill="x", padx=16, pady=6)
        self._cfg_vars[key] = var

    def _option(self, parent, label, key, values, default=""):
        ctk.CTkLabel(parent, text=label, anchor="w", font=ultra.body(),
                     text_color=T.C_INK).pack(fill="x", padx=16, pady=(6, 0))
        var = ctk.StringVar(value=self._cfg.get(key, default) or default)
        ctk.CTkOptionMenu(parent, variable=var, values=values,
                          height=T.CONTROL_HEIGHT_MD,
                          corner_radius=T.R_FIELD,
                          fg_color=T.C_FIELD, button_color=T.C_ACCENT,
                          button_hover_color=T.C_ACCENT_H,
                          text_color=T.C_INK, font=ultra.body(),
                          dropdown_fg_color=T.C_PAPER,
                          dropdown_text_color=T.C_INK,
                          dropdown_hover_color=T.C_ACCENT_SOFT).pack(
            fill="x", padx=16, pady=(0, 2))
        self._cfg_vars[key] = var

    def _hint(self, parent, text):
        ctk.CTkLabel(parent, text=text, anchor="w", justify="left",
                     wraplength=620, font=ultra.caption_font(),
                     text_color=T.C_MUTED).pack(fill="x", padx=16, pady=(2, 2))

    def _pad(self, parent):
        ctk.CTkLabel(parent, text="", height=4).pack(pady=(0, 4))

    # ── Formular ─────────────────────────────────────────────────────────────

    def _build_ui(self):
        self._scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self._scroll.pack(fill="both", expand=True)

        # ── Erscheinungsbild (Hell / Dunkel) ───────────────────────────────
        cT = self._card("Erscheinungsbild")
        ctk.CTkLabel(cT, text="Design-Modus", anchor="w", font=ultra.body(),
                     text_color=T.C_INK).pack(fill="x", padx=16, pady=(6, 0))
        self._theme_var = ctk.StringVar(
            value=UI_PREFS.theme_label(self._cfg.get("Theme", "system")))
        ctk.CTkOptionMenu(cT, variable=self._theme_var,
                          values=["System", "Hell", "Dunkel"],
                          height=T.CONTROL_HEIGHT_MD,
                          corner_radius=T.R_FIELD,
                          fg_color=T.C_FIELD, button_color=T.C_ACCENT,
                          button_hover_color=T.C_ACCENT_H,
                          text_color=T.C_INK, font=ultra.body(),
                          dropdown_fg_color=T.C_PAPER,
                          dropdown_text_color=T.C_INK,
                          dropdown_hover_color=T.C_ACCENT_SOFT).pack(
            fill="x", padx=16, pady=(0, 2))
        self._hint(cT, "System folgt automatisch der Windows-Einstellung. "
                       "Hell und Dunkel verwenden die kontrastgeprüfte warme "
                       "Ultra-Palette mit Terracotta-Akzent.")
        ctk.CTkLabel(cT, text="Sprache", anchor="w", font=ultra.body(),
                     text_color=T.C_INK).pack(
                         fill="x", padx=16, pady=(6, 0))
        self._language_var = ctk.StringVar(
            value=UI_PREFS.language_label(
                self._cfg.get("Language", "de")))
        ctk.CTkOptionMenu(
            cT, variable=self._language_var,
            values=["Deutsch", "Englisch"],
            height=T.CONTROL_HEIGHT_MD,
            corner_radius=T.R_FIELD,
            fg_color=T.C_FIELD, button_color=T.C_ACCENT,
            button_hover_color=T.C_ACCENT_H,
            text_color=T.C_INK, font=ultra.body(),
            dropdown_fg_color=T.C_PAPER,
            dropdown_text_color=T.C_INK,
            dropdown_hover_color=T.C_ACCENT_SOFT).pack(
                fill="x", padx=16, pady=(0, 2))
        self._hint(
            cT,
            "Die Sprache der Oberfläche wird sofort nach dem Speichern "
            "umgestellt. Fachwerte, Dateinamen und Metadaten bleiben "
            "unverändert.")
        self._cfg_vars["Language"] = self._language_var
        self._option(cT, "Oberflächen-Skalierung", "UIScaling",
                     [f"{value}%" for value in UI_PREFS.SCALING_CHOICES],
                     f"{UI_PREFS.SCALING_DEFAULT_PERCENT}%")
        self._switch(cT, "Bewegung reduzieren",
                     "Unterdrückt rein dekorative Animationen; laufende "
                     "Vorgänge und Fortschritt bleiben sichtbar.",
                     "ReducedMotion")
        self._pad(cT)

        # ── Profile / Presets ──────────────────────────────────────────────
        cP = self._card("Profile / Presets")
        self._hint(cP, "Ein Profil legt ein benanntes Einstellungs-Set über die "
                       "aktuelle Konfiguration (z. B. „Serie klein (NVENC)“ oder "
                       "„Anime-JP“). Danach unten „Speichern“ nicht vergessen.")
        prow = ctk.CTkFrame(cP, fg_color="transparent")
        prow.pack(fill="x", padx=16, pady=(2, 4))
        _preset_names, _localized_presets = self._preset_choices()
        self._preset_var = ctk.StringVar(value=self._cfg.get("LastPreset", "") or "–")
        self._preset_menu = ctk.CTkOptionMenu(
            prow, variable=self._preset_var, values=_preset_names,
            localize_values=_localized_presets,
            height=32, corner_radius=T.R_CHIP, fg_color=T.C_FIELD,
            button_color=T.C_ACCENT, button_hover_color=T.C_ACCENT_H,
            text_color=T.C_INK, font=ultra.ui(12),
            dropdown_fg_color=T.C_PAPER, dropdown_text_color=T.C_INK,
            dropdown_hover_color=T.C_ACCENT_SOFT)
        self._preset_menu.pack(side="left", fill="x", expand=True)
        ultra.ghost_button(prow, "Anwenden", self._apply_preset_clicked,
                          width=100, height=32, font_size=12).pack(
            side="left", padx=(6, 0))
        ultra.ghost_button(prow, "Aktuelle als Profil …", self._save_preset_clicked,
                          width=150, height=32, font_size=12).pack(
            side="left", padx=(6, 0))
        self._pad(cP)

        # ── Programme / Pfade ──────────────────────────────────────────────
        c1 = self._card("Programme & Pfade")
        self._row(c1, "MakeMKV Pfad",     "MakeMKVPath",  r"C:\Program Files (x86)\MakeMKV\makemkvcon64.exe")
        self._row(c1, "mkvmerge Pfad",    "MkvMergePath", r"C:\Program Files\MKVToolNix\mkvmerge.exe")
        self._row(c1, "mkvpropedit Pfad", "MkvPropPath",  r"C:\Program Files\MKVToolNix\mkvpropedit.exe")
        self._row(c1, "VLC Pfad (Absicherung/Vorschau)", "VlcPath", r"C:\Program Files\VideoLAN\VLC\vlc.exe")
        self._row(c1, "ffmpeg Pfad (Vorschaubilder)", "FfmpegPath", r"C:\ffmpeg\bin\ffmpeg.exe")
        self._pad(c1)

        # ── Ausgabe ────────────────────────────────────────────────────────
        c2 = self._card("Ausgabe")
        self._browse_row(c2, "Ausgabe-Ordner", "OutputFolder")
        self._row(c2, "Episoden pro Disc (für Serien-Start-Episode)", "EpPerDisc", "6")
        self._row(c2, "Mindest-Titellänge Sek. beim Scan (gegen Fake-Playlists; 0 = aus)", "MinLength", "0")
        self._row(c2, "Scan-Timeout in Sekunden (große/geschützte Discs brauchen länger)", "ScanTimeout", "600")
        self._option(c2, "Ordner-Format", "FolderFormat",
                     ["Jellyfin", "Plex", "Kodi", "Custom"], "Jellyfin")
        self._row(c2, "Custom-Muster (bei Ordner-Format „Custom“)",
                  "CustomPattern", "{name} ({year})/{name} ({year}).mkv")
        self._pad(c2)

        # ── Schlüssel ──────────────────────────────────────────────────────
        c3 = self._card("Schlüssel (API)")
        self._row(c3, "TMDB API-Key",     "TmdbApiKey", secret=True)
        self._row(c3, "MakeMKV Beta-Key", "BetaKey")
        self._pad(c3)

        # ── Optionen ───────────────────────────────────────────────────────
        c4 = self._card("Verhalten")
        for title, sub, key in [
                ("ISO automatisch bereitstellen", "Mountet direkt geöffnete ISOs in Windows – nötig, damit die Reihenfolge-Analyse die Disc-Struktur lesen kann.", "AutoMountIso"),
                ("Auto-Start bei Disc-Einlage", "Neue Disc wird automatisch eingelesen.", "AutoStart"),
                ("Disc nach Abschluss auswerfen", "Ideal für das Rippen mehrerer Discs.", "AutoEject"),
                ("SRT aus MKV extrahieren", "Text-Untertitel zusätzlich als .srt ablegen.", "ExtractSrt"),
                ("Reihenfolge automatisch vom bdpl-Tool holen", "Ermittelt die echte Episodenreihenfolge vor dem Auto-Rip.", "UseBdplOrder"),
                ("Extras nach Auto-Rip als Specials (S00) mitrippen", "Aussortierte Extras landen als Staffel 00.", "RipSpecials"),
                ("Vorhandene Folgen im Auto-Rip überspringen", "Bereits gerippte Episoden werden ausgelassen.", "SkipExisting"),
                ("Ton bei Fertigstellung", "Kurzer Hinweiston, wenn ein Rip fertig ist.", "NotifySound")]:
            self._switch(c4, title, sub, key)
        # Laufwerks-Tempo (MakeMKV app_DriveSpeed) – hilft externen USB-Laufwerken
        # und zerkratzten Discs. Anzeige-Label -> MakeMKV-Wert.
        self._speed_map = {
            "Maximum (Standard)": "",
            "Mittel – ca. 4x (ruhiger)": "0=16",
            "Schonend – ca. 2x (externe/zerkratzte Discs)": "0=8",
        }
        _cur_speed = str(self._cfg.get("RipSpeed", "") or "")
        _speed_label = next((k for k, v in self._speed_map.items()
                             if v == _cur_speed), "Maximum (Standard)")
        ctk.CTkLabel(c4, text="Laufwerks-Tempo (bei Leseproblemen an externen Laufwerken)",
                     anchor="w", font=ultra.ui(12), text_color=T.C_INK).pack(
                         fill="x", padx=16, pady=(8, 0))
        self._speed_var = ctk.StringVar(value=_speed_label)
        ctk.CTkOptionMenu(c4, variable=self._speed_var,
                          values=list(self._speed_map), height=32,
                          corner_radius=T.R_CHIP, fg_color=T.C_FIELD,
                          button_color=T.C_ACCENT, button_hover_color=T.C_ACCENT_H,
                          text_color=T.C_INK, font=ultra.ui(12),
                          dropdown_fg_color=T.C_PAPER, dropdown_text_color=T.C_INK,
                          dropdown_hover_color=T.C_ACCENT_SOFT).pack(
                              fill="x", padx=16, pady=(0, 2))
        self._hint(c4, "Standard = Maximum (schnellste Discs). Externe USB-Laufwerke "
                       "oder zerkratzte Discs lesen langsamer oft ZUVERLÄSSIGER "
                       "(weniger Abbrüche). Ändert nie die 1:1-Daten, nur das "
                       "Lesetempo.")
        self._pad(c4)

        # ── Inhaltsprüfung (tvidentify / Gemini) ───────────────────────────
        c5 = self._card("Inhaltsprüfung (tvidentify · Gemini)")
        self._row(c5, "Google-Gemini API-Key (kostenlos via AI Studio)",
                  "GoogleApiKey", "AIza…", secret=True)
        self._row(c5, "Gemini-Modell", "TvIdentifyModel", "gemini-2.5-flash")
        self._row(c5, "tvidentify-Befehl (leer = python -m tvidentify.batch_identifier)",
                  "TvIdentifyCmd", "")
        self._switch(c5, "Automatisch nach unsicherem Auto-Rip per Inhalt prüfen",
                     "Gleicht unsichere Episoden anhand des Bild-/Dialoginhalts ab. "
                     "Ohne Gemini-Key prüft der Anker per Untertitel-Timing "
                     "(OpenSubtitles, ohne KI).",
                     "TvIdentify")
        self._switch(c5, "Vorschau-Kette nach dem Auto-Rip (offline, ohne KI)",
                     "Bestätigt die Episoden-Reihenfolge über die „Nächste Folge“-"
                     "Vorschau am Ende jeder Folge (v.a. Anime). Kostenlos, läuft "
                     "lokal mit ffmpeg – braucht weder Internet noch einen Key.",
                     "PreviewChain", default="1")
        self._pad(c5)

        # ── Nachbearbeitung ────────────────────────────────────────────────
        c6 = self._card("Nachbearbeitung (Spuren · Prüfung · Auto)")
        for title, sub, key in [
                ("Forced-Untertitel automatisch flaggen", "Erzwungene Untertitel werden markiert.", "ForceSubFlag"),
                ("Standard-Audiospur auf bevorzugte Sprache setzen", "Setzt die Default-Spur nach der Sprachliste unten.", "AudioCleanup"),
                ("Gründlicher Decode-Test nach dem Rip", "Langsam, findet aber defekte Rips zuverlässig.", "DeepVerify"),
                ("Voll unbeaufsichtigt", "Keine Dialoge beim Auto-Rip – läuft komplett durch.", "UnattendedMode")]:
            self._switch(c6, title, sub, key)
        self._row(c6, "Bevorzugte Audiosprachen (Komma, erste zuerst)",
                  "PreferAudioLang", "de,ger,deu,en,eng,ja,jpn")
        self._row(c6, "PGS→SRT-Tool (optional, Befehl/Pfad)", "PgsToSrtCmd", "")
        self._pad(c6)

        # ── Reihenfolge & Kapitel ──────────────────────────────────────────
        cR = self._card("Reihenfolge & Kapitel")
        self._switch(cR, "Härtere Reihenfolge-Analyse (Segment-Methode)",
                     "Erkennt Seamless-Branching/Play-All-Strukturen zusätzlich zur bdpl-Methode.",
                     "SegmentOrder")
        self._switch(cR, "Community-Datenbank TheDiscDb abfragen",
                     "Holt von Menschen geprüfte Disc→Episoden-Zuordnungen "
                     "(github.com/TheDiscDb, gecacht) – stärkste Stimme im Konsens.",
                     "DiscDbEnabled")
        self._switch(cR, "Doppelfolgen automatisch an Kapiteln trennen",
                     "Teilt zu lange Dateien (2 Folgen in 1 Titel) nach dem Rip auf.",
                     "AutoChapterSplit")
        self._pad(cR)

        # ── Komprimieren (inkl. GPU) ───────────────────────────────────────
        c7 = self._card("Komprimieren & Lautheit")
        self._row(c7, "HandBrakeCLI-Pfad (leer = automatisch suchen)", "HandBrakePath",
                  r"C:\Program Files\HandBrake\HandBrakeCLI.exe")
        self._option(c7, "Codec (Software oder GPU)", "TranscodeCodec",
                     ["x265", "x264", "av1",
                      "hevc_nvenc", "av1_nvenc", "h264_nvenc",
                      "hevc_qsv", "av1_qsv", "hevc_vce"], "x265")
        self._hint(c7, "GPU-Encoder: hevc_nvenc / av1_nvenc / h264_nvenc (NVIDIA), "
                       "hevc_qsv / av1_qsv (Intel), hevc_vce (AMD) – um ein Vielfaches "
                       "schneller als x265. Für NVIDIA-Karten: hevc_nvenc.")
        self._row(c7, "Qualität (CRF/CQ, kleiner = besser/größer; ~22)", "TranscodeQuality", "22")
        self._row(c7, "Encoder-Preset (slow = kleiner, langsamer)", "TranscodePreset", "medium")
        for title, sub, key in [
                ("Original durch komprimierte Datei ersetzen", "Sonst entsteht eine zweite Datei.", "TranscodeReplace"),
                ("Nach dem Rip automatisch komprimieren", "Läuft direkt nach jedem Rip (dauert!).", "AutoTranscode"),
                ("Nach dem Rip Lautstärke angleichen (EBU R128)", "Gleichmäßige Lautheit über alle Folgen.", "AutoNormalize")]:
            self._switch(c7, title, sub, key)
        self._pad(c7)

        # ── Jellyfin ───────────────────────────────────────────────────────
        cJ = self._card("Jellyfin-Sofortscan")
        self._switch(cJ, "Jellyfin nach jedem Rip aktualisieren",
                     "Stößt direkt nach dem Rip einen Bibliotheks-Scan an.",
                     "JellyfinEnabled")
        self._row(
            cJ, "Server-URL", "JellyfinUrl",
            "http://jellyfin.example.invalid:8096")
        self._row(cJ, "API-Key", "JellyfinApiKey", secret=True)
        self._option(cJ, "Scan-Modus", "JellyfinScanMode", ["global", "path"], "global")
        self._row(cJ, "Pfad-Zuordnung lokal=Server (nur Modus „path“, Komma-Liste)",
                  "JellyfinPathMap", r"D:\Media\Ultra=/media/filme")
        self._pad(cJ)

        # ── Untertitel-Download ────────────────────────────────────────────
        cS = self._card("Untertitel nachladen (subliminal)")
        self._switch(cS, "Fehlende Untertitel nach dem Rip herunterladen",
                     "Lädt fehlende Sprachen per Datei-Hash (benötigt „pip install subliminal“).",
                     "SubDownload")
        self._row(cS, "Gewünschte Sprachen (Komma)", "SubLangs", "de,en")
        self._option(cS, "Anbieter", "SubProvider",
                     ["opensubtitlescom", "opensubtitles", "podnapisi", "gestdown"],
                     "opensubtitlescom")
        self._row(cS, "Benutzername (Anbieter-Konto)", "SubUser")
        self._row(cS, "Passwort", "SubPass", secret=True)
        self._row(cS, "API-Key (falls der Anbieter einen nutzt)", "SubApiKey", secret=True)
        self._row(cS, "subliminal-Pfad (leer = automatisch suchen)", "SubliminalPath")
        self._pad(cS)

        # ── Watch-Folder ───────────────────────────────────────────────────
        cW = self._card("Watch-Folder (ISO-Überwachung)")
        self._switch(cW, "Ordner auf neue ISO/Disc-Ordner überwachen",
                     "Neue, fertig kopierte ISOs werden automatisch eingelesen.",
                     "WatchEnabled")
        self._browse_row(cW, "Überwachter Ordner", "WatchFolder")
        self._row(cW, "Stabilitäts-Wartezeit in Sekunden (Datei fertig kopiert?)",
                  "WatchStableSecs", "30")
        self._pad(cW)

        # ── Benachrichtigung ───────────────────────────────────────────────
        c8 = self._card("Benachrichtigung (Push)")
        self._row(c8, "Apprise-URL(s) – Telegram/Discord/ntfy …",
                  "NotifyApprise", "tgram://token/chatid")
        self._pad(c8)

    # ── Presets ──────────────────────────────────────────────────────────────

    def _preset_names(self):
        names, _localized = self._preset_choices()
        return names

    def _preset_choices(self):
        try:
            from ..core import presets as P
            from ..core.config import APP_DIR
            store = P.load_presets(APP_DIR / "presets.json")
            names = P.list_presets(P.merged(store)) or ["–"]
            localized = set(P.BUILTIN_PRESETS) - set(store)
            return names, localized
        except Exception:
            return ["–"], set()

    def _apply_preset_clicked(self):
        name = self._preset_var.get()
        if not name or name == "–":
            return
        try:
            from ..core import presets as P
            from ..core.config import APP_DIR
            store  = P.merged(P.load_presets(APP_DIR / "presets.json"))
            preset = P.get_preset(store, name)
            if not preset:
                return
            merged = P.apply_preset(self._collect(), preset)
            merged["LastPreset"] = name
            self._cfg = merged
            # Formular-Variablen mit den neuen Werten befuellen
            for key, var in self._cfg_vars.items():
                if key in merged:
                    if isinstance(var, ctk.BooleanVar):
                        var.set(str(merged[key]) == "1")
                    else:
                        var.set(str(merged[key]))
            import tkinter.messagebox as mb
            mb.showinfo("Profil angewendet",
                        f"Profil „{name}“ wurde übernommen.\n"
                        f"Mit „Speichern“ wird es dauerhaft.")
        except Exception as e:
            import tkinter.messagebox as mb
            mb.showerror("Profil", f"Profil konnte nicht angewendet werden: {e}")

    def _save_preset_clicked(self):
        try:
            dlg = ctk.CTkInputDialog(title="Profil speichern",
                                     text="Name des Profils:")
            name = (dlg.get_input() or "").strip()
            if not name:
                return
            from ..core import presets as P
            from ..core.config import APP_DIR, DEFAULTS
            preset = P.current_as_preset(self._collect(), base=DEFAULTS)
            path   = APP_DIR / "presets.json"
            store  = P.load_presets(path)
            store  = P.upsert_preset(store, name, preset)
            P.save_presets(path, store)
            names, localized = self._preset_choices()
            self._preset_menu.configure(
                values=names, localize_values=localized)
            self._preset_var.set(name)
        except Exception as e:
            import tkinter.messagebox as mb
            mb.showerror("Profil", f"Profil konnte nicht gespeichert werden: {e}")

    # ── Speichern ────────────────────────────────────────────────────────────

    def _collect(self) -> dict:
        cfg = dict(self._cfg)
        for k, v in self._cfg_vars.items():
            val = v.get()
            if isinstance(val, bool):
                cfg[k] = "1" if val else "0"
            else:
                cfg[k] = str(val)
        # Erscheinungsbild (System/Hell/Dunkel -> system/light/dark)
        try:
            cfg["Theme"] = UI_PREFS.theme_from_label(self._theme_var.get())
            cfg["UIScaling"] = str(UI_PREFS.scaling_percent(
                cfg.get("UIScaling", UI_PREFS.SCALING_DEFAULT_PERCENT)))
            cfg["Language"] = UI_PREFS.language_from_label(
                self._language_var.get())
        except Exception:
            pass
        # Laufwerks-Tempo: Anzeige-Label -> MakeMKV-Wert ("", "0=16", "0=8")
        try:
            cfg["RipSpeed"] = self._speed_map.get(self._speed_var.get(), "")
        except Exception:
            pass
        return cfg

    def save(self):
        self._on_save(self._collect())


class SettingsDialog(ctk.CTkToplevel):
    """Einstellungsdialog (Kompatibilitaets-Wrapper um SettingsPanel)."""
    def __init__(self, parent, cfg: dict, on_save):
        super().__init__(parent)
        self.title("Einstellungen")
        self.geometry("620x680")
        self.resizable(False, False)
        self.configure(fg_color=T.C_PAPER)
        self.grab_set()
        self.bind("<Escape>", lambda _event: self.destroy())
        self._on_save = on_save

        ctk.CTkLabel(self, text="Einstellungen",
                     font=ultra.ui(18, "bold"), text_color=T.C_INK_HEAD).pack(
            anchor="w", padx=18, pady=(14, 4))

        self._panel = SettingsPanel(self, cfg, self._do_save)
        self._panel.pack(fill="both", expand=True, padx=10, pady=(0, 6))

        btn_f = ctk.CTkFrame(self, fg_color="transparent")
        btn_f.pack(fill="x", padx=14, pady=(4, 12))
        self._btn_save = ultra.primary_button(
            btn_f, "Speichern", self._panel.save, width=140)
        self._btn_save.pack(side="right", padx=4)
        ultra.ghost_button(btn_f, "Abbrechen", self.destroy,
                          width=110).pack(side="right")
        self.after(50, self._btn_save.focus_set)
        self._center(parent)

    def _do_save(self, cfg):
        # Bei einem verifizierten Schreibfehler bleibt der Dialog offen, damit
        # der Nutzer nichts verliert und nach Behebung erneut speichern kann.
        if self._on_save(cfg) is not False:
            self.destroy()

    def _center(self, parent):
        self.update_idletasks()
        pw = parent.winfo_x() + parent.winfo_width() // 2
        ph = parent.winfo_y() + parent.winfo_height() // 2
        w, h = 620, 680
        self.geometry(f"{w}x{h}+{pw - w//2}+{ph - h//2}")
