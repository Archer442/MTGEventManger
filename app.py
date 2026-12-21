import ctypes
import os
import subprocess
import sys
import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox

import ui_kit as ui
import i18n
import version
from event_manager import EventManager
from ui_kit import Theme, font, px
from i18n import t


def _set_windows_app_id():
    """Separate the app from python.exe so that Windows shows the custom icon in the taskbar."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("mtga.standard.event.manager.1")
    except Exception:
        pass


def _open_external(destination):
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


def _lock_instance():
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


# Stops the log import and the UI from writing to the event files at the same time
_DATA_LOCK = threading.Lock()


class _LogReader(EventManager):
    """Separate manager that parses Player.log in a thread, so the window does not freeze."""

    def add_event(self, *args, **kwargs):
        with _DATA_LOCK:
            return super().add_event(*args, **kwargs)

    def _reload_active_view(self):
        """The UI reloads the totals on its own manager."""


class WinrateCard(ui.Card):
    """Two rings: match win rate and event win rate."""

    def __init__(self, parent, anim):
        super().__init__(parent, anim, height=px(132), width=px(470))
        self._d = px(92)
        self.matches = self._create_ring(t("wr_matches"))
        self.events = self._create_ring(t("wr_events"))

    def _create_ring(self, title):
        return {
            "ring": ui.Ring(self, self._d, px(8), Theme.CARD),
            "pct": self.create_text(0, 0, font=font(18, True), fill=Theme.TEXT, text="0%"),
            "title": self.create_text(0, 0, font=font(14, True), fill=Theme.TEXT, text=title, anchor="w"),
            "line1": self.create_text(0, 0, font=font(13), fill=Theme.TEXT_2, anchor="w"),
            "line2": self.create_text(0, 0, font=font(12), fill=Theme.TEXT_3, anchor="w"),
            "value": 0.0,
        }

    def layout(self, w, h):
        for i, g in enumerate((self.matches, self.events)):
            x = px(20) + i * (w - px(20)) // 2
            self.coords(g["ring"].item, x, (h - self._d) // 2)
            self.coords(g["pct"], x + self._d // 2, h // 2)
            xt = x + self._d + px(16)
            self.coords(g["title"], xt, h // 2 - px(22))
            self.coords(g["line1"], xt, h // 2 + px(1))
            self.coords(g["line2"], xt, h // 2 + px(22))

    def set_value(self, group, value, color, line1, line2):
        self.itemconfigure(group["line1"], text=line1)
        self.itemconfigure(group["line2"], text=line2)
        initial = group["value"]

        def step(t_anim):
            v = group["value"] = initial + (value - initial) * t_anim
            group["ring"].draw(v / 100, color)
            self.itemconfigure(group["pct"], text=f"{v:.1f}%", fill=color)

        self.animate(group["pct"], 750, step, ease=ui.ease_out_quint)


class ShopCard(ui.Card):
    """Bar comparison between the packs won and the packs the shop would sell."""

    def __init__(self, parent, anim):
        super().__init__(parent, anim, height=px(150), width=px(440))
        self._verdict = self.create_text(px(20), px(28), font=font(15, True), fill=Theme.TEXT, anchor="w")
        self._bars = []
        for i, name in enumerate((t("shop_events"), t("shop_shop"))):
            y = px(66) + i * px(32)
            self.create_text(px(20), y, text=name, font=font(13), fill=Theme.TEXT_2, anchor="w")
            bar = ui.RoundedRect(self, px(5), Theme.PACK if i == 0 else "#56637F", Theme.CARD)
            bar.show(False)
            self._bars.append({
                "y": y, "bar": bar, "t": 0.0,
                "text": self.create_text(0, y, font=font(13, True), fill=Theme.TEXT, anchor="w"),
            })
        self._space = px(200)
        # Bottom: on the left the real cost of a pack, on the right the wildcards guaranteed by the track
        self._note = self.create_text(px(20), px(130), font=font(11), fill=Theme.TEXT_3, anchor="w", text="")
        side = self._wc_side = px(28)
        self._wc, self._wc_icons = [], []
        for kind, color in (("wc_rare", "#F2C75C"), ("wc_mythic", "#FF8A4C")):
            self._wc_icons.append(ui.icon(kind, side, Theme.CARD))
            self._wc.append((
                self.create_image(0, 0, image=self._wc_icons[-1], anchor="w", state="hidden"),
                self.create_text(0, 0, font=font(12, True), fill=color, anchor="w", text="", state="hidden"),
            ))

    def _layout_wc(self, w):
        x = w - px(20)
        for img, text in reversed(self._wc):
            bbox = self.bbox(text)
            text_width = (bbox[2] - bbox[0]) if bbox else 0
            x -= text_width
            self.coords(text, x, px(130))
            x -= self._wc_side
            self.coords(img, x, px(130))
            x -= px(14)

    def layout(self, w, _h):
        self._layout_wc(w)
        bounds = [self.bbox(b["text"]) for b in self._bars]
        text = max((e[2] - e[0] for e in bounds if e), default=0)
        self._space = max(px(40), w - px(76) - px(10) - text - px(20))
        for b in self._bars:
            self._draw_bar(b)

    def _draw_bar(self, b):
        x = px(76)
        length = self._space * b["t"]
        visible = length >= px(3)
        length = max(px(10), length)
        b["bar"].show(visible)
        b["bar"].place_at(x, b["y"] - px(5), length, px(10))
        self.coords(b["text"], x + (length + px(10) if visible else 0), b["y"])

    def set_value(self, analysis, color):
        code = analysis["code"]
        if code == "positive":
            status_text = t("status_positive")
        elif code == "negative":
            status_text = t("status_negative")
        else:
            status_text = t("status_no_events") if analysis["packs_won"] == 0 and analysis["shop_packs"] == 0 else t("status_neutral")

        self.itemconfigure(self._verdict, text=status_text, fill=color)
        diff = analysis["difference"]
        won, shop, golden = analysis["packs_won"], analysis["shop_packs"], analysis["shop_golden_packs"]
        packs_word = t("packs")
        texts = (
            f"{won} {packs_word} ({MTGAEventApp._signed_dec(diff)})",
            f"{shop} {packs_word}" + (f" + {golden} Golden Pack" if golden else ""),
        )
        # Golden Packs count as one pack: the shop bar includes them
        maximum = max(won, shop + golden, 1)
        for b, text in zip(self._bars, texts):
            self.itemconfigure(b["text"], text=text)

        parts = []
        if analysis["per_deck"]:
            parts.append(t("shop_gems_counted"))
        elif analysis["gold_per_pack"]:
            parts.append(t("shop_pack_cost", gold=MTGAEventApp._num(analysis["gold_per_pack"]),
                           shop=MTGAEventApp._num(EventManager.shop_pack_cost)))
        self.itemconfigure(self._note, text="  ·  ".join(parts))

        # Track wildcards: estimate (~), rarity icon and number
        state = "normal" if analysis["packs_won"] else "hidden"
        for (img, text), n in zip(self._wc, analysis["wildcard"]):
            self.itemconfigure(text, text=f"~{n}" if n else "0", state=state)
            self.itemconfigure(img, state=state)

        self.layout(self.winfo_width(), self.winfo_height())
        for b, value in zip(self._bars, (won, shop + golden)):
            self._animate_bar(b, value / maximum)

    def _animate_bar(self, b, target):
        initial = b["t"]

        def step(t_anim):
            b["t"] = initial + (target - initial) * t_anim
            self._draw_bar(b)

        self.animate(f"bar{b['y']}", 750, step, ease=ui.ease_out_quint)


class UpdateStrip(ui.Card):
    """Strip below the header: tells that a newer release exists, with a download button and a close button."""

    def __init__(self, parent, anim, new_version, on_download, on_close):
        super().__init__(parent, anim, height=px(46))
        self._dot = ui.RoundedRect(self, px(4), Theme.GOLD, Theme.CARD)
        self._message = self.create_text(
            0, 0, text=t("update_available", v=new_version, current=version.VERSION), anchor="w",
            font=font(13), fill=Theme.TEXT)
        self._download = ui.Button(
            self, anim, t("btn_download"), on_download, style="primary", background=Theme.CARD, height=30, size=12)
        self._close = ui.Button(self, anim, "✕", on_close, background=Theme.CARD, height=30, size=12, margin=10)

    def layout(self, w, h):
        self._dot.place_at(px(18), h // 2 - px(4), px(8), px(8))
        self.coords(self._message, px(36), h // 2)
        self._close.place(x=w - px(10), y=h // 2, anchor="e")
        self._download.place(x=w - px(18) - self._close.winfo_reqwidth(), y=h // 2, anchor="e")


class MTGAEventApp:
    def __init__(self, root):
        self.root = root
        ui.initialize(root)
        self.anim = ui.Animator(root)
        self._available_update = None  # (version, url) if there is a newer release on GitHub
        self.root.title(self._title())
        self.root.configure(bg=Theme.BACKGROUND)
        self.root.attributes("-alpha", 0.0)
        w = min(px(1120), root.winfo_screenwidth() - px(40))
        h = min(px(740), root.winfo_screenheight() - px(100))
        x, y = (root.winfo_screenwidth() - w) // 2, max(0, (root.winfo_screenheight() - h) // 2 - px(30))
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.minsize(min(w, px(1040)), min(h, px(630)))

        self._set_window_icon()

        self.manager = EventManager()
        self.log_reader = _LogReader()
        self.events = []
        self.gem_balance = 0
        self.auto_log_on = True
        self._log_timer = None
        self._reading_log = False
        self._manual_import_pending = False
        self._last_log_error = None

        self._build_ui()
        ui.color_title_bar(self.root, Theme.BACKGROUND)
        self.root.update_idletasks()
        self.refresh_ui(cascade=True)
        self.anim.start("intro", 260, lambda t_anim: self.root.attributes("-alpha", t_anim))

        # The first full read of the log starts after the opening animations
        self._log_timer = self.root.after(2500, self._auto_log_tick)
        self.root.after(4000, self._check_for_updates)

    @staticmethod
    def _title():
        return f"{t('app_title')}  v{version.VERSION}"

    # =========================================================================
    # UPDATES
    # =========================================================================
    def _check_for_updates(self):
        """Ask GitHub whether there is a new version; offline or on errors nothing is shown."""
        def finished(result, error):
            if error is None and result:
                self._available_update = result
                self._show_update_strip()

        ui.run_in_background(self.root, version.check_for_updates, finished)

    def _show_update_strip(self):
        if not self._available_update or not self.top_bar.winfo_exists():
            return
        new_version, url = self._available_update

        def dismiss():
            self._available_update = None  # hidden until the next start, even if the language changes
            strip.destroy()

        strip = UpdateStrip(self.top_bar.master, self.anim, new_version, lambda: self._open(url), dismiss)
        strip.pack(fill=tk.X, pady=(0, px(12)), after=self.top_bar)

    def _columns(self, with_deck=True):
        columns = [
            (t("col_date"), 1.0, "w", "text"),
            (t("col_score"), 0.8, "w", "score"),
            (t("col_balance"), 0.9, "w", "help"),
            (t("col_deck"), 1.8, "w", "text"),
            (t("col_entry"), 1.1, "w", "text"),
            (t("col_gems"), 0.7, "e", "text"),
            (t("col_packs"), 0.7, "e", "text"),
            (t("col_pip"), 0.7, "e", "text"),
        ]
        return columns if with_deck else columns[:3] + columns[4:]

    def _view_options(self):
        options = []
        for key in self.manager.list_recorded_months():
            year, month = key.split("_")
            options.append((key, f"{i18n.month_name(month)} {year}"))
        options.append(("lifetime", t("lifetime")))
        return options

    def _change_language(self, new_language):
        if new_language == i18n.language():
            return
        i18n.set_language(new_language)
        for w in self.root.winfo_children():
            w.destroy()
        self.root.title(self._title())
        self._build_ui()
        self.refresh_ui(cascade=True)
        self._show_update_strip()

    def _set_window_icon(self):
        """Apply icons/icon.ico to all the windows and to the taskbar (the .exe is supported too)."""
        base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        ico_path = os.path.join(base_dir, "icons", "icon.ico")
        png_path = os.path.join(base_dir, "icons", "logo.png")

        if os.path.isfile(ico_path):
            try:
                # default= also covers all the secondary windows: nothing else to do
                self.root.iconbitmap(default=ico_path)
                self.root._ico_path = ico_path
                return
            except tk.TclError:
                pass

        # Fallback: the PNG is very large, so it is scaled down only once
        if os.path.isfile(png_path):
            try:
                tk_icon = tk.PhotoImage(file=png_path)
                factor = max(1, max(tk_icon.width(), tk_icon.height()) // 128)
                if factor > 1:
                    tk_icon = tk_icon.subsample(factor)
                self.root.iconphoto(True, tk_icon)
                self._icon_ref = tk_icon
                self.root._app_icon = tk_icon
            except Exception:
                pass

    # =========================================================================
    # MAIN WINDOW
    # =========================================================================
    def _build_ui(self):
        body = tk.Frame(self.root, bg=Theme.BACKGROUND, padx=px(22), pady=px(18))
        body.pack(fill=tk.BOTH, expand=True)

        # --- Header ---
        top_bar = self.top_bar = tk.Frame(body, bg=Theme.BACKGROUND)
        top_bar.pack(fill=tk.X, pady=(0, px(16)))
        tk.Label(
            top_bar, text=t("header_title"), bg=Theme.BACKGROUND, fg=Theme.TEXT, font=font(22, True), padx=0
        ).pack(side=tk.LEFT)
        # Visible version: useful when someone reports a bug
        tk.Label(
            top_bar, text=f"v{version.VERSION}", bg=Theme.BACKGROUND, fg=Theme.TEXT_3, font=font(12), padx=0
        ).pack(side=tk.LEFT, padx=(px(8), 0), pady=(px(8), 0))

        active_view = "lifetime" if self.manager.mode == "lifetime" else self.manager.selected_month
        self.view_menu = ui.Dropdown(
            top_bar, self.anim, self._view_options(), active_view,
            command=self._change_view, width=150
        )
        self.view_menu.pack(side=tk.LEFT, padx=(px(22), 0))

        # Deck filter: statistics and history of the chosen deck only (gems and entries stay account-wide)
        self.deck_menu = ui.Dropdown(
            top_bar, self.anim, self._deck_options(), self._filter_value(),
            command=self._change_deck, width=200
        )
        self.deck_menu.pack(side=tk.LEFT, padx=(px(10), 0))
        ui.IconButton(top_bar, self.anim, "folder", self._open_data_folder).pack(side=tk.LEFT, padx=(px(10), 0))

        ui.LanguagePicker(
            top_bar, self.anim, i18n.language(), self._change_language
        ).pack(side=tk.RIGHT, padx=(px(10), 0))

        ui.Button(
            top_bar, self.anim, t("btn_add"), self._open_event_dialog, style="primary"
        ).pack(side=tk.RIGHT)
        ui.Button(
            top_bar, self.anim, t("btn_simulate"), self._open_simulation_dialog
        ).pack(side=tk.RIGHT, padx=(0, px(10)))

        # --- Resources ---
        strip = tk.Frame(body, bg=Theme.BACKGROUND)
        strip.pack(fill=tk.X, pady=(0, px(12)))
        self.resources = self._create_tiles(strip, (
            ("gold", "gold", t("res_gold"), Theme.GOLD),
            ("gems", "gems", t("res_gems"), Theme.GEM),
            ("entries", "entries", t("res_entries"), Theme.GREEN),
            ("packs", "packs", t("res_packs"), Theme.PACK),
            ("pip", "pip", t("res_pip"), Theme.PIP),
        ))

        # --- Analysis ---
        analysis = tk.Frame(body, bg=Theme.BACKGROUND)
        analysis.pack(fill=tk.X, pady=(0, px(12)))
        analysis.columnconfigure((0, 1), weight=1, uniform="analysis")
        self.wr_card = WinrateCard(analysis, self.anim)
        self.wr_card.grid(row=0, column=0, sticky="nsew", padx=(0, px(6)))
        self.shop_card = ShopCard(analysis, self.anim)
        self.shop_card.grid(row=0, column=1, sticky="nsew", padx=(px(6), 0))

        # --- History ---
        history_card = ui.Card(body, self.anim)
        history_card.pack(fill=tk.BOTH, expand=True)
        bar = tk.Frame(history_card, bg=Theme.CARD)
        bar.pack(fill=tk.X, padx=px(18), pady=(px(12), px(6)))
        tk.Label(bar, text=t("history_title"), bg=Theme.CARD, fg=Theme.TEXT, font=font(15, True), padx=0).pack(side=tk.LEFT)
        self.count_label = tk.Label(bar, bg=Theme.CARD, fg=Theme.TEXT_3, font=font(13))
        self.count_label.pack(side=tk.LEFT, padx=(px(6), 0))

        self.import_btn = ui.Button(
            bar, self.anim, t("btn_import"), self._import_log_manually,
            background=Theme.CARD, height=32, size=12, margin=13
        )
        self.import_btn.pack(side=tk.RIGHT)
        ui.Button(
            bar, self.anim, t("btn_decks"), self._open_deck_summary,
            background=Theme.CARD, height=32, size=12, margin=13
        ).pack(side=tk.RIGHT, padx=(0, px(8)))
        ui.Switch(
            bar, self.anim, t("auto_log"), self.auto_log_on, self._set_auto_log
        ).pack(side=tk.RIGHT, padx=px(16))

        self.row_actions = tk.Frame(bar, bg=Theme.CARD)
        self.edit_btn = ui.Button(
            self.row_actions, self.anim, t("btn_edit"), self._edit_selected,
            background=Theme.CARD, height=32, size=12, margin=13
        )
        self.edit_btn.pack(side=tk.LEFT, padx=(0, px(8)))
        self.delete_btn = ui.Button(
            self.row_actions, self.anim, t("btn_delete"), self._delete_selected, style="danger",
            background=Theme.CARD, height=32, size=12, margin=13
        )
        self.delete_btn.pack(side=tk.LEFT)

        self.table = ui.Table(
            history_card, self.anim, self._columns(),
            empty=t("table_empty"),
            on_change=self._on_selection, on_double=self._edit_selected, on_delete=self._delete_selected,
            on_help=lambda i: self._explain_event(self.events[i])
        )
        self.table.pack(fill=tk.BOTH, expand=True, padx=px(6), pady=(0, px(10)))
        self.toast = ui.Toast(history_card, self.anim)

    def _create_tiles(self, strip, definitions):
        tiles = {}
        for i, (key, kind, title, color) in enumerate(definitions):
            strip.columnconfigure(i, weight=1, uniform="tiles")
            r = ui.StatTile(strip, self.anim, kind, title, color)
            r.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else px(10), 0))
            tiles[key] = r
        return tiles

    # Values of the deck menu: real names are strings, so "all" and "not recorded" use separate keys
    FILTER_ALL = ("all",)
    FILTER_NO_DECK = ("no_deck",)

    def _deck_options(self):
        with _DATA_LOCK:
            decks = self.manager.list_decks()
        options = [(self.FILTER_ALL, t("filter_all_decks"))]
        for name in decks:
            if name:
                options.append((name, self._shorten(name, 20)))
            else:
                options.append((self.FILTER_NO_DECK, t("filter_no_deck")))
        return options

    def _filter_value(self):
        active_filter = self.manager.deck_filter
        return self.FILTER_ALL if active_filter is None else (self.FILTER_NO_DECK if active_filter == "" else active_filter)

    def _change_deck(self, value):
        deck = None if value == self.FILTER_ALL else ("" if value == self.FILTER_NO_DECK else value)
        with _DATA_LOCK:
            self.manager.set_deck_filter(deck)
        self.refresh_ui(cascade=True)

    def _open_data_folder(self):
        self._open(EventManager.DATA_DIR)

    def _open(self, destination):
        try:
            _open_external(destination)
        except OSError as error:
            self._show_popup(self.root, t("folder_error_title"), str(error), kind="error")

    def _change_view(self, view):
        with _DATA_LOCK:
            if view == "lifetime":
                self.manager.load_lifetime()
            else:
                self.manager.load_month(view)
        self.refresh_ui(cascade=True)

    @staticmethod
    def _shorten(text, maximum=26):
        return text if len(text) <= maximum else text[:maximum - 1].rstrip() + "…"

    # Color of each economic outcome (see EventManager.event_balance)
    OUTCOME_COLORS = {
        "loss": Theme.RED,
        "partial": Theme.ORANGE,
        "profit": Theme.GREEN,
        "max": Theme.TROPHY,
    }

    @staticmethod
    def _num(n):
        """Number with the thousands separator of the active language (2.500 / 2,500)."""
        text = f"{abs(int(n)):,}"
        return text if i18n.language() == "en" else text.replace(",", ".")

    @staticmethod
    def _wr_color(wr, threshold):
        """Green from the break-even threshold up, orange just below it, red further down."""
        return Theme.GREEN if wr >= threshold else (Theme.ORANGE if wr >= threshold - 2 else Theme.RED)

    @staticmethod
    def _dec(x):
        """Number with at most one decimal, without a trailing ",0" (4 / 4,5)."""
        text = f"{x:.1f}".rstrip("0").rstrip(".")
        return text if i18n.language() == "en" else text.replace(".", ",")

    @classmethod
    def _wr(cls, x):
        return f"{cls._dec(x)}%"

    @classmethod
    def _signed_dec(cls, x):
        """Like _signed, with at most one decimal."""
        return ("+" if x > 0 else ("−" if x < 0 else "")) + cls._dec(abs(x))

    @classmethod
    def _signed(cls, n):
        return f"+{cls._num(n)}" if n > 0 else (f"−{cls._num(n)}" if n < 0 else "0")

    @staticmethod
    def _balance_word(b):
        """Economic outcome in one word, for the Balance column (the numbers are in the "?")."""
        if b["outcome"] == "partial" and b["net_eq"] == 0:
            return t("bal_even")
        return t("bal_" + b["outcome"])

    def _table_row(self, first_cell, wins, losses, method, deck=None, date=None, uncertain=False):
        """History row: the color comes from the economic balance, not from the number of wins alone."""
        b = self.manager.event_balance(wins, method, date)
        entry = t("gold_2500") if b["method"] == "oro" else t("gems_375")
        color = self.OUTCOME_COLORS[b["outcome"]]

        def reward(value, reward_color):
            return (f"+{value}", reward_color) if value else ("–", Theme.TEXT_3)

        maximum = b["outcome"] == "max"
        cells = [
            (first_cell, Theme.TEXT),
            (f"{wins} – {losses}  ★", Theme.TROPHY) if maximum else (f"{wins} – {losses}", Theme.TEXT),
            (self._balance_word(b), color),
            (entry + "  ?", Theme.ORANGE) if uncertain else (entry, Theme.TEXT_2),
            reward(b["gems"], Theme.GEM),
            reward(b["packs"], Theme.PACK),
            reward(b["pip"], Theme.PIP),
        ]
        if deck is not None:
            cells.insert(3, (self._shorten(deck), Theme.TEXT) if deck else ("–", Theme.TEXT_3))
        return {"v": wins, "s": losses, "color": color, "cells": cells}

    def refresh_ui(self, cascade=False, keep_selection=False):
        """Sync all the widgets with the data computed by the manager."""
        m = self.manager
        selected = self._selected_event() if keep_selection else None

        # If the filtered deck has no runs left (deleted or renamed), go back to "All decks"
        deck_options = self._deck_options()
        if not any(v == self._filter_value() for v, _e in deck_options):
            with _DATA_LOCK:
                m.set_deck_filter(None)
        self.deck_menu.set_items(deck_options, self._filter_value())

        with _DATA_LOCK:
            self.gem_balance = m.overall_gem_balance()
        self.resources["gold"].set_value(m.total_gold_spent)
        self.resources["gems"].set_value(self.gem_balance)
        self.resources["entries"].set_value(m.affordable_gem_entries(self.gem_balance))
        self.resources["packs"].set_value(m.total_packs)
        self.resources["pip"].set_value(m.total_pip)

        wr, event_wr = m.match_winrate(), m.event_winrate()
        threshold = m.breakeven_winrate()
        if m.total_events == 0:
            wr_color = event_color = Theme.TEXT
        else:
            wr_color = self._wr_color(wr, threshold)
            event_color = Theme.GREEN if event_wr >= 50 else Theme.RED

        l_w, l_l = ("W", "L") if i18n.language() == "en" else ("V", "S")
        self.wr_card.set_value(
            self.wr_card.matches, wr, wr_color,
            f"{m.total_wins}{l_w} – {m.total_losses}{l_l}", t("wr_target", p=threshold)
        )
        of_word = "of" if i18n.language() == "en" else "su"
        self.wr_card.set_value(
            self.wr_card.events, event_wr, event_color,
            f"{m.events_won} {of_word} {m.total_events}", t("wr_from4")
        )

        analysis = m.shop_comparison()
        self.shop_card.set_value(analysis, {
            "positive": Theme.GREEN,
            "negative": Theme.RED,
            "neutral": Theme.GOLD if m.total_events > 0 else Theme.TEXT_2,
        }[analysis["code"]])

        with _DATA_LOCK:
            self.events = m.get_event_history()
        self.view_menu.set_items(self._view_options())

        self.count_label.configure(text=str(len(self.events)) if self.events else "")
        self.table.set_rows(
            [
                self._table_row(
                    ev["date"], ev["wins"], ev["losses"], ev["method"], deck=ev["deck"],
                    date=ev["date"], uncertain=ev["uncertain"]
                ) for ev in self.events
            ],
            cascade=cascade,
            selected=self._event_index(selected)
        )

    # =========================================================================
    # MTGA LOG (AUTOMATIC AND MANUAL)
    # =========================================================================
    def _set_auto_log(self, enabled):
        self.auto_log_on = enabled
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
        if result["imported"] > 0:
            self._notify_imported(result)

    def _notify_imported(self, result):
        uncertain_count = sum(d["uncertain"] for d in result["details"])
        if uncertain_count:
            self.toast.show(t("toast_uncertain", n=result["imported"], i=uncertain_count), Theme.ORANGE)
        else:
            self.toast.show(t("toast_imported", n=result["imported"]))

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
                result = {"status": "error", "imported": 0, "message": str(error)}
            # Even after an error: some runs may have been saved before it happened
            if result["imported"] > 0 or error is not None:
                with _DATA_LOCK:
                    self.manager._reload_active_view()
                self.refresh_ui(keep_selection=True)
            on_done(result)

        ui.run_in_background(
            self.root,
            lambda: self.log_reader.sync_from_mtga_log(only_new=new_only),
            finished, daemon=False
        )
        return True

    # =========================================================================
    # HISTORY ACTIONS
    # =========================================================================
    def _selected_event(self):
        i = self.table.selected
        return self.events[i] if i is not None and i < len(self.events) else None

    def _event_index(self, event):
        if event is None:
            return None
        return next(
            (i for i, e in enumerate(self.events) if (e["file"], e["index"]) == (event["file"], event["index"])),
            None
        )

    def _on_selection(self, index):
        if index is None:
            self.row_actions.pack_forget()
        elif not self.row_actions.winfo_manager():
            self.row_actions.pack(side=tk.RIGHT)
            self.edit_btn.fade_in()
            self.delete_btn.fade_in()

    def _edit_selected(self):
        event = self._selected_event()
        if event:
            self._open_event_dialog(event_to_edit=event)

    def _delete_selected(self):
        event = self._selected_event()
        if not event:
            return
        confirmed = self._show_popup(
            self.root, t("popup_delete_title"),
            t("popup_delete_msg", date=event["date"], v=event["wins"], s=event["losses"]),
            kind="error", ask_confirm=True, confirm_text=t("btn_delete")
        )
        if confirmed:
            try:
                with _DATA_LOCK:
                    self.manager.delete_event(event["file"], event["index"])
            except OSError as error:
                self._show_popup(self.root, t("save_error_title"), str(error), kind="error")
                return
            self.refresh_ui()
            self.toast.show(t("toast_deleted"), Theme.RED)

    # =========================================================================
    # WINDOWS
    # =========================================================================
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

        tk.Label(body, text=title, bg=Theme.CARD, fg=Theme.TEXT, font=font(18, True), padx=0).pack(
            anchor="w", pady=(0, px(16)))

        def impossible_losses(v):
            return () if v is None else ((3,) if v == 7 else (0, 1, 2))

        def change_wins(v):
            s = losses_sel.value
            if v < 7:
                s = 3
            elif s == 3:
                s = None
            losses_sel.set_value(s, disabled=impossible_losses(v))
            refresh_reward()

        def change_losses(s):
            if s < 3 and wins_sel.value is None:
                wins_sel.set_value(7)
                losses_sel.set_value(s, disabled=impossible_losses(7))
            refresh_reward()

        v0 = event_to_edit["wins"] if is_edit else None
        s0 = event_to_edit["losses"] if is_edit else None
        if is_edit:
            default_method = event_to_edit["method"]
        else:
            default_method = "gemme" if self.gem_balance >= self.manager.gem_cost else "oro"

        def win_colors(method):
            """Each number of wins takes the color of its balance with the chosen currency."""
            return {i: self.OUTCOME_COLORS[self.manager.event_balance(i, method)["outcome"]] for i in range(8)}

        label(t("dlg_wins"))
        wins_sel = ui.SegmentedControl(
            body, self.anim, [(i, str(i)) for i in range(8)], v0, change_wins,
            background=Theme.CARD, width=44, height=44, size=16, digits=True,
            colors=win_colors(default_method)
        )
        wins_sel.pack(anchor="w")
        label(t("dlg_losses"), 14)
        losses_sel = ui.SegmentedControl(
            body, self.anim, [(i, str(i)) for i in range(4)], s0, change_losses,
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
            body, self.anim, [("oro", t("gold_2500")), ("gemme", t("gems_375"))], default_method,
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
            b = self.manager.event_balance(wins_sel.value, method_sel.value, date_var.get().strip())
            parts = [f"{b["gems"]} {t('dlg_gems')}"]
            if b["packs"]:
                parts.append(self._packs_text(b["packs"]))
            if b["pip"]:
                parts.append(f"{b['pip']} {t('dlg_pip')}")
            reward_label.configure(text=t("dlg_reward", parts=", ".join(parts)), fg=Theme.TEXT)
            color = self.OUTCOME_COLORS[b["outcome"]]
            balance_label.configure(text=t("dlg_balance", s=self._balance_word(b)), fg=color)
            outcome_label.configure(text=self._balance_title(b), fg=color)

        def save(_event=None):
            if dialog.closing:
                return
            v, s, method = wins_sel.value, losses_sel.value, method_sel.value
            if v is None or s is None:
                self._show_popup(
                    dialog, t("dlg_incomplete_title"), t("dlg_incomplete_msg"), kind="warning")
                return
            day = EventManager._parse_date(date_var.get().strip())
            if day is None or day.year < 2000 or day > datetime.now():
                self._show_popup(dialog, t("dlg_date_title"), t("dlg_date_msg"), kind="warning")
                return
            date = day.strftime("%d/%m/%Y")
            if not is_edit and method == "gemme" and self.gem_balance < self.manager.gem_cost:
                if not self._show_popup(
                    dialog, t("dlg_balance_title"),
                    t("dlg_balance_msg", g=self.gem_balance),
                    kind="warning", ask_confirm=True, confirm_text=t("btn_record")
                ):
                    return

            deck = deck_var.get()
            try:
                with _DATA_LOCK:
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

    # =========================================================================
    # EXPLANATION OF A RUN'S BALANCE ("?" button)
    # =========================================================================
    def _packs_text(self, n):
        return f"{n} {t('pack') if n == 1 else t('packs')}"

    def _balance_title(self, b):
        if b["outcome"] == "partial" and b["net_eq"] == 0:
            return t("ex_h_even")
        title = t("ex_h_" + b["outcome"])
        return f"★  {title}" if b["outcome"] == "max" else title

    def _balance_text(self, b):
        """Explanation in words of a single run, built from the actual numbers."""
        g, cost, packs = b["gems"], b["cost_eq"], b["packs"]
        recovered = round(g / cost * 100)
        sentences = []
        if b["method"] == "gemme":
            sentences.append(t("ex_gems_received", c=self._num(cost), g=self._num(g)))
            if b["liquid_eq"] >= 0:
                sentences.append(t("ex_gems_surplus", a=self._num(b["liquid_eq"])))
            else:
                sentences.append(t("ex_gems_short", m=self._num(-b["liquid_eq"])))
        else:
            sentences.append(t("ex_gold_received", o=self._num(b["gold_cost"]), c=self._num(cost), g=self._num(g)))
            sentences.append(t("ex_gold_enough" if g >= self.manager.gem_cost else "ex_gold_not_enough",
                           c=self._num(self.manager.gem_cost)))
            if b["liquid_eq"] >= 0:
                sentences.append(t("ex_gold_even", g=self._num(g), o=self._num(b["gold_cost"])))
            else:
                missing = -b["liquid_eq"]
                sentences.append(t("ex_gold_short", p=recovered, m=self._num(missing), g=self._num(g), c=self._num(cost),
                               mh=self._num(missing * self.manager.gold_cost // cost)))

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
        b = self.manager.event_balance(event["wins"], event["method"], event.get("date"))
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
            entry(t("ex_pip_label"), t("ex_none"), Theme.TEXT_3)

        section(t("ex_balance"))
        recovered = round(b["gems"] / b["cost_eq"] * 100)
        if b["method"] == "oro":
            entry(t("ex_flow"), t("ex_flow_value", o=self._num(b["gold_cost"]), g=self._num(b["gems"])), Theme.TEXT)
        entry(t("ex_liquid"), t("ex_liquid_gems" if b["method"] == "gemme" else "ex_liquid_eq",
                                s=self._signed(b["liquid_eq"]), p=recovered),
             sign_color(b["liquid_eq"]))
        entry(t("ex_net"), t("ex_net_value", s=self._signed(b["net_eq"])), sign_color(b["net_eq"]))

        tk.Label(body, text=self._balance_text(b), bg=Theme.CARD, fg=Theme.TEXT, font=font(13),
                 justify="left", wraplength=width, padx=0).pack(anchor="w", pady=(px(16), px(10)))
        tk.Label(body, text=t("ex_note"), bg=Theme.CARD, fg=Theme.TEXT_3, font=font(11),
                 justify="left", wraplength=width, padx=0).pack(anchor="w", pady=(0, px(16)))

        btn = ui.Button(body, self.anim, t("btn_ok"), window.close, style="primary", background=Theme.CARD)
        btn.pack(anchor="e")
        window.bind("<Return>", lambda _e: window.close())
        window.open(btn)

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
        threshold = self.manager.breakeven_winrate()
        rows = []
        with _DATA_LOCK:
            period_events = self.manager.get_event_history(filtered=False)  # all the decks, even with the filter active
        for g in self.manager.deck_summary(period_events):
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

    def _open_winrate_table(self, parent, current_wr=None):
        """Average packs per 10,000 gold for each win rate, against the shop: exact values, no simulation."""
        gold = 10000
        rows, shop, self_sustaining = self.manager.winrate_table(gold=gold)
        threshold = self.manager.breakeven_winrate()
        user_wr = round(current_wr) if current_wr is not None else None

        window = ui.Window(parent, self.anim, t("wr_table_title"), background=Theme.CARD)
        window.resizable(False, False)
        inner = tk.Frame(window, bg=Theme.CARD, padx=px(26), pady=px(22))
        inner.pack(fill=tk.BOTH, expand=True)
        tk.Label(inner, text=t("wr_table_title"), bg=Theme.CARD, fg=Theme.TEXT, font=font(18, True),
                 padx=0).pack(anchor="w")
        tk.Label(inner, text=t("wr_table_subtitle", gold=self._num(gold), n=self._num(gold // self.manager.gold_cost),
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
        sim = ui.Window(self.root, self.anim, t("sim_title"), modal=False)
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
        threshold = self.manager.breakeven_winrate()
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
                if not (2500 <= amount <= 2000000):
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
                sim, lambda: self.manager.simulate_events(wr, average_cycles=500, **params), show)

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
                r_question, **({"text": t("sim_limit", n=self._num(self.manager.max_simulated_runs)),
                               "fill": Theme.ORANGE} if res["interrupted_cycles"]
                              else {"text": t("sim_question"), "fill": Theme.TEXT_2}))
            state["wc"] = self.manager.estimate_track_wildcards(round(res["avg_packs"]))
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


if __name__ == "__main__":
    sys.setswitchinterval(0.001)  # the computing threads give way to the animations right away
    _set_windows_app_id()
    ui.enable_dpi()
    root = tk.Tk(className="MTGA Event Manager")
    lock = _lock_instance()
    if lock is None:
        root.withdraw()
        messagebox.showinfo(t("app_title"), t("already_open"))
        sys.exit()
    app = MTGAEventApp(root)
    root.mainloop()
