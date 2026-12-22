"""Folders used by the app, on Windows and on Linux (where MTG Arena runs with Steam/Proton or Wine)."""
import glob
import os
import re
import sys

# Folder of the program; with PyInstaller the added files are in sys._MEIPASS
APP_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
_HOME = os.path.expanduser("~")
_LOG_IN_PROFILE = os.path.join("AppData", "LocalLow", "Wizards Of The Coast", "MTGA")


def _user_dir():
    if sys.platform == "win32":
        base = os.path.join(_HOME, "Documents")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(_HOME, ".local", "share")
    return os.path.join(base, "MTGA_Event_Manager")


def _steam_libraries(home):
    """Steam library folders (regular package, Flatpak and Snap), including those on other drives."""
    libraries = []
    for root in (".steam/steam", ".local/share/Steam",
                   ".var/app/com.valvesoftware.Steam/.local/share/Steam",
                   "snap/steam/common/.local/share/Steam"):
        root = os.path.join(home, root)
        libraries.append(root)
        try:
            with open(os.path.join(root, "steamapps", "libraryfolders.vdf"), encoding="utf-8") as f:
                libraries += re.findall(r'"path"\s+"([^"]+)"', f.read())
        except OSError:
            pass
    return libraries


def find_log_dir(home=_HOME):
    """On Linux, look for the Windows profile MTGA runs in; if there are several, the most recent log wins."""
    prefixes = [os.path.join(glob.escape(lib), "steamapps", "compatdata", "*", "pfx") for lib in _steam_libraries(home)]
    prefixes += [os.path.join(glob.escape(home), p) for p in (
        ".wine", "Games/*", ".local/share/bottles/bottles/*",
        ".var/app/com.usebottles.bottles/data/bottles/bottles/*")]
    found = [
        log for p in prefixes
        for log in glob.glob(os.path.join(p, "drive_c", "users", "*", _LOG_IN_PROFILE, "Player.log"))
    ]
    if found:
        return os.path.dirname(max(found, key=os.path.getmtime))
    return os.path.join(home, ".steam/steam/steamapps/compatdata/2141910/pfx/drive_c/users/steamuser", _LOG_IN_PROFILE)


EVENTS_DIR = os.path.join(_user_dir(), "events")        # the recorded runs: the folder the user sees
APP_FILES_DIR = os.path.join(_user_dir(), "app_files")  # what only the app needs: settings, imported runs, lock
# MTGA_LOG_DIR is for installations in unusual places
MTGA_LOG_DIR = os.environ.get("MTGA_LOG_DIR") or (
    os.path.join(_HOME, _LOG_IN_PROFILE) if sys.platform == "win32" else find_log_dir())


def write_file(path, text):
    """Replace the file in one go: an interruption halfway leaves the old one intact."""
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporary, path)
