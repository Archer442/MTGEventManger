"""Gems spent or received outside the recorded runs, entered by hand."""
import os
from datetime import datetime


class GemMovementsMixin:
    """Part of EventManager: the file with the manual gem movements.

    They only change the gem balance, never the statistics of the runs.
    """

    # Reasons written in the file: never change them
    SPENDING_KINDS = ("mastery", "cosmetics", "other_out")
    INCOME_KINDS = ("bought", "other_in")

    def _movement_lines(self):
        return self._read_lines(self.GEMS_FILE, "surrogateescape") if os.path.exists(self.GEMS_FILE) else []

    def read_gem_movements(self):
        """Movements in the order they were entered; amount is negative for the gems spent."""
        movements = []
        for index, line in enumerate(self._movement_lines()):
            parts = line.strip().split(";", 3)
            try:
                date, amount, kind = parts[0], int(parts[1]), parts[2]
            except (ValueError, IndexError):
                continue  # damaged line: skip it, the others are still good
            movements.append({"index": index, "date": date, "amount": amount, "kind": kind,
                              "note": parts[3] if len(parts) > 3 else ""})
        return movements

    def add_gem_movement(self, gems, kind, note=""):
        """Save a movement of today. Whether it adds or takes away gems depends on its kind."""
        amount = -abs(gems) if kind in self.SPENDING_KINDS else abs(gems)
        date = datetime.now().strftime("%d/%m/%Y")
        self._write_lines(
            self.GEMS_FILE, self._movement_lines() + [f"{date};{amount};{kind};{self.clean_deck_name(note)}"])

    def delete_gem_movement(self, index):
        lines = self._movement_lines()
        if 0 <= index < len(lines):
            lines.pop(index)
            self._write_lines(self.GEMS_FILE, lines)
