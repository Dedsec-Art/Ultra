"""CustomTkinter compatibility facade with conservative live localization.

Only presentation is translated.  Choice widgets keep their canonical values
in the variables and callbacks used by Ultra's business logic.
"""

from __future__ import annotations

import tkinter as _tk

import customtkinter as _ctk

from . import i18n


def _translated(value):
    try:
        return i18n.render_text(value)
    except BaseException:
        return value


class _LocalizedTextMixin:
    _i18n_text_keys = ("text", "placeholder_text")

    def __init__(self, *args, **kwargs):
        self._i18n_text_sources = {}
        localized = dict(kwargs)
        self._i18n_localize = bool(localized.pop("localize", True))
        for key in self._i18n_text_keys:
            if key in localized:
                self._i18n_text_sources[key] = localized[key]
                if self._i18n_localize:
                    localized[key] = _translated(localized[key])
        super().__init__(*args, **localized)
        i18n.register_refresher(self)

    def configure(self, require_redraw=False, **kwargs):
        localized = dict(kwargs)
        localize_changed = "localize" in localized
        if localize_changed:
            self._i18n_localize = bool(localized.pop("localize"))
        for key in self._i18n_text_keys:
            if key in localized:
                self._i18n_text_sources[key] = localized[key]
                if self._i18n_localize:
                    localized[key] = _translated(localized[key])
        if localize_changed:
            for key, source in self._i18n_text_sources.items():
                if key not in localized:
                    localized[key] = (
                        _translated(source)
                        if self._i18n_localize else source)
        return super().configure(
            require_redraw=require_redraw, **localized)

    config = configure

    def _refresh_language(self):
        try:
            localized = {
                key: (_translated(value)
                      if self._i18n_localize else value)
                for key, value in self._i18n_text_sources.items()}
            if localized:
                super().configure(**localized)
        except BaseException:
            pass

    def destroy(self):
        i18n.unregister_refresher(self)
        try:
            return super().destroy()
        except BaseException:
            return None


class _LocalizedTitleMixin:
    def __init__(self, *args, **kwargs):
        self._i18n_title_source = None
        super().__init__(*args, **kwargs)
        i18n.register_refresher(self)

    def title(self, string=None):
        if string is None:
            try:
                return super().title()
            except BaseException:
                return ""
        self._i18n_title_source = string
        try:
            return super().title(_translated(string))
        except BaseException:
            try:
                return super().title(string)
            except BaseException:
                return None

    def _refresh_language(self):
        try:
            if self._i18n_title_source is not None:
                super().title(_translated(self._i18n_title_source))
        except BaseException:
            pass

    def destroy(self):
        i18n.unregister_refresher(self)
        try:
            return super().destroy()
        except BaseException:
            return None


class CTk(_LocalizedTitleMixin, _ctk.CTk):
    pass


class CTkToplevel(_LocalizedTitleMixin, _ctk.CTkToplevel):
    pass


class CTkLabel(_LocalizedTextMixin, _ctk.CTkLabel):
    _i18n_text_keys = ("text",)


class CTkButton(_LocalizedTextMixin, _ctk.CTkButton):
    _i18n_text_keys = ("text",)


class CTkCheckBox(_LocalizedTextMixin, _ctk.CTkCheckBox):
    _i18n_text_keys = ("text",)


class CTkRadioButton(_LocalizedTextMixin, _ctk.CTkRadioButton):
    _i18n_text_keys = ("text",)


class CTkSwitch(_LocalizedTextMixin, _ctk.CTkSwitch):
    _i18n_text_keys = ("text",)


class CTkEntry(_LocalizedTextMixin, _ctk.CTkEntry):
    _i18n_text_keys = ("placeholder_text",)


