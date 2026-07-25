# core/bdmv_nav.py
# EXPERIMENTELL & KOMPLETT ISOLIERT.
# Liest die Abspiel-Reihenfolge der Playlists aus MovieObject.bdmv (HDMV-Menüs).
# Das ist die einzige maschinell auslesbare „Menü-Reihenfolge" einer Blu-ray –
# funktioniert NUR bei HDMV-Menüs, nicht bei BD-J/Java-Menüs.
# Jede Operation ist gekapselt: bei JEDEM Problem wird None zurückgegeben und der
# restliche Anwendung bleibt unberührt. Wirft nie.
import re
import struct
from pathlib import Path


def _find_movie_object(disc_root):
    """Sucht MovieObject.bdmv unter <root>\\BDMV\\. Gibt Path oder None."""
    try:
        root = Path(disc_root)
        for cand in (root / "BDMV" / "MovieObject.bdmv",
                     root / "BDMV" / "MOVIEOBJECT.BDMV",
                     root / "bdmv" / "MovieObject.bdmv"):
            try:
                if cand.exists():
                    return cand
            except Exception:
                continue
    except Exception:
        pass
    return None


def _bdmv_dir(disc_root):
    try:
        root = Path(disc_root)
        for name in ("BDMV", "bdmv"):
            if (root / name).is_dir():
                return root / name
    except Exception:
        pass
    return None


def _episode_playlists(ep_pls):
    """Eindeutige, vollstaendige mpls-ID-Folge oder None. Wirft nie."""
    try:
        if ep_pls is None or isinstance(ep_pls, (str, bytes, bytearray, dict)):
            return None
        raw = list(ep_pls)
        eps = []
        for value in raw:
            if (type(value) is not int
                    or not 0 <= value <= 99_999):
                return None
            eps.append(value)
        if len(eps) < 2 or len(set(eps)) != len(eps):
            return None
        return eps
    except Exception:
        return None


def read_bdjo_playlists(disc_root):
    """EXPERIMENTELL: liest die .bdjo-Dateien (BD-J) und extrahiert je Datei die
    referenzierten Playlist-Nummern. Heuristik (keine volle BDJO-Bitanalyse):
    sucht 5-stellige Namen, die als echte .mpls-Datei existieren.
    Gibt [{'bdjo': '00000', 'playlists': [n, ...]}, ...] in BDJO-Reihenfolge
    zurück oder None. Wirft nie."""
    try:
        bdmv = _bdmv_dir(disc_root)
        if bdmv is None:
            return None
        bdjo_dir = None
        for name in ("BDJO", "bdjo"):
            if (bdmv / name).is_dir():
                bdjo_dir = bdmv / name
                break
        if bdjo_dir is None:
            return None
        # vorhandene Playlists (zum Filtern der Treffer)
        valid = set()
        for name in ("PLAYLIST", "playlist"):
            d = bdmv / name
            if d.is_dir():
                for f in d.iterdir():
                    try:
                        if f.suffix.lower() == ".mpls" and f.stem.isdigit() and len(f.stem) == 5:
                            valid.add(int(f.stem))
                    except Exception:
                        continue
                break
        result = []
        files = sorted((f for f in bdjo_dir.iterdir() if f.suffix.lower() == ".bdjo"),
                       key=lambda p: p.name)
        for f in files:
            try:
                data = f.read_bytes()
            except Exception:
                continue
            if data[0:4] != b"BDJO":
                continue
            text = data.decode("latin-1", "replace")
            nums, seen = [], set()
            for m in re.finditer(r'(?<!\d)(\d{5})(?!\d)', text):
                n = int(m.group(1))
                if n in valid and n not in seen:
                    seen.add(n)
                    nums.append(n)
            result.append({"bdjo": f.stem, "playlists": nums})
        return result or None
    except Exception:
        return None


