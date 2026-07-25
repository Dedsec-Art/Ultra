"""Small, defensive runtime localization layer for Ultra's user interface.

German source copy remains the canonical fallback.  This is intentional:
unknown external text (disc titles, file names, tool errors) must never be
guessed or changed.  English is applied only when a reviewed exact or regular
expression translation exists.

All public helpers follow Ultra's "never raises" contract.
"""

from __future__ import annotations

import re
import threading
import weakref
from collections.abc import Iterable
from functools import lru_cache

from .preferences import normalize_language as _normalize_language


LANGUAGE_DE = "de"
LANGUAGE_EN = "en"
DEFAULT_LANGUAGE = LANGUAGE_DE
SUPPORTED_LANGUAGES = (LANGUAGE_DE, LANGUAGE_EN)

_LOCK = threading.RLock()
_CURRENT_LANGUAGE = DEFAULT_LANGUAGE
_REFRESHERS: weakref.WeakSet = weakref.WeakSet()


class RawText:
    """Presentation value whose contents must never be translated."""

    __slots__ = ("value",)

    def __init__(self, value=""):
        self.value = _as_text(value)

    def __str__(self):
        return self.value

    def __bool__(self):
        return bool(self.value)


class LocalizedText:
    """Text assembled from independently localizable and raw fragments."""

    __slots__ = ("fragments",)

    def __init__(self, fragments=()):
        try:
            self.fragments = tuple(fragments)
        except BaseException:
            self.fragments = ()

    def __str__(self):
        try:
            return "".join(_as_text(value) for value in self.fragments)
        except BaseException:
            return ""

    def __bool__(self):
        return bool(self.fragments)


# Values below are also canonical program values in a few controls.  The
# localized choice widgets translate only their presentation and continue to
# expose the unchanged canonical value to application logic.
_BASE_ENGLISH = {
    "Deutsch": "German",
    "Englisch": "English",
    "Sprache": "Language",
    "System": "System",
    "Hell": "Light",
    "Dunkel": "Dark",
    "Film": "Movie",
    "Serie": "Series",
    "Anime": "Anime",
    "Wartend": "Pending",
    "Läuft": "Running",
    "Fertig": "Complete",
    "Fehler": "Error",
    "Abgebrochen": "Canceled",
    "Unbekannt": "Unknown",
    "Ja": "Yes",
    "Nein": "No",
    "Abbrechen": "Cancel",
    "Schließen": "Close",
    "Speichern": "Save",
    "Zurück": "Back",
    "Weiter": "Continue",
    "Wählen …": "Choose…",
    "Benutzerdefiniert": "Custom",
}


def _load_catalogs() -> tuple[dict[str, str], tuple[tuple[str, str], ...]]:
    """Combine independently maintained catalogs; returns safe defaults."""
    exact = dict(_BASE_ENGLISH)
    regex: list[tuple[str, str]] = []
    try:
        from . import i18n_catalog_aux as catalog
        exact.update(dict(getattr(catalog, "EXACT_TRANSLATIONS", {}) or {}))
        regex.extend(tuple(
            getattr(catalog, "REGEX_TRANSLATIONS", ()) or ()))
    except BaseException:
        pass
    for module_name in (
            "i18n_catalog_main_a",
            "i18n_catalog_main_b",
            "i18n_catalog_main_c"):
        try:
            module = __import__(
                f"{__package__}.{module_name}", fromlist=[module_name])
            exact.update(dict(
                getattr(module, "EXACT_TRANSLATIONS", {}) or {}))
            regex.extend(tuple(
                getattr(module, "REGEX_TRANSLATIONS", ()) or ()))
        except BaseException:
            continue
    clean_exact = {}
    for source, translated in exact.items():
        try:
            source_text = str(source)
            translated_text = str(translated)
            if source_text and translated_text:
                clean_exact[source_text] = translated_text
        except BaseException:
            continue
    clean_regex = []
    for item in regex:
        try:
            pattern, replacement = item
            re.compile(str(pattern))
            clean_regex.append((str(pattern), str(replacement)))
        except BaseException:
            continue
    return clean_exact, tuple(clean_regex)


