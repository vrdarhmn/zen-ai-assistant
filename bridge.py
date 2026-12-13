"""Zen's link to the Unity frontend.

Runs Zen without a window and talks to the Unity app over a local TCP
connection (127.0.0.1 only, so nothing on the network can reach it).

Every message is one line of JSON.

Zen -> Unity:
    {"type": "state",     "data": "listening"}          sleeping/idle/listening/thinking/speaking
    {"type": "you",       "data": "what's the time"}
    {"type": "zen",       "data": "It's 4:20 PM."}
    {"type": "tool",      "data": "weather"}
    {"type": "stats",     "data": {"cpu": 12, "memory": 61, "battery": 80, "charging": true,
                                   "disk": 54, "net_up": 1.2, "net_down": 30.5}}
    {"type": "tasks",     "data": ["Finish lab report", ...]}
    {"type": "reminders", "data": [{"time": "5:30 PM", "label": "stretch"}], "focus_week": "2 hours"}
    {"type": "weather",   "data": "Karachi: 31°C, clear sky..."}
    {"type": "level",     "voice": 0.42, "mic": 0.0}        loudness, 20 times a second while there is sound
    {"type": "procs",     "data": [{"name": "chrome.exe", "cpu": 12.5, "mem": 820}, ...]}
    {"type": "focus",     "data": {"active": true, "task": "maths", "total": 1500, "left": 1320}}
    {"type": "skills",    "data": [{"name": "weather", "description": "..."}, ...]}
    {"type": "notify",    "data": "Time to stretch!"}       a reminder or timer went off
    {"type": "emotion",   "data": {"valence": 0.6, "arousal": 0.4, "confidence": 0.9, "mood": "happy"}}
    {"type": "thought",   "data": ["weather", "karachi"]}   what Zen is thinking about (floats up as embers)
    {"type": "tool",      "data": "web_search", "kind": "search"}   kind: search/memory/document/message/media/time/system
    {"type": "memories",  "data": [{"id": "m0", "text": "...", "x": 1.2, "y": -0.4, "z": 3.1, "importance": 0.7, "age": 12}, ...]}
    {"type": "memory_recalled", "data": ["m0", "n3"]}       memories Zen just used (light them up)
    {"type": "palace_tour", "data": ["m2", "m5"], "topic": "startup"}   fly through these, in order
    {"type": "view",      "data": "palace"}                 switch view: "palace" or "core"
    {"type": "garden",    "data": {"growth": 7, "wilt": 0.2, "open": 3}}
    (weather also carries "sky": clear/cloud/rain/storm/snow/fog, and level carries "bands": 8 values)
    {"type": "hide"} / {"type": "show"}                     step aside for a screenshot

Unity -> Zen:
    {"type": "command", "text": "study mode"}
    {"type": "listen"}                                       mic button: listen now, no wake word
    {"type": "complete_task", "index": 2}                    tick off a task (1 = first)
    {"type": "stop"}
    {"type": "quit"}                                         the window was closed
"""

import collections
import datetime
import json
import os
import queue
import socket
import subprocess
import threading
import time

import life
import mind
import skills
import urdu_text

HOST = "127.0.0.1"
PORT = int(os.getenv("ZEN_BRIDGE_PORT", "47800"))
HERE = os.path.dirname(os.path.abspath(__file__))
UNITY_APP = os.getenv("ZEN_UNITY_APP", os.path.join(HERE, "unity", "Build", "Zen.exe"))
LISTEN = "\x00listen"   # same as zen.LISTEN: tells Zen to listen without the wake word
KEEP = ("state", "stats", "tasks", "reminders", "weather", "procs", "focus", "skills",
        "memories", "garden", "emotion", "life", "eyes")  # replayed on connect