def bdj_menu_order(disc_root, ep_pls):
    """Experimentelle BD-J-Index-Hypothese: index.bdmv registriert BD-J-Titel
    in Menue-Reihenfolge (Title 1, 2, 3 …); jeder Eintrag traegt den Namen
    seiner .bdjo-Datei (5 ASCII-Zeichen an Byte +6..+10 des 12-Byte-Eintrags –
    verifiziert gegen libbluray index_parse.c::_parse_bdj_obj). Die BDJO-
    Dateien nennen ihre Playlists (read_bdjo_playlists). Titelfolge ×
    BDJO→Playlist ergibt eine statische Registrierungsreihenfolge. Das ist
    NICHT automatisch die zur Laufzeit gewaehlte Xlet-Menuefolge; der
    Produktionspfad akzeptiert das Resultat daher nur als Bestaetigung einer
    separaten HDMV/index-Navigation, niemals allein.

    Strenge Wachen („lieber None als falsch“):
      - je BD-J-Titel zaehlt nur ein BDJO mit GENAU EINER Episoden-Playlist
        (ein Sammel-BDJO fuer alles liefert keine 1:1-Zuordnung -> None),
      - keine Episode darf zwei Titeln zugeordnet sein,
      - mindestens 2 zugeordnete Episoden.
    Wirft nie."""
    try:
        ep_seq = _episode_playlists(ep_pls)
        if ep_seq is None:
            return None
        eps = set(ep_seq)
        bdmv = _bdmv_dir(disc_root)
        if bdmv is None:
            return None
        path = None
        for name in ("index.bdmv", "INDEX.BDMV"):
            cand = bdmv / name
            try:
                if cand.exists():
                    path = cand
                    break
            except Exception:
                continue
        if path is None:
            return None
        data = Path(path).read_bytes()
        if len(data) < 16 or data[0:4] != b"INDX":
            return None
        indexes_start = struct.unpack_from(">I", data, 8)[0]
        pos = indexes_start
        pos += 4 + 12 + 12          # section_length + FirstPlayback + TopMenu
        if pos + 2 > len(data):
            return None
        num_titles = struct.unpack_from(">H", data, pos)[0]
        pos += 2
        if num_titles <= 0 or num_titles > 10000:
            return None
        bdj_titles = []             # [(title_index, bdjo_stem), ...] in Reihenfolge
        for i in range(num_titles):
            if pos + 12 > len(data):
                return None
            obj_type = (data[pos] >> 6) & 0x03
            if obj_type == 2:       # 2 = BD-J
                raw = data[pos + 6:pos + 11]
                try:
                    stem = raw.decode("ascii")
                except Exception:
                    stem = ""
                if len(stem) == 5 and stem.isdigit():
                    bdj_titles.append((i, stem))
            pos += 12
        if len(bdj_titles) < 2:
            return None
        bdjo_map = {}
        for entry in (read_bdjo_playlists(disc_root) or []):
            bdjo_map[str(entry.get("bdjo", ""))] = [int(p) for p in
                                                    (entry.get("playlists") or [])]
        order, used = [], set()
        for _i, stem in bdj_titles:
            ep_hits = [p for p in bdjo_map.get(stem, []) if p in eps]
            if len(ep_hits) != 1:
                continue            # Menue-/Sammel-BDJO -> traegt nichts bei
            p = ep_hits[0]
            if p in used:
                return None         # Episode zwei Titeln zugeordnet -> mehrdeutig
            used.add(p)
            order.append(p)
        if len(order) != len(eps) or used != eps:
            return None
        return tuple(order)
    except Exception:
        return None


def parse_mpls(path):
    """Parst eine .mpls-Datei: gibt (clip_liste, dauer_sek) zurück oder None.
    clip_liste = die referenzierten m2ts-Nummern in Abspiel-Reihenfolge. Wirft nie."""
    try:
        data = Path(path).read_bytes()
        if data[0:4] != b"MPLS" or len(data) < 16:
            return None
        pl_start = struct.unpack_from(">I", data, 8)[0]
        if pl_start + 10 > len(data):
            return None
        n_items = struct.unpack_from(">H", data, pl_start + 6)[0]
        if n_items > 10000:
            return None
        pos = pl_start + 10
        clips = []
        ticks = 0
        for _ in range(n_items):
            if pos + 2 > len(data):
                return None
            item_len = struct.unpack_from(">H", data, pos)[0]
            item = pos + 2
            end = item + item_len
            if item_len < 20 or end > len(data):
                return None
            name = data[item:item + 5].decode("ascii")
            if not (len(name) == 5 and name.isdigit()):
                return None
            in_t  = struct.unpack_from(">I", data, item + 12)[0]
            out_t = struct.unpack_from(">I", data, item + 16)[0]
            if out_t <= in_t:
                return None
            clips.append(int(name))
            ticks += (out_t - in_t)
            pos = end
        return clips, int(ticks / 45000)
    except Exception:
        return None


