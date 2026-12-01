"""
J.A.R.V.I.S. - Nepali + English voice assistant
------------------------------------------------
Turn ON:   press the hotkey (default Alt+5)  OR  say "Hey Jarvis" / "जार्भिस"
Live mode: talk freely in Nepali or English - Jarvis replies in the same language.
Turn OFF:  press the hotkey again, say "goodbye" / "बिदा", or stay silent.

AI brain (free, online): Google Gemini  -> GEMINI_API_KEY (https://aistudio.google.com/apikey)
Also supported: groq, openrouter, ollama (set JARVIS_PROVIDER)

Run:  python jarvis.py          (voice)
      python jarvis.py --text   (type instead)
"""

import os, sys, io, json, re, time, datetime, platform, subprocess, threading, webbrowser, urllib.parse

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import requests

# ============================ CONFIG ============================
PROVIDER = os.getenv("JARVIS_PROVIDER", "gemini").lower()   # gemini | groq | openrouter | ollama
MODELS = {
    "gemini": os.getenv("JARVIS_MODEL", "auto"),   # auto = try newest free models until one works
    "groq": os.getenv("JARVIS_MODEL", "auto"),
    "openrouter": os.getenv("JARVIS_MODEL", "meta-llama/llama-3.3-70b-instruct:free"),
    "ollama": os.getenv("JARVIS_MODEL", "llama3.2"),
}
KEYS = {
    "gemini": os.getenv("GEMINI_API_KEY", ""),
    "groq": os.getenv("GROQ_API_KEY", ""),
    "openrouter": os.getenv("OPENROUTER_API_KEY", ""),
    "ollama": "local",
}
HOTKEY = os.getenv("JARVIS_HOTKEY", "alt+5")      # Fn can't be seen by Windows, so Alt+5 is the default
LANG_MODE = os.getenv("JARVIS_LANG", "auto")      # auto | en | ne
USER_NAME = os.getenv("JARVIS_USER", "sir")

WAKE_WORDS = ["jarvis", "jervis", "javis", "जार्भिस", "जार्विस", "जर्भिस", "जार्भीस", "जारभिस"]
SLEEP_WORDS = ["goodbye", "good bye", "standby", "stand by", "go to sleep", "that's all", "bye jarvis",
               "बिदा", "बाइ", "पछि भेटौंला", "सुत", "आराम गर", "बन्द हो"]
LIVE_SILENCE_LIMIT = 2
NOTES_FILE = "jarvis_notes.txt"
OS = platform.system()
TEXT_MODE = "--text" in sys.argv
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
# ================================================================

try:
    import pyautogui
except Exception:
    pyautogui = None
try:
    import psutil
except Exception:
    psutil = None


# ============================ VOICE OUT ============================
VOICES = {   # Microsoft neural voices (free, online). British male = classic Jarvis.
    "en": os.getenv("JARVIS_VOICE_EN", "en-GB-RyanNeural"),
    "ne": os.getenv("JARVIS_VOICE_NE", "ne-NP-SagarNeural"),
}


