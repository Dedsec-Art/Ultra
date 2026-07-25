# gui/ultra.py – wiederverwendbare UI-Bausteine des Ultra-Designs.
#
# Enthaelt die Primitive der Ultra-Optik (Karten, Ghost-/Primary-Buttons,
# Abschnitts-Labels, Sidebar-Navigation mit Badge/Puls-Punkt, Statistik-Zellen),
# damit main_window/dialogs/batch dieselbe Formensprache nutzen.

from collections.abc import Mapping, Sequence

from . import localized_ctk as ctk
from . import localized_tk as tk
from . import i18n as I18N
from . import theme as T


# ── Font-Fabriken (gecacht) ───────────────────────────────────────────────────
#
# CTkFont-Objekte sind teilbar (customtkinter-Doku) und ihre Erzeugung ist
# TEUER (~10 ms je tkinter.font.Font, beim Fensteraufbau >60 Stueck = >0,5 s).
# Deshalb je (Familie, Groesse, Gewicht) genau EIN Objekt. Der Cache haengt am
# Tk-Root: wird ein neues Root erzeugt (Tests!), sind alte Fonts ungueltig
# und der Cache wird geleert.

_FONT_CACHE: dict = {}
_FONT_ROOT = None


def _font(family: str, size: int, weight: str) -> ctk.CTkFont:
    global _FONT_ROOT
    root = getattr(tk, "_default_root", None)
    if root is not _FONT_ROOT:
        _FONT_CACHE.clear()
        _FONT_ROOT = root
    key = (family, int(size), weight)
    f = _FONT_CACHE.get(key)
    if f is None:
        f = _FONT_CACHE[key] = ctk.CTkFont(family=family, size=size,
                                           weight=weight)
    return f


def ui(size: int = T.TYPE_BODY, weight: str = "normal") -> ctk.CTkFont:
    return _font(T.FONT_UI, size, weight)


def mono(size: int = T.TYPE_MONO, weight: str = "normal") -> ctk.CTkFont:
    return _font(T.FONT_MONO, size, weight)


def serif(size: int = 23) -> ctk.CTkFont:
    return _font(T.FONT_SERIF, size, "normal")


def caption_font(weight: str = "normal") -> ctk.CTkFont:
    return ui(T.TYPE_CAPTION, weight)


def body(weight: str = "normal") -> ctk.CTkFont:
    return ui(T.TYPE_BODY, weight)


def subtitle(weight: str = "bold") -> ctk.CTkFont:
    return ui(T.TYPE_SUBTITLE, weight)


def title(weight: str = "bold") -> ctk.CTkFont:
    return ui(T.TYPE_TITLE, weight)


# Semantische Varianten statt verstreuter Hexwerte. Eine Kopie wird
# zurueckgegeben, damit Aufrufer die globalen Definitionen nicht veraendern.
_BUTTON_VARIANTS = {
    "primary": {
        "fg_color": T.C_ACCENT,
        "hover_color": T.C_ACCENT_H,
        "text_color": T.C_ON_ACCENT,
        "border_width": 0,
    },
    "secondary": {
        "fg_color": T.C_CARD,
        "hover_color": T.C_HOVER,
        "text_color": T.C_INK,
        "border_width": 1,
        "border_color": T.C_BORDER,
    },
    "subtle": {
        "fg_color": "transparent",
        "hover_color": T.C_HOVER,
        "text_color": T.C_INK2,
        "border_width": 0,
    },
    "danger": {
        "fg_color": T.C_DANGER_SOLID,
        "hover_color": T.C_DANGER_H,
        "text_color": T.C_ON_DANGER,
        "border_width": 0,
    },
}


def button_style(variant: str = "secondary") -> dict:
    """Liefert die validierte Button-Variante; unbekannt -> secondary."""
    try:
        key = str(variant or "secondary").strip().lower()
        return dict(_BUTTON_VARIANTS.get(key, _BUTTON_VARIANTS["secondary"]))
    except Exception:
        return dict(_BUTTON_VARIANTS["secondary"])


class UltraButton(ctk.CTkButton):
    """CTkButton mit Varianten, Tab-Fokus und Enter/Leertaste.

    CustomTkinter 5.2 zeichnet Buttons modern, nimmt sie aber standardmaessig
    nicht in die Tk-Tabreihenfolge auf. Diese kompatible Unterklasse macht den
    internen Canvas fokussierbar und zeichnet einen 2-px-Fokusring.
    """

    def __init__(self, parent, *, variant="secondary", **kwargs):
        style = button_style(variant)
        for key, value in style.items():
            kwargs.setdefault(key, value)
        kwargs.setdefault("height", T.CONTROL_HEIGHT_MD)
        kwargs.setdefault("corner_radius", T.R_BTN)
        kwargs.setdefault("font", body("bold"))
        kwargs.setdefault("text_color_disabled", T.C_MUTED)
        super().__init__(parent, **kwargs)
        self._ultra_focus_restore = None
        try:
            self._canvas.configure(takefocus=1)
            self._canvas.bind("<FocusIn>", self._ultra_focus_in, add="+")
            self._canvas.bind("<FocusOut>", self._ultra_focus_out, add="+")
            self._canvas.bind("<KeyRelease-Return>", self._ultra_key, add="+")
            self._canvas.bind("<KeyRelease-space>", self._ultra_key, add="+")
            self.bind("<Button-1>", self._ultra_pointer_focus, add="+")
        except Exception:
            pass

    def focus_set(self):
        try:
            return self._canvas.focus_set()
        except Exception:
            try:
                return super().focus_set()
            except Exception:
                return None

    def _ultra_pointer_focus(self, _event=None):
        self.focus_set()

    def _ultra_key(self, _event=None):
        try:
            self.invoke()
        except Exception:
            pass
        return "break"

    def _ultra_focus_in(self, _event=None):
        try:
            self._ultra_focus_restore = (self.cget("border_width"),
                                        self.cget("border_color"))
            self.configure(border_width=T.R_FOCUS, border_color=T.C_FOCUS)
        except Exception:
            self._ultra_focus_restore = None

    def _ultra_focus_out(self, _event=None):
        try:
            if self._ultra_focus_restore is not None:
                width, color = self._ultra_focus_restore
                self.configure(border_width=width, border_color=color)
        except Exception:
            pass
        self._ultra_focus_restore = None


