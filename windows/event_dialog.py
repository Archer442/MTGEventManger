"""Messages and the window that records or edits a run."""
import tkinter as tk
from datetime import datetime

import ui
from core.dates import parse_date
from i18n import t
from ui import Theme, font, px
from windows.log_sync import DATA_LOCK


class EventDialogMixin:
    """Part of the main window: messages and event form."""

    def _show_popup(self, parent, title, message, kind="info", ask_confirm=False, confirm_text=None):
        """Message centered on the parent window. Return True if confirmed."""
        response = {"value": False}
        popup = ui.Window(parent, self.anim, title, background=Theme.CARD)
        popup.resizable(False, False)

        body = tk.Frame(popup, bg=Theme.CARD, padx=px(24), pady=px(20))
        body.pack(fill=tk.BOTH, expand=True)
        color = {"error": Theme.RED, "warning": Theme.GOLD}.get(kind, Theme.GEM)
        tk.Label(body, text=title, bg=Theme.CARD, fg=color, font=font(16, True), padx=0).pack(anchor="w")
        tk.Label(
            body, text=message, bg=Theme.CARD, fg=Theme.TEXT, font=font(13),
            justify="left", wraplength=px(400), padx=0
        ).pack(anchor="w", pady=(px(8), px(20)))

        def respond(value):
            if not popup.closing:
                response["value"] = value
                popup.close()

        strip = tk.Frame(body, bg=Theme.CARD)
        strip.pack(anchor="e")
        if ask_confirm:
            ui.Button(
                strip, self.anim, t("btn_cancel"), lambda: respond(False), background=Theme.CARD
            ).pack(side=tk.LEFT, padx=(0, px(8)))
        btn_ok = ui.Button(
            strip, self.anim, (confirm_text or t("btn_ok")) if ask_confirm else t("btn_ok"),
            lambda: respond(True),
            style="danger" if ask_confirm and kind == "error" else "primary", background=Theme.CARD
        )
        btn_ok.pack(side=tk.LEFT)

        popup.bind("<Return>", lambda _e: respond(True))
        popup.open(btn_ok)
        parent.wait_window(popup)
        return response["value"]

    def _open_event_dialog(self, event_to_edit=None):
        """Record or edit a run: choose with a click or with the number keys and Tab."""
        is_edit = event_to_edit is not None
        title = t("dlg_edit") if is_edit else t("dlg_new")
        dialog = ui.Window(self.root, self.anim, title, background=Theme.CARD)
        dialog.resizable(False, False)
        body = tk.Frame(dialog, bg=Theme.CARD, padx=px(26), pady=px(22))
        body.pack(fill=tk.BOTH, expand=True)

        def label(text, above=0):
            tk.Label(
                body, text=text, bg=Theme.CARD, fg=Theme.TEXT_2, font=font(13), padx=0
            ).pack(anchor="w", pady=(px(above), px(6)))

        tk.Label(body, text=title, bg=Theme.CARD, fg=Theme.TEXT, font=font(18, True), padx=0).pack(anchor="w")
        # Which event the run goes to: the one chosen in the main window
        tk.Label(body, text=self._event_name(), bg=Theme.CARD, fg=Theme.TEXT_2, font=font(13), padx=0).pack(
            anchor="w", pady=(px(2), px(14)))

        max_wins, max_losses = self.manager.event_type.max_wins, self.manager.event_type.max_losses

        def impossible_losses(v):
            if v is None:
                return ()
            return (max_losses,) if v == max_wins else tuple(range(max_losses))

        def change_wins(v):
            s = losses_sel.value
            if v < max_wins:
                s = max_losses
            elif s == max_losses:
                s = None
            losses_sel.set_value(s, disabled=impossible_losses(v))
            refresh_reward()

        def change_losses(s):
            if s < max_losses and wins_sel.value is None:
                wins_sel.set_value(max_wins)
                losses_sel.set_value(s, disabled=impossible_losses(max_wins))
            refresh_reward()

        v0 = event_to_edit["wins"] if is_edit else None
        s0 = event_to_edit["losses"] if is_edit else None
        if is_edit:
            default_method = event_to_edit["method"]
        else:
            default_method = "gemme" if self.gem_balance >= self.manager.event_type.gem_cost else "oro"

        def win_colors(method):
            """Each number of wins takes the color of its balance with the chosen currency."""
            return {i: self.OUTCOME_COLORS[self.manager.economy.event_balance(i, method)["outcome"]]
                    for i in range(max_wins + 1)}

        label(t("dlg_wins"))
        wins_sel = ui.SegmentedControl(
            body, self.anim, [(i, str(i)) for i in range(max_wins + 1)], v0, change_wins,
            background=Theme.CARD, width=44, height=44, size=16, digits=True,
            colors=win_colors(default_method)
        )
        wins_sel.pack(anchor="w")
        label(t("dlg_losses"), 14)
        losses_sel = ui.SegmentedControl(
            body, self.anim, [(i, str(i)) for i in range(max_losses + 1)], s0, change_losses,
            background=Theme.CARD, width=44, height=44, size=16, digits=True
        )
        losses_sel.set_value(s0, disabled=impossible_losses(v0))
        losses_sel.pack(anchor="w")

        def change_method(method):
            wins_sel._colors = win_colors(method)
            wins_sel._draw()
            refresh_reward()

        label(t("dlg_entry"), 14)
        method_sel = ui.SegmentedControl(
            body, self.anim, [(m, self._entry_text(m)) for m in ("oro", "gemme")], default_method,
            change_method, background=Theme.CARD, width=130, colors={"oro": Theme.GOLD, "gemme": Theme.GEM}
        )
        method_sel.pack(anchor="w")

        label(t("dlg_date"), 14)
        today = datetime.now().strftime("%d/%m/%Y")
        date_var = tk.StringVar(dialog, value=event_to_edit["date"] if is_edit else today)
        ui.TextField(body, self.anim, date_var, 130, Theme.CARD, align="left", bold=False).pack(anchor="w")

        # Deck: for a new run, suggest the last deck used
        if is_edit:
            initial_deck = event_to_edit.get("deck", "")
        else:
            initial_deck = next((e["deck"] for e in self.events if e.get("deck")), "")
        label(t("dlg_deck"), 14)
        deck_var = tk.StringVar(dialog, value=initial_deck)
        ui.TextField(
            body, self.anim, deck_var, 8 * 44 + 6, Theme.CARD, align="left", bold=False
        ).pack(anchor="w")

        reward_label = tk.Label(body, bg=Theme.CARD, font=font(13), padx=0)
        reward_label.pack(anchor="w", pady=(px(18), 0))
        balance_label = tk.Label(body, bg=Theme.CARD, font=font(13, True), padx=0)
        balance_label.pack(anchor="w", pady=(px(2), 0))
        outcome_label = tk.Label(body, bg=Theme.CARD, font=font(12), fg=Theme.TEXT_2, padx=0)
        outcome_label.pack(anchor="w", pady=(0, px(18)))

        def refresh_reward():
            if wins_sel.value is None:
                reward_label.configure(text=t("dlg_reward_empty"), fg=Theme.TEXT_3)
                balance_label.configure(text="")
                outcome_label.configure(text="")
                return
            b = self.manager.economy.event_balance(wins_sel.value, method_sel.value, date_var.get().strip())
            parts = [f"{b['gems']} {t('dlg_gems')}"]
            if b["packs"]:
                parts.append(self._packs_text(b["packs"]))
            if b["pip"]:
                parts.append(f"{b['pip']} {t('dlg_pip')}")
            reward_label.configure(text=t("dlg_reward", parts=", ".join(parts)), fg=Theme.TEXT)
            color = self.OUTCOME_COLORS[b["outcome"]]
            balance_label.configure(text=t("dlg_balance", s=self._balance_word(b)), fg=color)
            # For a plain loss it would only repeat the word above
            outcome_label.configure(text="" if b["outcome"] == "loss" else self._balance_title(b), fg=color)

        def save(_event=None):
            if dialog.closing:
                return
            v, s, method = wins_sel.value, losses_sel.value, method_sel.value
            if v is None or s is None:
                self._show_popup(
                    dialog, t("dlg_incomplete_title"), t("dlg_incomplete_msg"), kind="warning")
                return
            day = parse_date(date_var.get().strip())
            if day is None or day.year < 2000 or day > datetime.now():
                self._show_popup(dialog, t("dlg_date_title"), t("dlg_date_msg"), kind="warning")
                return
            date = day.strftime("%d/%m/%Y")
            if not is_edit and method == "gemme" and self.gem_balance < self.manager.event_type.gem_cost:
                if not self._show_popup(
                    dialog, t("dlg_balance_title"),
                    t("dlg_balance_msg", g=ui.format_number(self.gem_balance), c=self._num(self.manager.event_type.gem_cost)),
                    kind="warning", ask_confirm=True, confirm_text=t("btn_record")
                ):
                    return

            deck = deck_var.get()
            try:
                with DATA_LOCK:
                    if is_edit:
                        position = self.manager.update_event(
                            event_to_edit["file"], event_to_edit["index"], v, s, method,
                            deck=deck, date=date)
                    else:
                        position = self.manager.add_event(v, s, method, custom_date=date, deck=deck)
            except OSError as error:
                self._show_popup(dialog, t("save_error_title"), str(error), kind="error")
                return
            self.refresh_ui()
            index = self._event_index(position)  # None if the run is not in the month or deck being shown
            if index is not None:
                self.table.highlight(index)
            self.toast.show(t("toast_edited") if is_edit else t("toast_saved"))
            dialog.close()

        strip = tk.Frame(body, bg=Theme.CARD)
        strip.pack(fill=tk.X)
        ui.Button(
            strip, self.anim, t("btn_save_edit") if is_edit else t("btn_save_new"), save,
            style="primary", background=Theme.CARD
        ).pack(side=tk.RIGHT)
        ui.Button(strip, self.anim, t("btn_cancel"), dialog.close, background=Theme.CARD).pack(side=tk.RIGHT, padx=px(8))

        refresh_reward()
        dialog.bind("<Return>", save)
        dialog.open(wins_sel)
