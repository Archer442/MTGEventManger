"""Automatic parser of the MTG Arena log (Player.log)."""
import json
import os
import re
import time
from bisect import bisect_right
from datetime import datetime

import error_log
import paths
from core.event_types import EVENT_TYPES, event_type_from_log


class LogImportMixin:
    """Part of EventManager: finds the finished runs in Player.log and records them."""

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
            if event_type_from_log(name):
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
                    if any(gold_d == -e.gold_cost for e in EVENT_TYPES.values()):
                        methods["_ultimo_metodo"] = "oro"
                    elif any(gems_d == -e.gem_cost for e in EVENT_TYPES.values()):
                        methods["_ultimo_metodo"] = "gemme"

        if isinstance(node, (dict, list)):
            for child in self._children(node):
                self._find_payments(child, methods)

    def _find_courses(self, node, block_date, methods, finished_runs):
        """Second pass: match the new courses with their payment and collect the finished runs."""
        if isinstance(node, dict):
            ev_name = node.get("InternalEventName") or node.get("EventName") or node.get("eventName") or ""
            course_id = str(node.get("CourseId") or node.get("courseId") or "")

            event_type = event_type_from_log(ev_name)

            if course_id and event_type:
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
                    # A finished run shows up again in later logs: the date of the first time counts
                    if event_type.is_final_score(wins, losses) and course_id not in finished_runs:
                        finished_runs[course_id] = {
                            "uid": course_id,
                            "event": event_type.key,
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
                uncertain=data["uncertain"], event=data["event"])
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
        Read MTGA's Player.log, extract the finished runs of all the events in EVENT_TYPES that
        are not recorded yet and import them with the real date from the log.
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
            # The creation time does not tell: Windows gives the new file the one of the old file.
            file_id = stat.st_ino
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
            error_log.record(e, "reading the MTGA log")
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
                "message": f"Imported {len(newly_imported)} new run(s) from the MTGA log!"
            }

        # MTGA writes the state of the option at every start. With the option off some courses are listed
        # anyway, so the rest of the log is a hint only when that line is missing.
        option_states = re.findall(r"(?i)detailed logs:\s*(enabled|disabled)", content)
        if option_states:
            detailed_logs_off = option_states[-1].lower() == "disabled"
        else:
            detailed_logs_off = full_read and not only_new and not (
                "CourseId" in content or "UnityCrossThreadLogger" in content)
        if detailed_logs_off:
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
            "message": "No new finished run found in the current MTGA log."
        }