def playlist_item_durations(disc_root, mpls_nr):
    """Dauer (Sek.) jedes einzelnen PlayItems einer Playlist – für das Aufteilen
    einer langen 'Alles abspielen'-Datei in Episoden (jedes PlayItem = ein
    Abschnitt/eine Folge). Gibt eine Liste von Sekunden zurück oder None. Wirft nie."""
    try:
        bdmv = _bdmv_dir(disc_root)
        if bdmv is None:
            return None
        path = None
        for name in ("PLAYLIST", "playlist"):
            cand = bdmv / name / f"{int(mpls_nr):05d}.mpls"
            try:
                if cand.exists():
                    path = cand
                    break
            except Exception:
                continue
        if path is None:
            return None
        data = Path(path).read_bytes()
        if data[0:4] != b"MPLS" or len(data) < 16:
            return None
        pl_start = struct.unpack_from(">I", data, 8)[0]
        if pl_start + 10 > len(data):
            return None
        n_items = struct.unpack_from(">H", data, pl_start + 6)[0]
        if n_items <= 0 or n_items > 10000:
            return None
        pos = pl_start + 10
        durs = []
        for _ in range(n_items):
            if pos + 2 > len(data):
                return None
            item_len = struct.unpack_from(">H", data, pos)[0]
            item = pos + 2
            end = item + item_len
            if item_len < 20 or end > len(data):
                return None
            in_t  = struct.unpack_from(">I", data, item + 12)[0]
            out_t = struct.unpack_from(">I", data, item + 16)[0]
            if out_t <= in_t:
                return None
            durs.append((out_t - in_t) / 45000.0)
            pos = end
        return durs if len(durs) == n_items else None
    except Exception:
        return None


def playlist_chapter_times(disc_root, mpls_nr):
    """ABSOLUTE Kapitelmarken-Zeitpunkte (Sek.) einer Playlist – aus der
    PlayListMark-Sektion der .mpls (EntryMarks, 45-kHz-Ticks), umgerechnet in
    die fortlaufende Abspielzeit (Summe der PlayItem-Dauern davor + Offset im
    Item). Grundlage des Kapitelmarken-FINGERPRINTS: die Abstaende der Marken
    sind je Folge charakteristisch (Intro-Ende, Outro-Beginn liegen nie exakt
    gleich) und identifizieren die Folge auch dann, wenn alle Folgen gleich
    LANG sind. Gibt eine sortierte Liste von Sekunden zurueck oder None.
    Wirft nie."""
    try:
        bdmv = _bdmv_dir(disc_root)
        if bdmv is None:
            return None
        path = None
        for name in ("PLAYLIST", "playlist"):
            cand = bdmv / name / f"{int(mpls_nr):05d}.mpls"
            try:
                if cand.exists():
                    path = cand
                    break
            except Exception:
                continue
        if path is None:
            return None
        data = Path(path).read_bytes()
        if data[0:4] != b"MPLS" or len(data) < 16:
            return None
        pl_start   = struct.unpack_from(">I", data, 8)[0]
        mark_start = struct.unpack_from(">I", data, 12)[0]
        if pl_start + 10 > len(data) or mark_start + 6 > len(data):
            return None
        # PlayItems: InTime je Item + kumulative Startzeit im Playlist-Verlauf
        n_items = struct.unpack_from(">H", data, pl_start + 6)[0]
        if n_items <= 0 or n_items > 10000:
            return None
        pos = pl_start + 10
        in_times, cum_starts = [], []
        cum = 0.0
        for _ in range(n_items):
            if pos + 2 > len(data):
                return None
            item_len = struct.unpack_from(">H", data, pos)[0]
            item = pos + 2
            end = item + item_len
            if item_len < 20 or end > len(data):
                return None
            in_t  = struct.unpack_from(">I", data, item + 12)[0]
            out_t = struct.unpack_from(">I", data, item + 16)[0]
            if out_t <= in_t:
                return None
            in_times.append(in_t)
            cum_starts.append(cum)
            cum += (out_t - in_t) / 45000.0
            pos = end
        if len(in_times) != n_items:
            return None
        # PlayListMark: length(4) + count(2) + je Mark 14 Bytes:
        #   reserved(1) mark_type(1) ref_item(2) timestamp(4) es_pid(2) dur(4)
        n_marks = struct.unpack_from(">H", data, mark_start + 4)[0]
        mpos = mark_start + 6
        times = []
        for _ in range(n_marks):
            if mpos + 14 > len(data):
                return None
            mark_type = data[mpos + 1]
            ref_id    = struct.unpack_from(">H", data, mpos + 2)[0]
            ts        = struct.unpack_from(">I", data, mpos + 4)[0]
            if mark_type == 1 and 0 <= ref_id < len(in_times):
                rel = (ts - in_times[ref_id]) / 45000.0
                if rel >= -0.5:
                    times.append(cum_starts[ref_id] + max(0.0, rel))
            mpos += 14
        times.sort()
        return times or None
    except Exception:
        return None


