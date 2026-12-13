using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace Zen
{
    /// <summary>
    /// The life and trust tools, made visible:
    ///   - a status strip under the top bar: rules, prediction ledger, time capsules, interrupt budget
    ///   - the rulebook, which lights up the rule Zen is checking (blocked / asking you / allowed)
    ///   - the incognito bubble around the core, with a violet hush over the whole screen
    ///   - "why did you say that?": a graph of what shaped the last answer
    ///   - a shower of light when a time capsule opens or an anniversary comes round
    /// </summary>
    public class LifeView : MonoBehaviour
    {
        public Hud Hud;
        public HoloCore Core;
        public ZenPost Post;
        public Action<string> Command;

        const float Top = 78;
        RectTransform root;

        // status strip
        Text rulesChip, ledgerChip, capsulesChip, budgetChip;

        // rulebook
        RectTransform book;
        CanvasGroup bookGroup;
        Text bookEmpty;
        readonly List<RuleRow> rows = new List<RuleRow>();
        List<object> rules = new List<object>();
        bool bookPinned;
        float bookUntil;
        string hotRule = "", hotVerdict = "";
        float hotAt = -10;

        class RuleRow { public RectTransform rt; public Image bg; public Text tag, text, verdict; }

        // incognito
        bool incognito;
        float hush;
        Renderer shellGlow, shellRing, shellDashes;
        CanvasGroup badge;
        RawImage tint;

        // why graph
        RectTransform why;
        CanvasGroup whyGroup;
        float whyAt = -100, whyUntil;
        readonly List<CanvasGroup> whyNodes = new List<CanvasGroup>();
        readonly List<RectTransform> whyPulses = new List<RectTransform>();

        // celebrations
        ParticleSystem sparks;

        void Start() => Init();

        /// <summary>Builds everything once; safe to call early (a message can arrive before Start).</summary>
        void Init()
        {
            if (root != null) return;
            root = Hud.Root;
            BuildRulebook();   // before the strip, which fills the rulebook in
            BuildStrip();
            BuildIncognito();
            BuildWhy();
            BuildSparks();
        }

        // ---- status strip ------------------------------------------------------------------------
        void BuildStrip()
        {
            var strip = Hud.Rect("LifeStrip", root);
            Hud.Place(strip, new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -Top - 8), new Vector2(940, 26));
            strip.SetSiblingIndex(root.Find("Toast").GetSiblingIndex());   // under pop-ups
            rulesChip = Chip(strip, -350, 200, ZenStyle.Amber, () => { bookPinned = !bookPinned; Post?.Glitch(0.3f); });
            ledgerChip = Chip(strip, -130, 220, ZenStyle.Teal, () => Command?.Invoke("how accurate am i"));
            capsulesChip = Chip(strip, 95, 210, ZenStyle.Violet, () => Command?.Invoke("how many time capsules"));
            budgetChip = Chip(strip, 340, 260, ZenStyle.Cyan, () => Command?.Invoke("what did i miss"));
            SetRules(new List<object>());
            SetLedger(null);
            SetCapsules(null);
            SetBudget(null);
        }

        Text Chip(RectTransform parent, float x, float width, Color color, Action click)
        {
            var b = Hud.Button(parent, "", color, 12);
            var rt = (RectTransform)b.transform;
            Hud.Place(rt, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(x, 0), new Vector2(width, 24));
            b.onClick.AddListener(() => click());
            var t = b.GetComponentInChildren<Text>();
            t.supportRichText = true;
            return t;
        }

        void SetRules(List<object> list)
        {
            rules = list ?? new List<object>();
            rulesChip.text = rules.Count == 0 ? "RULEBOOK  ·  EMPTY" : $"RULEBOOK  ·  {rules.Count} RULE{(rules.Count == 1 ? "" : "S")}";
            RebuildRows();
        }

        void SetLedger(Dictionary<string, object> d)
        {
            if (d == null) { ledgerChip.text = "LEDGER  ·  NO PREDICTIONS"; return; }
            int open = (int)d.Num("open"), resolved = (int)d.Num("resolved");
            bool scored = d.TryGetValue("score", out var s) && s is double;
            ledgerChip.text = open + resolved == 0 ? "LEDGER  ·  NO PREDICTIONS"
                            : scored ? $"LEDGER  ·  {(double)s:0}% CALIBRATED  ·  {open} OPEN"
                            : $"LEDGER  ·  {open} OPEN";
        }

        void SetCapsules(Dictionary<string, object> d)
        {
            int sealedCount = d == null ? 0 : (int)d.Num("sealed");
            capsulesChip.text = sealedCount == 0 ? "CAPSULES  ·  NONE SEALED" : $"CAPSULES  ·  {sealedCount} SEALED";
        }

        void SetBudget(Dictionary<string, object> d)
        {
            int budget = d == null ? 5 : (int)d.Num("budget", 5), used = d == null ? 0 : (int)d.Num("used"), held = d == null ? 0 : (int)d.Num("held");
            bool quiet = d != null && d.Bool("quiet");
            var dots = new System.Text.StringBuilder();
            for (int i = 0; i < Mathf.Min(budget, 10); i++)
                dots.Append(i < budget - used ? "<color=#00d8ff>■</color>" : "<color=#2a3c52>■</color>");
            budgetChip.text = (quiet ? "QUIET MODE" : "INTERRUPTS") + "  " + (budget == 0 ? "OFF" : dots.ToString())
                              + (held > 0 ? $"  ·  <color=#ffb020>{held} HELD</color>" : "");
        }

        // ---- rulebook ----------------------------------------------------------------------------
        void BuildRulebook()
        {
            book = Hud.Rect("Rulebook", root);
            Hud.Place(book, new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -Top - 46), new Vector2(660, 120));
            book.SetSiblingIndex(root.Find("Toast").GetSiblingIndex());
            bookGroup = book.gameObject.AddComponent<CanvasGroup>();
            bookGroup.alpha = 0;
            bookGroup.blocksRaycasts = false;
            var bg = Hud.Img("Background", book, new Color(0.06f, 0.045f, 0.015f, 0.95f));
            Hud.Stretch(bg.rectTransform);
            Hud.Outline(book, ZenStyle.Amber.WithAlpha(0.55f));
            var stripe = Hud.Img("Stripe", book, ZenStyle.Amber);
            Hud.Place(stripe.rectTransform, new Vector2(0, 0), new Vector2(0, 1), new Vector2(0, 0.5f), Vector2.zero, new Vector2(4, 0));
            var title = Hud.Label(book, "RULEBOOK  ·  CHECKED BEFORE EVERY ACTION", 14, ZenStyle.Amber, TextAnchor.UpperLeft, FontStyle.Bold);
            Hud.Place(title.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(24, -14), new Vector2(-48, 20));
            bookEmpty = Hud.Label(book, "No rules yet. Try saying “never message my boss without asking”.", 16, ZenStyle.Dim, TextAnchor.UpperLeft);
            Hud.Place(bookEmpty.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(24, -46), new Vector2(-48, 24));
        }

        void RebuildRows()
        {
            foreach (var r in rows) Destroy(r.rt.gameObject);
            rows.Clear();
            for (int i = 0; i < rules.Count && i < 8; i++)
            {
                if (!(rules[i] is Dictionary<string, object> rule)) continue;
                var row = new RuleRow { rt = Hud.Rect("Rule", book) };
                Hud.Place(row.rt, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), new Vector2(0, -44 - i * 34), new Vector2(-28, 30));
                row.bg = Hud.Img("Glow", row.rt, ZenStyle.Amber.WithAlpha(0));
                Hud.Stretch(row.bg.rectTransform);
                string kind = rule.Str("kind");
                var color = kind == "never" ? ZenStyle.Red : kind == "limit" ? ZenStyle.Violet : ZenStyle.Amber;
                row.tag = Hud.Label(row.rt, kind == "never" ? "NEVER" : kind == "limit" ? "LIMIT" : "ASK FIRST", 11, color, TextAnchor.MiddleLeft, FontStyle.Bold);
                Hud.Place(row.tag.rectTransform, new Vector2(0, 0), new Vector2(0, 1), new Vector2(0, 0.5f), new Vector2(12, 0), new Vector2(80, 0));
                row.text = Hud.Label(row.rt, Capital(rule.Str("text")), 16, ZenStyle.Text, TextAnchor.MiddleLeft);
                Hud.Place(row.text.rectTransform, new Vector2(0, 0), new Vector2(1, 1), new Vector2(0, 0.5f), new Vector2(96, 0), new Vector2(-210, 0));
                row.text.horizontalOverflow = HorizontalWrapMode.Overflow;
                row.verdict = Hud.Label(row.rt, "", 12, ZenStyle.Amber, TextAnchor.MiddleRight, FontStyle.Bold);
                Hud.Place(row.verdict.rectTransform, new Vector2(1, 0), new Vector2(1, 1), new Vector2(1, 0.5f), new Vector2(-12, 0), new Vector2(110, 0));
                rows.Add(row);
            }
            bookEmpty.gameObject.SetActive(rows.Count == 0);
            book.sizeDelta = new Vector2(660, rows.Count == 0 ? 84 : 54 + rows.Count * 34);
        }

        static string Capital(string s) => string.IsNullOrEmpty(s) ? s : char.ToUpperInvariant(s[0]) + s.Substring(1);

        /// <summary>Zen just checked a rule before acting.</summary>
        public void RuleChecked(Dictionary<string, object> d)
        {
            hotRule = d.Str("rule");
            hotVerdict = d.Str("verdict");
            hotAt = Time.time;
            bookUntil = Time.time + (hotVerdict == "asking" ? 30 : 9);   // stay up while Zen waits for your answer
            Post?.Glitch(hotVerdict == "blocked" ? 1f : 0.5f);
            if (hotVerdict == "blocked") Core?.Burst();
        }

        // ---- incognito -------------------------------------------------------------------------------
        void BuildIncognito()
        {
            var parent = Core != null ? Core.transform : transform;
            shellGlow = ZenStyle.Show("IncognitoGlow", parent, ZenStyle.Quad(1), ZenStyle.Soft(ZenStyle.RadialGlow), ZenStyle.Violet);
            shellGlow.transform.localScale = Vector3.one * 8f;
            shellGlow.transform.localPosition = new Vector3(0, 0, 0.6f);
            shellRing = ZenStyle.Show("IncognitoRing", parent, ZenStyle.Circle(2.95f, 0.05f), ZenStyle.Glow(ZenStyle.LineProfile), ZenStyle.Violet);
            shellDashes = ZenStyle.Show("IncognitoDashes", parent, ZenStyle.Dashes(3.12f, 0.06f, 48, 0.45f), ZenStyle.Glow(ZenStyle.LineProfile), ZenStyle.Violet);

            tint = Hud.Raw("IncognitoHush", root, ZenStyle.Vignette, ZenStyle.Violet.WithAlpha(0));
            Hud.Stretch(tint.rectTransform);
            tint.raycastTarget = false;
            tint.transform.SetSiblingIndex(1);

            var b = Hud.Rect("IncognitoBadge", root);
            Hud.Place(b, new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -Top - 42), new Vector2(560, 30));
            badge = b.gameObject.AddComponent<CanvasGroup>();
            badge.alpha = 0;
            badge.blocksRaycasts = false;
            var bg = Hud.Img("Background", b, new Color(0.08f, 0.05f, 0.18f, 0.9f));
            Hud.Stretch(bg.rectTransform);
            Hud.Outline(b, ZenStyle.Violet.WithAlpha(0.8f));
            var t = Hud.Label(b, "INCOGNITO  ·  NOTHING SAID HERE IS REMEMBERED", 14, Color.Lerp(ZenStyle.Violet, Color.white, 0.4f), TextAnchor.MiddleCenter, FontStyle.Bold);
            Hud.Stretch(t.rectTransform);
            Set(shellGlow, ZenStyle.Violet, 0);
            Set(shellRing, ZenStyle.Violet, 0);
            Set(shellDashes, ZenStyle.Violet, 0);
        }

        public void SetIncognito(bool on)
        {
            if (on != incognito) Post?.Glitch(1f);
            incognito = on;
        }

        // ---- why did you say that? --------------------------------------------------------------------
        void BuildWhy()
        {
            var button = Hud.Button(Hud.Conversation, "WHY?", ZenStyle.Violet, 12);
            Hud.Place((RectTransform)button.transform, new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-54, -10), new Vector2(70, 24));
            button.onClick.AddListener(() => Command?.Invoke("why did you say that"));

            why = Hud.Rect("WhyGraph", root);
            Hud.Place(why, new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -Top - 46), new Vector2(1000, 224));
            why.SetSiblingIndex(root.Find("Toast").GetSiblingIndex());
            whyGroup = why.gameObject.AddComponent<CanvasGroup>();
            whyGroup.alpha = 0;
            whyGroup.blocksRaycasts = false;
            var bg = Hud.Img("Background", why, new Color(0.03f, 0.03f, 0.09f, 0.95f));
            Hud.Stretch(bg.rectTransform);
            Hud.Outline(why, ZenStyle.Violet.WithAlpha(0.6f));
            var close = bg.gameObject.AddComponent<Button>();   // click anywhere to close
            close.transition = Selectable.Transition.None;
            close.onClick.AddListener(() => whyUntil = Time.time);
        }

        public void ShowWhy(Dictionary<string, object> d)
        {
            foreach (Transform c in why)
                if (c.name.StartsWith("Node") || c.name.StartsWith("Link") || c.name == "Heading") Destroy(c.gameObject);
            whyNodes.Clear();
            whyPulses.Clear();
            var heading = Hud.Label(why, "WHY I SAID THAT  ·  WHAT SHAPED THE ANSWER", 14, ZenStyle.Violet, TextAnchor.UpperLeft, FontStyle.Bold);
            heading.name = "Heading";
            Hud.Place(heading.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(22, -12), new Vector2(-44, 20));

            string route = d.Str("route");
            var nodes = new List<(string title, string body, Color color)>
            {
                ("YOU ASKED", "“" + Trim(d.Str("query"), 70) + "”", ZenStyle.Teal),
                ("ROUTE", route == "instant" ? "Built-in skill\nmatched instantly\n(free, offline)" : "Gemini\nreasoned it out", route == "instant" ? ZenStyle.Green : ZenStyle.Amber),
                ("TOOLS", Join(d, "tools", s => s.Replace('_', ' '), "none"), ZenStyle.Cyan),
                ("MEMORIES", Join(d, "memories", s => s, "none", "text"), ZenStyle.Teal),
                ("RULES", Join(d, "rules", s => s, "none checked"), ZenStyle.Amber),
                ("ANSWER", "“" + Trim(d.Str("reply"), 90) + "”", Color.white),
            };
            float w = 142, gap = (1000 - 44 - w * nodes.Count) / (nodes.Count - 1);
            for (int i = 0; i < nodes.Count; i++)
            {
                float x = 22 + i * (w + gap);
                var n = Hud.Rect("Node", why);
                Hud.Place(n, new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(x, -46), new Vector2(w, 160));
                var g = n.gameObject.AddComponent<CanvasGroup>();
                g.alpha = 0;
                g.blocksRaycasts = false;
                whyNodes.Add(g);
                var nb = Hud.Img("Box", n, nodes[i].color.WithAlpha(0.08f));
                Hud.Stretch(nb.rectTransform);
                Hud.Outline(n, nodes[i].color.WithAlpha(0.6f));
                var nt = Hud.Label(n, nodes[i].title, 12, nodes[i].color, TextAnchor.UpperCenter, FontStyle.Bold);
                Hud.Place(nt.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), new Vector2(0, -10), new Vector2(-12, 18));
                var body = Hud.Label(n, nodes[i].body, 13, ZenStyle.Text, TextAnchor.UpperCenter);
                body.horizontalOverflow = HorizontalWrapMode.Wrap;
                body.verticalOverflow = VerticalWrapMode.Truncate;
                Hud.Place(body.rectTransform, Vector2.zero, Vector2.one, new Vector2(0.5f, 1), new Vector2(0, -34), new Vector2(-16, -44));
                if (i == nodes.Count - 1) break;
                var link = Hud.Img("Link", why, ZenStyle.Violet.WithAlpha(0.35f));
                Hud.Place(link.rectTransform, new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 0.5f), new Vector2(x + w, -126), new Vector2(gap, 2));
                var pulse = Hud.Img("LinkPulse", link.rectTransform, Color.white);
                Hud.Place(pulse.rectTransform, new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(8, 4));
                whyPulses.Add(pulse.rectTransform);
            }
            whyAt = Time.time;
            whyUntil = Time.time + 18;
            ZenEntity.Front = this;
            Post?.Glitch(0.5f);
        }

        static string Trim(string s, int n) => string.IsNullOrEmpty(s) ? "" : s.Length <= n ? s : s.Substring(0, n - 1) + "…";

        static string Join(Dictionary<string, object> d, string key, Func<string, string> f, string none, string field = null)
        {
            if (!d.TryGetValue(key, out var v) || !(v is List<object> list) || list.Count == 0) return none;
            var parts = new List<string>();
            foreach (var item in list)
            {
                string s = field != null && item is Dictionary<string, object> m ? m.Str(field) : item?.ToString();
                if (!string.IsNullOrEmpty(s)) parts.Add("• " + Trim(f(s), 46));
                if (parts.Count == 3) break;
            }
            return parts.Count == 0 ? none : string.Join("\n", parts);
        }

        // ---- celebrations -------------------------------------------------------------------------------
        void BuildSparks()
        {
            var go = new GameObject("Celebration");
            go.transform.SetParent(Core != null ? Core.transform : transform, false);
            sparks = go.AddComponent<ParticleSystem>();
            sparks.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = sparks.main;
            main.loop = false;
            main.playOnAwake = false;
            main.startLifetime = new ParticleSystem.MinMaxCurve(1.6f, 3.2f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(2f, 7f);
            main.startSize = new ParticleSystem.MinMaxCurve(0.06f, 0.2f);
            main.gravityModifier = 0.25f;
            main.maxParticles = 600;
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            var emission = sparks.emission;
            emission.rateOverTime = 0;
            var shape = sparks.shape;
            shape.shapeType = ParticleSystemShapeType.Sphere;
            shape.radius = 1.2f;
            var fade = sparks.colorOverLifetime;
            fade.enabled = true;
            var g = new Gradient();
            g.SetKeys(new[] { new GradientColorKey(Color.white, 0), new GradientColorKey(Color.white, 1) },
                      new[] { new GradientAlphaKey(1, 0), new GradientAlphaKey(0.8f, 0.5f), new GradientAlphaKey(0, 1) });
            fade.color = g;
            go.GetComponent<ParticleSystemRenderer>().sharedMaterial = ZenStyle.Glow(ZenStyle.Dot);
        }

        /// <summary>A shower of light from the core: a time capsule opened, or an anniversary.</summary>
        public void Celebrate(Color color)
        {
            var main = sparks.main;
            main.startColor = new ParticleSystem.MinMaxGradient(color, Color.Lerp(color, Color.white, 0.6f));
            sparks.Emit(260);
            Core?.Burst();
            Post?.Glitch(0.7f);
        }

        // ---- messages -------------------------------------------------------------------------------------
        /// <summary>Returns true if the message was one of ours.</summary>
        public bool Handle(string type, object data)
        {
            Init();
            var d = data as Dictionary<string, object>;
            switch (type)
            {
                case "life":
                    if (d == null) return true;
                    if (d.TryGetValue("rules", out var r)) SetRulesIfChanged(r as List<object>);
                    SetLedger(d.TryGetValue("ledger", out var l) ? l as Dictionary<string, object> : null);
                    SetCapsules(d.TryGetValue("capsules", out var c) ? c as Dictionary<string, object> : null);
                    SetBudget(d.TryGetValue("budget", out var b) ? b as Dictionary<string, object> : null);
                    SetIncognito(d.Bool("incognito"));
                    return true;
                case "rules": SetRulesIfChanged(data as List<object>); bookUntil = Time.time + 6; return true;
                case "ledger": SetLedger(d); return true;
                case "capsules": SetCapsules(d); return true;
                case "budget": SetBudget(d); return true;
                case "incognito": SetIncognito(data is bool on && on); return true;
                case "rule_checked": if (d != null) RuleChecked(d); return true;
                case "why": if (d != null) ShowWhy(d); return true;
                case "capsule_opened": Celebrate(ZenStyle.Amber); return true;
                case "anniversary": Celebrate(ZenStyle.Teal); return true;
            }
            return false;
        }

        string rulesKey = null;

        void SetRulesIfChanged(List<object> list)
        {
            string key = MiniJson.Write(list ?? new List<object>());
            if (key == rulesKey) return;   // the snapshot arrives every 2 seconds: only rebuild on change
            rulesKey = key;
            SetRules(list);
        }

        // ---- every frame -------------------------------------------------------------------------------
        void Update()
        {
            if (root == null) return;
            float dt = Time.deltaTime;

            // rulebook: shown while pinned, or for a moment after a rule is checked
            bool showBook = bookPinned || Time.time < bookUntil;
            bookGroup.alpha = Mathf.MoveTowards(bookGroup.alpha, showBook && whyGroup.alpha < 0.05f ? 1 : 0, dt * 4);
            foreach (var row in rows)
            {
                bool hot = row.text.text.Equals(Capital(hotRule), StringComparison.OrdinalIgnoreCase) && Time.time - hotAt < 30;
                float pulse = hot ? 0.18f + 0.12f * Mathf.Sin(Time.time * 8) : 0;
                var vc = hotVerdict == "blocked" ? ZenStyle.Red : hotVerdict == "allowed" ? ZenStyle.Green : ZenStyle.Amber;
                row.bg.color = vc.WithAlpha(pulse);
                row.verdict.text = hot ? (hotVerdict == "blocked" ? "BLOCKED" : hotVerdict == "allowed" ? "ALLOWED" : "ASKING YOU") : "";
                row.verdict.color = vc;
            }

            // incognito: a violet bubble around the core and a hush over the screen
            hush = Mathf.MoveTowards(hush, incognito ? 1 : 0, dt * 1.5f);
            float breathe = 0.85f + 0.15f * Mathf.Sin(Time.time * 1.6f);
            Set(shellGlow, ZenStyle.Violet, 0.22f * hush * breathe);
            Set(shellRing, ZenStyle.Violet, 0.8f * hush);
            Set(shellDashes, Color.Lerp(ZenStyle.Violet, Color.white, 0.3f), 0.55f * hush);
            shellRing.transform.localScale = Vector3.one * (1 + 0.02f * Mathf.Sin(Time.time * 1.6f));
            shellDashes.transform.localRotation = Quaternion.Euler(0, 0, -Time.time * 12);
            tint.color = ZenStyle.Violet.WithAlpha(0.85f * hush);
            badge.alpha = hush * (0.75f + 0.25f * Mathf.Sin(Time.time * 2.4f));

            // why graph: nodes appear one after another, light runs along the links
            bool showWhy = Time.time < whyUntil && ZenEntity.Front == (object)this;
            if (showWhy) ZenEntity.Covering.Add(this); else ZenEntity.Covering.Remove(this);
            whyGroup.alpha = Mathf.MoveTowards(whyGroup.alpha, showWhy ? 1 : 0, dt * 4);
            whyGroup.blocksRaycasts = whyGroup.alpha > 0.5f;
            for (int i = 0; i < whyNodes.Count; i++)
                whyNodes[i].alpha = Mathf.Clamp01((Time.time - whyAt - i * 0.22f) * 4);
            for (int i = 0; i < whyPulses.Count; i++)
            {
                float t = Mathf.Repeat(Time.time * 0.9f - i * 0.22f, 1.4f);
                var p = whyPulses[i];
                p.gameObject.SetActive(t < 1);
                p.anchorMin = p.anchorMax = new Vector2(Mathf.Clamp01(t), 0.5f);
            }
        }

        static MaterialPropertyBlock block;

        static void Set(Renderer r, Color c, float a)
        {
            if (r == null) return;
            if (block == null) block = new MaterialPropertyBlock();
            block.SetColor("_Color", c.WithAlpha(Mathf.Clamp01(a)));
            r.SetPropertyBlock(block);
        }
    }
}
