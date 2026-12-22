"""Monthly files with the recorded runs: reading, writing and editing."""
import os
import re
from datetime import datetime

import paths
import settings
from core.event_types import DEFAULT_EVENT, EVENT_TYPES


class StorageMixin:
    """Part of EventManager: the files in the events folder."""

    # Values written in the saved files (gold / gems): changing them would break the existing data
    VALID_METHODS = ("oro", "gemme")
    # Last field of the runs whose gems are kept for something else: never change it
    ASIDE_MARK = "aside"

    def month_file(self, date_str=None, month_key=None):
        """Return the path of the monthly file (from a 'YYYY_MM' key, a 'dd/mm/yyyy' date or the current month)."""
        if month_key:
            return os.path.join(self.EVENTS_DIR, f"events_{month_key}.txt")
        if date_str:
            try:
                dt = datetime.strptime(date_str, "%d/%m/%Y")
                return os.path.join(self.EVENTS_DIR, dt.strftime("events_%Y_%m.txt"))
            except ValueError:
                pass
        file_name = datetime.now().strftime("events_%Y_%m.txt")
        return os.path.join(self.EVENTS_DIR, file_name)

    def _month_files(self):
        """Paths of all the monthly files, oldest first."""
        try:
            names = os.listdir(self.EVENTS_DIR)
        except OSError:
            return []
        return [
            os.path.join(self.EVENTS_DIR, n) for n in sorted(names)
            if re.match(r"^events_\d{4}_\d{2}\.txt$", n)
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

    @classmethod
    def _event_line(cls, date, wins, losses, method, deck, event=DEFAULT_EVENT, aside=False):
        """Format: date;wins;losses;method[;deck[;event[;aside]]] (compatible with the old files).
        What follows the method is written only if needed; the deck can be empty if there is something after it."""
        line = f"{date};{wins};{losses};{method}"
        if aside:
            line += f";{deck};{event};{cls.ASIDE_MARK}"
        elif event != DEFAULT_EVENT:
            line += f";{deck};{event}"
        elif deck:
            line += f";{deck}"
        return line + "\n"

    @classmethod
    def _optional_fields(cls, parts):
        """(deck, event, aside) from a line split in at most 5 parts."""
        fields = [f.strip() for f in parts[4].split(";")] if len(parts) > 4 else [""]
        aside = len(fields) > 2 and fields[-1] == cls.ASIDE_MARK and fields[-2] in EVENT_TYPES
        if aside:
            fields.pop()
        event = fields.pop() if len(fields) > 1 and fields[-1] in EVENT_TYPES else DEFAULT_EVENT
        return ";".join(fields), event, aside

    @staticmethod
    def events_kept_aside():
        """Keys of the events whose new runs start with their gems set aside."""
        keys = settings.load().get("aside_events")
        return [k for k in keys if k in EVENT_TYPES] if isinstance(keys, list) else []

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
            deck, event, aside = self._optional_fields(parts)
            events.append({
                "file": file_path,
                "index": idx,
                "date": date,
                "wins": wins,
                "losses": losses,
                "method": payment_method if payment_method in self.VALID_METHODS else "oro",
                "uncertain": uncertain,
                "deck": deck,
                "event": event,
                "aside": aside,  # the gems won are not in the balance
            })
        return events

    def add_event(self, wins, losses, payment_method, custom_date=None, deck="", uncertain=False, event=None,
                  aside=None):
        """Save a new event to the file of the right month and update the totals in memory.
        event is the key of its type (default: the one being shown).
        aside: keep the gems won out of the balance (default: what was chosen for that event).
        With uncertain=True the currency is only assumed: in the file the method is followed by '?'.
        Return {"file", "index"} of the written line."""
        date = custom_date if custom_date else datetime.now().strftime("%d/%m/%Y")
        deck = self.clean_deck_name(deck)
        event = event or self.event_type.key
        if aside is None:
            aside = event in self.events_kept_aside()
        target_path = self.month_file(date)

        lines = self._read_lines(target_path, "surrogateescape") if os.path.exists(target_path) else []
        lines.append(self._event_line(
            date, wins, losses, payment_method + ("?" if uncertain else ""), deck, event, aside))
        self._write_lines(target_path, lines)

        active_path = self.month_file(month_key=self.selected_month)
        if (self.mode == "lifetime" or target_path == active_path) and self.passes_filter(deck, event):
            self.add_to_totals(wins, losses, payment_method, date)
        return {"file": target_path, "index": len(lines) - 1}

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
        saved_deck, event, aside = self._optional_fields(parts)
        if deck is None:
            deck = saved_deck
        destination = self.month_file(date) if date and date != parts[0] else file_path
        if destination == file_path:
            lines[line_index] = self._event_line(
                date or parts[0], new_wins, new_losses, new_method, self.clean_deck_name(deck), event, aside)
            self._write_lines(file_path, lines)
            position = {"file": file_path, "index": line_index}
        else:
            # Add first, remove later: an interruption can leave a duplicate but never lose the run
            position = self.add_event(new_wins, new_losses, new_method, date, deck, event=event, aside=aside)
            lines.pop(line_index)
            self._write_lines(file_path, lines)

        self._reload_active_view()
        return position

    def set_aside(self, file_path, line_index, aside):
        """Keep the gems won in a run out of the balance, or put them back. Nothing else changes."""
        lines = self._read_lines(file_path, "surrogateescape")
        if 0 <= line_index < len(lines):
            parts = lines[line_index].strip().split(";", 4)
            deck, event, _aside = self._optional_fields(parts)
            lines[line_index] = self._event_line(*parts[:4], deck, event, aside)
            self._write_lines(file_path, lines)

    def delete_event(self, file_path, line_index):
        """Remove a specific line from the file and recompute the totals."""
        if not os.path.exists(file_path):
            return

        lines = self._read_lines(file_path, "surrogateescape")
        if 0 <= line_index < len(lines):
            lines.pop(line_index)
            self._write_lines(file_path, lines)

        self._reload_active_view()
