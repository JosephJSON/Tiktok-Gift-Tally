"""Gift Tally - TikTok LIVE gift counter for OBS.

    python tally.py               start (opens the setup page)
    python tally.py --demo        fake gifts + a separate demo total, to try the overlay
    python tally.py --no-browser  don't open the setup page

Setup page:                    http://localhost:8765/setup
Overlay (OBS Browser Source):  http://localhost:8765/

Settings, your running total and custom CSS live in the data/ folder next to this
script, so replacing the app files never touches them.
"""
import argparse, asyncio, json, logging, os, random, re, shutil, subprocess, sys, time, webbrowser
import urllib.request
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import urlparse
from aiohttp import web, WSMsgType

VERSION = "2.0.0"
APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("TALLY_DATA") or APP_DIR / "data")

parser = argparse.ArgumentParser(description="Gift Tally")
parser.add_argument("--demo", action="store_true", help="fake gifts, separate demo total")
parser.add_argument("--no-browser", action="store_true", help="don't open the setup page")
ARGS, _ = parser.parse_known_args()
DEMO = ARGS.demo

# Windows consoles choke on emoji in gifter names unless we tell them to be lenient.
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(errors="replace")
    except Exception: pass

DATA_DIR.mkdir(parents=True, exist_ok=True)
CONFIG_FILE = DATA_DIR / "config.json"
STATE_FILE = DATA_DIR / ("tally.demo.json" if DEMO else "tally.json")
CSS_FILE = DATA_DIR / "custom.css"
OVERLAY_OVERRIDE = DATA_DIR / "overlay.html"
LOG_FILE = DATA_DIR / "tally.log"
NOCACHE = {"Cache-Control": "no-store"}

# ---------- logging ----------
log = logging.getLogger("tally")
log.setLevel(logging.INFO)
_fmt = logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S")
_handlers = [RotatingFileHandler(LOG_FILE, maxBytes=500_000, backupCount=2, encoding="utf-8")]
if sys.stderr is not None:
    _handlers.append(logging.StreamHandler())
for _h in _handlers:
    _h.setFormatter(_fmt)
    log.addHandler(_h)

# v1 kept these next to the script - move them into data/ once
for _n in ("config.json", "tally.json"):
    _old, _new = APP_DIR / _n, DATA_DIR / _n
    if _old.exists() and not _new.exists() and _old.parent != _new.parent:
        shutil.move(str(_old), str(_new))
        log.info("Moved %s into the data folder", _n)

# ---------- config ----------
THEMES = ("classic", "neon", "minimal", "holiday")
MASK = "********"
SECRETS = ("session_id", "sign_api_key")
RESTART_KEYS = ("username", "session_id", "tt_target_idc", "sign_api_key")
OVERLAY_KEYS = ("title", "subtitle", "board_title", "footer", "theme", "font", "scale",
                "accent_color", "text_color", "panel", "show_board", "show_footer")
DEFAULT_CONFIG = {
    "username": "", "usd_per_coin": 0.005,
    "title": "MONEY MADE FROM THIS LIVE", "subtitle": "(after TikTok fees ~50%)",
    "board_title": "TOP GIFTERS", "footer": "Thanks for the gifts!",
    "theme": "classic", "font": "system-ui, sans-serif", "scale": 100,
    "accent_color": "#2ee66b", "text_color": "#ffffff",
    "panel": False, "show_board": True, "show_footer": True, "top_n": 10,
    "session_id": "", "tt_target_idc": "", "sign_api_key": "",
}
SCHEMA = {k: type(v) for k, v in DEFAULT_CONFIG.items()}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
USER = re.compile(r"^[A-Za-z0-9._]{0,64}$")

def clean(key, val):
    """Validate one setting -> (value, error)."""
    t = SCHEMA[key]
    try:
        if t is bool:
            val = val if isinstance(val, bool) else str(val).strip().lower() in ("1", "true", "on", "yes")
        elif t is int:
            val = int(float(val))
        elif t is float:
            val = float(val)
        else:
            val = str(val).strip()
    except (TypeError, ValueError):
        return None, f"{key}: invalid value"
    if key == "username":
        val = val.lstrip("@").strip()
        if not USER.match(val):
            return None, "Username can only contain letters, numbers, dots and underscores"
    elif key == "usd_per_coin":
        if not (0 < val <= 1):
            return None, "Dollars per coin must be between 0 and 1"
    elif key == "scale":
        val = max(50, min(200, val))
    elif key == "top_n":
        val = max(1, min(10, val))
    elif key in ("accent_color", "text_color"):
        if not HEX.match(val):
            return None, "Colors must look like #2ee66b"
    elif key == "theme":
        if val not in THEMES:
            return None, "Unknown theme"
    elif key == "font":
        val = re.sub(r'[;{}<>\\"\r\n]', "", val)[:100] or DEFAULT_CONFIG["font"]
    elif key in ("title", "subtitle", "board_title", "footer"):
        val = val[:200]
    elif key in ("session_id", "tt_target_idc", "sign_api_key"):
        val = val[:300]
    return val, None

