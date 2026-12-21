from bisect import bisect_right
from datetime import datetime
from math import ceil, comb
import json
import os
import random
import re
import time

import paths


class EventManager:
    # Event and shop costs
    gold_cost = 2500
    gem_cost = 375
    shop_pack_cost = 1000
    packs_per_golden = 10

    DATA_DIR = paths.DATA_DIR
    IMPORTED_FILE = os.path.join(DATA_DIR, "log_importati.txt")
    METHODS_FILE = os.path.join(DATA_DIR, "metodi_ingresso.json")

    MTGA_LOG_DIR = paths.MTGA_LOG_DIR
    MTGA_LOG_PATH = os.path.join(MTGA_LOG_DIR, "Player.log")
    PREVIOUS_LOG_PATH = os.path.join(MTGA_LOG_DIR, "Player-prev.log")

    # Keywords that exclude BO3 and other formats from the import
    EVENT_EXCLUSIONS = (
        "trad", "bo3", "bestof3", "alchemy", "historic", "timeless",
        "explorer", "pioneer", "brawl", "draft", "sealed", "mwm"
    )

    # BO1 rewards: key = wins, value = (gems, packs, pip).
    # If Wizards changes the rewards, append an entry with its start date and leave the previous
    # ones alone: each run uses the table in force on its day, so the history does not change.
    reward_tables = [
        (datetime.min, {
            0: (25, 0, 0),
            1: (50, 0, 0),
            2: (75, 1, 0),
            3: (200, 1, 0),
            4: (300, 1, 0),
            5: (400, 2, 0),
            6: (450, 2, 0),
            7: (500, 3, 1)
        }),
    ]
    rewards = reward_tables[-1][1]  # current rewards, used by the simulator

    # Values written in the saved files (gold / gems): changing them would break the existing data
    VALID_METHODS = ("oro", "gemme")

    def __init__(self):
        """Set up the manager, create the data folder if missing and load the current month."""
        os.makedirs(self.DATA_DIR, exist_ok=True)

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

    def month_file(self, date_str=None, month_key=None):
        """Return the path of the monthly file (from a 'YYYY_MM' key, a 'dd/mm/yyyy' date or the current month)."""
        if month_key:
            return os.path.join(self.DATA_DIR, f"eventi_{month_key}.txt")
        if date_str:
            try:
                dt = datetime.strptime(date_str, "%d/%m/%Y")
                return os.path.join(self.DATA_DIR, dt.strftime("eventi_%Y_%m.txt"))
            except ValueError:
                pass
        file_name = datetime.now().strftime("eventi_%Y_%m.txt")
        return os.path.join(self.DATA_DIR, file_name)

    def _month_files(self):
        """Paths of all the monthly files, oldest first."""
        try:
            names = os.listdir(self.DATA_DIR)
        except OSError:
            return []
        return [
            os.path.join(self.DATA_DIR, n) for n in sorted(names)
            if re.match(r"^eventi_\d{4}_\d{2}\.txt$", n)
        ]

    def list_recorded_months(self):
        """'YYYY_MM' keys of the recorded months, newest first; the current month is always included."""
        keys = {datetime.now().strftime("%Y_%m")}
        for path in self._month_files():
            keys.add(os.path.basename(path)[7:14])
        return sorted(keys, reverse=True)

    @staticmethod
    def clean_deck_name(name):
        """Deck name fit for the file: no ';' or newlines; precons '?=?Loc/.../Name' become 'Name'."""
        name = str(name or "").strip()
        if name.startswith("?=?Loc/"):
            name = name.rsplit("/", 1)[-1]
        return " ".join(name.replace(";", ",").split())[:60]

    @staticmethod
    def _event_line(date, wins, losses, method, deck):
        """Format: date;wins;losses;method[;deck] (the deck is optional, compatible with the old files)."""
        line = f"{date};{wins};{losses};{method}"
        return (line + f";{deck}" if deck else line) + "\n"

    @staticmethod
    def _parse_date(text):
        """A 'dd/mm/yyyy' date as datetime, None if it is not valid."""
        try:
            return datetime.strptime(text or "", "%d/%m/%Y")
        except ValueError:
            return None

    def add_event(self, wins, losses, payment_method, custom_date=None, deck="", uncertain=False):
        """Save a new event to the file of the right month and update the totals in memory.
        With uncertain=True the currency is only assumed: in the file the method is followed by '?'.
        Return {"file", "index"} of the written line."""
        date = custom_date if custom_date else datetime.now().strftime("%d/%m/%Y")
        deck = self.clean_deck_name(deck)
        target_path = self.month_file(date)

        lines = self._read_lines(target_path, "surrogateescape") if os.path.exists(target_path) else []
        lines.append(self._event_line(
            date, wins, losses, payment_method + ("?" if uncertain else ""), deck))
        self._write_lines(target_path, lines)

        active_path = self.month_file(month_key=self.selected_month)
        if (self.mode == "lifetime" or target_path == active_path) and self.passes_filter(deck):
            self.add_to_totals(wins, losses, payment_method, date)
        return {"file": target_path, "index": len(lines) - 1}

    def passes_filter(self, deck):
        """True if a run with this deck passes the active filter."""
        return self.deck_filter is None or deck == self.deck_filter

    def set_deck_filter(self, deck):
        """Filter statistics and history by deck (None = all) and reload the view."""
        self.deck_filter = deck
        self._reload_active_view()

    def list_decks(self):
        """All the recorded decks (over all months), most played first; the unrecorded one ("") comes last."""
        counts = {}
        for path in self._month_files():
            for ev in self.read_events_file(path):
                counts[ev["deck"]] = counts.get(ev["deck"], 0) + 1
        return sorted(counts, key=lambda m: (m == "", -counts[m], m.lower()))

    def add_to_totals(self, wins, losses, payment_method, date=None):
        """Add the rewards and subtract the costs of a single event in the active totals."""
        prizes = self.get_event_reward(wins, date)

        self.gem_balance += prizes[0]
        self.total_packs += prizes[1]
        self.total_pip += prizes[2]

        self.total_wins += wins
        self.total_losses += losses
        self.total_events += 1

        if wins >= 4:
            self.events_won += 1

        if payment_method == "oro":
            self.total_gold_spent += self.gold_cost
        elif payment_method == "gemme":
            self.gem_balance -= self.gem_cost

    @staticmethod
    def _read_lines(file_path, errors="replace"):
        """Non-empty lines of the file: the index of each event is its position in this list."""
        with open(file_path, "r", encoding="utf-8", errors=errors) as f:
            return [r for r in f if r.strip()]

    @staticmethod
    def _write_lines(file_path, lines):
        paths.write_file(file_path, "".join(r if r.endswith("\n") else r + "\n" for r in lines))

    def read_events_file(self, file_path):
        """Read a monthly file and return a list of dictionaries with the references to the line."""
        if not os.path.exists(file_path):
            return []

        events = []
        for idx, line in enumerate(self._read_lines(file_path)):
            parts = line.strip().split(";", 4)
            try:
                date, wins, losses, payment_method = parts[:4]
                wins, losses = int(wins), int(losses)
            except ValueError:
                continue  # damaged line: skip it without stopping the program
            uncertain = payment_method.endswith("?")
            payment_method = payment_method.rstrip("?")
            events.append({
                "file": file_path,
                "index": idx,
                "date": date,
                "wins": wins,
                "losses": losses,
                "method": payment_method if payment_method in self.VALID_METHODS else "oro",
                "uncertain": uncertain,
                "deck": parts[4].strip() if len(parts) > 4 else ""
            })
        return events

    def delete_event(self, file_path, line_index):
        """Remove a specific line from the file and recompute the totals."""
        if not os.path.exists(file_path):
            return

        lines = self._read_lines(file_path, "surrogateescape")
        if 0 <= line_index < len(lines):
            lines.pop(line_index)
            self._write_lines(file_path, lines)

        self._reload_active_view()

    def update_event(self, file_path, line_index, new_wins, new_losses, new_method, deck=None,
                        date=None):
        """Update an existing line and recompute. With deck=None or date=None the saved value is kept.
        If the date changes month, the line moves to the file of that month.
        Return {"file", "index"} of the updated line (None if it does not exist)."""
        if not os.path.exists(file_path):
            return None

        lines = self._read_lines(file_path, "surrogateescape")
        if not 0 <= line_index < len(lines):
            return None
        parts = lines[line_index].strip().split(";", 4)
        if deck is None:
            deck = parts[4] if len(parts) > 4 else ""
        destination = self.month_file(date) if date and date != parts[0] else file_path
        if destination == file_path:
            lines[line_index] = self._event_line(
                date or parts[0], new_wins, new_losses, new_method, self.clean_deck_name(deck))
            self._write_lines(file_path, lines)
            position = {"file": file_path, "index": line_index}
        else:
            # Add first, remove later: an interruption can leave a duplicate but never lose the run
            position = self.add_event(new_wins, new_losses, new_method, date, deck)
            lines.pop(line_index)
            self._write_lines(file_path, lines)

        self._reload_active_view()
        return position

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
            if self.passes_filter(ev["deck"]):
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
                if self.passes_filter(ev["deck"]):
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
        """Return the percentage of events finished with at least 4 wins (counted as won)."""
        if self.total_events == 0:
            return 0.0
        return round((self.events_won / self.total_events) * 100, 1)

    def get_event_reward(self, wins, date=None):
        """(gems, packs, pip) for those wins, with the rewards in force on the 'dd/mm/yyyy' date (default: current)."""
        day = self._parse_date(date)
        prizes = self.rewards if day is None else next(
            table for start, table in reversed(self.reward_tables) if start <= day)
        return prizes.get(wins, (0, 0, 0))

    def affordable_gem_entries(self, balance=None):
        """How many extra entries the given gem balance can pay for (default: the balance of the view)."""
        balance = self.gem_balance if balance is None else balance
        return max(0, balance) // self.gem_cost

    # =========================================================================
    # ECONOMIC BALANCE OF A RUN
    # =========================================================================
    # Store reference: 1 pack = 1,000 gold = 200 gems (so 1,000 gold = 200 gems)
    pack_gem_value = 200

    def cost_in_gems(self, method):
        """Entry cost expressed in gems: 375 if paid with gems, 2,500 gold = 500 if paid with gold."""
        if method == "gemme":
            return self.gem_cost
        return self.gold_cost * self.pack_gem_value // self.shop_pack_cost

    def event_balance(self, wins, method, date=None):
        """
        Balance of a run, keeping the resources apart:
        - liquid_eq: gems received minus the entry cost in gems (the currency that pays for new entries)
        - net_eq: same as above, but also counting the packs at the store price (for comparison only:
          packs do not become gems and do not enter the balance)
        Play-In Points have no store price and are left out of the value.
        Outcome: 'max' (7 wins), 'loss' (net < 0), 'profit' (the gems alone pay back the
        entry), 'partial' (even or positive only thanks to the packs).
"""
        gems, packs, pip = self.get_event_reward(wins, date)
        cost_eq = self.cost_in_gems(method)
        packs_value = packs * self.pack_gem_value
        net = gems + packs_value - cost_eq
        liquid = gems - cost_eq

        if wins >= max(self.rewards):
            outcome = "max"
        elif net < 0:
            outcome = "loss"
        elif liquid >= 0:
            outcome = "profit"
        else:
            outcome = "partial"

        return {
            "wins": wins,
            "method": "gemme" if method == "gemme" else "oro",
            "gold_cost": self.gold_cost if method != "gemme" else 0,
            "gem_cost": self.gem_cost if method == "gemme" else 0,
            "cost_eq": cost_eq,
            "gems": gems,
            "packs": packs,
            "pip": pip,
            "packs_value_eq": packs_value,
            "value_eq": gems + packs_value,
            "liquid_eq": liquid,
            "net_eq": net,
            "outcome": outcome,
        }

    def overall_gem_balance(self):
        """Gems won minus gems spent over ALL the months: gems do not reset when a month starts."""
        balance = 0
        for path in self._month_files():
            for ev in self.read_events_file(path):
                balance += self.get_event_reward(ev["wins"], ev["date"])[0]
                if ev["method"] == "gemme":
                    balance -= self.gem_cost
        return balance

    def deck_vs_shop(self, packs, net_gems, gold):
        """Packs more (or less) than the shop for a single deck, also counting the gems at the store price.
        Without the gems, a deck played with gem entries would look free."""
        return round(packs + net_gems / self.pack_gem_value - sum(self.shop_packs(gold)), 1)

    def deck_summary(self, events):
        """Statistics by deck over the given events, from the most to the least played deck."""
        groups = {}
        for ev in events:
            g = groups.setdefault(ev.get("deck", ""), {
                "deck": ev.get("deck", ""), "run": 0, "wins": 0, "losses": 0,
                "events_won": 0, "packs": 0, "pip": 0, "net_gems": 0, "gold": 0,
            })
            gems, packs, pip = self.get_event_reward(ev["wins"], ev.get("date"))
            g["run"] += 1
            g["wins"] += ev["wins"]
            g["losses"] += ev["losses"]
            g["events_won"] += ev["wins"] >= 4
            g["packs"] += packs
            g["pip"] += pip
            g["net_gems"] += gems - (self.gem_cost if ev["method"] == "gemme" else 0)
            g["gold"] += self.gold_cost if ev["method"] == "oro" else 0
        for g in groups.values():
            matches = g["wins"] + g["losses"]
            g["wr"] = round(g["wins"] / matches * 100, 1) if matches else 0.0
            g["event_wr"] = round(g["events_won"] / g["run"] * 100, 1)
            g["vs_shop"] = self.deck_vs_shop(g["packs"], g["net_gems"], g["gold"])
        return sorted(groups.values(), key=lambda g: (g["deck"] == "", -g["run"], -g["wr"]))

    def get_event_history(self, filtered=True):
        """Return the list of events for the active view (newest first).
        With filtered=False the deck filter is ignored."""
        if self.mode == "month":
            events = self.read_events_file(self.month_file(month_key=self.selected_month))
        else:
            events = []
            for path in self._month_files():
                events.extend(self.read_events_file(path))
        if filtered:
            events = [ev for ev in events if self.passes_filter(ev["deck"])]
        # The sort is stable: within the same day the insertion order is kept
        events.sort(key=lambda ev: self._parse_date(ev["date"]) or datetime.min)
        return events[::-1]

    # =========================================================================
    # AUTOMATIC PARSER OF THE MTG ARENA LOG (Player.log)
    # =========================================================================
    # Only the lines containing one of these texts are decoded as JSON:
    # the rest of the log (game messages, often huge) is skipped without parsing it.
    _RE_RELEVANT_LINE = re.compile(r"CourseId|EntryCurrency|EventPayEntry|CurrencyType|GoldDelta|GemsDelta")
    _RE_LOG_DATE = re.compile(r"\b(\d{1,4})[/.\-](\d{1,2})[/.\-](\d{1,4})[ T,]+\d{1,2}:\d{2}:\d{2}")
    _DECODER = json.JSONDecoder()

    def _load_imported_ids(self):
        if not os.path.exists(self.IMPORTED_FILE):
            return set()
        with open(self.IMPORTED_FILE, "r", encoding="utf-8") as f:
            return {line.strip() for line in f if line.strip()}

    def _save_imported_id(self, run_id):
        with open(self.IMPORTED_FILE, "a", encoding="utf-8") as f:
            f.write(f"{run_id}\n")

    def _load_saved_methods(self):
        if not os.path.exists(self.METHODS_FILE):
            return {}
        try:
            with open(self.METHODS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _store_methods(self, methods):
        try:
            course_keys = [k for k in methods.keys() if not k.startswith("_")]
            if len(course_keys) > 600:  # method and deck of the last ~300 courses
                for old_key in course_keys[:-600]:
                    methods.pop(old_key, None)
            paths.write_file(self.METHODS_FILE, json.dumps(methods))
        except Exception:
            pass

    @classmethod
    def _is_standard_bo1_event(cls, ev_name):
        """Tell whether MTGA's internal event name is a Standard Event BO1."""
        if not ev_name:
            return False
        lower_name = str(ev_name).lower()
        if any(excluded in lower_name for excluded in cls.EVENT_EXCLUSIONS):
            return False
        return "constructed_event" in lower_name or "standard_event" in lower_name

    @staticmethod
    def _method_from_currency(value):
        """'Gem'/'Gems' -> gems, 'Gold'/'Coins' -> gold, anything else (e.g. 'None', token) -> None."""
        v = str(value).lower()
        if "gem" in v:
            return "gemme"
        if "gold" in v or "coin" in v:
            return "oro"
        return None

    def _infer_date_order(self, dates):
        """The date format in the log depends on the Windows language: infer it from the values > 12."""
        for a, b, _c in dates:
            if len(a) == 4:
                continue
            if int(a) > 12:
                return "dmy"
            if int(b) > 12:
                return "mdy"
        return None

    def _normalize_date(self, a, b, c):
        """Convert a date from the log to 'dd/mm/yyyy'. Return None if it is not valid."""
        def make(year, month, day):
            try:
                return datetime(year + 2000 if year < 100 else year, month, day)
            except ValueError:
                return None

        if len(a) == 4:
            date = make(int(a), int(b), int(c))
        elif self._date_order == "mdy":
            date = make(int(c), int(a), int(b))
        elif self._date_order == "dmy":
            date = make(int(c), int(b), int(a))
        else:
            # Format still unknown and day <= 12: use the interpretation closest to today
            today = datetime.now()
            candidates = [d for d in (make(int(c), int(b), int(a)), make(int(c), int(a), int(b))) if d]
            date = min(candidates, key=lambda d: abs((today - d).total_seconds()), default=None)
        return date.strftime("%d/%m/%Y") if date else None

    def _relevant_blocks(self, text):
        """
        Return [('dd/mm/yyyy' date, JSON object)] only for the lines about events, entries
        or payments. The text is parsed in ~1 MB chunks (cut at line ends) with a short pause
        between them, so the window stays responsive even with huge logs.
"""
        blocks = []
        start, step = 0, 1024 * 1024
        while start < len(text):
            end = text.rfind("\n", start, start + step) + 1
            if end <= start:
                end = text.find("\n", start + step) + 1 or len(text)
            blocks.extend(self._blocks_in_chunk(text[start:end]))
            start = end
            time.sleep(0.002)
        return blocks

    def _blocks_in_chunk(self, text):
        # Only the dates in the headers count: those inside a JSON (e.g. when an event ends)
        # do not tell when the line was written
        found_dates = []
        for m in self._RE_LOG_DATE.finditer(text):
            before = text[text.rfind("\n", 0, m.start()) + 1:m.start()]
            if "{" not in before and '"' not in before:
                found_dates.append((m.start(), m.groups()))
        if self._date_order is None:
            self._date_order = self._infer_date_order([g for _p, g in found_dates])
        positions = [p for p, _g in found_dates]
        normalized_dates = [self._normalize_date(*g) for _p, g in found_dates]

        blocks = []
        covered_until = 0
        for m in self._RE_RELEVANT_LINE.finditer(text):
            if m.start() < covered_until:
                continue
            line_start = text.rfind("\n", 0, m.start()) + 1
            brace = text.find("{", line_start, m.start())
            line_end = text.find("\n", m.start())
            if line_end < 0:
                line_end = len(text)
            if brace < 0:
                covered_until = line_end
                continue
            try:
                obj, end = self._DECODER.raw_decode(text, brace)
            except ValueError:
                covered_until = line_end
                continue
            covered_until = end

            # Date: the last one found before the block (or, if missing, the one from the previous piece of log)
            k = bisect_right(positions, brace) - 1
            date = None
            while k >= 0 and date is None:
                date = normalized_dates[k]
                k -= 1
            blocks.append((date or self._last_log_date or datetime.now().strftime("%d/%m/%Y"), obj))

        last_valid = next((d for d in reversed(normalized_dates) if d), None)
        if last_valid:
            self._last_log_date = last_valid
        return blocks

    @staticmethod
    def _children(node):
        """Child values of a JSON node; strings that contain JSON (e.g. 'request') are opened."""
        values = node.values() if isinstance(node, dict) else node
        for value in values:
            if isinstance(value, (dict, list)):
                yield value
            elif isinstance(value, str) and value.startswith("{") and len(value) > 2:
                try:
                    yield json.loads(value)
                except ValueError:
                    pass

    def _find_payments(self, node, methods):
        """First pass: how the entry of each course was paid."""
        if isinstance(node, dict):
            # a) Actual charge in the inventory: {"Source":"EventPayEntry","SourceId":<CourseId>,"InventoryGold":-2500}
            if str(node.get("Source", "")).lower() == "eventpayentry":
                gems = node.get("InventoryGems") or 0
                gold = node.get("InventoryGold") or 0
                method = "gemme" if isinstance(gems, int) and gems < 0 else (
                    "oro" if isinstance(gold, int) and gold < 0 else None)
                course_ref = str(node.get("SourceId") or "")
                if method and course_ref:
                    methods[course_ref] = method

            # b) Entry request: {"EventName":"Constructed_Event_2026","EntryCurrencyType":"Gem"}
            name = node.get("EventName") or node.get("InternalEventName") or node.get("eventName") or ""
            if self._is_standard_bo1_event(name):
                for key, value in node.items():
                    if "currency" in key.lower() and isinstance(value, str):
                        method = self._method_from_currency(value)
                        if method:
                            methods["_evento:" + str(name).lower()] = method
                            methods["_ultimo_metodo"] = method

            # c) Old formats with an inventory change
            for delta_key in ("Delta", "delta", "InventoryDelta", "inventoryDelta"):
                delta = node.get(delta_key)
                if isinstance(delta, dict):
                    gold_d = delta.get("GoldDelta", delta.get("goldDelta"))
                    gems_d = delta.get("GemsDelta", delta.get("gemsDelta"))
                    if gold_d == -self.gold_cost:
                        methods["_ultimo_metodo"] = "oro"
                    elif gems_d == -self.gem_cost:
                        methods["_ultimo_metodo"] = "gemme"

        if isinstance(node, (dict, list)):
            for child in self._children(node):
                self._find_payments(child, methods)

    def _find_courses(self, node, block_date, methods, finished_runs):
        """Second pass: match the new courses with their payment and collect the finished runs."""
        if isinstance(node, dict):
            ev_name = node.get("InternalEventName") or node.get("EventName") or node.get("eventName") or ""
            course_id = str(node.get("CourseId") or node.get("courseId") or "")

            if course_id and self._is_standard_bo1_event(ev_name):
                module = str(node.get("CurrentModule") or node.get("currentModule") or "")
                wins = node.get("CurrentWins", node.get("currentWins"))
                losses = node.get("CurrentLosses", node.get("currentLosses"))
                if wins is None and isinstance(node.get("WinLossRecord"), dict):
                    wins = node["WinLossRecord"].get("Wins")
                    losses = node["WinLossRecord"].get("Losses")

                # A course just created (0-0) belongs to the entry just paid
                event_key = "_evento:" + str(ev_name).lower()
                if event_key in methods and not wins and not losses:
                    entry_method = methods.pop(event_key)
                    methods.setdefault(course_id, entry_method)

                # The chosen deck appears in the course from the first match on
                summary = node.get("CourseDeckSummary")
                if isinstance(summary, dict) and summary.get("Name"):
                    methods["mazzo:" + course_id] = self.clean_deck_name(summary["Name"])

                # MTGA may omit the counter that is zero (e.g. a 0-3 run)
                if wins is not None or losses is not None:
                    wins, losses = wins or 0, losses or 0

                if isinstance(wins, int) and isinstance(losses, int):
                    run_finished = module in {"ClaimPrize", "Complete", "EventComplete"} or wins == 7 or losses == 3
                    valid_score = (wins == 7 and 0 <= losses <= 2) or (losses == 3 and 0 <= wins <= 6)
                    # A finished run shows up again in later logs: the date of the first time counts
                    if run_finished and valid_score and course_id not in finished_runs:
                        finished_runs[course_id] = {
                            "uid": course_id,
                            "date": block_date,
                            "wins": wins,
                            "losses": losses,
                        }

        if isinstance(node, (dict, list)):
            for child in self._children(node):
                self._find_courses(child, block_date, methods, finished_runs)

    def _analyze_text(self, text, methods, finished_runs):
        for block_date, block in self._relevant_blocks(text):
            self._find_payments(block, methods)
            self._find_courses(block, block_date, methods, finished_runs)

    def _import_runs(self, finished_runs, methods):
        """Save the finished runs that have not been imported yet and return the new ones."""
        for uid in list(self._pending_ids):
            self._save_imported_id(uid)
            self._pending_ids.discard(uid)
        already_imported = self._load_imported_ids()
        new_runs = []
        for uid, data in finished_runs.items():
            if uid in already_imported:
                continue
            known = methods.get(uid)
            data["method"] = known or methods.get("_ultimo_metodo") or "oro"
            data["uncertain"] = not known
            data["deck"] = methods.get("mazzo:" + uid, "")
            self.add_event(
                data["wins"], data["losses"], data["method"], custom_date=data["date"], deck=data["deck"],
                uncertain=data["uncertain"])
            self._pending_ids.add(uid)
            self._save_imported_id(uid)
            self._pending_ids.discard(uid)
            new_runs.append(data)
        return new_runs

    @staticmethod
    def _read_from(path, offset):
        """Read from byte `offset` to the last complete line. Return (text, new_offset)."""
        with open(path, "rb") as f:
            f.seek(offset)
            data = f.read()
        cut = data.rfind(b"\n") + 1
        # Decode in pieces (cut at line ends) so the thread often gives way to the UI
        pieces, start, step = [], 0, 2 * 1024 * 1024
        while start < cut:
            end = data.rfind(b"\n", start, min(cut, start + step)) + 1 or cut
            if end <= start:
                end = cut
            pieces.append(data[start:end].decode("utf-8", errors="replace"))
            start = end
            time.sleep(0)
        return "".join(pieces), offset + cut

    def sync_from_mtga_log(self, custom_path=None, only_new=False):
        """
        Read MTGA's Player.log, extract the finished Standard Event BO1 runs that are
        not recorded yet and import them with the real date from the log.
        With only_new=True only the part of the log written since the last read is parsed.
"""
        path = custom_path or self.MTGA_LOG_PATH
        if not os.path.exists(path):
            self._log_offset = None
            return {
                "status": "file_not_found",
                "imported": 0,
                "message": f"Player.log not found in:\n{path}\n\nMake sure MTG Arena is installed on this PC."
            }

        methods = self._load_saved_methods()
        methods_before = json.dumps(methods, sort_keys=True)
        finished_runs = {}

        try:
            stat = os.stat(path)
            # MTGA recreates Player.log at every start: in that case, read again from the beginning.
            # Outside Windows st_ctime changes at every write, so there the inode is checked instead.
            file_id = stat.st_ctime if os.name == "nt" else stat.st_ino
            if stat.st_size < (self._log_offset or 0) or file_id != self._log_file_id:
                self._log_offset = None
            full_read = not only_new or self._log_offset is None
            if full_read:
                self._log_offset = 0
                self._last_log_date = None
                self._date_order = None
                # Log of the previous session: payments and runs finished while the app was closed
                if os.path.exists(self.PREVIOUS_LOG_PATH) and custom_path is None:
                    previous_text, _ = self._read_from(self.PREVIOUS_LOG_PATH, 0)
                    self._analyze_text(previous_text, methods, finished_runs)
                    self._last_log_date = None
                    self._date_order = None
            elif stat.st_size == self._log_offset:
                return {"status": "nothing_new", "imported": 0, "message": ""}

            self._log_file_id = file_id
            content, self._log_offset = self._read_from(path, self._log_offset)
        except Exception as e:
            self._log_offset = None
            return {"status": "error", "imported": 0, "message": str(e)}

        try:
            self._analyze_text(content, methods, finished_runs)
            if json.dumps(methods, sort_keys=True) != methods_before:
                self._store_methods(methods)
            newly_imported = self._import_runs(finished_runs, methods)
        except Exception:
            self._log_offset = None  # the next read starts from the beginning, so no run is lost
            raise

        if newly_imported:
            self._reload_active_view()
            return {
                "status": "ok",
                "imported": len(newly_imported),
                "details": newly_imported,
                "message": f"Imported {len(newly_imported)} new Standard Event BO1 run(s) from the MTGA log!"
            }

        detailed_enabled = (
            "CourseId" in content
            or "UnityCrossThreadLogger" in content
            or re.search(r"(?i)detailed logs:\s*enabled", content) is not None
        )
        if full_read and not detailed_enabled and not only_new:
            return {
                "status": "logs_disabled",
                "imported": 0,
                "message": (
                    "MTG Arena's 'Detailed Logs' seem to be turned off.\n\n"
                    "To enable them:\n"
                    "1. Open MTG Arena -> Settings (gear icon, top right)\n"
                    "2. Go to 'Account'\n"
                    "3. Tick 'Detailed Logs (Plugin Support)' and restart the game."
                )
            }

        return {
            "status": "nothing_new",
            "imported": 0,
            "message": "No new finished Standard Event BO1 run found in the current MTGA log."
        }

    # =========================================================================
    # MONTE CARLO SIMULATOR
    # =========================================================================
    max_simulated_runs = 10000  # with a high win rate gems pay for every run and the gold would never run out

    @staticmethod
    def _outcome_distribution(p):
        """
        Exact probabilities of every final result (wins, losses) of a BO1 run
        (it ends at 7 wins or 3 losses). This way each run costs a single random number.
"""
        q = 1.0 - p
        outcomes, cumulative, total = [], [], 0.0
        for v in range(7):          # run ended by 3 losses: the last match is a loss
            outcomes.append((v, 3))
            total += comb(v + 2, v) * p ** v * q ** 3
            cumulative.append(total)
        for s in range(3):          # run ended by 7 wins: the last match is a win
            outcomes.append((7, s))
            total += comb(6 + s, s) * p ** 7 * q ** s
            cumulative.append(total)
        cumulative[-1] = max(cumulative[-1], 1.0)
        return outcomes, cumulative

    def _run_single_cycle(self, distribution, num_events=None, starting_gold=None, keep_history=True):
        """Run a single simulation cycle, reinvesting the gems won."""
        outcomes, cumulative = distribution
        rand = random.random
        rewards = self.rewards
        gem_cost, gold_cost = self.gem_cost, self.gold_cost

        sim_history = [] if keep_history else None
        gold_left = starting_gold if starting_gold is not None else 0
        gold_spent = gem_balance = total_packs = total_pip = 0
        match_wins = match_losses = events_won = 0
        gold_entries = gem_entries = idx = 0
        limit = num_events if num_events is not None else self.max_simulated_runs

        while idx < limit:
            if num_events is None and gem_balance < gem_cost and gold_left < gold_cost:
                break
            idx += 1

            if gem_balance >= gem_cost:
                gem_balance -= gem_cost
                used_method = "gemme"
                gem_entries += 1
            else:
                gold_left -= gold_cost if starting_gold is not None else 0
                gold_spent += gold_cost
                used_method = "oro"
                gold_entries += 1

            v, s = outcomes[bisect_right(cumulative, rand())] if cumulative[-1] > 0 else (0, 3)
            gems_won, packs_won, pip_won = rewards[v]

            gem_balance += gems_won
            total_packs += packs_won
            total_pip += pip_won
            match_wins += v
            match_losses += s
            if v >= 4:
                events_won += 1

            if keep_history:
                sim_history.append({
                    "number": idx,
                    "wins": v,
                    "losses": s,
                    "method": used_method,
                    "gems": gems_won,
                    "packs": packs_won,
                    "pip": pip_won,
                })

        shop_packs, shop_golden = self.shop_packs(gold_spent)

        return {
            "history": sim_history,
            "num_events": idx,
            "interrupted": num_events is None and idx >= limit,
            "gold_spent": gold_spent,
            "gold_left": gold_left,
            "gold_entries": gold_entries,
            "gem_entries": gem_entries,
            "gem_balance": gem_balance,
            "extra_entries": gem_balance // gem_cost,
            "total_packs": total_packs,
            "total_pip": total_pip,
            "match_wins": match_wins,
            "match_losses": match_losses,
            "events_won": events_won,
            "shop_packs": shop_packs,
            "shop_golden_packs": shop_golden,
            "pack_difference": total_packs - shop_packs - shop_golden
        }

    def simulate_events(self, winrate_pct, num_events=None, starting_gold=None, average_cycles=500):
        """Simulate a detailed cycle + compute the expected average over `average_cycles` repetitions."""
        win_probability = max(0.0, min(1.0, winrate_pct / 100.0))
        distribution = self._outcome_distribution(win_probability)

        result = self._run_single_cycle(distribution, num_events, starting_gold, keep_history=True)

        total_matches = result["match_wins"] + result["match_losses"]
        result["actual_match_wr"] = round((result["match_wins"] / total_matches) * 100, 1) if total_matches else 0.0
        result["event_wr"] = round((result["events_won"] / result["num_events"]) * 100, 1) if result["num_events"] else 0.0

        sum_diff = sum_runs = sum_pip = sum_gems_left = 0
        sum_shop = sum_golden = interrupted = 0
        cycle_packs = []
        for _ in range(average_cycles):
            c = self._run_single_cycle(distribution, num_events, starting_gold, keep_history=False)
            sum_diff += c["pack_difference"]
            interrupted += c["interrupted"]
            cycle_packs.append(c["total_packs"])
            sum_runs += c["num_events"]
            sum_pip += c["total_pip"]
            sum_gems_left += c["gem_balance"]
            sum_shop += c["shop_packs"]
            sum_golden += c["shop_golden_packs"]
        sum_packs = sum(cycle_packs)

        # Likely range: 8 simulations out of 10 end between the 10th and the 90th percentile
        cycle_packs.sort()
        result["pack_range"] = (
            cycle_packs[int(0.1 * (average_cycles - 1))], cycle_packs[int(round(0.9 * (average_cycles - 1)))]
        ) if average_cycles else (0, 0)
        result["avg_shop_packs"] = round(sum_shop / average_cycles) if average_cycles else 0
        result["avg_shop_golden"] = round(sum_golden / average_cycles) if average_cycles else 0
        result["avg_cycles"] = average_cycles
        result["interrupted_cycles"] = interrupted
        result["avg_pack_diff"] = round(sum_diff / average_cycles, 1)
        result["avg_packs"] = round(sum_packs / average_cycles, 1)
        result["avg_runs"] = round(sum_runs / average_cycles, 1)
        result["avg_pip"] = round(sum_pip / average_cycles, 1)
        result["avg_gems_left"] = round(sum_gems_left / average_cycles)

        return result

    def breakeven_winrate(self):
        """Match win rate (in %) from which events give more packs than the shop for the same gold.

        Each gold entry yields its packs plus some gems, which pay for other entries:
        reinvesting forever, a gold entry is worth packs / (1 - gems/gem_cost) packs.
        With the same gold the shop gives gold_cost / shop_pack_cost, plus 1 Golden Pack
        every `packs_per_golden` (counted as one pack).
"""
        shop_packs = self.gold_cost / self.shop_pack_cost * (1 + 1 / self.packs_per_golden)
        low, high = 0.0, 1.0
        for _ in range(40):
            mid = (low + high) / 2
            if self.packs_per_gold_entry(mid) >= shop_packs:
                high = mid
            else:
                low = mid
        return ceil(high * 100)    # first whole win rate that is already positive

    def _averages_per_run(self, p):
        """Average (gems, packs) of a run with probability p of winning each match."""
        outcomes, cumulative = self._outcome_distribution(p)
        gems = packs = previous = 0.0
        for (v, _s), c in zip(outcomes, cumulative):
            g, b, _pip = self.rewards[v]
            gems += (c - previous) * g
            packs += (c - previous) * b
            previous = c
        return gems, packs

    def packs_per_gold_entry(self, p):
        """Packs a gold entry yields on average, reinvesting the gems won forever
        (inf if the average gems of a run are already enough to pay for the next one)."""
        gems, packs = self._averages_per_run(p)
        if gems >= self.gem_cost:
            return float("inf")
        return packs / (1 - gems / self.gem_cost)

    def winrate_table(self, first=48, last=66, gold=10000):
        """For each whole win rate: (win rate, average packs, difference from the shop) spending `gold`.
        Also return the first win rate from which the gems won pay for the next run on their own."""
        entries = gold / self.gold_cost
        shop = gold / self.shop_pack_cost * (1 + 1 / self.packs_per_golden)
        rows = []
        for wr in range(first, last + 1):
            packs = self.packs_per_gold_entry(wr / 100) * entries
            rows.append((wr, packs, packs - shop))
        self_sustaining = next(
            (wr for wr in range(last + 1, 101) if self._averages_per_run(wr / 100)[0] >= self.gem_cost), None)
        return rows, shop, self_sustaining

    def shop_packs(self, gold):
        """(packs, Golden Packs) the shop gives for this gold: 1 Golden Pack every `packs_per_golden` packs."""
        packs = gold // self.shop_pack_cost
        return packs, packs // self.packs_per_golden

    # MTGA wildcard track: 1 rare wildcard every 6 packs opened, and every 30 packs that one is mythic
    packs_per_wc = 6
    packs_per_mythic_wc = 30

    def estimate_track_wildcards(self, packs):
        """(rares, mythics) guaranteed by the wildcard track alone for these packs (without those found in the packs)."""
        mythics = packs // self.packs_per_mythic_wc
        return packs // self.packs_per_wc - mythics, mythics

    def shop_comparison(self):
        """Compare the packs won in events with those the shop would sell.
        The shop's Golden Packs count as one pack each.
        With the deck filter the comparison also includes the gems (see deck_vs_shop)."""
        shop_packs, shop_golden_packs = self.shop_packs(self.total_gold_spent)
        pack_difference = self.total_packs - shop_packs - shop_golden_packs
        extra_entries = self.affordable_gem_entries()
        per_deck = self.deck_filter is not None
        if per_deck:
            pack_difference = self.deck_vs_shop(self.total_packs, self.gem_balance, self.total_gold_spent)
            extra_entries = 0  # the gems are already in the difference

        if self.total_events == 0:
            code = "neutral"
        elif pack_difference > 0 or (pack_difference == 0 and extra_entries > 0):
            code = "positive"
        elif pack_difference == 0:
            code = "neutral"
        else:
            code = "negative"

        return {
            "packs_won": self.total_packs,
            "shop_packs": shop_packs,
            "shop_golden_packs": shop_golden_packs,
            "difference": pack_difference,
            "per_deck": per_deck,
            "extra_entries": extra_entries,
            "gold_per_pack": round(self.total_gold_spent / self.total_packs) if self.total_packs and self.total_gold_spent else None,
            "wildcard": self.estimate_track_wildcards(self.total_packs),
            "code": code
        }
