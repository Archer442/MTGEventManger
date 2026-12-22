"""Numbers, colors and words shared by all the windows."""
import i18n
from i18n import t
from ui import Theme


class FormattingMixin:
    """Part of the main window: how values are written and colored."""

    # Color of each economic outcome (see Economy.event_balance)
    OUTCOME_COLORS = {
        "loss": Theme.RED,
        "partial": Theme.ORANGE,
        "profit": Theme.GREEN,
        "max": Theme.TROPHY,
    }

    def _event_name(self, key=None):
        """Name of a type of event (default: the one being shown)."""
        return t("event_" + (key or self.manager.event_type.key))

    def _entry_text(self, method):
        event_type = self.manager.event_type
        if method == "gemme":
            return t("entry_gems", n=self._num(event_type.gem_cost))
        return t("entry_gold", n=self._num(event_type.gold_cost))

    @staticmethod
    def _shorten(text, maximum):
        return text if len(text) <= maximum else text[:maximum - 1].rstrip() + "…"

    @staticmethod
    def _num(n):
        """Number with the thousands separator of the active language (2.500 / 2,500)."""
        text = f"{abs(int(n)):,}"
        return text if i18n.language() == "en" else text.replace(",", ".")

    @staticmethod
    def _dec(x):
        """Number with at most one decimal, without a trailing ",0" (4 / 4,5)."""
        text = f"{x:.1f}".rstrip("0").rstrip(".")
        return text if i18n.language() == "en" else text.replace(".", ",")

    @staticmethod
    def _pct(x):
        """Percentage with exactly one decimal, for the figures in a column or in a ring (56.0% / 56,0%)."""
        text = f"{x:.1f}%"
        return text if i18n.language() == "en" else text.replace(".", ",")

    @classmethod
    def _wr(cls, x):
        return f"{cls._dec(x)}%"

    @classmethod
    def _signed(cls, n):
        return f"+{cls._num(n)}" if n > 0 else (f"−{cls._num(n)}" if n < 0 else "0")

    @classmethod
    def _signed_dec(cls, x):
        """Like _signed, with at most one decimal."""
        return ("+" if x > 0 else ("−" if x < 0 else "")) + cls._dec(abs(x))

    @staticmethod
    def _wr_color(wr, threshold):
        """Green from the break-even threshold up, orange just below it, red further down."""
        return Theme.GREEN if wr >= threshold else (Theme.ORANGE if wr >= threshold - 2 else Theme.RED)

    def _packs_text(self, n):
        return f"{n} {t('pack') if n == 1 else t('packs')}"

    @staticmethod
    def _balance_word(b):
        """Economic outcome in one word, for the Balance column (the numbers are in the "?")."""
        if b["outcome"] == "partial" and b["net_eq"] == 0:
            return t("bal_even")
        return t("bal_" + b["outcome"])

    def _balance_title(self, b):
        if b["outcome"] == "partial" and b["net_eq"] == 0:
            return t("ex_h_even")
        title = t("ex_h_" + b["outcome"])
        return f"★  {title}" if b["outcome"] == "max" else title

    def _table_row(self, first_cell, wins, losses, method, deck=None, date=None, uncertain=False, aside=False):
        """History row: the color comes from the economic balance, not from the number of wins alone."""
        b = self.manager.economy.event_balance(wins, method, date)
        entry = self._entry_text(b["method"])
        color = self.OUTCOME_COLORS[b["outcome"]]

        def reward(value, reward_color):
            return (f"+{value}", reward_color) if value else ("–", Theme.TEXT_3)

        maximum = b["outcome"] == "max"
        cells = [
            (first_cell, Theme.TEXT),
            (f"{wins} – {losses}  ★", Theme.TROPHY) if maximum else (f"{wins} – {losses}", Theme.TEXT),
            (self._balance_word(b), color),
            (entry + "  ?", Theme.ORANGE) if uncertain else (entry, Theme.TEXT_2),
            reward(b["gems"], Theme.TEXT_3 if aside else Theme.GEM),
            reward(b["packs"], Theme.PACK),
            reward(b["pip"], Theme.PIP),
        ]
        if deck is not None:
            cells.insert(3, (deck, Theme.TEXT) if deck else ("–", Theme.TEXT_3))
        return {"v": wins, "s": losses, "color": color, "cells": cells, "checked": aside}