class Voice:
    """Speaks Nepali (Devanagari) or English. Neural voice first, then Google TTS, then offline."""
    def __init__(self):
        self.lock = threading.Lock()
        self.pygame = self.edge = self.gtts = None
        try:
            import pygame
            pygame.mixer.init(frequency=44100, size=-16, channels=2)
            self.pygame = pygame
        except Exception as e:
            print(f"[voice] pygame audio unavailable ({e}).")
        try:
            import edge_tts
            self.edge = edge_tts
        except Exception:
            print("[voice] edge-tts not installed - run install_jarvis.bat for the neural Jarvis voice.")
        try:
            from gtts import gTTS
            self.gtts = gTTS
        except Exception:
            pass
        self.engine = None
        try:
            import pyttsx3
            self.engine = pyttsx3.init()
            self.engine.setProperty("rate", 185)
            for v in self.engine.getProperty("voices"):
                if any(n in v.name.lower() for n in ["david", "daniel", "george", "male", "alex"]):
                    self.engine.setProperty("voice", v.id)
                    break
        except Exception:
            pass

    def say(self, text):
        if not text:
            return
        print(f"\nJARVIS: {text}")
        lang = "ne" if DEVANAGARI.search(text) else "en"
        with self.lock:
            if self.pygame and self.edge:
                try:
                    self._play_mp3(self._edge_mp3(text, lang))
                    return
                except Exception as e:
                    print(f"[voice] neural voice failed ({e}), using backup voice.")
            if self.pygame and self.gtts:
                try:
                    buf = io.BytesIO()
                    self.gtts(text=text, lang=lang, tld="co.uk" if lang == "en" else "com").write_to_fp(buf)
                    self._play_mp3(buf.getvalue())
                    return
                except Exception as e:
                    print(f"[voice] online voice failed: {e}")
            if self.engine and lang == "en":
                self.engine.say(text)
                self.engine.runAndWait()

    def _edge_mp3(self, text, lang):
        import asyncio

        async def run():
            com = self.edge.Communicate(text, VOICES[lang], rate="+6%", pitch="-3Hz")
            data = bytearray()
            async for chunk in com.stream():
                if chunk.get("type") == "audio":
                    data += chunk["data"]
            return bytes(data)
        data = asyncio.run(run())
        if not data:
            raise RuntimeError("no audio received")
        return data

    def _play_mp3(self, data):
        m = self.pygame.mixer.music
        m.load(io.BytesIO(data), "mp3")
        m.play()
        while m.get_busy():
            time.sleep(0.04)
        m.unload()


voice = Voice()


# ============================ EARS ============================
class Ears:
    def __init__(self):
        if TEXT_MODE:
            return
        import speech_recognition as sr
        self.sr = sr
        self.rec = sr.Recognizer()
        self.rec.dynamic_energy_threshold = True
        self.rec.pause_threshold = 0.8
        self.mic = sr.Microphone()
        with self.mic as src:
            print("[ears] Calibrating to room noise...")
            self.rec.adjust_for_ambient_noise(src, duration=1.5)

    def _recognize(self, audio):
        """Try English and Nepali, keep the more confident result."""
        langs = {"en": ["en-IN"], "ne": ["ne-NP"]}.get(LANG_MODE, ["en-IN", "ne-NP"])
        best_text, best_score = "", -1.0
        for lang in langs:
            try:
                res = self.rec.recognize_google(audio, language=lang, show_all=True)
            except self.sr.UnknownValueError:
                continue
            if not isinstance(res, dict) or not res.get("alternative"):
                continue
            top = res["alternative"][0]
            text = top.get("transcript", "")
            score = top.get("confidence", 0.6)
            if lang == "ne-NP" and not DEVANAGARI.search(text):
                score -= 0.2
            if score > best_score:
                best_text, best_score = text, score
        return best_text

    def listen(self, timeout=None, phrase_limit=12):
        if TEXT_MODE:
            try:
                return input("\nYOU: ").strip().lower()
            except EOFError:
                sys.exit(0)
        try:
            with self.mic as src:
                audio = self.rec.listen(src, timeout=timeout, phrase_time_limit=phrase_limit)
            text = self._recognize(audio)
            if text:
                print(f"\nYOU: {text}")
            return text.lower()
        except self.sr.WaitTimeoutError:
            return ""
        except self.sr.RequestError as e:
            print(f"[ears] Speech service error (check internet): {e}")
            time.sleep(1)
            return ""


# ============================ BRAIN ============================
SYSTEM_PROMPT = """You are J.A.R.V.I.S., a witty, loyal, highly capable AI assistant (like Tony Stark's).
Address the user as "{user}" (in Nepali you may use "हजुर"). Replies are SPOKEN aloud: 1-3 short sentences, no markdown, no emojis, no lists.
LANGUAGE: The user speaks Nepali, English, or a mix. Reply in the SAME language they used.
Nepali replies MUST be written in Devanagari script (e.g. "नमस्ते हजुर, म तयार छु।"). English replies in English.
Current local date/time: {now}. OS: {os}. The user is in Nepal unless they say otherwise.

You can control the computer. ALWAYS reply with ONLY a JSON object (keys and action fields in English):
{{"say": "what you speak", "actions": [ {{"type": "...", ...}} ]}}
Use an empty actions list when no action is needed.

Actions:
- {{"type":"open_url","url":"https://..."}}
- {{"type":"search_web","query":"..."}}            (news, weather, prices, live facts)
- {{"type":"play_youtube","query":"..."}}
- {{"type":"open_app","name":"notepad|calculator|chrome|spotify|..."}}
- {{"type":"close_app","name":"process name e.g. notepad.exe / chrome"}}
- {{"type":"type_text","text":"..."}}
- {{"type":"press_keys","keys":["ctrl","s"]}}
- {{"type":"volume","direction":"up|down|mute","steps":5}}
- {{"type":"media","command":"playpause|next|previous"}}
- {{"type":"screenshot"}}
- {{"type":"timer","seconds":300,"label":"tea"}}
- {{"type":"note","text":"..."}}
- {{"type":"read_notes"}}
- {{"type":"system_status"}}
- {{"type":"lock_screen"}}
- {{"type":"power","command":"shutdown|restart|sleep"}}   (only if clearly asked)
- {{"type":"set_language","mode":"en|ne|auto"}}          (user wants to listen only in English / Nepali / both)
- {{"type":"sleep_mode"}}

Never invent action types."""


