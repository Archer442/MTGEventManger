"""Costs, rewards and comparison with the shop."""
from core.dates import parse_date


class Economy:
    """What a run of an event costs, what it gives back and how it compares with the shop.

    It only needs the type of event: it knows nothing about files, log or windows.
    """

    shop_pack_cost = 1000
    packs_per_golden = 10
    # Store reference: 1 pack = 1,000 gold = 200 gems (so 1,000 gold = 200 gems)
    pack_gem_value = 200
    # MTGA wildcard track: 1 rare wildcard every 6 packs opened, and every 30 packs that one is mythic
    packs_per_wc = 6
    packs_per_mythic_wc = 30

    def __init__(self, event_type):
        self.event_type = event_type

    def get_event_reward(self, wins, date=None):
        """(gems, packs, pip) for those wins, with the rewards in force on the 'dd/mm/yyyy' date (default: current)."""
        day = parse_date(date)
        prizes = self.event_type.rewards if day is None else self.event_type.rewards_on(day)
        return prizes.get(wins, (0, 0, 0))

    def affordable_gem_entries(self, balance):
        """How many extra entries the given gem balance can pay for."""
        return max(0, balance) // self.event_type.gem_cost

    def cost_in_gems(self, method):
        """Entry cost expressed in gems: 375 if paid with gems, 2,500 gold = 500 if paid with gold."""
        if method == "gemme":
            return self.event_type.gem_cost
        return self.event_type.gold_cost * self.pack_gem_value // self.shop_pack_cost

    def event_balance(self, wins, method, date=None):
        """
        Balance of a run, keeping the resources apart:
        - liquid_eq: gems received minus the entry cost in gems (the currency that pays for new entries)
        - net_eq: same as above, but also counting the packs at the store price (for comparison only:
          packs do not become gems and do not enter the balance)
        Play-In Points have no store price and are left out of the value.
        Outcome: 'max' (all the wins), 'loss' (net < 0), 'profit' (the gems alone pay back the
        entry), 'partial' (even or positive only thanks to the packs).
        """
        gems, packs, pip = self.get_event_reward(wins, date)
        cost_eq = self.cost_in_gems(method)
        packs_value = packs * self.pack_gem_value
        net = gems + packs_value - cost_eq
        liquid = gems - cost_eq

        if wins >= self.event_type.max_wins:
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
            "gold_cost": self.event_type.gold_cost if method != "gemme" else 0,
            "gem_cost": self.event_type.gem_cost if method == "gemme" else 0,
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
            g["events_won"] += ev["wins"] >= self.event_type.wins_to_count
            g["packs"] += packs
            g["pip"] += pip
            g["net_gems"] += gems - (self.event_type.gem_cost if ev["method"] == "gemme" else 0)
            g["gold"] += self.event_type.gold_cost if ev["method"] == "oro" else 0
        for g in groups.values():
            matches = g["wins"] + g["losses"]
            g["wr"] = round(g["wins"] / matches * 100, 1) if matches else 0.0
            g["event_wr"] = round(g["events_won"] / g["run"] * 100, 1)
            g["vs_shop"] = self.deck_vs_shop(g["packs"], g["net_gems"], g["gold"])
        return sorted(groups.values(), key=lambda g: (g["deck"] == "", -g["run"], -g["wr"]))

    def shop_packs(self, gold):
        """(packs, Golden Packs) the shop gives for this gold: 1 Golden Pack every `packs_per_golden` packs."""
        packs = gold // self.shop_pack_cost
        return packs, packs // self.packs_per_golden

    def estimate_track_wildcards(self, packs):
        """(rares, mythics) guaranteed by the wildcard track alone for these packs (without those found in the packs)."""
        mythics = packs // self.packs_per_mythic_wc
        return packs // self.packs_per_wc - mythics, mythics

    def shop_comparison(self, gold, packs, gems, runs, per_deck=False):
        """Compare the packs won in events with those the shop would sell for the gold spent.
        The shop's Golden Packs count as one pack each.
        For a single deck the comparison also includes the gems (see deck_vs_shop)."""
        shop_packs, shop_golden_packs = self.shop_packs(gold)
        pack_difference = packs - shop_packs - shop_golden_packs
        extra_entries = self.affordable_gem_entries(gems)
        if per_deck:
            pack_difference = self.deck_vs_shop(packs, gems, gold)
            extra_entries = 0  # the gems are already in the difference

        if runs == 0:
            code = "neutral"
        elif pack_difference > 0 or (pack_difference == 0 and extra_entries > 0):
            code = "positive"
        elif pack_difference == 0:
            code = "neutral"
        else:
            code = "negative"

        return {
            "packs_won": packs,
            "shop_packs": shop_packs,
            "shop_golden_packs": shop_golden_packs,
            "difference": pack_difference,
            "per_deck": per_deck,
            "extra_entries": extra_entries,
            "gold_per_pack": round(gold / packs) if packs and gold else None,
            "wildcard": self.estimate_track_wildcards(packs),
            "code": code
        }
