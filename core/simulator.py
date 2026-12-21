"""Monte Carlo simulator and exact averages by win rate."""
import random
from bisect import bisect_right
from math import ceil, comb


class Simulator:
    """Simulated runs and break-even win rate of an event, given its Economy."""

    max_simulated_runs = 10000  # with a high win rate gems pay for every run and the gold would never run out

    def __init__(self, economy):
        self.economy = economy
        self.event_type = economy.event_type

    def _outcome_distribution(self, p):
        """
        Exact probabilities of every final result (wins, losses) of a run, which ends at
        max_wins or max_losses. This way each run costs a single random number.
        """
        q = 1.0 - p
        max_wins, max_losses = self.event_type.max_wins, self.event_type.max_losses
        outcomes, cumulative, total = [], [], 0.0
        for v in range(max_wins):    # run ended by the losses: the last match is a loss
            outcomes.append((v, max_losses))
            total += comb(v + max_losses - 1, v) * p ** v * q ** max_losses
            cumulative.append(total)
        for s in range(max_losses):  # run ended by the wins: the last match is a win
            outcomes.append((max_wins, s))
            total += comb(max_wins - 1 + s, s) * p ** max_wins * q ** s
            cumulative.append(total)
        cumulative[-1] = max(cumulative[-1], 1.0)
        return outcomes, cumulative

    def _run_single_cycle(self, distribution, num_events=None, starting_gold=None, keep_history=True):
        """Run a single simulation cycle, reinvesting the gems won."""
        outcomes, cumulative = distribution
        rand = random.random
        rewards = self.event_type.rewards
        gem_cost, gold_cost = self.event_type.gem_cost, self.event_type.gold_cost
        wins_to_count = self.event_type.wins_to_count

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

            v, s = outcomes[bisect_right(cumulative, rand())]
            gems_won, packs_won, pip_won = rewards[v]

            gem_balance += gems_won
            total_packs += packs_won
            total_pip += pip_won
            match_wins += v
            match_losses += s
            if v >= wins_to_count:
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

        shop_packs, shop_golden = self.economy.shop_packs(gold_spent)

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
        economy = self.economy
        shop_packs = self.event_type.gold_cost / economy.shop_pack_cost * (1 + 1 / economy.packs_per_golden)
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
            g, b, _pip = self.event_type.rewards[v]
            gems += (c - previous) * g
            packs += (c - previous) * b
            previous = c
        return gems, packs

    def packs_per_gold_entry(self, p):
        """Packs a gold entry yields on average, reinvesting the gems won forever
        (inf if the average gems of a run are already enough to pay for the next one)."""
        gems, packs = self._averages_per_run(p)
        if gems >= self.event_type.gem_cost:
            return float("inf")
        return packs / (1 - gems / self.event_type.gem_cost)

    def winrate_table(self, first=48, last=66, gold=10000):
        """For each whole win rate: (win rate, average packs, difference from the shop) spending `gold`.
        Also return the first win rate from which the gems won pay for the next run on their own."""
        entries = gold / self.event_type.gold_cost
        shop = gold / self.economy.shop_pack_cost * (1 + 1 / self.economy.packs_per_golden)
        rows = []
        for wr in range(first, last + 1):
            packs = self.packs_per_gold_entry(wr / 100) * entries
            rows.append((wr, packs, packs - shop))
        self_sustaining = next(
            (wr for wr in range(last + 1, 101) if self._averages_per_run(wr / 100)[0] >= self.event_type.gem_cost), None)
        return rows, shop, self_sustaining
