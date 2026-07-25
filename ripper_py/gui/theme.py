# gui/theme.py – zentrale Farb-/Font-Konstanten (Ultra-Design, warm/Terracotta).
#
# „Ultra" ist ein warmes Design (Papier/Taupe + Terracotta-Akzent) nach dem
# Design-Handoff „Ultra". Die Light-Werte sind exakte sRGB-
# Konvertierungen der oklch-Design-Tokens; die Dark-Werte sind eine dazu
# passende warme Dunkel-Palette (dunkles Braun/Taupe statt neutralem Grau).
#
# Tupel = (Light, Dark). customtkinter wechselt bei Tupeln automatisch mit
# ctk.set_appearance_mode(). Fuer reine tk-Widgets (Canvas, Menu, ttk) gibt es
# pick(), das den zum aktuellen Modus passenden Wert liefert.

# ── Akzent & Statusfarben (Legacy-Namen, von der Logik direkt genutzt) ────────
C_GREEN  = "#367A4C"   # solide Erfolgsaktion; Weiss darauf: 5,19:1
C_RED    = ("#C64A38", "#E06A55")   # Stopp / Fehler (Terracotta-Rot)
C_BLUE   = "#B04E2B"   # Haupt-Akzent Terracotta; Weiss darauf: 5,29:1
C_ORANGE = ("#75603B", "#CBB68A")   # Legacy-Warntext; AA auf Ultra-Flaechen
C_GRAY   = ("#68625C", "#A99E8F")   # Legacy-Sekundaertext; AA je Modus
C_GOLD   = "#C6982F"   # Bewertung
C_TEAL   = ("#2E725D", "#34745E")   # Auto-Rip; Weiss jeweils >= 5,5:1
# Hover-Toene (etwas dunkler)
C_GREEN_H  = "#2C653E"
C_RED_H    = "#AC3E2E"
C_BLUE_H   = "#933E23"
C_ORANGE_H = "#9E6B24"
C_TEAL_H   = "#245D4B"

# ── Flaechen / Karten (Light, Dark) ───────────────────────────────────────────
C_CARD     = ("#FCFAF6", "#262019")   # Karten (Papier / warmes Dunkelbraun)
C_CARD2    = ("#F5F0EB", "#2E2720")   # abgesetzte Flaeche
C_HEAD     = ("#68625C", "#B5AA9B")   # Abschnitts-Ueberschrift (ink2)

# ── Ultra-Kerntokens ───────────────────────────────────────────────────────────
C_WINDOW        = ("#EFE7DB", "#171310")   # Schreibtisch/Fenster
C_PAPER         = ("#FCFAF6", "#1F1B17")   # Inhaltsflaeche
C_SIDEBAR       = ("#F5F0EB", "#241F1A")   # Sidebar
C_BORDER        = ("#E2DDD7", "#3A332B")   # Standard-Rahmen
C_BORDER_SOFT   = ("#E8E4DE", "#332D26")   # weicher Rahmen
C_HOVER         = ("#EFEAE5", "#322B24")   # Hover-Flaeche
C_INK           = ("#312A24", "#EDE5DA")   # Text primaer
C_INK_HEAD      = ("#29231D", "#F4EDE3")   # Headings
C_INK2          = ("#68625C", "#A99E8F")   # Text sekundaer
C_MUTED         = ("#68625C", "#A99E8F")   # Text muted, AA auf Ultra-Flaechen
C_ACCENT        = C_BLUE                    # solide Aktionsflaeche
C_ACCENT_H      = C_BLUE_H                  # Akzent-Hover
C_ACCENT_PRESSED = "#7B321D"
C_ACCENT_SOFT   = ("#F5E4DB", "#3D2A20")   # Akzentflaeche (aktiv-Nav, Hover)
C_ACCENT_BORDER = ("#EDCBBB", "#5C4030")   # Akzent-Rahmen
C_ACCENT_INK    = ("#944B2D", "#E5A183")   # Akzent-Text auf soft
C_ON_ACCENT     = "#FFFFFF"
C_SUCCESS       = C_GREEN
C_SUCCESS_SOFT  = ("#E7F0E4", "#233127")
C_SUCCESS_INK   = ("#316F44", "#7FC992")
C_ON_SUCCESS    = "#FFFFFF"
C_WARN_BG       = ("#F0EBDC", "#3A3427")   # „wartet"
C_WARN_TX       = ("#75603B", "#CBB68A")
C_WARNING_INK   = C_WARN_TX
C_DANGER_SOLID  = "#B73B2C"
C_DANGER_H      = "#963025"
C_DANGER_SOFT   = ("#F6DED8", "#4A2A24")
C_DANGER_INK    = ("#A83227", "#F08A76")
C_ON_DANGER     = "#FFFFFF"
C_DARK          = "#2C2520"                # dunkles Rip-Panel (in beiden Modi)
C_DARK2         = "#3B322B"                # Balken-Spur/Zeilen im dunklen Panel
C_WHITE_70      = "#C9C2BB"                # „weiss 55–70%" auf dunklem Panel
# Eigener Fortschrittsakzent fuer das in BEIDEN Erscheinungsmodi dunkle
# Rip-Panel. C_ACCENT erreicht auf C_DARK2 nur 2,37:1; dieser hellere Ton
# liegt deutlich ueber der WCAG-Untergrenze von 3:1 fuer relevante UI-Grafik.
C_PROGRESS_ON_DARK = "#E5A183"
# Fortschrittsgrafik auf den hellen/dunklen Quellenkarten. Der dunkle Wert ist
# bewusst heller als der Aktionsakzent, damit der Balken auch dort als
# relevante UI-Grafik mindestens 3:1 Kontrast zur Spur erreicht.
C_PROGRESS = (C_ACCENT, C_PROGRESS_ON_DARK)
# Erfolgsbalken brauchen im dunklen Modus den hellen Success-Ink-Ton:
# C_SUCCESS allein erreicht gegen C_BORDER dort nur rund 2,4:1.
C_SUCCESS_PROGRESS = (C_SUCCESS, C_SUCCESS_INK[1])
C_FIELD         = ("#FFFFFF", "#2B241D")   # Eingabefelder / Dropdowns
C_AMPEL         = ("#FF736A", "#FEBC2E", "#28C840")

