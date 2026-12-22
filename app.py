"""Entry point: python app.py"""
import os
import sys
import tkinter as tk
from tkinter import messagebox

import error_log
import i18n
import ui
from core import migration
from i18n import t
from windows.main_window import MTGAEventApp
from windows.system import lock_instance, set_windows_app_id


def prepare_data():
    """Make sure only one copy is running; the first time, copy the data of the versions up to 2.4.
    Return (lock, None) or (None, message) if the app cannot start."""
    if migration.is_needed():
        i18n.use_saved_language(os.path.join(migration.OLD_DATA_DIR, "config.json"))
        # An old version still open could be writing: its files are copied only if they are free
        old_lock = lock_instance(migration.OLD_DATA_DIR)
        if old_lock is None:
            return None, t("already_open")
        try:
            migration.copy_old_data()
        except OSError as e:
            return None, t("migration_failed", e=e, path=migration.OLD_DATA_DIR)
        finally:
            old_lock.close()
    lock = lock_instance()
    return lock, None if lock else t("already_open")


def show_fatal_error(error):
    messagebox.showerror(t("app_title"), t("fatal_error", e=error, path=error_log.ERROR_FILE))


if __name__ == "__main__":
    error_log.start(show_fatal_error)
    sys.setswitchinterval(0.001)  # the computing threads give way to the animations right away
    set_windows_app_id()
    ui.enable_dpi()
    root = tk.Tk(className="MTGA Event Manager")
    lock, problem = prepare_data()
    if lock is None:
        root.withdraw()
        messagebox.showinfo(t("app_title"), problem)
        sys.exit()
    app = MTGAEventApp(root)
    root.mainloop()
