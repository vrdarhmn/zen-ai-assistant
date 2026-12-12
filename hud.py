"""Jarvis's HUD: an animated desktop window around the voice assistant.

The arc reactor in the middle shows what Jarvis is doing (asleep, listening,
thinking, speaking). Around it: the conversation, a box to type commands,
the clock and weather, live system stats, your tasks, reminders and focus time.

Built with tkinter (part of Python), so there's nothing extra to install.
Jarvis itself runs on a background thread and sends events here through a queue.
"""

import math
import queue
import threading
import time
import tkinter as tk

import skills

BG = "#05080f"
PANEL = "#0a1220"
LINE = "#12304a"
TEXT = "#cfe8ff"
DIM = "#5b7a99"
CYAN = "#00d8ff"
AMBER = "#ffb020"
GREEN = "#3ddc97"
RED = "#ff5470"
STATES = {  # colour, label, spin speed, glow
    "starting": (DIM, "Starting…", 2.0, 0.3),
    "sleeping": (DIM, "Say “Hey Jarvis”", 0.4, 0.25),
    "idle": (CYAN, "Ready", 0.8, 0.45),
    "listening": (CYAN, "Listening…", 3.0, 1.0),
    "thinking": (AMBER, "Thinking…", 5.0, 0.8),
    "speaking": (CYAN, "Speaking…", 1.6, 0.9),
}


def _font(size, weight="normal"):
    return ("Bahnschrift", size, weight)


