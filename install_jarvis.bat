@echo off
chcp 65001 >nul
title JARVIS INSTALLER (Groq)
cd /d "%~dp0"
echo.
echo  =========================================
echo     J.A.R.V.I.S.  -  AUTO INSTALLER (Groq)
echo  =========================================
echo  Folder: %~dp0
echo.

if not exist "%~dp0jarvis.py" (
  echo [X] jarvis.py is NOT in this folder.
  echo     Unzip the whole Jarvis_Groq folder first, then run this again.
  pause
  exit /b
)

REM ---------- 1. Python ----------
python --version >nul 2>&1
if errorlevel 1 goto install_python
echo [OK] Python found.
goto install_parts

:install_python
echo [..] Python not found. Installing Python 3.12...
winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
echo.
echo  Python installed. CLOSE this window and run install_jarvis.bat AGAIN.
pause
exit /b

REM ---------- 2. Packages ----------
:install_parts
echo.
python -m pip uninstall -y pipwin js2py >nul 2>&1
echo [..] Installing Jarvis parts (1-3 minutes)...
python -m pip install --upgrade pip
python -m pip install requests SpeechRecognition gTTS edge-tts pygame pyttsx3 keyboard pyautogui pyperclip psutil pillow qrcode
if errorlevel 1 goto fail
python -m pip install pyaudio
if errorlevel 1 goto fail
goto key

:fail
echo.
echo [X] Something failed. Screenshot this window and send it to Claude.
pause
exit /b

REM ---------- 3. Groq key ----------
:key
echo.
echo [OK] All parts installed.
if exist "%~dp0groq_key.txt" goto shortcut
echo.
echo  Opening the free Groq key page...
echo  Sign in with Google, click "Create API Key", then COPY it.
start https://console.groq.com/keys
set /p KEY= Paste your Groq key here (right-click to paste) and press Enter:
if "%KEY%"=="" goto key
>"%~dp0groq_key.txt" echo %KEY%
echo [OK] Key saved.

REM ---------- 4. Desktop shortcut ----------
:shortcut
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Jarvis.lnk');$s.TargetPath='%~dp0start_jarvis.bat';$s.WorkingDirectory='%~dp0';$s.Save()"
echo [OK] "Jarvis" shortcut added to your Desktop.
echo.
echo  =========================================
echo   DONE!  Double-click "Jarvis" on your Desktop.
echo   Then press ALT+5 or say "Hey Jarvis".
echo   Phone: scan the QR code in the Jarvis window.
echo   If Windows Firewall asks, click ALLOW (Private networks).
echo  =========================================
echo.
pause