# Neutraler, maximal kontrastierender Tastaturfokus. CustomTkinter kann nur
# einen Rahmen zeichnen; Schwarz/Weiss bleibt auf allen Ultra-Flaechen und
# Aktionsfarben klar sichtbar.
C_FOCUS         = ("#111111", "#FFFFFF")
C_FOCUS_INNER   = ("#FFFFFF", "#111111")

# Fluent-kompatible 4-px-Rampe. Die Zwischenwerte 2/6/10 sind fuer die
# optische Ausrichtung kleiner Symbole vorgesehen.
S_NONE = 0
S_2 = 2
S_4 = 4
S_6 = 6
S_8 = 8
S_10 = 10
S_12 = 12
S_16 = 16
S_20 = 20
S_24 = 24
S_28 = 28
S_32 = 32
S_40 = 40
S_48 = 48
S_56 = 56

SPACING = {
    "none": S_NONE, "xxs": S_2, "xs": S_4, "sm": S_8,
    "md": S_12, "lg": S_16, "xl": S_24, "2xl": S_32,
    "3xl": S_40, "4xl": S_48,
}

CONTROL_HEIGHT_SM = 32
CONTROL_HEIGHT_MD = 40
CONTROL_HEIGHT_LG = 48
TARGET_MIN = 24
TARGET_RECOMMENDED = 40

MOTION_FAST_MS = 100
MOTION_NORMAL_MS = 180
MOTION_SLOW_MS = 260
MOTION_EASE = "ease-out"
MOTION_PULSE_MS = 650
_REDUCED_MOTION = False

# ── Radii (Design-Tokens) ─────────────────────────────────────────────────────
R_WINDOW = 22
R_HERO   = 18
R_CARD   = 13
R_ROW    = 10
R_BTN    = 10
R_CHIP   = 8
R_FIELD  = 8
R_FOCUS  = 2

# Windows-Typorampe nach Fluent 2.
TYPE_CAPTION = 12
TYPE_BODY = 14
TYPE_BODY_LARGE = 18
TYPE_SUBTITLE = 20
TYPE_TITLE = 28
TYPE_LARGE_TITLE = 40
TYPE_MONO = 12

# ── Log-Tagfarben je Modus (Protokoll auf Papier bzw. Dunkel) ────────────────
LOG_TAGS_LIGHT = {
    "DarkGreen":  "#3E7F50",
    "Red":        "#B23A2A",
    "Blue":       "#94512F",
    "Gray":       "#68625C",
    "DarkOrange": "#9A6721",
    "OrangeRed":  "#B24A54",
    "DarkCyan":   "#3A7A71",
}
LOG_TAGS_DARK = {
    "DarkGreen":  "#7FBF8F",
    "Red":        "#E88070",
    "Blue":       "#D89A6E",
    "Gray":       "#9A9187",
    "DarkOrange": "#D9B36A",
    "OrangeRed":  "#E08A93",
    "DarkCyan":   "#7FBFB4",
}


