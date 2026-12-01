@echo off
chcp 65001 >nul
title JARVIS DEBUG
cd /d "%~dp0"
echo Folder: %~dp0
echo.
dir /b
echo.
if not exist jarvis_ui.py echo [X] jarvis_ui.py is MISSING or has the wrong name!
if not exist jarvis.py echo [X] jarvis.py is MISSING!
python -c "import tkinter; print('[OK] tkinter', tkinter.TkVersion)" || echo [X] tkinter missing - reinstall Python and tick "tcl/tk and IDLE"

if exist groq_key.txt (
  set /p GROQ_API_KEY=<groq_key.txt
  set JARVIS_PROVIDER=groq
  set JARVIS_MODEL=auto
) else if exist gemini_key.txt (
  set /p GEMINI_API_KEY=<gemini_key.txt
  set JARVIS_PROVIDER=gemini
) else (
  echo [X] No groq_key.txt or gemini_key.txt found. Run install_jarvis.bat first.
)
set JARVIS_HOTKEY=alt+5
set JARVIS_LANG=auto
set PYTHONIOENCODING=utf-8
echo.
echo Starting interface... (errors will show below)
echo.
python jarvis_ui.py
echo.
echo ===== Jarvis closed. Screenshot this window and send it to Claude. =====
pause
