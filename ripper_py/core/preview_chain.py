# core/preview_chain.py – Anime-Reihenfolge ueber die NAECHSTE-FOLGE-VORSCHAU.
"""
Anime-Folgen enden fast immer mit einer Vorschau auf die NAECHSTE Folge –
geschnitten aus deren echtem Material. Das ergibt eine Kette, die die
Reihenfolge OHNE jede externe Quelle belegt: zeigen die letzten Sekunden von
Folge A Material aus Folge B, kommt B nach A.

Verfahren (rein lokal, ffmpeg + Wahrnehmungs-Hashes):
  1. TAIL:  Frames der letzten ~55 s jeder Datei (die Vorschau) -> dHash.
  2. BODY:  Keyframes des Hauptteils jeder Datei (OP/Anfang und die eigene
            Vorschau am Ende ausgespart) -> dHash.
  3. MATCH: Jeder Tail-Frame von A wird gegen alle Bodies gehalten.
            Frames, die in MEHREREN Bodies vorkommen (Opening/Ending/
            Schwarzbild – identisch in jeder Folge), werden verworfen.
            Eindeutige Treffer zaehlen als Stimme A -> B.
  4. KETTE: Nur wenn die Kanten eine EINZIGE lineare Kette ueber alle
            Folgen bilden (jede Folge genau einen Nachfolger ausser der
            letzten, genau ein Anfang), gilt die Reihenfolge – sonst None.

Die reine Logik (dhash/hamming/match_chain) ist pur und getestet; nur die
Frame-Gewinnung ruft ffmpeg auf. Wirft nie nach aussen.
"""
import os
import subprocess

_CNW = 0x08000000 if os.name == "nt" else 0

HASH_W, HASH_H = 9, 8          # 9x8 Graustufen -> 64-bit dHash
FRAME_BYTES = HASH_W * HASH_H

TOL       = 8      # max. Hamming-Distanz „gleiches Bild"
MIN_HITS  = 3      # min. eindeutige Vorschau-Frames fuer eine Kante
MARGIN    = 1.5    # bester Kandidat muss den zweiten klar schlagen

TAIL_SECS      = 55     # Vorschau-Fenster am Ende
BODY_SKIP      = 180    # Hauptteil: OP/Recap am Anfang aussparen
BODY_END_SKIP  = 120    # … und die EIGENE Vorschau am Ende


# ── Pure Grundbausteine ──────────────────────────────────────────────────────

def dhash64(gray: bytes) -> int:
    """9x8-Graustufen-Frame -> 64-bit Differenz-Hash (dHash). Pure."""
    h = 0
    bit = 1
    for row in range(HASH_H):
        base = row * HASH_W
        for col in range(HASH_W - 1):
            if gray[base + col] > gray[base + col + 1]:
                h |= bit
            bit <<= 1
    return h


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def frames_to_hashes(raw: bytes) -> list:
    """Roh-Ausgabe von ffmpeg (rawvideo, gray, 9x8) -> Liste von dHashes.
    Doppelte aufeinanderfolgende Hashes werden verworfen (Standbilder,
    fps-Filter-Duplikate). Pure, wirft nie."""
    out = []
    try:
        data = bytes(raw or b"")
        for i in range(0, len(data) - FRAME_BYTES + 1, FRAME_BYTES):
            h = dhash64(data[i:i + FRAME_BYTES])
            if not out or out[-1] != h:
                out.append(h)
    except Exception:
        pass
    return out