ENGLISH_TRANSLATIONS, REGEX_TRANSLATIONS = _load_catalogs()

_REGEX_SOURCE = None
_REGEX_BY_INITIAL = {}
_REGEX_FALLBACK = ()
_REGEX_GENERATION = 0


def _literal_regex_prefix(pattern) -> str:
    """Return the safe leading literal after ``^``, or an empty string."""
    try:
        text = str(pattern)
        if not text.startswith("^"):
            return ""
        out = []
        index = 1
        regex_escapes = frozenset(
            "aAbBdDsSwWZzG0123456789nrtfvxNuUpP")
        metacharacters = frozenset(".^([{|?*+$")
        while index < len(text):
            char = text[index]
            if char == "\\":
                if index + 1 >= len(text):
                    break
                escaped = text[index + 1]
                if escaped in regex_escapes:
                    break
                out.append(escaped)
                index += 2
                continue
            if char in metacharacters or char in ")]}":
                break
            out.append(char)
            index += 1
        return "".join(out)
    except BaseException:
        return ""


def _build_regex_index(rules):
    """Compile rules into small buckets, preferring the most specific rule.

    Broad fallback rules such as ``^Fertig: ...`` must not shadow a reviewed
    full-message rule added by another catalog module.
    """
    fallback = []
    buckets = {}
    try:
        values = tuple(rules)
    except BaseException:
        values = ()
    for order, item in enumerate(values):
        try:
            pattern, replacement = item
            compiled = re.compile(str(pattern))
            prefix = _literal_regex_prefix(pattern)
            entry = (order, prefix, compiled, str(replacement))
            if prefix:
                buckets.setdefault(prefix[0], []).append(entry)
            else:
                fallback.append(entry)
        except BaseException:
            continue
    fallback = tuple(fallback)
    indexed = {}

    def _priority(entry):
        order, prefix, compiled, _replacement = entry
        if not prefix:
            return (1, 0, 0, order)
        return (0, -len(prefix), -len(compiled.pattern), order)

    for initial, entries in buckets.items():
        indexed[initial] = tuple(sorted(
            (*fallback, *entries), key=_priority))
    return indexed, fallback


def _ensure_regex_index() -> int:
    """Return the generation of the index for the current catalog object."""
    global _REGEX_SOURCE, _REGEX_BY_INITIAL
    global _REGEX_FALLBACK, _REGEX_GENERATION
    try:
        current = REGEX_TRANSLATIONS
        if current is _REGEX_SOURCE:
            return _REGEX_GENERATION
        with _LOCK:
            if current is not _REGEX_SOURCE:
                indexed, fallback = _build_regex_index(current)
                _REGEX_BY_INITIAL = indexed
                _REGEX_FALLBACK = fallback
                _REGEX_SOURCE = current
                _REGEX_GENERATION += 1
                _translate_regex_cached.cache_clear()
            return _REGEX_GENERATION
    except BaseException:
        return _REGEX_GENERATION


@lru_cache(maxsize=8192)
def _translate_regex_cached(source: str, generation: int) -> str:
    """Translate one dynamic string through its small, ordered rule bucket."""
    del generation  # cache key only; the global index carries this generation
    try:
        rules = (
            _REGEX_BY_INITIAL.get(source[0], _REGEX_FALLBACK)
            if source else _REGEX_FALLBACK)
        for _order, prefix, pattern, replacement in rules:
            try:
                if prefix and not source.startswith(prefix):
                    continue
                if pattern.fullmatch(source):
                    return pattern.sub(
                        replacement, source, count=1)
            except BaseException:
                continue
    except BaseException:
        pass
    return source


def _reset_regex_index() -> None:
    global _REGEX_SOURCE
    try:
        with _LOCK:
            _REGEX_SOURCE = None
            _translate_regex_cached.cache_clear()
    except BaseException:
        pass