class UltraSwitch(ctk.CTkSwitch):
    """CTkSwitch mit Tab-Fokus, Fokusrahmen und Leertastenbedienung."""

    def __init__(self, parent, **kwargs):
        kwargs.setdefault("height", T.CONTROL_HEIGHT_SM)
        kwargs.setdefault("switch_width", 44)
        kwargs.setdefault("switch_height", 24)
        kwargs.setdefault("progress_color", T.C_ACCENT)
        kwargs.setdefault("button_color", "#FFFFFF")
        kwargs.setdefault("fg_color", T.C_BORDER)
        super().__init__(parent, **kwargs)
        self._ultra_focus_restore = None
        try:
            self._canvas.configure(takefocus=1)
            self._canvas.bind("<FocusIn>", self._ultra_focus_in, add="+")
            self._canvas.bind("<FocusOut>", self._ultra_focus_out, add="+")
            self._canvas.bind("<KeyRelease-space>", self._ultra_key, add="+")
            self.bind("<Button-1>", self._ultra_pointer_focus, add="+")
        except Exception:
            pass

    def focus_set(self):
        try:
            return self._canvas.focus_set()
        except Exception:
            return None

    def _ultra_pointer_focus(self, _event=None):
        self.focus_set()

    def _ultra_key(self, _event=None):
        try:
            self.toggle()
        except Exception:
            pass
        return "break"

    def _ultra_focus_in(self, _event=None):
        try:
            self._ultra_focus_restore = (self.cget("border_width"),
                                        self.cget("border_color"))
            self.configure(border_width=T.R_FOCUS, border_color=T.C_FOCUS)
        except Exception:
            self._ultra_focus_restore = None

    def _ultra_focus_out(self, _event=None):
        try:
            if self._ultra_focus_restore is not None:
                width, color = self._ultra_focus_restore
                self.configure(border_width=width, border_color=color)
        except Exception:
            pass
        self._ultra_focus_restore = None


class UltraEntry(ctk.CTkEntry):
    """Tokenisiertes Eingabefeld mit sichtbarem Fokus/Fehlerzustand."""

    _VALIDATION_COLORS = {
        "default": T.C_BORDER,
        "error": T.C_DANGER_INK,
        "success": T.C_SUCCESS_INK,
    }

    def __init__(self, parent, **kwargs):
        kwargs.setdefault("height", T.CONTROL_HEIGHT_MD)
        kwargs.setdefault("corner_radius", T.R_FIELD)
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("border_color", T.C_BORDER)
        kwargs.setdefault("fg_color", T.C_FIELD)
        kwargs.setdefault("text_color", T.C_INK)
        kwargs.setdefault("placeholder_text_color", T.C_MUTED)
        kwargs.setdefault("font", body())
        super().__init__(parent, **kwargs)
        self._ultra_validation = "default"
        try:
            self.bind("<FocusIn>", self._ultra_focus_in, add="+")
            self.bind("<FocusOut>", self._ultra_focus_out, add="+")
        except Exception:
            pass

    def set_validation(self, state="default") -> None:
        """Setzt default/error/success; unbekannte Werte werden default."""
        try:
            key = str(state or "default").strip().lower()
            if key not in self._VALIDATION_COLORS:
                key = "default"
            self._ultra_validation = key
            if self.focus_get() is not getattr(self, "_entry", None):
                self.configure(border_width=1,
                               border_color=self._VALIDATION_COLORS[key])
        except Exception:
            pass

    def _ultra_focus_in(self, _event=None):
        try:
            self.configure(border_width=T.R_FOCUS, border_color=T.C_FOCUS)
        except Exception:
            pass

    def _ultra_focus_out(self, _event=None):
        try:
            color = self._VALIDATION_COLORS.get(self._ultra_validation,
                                                T.C_BORDER)
            self.configure(border_width=1, border_color=color)
        except Exception:
            pass


# ── Basis-Bausteine ───────────────────────────────────────────────────────────

def card(parent, radius: int = T.R_CARD, fg=None, border=None) -> ctk.CTkFrame:
    """Ultra-Karte: heller Grund, 1px warmer Rahmen, runde Ecken."""
    return ctk.CTkFrame(parent, corner_radius=radius,
                        fg_color=fg or T.C_CARD,
                        border_width=1,
                        border_color=border or T.C_BORDER)


def section_label(parent, text: str, pad=(2, 4)) -> ctk.CTkLabel:
    """Gut lesbares Sektionslabel in Windows-typischer Satzschreibung."""
    del pad  # historischer, nie ausgewerteter Parameter bleibt kompatibel
    lbl = ctk.CTkLabel(parent, text=str(text or ""),
                       font=caption_font("bold"), text_color=T.C_MUTED, anchor="w")
    return lbl


def primary_button(parent, text, command=None, width=140,
                   height=T.CONTROL_HEIGHT_MD,
                   font_size=13) -> ctk.CTkButton:
    return UltraButton(parent, variant="primary", text=text, command=command,
                      width=width, height=max(T.CONTROL_HEIGHT_SM, height),
                      font=ui(font_size, "bold"))


def ghost_button(parent, text, command=None, width=110,
                 height=T.CONTROL_HEIGHT_MD,
                 font_size=13, text_color=None) -> ctk.CTkButton:
    kwargs = {}
    if text_color is not None:
        kwargs["text_color"] = text_color
    return UltraButton(parent, variant="secondary", text=text, command=command,
                      width=width, height=max(T.CONTROL_HEIGHT_SM, height),
                      font=ui(font_size, "bold"), **kwargs)


def subtle_button(parent, text, command=None, width=110,
                  height=T.CONTROL_HEIGHT_MD,
                  font_size=13) -> ctk.CTkButton:
    return UltraButton(parent, variant="subtle", text=text, command=command,
                      width=width, height=max(T.CONTROL_HEIGHT_SM, height),
                      font=ui(font_size, "bold"))


def danger_button(parent, text, command=None, width=120, height=40,
                  font_size=13) -> ctk.CTkButton:
    return UltraButton(parent, variant="danger", text=text, command=command,
                      width=width, height=max(T.CONTROL_HEIGHT_SM, height),
                      font=ui(font_size, "bold"))