def _hex_rgb(color):
    """Liest #RRGGBB als RGB-Tupel; ungueltige Werte ergeben None."""
    try:
        value = str(color)
        if len(value) != 7 or not value.startswith("#"):
            return None
        return tuple(int(value[pos:pos + 2], 16) for pos in (1, 3, 5))
    except Exception:
        return None


def relative_luminance(color):
    """WCAG-relative Leuchtdichte oder None. Wirft nie."""
    try:
        rgb = _hex_rgb(color)
        if rgb is None:
            return None
        channels = []
        for raw in rgb:
            value = raw / 255.0
            channels.append(value / 12.92 if value <= 0.04045 else
                            ((value + 0.055) / 1.055) ** 2.4)
        return (0.2126 * channels[0] + 0.7152 * channels[1]
                + 0.0722 * channels[2])
    except Exception:
        return None


def contrast_ratio(foreground, background):
    """WCAG-Kontrast zweier #RRGGBB-Farben oder None. Wirft nie."""
    try:
        fg = relative_luminance(foreground)
        bg = relative_luminance(background)
        if fg is None or bg is None:
            return None
        return (max(fg, bg) + 0.05) / (min(fg, bg) + 0.05)
    except Exception:
        return None


def color_for_mode(color, dark: bool = False):
    """Waehlt explizit Light/Dark, ohne einen Tk-Root zu benoetigen."""
    try:
        if isinstance(color, (tuple, list)) and len(color) >= 2:
            return color[1] if dark else color[0]
        return color
    except Exception:
        return None


def set_reduced_motion(enabled: bool) -> None:
    """Schaltet nicht notwendige Animationen global ein/aus. Wirft nie."""
    global _REDUCED_MOTION
    try:
        _REDUCED_MOTION = bool(enabled)
    except Exception:
        _REDUCED_MOTION = False


def reduced_motion() -> bool:
    """True, wenn dekorative Bewegung unterdrueckt werden soll."""
    try:
        return bool(_REDUCED_MOTION)
    except Exception:
        return True


def is_dark() -> bool:
    """True, wenn customtkinter gerade im Dark-Modus laeuft. Wirft nie."""
    try:
        import customtkinter as ctk
        return ctk.get_appearance_mode() == "Dark"
    except Exception:
        return False


def pick(color):
    """Liefert aus einem (Light, Dark)-Tupel den Wert des aktuellen Modus.
    Reine Strings werden unveraendert durchgereicht – fuer tk.Canvas, tk.Menu,
    ttk-Styles, die keine CTk-Farbtupel verstehen."""
    if isinstance(color, (tuple, list)) and len(color) >= 2:
        return color[1] if is_dark() else color[0]
    return color


def log_tags() -> dict:
    """Protokoll-Tagfarben passend zum aktuellen Modus."""
    return LOG_TAGS_DARK if is_dark() else LOG_TAGS_LIGHT


# ── Typografie ────────────────────────────────────────────────────────────────
# Wunsch-Schriften aus dem Handoff mit Windows-Fallbacks. init_fonts() prueft,
# was installiert ist, und setzt die Modul-Variablen FONT_UI/FONT_SERIF/FONT_MONO.
FONT_UI    = "Segoe UI"
FONT_SERIF = "Georgia"
FONT_MONO  = "Consolas"

_FONT_WISHES = {
    # Plattformtypografie zuerst: vertraut, gut skaliert und auf Windows
    # bereits vorhanden. Fremdschriften bleiben reine Fallbacks.
    "FONT_UI":    ("Segoe UI Variable Text", "Segoe UI", "Inter", "Hanken Grotesk"),
    "FONT_SERIF": ("Instrument Serif", "Playfair Display", "Georgia"),
    "FONT_MONO":  ("IBM Plex Mono", "JetBrains Mono", "Cascadia Mono", "Consolas"),
}


def init_fonts(root) -> None:
    """Waehlt die bestmoegliche installierte Schrift je Rolle (idempotent)."""
    global FONT_UI, FONT_SERIF, FONT_MONO
    try:
        import tkinter.font as tkfont
        fams = {f.lower() for f in tkfont.families(root)}
    except Exception:
        return
    chosen = {}
    for var, wishes in _FONT_WISHES.items():
        for w in wishes:
            if w.lower() in fams:
                chosen[var] = w
                break
    FONT_UI    = chosen.get("FONT_UI", FONT_UI)
    FONT_SERIF = chosen.get("FONT_SERIF", FONT_SERIF)
    FONT_MONO  = chosen.get("FONT_MONO", FONT_MONO)


def letterspace(text: str) -> str:
    """Simuliert letter-spacing (tk kann keins): 'DISC RIPPER' -> 'D I S C  R I P P E R'."""
    return " ".join(text).replace("   ", "  ")
