"""
J.A.R.V.I.S. - Futuristic interface  (Made by abjet._.)
-------------------------------------------------------
Animated arc-reactor core that reacts to Jarvis:
  dim blue = standby | cyan = online | teal ripples = listening
  amber sweep = thinking | pulsing wave = speaking | red = error
Scan the QR code with your phone (same Wi-Fi) to control the laptop.
Run:  double-click start_jarvis.bat.   F11 = fullscreen, Esc = leave fullscreen.
"""

import os, sys, math, time, random, queue, threading, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

import tkinter as tk
from tkinter import font as tkfont

CREDIT = "MADE BY ABJET._."

# ---------- shared state ----------
APP = {"muted": False, "brain": None, "state": "booting",
       "st": {"live": False, "ears": None, "silent": 0}}
HIST, _hid = [], [0]
busy = threading.Lock()


class EvQueue(queue.Queue):
    """Queue to the UI that also records the chat so the phone can read it."""
    def put(self, item, block=True, timeout=None):
        kind, val = item
        if kind in ("you", "jarvis", "error"):
            _hid[0] += 1
            HIST.append({"id": _hid[0], "who": kind, "text": str(val),
                         "ts": datetime.datetime.now().strftime("%H:%M")})
            del HIST[:-150]
        elif kind == "state":
            APP["state"] = val
        super().put(item, block, timeout)


events = EvQueue()


# ---------- capture Jarvis's printed logs into the UI ----------
class Tee:
    def __init__(self, orig):
        self.orig, self.buf = orig, ""

    def write(self, s):
        if self.orig:
            try:
                self.orig.write(s)
            except Exception:
                pass
        self.buf += s
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            if line.strip():
                events.put(("log", line.strip()))

    def flush(self):
        if self.orig:
            try:
                self.orig.flush()
            except Exception:
                pass


sys.stdout, sys.stderr = Tee(sys.stdout), Tee(sys.stderr)

try:
    import jarvis as J   # the assistant itself
except Exception:
    import traceback
    with open(os.path.join(HERE, "jarvis_error.txt"), "w", encoding="utf-8") as f:
        f.write(traceback.format_exc())
    raise

try:
    import jarvis_remote as R
except Exception as _e:
    R = None
    print(f"[remote] phone link unavailable ({_e})")

try:
    import psutil
except Exception:
    psutil = None


def set_state(s):
    events.put(("state", s))


def idle_state():
    set_state("live" if APP["st"]["live"] else "standby")


# ---------- hook Jarvis so the UI sees everything ----------
_orig_say = J.voice.say


def ui_say(text):
    if not text:
        return
    events.put(("jarvis", text))
    set_state("speaking")
    try:
        _orig_say(text)
    finally:
        idle_state()


J.voice.say = ui_say

_orig_listen = J.Ears.listen


def ui_listen(self, timeout=None, phrase_limit=12):
    if APP["st"]["live"]:
        set_state("listening")
    text = _orig_listen(self, timeout, phrase_limit)
    if text and APP["st"]["live"]:
        events.put(("you", text))
    if APP["st"]["live"]:
        idle_state()
    return text


J.Ears.listen = ui_listen

_orig_think = J.Brain.think


def ui_think(self, text):
    set_state("thinking")
    try:
        return _orig_think(self, text)
    finally:
        idle_state()


J.Brain.think = ui_think


def go_live():
    APP["st"]["live"], APP["st"]["silent"] = True, 0
    events.put(("live", True))
    idle_state()


def go_standby():
    APP["st"]["live"] = False
    events.put(("live", False))
    idle_state()


def run_command(text):
    with busy:
        J.handle(text, APP["brain"], APP["st"])
    if not APP["st"]["live"]:
        events.put(("live", False))
        idle_state()


def submit_text(text):
    """Typed command from the window or the phone."""
    if not APP["brain"]:
        return

    def go():
        events.put(("you", text))
        if not APP["st"]["live"]:
            go_live()
        run_command(text)
    threading.Thread(target=go, daemon=True).start()


