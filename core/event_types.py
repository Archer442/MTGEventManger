"""Event types: entry costs, rewards and how to recognize them in the MTGA log.

To support another event, describe it here as a new EventType.
"""
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class EventType:
    key: str
    gold_cost: int
    gem_cost: int
    # (start date, {wins: (gems, packs, pip)}), oldest first.
    # If Wizards changes the rewards, append an entry with its start date and leave the previous
    # ones alone: each run uses the table in force on its day, so the history does not change.
    reward_tables: tuple
    # Parts of MTGA's internal event name (lowercase): at least one must appear, none of the excluded ones
    log_names: tuple
    log_exclusions: tuple = ()

    def matches(self, event_name):
        """Tell whether MTGA's internal event name belongs to this type of event."""
        lower_name = str(event_name or "").lower()
        if any(excluded in lower_name for excluded in self.log_exclusions):
            return False
        return any(name in lower_name for name in self.log_names)


STANDARD_BO1 = EventType(
    key="standard_bo1",
    gold_cost=2500,
    gem_cost=375,
    reward_tables=(
        (datetime.min, {
            0: (25, 0, 0),
            1: (50, 0, 0),
            2: (75, 1, 0),
            3: (200, 1, 0),
            4: (300, 1, 0),
            5: (400, 2, 0),
            6: (450, 2, 0),
            7: (500, 3, 1),
        }),
    ),
    log_names=("constructed_event", "standard_event"),
    # Keywords that exclude BO3 and other formats from the import
    log_exclusions=(
        "trad", "bo3", "bestof3", "alchemy", "historic", "timeless",
        "explorer", "pioneer", "brawl", "draft", "sealed", "mwm",
    ),
)
