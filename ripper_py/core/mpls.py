# core/mpls.py  –  MPLS-Binär-Parser für Blu-ray Episodenreihenfolge
import struct
from pathlib import Path


def parse_mpls_file(path: Path) -> dict:
    """
    Liest eine .mpls Datei und gibt {'items': int, 'clips': [str, ...]} zurück.
    Clip-Namen sind 5-stellige Zahlen (z.B. '00009').
    """
    try:
        data = path.read_bytes()
    except Exception as e:
        return {"items": 0, "clips": [], "error": str(e)}

    try:
        # PlayList-Start-Adresse: Big-Endian uint32 bei Offset 8
        if len(data) < 12:
            return {"items": 0, "clips": []}
        pl = struct.unpack_from(">I", data, 8)[0]

        # Anzahl PlayItems: uint16 bei Offset pl+6
        if pl + 8 > len(data):
            return {"items": 0, "clips": []}
        num_items = struct.unpack_from(">H", data, pl + 6)[0]

        clips = []
        item_offset = pl + 10
        for _ in range(num_items):
            if item_offset + 7 > len(data):
                break
            item_len = struct.unpack_from(">H", data, item_offset)[0]
            # ClipName: 5 ASCII-Bytes ab item_offset + 2
            clip_bytes = data[item_offset + 2: item_offset + 7]
            clip_name  = clip_bytes.decode("ascii", errors="replace").rstrip('\x00')
            clips.append(clip_name)
            item_offset += 2 + item_len

        return {"items": num_items, "clips": clips}
    except Exception as e:
        return {"items": 0, "clips": [], "error": str(e)}


def get_episode_order(playlist_dir: Path, skip_play_all: bool = True) -> list[str]:
    """
    Liest alle .mpls Dateien in playlist_dir und gibt eine sortierte Liste
    von MPLS-Dateinamen (ohne Extension) zurück, die Einzel-Episoden repräsentieren.

    'Play All'-Playlists (Items > 1) werden übersprungen.
    Rückgabe: ['00009', '00010', '00011', ...] in Playlist-Reihenfolge.
    """
    if not playlist_dir.exists():
        return []

    entries = []
    mpls_files = sorted(playlist_dir.glob("*.mpls"), key=lambda p: p.name)

    if not mpls_files:
        return []

    # Zunächst alle Dateien parsen
    parsed = []
    for f in mpls_files:
        info = parse_mpls_file(f)
        parsed.append((f.stem, info))   # stem = "00009" etc.

    if not skip_play_all:
        return [stem for stem, _ in parsed]

    # Größte Item-Anzahl = wahrscheinlich "Play All" -> überspringen
    max_items = max((info["items"] for _, info in parsed), default=1)

    result = []
    for stem, info in parsed:
        if info["items"] < max_items:   # Einzel-Episoden
            result.append(stem)
        elif info["items"] == 1:        # Items=1 ist immer Einzel-Episode
            result.append(stem)
        # Items >= max_items (und max_items > 1) = Play All -> überspringen

    return result


def find_disc_root() -> Path | None:
    """Sucht alle Laufwerke nach einer Blu-ray (BDMV/PLAYLIST Verzeichnis)."""
    import string
    for letter in string.ascii_uppercase:
        p = Path(f"{letter}:\\BDMV\\PLAYLIST")
        if p.exists():
            return Path(f"{letter}:\\")
    return None


def analyze_disc(disc_root: Path) -> dict:
    """
    Vollständige MPLS-Analyse einer Disc.
    Gibt {
      'playlist_dir': Path,
      'playlists': [(stem, {items, clips}), ...],
      'episode_order': [stem, ...],
      'play_all': stem | None
    } zurück.
    """
    playlist_dir = disc_root / "BDMV" / "PLAYLIST"
    if not playlist_dir.exists():
        return {}

    mpls_files = sorted(playlist_dir.glob("*.mpls"), key=lambda p: p.name)
    playlists  = []
    for f in mpls_files:
        info = parse_mpls_file(f)
        playlists.append((f.stem, info))

    if not playlists:
        return {}

    max_items = max((info["items"] for _, info in playlists), default=1)

    play_all = None
    episodes = []
    for stem, info in playlists:
        if info["items"] == max_items and max_items > 1:
            if play_all is None:
                play_all = stem
        else:
            episodes.append(stem)

    return {
        "playlist_dir": playlist_dir,
        "playlists":    playlists,
        "episode_order": episodes,
        "play_all":     play_all,
    }
