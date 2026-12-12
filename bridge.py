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
    {"type": "hide"} / {"type": "show"}                     step aside for a screenshot

Unity -> Zen:
    {"type": "command", "text": "study mode"}
    {"type": "stop"}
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

import skills

HOST = "127.0.0.1"
PORT = int(os.getenv("ZEN_BRIDGE_PORT", "47800"))
HERE = os.path.dirname(os.path.abspath(__file__))
UNITY_APP = os.getenv("ZEN_UNITY_APP", os.path.join(HERE, "unity", "Build", "Zen.exe"))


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
    def send(self, kind, data=None, **extra):
        msg = {"type": kind, **({"data": data} if data is not None else {}), **extra}
        if kind in ("you", "zen", "tool"):
            msg["at"] = datetime.datetime.now().strftime("%H:%M")
        line = (json.dumps(msg, ensure_ascii=False, default=str) + "\n").encode("utf-8")
        with self.lock:
            if kind in ("state", "stats", "tasks", "reminders", "weather"):
                self.last[kind] = line
            elif kind in ("you", "zen", "tool"):
                self.history.append(json.dumps({**msg, "replay": True}, ensure_ascii=False, default=str).encode("utf-8") + b"\n")
            for c in list(self.clients):
                try:
                    c.sendall(line)
                except OSError:
                    self.clients.remove(c)

    def ui(self, kind, data):
        """Zen's HUD callback."""
        self.send(kind, data)

    # ---- receiving ----------------------------------------------------------------
    def _accept_loop(self):
        while True:
            conn, _ = self.server.accept()
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            with self.lock:
                self.clients.append(conn)
                for line in [*self.history, *self.last.values()]:  # bring the new screen up to date at once
                    conn.sendall(line)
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
                    self.handle(line)
        except OSError:
            pass
        with self.lock:
            if conn in self.clients:
                self.clients.remove(conn)

    def handle(self, line):
        try:
            msg = json.loads(line.decode("utf-8-sig"))
        except ValueError:
            return
        if msg.get("type") == "command" and str(msg.get("text", "")).strip():
            self.inbox.put(str(msg["text"]).strip())
        elif msg.get("type") == "quit":  # the window was closed: close Zen too
            os._exit(0)
        elif msg.get("type") == "stop" and self.zen:
            self.zen.stop_requested.set()
            if self.zen.voice:
                self.zen.voice.stop()

    # ---- live panels --------------------------------------------------------------
    def _stats_loop(self):
        import psutil
        last_net, last_t = psutil.net_io_counters(), time.time()
        while True:
            time.sleep(1)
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

    def _panels_loop(self):
        import datetime
        while True:
            try:
                tasks = [t["task"] for t in skills._load_json("todo.json", [])][:8]
                upcoming = sorted(skills._timers, key=lambda e: e["due"])[:6]
                reminders = [{"time": f"{e['due']:%I:%M %p}".lstrip("0"), "label": e["label"]} for e in upcoming]
                week = skills._focus_minutes(datetime.date.today() - datetime.timedelta(days=6))
                self.send("tasks", tasks)
                self.send("reminders", reminders, focus_week=skills._span(week * 60) if week else "")
            except Exception:
                pass
            time.sleep(2)

    def _weather_loop(self):
        while True:
            self.send("weather", skills.as_text(skills.run("weather")))
            time.sleep(20 * 60)

    def _hide_for_screenshot(self):
        self.send("hide")
        time.sleep(0.4)  # let the window get out of the way

    # ---- run ------------------------------------------------------------------------
    def start_background(self):
        threading.Thread(target=self._accept_loop, daemon=True, name="bridge").start()
        for loop in (self._stats_loop, self._panels_loop, self._weather_loop):
            threading.Thread(target=loop, daemon=True).start()
        skills.screen_hooks.update(hide=self._hide_for_screenshot, show=lambda: self.send("show"))

    def run_zen(self, **options):
        import zen
        self.send("state", "starting")
        self.zen = zen.Zen(**options, inbox=self.inbox, ui=self.ui)
        self.zen.run()
        self.send("quit")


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
