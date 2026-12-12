using System;
using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Zen
{
    /// <summary>
    /// The screen around the core, built entirely in code:
    ///   left   - system telemetry (CPU, memory, battery, disk, network, CPU history), weather, quick actions
    ///   right  - clock and date, to-do list, reminders and focus time
    ///   bottom - the conversation and a command bar
    ///   top    - the Z.E.N. title and the core-link status
    /// </summary>
    public class Hud : MonoBehaviour
    {
        public event Action<string> Command;
        public event Action Stop;

        const float RefW = 1920, RefH = 1080, Side = 410, Margin = 34;

        RectTransform root;
        Text stateLabel, stateSub, linkLabel, clock, clockSeconds, date, weather, tasks, reminders, netLabel, uptime;
        Image linkDot, stateLine;
        readonly Dictionary<string, Meter> meters = new Dictionary<string, Meter>();
        Image[] history;
        readonly float[] cpuHistory = new float[56];
        RectTransform log;
        ScrollRect scroll;
        InputField input;
        readonly List<CanvasGroup> intro = new List<CanvasGroup>();
        Color mood = ZenStyle.Cyan;
        string state = "offline";
        bool linked;
        float startTime;
        public bool Typing { get; private set; }

        class Meter
        {
            public Image[] cells;
            public Text label, value;
            public float shown, target = -1;
        }

        // ---- building ------------------------------------------------------------------
        public void Build()
        {
            startTime = Time.time;
            var canvasGo = new GameObject("HUD", typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster));
            canvasGo.transform.SetParent(transform, false);
            var canvas = canvasGo.GetComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            canvas.pixelPerfect = false;
            var scaler = canvasGo.GetComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(RefW, RefH);
            scaler.matchWidthOrHeight = 0.5f;
            root = (RectTransform)canvasGo.transform;

            if (FindAnyObjectByType<EventSystem>() == null)
                new GameObject("EventSystem", typeof(EventSystem), typeof(StandaloneInputModule)).transform.SetParent(transform, false);

            BuildOverlay();
            BuildTopBar();
            BuildLeft();
            BuildRight();
            BuildConversation();
            BuildStateReadout();
        }

        void BuildOverlay()
        {
            var vignette = Raw("Vignette", root, ZenStyle.Vignette, Color.white);
            Stretch(vignette.rectTransform);
            vignette.raycastTarget = false;
            var scan = Raw("Scanlines", root, ZenStyle.Scanlines, Color.white.WithAlpha(0.55f));
            Stretch(scan.rectTransform);
            scan.raycastTarget = false;
            scan.uvRect = new Rect(0, 0, 1, RefH / 3f);
        }

        void BuildTopBar()
        {
            var bar = Rect("TopBar", root);
            Place(bar, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), new Vector2(0, 0), new Vector2(0, 78));
            Group(bar, 0f);

            var title = Label(bar, "Z.E.N.", 34, Color.white, TextAnchor.MiddleLeft, FontStyle.Bold);
            Place(title.rectTransform, new Vector2(0, 0), new Vector2(0, 1), new Vector2(0, 0.5f), new Vector2(Margin, 4), new Vector2(150, 0));
            var sub = Label(bar, "ZERO-EFFORT NAVIGATOR", 14, ZenStyle.Dim, TextAnchor.MiddleLeft);
            Place(sub.rectTransform, new Vector2(0, 0), new Vector2(0, 1), new Vector2(0, 0.5f), new Vector2(Margin + 128, 2), new Vector2(320, 0));

            var line = Img("Rule", bar, ZenStyle.PanelEdge);
            Place(line.rectTransform, new Vector2(0, 0), new Vector2(1, 0), new Vector2(0.5f, 0), new Vector2(0, 0), new Vector2(-Margin * 2, 1));
            var accent = Img("Accent", bar, ZenStyle.Cyan.WithAlpha(0.8f));
            Place(accent.rectTransform, new Vector2(0, 0), new Vector2(0, 0), new Vector2(0, 0.5f), new Vector2(Margin, 0), new Vector2(120, 3));

            linkDot = Img("LinkDot", bar, ZenStyle.Red);
            Place(linkDot.rectTransform, new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(-Margin - 236, 2), new Vector2(10, 10));
            linkLabel = Label(bar, "CORE LINK  OFFLINE", 15, ZenStyle.Dim, TextAnchor.MiddleLeft);
            Place(linkLabel.rectTransform, new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(0, 0.5f), new Vector2(-Margin - 218, 2), new Vector2(230, 30));
            uptime = Label(bar, "", 13, ZenStyle.Dim, TextAnchor.MiddleRight);
            Place(uptime.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, 2), new Vector2(520, 30));
        }

        void BuildLeft()
        {
            var col = Column("Left", 0);
            var sys = Panel(col, "01", "SYSTEM TELEMETRY", 0, 392, 0.1f);
            float y = -52;
            foreach (var name in new[] { "CPU", "MEMORY", "BATTERY", "DISK" })
            {
                meters[name] = MeterRow(sys, name, y);
                y -= 44;
            }
            var graphLabel = Label(sys, "CPU · LAST MINUTE", 12, ZenStyle.Dim, TextAnchor.UpperLeft);
            Place(graphLabel.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(22, y - 4), new Vector2(-44, 18));
            var graph = Rect("History", sys);
            Place(graph, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(22, y - 26), new Vector2(-44, 84));
            var floor = Img("Base", graph, ZenStyle.PanelEdge);
            Place(floor.rectTransform, new Vector2(0, 0), new Vector2(1, 0), new Vector2(0.5f, 0), Vector2.zero, new Vector2(0, 1));
            history = new Image[cpuHistory.Length];
            for (int i = 0; i < history.Length; i++)
            {
                var b = Img("Bar", graph, ZenStyle.Cyan);
                float w = 1f / history.Length;
                b.rectTransform.anchorMin = new Vector2(i * w, 0);
                b.rectTransform.anchorMax = new Vector2((i + 0.8f) * w, 0);
                b.rectTransform.pivot = new Vector2(0, 0);
                b.rectTransform.sizeDelta = new Vector2(0, 1);
                b.rectTransform.anchoredPosition = new Vector2(0, 1);
                history[i] = b;
            }
            netLabel = Label(sys, "NETWORK  ·  waiting for data", 13, ZenStyle.Dim, TextAnchor.UpperLeft);
            Place(netLabel.rectTransform, new Vector2(0, 0), new Vector2(1, 0), new Vector2(0, 0), new Vector2(22, 12), new Vector2(-44, 20));

            var atmo = Panel(col, "02", "ATMOSPHERE", -414, 190, 0.2f);
            weather = Body(atmo, "Scanning local weather…", 17);

            var quick = Panel(col, "03", "QUICK COMMANDS", -626, 320, 0.3f);
            string[] commands = { "Good morning", "Study mode", "What's on my screen?", "Weather", "Tell me a joke", "My to-do list", "Battery status", "Latest news" };
            for (int i = 0; i < commands.Length; i++)
            {
                int r = i / 2, c = i % 2;
                var chip = Button(quick, commands[i], ZenStyle.Cyan, 14);
                var rt = (RectTransform)chip.transform;
                rt.anchorMin = rt.anchorMax = new Vector2(c * 0.5f, 1);
                rt.pivot = new Vector2(0, 1);
                rt.anchoredPosition = new Vector2(c == 0 ? 20 : 6, -56 - r * 62);
                rt.sizeDelta = new Vector2((Side - 52) / 2f, 48);
                string cmd = commands[i];
                chip.onClick.AddListener(() => Command?.Invoke(cmd));
            }
        }

        void BuildRight()
        {
            var col = Column("Right", 1);
            var chrono = Panel(col, "04", "CHRONO", 0, 176, 0.15f);
            clock = Label(chrono, "--:--", 66, Color.white, TextAnchor.UpperLeft, FontStyle.Bold);
            Place(clock.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(20, -44), new Vector2(-40, 80));
            clockSeconds = Label(chrono, "", 22, ZenStyle.Cyan, TextAnchor.UpperRight);
            Place(clockSeconds.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(20, -56), new Vector2(-44, 40));
            date = Label(chrono, "", 17, ZenStyle.Dim, TextAnchor.UpperLeft);
            Place(date.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(22, -128), new Vector2(-44, 28));

            var todo = Panel(col, "05", "TO-DO", -198, 380, 0.25f);
            tasks = Body(todo, "", 17);
            var rem = Panel(col, "06", "REMINDERS · FOCUS", -600, 346, 0.35f);
            reminders = Body(rem, "", 17);
        }

        void BuildConversation()
        {
            var panel = Rect("Conversation", root);
            Place(panel, new Vector2(0, 0), new Vector2(1, 0), new Vector2(0.5f, 0), new Vector2(0, Margin + 70), new Vector2(-(Side + Margin * 2) * 2, 318));
            Group(panel, 0.4f);
            Frame(panel, "07", "TRANSMISSION LOG");

            var view = Rect("Viewport", panel);
            Place(view, Vector2.zero, Vector2.one, new Vector2(0.5f, 0.5f), new Vector2(0, -16), new Vector2(-36, -70));
            view.gameObject.AddComponent<RectMask2D>();
            log = Rect("Log", view);
            log.anchorMin = new Vector2(0, 1);
            log.anchorMax = new Vector2(1, 1);
            log.pivot = new Vector2(0.5f, 1);
            log.sizeDelta = Vector2.zero;
            var layout = log.gameObject.AddComponent<VerticalLayoutGroup>();
            layout.childControlHeight = true;
            layout.childControlWidth = true;
            layout.childForceExpandHeight = false;
            layout.spacing = 12;
            layout.padding = new RectOffset(4, 10, 4, 8);
            log.gameObject.AddComponent<ContentSizeFitter>().verticalFit = ContentSizeFitter.FitMode.PreferredSize;
            scroll = panel.gameObject.AddComponent<ScrollRect>();
            scroll.viewport = view;
            scroll.content = log;
            scroll.horizontal = false;
            scroll.movementType = ScrollRect.MovementType.Clamped;
            scroll.scrollSensitivity = 28;

            // command bar
            var bar = Rect("CommandBar", root);
            Place(bar, new Vector2(0, 0), new Vector2(1, 0), new Vector2(0.5f, 0), new Vector2(0, Margin), new Vector2(-(Side + Margin * 2) * 2, 56));
            Group(bar, 0.5f);
            var field = Img("Field", bar, ZenStyle.Panel);
            Place(field.rectTransform, new Vector2(0, 0), new Vector2(1, 1), new Vector2(0, 0.5f), Vector2.zero, new Vector2(-250, 0));
            Outline(field.rectTransform, ZenStyle.PanelEdge);
            var prompt = Label(field.rectTransform, "›", 30, ZenStyle.Cyan, TextAnchor.MiddleLeft, FontStyle.Bold);
            Place(prompt.rectTransform, new Vector2(0, 0), new Vector2(0, 1), new Vector2(0, 0.5f), new Vector2(18, 2), new Vector2(30, 0));
            var text = Label(field.rectTransform, "", 20, ZenStyle.Text, TextAnchor.MiddleLeft);
            text.supportRichText = false;
            Place(text.rectTransform, Vector2.zero, Vector2.one, new Vector2(0, 0.5f), new Vector2(50, 0), new Vector2(-70, 0));
            var placeholder = Label(field.rectTransform, "Type a command, or just say “Hey Zen”…", 20, ZenStyle.Dim, TextAnchor.MiddleLeft, FontStyle.Italic);
            Place(placeholder.rectTransform, Vector2.zero, Vector2.one, new Vector2(0, 0.5f), new Vector2(50, 0), new Vector2(-70, 0));
            input = field.gameObject.AddComponent<InputField>();
            input.textComponent = text;
            input.placeholder = placeholder;
            input.lineType = InputField.LineType.SingleLine;
            input.customCaretColor = true;
            input.caretColor = ZenStyle.Cyan;
            input.caretWidth = 2;
            input.selectionColor = ZenStyle.Cyan.WithAlpha(0.3f);
            input.onSubmit.AddListener(Submit);

            var send = Button(bar, "SEND", ZenStyle.Cyan, 16);
            var sr = (RectTransform)send.transform;
            Place(sr, new Vector2(1, 0), new Vector2(1, 1), new Vector2(1, 0.5f), new Vector2(-122, 0), new Vector2(116, 0));
            send.onClick.AddListener(() => Submit(input.text));
            var stop = Button(bar, "STOP", ZenStyle.Red, 16);
            Place((RectTransform)stop.transform, new Vector2(1, 0), new Vector2(1, 1), new Vector2(1, 0.5f), Vector2.zero, new Vector2(110, 0));
            stop.onClick.AddListener(() => Stop?.Invoke());
        }

        void BuildStateReadout()
        {
            var box = Rect("State", root);
            Place(box, new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, Margin + 70 + 318 + 14), new Vector2(700, 60));
            Group(box, 0.2f);
            stateLabel = Label(box, "", 24, ZenStyle.Cyan, TextAnchor.UpperCenter, FontStyle.Bold);
            Place(stateLabel.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), Vector2.zero, new Vector2(0, 34));
            stateSub = Label(box, "", 14, ZenStyle.Dim, TextAnchor.UpperCenter);
            Place(stateSub.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), new Vector2(0, -34), new Vector2(0, 22));
            stateLine = Img("Line", box, ZenStyle.Cyan);
            Place(stateLine.rectTransform, new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), Vector2.zero, new Vector2(160, 2));
        }

        // ---- public updates -----------------------------------------------------------------
        public void SetState(string s)
        {
            state = s;
        }

        public void SetLinked(bool on)
        {
            linked = on;
            linkDot.color = on ? ZenStyle.Green : ZenStyle.Red;
            linkLabel.text = on ? "CORE LINK  ONLINE" : "CORE LINK  OFFLINE";
            linkLabel.color = on ? ZenStyle.Text : ZenStyle.Red;
        }

        public void AddMessage(string who, string text, string at = null, bool instant = false)
        {
            if (string.IsNullOrEmpty(text)) return;
            var entry = Rect("Entry", log);
            var v = entry.gameObject.AddComponent<VerticalLayoutGroup>();
            v.childControlHeight = v.childControlWidth = true;
            v.childForceExpandHeight = false;
            v.spacing = 2;

            if (who == "tool")
            {
                var t = Label(entry, "  › running " + text.Replace('_', ' '), 14, ZenStyle.Amber, TextAnchor.UpperLeft);
                t.font = ZenStyle.MonoFont;
            }
            else
            {
                bool you = who == "you";
                var name = Label(entry, (you ? "YOU" : "ZEN") + "  ·  " + (at ?? DateTime.Now.ToString("HH:mm")), 13,
                                 you ? ZenStyle.Green : ZenStyle.Cyan, TextAnchor.UpperLeft, FontStyle.Bold);
                name.horizontalOverflow = HorizontalWrapMode.Overflow;
                var body = Label(entry, you || instant ? text : "", 19, you ? ZenStyle.Text.WithAlpha(0.85f) : ZenStyle.Text, TextAnchor.UpperLeft);
                body.horizontalOverflow = HorizontalWrapMode.Wrap;
                if (!you && !instant) StartCoroutine(TypeOut(body, text));
            }
            while (log.childCount > 60) DestroyImmediate(log.GetChild(0).gameObject);
            StartCoroutine(ScrollToEnd());
        }

        IEnumerator TypeOut(Text body, string text)
        {
            Typing = true;
            float shown = 0;
            while (shown < text.Length && body != null)
            {
                shown += Time.deltaTime * Mathf.Max(70, text.Length * 0.9f);   // long replies type faster
                body.text = text.Substring(0, Mathf.Min(text.Length, (int)shown));
                if (scroll.verticalNormalizedPosition < 0.05f) scroll.verticalNormalizedPosition = 0;
                yield return null;
            }
            if (body != null) body.text = text;
            Typing = false;
            StartCoroutine(ScrollToEnd());
        }

        IEnumerator ScrollToEnd()
        {
            yield return null;
            Canvas.ForceUpdateCanvases();
            scroll.verticalNormalizedPosition = 0;
        }

        public void SetStats(Dictionary<string, object> d)
        {
            SetMeter("CPU", (float)d.Num("cpu", -1));
            SetMeter("MEMORY", (float)d.Num("memory", -1));
            SetMeter("BATTERY", (float)d.Num("battery", -1));
            meters["BATTERY"].label.text = d.Bool("charging") ? "CHARGING" : "BATTERY";
            SetMeter("DISK", (float)d.Num("disk", -1));
            Array.Copy(cpuHistory, 1, cpuHistory, 0, cpuHistory.Length - 1);
            cpuHistory[cpuHistory.Length - 1] = Mathf.Clamp((float)d.Num("cpu", 0), 0, 100);
            netLabel.text = $"NETWORK   UP {Rate(d.Num("net_up"))}   ·   DOWN {Rate(d.Num("net_down"))}";
        }

        static string Rate(double kbPerSecond) =>
            kbPerSecond >= 1024 ? $"{kbPerSecond / 1024:0.0} MB/s" : $"{kbPerSecond:0} KB/s";

        void SetMeter(string name, float value)
        {
            if (!meters.TryGetValue(name, out var m)) return;
            m.target = value;
            m.value.text = value < 0 ? "N/A" : $"{value:0}%";
        }

        public void SetTasks(List<object> list)
        {
            if (list == null || list.Count == 0) { tasks.text = "<color=#5f7d9c>All clear. Nothing on the list.</color>"; return; }
            var lines = new List<string>();
            for (int i = 0; i < list.Count && i < 8; i++)
                lines.Add($"<color=#00d8ff>{i + 1:00}</color>   {list[i]}");
            tasks.text = string.Join("\n", lines);
        }

        public void SetReminders(List<object> list, string focusWeek)
        {
            var lines = new List<string>();
            if (list != null)
                foreach (var item in list)
                    if (item is Dictionary<string, object> r)
                        lines.Add($"<color=#ffb020>{r.Str("time")}</color>   {r.Str("label")}");
            if (!string.IsNullOrEmpty(focusWeek))
                lines.Add($"\n<color=#3dffc8>FOCUSED THIS WEEK</color>   {focusWeek}");
            reminders.text = lines.Count > 0 ? string.Join("\n", lines) : "<color=#5f7d9c>No reminders set.</color>";
        }

        public void SetWeather(string text) => weather.text = text;

        public void FocusInput()
        {
            if (input != null) input.ActivateInputField();
        }

        void Submit(string text)
        {
            text = (text ?? "").Trim();
            if (text.Length == 0) return;
            input.text = "";
            Command?.Invoke(text);
            FocusInput();
        }

        // ---- animation ------------------------------------------------------------------------
        void Update()
        {
            float dt = Time.deltaTime;
            var now = DateTime.Now;
            clock.text = now.ToString("HH:mm");
            clockSeconds.text = now.ToString("ss") + "s";
            date.text = now.ToString("dddd, d MMMM yyyy").ToUpperInvariant();
            var up = TimeSpan.FromSeconds(Time.time - startTime);
            uptime.text = $"SESSION  {(int)up.TotalHours:00}:{up.Minutes:00}:{up.Seconds:00}   ·   LOCAL CORE 127.0.0.1";

            var m = ZenStyle.MoodFor(linked ? state : "offline");
            mood = Color.Lerp(mood, m.color, 1 - Mathf.Exp(-dt * 4));
            stateLabel.text = m.label;
            stateLabel.color = mood;
            stateSub.text = linked ? SubtitleFor(state) : "Starting Zen's core… make sure Python Zen is running";
            stateLine.color = mood.WithAlpha(0.7f);
            stateLine.rectTransform.sizeDelta = new Vector2(120 + 60 * Mathf.Sin(Time.time * 2.2f), 2);
            linkDot.color = (linked ? ZenStyle.Green : ZenStyle.Red).WithAlpha(0.55f + 0.45f * Mathf.Sin(Time.time * 4));

            foreach (var kv in meters) AnimateMeter(kv.Key, kv.Value, dt);
            for (int i = 0; i < history.Length; i++)
            {
                float v = cpuHistory[i];
                history[i].rectTransform.sizeDelta = new Vector2(0, Mathf.Max(1, v / 100f * 82));
                history[i].color = (v > 85 ? ZenStyle.Red : mood).WithAlpha(0.25f + 0.75f * i / history.Length);
            }

            for (int i = 0; i < intro.Count; i++)   // panels fade in one after another at start-up
                intro[i].alpha = Mathf.Clamp01((Time.time - startTime - (float)intro[i].GetComponent<IntroDelay>().Delay) * 2.5f);
        }

        static string SubtitleFor(string s)
        {
            switch (s)
            {
                case "sleeping": return "Listening offline for its name";
                case "listening": return "Go ahead, I'm listening";
                case "thinking": return "Working on it";
                case "speaking": return "Say “Zen” to interrupt";
                case "starting": return "Loading voice, ears and brain";
                default: return "Type below or say “Hey Zen”";
            }
        }

        void AnimateMeter(string name, Meter m, float dt)
        {
            if (m.target < 0) return;
            m.shown = Mathf.Lerp(m.shown, m.target, 1 - Mathf.Exp(-dt * 6));
            bool bad = name == "BATTERY" ? m.target < 20 : m.target > 85;
            var on = bad ? ZenStyle.Red : mood;
            int lit = Mathf.RoundToInt(m.shown / 100f * m.cells.Length);
            for (int i = 0; i < m.cells.Length; i++)
                m.cells[i].color = i < lit ? on.WithAlpha(0.45f + 0.55f * i / m.cells.Length) : ZenStyle.PanelEdge.WithAlpha(0.12f);
            m.value.color = bad ? ZenStyle.Red : ZenStyle.Text;
        }

        // ---- UI kit -----------------------------------------------------------------------------
        RectTransform Column(string name, int side)
        {
            var col = Rect(name, root);
            float x = side == 0 ? Margin : -Margin;
            col.anchorMin = new Vector2(side, 0);
            col.anchorMax = new Vector2(side, 1);
            col.pivot = new Vector2(side, 1);
            col.sizeDelta = new Vector2(Side, -(78 + 22 + Margin));
            col.anchoredPosition = new Vector2(x, -(78 + 22));
            return col;
        }

        RectTransform Panel(RectTransform col, string index, string title, float top, float height, float delay)
        {
            var p = Rect(title, col);
            Place(p, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), new Vector2(0, top), new Vector2(0, height));
            Group(p, delay);
            Frame(p, index, title);
            return p;
        }

        /// <summary>Panel background, glowing corner brackets and a header.</summary>
        void Frame(RectTransform p, string index, string title)
        {
            var bg = Img("Background", p, ZenStyle.Panel);
            Stretch(bg.rectTransform);
            Outline(p, ZenStyle.PanelEdge);
            const float L = 18, T = 2;
            var c = ZenStyle.Cyan.WithAlpha(0.9f);
            foreach (var corner in new[] { new Vector2(0, 0), new Vector2(1, 0), new Vector2(0, 1), new Vector2(1, 1) })
            {
                var h = Img("Corner", p, c);
                Place(h.rectTransform, corner, corner, corner, Vector2.zero, new Vector2(L, T));
                var v = Img("Corner", p, c);
                Place(v.rectTransform, corner, corner, corner, Vector2.zero, new Vector2(T, L));
            }
            var idx = Label(p, index, 13, ZenStyle.Cyan, TextAnchor.UpperLeft, FontStyle.Bold);
            Place(idx.rectTransform, new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(20, -16), new Vector2(30, 20));
            var head = Label(p, title, 14, ZenStyle.Dim, TextAnchor.UpperLeft, FontStyle.Bold);
            Place(head.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(50, -16), new Vector2(-70, 20));
            var rule = Img("HeaderRule", p, ZenStyle.PanelEdge);
            Place(rule.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), new Vector2(0, -40), new Vector2(-40, 1));
        }

        Text Body(RectTransform panel, string text, int size)
        {
            var t = Label(panel, text, size, ZenStyle.Text, TextAnchor.UpperLeft);
            t.horizontalOverflow = HorizontalWrapMode.Wrap;
            t.verticalOverflow = VerticalWrapMode.Truncate;
            t.lineSpacing = 1.15f;
            Place(t.rectTransform, Vector2.zero, Vector2.one, new Vector2(0, 1), new Vector2(22, -52), new Vector2(-44, -66));
            return t;
        }

        Meter MeterRow(RectTransform panel, string name, float y)
        {
            var label = Label(panel, name, 14, ZenStyle.Dim, TextAnchor.MiddleLeft, FontStyle.Bold);
            Place(label.rectTransform, new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(22, y), new Vector2(100, 30));
            var value = Label(panel, "--", 17, ZenStyle.Text, TextAnchor.MiddleRight, FontStyle.Bold);
            Place(value.rectTransform, new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-22, y), new Vector2(80, 30));
            var cells = new Image[24];
            var strip = Rect("Cells", panel);
            Place(strip, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(122, y - 9), new Vector2(-122 - 108, 12));
            for (int i = 0; i < cells.Length; i++)
            {
                var cell = Img("Cell", strip, ZenStyle.PanelEdge);
                float w = 1f / cells.Length;
                cell.rectTransform.anchorMin = new Vector2(i * w, 0);
                cell.rectTransform.anchorMax = new Vector2((i + 0.72f) * w, 1);
                cell.rectTransform.offsetMin = cell.rectTransform.offsetMax = Vector2.zero;
                cells[i] = cell;
            }
            return new Meter { cells = cells, label = label, value = value };
        }

        Button Button(RectTransform parent, string text, Color color, int size)
        {
            var img = Img(text, parent, color.WithAlpha(0.3f));
            Outline(img.rectTransform, color.WithAlpha(0.45f));
            var b = img.gameObject.AddComponent<Button>();
            var colors = b.colors;
            colors.normalColor = new Color(1, 1, 1, 0.3f);      // multiplies the image colour
            colors.highlightedColor = new Color(1, 1, 1, 0.75f);
            colors.pressedColor = Color.white;
            colors.selectedColor = new Color(1, 1, 1, 0.3f);
            colors.colorMultiplier = 1f;
            colors.fadeDuration = 0.08f;
            b.colors = colors;
            var t = Label(img.rectTransform, text.ToUpperInvariant(), size, color, TextAnchor.MiddleCenter, FontStyle.Bold);
            Stretch(t.rectTransform);
            t.raycastTarget = false;
            return b;
        }

        static void Outline(RectTransform target, Color c)
        {
            foreach (var (min, max, size) in new[]
            {
                (new Vector2(0, 0), new Vector2(1, 0), new Vector2(0, 1)),
                (new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1)),
                (new Vector2(0, 0), new Vector2(0, 1), new Vector2(1, 0)),
                (new Vector2(1, 0), new Vector2(1, 1), new Vector2(1, 0)),
            })
            {
                var line = Img("Edge", target, c);
                line.rectTransform.anchorMin = min;
                line.rectTransform.anchorMax = max;
                line.rectTransform.pivot = new Vector2(0.5f, 0.5f);
                line.rectTransform.anchoredPosition = Vector2.zero;
                line.rectTransform.sizeDelta = size;
                line.raycastTarget = false;
            }
        }

        void Group(RectTransform rt, float delay)
        {
            var g = rt.gameObject.AddComponent<CanvasGroup>();
            g.alpha = 0;
            rt.gameObject.AddComponent<IntroDelay>().Delay = delay;
            intro.Add(g);
        }

        static RectTransform Rect(string name, Transform parent)
        {
            var go = new GameObject(name, typeof(RectTransform));
            go.transform.SetParent(parent, false);
            return (RectTransform)go.transform;
        }

        static void Place(RectTransform rt, Vector2 min, Vector2 max, Vector2 pivot, Vector2 pos, Vector2 size)
        {
            rt.anchorMin = min;
            rt.anchorMax = max;
            rt.pivot = pivot;
            rt.anchoredPosition = pos;
            rt.sizeDelta = size;
        }

        static void Stretch(RectTransform rt)
        {
            rt.anchorMin = Vector2.zero;
            rt.anchorMax = Vector2.one;
            rt.offsetMin = rt.offsetMax = Vector2.zero;
        }

        static Image Img(string name, Transform parent, Color c)
        {
            var img = Rect(name, parent).gameObject.AddComponent<Image>();
            img.sprite = ZenStyle.WhiteSprite;
            img.color = c;
            return img;
        }

        static RawImage Raw(string name, Transform parent, Texture tex, Color c)
        {
            var img = Rect(name, parent).gameObject.AddComponent<RawImage>();
            img.texture = tex;
            img.color = c;
            return img;
        }

        static Text Label(Transform parent, string text, int size, Color color, TextAnchor anchor, FontStyle style = FontStyle.Normal)
        {
            var t = Rect("Text", parent).gameObject.AddComponent<Text>();
            t.font = ZenStyle.UiFont;
            t.text = text;
            t.fontSize = size;
            t.color = color;
            t.alignment = anchor;
            t.fontStyle = style;
            t.supportRichText = true;
            t.raycastTarget = false;
            t.horizontalOverflow = HorizontalWrapMode.Wrap;
            t.verticalOverflow = VerticalWrapMode.Overflow;
            return t;
        }
    }

    /// <summary>When a panel appears during the start-up animation.</summary>
    public class IntroDelay : MonoBehaviour
    {
        public float Delay;
    }
}
