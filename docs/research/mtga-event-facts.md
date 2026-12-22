# MTG Arena event facts: verification

Checked on 2026-12-22 against branch `origin/event-modes` (`core/event_types.py`, `core/economy.py`, `core/log_import.py`, `paths.py`, `.github/workflows/build.yml`).

Wizards does not document the log format or the internal event names. For those the best evidence is the source and test fixtures of open-source parsers, marked "parser source" below. No real Player.log was available.

Verdicts: **confirmed**, **wrong**, **could not verify**. "Partly" means that only the stated part is covered.

## 1. Entry cost and rewards

| Claim in the code | Source says | Verdict |
| --- | --- | --- |
| Standard: 2,500 gold or 375 gems, ends at 7 wins or 3 losses | Same, for evergreen best-of-one Constructed events [W1] | Confirmed (2022 page) |
| Rewards 0-7 wins: 25; 50; 75+1 pack; 200+1; 300+1; 400+2; 450+2; 500+3 packs+1 Play-In Point | Identical, all eight rows [W1] | Confirmed (2022 page) |
| Historic: same costs and rewards | [W1] names Standard, Alchemy, Historic and "soon Explorer" as the events using this table | Confirmed (2022 page) |
| Pioneer: same costs and rewards | [W1] covers Explorer; Explorer was renamed Pioneer on 2025-05-10 [W2]. No Wizards page states a table for an event called "Pioneer Event". A third-party guide titled "December 2026" gives the same table under the name Explorer [S1] | Partly: inferred, not stated by Wizards |
| One reward table valid from `datetime.min` | This table took effect with the 2022-04-28 update. Before it, rewards were gold and individual cards, with lower entry fees [W1] | Wrong for runs before 2022-04-28; harmless unless such runs are entered |
| No change of rewards since | No later official change was found in the searches made. That is not proof there was none | Could not verify |

Do the packs differ by event? Yes, in type but not in number [W1]: Standard gives the latest Standard set, Historic gives rotated-out sets. For Explorer, only the third-party guide [S1] says rotated-out sets. The code stores a count only, so it does not represent this.

Conflicting official page: the drop-rates page [W3] still has a "Constructed Event" table based on individual card rewards. [W1] says those rewards were replaced, so that table looks stale. The page itself says the in-game event page shows the current rewards. **Check the in-game page once for each of the three events before release.**

## 2. Internal event names

| Claim in the code | Source says | Verdict |
| --- | --- | --- |
| Standard contains `constructed_event` | `Constructed_Event_2026` in a log fixture [P1]; `_2020`, `_2021`, `_v2` in [P2] | Confirmed (parser source) |
| Standard may also be `standard_event` | No occurrence found | Could not verify |
| Historic contains `historic_event` | `Historic_Event`, `Historic_Event_v2` [P2] | Confirmed (parser source), no 2026 log seen |
| Pioneer contains `explorer_event` | `Explorer_Event`, `Explorer_Event_v2` [P2] | Confirmed for the Explorer period, no 2026 log seen |
| Pioneer may be `pioneer_event` | No occurrence found in public code. [P3] maps recorded Explorer games to Pioneer for display, but does not show the paid event's name | Could not verify |
| "MTGA still calls Pioneer by its old name in several places of the log" | [P3] is consistent with this; [W4] still lists "Explorer Ranked" in December 2026 | Partly |
| Exclusions keep BO3 out | BO3 names are `Traditional_Cons_Event_2022`, `Constructed_BestOf3`, `Traditional_Historic_Event`, `Traditional_Explorer_Event` [P2] | Confirmed for known names |

The branch matcher was run on 16 names from [P2] and [P1] plus `Pioneer_Event`. Every one was classified as intended; ladder, play, Alchemy, Timeless and Traditional names were rejected. Matching is by substring, so an unknown special event containing, for example, `Historic_Event` would be imported with the standard costs.

## 3. Log format

