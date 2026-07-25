# core/makemkv_java.py  –  MakeMKV "Custom Java" (app_Java) automatisch setzen
# Manche Blu-rays mit BD+/AACS-Schutz brauchen ein externes Java (am besten ein
# Oracle JRE 8). Dieses Modul findet ein passendes java.exe und schreibt es in
# MakeMKVs settings.conf (Schluessel app_Java). Komplett isoliert - wirft nie in
# die App. Funktioniert identisch in der portablen .exe (settings.conf liegt
# immer in %APPDATA%/MakeMKV, egal ob portabel oder installiert).
import os
import re
import subprocess
from pathlib import Path

_NO_WINDOW = 0x08000000


def makemkv_settings_path():
    """Pfad zu MakeMKVs settings.conf (Windows: %APPDATA%/MakeMKV). Wirft nie."""
    try:
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "MakeMKV" / "settings.conf"
    except Exception:
        pass
    try:
        return Path.home() / "AppData" / "Roaming" / "MakeMKV" / "settings.conf"
    except Exception:
        return None


def find_java_for_makemkv():
    """Findet ein passendes java.exe fuer MakeMKV. Bevorzugt Oracle JRE 8.
    Gibt Pfad (str) oder '' zurueck. Wirft nie."""
    candidates = []
    try:
        roots = []
        for env in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
            v = os.environ.get(env)
            if v:
                roots.append(Path(v) / "Java")
        roots += [Path(r"C:\Program Files\Java"),
                  Path(r"C:\Program Files (x86)\Java")]
        seen = set()
        for root in roots:
            try:
                key = str(root).lower()
                if key in seen or not root.exists():
                    continue
                seen.add(key)
                for sub in root.iterdir():
                    binp = sub / "bin"
                    jw = binp / "javaw.exe"   # windowless – MakeMKV bevorzugt das
                    je = binp / "java.exe"
                    if jw.exists():
                        candidates.append(jw)
                    elif je.exists():
                        candidates.append(je)
            except Exception:
                continue
    except Exception:
        pass

    if not candidates:
        try:
            from shutil import which
            w = which("java")
            if w:
                return w
        except Exception:
            pass
        return ""

    def score(p):
        name = p.parent.parent.name.lower()   # z.B. jre1.8.0_491
        s = 0.0
        if "jre" in name:
            s += 100          # JRE vor JDK (kleiner, MakeMKV reicht das)
        if "1.8" in name or "jre8" in name or "jdk8" in name:
            s += 50           # Java 8 bevorzugt (MakeMKV-Empfehlung fuer BD+)
        m = re.search(r"_(\d+)", name)        # neuere Patch-Version leicht bevorzugen
        if m:
            try:
                s += min(int(m.group(1)), 99999) / 100000.0
            except Exception:
                pass
        return s

    try:
        candidates.sort(key=score, reverse=True)
    except Exception:
        pass
    return str(candidates[0])


def makemkv_running():
    """True, wenn ein MakeMKV-Prozess laeuft (Windows tasklist). Wirft nie."""
    try:
        out = subprocess.run(["tasklist"], creationflags=_NO_WINDOW,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             timeout=15)
        txt = (out.stdout or b"").decode("utf-8", "replace").lower()
        return "makemkv" in txt
    except Exception:
        return False


def get_current_java(settings_path=None):
    """Liest den aktuellen app_Java-Wert aus settings.conf ('' wenn keiner). Wirft nie."""
    try:
        sp = Path(settings_path) if settings_path else makemkv_settings_path()
        if not sp or not sp.exists():
            return ""
        for line in sp.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line.startswith("app_Java"):
                _, _, v = line.partition("=")
                return v.strip().strip('"')
    except Exception:
        pass
    return ""


