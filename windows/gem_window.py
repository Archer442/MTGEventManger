"""Gems spent or received outside the events, entered by hand."""
import tkinter as tk

import settings
import ui
from i18n import t
from ui import Theme, font, px
from windows.log_sync import DATA_LOCK


class GemWindowMixin:
    """Part of the main window: the window that changes the gem balance."""

    MAX_GEMS = 1_000_000

    def _open_gem_window(self):
        window = ui.Window(self.root, self.anim, t("gems_title"), background=Theme.CARD)
        window.resizable(False, False)
        body = tk.Frame(window, bg=Theme.CARD, padx=px(26), pady=px(22))
        body.pack(fill=tk.BOTH, expand=True)

        tk.Label(body, text=t("gems_title"), bg=Theme.CARD, fg=Theme.TEXT, font=font(18, True), padx=0).pack(anchor="w")
        balance_label = tk.Label(body, bg=Theme.CARD, fg=Theme.GEM, font=font(14, True), padx=0)
        balance_label.pack(anchor="w", pady=(px(4), 0))
        tk.Label(
            body, text=t("gems_note"), bg=Theme.CARD, fg=Theme.TEXT_3, font=font(12), padx=0,
            justify="left", wraplength=px(480)
        ).pack(anchor="w", pady=(px(4), px(14)))

        # --- Gems of the next runs ---
        event = self.manager.event_type.key

        def keep_aside(enabled):
            with DATA_LOCK:  # the log import reads this choice for every run it saves
                others = [k for k in self.manager.events_kept_aside() if k != event]
                settings.save(aside_events=others + [event] if enabled else others)

        ui.Switch(
            body, self.anim, t("gems_auto_aside", event=self._event_name()),
            event in self.manager.events_kept_aside(), keep_aside
        ).pack(anchor="w", pady=(0, px(14)))

        # --- New movement ---
        direction_sel = ui.SegmentedControl(
            body, self.anim, [("out", t("gems_out")), ("in", t("gems_in"))], "out",
            background=Theme.CARD, width=120, colors={"out": Theme.RED, "in": Theme.GREEN})
        direction_sel.pack(anchor="w")

        fields = tk.Frame(body, bg=Theme.CARD)
        fields.pack(fill=tk.X, pady=(px(12), px(16)))
        amount_var, note_var = tk.StringVar(window), tk.StringVar(window)
        for column, (text, variable, width) in enumerate(
                ((t("gems_amount"), amount_var, 110), (t("gems_detail"), note_var, 240))):
            tk.Label(fields, text=text, bg=Theme.CARD, fg=Theme.TEXT_2, font=font(13), padx=0).grid(
                row=0, column=column, sticky="w", padx=(0, px(10)), pady=(0, px(6)))
            field = ui.TextField(fields, self.anim, variable, width, Theme.CARD, align="left", bold=column == 0)
            field.grid(row=1, column=column, sticky="w", padx=(0, px(10)))
            if column == 0:
                amount_field = field

        # --- Recorded movements ---
        table = ui.Table(
            body, self.anim, [
                (t("col_date"), 1.0, "w", "text"),
                (t("gems_col_note"), 2.9, "w", "text"),
                (t("col_gems"), 0.9, "e", "text"),
            ], empty=t("gems_empty"), on_change=lambda i: delete_btn.set_options(enabled=i is not None),
            on_delete=lambda: delete())
        table.configure(width=px(490), height=px(200))
        table.pack(fill=tk.X)
        footer = tk.Frame(body, bg=Theme.CARD)
        footer.pack(fill=tk.X, pady=(px(12), 0))
        ui.Button(footer, self.anim, t("btn_close"), window.close, background=Theme.CARD).pack(side=tk.RIGHT)
        delete_btn = ui.Button(footer, self.anim, t("btn_delete"), lambda: delete(), style="danger", background=Theme.CARD)
        delete_btn.pack(side=tk.LEFT)
        movements = []

        def refresh():
            with DATA_LOCK:
                movements[:] = reversed(self.manager.read_gem_movements())
            self.refresh_ui(keep_selection=True)
            balance_label.configure(text=t("gems_balance", n=ui.format_number(self.gem_balance)))
            table.set_rows([{"v": 0, "s": 0, "cells": [
                (m["date"], Theme.TEXT),
                (m["note"] or "–", Theme.TEXT_2 if m["note"] else Theme.TEXT_3),
                (self._signed(m["amount"]), Theme.GREEN if m["amount"] > 0 else Theme.RED),
            ]} for m in movements])

        def change(action, *args):
            """Write the file and show the new balance. Return False if the file cannot be written."""
            try:
                with DATA_LOCK:
                    action(*args)
            except OSError as error:
                self._show_popup(window, t("save_error_title"), str(error), kind="error")
                return False
            refresh()
            return True

        def record(_event=None):
            if window.closing:
                return
            digits = "".join(amount_var.get().split()).replace(".", "").replace(",", "")
            gems = int(digits) if digits.isdecimal() and len(digits) < 9 else 0
            if not 1 <= gems <= self.MAX_GEMS:
                self._show_popup(window, t("gems_err_title"), t("gems_err_msg"), kind="warning")
                return
            amount = gems if direction_sel.value == "in" else -gems
            if change(self.manager.add_gem_movement, amount, note_var.get()):
                amount_var.set("")
                note_var.set("")

        def delete():
            if table.selected is not None and not window.closing:
                change(self.manager.delete_gem_movement, movements[table.selected]["index"])

        ui.Button(
            fields, self.anim, t("gems_record"), record, style="primary", background=Theme.CARD
        ).grid(row=1, column=2, sticky="w")
        window.bind("<Return>", record)
        refresh()
        window.open(amount_field.entry)