class Brain:
    def __init__(self):
        if PROVIDER not in KEYS:
            sys.exit(f"Unknown JARVIS_PROVIDER '{PROVIDER}'.")
        self.key = KEYS[PROVIDER]
        if not self.key:
            sys.exit(f"Missing API key for {PROVIDER}. Get a free Gemini key: https://aistudio.google.com/apikey")
        self.model = MODELS[PROVIDER]
        self.history = []

    def system(self):
        now = datetime.datetime.now().strftime("%A, %d %B %Y, %I:%M %p")
        return SYSTEM_PROMPT.format(user=USER_NAME, now=now, os=OS)

    def think(self, user_text):
        self.history.append({"role": "user", "content": user_text})
        self.history = self.history[-20:]
        try:
            raw = {"gemini": self._gemini, "ollama": self._ollama}.get(PROVIDER, self._openai_compatible)()
        except Exception as e:
            self.history.pop()
            nep = bool(DEVANAGARI.search(user_text))
            msg = "माफ गर्नुहोस्, सर्भरसँग जडान हुन सकेन।" if nep else f"I'm having trouble reaching my servers, {USER_NAME}."
            print(f"[brain] {e}")
            return {"say": f"{msg} {short_err(e)}", "actions": []}
        reply = parse_json(raw)
        self.history.append({"role": "assistant", "content": json.dumps(reply, ensure_ascii=False)})
        return reply

    GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
    # fast "lite" models first (quick replies, bigger free limits), then the smarter ones
    GEMINI_CANDIDATES = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-flash-lite-latest",
                         "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.8-flash",
                         "gemini-3-flash-preview", "gemini-flash-latest", "gemini-2.5-flash"]
    working_model = None

    def _gemini_headers(self):
        return {"x-goog-api-key": self.key, "Content-Type": "application/json"}  # key not printed in errors

    def _gemini_live_models(self):
        """Ask Google which flash models this key can use right now."""
        try:
            r = requests.get(f"{self.GEMINI_BASE}/models?pageSize=200", headers=self._gemini_headers(), timeout=15)
            r.raise_for_status()
            names = [m["name"].split("/")[-1] for m in r.json().get("models", [])
                     if "generateContent" in m.get("supportedGenerationMethods", [])]
            flash = [n for n in names if "flash" in n and not any(x in n for x in ("image", "tts", "audio", "live", "embed"))]
            return sorted(flash, reverse=True)
        except Exception as e:
            print(f"[brain] Could not list models: {e}")
            return []

    def _gemini(self):
        contents = [{"role": "model" if m["role"] == "assistant" else "user",
                     "parts": [{"text": m["content"]}]} for m in self.history]
        base_cfg = {"temperature": 0.7, "responseMimeType": "application/json"}
        if self.model != "auto":
            candidates = [self.model]
        else:
            candidates = list(self.GEMINI_CANDIDATES)
            if self.working_model:                         # last model that worked goes first
                candidates.remove(self.working_model) if self.working_model in candidates else None
                candidates.insert(0, self.working_model)
            if not getattr(self, "_listed", False):        # add any other models Google offers (once)
                self._listed = True
                self.GEMINI_CANDIDATES += [m for m in self._gemini_live_models() if m not in self.GEMINI_CANDIDATES]
                candidates += [m for m in self.GEMINI_CANDIDATES if m not in candidates]

        last_err = None
        for model in candidates:
            for use_low_thinking in (True, False):         # low thinking = much faster replies
                cfg = dict(base_cfg)
                if use_low_thinking:
                    cfg["thinkingConfig"] = {"thinkingLevel": "low"}
                body = {"systemInstruction": {"parts": [{"text": self.system()}]},
                        "contents": contents, "generationConfig": cfg}
                try:
                    r = requests.post(f"{self.GEMINI_BASE}/models/{model}:generateContent",
                                      json=body, headers=self._gemini_headers(), timeout=20)
                except (requests.Timeout, requests.ConnectionError) as e:
                    last_err = f"{model}: timed out"
                    print(f"[brain] {model} too slow, trying next...")
                    break
                if r.status_code == 200:
                    if self.working_model != model:
                        print(f"[brain] Using model: {model}")
                    self.working_model = model
                    parts = r.json()["candidates"][0]["content"]["parts"]
                    return "".join(p.get("text", "") for p in parts if not p.get("thought"))
                try:
                    detail = r.json().get("error", {}).get("message", "")
                except Exception:
                    detail = r.text[:200]
                if r.status_code == 400 and use_low_thinking and "think" in detail.lower():
                    continue                               # model doesn't support thinkingLevel -> retry without
                if r.status_code in (404, 429, 500, 502, 503, 504):
                    last_err = f"{r.status_code} {model}"
                    print(f"[brain] {model} unavailable ({r.status_code}), trying next...")
                    break
                raise RuntimeError(f"{r.status_code} {model}: {detail}")
        raise RuntimeError(f"All Gemini models busy ({last_err})")

    def _ollama(self):
        host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        body = {"model": self.model, "stream": False, "format": "json",
                "messages": [{"role": "system", "content": self.system()}] + self.history}
        r = requests.post(f"{host}/api/chat", json=body, timeout=120)
        r.raise_for_status()
        return r.json()["message"]["content"]

    # preferred chat models, best first (matched by name; Groq's list changes often)
    OAI_PREFER = ["llama-4-maverick", "gpt-oss-120b", "llama-4-scout", "kimi-k2", "llama-3.3-70b",
                  "qwen3", "qwen", "gpt-oss-20b", "llama"]
    OAI_SKIP = ("guard", "whisper", "tts", "playai", "orpheus", "prompt", "embed", "safeguard", "vision", "compound")

    def _oai_list_models(self, base, headers):
        try:
            r = requests.get(f"{base}/models", headers=headers, timeout=15)
            r.raise_for_status()
            ids = [m["id"] for m in r.json().get("data", []) if m.get("active", True)]
        except Exception as e:
            print(f"[brain] Could not list models: {e}")
            return []
        ids = [i for i in ids if not any(s in i.lower() for s in self.OAI_SKIP)]
        ranked = []
        for p in self.OAI_PREFER:
            ranked += [i for i in ids if p in i.lower() and i not in ranked]
        return ranked + [i for i in ids if i not in ranked]

    def _openai_compatible(self):
        base = {"groq": "https://api.groq.com/openai/v1", "openrouter": "https://openrouter.ai/api/v1"}[PROVIDER]
        headers = {"Authorization": f"Bearer {self.key}"}
        msgs = [{"role": "system", "content": self.system()}] + self.history

        if self.model in ("", "auto"):
            candidates = []
        else:
            candidates = [self.model]
        if not candidates or getattr(self, "_need_list", False):
            candidates += [m for m in self._oai_list_models(base, headers) if m not in candidates]

        last = None
        for model in candidates:
            for use_json in (PROVIDER == "groq", False):
                body = {"model": model, "temperature": 0.7, "messages": msgs}
                if use_json:
                    body["response_format"] = {"type": "json_object"}
                try:
                    r = requests.post(f"{base}/chat/completions", json=body, timeout=30, headers=headers)
                except (requests.Timeout, requests.ConnectionError):
                    last = f"{model}: timed out"
                    break
                if r.status_code == 200:
                    if self.model != model:
                        print(f"[brain] Using model: {model}")
                        self.model = model
                    return r.json()["choices"][0]["message"]["content"]
                try:
                    detail = r.json().get("error", {}).get("message", "")
                except Exception:
                    detail = r.text[:200]
                if r.status_code == 400 and use_json:
                    continue                                   # model can't do JSON mode -> retry plain
                if r.status_code in (401, 403):
                    raise RuntimeError(f"{r.status_code} key rejected: {detail}")
                last = f"{r.status_code} {model}: {detail}"
                print(f"[brain] {model} unavailable ({r.status_code}), trying another...")
                if r.status_code in (400, 404) and len(candidates) == 1 and not getattr(self, "_need_list", False):
                    self._need_list = True                     # chosen model is gone -> find others
                    candidates += [m for m in self._oai_list_models(base, headers) if m not in candidates]
                break
        raise RuntimeError(f"All models busy ({last})")


