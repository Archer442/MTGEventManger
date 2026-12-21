"""Statistics by deck."""
import tkinter as tk

import i18n
import ui
from i18n import t
from ui import Theme, font, px
from windows.log_sync import DATA_LOCK


class DeckSummaryMixin:
    """Part of the main window: the Decks window."""

    def _open_deck_summary(self):
        """Statistics by deck for the period being shown (month or lifetime)."""
        window = ui.Window(self.root, self.anim, t("decks_title"), modal=False)
        window.minsize(px(760), px(360))
        body = tk.Frame(window, bg=Theme.BACKGROUND, padx=px(20), pady=px(18))
        body.pack(fill=tk.BOTH, expand=True)

        view = "lifetime" if self.manager.mode == "lifetime" else self.manager.selected_month
        period = dict(self._view_options()).get(view, "")
        tk.Label(
            body, text=f"{t('decks_title')} · {period}", bg=Theme.BACKGROUND, fg=Theme.TEXT,
            font=font(18, True), padx=0
        ).pack(anchor="w")
        tk.Label(
            body, text=t("decks_note"), bg=Theme.BACKGROUND, fg=Theme.TEXT_3, font=font(12), padx=0,
            justify="left", wraplength=px(820)
        ).pack(anchor="w", pady=(px(4), px(12)))

        card = ui.Card(body, self.anim)
        card.pack(fill=tk.BOTH, expand=True)
        table = ui.Table(card, self.anim, [
            (t("col_deck"), 2.4, "w", "text"),
            (t("col_run"), 0.6, "e", "text"),
            (t("decks_matches"), 1.1, "e", "text"),
            (t("decks_wr"), 0.9, "e", "text"),
            (t("wr_events"), 1.0, "e", "text"),
            (t("col_packs"), 0.7, "e", "text"),
            (t("decks_vs_shop"), 0.9, "e", "text"),
            (t("col_gems"), 0.9, "e", "text"),
        ], empty=t("decks_empty"))
        table.pack(fill=tk.BOTH, expand=True, padx=px(6), pady=px(8))

        l_w, l_l = ("W", "L") if i18n.language() == "en" else ("V", "S")
        threshold = self.manager.simulator.breakeven_winrate()
        rows = []
        with DATA_LOCK:
            period_events = self.manager.get_event_history(filtered=False)  # all the decks, even with the filter active
        for g in self.manager.economy.deck_summary(period_events):
            wr_color = self._wr_color(g["wr"], threshold)
            vs = g["vs_shop"]
            rows.append({"v": 0, "s": 0, "cells": [
                (self._shorten(g["deck"], 34), Theme.TEXT) if g["deck"] else (t("decks_no_deck"), Theme.TEXT_3),
                (str(g["run"]), Theme.TEXT),
                (f"{g['wins']}{l_w} – {g['losses']}{l_l}", Theme.TEXT_2),
                (f"{g['wr']:.1f}%", wr_color),
                (f"{g['event_wr']:.1f}%", Theme.GREEN if g["event_wr"] >= 50 else Theme.RED),
                (str(g["packs"]), Theme.PACK),
                (self._signed_dec(vs), Theme.GREEN if vs > 0 else (Theme.GOLD if vs == 0 else Theme.RED)),
                (f"{'+' if g['net_gems'] > 0 else ''}{g['net_gems']}", Theme.GEM),
            ]})
        window.open(table, dimensions=(px(880), px(460)))
        table.set_rows(rows, cascade=True)
