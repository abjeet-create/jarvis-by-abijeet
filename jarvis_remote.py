"""
J.A.R.V.I.S. phone remote
-------------------------
Runs a small web server on the laptop. Scan the QR code shown in the Jarvis window
with any phone (iPhone or Android) on the SAME Wi-Fi to control the laptop:
commands, touchpad, keyboard, live screen, media, volume, lock and power.

Security: every request must carry a secret token (inside the QR link).
Delete remote_token.txt to make a new link and lock out old phones.
Made by abjet._.
"""

import os, io, json, socket, secrets, threading, time, platform, subprocess, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

PORT = int(os.getenv("JARVIS_PORT", "8765"))
TOKEN_FILE = "remote_token.txt"
OS = platform.system()
CTX = {}
TOKEN = ""
LAST_SEEN = {"t": 0.0}


def load_token():
    try:
        t = open(TOKEN_FILE, encoding="utf-8").read().strip()
        if len(t) >= 16:
            return t
    except Exception:
        pass
    t = secrets.token_urlsafe(18)
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(t)
    return t


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def phone_connected():
    return time.time() - LAST_SEEN["t"] < 5


# ---------------- laptop control ----------------
def _pg():
    import pyautogui
    pyautogui.FAILSAFE = False
    pyautogui.PAUSE = 0
    return pyautogui


def mouse(d):
    pg = _pg()
    k = d.get("k")
    if k == "move":
        pg.moveRel(int(d.get("dx", 0)), int(d.get("dy", 0)))
    elif k == "click":
        pg.click(button=d.get("button", "left"))
    elif k == "double":
        pg.doubleClick()
    elif k == "scroll":
        pg.scroll(int(d.get("dy", 0)) * (120 if OS == "Windows" else 1))
    elif k == "tap":
        w, h = pg.size()
        x = min(max(float(d.get("x", 0)), 0), 1)
        y = min(max(float(d.get("y", 0)), 0), 1)
        pg.click(int(x * (w - 1)), int(y * (h - 1)), button=d.get("button", "left"))
    elif k == "down":
        pg.mouseDown()
    elif k == "up":
        pg.mouseUp()


def screen_jpeg(width=960, quality=55):
    pg = _pg()
    img = pg.screenshot().convert("RGB")
    mx, my = pg.position()
    sw, sh = pg.size()
    if img.width > width:
        ratio = width / img.width
        img = img.resize((width, int(img.height * ratio)))
    try:   # draw the mouse pointer so you can see it on the phone
        from PIL import ImageDraw
        dr = ImageDraw.Draw(img)
        x, y = mx * img.width / sw, my * img.height / sh
        dr.ellipse((x - 9, y - 9, x + 9, y + 9), outline=(0, 229, 255), width=3)
        dr.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(255, 255, 255))
    except Exception:
        pass
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def power(cmd):
    cmds = {
        "Windows": {"shutdown": "shutdown /s /t 5", "restart": "shutdown /r /t 5",
                    "sleep": "rundll32.exe powrprof.dll,SetSuspendState 0,1,0"},
        "Darwin": {"shutdown": "osascript -e 'tell app \"System Events\" to shut down'",
                   "restart": "osascript -e 'tell app \"System Events\" to restart'",
                   "sleep": "pmset sleepnow"},
        "Linux": {"shutdown": "systemctl poweroff", "restart": "systemctl reboot", "sleep": "systemctl suspend"},
    }.get(OS, {})
    if cmd in cmds:
        subprocess.Popen(cmds[cmd], shell=True)


QR_LABEL = "abjet._."


def qr_matrix(url):
    """QR as a grid of True/False (needs only the 'qrcode' package). High error correction
    so the abjet._. badge in the middle doesn't stop phones from reading it."""
    import qrcode
    qr = qrcode.QRCode(border=2, error_correction=qrcode.constants.ERROR_CORRECT_H)
    qr.add_data(url)
    qr.make(fit=True)
    return qr.get_matrix()


def badge_box(size):
    """Centre badge rectangle (x0, y0, x1, y1) - small enough to keep the QR readable."""
    bw, bh = size * 0.36, size * 0.13
    return (size - bw) / 2, (size - bh) / 2, (size + bw) / 2, (size + bh) / 2


def qr_image(url, size=150):
    """PIL image of the QR (dark on light so every phone camera reads it) with abjet._. in the centre."""
    return qr_image_from_matrix(qr_matrix(url), size)


