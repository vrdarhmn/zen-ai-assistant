using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using UnityEngine;
using Debug = UnityEngine.Debug;

namespace Zen
{
    /// <summary>
    /// Starts everything: the camera, the holographic core, the backdrop and the HUD,
    /// then keeps them in step with Zen's Python core through <see cref="ZenLink"/>.
    ///
    /// Opening the built app on its own also starts the Python core
    /// (zen.py --core, from the project folder) if it isn't running yet.
    /// </summary>
    public class ZenApp : MonoBehaviour
    {
        ZenLink link;
        HoloCore core;
        Hud hud;
        ZenPost post;
        Backdrop backdrop;
        ThoughtStream thoughts;
        MemoryPalace palace;
        LifeView lifeView;
        PlacesView placesView;
        readonly float[] bands = new float[8];
        float voiceLevel, micLevel, levelAt;
        string state = "starting";
        bool wasLinked, startedCore, quitting;
        float launchTime;
        Process coreProcess;
        Camera cam;
        // where the entity looks: your head (webcam eye contact) or else your mouse pointer
        Vector2 gaze;
        float gazeAt = -99, mouseMovedAt = -99;
        Vector3 lastMouse;
        bool eyesOn;
        UnityEngine.UI.Text eyesLabel;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Boot()
        {
            if (FindAnyObjectByType<ZenApp>() == null)
                new GameObject("Zen").AddComponent<ZenApp>();
        }

        void Awake()
        {
            Application.targetFrameRate = 60;
            QualitySettings.vSyncCount = 1;
            Application.runInBackground = true;
            launchTime = Time.realtimeSinceStartup;

            cam = SetUpCamera();
            core = new GameObject("HoloCore").AddComponent<HoloCore>();
            core.State = "offline";
            backdrop = new GameObject("Backdrop").AddComponent<Backdrop>();
            backdrop.Core = core;
            hud = new GameObject("Interface").AddComponent<Hud>();
            hud.Build(cam);
            hud.Command += SendCommand;
            hud.Stop += () => link.Send("stop");
            hud.Listen += StartListening;
            hud.Palace += () => palace.Toggle();

            thoughts = new GameObject("ThoughtStream").AddComponent<ThoughtStream>();
            thoughts.Cam = cam;
            thoughts.Canvas = hud.Root;
            thoughts.Core = core;
            palace = new GameObject("MemoryPalace").AddComponent<MemoryPalace>();
            palace.Cam = cam;
            palace.Canvas = hud.Root;
            palace.Core = core;
            palace.Post = post;
            lifeView = new GameObject("LifeView").AddComponent<LifeView>();
            lifeView.Hud = hud;
            lifeView.Core = core;
            lifeView.Post = post;
            lifeView.Command = SendCommand;
            placesView = new GameObject("PlacesView").AddComponent<PlacesView>();
            placesView.Hud = hud;
            BuildEyesButton();
            hud.CompleteTask += index => link.SendRaw($"{{\"type\":\"complete_task\",\"index\":{index}}}");
            hud.SetLinked(false);
            hud.AddMessage("zen", "Interface online. Connecting to my core…");

            link = new ZenLink();
        }

        Camera SetUpCamera()
        {
            foreach (var old in FindObjectsByType<Camera>(FindObjectsSortMode.None)) Destroy(old.gameObject);
            var cam = new GameObject("Camera").AddComponent<Camera>();
            cam.tag = "MainCamera";
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = ZenStyle.Background;
            cam.fieldOfView = 38;
            cam.nearClipPlane = 0.1f;
            cam.farClipPlane = 200;
            cam.allowHDR = true;     // glows can be brighter than white, so the bloom has something to catch
            cam.allowMSAA = true;
            post = cam.gameObject.AddComponent<ZenPost>();
            // the camera sits a little low so the core floats in the upper middle,
            // above the conversation panel
            cam.transform.position = new Vector3(0, -2.25f, -16.8f);
            return cam;
        }

        void Start() => hud.FocusInput();

        void Update()
        {
            bool linked = link.Connected;
            if (linked != wasLinked)
            {
                wasLinked = linked;
                hud.SetLinked(linked);
                if (linked) hud.AddMessage("zen", "Core link established.");
            }
            if (!linked && !startedCore && Time.realtimeSinceStartup - launchTime > 2.5f) StartCore();

            for (int i = 0; i < 200 && link.Incoming.TryDequeue(out var msg); i++) Handle(msg);

            core.State = linked ? state : "offline";
            core.Level = hud.Typing ? 1 : 0;
            bool fresh = Time.time - levelAt < 0.3f;   // levels stop arriving when it's quiet
            core.Voice = fresh ? voiceLevel : 0;
            core.Mic = fresh ? micLevel : 0;
            core.FocusProgress = hud.FocusProgress;
            for (int i = 0; i < bands.Length; i++)   // the voice spectrum fades out when it stops arriving
                core.Bands[i] = fresh ? bands[i] : Mathf.MoveTowards(core.Bands[i], 0, Time.deltaTime * 3);
            hud.PalaceMode = palace.Active;
            core.Look = LookTarget();

            if (Input.GetKeyDown(KeyCode.F11)) Screen.fullScreen = !Screen.fullScreen;
            if (Input.GetKeyDown(KeyCode.M) && !hud.InputFocused) palace.Toggle();
            bool ctrl = Input.GetKey(KeyCode.LeftControl) || Input.GetKey(KeyCode.RightControl);
            if (ctrl && Input.GetKeyDown(KeyCode.Space)) StartListening();
        }