class Bridge:
    def __init__(self, port=PORT):
        self.inbox = queue.Queue()   # typed commands for Zen
        self.clients = []
        self.lock = threading.Lock()
        self.last = {}               # latest message of each kind, replayed to new clients
        self.history = collections.deque(maxlen=40)  # recent conversation, replayed too
        self.zen = None
        self.server = socket.create_server((HOST, port))
        self.port = self.server.getsockname()[1]

    # ---- sending ------------------------------------------------------------------
    def send(self, kind, data=None, /, **extra):  # "/": extras may use any name, even "kind"
        if kind in ("you", "zen", "notify") and isinstance(data, str) and urdu_text.has_urdu(data):
            data, extra = urdu_text.for_screen(data), {**extra, "rtl": True}   # joined letters, right to left
        msg = {"type": kind, **({"data": data} if data is not None else {}), **extra}
        if kind in ("you", "zen", "tool"):
            msg["at"] = datetime.datetime.now().strftime("%H:%M")
        line = (json.dumps(msg, ensure_ascii=False, default=str) + "\n").encode("utf-8")
        with self.lock:
            if kind in KEEP:
                self.last[kind] = line
            elif kind in ("you", "zen", "tool") and not life.private():  # nothing from incognito is kept
                self.history.append(json.dumps({**msg, "replay": True}, ensure_ascii=False, default=str).encode("utf-8") + b"\n")
            for c in list(self.clients):
                try:
                    c.sendall(line)
                except OSError:
                    self.clients.remove(c)
                    c.close()

    def ui(self, kind, data):
        """Zen's HUD callback: passes events on, adding meaning the frontend can show."""
        if kind == "tool":
            self.send("tool", data, kind=mind.tool_kind(data))
            return
        self.send(kind, data)
        if kind == "you" and data and not life.private():   # incognito: not even shown as thoughts
            words = [w for w in mind._words(data) if w not in mind.STOP and len(w) > 2]
            if words:
                self.send("thought", words[:6])
        elif kind == "zen" and data:
            self.send("emotion", mind.emotion(data))
            try:
                ids = mind.related(data)
            except Exception:
                ids = []
            if ids:
                self.send("memory_recalled", ids[:6])

    # ---- receiving ----------------------------------------------------------------
    def _accept_loop(self):
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:  # the server was closed: stop accepting
                return
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            with self.lock:
                try:
                    for line in [*self.history, *self.last.values()]:  # bring the new screen up to date at once
                        conn.sendall(line)
                except OSError:  # it hung up straight away (a probe, or a screen that crashed): forget it
                    conn.close()
                    continue
                self.clients.append(conn)
            threading.Thread(target=self._read_loop, args=(conn,), daemon=True).start()

    def _read_loop(self, conn):
        buf = b""
        try:
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if line.strip() and self.handle(line) is False:
                        raise ConnectionAbortedError   # not Zen's window: hang up before reading more
                if len(buf) > 1 << 20:   # a "line" over 1 MB is no message of ours
                    break
        except OSError:
            pass
        with self.lock:
            if conn in self.clients:
                self.clients.remove(conn)
        conn.close()

    def handle(self, line):
        """Act on one message. Returns False for anything that isn't one of ours.

        Security: a web page in the browser can send an HTTP request to 127.0.0.1 with a command
        hidden in its body. Its first line ("POST / HTTP/1.1") isn't JSON, so the caller hangs up
        before the body is ever read."""
        try:
            msg = json.loads(line.decode("utf-8-sig"))
        except ValueError:
            return False
        if not isinstance(msg, dict):
            return False
        kind = msg.get("type")
        if kind == "command" and str(msg.get("text", "")).strip():
            self.inbox.put(str(msg["text"]).strip())
        elif kind == "listen":
            self.inbox.put(LISTEN)
        elif kind == "complete_task":
            threading.Thread(target=self._complete_task, args=(msg.get("index"),), daemon=True).start()
        elif kind == "quit":  # the window was closed: close Zen too
            os._exit(0)
        elif kind == "stop" and self.zen:
            self.zen.stop_requested.set()
            if self.zen.voice:
                self.zen.voice.stop()

    def _complete_task(self, index):
        try:
            which = str(int(index))
        except (TypeError, ValueError):
            return
        result = skills.run("complete_task", {"which": which})
        self.send("zen", result)
        self._send_panels()

    # ---- live panels --------------------------------------------------------------
    def _stats_loop(self):
        import psutil
        last_net, last_t = psutil.net_io_counters(), time.time()
        tick = 0
        while True:
            time.sleep(1)
            tick += 1
            if tick % 2 == 0:
                try:
                    self.send("procs", top_processes())
                except Exception:
                    pass
            try:
                net, t = psutil.net_io_counters(), time.time()
                dt = max(t - last_t, 0.001)
                battery = psutil.sensors_battery()
                self.send("stats", {
                    "cpu": round(psutil.cpu_percent()),
                    "memory": round(psutil.virtual_memory().percent),
                    "battery": round(battery.percent) if battery else -1,
                    "charging": bool(battery and battery.power_plugged),
                    "disk": round(psutil.disk_usage(os.path.splitdrive(HERE)[0] + "\\").percent),
                    "net_up": round((net.bytes_sent - last_net.bytes_sent) / dt / 1024, 1),
                    "net_down": round((net.bytes_recv - last_net.bytes_recv) / dt / 1024, 1),
                })
                last_net, last_t = net, t
            except Exception:
                pass

    def _send_panels(self):
        tasks = [t["task"] for t in skills._load_json("todo.json", [])][:8]
        upcoming = sorted(skills._timers, key=lambda e: e["due"])[:6]
        reminders = [{"time": f"{e['due']:%I:%M %p}".lstrip("0"), "label": e["label"]} for e in upcoming]
        week = skills._focus_minutes(datetime.date.today() - datetime.timedelta(days=6))
        self.send("tasks", tasks)
        self.send("reminders", reminders, focus_week=skills._span(week * 60) if week else "")
        self.send("focus", focus_status())

    def _panels_loop(self):
        seen = None
        while True:
            try:
                self._send_panels()
                self.send("garden", skills.garden_status())
                self.send("life", life.status())  # rulebook, interrupt budget, ledger, capsules, incognito
                stamp = tuple(_mtime(skills._data_path(f)) for f in ("memory.json", "notes.txt"))
                if stamp != seen:  # memories changed: redraw the palace
                    seen = stamp
                    self.send("memories", mind.memory_map())
            except Exception:
                pass
            time.sleep(2)

    def _levels_loop(self):
        """Voice and microphone loudness for the visualiser, 20 times a second while there's sound."""
        loud = False
        while True:
            time.sleep(0.05)
            z = self.zen
            voice = z.voice.level if z and z.voice else 0.0
            mic = z.listener.level if z and z.listener else 0.0
            if z and z.listener:
                z.listener.level *= 0.6   # fades out when the mic isn't being read
            now_loud = voice > 0.01 or mic > 0.01
            if now_loud or loud:  # keep quiet when silent, but send one last zero
                bands = z.voice.bands if z and z.voice else []
                self.send("level", None, voice=round(voice, 3), mic=round(mic, 3), bands=bands)
            loud = now_loud

    def _weather_loop(self):
        while True:
            text = skills.as_text(skills.run("weather"))
            self.send("weather", text, sky=sky_of(text))
            time.sleep(20 * 60)

    def _hide_for_screenshot(self):
        self.send("hide")
        time.sleep(0.4)  # let the window get out of the way

    # ---- run ------------------------------------------------------------------------
    def start_background(self):
        threading.Thread(target=self._accept_loop, daemon=True, name="bridge").start()
        self.send("skills", skill_list())
        skills.frontend["send"] = self.send   # skills publish events straight to the screen
        for loop in (self._stats_loop, self._panels_loop, self._weather_loop, self._levels_loop):
            threading.Thread(target=loop, daemon=True).start()
        skills.screen_hooks.update(hide=self._hide_for_screenshot, show=lambda: self.send("show"))

    def run_zen(self, **options):
        import zen
        self.send("state", "starting")
        self.zen = zen.Zen(**options, inbox=self.inbox, ui=self.ui)
        self.zen.run()
        self.send("quit")


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0


