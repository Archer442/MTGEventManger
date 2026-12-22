"""Main window of the app."""
import os
import tkinter as tk

import error_log
import i18n
import paths
import settings
import ui
import version
from core.event_types import EVENT_TYPES
from core.manager import EventManager
from i18n import t
from ui import Theme, font, px
from windows.cards import ShopCard, UpdateStrip, WinrateCard
from windows.deck_summary import DeckSummaryMixin
from windows.event_dialog import EventDialogMixin
from windows.formatting import FormattingMixin
from windows.gem_window import GemWindowMixin
from windows.log_sync import DATA_LOCK, LogReader, LogSyncMixin
from windows.run_details import RunDetailsMixin
from windows.simulator_window import SimulatorWindowMixin
from windows.system import open_external


class MTGAEventApp(FormattingMixin, LogSyncMixin, EventDialogMixin, RunDetailsMixin, DeckSummaryMixin,
                   SimulatorWindowMixin, GemWindowMixin):
    """Main window: resources, analysis and run history."""

    def __init__(self, root):
        self.root = root
        root.report_callback_exception = self._callback_error
        ui.initialize(root)
        ui.collect_garbage_in_ui_thread(root)
        self.anim = ui.Animator(root)
        self._available_update = None  # (version, url) if there is a newer release on GitHub
        self.root.configure(bg=Theme.BACKGROUND)
        self.root.attributes("-alpha", 0.0)
        w = min(px(1120), root.winfo_screenwidth() - px(40))
        h = min(px(740), root.winfo_screenheight() - px(100))
        x, y = (root.winfo_screenwidth() - w) // 2, max(0, (root.winfo_screenheight() - h) // 2 - px(30))
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.minsize(min(w, px(1060)), min(h, px(630)))

        self._set_window_icon()

        self.manager = EventManager()
        saved_event = settings.load().get("event")
        if saved_event in EVENT_TYPES:
            self.manager.set_event_type(saved_event)
        self.root.title(self._title())
        self.log_reader = LogReader()
        self.events = []
        self.gem_balance = 0
        self.auto_log_on = settings.load().get("auto_log") is not False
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

    def _callback_error(self, _kind, error, _trace):
        """An error in a button or in a timer: the app goes on, the details are in the error log."""
        if isinstance(error, KeyboardInterrupt):
            raise error
        if error_log.record(error, "the interface"):
            try:
                self.toast.show(t("toast_error"), Theme.RED)
            except (AttributeError, tk.TclError):
                pass  # the window is not ready yet, or is closing

    def _title(self):
        return f"{t('window_title', event=self._event_name())}  v{version.VERSION}"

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
        ico_path = os.path.join(paths.APP_DIR, "icons", "icon.ico")
        png_path = os.path.join(paths.APP_DIR, "icons", "logo.png")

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

    def _build_ui(self):
        body = tk.Frame(self.root, bg=Theme.BACKGROUND, padx=px(22), pady=px(18))
        body.pack(fill=tk.BOTH, expand=True)

        # --- Header ---
        top_bar = self.top_bar = tk.Frame(body, bg=Theme.BACKGROUND)
        top_bar.pack(fill=tk.X, pady=(0, px(16)))
        self.event_menu = ui.TitleDropdown(
            top_bar, self.anim, [(key, self._event_name(key)) for key in EVENT_TYPES],
            self.manager.event_type.key, command=self._change_event)
        self.event_menu.pack(side=tk.LEFT)
        # Visible version: useful when someone reports a bug
        tk.Label(
            top_bar, text=f"v{version.VERSION}", bg=Theme.BACKGROUND, fg=Theme.TEXT_3, font=font(12), padx=0
        ).pack(side=tk.LEFT, padx=(px(8), 0), pady=(px(8), 0))

        active_view = "lifetime" if self.manager.mode == "lifetime" else self.manager.selected_month
        self.view_menu = ui.Dropdown(
            top_bar, self.anim, self._view_options(), active_view,
            command=self._change_view, width=150
        )
        self.view_menu.pack(side=tk.LEFT, padx=(px(14), 0))

        # Deck filter: statistics and history of the chosen deck only (gems and entries stay account-wide)
        self.deck_menu = ui.Dropdown(
            top_bar, self.anim, self._deck_options(), self._filter_value(),
            command=self._change_deck, width=180
        )
        self.deck_menu.pack(side=tk.LEFT, padx=(px(10), 0))
        ui.IconButton(top_bar, self.anim, "folder", self._open_events_folder).pack(side=tk.LEFT, padx=(px(10), 0))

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
        gems_tile = self.resources["gems"]
        ui.add_tooltip(gems_tile, self._gems_hint)
        # Gems spent or bought outside events
        gems_button = ui.Button(
            gems_tile, self.anim, "±", self._open_gem_window, background=Theme.CARD, height=28, size=14, margin=9)
        gems_button.place(relx=1.0, x=-px(10), y=px(10), anchor="ne")  # above the title, which can be long
        ui.add_tooltip(gems_button, t("hint_gems"))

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
        # Applies to the event being shown: each one has its own choice
        self.aside_switch = ui.Switch(
            bar, self.anim, t("auto_aside"), self.manager.event_type.key in self.manager.events_kept_aside(),
            self._set_auto_aside)
        self.aside_switch.pack(side=tk.RIGHT)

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
            on_help=lambda i: self._explain_event(self.events[i]), on_check=self._toggle_aside,
            check_hint=lambda checked: t("hint_not_aside" if checked else "hint_aside")
        )
        self.table.pack(fill=tk.BOTH, expand=True, padx=px(6), pady=(0, px(10)))
        self.toast = ui.Toast(history_card, self.anim)

    def _gems_hint(self):
        """The number is not the balance of the MTGA account: say what it means."""
        if self.gem_balance < 0:
            return t("hint_event_gems_negative", n=self._num(self.gem_balance))
        return t("hint_event_gems")

    def _create_tiles(self, strip, definitions):
        tiles = {}
        for i, (key, kind, title, color) in enumerate(definitions):
            strip.columnconfigure(i, weight=1, uniform="tiles")
            r = ui.StatTile(strip, self.anim, kind, title, color)
            r.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else px(10), 0))
            tiles[key] = r
        return tiles

    def _columns(self, with_deck=True):
        columns = [
            (t("col_date"), 1.0, "w", "text"),
            (t("col_score"), 0.8, "w", "score"),
            (t("col_balance"), 0.9, "w", "help"),
            (t("col_deck"), 1.8, "w", "text"),
            (t("col_entry"), 1.1, "w", "text"),
            (t("col_gems"), 0.7, "e", "check" if with_deck else "text"),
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

    def _change_event(self, key):
        """Show the runs of another type of event; gems and gem entries are shared by all of them."""
        with DATA_LOCK:
            self.manager.set_event_type(key)
        settings.save(event=key)
        self.event_menu.set_items(self.event_menu.options, key)
        self.aside_switch.set_on(key in self.manager.events_kept_aside())
        self.root.title(self._title())
        self.refresh_ui(cascade=True)

    def _set_auto_aside(self, enabled):
        """Choose whether the next runs of the event being shown start with their gems set aside."""
        event = self.manager.event_type.key
        with DATA_LOCK:  # the log import reads this choice for every run it saves
            others = [k for k in self.manager.events_kept_aside() if k != event]
            settings.save(aside_events=others + [event] if enabled else others)
        self.toast.show(t("toast_auto_aside" if enabled else "toast_no_auto_aside", event=self._event_name()), Theme.GEM)

    def _change_view(self, view):
        with DATA_LOCK:
            if view == "lifetime":
                self.manager.load_lifetime()
            else:
                self.manager.load_month(view)
        self.refresh_ui(cascade=True)

    # Values of the deck menu: real names are strings, so "all" and "not recorded" use separate keys
    FILTER_ALL = ("all",)
    FILTER_NO_DECK = ("no_deck",)

    def _deck_options(self):
        with DATA_LOCK:
            decks = self.manager.list_decks()
        options = [(self.FILTER_ALL, t("filter_all_decks"))]
        for name in decks:
            if name:
                options.append((name, name))
            else:
                options.append((self.FILTER_NO_DECK, t("filter_no_deck")))
        return options

    def _filter_value(self):
        active_filter = self.manager.deck_filter
        return self.FILTER_ALL if active_filter is None else (self.FILTER_NO_DECK if active_filter == "" else active_filter)

    def _change_deck(self, value):
        deck = None if value == self.FILTER_ALL else ("" if value == self.FILTER_NO_DECK else value)
        with DATA_LOCK:
            self.manager.set_deck_filter(deck)
        self.refresh_ui(cascade=True)

    def _open_events_folder(self):
        self._open(EventManager.EVENTS_DIR)

    def _open(self, destination):
        try:
            open_external(destination)
        except OSError as error:
            self._show_popup(self.root, t("folder_error_title"), str(error), kind="error")

    def refresh_ui(self, cascade=False, keep_selection=False):
        """Sync all the widgets with the data computed by the manager."""
        m = self.manager
        selected = self._selected_event() if keep_selection else None

        # If the filtered deck has no runs left (deleted or renamed), go back to "All decks"
        deck_options = self._deck_options()
        if not any(v == self._filter_value() for v, _e in deck_options):
            with DATA_LOCK:
                m.set_deck_filter(None)
        self.deck_menu.set_items(deck_options, self._filter_value())

        with DATA_LOCK:
            self.gem_balance = m.overall_gem_balance()
        self.resources["gold"].set_value(m.total_gold_spent)
        self.resources["gems"].set_value(self.gem_balance)
        self.resources["entries"].set_value(m.economy.affordable_gem_entries(self.gem_balance))
        self.resources["packs"].set_value(m.total_packs)
        self.resources["pip"].set_value(m.total_pip)

        wr, event_wr = m.match_winrate(), m.event_winrate()
        threshold = m.simulator.breakeven_winrate()
        if m.total_events == 0:
            wr = event_wr = None
            wr_color = event_color = Theme.TEXT_3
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

        with DATA_LOCK:
            self.events = m.get_event_history()
            first_use = not self.events and not m.has_runs()
        # Whoever has not recorded anything yet needs to know how to make the import work
        self.table.set_empty_text(t("table_first_use" if first_use else "table_empty"))
        self.view_menu.set_items(self._view_options())

        self.count_label.configure(text=str(len(self.events)) if self.events else "")
        self.table.set_rows(
            [
                self._table_row(
                    ev["date"], ev["wins"], ev["losses"], ev["method"], deck=ev["deck"],
                    date=ev["date"], uncertain=ev["uncertain"], aside=ev["aside"]
                ) for ev in self.events
            ],
            cascade=cascade,
            selected=self._event_index(selected)
        )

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
            self.row_actions.pack(side=tk.RIGHT, padx=(0, px(16)))
            self.edit_btn.fade_in()
            self.delete_btn.fade_in()

    def _toggle_aside(self, index):
        """Keep the gems won in a run out of the balance, or put them back."""
        event = self.events[index]
        aside = not event["aside"]
        try:
            with DATA_LOCK:
                self.manager.set_aside(event["file"], event["index"], aside)
        except OSError as error:
            self._show_popup(self.root, t("save_error_title"), str(error), kind="error")
            return
        self.refresh_ui(keep_selection=True)
        self.toast.show(t("toast_aside" if aside else "toast_not_aside"), Theme.GEM)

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
                with DATA_LOCK:
                    self.manager.delete_event(event["file"], event["index"])
            except OSError as error:
                self._show_popup(self.root, t("save_error_title"), str(error), kind="error")
                return
            self.refresh_ui()
            self.toast.show(t("toast_deleted"), Theme.RED)