def reload_catalogs() -> bool:
    """Reload catalogs after development-time updates; never raises."""
    global ENGLISH_TRANSLATIONS, REGEX_TRANSLATIONS
    try:
        exact, regex = _load_catalogs()
        with _LOCK:
            ENGLISH_TRANSLATIONS = exact
            REGEX_TRANSLATIONS = regex
        _reset_regex_index()
        refresh_all()
        return True
    except BaseException:
        return False


def normalize_language(value) -> str:
    """Return ``de`` or ``en``; unknown and hostile values safely become de."""
    try:
        return _normalize_language(value)
    except BaseException:
        return DEFAULT_LANGUAGE


def get_language() -> str:
    """Return the active language code; never raises."""
    try:
        with _LOCK:
            return _CURRENT_LANGUAGE
    except BaseException:
        return DEFAULT_LANGUAGE


def register_refresher(value) -> bool:
    """Register an object exposing ``_refresh_language``; never raises."""
    try:
        with _LOCK:
            _REFRESHERS.add(value)
        return True
    except BaseException:
        return False


def unregister_refresher(value) -> None:
    """Best-effort registry cleanup; weak references remain the main guard."""
    try:
        with _LOCK:
            _REFRESHERS.discard(value)
    except BaseException:
        pass


def refresh_all() -> int:
    """Refresh all currently live localized widgets independently."""
    refreshed = 0
    try:
        with _LOCK:
            values = tuple(_REFRESHERS)
    except BaseException:
        values = ()
    for value in values:
        try:
            callback = getattr(value, "_refresh_language", None)
            if callable(callback):
                callback()
                refreshed += 1
        except BaseException:
            continue
    return refreshed


def set_language(value, *, refresh: bool = True) -> str:
    """Activate a supported language and optionally refresh visible widgets."""
    global _CURRENT_LANGUAGE
    language = normalize_language(value)
    changed = False
    try:
        with _LOCK:
            changed = language != _CURRENT_LANGUAGE
            _CURRENT_LANGUAGE = language
    except BaseException:
        language = DEFAULT_LANGUAGE
        try:
            _CURRENT_LANGUAGE = language
        except BaseException:
            pass
    if changed and refresh:
        refresh_all()
    return language


def _as_text(value) -> str:
    try:
        return value if isinstance(value, str) else str(value)
    except BaseException:
        return ""


def translate_text(value, language=None) -> str:
    """Translate one already-rendered UI string conservatively."""
    if isinstance(value, RawText):
        return value.value
    if isinstance(value, LocalizedText):
        rendered = render_text(value, language=language)
        return rendered if isinstance(rendered, str) else _as_text(rendered)
    source = _as_text(value)
    try:
        target = (get_language() if language is None
                  else normalize_language(language))
        if target != LANGUAGE_EN or not source:
            return source
        translated = ENGLISH_TRANSLATIONS.get(source)
        if translated:
            return translated
        generation = _ensure_regex_index()
        return _translate_regex_cached(source, generation)
    except BaseException:
        return source


def raw_text(value="") -> RawText:
    """Mark external/user/tool text as immutable presentation data."""
    try:
        return RawText(value)
    except BaseException:
        return RawText("")


def reviewed_text_or_raw(value):
    """Keep reviewed program copy localizable; protect unknown runtime text.

    A few legacy APIs return both Ultra-authored messages and opaque errors
    from external tools.  Testing against the reviewed English catalog gives
    those call sites a conservative provenance boundary without guessing.
    """
    if isinstance(value, (RawText, LocalizedText)):
        return value
    source = _as_text(value)
    try:
        if translate_text(source, language=LANGUAGE_EN) != source:
            return source
    except BaseException:
        pass
    return raw_text(source)


def localized_text(*fragments) -> LocalizedText:
    """Compose reviewed UI fragments with ``raw_text`` values safely."""
    try:
        return LocalizedText(fragments)
    except BaseException:
        return LocalizedText(())