def sky_of(weather_text):
    """The sky to draw, from a weather sentence: clear, cloud, rain, storm, snow or fog."""
    t = str(weather_text).lower()
    for sky, words in (("storm", ("thunder", "storm")), ("snow", ("snow", "sleet")),
                       ("rain", ("rain", "drizzle", "shower")), ("fog", ("fog", "mist", "haze", "smoke", "dust")),
                       ("cloud", ("cloud", "overcast"))):
        if any(w in t for w in words):
            return sky
    return "clear"


def skill_list():
    """Every skill with the first sentence of its description, for the command suggestions."""
    return [{"name": s.name, "description": s.description.split(". ")[0].rstrip(".")}
            for s in sorted(skills.SKILLS.values(), key=lambda s: s.name)]


def focus_status():
    entry = skills._focus["entry"]
    if entry not in skills._timers:
        return {"active": False}
    left = (entry["due"] - datetime.datetime.now()).total_seconds()
    return {"active": True, "task": skills._focus["task"], "total": skills._focus["minutes"] * 60,
            "left": max(0, round(left))}


_procs = {}  # pid -> psutil.Process, kept so CPU use can be measured between calls


def top_processes(count=5):
    """The programs using the most CPU right now (CPU as a share of the whole machine)."""
    import psutil
    cores = psutil.cpu_count() or 1
    seen, rows = {}, []
    for p in psutil.process_iter(["name"]):
        if p.pid == 0:
            continue
        proc = _procs.get(p.pid, p)
        seen[p.pid] = proc
        try:
            cpu = proc.cpu_percent(None) / cores
            mem = proc.memory_info().rss / (1024 * 1024)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        rows.append({"name": p.info["name"] or "?", "cpu": round(cpu, 1), "mem": round(mem)})
    _procs.clear()
    _procs.update(seen)
    rows.sort(key=lambda r: (r["cpu"], r["mem"]), reverse=True)
    return rows[:count]


def launch_unity():
    """Open the Unity frontend if it has been built. Returns True if it started."""
    if not os.path.exists(UNITY_APP):
        return False
    subprocess.Popen([UNITY_APP], cwd=os.path.dirname(UNITY_APP))
    return True


def run(open_app=True, **options):
    bridge = Bridge()
    bridge.start_background()
    print(f"(Zen core listening for the Unity frontend on {HOST}:{bridge.port})")
    if open_app and not launch_unity():
        print("(Unity frontend not built yet: open unity/ in Unity and build it, see README.)")
    try:
        bridge.run_zen(**options)
    finally:
        os._exit(0)


if __name__ == "__main__":
    run()