def _mix(c1, c2, t):
    """Blend two #rrggbb colours (t=0 -> c1, t=1 -> c2)."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


class Reactor:
    """The animated arc-reactor ring."""

    def __init__(self, canvas, cx, cy):
        self.c, self.cx, self.cy = canvas, cx, cy
        self.angle = 0.0
        self.state = "starting"
        c = canvas
        self.glow = [c.create_oval(0, 0, 0, 0, outline="", fill=BG) for _ in range(6)]
        self.ring = c.create_oval(cx - 185, cy - 185, cx + 185, cy + 185, outline=LINE, width=2)
        self.ticks = []
        for i in range(72):
            a = math.radians(i * 5)
            r1, r2 = (150, 162) if i % 6 == 0 else (154, 160)
            self.ticks.append(c.create_line(cx + r1 * math.cos(a), cy + r1 * math.sin(a),
                                            cx + r2 * math.cos(a), cy + r2 * math.sin(a), fill=LINE, width=2))
        self.outer = [c.create_arc(cx - 172, cy - 172, cx + 172, cy + 172, style="arc", width=7, outline=CYAN)
                      for _ in range(3)]
        self.inner = [c.create_arc(cx - 132, cy - 132, cx + 132, cy + 132, style="arc", width=3, outline=CYAN)
                      for _ in range(6)]
        self.core = c.create_oval(0, 0, 0, 0, outline=CYAN, width=3)
        self.title = c.create_text(cx, cy - 6, text="J.A.R.V.I.S", fill=TEXT, font=_font(22, "bold"))
        self.label = c.create_text(cx, cy + 24, text="", fill=DIM, font=_font(11))

    def tick(self, t):
        color, label, speed, glow = STATES.get(self.state, STATES["idle"])
        self.angle = (self.angle + speed * 2) % 360
        c, cx, cy = self.c, self.cx, self.cy
        pulse = 0.5 + 0.5 * math.sin(t * (9 if self.state == "speaking" else 3))
        for i, arc in enumerate(self.outer):
            c.itemconfig(arc, start=self.angle + i * 120, extent=70, outline=color)
        for i, arc in enumerate(self.inner):
            c.itemconfig(arc, start=-self.angle * 1.4 + i * 60, extent=28, outline=_mix(BG, color, 0.7))
        r = 92 + (8 * pulse if self.state in ("speaking", "listening") else 3 * pulse)
        c.coords(self.core, cx - r, cy - r, cx + r, cy + r)
        c.itemconfig(self.core, outline=color)
        strength = glow * (0.6 + 0.4 * pulse)
        for i, g in enumerate(self.glow):  # soft glow: rings fading to the background
            gr = r - 4 - i * 14
            c.coords(g, cx - gr, cy - gr, cx + gr, cy + gr)
            c.itemconfig(g, fill=_mix(BG, color, strength * (0.06 + i * 0.035)))
        for i, tk_ in enumerate(self.ticks):
            lit = (i * 5 - self.angle) % 360 < 40
            c.itemconfig(tk_, fill=color if lit else LINE)
        c.itemconfig(self.label, text=label, fill=color)


class HUD:
    def __init__(self, root, text_mode=False, mute=False, wake_word=True):
        self.root = root
        self.events = queue.Queue()
        root.title("J.A.R.V.I.S")
        root.configure(bg=BG)
        root.geometry("1280x740")
        root.minsize(1100, 660)
        self._build()
        skills.screen_hooks.update(hide=self._hide_for_screenshot, show=lambda: self.events.put(("show", None)))

        self.inbox = queue.Queue()  # typed commands, accepted even while Jarvis is starting up
        self.jarvis = None
        options = dict(text_mode=text_mode, mute=mute, wake_word=wake_word)
        threading.Thread(target=self._run_jarvis, args=(options,), daemon=True, name="jarvis").start()
        threading.Thread(target=self._weather_loop, daemon=True, name="weather").start()
        self.t0 = time.perf_counter()
        self._animate()
        self._pump()
        self._refresh_panels()

    # ---- layout -------------------------------------------------------------------
    def _panel(self, parent, title):
        frame = tk.Frame(parent, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        tk.Label(frame, text=title.upper(), bg=PANEL, fg=DIM, font=_font(9, "bold"), anchor="w").pack(fill="x", padx=12, pady=(8, 2))
        return frame

    def _build(self):
        root = self.root
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)

        # left: reactor + system stats
        left = tk.Frame(root, bg=BG)
        left.grid(row=0, column=0, sticky="ns", padx=(16, 8), pady=16)
        self.canvas = tk.Canvas(left, width=400, height=400, bg=BG, highlightthickness=0)
        self.canvas.pack()
        self.reactor = Reactor(self.canvas, 200, 200)
        stats = self._panel(left, "System")
        stats.pack(fill="x", pady=(12, 0))
        self.bars = {}
        for name in ("CPU", "Memory", "Battery"):
            row = tk.Frame(stats, bg=PANEL)
            row.pack(fill="x", padx=12, pady=3)
            tk.Label(row, text=name, bg=PANEL, fg=TEXT, font=_font(10), width=8, anchor="w").pack(side="left")
            bar = tk.Canvas(row, height=10, bg="#0d1b2c", highlightthickness=0)
            bar.pack(side="left", fill="x", expand=True, padx=6)
            val = tk.Label(row, text="--", bg=PANEL, fg=DIM, font=_font(10), width=5, anchor="e")
            val.pack(side="right")
            self.bars[name] = (bar, val)
        tk.Frame(stats, bg=PANEL, height=6).pack()

        # middle: conversation + input
        mid = tk.Frame(root, bg=BG)
        mid.grid(row=0, column=1, sticky="nsew", padx=8, pady=16)
        mid.rowconfigure(0, weight=1)
        mid.columnconfigure(0, weight=1)
        convo = self._panel(mid, "Conversation")
        convo.grid(row=0, column=0, sticky="nsew")
        self.log = tk.Text(convo, bg=PANEL, fg=TEXT, font=("Segoe UI", 11), wrap="word", bd=0,
                           padx=14, pady=8, insertbackground=CYAN, state="disabled", spacing3=6)
        self.log.pack(fill="both", expand=True, padx=2, pady=(0, 6))
        self.log.tag_config("you_name", foreground=GREEN, font=("Segoe UI", 10, "bold"))
        self.log.tag_config("jarvis_name", foreground=CYAN, font=("Segoe UI", 10, "bold"))
        self.log.tag_config("tool", foreground=AMBER, font=("Consolas", 9))
        bar = tk.Frame(mid, bg=BG)
        bar.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        bar.columnconfigure(0, weight=1)
        self.entry = tk.Entry(bar, bg=PANEL, fg=TEXT, insertbackground=CYAN, font=("Segoe UI", 12), bd=0,
                              highlightthickness=1, highlightbackground=LINE, highlightcolor=CYAN)
        self.entry.grid(row=0, column=0, sticky="ew", ipady=9)
        self.entry.insert(0, "")
        self.entry.bind("<Return>", self._send)
        self.entry.focus_set()
        for i, (label, cmd, color) in enumerate([("Send", self._send, CYAN), ("Stop", self._stop, RED)]):
            tk.Button(bar, text=label, command=cmd, bg=PANEL, fg=color, activebackground=LINE, activeforeground=color,
                      font=_font(11, "bold"), bd=0, padx=18, cursor="hand2").grid(row=0, column=i + 1, padx=(8, 0), ipady=6)

        # right: clock, weather, tasks, reminders
        right = tk.Frame(root, bg=BG, width=300)
        right.grid(row=0, column=2, sticky="ns", padx=(8, 16), pady=16)
        clock = self._panel(right, "Now")
        clock.pack(fill="x")
        self.clock = tk.Label(clock, text="", bg=PANEL, fg=TEXT, font=_font(30, "bold"), anchor="w")
        self.clock.pack(fill="x", padx=12)
        self.date = tk.Label(clock, text="", bg=PANEL, fg=DIM, font=_font(11), anchor="w")
        self.date.pack(fill="x", padx=12)
        self.weather = tk.Label(clock, text="Checking the weather…", bg=PANEL, fg=TEXT, font=_font(10),
                                anchor="w", justify="left", wraplength=260)
        self.weather.pack(fill="x", padx=12, pady=(6, 10))
        self.tasks = self._list_panel(right, "To-do")
        self.reminders = self._list_panel(right, "Reminders & focus")
        hint = ("Try: “good morning” · “study mode” · “what's on my screen?” "
                "· “remind me in 10 minutes to stretch”")
        tk.Label(right, text=hint, bg=BG, fg=DIM, font=_font(9), wraplength=270, justify="left").pack(fill="x", pady=(10, 0))

    def _list_panel(self, parent, title):
        frame = self._panel(parent, title)
        frame.pack(fill="x", pady=(12, 0))
        label = tk.Label(frame, text="", bg=PANEL, fg=TEXT, font=("Segoe UI", 10), anchor="w", justify="left", wraplength=260)
        label.pack(fill="x", padx=12, pady=(0, 10))
        return label

    # ---- conversation -----------------------------------------------------------
    def _write(self, who, text):
        self.log.configure(state="normal")
        if who == "tool":
            self.log.insert("end", f"   ⚙ {text}\n", "tool")
        else:
            self.log.insert("end", ("YOU" if who == "you" else "JARVIS") + "\n", f"{who}_name")
            self.log.insert("end", text + "\n")
        self.log.configure(state="disabled")
        self.log.see("end")

    def _send(self, _event=None):
        text = self.entry.get().strip()
        if text:
            self.entry.delete(0, "end")
            self.inbox.put(text)

    def _stop(self):
        if self.jarvis:
            self.jarvis.stop_requested.set()
            if self.jarvis.voice:
                self.jarvis.voice.stop()

    # ---- background threads -------------------------------------------------------
    def _run_jarvis(self, options):
        try:
            import jarvis  # microphone, wake word and voice set up here, off the UI thread
            self.jarvis = jarvis.Jarvis(**options, inbox=self.inbox,
                                        ui=lambda kind, data: self.events.put((kind, data)))
            self.jarvis.run()
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.events.put(("jarvis", f"I crashed: {e}"))
        self.events.put(("quit", None))

    def _weather_loop(self):
        while True:
            self.events.put(("weather", skills.as_text(skills.run("weather"))))
            time.sleep(20 * 60)

    def _hide_for_screenshot(self):
        done = threading.Event()
        self.events.put(("hide", done))
        done.wait(2)

    # ---- UI loop ----------------------------------------------------------------------
    def _pump(self):
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == "state":
                    self.reactor.state = data
                elif kind in ("you", "jarvis"):
                    self._write(kind, data)
                elif kind == "tool":
                    self._write("tool", data.replace("_", " "))
                elif kind == "weather":
                    self.weather.config(text=data)
                elif kind == "hide":
                    self.root.withdraw()
                    self.root.after(300, data.set)
                elif kind == "show":
                    self.root.deiconify()
                elif kind == "quit":
                    self.root.after(400, self.root.destroy)
        except queue.Empty:
            pass
        self.root.after(40, self._pump)

    def _animate(self):
        self.reactor.tick(time.perf_counter() - self.t0)
        self.root.after(33, self._animate)

    def _refresh_panels(self):
        import datetime
        now = datetime.datetime.now()
        self.clock.config(text=now.strftime("%I:%M").lstrip("0") + now.strftime(" %p"))
        self.date.config(text=now.strftime("%A, %d %B %Y"))
        try:
            import psutil
            battery = psutil.sensors_battery()
            values = {"CPU": psutil.cpu_percent(), "Memory": psutil.virtual_memory().percent,
                      "Battery": battery.percent if battery else None}
            for name, (bar, label) in self.bars.items():
                v = values[name]
                bar.delete("all")
                if v is None:
                    label.config(text="n/a")
                    continue
                color = RED if (v > 85 and name != "Battery") or (name == "Battery" and v < 20) else CYAN
                bar.create_rectangle(0, 0, bar.winfo_width() * v / 100, 10, fill=color, width=0)
                label.config(text=f"{v:.0f}%")
        except Exception:
            pass
        tasks = skills._load_json("todo.json", [])
        self.tasks.config(text="\n".join(f"○ {t['task']}" for t in tasks[:6]) or "Nothing to do — nice!")
        upcoming = sorted(skills._timers, key=lambda e: e["due"])[:5]
        lines = [f"⏰ {e['due']:%I:%M %p}  {e['label']}".replace(" 0", " ") for e in upcoming]
        week = skills._focus_minutes(datetime.date.today() - datetime.timedelta(days=6))
        if week:
            lines.append(f"◎ Focused {skills._span(week * 60)} this week")
        self.reminders.config(text="\n".join(lines) or "No reminders")
        self.root.after(2000, self._refresh_panels)


def run(text_mode=False, mute=False, wake_word=True):
    root = tk.Tk()
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)  # crisp text on high-DPI screens
    except Exception:
        pass
    HUD(root, text_mode=text_mode, mute=mute, wake_word=wake_word)
    root.protocol("WM_DELETE_WINDOW", lambda: (root.destroy()))
    root.mainloop()
    import os
    os._exit(0)  # stop the microphone and voice threads too


if __name__ == "__main__":
    run()
