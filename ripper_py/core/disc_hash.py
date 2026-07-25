# core/disc_hash.py
"""
TheDiscDb-ContentHash – exakt nachgebaut aus dem offenen Original
(TheDiscDb.Core/DiscHash/HashingExtensions.cs + ImportBuddy/DiskContentHash.cs).

Algorithmus (verifiziert, Bit-genau gegen bekannte Hashes):
  1. Alle ``*.m2ts`` in ``<disc>/BDMV/STREAM`` nehmen, nach Dateiname sortieren.
  2. Je Datei die Größe als Int64 little-endian (8 Byte) an einen MD5 anhängen.
  3. Ergebnis als GROSSGESCHRIEBENER Hex-String ohne Trenner.

Nur die Dateigrößen zählen (nicht Name/Zeit). GlobalDiscId wird NICHT hier
erzeugt – die vergibt der TheDiscDb-Server serverseitig.

Reine Logik (aus Größen) ist ohne Disc testbar; die Disc-Variante liest das
Laufwerk. Beide werfen nie ungewollt.
"""
import hashlib
import struct
import re
from pathlib import Path


def content_hash_from_sizes(sizes):
    """MD5 über die Int64-LE-Größen -> GROSSGESCHRIEBENER Hex-String. Pure."""
    md5 = hashlib.md5()
    for sz in sizes:
        try:
            md5.update(struct.pack("<q", int(sz)))
        except Exception:
            continue
    return md5.hexdigest().upper()


def _stream_dir(path):
    """Akzeptiert Laufwerk/Ordner, BDMV oder BDMV\\STREAM -> STREAM-Ordner|None."""
    try:
        p = Path(path)
    except Exception:
        return None
    for cand in (p / "BDMV" / "STREAM", p / "STREAM", p):
        try:
            if cand.is_dir() and any(cand.glob("*.m2ts")):
                return cand
        except Exception:
            continue
    return None


def content_hash_from_disc(path):
    """ContentHash der eingelegten/gemounteten Disc (liest die .m2ts-Größen in
    BDMV\\STREAM). -> Hex-String oder None. Wirft nie."""
    d = _stream_dir(path)
    if d is None:
        return None
    try:
        files = sorted(d.glob("*.m2ts"), key=lambda f: f.name)
        return content_hash_from_sizes(f.stat().st_size for f in files)
    except Exception:
        return None


def content_hash_from_log(log_text):
    """ContentHash aus den ``HSH:index,name,zeit,size``-Zeilen eines
    Import-Buddy-Disc-Logs (zum Testen/Nachrechnen ohne Disc). Pure."""
    rows = []
    for line in str(log_text or "").splitlines():
        m = re.match(r"^HSH:(\d+),([^,]+),[^,]*,(\d+)\s*$", line)
        if m:
            rows.append((m.group(2), int(m.group(3))))
    rows.sort(key=lambda r: r[0])            # nach Name, wie im Original
    return content_hash_from_sizes(sz for _n, sz in rows)