def parse_json(raw):
    try:
        data = json.loads(raw)
    except Exception:
        m = re.search(r"\{.*\}", raw or "", re.S)
        try:
            data = json.loads(m.group(0)) if m else None
        except Exception:
            data = None
    if not isinstance(data, dict):
        return {"say": (raw or "").strip()[:400], "actions": []}
    data.setdefault("say", "")
    acts = data.get("actions") or []
    data["actions"] = acts if isinstance(acts, list) else [acts]
    return data


def short_err(e):
    s = str(e)
    if "busy" in s or "429" in s or "503" in s:
        return "Google's servers are busy, please try again in a minute."
    if "401" in s or "403" in s or "400" in s:
        return "Check the API key."
    return ""


# ============================ ACTIONS ============================
def open_app(name):
    n = name.strip()
    aliases = {
        "Windows": {"calculator": "calc", "notepad": "notepad", "paint": "mspaint", "explorer": "explorer",
                    "file explorer": "explorer", "settings": "ms-settings:", "cmd": "cmd", "terminal": "wt",
                    "task manager": "taskmgr", "word": "winword", "excel": "excel", "powerpoint": "powerpnt",
                    "chrome": "chrome", "edge": "msedge", "spotify": "spotify:", "camera": "microsoft.windows.camera:"},
        "Darwin": {"calculator": "Calculator", "notepad": "TextEdit", "chrome": "Google Chrome",
                   "terminal": "Terminal", "settings": "System Settings", "finder": "Finder"},
        "Linux": {"calculator": "gnome-calculator", "notepad": "gedit", "chrome": "google-chrome",
                  "terminal": "gnome-terminal", "files": "nautilus"},
    }.get(OS, {})
    target = aliases.get(n.lower(), n)
    if OS == "Windows":
        subprocess.Popen(f'start "" "{target}"', shell=True)
    elif OS == "Darwin":
        subprocess.Popen(["open", "-a", target])
    else:
        subprocess.Popen([target])