def analyze_segments(disc_root):
    """GetMPLS-artige Segment-Analyse: parst ALLE Playlists, schaut welche m2ts-
    Segmente sie referenzieren, und unterscheidet echte Inhalte von Fake-Playlists.
    Rückgabe: Liste [{'playlist','duration','clips','n_clips','n_unique','verdict'}]
    sortiert nach Playlist-Nummer, oder None. Wirft nie.

    Idee: echte Film-/Episoden-Playlists bestehen aus m2ts, die meist NUR in dieser
    Playlist vorkommen und in aufsteigender Reihenfolge. Fakes mischen/wiederholen
    geteilte Segmente in wirrer Reihenfolge."""
    try:
        bdmv = _bdmv_dir(disc_root)
        if bdmv is None:
            return None
        pl_dir = None
        for name in ("PLAYLIST", "playlist"):
            if (bdmv / name).is_dir():
                pl_dir = bdmv / name
                break
        if pl_dir is None:
            return None

        parsed = {}   # pl_num -> (clips, dur)
        for f in pl_dir.iterdir():
            if f.suffix.lower() == ".mpls" and f.stem.isdigit():
                r = parse_mpls(f)
                if r is not None:
                    parsed[int(f.stem)] = r
        if not parsed:
            return None

        # Häufigkeit jedes m2ts-Segments über alle Playlists
        freq = {}
        for clips, _d in parsed.values():
            for c in set(clips):
                freq[c] = freq.get(c, 0) + 1

        # längste Dauer merken -> der echte Hauptfilm wird NIE als Fake markiert
        max_dur = max((d for _c, d in parsed.values()), default=0)

        out = []
        for pl in sorted(parsed):
            clips, dur = parsed[pl]
            n = len(clips)
            uniq = sum(1 for c in clips if freq.get(c, 0) == 1)
            distinct = len(set(clips))
            # Sequenz-Score: Anteil aufsteigender Nachbar-Paare. DAS ist das Profi-
            # Kriterium: echte Playlist = Segmente in Reihenfolge (Score ~1.0),
            # Fake = wirr gemischt (Score niedrig).
            if n > 1:
                asc = sum(1 for i in range(n - 1) if clips[i] <= clips[i + 1])
                seq_score = asc / (n - 1)
            else:
                seq_score = 1.0
            sequential = seq_score >= 0.8
            # WICHTIG: Volle-Länge-Fakes haben dieselbe Dauer wie der echte Film
            # (gleiche Szenen, neu gemischt). Länge allein reicht NICHT – es zählt
            # die Reihenfolge (Sequenz-Score).
            if n == 0:
                verdict = "leer"
            elif sequential and (dur >= 600 or distinct >= 3):
                verdict = "echt"          # in Reihenfolge + lang/mehrteilig
            elif uniq >= 1 and sequential:
                verdict = "echt"          # eigene Segmente, in Reihenfolge
            elif uniq >= 1 or sequential:
                verdict = "echt?"         # teils eigen ODER in Reihenfolge -> unsicher
            else:
                verdict = "fake?"         # wirr gemischt UND nur geteilte Segmente
            out.append({
                "playlist": pl, "duration": dur, "clips": clips,
                "n_clips": n, "n_unique": uniq, "seq_score": round(seq_score, 2),
                "verdict": verdict, "best": False,
            })
        # besten Hauptfilm-Kandidaten krönen: längster Titel mit guter Sequenz
        cand = [e for e in out if e["seq_score"] >= 0.8 and e["n_clips"] > 0]
        if cand:
            best = max(cand, key=lambda e: (e["duration"], e["n_clips"]))
            best["best"] = True
        return out
    except Exception:
        return None