def render_text(value, language=None):
    """Render provenance-marked text; pass non-text objects through unchanged."""
    try:
        if isinstance(value, RawText):
            return value.value
        if isinstance(value, LocalizedText):
            rendered = []
            for fragment in value.fragments:
                if isinstance(fragment, RawText):
                    rendered.append(fragment.value)
                elif isinstance(fragment, LocalizedText):
                    rendered.append(_as_text(render_text(
                        fragment, language=language)))
                elif isinstance(fragment, str):
                    rendered.append(translate_text(
                        fragment, language=language))
                else:
                    rendered.append(_as_text(fragment))
            return "".join(rendered)
        if isinstance(value, str):
            return translate_text(value, language=language)
    except BaseException:
        if isinstance(value, (str, RawText, LocalizedText)):
            return _as_text(value)
    return value


def tr(source, language=None, **values) -> str:
    """Translate a canonical source string and format named parameters once."""
    original = _as_text(source)
    try:
        translated = translate_text(original, language=language)
        if not values:
            return translated
        return translated.format_map(values)
    except BaseException:
        try:
            return original.format_map(values)
        except BaseException:
            return original


def translate_values(values, language=None):
    """Translate display values; tuple inputs remain tuples."""
    try:
        if values is None:
            return None
        translated = [
            translate_text(value, language=language)
            if isinstance(value, str) else value
            for value in values]
        if isinstance(values, tuple):
            return tuple(translated)
        return translated
    except BaseException:
        return values


def translate_block(value, language=None) -> str:
    """Translate a multiline report one rendered line at a time."""
    source = _as_text(value)
    try:
        return "".join(
            translate_text(part.rstrip("\r\n"), language=language)
            + part[len(part.rstrip("\r\n")):]
            for part in source.splitlines(keepends=True))
    except BaseException:
        return source


def canonical_from_display(display, canonical_values: Iterable) -> str:
    """Map a localized choice back to its unchanged canonical value."""
    shown = _as_text(display)
    try:
        values = tuple(_as_text(value) for value in canonical_values)
        if shown in values:
            return shown
        for canonical in values:
            if translate_text(canonical) == shown:
                return canonical
    except BaseException:
        pass
    return shown


def _localized_dialog_call(original):
    def _call(*args, **kwargs):
        try:
            positional = list(args)
            for index in range(min(2, len(positional))):
                positional[index] = render_text(positional[index])
            localized = dict(kwargs)
            for key in ("title", "message", "prompt", "detail"):
                if key in localized:
                    localized[key] = render_text(localized[key])
            filetypes = localized.get("filetypes")
            if isinstance(filetypes, (list, tuple)):
                translated_types = []
                for item in filetypes:
                    try:
                        label, pattern = item[0], item[1]
                        translated_types.append(
                            (translate_text(label), pattern, *item[2:]))
                    except BaseException:
                        translated_types.append(item)
                localized["filetypes"] = (
                    tuple(translated_types)
                    if isinstance(filetypes, tuple) else translated_types)
        except BaseException:
            positional = args
            localized = kwargs
        try:
            # A dialog must never be invoked twice: an OS/Tk failure can occur
            # after the native window has already been created.
            return original(*positional, **localized)
        except BaseException:
            return None
    _call._ultra_i18n_wrapper = True
    _call._ultra_i18n_original = original
    return _call


def install_dialog_localization() -> bool:
    """Localize future tkinter dialogs, including locally imported aliases."""
    try:
        from tkinter import filedialog, messagebox, simpledialog
        modules = (
            (messagebox, (
                "showinfo", "showwarning", "showerror", "askquestion",
                "askokcancel", "askretrycancel", "askyesno",
                "askyesnocancel")),
            (simpledialog, ("askstring", "askinteger", "askfloat")),
            (filedialog, (
                "askopenfilename", "askopenfilenames", "asksaveasfilename",
                "askopenfile", "askopenfiles", "asksaveasfile",
                "askdirectory")),
        )
        for module, names in modules:
            for name in names:
                original = getattr(module, name, None)
                if (not callable(original)
                        or getattr(original, "_ultra_i18n_wrapper", False)):
                    continue
                setattr(module, name, _localized_dialog_call(original))
        return True
    except BaseException:
        return False


install_dialog_localization()
