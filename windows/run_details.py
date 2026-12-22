"""Explanation of a run's balance ("?" button)."""
import tkinter as tk

import ui
from i18n import t
from ui import Theme, font, px


class RunDetailsMixin:
    """Part of the main window: cost, rewards and balance of a single run."""

    def _balance_text(self, b, aside=False):
        """Explanation in words of a single run, built from the actual numbers."""
        g, cost, packs = b["gems"], b["cost_eq"], b["packs"]
        recovered = round(g / cost * 100)
        sentences = []
        if b["method"] == "gemme":
            sentences.append(t("ex_gems_received", c=self._num(cost), g=self._num(g)))
            if aside:
                sentences.append(t("ex_gems_aside", c=self._num(cost)))
            elif b["liquid_eq"] >= 0:
                sentences.append(t("ex_gems_surplus", a=self._num(b["liquid_eq"])))
            else:
                sentences.append(t("ex_gems_short", m=self._num(-b["liquid_eq"])))
        else:
            sentences.append(t("ex_gold_received_aside" if aside else "ex_gold_received",
                               o=self._num(b["gold_cost"]), c=self._num(cost), g=self._num(g)))
            if not aside:
                sentences.append(t("ex_gold_enough" if g >= self.manager.event_type.gem_cost else "ex_gold_not_enough",
                                   c=self._num(self.manager.event_type.gem_cost)))
            if b["liquid_eq"] >= 0:
                sentences.append(t("ex_gold_even", g=self._num(g), o=self._num(b["gold_cost"])))
            else:
                missing = -b["liquid_eq"]
                sentences.append(t("ex_gold_short", p=recovered, m=self._num(missing), g=self._num(g), c=self._num(cost),
                               mh=self._num(missing * self.manager.event_type.gold_cost // cost)))

        net = b["net_eq"]
        if packs:
            key = "ex_packs_positive" if net > 0 else ("ex_packs_even" if net == 0 else "ex_packs_negative")
            sentences.append(t(key, packs=self._packs_text(packs), v=self._num(b["packs_value_eq"]),
                           n=self._num(net)))
            if b["liquid_eq"] < 0:
                sentences.append(t("ex_packs_note"))
        elif net < 0:
            sentences.append(t("ex_packs_none", n=self._num(net)))
        if b["pip"]:
            sentences.append(t("ex_pip", n=b["pip"]))
        return " ".join(sentences)

    def _explain_event(self, event, parent=None):
        """Window with the cost, the rewards and the two balances (spendable currency and with packs) of a run."""
        parent = parent or self.root
        b = self.manager.economy.event_balance(event["wins"], event["method"], event.get("date"))
        color = self.OUTCOME_COLORS[b["outcome"]]

        def sign_color(n):
            return Theme.GREEN if n > 0 else (Theme.ORANGE if n == 0 else Theme.RED)

        window = ui.Window(parent, self.anim, t("ex_title"), background=Theme.CARD)
        window.resizable(False, False)
        body = tk.Frame(window, bg=Theme.CARD, padx=px(26), pady=px(22))
        body.pack(fill=tk.BOTH, expand=True)
        width = px(470)

        tk.Label(body, text=t("ex_title"), bg=Theme.CARD, fg=Theme.TEXT, font=font(18, True),
                 padx=0).pack(anchor="w")
        details = [f"{event['wins']} – {event['losses']}", event.get("date", "")]
        if event.get("deck"):
            details.append(event["deck"])
        tk.Label(body, text="  ·  ".join(d for d in details if d), bg=Theme.CARD, fg=Theme.TEXT_2,
                 font=font(13), padx=0).pack(anchor="w", pady=(px(2), px(12)))
        tk.Label(body, text=self._balance_title(b), bg=Theme.CARD, fg=color, font=font(15, True),
                 padx=0).pack(anchor="w", pady=(0, px(10)))

        grid = tk.Frame(body, bg=Theme.CARD)
        grid.pack(fill=tk.X)
        grid.columnconfigure(1, weight=1)
        row = [0]

        def section(title):
            tk.Label(grid, text=title.upper(), bg=Theme.CARD, fg=Theme.TEXT_3, font=font(11, True),
                     padx=0).grid(row=row[0], column=0, columnspan=2, sticky="w",
                                  pady=(px(10) if row[0] else 0, px(3)))
            row[0] += 1

        def entry(label, value, value_color=Theme.TEXT):
            tk.Label(grid, text=label, bg=Theme.CARD, fg=Theme.TEXT_2, font=font(13),
                     padx=0).grid(row=row[0], column=0, sticky="w", pady=px(1))
            tk.Label(grid, text=value, bg=Theme.CARD, fg=value_color, font=font(13, True),
                     padx=0).grid(row=row[0], column=1, sticky="e", padx=(px(24), 0), pady=px(1))
            row[0] += 1

        section(t("ex_spent"))
        if b["method"] == "gemme":
            entry(t("ex_entry"), t("ex_entry_gems", g=self._num(b["gem_cost"])), Theme.GEM)
        else:
            entry(t("ex_entry"), t("ex_entry_gold", o=self._num(b["gold_cost"]), g=self._num(b["cost_eq"])),
                 Theme.GOLD)

        section(t("ex_received"))
        entry(t("ex_gems"), t("ex_value_gems", g=self._num(b["gems"])), Theme.GEM)
        if b["packs"]:
            entry(t("ex_packs"), t("ex_value_packs", packs=self._packs_text(b["packs"]),
                                  v=self._num(b["packs_value_eq"])), Theme.PACK)
        else:
            entry(t("ex_packs"), t("ex_none"), Theme.TEXT_3)
        if b["pip"]:
            entry(t("ex_pip_label"), t("ex_value_pip", n=b["pip"]), Theme.PIP)
        else:
            entry(t("ex_pip_label"), t("ex_none_pip"), Theme.TEXT_3)

        section(t("ex_balance"))
        recovered = round(b["gems"] / b["cost_eq"] * 100)
        if b["method"] == "oro":
            entry(t("ex_flow"), t("ex_flow_value", o=self._num(b["gold_cost"]), g=self._num(b["gems"])), Theme.TEXT)
        entry(t("ex_liquid"), t("ex_liquid_gems" if b["method"] == "gemme" else "ex_liquid_eq",
                                s=self._signed(b["liquid_eq"]), p=recovered),
             sign_color(b["liquid_eq"]))
        entry(t("ex_net"), t("ex_net_value", s=self._signed(b["net_eq"])), sign_color(b["net_eq"]))

        tk.Label(body, text=self._balance_text(b, event.get("aside", False)), bg=Theme.CARD, fg=Theme.TEXT, font=font(13),
                 justify="left", wraplength=width, padx=0).pack(anchor="w", pady=(px(16), px(10)))
        tk.Label(body, text=t("ex_note"), bg=Theme.CARD, fg=Theme.TEXT_3, font=font(11),
                 justify="left", wraplength=width, padx=0).pack(anchor="w", pady=(0, px(16)))

        btn = ui.Button(body, self.anim, t("btn_ok"), window.close, style="primary", background=Theme.CARD)
        btn.pack(anchor="e")
        window.bind("<Return>", lambda _e: window.close())
        window.open(btn)
