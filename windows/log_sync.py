"""Import from the MTGA log, automatic and manual."""
import threading

import error_log
import settings
import ui
from core.manager import EventManager
from i18n import t
from ui import Theme


# Stops the log import and the UI from writing to the event files at the same time
DATA_LOCK = threading.Lock()


class LogReader(EventManager):
    """Separate manager that parses Player.log in a thread, so the window does not freeze."""

    def add_event(self, *args, **kwargs):
        with DATA_LOCK:
            return super().add_event(*args, **kwargs)

    def _reload_active_view(self):
        """The UI reloads the totals on its own manager."""


class LogSyncMixin:
    """Part of the main window: reads the log in the background and shows what was imported."""

    def _set_auto_log(self, enabled):
        self.auto_log_on = enabled
        settings.save(auto_log=enabled)
        if self._log_timer:
            self.root.after_cancel(self._log_timer)
            self._log_timer = None
        if enabled:
            self._auto_log_tick(first_run=True)

    def _auto_log_tick(self, first_run=False):
        """Quietly check every 5 seconds whether the MTGA log has new finished runs."""
        self._log_timer = None
        if not self.auto_log_on:
            return
        self._read_log(new_only=not first_run, on_done=self._auto_log_done)
        self._log_timer = self.root.after(5000, self._auto_log_tick)

    def _auto_log_done(self, result):
        error = result["message"] if result["status"] == "error" else None
        if error and error != self._last_log_error:  # the check runs every 5 s: one notice per error is enough
            self.toast.show(t("toast_log_error", error=self._shorten(error, 80)), Theme.RED)
        self._last_log_error = error
        if result["status"] == "logs_disabled":
            self.toast.show(t("toast_logs_disabled"), Theme.ORANGE, duration=12000)
        if result["imported"] > 0:
            self._notify_imported(result)

    def _notify_imported(self, result):
        uncertain_count = sum(d["uncertain"] for d in result["details"])
        if uncertain_count:
            self.toast.show(t("toast_uncertain", n=result["imported"], i=uncertain_count), Theme.ORANGE)
        else:
            # The runs may belong to an event that is not the one being shown
            events = dict.fromkeys(d["event"] for d in result["details"])
            self.toast.show(t("toast_imported", n=result["imported"], events=", ".join(map(self._event_name, events))))

    def _import_log_manually(self):
        if self._manual_import_pending:
            return
        self._manual_import_pending = True
        self.import_btn.set_options(text=t("btn_reading_log"), enabled=False)
        self._start_manual_import()

    def _start_manual_import(self):
        if not self._read_log(new_only=False, on_done=self._manual_import_done):
            self.root.after(100, self._start_manual_import)

    def _manual_import_done(self, result):
        self._manual_import_pending = False
        self.import_btn.set_options(text=t("btn_import"), enabled=True)
        if result["status"] == "file_not_found":
            self._show_popup(
                self.root, t("popup_log_title"), t("log_not_found", path=EventManager.MTGA_LOG_PATH),
                kind="warning")
        elif result["status"] == "logs_disabled":
            self._show_popup(self.root, t("popup_log_title"), t("logs_disabled"), kind="warning")
        elif result["status"] == "error":
            self._show_popup(
                self.root, t("popup_log_error"), t("log_error", error=result["message"]), kind="error")
        elif result["imported"] > 0:
            self._notify_imported(result)
        else:
            self.toast.show(t("toast_no_runs"), Theme.GEM)

    def _read_log(self, new_only, on_done):
        """Read the log in a thread. Return False if a read is already in progress."""
        if self._reading_log:
            return False
        self._reading_log = True

        def finished(result, error):
            self._reading_log = False
            if error is not None:
                error_log.record(error, "the log import")
                result = {"status": "error", "imported": 0, "message": str(error)}
            # Even after an error: some runs may have been saved before it happened
            if result["imported"] > 0 or error is not None:
                with DATA_LOCK:
                    self.manager._reload_active_view()
                self.refresh_ui(keep_selection=True)
            on_done(result)

        ui.run_in_background(
            self.root,
            lambda: self.log_reader.sync_from_mtga_log(only_new=new_only),
            finished, daemon=False
        )
        return True
