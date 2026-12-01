@echo off
chcp 65001 >nul
cd /d "%~dp0"

REM Uses Groq if groq_key.txt exists, otherwise Gemini (gemini_key.txt)
if exist groq_key.txt (
  set /p GROQ_API_KEY=<groq_key.txt
  set JARVIS_PROVIDER=groq
  set JARVIS_MODEL=auto
) else if exist gemini_key.txt (
  set /p GEMINI_API_KEY=<gemini_key.txt
  set JARVIS_PROVIDER=gemini
) else (
  echo No key found. Run install_jarvis.bat first.
  pause
  exit /b
)

set JARVIS_HOTKEY=alt+5
set JARVIS_LANG=auto
set JARVIS_USER=sir
set PYTHONIOENCODING=utf-8

REM Opens the futuristic interface (no black window)
start "" pythonw "%~dp0jarvis_ui.py"
exit /b
