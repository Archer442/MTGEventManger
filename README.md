# MTGA Standard Event BO1 — Economy Manager

A lightweight, standalone Windows desktop app to track your **MTG Arena Standard Event BO1** economy and see whether you are actually beating the Store — no overlays, no accounts, no background bloat.

## Features
- **Automatic log import:** Reads MTGA's `Player.log` in the background (while the app is open) and imports completed Standard Event BO1 runs with their entry currency (Gold or Gems) and rewards.
- **Shop comparison:** Compares won packs against what you could have bought directly in the Store (including Golden Pack progress).
- **Monte Carlo Simulator:** Simulates runs with automatic gem reinvestment and compares against a 500-run average.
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
Everything is stored locally in `Documents\MTGA_Event_Manager\dati`: one text file per month (`eventi_YYYY_MM.txt`, one run per line: `date;wins;losses;oro|gemme`) plus the list of imported runs. Nothing is sent anywhere.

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

## SmartScreen Notice
Because the `.exe` is unsigned, Windows Defender SmartScreen may show a warning on first launch. Click **More info → Run anyway** (the full source code is available in this repository if you prefer to run it with Python).