def episode_order_from_playall(disc_root, ep_pls):
    """AUTOMATISCH für Serien: ermittelt die Episodenreihenfolge aus der
    'Alles abspielen'-Playlist. Deren Segment-Plan listet die Episoden in der
    richtigen Reihenfolge hintereinander.
    ep_pls: Liste der Episoden-Playlist-Nummern (mpls). Gibt eine NEU sortierte
    Liste derselben Nummern zurück – oder None, wenn keine Play-All gefunden.
    Wirft nie."""
    try:
        ep_pls = _episode_playlists(ep_pls)
        if ep_pls is None:
            return None
        bdmv = _bdmv_dir(disc_root)
        if bdmv is None:
            return None
        pl_dir = None
        for name in ("PLAYLIST", "playlist"):
            if (bdmv / name).is_dir():
                pl_dir = bdmv / name
                break
        if pl_dir is None:
            return None

        parsed = {}
        for f in pl_dir.iterdir():
            if f.suffix.lower() == ".mpls" and f.stem.isdigit():
                r = parse_mpls(f)
                if r is not None:
                    parsed[int(f.stem)] = r[0]   # nur die Clip-Liste

        ep_set = set(ep_pls)
        ep_first = {pl: (parsed[pl][0] if parsed.get(pl) else None) for pl in ep_pls}
        # Eine starke Play-All-Stimme ist nur zulaessig, wenn JEDE Episode
        # ueber einen eigenen, lesbaren Erst-Clip verortbar ist. Geteilte
        # OP-/Logo-Clips oder eine fehlende Episode liefern keine Reihenfolge.
        firsts = list(ep_first.values())
        if any(c is None for c in firsts) or len(set(firsts)) != len(firsts):
            return None

        # Alle vollstaendigen Play-All-Kandidaten auswerten. Teilabdeckung darf
        # nie durch das stabile Sortieren der fehlenden Episoden zu einer
        # scheinbar vollstaendigen 1.5-Gewicht-Stimme aufgefuellt werden.
        candidates = []
        for pl, clips in parsed.items():
            if pl in ep_set or not clips:
                continue
            if any(clips.count(c) != 1 for c in firsts):
                continue
            pos = {c: clips.index(c) for c in firsts}
            order = tuple(sorted(ep_pls, key=lambda e: pos[ep_first[e]]))
            if len(order) == len(ep_pls) and set(order) == ep_set:
                candidates.append(order)
        if not candidates:
            return None
        # Mehrere Kandidaten muessen dieselbe Ordnung belegen; widersprechende
        # Fake-/Alternativ-Playlists sind keine Entscheidungsgrundlage.
        if len(set(candidates)) != 1:
            return None
        return list(candidates[0])
    except Exception:
        return None