| Claim in the code | Source says | Verdict |
| --- | --- | --- |
| Line `DETAILED LOGS: ENABLED` / `DISABLED` | The 17lands client checks both, at the start of a line [P4]; so does manasight-parser [P5] | Confirmed (parser source) |
| Logs count as enabled if `UnityCrossThreadLogger` or `CourseId` appears | In one documented session with DISABLED, all entries were headerless [P6] | Works on that evidence. The explicit DISABLED line is never read, and would be the more direct signal |
| Help text: Settings, Account, "Detailed Logs (Plugin Support)" | Gear icon, **View Account**, **Detailed Logs**, restart [W5] | Partly: labels differ slightly |
| Payment: `InventoryInfo.Changes[]` with `Source: EventPayEntry`, `SourceId` = CourseId, negative `InventoryGold` / `InventoryGems` | Exactly this in an `EventJoin` response fixture from April 2026 (draft, -900 gems) [P7] and in a test for gold (-5000) [P8] | Confirmed (parser source), seen on drafts only |
| Entry request has `EventName` and `EntryCurrencyType` (`Gem` / `Gold`), as JSON inside a `request` string | Same structure in [P9] (`Gold`) and [P10] (`Gem`) | Confirmed (parser source) |
| `EventGetCoursesV2` returns `Courses[]` with `CourseId`, `InternalEventName`, `CurrentWins`, `CurrentLosses` | [P8], [P9], [P11] | Confirmed (parser source) |
| A counter equal to zero may be omitted | [P11] has a course not yet played with both counters absent. No finished 0-3 run was found | Could not verify |
| `Player-prev.log` is the previous session | Stated by Wizards [W5]; [P9] describes rotation at restart | Confirmed. Only one previous session is kept, so runs older than that cannot be recovered |
| Windows: `AppData\LocalLow\Wizards Of The Coast\MTGA` | Same [W5] | Confirmed |
| Steam/Proton: `steamapps/compatdata/2141910/pfx/drive_c/users/steamuser/AppData/LocalLow/...` | Same path [P4]. Steam names app 2141910 "Magic: The Gathering Arena" [V1] | Confirmed |
| macOS: no path in the code | `~/Library/Logs/Wizards Of The Coast/MTGA/Player.log` [P4], [P9]. Wizards gives another folder: `~/Library/Application Support/com.wizards.mtga/Logs/Logs` [W5] | Not supported by the app: on macOS it falls back to the Linux Steam path. Sources disagree on the folder |

## 4. Store

| Claim in the code | Source says | Verdict |
| --- | --- | --- |
| 1 pack = 1,000 gold = 200 gems | Same, for Streets of New Capenna, "rolling this out to all sets soon" [W1] | Confirmed (2022 page); current store not checked |
| 1 Golden Pack every 10 packs | For every 10 packs **purchased**, only from Standard-legal and/or Alchemy-legal sets [W3] | Confirmed, with that limit |
| A Golden Pack counts as one pack | It contains 6 rares or mythics, no wildcards, and advances the wildcard track [W3] | Simplification: undervalues the store side of the comparison |
| Rare wildcard every 6 packs, every fifth one mythic (30 packs) | 6 progress per reward; 4 rare rewards in a row, then a mythic one [W3] | Confirmed |

Consequence for Historic and Pioneer: rotated-out packs bought in the store do not earn Golden Packs, so the current comparison is exact only against buying Standard/Alchemy packs.

## 5. CI