        /// <summary>The EYES button next to WHY?: turns webcam eye contact on or off.</summary>
        void BuildEyesButton()
        {
            var button = Hud.Button(hud.Conversation, "EYES · MOUSE", ZenStyle.Teal, 12);
            Hud.Place((RectTransform)button.transform, new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-134, -10), new Vector2(112, 24));
            eyesLabel = button.GetComponentInChildren<UnityEngine.UI.Text>();
            button.onClick.AddListener(() => SendCommand(eyesOn ? "eye contact off" : "eye contact on"));
        }

        /// <summary>
        /// Where the entity's nucleus looks, -1..1 across the screen. With eye contact on it
        /// follows your head; otherwise it follows your mouse, and when the mouse rests it
        /// looks straight at you with a slow, idle glance around.
        /// </summary>
        Vector2 LookTarget()
        {
            if (eyesOn && Time.time - gazeAt < 2f) return gaze;
            var m = Input.mousePosition;
            if ((m - lastMouse).sqrMagnitude > 4)
            {
                lastMouse = m;
                mouseMovedAt = Time.time;
            }
            if (Time.time - mouseMovedAt > 8f || palace.Active)
                return new Vector2(Mathf.Sin(Time.time * 0.23f) * 0.16f, Mathf.Sin(Time.time * 0.31f + 1f) * 0.09f);
            var c = cam.WorldToScreenPoint(core.transform.position);
            return Vector2.ClampMagnitude(new Vector2((m.x - c.x) / (Screen.width * 0.5f), (m.y - c.y) / (Screen.height * 0.5f)) * 1.5f, 1f);
        }

        void Handle(Dictionary<string, object> msg)
        {
            string type = msg.Str("type");
            msg.TryGetValue("data", out var data);
            if (lifeView.Handle(type, data)) return;   // rulebook, ledger, capsules, budget, incognito, why
            if (placesView.Handle(type, data)) return; // radar of nearby places, routes, where you are
            switch (type)
            {
                case "state":
                    string next = data as string ?? "idle";
                    if (next != state) post.Glitch(next == "thinking" || next == "listening" ? 0.6f : 0.35f);
                    state = next;
                    hud.SetState(state);
                    break;
                case "level":
                    voiceLevel = (float)msg.Num("voice");
                    micLevel = (float)msg.Num("mic");
                    levelAt = Time.time;
                    Array.Clear(bands, 0, bands.Length);
                    if (msg.TryGetValue("bands", out var b) && b is List<object> list)
                        for (int i = 0; i < list.Count && i < bands.Length; i++)
                            bands[i] = list[i] is double d ? (float)d : 0;
                    break;
                case "gaze":       // eye contact: where your head is, seen through the webcam
                    if (data is Dictionary<string, object> gz)
                    {
                        gaze = gz.Bool("seen") ? new Vector2((float)gz.Num("x"), (float)gz.Num("y")) : Vector2.zero;
                        gazeAt = Time.time;
                    }
                    break;
                case "eyes":
                    if (data is Dictionary<string, object> ey)
                    {
                        eyesOn = ey.Bool("on");
                        if (eyesLabel != null) eyesLabel.text = eyesOn ? "EYES · YOU" : "EYES · MOUSE";
                    }
                    break;
                case "emotion":
                    if (data is Dictionary<string, object> e)
                    {
                        core.Valence = (float)e.Num("valence");
                        core.Arousal = (float)e.Num("arousal", 0.3);
                        core.Confidence = (float)e.Num("confidence", 1);
                        hud.SetMood(e.Str("mood"), core.Confidence);
                    }
                    break;
                case "thought":
                    if (data is List<object> words) thoughts.Think(words);
                    break;
                case "memories":
                    palace.SetMemories(data as List<object>);
                    break;
                case "memory_recalled":
                    if (!msg.Bool("replay")) palace.Recalled(data as List<object>);
                    break;
                case "memory_forgotten":
                    palace.Forget(data as List<object>);
                    break;
                case "palace_tour":
                    palace.Tour(data as List<object>, msg.Str("topic"));
                    break;
                case "view":
                    palace.Show((data as string) == "palace");
                    break;
                case "garden":
                    if (data is Dictionary<string, object> g)
                        hud.Garden.Set((int)g.Num("growth"), (float)g.Num("wilt"), (int)g.Num("open"));
                    break;
                case "procs":
                    hud.SetProcesses(data as List<object>);
                    break;
                case "focus":
                    hud.SetFocus(data as Dictionary<string, object>);
                    break;
                case "skills":
                    hud.SetSkills(data as List<object>);
                    break;
                case "notify":
                    hud.Notify(data as string);
                    post.Glitch(1f);
                    break;
                case "you":
                case "zen":
                case "tool":
                    bool replay = msg.Bool("replay");
                    hud.AddMessage(type, data as string, msg.Str("at", null), replay, msg.Bool("rtl"));
                    if (!replay && type == "tool") thoughts.Tool(data as string, msg.Str("kind", "system"));
                    if (!replay && type == "zen") core.Burst();
                    break;
                case "stats":
                    if (data is Dictionary<string, object> stats) hud.SetStats(stats);
                    break;
                case "tasks":
                    hud.SetTasks(data as List<object>);
                    break;
                case "reminders":
                    hud.SetReminders(data as List<object>, msg.Str("focus_week"));
                    break;
                case "weather":
                    hud.SetWeather(data as string ?? "");
                    backdrop.SetSky(msg.Str("sky", "clear"));
                    break;
                case "hide":
                    WindowControl.Minimise();
                    break;
                case "show":
                    WindowControl.Restore();
                    break;
                case "quit":
                    quitting = true;
                    Application.Quit();
                    break;
            }
        }