def order_by_clips(disc_root, ep_pls):
    """AUTOMATISCH (ohne Play-All): sortiert die Episoden-Playlists nach der
    Nummer ihres ERSTEN m2ts-Clips. Beim Authoring werden die Stream-Dateien
    meist in Sendereihenfolge angelegt, auch wenn die mpls-Nummern wirr sind –
    das ist die Community-Standardmethode (Segment-/Clip-Map, MakeMKV-Forum).
    ep_pls: Liste der Episoden-Playlist-Nummern (mpls).
    Gibt eine NEU sortierte Liste derselben Nummern zurück – oder None, wenn die
    Clips nicht lesbar sind oder keine eindeutige Ordnung entsteht. Wirft nie.

    Achtung: nur eine bessere VERMUTUNG, kein Beweis – Bonus/Sonder-Nummerierung
    kann die Clip-Reihenfolge verschieben. Der VLC-Mitschnitt bleibt die sichere
    Quelle."""
    try:
        ep_pls = _episode_playlists(ep_pls)
        if ep_pls is None:
            return None
        bdmv = _bdmv_dir(disc_root)
        if bdmv is None:
            return None
        pl_dir = None
        for name in ("PLAYLIST", "playlist"):
            if (bdmv / name).is_dir():
                pl_dir = bdmv / name
                break
        if pl_dir is None:
            return None
        first_clip = {}
        for pl in ep_pls:
            f = pl_dir / f"{int(pl):05d}.mpls"
            r = parse_mpls(f) if f.exists() else None
            if r and r[0]:
                first_clip[pl] = r[0][0]   # erster abgespielter m2ts-Clip
        # Eine Reihenfolge-Stimme muss die komplette Episodenmenge belegen.
        if len(first_clip) != len(ep_pls):
            return None
        # ohne eindeutige Clip-Nummern ist keine klare Ordnung möglich
        vals = [first_clip[p] for p in first_clip]
        if len(set(vals)) < len(vals):
            return None
        ordered = sorted(ep_pls, key=lambda e: first_clip[e])
        return ordered
    except Exception:
        return None


def detect_menu_type(disc_root):
    """Erkennt den Menü-Typ einer Disc: 'BD-J' (Java), 'HDMV' oder '' (unbekannt).
    BD-J erkennt man am Ordner BDMV\\BDJO (und/oder JAR). Wirft nie."""
    try:
        root = Path(disc_root)
        bdmv = None
        for name in ("BDMV", "bdmv"):
            cand = root / name
            try:
                if cand.is_dir():
                    bdmv = cand
                    break
            except Exception:
                continue
        if bdmv is None:
            return ""
        # BD-J: BDJO- oder JAR-Ordner mit Inhalt
        for sub in ("BDJO", "bdjo", "JAR", "jar"):
            d = bdmv / sub
            try:
                if d.is_dir() and any(d.iterdir()):
                    return "BD-J"
            except Exception:
                continue
        # HDMV: MovieObject.bdmv vorhanden
        for mo in ("MovieObject.bdmv", "MOVIEOBJECT.BDMV"):
            try:
                if (bdmv / mo).exists():
                    return "HDMV"
            except Exception:
                continue
        return ""
    except Exception:
        return ""


def read_playlist_order(disc_root):
    """Parst MovieObject.bdmv und gibt die Reihenfolge der per PlayPL gespielten
    Playlist-Nummern zurück (dedupliziert, in Reihenfolge) – oder None.
    Nur HDMV; bei BD-J/Fehler -> None. Wirft nie.

    Format (vereinfacht, big-endian):
      0..3   "MOBJ"
      4..7   Version
      40     MovieObjects(): uint32 length, uint32 reserved, uint16 num_mobjs
      50..   je Movie-Object: uint16 flags, uint16 n_cmds, dann n_cmds * 12 Byte
    Navigations-Befehl (12 Byte): byte0 = op_cnt(3) grp(2) sub_grp(3),
      byte1 = imm(2) reserved(2) branch_opt(4), dann dst(4), src(4).
      PlayPL = grp 0 (Branch), sub_grp 2 (Play), branch_opt 1/2/3 -> dst = Playlist-Nr.
    """
    try:
        mobj_path = _find_movie_object(disc_root)
        if not mobj_path:
            return None
        data = mobj_path.read_bytes()
        if len(data) < 50 or data[0:4] != b"MOBJ":
            return None

        num_mobjs = struct.unpack_from(">H", data, 48)[0]
        if num_mobjs <= 0 or num_mobjs > 100000:
            return None
        p = 50
        order = []
        for _ in range(num_mobjs):
            if p + 4 > len(data):
                return None
            n_cmds = struct.unpack_from(">H", data, p + 2)[0]
            p += 4
            if n_cmds > 100000:
                return None
            for _c in range(n_cmds):
                if p + 12 > len(data):
                    return None
                b0 = data[p]
                b1 = data[p + 1]
                dst = struct.unpack_from(">I", data, p + 4)[0]
                p += 12
                grp        = (b0 >> 3) & 0x03
                sub_grp    = b0 & 0x07
                branch_opt = b1 & 0x0F
                # PlayPL / PlayPLatPlayItem / PlayPLatPlayMark
                if grp == 0 and sub_grp == 2 and branch_opt in (1, 2, 3):
                    order.append(int(dst))

        # Reihenfolge behalten, Duplikate entfernen
        seen = set()
        result = []
        for pl in order:
            if pl not in seen:
                seen.add(pl)
                result.append(pl)
        return result or None
    except Exception:
        return None