def text_field(parent, **kwargs) -> UltraEntry:
    """Erzeugt das standardisierte Ultra-Eingabefeld."""
    return UltraEntry(parent, **kwargs)


# ── Ablauf-/Statusmodelle (rein, ohne Tk-Root testbar) ───────────────────────

WORKFLOW_STEPS = (
    ("source", "Quelle"),
    ("selection", "Auswahl & Reihenfolge"),
    ("ripping", "Rippen & prüfen"),
)
WORKFLOW_STATES = ("current", "completed", "attention", "disabled")

_WORKFLOW_STYLES = {
    "current": {
        "symbol": "●", "status_text": "Aktueller Schritt",
        "fg_color": T.C_ACCENT_SOFT, "hover_color": T.C_HOVER,
        "text_color": T.C_ACCENT_INK, "border_color": T.C_ACCENT_BORDER,
    },
    "completed": {
        "symbol": "✓", "status_text": "Abgeschlossen",
        "fg_color": T.C_SUCCESS_SOFT, "hover_color": T.C_HOVER,
        "text_color": T.C_SUCCESS_INK, "border_color": T.C_SUCCESS_INK,
    },
    "attention": {
        "symbol": "!", "status_text": "Prüfung erforderlich",
        "fg_color": T.C_WARN_BG, "hover_color": T.C_HOVER,
        "text_color": T.C_WARNING_INK, "border_color": T.C_WARNING_INK,
    },
    "disabled": {
        "symbol": "○", "status_text": "Noch nicht verfügbar",
        "fg_color": T.C_CARD2, "hover_color": T.C_CARD2,
        "text_color": T.C_MUTED, "border_color": T.C_BORDER_SOFT,
    },
}


def normalize_workflow_state(value) -> str:
    """Validiert einen Stepper-Zustand; unbekannt/kaputt -> disabled."""
    try:
        state = str(value or "").strip().lower()
        return state if state in WORKFLOW_STATES else "disabled"
    except Exception:
        return "disabled"


def workflow_step_key(step):
    """Löst stabilen Schlüssel, sichtbaren Namen oder 0-basierten Index auf."""
    try:
        if isinstance(step, int) and not isinstance(step, bool):
            return WORKFLOW_STEPS[step][0] if 0 <= step < len(WORKFLOW_STEPS) else None
        value = str(step or "").strip().casefold()
        for index, (key, label) in enumerate(WORKFLOW_STEPS, 1):
            if value in (key.casefold(), label.casefold(), str(index)):
                return key
    except Exception:
        pass
    return None


def workflow_state_map(values=None) -> dict:
    """Erzeugt ein vollständiges, valides Zustandsmodell. Wirft nie.

    Ohne Eingabe beginnt Ultra sicher bei „Quelle“. Mappings dürfen stabile
    Schlüssel oder sichtbare Namen verwenden; Sequenzen folgen der Step-Reihe.
    """
    try:
        if values is None:
            return {"source": "current", "selection": "disabled",
                    "ripping": "disabled"}
        result = {key: "disabled" for key, _label in WORKFLOW_STEPS}
        if isinstance(values, Mapping):
            for raw_key, raw_state in values.items():
                key = workflow_step_key(raw_key)
                if key is not None:
                    result[key] = normalize_workflow_state(raw_state)
        elif (isinstance(values, Sequence)
              and not isinstance(values, (str, bytes, bytearray))):
            for (key, _label), raw_state in zip(WORKFLOW_STEPS, values):
                result[key] = normalize_workflow_state(raw_state)
        return result
    except Exception:
        return {"source": "current", "selection": "disabled",
                "ripping": "disabled"}


def workflow_style(state) -> dict:
    """Liefert eine isolierte visuelle Stepper-Rolle. Wirft nie."""
    try:
        return dict(_WORKFLOW_STYLES[normalize_workflow_state(state)])
    except Exception:
        return dict(_WORKFLOW_STYLES["disabled"])


INFO_SEVERITIES = ("info", "success", "warning", "error")
_INFO_BAR_STYLES = {
    "info": {
        "label": "Hinweis", "symbol": "i",
        "surface": T.C_ACCENT_SOFT, "foreground": T.C_ACCENT_INK,
        "border": T.C_ACCENT_BORDER,
    },
    "success": {
        "label": "Erfolg", "symbol": "✓",
        "surface": T.C_SUCCESS_SOFT, "foreground": T.C_SUCCESS_INK,
        "border": T.C_SUCCESS_INK,
    },
    "warning": {
        "label": "Warnung", "symbol": "!",
        "surface": T.C_WARN_BG, "foreground": T.C_WARNING_INK,
        "border": T.C_WARNING_INK,
    },
    "error": {
        "label": "Fehler", "symbol": "!",
        "surface": T.C_DANGER_SOFT, "foreground": T.C_DANGER_INK,
        "border": T.C_DANGER_INK,
    },
}


def normalize_info_severity(value) -> str:
    """Validiert InfoBar-Schweregrade; unbekannt/kaputt -> info."""
    try:
        severity = str(value or "").strip().lower()
        return severity if severity in INFO_SEVERITIES else "info"
    except Exception:
        return "info"


def info_bar_style(severity="info") -> dict:
    """Liefert eine isolierte InfoBar-Rolle. Wirft nie."""
    try:
        return dict(_INFO_BAR_STYLES[normalize_info_severity(severity)])
    except Exception:
        return dict(_INFO_BAR_STYLES["info"])


