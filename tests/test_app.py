"""Tests on temporary folders: they never touch the real data or the MTGA log."""
import json
import os
import re
import sys
import tempfile
import threading
import tkinter as tk
import unittest
from dataclasses import replace
from datetime import datetime
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import error_log
import i18n
import paths
import settings
import ui
import version
from core import migration
from core.economy import Economy
from core.event_types import STANDARD_BO1, event_type_from_log
from core.manager import EventManager
from core.simulator import Simulator
from windows.formatting import FormattingMixin
from windows.log_sync import LogSyncMixin
from windows.main_window import MTGAEventApp


def course(uid, wins, losses, event_name="Constructed_Event_2026", **extra):
    return json.dumps({"Courses": [{
        "CourseId": uid, "InternalEventName": event_name, "CurrentModule": "ClaimPrize",
        "CurrentWins": wins, "CurrentLosses": losses, **extra}]}) + "\n"


def payment(uid, gems=False):
    entry = {"InventoryGems": -375} if gems else {"InventoryGold": -2500}
    return json.dumps({"Changes": [{"Source": "EventPayEntry", "SourceId": uid, **entry}]}) + "\n"


def log_time(day):
    return f"[UnityCrossThreadLogger]{day} 10:00:00\n"


class WithTempDirs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        events, log = os.path.join(folder.name, "events"), os.path.join(folder.name, "log")
        os.makedirs(log)
        self.folder = folder.name
        self.log, self.previous_log = os.path.join(log, "Player.log"), os.path.join(log, "Player-prev.log")
        patches = mock.patch.multiple(
            EventManager, EVENTS_DIR=events, IMPORTED_FILE=os.path.join(folder.name, "app_files", "imported_runs.txt"),
            METHODS_FILE=os.path.join(folder.name, "app_files", "entry_methods.json"), MTGA_LOG_PATH=self.log,
            GEMS_FILE=os.path.join(folder.name, "app_files", "gem_movements.txt"),
            PREVIOUS_LOG_PATH=self.previous_log)
        config = mock.patch("settings.CONFIG_FILE", os.path.join(folder.name, "app_files", "config.json"))
        for patch in (patches, config):
            patch.start()
            self.addCleanup(patch.stop)
        self.m = EventManager()
        self.m.load_lifetime()

    def write(self, text, path=None, mode="w"):
        with open(path or self.log, mode, encoding="utf-8") as f:
            f.write(text)

    def events(self):
        return [(e["date"], e["wins"], e["losses"], e["method"], e["uncertain"], e["deck"])
                for e in self.m.get_event_history()]


