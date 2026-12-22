"""Move to the English file names: up to version 2.4 the data were in the 'dati' folder.

The files are copied, never moved: the old folder stays as it was and works as a backup.
"""
import os
import re
import shutil

import paths

OLD_DATA_DIR = os.path.join(os.path.dirname(paths.DATA_DIR), "dati")
_NEW_NAMES = {
    "log_importati.txt": "imported_runs.txt",
    "metodi_ingresso.json": "entry_methods.json",
    "config.json": "config.json",
}


def new_name(old_name):
    """English name of a data file, None if it is not one of ours."""
    month = re.match(r"^eventi_(\d{4}_\d{2})\.txt$", old_name)
    return f"events_{month[1]}.txt" if month else _NEW_NAMES.get(old_name)


def is_needed(old_dir=OLD_DATA_DIR, new_dir=paths.DATA_DIR):
    """True only the first time: once the new folder exists the old one is no longer read."""
    return os.path.isdir(old_dir) and not os.path.exists(new_dir)


def copy_old_data(old_dir=OLD_DATA_DIR, new_dir=paths.DATA_DIR):
    """Copy the old files with the new names.
    The new folder appears only when it is complete: after an error the next start tries again."""
    temporary = new_dir + ".tmp"
    if os.path.isdir(temporary):
        shutil.rmtree(temporary)  # left by an interrupted copy
    os.makedirs(temporary)
    for name in os.listdir(old_dir):
        if new_name(name):
            source, copy = os.path.join(old_dir, name), os.path.join(temporary, new_name(name))
            shutil.copy2(source, copy)
            with open(source, "rb") as a, open(copy, "rb") as b:
                if a.read() != b.read():
                    raise OSError(f"{name}: the copy is different from the original")
    os.rename(temporary, new_dir)
