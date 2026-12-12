using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace Zen
{
    /// <summary>
    /// Watch Zen think. Words from what you said rise around the core like embers
    /// while it works, and every tool it uses appears as an object:
    ///   search / message  - a probe streaks off the screen and out into the world
    ///   memory / document - a glowing card is pulled in from outside into the core
    ///   time / media / system - a pulse ring expands from the core
    /// </summary>
    public class ThoughtStream : MonoBehaviour
    {
        public Camera Cam;
        public RectTransform Canvas;
        public HoloCore Core;

        class Ember { public Text text; public Vector2 pos, vel; public float age, life, size; }
        class Probe { public Transform t; public Renderer glow; public TrailRenderer trail; public Text label; public Vector3 from, to; public float age, life; public Color color; public bool inbound; }
        class Pulse { public Renderer r; public float age; public Color color; }

        readonly List<Ember> embers = new List<Ember>();
        readonly List<Probe> probes = new List<Probe>();
        readonly List<Pulse> pulses = new List<Pulse>();
        readonly List<string> topics = new List<string>();
        RectTransform layer;
        Material glowSoft, glowLine;
        Mesh quad, ring;
        float nextAmbient;
        int topicIndex;

        void Start()
        {
            glowSoft = ZenStyle.Glow(ZenStyle.RadialGlow);
            glowLine = ZenStyle.Glow(ZenStyle.LineProfile);
            quad = ZenStyle.Quad(1);
            ring = ZenStyle.Circle(1f, 0.02f);
            var go = new GameObject("Thoughts", typeof(RectTransform));
            go.transform.SetParent(Canvas, false);
            go.transform.SetSiblingIndex(2);   // above the vignette, below the panels and boot screen
            layer = (RectTransform)go.transform;
            layer.anchorMin = layer.anchorMax = layer.pivot = new Vector2(0.5f, 0.5f);
            layer.sizeDelta = Vector2.zero;
        }

        /// <summary>Things Zen is thinking about: they float up as embers.</summary>
        public void Think(IEnumerable<object> words)
        {
            topics.Clear();
            foreach (var w in words)
                if (w != null) topics.Add(w.ToString());
            topicIndex = 0;
            for (int i = 0; i < topics.Count && i < 5; i++) SpawnEmber(topics[i], 20 + Random.value * 8, i * 0.12f);
        }

        /// <summary>A tool started: show it as an object of its kind.</summary>
        public void Tool(string name, string kind)
        {
            string label = (name ?? "").Replace('_', ' ').ToUpperInvariant();
            switch (kind)
            {
                case "search":
                case "message":
                    {
                        float side = Random.value < 0.5f ? -1 : 1;
                        var to = new Vector3(side * Random.Range(13f, 17f), Random.Range(5f, 9f), Random.Range(2f, 8f));
                        SpawnProbe(Vector3.zero, to, kind == "message" ? ZenStyle.Teal : ZenStyle.Cyan, label, false, 1.3f);
                        break;
                    }
                case "memory":
                case "document":
                    {
                        float side = Random.value < 0.5f ? -1 : 1;
                        var from = new Vector3(side * Random.Range(12f, 15f), Random.Range(-1f, 6f), -2f);
                        SpawnProbe(from, Vector3.zero, kind == "memory" ? ZenStyle.Violet : Color.white, label, true, 1.2f);
                        break;
                    }
                default:
                    SpawnPulse(kind == "time" ? ZenStyle.Amber : kind == "media" ? ZenStyle.Violet : ZenStyle.Cyan);
                    SpawnEmber(label, 15, 0, ZenStyle.Amber);
                    break;
            }
        }

        // ---- spawning -------------------------------------------------------------------
        void SpawnEmber(string word, float size, float delay, Color? color = null)
        {
            if (layer == null || string.IsNullOrEmpty(word)) return;
            var t = new GameObject("Ember", typeof(RectTransform)).AddComponent<Text>();
            t.transform.SetParent(layer, false);
            t.font = ZenStyle.UiFont;
            t.fontSize = Mathf.RoundToInt(size);
            t.fontStyle = FontStyle.Bold;
            t.alignment = TextAnchor.MiddleCenter;
            t.horizontalOverflow = HorizontalWrapMode.Overflow;
            t.verticalOverflow = VerticalWrapMode.Overflow;
            t.raycastTarget = false;
            t.text = word.ToUpperInvariant();
            t.color = (color ?? Color.Lerp(ZenStyle.Cyan, Color.white, 0.3f)).WithAlpha(0);
            Vector2 core = CoreOnCanvas();
            float angle = Random.Range(200f, 340f) * Mathf.Deg2Rad;   // start around the lower half of the core
            float radius = Random.Range(150f, 250f);
            var e = new Ember
            {
                text = t,
                pos = core + new Vector2(Mathf.Cos(angle) * radius * 1.3f, Mathf.Sin(angle) * radius * 0.5f),
                vel = new Vector2(Random.Range(-12f, 12f), Random.Range(28f, 52f)),
                age = -delay,
                life = Random.Range(3.2f, 4.4f),
                size = size,
            };
            t.rectTransform.anchoredPosition = e.pos;
            embers.Add(e);
        }

        void SpawnProbe(Vector3 from, Vector3 to, Color color, string label, bool inbound, float life)
        {
            var go = new GameObject("Probe");
            go.transform.position = from;
            var glow = ZenStyle.Show("Glow", go.transform, quad, glowSoft, color);
            glow.transform.localScale = inbound ? new Vector3(0.75f, 0.95f, 1) : Vector3.one * 0.7f;
            var trail = go.AddComponent<TrailRenderer>();
            trail.sharedMaterial = glowLine;
            trail.time = 0.45f;
            trail.minVertexDistance = 0.05f;
            trail.widthCurve = new AnimationCurve(new Keyframe(0, 0.16f), new Keyframe(1, 0));
            trail.textureMode = LineTextureMode.Stretch;
            var g = new Gradient();
            g.SetKeys(new[] { new GradientColorKey(color, 0), new GradientColorKey(color, 1) },
                      new[] { new GradientAlphaKey(0.9f, 0), new GradientAlphaKey(0, 1) });
            trail.colorGradient = g;
            trail.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;

            var text = new GameObject("ProbeLabel", typeof(RectTransform)).AddComponent<Text>();
            text.transform.SetParent(layer, false);
            text.font = ZenStyle.MonoFont;
            text.fontSize = 14;
            text.alignment = TextAnchor.MiddleLeft;
            text.horizontalOverflow = HorizontalWrapMode.Overflow;
            text.raycastTarget = false;
            text.text = (inbound ? "<< " : ">> ") + label;
            text.color = color;
            probes.Add(new Probe { t = go.transform, glow = glow, trail = trail, label = text, from = from, to = to, life = life, color = color, inbound = inbound });
        }

        void SpawnPulse(Color color)
        {
            var r = ZenStyle.Show("Pulse", transform, ring, glowLine, color);
            r.transform.position = Vector3.zero;
            pulses.Add(new Pulse { r = r, color = color });
        }

        // ---- animation --------------------------------------------------------------------
        void Update()
        {
            float dt = Time.deltaTime;

            // while Zen is thinking, its topics keep drifting up
            if (Core != null && Core.State == "thinking" && topics.Count > 0 && Time.time > nextAmbient)
            {
                nextAmbient = Time.time + 0.45f;
                SpawnEmber(topics[topicIndex++ % topics.Count], 14 + Random.value * 6, 0);
            }

            for (int i = embers.Count - 1; i >= 0; i--)
            {
                var e = embers[i];
                e.age += dt;
                if (e.age < 0) continue;
                e.pos += e.vel * dt;
                e.vel.x += Mathf.Sin(e.age * 2.3f + i) * 6f * dt;   // a little wobble, like rising heat
                float a = Mathf.Clamp01(e.age / 0.4f) * Mathf.Clamp01((e.life - e.age) / 1.2f);
                e.text.color = e.text.color.WithAlpha(a * 0.85f);
                e.text.rectTransform.anchoredPosition = e.pos;
                e.text.rectTransform.localScale = Vector3.one * (1f - 0.25f * e.age / e.life);
                if (e.age >= e.life)
                {
                    Destroy(e.text.gameObject);
                    embers.RemoveAt(i);
                }
            }

            for (int i = probes.Count - 1; i >= 0; i--)
            {
                var p = probes[i];
                p.age += dt;
                float t = Mathf.Clamp01(p.age / p.life);
                float eased = p.inbound ? 1 - Mathf.Pow(1 - t, 3) : t * t * t;   // outbound accelerates, inbound settles
                var arc = Vector3.up * Mathf.Sin(t * Mathf.PI) * 1.5f;
                p.t.position = Vector3.Lerp(p.from, p.to, eased) + arc;
                p.glow.transform.rotation = Cam != null ? Cam.transform.rotation : Quaternion.identity;
                float alpha = p.inbound ? Mathf.Clamp01(t * 4) * Mathf.Clamp01((1 - t) * 6) : Mathf.Clamp01((1 - t) * 3);
                SetTint(p.glow, p.color, alpha);
                Vector2 screen = OnCanvas(p.t.position);
                p.label.rectTransform.anchoredPosition = screen + new Vector2(26, 10);
                p.label.color = p.color.WithAlpha(alpha * 0.9f);
                if (t >= 1)
                {
                    if (p.inbound && Core != null) Core.Burst();   // the card is absorbed
                    Destroy(p.t.gameObject);
                    Destroy(p.label.gameObject);
                    probes.RemoveAt(i);
                }
            }

            for (int i = pulses.Count - 1; i >= 0; i--)
            {
                var p = pulses[i];
                p.age += dt;
                float t = p.age / 1.1f;
                p.r.transform.localScale = Vector3.one * Mathf.Lerp(2.3f, 4.2f, 1 - Mathf.Pow(1 - t, 2));
                SetTint(p.r, p.color, (1 - t) * 0.8f);
                if (t >= 1)
                {
                    Destroy(p.r.gameObject);
                    pulses.RemoveAt(i);
                }
            }
        }

        Vector2 CoreOnCanvas() => OnCanvas(Core != null ? Core.transform.position : Vector3.zero);

        Vector2 OnCanvas(Vector3 world)
        {
            if (Cam == null || Canvas == null) return Vector2.zero;
            Vector3 screen = Cam.WorldToScreenPoint(world);
            RectTransformUtility.ScreenPointToLocalPointInRectangle(Canvas, screen, Cam, out var local);
            return local;
        }

        static MaterialPropertyBlock block;

        static void SetTint(Renderer r, Color c, float a)
        {
            if (block == null) block = new MaterialPropertyBlock();
            block.SetColor("_Color", c.WithAlpha(Mathf.Clamp01(a)));
            r.SetPropertyBlock(block);
        }
    }
}