def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except Exception as e:
        log.warning("Could not read %s (%s) - keeping a .corrupt copy", path.name, e)
        try: path.replace(path.with_suffix(".corrupt"))
        except Exception: pass
        return default

def save_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)            # atomic: a crash mid-write can't corrupt the file

cfg = dict(DEFAULT_CONFIG)
_raw = read_json(CONFIG_FILE, {})
for _k, _v in _raw.items():
    if _k in SCHEMA:
        _cv, _err = clean(_k, _v)
        if _err is None:
            cfg[_k] = _cv
try:
    cfg["port"] = int(_raw.get("port", 8765))
except (TypeError, ValueError):
    cfg["port"] = 8765
save_json(CONFIG_FILE, cfg)

_s = read_json(STATE_FILE, {})
try:
    state = {"coins": int(_s.get("coins", 0) or 0),
             "gifters": {str(k): int(v) for k, v in (_s.get("gifters") or {}).items()}}
except Exception:
    state = {"coins": 0, "gifters": {}}

# ---------- runtime state ----------
status = {"kind": "starting", "text": "Starting...", "hint": "", "retry_at": 0.0}
conn = {"ok_at": 0.0}
clients = set()
revs = {"css": 0, "html": 0}
file_stamp = {}
dirty = {"v": False}
tiktok_task = None

HINTS = {
    "notfound": "TikTok can't find that username. Check the spelling - some handles have double underscores or dots (copy it from the profile's Share link).",
    "offline": "That account isn't live right now. The tally connects automatically when they go live.",
    "blocked": "TikTok (or the signing service) is temporarily blocking requests. Waiting usually fixes it, and retries slow down on their own. A session ID or sign API key under Advanced makes blocks much less likely.",
    "error": "Unexpected error - details are in data/tally.log.",
    "disconnected": "The live ended or the connection dropped. Reconnecting.",
    "missing": "The TikTokLive library isn't installed. Run: pip install -r requirements.txt",
}

def snapshot():
    top = sorted(state["gifters"].items(), key=lambda kv: -kv[1])[: cfg["top_n"]]
    return {
        "usd": round(state["coins"] * float(cfg["usd_per_coin"]), 2),
        "coins": state["coins"],
        "top": top,
        "cfg": {k: cfg[k] for k in OVERLAY_KEYS},
        "css_rev": revs["css"], "html_rev": revs["html"],
        "status": {"kind": status["kind"], "text": status["text"], "hint": status["hint"],
                   "retry_in": max(0, int(status["retry_at"] - time.time()))},
    }

async def broadcast(persist=False):
    if persist:
        save_state_now()
    msg = json.dumps(snapshot())
    for ws in list(clients):
        try:
            await ws.send_str(msg)
        except Exception:
            clients.discard(ws)

def mark_dirty():
    dirty["v"] = True

def save_state_now():
    dirty["v"] = False
    try:
        save_json(STATE_FILE, state)
    except Exception as e:
        log.warning("Could not save the total: %s", e)

async def saver():                       # gifts can arrive in bursts - write at most every 2s
    while True:
        await asyncio.sleep(2)
        if dirty["v"]:
            save_state_now()

async def set_status(kind, text, hint="", retry_in=0):
    status.update(kind=kind, text=text, hint=hint, retry_at=time.time() + retry_in)
    log.info("[%s] %s", kind, text)
    await broadcast()

async def check_files():
    changed = False
    for key, path in (("css", CSS_FILE), ("html", OVERLAY_OVERRIDE)):
        try: s = path.stat().st_mtime_ns
        except FileNotFoundError: s = 0
        if key in file_stamp and file_stamp[key] != s:
            revs[key] += 1
            changed = True
        file_stamp[key] = s
    if changed:
        await broadcast()

async def watcher():                     # hand-edits to custom.css / overlay.html go live on their own
    while True:
        await asyncio.sleep(2)
        await check_files()