class _LocalizedChoiceMixin:
    """Display translated choices while preserving canonical values."""

    def _prepare_i18n_choice(
            self, master, values, variable, command, localize_values=True):
        self._i18n_choice_values = list(values or [])
        self._i18n_choice_variable = variable
        self._i18n_choice_command = command
        self._i18n_localize_values = localize_values
        self._i18n_choice_trace = None
        self._i18n_display_trace = None
        self._i18n_syncing = False
        self._rebuild_i18n_choice_map()
        try:
            current = (variable.get() if variable is not None
                       else (self._i18n_choice_values[0]
                             if self._i18n_choice_values else ""))
        except BaseException:
            current = (self._i18n_choice_values[0]
                       if self._i18n_choice_values else "")
        self._i18n_choice_current = str(current or "")
        display = self._display_choice(self._i18n_choice_current)
        try:
            display_var = _tk.StringVar(master=master, value=display)
        except BaseException:
            display_var = _tk.StringVar(value=display)
        self._i18n_display_variable = display_var
        return (
            list(self._i18n_choice_displays),
            display_var,
            self._i18n_display_selected,
        )

    def _choice_should_localize(self, canonical) -> bool:
        try:
            rule = self._i18n_localize_values
            if isinstance(rule, bool):
                return rule
            if callable(rule):
                return bool(rule(canonical))
            return canonical in rule
        except BaseException:
            return False

    def _rebuild_i18n_choice_map(self):
        """Build a bijection, disambiguating translated/custom collisions."""
        entries = []
        try:
            values = [str(value or "") for value in self._i18n_choice_values]
        except BaseException:
            values = []
        for canonical in values:
            localized = self._choice_should_localize(canonical)
            label = _translated(canonical) if localized else canonical
            entries.append((canonical, str(label or ""), localized))

        groups = {}
        for entry in entries:
            groups.setdefault(entry[1], []).append(entry)

        canonical_to_display = {}
        display_to_canonical = {}
        displays = []
        for canonical, label, localized in entries:
            group = groups.get(label, ())
            winner = next(
                (item for item in group if item[2]), group[0] if group else None)
            candidate = label
            if len(group) > 1 and winner and canonical != winner[0]:
                suffix = (canonical if localized
                          else _translated("Benutzerdefiniert"))
                candidate = f"{label} ({suffix})"
            base = candidate
            number = 2
            while candidate in display_to_canonical:
                candidate = f"{base} {number}"
                number += 1
            canonical_to_display[canonical] = candidate
            display_to_canonical[candidate] = canonical
            displays.append(candidate)

        self._i18n_canonical_to_display = canonical_to_display
        self._i18n_display_to_canonical = display_to_canonical
        self._i18n_choice_displays = displays

    def _display_choice(self, canonical) -> str:
        value = str(canonical or "")
        try:
            return self._i18n_canonical_to_display.get(value, value)
        except BaseException:
            return value

    def _attach_i18n_choice_trace(self):
        try:
            variable = self._i18n_choice_variable
            if variable is not None:
                self._i18n_choice_trace = variable.trace_add(
                    "write", self._i18n_external_changed)
        except BaseException:
            self._i18n_choice_trace = None

    def _attach_i18n_display_trace(self):
        try:
            self._i18n_display_trace = (
                self._i18n_display_variable.trace_add(
                    "write", self._i18n_display_changed))
        except BaseException:
            self._i18n_display_trace = None

    def _detach_i18n_choice_trace(self):
        try:
            if (self._i18n_choice_variable is not None
                    and self._i18n_choice_trace):
                self._i18n_choice_variable.trace_remove(
                    "write", self._i18n_choice_trace)
        except BaseException:
            pass
        self._i18n_choice_trace = None

    def _detach_i18n_display_trace(self):
        try:
            if self._i18n_display_trace:
                self._i18n_display_variable.trace_remove(
                    "write", self._i18n_display_trace)
        except BaseException:
            pass
        self._i18n_display_trace = None

    def _canonical_choice(self, value, *, prefer_canonical=False) -> str:
        shown = str(value or "")
        try:
            values = tuple(str(item or "") for item in self._i18n_choice_values)
            if prefer_canonical and shown in values:
                return shown
            if shown in self._i18n_display_to_canonical:
                return self._i18n_display_to_canonical[shown]
            if shown in values:
                return shown
        except BaseException:
            pass
        return shown

    def _set_display_safely(self, value):
        try:
            self._i18n_syncing = True
            return self._set_display_choice(value)
        except BaseException:
            return None
        finally:
            self._i18n_syncing = False

    def _i18n_display_selected(self, displayed):
        canonical = self._canonical_choice(displayed)
        self._i18n_choice_current = canonical
        try:
            if (self._i18n_choice_variable is not None
                    and str(self._i18n_choice_variable.get()) != canonical):
                self._i18n_choice_variable.set(canonical)
        except BaseException:
            pass
        try:
            if callable(self._i18n_choice_command):
                self._i18n_choice_command(canonical)
        except BaseException:
            pass

    def _i18n_display_changed(self, *_args):
        """Keep editable ComboBox StringVars canonical as the user types."""
        try:
            if self._i18n_syncing:
                return
            displayed = str(self._i18n_display_variable.get() or "")
            canonical = self._canonical_choice(displayed)
            self._i18n_choice_current = canonical
            variable = self._i18n_choice_variable
            if variable is not None and str(variable.get() or "") != canonical:
                self._i18n_syncing = True
                try:
                    variable.set(canonical)
                finally:
                    self._i18n_syncing = False
        except BaseException:
            pass

    def _i18n_external_changed(self, *_args):
        try:
            if self._i18n_syncing:
                return
            canonical = str(self._i18n_choice_variable.get() or "")
            self._i18n_choice_current = canonical
            self._set_display_safely(self._display_choice(canonical))
        except BaseException:
            pass

    def _set_canonical_choice(self, value):
        canonical = self._canonical_choice(value, prefer_canonical=True)
        self._i18n_choice_current = canonical
        try:
            if self._i18n_choice_variable is not None:
                self._i18n_choice_variable.set(canonical)
        except BaseException:
            pass
        self._set_display_safely(self._display_choice(canonical))

    def get(self):
        try:
            if self._i18n_choice_variable is not None:
                return str(self._i18n_choice_variable.get() or "")
            displayed = self._get_display_choice()
            canonical = self._canonical_choice(displayed)
            self._i18n_choice_current = canonical
            return canonical
        except BaseException:
            return str(getattr(self, "_i18n_choice_current", "") or "")

    def _refresh_language(self):
        try:
            self._rebuild_i18n_choice_map()
            self._configure_display_values(list(self._i18n_choice_displays))
            self._set_display_safely(
                self._display_choice(self._i18n_choice_current))
        except BaseException:
            pass

    def destroy(self):
        self._detach_i18n_choice_trace()
        self._detach_i18n_display_trace()
        i18n.unregister_refresher(self)
        try:
            return super().destroy()
        except BaseException:
            return None


