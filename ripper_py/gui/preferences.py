"""Robuste, GUI-freie Normalisierung visueller Benutzereinstellungen.

Das Modul bleibt absichtlich frei von tkinter/customtkinter. Dadurch koennen
Start, Einstellungsdialog und Tests dieselben Regeln verwenden, ohne einen
Fensterkontext zu erzeugen. Alle oeffentlichen Helfer erfuellen den
Projektvertrag: ungueltige Werte werfen nie und fallen auf sichere Defaults
zurueck.
"""

THEME_SYSTEM = "system"
THEME_LIGHT = "light"
THEME_DARK = "dark"

SCALING_MIN_PERCENT = 80
SCALING_MAX_PERCENT = 160
SCALING_DEFAULT_PERCENT = 100
SCALING_CHOICES = (90, 100, 110, 125, 150)


def normalize_language(value) -> str:
    """Liefert ``de`` oder ``en``; ungueltig ergibt sicher ``de``."""
    try:
        raw = str(value or "").strip().lower().replace("_", "-")
        primary = raw.split("-", 1)[0]
        if primary in {"en", "eng", "english", "englisch"}:
            return "en"
        if primary in {"de", "deu", "ger", "german", "deutsch"}:
            return "de"
    except BaseException:
        pass
    return "de"


def language_label(value) -> str:
    """Kanonisches Auswahl-Label; die Widget-Schicht lokalisiert die Anzeige."""
    try:
        return "Englisch" if normalize_language(value) == "en" else "Deutsch"
    except BaseException:
        return "Deutsch"


def language_from_label(value) -> str:
    """Speicherwert aus Code oder deutsch/englischem Auswahl-Label."""
    return normalize_language(value)


def normalize_theme(value) -> str:
    """Liefert ``system``, ``light`` oder ``dark``; wirft nie."""
    try:
        raw = str(value or "").strip().lower()
        if raw in {"dark", "dunkel"}:
            return THEME_DARK
        if raw in {"light", "hell"}:
            return THEME_LIGHT
        if raw in {"system", "auto", "automatisch"}:
            return THEME_SYSTEM
    except Exception:
        pass
    return THEME_SYSTEM


def theme_label(value) -> str:
    """Deutsches Label fuer die Einstellungsoberflaeche; wirft nie."""
    try:
        return {
            THEME_SYSTEM: "System",
            THEME_LIGHT: "Hell",
            THEME_DARK: "Dunkel",
        }[normalize_theme(value)]
    except Exception:
        return "System"


def theme_from_label(value) -> str:
    """Speicherwert aus einem deutschen UI-Label; wirft nie."""
    return normalize_theme(value)


def scaling_percent(value) -> int:
    """Plausible UI-Skalierung in Prozent; ungueltig ergibt 100."""
    try:
        raw = str(value or "").strip().replace("%", "").replace(",", ".")
        number = int(round(float(raw)))
        if SCALING_MIN_PERCENT <= number <= SCALING_MAX_PERCENT:
            return number
    except Exception:
        pass
    return SCALING_DEFAULT_PERCENT


def scaling_factor(value) -> float:
    """CustomTkinter-Faktor (z. B. 1.25); wirft nie."""
    try:
        return scaling_percent(value) / 100.0
    except Exception:
        return 1.0


def enabled(value, default: bool = False) -> bool:
    """Normalisiert typische Konfigurations-Booleans; wirft nie."""
    try:
        if isinstance(value, bool):
            return value
        raw = str(value or "").strip().lower()
        if raw in {"1", "true", "yes", "ja", "on", "ein"}:
            return True
        if raw in {"0", "false", "no", "nein", "off", "aus"}:
            return False
    except Exception:
        pass
    return bool(default)
