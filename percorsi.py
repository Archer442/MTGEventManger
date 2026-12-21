"""Cartelle usate dall'app, su Windows e su Linux (MTG Arena gira con Steam/Proton o Wine)."""
import glob
import os
import re
import sys

_HOME = os.path.expanduser("~")
_LOG_IN_PROFILO = os.path.join("AppData", "LocalLow", "Wizards Of The Coast", "MTGA")


def _cartella_dati():
    if sys.platform == "win32":
        base = os.path.join(_HOME, "Documents")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(_HOME, ".local", "share")
    return os.path.join(base, "MTGA_Event_Manager", "dati")


def _librerie_steam(home):
    """Cartelle di libreria di Steam (pacchetto normale, Flatpak e Snap), comprese quelle su altri dischi."""
    librerie = []
    for radice in (".steam/steam", ".local/share/Steam",
                   ".var/app/com.valvesoftware.Steam/.local/share/Steam",
                   "snap/steam/common/.local/share/Steam"):
        radice = os.path.join(home, radice)
        librerie.append(radice)
        try:
            with open(os.path.join(radice, "steamapps", "libraryfolders.vdf"), encoding="utf-8") as f:
                librerie += re.findall(r'"path"\s+"([^"]+)"', f.read())
        except OSError:
            pass
    return librerie


def trova_cartella_log(home=_HOME):
    """Su Linux cerca il profilo Windows in cui gira MTGA; se ce n'è più di uno vale il log più recente."""
    prefissi = [os.path.join(glob.escape(lib), "steamapps", "compatdata", "*", "pfx") for lib in _librerie_steam(home)]
    prefissi += [os.path.join(glob.escape(home), p) for p in (
        ".wine", "Games/*", ".local/share/bottles/bottles/*",
        ".var/app/com.usebottles.bottles/data/bottles/bottles/*")]
    trovati = [
        log for p in prefissi
        for log in glob.glob(os.path.join(p, "drive_c", "users", "*", _LOG_IN_PROFILO, "Player.log"))
    ]
    if trovati:
        return os.path.dirname(max(trovati, key=os.path.getmtime))
    return os.path.join(home, ".steam/steam/steamapps/compatdata/2141910/pfx/drive_c/users/steamuser", _LOG_IN_PROFILO)


CARTELLA_DATI = _cartella_dati()
# MTGA_LOG_DIR serve per installazioni in posti insoliti
CARTELLA_LOG_MTGA = os.environ.get("MTGA_LOG_DIR") or (
    os.path.join(_HOME, _LOG_IN_PROFILO) if sys.platform == "win32" else trova_cartella_log())


def scrivi_file(percorso, testo):
    """Sostituisce il file in un colpo solo: un'interruzione a metà lascia intatto quello vecchio."""
    temporaneo = percorso + ".tmp"
    with open(temporaneo, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(testo)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporaneo, percorso)