def close_app(name):
    if OS == "Windows":
        proc = name if name.lower().endswith(".exe") else name + ".exe"
        subprocess.run(["taskkill", "/IM", proc, "/F"], capture_output=True)
    else:
        subprocess.run(["pkill", "-f", name], capture_output=True)


def need_gui():
    if not pyautogui:
        voice.say(f"I need the pyautogui package for that, {USER_NAME}.")
        return False
    return True


def run_action(a, state):
    global LANG_MODE
    t = (a.get("type") or "").lower()
    try:
        if t == "open_url":
            url = a.get("url", "")
            webbrowser.open(url if url.startswith("http") else "https://" + url)
        elif t == "search_web":
            webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote(a.get("query", "")))
        elif t == "play_youtube":
            webbrowser.open("https://www.youtube.com/results?search_query=" + urllib.parse.quote(a.get("query", "")))
        elif t == "open_app":
            open_app(a.get("name", ""))
        elif t == "close_app":
            close_app(a.get("name", ""))
        elif t == "type_text" and need_gui():
            time.sleep(0.5)
            text = a.get("text", "")
            if DEVANAGARI.search(text):           # Nepali text: paste via clipboard
                try:
                    import pyperclip
                    pyperclip.copy(text)
                    pyautogui.hotkey("command" if OS == "Darwin" else "ctrl", "v")
                except Exception:
                    voice.say("Install pyperclip to type Nepali text.")
            else:
                pyautogui.write(text, interval=0.02)
        elif t == "press_keys" and need_gui():
            pyautogui.hotkey(*a.get("keys", []))
        elif t == "volume" and need_gui():
            d = a.get("direction", "up")
            key = {"up": "volumeup", "down": "volumedown", "mute": "volumemute"}.get(d, "volumeup")
            pyautogui.press(key, presses=1 if d == "mute" else int(a.get("steps", 5)))
        elif t == "media" and need_gui():
            key = {"playpause": "playpause", "next": "nexttrack", "previous": "prevtrack"}.get(a.get("command"), "playpause")
            pyautogui.press(key)
        elif t == "screenshot" and need_gui():
            fn = datetime.datetime.now().strftime("screenshot_%Y%m%d_%H%M%S.png")
            pyautogui.screenshot(fn)
            print(f"[hands] Saved {os.path.abspath(fn)}")
        elif t == "timer":
            secs, label = int(a.get("seconds", 60)), a.get("label", "timer")
            threading.Timer(secs, lambda: voice.say(f"{USER_NAME}, your {label} timer is done.")).start()
        elif t == "note":
            with open(NOTES_FILE, "a", encoding="utf-8") as f:
                f.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M}] {a.get('text', '')}\n")
        elif t == "read_notes":
            notes = open(NOTES_FILE, encoding="utf-8").read().strip() if os.path.exists(NOTES_FILE) else ""
            voice.say(notes[-600:] if notes else "You have no notes yet.")
        elif t == "system_status":
            if psutil:
                b = psutil.sensors_battery()
                bat = f"Battery {int(b.percent)} percent{', charging' if b.power_plugged else ''}. " if b else ""
                voice.say(f"{bat}CPU {psutil.cpu_percent(interval=0.5):.0f} percent, "
                          f"memory {psutil.virtual_memory().percent:.0f} percent.")
        elif t == "lock_screen":
            if OS == "Windows":
                subprocess.run("rundll32.exe user32.dll,LockWorkStation")
            elif OS == "Darwin":
                subprocess.run(["pmset", "displaysleepnow"])
            else:
                subprocess.run(["loginctl", "lock-session"])
        elif t == "power":
            cmd = a.get("command", "")
            voice.say(f"Confirm {cmd}? Say yes. / पक्का हो भने 'हो' भन्नुहोस्।")
            ans = state["ears"].listen(timeout=6, phrase_limit=4)
            if any(w in ans for w in ["yes", "हो", "हुन्छ"]):
                cmds = {
                    "Windows": {"shutdown": "shutdown /s /t 5", "restart": "shutdown /r /t 5",
                                "sleep": "rundll32.exe powrprof.dll,SetSuspendState 0,1,0"},
                    "Darwin": {"shutdown": "osascript -e 'tell app \"System Events\" to shut down'",
                               "restart": "osascript -e 'tell app \"System Events\" to restart'",
                               "sleep": "pmset sleepnow"},
                    "Linux": {"shutdown": "systemctl poweroff", "restart": "systemctl reboot",
                              "sleep": "systemctl suspend"},
                }[OS]
                if cmd in cmds:
                    subprocess.Popen(cmds[cmd], shell=True)
            else:
                voice.say("Cancelled.")
        elif t == "set_language":
            mode = a.get("mode", "auto")
            if mode in ("en", "ne", "auto"):
                LANG_MODE = mode
                print(f"[ears] Listening language: {mode}")
        elif t == "sleep_mode":
            state["live"] = False
    except Exception as e:
        print(f"[hands] Action {t} failed: {e}")


