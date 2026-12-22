"""EventManager: recorded runs and totals of the active view."""
import os
from datetime import datetime

import paths
from core.dates import parse_date
from core.economy import Economy
from core.event_types import DEFAULT_EVENT, EVENT_TYPES
from core.gem_movements import GemMovementsMixin
from core.log_import import LogImportMixin
from core.simulator import Simulator
from core.storage import StorageMixin


class EventManager(StorageMixin, LogImportMixin, GemMovementsMixin):
    """Recorded runs: totals of the active view (one type of event, month or lifetime, all decks or one).

    The calculations are in `economy` and `simulator`, which do not depend on the saved runs.
    """

    EVENTS_DIR = paths.EVENTS_DIR
    IMPORTED_FILE = os.path.join(paths.APP_FILES_DIR, "imported_runs.txt")
    METHODS_FILE = os.path.join(paths.APP_FILES_DIR, "entry_methods.json")
    GEMS_FILE = os.path.join(paths.APP_FILES_DIR, "gem_movements.txt")
    MTGA_LOG_DIR = paths.MTGA_LOG_DIR
    MTGA_LOG_PATH = os.path.join(MTGA_LOG_DIR, "Player.log")
    PREVIOUS_LOG_PATH = os.path.join(MTGA_LOG_DIR, "Player-prev.log")

    def __init__(self):
        """Set up the manager, create the folders if missing and load the current month."""
        os.makedirs(self.EVENTS_DIR, exist_ok=True)
        os.makedirs(os.path.dirname(self.IMPORTED_FILE), exist_ok=True)
        self.economies = {key: Economy(event_type) for key, event_type in EVENT_TYPES.items()}
        self._use_event_type(DEFAULT_EVENT)

        self.mode = "month"
        self.selected_month = datetime.now().strftime("%Y_%m")
        self.gem_balance = 0
        self.total_gold_spent = 0
        self.total_packs = 0
        self.total_pip = 0
        self.total_wins = 0
        self.total_losses = 0
        self.total_events = 0
        self.events_won = 0
        self.deck_filter = None  # None = all decks; otherwise the deck name ("" = not recorded)

        # State of the incremental reading of Player.log: only the new bytes are read
        self._log_offset = None
        self._log_file_id = None
        self._pending_ids = set()  # runs already saved whose ID has not reached IMPORTED_FILE yet
        self._last_log_date = None
        self._date_order = None  # "dmy", "mdy" or None if it cannot be inferred yet

        self.load_current_month()

    def _use_event_type(self, key):
        self.event_type = EVENT_TYPES[key]
        self.economy = self.economies[key]
        self.simulator = Simulator(self.economy)

    def set_event_type(self, key):
        """Show another type of event, with all its decks, and reload the view."""
        self._use_event_type(key)
        self.deck_filter = None
        self._reload_active_view()

    def passes_filter(self, deck, event):
        """True if a run with this deck and type of event belongs to the active view."""
        return event == self.event_type.key and (self.deck_filter is None or deck == self.deck_filter)

    def set_deck_filter(self, deck):
        """Filter statistics and history by deck (None = all) and reload the view."""
        self.deck_filter = deck
        self._reload_active_view()

    def list_decks(self):
        """Decks recorded in the active event (over all months), most played first; the unrecorded one ("") comes last."""
        counts = {}
        for path in self._month_files():
            for ev in self.read_events_file(path):
                if ev["event"] == self.event_type.key:
                    counts[ev["deck"]] = counts.get(ev["deck"], 0) + 1
        return sorted(counts, key=lambda m: (m == "", -counts[m], m.lower()))

    def add_to_totals(self, wins, losses, payment_method, date=None):
        """Add the rewards and subtract the costs of a single event in the active totals."""
        prizes = self.economy.get_event_reward(wins, date)

        self.gem_balance += prizes[0]
        self.total_packs += prizes[1]
        self.total_pip += prizes[2]

        self.total_wins += wins
        self.total_losses += losses
        self.total_events += 1

        if wins >= self.event_type.wins_to_count:
            self.events_won += 1

        if payment_method == "oro":
            self.total_gold_spent += self.event_type.gold_cost
        elif payment_method == "gemme":
            self.gem_balance -= self.event_type.gem_cost

    def _reload_active_view(self):
        """Reload the totals for the currently selected mode."""
        if self.mode == "lifetime":
            self.load_lifetime()
        else:
            self.load_month(self.selected_month)

    def load_month(self, month_key):
        """Load the data of a specific month ('YYYY_MM')."""
        self.mode = "month"
        self.selected_month = month_key
        self.reset_totals()
        for ev in self.read_events_file(self.month_file(month_key=month_key)):
            if self.passes_filter(ev["deck"], ev["event"]):
                self.add_to_totals(ev["wins"], ev["losses"], ev["method"], ev["date"])

    def load_current_month(self):
        """Reset the totals and recompute everything from the file of the current month."""
        self.load_month(datetime.now().strftime("%Y_%m"))

    def load_lifetime(self):
        """Reset the totals, read ALL the monthly files in the data folder and add up the results."""
        self.mode = "lifetime"
        self.reset_totals()
        for path in self._month_files():
            for ev in self.read_events_file(path):
                if self.passes_filter(ev["deck"], ev["event"]):
                    self.add_to_totals(ev["wins"], ev["losses"], ev["method"], ev["date"])

    def reset_totals(self):
        """Reset all the state variables before a new load."""
        self.gem_balance = 0
        self.total_gold_spent = 0
        self.total_packs = 0
        self.total_pip = 0
        self.total_wins = 0
        self.total_losses = 0
        self.total_events = 0
        self.events_won = 0

    def match_winrate(self):
        """Return the match win rate as a percentage."""
        total_matches = self.total_wins + self.total_losses
        if total_matches == 0:
            return 0.0
        return round((self.total_wins / total_matches) * 100, 1)

    def event_winrate(self):
        """Return the percentage of events that count as won."""
        if self.total_events == 0:
            return 0.0
        return round((self.events_won / self.total_events) * 100, 1)

    def shop_comparison(self):
        """Compare the active view with the shop (see Economy.shop_comparison)."""
        return self.economy.shop_comparison(
            self.total_gold_spent, self.total_packs, self.gem_balance, self.total_events,
            per_deck=self.deck_filter is not None)

    def has_runs(self):
        """True if at least one run of any event has ever been recorded."""
        return any(self.read_events_file(path) for path in self._month_files())

    def overall_gem_balance(self):
        """Gems won minus gems spent over ALL the months and ALL the events, plus the manual movements.
        The gems set aside do not count, but the entries paid with gems always do: those were really spent.
        MTGA has a single gem wallet, which does not reset when a month starts."""
        balance = sum(movement["amount"] for movement in self.read_gem_movements())
        for path in self._month_files():
            for ev in self.read_events_file(path):
                economy = self.economies[ev["event"]]
                if not ev["aside"]:
                    balance += economy.get_event_reward(ev["wins"], ev["date"])[0]
                if ev["method"] == "gemme":
                    balance -= economy.event_type.gem_cost
        return balance

    def get_event_history(self, filtered=True):
        """Return the runs of the active view (newest first).
        With filtered=False the deck filter is ignored, the type of event is not."""
        if self.mode == "month":
            events = self.read_events_file(self.month_file(month_key=self.selected_month))
        else:
            events = []
            for path in self._month_files():
                events.extend(self.read_events_file(path))
        events = [ev for ev in events if (
            self.passes_filter(ev["deck"], ev["event"]) if filtered else ev["event"] == self.event_type.key)]
        # The sort is stable: within the same day the insertion order is kept
        events.sort(key=lambda ev: parse_date(ev["date"]) or datetime.min)
        return events[::-1]