class TestErrorLog(WithTempDirs):
    def setUp(self):
        super().setUp()
        self.file = os.path.join(self.folder, "app_files", "errors.log")
        for patch in (mock.patch("error_log.ERROR_FILE", self.file), mock.patch("error_log._last_error", None)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_saves_the_traceback_once(self):
        def fail():
            try:
                raise ValueError("broken “run”")
            except ValueError as e:
                return error_log.record(e, "a test")
        self.assertEqual([fail() for _ in range(3)], [True, False, False])
        with open(self.file, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(text.count("ValueError: broken “run”"), 1)
        self.assertIn("in fail", text)

    def test_unwritable_folder_does_not_stop_the_app(self):
        with mock.patch("error_log._write", side_effect=OSError("disk full")):
            error_log.record(ValueError("x"), "a test")

    def test_keeps_only_the_recent_part(self):
        error_log._write("old" + "x" * error_log.MAX_SIZE + "recent")
        error_log._trim()
        self.assertLessEqual(os.path.getsize(self.file), error_log.MAX_SIZE // 2)
        with open(self.file, encoding="utf-8") as f:
            self.assertTrue(f.read().endswith("recent"))


class TestSource(unittest.TestCase):
    def test_every_file_compiles(self):
        """The Linux build uses Python 3.10: newer syntax in a window would stop the app there."""
        for folder in ("", "core", "ui", "windows"):
            for name in os.listdir(os.path.join(ROOT, folder)):
                if name.endswith(".py"):
                    path = os.path.join(ROOT, folder, name)
                    with open(path, encoding="utf-8") as f:
                        compile(f.read(), path, "exec")


    def test_changelog_describes_this_version(self):
        """The release notes are taken from there."""
        with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
            self.assertRegex(f.read(), rf"(?m)^## {re.escape(version.VERSION)} ")


class TestLog(WithTempDirs):
    def test_detailed_logs_turned_off(self):
        """MTGA lists the courses even with the option off, but not the runs: its own line is what counts."""
        courses = log_time("20/12/2026") + course("a", 1, 0, "Play")
        self.write("DETAILED LOGS: DISABLED\n" + courses)
        self.assertEqual(self.m.sync_from_mtga_log(only_new=True)["status"], "logs_disabled")
        self.assertEqual(self.m.sync_from_mtga_log(only_new=True)["status"], "nothing_new")  # told only once
        self.assertEqual(self.m.sync_from_mtga_log()["status"], "logs_disabled")
        self.write("DETAILED LOGS: ENABLED\n" + courses)
        self.assertEqual(self.m.sync_from_mtga_log()["status"], "nothing_new")

    def test_detailed_logs_line_written_after_the_first_read(self):
        self.write("Mono path\n")
        self.assertEqual(self.m.sync_from_mtga_log(only_new=True)["status"], "nothing_new")
        self.write("DETAILED LOGS: DISABLED\n", mode="a")
        self.assertEqual(self.m.sync_from_mtga_log(only_new=True)["status"], "logs_disabled")

    def test_automatic_import_warns_about_detailed_logs(self):
        window = mock.Mock(spec=["toast", "_last_log_error"])
        LogSyncMixin._auto_log_done(window, {"status": "logs_disabled", "imported": 0, "message": ""})
        self.assertEqual(window.toast.show.call_args.args[0], i18n.t("toast_logs_disabled"))

    def test_new_session_longer_than_the_part_already_read(self):
        """Windows gives the recreated Player.log the creation time of the old one."""
        real_stat = os.stat

        def same_creation_time(path):
            stat = real_stat(path)
            return mock.Mock(st_size=stat.st_size, st_ino=stat.st_ino, st_ctime=1.0)

        self.write(log_time("20/12/2026") + "x" * 2000 + "\n")
        with mock.patch("core.log_import.os.stat", same_creation_time), mock.patch("core.log_import.os.name", "nt"):
            self.m.sync_from_mtga_log(only_new=True)
            os.rename(self.log, self.previous_log)
            self.write(log_time("20/12/2026") + course("a", 5, 3) + "y\n" * 3000)
            self.assertEqual(self.m.sync_from_mtga_log(only_new=True)["imported"], 1)

    def test_imports_only_once(self):
        self.write(log_time("20/12/2026") + payment("a", gems=True)
                    + course("a", 5, 3, CourseDeckSummary={"Name": "Mono; Red"}))
        self.assertEqual(self.m.sync_from_mtga_log()["imported"], 1)
        self.assertEqual(self.m.sync_from_mtga_log()["imported"], 0)
        self.assertEqual(self.events(), [("20/12/2026", 5, 3, "gemme", False, "Mono, Red")])

    def test_other_events_and_running_runs_ignored(self):
        self.write(log_time("20/12/2026") + course("a", 2, 1, CurrentModule="CreateMatch")
                    + course("b", 7, 0).replace("Constructed_Event", "Trad_Constructed_Event"))
        self.assertEqual(self.m.sync_from_mtga_log()["imported"], 0)

    def test_run_finished_in_previous_session(self):
        self.write(log_time("19/12/2026") + payment("a") + course("a", 7, 1), self.previous_log)
        self.write(log_time("20/12/2026") + course("a", 7, 1))
        self.m.sync_from_mtga_log()
        self.assertEqual(self.events(), [("19/12/2026", 7, 1, "oro", False, "")])

    def test_date_inside_json_ignored(self):
        self.write(log_time("20/12/2026") + '{"EndTime":"2027-01-15T10:00:00Z"}\n' + course("a", 3, 3))
        self.m.sync_from_mtga_log()
        self.assertEqual(self.events()[0][0], "20/12/2026")

    def test_american_date(self):
        self.write(log_time("12/20/2026") + log_time("12/05/2026") + course("a", 3, 3))
        self.m.sync_from_mtga_log()
        self.assertEqual(self.events()[0][0], "05/12/2026")

    def test_unknown_currency_flagged(self):
        self.write(log_time("20/12/2026") + course("a", 3, 3))
        self.assertTrue(self.m.sync_from_mtga_log()["details"][0]["uncertain"])
        ev = self.m.get_event_history()[0]
        self.assertEqual((ev["method"], ev["uncertain"]), ("oro", True))
        self.m.update_event(ev["file"], ev["index"], 3, 3, "gemme")
        self.assertFalse(self.m.get_event_history()[0]["uncertain"])

    def test_reads_only_new_part(self):
        self.write(log_time("20/12/2026"))
        self.m.sync_from_mtga_log(only_new=True)
        self.write(course("a", 3, 3), mode="a")
        with mock.patch.object(self.m, "_read_from", wraps=self.m._read_from) as reader:
            self.assertEqual(self.m.sync_from_mtga_log(only_new=True)["imported"], 1)
        self.assertGreater(reader.call_args.args[1], 0)

    def test_retries_after_failed_save(self):
        self.write(log_time("20/12/2026"))
        self.m.sync_from_mtga_log(only_new=True)
        self.write(course("a", 3, 3), mode="a")
        with mock.patch("paths.write_file", side_effect=PermissionError("locked")):
            with self.assertRaises(PermissionError):
                self.m.sync_from_mtga_log(only_new=True)
        self.assertEqual(self.m.sync_from_mtga_log(only_new=True)["imported"], 1)

    def test_unsaved_id_creates_no_duplicates(self):
        self.write(log_time("20/12/2026") + course("a", 3, 3))
        with mock.patch.object(self.m, "_save_imported_id", side_effect=PermissionError("locked")):
            for _ in range(3):
                with self.assertRaises(PermissionError):
                    self.m.sync_from_mtga_log(only_new=True)
        self.m.sync_from_mtga_log(only_new=True)
        self.assertEqual(len(self.events()), 1)

    def test_each_run_goes_to_its_event(self):
        self.write(log_time("20/12/2026") + payment("s") + payment("h", gems=True) + payment("p")
                   + course("s", 5, 3) + course("h", 7, 1, "Historic_Event_2026", CourseDeckSummary={"Name": "Elves"})
                   + course("p", 2, 3, "Explorer_Event_2026") + course("t", 5, 0, "Traditional_Historic_Event"))
        details = self.m.sync_from_mtga_log()["details"]
        self.assertEqual([d["event"] for d in details], ["standard_bo1", "historic_bo1", "pioneer_bo1"])
        self.assertEqual(self.events(), [("20/12/2026", 5, 3, "oro", False, "")])
        self.m.set_event_type("historic_bo1")
        self.assertEqual(self.events(), [("20/12/2026", 7, 1, "gemme", False, "Elves")])
        self.m.set_event_type("pioneer_bo1")
        self.assertEqual(self.events(), [("20/12/2026", 2, 3, "oro", False, "")])

    def test_entry_request_of_another_event(self):
        """The currency asked for Historic must not end up on the Standard run played meanwhile."""
        request = json.dumps({"EventName": "Historic_Event_2026", "EntryCurrencyType": "Gem"}) + "\n"
        self.write(log_time("20/12/2026") + payment("s") + course("s", 1, 1) + request
                   + course("h", 0, 0, "Historic_Event_2026") + course("s", 3, 3) + course("h", 4, 3, "Historic_Event_2026"))
        details = self.m.sync_from_mtga_log()["details"]
        self.assertEqual([(d["uid"], d["method"], d["uncertain"]) for d in details],
                         [("s", "oro", False), ("h", "gemme", False)])

    def test_sample_log(self):
        self.m.sync_from_mtga_log(os.path.join(ROOT, "tests", "sample_log", "Player.log"))
        self.assertEqual([e[1:4] for e in self.events()], [(2, 3, "oro"), (7, 1, "gemme"), (5, 3, "oro")])
        self.assertEqual([e[4] for e in self.events()], [True, False, False])


class TestStorage(WithTempDirs):
    def test_interrupted_write_keeps_the_month(self):
        for _ in range(5):
            self.m.add_event(3, 3, "oro", "10/12/2026")
        ev = self.m.get_event_history()[0]
        with mock.patch("paths.os.fsync", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.m.delete_event(ev["file"], ev["index"])
        self.assertEqual(len(self.events()), 5)

    def test_date_change_moves_month(self):
        self.m.add_event(3, 3, "oro", "10/12/2026", "Red")
        ev = self.m.get_event_history()[0]
        updated = self.m.update_event(ev["file"], ev["index"], 4, 3, "oro", date="30/11/2026")
        self.assertTrue(updated["file"].endswith("events_2026_11.txt"))
        self.assertEqual(self.events(), [("30/11/2026", 4, 3, "oro", False, "Red")])

    def test_history_sorted_by_date(self):
        for day in ("10/12/2026", "12/12/2026", "11/12/2026"):
            self.m.add_event(3, 3, "oro", day)
        self.assertEqual([e[0][:2] for e in self.events()], ["12", "11", "10"])

    def test_file_without_trailing_newline(self):
        path = self.m.month_file("10/12/2026")
        self.write("10/12/2026;3;3;oro", path)
        self.m.add_event(7, 0, "gemme", "11/12/2026")
        self.assertEqual(len(self.events()), 2)

    def test_deck_comparison_counts_gems(self):
        for _ in range(10):
            self.m.add_event(3, 3, "oro", "10/12/2026", "Gold")
            self.m.add_event(3, 3, "gemme", "10/12/2026", "Gems")
        vs = {g["deck"]: g["vs_shop"] for g in self.m.economy.deck_summary(self.m.get_event_history())}
        self.assertEqual(vs, {"Gold": -7.0, "Gems": 1.2})
        self.m.set_deck_filter("Gold")
        self.assertEqual(self.m.shop_comparison()["difference"], -7.0)


class TestEventTypes(WithTempDirs):
    def test_event_written_only_when_not_standard(self):
        self.m.add_event(3, 3, "oro", "10/12/2026", "Red")
        self.m.add_event(4, 3, "gemme", "11/12/2026", event="historic_bo1")
        self.m.add_event(5, 3, "oro", "12/12/2026", "Elves", event="pioneer_bo1")
        with open(self.m.month_file("10/12/2026"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "10/12/2026;3;3;oro;Red\n11/12/2026;4;3;gemme;;historic_bo1\n"
                                       "12/12/2026;5;3;oro;Elves;pioneer_bo1\n")
        self.assertEqual((self.m.total_events, self.m.list_decks()), (1, ["Red"]))

    def test_editing_keeps_the_event(self):
        self.m.set_event_type("historic_bo1")
        self.m.add_event(3, 3, "oro", "10/12/2026", "Elves")
        for date in ("11/12/2026", "30/11/2026"):  # same month, then another one
            ev = self.m.get_event_history()[0]
            self.m.update_event(ev["file"], ev["index"], 4, 3, "gemme", date=date)
            self.assertEqual(self.events(), [(date, 4, 3, "gemme", False, "Elves")])
        self.m.set_event_type("standard_bo1")
        self.assertEqual(self.events(), [])

    def test_changing_event_clears_the_deck_filter(self):
        self.m.add_event(3, 3, "oro", "10/12/2026", "Red")
        self.m.add_event(7, 0, "oro", "10/12/2026", "Elves", event="historic_bo1")
        self.m.set_deck_filter("Red")
        self.m.set_event_type("historic_bo1")
        self.assertEqual((self.m.deck_filter, self.m.total_events, self.m.total_wins), (None, 1, 7))

    def test_gems_are_shared_by_all_events(self):
        self.m.add_event(7, 0, "oro", "10/12/2026")  # +500
        self.m.add_event(0, 3, "gemme", "10/12/2026", event="historic_bo1")  # 25 - 375
        for key in ("standard_bo1", "historic_bo1", "pioneer_bo1"):
            self.m.set_event_type(key)
            self.assertEqual(self.m.overall_gem_balance(), 150)

    def test_manual_gem_movements(self):
        self.m.add_event(7, 0, "oro", "10/12/2026")
        before = (self.m.shop_comparison(), self.m.total_packs, self.m.gem_balance)
        self.m.add_gem_movement(-3400, "December; pass")
        self.m.add_gem_movement(1600)
        self.assertEqual(self.m.overall_gem_balance(), 500 - 3400 + 1600)
        self.m._reload_active_view()
        self.assertEqual((self.m.shop_comparison(), self.m.total_packs, self.m.gem_balance), before)
        self.write("damaged line\n", self.m.GEMS_FILE, mode="a")
        movements = self.m.read_gem_movements()
        self.assertEqual([(m["amount"], m["note"]) for m in movements],
                         [(-3400, "December, pass"), (1600, "")])
        self.m.delete_gem_movement(movements[0]["index"])
        self.assertEqual(self.m.overall_gem_balance(), 2100)

    def test_gems_set_aside(self):
        self.write("10/12/2026;7;0;gemme?;Red\n11/12/2026;5;3;oro\n12/12/2026;7;1;gemme;;historic_bo1\n",
                   self.m.month_file("10/12/2026"))
        self.m.load_lifetime()
        self.assertEqual(self.m.overall_gem_balance(), 125 + 400 + 125)
        stats = (self.m.shop_comparison(), self.m.total_packs, self.m.total_wins)
        for ev in self.m.get_event_history():
            self.m.set_aside(ev["file"], ev["index"], True)
        self.m.load_lifetime()
        self.assertEqual(self.m.overall_gem_balance(), -375 + 0 + 125)  # the entry was spent anyway
        self.assertEqual((self.m.shop_comparison(), self.m.total_packs, self.m.total_wins), stats)
        with open(self.m.month_file("10/12/2026"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "10/12/2026;7;0;gemme?;Red;standard_bo1;aside\n"
                                       "11/12/2026;5;3;oro;;standard_bo1;aside\n12/12/2026;7;1;gemme;;historic_bo1\n")
        self.assertEqual(self.events()[1], ("10/12/2026", 7, 0, "gemme", True, "Red"))
        ev = self.m.get_event_history()[1]
        moved = self.m.update_event(ev["file"], ev["index"], 6, 3, "gemme", date="30/11/2026")
        self.assertTrue(self.m.read_events_file(moved["file"])[0]["aside"])
        self.m.set_aside(moved["file"], moved["index"], False)
        with open(moved["file"], encoding="utf-8") as f:
            self.assertEqual(f.read(), "30/11/2026;6;3;gemme;Red\n")

    def test_new_runs_set_aside_only_for_the_chosen_event(self):
        settings.save(aside_events=["historic_bo1", "unknown"])
        self.write(log_time("20/12/2026") + course("s", 5, 3) + course("h", 7, 1, "Historic_Event_2026"))
        self.m.sync_from_mtga_log()
        saved = self.m.read_events_file(self.m.month_file("20/12/2026"))
        self.assertEqual([(e["event"], e["aside"]) for e in saved], [("standard_bo1", False), ("historic_bo1", True)])

    def test_deck_named_like_a_field(self):
        for deck in ("aside", "historic_bo1"):
            self.m.add_event(3, 3, "oro", "10/12/2026", deck)
        self.assertEqual([(e["deck"], e["event"], e["aside"]) for e in self.m.get_event_history()],
                         [("historic_bo1", "standard_bo1", False), ("aside", "standard_bo1", False)])

    def test_settings_keep_each_other(self):
        with mock.patch("settings.CONFIG_FILE", os.path.join(self.folder, "new", "config.json")):
            self.assertEqual(settings.load(), {})
            settings.save(lang="it")
            settings.save(event="historic_bo1")
            self.assertEqual(settings.load(), {"lang": "it", "event": "historic_bo1"})


    def test_unreadable_settings_are_not_overwritten(self):
        settings.save(lang="it", auto_log=False)
        real_open = open

        def in_use(file, mode="r", *args, **kwargs):
            if file == settings.CONFIG_FILE and mode == "r":
                raise PermissionError("in use")
            return real_open(file, mode, *args, **kwargs)

        with mock.patch("builtins.open", in_use):
            settings.save(event="pioneer_bo1")
        self.assertEqual(settings.load(), {"lang": "it", "auto_log": False})


class TestMigration(WithTempDirs):
    def setUp(self):
        super().setUp()
        self.old = os.path.join(self.folder, "dati")
        self.new = os.path.join(self.folder, "copied", "events")
        self.app_files = os.path.join(self.folder, "copied", "app_files")
        os.makedirs(self.old)
        self.files = {"eventi_2026_11.txt": "10/11/2026;3;3;oro?;Red\n", "eventi_2026_12.txt": "10/12/2026;7;0;gemme\n",
                      "log_importati.txt": "a\nb\n", "metodi_ingresso.json": "{}", "config.json": '{"lang": "it"}',
                      "app.lock": "", "notes.txt": "mine"}
        for name, text in self.files.items():
            self.write(text, os.path.join(self.old, name))

    def content(self, folder):
        out = {}
        for name in os.listdir(folder):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                out[name] = f.read()
        return out

    def test_copies_with_new_names_and_keeps_the_old_folder(self):
        self.assertTrue(migration.is_needed(self.old, self.new))
        migration.copy_old_data(self.old, self.new, self.app_files)
        self.assertEqual(self.content(self.new), {
            "events_2026_11.txt": self.files["eventi_2026_11.txt"], "events_2026_12.txt": self.files["eventi_2026_12.txt"]})
        self.assertEqual(self.content(self.app_files), {
            "imported_runs.txt": "a\nb\n", "entry_methods.json": "{}", "config.json": '{"lang": "it"}'})
        self.assertEqual(self.content(self.old), self.files)
        self.assertFalse(migration.is_needed(self.old, self.new))

    def test_interrupted_copy_starts_again(self):
        with mock.patch("core.migration.shutil.copy2", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                migration.copy_old_data(self.old, self.new, self.app_files)
        self.assertTrue(migration.is_needed(self.old, self.new))
        self.assertEqual(self.content(self.old), self.files)
        migration.copy_old_data(self.old, self.new, self.app_files)
        self.assertEqual((len(os.listdir(self.new)), len(os.listdir(self.app_files))), (2, 3))

    def test_files_already_renamed(self):
        for old_name, name in (("eventi_2026_12.txt", "events_2026_12.txt"), ("log_importati.txt", "imported_runs.txt")):
            os.rename(os.path.join(self.old, old_name), os.path.join(self.old, name))
        migration.copy_old_data(self.old, self.new, self.app_files)
        self.assertEqual(sorted(os.listdir(self.new)), ["events_2026_11.txt", "events_2026_12.txt"])
        self.assertIn("imported_runs.txt", os.listdir(self.app_files))

    def test_new_installation_copies_nothing(self):
        self.assertFalse(migration.is_needed(os.path.join(self.folder, "missing"), self.new))


class TestMath(unittest.TestCase):
    def setUp(self):
        self.sim = Simulator(Economy(STANDARD_BO1))

    def test_new_rewards_keep_history(self):
        new_rewards = {**STANDARD_BO1.rewards, 7: (1000, 5, 0)}
        economy = Economy(replace(
            STANDARD_BO1, reward_tables=STANDARD_BO1.reward_tables + ((datetime(2027, 1, 1), new_rewards),)))
        self.assertEqual(economy.get_event_reward(7, "31/12/2026")[0], 500)
        self.assertEqual(economy.get_event_reward(7, "01/01/2027")[0], 1000)
        self.assertEqual(economy.get_event_reward(7)[0], 1000)

    def test_final_scores(self):
        finals = {(w, l) for w in range(9) for l in range(5) if STANDARD_BO1.is_final_score(w, l)}
        self.assertEqual(finals, {(w, 3) for w in range(7)} | {(7, l) for l in range(3)})

    def test_event_with_other_rules(self):
        """Economy and simulator follow the event they receive (made-up event: 2 wins or 1 loss)."""
        sim = Simulator(Economy(replace(
            STANDARD_BO1, gold_cost=1000, gem_cost=200, max_wins=2, max_losses=1, wins_to_count=1,
            reward_tables=((datetime.min, {0: (0, 0, 0), 1: (0, 1, 0), 2: (100, 2, 0)}),))))
        outcomes, cumulative = sim._outcome_distribution(0.5)
        self.assertEqual(outcomes, [(0, 1), (1, 1), (2, 0)])
        self.assertEqual(cumulative, [0.5, 0.75, 1.0])
        self.assertAlmostEqual(sim.packs_per_gold_entry(0.5), 0.75 / (1 - 25 / 200))
        res = sim.simulate_events(100, num_events=3, average_cycles=3)
        self.assertEqual((res["total_packs"], res["gold_spent"], res["events_won"]), (6, 2000, 3))  # the third is paid with gems
        self.assertEqual(sim.economy.event_balance(2, "oro")["outcome"], "max")

    def test_event_type_recognized_by_name(self):
        for name, expected in (("Constructed_Event_2026", True), ("Trad_Constructed_Event_2026", False),
                               ("Constructed_BestOf3", False), ("Historic_Constructed_Event", False), (None, False)):
            self.assertEqual(STANDARD_BO1.matches(name), expected, name)
        for name, key in (("Constructed_Event_2026", "standard_bo1"), ("Historic_Event", "historic_bo1"),
                          ("Historic_Event_2026", "historic_bo1"), ("Pioneer_Event_2026", "pioneer_bo1"),
                          ("Explorer_Event_2026", "pioneer_bo1"), ("Traditional_Explorer_Event_2026", None),
                          ("Traditional_Historic_Event", None), ("Historic_Play", None), ("Explorer_Play", None),
                          ("Historic_Ladder", None), ("Alchemy_Event_2026", None), ("QuickDraft_ECL_20261201", None)):
            found = event_type_from_log(name)
            self.assertEqual(found and found.key, key, name)

    def test_probabilities_and_threshold(self):
        for p in range(101):
            self.assertAlmostEqual(self.sim._outcome_distribution(p / 100)[1][-1], 1)
        self.assertEqual(self.sim.breakeven_winrate(), 54)
        self.assertEqual(self.sim.winrate_table()[2], 71)

    def test_simulator_reports_limit(self):
        self.assertEqual(self.sim.simulate_events(50, starting_gold=10000, average_cycles=20)["interrupted_cycles"], 0)
        self.assertEqual(self.sim.simulate_events(100, starting_gold=2500, average_cycles=3)["interrupted_cycles"], 3)
        self.assertEqual(self.sim.simulate_events(100, num_events=10, average_cycles=3)["interrupted_cycles"], 0)


class TestInterface(WithTempDirs):
    def test_only_the_ui_thread_collects_garbage(self):
        """Closed windows deleted by the import thread, while it holds the data lock, froze the app."""
        import gc
        self.addCleanup(gc.enable)
        deleted_by = []

        class ClosedWindow:
            def __init__(self):
                self.itself = self

            def __del__(self):
                deleted_by.append(threading.current_thread())

        root = mock.Mock()
        ui.collect_garbage_in_ui_thread(root)
        ClosedWindow()
        worker = threading.Thread(target=lambda: [[] for _ in range(100_000)] and None)
        worker.start()
        worker.join()
        self.assertEqual(deleted_by, [])
        root.after.call_args.args[1]()  # the timer of the UI
        self.assertEqual(deleted_by, [threading.main_thread()])

    def test_percentages_follow_the_language(self):
        for language, text in (("en", "87.5%"), ("it", "87,5%")):
            with mock.patch("i18n._current_language", language):
                self.assertEqual(FormattingMixin._pct(87.5), text)

    def test_every_window_opens(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        errors = []
        with mock.patch("error_log.record", lambda error, where: errors.append((where, error))):
            app = MTGAEventApp(root)
            app.anim.reduced = True
            self.addCleanup(root.destroy)
            app.manager.add_event(5, 3, "gemme", deck="Red")
            app.refresh_ui()
            for open_window in (
                    app._open_event_dialog, lambda: app._open_event_dialog(app.events[0]), app._open_gem_window,
                    app._open_deck_summary, app._open_simulation_dialog, lambda: app._explain_event(app.events[0]),
                    *(lambda wr=wr: app._open_winrate_table(root, wr)
                      for wr in (None, 55.5, float("nan"), float("inf")))):
                open_window()
                root.update()
                window = root.winfo_children()[-1]
                self.assertIsInstance(window, ui.Window)
                window.close()
                root.update()
        self.assertEqual(errors, [])


class TestTextsAndPaths(WithTempDirs):
    def test_translations_aligned(self):
        def placeholders(text):
            return set(re.findall(r"{(\w+)}", text))
        en, it = i18n.TEXTS["en"], i18n.TEXTS["it"]
        self.assertEqual(set(en), set(it))
        for key in en:
            self.assertEqual(placeholders(en[key]), placeholders(it[key]), key)

    def test_finds_log_in_other_steam_library(self):
        disk = os.path.join(self.folder, "disk")
        steam = os.path.join(self.folder, ".local", "share", "Steam", "steamapps")
        log = os.path.join(disk, "steamapps", "compatdata", "2141910", "pfx", "drive_c", "users", "steamuser",
                           paths._LOG_IN_PROFILE)
        os.makedirs(steam)
        os.makedirs(log)
        self.write(f'"libraryfolders" {{ "1" {{ "path"\t\t"{disk}" }} }}', os.path.join(steam, "libraryfolders.vdf"))
        self.write("", os.path.join(log, "Player.log"))
        self.assertEqual(paths.find_log_dir(self.folder), log)


if __name__ == "__main__":
    unittest.main()
