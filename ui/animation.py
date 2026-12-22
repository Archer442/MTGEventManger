"""Animations, background work and mouse wheel."""
import ctypes
import gc
import queue
import sys
import threading
import time
import tkinter as tk


def linear(t):
    return t


def ease_out_cubic(t):
    return 1 - (1 - t) ** 3


def ease_out_quint(t):
    return 1 - (1 - t) ** 5


def _windows_animations_enabled():
    """Respect the 'Animation effects' accessibility setting of Windows."""
    try:
        enabled = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)
        return bool(enabled.value)
    except Exception:
        return True


class Animator:
    """A single ~60 fps loop for all the animations; it uses nothing when idle."""

    def __init__(self, root):
        self.root = root
        self.reduced = not _windows_animations_enabled()
        self._active = {}
        self._queued = False

    def start(self, key, duration, step, ease=ease_out_cubic, on_end=None, delay=0):
        """Animate step(0..1) for `duration` ms. A new animation with the same key replaces the old one."""
        if self.reduced:
            step(1.0)
            if on_end:
                on_end()
            return
        start = time.perf_counter() + delay / 1000
        self._active[key] = (start, max(0.001, duration / 1000), step, ease, on_end)
        if not self._queued:
            self._queued = True
            self.root.after(1, self._tick)

    def stop(self, key):
        self._active.pop(key, None)

    def _tick(self):
        self._queued = False
        tick_start = time.perf_counter()
        for key, anim in list(self._active.items()):
            if self._active.get(key) is not anim:
                continue
            start, duration, step, ease, on_end = anim
            t = (time.perf_counter() - start) / duration
            if t < 0:
                continue
            try:
                step(ease(min(1.0, t)))
            except tk.TclError:
                # The widget was closed while it was being animated
                if self._active.get(key) is anim:
                    del self._active[key]
                continue
            except Exception:
                self._active.pop(key, None)  # without this, the same error would come back at every frame
                self.root.report_callback_exception(*sys.exc_info())
                continue
            if t >= 1 and self._active.get(key) is anim:
                del self._active[key]
                if on_end:
                    on_end()
        if self._active and not self._queued:
            self._queued = True
            spent = (time.perf_counter() - tick_start) * 1000
            self.root.after(max(1, int(15 - spent)), self._tick)


def collect_garbage_in_ui_thread(root):
    """Delete the closed windows only from the UI thread.

    Python can do it from any thread, but tkinter then waits for the UI: if that thread holds the
    data lock and the UI is waiting for it, the app freezes for good.
    """
    gc.disable()

    def collect():
        gc.collect()
        root.after(10_000, collect)

    root.after(10_000, collect)


def run_in_background(widget, work, on_done, daemon=True):
    """Run work() in a thread and deliver (result, error) in the UI thread."""
    outbox = queue.Queue()

    def body():
        try:
            outbox.put((work(), None))
        except Exception as e:
            outbox.put((None, e))

    def poll():
        try:
            result, error = outbox.get_nowait()
        except queue.Empty:
            widget.after(25, poll)
            return
        on_done(result, error)

    threading.Thread(target=body, daemon=daemon).start()
    widget.after(25, poll)


def bind_wheel(widget, scroll):
    """Call scroll(notches), positive downwards. On Linux the wheel arrives as mouse buttons 4 and 5."""
    widget.bind("<MouseWheel>", lambda e: scroll(-e.delta / 120))
    if widget.tk.call("tk", "windowingsystem") == "x11":
        widget.bind("<Button-4>", lambda _e: scroll(-1))
        widget.bind("<Button-5>", lambda _e: scroll(1))
