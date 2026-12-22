"""Event types: entry costs, rewards and how to recognize them in the MTGA log.

To support another event, describe it here as a new EventType and add it to EVENT_TYPES.
"""
from dataclasses import dataclass, replace
from datetime import datetime


@dataclass(frozen=True)
class EventType:
    key: str  # written in the saved runs: never change it
    gold_cost: int
    gem_cost: int
    # A run ends when it reaches one of these two
    max_wins: int
    max_losses: int
    # From this many wins on, the run counts as won in the statistics
    wins_to_count: int
    # (start date, {wins: (gems, packs, pip)}), oldest first.
    # If Wizards changes the rewards, append an entry with its start date and leave the previous
    # ones alone: each run uses the table in force on its day, so the history does not change.
    reward_tables: tuple
    # Parts of MTGA's internal event name (lowercase): at least one must appear, none of the excluded ones
    log_names: tuple
    log_exclusions: tuple = ()

    @property
    def rewards(self):
        """Current rewards: {wins: (gems, packs, pip)}."""
        return self.reward_tables[-1][1]

    def rewards_on(self, day):
        """Rewards in force on that day (a datetime)."""
        return next(table for start, table in reversed(self.reward_tables) if start <= day)

    def is_final_score(self, wins, losses):
        """True if a run can end with this score."""
        return (wins == self.max_wins and 0 <= losses < self.max_losses) or (
            losses == self.max_losses and 0 <= wins < self.max_wins)

    def matches(self, event_name):
        """Tell whether MTGA's internal event name belongs to this type of event."""
        lower_name = str(event_name or "").lower()
        if any(excluded in lower_name for excluded in self.log_exclusions):
            return False
        return any(name in lower_name for name in self.log_names)


# Best-of-three, limited and special events: they have other costs and rewards
_NOT_BO1_EVENTS = ("trad", "bo3", "bestof3", "brawl", "pauper", "draft", "sealed", "mwm")

STANDARD_BO1 = EventType(
    key="standard_bo1",
    gold_cost=2500,
    gem_cost=375,
    max_wins=7,
    max_losses=3,
    wins_to_count=4,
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
    log_exclusions=_NOT_BO1_EVENTS + ("alchemy", "historic", "timeless", "explorer", "pioneer"),
)

# Same costs and rewards as Standard
HISTORIC_BO1 = replace(
    STANDARD_BO1, key="historic_bo1", log_names=("historic_event",),
    log_exclusions=_NOT_BO1_EVENTS + ("alchemy", "timeless", "explorer", "pioneer"))

# MTGA still calls Pioneer by its old name, Explorer, in several places of the log: both are accepted
PIONEER_BO1 = replace(
    STANDARD_BO1, key="pioneer_bo1", log_names=("pioneer_event", "explorer_event"),
    log_exclusions=_NOT_BO1_EVENTS + ("alchemy", "historic", "timeless"))

EVENT_TYPES = {e.key: e for e in (STANDARD_BO1, HISTORIC_BO1, PIONEER_BO1)}
# Runs saved without an event (all those before Historic and Pioneer were added) are of this one
DEFAULT_EVENT = STANDARD_BO1.key


def event_type_from_log(event_name):
    """EventType of MTGA's internal event name, None if the app does not track it."""
    return next((e for e in EVENT_TYPES.values() if e.matches(event_name)), None)
