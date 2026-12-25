# Smart Tracker

Desktop app (Windows) combining an **expense tracker**, a **to-do list** and **daily shortcuts**, plus an
always-on-top **floating widget** you can drag anywhere on screen.

- The **Timers** page has a **Pomodoro** timer (25 min focus, then a 5 min break) and a **stopwatch**. Both keep running
  while the window is hidden; they reset when you quit the app.
- The widget's dropdown switches between Timer (Pomodoro), Stopwatch and Amount used (weekly or monthly).
- **Expenses** shows income, spending and what remains, for this week or the month. Use **Add income**.
- Run the app: `dist\smart-tracker.exe`
- Show/hide the widget from anywhere: **Ctrl + Alt + T** (or the tray icon)
- Closing the main window keeps the app and widget running in the tray. Quit from the tray menu.
- Data lives in `%APPDATA%\smart-tracker\smart-tracker.db` (local only). Back up from Settings.

## Layout
```
smart-tracker/
  src/        application code (entry point: src/main.py)
  tools/      make_icon.py, smoke_test.py (headless self-test + screenshots)
  assets/     icon.ico (generated)
  dist/       smart-tracker.exe (generated)
```

## Develop / rebuild
```powershell
pip install -r requirements.txt
python src\main.py            # run from source
python tools\smoke_test.py out   # self-test, writes screenshots to .\out
.\build.ps1                   # rebuild dist\smart-tracker.exe
```