# ---------- gifts ----------
async def handle_gift(name, unit, repeat, streakable, streaking):
    if streakable and streaking:         # a streak fires many events - count it once, when it ends
        return
    coins = int(unit or 0) * max(int(repeat or 1), 1)
    if coins <= 0:
        return
    state["coins"] += coins
    state["gifters"][name] = state["gifters"].get(name, 0) + coins
    mark_dirty()
    log.info("%s: +%d coins   total $%.2f", name, coins, state["coins"] * float(cfg["usd_per_coin"]))
    await broadcast()

def classify(e):
    n = type(e).__name__
    if n == "UserNotFoundError": return "notfound"
    if n == "UserOfflineError": return "offline"
    if "Blocked" in n or "Signature" in n or "SignAPI" in n or "Premium" in n: return "blocked"
    return "error"

def retry_delay(kind, attempt):
    if kind == "offline": return 30
    if kind == "notfound": return 60
    cap = 600 if kind == "blocked" else 180
    base = (60 if kind == "blocked" else 15) * 2 ** attempt     # blocked: 1, 2, 4, 8, 10 min
    return int(min(base * random.uniform(0.9, 1.2), cap))

def make_client(username, handlers=True):
    from TikTokLive import TikTokLiveClient
    from TikTokLive.events import GiftEvent, ConnectEvent
    if cfg["sign_api_key"]:
        try:
            from TikTokLive.client.web.web_settings import WebDefaults
            WebDefaults.tiktok_sign_api_key = cfg["sign_api_key"]
        except Exception as e:
            log.warning("Could not apply the sign API key: %s", e)
    client = TikTokLiveClient(unique_id=username)
    if cfg["session_id"]:
        try:
            client.web.set_session(cfg["session_id"], cfg["tt_target_idc"] or None)
        except Exception as e:
            log.warning("Could not apply the session ID: %s", e)
    if handlers:
        async def on_connect(event):
            conn["ok_at"] = time.time()
            await set_status("connected", f"Connected to @{username}")
        async def on_gift(event: GiftEvent):
            name = event.user.nickname or event.user.unique_id or "?"
            await handle_gift(name, event.gift.diamond_count, event.repeat_count,
                              event.gift.streakable, event.streaking)
        client.on(ConnectEvent)(on_connect)
        client.on(GiftEvent)(on_gift)
    return client

async def run_tiktok():
    attempt = 0
    while True:
        user = cfg["username"]
        if not user:
            await set_status("waiting", "Waiting for a TikTok username",
                             "Enter the streamer's username on the Setup tab.")
            await asyncio.sleep(2)
            continue
        kind, err, client = "disconnected", "", None
        conn["ok_at"] = 0.0
        try:
            client = make_client(user)
            await set_status("connecting", f"Connecting to @{user}...")
            await client.connect()                      # blocks while the live runs
        except asyncio.CancelledError:
            if client:
                try: await client.disconnect()
                except Exception: pass
            raise
        except ImportError:
            kind = "missing"
        except Exception as e:
            kind, err = classify(e), type(e).__name__
            log.warning("connect failed: %s: %s", err, e)
        if conn["ok_at"] and time.time() - conn["ok_at"] > 60:
            attempt = 0                                 # it was healthy for a while - start fresh
        delay = retry_delay(kind, attempt)
        if kind in ("blocked", "error", "missing", "disconnected"):
            attempt += 1
        label = {"notfound": f"@{user} not found", "offline": f"@{user} is not live",
                 "blocked": "Blocked by TikTok", "disconnected": "Disconnected",
                 "missing": "TikTokLive not installed"}.get(kind, f"Error ({err})")
        await set_status(kind, label, HINTS.get(kind, ""), delay)
        await asyncio.sleep(delay)

async def supervise(name, fn):
    """Run a background job forever; if it ever crashes, log why and start it again."""
    while True:
        try:
            await fn()
            return
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("background job '%s' crashed - restarting in 5s", name)
            await asyncio.sleep(5)

def restart_tiktok():
    global tiktok_task
    if DEMO:
        return
    if tiktok_task:
        tiktok_task.cancel()
    tiktok_task = asyncio.create_task(supervise("tiktok", run_tiktok))

async def run_demo():
    names = ["Desi", "XQ4FAE", "Doobs", "FortWorth", "David", "So.anxious", "Haven", "Zack", "Logan", "NO"]
    gifts = [("Rose", 1, True), ("Finger Heart", 5, True), ("Doughnut", 30, False),
             ("Galaxy", 1000, False), ("Lion", 29999, False)]
    weights = [40, 25, 20, 10, 1]
    await set_status("connected", "DEMO MODE - sending fake gifts", "Nothing here touches TikTok or your real total.")
    while True:
        await asyncio.sleep(random.uniform(0.8, 2.5))
        name = random.choice(names)
        _, unit, streakable = random.choices(gifts, weights)[0]
        if streakable:
            n = random.randint(1, 12)
            for k in range(1, n + 1):                   # streak updates must NOT be counted...
                await handle_gift(name, unit, k, True, True)
                await asyncio.sleep(0.1)
            await handle_gift(name, unit, n, True, False)   # ...only the final one is
        else:
            await handle_gift(name, unit, 1, False, False)

