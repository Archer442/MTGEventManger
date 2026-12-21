"""Things that depend on the operating system."""
import ctypes
import os
import subprocess
import sys

from core.manager import EventManager


def set_windows_app_id():
    """Separate the app from python.exe so that Windows shows the custom icon in the taskbar."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("mtga.standard.event.manager.1")
    except Exception:
        pass


def open_external(destination):
    """Open a folder or a web address with the system's default program."""
    if sys.platform == "win32":
        os.startfile(destination)
        return
    # PyInstaller changes LD_LIBRARY_PATH: system programs must be started with the original one
    env = dict(os.environ)
    original = env.pop("LD_LIBRARY_PATH_ORIG", None)
    if getattr(sys, "frozen", False):
        env.pop("LD_LIBRARY_PATH", None)
        if original:
            env["LD_LIBRARY_PATH"] = original
    subprocess.Popen(["xdg-open", destination], env=env, start_new_session=True)


def lock_instance():
    """Only one copy per data folder: two copies would import every run twice.
    Return the locked file (to be kept open) or None if the app is already running."""
    os.makedirs(EventManager.DATA_DIR, exist_ok=True)
    f = open(os.path.join(EventManager.DATA_DIR, "app.lock"), "a")
    try:
        if sys.platform == "win32":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f
