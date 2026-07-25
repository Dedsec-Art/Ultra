"""Thin tkinter facade for translated native menus and window titles."""

from __future__ import annotations

import tkinter as _tk

from . import i18n


def _translated(value):
    try:
        return i18n.render_text(value)
    except BaseException:
        return value


class Toplevel(_tk.Toplevel):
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


class Menu(_tk.Menu):
    def __init__(self, *args, **kwargs):
        self._i18n_labels = {}
        super().__init__(*args, **kwargs)
        i18n.register_refresher(self)

    def _add_localized(self, method, *args, **kwargs):
        localized = dict(kwargs)
        source = localized.get("label")
        if isinstance(source, str):
            localized["label"] = _translated(source)
        result = method(*args, **localized)
        try:
            if isinstance(source, str):
                index = self.index("end")
                if index is not None:
                    self._i18n_labels[int(index)] = source
        except BaseException:
            pass
        return result

    def add_command(self, *args, **kwargs):
        return self._add_localized(
            super().add_command, *args, **kwargs)

    def add_checkbutton(self, *args, **kwargs):
        return self._add_localized(
            super().add_checkbutton, *args, **kwargs)

    def add_radiobutton(self, *args, **kwargs):
        return self._add_localized(
            super().add_radiobutton, *args, **kwargs)

    def add_cascade(self, *args, **kwargs):
        return self._add_localized(
            super().add_cascade, *args, **kwargs)

    def entryconfigure(self, index, cnf=None, **kwargs):
        localized = dict(kwargs)
        source = localized.get("label")
        if isinstance(source, str):
            try:
                resolved = self.index(index)
                if resolved is not None:
                    self._i18n_labels[int(resolved)] = source
            except BaseException:
                pass
            localized["label"] = _translated(source)
        try:
            return super().entryconfigure(index, cnf, **localized)
        except TypeError:
            return super().entryconfigure(index, **localized)

    entryconfig = entryconfigure

    def _refresh_language(self):
        for index, source in tuple(self._i18n_labels.items()):
            try:
                super().entryconfigure(index, label=_translated(source))
            except BaseException:
                continue

    def destroy(self):
        i18n.unregister_refresher(self)
        try:
            return super().destroy()
        except BaseException:
            return None


class Text(_tk.Text):
    """Read-only reports are localized line-wise; unknown content is intact."""

    def __init__(self, *args, **kwargs):
        options = dict(kwargs)
        self._i18n_localize = bool(options.pop("localize", True))
        self._i18n_insertions = []
        self._i18n_tracking_valid = True
        self._i18n_replaying = False
        super().__init__(*args, **options)
        i18n.register_refresher(self)

    def insert(self, index, chars, *args):
        try:
            can_record = str(super().cget("state")) != "disabled"
        except BaseException:
            can_record = False
        try:
            if not self._i18n_localize:
                localized = (
                    str(chars)
                    if isinstance(
                        chars, (i18n.RawText, i18n.LocalizedText))
                    else chars)
            elif isinstance(chars, (i18n.RawText, i18n.LocalizedText)):
                localized = i18n.render_text(chars)
            else:
                localized = i18n.translate_block(chars)
        except BaseException:
            localized = chars
        try:
            result = super().insert(index, localized, *args)
        except BaseException:
            return None
        if (can_record and not self._i18n_replaying
                and self._i18n_tracking_valid):
            try:
                self._i18n_insertions.append((index, chars, args))
            except BaseException:
                self._i18n_tracking_valid = False
        return result

    def delete(self, index1, index2=None):
        if not self._i18n_replaying:
            try:
                full_clear = (
                    str(index1) in {"1.0", "0.0"}
                    and str(index2) in {"end", "end-1c"})
                if full_clear:
                    self._i18n_insertions.clear()
                else:
                    self._i18n_tracking_valid = False
            except BaseException:
                self._i18n_tracking_valid = False
        try:
            if index2 is None:
                return super().delete(index1)
            return super().delete(index1, index2)
        except BaseException:
            return None

    def _refresh_language(self):
        """Re-render canonical content only for completed read-only reports."""
        if not self._i18n_tracking_valid:
            return
        try:
            state = str(super().cget("state"))
            if state != "disabled":
                return
            try:
                position = super().yview()[0]
            except BaseException:
                position = 0.0
            super().configure(state="normal")
            self._i18n_replaying = True
            super().delete("1.0", "end")
            for index, chars, tags in self._i18n_insertions:
                if not self._i18n_localize:
                    localized = (
                        str(chars)
                        if isinstance(
                            chars, (i18n.RawText, i18n.LocalizedText))
                        else chars)
                elif isinstance(
                        chars, (i18n.RawText, i18n.LocalizedText)):
                    localized = i18n.render_text(chars)
                else:
                    localized = i18n.translate_block(chars)
                super().insert(index, localized, *tags)
            super().configure(state=state)
            try:
                super().yview_moveto(position)
            except BaseException:
                pass
        except BaseException:
            try:
                super().configure(state="disabled")
            except BaseException:
                pass
        finally:
            self._i18n_replaying = False

    def destroy(self):
        i18n.unregister_refresher(self)
        try:
            return super().destroy()
        except BaseException:
            return None


def __getattr__(name):
    return getattr(_tk, name)