def qr_image_from_matrix(m, size):
    from PIL import Image, ImageDraw, ImageFont
    n = len(m)
    img = Image.new("RGB", (n, n), (201, 247, 255))
    px = img.load()
    for y, row in enumerate(m):
        for x, on in enumerate(row):
            if on:
                px[x, y] = (3, 7, 12)
    img = img.resize((size, size), Image.NEAREST)
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = badge_box(size)
    d.rounded_rectangle((x0, y0, x1, y1), radius=size * 0.025, fill=(3, 7, 12), outline=(0, 229, 255), width=max(1, size // 120))
    fsize = max(8, int((y1 - y0) * 0.62))
    font = None
    for name in ("bahnschrift.ttf", "arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(name, fsize)
            break
        except Exception:
            continue
    if font is None:
        try:
            font = ImageFont.load_default(size=fsize)
        except Exception:
            font = ImageFont.load_default()
    # shrink text until it fits inside the badge
    while True:
        l, t, r, b = d.textbbox((0, 0), QR_LABEL, font=font)
        if r - l <= (x1 - x0) * 0.86 or fsize <= 8:
            break
        fsize -= 1
        try:
            font = font.font_variant(size=fsize)
        except Exception:
            break
    l, t, r, b = d.textbbox((0, 0), QR_LABEL, font=font)
    d.text(((x0 + x1) / 2 - (r - l) / 2 - l, (y0 + y1) / 2 - (b - t) / 2 - t), QR_LABEL, font=font, fill=(0, 229, 255))
    return img


# ---------------- web server ----------------
class Handler(BaseHTTPRequestHandler):
    server_version = "Jarvis"

    def log_message(self, *a):
        pass

    def _parts(self):
        u = urllib.parse.urlparse(self.path)
        return u.path, urllib.parse.parse_qs(u.query)

    def _auth(self, q):
        t = self.headers.get("X-Token") or (q.get("t") or [""])[0]
        return bool(TOKEN) and secrets.compare_digest(t.encode(), TOKEN.encode())

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def do_GET(self):
        path, q = self._parts()
        if not self._auth(q):
            return self._send(403, DENIED_HTML, "text/html; charset=utf-8")
        LAST_SEEN["t"] = time.time()
        try:
            if path in ("/", "/index.html"):
                return self._send(200, PAGE, "text/html; charset=utf-8")
            if path == "/api/state":
                since = int((q.get("since") or ["0"])[0] or 0)
                return self._send(200, CTX["state"](since))
            if path == "/api/screen.jpg":
                w = min(max(int((q.get("w") or ["960"])[0]), 320), 1920)
                return self._send(200, screen_jpeg(w, 70 if w > 1200 else 55), "image/jpeg")
        except Exception as e:
            return self._send(500, {"error": str(e)})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        path, q = self._parts()
        if not self._auth(q):
            return self._send(403, {"error": "denied"})
        LAST_SEEN["t"] = time.time()
        try:
            n = min(int(self.headers.get("Content-Length") or 0), 20000)
            data = json.loads(self.rfile.read(n) or b"{}")
            if path == "/api/cmd":
                text = str(data.get("text", "")).strip()[:500]
                if text:
                    CTX["command"](text)
            elif path == "/api/toggle":
                CTX["toggle"]()
            elif path == "/api/mouse":
                mouse(data)
            elif path == "/api/action":
                if data.get("type") == "power":
                    power(data.get("command", ""))
                else:
                    CTX["action"](data)
            else:
                return self._send(404, {"error": "not found"})
        except Exception as e:
            return self._send(500, {"error": str(e)})
        self._send(200, {"ok": True})


def start(ctx):
    """ctx needs: state(since)->dict, command(text), toggle(), action(dict). Returns the phone URL."""
    global TOKEN
    CTX.update(ctx)
    TOKEN = load_token()
    srv = None
    for port in (PORT, PORT + 1, PORT + 2, 0):
        try:
            srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
            break
        except OSError:
            continue
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://{lan_ip()}:{srv.server_address[1]}/?t={TOKEN}"


DENIED_HTML = """<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<body style="background:#03070c;color:#00e5ff;font-family:sans-serif;display:flex;align-items:center;
justify-content:center;height:100vh;margin:0;text-align:center;padding:20px">
<div><h2 style="letter-spacing:.3em">ACCESS DENIED</h2><p style="color:#7fb8c8">Scan the QR code on your laptop's
Jarvis window again.</p></div></body>"""


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent"><meta name="theme-color" content="#03070c">
<meta name="apple-mobile-web-app-title" content="JARVIS">
<title>JARVIS Remote</title>
<style>
:root{--bg:#03070c;--line:#0f3a48;--c:#00e5ff;--c2:#8ff6ff;--txt:#cfefff;--dim:#5f9fb0}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent;-webkit-user-select:none;user-select:none}
html,body{margin:0;height:100%;background:var(--bg);color:var(--txt);font-family:-apple-system,"Segoe UI",Roboto,"Noto Sans Devanagari",sans-serif;overflow:hidden;overscroll-behavior:none}
body{background-image:radial-gradient(rgba(0,229,255,.07) 1px,transparent 1px);background-size:22px 22px}
header{position:fixed;top:0;left:0;right:0;padding:calc(env(safe-area-inset-top) + 12px) 16px 10px;display:flex;align-items:center;justify-content:space-between;background:linear-gradient(var(--bg) 75%,transparent);z-index:5}
.brand{font-weight:800;letter-spacing:.32em;color:var(--c);font-size:17px;text-shadow:0 0 14px rgba(0,229,255,.7)}
.brand small{display:block;font-size:8px;letter-spacing:.3em;color:var(--dim);font-weight:600;margin-top:2px;text-shadow:none}
.pill{font-size:11px;letter-spacing:.15em;padding:6px 11px;border:1px solid var(--line);border-radius:20px;color:var(--c);font-weight:700}
.pill i{display:inline-block;width:7px;height:7px;border-radius:50%;background:currentColor;margin-right:6px;box-shadow:0 0 8px currentColor;vertical-align:1px}
main{position:absolute;top:calc(env(safe-area-inset-top) + 60px);bottom:calc(env(safe-area-inset-bottom) + 64px);left:0;right:0;overflow-y:auto;padding:2px 14px 18px;-webkit-overflow-scrolling:touch}
section{display:none}section.on{display:block;animation:fade .25s ease}
@keyframes fade{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
nav{position:fixed;bottom:0;left:0;right:0;display:flex;background:rgba(4,11,17,.97);border-top:1px solid var(--line);padding-bottom:env(safe-area-inset-bottom);z-index:5}
nav button{flex:1;background:none;border:0;color:var(--dim);padding:9px 0 8px;font-size:10px;letter-spacing:.18em;font-weight:700;font-family:inherit}
nav button b{display:block;font-size:19px;margin-bottom:2px;font-weight:400}
nav button.on{color:var(--c);text-shadow:0 0 10px rgba(0,229,255,.8)}
.card{background:linear-gradient(180deg,rgba(10,30,42,.78),rgba(5,14,20,.88));border:1px solid var(--line);border-radius:14px;padding:12px;margin-top:12px;position:relative}
.card h3{margin:0 0 10px;font-size:11px;letter-spacing:.25em;color:var(--c);font-weight:700}
.card::before{content:"";position:absolute;top:-1px;left:14px;width:42px;height:2px;background:var(--c);box-shadow:0 0 8px var(--c)}
.grid{display:grid;gap:8px}.g3{grid-template-columns:repeat(3,1fr)}.g4{grid-template-columns:repeat(4,1fr)}
.btn{background:rgba(0,229,255,.06);border:1px solid #124a5a;color:var(--c2);border-radius:11px;padding:12px 4px;font-size:11px;font-weight:700;letter-spacing:.06em;text-align:center}
.btn b{display:block;font-size:20px;font-weight:400;margin-bottom:3px}
.btn:active,.chip:active{background:rgba(0,229,255,.25);transform:scale(.95)}
.btn.red{color:#ff8a95;border-color:#5a1f28;background:rgba(255,77,94,.06)}
.btn.on{background:var(--c);color:var(--bg)}
#reactorWrap{display:flex;flex-direction:column;align-items:center}
#reactor{width:min(70vw,280px);height:min(70vw,280px)}
#stateTxt{margin-top:-2px;font-size:12px;letter-spacing:.4em;color:var(--c);font-weight:800}
.big{width:100%;margin-top:12px;padding:16px;font-size:15px;letter-spacing:.3em;font-weight:800;border-radius:14px;border:1px solid var(--c);color:var(--bg);background:linear-gradient(90deg,#00b8d4,#00e5ff);box-shadow:0 0 24px rgba(0,229,255,.35);font-family:inherit}
.big.off{background:rgba(0,229,255,.06);color:var(--c)}
.big:active{transform:scale(.98)}
.inrow{display:flex;gap:8px}
input.t{flex:1;min-width:0;background:#04101a;border:1px solid #124a5a;color:#e8fbff;border-radius:11px;padding:13px 12px;font-size:16px;outline:none;-webkit-user-select:text;user-select:text;font-family:inherit}
input.t:focus{border-color:var(--c);box-shadow:0 0 0 2px rgba(0,229,255,.15)}
.send{background:var(--c);color:var(--bg);border:0;border-radius:11px;padding:0 16px;font-weight:800;font-size:16px;font-family:inherit}
.send.ghost{background:#0d2633;color:var(--c);border:1px solid #1b4b5e}
.stat{display:flex;justify-content:space-between;font-size:11px;letter-spacing:.12em;color:var(--dim);margin-top:8px}
.stat span:last-child{color:var(--txt)}
.bar{height:5px;background:#0b1c26;border-radius:3px;overflow:hidden;margin-top:4px}.bar i{display:block;height:100%;width:0;background:var(--c);box-shadow:0 0 8px var(--c);transition:width .6s}
#touch{height:44vh;border:1px solid #155a6c;border-radius:16px;position:relative;touch-action:none;display:flex;align-items:center;justify-content:center;color:#2f7f92;font-size:11px;letter-spacing:.2em;text-align:center;line-height:2;background:radial-gradient(circle at 50% 50%,rgba(0,229,255,.09),transparent 70%),repeating-linear-gradient(0deg,transparent 0 23px,rgba(0,229,255,.06) 23px 24px),repeating-linear-gradient(90deg,transparent 0 23px,rgba(0,229,255,.06) 23px 24px)}
#dot{position:absolute;width:46px;height:46px;border-radius:50%;border:2px solid var(--c);box-shadow:0 0 20px var(--c),inset 0 0 12px rgba(0,229,255,.5);pointer-events:none;opacity:0;transform:translate(-50%,-50%);transition:opacity .15s}
input[type=range]{width:100%;accent-color:#00e5ff}
#screenImg{width:100%;border-radius:10px;border:1px solid #155a6c;display:block;background:#000;min-height:180px}
.chips{display:flex;gap:6px;flex-wrap:wrap}
.chip{border:1px solid #124a5a;border-radius:20px;padding:8px 12px;font-size:11px;font-weight:700;letter-spacing:.08em;color:var(--c2);background:rgba(0,229,255,.05)}
.chip.on{background:var(--c);color:var(--bg);border-color:var(--c)}
#chat{display:flex;flex-direction:column;gap:10px;min-height:46vh;padding-top:4px}
.m{max-width:86%;padding:10px 12px;border-radius:14px;font-size:15px;line-height:1.45;-webkit-user-select:text;user-select:text;word-wrap:break-word}
.m small{display:block;font-size:9px;letter-spacing:.18em;opacity:.6;margin-bottom:3px;font-weight:700}
.m.you{align-self:flex-end;background:#0d2633;border:1px solid #1b4b5e}
.m.jarvis{align-self:flex-start;background:rgba(0,229,255,.08);border:1px solid #0f5466;color:#bff7ff}
.m.error{align-self:center;color:#ff8a95;border:1px solid #5a1f28}
.empty{color:var(--dim);text-align:center;margin-top:30px;font-size:13px;letter-spacing:.1em}
.hint{font-size:12px;color:var(--dim);margin-top:8px;line-height:1.5}
.credit{text-align:center;font-size:10px;letter-spacing:.3em;color:#2f7f92;margin:18px 0 4px;font-weight:700}
.credit b{color:var(--c);font-weight:800}
#toast{position:fixed;left:50%;bottom:calc(env(safe-area-inset-bottom) + 80px);transform:translateX(-50%);background:#07222e;border:1px solid var(--c);color:var(--c2);padding:9px 16px;border-radius:20px;font-size:13px;opacity:0;transition:.25s;z-index:9;pointer-events:none;white-space:nowrap}
#toast.on{opacity:1}
#offline{position:fixed;inset:0;background:rgba(3,7,12,.94);display:none;align-items:center;justify-content:center;flex-direction:column;z-index:20;text-align:center;padding:30px;color:var(--c)}
#offline p{color:var(--dim);line-height:1.6}
</style></head><body>
<header><div class="brand">J.A.R.V.I.S<small>REMOTE LINK · MADE BY ABJET._.</small></div><div class="pill" id="pill"><i></i><span id="pillTxt">LINKING</span></div></header>
<main>
<section id="s-core" class="on">
 <div id="reactorWrap"><canvas id="reactor" width="560" height="560"></canvas><div id="stateTxt">LINKING</div></div>
 <button class="big" id="actBtn" onclick="toggle()">⏻ ACTIVATE</button>
 <div class="card"><h3>COMMAND</h3><div class="inrow"><input class="t" id="cmd1" placeholder="Ask or command Jarvis…" enterkeyhint="send" autocomplete="off"><button class="send" onclick="sendCmd('cmd1')">➤</button></div><div class="hint">Tap the 🎤 on your keyboard to speak — English or नेपाली.</div></div>
 <div class="card"><h3>MEDIA &amp; VOLUME</h3><div class="grid g3">
  <div class="btn" onclick="act({type:'volume',direction:'down',steps:5})"><b>🔉</b>VOL −</div>
  <div class="btn" onclick="act({type:'volume',direction:'mute'})"><b>🔇</b>MUTE</div>
  <div class="btn" onclick="act({type:'volume',direction:'up',steps:5})"><b>🔊</b>VOL +</div>
  <div class="btn" onclick="act({type:'media',command:'previous'})"><b>⏮</b>PREV</div>
  <div class="btn" onclick="act({type:'media',command:'playpause'})"><b>⏯</b>PLAY</div>
  <div class="btn" onclick="act({type:'media',command:'next'})"><b>⏭</b>NEXT</div></div></div>
 <div class="card"><h3>QUICK LAUNCH</h3><div class="grid g4" id="sites"></div></div>
 <div class="card"><h3>SYSTEM</h3>
  <div class="stat"><span>CPU</span><span id="cpuT">--</span></div><div class="bar"><i id="cpuB"></i></div>
  <div class="stat"><span>MEMORY</span><span id="memT">--</span></div><div class="bar"><i id="memB"></i></div>
  <div class="stat"><span>BATTERY</span><span id="batT">--</span></div><div class="bar"><i id="batB"></i></div>
  <div class="stat"><span>AI CORE</span><span id="modelT">--</span></div>
  <div class="grid g3" style="margin-top:12px">
   <div class="btn" onclick="act({type:'lock_screen'})"><b>🔒</b>LOCK</div>
   <div class="btn" onclick="act({type:'screenshot'});toast('Screenshot saved on laptop')"><b>📸</b>SNAP</div>
   <div class="btn" onclick="tab('screen')"><b>🖥</b>VIEW</div>
   <div class="btn red" onclick="power('sleep')"><b>🌙</b>SLEEP</div>
   <div class="btn red" onclick="power('restart')"><b>🔄</b>RESTART</div>
   <div class="btn red" onclick="power('shutdown')"><b>⏻</b>SHUT DOWN</div></div></div>
 <div class="credit">MADE BY <b>ABJET._.</b></div>
</section>

<section id="s-pad">
 <div id="touch"><div id="dot"></div><span>DRAG TO MOVE · TAP TO CLICK<br>TWO FINGERS: SCROLL<br>TWO-FINGER TAP: RIGHT CLICK</span></div>
 <div class="grid g3" style="margin-top:10px">
  <div class="btn" onclick="mouse({k:'click',button:'left'})">LEFT</div>
  <div class="btn" id="dragBtn" onclick="toggleDrag()">HOLD</div>
  <div class="btn" onclick="mouse({k:'click',button:'right'})">RIGHT</div></div>
 <div class="card"><h3>POINTER SPEED</h3><input type="range" id="sens" min="1" max="5" step="0.5" value="2.5"></div>
 <div class="card"><h3>KEYBOARD</h3><div class="inrow"><input class="t" id="kbd" placeholder="Type on the laptop…" enterkeyhint="send" autocomplete="off"><button class="send" onclick="typeText()">⌨</button></div>
  <div class="grid g4" style="margin-top:10px" id="keys"></div></div>
</section>

<section id="s-screen">
 <div class="chips" style="margin:4px 0 10px"><span class="chip on" id="liveChip" onclick="toggleLive()">● LIVE</span><span class="chip" id="hdChip" onclick="toggleHD()">HD</span><span class="chip" id="rcChip" onclick="toggleRC()">RIGHT-CLICK</span><span class="chip" onclick="shot()">↻ REFRESH</span></div>
 <img id="screenImg" alt="">
 <div class="hint">Tap the picture to click there on your laptop. Turn your phone sideways for a bigger view.</div>
 <div class="grid g4" style="margin-top:10px">
  <div class="btn" onclick="mouse({k:'scroll',dy:3})"><b>▲</b>SCROLL</div>
  <div class="btn" onclick="mouse({k:'scroll',dy:-3})"><b>▼</b>SCROLL</div>
  <div class="btn" onclick="mouse({k:'double'})"><b>⧉</b>DOUBLE</div>
  <div class="btn" onclick="tab('pad')"><b>⌨</b>KEYS</div></div>
</section>

<section id="s-chat"><div id="chat"><div class="empty" id="empty">NO MESSAGES YET</div></div>
 <div class="card" style="position:sticky;bottom:0"><div class="inrow"><button class="send ghost" onclick="mic()">🎤</button><input class="t" id="cmd2" placeholder="Message Jarvis…" enterkeyhint="send" autocomplete="off"><button class="send" onclick="sendCmd('cmd2')">➤</button></div>
  <div class="chips" style="margin-top:8px"><span class="chip" id="voiceChip" onclick="toggleVoice()">🔈 READ REPLIES ON PHONE</span></div></div>
</section>
</main>
<nav><button class="on" data-t="core" onclick="tab('core')"><b>◉</b>CORE</button><button data-t="pad" onclick="tab('pad')"><b>⌖</b>PAD</button><button data-t="screen" onclick="tab('screen')"><b>▣</b>SCREEN</button><button data-t="chat" onclick="tab('chat')"><b>✦</b>CHAT</button></nav>
<div id="toast"></div>
<div id="offline"><h2 style="letter-spacing:.3em">LINK LOST</h2><p>Make sure Jarvis is running on your laptop<br>and your phone is on the same Wi-Fi.<br>Reconnecting…</p></div>
<script>
const T=new URLSearchParams(location.search).get('t')||'';
const $=id=>document.getElementById(id);
const COLORS={booting:[0,120,150],standby:[0,120,160],live:[0,229,255],listening:[0,255,190],thinking:[255,170,0],speaking:[60,210,255],error:[255,60,70]};
const LABEL={booting:'BOOTING',standby:'STANDBY',live:'ONLINE',listening:'LISTENING',thinking:'PROCESSING',speaking:'SPEAKING',error:'ERROR'};
let S={state:'booting',live:false},since=0,fails=0,firstPoll=true,voiceOn=false;
const q=p=>p+(p.includes('?')?'&':'?')+'t='+encodeURIComponent(T);
async function api(p,body){const r=await fetch(q(p),{method:body?'POST':'GET',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined,cache:'no-store'});if(!r.ok)throw new Error('HTTP '+r.status);return r.json()}
const buzz=()=>{try{navigator.vibrate&&navigator.vibrate(12)}catch(e){}};
function toast(t){const e=$('toast');e.textContent=t;e.classList.add('on');clearTimeout(e._t);e._t=setTimeout(()=>e.classList.remove('on'),1700)}
function act(a){buzz();api('/api/action',a).catch(e=>toast('Failed: '+e.message))}
function mouse(m){buzz();api('/api/mouse',m).catch(()=>toast('Mouse control failed'))}
function toggle(){buzz();api('/api/toggle',{}).catch(()=>toast('Failed'))}
function sendCmd(id){const el=$(id),v=el.value.trim();if(!v)return;el.value='';buzz();api('/api/cmd',{text:v}).then(()=>{if(id==='cmd1')toast('Sent to Jarvis')}).catch(e=>toast('Failed: '+e.message))}
['cmd1','cmd2'].forEach(id=>$(id).addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();sendCmd(id)}}));
$('kbd').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();typeText()}});
function typeText(){const v=$('kbd').value;if(!v)return;$('kbd').value='';act({type:'type_text',text:v})}
function power(c){if(confirm(c.toUpperCase()+' the laptop?'))act({type:'power',command:c})}
function tab(n){document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id==='s-'+n));document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('on',b.dataset.t===n));$('s-'+n).parentNode.scrollTop=0;if(n==='screen')startScreen();if(n==='chat')setTimeout(()=>{const l=$('chat').lastElementChild;l&&l.scrollIntoView()},50)}

const SITES=[['YouTube','▶','https://www.youtube.com'],['Facebook','f','https://www.facebook.com'],['TikTok','♪','https://www.tiktok.com'],['Google','G','https://www.google.com'],['Gmail','✉','https://mail.google.com'],['Instagram','◎','https://www.instagram.com'],['WhatsApp','✆','https://web.whatsapp.com'],['Maps','⌖','https://maps.google.com']];
$('sites').innerHTML=SITES.map((s,i)=>`<div class="btn" onclick="act({type:'open_url',url:SITES[${i}][2]})"><b>${s[1]}</b>${s[0].toUpperCase()}</div>`).join('');
const KEYS=[['ENTER',['enter']],['⌫',['backspace']],['ESC',['esc']],['TAB',['tab']],['←',['left']],['↑',['up']],['↓',['down']],['→',['right']],['WIN',['win']],['ALT+TAB',['alt','tab']],['COPY',['ctrl','c']],['PASTE',['ctrl','v']],['UNDO',['ctrl','z']],['ALL',['ctrl','a']],['DESKTOP',['win','d']],['CLOSE',['alt','f4']]];
$('keys').innerHTML=KEYS.map((k,i)=>`<div class="btn" onclick="act({type:'press_keys',keys:KEYS[${i}][1]})">${k[0]}</div>`).join('');

function rgb(c,a=1){return `rgba(${c[0]|0},${c[1]|0},${c[2]|0},${a})`}
function bar(id,v,warn){$(id+'B').style.width=Math.max(0,Math.min(100,v))+'%';$(id+'B').style.background=warn?'#ffb020':'';}
function addMsg(m){$('empty')&&$('empty').remove();const d=document.createElement('div');d.className='m '+m.who;const who=m.who==='you'?'YOU':m.who==='jarvis'?'JARVIS':'SYSTEM';d.innerHTML=`<small>${who} · ${m.ts}</small>`;d.appendChild(document.createTextNode(m.text));$('chat').appendChild(d);if($('s-chat').classList.contains('on'))d.scrollIntoView({behavior:'smooth'})}
function apply(d){S=d;const col=rgb(COLORS[d.state]||COLORS.live);$('stateTxt').textContent=LABEL[d.state]||String(d.state).toUpperCase();$('stateTxt').style.color=col;$('pillTxt').textContent=d.live?'ONLINE':'STANDBY';$('pill').style.color=col;$('actBtn').textContent=d.live?'◼ STANDBY':'⏻ ACTIVATE';$('actBtn').classList.toggle('off',d.live);
 if(d.cpu!=null){$('cpuT').textContent=d.cpu+'%';bar('cpu',d.cpu,d.cpu>80);$('memT').textContent=d.mem+'%';bar('mem',d.mem,d.mem>85)}
 if(d.bat!=null){$('batT').textContent=d.bat+'%'+(d.plugged?' ⚡':'');bar('bat',d.bat,d.bat<20)}else{$('batT').textContent='AC POWER';bar('bat',100)}
 $('modelT').textContent=(d.provider||'').toUpperCase()+' · '+(d.model||'');
 for(const m of d.chat||[]){since=Math.max(since,m.id);addMsg(m);if(!firstPoll&&voiceOn&&m.who==='jarvis')speak(m.text)}firstPoll=false}
async function poll(){try{apply(await api('/api/state?since='+since));fails=0;$('offline').style.display='none'}catch(e){if(++fails>2)$('offline').style.display='flex'}setTimeout(poll,1000)}
poll();

function toggleVoice(){voiceOn=!voiceOn;$('voiceChip').classList.toggle('on',voiceOn);if(voiceOn&&window.speechSynthesis){speechSynthesis.speak(new SpeechSynthesisUtterance(''));toast('Phone will read replies')}}
function speak(t){if(!window.speechSynthesis)return;const u=new SpeechSynthesisUtterance(t);u.lang=/[ऀ-ॿ]/.test(t)?'ne-NP':'en-GB';u.rate=1.02;speechSynthesis.speak(u)}
function mic(){const SR=window.SpeechRecognition||window.webkitSpeechRecognition;if(SR&&window.isSecureContext){const r=new SR();r.lang=navigator.language||'en-US';r.onresult=e=>{$('cmd2').value=e.results[0][0].transcript;sendCmd('cmd2')};r.onerror=()=>toast('Use the 🎤 on your keyboard');r.start();toast('Listening…')}else{$('cmd2').focus();toast('Tap the 🎤 on your keyboard to speak')}}

/* touchpad */
const pad=$('touch'),dot=$('dot');let last=null,moved=0,t0=0,maxF=0,acc={x:0,y:0},sc=0,busy=false,drag=false;
const sens=()=>parseFloat($('sens').value);
function showDot(t){const r=pad.getBoundingClientRect();dot.style.left=(t.clientX-r.left)+'px';dot.style.top=(t.clientY-r.top)+'px';dot.style.opacity=1}
pad.addEventListener('touchstart',e=>{e.preventDefault();const t=e.touches[0];last={x:t.clientX,y:t.clientY};if(e.touches.length===1){moved=0;t0=Date.now();maxF=1}maxF=Math.max(maxF,e.touches.length);showDot(t)},{passive:false});
pad.addEventListener('touchmove',e=>{e.preventDefault();const t=e.touches[0];const dx=t.clientX-last.x,dy=t.clientY-last.y;last={x:t.clientX,y:t.clientY};moved+=Math.abs(dx)+Math.abs(dy);maxF=Math.max(maxF,e.touches.length);if(e.touches.length>=2){sc+=dy}else{const v=Math.hypot(dx,dy),k=sens()*(1+Math.min(v/10,2.5));acc.x+=dx*k;acc.y+=dy*k}showDot(t)},{passive:false});
pad.addEventListener('touchend',e=>{e.preventDefault();if(e.touches.length===0){dot.style.opacity=0;if(moved<10&&Date.now()-t0<300)mouse({k:'click',button:maxF>=2?'right':'left'})}else{const t=e.touches[0];last={x:t.clientX,y:t.clientY}}},{passive:false});
setInterval(async()=>{if(busy)return;const dx=Math.trunc(acc.x),dy=Math.trunc(acc.y);let s=0;if(Math.abs(sc)>=12){s=Math.trunc(sc/12);sc-=s*12}if(!dx&&!dy&&!s)return;acc.x-=dx;acc.y-=dy;busy=true;try{if(dx||dy)await api('/api/mouse',{k:'move',dx,dy});if(s)await api('/api/mouse',{k:'scroll',dy:s})}catch(e){}busy=false},35);
function toggleDrag(){drag=!drag;$('dragBtn').classList.toggle('on',drag);mouse({k:drag?'down':'up'})}

/* live screen */
let live=true,hd=false,rc=false,shotBusy=false;
function startScreen(){if(!shotBusy)loadShot()}
function loadShot(){if(!$('s-screen').classList.contains('on')||!live||document.hidden){shotBusy=false;return}shotBusy=true;const img=new Image();img.onload=()=>{$('screenImg').src=img.src;setTimeout(loadShot,hd?650:380)};img.onerror=()=>setTimeout(loadShot,1500);img.src=q('/api/screen.jpg?w='+(hd?1600:960)+'&n='+Date.now())}
function shot(){$('screenImg').src=q('/api/screen.jpg?w='+(hd?1600:960)+'&n='+Date.now())}
function toggleLive(){live=!live;$('liveChip').classList.toggle('on',live);$('liveChip').textContent=live?'● LIVE':'❚❚ PAUSED';if(live)startScreen()}
function toggleHD(){hd=!hd;$('hdChip').classList.toggle('on',hd)}
function toggleRC(){rc=!rc;$('rcChip').classList.toggle('on',rc)}
$('screenImg').addEventListener('click',e=>{const r=e.target.getBoundingClientRect();mouse({k:'tap',x:(e.clientX-r.left)/r.width,y:(e.clientY-r.top)/r.height,button:rc?'right':'left'});if(!live)setTimeout(shot,500)});
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&$('s-screen').classList.contains('on'))startScreen()});

/* arc reactor */
const cv=$('reactor'),g=cv.getContext('2d');let col=[0,120,150],en=.1,ph=0,lt=performance.now();
const RINGS=[[250,2,1,0,0,.3],[234,7,3,38,-22,.9],[214,2.5,36,4,30,.5],[192,13,8,14,14,.8],[168,3.5,2,80,-55,.85],[150,1.5,1,0,0,.4],[136,6,12,12,40,.65]];
function draw(now){const dt=Math.min(.1,(now-lt)/1000);lt=now;const tg=COLORS[S.state]||COLORS.live;col=col.map((v,i)=>v+(tg[i]-v)*.08);const t=now/1000;
 const te={standby:.15+.04*Math.sin(t*1.2),live:.32+.05*Math.sin(t*2),listening:.5+.12*Math.abs(Math.sin(t*3)),thinking:.6+.1*Math.sin(t*9),speaking:.45+Math.random()*.55,error:.35,booting:.12}[S.state];en+=((te??.3)-en)*(S.state==='speaking'?.35:.1);ph+=dt*(.35+1.8*en);
 const W=cv.width,s=W/600;g.clearRect(0,0,W,W);g.save();g.translate(W/2,W/2);
 const h=g.createRadialGradient(0,0,20*s,0,0,270*s);h.addColorStop(0,rgb(col,.35*(.5+en)));h.addColorStop(.35,rgb(col,.08));h.addColorStop(1,rgb(col,0));g.fillStyle=h;g.beginPath();g.arc(0,0,270*s,0,7);g.fill();
 g.shadowColor=rgb(col);g.shadowBlur=10*s;
 g.save();g.rotate(ph*.14);for(let i=0;i<120;i++){const m=i%10===0;g.strokeStyle=rgb(col,m?.95:.35);g.lineWidth=(m?3:1.5)*s;g.beginPath();g.moveTo(0,-280*s);g.lineTo(0,-(280-(m?18:7))*s);g.stroke();g.rotate(Math.PI/60)}g.restore();
 for(const[r,w,n,gap,sp,k] of RINGS){g.strokeStyle=rgb(col,Math.min(1,k*(.7+.5*en)));g.lineWidth=w*s;if(n===1){g.beginPath();g.arc(0,0,r*s,0,7);g.stroke();continue}const seg=360/n;for(let j=0;j<n;j++){const a0=(j*seg+sp*ph)*Math.PI/180;g.beginPath();g.arc(0,0,r*s,a0,a0+(seg-gap)*Math.PI/180);g.stroke()}}
 if(S.state==='thinking'){for(let k=0;k<12;k++){const a=t*4.5-k*.06;g.strokeStyle=rgb(col,.9*(1-k/12));g.lineWidth=3*s;g.beginPath();g.moveTo(Math.cos(a)*75*s,Math.sin(a)*75*s);g.lineTo(Math.cos(a)*245*s,Math.sin(a)*245*s);g.stroke()}}
 if(S.state==='listening'){for(let k=0;k<3;k++){const p=(t*.7+k/3)%1;g.strokeStyle=rgb(col,.6*(1-p));g.lineWidth=2*s;g.beginPath();g.arc(0,0,(110+p*160)*s,0,7);g.stroke()}}
 g.beginPath();for(let i=0;i<=120;i++){const a=i/120*Math.PI*2;let amp=en*17*s*(.55*Math.sin(a*6+t*5)+.3*Math.sin(a*13-t*8)+.15*Math.sin(a*3+t*2));if(S.state==='speaking')amp*=1.6;const r=110*s+amp;i?g.lineTo(Math.cos(a)*r,Math.sin(a)*r):g.moveTo(Math.cos(a)*r,Math.sin(a)*r)}g.strokeStyle=rgb(col,.95);g.lineWidth=2.5*s;g.stroke();
 const rc=(48+en*16)*s,cg=g.createRadialGradient(0,0,0,0,0,rc);cg.addColorStop(0,'rgba(255,255,255,.95)');cg.addColorStop(.35,rgb(col,.95));cg.addColorStop(1,rgb(col,.15));g.fillStyle=cg;g.shadowBlur=40*s;g.beginPath();g.arc(0,0,rc,0,7);g.fill();
 g.shadowBlur=10*s;g.strokeStyle=rgb(col);g.lineWidth=3*s;for(let j=0;j<3;j++){const a0=(j*120-ph*70)*Math.PI/180;g.beginPath();g.arc(0,0,rc*1.28,a0,a0+70*Math.PI/180);g.stroke()}
 g.restore();requestAnimationFrame(draw)}
requestAnimationFrame(draw);
</script></body></html>"""
