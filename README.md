# MTGA Standard Event BO1 — Economy Manager

A lightweight, standalone Windows desktop app to track your **MTG Arena Standard Event BO1** economy and see whether you are actually beating the Store — no overlays, no accounts, no background bloat.

## Download
Get the latest `MTGA Event Manager.exe` from the [Releases page](https://github.com/Mira049/MTGEventMangerr/releases/latest) and run it — no installation needed. Your data is kept when you replace the `.exe` with a newer version. When a new version is published, the app shows an **Update available** button at the top (it only opens the download page; nothing is downloaded automatically).

## Features
- **Automatic log import:** Reads MTGA's `Player.log` in the background (while the app is open) and imports completed Standard Event BO1 runs with their entry currency (Gold or Gems), the deck you played and the rewards.
- **Economic result of every run:** each run is classified by what it actually earned, taking the entry currency into account (a 3-3 paid with Gems is not the same as a 3-3 paid with Gold). Click the **?** next to the balance to see what you spent, what you received (gems, packs, Play-In Points) and both balances:
  - *spendable currency* — gems received minus the entry cost (2,500 gold ≈ 500 gems): this is what funds the next entries;
  - *including packs* — the same, counting each pack at its store price (200 gems), only to compare profitability.

  The Balance column shows one word: **Loss** (red, a loss even counting packs) · **Even** / **Packs value** (orange, break-even or positive only thanks to packs) · **Profit** (green, the gems alone pay the entry back) · **Max** (bright gold, 7 wins, with ★ next to the score). The exact numbers are in the **?**. Play-In Points have no store price and are never converted.
- **Stats by deck:** The **Decks** button shows runs, match win rate, events won, packs and gems for each deck, so you can see which deck is actually worth bringing to the event.
- **Gem balance across months:** Gems won in one month and spent in the next are tracked correctly.
- **Shop comparison:** Compares won packs against what you could have bought directly in the Store (every 10 packs the shop adds a Golden Pack, counted as one pack). Below the bars: what a pack really cost you in gold and a rough count of the wildcards guaranteed by the wildcard track (1 every 6 packs, mythic every 30).
- **Deck filter:** next to the month menu, pick a deck to see its own win rate, gold spent, packs and runs. Gem balance and gem entries always stay account-wide.
- **Data folder button:** opens the folder with your monthly files and settings.
- **Monte Carlo Simulator:** Simulates runs with automatic gem reinvestment and shows in big the packs you'll get on average over 500 simulations, with the difference against buying them in the shop next to it and the likely range (8 simulations out of 10); below it you see the single simulation shown in the table, how the runs were paid, and the match win rate from which events pay off (54% with the current rewards, Golden Packs included). The **?** explains every number.
- **Monthly & Lifetime views:** Track performance across every recorded month.
- **English / Italian UI:** Switch languages from the flag menu in the top-right corner.

## Enabling Detailed Logs in MTGA
1. Open MTG Arena → **Settings** (gear icon, top right) → **Account**.
2. Enable **Detailed Logs (Plugin Support)**.
3. Restart MTG Arena.

## How the log import works
- Only **completed** Standard Event BO1 runs (7 wins or 3 losses) are imported, each one only once.
- The entry currency is read from the payment MTGA records when you join (`EventPayEntry` → Gold or Gems), so runs paid with Gems are no longer logged as Gold.
- After the first read, only the new part of `Player.log` is analysed, so the app stays responsive while you play.
- If you delete an imported run, it will not be imported again.

## Your data
Everything is stored locally in `Documents\MTGA_Event_Manager\dati`: one text file per month (`eventi_YYYY_MM.txt`, one run per line: `date;wins;losses;oro|gemme;deck`, the deck being optional) plus the list of imported runs. Your data is never sent anywhere; the only network request is the update check, which asks GitHub for the latest release number.

## Reporting a bug
Open an [issue](https://github.com/Mira049/MTGEventMangerr/issues) and include the **version number** shown next to the title (e.g. `v2.2.0`), what you did and what you expected. If the problem is about the log import, say whether the run was paid with Gold or Gems.

## Run from source
Requires Python 3.10+ on Windows (Tkinter is included with the standard installer). No extra packages are needed.

```powershell
python MTGAEventApp.py
```

## Build the .exe
```powershell
pip install pyinstaller
pyinstaller MTGAEventManager.spec
```
The executable is created in `dist\MTGA Event Manager.exe`. Publish it as a file in a GitHub Release rather than committing it to the repository.

## Publishing a new version (maintainers)
1. Raise `VERSIONE` in `versione.py` (e.g. `2.2.0` → `2.3.0`), commit and push.
2. Build the `.exe` as above.
3. On GitHub: **Releases → Draft a new release**, create the tag `v2.3.0` (same number, with a leading `v`), write what changed and attach `dist\MTGA Event Manager.exe`. Publish it.

Users on an older version will see the **Update available** button the next time they open the app.

## SmartScreen Notice
Because the `.exe` is unsigned, Windows Defender SmartScreen may show a warning on first launch. Click **More info → Run anyway** (the full source code is available in this repository if you prefer to run it with Python).

## Disclaimer
MTGA Event Manager is unofficial Fan Content permitted under the Wizards of the Coast Fan Content Policy. It is not approved or endorsed by Wizards. Portions of the materials used (such as the wildcard images, taken from MTG Arena Zone) are property of Wizards of the Coast. ©Wizards of the Coast LLC.