# ── index.bdmv: Titel-Reihenfolge -> Playlist (HDMV) ──────────────────────────
# Format-Port aus dem MIT-lizenzierten Projekt 'bdpl' (yxbh/bdpl). index.bdmv
# registriert die Titel der Disc in Reihenfolge (Title 1, 2, 3 ...); jeder Titel
# verweist auf ein MovieObject, dessen erste PlayPL-Anweisung die gespielte Playlist
# ist. Das ergibt die Menue-/Index-Reihenfolge – eine eigene, oft sehr verlaessliche
# Quelle. Nur HDMV; bei BD-J/Fehler -> None. Wirft nie.

def _read_index_titles(disc_root):
    """Liest index.bdmv -> Liste der HDMV-Titel in Reihenfolge als
    [(title_num, movie_object_id), ...] oder None. Wirft nie."""
    try:
        bdmv = _bdmv_dir(disc_root)
        if bdmv is None:
            return None
        path = None
        for name in ("index.bdmv", "INDEX.BDMV"):
            cand = bdmv / name
            try:
                if cand.exists():
                    path = cand
                    break
            except Exception:
                continue
        if path is None:
            return None
        data = Path(path).read_bytes()
        if len(data) < 16 or data[0:4] != b"INDX":
            return None
        indexes_start = struct.unpack_from(">I", data, 8)[0]
        pos = indexes_start
        # section_length (4) + FirstPlayback (12) + TopMenu (12)
        pos += 4 + 12 + 12
        if pos + 2 > len(data):
            return None
        num_titles = struct.unpack_from(">H", data, pos)[0]
        pos += 2
        if num_titles <= 0 or num_titles > 10000:
            return None
        titles = []
        for i in range(num_titles):
            if pos + 12 > len(data):
                return None
            flags = data[pos]
            obj_type = (flags >> 6) & 0x03
            if obj_type == 1:                       # 1 = HDMV
                mobj_id = struct.unpack_from(">H", data, pos + 6)[0]
                titles.append((i, mobj_id))
            # obj_type 2 = BD-J (kein HDMV-MovieObject) / 0 = kein Objekt -> ignorieren
            pos += 12                               # jeder Eintrag ist 12 Byte
        return titles or None
    except Exception:
        return None


