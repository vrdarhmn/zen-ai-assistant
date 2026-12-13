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
    ///   left   - system telemetry (meters, CPU history, network), process monitor, quick commands
    ///   right  - clock, date and weather; to-do list (click a task to tick it off); reminders and focus
    ///   bottom - the conversation, command suggestions and the command bar (mic, send, stop)
    ///   top    - title, skills count, session time and core-link status
    /// plus a boot sequence, pop-up notifications and scanning lines on the panels.
    /// </summary>
    public class Hud : MonoBehaviour
    {
        public event Action<string> Command;
        public event Action Stop;
        public event Action Listen;
        public event Action<int> CompleteTask;   // 1 = first task
        public event Action Palace;              // the MEMORY PALACE button

        /// <summary>The HUD canvas, so other views can draw into it.</summary>
        public RectTransform Root => root;
        public bool InputFocused => input != null && input.isFocused;
        public GardenView Garden { get; private set; }
        public RectTransform Conversation { get; private set; }

        /// <summary>When the memory palace is open, the side panels fade back so the stars have the stage.</summary>
        public bool PalaceMode { get; set; }
        float palaceFade;
        readonly List<CanvasGroup> dimmable = new List<CanvasGroup>();
        Text moodLabel;
        CanvasGroup stateGroup;
        string moodName = "";
        float confidence = -1;

        const float RefW = 1920, RefH = 1080, Side = 410, Margin = 34, Top = 78;
        const float BootTime = 2.4f;

        RectTransform root;
        Text stateLabel, stateSub, linkLabel, skillsLabel, clock, clockSeconds, date, weather, reminders, netLabel, uptime;
        Image linkDot, stateLine;
        readonly Dictionary<string, Meter> meters = new Dictionary<string, Meter>();
        Image[] history;
        readonly float[] cpuHistory = new float[56];
        readonly List<ProcRow> procRows = new List<ProcRow>();
        readonly List<TaskRow> taskRows = new List<TaskRow>();
        Text tasksEmpty;
        RectTransform log;
        ScrollRect scroll;
        InputField input;
        RectTransform suggestBox;
        readonly List<Text> suggestRows = new List<Text>();
        readonly List<string> suggestions = new List<string>();
        readonly List<KeyValuePair<string, string>> skills = new List<KeyValuePair<string, string>>();
        string lastQuery = "";
        RectTransform toast;
        CanvasGroup toastGroup;
        Text toastTitle, toastBody;
        float toastUntil = -1;
        CanvasGroup boot;
        Text bootText;
        readonly List<CanvasGroup> intro = new List<CanvasGroup>();
        readonly List<RectTransform> scanners = new List<RectTransform>();
        Color mood = ZenStyle.Cyan;
        string state = "offline";
        bool linked;
        float startTime;
        bool focusActive;
        string focusTask = "";
        float focusTotal, focusLeftAt, focusLeft;

        public bool Typing { get; private set; }

        /// <summary>0..1 through the current focus session, or -1 when there isn't one.</summary>
        public float FocusProgress => focusActive && focusTotal > 0 ? 1 - FocusRemaining / focusTotal : -1;
        float FocusRemaining => Mathf.Max(0, focusLeft - (Time.time - focusLeftAt));

        class Meter { public Image[] cells; public Text label, value; public float shown, target = -1; }
        class ProcRow { public Text name, cpu, mem; public Image bar; public RectTransform barRt; public float shown, target; }
        class TaskRow { public RectTransform rt; public Text label; public Image box; public Button button; }

        // ---- building ------------------------------------------------------------------
        public void Build(Camera cam)
        {
            startTime = Time.time;
            var canvasGo = new GameObject("HUD", typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster));
            canvasGo.transform.SetParent(transform, false);
            var canvas = canvasGo.GetComponent<Canvas>();
            if (cam != null)
            {
                // drawn by the camera, so the bloom makes the interface glow too
                canvas.renderMode = RenderMode.ScreenSpaceCamera;
                canvas.worldCamera = cam;
                canvas.planeDistance = 1f;
            }
            else canvas.renderMode = RenderMode.ScreenSpaceOverlay;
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
            BuildToast();
            BuildBoot();
        }

        void BuildOverlay()
        {
            var vignette = Raw("Vignette", root, ZenStyle.Vignette, Color.white);
            Stretch(vignette.rectTransform);
            vignette.raycastTarget = false;
            var scan = Raw("Scanlines", root, ZenStyle.Scanlines, Color.white.WithAlpha(0.5f));
            Stretch(scan.rectTransform);
            scan.raycastTarget = false;
            scan.uvRect = new Rect(0, 0, 1, RefH / 3f);
        }

        void BuildTopBar()
        {
            var bar = Rect("TopBar", root);
            Place(bar, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), new Vector2(0, 0), new Vector2(0, Top));
            Group(bar, 0f);

            var title = Label(bar, "Z.E.N.", 34, Color.white, TextAnchor.MiddleLeft, FontStyle.Bold);
            Place(title.rectTransform, new Vector2(0, 0), new Vector2(0, 1), new Vector2(0, 0.5f), new Vector2(Margin, 4), new Vector2(150, 0));
            var sub = Label(bar, "ZERO-EFFORT NAVIGATOR  ·  NEURAL INTERFACE v3", 14, ZenStyle.Dim, TextAnchor.MiddleLeft);
            Place(sub.rectTransform, new Vector2(0, 0), new Vector2(0, 1), new Vector2(0, 0.5f), new Vector2(Margin + 128, 2), new Vector2(460, 0));

            var line = Img("Rule", bar, ZenStyle.PanelEdge);
            Place(line.rectTransform, new Vector2(0, 0), new Vector2(1, 0), new Vector2(0.5f, 0), new Vector2(0, 0), new Vector2(-Margin * 2, 1));
            var accent = Img("Accent", bar, ZenStyle.Cyan);
            Place(accent.rectTransform, new Vector2(0, 0), new Vector2(0, 0), new Vector2(0, 0.5f), new Vector2(Margin, 0), new Vector2(120, 3));
            var accent2 = Img("Accent", bar, ZenStyle.Cyan);
            Place(accent2.rectTransform, new Vector2(1, 0), new Vector2(1, 0), new Vector2(1, 0.5f), new Vector2(-Margin, 0), new Vector2(60, 3));

            uptime = Label(bar, "", 13, ZenStyle.Dim, TextAnchor.MiddleCenter);
            Place(uptime.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, 2), new Vector2(620, 30));

            skillsLabel = Label(bar, "", 14, ZenStyle.Dim, TextAnchor.MiddleRight, FontStyle.Bold);
            Place(skillsLabel.rectTransform, new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(-Margin - 250, 2), new Vector2(220, 30));
            linkDot = Img("LinkDot", bar, ZenStyle.Red);
            Place(linkDot.rectTransform, new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(-Margin - 214, 2), new Vector2(10, 10));
            linkLabel = Label(bar, "CORE LINK  OFFLINE", 15, ZenStyle.Dim, TextAnchor.MiddleLeft, FontStyle.Bold);
            Place(linkLabel.rectTransform, new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(0, 0.5f), new Vector2(-Margin - 196, 2), new Vector2(200, 30));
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
            for (int g = 1; g <= 3; g++)   // faint guide lines at 25/50/75%
            {
                var guide = Img("Guide", graph, ZenStyle.PanelEdge.WithAlpha(0.07f));
                Place(guide.rectTransform, new Vector2(0, g / 4f), new Vector2(1, g / 4f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(0, 1));
            }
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

            var procs = Panel(col, "02", "PROCESS MONITOR", -414, 236, 0.2f);
            for (int i = 0; i < 5; i++) procRows.Add(ProcessRow(procs, -54 - i * 34));

            var quick = Panel(col, "03", "QUICK COMMANDS", -672, 274, 0.3f);
            string[] commands = { "Good morning", "Study mode", "What's on my screen?", "Weather",
                                  "Tell me a joke", "Start a focus session", "Memory palace", "Latest news" };
            for (int i = 0; i < commands.Length; i++)
            {
                int r = i / 2, c = i % 2;
                var chip = Button(quick, commands[i], ZenStyle.Cyan, 13);
                var rt = (RectTransform)chip.transform;
                rt.anchorMin = rt.anchorMax = new Vector2(c * 0.5f, 1);
                rt.pivot = new Vector2(0, 1);
                rt.anchoredPosition = new Vector2(c == 0 ? 20 : 6, -54 - r * 52);
                rt.sizeDelta = new Vector2((Side - 52) / 2f, 42);
                string cmd = commands[i];
                if (cmd == "Memory palace") chip.onClick.AddListener(() => Palace?.Invoke());   // opens right here, no round trip
                else chip.onClick.AddListener(() => Command?.Invoke(cmd));
            }
        }

        void BuildRight()
        {
            var col = Column("Right", 1);
            var chrono = Panel(col, "04", "CHRONO · ATMOSPHERE", 0, 250, 0.15f);
            clock = Label(chrono, "--:--", 66, Color.white, TextAnchor.UpperLeft, FontStyle.Bold);
            Place(clock.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(20, -44), new Vector2(-40, 80));
            clockSeconds = Label(chrono, "", 22, ZenStyle.Cyan, TextAnchor.UpperRight, FontStyle.Bold);
            Place(clockSeconds.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(20, -56), new Vector2(-44, 40));
            date = Label(chrono, "", 16, ZenStyle.Dim, TextAnchor.UpperLeft, FontStyle.Bold);
            Place(date.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(22, -126), new Vector2(-44, 26));
            var rule = Img("Rule", chrono, ZenStyle.PanelEdge);
            Place(rule.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), new Vector2(0, -160), new Vector2(-44, 1));
            weather = Label(chrono, "Scanning local weather…", 15, ZenStyle.Text, TextAnchor.UpperLeft);
            weather.lineSpacing = 1.1f;
            Place(weather.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(22, -170), new Vector2(-44, 70));

            var todo = Panel(col, "05", "TO-DO  ·  CLICK TO COMPLETE", -272, 342, 0.25f);
            tasksEmpty = Label(todo, "All clear. Nothing on the list.", 17, ZenStyle.Dim, TextAnchor.UpperLeft);
            Place(tasksEmpty.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(22, -54), new Vector2(-44, 30));
            for (int i = 0; i < 8; i++) taskRows.Add(TaskRowAt(todo, i));

            var rem = Panel(col, "06", "REMINDERS · FOCUS · GARDEN", -636, 310, 0.35f);
            reminders = Body(rem, "", 16);
            reminders.rectTransform.offsetMax = new Vector2(-170, reminders.rectTransform.offsetMax.y);
            var plot = Rect("GardenPlot", rem);
            Place(plot, new Vector2(1, 0), new Vector2(1, 1), new Vector2(1, 0), new Vector2(-14, 12), new Vector2(170, -60));
            Garden = GardenView.Create(plot);
            Stretch((RectTransform)Garden.transform);
        }

        /// <summary>The emotion engine's read of Zen's own reply.</summary>
        public void SetMood(string name, float conf)
        {
            moodName = name ?? "";
            confidence = conf;
        }

        void BuildConversation()
        {
            var panel = Rect("Conversation", root);
            Conversation = panel;
            Place(panel, new Vector2(0, 0), new Vector2(1, 0), new Vector2(0.5f, 0), new Vector2(0, Margin + 70), new Vector2(-(Side + Margin * 2) * 2, 318));
            Group(panel, 0.4f);
            Frame(panel, "07", "TRANSMISSION LOG");

            var view = Rect("Viewport", panel);
            Place(view, Vector2.zero, Vector2.one, new Vector2(0.5f, 0.5f), new Vector2(0, -20), new Vector2(-36, -76));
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

            // command bar: [ › input ............ ] [MIC] [SEND] [STOP]
            var bar = Rect("CommandBar", root);
            Place(bar, new Vector2(0, 0), new Vector2(1, 0), new Vector2(0.5f, 0), new Vector2(0, Margin), new Vector2(-(Side + Margin * 2) * 2, 56));
            Group(bar, 0.5f);
            var field = Img("Field", bar, ZenStyle.Panel);
            Place(field.rectTransform, new Vector2(0, 0), new Vector2(1, 1), new Vector2(0, 0.5f), Vector2.zero, new Vector2(-342, 0));
            Outline(field.rectTransform, ZenStyle.PanelEdge);
            var prompt = Label(field.rectTransform, "›", 30, ZenStyle.Cyan, TextAnchor.MiddleLeft, FontStyle.Bold);
            Place(prompt.rectTransform, new Vector2(0, 0), new Vector2(0, 1), new Vector2(0, 0.5f), new Vector2(18, 2), new Vector2(30, 0));
            var text = Label(field.rectTransform, "", 20, ZenStyle.Text, TextAnchor.MiddleLeft);
            text.supportRichText = false;
            Place(text.rectTransform, Vector2.zero, Vector2.one, new Vector2(0, 0.5f), new Vector2(50, 0), new Vector2(-70, 0));
            var placeholder = Label(field.rectTransform, "Type a command  ·  Tab completes  ·  Ctrl+Space to talk", 19, ZenStyle.Dim, TextAnchor.MiddleLeft, FontStyle.Italic);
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
            input.onValueChanged.AddListener(_ => RefreshSuggestions());

            var mic = Button(bar, "MIC", ZenStyle.Teal, 16);
            Place((RectTransform)mic.transform, new Vector2(1, 0), new Vector2(1, 1), new Vector2(1, 0.5f), new Vector2(-232, 0), new Vector2(98, 0));
            mic.onClick.AddListener(() => Listen?.Invoke());
            var send = Button(bar, "SEND", ZenStyle.Cyan, 16);
            Place((RectTransform)send.transform, new Vector2(1, 0), new Vector2(1, 1), new Vector2(1, 0.5f), new Vector2(-118, 0), new Vector2(104, 0));
            send.onClick.AddListener(() => Submit(input.text));
            var stop = Button(bar, "STOP", ZenStyle.Red, 16);
            Place((RectTransform)stop.transform, new Vector2(1, 0), new Vector2(1, 1), new Vector2(1, 0.5f), Vector2.zero, new Vector2(104, 0));
            stop.onClick.AddListener(() => Stop?.Invoke());

            // suggestions pop up above the command bar while you type
            suggestBox = Rect("Suggestions", bar);
            suggestBox.anchorMin = new Vector2(0, 1);
            suggestBox.anchorMax = new Vector2(1, 1);
            suggestBox.pivot = new Vector2(0, 0);
            suggestBox.anchoredPosition = new Vector2(0, 8);
            suggestBox.offsetMax = new Vector2(-342, suggestBox.offsetMax.y);
            var sbg = Img("Background", suggestBox, new Color(0.02f, 0.05f, 0.1f, 0.97f));
            Stretch(sbg.rectTransform);
            Outline(suggestBox, ZenStyle.Cyan.WithAlpha(0.4f));
            for (int i = 0; i < 5; i++)
            {
                var row = Img("Suggestion", suggestBox, ZenStyle.Cyan.WithAlpha(0));
                Place(row.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), new Vector2(0, -6 - i * 34), new Vector2(-12, 32));
                var btn = row.gameObject.AddComponent<Button>();
                var colors = btn.colors;
                colors.normalColor = Color.white;
                colors.highlightedColor = new Color(1, 1, 1, 1);
                btn.colors = colors;
                btn.transition = Selectable.Transition.None;
                int index = i;
                btn.onClick.AddListener(() => AcceptSuggestion(index));
                var label = Label(row.rectTransform, "", 16, ZenStyle.Text, TextAnchor.MiddleLeft);
                Place(label.rectTransform, Vector2.zero, Vector2.one, new Vector2(0, 0.5f), new Vector2(14, 0), new Vector2(-28, 0));
                label.horizontalOverflow = HorizontalWrapMode.Overflow;
                suggestRows.Add(label);
            }
            suggestBox.gameObject.SetActive(false);
        }

        void BuildStateReadout()
        {
            var box = Rect("State", root);
            Place(box, new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, Margin + 70 + 318 + 12), new Vector2(760, 62));
            Group(box, 0.2f);
            stateGroup = box.GetComponent<CanvasGroup>();
            stateLabel = Label(box, "", 24, ZenStyle.Cyan, TextAnchor.UpperCenter, FontStyle.Bold);
            Place(stateLabel.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), Vector2.zero, new Vector2(0, 34));
            stateSub = Label(box, "", 14, ZenStyle.Dim, TextAnchor.UpperCenter);
            Place(stateSub.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), new Vector2(0, -34), new Vector2(0, 22));
            stateLine = Img("Line", box, ZenStyle.Cyan);
            Place(stateLine.rectTransform, new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), Vector2.zero, new Vector2(160, 2));
            moodLabel = Label(box, "", 12, ZenStyle.Dim, TextAnchor.LowerCenter, FontStyle.Bold);
            Place(moodLabel.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 0), new Vector2(0, 4), new Vector2(0, 18));
        }

        void BuildToast()
        {
            toast = Rect("Toast", root);
            Place(toast, new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -Top - 24), new Vector2(680, 92));
            toastGroup = toast.gameObject.AddComponent<CanvasGroup>();
            toastGroup.alpha = 0;
            toastGroup.blocksRaycasts = false;
            var bg = Img("Background", toast, new Color(0.09f, 0.06f, 0.01f, 0.94f));
            Stretch(bg.rectTransform);
            Outline(toast, ZenStyle.Amber.WithAlpha(0.7f));
            var stripe = Img("Stripe", toast, ZenStyle.Amber);
            Place(stripe.rectTransform, new Vector2(0, 0), new Vector2(0, 1), new Vector2(0, 0.5f), Vector2.zero, new Vector2(5, 0));
            toastTitle = Label(toast, "REMINDER", 14, ZenStyle.Amber, TextAnchor.UpperLeft, FontStyle.Bold);
            Place(toastTitle.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(26, -14), new Vector2(-52, 20));
            toastBody = Label(toast, "", 21, Color.white, TextAnchor.UpperLeft, FontStyle.Bold);
            Place(toastBody.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(26, -38), new Vector2(-52, 50));
        }

        void BuildBoot()
        {
            var cover = Img("Boot", root, new Color(0.01f, 0.02f, 0.04f, 1));
            Stretch(cover.rectTransform);
            boot = cover.gameObject.AddComponent<CanvasGroup>();
            bootText = Label(cover.rectTransform, "", 18, ZenStyle.Cyan, TextAnchor.MiddleLeft);
            bootText.font = ZenStyle.MonoFont;
            bootText.lineSpacing = 1.3f;
            Place(bootText.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(640, 360));
        }

        static readonly string[] BootLines =
        {
            "<b>Z.E.N.  NEURAL INTERFACE  v3</b>",
            "",
            "[ OK ]  holographic core ........ online",
            "[ OK ]  telemetry array ......... online",
            "[ OK ]  bloom optics ............ online",
            "[ OK ]  voice visualiser ........ online",
            "[ OK ]  command matrix .......... online",
            "[ .. ]  core link 127.0.0.1:47800",
        };

        // ---- public updates -----------------------------------------------------------------
        public void SetState(string s) => state = s;

        public void SetLinked(bool on)
        {
            linked = on;
            linkLabel.text = on ? "CORE LINK  ONLINE" : "CORE LINK  OFFLINE";
            linkLabel.color = on ? ZenStyle.Text : ZenStyle.Red;
        }

        /// <param name="rtl">Urdu or Arabic, already shaped and ordered by Zen's core: right-aligned, shown
        /// whole (typing it out letter by letter would reveal the line from the wrong end).</param>
        public void AddMessage(string who, string text, string at = null, bool instant = false, bool rtl = false)
        {
            if (rtl) instant = true;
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
                if (rtl) body.alignment = TextAnchor.UpperRight;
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

        public void SetProcesses(List<object> list)
        {
            for (int i = 0; i < procRows.Count; i++)
            {
                var row = procRows[i];
                if (list != null && i < list.Count && list[i] is Dictionary<string, object> p)
                {
                    string name = p.Str("name").Replace(".exe", "");
                    row.name.text = name.Length > 18 ? name.Substring(0, 17) + "…" : name;
                    row.cpu.text = $"{p.Num("cpu"):0.0}%";
                    row.mem.text = p.Num("mem") >= 1024 ? $"{p.Num("mem") / 1024:0.0} GB" : $"{p.Num("mem"):0} MB";
                    row.target = Mathf.Clamp01((float)p.Num("cpu") / 25f);   // a full bar = a quarter of the machine
                }
                else
                {
                    row.name.text = row.cpu.text = row.mem.text = "";
                    row.target = 0;
                }
            }
        }

        public void SetTasks(List<object> list)
        {
            int count = list?.Count ?? 0;
            tasksEmpty.gameObject.SetActive(count == 0);
            for (int i = 0; i < taskRows.Count; i++)
            {
                var row = taskRows[i];
                bool on = i < count;
                row.rt.gameObject.SetActive(on);
                if (!on) continue;
                row.label.text = list[i]?.ToString() ?? "";
                row.label.color = ZenStyle.Text;
                row.box.color = ZenStyle.Cyan.WithAlpha(0.12f);
                row.button.interactable = true;
            }
        }

        public void SetReminders(List<object> list, string focusWeek)
        {
            var lines = new List<string>();
            if (focusActive)
                lines.Add($"<color=#3dffc8><b>FOCUS</b></color>  {(string.IsNullOrEmpty(focusTask) ? "session" : focusTask)}  ·  {Clock(FocusRemaining)} left\n");
            if (list != null)
                foreach (var item in list)
                    if (item is Dictionary<string, object> r)
                        lines.Add($"<color=#ffb020>{r.Str("time")}</color>   {r.Str("label")}");
            if (!string.IsNullOrEmpty(focusWeek))
                lines.Add($"\n<color=#3dffc8>FOCUSED THIS WEEK</color>   {focusWeek}");
            reminders.text = lines.Count > 0 ? string.Join("\n", lines) : "<color=#5f7d9c>No reminders set.</color>";
        }

        public void SetFocus(Dictionary<string, object> f)
        {
            focusActive = f != null && f.Bool("active");
            if (!focusActive) return;
            focusTask = f.Str("task");
            focusTotal = (float)f.Num("total", 1);
            focusLeft = (float)f.Num("left");
            focusLeftAt = Time.time;
        }

        public void SetSkills(List<object> list)
        {
            skills.Clear();
            if (list != null)
                foreach (var item in list)
                    if (item is Dictionary<string, object> s)
                        skills.Add(new KeyValuePair<string, string>(s.Str("name").Replace('_', ' '), s.Str("description")));
            skillsLabel.text = skills.Count > 0 ? $"{skills.Count} SKILLS ONLINE" : "";
        }

        public void SetWeather(string text) => weather.text = text;

        public void Notify(string text)
        {
            if (string.IsNullOrEmpty(text)) return;
            string low = text.ToLowerInvariant();
            toastTitle.text = low.StartsWith("a time capsule") ? "TIME CAPSULE OPENED"
                            : low.Contains("ago today") || low.Contains("since we started") || low.Contains("tasks with me") ? "ANNIVERSARY"
                            : low.StartsWith("you predicted") ? "PREDICTION CHECK-IN"
                            : low.Contains("focus") || low.Contains("break") ? "FOCUS" : "REMINDER";
            if (text.StartsWith("Reminder:", StringComparison.OrdinalIgnoreCase)) text = text.Substring(9).Trim();
            toastBody.text = text.Length > 0 ? char.ToUpperInvariant(text[0]) + text.Substring(1) : text;
            toastUntil = Time.time + 7f;
        }

        public void FocusInput()
        {
            if (input != null) input.ActivateInputField();
        }

        void Submit(string text)
        {
            text = (text ?? "").Trim();
            if (text.Length == 0) return;
            input.text = "";
            suggestBox.gameObject.SetActive(false);
            Command?.Invoke(text);
            FocusInput();
        }

        // ---- suggestions ----------------------------------------------------------------------
        void RefreshSuggestions()
        {
            string q = (input.text ?? "").Trim().ToLowerInvariant();
            if (q == lastQuery) return;
            lastQuery = q;
            suggestions.Clear();
            if (q.Length >= 2)
            {
                var words = q.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
                foreach (var s in skills)
                {
                    string hay = (s.Key + " " + s.Value).ToLowerInvariant();
                    bool all = true;
                    foreach (var w in words) if (!hay.Contains(w)) { all = false; break; }
                    if (all && s.Key != q) suggestions.Add(s.Key + "|" + s.Value);
                    if (suggestions.Count == suggestRows.Count) break;
                }
            }
            bool show = suggestions.Count > 0;
            suggestBox.gameObject.SetActive(show);
            if (!show) return;
            suggestBox.sizeDelta = new Vector2(suggestBox.sizeDelta.x, 12 + suggestions.Count * 34);
            for (int i = 0; i < suggestRows.Count; i++)
            {
                var row = suggestRows[i];
                row.transform.parent.gameObject.SetActive(i < suggestions.Count);
                if (i >= suggestions.Count) continue;
                var parts = suggestions[i].Split('|');
                row.text = $"<color=#00d8ff><b>{parts[0]}</b></color>   <color=#5f7d9c>{parts[1]}</color>";
            }
        }

        void AcceptSuggestion(int index)
        {
            if (index >= suggestions.Count) return;
            input.text = suggestions[index].Split('|')[0] + " ";
            input.ActivateInputField();
            StartCoroutine(CaretToEnd());
        }

        IEnumerator CaretToEnd()
        {
            yield return null;
            input.MoveTextEnd(false);
        }

        // ---- animation ------------------------------------------------------------------------
        void Update()
        {
            float dt = Time.deltaTime;
            float age = Time.time - startTime;
            var now = DateTime.Now;
            clock.text = now.ToString("HH:mm");
            clockSeconds.text = now.ToString("ss") + "s";
            date.text = now.ToString("dddd, d MMMM yyyy").ToUpperInvariant();
            var up = TimeSpan.FromSeconds(age);
            uptime.text = $"SESSION  {(int)up.TotalHours:00}:{up.Minutes:00}:{up.Seconds:00}   ·   LOCAL CORE 127.0.0.1   ·   F11 FULL SCREEN";

            var m = ZenStyle.MoodFor(linked ? state : "offline");
            mood = Color.Lerp(mood, m.color, 1 - Mathf.Exp(-dt * 4));
            stateLabel.text = m.label;
            stateLabel.color = mood;
            stateSub.text = !linked ? "Starting Zen's core…"
                          : focusActive ? $"Focus session  ·  {Clock(FocusRemaining)} remaining"
                          : SubtitleFor(state);
            stateLine.color = mood.WithAlpha(0.7f);
            stateLine.rectTransform.sizeDelta = new Vector2(120 + 60 * Mathf.Sin(Time.time * 2.2f), 2);
            linkDot.color = (linked ? ZenStyle.Green : ZenStyle.Red).WithAlpha(0.55f + 0.45f * Mathf.Sin(Time.time * 4));
            moodLabel.text = linked && moodName.Length > 0
                ? $"MOOD  {moodName.ToUpperInvariant()}" + (confidence >= 0 ? $"   ·   CONFIDENCE  {confidence * 100:0}%" : "")
                : "";
            moodLabel.color = (confidence >= 0 && confidence < 0.5f ? ZenStyle.Amber : ZenStyle.Dim).WithAlpha(0.9f);

            // palace mode: side panels slide back and fade so the memories have the stage
            palaceFade = Mathf.MoveTowards(palaceFade, PalaceMode ? 1 : 0, dt * 3f);
            foreach (var g in dimmable)
            {
                g.alpha = 1 - palaceFade * 0.88f;
                g.blocksRaycasts = palaceFade < 0.5f;
            }
            if (dimmable.Count == 2)
            {
                float push = palaceFade * palaceFade * 60;
                ((RectTransform)dimmable[0].transform).anchoredPosition = new Vector2(Margin - push, -(Top + 22));
                ((RectTransform)dimmable[1].transform).anchoredPosition = new Vector2(-Margin + push, -(Top + 22));
            }

            foreach (var kv in meters) AnimateMeter(kv.Key, kv.Value, dt);
            for (int i = 0; i < history.Length; i++)
            {
                float v = cpuHistory[i];
                history[i].rectTransform.sizeDelta = new Vector2(0, Mathf.Max(1, v / 100f * 82));
                history[i].color = (v > 85 ? ZenStyle.Red : mood).WithAlpha(0.25f + 0.75f * i / history.Length);
            }
            foreach (var row in procRows)
            {
                row.shown = Mathf.Lerp(row.shown, row.target, 1 - Mathf.Exp(-dt * 6));
                row.barRt.anchorMax = new Vector2(row.shown, 1);
                row.bar.color = (row.target > 0.8f ? ZenStyle.Amber : mood).WithAlpha(0.75f);
            }

            // boot sequence, then the panels fade in one after another
            float bootAge = age;
            int lines = Mathf.Clamp(Mathf.FloorToInt(bootAge / 0.2f), 0, BootLines.Length);
            bootText.text = string.Join("\n", BootLines, 0, lines) + (bootAge % 0.5f < 0.25f ? "\n_" : "\n ");
            boot.alpha = Mathf.Clamp01(1 - (bootAge - BootTime) * 2.2f);
            boot.blocksRaycasts = boot.alpha > 0.05f;
            if (boot.alpha <= 0 && boot.gameObject.activeSelf) boot.gameObject.SetActive(false);
            for (int i = 0; i < intro.Count; i++)
                intro[i].alpha = Mathf.Clamp01((age - BootTime + 0.3f - intro[i].GetComponent<IntroDelay>().Delay) * 2.5f);
            stateGroup.alpha *= 1 - palaceFade;   // the core's readout has nothing to label in the palace

            // scanning lines sweep down each panel now and then
            for (int i = 0; i < scanners.Count; i++)
            {
                float t = Mathf.Repeat(Time.time * 0.22f + i * 0.37f, 1.6f);
                var s = scanners[i];
                bool on = t < 1f;
                s.gameObject.SetActive(on);
                if (on) { s.anchorMin = new Vector2(0, 1 - t); s.anchorMax = new Vector2(1, 1 - t); }
            }

            // pop-up notification
            float show = toastUntil > 0 ? Mathf.Clamp01((toastUntil - Time.time) * 2.5f) * Mathf.Clamp01((Time.time - (toastUntil - 7f)) * 5f) : 0;
            toastGroup.alpha = show;
            toast.anchoredPosition = new Vector2(0, -Top - 24 + (1 - show) * 30);

            if (input != null && input.isFocused && suggestBox.gameObject.activeSelf && Input.GetKeyDown(KeyCode.Tab))
                AcceptSuggestion(0);
            if (input != null && !input.isFocused && Input.anyKeyDown && !Input.GetMouseButtonDown(0)
                && !Input.GetKey(KeyCode.LeftControl) && Input.inputString.Length > 0)
                FocusInput();   // start typing anywhere
        }

        static string Clock(float seconds)
        {
            int s = Mathf.Max(0, Mathf.CeilToInt(seconds));
            return $"{s / 60:00}:{s % 60:00}";
        }

        static string SubtitleFor(string s)
        {
            switch (s)
            {
                case "sleeping": return "Listening offline for its name  ·  Ctrl+Space to talk now";
                case "listening": return "Go ahead, I'm listening";
                case "thinking": return "Working on it";
                case "speaking": return "Say “Zen” or press Stop to interrupt";
                case "starting": return "Loading voice, ears and brain";
                default: return "Type below, press MIC, or say “Hey Zen”";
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
            col.sizeDelta = new Vector2(Side, -(Top + 22 + Margin));
            col.anchoredPosition = new Vector2(x, -(Top + 22));
            dimmable.Add(col.gameObject.AddComponent<CanvasGroup>());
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

        /// <summary>Panel background, glowing corner brackets, a header and a scanning line.</summary>
        void Frame(RectTransform p, string index, string title)
        {
            var bg = Img("Background", p, ZenStyle.Panel);
            Stretch(bg.rectTransform);
            var sheen = Raw("Sheen", p, ZenStyle.RadialGlow, ZenStyle.Cyan.WithAlpha(0.05f));
            Place(sheen.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(0, 160));
            sheen.raycastTarget = false;
            Outline(p, ZenStyle.PanelEdge);
            const float L = 18, T = 2;
            var c = ZenStyle.Cyan;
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
            var tick = Img("HeaderTick", p, ZenStyle.Cyan);
            Place(tick.rectTransform, new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 0.5f), new Vector2(-20, -40), new Vector2(26, 2));

            var scanner = Img("Scanner", p, ZenStyle.Cyan.WithAlpha(0.08f));
            scanner.raycastTarget = false;
            Place(scanner.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(-4, 2));
            scanners.Add(scanner.rectTransform);
        }

        Text Body(RectTransform panel, string text, int size)
        {
            var t = Label(panel, text, size, ZenStyle.Text, TextAnchor.UpperLeft);
            t.horizontalOverflow = HorizontalWrapMode.Wrap;
            t.verticalOverflow = VerticalWrapMode.Truncate;
            t.lineSpacing = 1.15f;
            Place(t.rectTransform, Vector2.zero, Vector2.one, new Vector2(0, 1), new Vector2(22, -54), new Vector2(-44, -68));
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

        ProcRow ProcessRow(RectTransform panel, float y)
        {
            var name = Label(panel, "", 15, ZenStyle.Text, TextAnchor.MiddleLeft);
            name.horizontalOverflow = HorizontalWrapMode.Overflow;
            Place(name.rectTransform, new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(22, y), new Vector2(160, 28));
            var track = Img("Track", panel, ZenStyle.PanelEdge.WithAlpha(0.1f));
            Place(track.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(186, y - 11), new Vector2(-186 - 150, 6));
            var bar = Img("Bar", track.rectTransform, ZenStyle.Cyan);
            bar.rectTransform.anchorMin = Vector2.zero;
            bar.rectTransform.anchorMax = new Vector2(0, 1);
            bar.rectTransform.offsetMin = bar.rectTransform.offsetMax = Vector2.zero;
            var cpu = Label(panel, "", 15, ZenStyle.Text, TextAnchor.MiddleRight, FontStyle.Bold);
            Place(cpu.rectTransform, new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-88, y), new Vector2(58, 28));
            var mem = Label(panel, "", 13, ZenStyle.Dim, TextAnchor.MiddleRight);
            Place(mem.rectTransform, new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-20, y), new Vector2(66, 28));
            return new ProcRow { name = name, cpu = cpu, mem = mem, bar = bar, barRt = bar.rectTransform };
        }

        TaskRow TaskRowAt(RectTransform panel, int i)
        {
            var rowImg = Img("Task", panel, Color.white.WithAlpha(0));
            var rt = rowImg.rectTransform;
            Place(rt, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), new Vector2(0, -52 - i * 35), new Vector2(-28, 32));
            var button = rowImg.gameObject.AddComponent<Button>();
            button.transition = Selectable.Transition.None;
            var box = Img("Box", rt, ZenStyle.Cyan.WithAlpha(0.12f));
            Place(box.rectTransform, new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(10, 0), new Vector2(16, 16));
            Outline(box.rectTransform, ZenStyle.Cyan.WithAlpha(0.7f));
            var label = Label(rt, "", 16, ZenStyle.Text, TextAnchor.MiddleLeft);
            label.horizontalOverflow = HorizontalWrapMode.Overflow;
            Place(label.rectTransform, Vector2.zero, Vector2.one, new Vector2(0, 0.5f), new Vector2(38, 0), new Vector2(-46, 0));
            var row = new TaskRow { rt = rt, label = label, box = box, button = button };
            var hover = rowImg.gameObject.AddComponent<HoverTint>();
            hover.Target = rowImg;
            hover.Normal = Color.white.WithAlpha(0);
            hover.Hover = ZenStyle.Cyan.WithAlpha(0.07f);
            button.onClick.AddListener(() =>
            {
                row.box.color = ZenStyle.Teal;
                row.label.color = ZenStyle.Dim;
                row.button.interactable = false;
                CompleteTask?.Invoke(i + 1);
            });
            rt.gameObject.SetActive(false);
            return row;
        }

        internal static Button Button(RectTransform parent, string text, Color color, int size)
        {
            var img = Img(text, parent, color.WithAlpha(0.3f));
            Outline(img.rectTransform, color.WithAlpha(0.5f));
            var b = img.gameObject.AddComponent<Button>();
            var colors = b.colors;
            colors.normalColor = new Color(1, 1, 1, 0.3f);      // multiplies the image colour
            colors.highlightedColor = new Color(1, 1, 1, 0.8f);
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

        internal static void Outline(RectTransform target, Color c)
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

        internal static RectTransform Rect(string name, Transform parent)
        {
            var go = new GameObject(name, typeof(RectTransform));
            go.transform.SetParent(parent, false);
            return (RectTransform)go.transform;
        }

        internal static void Place(RectTransform rt, Vector2 min, Vector2 max, Vector2 pivot, Vector2 pos, Vector2 size)
        {
            rt.anchorMin = min;
            rt.anchorMax = max;
            rt.pivot = pivot;
            rt.anchoredPosition = pos;
            rt.sizeDelta = size;
        }

        internal static void Stretch(RectTransform rt)
        {
            rt.anchorMin = Vector2.zero;
            rt.anchorMax = Vector2.one;
            rt.offsetMin = rt.offsetMax = Vector2.zero;
        }

        internal static Image Img(string name, Transform parent, Color c)
        {
            var img = Rect(name, parent).gameObject.AddComponent<Image>();
            img.sprite = ZenStyle.WhiteSprite;
            img.color = c;
            return img;
        }

        internal static RawImage Raw(string name, Transform parent, Texture tex, Color c)
        {
            var img = Rect(name, parent).gameObject.AddComponent<RawImage>();
            img.texture = tex;
            img.color = c;
            return img;
        }

        internal static Text Label(Transform parent, string text, int size, Color color, TextAnchor anchor, FontStyle style = FontStyle.Normal)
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

    /// <summary>Lights up an image while the mouse is over it.</summary>
    public class HoverTint : MonoBehaviour, IPointerEnterHandler, IPointerExitHandler
    {
        public Image Target;
        public Color Normal, Hover;
        public void OnPointerEnter(PointerEventData e) { if (Target) Target.color = Hover; }
        public void OnPointerExit(PointerEventData e) { if (Target) Target.color = Normal; }
    }
}