class CTkOptionMenu(_LocalizedChoiceMixin, _ctk.CTkOptionMenu):
    def __init__(self, master, *args, **kwargs):
        values = kwargs.pop("values", None)
        variable = kwargs.pop("variable", None)
        command = kwargs.pop("command", None)
        localize_values = kwargs.pop("localize_values", True)
        shown, display_var, callback = self._prepare_i18n_choice(
            master, values, variable, command, localize_values)
        super().__init__(
            master, *args, values=shown, variable=display_var,
            command=callback, **kwargs)
        self._attach_i18n_choice_trace()
        self._attach_i18n_display_trace()
        self._set_display_safely(
            self._display_choice(self._i18n_choice_current))
        i18n.register_refresher(self)

    def _set_display_choice(self, value):
        return _ctk.CTkOptionMenu.set(self, value)

    def _get_display_choice(self):
        return _ctk.CTkOptionMenu.get(self)

    def _configure_display_values(self, values):
        return _ctk.CTkOptionMenu.configure(self, values=values)

    def set(self, value):
        self._set_canonical_choice(value)

    def cget(self, attribute_name):
        if attribute_name == "values":
            return list(self._i18n_choice_values)
        if attribute_name == "variable":
            return self._i18n_choice_variable
        if attribute_name == "command":
            return self._i18n_choice_command
        return _ctk.CTkOptionMenu.cget(self, attribute_name)

    def configure(self, require_redraw=False, **kwargs):
        localized = dict(kwargs)
        if "localize_values" in localized:
            self._i18n_localize_values = localized.pop("localize_values")
        if "values" in localized:
            self._i18n_choice_values = list(localized.pop("values") or [])
        if ("values" in kwargs or "localize_values" in kwargs):
            self._rebuild_i18n_choice_map()
            localized["values"] = list(self._i18n_choice_displays)
        if "command" in localized:
            self._i18n_choice_command = localized.pop("command")
            localized["command"] = self._i18n_display_selected
        if "variable" in localized:
            self._detach_i18n_choice_trace()
            self._i18n_choice_variable = localized.pop("variable")
            localized["variable"] = self._i18n_display_variable
            self._attach_i18n_choice_trace()
            self._i18n_external_changed()
        return _ctk.CTkOptionMenu.configure(
            self, require_redraw=require_redraw, **localized)

    config = configure


