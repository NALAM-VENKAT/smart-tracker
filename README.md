# Smart Tracker

Desktop app (Windows) combining an **expense tracker**, a **to-do list** and **daily shortcuts**, plus an
always-on-top **floating widget** you can drag anywhere on screen.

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
