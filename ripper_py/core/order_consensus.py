# core/order_consensus.py
# Reiner Robustheits-/Konsens-Check fuer die Episodenreihenfolge: vergleicht die
# Ergebnisse mehrerer UNABHAENGIGER Methoden (Play-All, Menue/index.bdmv, Clip, bdpl).
# Keine GUI-/Disc-Abhaengigkeiten -> eigenstaendig testbar.
from collections import defaultdict


def decide_consensus(methods: dict, current=None) -> dict:
    """Bewertet die Uebereinstimmung mehrerer Reihenfolge-Methoden.

    methods : {Methodenname: tuple(mpls, ...)} – je Methode die ermittelte Reihenfolge
              (jeweils dieselbe Episodenmenge, nur evtl. andere Reihenfolge).
    current : aktuell angewandte Reihenfolge (tuple) oder None.

    Rueckgabe-Dict:
      confidence      : 'bestaetigt' | 'unsicher' | 'ungeprueft'
      best_order      : tuple | None  – Mehrheits-Reihenfolge (nur bei 'bestaetigt')
      agree           : [Methodennamen] – uebereinstimmende (bzw. die einzige) Methode
      matches_current : bool          – stimmt current mit best_order ueberein?
      n_methods       : int

    Regel: 'bestaetigt' nur bei klarer MEHRHEIT (>=2 Methoden gleich UND mehr als alle
    anderen zusammen) – ein 2:2-Patt gilt als 'unsicher'. Genau eine Methode ->
    'ungeprueft' (nicht gegengeprueft). Keine Methode -> 'ungeprueft'.
    """
    methods = {k: tuple(v) for k, v in (methods or {}).items() if v}
    total = len(methods)
    out = {
        "confidence": "ungeprueft",
        "best_order": None,
        "agree": [],
        "matches_current": False,
        "n_methods": total,
    }
    if total == 0:
        return out

    groups = defaultdict(list)
    for name, order in methods.items():
        groups[order].append(name)
    best_order, best_names = max(groups.items(), key=lambda kv: len(kv[1]))
    cur = tuple(current) if current else None

    if len(best_names) >= 2 and len(best_names) > total - len(best_names):
        out["confidence"] = "bestaetigt"
        out["best_order"] = best_order
        out["agree"] = best_names
        out["matches_current"] = (cur == best_order)
    elif total >= 2:
        out["confidence"] = "unsicher"
    else:
        out["confidence"] = "ungeprueft"
        out["agree"] = best_names      # die eine vorhandene Methode
    return out