# ---------- web ----------
def hint_for(kind):
    return HINTS.get(kind, "")

async def safe_json(request):
    try:
        d = await request.json()
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}

@web.middleware
async def guard(request, handler):
    # Only talk to pages served from this very server (blocks other websites / DNS rebinding).
    host = request.headers.get("Host", "").lower()
    if host.split(":")[0] not in ("localhost", "127.0.0.1", "[::1]"):
        return web.Response(status=403, text="forbidden")
    origin = request.headers.get("Origin")
    if origin and urlparse(origin).netloc.lower() != host:
        return web.Response(status=403, text="forbidden")
    return await handler(request)

def file_page(path):
    async def handler(request):
        return web.FileResponse(path, headers=NOCACHE)
    return handler

async def overlay_page(request):
    return web.FileResponse(OVERLAY_OVERRIDE if OVERLAY_OVERRIDE.exists() else APP_DIR / "overlay.html",
                            headers=NOCACHE)

async def no_content(request):
    return web.Response(status=204)

async def custom_css(request):
    css = CSS_FILE.read_text(encoding="utf-8") if CSS_FILE.exists() else ""
    return web.Response(text=css, content_type="text/css", headers=NOCACHE)

async def get_config(request):
    out = {k: (MASK if k in SECRETS and cfg[k] else cfg[k]) for k in SCHEMA}
    out.update(version=VERSION, demo=DEMO, data_dir=str(DATA_DIR),
               custom_overlay=OVERLAY_OVERRIDE.exists(), log_file=str(LOG_FILE))
    return web.json_response(out)

async def post_config(request):
    data = await safe_json(request)
    updates, errors = {}, []
    for k, v in data.items():
        if k not in SCHEMA:
            continue
        if k in SECRETS and v == MASK:
            continue
        cv, err = clean(k, v)
        if err: errors.append(err)
        else: updates[k] = cv
    if errors:
        return web.json_response({"ok": False, "errors": errors}, status=400)
    restart = any(cfg[k] != v for k, v in updates.items() if k in RESTART_KEYS)
    cfg.update(updates)
    save_json(CONFIG_FILE, cfg)
    if restart:
        restart_tiktok()
    await broadcast()
    return web.json_response({"ok": True})

async def get_state(request):
    out = snapshot()
    out.update({"app": "gift-tally", "version": VERSION, "demo": DEMO})
    return web.json_response(out)

async def post_adjust(request):
    d = await safe_json(request)
    action = d.get("action")
    try:
        if action == "set_usd":
            v = float(d["value"])
            if v < 0: raise ValueError
            state["coins"] = round(v / float(cfg["usd_per_coin"]))
        elif action == "add_gifter":
            coins, name = int(float(d["coins"])), str(d["name"]).strip()[:80]
            if not name or coins == 0: raise ValueError
            state["coins"] = max(0, state["coins"] + coins)
            new = state["gifters"].get(name, 0) + coins
            if new > 0: state["gifters"][name] = new
            else: state["gifters"].pop(name, None)
        elif action == "reset":
            state["coins"], state["gifters"] = 0, {}
        else:
            raise ValueError
    except (KeyError, ValueError, TypeError):
        return web.json_response({"ok": False, "errors": ["Check the numbers you entered"]}, status=400)
    save_state_now()
    await broadcast()
    return web.json_response({"ok": True})

async def api_test(request):
    d = await safe_json(request)
    user = str(d.get("username") or cfg["username"]).strip().lstrip("@")
    if not user or not USER.match(user):
        return web.json_response({"ok": False, "kind": "notfound", "message": "Enter a valid username first."})
    try:
        client = make_client(user, handlers=False)
        live = await asyncio.wait_for(client.is_live(), timeout=25)
        msg = (f"Found @{user} and they are live right now." if live else
               f"Found @{user}. They aren't live right now - that's fine, the tally connects when they go live.")
        return web.json_response({"ok": True, "live": bool(live), "message": msg})
    except ImportError:
        return web.json_response({"ok": False, "kind": "missing", "message": hint_for("missing")})
    except asyncio.TimeoutError:
        return web.json_response({"ok": False, "kind": "error", "message": "TikTok didn't answer in time. Try again in a minute."})
    except Exception as e:
        kind = classify(e)
        log.warning("test failed: %s: %s", type(e).__name__, e)
        return web.json_response({"ok": False, "kind": kind, "error": type(e).__name__,
                                  "message": hint_for(kind) or f"{type(e).__name__}"})

