# core/bluray_order.py
# EXPERIMENTELL & KOMPLETT ISOLIERT.
# Liest die Titelliste der Disc über libVLC (libbluray) – in der Reihenfolge,
# die VLC / das Disc-Menü verwenden – ABER: jede Operation ist in try/except
# gekapselt; bei JEDEM Problem wird None zurückgegeben und die restliche Anwendung
# bleibt völlig unberührt. Diese Datei wird nur vom separaten Menüpunkt benutzt.
import ctypes
import os
import time
from pathlib import Path


def _find_libvlc(vlc_path: str):
    """Sucht libvlc.dll + Plugin-Ordner. Gibt (dll_pfad, vlc_dir) oder (None, None)."""
    cand_dirs = []
    if vlc_path:
        cand_dirs.append(str(Path(vlc_path).parent))
    cand_dirs += [r"C:\Program Files\VideoLAN\VLC",
                  r"C:\Program Files (x86)\VideoLAN\VLC"]
    for d in cand_dirs:
        try:
            if d and (Path(d) / "libvlc.dll").exists():
                return str(Path(d) / "libvlc.dll"), d
        except Exception:
            continue
    return None, None


class _TitleDesc(ctypes.Structure):
    # libvlc_title_description_t (libVLC 3.x)
    _fields_ = [("i_duration", ctypes.c_int64),
                ("psz_name",   ctypes.c_char_p),
                ("i_flags",    ctypes.c_uint)]


def read_disc_titles(vlc_path: str, mrl: str, timeout: float = 25.0):
    """Liest [{index, duration_secs, name}] über libVLC/libbluray oder None.
    Wirft NIE (alles gekapselt). mrl z.B. 'bluray:///F:\\' oder 'dvd:///F:\\'."""
    lib = None
    inst = None
    mp = None
    try:
        dll, vlc_dir = _find_libvlc(vlc_path)
        if not dll:
            return None
        try:
            os.environ.setdefault("VLC_PLUGIN_PATH", str(Path(vlc_dir) / "plugins"))
            ctypes.CDLL(str(Path(vlc_dir) / "libvlccore.dll"))
        except Exception:
            pass
        lib = ctypes.CDLL(dll)

        lib.libvlc_new.restype = ctypes.c_void_p
        lib.libvlc_new.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_char_p)]
        lib.libvlc_media_new_location.restype = ctypes.c_void_p
        lib.libvlc_media_new_location.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        lib.libvlc_media_player_new_from_media.restype = ctypes.c_void_p
        lib.libvlc_media_player_new_from_media.argtypes = [ctypes.c_void_p]
        lib.libvlc_media_player_play.argtypes = [ctypes.c_void_p]
        lib.libvlc_media_player_play.restype = ctypes.c_int
        lib.libvlc_media_player_stop.argtypes = [ctypes.c_void_p]
        lib.libvlc_media_player_release.argtypes = [ctypes.c_void_p]
        lib.libvlc_release.argtypes = [ctypes.c_void_p]
        lib.libvlc_media_release.argtypes = [ctypes.c_void_p]
        lib.libvlc_media_player_get_full_title_descriptions.restype = ctypes.c_int
        lib.libvlc_media_player_get_full_title_descriptions.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.POINTER(ctypes.POINTER(_TitleDesc)))]
        lib.libvlc_title_descriptions_release.argtypes = [
            ctypes.POINTER(ctypes.POINTER(_TitleDesc)), ctypes.c_uint]

        argv = (ctypes.c_char_p * 4)(b"--no-audio", b"--no-video",
                                     b"--no-spu", b"--quiet")
        inst = lib.libvlc_new(4, argv)
        if not inst:
            return None
        media = lib.libvlc_media_new_location(inst, mrl.encode("utf-8"))
        if not media:
            return None
        mp = lib.libvlc_media_player_new_from_media(media)
        lib.libvlc_media_release(media)
        if not mp:
            return None
        lib.libvlc_media_player_play(mp)

        titles_pp = ctypes.POINTER(ctypes.POINTER(_TitleDesc))()
        count = 0
        deadline = time.time() + timeout
        while time.time() < deadline:
            count = lib.libvlc_media_player_get_full_title_descriptions(
                mp, ctypes.byref(titles_pp))
            if count and count > 0:
                break
            time.sleep(0.5)

        result = None
        if count and count > 0:
            result = []
            for i in range(count):
                td = titles_pp[i]
                if not td:
                    continue
                dur_ms = td.contents.i_duration or 0
                nm = td.contents.psz_name
                result.append({
                    "index": i,
                    "duration_secs": int(dur_ms / 1000),
                    "name": nm.decode("utf-8", "replace") if nm else "",
                })
            try:
                lib.libvlc_title_descriptions_release(titles_pp, count)
            except Exception:
                pass
        return result
    except Exception:
        return None
    finally:
        try:
            if mp:
                lib.libvlc_media_player_stop(mp)
                lib.libvlc_media_player_release(mp)
        except Exception:
            pass
        try:
            if inst:
                lib.libvlc_release(inst)
        except Exception:
            pass
