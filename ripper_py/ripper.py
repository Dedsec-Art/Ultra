#!/usr/bin/env python3
"""ripper.py – Einstiegspunkt. Aufruf: python ripper.py (aus ripper_py/ Ordner)"""
import sys
import os
import hashlib
import traceback
from pathlib import Path

# ripper_py-Verzeichnis = Elternordner von ripper.py
THIS_DIR  = Path(__file__).resolve().parent   # .../ripper_py/
PARENT    = THIS_DIR.parent                   # .../Projektordner/

# Elternordner muss in sys.path sein damit 'from ripper_py.xxx import' klappt
if str(PARENT) not in sys.path:
    sys.path.insert(0, str(PARENT))

# APPDATA (Windows) oder Fallback
_appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
APP_DIR  = Path(_appdata) / "Ultra"
APP_DIR.mkdir(parents=True, exist_ok=True)
ERR_FILE = APP_DIR / "ripper_error.log"
_INSTANCE_MUTEX = None
_INSTANCE_MUTEX_NAME = (
    r"Global\Ultra.MakeMKVRipper.SingleInstance.v2")
_ERROR_ALREADY_EXISTS = 183


def _tr(text):
    """Translate startup copy without making localization a startup blocker."""
    try:
        from ripper_py.gui import i18n
        return i18n.translate_text(text)
    except BaseException:
        try:
            return str(text)
        except BaseException:
            return ""


def _raw_text(text):
    """Preserve startup exception/path text even when dialogs are localized."""
    try:
        from ripper_py.gui import i18n
        return i18n.raw_text(text)
    except BaseException:
        try:
            return str(text)
        except BaseException:
            return ""


def _activate_saved_language() -> str:
    """Load only the UI language before splash and early error dialogs."""
    try:
        from ripper_py.core.config import load_config
        from ripper_py.gui import i18n
        return i18n.set_language(
            load_config().get("Language", "de"), refresh=False)
    except BaseException:
        return "de"


def _windows_current_user_sid() -> str | None:
    """Liefert die SID des angemeldeten Benutzers ohne Shell-Aufruf."""
    token = None
    sid_text = None
    try:
        if os.name != "nt":
            return None
        import ctypes
        from ctypes import wintypes

        class _SID_AND_ATTRIBUTES(ctypes.Structure):
            _fields_ = [("Sid", ctypes.c_void_p),
                        ("Attributes", wintypes.DWORD)]

        class _TOKEN_USER(ctypes.Structure):
            _fields_ = [("User", _SID_AND_ATTRIBUTES)]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        open_token = advapi32.OpenProcessToken
        open_token.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                               ctypes.POINTER(wintypes.HANDLE)]
        open_token.restype = wintypes.BOOL
        get_token_info = advapi32.GetTokenInformation
        get_token_info.argtypes = [wintypes.HANDLE, ctypes.c_uint,
                                   ctypes.c_void_p, wintypes.DWORD,
                                   ctypes.POINTER(wintypes.DWORD)]
        get_token_info.restype = wintypes.BOOL
        convert_sid = advapi32.ConvertSidToStringSidW
        convert_sid.argtypes = [ctypes.c_void_p,
                                ctypes.POINTER(ctypes.c_wchar_p)]
        convert_sid.restype = wintypes.BOOL
        close_handle = kernel32.CloseHandle
        close_handle.argtypes = [wintypes.HANDLE]
        close_handle.restype = wintypes.BOOL
        local_free = kernel32.LocalFree
        local_free.argtypes = [ctypes.c_void_p]
        local_free.restype = ctypes.c_void_p

        current_process = kernel32.GetCurrentProcess()
        token_handle = wintypes.HANDLE()
        if not open_token(current_process, 0x0008,  # TOKEN_QUERY
                          ctypes.byref(token_handle)):
            return None
        token = token_handle

        needed = wintypes.DWORD(0)
        get_token_info(token, 1, None, 0, ctypes.byref(needed))  # TokenUser
        if needed.value <= 0 or needed.value > 64 * 1024:
            return None
        buffer = ctypes.create_string_buffer(needed.value)
        if not get_token_info(token, 1, buffer, needed,
                              ctypes.byref(needed)):
            return None
        token_user = ctypes.cast(buffer, ctypes.POINTER(_TOKEN_USER)).contents
        converted = ctypes.c_wchar_p()
        if not convert_sid(token_user.User.Sid, ctypes.byref(converted)):
            return None
        sid_text = ctypes.cast(converted, ctypes.c_void_p).value
        value = converted.value
        return value.strip() if value else None
    except Exception:
        return None
    finally:
        if sid_text:
            try:
                local_free(sid_text)
            except Exception:
                pass
        if token:
            try:
                close_handle(token)
            except Exception:
                pass