def match_chain(tails: dict, bodies: dict, *, tol: int = TOL,
                min_hits: int = MIN_HITS, margin: float = MARGIN):
    """Bildet aus Tail-/Body-Hashes die Vorschau-Kette.

    tails  : {key: [hash, …]}  – Frames vom ENDE jeder Folge
    bodies : {key: [hash, …]}  – Frames aus dem HAUPTTEIL jeder Folge

    Liefert tuple(keys in Abspielreihenfolge) – oder None, wenn die Kanten
    keine eindeutige lineare Kette ueber ALLE Folgen bilden. Pure, wirft nie."""
    try:
        keys = [k for k in tails if k in bodies]
        if len(keys) < 2 or set(tails) != set(bodies):
            return None

        try:
            tol = max(0, int(tol))
            min_hits = max(1, int(min_hits))
            margin = max(1.0, float(margin))
        except Exception:
            return None

        # Exakte Duplikate sind keine unabhaengigen Bildbelege. Das gilt auch
        # fuer nicht aufeinanderfolgende Wiederholungen, die der ffmpeg-Pfad
        # trotz frames_to_hashes-Deduplizierung liefern kann.
        body_hashes = {}
        for key in keys:
            unique = []
            seen = set()
            for raw_hash in bodies[key]:
                h = int(raw_hash)
                if h not in seen:
                    seen.add(h)
                    unique.append(h)
            body_hashes[key] = tuple(unique)

        def _body_matches(h, key):
            matches = []
            for bh in body_hashes[key]:
                distance = hamming(h, bh)
                if distance <= tol:
                    matches.append((distance, bh))
            return sorted(matches)

        edges = {}
        for a in keys:
            candidates = {b: [] for b in keys if b != a}
            seen_tail = set()
            for raw_hash in tails[a]:
                h = int(raw_hash)
                if h in seen_tail:
                    continue
                seen_tail.add(h)
                # Den EIGENEN Body absichtlich mitpruefen: Ein Bild, das im
                # eigenen und genau einem fremden Body steckt, ist mehrdeutig
                # und darf keine A->B-Kante belegen.
                found = {}
                for b in keys:
                    matches = _body_matches(h, b)
                    if matches:
                        found[b] = matches
                if len(found) == 1:
                    target = next(iter(found))
                    if target != a:
                        candidates[target].append((h, found[target]))

            hits = {}
            for target, target_candidates in candidates.items():
                used_tail = []
                used_body = []
                count = 0
                # Klare/nahe Treffer zuerst; jeder Tail- und Body-Fingerprint
                # darf nur einen MIN_HITS-Beleg liefern. Aehnliche Hashes mit
                # ueberlappenden Toleranzkugeln zaehlen ebenfalls nur einmal.
                target_candidates.sort(
                    key=lambda item: item[1][0][0] if item[1] else tol + 1)
                for tail_hash, matches in target_candidates:
                    if any(hamming(tail_hash, used) <= 2 * tol
                           for used in used_tail):
                        continue
                    body_hash = next((bh for _distance, bh in matches
                                      if not any(hamming(bh, used) <= 2 * tol
                                                 for used in used_body)), None)
                    if body_hash is None:
                        continue
                    used_tail.append(tail_hash)
                    used_body.append(body_hash)
                    count += 1
                hits[target] = count
            ranked = sorted(hits.items(), key=lambda kv: -kv[1])
            if not ranked or ranked[0][1] < min_hits:
                continue
            if (len(ranked) > 1
                    and ranked[0][1] < margin * max(1, ranked[1][1])):
                continue                        # kein klarer Sieger
            edges[a] = ranked[0][0]

        if len(edges) != len(keys) - 1:
            return None                         # nicht genau eine offene Kette
        targets = list(edges.values())
        if len(set(targets)) != len(targets):
            return None                         # zwei Folgen -> gleicher Nachfolger
        heads = [k for k in keys if k not in targets]
        if len(heads) != 1:
            return None
        order, seen = [], set()
        cur = heads[0]
        while cur is not None and cur not in seen:
            seen.add(cur)
            order.append(cur)
            cur = edges.get(cur)
        if len(order) != len(keys):
            return None                         # Zyklus / Kette reisst ab
        return tuple(order)
    except Exception:
        return None


# ── ffmpeg-Runner ────────────────────────────────────────────────────────────

def gray_frames(ffmpeg, path, *, ss=None, sseof=None, t=None, fps=1.0,
                keyframes_only=False, timeout=600) -> bytes:
    """Dekodiert Frames als 9x8-Graustufen-Rohdaten. b'' bei jedem Problem."""
    try:
        if not ffmpeg or not str(path):
            return b""
        cmd = [str(ffmpeg), "-v", "error", "-nostdin"]
        if keyframes_only:
            cmd += ["-skip_frame", "nokey"]
        if sseof is not None:
            cmd += ["-sseof", str(sseof)]
        elif ss is not None:
            cmd += ["-ss", str(ss)]
        cmd += ["-i", str(path)]
        if t is not None:
            cmd += ["-t", str(t)]
        cmd += ["-an", "-sn",
                "-vf", f"fps={fps},scale={HASH_W}:{HASH_H}:flags=area,format=gray",
                "-f", "rawvideo", "-"]
        p = subprocess.run(cmd, capture_output=True, timeout=timeout,
                           creationflags=_CNW)
        return p.stdout or b""
    except Exception:
        return b""


def episode_hashes(ffmpeg, path, duration_secs, *, tail_secs=TAIL_SECS,
                   body_skip=BODY_SKIP, body_end_skip=BODY_END_SKIP):
    """(tail_hashes, body_hashes) einer Datei. ([], []) bei Problemen."""
    try:
        dur = int(duration_secs or 0)
        tail = frames_to_hashes(gray_frames(
            ffmpeg, path, sseof=-abs(tail_secs), fps=2.0))
        body = []
        if dur > body_skip + body_end_skip + 60:
            span = dur - body_skip - body_end_skip
            body = frames_to_hashes(gray_frames(
                ffmpeg, path, ss=body_skip, t=span, fps=0.5,
                keyframes_only=True))
        return tail, body
    except Exception:
        return [], []


def chain_for_files(ffmpeg, files: dict, *, tol: int = TOL,
                    min_hits: int = MIN_HITS, margin: float = MARGIN):
    """Komplettlauf: files = {key: (pfad, dauer_sekunden)} ->
    tuple(keys in Abspielreihenfolge) oder None. Wirft nie."""
    try:
        tails, bodies = {}, {}
        for key, (path, dur) in (files or {}).items():
            t, b = episode_hashes(ffmpeg, path, dur)
            if len(t) >= min_hits and len(b) >= 30:
                tails[key], bodies[key] = t, b
        if len(tails) != len(files or {}):
            return None                 # eine Datei lieferte zu wenig Material
        return match_chain(tails, bodies, tol=tol, min_hits=min_hits,
                           margin=margin)
    except Exception:
        return None
