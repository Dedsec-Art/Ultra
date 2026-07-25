# core/powerguard.py – haelt Windows waehrend eines Rips wach.
#
# Problem: Ein UHD-Rip dauert 1–2 Stunden. Steht im Energieplan
# "Ruhezustand nach 30 Minuten", schlaeft der PC MITTEN im Rip ein –
# MakeMKV bricht ab, die Ausgabe ist unbrauchbar.
#
# Loesung: SetThreadExecutionState(ES_SYSTEM_REQUIRED) als PULS.
# Jeder Puls setzt Windows' Leerlauf-Zaehler zurueck (wie eine
# Mausbewegung fuer das System, NICHT fuer den Bildschirm – der Monitor
# darf weiterhin ausgehen). Bewusst KEIN dauerhaftes ES_CONTINUOUS:
#  * ES_CONTINUOUS ist an den aufrufenden Thread gebunden und muss
#    exakt zurueckgesetzt werden – ein vergessener Reset haelt den PC
#    fuer immer wach, ein Crash der App ebenso.
#  * Der Puls dagegen "verfaellt" von selbst: stuerzt die App ab oder
#    wird ein Reset vergessen, schlaeft der PC einfach wieder normal ein.
# Der Aufrufer pulst alle ~30 s, solange gerippt wird (Windows'
# kleinster Leerlauf-Timeout ist 1 Minute, 30 s sind also sicher).
#
# Alle Funktionen werfen nie (auf Nicht-Windows: stille No-Ops).

import sys

ES_SYSTEM_REQUIRED = 0x00000001


def pulse_awake() -> bool:
    """Setzt Windows' Leerlauf-Zaehler zurueck (verhindert Standby,
    laesst den Bildschirm aber ausgehen). Gibt True zurueck, wenn der
    Aufruf angekommen ist. Wirft nie."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        return bool(ctypes.windll.kernel32.SetThreadExecutionState(ES_SYSTEM_REQUIRED))
    except Exception:
        return False