# ---------- the assistant loop (runs in background) ----------
def worker():
    try:
        APP["brain"] = J.Brain()
    except SystemExit as e:
        events.put(("error", str(e) or "Missing API key. Run install_jarvis.bat."))
        return
    ears = None
    if not J.TEXT_MODE:
        try:
            ears = J.Ears()
        except Exception as e:
            events.put(("log", f"[ears] Microphone not available ({e}). Type commands instead."))
    st = APP["st"]
    st["ears"] = ears
    J.setup_hotkey()
    events.put(("ready", None))
    time.sleep(2.6)          # let the boot animation finish
    ui_say(f"Jarvis online. Press {J.HOTKEY.replace('+', ' ')} or say hey Jarvis.")

    while True:
        try:
            key = J.wake_event.is_set()
            if key:
                J.wake_event.clear()
            no_mic = ears is None or APP["muted"]

            if not st["live"]:                                   # ---- STANDBY
                if key:
                    go_live()
                    ui_say(J.greeting())
                    continue
                if no_mic:
                    time.sleep(0.15)
                    continue
                heard = ears.listen(timeout=2, phrase_limit=6)
                if J.wake_event.is_set() or st["live"] or not J.is_wake(heard):
                    continue
                go_live()
                events.put(("you", heard))
                cmd = J.after_wake(heard)
                if len(cmd) > 2:
                    run_command(cmd)
                else:
                    ui_say(J.greeting())
                continue

            if key:                                              # ---- LIVE
                go_standby()
                ui_say("Standing by.")
                continue
            if no_mic:
                time.sleep(0.15)
                continue
            heard = ears.listen(timeout=8, phrase_limit=15)
            if J.wake_event.is_set() or not st["live"]:
                continue
            if not heard:
                st["silent"] += 1
                if st["silent"] >= J.LIVE_SILENCE_LIMIT:
                    go_standby()
                    ui_say("Going to standby.")
                continue
            st["silent"] = 0
            if any(w in heard for w in J.SLEEP_WORDS):
                go_standby()
                ui_say("ठिक छ हजुर, म यहीँ छु।" if J.DEVANAGARI.search(heard)
                       else f"Very well, {J.USER_NAME}. I'll be here.")
                continue
            if heard in ("exit", "quit", "jarvis exit"):
                ui_say("Powering down. Goodbye.")
                os._exit(0)
            run_command(heard)
            if not st["live"]:
                ui_say("Standing by.")
        except Exception as e:
            events.put(("log", f"[error] {e}"))
            time.sleep(1)


# ---------- phone remote ----------
def sys_stats():
    d = {"cpu": None, "mem": None, "bat": None, "plugged": False}
    if psutil:
        d["cpu"] = round(psutil.cpu_percent(interval=None))
        d["mem"] = round(psutil.virtual_memory().percent)
        try:
            b = psutil.sensors_battery()
            if b:
                d["bat"], d["plugged"] = round(b.percent), bool(b.power_plugged)
        except Exception:
            pass
    return d


def current_model():
    brain = APP["brain"]
    return str((getattr(brain, "working_model", None) or getattr(brain, "model", None)
                or J.MODELS.get(J.PROVIDER, "?")) if brain else J.MODELS.get(J.PROVIDER, "?"))


def remote_state(since):
    d = {"state": APP["state"], "live": APP["st"]["live"], "provider": J.PROVIDER,
         "model": current_model(), "chat": [m for m in HIST if m["id"] > since][-60:]}
    d.update(sys_stats())
    return d


def remote_action(a):
    events.put(("log", f"[phone] {a.get('type', '?')}"))
    J.run_action(a, APP["st"])


# ---------- sound effects (generated, no files needed) ----------
class SFX:
    def __init__(self):
        self.snd, self.on = {}, os.getenv("JARVIS_SFX", "1") != "0"
        if not self.on:
            return
        try:
            pg = J.voice.pygame
            if not pg:
                raise RuntimeError("pygame missing")
            freq, size, ch = pg.mixer.get_init()
            if size != -16:
                raise RuntimeError("unsupported audio format")
            self.pg, self.freq, self.ch = pg, freq, ch
            self.snd = {
                "boot": self.make([(140, 600, .55, .22), (600, 1200, .25, .18), (1200, 1200, .45, .10)]),
                "on": self.make([(620, 930, .07, .25), (930, 1400, .11, .25)]),
                "off": self.make([(1100, 700, .09, .22), (700, 380, .14, .22)]),
                "phone": self.make([(1400, 1400, .05, .16), (0, 0, .04, 0), (1800, 1800, .07, .16)]),
                "error": self.make([(190, 150, .3, .28)]),
                "send": self.make([(1600, 2200, .05, .12)]),
            }
        except Exception as e:
            print(f"[sfx] sound effects off ({e})")
            self.snd = {}

    def make(self, segs):
        import array
        out, ph, sr = array.array("h"), 0.0, self.freq
        for f0, f1, dur, vol in segs:
            n = int(sr * dur)
            for i in range(n):
                f = f0 + (f1 - f0) * i / max(n, 1)
                ph += 2 * math.pi * f / sr
                env = min(1.0, i / (0.004 * sr)) * min(1.0, (n - i) / (0.03 * sr))
                v = int(32767 * vol * env * (0.75 * math.sin(ph) + 0.25 * math.sin(2 * ph)))
                out.extend([v] * self.ch)
        return self.pg.mixer.Sound(buffer=out.tobytes())

    def play(self, name):
        s = self.snd.get(name)
        if s:
            try:
                s.play()
            except Exception:
                pass



