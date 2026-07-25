# core/driveinfo.py – Laufwerks-Info aus MakeMKVs Robot-Ausgabe.
#
# Zeigt dem Nutzer, was fuer sein Ripping-Laufwerk wirklich zaehlt: das
# MODELL (bei externen Gehaeusen oft ein umgelabeltes LG/Pioneer), die
# FIRMWARE und den LIBREDRIVE-Status. LibreDrive ist KEIN separater Treiber
# zum Herunterladen – er steckt in MakeMKV; „aktualisieren" heisst: MakeMKV
# aktualisieren. Diese Datei liest nur aus und wertet aus, wirft nie.

import re
import subprocess
from pathlib import Path

_CNW = 0x08000000

# MakeMKV-Startmeldung: "MakeMKV v1.18.4 win(x64-release) started"
_VER_RE = re.compile(r"MakeMKV\s+v([\d.]+)", re.IGNORECASE)
# DRV-Zeile: DRV:idx,state,x,y,"Laufwerksname","Disc","D:"
_DRV_RE = re.compile(r'^DRV:\d+,\d+,\d+,\d+,"([^"]*)"', re.MULTILINE)


def parse_drive_details(raw: str) -> dict:
    """Wertet die makemkvcon-Robot-Ausgabe aus. Liefert ein Dict mit:
      model        : Laufwerks-Modellname (aus DRV) oder ""
      firmware     : Firmware-Revision, falls im Namen enthalten, sonst ""
      libredrive   : LibreDrive-Status-Text, falls MakeMKV ihn gemeldet hat
      makemkv_ver  : erkannte MakeMKV-Version oder ""
      raw_libre    : True, wenn irgendwo „LibreDrive" auftauchte
    Pure, wirft nie."""
    out = {"model": "", "firmware": "", "libredrive": "",
           "makemkv_ver": "", "raw_libre": False}
    try:
        text = raw or ""
        m = _VER_RE.search(text)
        if m:
            out["makemkv_ver"] = m.group(1)
        # Erstes echtes (nicht-leeres) Laufwerk aus den DRV-Zeilen
        for name in _DRV_RE.findall(text):
            name = name.strip()
            if not name:
                continue
            out["model"] = name
            # Firmware ist oft das letzte Token (z. B. "… DRIVE 1.00")
            fw = name.rsplit(" ", 1)[-1]
            if re.fullmatch(r"[0-9][0-9A-Za-z.\-]*", fw) and fw != name:
                out["firmware"] = fw
            break
        # LibreDrive-Erwaehnungen einsammeln (Status-Zeilen)
        for line in text.splitlines():
            if "libredrive" in line.lower():
                out["raw_libre"] = True
                # Aus MSG:code,flags,count,"TEXT",... den Text herausziehen
                mm = re.search(r'"([^"]*[Ll]ibre[Dd]rive[^"]*)"', line)
                if mm and not out["libredrive"]:
                    out["libredrive"] = mm.group(1).strip()
        return out
    except Exception:
        return out


def query_drive_info(makemkv: str, disc_index: int = 0,
                     timeout: int = 30) -> dict:
    """Ruft makemkvcon im Robot-Modus fuer ein Laufwerk auf und gibt
    parse_drive_details() zurueck (plus 'ok'/'error'). BLOCKIERT – nur im
    Hintergrund-Thread aufrufen. Wirft nie."""
    base = {"ok": False, "error": "", "model": "", "firmware": "",
            "libredrive": "", "makemkv_ver": "", "raw_libre": False}
    try:
        if not makemkv or not Path(str(makemkv)).exists():
            base["error"] = "MakeMKV nicht gefunden."
            return base
        # Voller info-Aufruf (KEIN --noscan): nur so meldet MakeMKV die
        # Laufwerks-/LibreDrive-Details. disc:index spricht das Laufwerk an.
        r = subprocess.run(
            [str(makemkv), "-r", "info", f"disc:{int(disc_index)}"],
            capture_output=True, text=True, timeout=timeout,
            encoding="utf-8", errors="replace", creationflags=_CNW)
        det = parse_drive_details((r.stdout or "") + "\n" + (r.stderr or ""))
        det["ok"] = True
        det["error"] = ""
        return det
    except subprocess.TimeoutExpired:
        base["error"] = "Zeitüberschreitung – läuft evtl. schon ein MakeMKV?"
        return base
    except Exception as e:
        base["error"] = str(e)[-160:]
        return base
