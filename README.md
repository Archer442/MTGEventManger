# MTGA Event Manager

A lightweight, standalone Windows and Linux desktop app to track your **MTG Arena best-of-one events** (Standard, Historic and Pioneer) and see whether you are actually beating the Store — no overlays, no accounts, no background bloat.

![Main window](docs/screenshots/dashboard.png)

## Download

### Linux
Download `MTGA-Event-Manager-linux-x86_64.tar.gz` from the [Releases page](https://github.com/Archer442/MTGEventManger/releases/latest), then:

```bash
tar xzf MTGA-Event-Manager-linux-x86_64.tar.gz
./MTGA-Event-Manager
```

`Player.log` is looked for in Steam (Proton, including Flatpak, Snap and extra library folders), Wine, Lutris (`~/Games`) and Bottles. If MTG Arena is somewhere else, start the app with the folder that contains `Player.log`:

```bash
MTGA_LOG_DIR="/path/to/MTGA" ./MTGA-Event-Manager
```

### Windows
1. Get the latest `.exe` from the [Releases page](https://github.com/Archer442/MTGEventManger/releases/latest) and run it — no installation needed.
2. **Windows may show "Windows protected your PC" the first time.** This happens because the `.exe` is not digitally signed (a certificate costs money every year, which doesn't make sense for a free fan project). Click **More info → Run anyway**. The full source code is in this repository if you prefer to run it with Python.
3. Enable **Detailed Logs** in MTG Arena (see below), so runs can be imported automatically.

Your data is kept when you replace the `.exe` with a newer version. When a new version is published, the app shows a strip with a **Download** button at the top (it only opens the download page; nothing is downloaded automatically).

## Features
- **Standard, Historic and Pioneer events:** pick the event from the title at the top; win rate, runs and decks are shown for that event only. Runs of all three are imported, whichever one you are looking at.
- **Automatic log import:** Reads MTGA's `Player.log` in the background (while the app is open) and imports completed runs with their entry currency (Gold or Gems), the deck you played and the rewards.
- **Economic result of every run:** each run is classified by what it actually earned, taking the entry currency into account (a 3-3 paid with Gems is not the same as a 3-3 paid with Gold). Click the **?** next to the balance to see what you spent, what you received (gems, packs, Play-In Points) and both balances:
  - *spendable currency* — gems received minus the entry cost (2,500 gold ≈ 500 gems): this is what funds the next entries;
  - *including packs* — the same, counting each pack at its store price (200 gems), only to compare profitability.

  The Balance column shows one word: **Loss** (red, a loss even counting packs) · **Even** / **Packs value** (orange, break-even or positive only thanks to packs) · **Profit** (green, the gems alone pay the entry back) · **Max** (bright gold, 7 wins, with ★ next to the score). The exact numbers are in the **?**. Play-In Points have no store price and are never converted.
- **Stats by deck:** The **Decks** button shows runs, match win rate, events won, packs and gems for each deck. The comparison with the shop also counts gems (200 = 1 pack), so a deck played with gem entries does not look free.
- **Event gems:** the gems you won from events minus the ones you spent on entries, shared by all events and carried over from one month to the next. It is *not* the balance of your MTG Arena account: it tells whether your events pay for themselves. Below zero, you used gems you already had. With the **±** button you record what happens outside events (Mastery Pass, cosmetics, gems you bought): it changes the event gems and the gem entries, not your statistics.
- **Gems set aside:** tick the box next to the gems of a run to keep them out of the event gems, for example to save them for the Mastery Pass. The entry fee still counts, because you really spent it. The switch above the run history does it for all the next runs of the event you are looking at.
- **Shop comparison:** Compares won packs against what you could have bought directly in the Store (every 10 packs the shop adds a Golden Pack, counted as one pack). Below the bars: what a pack really cost you in gold and a rough count of the wildcards guaranteed by the wildcard track (1 every 6 packs, mythic every 30).
- **Deck filter:** next to the month menu, pick a deck to see its own win rate, gold spent, packs and runs. Event gems and gem entries always stay account-wide.
- **Data folder button:** the small folder button next to the menus opens the folder with your recorded runs, one file per month.
- **Monte Carlo Simulator:** Simulates runs with automatic gem reinvestment and shows in big the packs you'll get on average over 500 simulations, with the difference against the shop next to it and the likely range below (10th–90th percentile), together with the average rare and mythic wildcards from the wildcard track. Underneath you see how the single simulation in the table went and how its runs were paid. The **?** explains every number, including the match win rate from which events beat the shop (54% with the current rewards, Golden Packs included).
- **Packs by win rate:** a table in the simulator shows, for every match win rate from 48% to 66%, the average packs you get for 10,000 gold compared to the shop, and from which win rate the gems you win pay for every next run.
- **Monthly & Lifetime views:** Track performance across every recorded month.
- **English / Italian UI:** Switch languages from the flag menu in the top-right corner.

## Screenshots
| Run breakdown (the **?** button) | Simulator |
|---|---|
| ![Run breakdown](docs/screenshots/run_explained.png) | ![Simulator](docs/screenshots/simulator.png) |

![Stats by deck](docs/screenshots/decks.png)

*Screenshots use sample data.*

## Enabling Detailed Logs in MTGA
1. Open MTG Arena → **Settings** (gear icon, top right) → **Account**.
2. Enable **Detailed Logs (Plugin Support)**.
3. Restart MTG Arena.

## How the log import works
- Only **completed** best-of-one Standard, Historic and Pioneer Event runs (7 wins or 3 losses) are imported, each one only once. Runs finished while the app was closed are recovered from the current and the previous session's log.
- If a run can't be saved, the import is retried and a message is shown.
- The entry currency is read from the payment MTGA records when you join (`EventPayEntry` → Gold or Gems), so runs paid with Gems are no longer logged as Gold.
- After the first read, only the new part of `Player.log` is analysed, so the app stays responsive while you play.
- If you delete an imported run, it will not be imported again.

## Known limitations
- Only the best-of-one **Standard, Historic and Pioneer Events** are tracked: BO3, other formats and other events are ignored.
- The names MTG Arena gives to the Historic and Pioneer Events in the log have not been checked on a recent run yet. If one of your runs is not imported, add it by hand and please open an issue.
- The entry currency is read when you join the event. If the app was closed when you joined and MTGA has already replaced that log (it keeps only the current and the previous session), the currency can't be read: the run is marked with an orange **?** in the Entry column. Open it with **Edit** and save to confirm or fix it.
- The rewards table is fixed in the code. If Wizards changes the prizes, a new table with its start date must be added to `reward_tables` in `core/event_types.py`; older runs keep the old prizes.
- Upgrading from 2.3.0 or older: a run you typed in by hand because it had not been imported may be imported again once, if it is still in the previous session's log. Delete the duplicate.
- The rewards are the ones in force since 28 April 2022: older runs are counted with them too.
- A Golden Pack is counted as one pack, although it holds more rares, and the shop gives it only with packs of sets legal in Standard or Alchemy. For Historic and Pioneer the comparison assumes you would buy those.
- The wildcard count only includes the wildcard track (1 every 6 packs opened, every 5th one mythic), not the wildcards you may find inside the packs.

## Your data
Everything is stored locally in `Documents\MTGA_Event_Manager` (Linux: `~/.local/share/MTGA_Event_Manager`). The `events` folder, opened by the folder button, has your runs: one text file per month (`events_YYYY_MM.txt`, one run per line: `date;wins;losses;oro|gemme;deck;event;aside`, where everything after the currency is optional (no event = Standard, `aside` = gems set aside) and `?` after the currency meaning it was guessed). To back up your history or move it to another PC, copy the whole `MTGA_Event_Manager` folder. `app_files` is only for the app (preferences, gem changes entered by hand, list of the runs already imported, error log). Up to version 2.4 everything was in a folder called `dati`: the first start copies its files to the new folders and leaves it untouched as a backup. Your data is never sent anywhere; the only network request is the update check, which asks GitHub for the latest release number.

## Reporting a bug
Open an [issue](https://github.com/Archer442/MTGEventManger/issues) and include the **version number** shown next to the title (e.g. `v2.2.0`), what you did and what you expected. If the app showed an error or closed by itself, attach `app_files\errors.log` from the [data folder](#your-data): it lists the errors with the version and the operating system. It stays on your PC until you send it, and its file paths can contain your Windows user name. If the problem is about the log import, say whether the run was paid with Gold or Gems.

## Run from source
Requires Python 3.10+ with Tkinter (included in the Windows installer; on Debian/Ubuntu: `sudo apt install python3-tk`). No extra packages are needed.

```
python app.py
```

Tests:

```
python -m unittest discover -s tests
```

## Code layout
- `app.py`: entry point. `paths.py`, `settings.py`, `version.py`, `error_log.py`, `i18n.py`: folders, preferences, version and update check, errors and crashes, texts in both languages.
- `core/`: data and calculations, with no graphics. Each type of event (costs, rewards, name in the MTGA log) is described in `core/event_types.py`.
- `ui/`: reusable graphic components (buttons, tables, menus, icons).
- `windows/`: the windows of the app.

## Build the executable
```powershell
pip install pyinstaller
pyinstaller MTGAEventManager.spec
```
The executable is created in `dist`, for the system you are building on.

## Publishing a new version (maintainers)
1. Raise `VERSION` in `version.py`, describe the version in `CHANGELOG.md` (it becomes the text of the release) and merge into `main`.
2. Push a tag with the same number and a leading `v` (e.g. `v2.5.0`): GitHub Actions runs the tests, builds the Windows and Linux files, starts them and publishes the release. If the tag and `VERSION` are different, nothing is published.

Users on an older version will see a strip with a **Download** button the next time they open the app.

## About this project
I play a lot of Standard Event BO1 and wanted a clear answer to one question: is my gold actually worth more in events than in the shop? I couldn't find a tool that answered it, so I made this one for myself and decided to share it.

I came up with the features, decided how runs should be valued and tested every version on my own runs and logs. Much of the code was written with an AI coding assistant (Claude). If something looks wrong, please open an issue.

Thanks to [@Tdavide04](https://github.com/Tdavide04) for the Linux version, the automated tests and builds, and the data-safety and log import fixes.

## License
The code is released under the [MIT License](LICENSE). It does not cover Magic: The Gathering names and images, which belong to Wizards of the Coast (see below).

## Disclaimer
MTGA Event Manager is unofficial Fan Content permitted under the Wizards of the Coast Fan Content Policy. It is not approved or endorsed by Wizards. Portions of the materials used (such as the wildcard images, taken from MTG Arena Zone) are property of Wizards of the Coast. ©Wizards of the Coast LLC.
