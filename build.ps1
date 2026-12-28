# Builds dist\smart-tracker.exe (single file, no console window).
param([string]$Out = "dist")
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Set-Location $root

python -m pip install --quiet -r requirements.txt
python tools\make_icon.py

$excludes = "QtWebEngineCore","QtWebEngineWidgets","QtWebEngineQuick","Qt3DCore","Qt3DRender","QtQuick","QtQml",
            "QtMultimedia","QtCharts","QtDataVisualization","QtOpenGL","QtOpenGLWidgets","QtBluetooth","QtDesigner","QtSql","QtTest","QtPdf","QtNetworkAuth","QtSensors"
$ex = $excludes | ForEach-Object { "--exclude-module"; "PySide6.$_" }

python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name smart-tracker `
    --icon "$root\assets\icon.ico" `
    --paths "$root\src" `
    --distpath "$root\$Out" --workpath "$root\build" --specpath "$root\build" `
    @ex `
    "$root\src\main.py"

Write-Host "`nDone: $root\$Out\smart-tracker.exe"