        void SendCommand(string text)
        {
            if (!link.Connected)
            {
                hud.AddMessage("zen", "My core isn't connected yet, so I can't do that. Starting it now…");
                StartCore();
                return;
            }
            link.Send("command", text);
        }

        void StartListening()
        {
            if (!link.Connected) return;
            link.Send("listen");
            post.Glitch(0.5f);
        }

        /// <summary>Start Python Zen (zen.py --core) from the project folder, once.</summary>
        void StartCore()
        {
            startedCore = true;
            if (Application.isEditor) return;   // in the Editor, run "python zen.py --core" yourself
            string home = FindProjectFolder();
            if (home == null)
            {
                hud.AddMessage("zen", "I couldn't find zen.py. Start Zen with \"python zen.py --core\" and I'll connect.");
                return;
            }
            string python = Path.Combine(home, ".venv", "Scripts", "pythonw.exe");
            if (!File.Exists(python)) python = "pythonw";
            try
            {
                coreProcess = Process.Start(new ProcessStartInfo
                {
                    FileName = python,
                    Arguments = "zen.py --core",
                    WorkingDirectory = home,
                    UseShellExecute = false,
                    CreateNoWindow = true,
                });
            }
            catch (Exception e)
            {
                Debug.LogWarning("Couldn't start Zen's core: " + e.Message);
                hud.AddMessage("zen", "I couldn't start my Python core. Is Python installed?");
            }
        }

        /// <summary>The folder with zen.py: ZEN_HOME, or up from this app (…/unity/Build/Zen_Data).</summary>
        static string FindProjectFolder()
        {
            var env = Environment.GetEnvironmentVariable("ZEN_HOME");
            if (!string.IsNullOrEmpty(env) && File.Exists(Path.Combine(env, "zen.py"))) return env;
            var dir = new DirectoryInfo(Application.dataPath);
            for (int i = 0; i < 5 && dir != null; i++, dir = dir.Parent)
                if (File.Exists(Path.Combine(dir.FullName, "zen.py"))) return dir.FullName;
            return null;
        }

        void OnApplicationQuit()
        {
            // closing the window closes Zen too (but not while testing in the Editor)
            if (!Application.isEditor && !quitting) link?.Send("quit");
            link?.Dispose();
        }
    }

    /// <summary>Lets Zen take a screenshot without the HUD in the way (Windows only).</summary>
    static class WindowControl
    {
#if UNITY_STANDALONE_WIN && !UNITY_EDITOR
        [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hWnd, int cmd);
        [DllImport("user32.dll")] static extern IntPtr GetActiveWindow();
        static IntPtr handle;

        static IntPtr Handle()
        {
            if (handle == IntPtr.Zero) handle = Process.GetCurrentProcess().MainWindowHandle;
            if (handle == IntPtr.Zero) handle = GetActiveWindow();
            return handle;
        }

        public static void Minimise() => ShowWindow(Handle(), 6);   // SW_MINIMIZE
        public static void Restore() => ShowWindow(Handle(), 9);    // SW_RESTORE
#else
        public static void Minimise() { }
        public static void Restore() { }
#endif
    }
}
