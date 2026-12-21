"""Entry point: python app.py"""
import sys
import tkinter as tk
from tkinter import messagebox

import ui
from i18n import t
from windows.main_window import MTGAEventApp
from windows.system import lock_instance, set_windows_app_id

if __name__ == "__main__":
    sys.setswitchinterval(0.001)  # the computing threads give way to the animations right away
    set_windows_app_id()
    ui.enable_dpi()
    root = tk.Tk(className="MTGA Event Manager")
    lock = lock_instance()
    if lock is None:
        root.withdraw()
        messagebox.showinfo(t("app_title"), t("already_open"))
        sys.exit()
    app = MTGAEventApp(root)
    root.mainloop()
