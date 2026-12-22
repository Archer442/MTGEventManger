"""Simulator and table of the packs by win rate."""
import tkinter as tk

import ui
from i18n import t
from ui import Theme, font, px


class SimulatorWindowMixin:
    """Part of the main window: the simulator windows."""

    def _open_winrate_table(self, parent, current_wr=None):
        """Average packs per 10,000 gold for each win rate, against the shop: exact values, no simulation."""
        gold = 10000
        rows, shop, self_sustaining = self.manager.simulator.winrate_table(gold=gold)
        threshold = self.manager.simulator.breakeven_winrate()
        user_wr = round(current_wr) if current_wr is not None and 0 <= current_wr <= 100 else None

        window = ui.Window(parent, self.anim, t("wr_table_title"), background=Theme.CARD)
        window.resizable(False, False)
        inner = tk.Frame(window, bg=Theme.CARD, padx=px(26), pady=px(22))
        inner.pack(fill=tk.BOTH, expand=True)
        tk.Label(inner, text=t("wr_table_title"), bg=Theme.CARD, fg=Theme.TEXT, font=font(18, True),
                 padx=0).pack(anchor="w")
        tk.Label(inner, text=t("wr_table_subtitle", gold=self._num(gold), n=self._num(gold // self.manager.event_type.gold_cost),
                                 shop=self._dec(shop)),
                 bg=Theme.CARD, fg=Theme.TEXT_2, font=font(12), justify="left", wraplength=px(560),
                 padx=0).pack(anchor="w", pady=(px(4), px(14)))

        row_height, header = px(25), px(24)
        w = px(580)
        h = header + row_height * len(rows)
        canvas = tk.Canvas(inner, bg=Theme.CARD, width=w, height=h, highlightthickness=0, bd=0)
        canvas.pack(anchor="w")

        x_wr, x_packs, x_diff, x_bar, x_end = 0, px(120), px(200), px(220), w - px(96)
        for x, text, anchor in ((x_wr, t("wr_table_col_wr"), "w"), (x_packs, t("wr_table_col_packs"), "e"),
                                 (x_diff, t("wr_table_col_diff"), "e")):
            canvas.create_text(x, header // 2, text=text, anchor=anchor, font=font(11), fill=Theme.TEXT_3)
        canvas.create_line(0, header - px(2), w, header - px(2), fill=Theme.BORDER)

        negative = max(0.0, -min(d for _wr, _b, d in rows))
        positive = max(0.1, max(d for _wr, _b, d in rows))
        zero = x_bar + (x_end - x_bar) * negative / (negative + positive)
        scale = (x_end - x_bar) / (negative + positive)
        canvas.create_line(zero, header, zero, h, fill=Theme.BORDER)

        def sign(d):
            text = self._dec(abs(round(d, 1)))
            return ("+" if d > 0 else "−") + text if round(d, 1) != 0 else "0"

        for i, (wr, packs, diff) in enumerate(rows):
            y0 = header + i * row_height
            cy = y0 + row_height // 2
            highlight = wr == threshold or wr == user_wr
            if highlight:
                canvas.create_rectangle(0, y0 + px(1), w, y0 + row_height - px(1), fill="#1F2A3F", outline="")
            color = Theme.GREEN if diff > 0.05 else (Theme.RED if diff < -0.05 else Theme.ORANGE)
            canvas.create_text(x_wr + px(8), cy, text=f"{wr}%", anchor="w", font=font(12, highlight),
                             fill=Theme.TEXT)
            canvas.create_text(x_packs, cy, text=self._dec(round(packs, 1)), anchor="e", font=font(12),
                             fill=Theme.PACK)
            canvas.create_text(x_diff, cy, text=sign(diff), anchor="e", font=font(12, True), fill=color)
            length = max(px(2), abs(diff) * scale)
            x1, x2 = (zero, zero + length) if diff >= 0 else (zero - length, zero)
            canvas.create_rectangle(x1, cy - px(5), x2, cy + px(5), fill=color, outline="")
            labels = [t("wr_table_threshold")] if wr == threshold else []
            if wr == user_wr:
                labels.append(t("wr_table_you"))
            if labels:
                canvas.create_text(w - px(4), cy, text=" · ".join(labels), anchor="e", font=font(11),
                                 fill=Theme.GOLD if wr == user_wr else Theme.TEXT_2)

        notes = [t("wr_table_note")]
        if self_sustaining:
            notes.insert(0, t("wr_table_self_sustaining", p=self_sustaining))
        for i, text in enumerate(notes):
            tk.Label(inner, text=text, bg=Theme.CARD, fg=Theme.TEXT_2 if i == 0 and self_sustaining else Theme.TEXT_3,
                     font=font(12 if i == 0 and self_sustaining else 11), justify="left", wraplength=px(560),
                     padx=0).pack(anchor="w", pady=(px(14) if i == 0 else px(6), 0))

        ok = ui.Button(inner, self.anim, t("btn_ok"), window.close, style="primary", background=Theme.CARD)
        ok.pack(anchor="e", pady=(px(16), 0))
        window.bind("<Return>", lambda _e: window.close())
        window.bind("<Escape>", lambda _e: window.close())
        window.open(ok)

    def _open_simulation_dialog(self):
        """Monte Carlo simulator that automatically reinvests the gems."""
        sim = ui.Window(self.root, self.anim, t("sim_title", event=self._event_name()), modal=False)
        sim.minsize(px(880), px(560))
        body = tk.Frame(sim, bg=Theme.BACKGROUND, padx=px(20), pady=px(18))
        body.pack(fill=tk.BOTH, expand=True)

        controls = tk.Frame(body, bg=Theme.BACKGROUND)
        controls.pack(fill=tk.X, pady=(0, px(14)))
        amount_var = tk.StringVar(sim, value="")
        initial_wr = self.manager.match_winrate() if self.manager.total_events > 0 else 55.0
        wr_var = tk.StringVar(sim, value=str(initial_wr))

        def change_mode(mode):
            amount_var.set("")
            amount_field.entry.focus_set()

        mode_sel = ui.SegmentedControl(
            controls, self.anim, [("gold", t("sim_starting_gold")), ("events", t("sim_num_events"))], "gold", change_mode,
            width=112, colors={"gold": Theme.GOLD, "events": Theme.GEM}
        )
        mode_sel.pack(side=tk.LEFT)
        amount_field = ui.TextField(controls, self.anim, amount_var, 104, Theme.BACKGROUND)
        amount_field.pack(side=tk.LEFT, padx=(px(10), px(24)))
        tk.Label(
            controls, text=t("sim_wr_pct"), bg=Theme.BACKGROUND, fg=Theme.TEXT_2, font=font(13)
        ).pack(side=tk.LEFT, padx=(0, px(8)))
        ui.TextField(controls, self.anim, wr_var, 76, Theme.BACKGROUND).pack(side=tk.LEFT)

        strip = tk.Frame(body, bg=Theme.BACKGROUND)
        strip.pack(fill=tk.X, pady=(0, px(10)))
        tiles = self._create_tiles(strip, (
            ("packs", "packs", t("sim_packs"), Theme.PACK),
            ("gems", "gems", t("sim_gems_left"), Theme.GEM),
            ("pip", "pip", t("sim_pip"), Theme.PIP),
            ("gold", "gold", t("sim_gold_spent"), Theme.GOLD),
        ))

        # Summary: the answer in large (average of the simulations), a few figures below; the reasons are in the "?"
        threshold = self.manager.simulator.breakeven_winrate()
        summary = ui.Card(body, self.anim, height=px(146))
        summary.pack(fill=tk.X, pady=(0, px(10)))
        x0 = px(20)
        col_x = (x0, px(400))
        r_question = summary.create_text(x0, px(22), anchor="w", font=font(13), fill=Theme.TEXT_2,
                                          text=t("sim_question"))
        r_verdict = summary.create_text(x0, px(50), anchor="w", font=font(15), fill=Theme.TEXT_3,
                                           text=t("sim_intro"))
        r_average = summary.create_text(0, px(54), anchor="w", font=font(12), fill=Theme.TEXT_2, text="")
        r_range = summary.create_text(x0, px(77), anchor="w", font=font(12), fill=Theme.TEXT_2, text="")
        # Next to the range: average track wildcards (icon + number), to answer "how many do I get?"
        wc_icons = [ui.icon(kind, px(20), Theme.CARD) for kind in ("wc_rare", "wc_mythic")]
        r_wc = [(summary.create_image(0, px(77), image=img, anchor="w", state="hidden"),
                 summary.create_text(0, px(77), anchor="w", font=font(12, True), fill=color, text="", state="hidden"))
                for img, color in zip(wc_icons, ("#F2C75C", "#FF8A4C"))]
        r_line = summary.create_line(x0, px(96), x0, px(96), fill=Theme.BORDER)
        r_values = [summary.create_text(x, px(114), anchor="w", font=font(14, True), fill=Theme.TEXT, text="")
                    for x in col_x]
        r_labels = [summary.create_text(x, px(132), anchor="w", font=font(12), fill=Theme.TEXT_2, text="")
                       for x in col_x]
        r_gems = summary.create_text(0, px(132), anchor="w", font=font(12), fill=Theme.GEM, text="")
        r_help = (summary.create_oval(0, 0, 0, 0, outline="#3F4A60", width=max(1, px(1)), state="hidden",
                                         tags="sim_help"),
                   summary.create_text(0, 0, text="?", font=font(11, True), fill=Theme.TEXT_3, state="hidden",
                                         tags="sim_help"))

        def layout_summary(w, _h):
            summary.coords(r_line, x0, px(96), w - x0, px(96))
            cx, cy, r = w - px(26), px(24), px(10)
            summary.coords(r_help[0], cx - r, cy - r, cx + r, cy + r)
            summary.coords(r_help[1], cx, cy)

        def place_after(item, after, space):
            """Place `item` right after the text `after`."""
            bbox = summary.bbox(after)
            if bbox:
                summary.coords(item, bbox[2] + space, summary.coords(item)[1])

        summary.layout = layout_summary
        summary.tag_bind("sim_help", "<Enter>", lambda _e: (
            summary.configure(cursor="hand2"),
            summary.itemconfigure(r_help[0], outline=Theme.TEXT_2, fill=Theme.CONTROL_HOVER),
            summary.itemconfigure(r_help[1], fill=Theme.TEXT)))
        summary.tag_bind("sim_help", "<Leave>", lambda _e: (
            summary.configure(cursor=""),
            summary.itemconfigure(r_help[0], outline="#3F4A60", fill=""),
            summary.itemconfigure(r_help[1], fill=Theme.TEXT_3)))
        summary.tag_bind("sim_help", "<Button-1>", lambda _e: explain_simulation())

        card = ui.Card(body, self.anim)
        card.pack(fill=tk.BOTH, expand=True)
        state = {"busy": False, "history": [], "res": None, "wr": None}

        def explain_simulation():
            res = state["res"]
            if res is None:
                return
            m = res["avg_pack_diff"]
            paragraphs = [t("sim_ex_shop", gold=self._num(res["gold_spent"]), shop=res["shop_packs"])]
            if res["shop_golden_packs"]:
                paragraphs[0] += " " + t("sim_ex_golden", n=res["shop_golden_packs"],
                                         tot=res["shop_packs"] + res["shop_golden_packs"])
            paragraphs += [
                t("sim_ex_events", n=res["num_events"], ro=res["gold_entries"], rg=res["gem_entries"],
                  won=res["total_packs"], diff=self._signed(res["pack_difference"])),
                t("sim_ex_average", c=res["avg_cycles"], wr=self._wr(state["wr"]),
                  mb=self._dec(res["avg_packs"]), md=("+" if m > 0 else ("−" if m < 0 else "")) + self._dec(abs(m))),
                t("sim_ex_threshold", p=threshold, wr=self._wr(state["wr"]),
                  verdict=t("sim_above" if state["wr"] >= threshold else "sim_below")),
                t("sim_ex_wc", r=state["wc"][0], m=state["wc"][1]),
                t("sim_ex_note"),
            ]
            window = ui.Window(sim, self.anim, t("sim_help_title"), background=Theme.CARD)
            window.resizable(False, False)
            inner = tk.Frame(window, bg=Theme.CARD, padx=px(26), pady=px(22))
            inner.pack(fill=tk.BOTH, expand=True)
            tk.Label(inner, text=t("sim_help_title"), bg=Theme.CARD, fg=Theme.TEXT, font=font(18, True),
                     padx=0).pack(anchor="w", pady=(0, px(12)))
            for i, text in enumerate(paragraphs):
                is_last = i == len(paragraphs) - 1
                tk.Label(inner, text=text, bg=Theme.CARD, fg=Theme.TEXT_3 if is_last else Theme.TEXT,
                         font=font(11 if is_last else 13), justify="left", wraplength=px(480),
                         padx=0).pack(anchor="w", pady=(0, px(16) if is_last else px(10)))
            ok = ui.Button(inner, self.anim, t("btn_ok"), window.close, style="primary", background=Theme.CARD)
            ok.pack(anchor="e")
            window.bind("<Return>", lambda _e: window.close())
            window.open(ok)

        def explain_run(i):
            r = state["history"][i]
            self._explain_event(
                {"date": f"Run #{r['number']}", "wins": r["wins"], "losses": r["losses"],
                 "method": r["method"]}, parent=sim)

        table = ui.Table(
            card, self.anim, [(t("col_run"), 0.8, "w", "text")] + self._columns(with_deck=False)[1:],
            empty=t("sim_empty"), on_help=explain_run
        )
        table.pack(fill=tk.BOTH, expand=True, padx=px(6), pady=px(8))

        def run(_event=None):
            if state["busy"] or sim.closing:
                return
            if not amount_var.get().strip():
                self._show_popup(
                    sim, t("sim_err_empty_title"),
                    t("sim_err_empty_gold" if mode_sel.value == "gold" else "sim_err_empty_events"), kind="warning")
                return
            try:
                amount = int(amount_var.get().strip().replace(".", "").replace(",", ""))
                wr = float(wr_var.get().strip().replace(",", "."))
            except ValueError:
                self._show_popup(sim, t("sim_err_value_title"), t("sim_err_value_msg"), kind="error")
                return
            if not (0.0 <= wr <= 100.0):
                self._show_popup(sim, t("sim_err_wr_title"), t("sim_err_wr_msg"), kind="warning")
                return
            mode = mode_sel.value
            if mode == "gold":
                if not (self.manager.event_type.gold_cost <= amount <= 2000000):
                    self._show_popup(sim, t("sim_err_gold_title"), t("sim_err_gold_msg"), kind="warning")
                    return
                params = {"starting_gold": amount}
            else:
                if not (1 <= amount <= 5000):
                    self._show_popup(sim, t("sim_err_events_title"), t("sim_err_events_msg"), kind="warning")
                    return
                params = {"num_events": amount}

            state["busy"] = True
            state["pending_wr"] = wr
            simulate_btn.set_options(text=t("btn_simulating"), enabled=False)
            ui.run_in_background(
                sim, lambda: self.manager.simulator.simulate_events(wr, average_cycles=500, **params), show)

        def show(res, error):
            state["busy"] = False
            simulate_btn.set_options(text=t("btn_simulate_ok"), enabled=True)
            if error is not None:
                self._show_popup(sim, t("sim_err_run_title"), str(error), kind="error")
                return

            tiles["packs"].set_value(res["total_packs"])
            tiles["gems"].set_value(res["gem_balance"])
            tiles["pip"].set_value(res["total_pip"])
            tiles["gold"].set_value(res["gold_spent"])

            # In large, the packs you get on average (a single simulation depends too much on luck);
            # next to it, in small, the comparison with the shop
            def vs_shop(d):
                if d == 0:
                    return t("sim_same_as_shop")
                return t("sim_vs_shop", d=("+" if d > 0 else "−") + self._num(abs(d)))

            m = round(res["avg_pack_diff"])
            color = Theme.GREEN if m > 0 else (Theme.RED if m < 0 else Theme.ORANGE)
            summary.itemconfigure(r_verdict, text=t("sim_avg_packs", n=self._num(round(res["avg_packs"]))),
                                    fill=Theme.PACK, font=font(22, True))
            summary.itemconfigure(r_average, text=vs_shop(m), fill=color, font=font(13, True))
            place_after(r_average, r_verdict, px(12))
            low, high = res["pack_range"]
            summary.itemconfigure(r_range, text=t("sim_range", a=self._num(low), b=self._num(high)))
            summary.itemconfigure(
                r_question, **({"text": t("sim_limit", n=self._num(self.manager.simulator.max_simulated_runs)),
                               "fill": Theme.ORANGE} if res["interrupted_cycles"]
                              else {"text": t("sim_question"), "fill": Theme.TEXT_2}))
            state["wc"] = self.manager.economy.estimate_track_wildcards(round(res["avg_packs"]))
            previous, space = r_range, px(18)
            for (img, text), n in zip(r_wc, state["wc"]):
                summary.itemconfigure(img, state="normal")
                summary.itemconfigure(text, text=f"~{n}" if n else "0", state="normal")
                place_after(img, previous, space)
                place_after(text, img, px(4))
                previous, space = text, px(12)

            # The packs won are already in the tile above: here only how it went against the shop
            summary.itemconfigure(r_values[0], text=vs_shop(res["pack_difference"]))
            summary.itemconfigure(r_labels[0], text=t("sim_this_run_label"))
            summary.itemconfigure(r_values[1], text=t("sim_run_value", n=self._num(res["num_events"])))
            summary.itemconfigure(r_labels[1], text=t("sim_run_gold", n=self._num(res["gold_entries"])),
                                    fill=Theme.GOLD)
            summary.itemconfigure(r_gems, text=t("sim_run_gems", n=self._num(res["gem_entries"])))
            place_after(r_gems, r_labels[1], 0)
            for item in r_help:
                summary.itemconfigure(item, state="normal")
            state["res"], state["wr"] = res, state["pending_wr"]
            state["history"] = res["history"]
            table.set_rows([
                self._table_row(f"#{r['number']}", r["wins"], r["losses"], r["method"])
                for r in res["history"]
            ], cascade=True)

        simulate_btn = ui.Button(controls, self.anim, t("btn_simulate_ok"), run, style="primary", margin=26)
        simulate_btn.pack(side=tk.RIGHT)

        def open_table():
            try:
                wr = float(wr_var.get().strip().replace(",", "."))
            except ValueError:
                wr = None
            self._open_winrate_table(sim, wr)

        ui.Button(controls, self.anim, t("btn_wr_table"), open_table).pack(side=tk.RIGHT, padx=(0, px(10)))

        sim.bind("<Return>", run)
        sim.open(amount_field.entry, dimensions=(px(940), px(650)))
        amount_field.select()