def _build_instance_mutex_name(user_identity: str | None = None) -> str:
    """Global ueber Sitzungen, durch SID-Hash aber strikt benutzerspezifisch."""
    try:
        identity = user_identity or _windows_current_user_sid()
        if not identity:
            # Fail-safe fallback for unusual restricted Windows environments.
            identity = "|".join((
                os.environ.get("USERDOMAIN", ""),
                os.environ.get("USERNAME", ""),
                os.environ.get("APPDATA", ""),
                str(Path.home()),
            ))
        digest = hashlib.sha256(
            identity.encode("utf-8", errors="replace")).hexdigest()[:32]
        return f"{_INSTANCE_MUTEX_NAME}.{digest}"
    except Exception:
        # A constant per-user fallback cannot be proven here; the base name is
        # still cross-session and therefore safely blocks rather than racing.
        return _INSTANCE_MUTEX_NAME + ".unknown"


def _acquire_single_instance(kernel32=None) -> bool:
    """Haelt unter Windows einen benannten Mutex bis zum Prozessende.

    Eine zweite App-Instanz duerfte sonst ein noch lebendes Rip-Journal als
    Crash interpretieren. Auf Windows gilt deshalb fail-closed. ``kernel32``
    ist nur fuer deterministische Tests injizierbar. Wirft nie.
    """
    global _INSTANCE_MUTEX
    try:
        if os.name != "nt" and kernel32 is None:
            return True
        if kernel32 is None:
            import ctypes
            kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(
            None, False, _build_instance_mutex_name())
        if not handle:
            return False
        if int(kernel32.GetLastError()) == _ERROR_ALREADY_EXISTS:
            try:
                kernel32.CloseHandle(handle)
            except Exception:
                pass
            return False
        _INSTANCE_MUTEX = handle
        return True
    except Exception:
        return False if os.name == "nt" else True


def _write_error(exc_text: str):
    try:
        import datetime
        with open(ERR_FILE, "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.datetime.now().isoformat()}]\n{exc_text}\n")
    except Exception:
        pass


def _make_splash():
    """SOFORTIGES Lebenszeichen (~0,1 s nach Prozessstart): kleines, rahmen-
    loses Startfenster, das die Bauzeit des Hauptfensters ueberbrueckt.
    Passt sich dem gemerkten Hell-/Dunkel-Modus an. None bei jedem Problem."""
    try:
        import tkinter as tk
        dark = False
        try:
            from ripper_py.core.config import load_config
            dark = str(load_config().get("Theme", "")).lower() in ("dark", "dunkel")
        except Exception:
            pass
        bg, ink, sub = (("#171310", "#F4EDE3", "#A99E8F") if dark
                        else ("#EFE7DB", "#29231D", "#68625C"))
        s = tk.Tk()
        s.overrideredirect(True)
        s.attributes("-topmost", True)
        w, h = 320, 120
        x = (s.winfo_screenwidth() - w) // 2
        y = (s.winfo_screenheight() - h) // 2 - 60
        s.geometry(f"{w}x{h}+{x}+{y}")
        s.configure(bg=bg, highlightthickness=1, highlightbackground=sub)
        tk.Label(s, text="Ultra", font=("Georgia", 24), bg=bg,
                 fg=ink).pack(pady=(20, 0))
        tk.Label(s, text=_tr("Ultra wird gestartet …"),
                 font=("Segoe UI", 10), bg=bg, fg=sub).pack()
        s.update()
        return s
    except Exception:
        return None


def _close_splash(splash):
    try:
        if splash is not None:
            splash.destroy()
    except Exception:
        pass