| Topic | Source says | Verdict |
| --- | --- | --- |
| Quote reuse inside f-strings | `SyntaxError` up to Python 3.11, allowed from 3.12 (PEP 701) [C1] | Confirmed |
| Linux job uses `/usr/bin/python3` on ubuntu-22.04 | That is Python 3.10.12 [C2]; Windows uses 3.13 | A 3.12-only f-string would pass on Windows and fail on Linux. A tokenizer scan of the branch found no quote reuse or backslash strings in f-strings. It was not run under 3.10 locally, but the Linux CI job passed |
| PyInstaller and syntax errors | Entry script: prints the error and exits with code 1 [C3]. Imported module: recorded as `InvalidSourceModule` [C4], which is a "bad" module type [C5] listed in the `warn-*.txt` file [C6] | Confirmed by reading the source, not by a test build. A broken imported module can therefore yield a "successful" build that fails at run time |
| ubuntu-22.04 | Deprecated since 2026-09-17, **unsupported from 2027-04-17**. Scheduled failures on March 23 and 30, April 6 and 13 [C7] | Works today, must be replaced before then |
| windows-latest | Windows Server 2025 with Visual Studio 2026 [C8] | Supported |
| `checkout@v4`, `setup-python@v5`, `upload-artifact@v4`, `download-artifact@v4` | All declare Node 20 (each action's `action.yml`). GitHub's notice set Node 20 removal for 2026-09-23 [C9] | Deprecated. The latest branch run passed with the warning that checkout, setup-python and upload-artifact were "forced to run on Node.js 24" [C10]. `download-artifact` runs only on tags and was not exercised |

First majors that declare Node 24: checkout v5, setup-python v6, upload-artifact v6, download-artifact v7. Latest majors: checkout v7, setup-python v7, upload-artifact v7, download-artifact v8.

Moving to ubuntu-24.04 raises the glibc needed by the executable. To keep support for older distributions, build in an older container instead.

## Sources

Wizards and Steam
- [W1] https://magic.wizards.com/en/news/mtg-arena/mtg-arena-state-game-streets-new-capenna-2022-04-21
- [W2] https://magic.wizards.com/en/news/mtg-arena/announcing-pioneer
- [W3] https://magic.wizards.com/en/mtgarena/drop-rates
- [W4] https://magic.wizards.com/en/news/mtg-arena/ranked-season (read as a search excerpt)
- [W5] https://mtgarena-support.wizards.com/hc/en-us/articles/360000726823-Creating-Log-Files-on-PC-Mac-Steam
- [V1] https://store.steampowered.com/api/appdetails?appids=2141910

Parser source
- [P1] https://github.com/andreagrandi/draftomen/blob/HEAD/tests/fixtures/premier-draft-resumed.log
- [P2] https://github.com/mtgatool/mtgatool-desktop/blob/HEAD/src/utils/getEventPrettyName.ts
- [P3] https://github.com/pattont/MTGA-Tapps/blob/HEAD/CHANGELOG.md
- [P4] https://github.com/rconroy293/mtga-log-client/blob/HEAD/src/python/seventeenlands/mtga_follower.py
- [P5] https://github.com/manasight/manasight-parser/blob/HEAD/src/parsers/metadata.rs
- [P6] https://github.com/frankfaustino/manasight-corpus/blob/HEAD/sessions.md
- [P7] https://github.com/ShawnMcCool/scry-2/blob/HEAD/test/fixtures/mtga_logs/event_join_pick_two_draft_response.log
- [P8] https://github.com/ShawnMcCool/scry-2/blob/HEAD/test/scry_2/events/identify_domain_events_test.exs
- [P9] https://github.com/andreagrandi/draftomen/blob/HEAD/docs/log-format.md
- [P10] https://github.com/riffletcg/riffle/blob/HEAD/core/contracts/imports/arena/sample.log
- [P11] https://github.com/manasight/manasight-parser/blob/HEAD/tests/fixtures/course_deck_v2_multi.log

CI
- [C1] https://docs.python.org/3/whatsnew/3.12.html#whatsnew312-pep701
- [C2] https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2204-Readme.md
- [C3] https://github.com/pyinstaller/pyinstaller/blob/develop/PyInstaller/depend/analysis.py
- [C4] https://github.com/pyinstaller/pyinstaller/blob/develop/PyInstaller/lib/modulegraph/modulegraph.py
- [C5] https://github.com/pyinstaller/pyinstaller/blob/develop/PyInstaller/compat.py
- [C6] https://github.com/pyinstaller/pyinstaller/blob/develop/PyInstaller/building/build_main.py
- [C7] https://github.com/actions/runner-images/issues/14254
- [C8] https://github.com/actions/runner-images/issues/14017
- [C9] https://github.blog/changelog/2025-09-19-deprecation-of-node-20-on-github-actions-runners/
- [C10] https://github.com/Archer442/MTGEventManger/actions/runs/51174133018

Secondary (not primary)
- [S1] https://mtgazone.com/explorer-event-guide-and-decklists/