# ============================ HOTKEY ============================
wake_event = threading.Event()


def setup_hotkey():
    try:
        import keyboard
        keyboard.add_hotkey(HOTKEY, wake_event.set)
        print(f"[hotkey] Press {HOTKEY.upper()} to turn Jarvis on/off.")
    except Exception as e:
        print(f"[hotkey] Hotkey disabled ({e}). Wake word still works.")


# ============================ MAIN LOOP ============================
def greeting():
    h = datetime.datetime.now().hour
    part = "morning" if h < 12 else "afternoon" if h < 17 else "evening"
    return f"Namaste {USER_NAME}, good {part}. All systems online. How can I help?"


def is_wake(text):
    return any(w in text for w in WAKE_WORDS)


def after_wake(text):
    pattern = "|".join(map(re.escape, WAKE_WORDS))
    return re.split(pattern, text, maxsplit=1)[-1].strip(" ,.!?।")


QUICK_SITES = {
    "youtube": "https://www.youtube.com", "facebook": "https://www.facebook.com",
    "google": "https://www.google.com", "gmail": "https://mail.google.com",
    "instagram": "https://www.instagram.com", "tiktok": "https://www.tiktok.com",
    "whatsapp": "https://web.whatsapp.com", "messenger": "https://www.messenger.com",
    "github": "https://github.com", "twitter": "https://x.com", "netflix": "https://www.netflix.com",
    "chatgpt": "https://chatgpt.com", "gemini": "https://gemini.google.com",
    "यूट्युब": "https://www.youtube.com", "युट्युब": "https://www.youtube.com",
    "फेसबुक": "https://www.facebook.com", "गुगल": "https://www.google.com",
}