def qr_widget(parent, url, size):
    """QR code as a Label (Pillow) or, without Pillow, drawn square-by-square on a Canvas."""
    try:
        from PIL import ImageTk
        img = ImageTk.PhotoImage(R.qr_image(url, size))
        lbl = tk.Label(parent, image=img, bg=PANEL)
        lbl.image = img
        return lbl
    except ImportError:
        pass
    m = R.qr_matrix(url)                      # raises if 'qrcode' is missing too
    n = len(m)
    cell = max(2, size // n)
    cv = tk.Canvas(parent, width=cell * n, height=cell * n, bg="#c9f7ff", highlightthickness=0)
    for y, row in enumerate(m):
        for x, on in enumerate(row):
            if on:
                cv.create_rectangle(x * cell, y * cell, (x + 1) * cell, (y + 1) * cell, fill="#03070c", outline="")
    x0, y0, x1, y1 = R.badge_box(cell * n)
    cv.create_rectangle(x0, y0, x1, y1, fill="#03070c", outline=CYAN, width=2)
    fam = pick_font(parent, ["Bahnschrift", "Segoe UI", "DejaVu Sans"], 10, "bold")[0]
    cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=R.QR_LABEL, fill=CYAN,
                   font=(fam, max(7, int((y1 - y0) * 0.45)), "bold"))
    return cv

# ============================ VISUALS ============================
BG = (3, 7, 12)
STATE_COLORS = {
    "booting": (0, 120, 150), "standby": (0, 120, 160), "live": (0, 229, 255),
    "listening": (0, 255, 190), "thinking": (255, 170, 0), "speaking": (60, 210, 255),
    "error": (255, 60, 70),
}
STATE_TEXT = {
    "booting": "INITIALIZING", "standby": "STANDBY", "live": "ONLINE", "listening": "LISTENING",
    "thinking": "PROCESSING", "speaking": "SPEAKING", "error": "SYSTEM ERROR",
}
CYAN = "#00e5ff"
DIM = "#0e3a48"
PANEL = "#060d14"
TEXT = "#bfefff"
BOOT_LINES = ["[core] Powering arc reactor ............ OK", "[core] Neural core online ............... OK",
              "[core] Voice matrix (neural) ............ OK", "[core] Language pack: EN / NE ........... OK",
              "[core] Phone uplink ..................... READY", "[core] Welcome back."]


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def hexc(c):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in c)


def pick_font(root, names, size, weight="normal"):
    fams = set(tkfont.families(root))
    for n in names:
        if n in fams:
            return (n, size, weight)
    return ("Helvetica", size, weight)


class Bar(tk.Canvas):
    def __init__(self, master, w=230):
        super().__init__(master, width=w, height=8, bg=PANEL, highlightthickness=0)
        self.w = w

    def set(self, pct, color=CYAN):
        self.delete("all")
        self.create_rectangle(0, 2, self.w, 7, fill="#0b1c26", outline="")
        self.create_rectangle(0, 2, self.w * max(0, min(pct, 100)) / 100, 7, fill=color, outline="")
        for i in range(1, 20):
            x = self.w * i / 20
            self.create_line(x, 2, x, 7, fill=PANEL)


