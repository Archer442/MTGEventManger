"""Errors and crashes, saved in app_files/errors.log. The file stays on this PC: nothing is sent anywhere."""
import faulthandler
import os
import platform
import sys
import threading
import traceback
from datetime import datetime

import paths
import version

ERROR_FILE = os.path.join(paths.APP_FILES_DIR, "errors.log")
MAX_SIZE = 200_000  # above this size, only the most recent half is kept

_lock = threading.Lock()
_last_error = None
_crash_file = None


def _write(text):
    os.makedirs(os.path.dirname(ERROR_FILE), exist_ok=True)
    with open(ERROR_FILE, "a", encoding="utf-8", errors="backslashreplace") as f:
        f.write(text)


def _trim():
    if os.path.exists(ERROR_FILE) and os.path.getsize(ERROR_FILE) > MAX_SIZE:
        with open(ERROR_FILE, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
        paths.write_file(ERROR_FILE, text[-MAX_SIZE // 2:])


def record(error, where):
    """Save an error with its traceback. Never raises.
    Return False if it is the same as the previous one, which is written only once."""
    global _last_error
    try:
        details = "".join(traceback.format_exception(type(error), error, error.__traceback__))
        with _lock:
            if details == _last_error:
                return False
            _last_error = details
            _write(f"\n[{datetime.now():%d/%m/%Y %H:%M:%S}] ERROR in {where}\n{details}")
    except Exception:
        pass  # disk full or folder not writable: the app goes on
    return True


def start(on_fatal):
    """Record every error nobody handled; on_fatal(error) tells the user that the app cannot go on."""
    global _crash_file

    def fatal(kind, error, trace):
        if issubclass(kind, KeyboardInterrupt):  # stopped from the terminal or from the IDE: not an error
            return
        record(error.with_traceback(trace), "the main program")
        on_fatal(error)

    def in_thread(args):
        if args.exc_value is not None:
            record(args.exc_value, f"thread {args.thread.name if args.thread else '?'}")

    sys.excepthook = fatal
    threading.excepthook = in_thread
    try:
        _trim()
        # This line dates the crashes of Python itself, which are written below it without a date
        _write(f"\n[{datetime.now():%d/%m/%Y %H:%M:%S}] Started v{version.VERSION}, "
               f"{platform.platform()}, Python {platform.python_version()}\n")
        _crash_file = open(ERROR_FILE, "a", encoding="utf-8")
        faulthandler.enable(_crash_file)
    except (OSError, ValueError, RuntimeError):
        pass