def quick_command(text):
    """Instant replies for simple commands - no AI needed, works even if Gemini is busy."""
    t = text.strip().lower()
    nep = bool(DEVANAGARI.search(t))
    m = re.fullmatch(r"(?:please\s+)?(?:open|launch|start|go to)\s+(.+?)(?:\s+please)?", t) or \
        re.fullmatch(r"(.+?)\s*(?:खोल|खोलिदेऊ|खोल्नुहोस्|खोलिदिनुस्)\.?", t)
    if m:
        name = re.sub(r"^(the|my)\s+", "", m.group(1).strip(" ."))
        if name in QUICK_SITES:
            webbrowser.open(QUICK_SITES[name])
            return "खोल्दैछु।" if nep else f"Opening {name.title()}, {USER_NAME}."
    if t in ("what time is it", "what's the time", "time", "समय कति भयो", "कति बज्यो"):
        return datetime.datetime.now().strftime("It's %I:%M %p.")
    if t in ("what's the date", "what is the date today", "today's date", "आज कति गते"):
        return datetime.datetime.now().strftime("Today is %A, %d %B %Y.")
    return None


def handle(text, brain, state):
    quick = quick_command(text)
    if quick:
        voice.say(quick)
        return
    reply = brain.think(text)
    voice.say(reply.get("say", ""))
    for a in reply["actions"]:
        if isinstance(a, dict):
            run_action(a, state)


def main():
    print(__doc__)
    print(f"[brain] {PROVIDER} / {MODELS[PROVIDER]}   [language] {LANG_MODE}")
    brain, ears = Brain(), Ears()
    state = {"live": False, "ears": ears}
    setup_hotkey()
    voice.say(f"Jarvis standing by. Press {HOTKEY.replace('+', ' ')} or say hey Jarvis.")
    silent = 0

    while True:
        # ---------------- STANDBY ----------------
        if not state["live"]:
            heard = "" if wake_event.is_set() else ears.listen(timeout=2, phrase_limit=6)
            by_key = wake_event.is_set()
            wake_event.clear()
            if not by_key and not is_wake(heard):
                continue
            state["live"], silent = True, 0
            cmd = after_wake(heard) if heard else ""
            if len(cmd) > 2:
                handle(cmd, brain, state)
            else:
                voice.say(greeting())
            continue

        # ---------------- LIVE MODE ----------------
        print("\n[LIVE] Listening... (English / नेपाली)")
        heard = ears.listen(timeout=8, phrase_limit=15)
        if wake_event.is_set():                        # hotkey pressed again -> off
            wake_event.clear()
            voice.say("Standing by.")
            state["live"] = False
            continue
        if not heard:
            silent += 1
            if silent >= LIVE_SILENCE_LIMIT:
                voice.say("Going to standby.")
                state["live"] = False
            continue
        silent = 0
        if any(w in heard for w in SLEEP_WORDS):
            voice.say("ठिक छ हजुर, म यहीँ छु।" if DEVANAGARI.search(heard) else f"Very well, {USER_NAME}. I'll be here.")
            state["live"] = False
            continue
        if heard in ("exit", "quit", "jarvis exit"):
            voice.say("Powering down. Goodbye.")
            os._exit(0)
        handle(heard, brain, state)
        if not state["live"]:
            voice.say("Standing by.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nJarvis offline.")
        os._exit(0)