async def api_reconnect(request):
    restart_tiktok()
    return web.json_response({"ok": True})

async def get_css(request):
    return web.json_response({"css": CSS_FILE.read_text(encoding="utf-8") if CSS_FILE.exists() else ""})

async def post_css(request):
    css = str((await safe_json(request)).get("css", ""))
    if len(css) > 200_000:
        return web.json_response({"ok": False, "errors": ["CSS is too large"]}, status=400)
    CSS_FILE.write_text(css, encoding="utf-8")
    await check_files()
    return web.json_response({"ok": True})

def open_path(p):
    try:
        if sys.platform.startswith("win"): os.startfile(str(p))
        elif sys.platform == "darwin": subprocess.Popen(["open", str(p)])
        else: subprocess.Popen(["xdg-open", str(p)])
    except Exception as e:
        log.warning("could not open %s: %s", p, e)

async def api_open_data(request):
    open_path(DATA_DIR)
    return web.json_response({"ok": True})

async def api_overlay_html(request):
    action = (await safe_json(request)).get("action")
    if action == "create" and not OVERLAY_OVERRIDE.exists():
        shutil.copyfile(APP_DIR / "overlay.html", OVERLAY_OVERRIDE)
        open_path(DATA_DIR)
    elif action == "remove" and OVERLAY_OVERRIDE.exists():
        OVERLAY_OVERRIDE.unlink()
    await check_files()
    return web.json_response({"ok": True, "custom": OVERLAY_OVERRIDE.exists()})

async def ws_handler(request):
    ws = web.WebSocketResponse(heartbeat=30)
    await ws.prepare(request)
    clients.add(ws)
    await ws.send_str(json.dumps(snapshot()))
    async for msg in ws:
        if msg.type == WSMsgType.ERROR:
            break
    clients.discard(ws)
    return ws

def already_running(port):
    try:
        with urllib.request.urlopen(f"http://localhost:{port}/api/state", timeout=1.5) as r:
            return json.loads(r.read()).get("app") == "gift-tally"
    except Exception:
        return False

async def main():
    port = cfg["port"]
    if await asyncio.to_thread(already_running, port):
        print(f"Gift Tally is already running - opening http://localhost:{port}/setup")
        if not ARGS.no_browser:
            webbrowser.open(f"http://localhost:{port}/setup")
        return

    app = web.Application(middlewares=[guard])
    app.add_routes([
        web.get("/", overlay_page),
        web.get("/setup", file_page(APP_DIR / "setup.html")),
        web.get("/overlay.css", file_page(APP_DIR / "overlay.css")),
        web.get("/custom.css", custom_css),
        web.get("/favicon.ico", no_content),
        web.get("/api/config", get_config), web.post("/api/config", post_config),
        web.get("/api/state", get_state), web.post("/api/adjust", post_adjust),
        web.post("/api/test", api_test), web.post("/api/reconnect", api_reconnect),
        web.get("/api/css", get_css), web.post("/api/css", post_css),
        web.post("/api/open-data", api_open_data), web.post("/api/overlay-html", api_overlay_html),
        web.get("/ws", ws_handler),
    ])
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    for p in range(port, port + 20):                    # port busy with something else? try the next
        try:
            await web.TCPSite(runner, "localhost", p).start()
            port = p
            break
        except OSError:
            continue
    else:
        log.error("No free port found near %d", cfg["port"])
        return

    await check_files()
    tasks = [asyncio.create_task(supervise("saver", saver)), asyncio.create_task(supervise("watcher", watcher))]
    tasks.append(asyncio.create_task(supervise("demo", run_demo)) if DEMO else None)
    tasks = [t for t in tasks if t]
    restart_tiktok()
    log.info("Gift Tally %s%s", VERSION, "  [DEMO MODE]" if DEMO else "")
    log.info("Setup:   http://localhost:%d/setup", port)
    log.info("Overlay: http://localhost:%d/   (OBS Browser Source)", port)
    if not ARGS.no_browser:
        webbrowser.open(f"http://localhost:{port}/setup")
    try:
        await asyncio.Event().wait()
    finally:
        for t in tasks + ([tiktok_task] if tiktok_task else []):
            t.cancel()
        save_state_now()
        await runner.cleanup()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    finally:
        save_state_now()