class JarvisUI:
    def __init__(self, root, sfx):
        self.root, self.sfx = root, sfx
        root.title("J.A.R.V.I.S.")
        root.configure(bg=hexc(BG))
        root.geometry("1360x840")
        root.minsize(1060, 700)
        root.protocol("WM_DELETE_WINDOW", lambda: os._exit(0))
        root.bind("<F11>", lambda e: root.attributes("-fullscreen", not root.attributes("-fullscreen")))
        root.bind("<Escape>", lambda e: root.attributes("-fullscreen", False))

        self.f_title = pick_font(root, ["Orbitron", "Bahnschrift", "Segoe UI", "DejaVu Sans"], 22, "bold")
        self.f_head = pick_font(root, ["Bahnschrift", "Segoe UI", "DejaVu Sans"], 11, "bold")
        self.f_small = pick_font(root, ["Bahnschrift", "Segoe UI", "DejaVu Sans"], 10)
        self.f_mono = pick_font(root, ["Cascadia Mono", "Consolas", "DejaVu Sans Mono"], 9)
        self.f_big = pick_font(root, ["Bahnschrift", "Segoe UI Light", "DejaVu Sans"], 32)
        self.f_chat = pick_font(root, ["Nirmala UI", "Segoe UI", "Noto Sans Devanagari", "DejaVu Sans"], 11)
        self.f_core = pick_font(root, ["Bahnschrift", "Segoe UI", "DejaVu Sans"], 13, "bold")

        self.state, self.live, self.phone_was = "booting", False, False
        self.col, self.energy, self.phase = STATE_COLORS["booting"], 0.1, 0.0
        self.t0 = self.last = time.time()
        self.cx = self.cy = 300
        self.scale = 1.0
        self.w = self.h = 600
        self.particles = [(random.uniform(0, 6.28), random.choice([196, 214, 168]), random.uniform(.4, 1.1))
                          for _ in range(7)]
        self.qr_img = None

        self.build()
        self.cv.bind("<Configure>", self.on_resize)
        for i, line in enumerate(BOOT_LINES):
            root.after(300 + i * 380, lambda l=line: self.add_log(l))
        root.after(150, lambda: self.sfx.play("boot"))
        self.animate()
        self.poll()
        self.tick_stats()

    # ---------------- layout ----------------
    def panel(self, parent, title):
        f = tk.Frame(parent, bg=PANEL, highlightbackground=DIM, highlightthickness=1)
        tk.Label(f, text="▍" + title, bg=PANEL, fg=CYAN, font=self.f_head, anchor="w").pack(fill="x", padx=10, pady=(8, 4))
        return f

    def button(self, parent, text, cmd):
        b = tk.Label(parent, text=text, bg="#071a24", fg=CYAN, font=self.f_head, padx=16, pady=7,
                     cursor="hand2", highlightbackground="#0f5466", highlightthickness=1)
        b.bind("<Button-1>", lambda e: (self.sfx.play("send"), cmd()))
        b.bind("<Enter>", lambda e: b.config(bg="#0c2c3b"))
        b.bind("<Leave>", lambda e: b.config(bg="#071a24"))
        return b

    def build(self):
        r = self.root
        top = tk.Frame(r, bg=hexc(BG))
        top.pack(fill="x", padx=18, pady=(12, 0))
        tk.Label(top, text="J.A.R.V.I.S.", bg=hexc(BG), fg=CYAN, font=self.f_title).pack(side="left")
        tk.Label(top, text="   JUST A RATHER VERY INTELLIGENT SYSTEM", bg=hexc(BG), fg="#3f8fa3",
                 font=self.f_small).pack(side="left", pady=(8, 0))
        self.status_lbl = tk.Label(top, text="● INITIALIZING", bg=hexc(BG), fg="#00b8d4", font=self.f_head)
        self.status_lbl.pack(side="right")
        self.phone_lbl = tk.Label(top, text="PHONE: WAITING   ", bg=hexc(BG), fg="#2c6a7a", font=self.f_head)
        self.phone_lbl.pack(side="right")
        tk.Frame(r, bg=DIM, height=1).pack(fill="x", padx=18, pady=(8, 10))

        body = tk.Frame(r, bg=hexc(BG))
        body.pack(fill="both", expand=True, padx=18)

        # ---- left: system panel
        left = self.panel(body, "SYSTEM STATUS")
        left.pack(side="left", fill="y")
        self.clock = tk.Label(left, text="--:--", bg=PANEL, fg="#e8fbff", font=self.f_big)
        self.clock.pack(anchor="w", padx=12)
        self.date = tk.Label(left, text="", bg=PANEL, fg="#5fb4c8", font=self.f_small)
        self.date.pack(anchor="w", padx=12, pady=(0, 8))
        self.bars = {}
        for name in ("CPU", "MEMORY", "BATTERY"):
            row = tk.Frame(left, bg=PANEL)
            row.pack(fill="x", padx=12, pady=(4, 0))
            tk.Label(row, text=name, bg=PANEL, fg="#5fb4c8", font=self.f_small).pack(side="left")
            val = tk.Label(row, text="--", bg=PANEL, fg=TEXT, font=self.f_small)
            val.pack(side="right")
            bar = Bar(left)
            bar.pack(padx=12, pady=(2, 2), anchor="w")
            self.bars[name] = (val, bar)
        tk.Frame(left, bg=DIM, height=1).pack(fill="x", padx=12, pady=8)
        self.info = {}
        for k in ("AI CORE", "MODEL", "VOICE", "LANGUAGE", "MICROPHONE", "HOTKEY"):
            row = tk.Frame(left, bg=PANEL)
            row.pack(fill="x", padx=12, pady=2)
            tk.Label(row, text=k, bg=PANEL, fg="#5fb4c8", font=self.f_small).pack(side="left")
            v = tk.Label(row, text="--", bg=PANEL, fg=TEXT, font=self.f_small)
            v.pack(side="right")
            self.info[k] = v
        tk.Frame(left, bg=DIM, height=1).pack(fill="x", padx=12, pady=8)
        tk.Label(left, text="▍PHONE LINK", bg=PANEL, fg=CYAN, font=self.f_head, anchor="w").pack(fill="x", padx=10)
        self.qr_lbl = tk.Label(left, text="starting...", bg=PANEL, fg="#5fb4c8", font=self.f_small)
        self.qr_lbl.pack(pady=(6, 2))
        self.url_lbl = tk.Label(left, text="", bg=PANEL, fg="#2c6a7a", font=self.f_mono, wraplength=240)
        self.url_lbl.pack(padx=10)
        tk.Label(left, text="Scan with phone camera (same Wi-Fi)", bg=PANEL, fg="#5fb4c8",
                 font=self.f_mono).pack(pady=(2, 4))
        tk.Label(left, text="", bg=PANEL).pack(expand=True, fill="both")
        tk.Label(left, text=CREDIT, bg=PANEL, fg=CYAN, font=self.f_head).pack(pady=(0, 8))

        # ---- right: conversation + log
        right = tk.Frame(body, bg=hexc(BG), width=410)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)
        conv = self.panel(right, "CONVERSATION")
        conv.pack(fill="both", expand=True)
        self.chat = tk.Text(conv, bg=PANEL, fg=TEXT, font=self.f_chat, wrap="word", bd=0,
                            highlightthickness=0, padx=10, pady=6, state="disabled", cursor="arrow")
        self.chat.pack(fill="both", expand=True, padx=2, pady=(0, 6))
        self.chat.tag_config("you_h", foreground="#7d8c96", font=self.f_mono)
        self.chat.tag_config("you", foreground="#e6edf2", spacing3=8)
        self.chat.tag_config("jar_h", foreground=CYAN, font=self.f_mono)
        self.chat.tag_config("jar", foreground="#9ff3ff", spacing3=8)
        self.chat.tag_config("err", foreground="#ff6b6b", spacing3=8)
        logp = self.panel(right, "SYSTEM LOG")
        logp.pack(fill="x", pady=(10, 0))
        self.log = tk.Text(logp, height=8, bg=PANEL, fg="#4f9fb2", font=self.f_mono, wrap="word", bd=0,
                           highlightthickness=0, padx=10, state="disabled", cursor="arrow")
        self.log.pack(fill="x", padx=2, pady=(0, 6))

        # ---- center: reactor
        self.cv = tk.Canvas(body, bg=hexc(BG), highlightthickness=0)
        self.cv.pack(side="left", fill="both", expand=True, padx=14)

        # ---- bottom: controls
        bottom = tk.Frame(r, bg=hexc(BG))
        bottom.pack(fill="x", padx=18, pady=12)
        self.act_btn = self.button(bottom, "⏻  ACTIVATE", lambda: J.wake_event.set())
        self.act_btn.pack(side="left")
        self.mic_btn = self.button(bottom, "●  MIC ON", self.toggle_mic)
        self.mic_btn.pack(side="left", padx=8)
        self.lang_btn = self.button(bottom, "LANG: AUTO", self.cycle_lang)
        self.lang_btn.pack(side="left")
        self.button(bottom, "▣  PHONE QR", self.show_qr).pack(side="left", padx=(8, 0))
        box = tk.Frame(bottom, bg="#071a24", highlightbackground="#0f5466", highlightthickness=1)
        box.pack(side="left", fill="x", expand=True, padx=(14, 8))
        tk.Label(box, text=" ›", bg="#071a24", fg=CYAN, font=self.f_head).pack(side="left")
        self.entry = tk.Entry(box, bg="#071a24", fg="#e8fbff", insertbackground=CYAN, bd=0,
                              font=self.f_chat, highlightthickness=0)
        self.entry.pack(side="left", fill="x", expand=True, ipady=7, padx=6)
        self.entry.bind("<Return>", lambda e: (self.sfx.play("send"), self.send()))
        self.button(bottom, "SEND  ➤", self.send).pack(side="left")

    def show_qr(self):
        """Big QR code in its own window."""
        url = getattr(self, "link_url", None)
        win = tk.Toplevel(self.root)
        win.title("Jarvis - Phone Link")
        win.configure(bg=PANEL, padx=24, pady=20)
        win.resizable(False, False)
        win.attributes("-topmost", True)
        tk.Label(win, text="▍SCAN WITH YOUR PHONE", bg=PANEL, fg=CYAN, font=self.f_head).pack(anchor="w")
        if not url:
            tk.Label(win, text="Phone link is not running.\nCheck the SYSTEM LOG for the reason.",
                     bg=PANEL, fg="#ff6b6b", font=self.f_small, justify="left").pack(pady=16)
            return
        try:
            qr_widget(win, url, 300).pack(pady=14)
        except Exception as e:
            tk.Label(win, text=f"QR picture unavailable ({e}).\nRun: python -m pip install qrcode pillow, or type this link\ninto your phone's browser:",
                     bg=PANEL, fg="#ff9f1a", font=self.f_small, justify="left").pack(pady=10)
        e = tk.Entry(win, width=46, bg="#071a24", fg="#e8fbff", bd=0, font=self.f_mono,
                     readonlybackground="#071a24", justify="center")
        e.insert(0, url)
        e.config(state="readonly")
        e.pack(ipady=6, pady=(0, 10))
        tk.Label(win, text="1. Phone on the SAME Wi-Fi as this laptop\n2. Open the camera and point it at the code\n"
                           "3. Tap the link that appears\n4. If Windows Firewall asked, you must click ALLOW",
                 bg=PANEL, fg="#7fb8c8", font=self.f_small, justify="left").pack(anchor="w")
        tk.Label(win, text=CREDIT, bg=PANEL, fg=CYAN, font=self.f_head).pack(pady=(12, 0))

    def set_link(self, url):
        self.link_url = url
        self.url_lbl.config(text=url.split("?")[0])
        try:
            w = qr_widget(self.qr_lbl.master, url, 150)
            w.pack(before=self.qr_lbl, pady=(6, 2))
            self.qr_lbl.pack_forget()
        except Exception as e:
            self.qr_lbl.config(text="QR needs 'qrcode' + 'pillow'.\nRun install_jarvis.bat again,\nor open this link on your phone:")
            self.url_lbl.config(text=url, fg=TEXT)
            self.add_log(f"[remote] QR unavailable ({e})")
        self.add_log("[remote] Phone link ready. Click PHONE QR to scan.")
        self.root.after(3200, self.show_qr)      # pop it up once at start

    # ---------------- controls ----------------
    def send(self):
        text = self.entry.get().strip()
        if text:
            self.entry.delete(0, "end")
            submit_text(text)

    def toggle_mic(self):
        APP["muted"] = not APP["muted"]
        self.mic_btn.config(text="○  MIC OFF" if APP["muted"] else "●  MIC ON",
                            fg="#ff6b6b" if APP["muted"] else CYAN)

    def cycle_lang(self):
        order = ["auto", "en", "ne"]
        J.LANG_MODE = order[(order.index(J.LANG_MODE) + 1) % 3] if J.LANG_MODE in order else "auto"
        self.lang_btn.config(text={"auto": "LANG: AUTO", "en": "LANG: ENGLISH", "ne": "LANG: नेपाली"}[J.LANG_MODE])

    # ---------------- text panels ----------------
    def add_chat(self, text, tag):
        self.chat.config(state="normal")
        stamp = datetime.datetime.now().strftime("%H:%M")
        head = {"you": ("you_h", f"YOU · {stamp}\n"), "jar": ("jar_h", f"JARVIS · {stamp}\n"),
                "err": ("jar_h", f"SYSTEM · {stamp}\n")}[tag]
        self.chat.insert("end", head[1], head[0])
        self.chat.insert("end", text + "\n", tag)
        self.chat.config(state="disabled")
        self.chat.see("end")

    def add_log(self, line):
        self.log.config(state="normal")
        self.log.insert("end", line + "\n")
        if int(self.log.index("end-1c").split(".")[0]) > 200:
            self.log.delete("1.0", "50.0")
        self.log.config(state="disabled")
        self.log.see("end")

    def poll(self):
        try:
            while True:
                kind, val = events.get_nowait()
                if kind == "state":
                    self.state = val
                    self.status_lbl.config(text="● " + STATE_TEXT.get(val, val.upper()),
                                           fg=hexc(STATE_COLORS.get(val, (0, 229, 255))))
                elif kind == "live":
                    if val != self.live:
                        self.sfx.play("on" if val else "off")
                    self.live = val
                    self.act_btn.config(text="◼  STANDBY" if val else "⏻  ACTIVATE")
                elif kind == "you":
                    self.add_chat(val, "you")
                elif kind == "jarvis":
                    self.add_chat(val, "jar")
                elif kind == "log":
                    if not val.startswith(("JARVIS:", "YOU:")):
                        self.add_log(val)
                elif kind == "error":
                    self.state = "error"
                    self.sfx.play("error")
                    self.status_lbl.config(text="● SYSTEM ERROR", fg="#ff4646")
                    self.add_chat(val, "err")
                    self.add_log("[error] " + val)
                elif kind == "ready":
                    self.add_log("[core] All systems online.")
        except queue.Empty:
            pass
        self.root.after(40, self.poll)

    def tick_stats(self):
        now = datetime.datetime.now()
        self.clock.config(text=now.strftime("%H:%M:%S"))
        self.date.config(text=now.strftime("%A, %d %B %Y").upper())
        s = sys_stats()
        if s["cpu"] is not None:
            self.bars["CPU"][0].config(text=f"{s['cpu']}%")
            self.bars["CPU"][1].set(s["cpu"], "#ff9f1a" if s["cpu"] > 80 else CYAN)
            self.bars["MEMORY"][0].config(text=f"{s['mem']}%")
            self.bars["MEMORY"][1].set(s["mem"], "#ff9f1a" if s["mem"] > 85 else CYAN)
        if s["bat"] is not None:
            self.bars["BATTERY"][0].config(text=f"{s['bat']}%{' ⚡' if s['plugged'] else ''}")
            self.bars["BATTERY"][1].set(s["bat"], "#ff4646" if s["bat"] < 20 else "#2bff9a")
        else:
            self.bars["BATTERY"][0].config(text="AC POWER")
            self.bars["BATTERY"][1].set(100, "#1f7a8c")
        self.info["AI CORE"].config(text=J.PROVIDER.upper())
        self.info["MODEL"].config(text=current_model()[:24])
        self.info["VOICE"].config(text="NEURAL" if getattr(J.voice, "edge", None) else "STANDARD")
        self.info["LANGUAGE"].config(text={"auto": "NEPALI + ENGLISH", "en": "ENGLISH", "ne": "NEPALI"}.get(J.LANG_MODE, J.LANG_MODE))
        mic = "OFF" if APP["muted"] else ("ON" if APP["st"].get("ears") else "TEXT ONLY")
        self.info["MICROPHONE"].config(text=mic, fg="#ff6b6b" if mic != "ON" else TEXT)
        self.info["HOTKEY"].config(text=J.HOTKEY.upper())
        phone = bool(R and R.phone_connected())
        if phone and not self.phone_was:
            self.sfx.play("phone")
            self.add_log("[remote] Phone connected.")
        self.phone_was = phone
        self.phone_lbl.config(text="PHONE: LINKED   " if phone else "PHONE: WAITING   ",
                              fg="#2bff9a" if phone else "#2c6a7a")
        self.root.after(1000, self.tick_stats)

    # ---------------- reactor animation ----------------
    def on_resize(self, e):
        self.w, self.h = e.width, e.height
        self.cx, self.cy = e.width / 2, e.height / 2 - 8
        self.scale = min(e.width, e.height) / 620
        c = self.cv
        c.delete("static")
        dot = hexc(mix(BG, (0, 229, 255), 0.10))
        for x in range(0, e.width, 26):
            for y in range(0, e.height, 26):
                c.create_rectangle(x, y, x + 1, y + 1, fill=dot, outline="", tags="static")
        L, col = 30, hexc(mix(BG, (0, 229, 255), 0.5))
        for (x, y, dx, dy) in [(4, 4, 1, 1), (e.width - 5, 4, -1, 1), (4, e.height - 5, 1, -1),
                               (e.width - 5, e.height - 5, -1, -1)]:
            c.create_line(x, y, x + L * dx, y, fill=col, width=2, tags="static")
            c.create_line(x, y, x, y + L * dy, fill=col, width=2, tags="static")
        c.tag_lower("static")

    def target_energy(self, t):
        s = self.state
        if s == "speaking":
            return random.uniform(0.45, 1.0)
        return {
            "booting": 0.1 + 0.05 * math.sin(t * 3),
            "standby": 0.12 + 0.04 * math.sin(t * 1.2),
            "live": 0.32 + 0.05 * math.sin(t * 2),
            "listening": 0.45 + 0.12 * abs(math.sin(t * 3)),
            "thinking": 0.6 + 0.1 * math.sin(t * 9),
            "error": 0.3 + 0.2 * abs(math.sin(t * 4)),
        }.get(s, 0.3)

    def animate(self):
        c = self.cv
        c.delete("anim")
        now = time.time()
        t, dt = now - self.t0, now - self.last
        self.last = now
        boot = min(1.0, t / 2.4)                     # rings appear one by one at start
        self.col = mix(self.col, STATE_COLORS.get(self.state, (0, 229, 255)), 0.1)
        self.energy += (self.target_energy(t) - self.energy) * (0.35 if self.state == "speaking" else 0.12)
        self.phase += dt * (0.35 + 1.8 * self.energy) * (0.3 + 0.7 * boot)
        e, s, cx, cy, ph = self.energy, self.scale, self.cx, self.cy, self.phase

        def C(k):
            return hexc(mix(BG, self.col, max(0.0, min(k, 1.0))))

        def ov(r, **kw):
            c.create_oval(cx - r, cy - r, cx + r, cy + r, tags="anim", **kw)

        def arc(r, start, ext, k, w):
            c.create_arc(cx - r, cy - r, cx + r, cy + r, start=start, extent=ext, style="arc",
                         outline=C(k), width=max(1, int(w * s)), tags="anim")

        # scan line
        sy = (t * 90) % max(self.h, 1)
        c.create_line(0, sy, self.w, sy, fill=C(0.12), tags="anim")

        # soft halo
        for i in range(12):
            r = (62 + i * 10) * s * (1 + e * 0.1)
            ov(r, outline=C(0.28 * (1 - i / 12) ** 2 * (0.5 + e) * boot), width=max(1, int(7 * s)))

        if self.state == "listening":
            for k in range(3):
                p = (t * 0.7 + k / 3) % 1
                ov((105 + p * 150) * s, outline=C(0.6 * (1 - p)), width=max(1, int(2 * s)))

        # outer tick ring (draws in during boot)
        R_ = 255 * s
        rot = math.radians(ph * 8)
        for i in range(int(120 * boot)):
            a = rot + i * math.pi / 60
            major = i % 10 == 0
            Lk = (16 if major else 6) * s
            ca, sa = math.cos(a), math.sin(a)
            c.create_line(cx + ca * R_, cy + sa * R_, cx + ca * (R_ - Lk), cy + sa * (R_ - Lk),
                          fill=C(0.95 if major else 0.32), width=2 if major else 1, tags="anim")

        rings = [(228, 1, 1, 0, 0, 0.25), (214, 6, 3, 38, -22, 0.85), (196, 2, 36, 4, 30, 0.45),
                 (178, 12, 8, 14, 14, 0.75), (156, 3, 2, 80, -55, 0.8), (140, 1, 1, 0, 0, 0.35),
                 (128, 5, 12, 12, 40, 0.6)]
        for idx, (rad, w, n, gap, spd, k) in enumerate(rings):
            if boot < (idx + 1) / (len(rings) + 1):
                continue
            r = rad * s
            if n == 1:
                ov(r, outline=C(k), width=max(1, int(w * s)))
                continue
            seg = 360 / n
            for j in range(n):
                arc(r, j * seg + spd * ph, seg - gap, k * (0.7 + 0.5 * e), w)

        # orbiting particles with trails
        if boot >= 1:
            for (a0, rad, spd) in self.particles:
                for k in range(6):
                    a = a0 + ph * spd - k * 0.05
                    px, py = cx + math.cos(a) * rad * s, cy + math.sin(a) * rad * s
                    rr = (3.2 - k * 0.45) * s
                    c.create_oval(px - rr, py - rr, px + rr, py + rr, fill=C(1 - k * 0.15), outline="", tags="anim")

        if self.state == "thinking":
            for k in range(10):
                a = math.radians(t * 260 - k * 4)
                c.create_line(cx + math.cos(a) * 70 * s, cy - math.sin(a) * 70 * s,
                              cx + math.cos(a) * 230 * s, cy - math.sin(a) * 230 * s,
                              fill=C(0.9 * (1 - k / 10)), width=max(1, int(3 * s)), tags="anim")

        # voice waveform ring
        pts, N = [], 96
        for i in range(N + 1):
            a = 2 * math.pi * i / N
            amp = e * 16 * s * (0.55 * math.sin(a * 6 + t * 5) + 0.3 * math.sin(a * 13 - t * 8)
                                + 0.15 * math.sin(a * 3 + t * 2))
            if self.state == "speaking":
                amp *= 1.6
            r = 104 * s * boot + amp
            pts += [cx + math.cos(a) * r, cy + math.sin(a) * r]
        c.create_line(*pts, fill=C(0.95), width=max(1, int(2 * s)), smooth=True, tags="anim")

        # glowing core
        rc = (46 + e * 16) * s * (0.3 + 0.7 * boot)
        for i in range(14, 0, -1):
            f = i / 14
            colr = mix(mix(BG, self.col, 0.2 + 0.8 * (1 - f) ** 0.7), (255, 255, 255), max(0.0, 0.55 - f) * (0.6 + e))
            ov(rc * f, fill=hexc(colr), outline="")
        for j in range(3):
            arc(rc * 1.25, j * 120 - ph * 70, 70, 1.0, 3)

        # labels + corner HUD readouts
        c.create_text(cx, cy + 285 * s, text=STATE_TEXT.get(self.state, ""), fill=C(1.0),
                      font=self.f_core, tags="anim")
        c.create_text(cx, cy - 285 * s, text=datetime.datetime.now().strftime("%H:%M:%S"),
                      fill=C(0.55), font=self.f_mono, tags="anim")
        hud = [(16, 18, "nw", f"CORE ENERGY  {int(e * 100):3d}%\nREACTOR      STABLE"),
               (self.w - 16, 18, "ne", f"UPLINK  {J.PROVIDER.upper()}\nVOICE   {'NEURAL' if getattr(J.voice, 'edge', None) else 'STANDARD'}"),
               (16, self.h - 18, "sw", f"PHONE   {'LINKED' if self.phone_was else 'WAITING'}\nMIC     {'MUTED' if APP['muted'] else 'ACTIVE'}"),
               (self.w - 16, self.h - 18, "se", CREDIT)]
        for x, y, anc, txt in hud:
            c.create_text(x, y, text=txt, anchor=anc, fill=C(0.6), font=self.f_mono, justify="left", tags="anim")

        self.root.after(33, self.animate)


def main():
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", root.winfo_fpixels("1i") / 72.0)
    except Exception:
        pass
    sfx = SFX()
    ui = JarvisUI(root, sfx)
    if R:
        try:
            url = R.start({"state": remote_state, "command": submit_text,
                           "toggle": lambda: J.wake_event.set(), "action": remote_action})
            ui.set_link(url)
        except Exception as e:
            ui.add_log(f"[remote] Phone link failed to start ({e})")
    threading.Thread(target=worker, daemon=True).start()
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        err = traceback.format_exc()
        with open(os.path.join(HERE, "jarvis_error.txt"), "w", encoding="utf-8") as f:
            f.write(err)
        try:
            from tkinter import messagebox
            messagebox.showerror("Jarvis error", err[-1500:] + "\n\nSaved to jarvis_error.txt - send it to Claude.")
        except Exception:
            pass
        raise