class WorkflowStepper(ctk.CTkFrame):
    """Rein darstellender Drei-Schritt-Ablauf mit optionaler Navigation.

    ``callbacks`` ist optional ein Mapping ``Schritt -> callback()``;
    ``on_step`` ist optional ein gemeinsamer ``callback(step_key)``. Fachlogik
    und Freigaben bleiben bewusst beim Aufrufer. Alle öffentlichen Methoden
    sind defensiv und werfen nicht.
    """

    def __init__(self, parent, *, states=None, callbacks=None, on_step=None,
                 **kwargs):
        kwargs.setdefault("fg_color", "transparent")
        super().__init__(parent, **kwargs)
        self._states = workflow_state_map(states)
        self._callbacks = {}
        if isinstance(callbacks, Mapping):
            try:
                for raw_key, callback in callbacks.items():
                    key = workflow_step_key(raw_key)
                    if key is not None and callable(callback):
                        self._callbacks[key] = callback
            except Exception:
                self._callbacks = {}
        self._on_step = on_step if callable(on_step) else None
        self._step_buttons = {}

        try:
            for column, (key, _label) in enumerate(WORKFLOW_STEPS):
                self.grid_columnconfigure(column, weight=1, uniform="ultra_workflow")
                button = UltraButton(
                    self, variant="subtle", text="", anchor="w",
                    height=T.CONTROL_HEIGHT_LG + T.S_8,
                    corner_radius=T.R_ROW, border_width=1,
                    font=caption_font("bold"),
                    command=lambda item=key: self._invoke(item))
                button.grid(row=0, column=column, sticky="ew",
                            padx=(0 if column == 0 else T.S_4,
                                  0 if column == len(WORKFLOW_STEPS) - 1 else T.S_4))
                self._step_buttons[key] = button
            self.update_states(self._states)
        except Exception:
            pass

    def _has_callback(self, key) -> bool:
        try:
            return callable(self._callbacks.get(key)) or callable(self._on_step)
        except Exception:
            return False

    def _render_step(self, key) -> bool:
        """Rendert einen Schritt und bestaetigt nur einen echten UI-Erfolg."""
        try:
            index = next(i for i, item in enumerate(WORKFLOW_STEPS)
                         if item[0] == key)
            _stable_key, label = WORKFLOW_STEPS[index]
            state = normalize_workflow_state(self._states.get(key))
            style = workflow_style(state)
            interactive = state != "disabled" and self._has_callback(key)
            text = (f"{style['symbol']}  {index + 1}  {label}\n"
                    f"    {style['status_text']}")
            button = self._step_buttons[key]
            button.configure(
                text=text, fg_color=style["fg_color"],
                hover_color=(style["hover_color"] if interactive
                             else style["fg_color"]),
                text_color=style["text_color"],
                text_color_disabled=style["text_color"],
                border_color=style["border_color"], border_width=1,
                state="normal" if interactive else "disabled")
            try:
                button._canvas.configure(takefocus=1 if interactive else 0)
            except Exception:
                pass
            return True
        except Exception:
            return False

    def set_state(self, step, state) -> bool:
        """Setzt genau einen Schritt; False bei ungültigem Schritt. Wirft nie."""
        try:
            key = workflow_step_key(step)
            if key is None:
                return False
            previous = dict(self._states)
            self._states[key] = normalize_workflow_state(state)
            if self._render_step(key):
                return True
            self._states = previous
            self._render_step(key)
            return False
        except Exception:
            return False

    def update_states(self, states=None) -> bool:
        """Aktualisiert Mapping/Sequenz atomar aus Sicht der Darstellung."""
        try:
            if states is None:
                merged = dict(self._states)
            elif isinstance(states, Mapping):
                merged = dict(self._states)
                for raw_key, raw_state in states.items():
                    key = workflow_step_key(raw_key)
                    if key is not None:
                        merged[key] = normalize_workflow_state(raw_state)
            else:
                merged = workflow_state_map(states)
            previous = dict(self._states)
            self._states = merged
            for key, _label in WORKFLOW_STEPS:
                if not self._render_step(key):
                    self._states = previous
                    for rollback_key, _rollback_label in WORKFLOW_STEPS:
                        self._render_step(rollback_key)
                    return False
            return True
        except Exception:
            return False

    def get_state(self, step):
        """Liefert den Zustand oder None bei unbekanntem Schritt. Wirft nie."""
        try:
            key = workflow_step_key(step)
            return self._states.get(key) if key is not None else None
        except Exception:
            return None

    def set_callback(self, step, callback=None) -> bool:
        """Setzt/entfernt eine optionale Schrittaktion. Wirft nie."""
        try:
            key = workflow_step_key(step)
            if key is None:
                return False
            previous = dict(self._callbacks)
            if callable(callback):
                self._callbacks[key] = callback
            else:
                self._callbacks.pop(key, None)
            if self._render_step(key):
                return True
            self._callbacks = previous
            self._render_step(key)
            return False
        except Exception:
            return False

    def _invoke(self, key) -> None:
        try:
            if normalize_workflow_state(self._states.get(key)) == "disabled":
                return
            callback = self._callbacks.get(key)
            if callable(callback):
                callback()
            elif callable(self._on_step):
                self._on_step(key)
        except Exception:
            pass


