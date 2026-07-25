# core/isomount.py
"""
Automatisches Bereitstellen (Mounten) von ISO-Dateien in Windows.

Hintergrund: Wird eine ISO direkt per
``makemkvcon iso:…`` gescannt, gibt es KEINEN Laufwerksbuchstaben – saemtliche
Reihenfolge-Stimmen (Play-All, Kapitelmarken, Menü, Segment, Clip, bdpl)
lesen aber das BDMV-Dateisystem und liefen deshalb ins Leere (bzw. auf das
falsche, leere physische Laufwerk). Loesung: die ISO beim Scan automatisch
in Windows bereitstellen (Mount-DiskImage), den Buchstaben uebernehmen –
und beim Beenden/Auswerfen wieder aushaengen, falls WIR gemountet haben.

Alle Funktionen werfen nie; ohne PowerShell/Windows liefern sie ("", False).
"""

import subprocess
from pathlib import Path

_CREATE_NO_WINDOW = 0x08000000


def _ps(command: str, timeout: int = 45) -> tuple[int, str]:
    """PowerShell-Kommando ausfuehren: (returncode, stdout). Wirft nie."""
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True, text=True, timeout=timeout,
            creationflags=_CREATE_NO_WINDOW)
        return r.returncode, (r.stdout or "").strip()
    except Exception:
        return 1, ""


def _q(path: str) -> str:
    """Pfad fuer einen einfach-quotierten PowerShell-String escapen."""
    return str(path).replace("'", "''")


def get_mounted_letter(iso_path) -> str:
    """Laufwerksbuchstabe, falls die ISO bereits bereitgestellt ist, sonst ""."""
    p = _q(str(iso_path))
    rc, out = _ps(
        f"$i = Get-DiskImage -ImagePath '{p}' -ErrorAction SilentlyContinue; "
        f"if ($i -and $i.Attached) {{ ($i | Get-Volume).DriveLetter }}")
    if rc == 0 and out:
        letter = out.strip().rstrip(":").strip()
        if len(letter) == 1 and letter.isalpha():
            return letter.upper()
    return ""


def _mount_with_ownership(iso_path) -> tuple[str, bool]:
    """Return ``(letter, attached_by_this_call)`` without losing ownership.

    Windows can report a successful ``Mount-DiskImage`` before ``Get-Volume``
    exposes a drive letter.  The explicit marker preserves ownership in that
    interval so callers can always clean up an image they attached.
    """
    p = _q(str(iso_path))
    rc, out = _ps(
        f"$b = Get-DiskImage -ImagePath '{p}' "
        f"-ErrorAction SilentlyContinue; "
        f"if ($b -and $b.Attached) {{ "
        f"$v = $b | Get-Volume -ErrorAction SilentlyContinue | "
        f"Select-Object -First 1; $l = ''; "
        f"if ($v) {{ $l = [string]$v.DriveLetter }}; "
        f"Write-Output ('EXISTING|' + $l) "
        f"}} else {{ "
        f"$r = Mount-DiskImage -ImagePath '{p}' -PassThru "
        f"-ErrorAction SilentlyContinue; "
        f"if ($r -and $r.Attached) {{ "
        f"$v = $r | Get-Volume -ErrorAction SilentlyContinue | "
        f"Select-Object -First 1; $l = ''; "
        f"if ($v) {{ $l = [string]$v.DriveLetter }}; "
        f"Write-Output ('MOUNTED|' + $l) "
        f"}} else {{ Write-Output 'FAILED|' }} }}")
    try:
        if rc != 0:
            return "", False
        marker = next(
            (line.strip() for line in reversed(out.splitlines())
             if line.strip().startswith(
                 ("MOUNTED|", "EXISTING|", "FAILED|"))),
            "")
        state, _separator, raw_letter = marker.partition("|")
        letter = raw_letter.strip().rstrip(":").strip().upper()
        if len(letter) != 1 or not letter.isalpha():
            letter = ""
        if state == "MOUNTED":
            return letter, True
        if state == "EXISTING":
            return letter, False
        return "", False
    except Exception:
        return "", False


def mount(iso_path) -> str:
    """ISO bereitstellen. Liefert den Laufwerksbuchstaben oder ""."""
    try:
        letter, _mounted_now = _mount_with_ownership(iso_path)
        return letter
    except Exception:
        return ""


def dismount(iso_path) -> bool:
    """ISO wieder aushaengen. True bei Erfolg. Wirft nie."""
    p = _q(str(iso_path))
    rc, _ = _ps(f"Dismount-DiskImage -ImagePath '{p}' "
                f"-ErrorAction SilentlyContinue | Out-Null")
    return rc == 0


def dismount_letter(letter) -> bool:
    """Haengt das ISO-Abbild hinter einem VIRTUELLEN Laufwerksbuchstaben aus
    (das Explorer-„Auswerfen" fuer gemountete ISOs). Der normale Auswurf-
    Befehl (IOCTL_STORAGE_EJECT_MEDIA) greift bei virtuellen Laufwerken oft
    nicht – hier laeuft es ueber Get-Volume -> Get-DiskImage ->
    Dismount-DiskImage. True nur, wenn der Buchstabe danach wirklich WEG ist.
    Wirft nie."""
    l = str(letter or "").rstrip(":").strip().upper()
    if len(l) != 1 or not l.isalpha():
        return False
    _ps(f"$v = Get-Volume -DriveLetter '{l}' -ErrorAction SilentlyContinue; "
        f"if ($v) {{ $i = Get-DiskImage -Volume $v -ErrorAction SilentlyContinue; "
        f"if ($i) {{ Dismount-DiskImage -ImagePath $i.ImagePath "
        f"-ErrorAction SilentlyContinue | Out-Null }} }}")
    rc, out = _ps(f"if (Get-Volume -DriveLetter '{l}' "
                  f"-ErrorAction SilentlyContinue) {{ 'NOCH-DA' }}")
    return rc == 0 and "NOCH-DA" not in out


def ensure_mounted(iso_path) -> tuple[str, bool]:
    """Stellt sicher, dass die ISO bereitgestellt ist.
    Liefert (laufwerksbuchstabe, haben_WIR_gerade_gemountet).
    ("", False) wenn nicht moeglich (kein Windows, Datei fehlt, …)."""
    try:
        if not iso_path or not Path(str(iso_path)).is_file():
            return "", False
        return _mount_with_ownership(iso_path)
    except Exception:
        return "", False
