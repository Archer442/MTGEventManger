# Changelog

What changes for those who use the app, newest version first. The section of a version becomes the text of its release.

## 2.5.0 — 2026-12-22

First release for Linux, and first one since 2.2.0. Your runs are kept: at the first start they are copied to the new folders, and the old `dati` folder stays where it is as a backup.

### New
- Linux version. The MTG Arena log is found by itself with Steam (Proton), Wine, Lutris and Bottles.
- Historic Event and Pioneer Event, next to Standard: choose the event from the title at the top.
- Gems spent or received outside the events can be entered by hand, and the gems of a run can be set aside.
- Packs by win rate: a table in the simulator, with the average wildcards.
- The date of a run can be edited.
- A strip below the header tells when a new version is available.
- A notice when Detailed Logs are turned off in MTG Arena, the most common reason why runs are not imported.
- Errors are saved in `errors.log`, on your PC only.

### Fixed
- The app could freeze for good while importing a run, after a window had been closed.
- An interruption while saving no longer deletes the runs of the month.
- Runs finished while the app was closed are imported from the previous session's log too.
- On Windows, runs at the beginning of a new MTG Arena session could be skipped until the app was restarted.
- If a run cannot be saved, the import is tried again and a message is shown.
- The date of a run is the day it was played, also with the American date format.
- When the entry currency is not in the log, the run is marked with **?** instead of being recorded as paid with gold.
- Only one copy of the app can be open: two copies imported every run twice.
- Preferences are no longer lost when their file is in use by another program.
- Percentages use the decimal comma in Italian.

## 2.2.0 — 2026-12-18

First public release, for Windows.