class UltraInfoBar(ctk.CTkFrame):
    """Persistente Inline-Meldung mit Schweregrad, Aktion und Schließen.

    Der Schweregrad steht immer zusätzlich im Text; Bedeutung wird deshalb
    nie ausschließlich durch Farbe vermittelt.
    """

    def __init__(self, parent, *, severity="info", title="", message="",
                 action_text="", action=None, dismissible=False,
                 on_close=None, wraplength=760, **kwargs):
        style = info_bar_style(severity)
        kwargs.setdefault("corner_radius", T.R_CARD)
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("fg_color", style["surface"])
        kwargs.setdefault("border_color", style["border"])
        super().__init__(parent, **kwargs)
        self._severity = normalize_info_severity(severity)
        self._action = action if callable(action) else None
        self._on_close = on_close if callable(on_close) else None
        self._dismissible = bool(dismissible)
        self._has_action = False
        self._layout_compact = None
        try:
            self._wraplength = max(160, int(wraplength))
        except Exception:
            self._wraplength = 760

        self.grid_columnconfigure(1, weight=1)
        self._icon = ctk.CTkLabel(
            self, text="", width=T.CONTROL_HEIGHT_MD,
            font=subtitle(), text_color=style["foreground"])
        self._icon.grid(row=0, column=0, rowspan=2, sticky="n",
                        padx=(T.S_12, T.S_4), pady=T.S_12)

        copy = ctk.CTkFrame(self, fg_color="transparent")
        copy.grid(row=0, column=1, sticky="nsew", padx=(0, T.S_12),
                  pady=(T.S_10, T.S_2))
        self._title = ctk.CTkLabel(
            copy, text="", anchor="w", justify="left",
            font=body("bold"), text_color=style["foreground"])
        self._title.pack(fill="x")
        self._message = ctk.CTkLabel(
            copy, text="", anchor="w", justify="left",
            wraplength=self._wraplength, font=caption_font(),
            text_color=T.C_INK2)
        self._message.pack(fill="x", pady=(T.S_2, 0))

        self._actions = ctk.CTkFrame(self, fg_color="transparent")
        self._actions.grid(row=1, column=1, sticky="ew", padx=(0, T.S_12),
                           pady=(T.S_2, T.S_10))
        self._actions.grid_columnconfigure(0, weight=0)
        self._actions.grid_columnconfigure(1, weight=0)

        self._action_button = UltraButton(
            self._actions, variant="secondary", text="", width=120,
            height=T.CONTROL_HEIGHT_SM, font=caption_font("bold"),
            command=self._run_action)
        self._close_button = UltraButton(
            self._actions, variant="subtle", text="Schließen", width=88,
            height=T.CONTROL_HEIGHT_SM, font=caption_font("bold"),
            command=self.dismiss)
        self.set_message(severity=severity, title=title, message=message,
                         action_text=action_text, action=action,
                         dismissible=dismissible)
        try:
            self.bind("<Configure>", self._on_resize, add="+")
        except Exception:
            pass

    def _layout_actions(self, compact=None) -> bool:
        """Ordnet Aktionen responsiv unter dem Text an. Wirft nie."""
        try:
            if compact is None:
                compact = bool(self._layout_compact)
            compact = bool(compact)
            self._layout_compact = compact
            self._action_button.grid_remove()
            self._close_button.grid_remove()
            self._actions.grid_columnconfigure(0, weight=1 if compact else 0)
            self._actions.grid_columnconfigure(1, weight=0)
            if self._has_action:
                self._action_button.grid(
                    row=0, column=0, sticky="ew" if compact else "w",
                    padx=(0, 0 if compact or not self._dismissible else T.S_4),
                    pady=(0, T.S_4 if compact and self._dismissible else 0))
            if self._dismissible:
                self._close_button.grid(
                    row=1 if compact and self._has_action else 0,
                    column=0 if compact or not self._has_action else 1,
                    sticky="ew" if compact else "w",
                    padx=(0 if compact or not self._has_action else T.S_4, 0))
            if self._has_action or self._dismissible:
                self._actions.grid()
            else:
                self._actions.grid_remove()
            return True
        except Exception:
            return False

    def _on_resize(self, event=None) -> None:
        """Passt Textbreite und Aktionen an Fensterbreite/Skalierung an."""
        try:
            width = int(getattr(event, "width", 0) or self.winfo_width())
            if width <= 1:
                return
            reserved = T.CONTROL_HEIGHT_MD + T.S_12 * 3 + T.S_4
            available = max(160, width - reserved)
            wrap = min(self._wraplength, available)
            if int(self._message.cget("wraplength")) != int(wrap):
                self._message.configure(wraplength=wrap)
            compact = width < 520
            if compact != self._layout_compact:
                self._layout_actions(compact)
        except Exception:
            pass

    def set_message(self, *, severity=None, title="", message="",
                    action_text="", action=None, dismissible=None) -> bool:
        """Ersetzt Inhalt und Darstellung vollständig. Wirft nie."""
        try:
            if severity is not None:
                self._severity = normalize_info_severity(severity)
            style = info_bar_style(self._severity)
            self.configure(fg_color=style["surface"],
                           border_color=style["border"])
            self._icon.configure(text=style["symbol"],
                                 text_color=style["foreground"])
            clean_title = str(title or "").strip()
            severity_label = style["label"]
            heading = (
                title
                if clean_title.casefold().startswith(
                    severity_label.casefold())
                else I18N.localized_text(
                    severity_label, ": ", title)
                if clean_title else severity_label)
            self._title.configure(text=heading,
                                  text_color=style["foreground"])
            self._message.configure(text=message or "")

            self._action = action if callable(action) else None
            clean_action = str(action_text or "").strip()
            self._has_action = bool(clean_action and self._action is not None)
            if self._has_action:
                self._action_button.configure(text=clean_action, state="normal")
            if dismissible is not None:
                self._dismissible = bool(dismissible)
            return self._layout_actions(self._layout_compact)
        except Exception:
            return False

    def _run_action(self) -> None:
        try:
            if callable(self._action):
                self._action()
        except Exception:
            pass

    def dismiss(self) -> None:
        """Blendet die Leiste über ihren aktuellen Geometriemanager aus."""
        try:
            try:
                self.event_generate("<<UltraInfoBarClosed>>")
            except Exception:
                pass
            if callable(self._on_close):
                try:
                    self._on_close()
                except Exception:
                    pass
            manager = self.winfo_manager()
            if manager == "grid":
                self.grid_remove()
            elif manager == "pack":
                self.pack_forget()
            elif manager == "place":
                self.place_forget()
        except Exception:
            pass


SOURCE_PROGRESS_STATES = ("idle", "running", "complete", "warning", "error")
_SOURCE_PROGRESS_STYLES = {
    "idle": {
        "label": "Bereit", "text_color": T.C_MUTED,
        "progress_color": T.C_PROGRESS,
    },
    "running": {
        "label": "Läuft", "text_color": T.C_ACCENT_INK,
        "progress_color": T.C_PROGRESS,
    },
    "complete": {
        "label": "Fertig", "text_color": T.C_SUCCESS_INK,
        "progress_color": T.C_SUCCESS_PROGRESS,
    },
    "warning": {
        "label": "Hinweis", "text_color": T.C_WARNING_INK,
        "progress_color": T.C_WARNING_INK,
    },
    "error": {
        "label": "Fehler", "text_color": T.C_DANGER_INK,
        "progress_color": T.C_DANGER_INK,
    },
}


def normalize_source_progress_state(value) -> str:
    """Return one closed source-progress state; unknown values are idle."""
    try:
        state = str(value or "").strip().lower()
        return state if state in SOURCE_PROGRESS_STATES else "idle"
    except Exception:
        return "idle"