def main():
    # Isolierter Spezialmodus fuer die virtuelle Disc-Menueabfrage. Er muss
    # VOR Single-Instance-Mutex, Splash und GUI-Imports dispatchen, damit der
    # Helfer neben der laufenden Hauptanwendung existieren kann. Im
    # Eine gebündelte Anwendung startet dafür denselben Prozess erneut.
    if sys.argv[1:2] == ["--virtual-menu-helper"]:
        try:
            from ripper_py.core.virtual_menu_helper import helper_main
            return helper_main(sys.argv[2:])
        except BaseException:
            return 5
    _activate_saved_language()
    if not _acquire_single_instance():
        try:
            import tkinter as tk
            import tkinter.messagebox as mb
            root = tk.Tk(); root.withdraw()
            mb.showinfo("Ultra läuft bereits",
                        "Ultra ist bereits geöffnet. Die zweite Instanz wird "
                        "beendet, damit ein laufender Rip geschützt bleibt.")
            root.destroy()
        except Exception:
            print(_tr("Ultra laeuft bereits; zweite Instanz beendet."))
        return

    # DPI-Awareness (Windows High-DPI)
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    # Splash VOR den schweren Imports zeigen – der Nutzer sieht sofort etwas.
    splash = _make_splash()

    try:
        import customtkinter as ctk
    except ImportError:
        _close_splash(splash)
        try:
            import tkinter.messagebox as mb
            import tkinter as tk
            r = tk.Tk(); r.withdraw()
            mb.showerror("Fehler",
                "CustomTkinter nicht installiert!\n\n"
                "Bitte setup.bat ausführen oder:\n"
                "pip install customtkinter pillow")
        except Exception:
            print(_tr(
                "FEHLER: customtkinter nicht installiert. "
                "'pip install customtkinter'"))
        sys.exit(1)

    try:
        from ripper_py.gui.main_window import RipperApp
    except Exception as e:
        _close_splash(splash)
        _write_error(traceback.format_exc())
        try:
            import tkinter.messagebox as mb
            import tkinter as tk
            r = tk.Tk(); r.withdraw()
            mb.showerror(
                "Import-Fehler",
                _raw_text(str(e) + "\n\n" + str(ERR_FILE)))
        except Exception:
            print(_tr("Import-Fehler:"), e)
        sys.exit(1)

    try:
        # WICHTIG: der Splash ist ein eigenes Tk-Root und darf NICHT das
        # Standard-Root bleiben – sonst binden sich die Variablen der App
        # (StringVar & Co.) an den Splash und sterben mit ihm.
        try:
            if splash is not None:
                import tkinter as _tk
                _tk._default_root = None
        except Exception:
            pass

        app = RipperApp()
        # Splash schliessen, sobald das Hauptfenster erscheint (deiconify
        # laeuft als allererstes im mainloop, kurz danach sind wir dran).
        if splash is not None:
            try:
                app.after(150, lambda: _close_splash(splash))
            except Exception:
                _close_splash(splash)

        # Update-Check im Hintergrund
        try:
            from ripper_py.core.updater import check_update, show_update_dialog
            from ripper_py.core.config  import load_config
            cfg = load_config()
            if cfg.get("CheckUpdates", "1") == "1":
                def _on_update(has_update, latest, url):
                    if has_update:
                        app.after(0, lambda: show_update_dialog(app, latest, url))
                check_update(on_result=_on_update)
        except Exception:
            pass

        # settings.conf Crash-Recovery
        try:
            from ripper_py.core.settings import has_backup, restore_settings
            if has_backup():
                restore_settings()
        except Exception:
            pass

        # MakeMKV Custom-Java (app_Java) einmalig automatisch setzen, falls noch
        # keiner eingetragen ist und MakeMKV gerade NICHT läuft. Läuft im
        # Hintergrund, blockiert den Start nie, wirft nie. Auch in der portablen
        # .exe – settings.conf liegt immer in %APPDATA%/MakeMKV.
        try:
            import threading
            def _auto_java():
                try:
                    from ripper_py.core.makemkv_java import set_makemkv_java
                    ok, info = set_makemkv_java(only_if_missing=True,
                                                skip_if_running=True)
                    try:
                        app.after(0, lambda: app._log(
                            "[MakeMKV] " + info,
                            "DarkGreen" if ok else "gray"))
                    except Exception:
                        pass
                except Exception:
                    pass
            threading.Thread(target=_auto_java, daemon=True).start()
        except Exception:
            pass

        try:
            app.mainloop()
        except Exception as e:
            # Wird das Fenster geschlossen, waehrend customtkinter intern noch
            # Ereignisse verarbeitet (super().update() in
            # _windows_set_titlebar_color), greift CTk danach auf das schon
            # zerstoerte Fenster zu. Das ist ein NORMALES Beenden, kein Fehler.
            if "application has been destroyed" not in str(e):
                raise

    except Exception:
        _close_splash(splash)
        exc = traceback.format_exc()
        _write_error(exc)
        try:
            import tkinter.messagebox as mb
            mb.showerror("Kritischer Fehler",
                f"Ultra konnte nicht gestartet werden:\n\n{exc[-1200:]}")
        except Exception:
            print(exc, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
