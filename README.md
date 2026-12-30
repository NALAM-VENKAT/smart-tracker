# Smart Tracker

A Windows desktop app that puts your **expenses**, **tasks**, **timers** and **daily shortcuts** in one place, with an
always-on-top **floating widget** you can drag anywhere on screen. Everything stays on your PC: no account, no cloud.

![Overview](docs/overview.png)

## Videos
- [How to install it and check that it works](docs/installation-video.mp4) (1 minute)
- [A tour of the features](docs/features-video.mp4) (2 minutes)

The videos have on-screen text and no sound.

## Features
- **Expenses**: income, spending and what remains, for this week or the month. Budgets and recurring expenses.
- **Tasks**: due times with reminders, priorities, daily, weekly and monthly repeats.
- **Quick add**: type `120 lunch` or `call mom tomorrow 5pm` on the Overview page or the widget. It shows how the line
  was understood before you press Enter.
- **Timers**: Pomodoro (25 min focus and 5 min break, or your own times) and a stopwatch.
- **Shortcuts**: sites, apps, files and folders. The grid button on the widget opens a 4 x 2 panel with a
  category dropdown, growing diagonally like the widget. Websites and apps show their own logos.
- **Smart shortcut settings**: choose what the floating widget shows, in what order, and how much of its height each
  part gets.
- **Appearance**: 18 themes ("Developer's choice" plus the familiar Visual Studio Code ones), and your own fonts from
  a `.zip` font pack or `.ttf`, `.otf` and `.ttc` files.

## New since 1.0.0
These are in the source code here. The download on the Releases page is still 1.0.0, so build the app yourself to get
them.
- **Website logos** instead of a plain globe, downloaded once and kept on your PC. Dark logos get a light backing on a
  dark theme.
- **Easier removing**: a Remove button on the Shortcuts page, the Delete key, and right-click on pinned shortcuts in the
  widget and Overview. The app, file or website itself is not touched.
- **Windows stay in front**: New shortcut, edit, remove and add income windows open in front of the widget, below it
  when there is room.
- A shortcut added from the grid is shown straight away, even if it belongs on another page or category.

## Add shortcuts
- **A website**: click Add shortcut, choose Website and type the address.
- **A program**: click Add shortcut, choose File or app and pick its `.exe`, or drag its desktop icon onto the
  Shortcuts page.
- **A Microsoft Store app**: press Win + R, run `shell:AppsFolder`, drag the app to your desktop, then drag that
  shortcut onto the Shortcuts page. Keep the shortcut file, because Smart Tracker opens the app through it.

![Shortcut panel](docs/shortcuts.png)
![Appearance](docs/appearance.png)

## Use it
- Run `smart-tracker.exe`. Windows may warn about an unknown publisher because the app is not code-signed;
  choose *More info*, then *Run anyway*, or build it yourself as shown below.
- **Ctrl + Alt + T** shows or hides the widget from anywhere. You can pick other keys in Settings.
- The arrow at the top of the sidebar, or **Ctrl + B**, shrinks it to icons.
- Closing the main window keeps the app and widget running in the tray. Quit from the tray menu.
- Your data is in `%APPDATA%\smart-tracker\smart-tracker.db`, and font packs are in the `fonts` folder beside it.
  It is backed up every day to the `backups` folder, keeping 7 days, and you can back up or restore from Settings.
  Font packs are not part of a backup.
- Once a day the app asks GitHub whether a newer version exists. It sends nothing about you, and you can turn it off in
  Settings.
- For a website shortcut, the app asks that website for its logo once and saves it on your PC. You can turn this off in
  Settings. Apart from these two, the app does not go online.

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
python tools\features_test.py out
python tools\sidebar_test.py out
python tools\shortcuts_test.py out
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