def source_progress_style(state="idle") -> dict:
    """Return an isolated visual model for a source-progress state."""
    try:
        return dict(_SOURCE_PROGRESS_STYLES[
            normalize_source_progress_state(state)])
    except Exception:
        return dict(_SOURCE_PROGRESS_STYLES["idle"])


class UltraProgressStatus(ctk.CTkFrame):
    """Compact, accessible status card for long source operations.

    A determinate value is shown only when the caller supplies a trustworthy
    fraction in ``0..1``. Unknown work uses an explicit ``Läuft`` label plus
    an indeterminate bar (or a static reduced-motion representation), so
    colour and animation are never the only status signals. Public updates
    are defensive and never raise.
    """

    def __init__(self, parent, *, title_text="Quellenprüfung",
                 detail="Noch nicht gestartet", progress=None, state="idle",
                 **kwargs):
        kwargs.setdefault("corner_radius", T.R_ROW)
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("border_color", T.C_BORDER_SOFT)
        kwargs.setdefault("fg_color", T.C_CARD2)
        super().__init__(parent, **kwargs)
        self.grid_columnconfigure(0, weight=1)

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew",
                 padx=T.S_12, pady=(T.S_10, T.S_4))
        top.grid_columnconfigure(0, weight=1)
        self._title = ctk.CTkLabel(
            top, text="", anchor="w", justify="left",
            font=caption_font("bold"), text_color=T.C_INK)
        self._title.grid(row=0, column=0, sticky="ew")
        self._value = ctk.CTkLabel(
            top, text="", anchor="e", justify="right",
            font=mono(T.TYPE_CAPTION, "bold"), text_color=T.C_MUTED)
        self._value.grid(row=0, column=1, sticky="e", padx=(T.S_12, 0))

        self._bar = ctk.CTkProgressBar(
            self, height=T.S_8, corner_radius=T.S_4,
            fg_color=T.C_BORDER, progress_color=T.C_PROGRESS,
            mode="determinate")
        self._bar.grid(row=1, column=0, sticky="ew", padx=T.S_12)
        self._bar.set(0)

        self._detail = ctk.CTkLabel(
            self, text="", anchor="w", justify="left",
            wraplength=700, font=caption_font(), text_color=T.C_INK2)
        self._detail.grid(row=2, column=0, sticky="ew",
                          padx=T.S_12, pady=(T.S_4, T.S_10))
        self.set_status(
            title=title_text, detail=detail,
            progress=progress, state=state)

    @staticmethod
    def _fraction(value):
        try:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return None
            number = float(value)
            if number != number or number < 0.0 or number > 1.0:
                return None
            return number
        except Exception:
            return None

    def set_status(self, *, title="", detail="", progress=None,
                   state="idle") -> bool:
        """Replace the complete visual state; malformed progress stays unknown."""
        try:
            normalized = normalize_source_progress_state(state)
            style = source_progress_style(normalized)
            fraction = self._fraction(progress)
            self._bar.stop()
            self._bar.configure(progress_color=style["progress_color"])
            self._title.configure(text=str(title or "Quellenprüfung"))
            self._detail.configure(text=detail or "")
            self._value.configure(text_color=style["text_color"])

            if normalized == "complete":
                self._bar.configure(mode="determinate")
                self._bar.set(1.0)
                self._value.configure(text=style["label"])
            elif fraction is not None:
                self._bar.configure(mode="determinate")
                self._bar.set(fraction)
                self._value.configure(
                    text=f"{int(round(fraction * 100))} %")
            elif normalized == "running":
                if T.reduced_motion():
                    self._bar.configure(mode="determinate")
                    self._bar.set(0.5)
                else:
                    self._bar.configure(mode="indeterminate")
                    self._bar.start()
                self._value.configure(text=style["label"])
            else:
                self._bar.configure(mode="determinate")
                self._bar.set(0.0)
                self._value.configure(text=style["label"])
            return True
        except Exception:
            try:
                self._bar.stop()
            except Exception:
                pass
            return False


class EmptyState(ctk.CTkFrame):
    """Ruhiger Leerzustand mit Erklärung und höchstens zwei Aktionen."""

    def __init__(self, parent, *, icon="○", title="", message="",
                 primary_text="", primary_action=None, secondary_text="",
                 secondary_action=None, wraplength=560, **kwargs):
        kwargs.setdefault("fg_color", "transparent")
        super().__init__(parent, **kwargs)
        self._primary_action = None
        self._secondary_action = None
        try:
            self._wraplength = max(160, int(wraplength))
        except Exception:
            self._wraplength = 560

        self.grid_columnconfigure(0, weight=1)
        self._icon = ctk.CTkLabel(
            self, text="", font=ui(T.TYPE_TITLE, "bold"),
            text_color=T.C_MUTED)
        self._icon.grid(row=0, column=0, pady=(T.S_24, T.S_8))
        self._title = ctk.CTkLabel(
            self, text="", font=subtitle(), text_color=T.C_INK_HEAD,
            anchor="center", justify="center")
        self._title.grid(row=1, column=0, sticky="ew")
        self._message = ctk.CTkLabel(
            self, text="", font=body(), text_color=T.C_INK2,
            anchor="center", justify="center", wraplength=self._wraplength)
        self._message.grid(row=2, column=0, sticky="ew",
                           padx=T.S_24, pady=(T.S_4, T.S_16))

        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(row=3, column=0, pady=(0, T.S_24))
        self._primary_button = UltraButton(
            actions, variant="primary", text="", width=152,
            command=self._run_primary)
        self._primary_button.grid(row=0, column=0)
        self._secondary_button = UltraButton(
            actions, variant="secondary", text="", width=136,
            command=self._run_secondary)
        self._secondary_button.grid(row=0, column=1, padx=(T.S_8, 0))
        self.set_content(
            icon=icon, title_text=title, message=message,
            primary_text=primary_text, primary_action=primary_action,
            secondary_text=secondary_text, secondary_action=secondary_action)

    def set_content(self, *, icon="○", title_text="", message="",
                    primary_text="", primary_action=None,
                    secondary_text="", secondary_action=None) -> bool:
        """Ersetzt Texte und optionale Aktionen. Wirft nie."""
        try:
            self._icon.configure(text=str(icon or "○"))
            self._title.configure(text=str(title_text or ""))
            self._message.configure(text=str(message or ""))
            self._primary_action = (primary_action
                                    if callable(primary_action) else None)
            self._secondary_action = (secondary_action
                                      if callable(secondary_action) else None)
            p_text = str(primary_text or "").strip()
            s_text = str(secondary_text or "").strip()
            if p_text and self._primary_action is not None:
                self._primary_button.configure(text=p_text, state="normal")
                self._primary_button.grid(row=0, column=0)
            else:
                self._primary_button.grid_remove()
            if s_text and self._secondary_action is not None:
                self._secondary_button.configure(text=s_text, state="normal")
                self._secondary_button.grid(row=0, column=1,
                                            padx=(T.S_8, 0))
            else:
                self._secondary_button.grid_remove()
            return True
        except Exception:
            return False

    def _run_primary(self) -> None:
        try:
            if callable(self._primary_action):
                self._primary_action()
        except Exception:
            pass

    def _run_secondary(self) -> None:
        try:
            if callable(self._secondary_action):
                self._secondary_action()
        except Exception:
            pass