def set_makemkv_java(java_path=None, only_if_missing=True, skip_if_running=True):
    """Owner-geschuetzter Einstieg fuer den dauerhaften app_Java-Edit."""
    try:
        try:
            from . import settings as settings_mod
        except ImportError:
            import settings as settings_mod
        # Derselbe Mutex wie backup/write/restore schliesst die Race-Luecke zur
        # zweiten RipEngine im Prozess. Der Owner-Check blockiert ausserdem eine
        # fremde lebende Transaktion fail-closed.
        with settings_mod._TRANSACTION_MUTEX:
            if not settings_mod._write_access_allowed():
                return (False, "MakeMKV-Konfig wird gerade von einem Rip verwendet")
            return _set_makemkv_java_locked(
                java_path=java_path, only_if_missing=only_if_missing,
                skip_if_running=skip_if_running)
    except Exception as e:
        return (False, "Fehler: " + str(e))


def _set_makemkv_java_locked(java_path=None, only_if_missing=True,
                             skip_if_running=True):
    """Schreibt app_Java in MakeMKVs settings.conf.
    Rueckgabe: (ok: bool, msg: str). Wirft nie.
      java_path       explizit; sonst automatisch gesucht
      only_if_missing vorhandenen Wert nicht ueberschreiben
      skip_if_running nichts tun solange MakeMKV laeuft (es wuerde es sonst
                      beim Schliessen wieder ueberschreiben)
    """
    try:
        sp = makemkv_settings_path()
        if not sp:
            return (False, "MakeMKV-Konfig nicht gefunden")

        current = get_current_java(sp)
        if current and only_if_missing:
            return (True, "app_Java bereits gesetzt: " + current)

        if skip_if_running and makemkv_running():
            return (False, "MakeMKV laeuft gerade - bitte zuerst ganz schliessen, "
                           "sonst ueberschreibt MakeMKV die Einstellung wieder.")

        jp = java_path or find_java_for_makemkv()
        if not jp:
            return (False, "Kein Java gefunden (bitte Oracle JRE 8 installieren)")
        if not Path(jp).exists():
            return (False, "Java-Pfad existiert nicht: " + jp)

        lines = []
        if sp.exists():
            original_bytes = sp.read_bytes()
            lines = original_bytes.decode("utf-8", "replace").splitlines()
        else:
            try:
                sp.parent.mkdir(parents=True, exist_ok=True)
            except Exception:
                return (False, "MakeMKV-Konfigordner konnte nicht erstellt werden")

        # WICHTIG: MakeMKVs settings.conf nutzt C-Style-Strings, in denen der
        # Backslash ein Escape-Zeichen ist (\b, \j ... zerstoeren den Pfad).
        # Deshalb mit FORWARD-SLASHES schreiben - das akzeptiert MakeMKV auch
        # unter Windows problemlos.
        jp_conf = jp.replace("\\", "/")
        new_line = 'app_Java = "' + jp_conf + '"'
        out, found = [], False
        for line in lines:
            if line.strip().startswith("app_Java"):
                if not found:
                    out.append(new_line)
                    found = True
            else:
                out.append(line)
        if not found:
            out.append(new_line)

        try:
            try:
                from . import settings as settings_mod
            except ImportError:
                import settings as settings_mod
            # `.bak` ist exklusiv für die kurzlebige Rip-Transaktion reserviert.
            # Der dauerhafte Java-Edit nutzt einen eigenen, nicht kollidierenden
            # Sicherungspfad und schreibt anschließend atomar.
            if sp.exists():
                java_backup = sp.with_name("settings.conf.before-java.bak")
                if (not java_backup.exists()
                        and not settings_mod._atomic_write_bytes(
                            java_backup, original_bytes)):
                    return (False, "Java-Änderung konnte nicht gesichert werden")
            content = ("\n".join(out).rstrip("\n") + "\n").encode("utf-8")
            # Direkt vor dem Commit erneut pruefen. Der gemeinsame RLock
            # verhindert innerhalb der App einen Main-/Batch-Start dazwischen.
            if not settings_mod._write_access_allowed():
                return (False, "MakeMKV-Konfig wird gerade von einem Rip verwendet")
            if not settings_mod._atomic_write_bytes(sp, content):
                return (False, "settings.conf konnte nicht atomar geschrieben werden")
        except Exception as e:
            return (False, "Atomarer Settings-Write fehlgeschlagen: " + str(e))
        return (True, "app_Java gesetzt auf:\n" + jp)
    except Exception as e:
        return (False, "Fehler: " + str(e))
