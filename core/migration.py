"""Move to the 'events' and 'app_files' folders: up to version 2.4 all the data were together in 'dati'.

The files are copied, never moved: the old folder stays as it was and works as a backup.
"""
import os
import re
import shutil

import paths

# 'data' was used only by a development version: if it exists, it is more recent than 'dati'
_OLD_DIRS = [os.path.join(os.path.dirname(paths.EVENTS_DIR), name) for name in ("data", "dati")]
OLD_DATA_DIR = next((folder for folder in _OLD_DIRS if os.path.isdir(folder)), _OLD_DIRS[-1])
_APP_FILES = {
    "log_importati.txt": "imported_runs.txt",
    "imported_runs.txt": "imported_runs.txt",
    "metodi_ingresso.json": "entry_methods.json",
    "entry_methods.json": "entry_methods.json",
    "config.json": "config.json",
}


def is_needed(old_dir=OLD_DATA_DIR, events_dir=paths.EVENTS_DIR):
    """True only the first time: once the events folder exists the old one is no longer read."""
    return os.path.isdir(old_dir) and not os.path.exists(events_dir)


def _copy(source, destination):
    shutil.copy2(source, destination)
    with open(source, "rb") as a, open(destination, "rb") as b:
        if a.read() != b.read():
            raise OSError(f"{source}: the copy is different from the original")


def copy_old_data(old_dir=OLD_DATA_DIR, events_dir=paths.EVENTS_DIR, app_files_dir=paths.APP_FILES_DIR):
    """Copy the old files to the new folders, with the new names.
    The events folder appears last and complete: after an error the next start tries again."""
    temporary = events_dir + ".tmp"
    if os.path.isdir(temporary):
        shutil.rmtree(temporary)  # left by an interrupted copy
    os.makedirs(temporary)
    os.makedirs(app_files_dir, exist_ok=True)
    for name in os.listdir(old_dir):
        month = re.match(r"^(?:eventi|events)_(\d{4}_\d{2})\.txt$", name)
        if month:
            _copy(os.path.join(old_dir, name), os.path.join(temporary, f"events_{month[1]}.txt"))
        elif name in _APP_FILES:
            _copy(os.path.join(old_dir, name), os.path.join(app_files_dir, _APP_FILES[name]))
    os.rename(temporary, events_dir)