_CHIP_VARIANTS = {
    "neutral": (T.C_CARD2, T.C_INK2),
    "accent": (T.C_ACCENT_SOFT, T.C_ACCENT_INK),
    "success": (T.C_SUCCESS_SOFT, T.C_SUCCESS_INK),
    "warning": (T.C_WARN_BG, T.C_WARNING_INK),
    "danger": (T.C_DANGER_SOFT, T.C_DANGER_INK),
}


def chip(parent, text, fg=None, txt=None, font_size=10,
         variant="neutral") -> ctk.CTkLabel:
    """Kleines Pill-Label (Kind-Chips, Status-Chips)."""
    try:
        default_fg, default_txt = _CHIP_VARIANTS.get(
            str(variant).lower(), _CHIP_VARIANTS["neutral"])
    except Exception:
        default_fg, default_txt = _CHIP_VARIANTS["neutral"]
    return ctk.CTkLabel(
                        parent,
                        text=I18N.localized_text("  ", text, "  "),
                        corner_radius=10,
                        fg_color=fg or default_fg,
                        text_color=txt or default_txt,
                        font=ui(font_size, "bold"),
                        height=T.TARGET_MIN)


def stat_cell(parent, caption: str, initial: str = "–"):
    """Kennzahl (Wert 20/700 + Caption 10.5 muted). Gibt (frame, value_label) zurueck."""
    f = ctk.CTkFrame(parent, fg_color="transparent")
    val = ctk.CTkLabel(f, text=initial, font=ui(20, "bold"),
                       text_color=T.C_INK, anchor="w")
    val.pack(anchor="w")
    ctk.CTkLabel(f, text=str(caption or ""), font=caption_font("bold"),
                 text_color=T.C_MUTED, anchor="w").pack(anchor="w")
    return f, val


def vdivider(parent, height: int = 34) -> ctk.CTkFrame:
    return ctk.CTkFrame(parent, width=1, height=height,
                        fg_color=T.C_BORDER, corner_radius=0)


def hdivider(parent) -> ctk.CTkFrame:
    return ctk.CTkFrame(parent, height=1, fg_color=T.C_BORDER_SOFT, corner_radius=0)


# ── Wortmarke ────────────────────────────────────────────────────────────────

def wordmark(parent) -> ctk.CTkFrame:
    """Terracotta-Quadrat mit Disc-Glyph + 'Ultra' (Serif) + 'DISC RIPPER'."""
    row = ctk.CTkFrame(parent, fg_color="transparent")

    cv = tk.Canvas(row, width=34, height=34, highlightthickness=0,
                   bg=T.pick(T.C_SIDEBAR))
    _rounded_rect(cv, 1, 1, 33, 33, 10, fill=T.C_ACCENT)
    cv.create_oval(9, 9, 25, 25, outline="#FFFFFF", width=1.6)
    cv.create_oval(15.5, 15.5, 18.5, 18.5, fill="#FFFFFF", outline="")
    cv.pack(side="left")
    row._wm_canvas = cv   # fuer Theme-Wechsel erreichbar

    txt = ctk.CTkFrame(row, fg_color="transparent")
    txt.pack(side="left", padx=(10, 0))
    ctk.CTkLabel(txt, text="Ultra", font=serif(23), text_color=T.C_INK_HEAD,
                 anchor="w").pack(anchor="w")
    ctk.CTkLabel(txt, text=T.letterspace("DISC RIPPER"), font=ui(9, "bold"),
                 text_color=T.C_MUTED, anchor="w").pack(anchor="w", pady=(0, 2))
    return row


def _rounded_rect(cv, x1, y1, x2, y2, r, **kw):
    pts = [x1+r,y1, x2-r,y1, x2,y1, x2,y1+r, x2,y2-r, x2,y2, x2-r,y2,
           x1+r,y2, x1,y2, x1,y2-r, x1,y1+r, x1,y1]
    return cv.create_polygon(pts, smooth=True, **kw)


# ── Sidebar-Navigation ────────────────────────────────────────────────────────