def _movieobject_first_playlists(disc_root):
    """Erste von jedem MovieObject abgespielte Playlist: dict {object_id: playlist_nr}
    oder None. Nutzt dieselbe Befehls-Dekodierung wie read_playlist_order. Wirft nie."""
    try:
        mobj_path = _find_movie_object(disc_root)
        if not mobj_path:
            return None
        data = Path(mobj_path).read_bytes()
        if len(data) < 50 or data[0:4] != b"MOBJ":
            return None
        num_mobjs = struct.unpack_from(">H", data, 48)[0]
        if num_mobjs <= 0 or num_mobjs > 100000:
            return None
        p = 50
        first = {}
        for oid in range(num_mobjs):
            if p + 4 > len(data):
                return None
            n_cmds = struct.unpack_from(">H", data, p + 2)[0]
            p += 4
            if n_cmds > 100000:
                return None
            found = None
            for _c in range(n_cmds):
                if p + 12 > len(data):
                    return None
                b0 = data[p]
                b1 = data[p + 1]
                dst = struct.unpack_from(">I", data, p + 4)[0]
                grp        = (b0 >> 3) & 0x03
                sub_grp    = b0 & 0x07
                branch_opt = b1 & 0x0F
                if found is None and grp == 0 and sub_grp == 2 and branch_opt in (0, 1, 2):
                    found = int(dst)               # erste PlayPL dieses Objekts
                p += 12
            if found is not None:
                first[oid] = found
        return first or None
    except Exception:
        return None


def read_index_title_order(disc_root):
    """AUTOMATISCH: Episodenreihenfolge aus index.bdmv (Titel-Reihenfolge) kombiniert
    mit MovieObject (Titel -> erste Playlist). Gibt die Playlist-Nummern in der
    Reihenfolge zurueck, in der die Disc ihre Titel registriert – also die Menue-/
    Index-Reihenfolge laut Index-Tabelle. Oder None (BD-J, kein index.bdmv, o.ae.).
    Wirft nie."""
    try:
        titles = _read_index_titles(disc_root)
        firsts = _movieobject_first_playlists(disc_root)
        if not titles or not firsts:
            return None
        order = []
        for (_tnum, mobj_id) in titles:
            pl = firsts.get(mobj_id)
            if (type(pl) is int and 0 <= pl <= 99_999
                    and pl not in order):
                order.append(pl)
        return order or None
    except Exception:
        return None


def order_by_body_clip(disc_root, ep_pls):
    """AUTOMATISCH (v.a. Anime): ordnet Episoden nach ihrem 'Body'-Clip statt nach dem
    ERSTEN Clip. Bei Anime teilen sich viele Folgen denselben Vorspann/Abspann (OP/ED);
    der erste Clip ist dann identisch und taugt nicht zum Ordnen. Der Body ist der am
    wenigsten geteilte (meist eindeutige) Clip einer Folge – nach dessen Nummer wird
    sortiert. Gibt eine neu sortierte Liste der ep_pls zurueck oder None, wenn die Clips
    nicht lesbar sind oder keine eindeutige Ordnung entsteht. Wirft nie."""
    try:
        ep_pls = _episode_playlists(ep_pls)
        if ep_pls is None:
            return None
        bdmv = _bdmv_dir(disc_root)
        if bdmv is None:
            return None
        pl_dir = None
        for name in ("PLAYLIST", "playlist"):
            if (bdmv / name).is_dir():
                pl_dir = bdmv / name
                break
        if pl_dir is None:
            return None
        clips_by_pl = {}
        for pl in ep_pls:
            f = pl_dir / f"{int(pl):05d}.mpls"
            r = parse_mpls(f) if f.exists() else None
            if r and r[0]:
                clips_by_pl[pl] = r[0]              # Liste der m2ts-Clip-Nummern
        if len(clips_by_pl) != len(ep_pls):
            return None
        # Haeufigkeit jedes Clips ueber alle Episoden (geteilte OP/ED kommen oft vor)
        freq = {}
        for clips in clips_by_pl.values():
            for c in set(clips):
                freq[c] = freq.get(c, 0) + 1
        # Body-Clip je Episode = Clip mit der NIEDRIGSTEN Haeufigkeit (am wenigsten
        # geteilt); bei Gleichstand der kleinste Clip-Wert (stabil/deterministisch).
        body = {}
        for pl, clips in clips_by_pl.items():
            body[pl] = min(clips, key=lambda c: (freq.get(c, 0), c))
        # nur ordnen, wenn die Body-Clips eindeutig sind (sonst keine klare Reihenfolge)
        vals = list(body.values())
        if len(set(vals)) < len(vals):
            return None
        ordered = sorted(body, key=lambda pl: body[pl])
        return ordered if len(ordered) == len(ep_pls) else None
    except Exception:
        return None