class CTkSegmentedButton(_LocalizedChoiceMixin, _ctk.CTkSegmentedButton):
    def __init__(self, master, *args, **kwargs):
        values = kwargs.pop("values", None)
        variable = kwargs.pop("variable", None)
        command = kwargs.pop("command", None)
        localize_values = kwargs.pop("localize_values", True)
        shown, display_var, callback = self._prepare_i18n_choice(
            master, values, variable, command, localize_values)
        super().__init__(
            master, *args, values=shown, variable=display_var,
            command=callback, **kwargs)
        self._attach_i18n_choice_trace()
        self._attach_i18n_display_trace()
        self._set_display_safely(
            self._display_choice(self._i18n_choice_current))
        i18n.register_refresher(self)

    def _set_display_choice(self, value):
        return _ctk.CTkSegmentedButton.set(self, value)

    def _get_display_choice(self):
        return _ctk.CTkSegmentedButton.get(self)

    def _configure_display_values(self, values):
        return _ctk.CTkSegmentedButton.configure(self, values=values)

    def set(self, value, from_variable_callback=False,
            from_button_callback=False):
        if from_button_callback:
            displayed = str(value or "")
            return _ctk.CTkSegmentedButton.set(
                self, displayed,
                from_variable_callback=from_variable_callback,
                from_button_callback=from_button_callback)
        self._set_canonical_choice(value)

    def cget(self, attribute_name):
        if attribute_name == "values":
            return list(self._i18n_choice_values)
        if attribute_name == "variable":
            return self._i18n_choice_variable
        if attribute_name == "command":
            return self._i18n_choice_command
        return _ctk.CTkSegmentedButton.cget(self, attribute_name)

    def configure(self, **kwargs):
        localized = dict(kwargs)
        if "localize_values" in localized:
            self._i18n_localize_values = localized.pop("localize_values")
        if "values" in localized:
            self._i18n_choice_values = list(localized.pop("values") or [])
        if ("values" in kwargs or "localize_values" in kwargs):
            self._rebuild_i18n_choice_map()
            localized["values"] = list(self._i18n_choice_displays)
        if "command" in localized:
            self._i18n_choice_command = localized.pop("command")
            localized["command"] = self._i18n_display_selected
        if "variable" in localized:
            self._detach_i18n_choice_trace()
            self._i18n_choice_variable = localized.pop("variable")
            localized["variable"] = self._i18n_display_variable
            self._attach_i18n_choice_trace()
            self._i18n_external_changed()
        return _ctk.CTkSegmentedButton.configure(self, **localized)

    config = configure