class NavButton(ctk.CTkFrame):
    """Sidebar-Nav-Eintrag: Icon + Text, Aktiv-Zustand, optional Badge/Puls-Punkt."""

    def __init__(self, parent, icon: str, text: str, command):
        super().__init__(parent, fg_color="transparent",
                         height=T.CONTROL_HEIGHT_MD)
        self.pack_propagate(False)
        self._command = command
        self._active = False
        self._dot_on = False
        self._dot_visible = False
        self._pulse_after_id = None

        self._btn = UltraButton(
            self, variant="subtle",
            text=I18N.localized_text(
                I18N.raw_text(f"{icon}   "), text),
            command=command,
            height=T.CONTROL_HEIGHT_MD, corner_radius=T.R_ROW, anchor="w",
            text_color=T.C_INK2, font=ui(13, "bold"))
        self._btn.pack(fill="both", expand=True)

        # Badge (Pill) & Puls-Punkt – ueber dem Button platziert
        self._badge = ctk.CTkLabel(self, text="", corner_radius=9,
                                   fg_color=T.C_ACCENT, text_color="#FFFFFF",
                                   font=ui(10, "bold"), height=18, width=24)
        self._dot = tk.Canvas(self, width=10, height=10, highlightthickness=0,
                              bg=T.pick(T.C_SIDEBAR))
        self._dot_id = self._dot.create_oval(2, 2, 8, 8, fill=T.C_ACCENT, outline="")

    def set_active(self, active: bool):
        self._active = active
        if active:
            self._btn.configure(fg_color=T.C_ACCENT_SOFT, text_color=T.C_ACCENT_INK,
                                hover_color=T.C_ACCENT_SOFT)
        else:
            self._btn.configure(fg_color="transparent", text_color=T.C_INK2,
                                hover_color=T.C_HOVER)

    def set_badge(self, text):
        if text:
            self._badge.configure(text=f" {text} ")
            self._badge.place(relx=1.0, rely=0.5, x=-10, anchor="e")
        else:
            self._badge.place_forget()

    def set_dot(self, visible: bool):
        if visible and not self._dot_visible:
            self._dot.place(relx=1.0, rely=0.5, x=-14, anchor="e")
            self._dot_visible = True
            if T.reduced_motion():
                try:
                    self._dot.itemconfigure(self._dot_id, fill=T.C_ACCENT)
                except Exception:
                    pass
            else:
                self._pulse()
        elif not visible and self._dot_visible:
            self._dot.place_forget()
            self._dot_visible = False
            self._stop_pulse()

    def _stop_pulse(self):
        """Beendet genau die eigene Puls-Schleife und zeigt einen ruhigen Punkt."""
        try:
            if self._pulse_after_id is not None:
                self.after_cancel(self._pulse_after_id)
        except Exception:
            pass
        self._pulse_after_id = None
        self._dot_on = True
        try:
            self._dot.itemconfigure(self._dot_id, fill=T.C_ACCENT)
        except Exception:
            pass

    def _pulse(self):
        if not self._dot_visible:
            self._pulse_after_id = None
            return
        if T.reduced_motion():
            self._stop_pulse()
            return
        self._dot_on = not self._dot_on
        try:
            self._dot.itemconfigure(
                self._dot_id,
                fill=T.C_ACCENT if self._dot_on else T.pick(T.C_ACCENT_BORDER))
            self._pulse_after_id = self.after(T.MOTION_PULSE_MS, self._pulse)
        except Exception:
            self._dot_visible = False
            self._pulse_after_id = None

    def refresh_theme(self):
        """Nach einem Hell/Dunkel-Wechsel: Canvas-Hintergrund + Farben angleichen."""
        try:
            self._dot.configure(bg=T.pick(T.C_SIDEBAR))
        except Exception:
            pass
        self.set_active(self._active)
        try:
            if T.reduced_motion():
                self._stop_pulse()
            elif self._dot_visible and self._pulse_after_id is None:
                self._pulse()
        except Exception:
            self._stop_pulse()


# ── Mausrad-Isolation fuer VERSCHACHTELTE Scrollbereiche ─────────────────────
#
# customtkinter-Eigenheit: Liegt ein CTkScrollableFrame (z.B. die Audio-/
# Untertitel-Sprachlisten) INNERHALB eines anderen CTkScrollableFrame (die
# Titel-Seite), scrollen beim Mausrad BEIDE gleichzeitig – die Seite springt
# mit, sobald man ueber der Sprachenliste scrollt. Grund: beide binden ihr
# Rad-Handling ueber bind_all, und der innere Bereich ist Kind des aeusseren.
#
# Loesung: Auf dem inneren Canvas + allen (auch dynamisch neu erzeugten)
# Kindern ein direktes <MouseWheel>-Bind, das NUR den inneren Bereich bewegt
# und mit 'break' die bind_all-Handler stoppt. Ist der innere Inhalt gar
# nicht scrollbar (wenige Spuren), wird das Event DURCHGELASSEN, damit die
# Seite normal weiterscrollt (keine „tote Zone").

def isolate_wheel(scrollframe) -> None:
    """Bindet die Mausrad-Isolation auf einen inneren CTkScrollableFrame.
    Nach jedem Neuaufbau der Kinder (z.B. neue Checkbox-Listen) erneut
    aufrufen, damit auch die neuen Widgets gebunden sind. Wirft nie."""
    try:
        canvas = scrollframe._parent_canvas
    except Exception:
        return

    def _scrollable() -> bool:
        try:
            lo, hi = canvas.yview()
            return not (lo <= 0.0 and hi >= 1.0)
        except Exception:
            return False

    def _wheel(event):
        if not _scrollable():
            return None            # durchreichen -> Seite scrollt normal
        try:
            delta = int(event.delta)
            if delta:
                canvas.yview_scroll(int(-delta / 6), "units")
        except Exception:
            pass
        return "break"             # stoppt die bind_all-Handler (kein Doppel)

    def _bind_tree(w):
        try:
            w.bind("<MouseWheel>", _wheel)
        except Exception:
            return
        try:
            for c in w.winfo_children():
                _bind_tree(c)
        except Exception:
            pass

    try:
        _bind_tree(canvas)
        _bind_tree(scrollframe)
    except Exception:
        pass


# ── Toggle-Zeile (Einstellungen) ─────────────────────────────────────────────

def switch_row(parent, title: str, subtitle: str, variable) -> ctk.CTkFrame:
    """Design-Toggle-Zeile: Titel + Beschreibung links, Switch rechts."""
    row = ctk.CTkFrame(parent, fg_color="transparent")
    left = ctk.CTkFrame(row, fg_color="transparent")
    left.pack(side="left", fill="x", expand=True)
    ctk.CTkLabel(left, text=title, font=ui(13, "bold"),
                 text_color=T.C_INK, anchor="w").pack(anchor="w")
    if subtitle:
        ctk.CTkLabel(left, text=subtitle, font=ui(11),
                     text_color=T.C_INK2, anchor="w", justify="left",
                     wraplength=430).pack(anchor="w")
    sw = UltraSwitch(row, text="", variable=variable, width=48)
    sw.pack(side="right", padx=(10, 0))
    return row
