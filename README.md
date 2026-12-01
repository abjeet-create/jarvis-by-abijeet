# J.A.R.V.I.S. — Nepali + English AI Assistant

**Made by abjet._.**

A voice assistant for Windows with an Iron Man–style interface. Talk to it in **English or नेपाली**, and control your laptop from **any phone (iPhone or Android)** by scanning a QR code.

## Features
- **Wake it up:** press **Alt + 5** or say **"Hey Jarvis"** / **"जार्भिस"**
- **Live mode:** keep talking without saying the wake word again. Say "goodbye" / "बिदा" to stop.
- **Neural voice:** a British "Jarvis" voice for English and a natural Nepali voice
- **Futuristic interface:** an animated arc-reactor core that reacts to listening, thinking and speaking, plus live system stats and chat
- **Phone remote:** scan the QR code to get
  - commands (type, or use your keyboard's 🎤)
  - a touchpad and keyboard for the laptop
  - a live view of the laptop screen (tap to click)
  - media, volume, lock, sleep, restart and shutdown controls
  - quick launch for YouTube, Facebook, TikTok and more
- **Free AI:** Groq (fast) or Google Gemini (better at Nepali). It picks a working model automatically.

## Install (Windows)
1. Download the project and extract it to `C:\Jarvis_Groq`.
2. Double-click **`install_jarvis.bat`**. It installs Python if needed, installs the required packages, asks for your free key and adds a Desktop shortcut.
   - Groq key: https://console.groq.com/keys
   - Or Gemini: put your key in `gemini_key.txt` instead of `groq_key.txt`.
3. Double-click **Jarvis** on your Desktop.

## Phone control
1. Connect your phone to the **same Wi-Fi** as the laptop.
2. Scan the QR code in the Jarvis window with your phone camera.
3. If Windows Firewall asks, click **Allow** (Private networks).
4. Optional: on your phone, use **Share → Add to Home Screen** to get an app icon.

Every request needs the secret code inside the QR link. To lock out old phones, delete `remote_token.txt` and restart Jarvis, which creates a new code.

## Files
| File | What it does |
|---|---|
| `jarvis.py` | The assistant: voice, AI brain, actions |
| `jarvis_ui.py` | The futuristic desktop interface |
| `jarvis_remote.py` | The phone remote (web server + QR) |
| `install_jarvis.bat` | One-click installer |
| `start_jarvis.bat` | Starts Jarvis |
| `debug_jarvis.bat` | Shows errors if something goes wrong |

> Never upload `groq_key.txt`, `gemini_key.txt` or `remote_token.txt`. They contain your private keys and are listed in `.gitignore`.

## Settings (in `start_jarvis.bat`)
- `JARVIS_HOTKEY=alt+5` sets the on/off key.
- `JARVIS_LANG=auto` sets the listening language: `auto`, `en` or `ne`.
- `JARVIS_USER=sir` sets what Jarvis calls you.
- `JARVIS_VOICE_EN` / `JARVIS_VOICE_NE` change the voices (e.g. `en-US-GuyNeural`).
- `JARVIS_SFX=0` turns off sound effects.