class CTkComboBox(_LocalizedChoiceMixin, _ctk.CTkComboBox):
    """Localized display list with canonical media rows for application code."""

    def __init__(self, master, *args, **kwargs):
        values = kwargs.pop("values", None)
        variable = kwargs.pop("variable", None)
        command = kwargs.pop("command", None)
        localize_values = kwargs.pop("localize_values", True)
        shown, display_var, callback = self._prepare_i18n_choice(
            master, values, variable, command, localize_values)
        super().__init__(
            master, *args, values=shown, variable=display_var,
            command=callback, **kwargs)
        self._attach_i18n_choice_trace()
        self._attach_i18n_display_trace()
        self._set_display_safely(
            self._display_choice(self._i18n_choice_current))
        i18n.register_refresher(self)

    def _set_display_choice(self, value):
        return _ctk.CTkComboBox.set(self, value)

    def _get_display_choice(self):
        return _ctk.CTkComboBox.get(self)

    def _configure_display_values(self, values):
        return _ctk.CTkComboBox.configure(self, values=values)

    def set(self, value):
        self._set_canonical_choice(value)

    def cget(self, attribute_name):
        if attribute_name == "values":
            return list(self._i18n_choice_values)
        if attribute_name == "variable":
            return self._i18n_choice_variable
        if attribute_name == "command":
            return self._i18n_choice_command
        return _ctk.CTkComboBox.cget(self, attribute_name)

    def configure(self, require_redraw=False, **kwargs):
        localized = dict(kwargs)
        if "localize_values" in localized:
            self._i18n_localize_values = localized.pop("localize_values")
        if "values" in localized:
            self._i18n_choice_values = list(localized.pop("values") or [])
        if ("values" in kwargs or "localize_values" in kwargs):
            self._rebuild_i18n_choice_map()
            localized["values"] = list(self._i18n_choice_displays)
        if "command" in localized:
            self._i18n_choice_command = localized.pop("command")
            localized["command"] = self._i18n_display_selected
        if "variable" in localized:
            self._detach_i18n_choice_trace()
            self._i18n_choice_variable = localized.pop("variable")
            localized["variable"] = self._i18n_display_variable
            self._attach_i18n_choice_trace()
            self._i18n_external_changed()
        return _ctk.CTkComboBox.configure(
            self, require_redraw=require_redraw, **localized)

    config = configure


CTkTextbox = _ctk.CTkTextbox


class CTkInputDialog(_ctk.CTkInputDialog):
    def __init__(self, *args, **kwargs):
        self._i18n_dialog_title = kwargs.get("title", "CTkDialog")
        self._i18n_dialog_text = kwargs.get("text", "CTkDialog")
        localized = dict(kwargs)
        if "title" in localized:
            localized["title"] = _translated(localized["title"])
        if "text" in localized:
            localized["text"] = _translated(localized["text"])
        super().__init__(*args, **localized)
        i18n.register_refresher(self)

    def _create_widgets(self):
        try:
            super()._create_widgets()
            self._ok_button.configure(text=_translated("OK"))
            self._cancel_button.configure(text=_translated("Abbrechen"))
        except BaseException:
            pass

    def _refresh_language(self):
        try:
            self._title = _translated(self._i18n_dialog_title)
            self._text = _translated(self._i18n_dialog_text)
            self.title(self._title)
            label = getattr(self, "_label", None)
            if label is not None:
                label.configure(text=self._text)
            ok_button = getattr(self, "_ok_button", None)
            if ok_button is not None:
                ok_button.configure(text=_translated("OK"))
            cancel_button = getattr(self, "_cancel_button", None)
            if cancel_button is not None:
                cancel_button.configure(text=_translated("Abbrechen"))
        except BaseException:
            pass

    def destroy(self):
        i18n.unregister_refresher(self)
        try:
            return super().destroy()
        except BaseException:
            return None


def __getattr__(name):
    """Forward the rest of CustomTkinter's public API unchanged."""
    return getattr(_ctk, name)
