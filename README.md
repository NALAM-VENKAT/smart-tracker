# Smart Tracker

A Windows desktop app that puts your **expenses**, **tasks**, **timers** and **daily shortcuts** in one place, with an
always-on-top **floating widget** you can drag anywhere on screen. Everything stays on your PC: no account, no cloud.

![Overview](docs/overview.png)

## Features
- **Expenses**: income, spending and what remains, for this week or the month. Budgets and recurring expenses.
- **Tasks**: due times with reminders, priorities, daily, weekly and monthly repeats.
- **Timers**: Pomodoro (25 min focus, 5 min break) and a stopwatch.
- **Shortcuts**: sites, apps, files and folders. The grid button on the widget slides out a 4 x 2 panel with a
  category dropdown.
- **Smart shortcut settings**: choose what the floating widget shows, in what order, and how much of its height each
  part gets.
- **Appearance**: 18 themes ("Developer's choice" plus the familiar Visual Studio Code ones), and your own fonts from
  a `.zip` font pack or `.ttf`, `.otf` and `.ttc` files.

![Shortcut panel](docs/shortcuts.png)
![Appearance](docs/appearance.png)

## Use it
- Run `smart-tracker.exe`. Windows may warn about an unknown publisher because the app is not code-signed;
  choose *More info*, then *Run anyway*, or build it yourself as shown below.
- **Ctrl + Alt + T** shows or hides the widget from anywhere.
- Closing the main window keeps the app and widget running in the tray. Quit from the tray menu.
- Your data is in `%APPDATA%\smart-tracker\smart-tracker.db`, and font packs are in the `fonts` folder beside it.
  Back up the data from Settings (font packs are not part of a backup).

## Build it yourself
Needs Windows 10 or 11 and Python 3.10 or newer.
```powershell
pip install -r requirements.txt
python src\main.py            # run from source
.\build.ps1                   # build dist\smart-tracker.exe
```
Self-tests use throwaway data and write screenshots to the folder you name:
```powershell
python tools\smoke_test.py out
python tools\panel_test.py out
python tools\appearance_test.py out
python tools\layout_test.py out
python tools\bugs_test.py out
```

## Layout
```
src/        application code (entry point: src/main.py)
tools/      icon generator and self-tests
assets/     icon.ico (generated)
docs/       screenshots
```

## License
MIT, see [LICENSE](LICENSE). Notices for themes and Qt are in [THIRD-PARTY.md](THIRD-PARTY.md).
