using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace Zen
{
    /// <summary>
    /// The memory palace: every memory and note is a star in 3D space, placed by
    /// mind.py so related memories cluster into constellations. Older memories
    /// drift further out and dim; important ones glow brighter.
    ///
    /// - Open it with the MEMORY PALACE button, the M key, or "show my memories".
    ///   Drag to orbit, scroll to zoom, hover a star to read it, Esc to leave.
    /// - When Zen recalls a memory mid-conversation, the camera flies to that star
    ///   and a beam of light connects it to the core: you see why it said what it said.
    /// - "Show me everything about my startup idea" flies through those memories in date order.
    ///
    /// This component also owns the camera, easing it between the core view and the palace.
    /// </summary>
    public class MemoryPalace : MonoBehaviour
    {
        public Camera Cam;
        public RectTransform Canvas;
        public HoloCore Core;
        public ZenPost Post;

        public static readonly Vector3 Centre = new Vector3(0, 48, 40);
        static readonly Vector3 CoreCamPos = new Vector3(0, -2.25f, -16.8f);

        public bool Active { get; private set; }

        class Star
        {
            public string id, text, kind, date;
            public Vector3 pos;
            public float importance, age, flash, dieStart = -1;
            public Transform t;
            public Renderer core, halo;
            public Text label;
            public Color color;
        }

        readonly List<Star> stars = new List<Star>();
        readonly List<Star> dying = new List<Star>();   // forgotten: dissolving, then gone
        ParticleSystem dust;
        readonly Dictionary<string, Star> byId = new Dictionary<string, Star>();
        readonly List<LineRenderer> links = new List<LineRenderer>();
        Transform root;
        Renderer deepField, nebula;
        Material glowSoft, glowLine;
        Mesh quad;
        LineRenderer beam, path;
        float beamUntil, beamStart;
        Star beamStar;

        // camera
        float yaw = 20, pitch = 10, dist = 26, homeDist = 26;
        Vector3 focus = Centre;
        Star peek;
        float peekUntil;
        readonly Queue<Star> tour = new Queue<Star>();
        readonly List<Vector3> tourPath = new List<Vector3>();
        Star tourStar;
        float tourNext;
        Vector3 lastMouse;

        // overlay
        CanvasGroup overlay;
        Text title, hint, cardTitle, cardBody;
        RectTransform card;
        CanvasGroup cardGroup;
        RectTransform labels;
        float overlayAlpha;

        void Start()
        {
            glowSoft = ZenStyle.Glow(ZenStyle.RadialGlow);
            glowLine = ZenStyle.Glow(ZenStyle.LineProfile);
            quad = ZenStyle.Quad(1);
            root = new GameObject("Stars").transform;
            root.SetParent(transform, false);
            root.position = Centre;
            beam = Line("Beam", 0.09f);
            BuildDeepField();
            BuildDissolve();
            path = Line("TourPath", 0.05f);
            BuildOverlay();
        }

        LineRenderer Line(string name, float width)
        {
            var go = new GameObject(name);
            go.transform.SetParent(transform, false);
            var lr = go.AddComponent<LineRenderer>();
            lr.sharedMaterial = glowLine;
            lr.widthMultiplier = width;
            lr.positionCount = 0;
            lr.useWorldSpace = true;
            lr.textureMode = LineTextureMode.Stretch;
            lr.alignment = LineAlignment.View;
            lr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            lr.numCapVertices = 4;
            return lr;
        }

        void BuildOverlay()
        {
            var go = new GameObject("PalaceOverlay", typeof(RectTransform), typeof(CanvasGroup));
            go.transform.SetParent(Canvas, false);
            go.transform.SetSiblingIndex(3);
            var rt = (RectTransform)go.transform;
            rt.anchorMin = Vector2.zero;
            rt.anchorMax = Vector2.one;
            rt.offsetMin = rt.offsetMax = Vector2.zero;
            overlay = go.GetComponent<CanvasGroup>();
            overlay.alpha = 0;
            overlay.blocksRaycasts = false;

            labels = NewRect("Labels", rt);
            labels.anchorMin = labels.anchorMax = labels.pivot = new Vector2(0.5f, 0.5f);

            title = NewText(rt, "MEMORY PALACE", 30, Color.white, TextAnchor.UpperCenter, FontStyle.Bold);
            Place(title.rectTransform, new Vector2(0.5f, 1), new Vector2(0, -110), new Vector2(900, 40));
            hint = NewText(rt, "", 15, ZenStyle.Dim, TextAnchor.UpperCenter, FontStyle.Normal);
            Place(hint.rectTransform, new Vector2(0.5f, 1), new Vector2(0, -150), new Vector2(1100, 24));

            card = NewRect("Card", rt);
            Place(card, new Vector2(0.5f, 1), new Vector2(0, -190), new Vector2(560, 120));
            cardGroup = card.gameObject.AddComponent<CanvasGroup>();
            cardGroup.alpha = 0;
            var bg = card.gameObject.AddComponent<Image>();
            bg.sprite = ZenStyle.WhiteSprite;
            bg.color = new Color(0.02f, 0.06f, 0.12f, 0.92f);
            bg.raycastTarget = false;
            var stripe = NewRect("Stripe", card);
            stripe.anchorMin = new Vector2(0, 0);
            stripe.anchorMax = new Vector2(0, 1);
            stripe.pivot = new Vector2(0, 0.5f);
            stripe.sizeDelta = new Vector2(4, 0);
            var si = stripe.gameObject.AddComponent<Image>();
            si.sprite = ZenStyle.WhiteSprite;
            si.color = ZenStyle.Teal;
            cardTitle = NewText(card, "", 13, ZenStyle.Teal, TextAnchor.UpperLeft, FontStyle.Bold);
            cardTitle.rectTransform.anchorMin = new Vector2(0, 1);
            cardTitle.rectTransform.anchorMax = new Vector2(1, 1);
            cardTitle.rectTransform.pivot = new Vector2(0, 1);
            cardTitle.rectTransform.anchoredPosition = new Vector2(22, -14);
            cardTitle.rectTransform.sizeDelta = new Vector2(-44, 20);
            cardBody = NewText(card, "", 19, Color.white, TextAnchor.UpperLeft, FontStyle.Normal);
            cardBody.rectTransform.anchorMin = Vector2.zero;
            cardBody.rectTransform.anchorMax = Vector2.one;
            cardBody.rectTransform.pivot = new Vector2(0, 1);
            cardBody.rectTransform.offsetMin = new Vector2(22, 12);
            cardBody.rectTransform.offsetMax = new Vector2(-22, -38);
        }

        /// <summary>Hundreds of faint far-off points around the palace: they shift as you orbit, so it feels like real space.</summary>
        void BuildDeepField()
        {
            var verts = new List<Vector3>();
            var uvs = new List<Vector2>();
            var cols = new List<Color>();
            var tris = new List<int>();
            var rnd = new System.Random(5);
            for (int i = 0; i < 700; i++)
            {
                var dir = new Vector3((float)rnd.NextDouble() * 2 - 1, (float)rnd.NextDouble() * 2 - 1, (float)rnd.NextDouble() * 2 - 1).normalized;
                var p = dir * (45 + (float)rnd.NextDouble() * 50);
                float sz = 0.12f + (float)rnd.NextDouble() * 0.3f;
                int k = verts.Count;
                // a little cross-shaped billboard made of two quads, so it reads from every angle
                var a = Vector3.Cross(dir, Vector3.up).normalized * sz;
                var b = Vector3.Cross(dir, a).normalized * sz;
                verts.AddRange(new[] { p - a - b, p + a - b, p - a + b, p + a + b });
                uvs.AddRange(new[] { new Vector2(0, 0), new Vector2(1, 0), new Vector2(0, 1), new Vector2(1, 1) });
                var c = Color.Lerp(ZenStyle.Cyan, Color.white, (float)rnd.NextDouble()).WithAlpha(0.15f + (float)rnd.NextDouble() * 0.5f);
                cols.AddRange(new[] { c, c, c, c });
                tris.AddRange(new[] { k, k + 2, k + 1, k + 1, k + 2, k + 3, k, k + 1, k + 2, k + 1, k + 3, k + 2 });
            }
            var m = new Mesh { name = "DeepField" };
            m.SetVertices(verts);
            m.SetUVs(0, uvs);
            m.SetColors(cols);
            m.SetTriangles(tris, 0);
            m.RecalculateBounds();
            deepField = ZenStyle.Show("DeepField", root, m, ZenStyle.Glow(ZenStyle.Dot), Color.white);
            nebula = ZenStyle.Show("Nebula", root, quad, ZenStyle.Soft(ZenStyle.RadialGlow), ZenStyle.Violet);
            nebula.transform.localScale = Vector3.one * 60;
        }

        // ---- data ---------------------------------------------------------------------
        public void SetMemories(List<object> list)
        {
            foreach (var s in stars)
            {
                Destroy(s.t.gameObject);
                Destroy(s.label.gameObject);
            }
            foreach (var l in links) Destroy(l.gameObject);
            stars.Clear();
            homeDist = 26;
            byId.Clear();
            links.Clear();
            if (list == null) return;
            foreach (var item in list)
            {
                if (!(item is Dictionary<string, object> m)) continue;
                var s = new Star
                {
                    id = m.Str("id"), text = m.Str("text"), kind = m.Str("kind"), date = m.Str("date"),
                    pos = new Vector3((float)m.Num("x"), (float)m.Num("y"), (float)m.Num("z")),
                    importance = (float)m.Num("importance", 0.4), age = (float)m.Num("age"),
                };
                s.color = s.kind == "note" ? ZenStyle.Amber : Color.Lerp(ZenStyle.Teal, ZenStyle.Cyan, Mathf.Repeat(s.pos.y * 0.1f, 1));
                var go = new GameObject("Star " + s.id);
                go.transform.SetParent(root, false);
                go.transform.localPosition = s.pos;
                s.t = go.transform;
                s.halo = ZenStyle.Show("Halo", s.t, quad, glowSoft, s.color);
                s.halo.transform.localScale = Vector3.one * (2.6f + s.importance * 3.6f);
                s.core = ZenStyle.Show("Core", s.t, quad, glowSoft, Color.white);
                s.core.transform.localScale = Vector3.one * (0.55f + s.importance * 0.8f);
                s.label = NewText(labels, Short(s.text), 13, s.color, TextAnchor.MiddleLeft, FontStyle.Bold);
                s.label.horizontalOverflow = HorizontalWrapMode.Overflow;
                s.label.rectTransform.pivot = new Vector2(0, 0.5f);
                s.label.rectTransform.sizeDelta = new Vector2(10, 20);
                stars.Add(s);
                byId[s.id] = s;
                homeDist = Mathf.Max(homeDist, s.pos.magnitude * 3.9f + 8);   // far enough back to see every star
            }
            // constellations: join each star to its two nearest neighbours
            var done = new HashSet<string>();
            foreach (var s in stars)
            {
                var near = new List<Star>(stars);
                near.Remove(s);
                near.Sort((a, b) => (a.pos - s.pos).sqrMagnitude.CompareTo((b.pos - s.pos).sqrMagnitude));
                for (int i = 0; i < Mathf.Min(2, near.Count); i++)
                {
                    var o = near[i];
                    if ((o.pos - s.pos).magnitude > 7.5f) break;
                    string key = string.CompareOrdinal(s.id, o.id) < 0 ? s.id + o.id : o.id + s.id;
                    if (!done.Add(key)) continue;
                    var lr = Line("Link", 0.035f);
                    lr.positionCount = 2;
                    lr.SetPosition(0, Centre + s.pos);
                    lr.SetPosition(1, Centre + o.pos);
                    var c = Color.Lerp(s.color, o.color, 0.5f).WithAlpha(0.45f);
                    lr.startColor = lr.endColor = c;
                    links.Add(lr);
                }
            }
        }

        static string Short(string text)
        {
            var words = (text ?? "").Split(' ');
            return words.Length <= 4 ? text : string.Join(" ", words, 0, 4) + "…";
        }

        /// <summary>Zen used these memories: light them up and connect them to the answer.</summary>
        public void Recalled(List<object> ids)
        {
            if (ids == null) return;
            Star first = null;
            foreach (var id in ids)
                if (id != null && byId.TryGetValue(id.ToString(), out var s))
                {
                    s.flash = 1f;
                    if (first == null) first = s;
                }
            if (first == null) return;
            beamStar = first;
            beamStart = Time.time;
            beamUntil = Time.time + 3.2f;
            if (!Active)
            {
                peek = first;              // fly over for a moment, then come back
                peekUntil = Time.time + 2.6f;
            }
            Post?.Glitch(0.4f);
        }

        /// <summary>The forget ritual: the camera flies to each forgotten star, it swells, then bursts into dust and is gone.</summary>
        public void Forget(List<object> ids)
        {
            if (ids == null) return;
            Star first = null;
            foreach (var id in ids)
            {
                if (id == null || !byId.TryGetValue(id.ToString(), out var s) || s.dieStart >= 0) continue;
                s.dieStart = Time.time;
                stars.Remove(s);
                byId.Remove(s.id);
                dying.Add(s);
                if (first == null) first = s;
            }
            if (first == null) return;
            if (!Active)
            {
                peek = first;
                peekUntil = Time.time + 3.6f;
            }
            Post?.Glitch(0.6f);
        }

        void BuildDissolve()
        {
            var go = new GameObject("Dissolve");
            go.transform.SetParent(transform, false);
            dust = go.AddComponent<ParticleSystem>();
            dust.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = dust.main;
            main.loop = false;
            main.playOnAwake = false;
            main.startLifetime = new ParticleSystem.MinMaxCurve(1.2f, 2.8f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(0.8f, 4.5f);
            main.startSize = new ParticleSystem.MinMaxCurve(0.08f, 0.26f);
            main.maxParticles = 800;
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            var emission = dust.emission;
            emission.rateOverTime = 0;
            var shape = dust.shape;
            shape.shapeType = ParticleSystemShapeType.Sphere;
            shape.radius = 0.4f;
            var noise = dust.noise;
            noise.enabled = true;
            noise.strength = 0.6f;
            var fade = dust.colorOverLifetime;
            fade.enabled = true;
            var g = new Gradient();
            g.SetKeys(new[] { new GradientColorKey(Color.white, 0), new GradientColorKey(Color.white, 1) },
                      new[] { new GradientAlphaKey(1, 0), new GradientAlphaKey(0, 1) });
            fade.color = g;
            go.GetComponent<ParticleSystemRenderer>().sharedMaterial = ZenStyle.Glow(ZenStyle.Dot);
        }

        void UpdateDying(Quaternion rot)
        {
            for (int i = dying.Count - 1; i >= 0; i--)
            {
                var s = dying[i];
                float t = Time.time - s.dieStart;
                const float Swell = 1.1f, Fade = 1.6f;
                if (t < Swell)   // it brightens and swells, so you see which one is going
                {
                    float k = t / Swell;
                    s.t.localScale = Vector3.one * (1 + 0.8f * k);
                    Set(s.halo, Color.Lerp(s.color, Color.white, k), 0.5f + 0.5f * k);
                    Set(s.core, Color.white * 2.5f, 1);
                }
                else
                {
                    if (s.label != null && s.label.gameObject.activeSelf)
                    {
                        s.label.gameObject.SetActive(false);
                        var main = dust.main;
                        main.startColor = new ParticleSystem.MinMaxGradient(s.color, Color.white);
                        dust.transform.position = Centre + s.pos;
                        dust.Emit(220);   // and bursts into dust
                        Post?.Glitch(0.5f);
                    }
                    float k = Mathf.Clamp01((t - Swell) / Fade);
                    s.t.localScale = Vector3.one * (1.8f + 1.5f * k);
                    Set(s.halo, s.color, 0.6f * (1 - k) * (1 - k));
                    Set(s.core, Color.white, 1 - k);
                    if (k >= 1)
                    {
                        Destroy(s.t.gameObject);
                        if (s.label != null) Destroy(s.label.gameObject);
                        dying.RemoveAt(i);
                        continue;
                    }
                }
                s.halo.transform.rotation = s.core.transform.rotation = rot;
            }
        }

        /// <summary>Fly through these memories in order (a guided tour).</summary>
        public void Tour(List<object> ids, string topic)
        {
            tour.Clear();
            tourPath.Clear();
            path.positionCount = 0;
            if (ids != null)
                foreach (var id in ids)
                    if (id != null && byId.TryGetValue(id.ToString(), out var s)) tour.Enqueue(s);
            if (tour.Count == 0) return;
            Show(true);
            title.text = "MEMORY PALACE  ·  " + (topic ?? "").ToUpperInvariant();
            tourNext = Time.time + 1.2f;   // let the camera arrive first
        }

        public void Show(bool on)
        {
            if (on == Active) return;
            Active = on;
            if (!on)
            {
                tour.Clear();
                tourStar = null;
                path.positionCount = 0;
            }
            else
            {
                focus = Centre;
                dist = homeDist;
            }
            Post?.Glitch(0.8f);
        }

        public void Toggle() => Show(!Active);

        // ---- every frame --------------------------------------------------------------
        void Update()
        {
            float dt = Time.deltaTime;
            if (Active)
            {
                if (Input.GetKeyDown(KeyCode.Escape)) Show(false);
                HandleMouse();
                AdvanceTour();
                if (tour.Count == 0 && tourStar == null) yaw += dt * 4f;   // slow drift when idle
            }

            var rot = Cam != null ? Cam.transform.rotation : Quaternion.identity;
            foreach (var s in stars)
            {
                s.flash = Mathf.Max(0, s.flash - dt * 0.35f);
                float dim = Mathf.Lerp(1f, 0.35f, Mathf.Clamp01(s.age / 90f));      // older memories fade
                float twinkle = 0.85f + 0.15f * Mathf.Sin(Time.time * 2.1f + s.pos.x * 3);
                bool lit = s == tourStar || s.flash > 0;
                Set(s.halo, s.color, (0.18f + 0.25f * s.importance) * dim * twinkle + s.flash * 0.3f + (s == tourStar ? 0.15f : 0));
                Set(s.core, Color.Lerp(Color.white, s.color, 0.25f) * 2.2f, (0.6f + 0.4f * s.importance) * dim + (lit ? 0.4f : 0));   // HDR: blooms
                s.t.localScale = Vector3.one * (1 + s.flash * 0.35f + (s == tourStar ? 0.2f : 0));
                s.halo.transform.rotation = s.core.transform.rotation = rot;
            }

            UpdateDying(rot);
            float shown = Away ? 1 : 0;   // the deep field only while we are here, so it never shows behind the core
            Set(deepField, Color.white, shown * 0.9f);
            Set(nebula, Color.Lerp(ZenStyle.Violet, ZenStyle.Cyan, 0.3f), shown * 0.12f);
            nebula.transform.rotation = rot;
            UpdateBeam();
            UpdateOverlay(dt);
        }

        void HandleMouse()
        {
            bool overUi = UnityEngine.EventSystems.EventSystem.current != null
                          && UnityEngine.EventSystems.EventSystem.current.IsPointerOverGameObject();
            if (Input.GetMouseButtonDown(0) || Input.GetMouseButtonDown(1)) lastMouse = Input.mousePosition;
            if ((Input.GetMouseButton(0) || Input.GetMouseButton(1)) && !overUi)
            {
                var d = Input.mousePosition - lastMouse;
                yaw += d.x * 0.25f;
                pitch = Mathf.Clamp(pitch - d.y * 0.2f, -60, 60);
                lastMouse = Input.mousePosition;
            }
            float scroll = Input.mouseScrollDelta.y;
            if (Mathf.Abs(scroll) > 0.01f && !overUi) dist = Mathf.Clamp(dist * (1 - scroll * 0.1f), 6, 90);
        }

        void AdvanceTour()
        {
            if (Time.time < tourNext) return;
            if (tour.Count > 0)
            {
                tourStar = tour.Dequeue();
                tourStar.flash = 1;
                tourPath.Add(Centre + tourStar.pos);
                path.positionCount = tourPath.Count;
                path.SetPositions(tourPath.ToArray());
                path.startColor = path.endColor = ZenStyle.Teal.WithAlpha(0.8f);
                focus = Centre + tourStar.pos;
                dist = 17;
                tourNext = Time.time + 3.8f;
                Post?.Glitch(0.25f);
            }
            else if (tourStar != null)
            {
                tourStar = null;   // tour finished: back to the whole palace
                focus = Centre;
                dist = homeDist;
            }
        }

        void UpdateBeam()
        {
            float t = beamUntil > Time.time ? 1 - (Time.time - beamStart) / (beamUntil - beamStart) : 0;
            if (t <= 0 || beamStar == null)
            {
                beam.positionCount = 0;
                return;
            }
            // a beam of light from the memory down to the core, where the answer comes from
            var from = Centre + beamStar.pos;
            var to = Core != null ? Core.transform.position : Vector3.zero;
            beam.positionCount = 12;
            for (int i = 0; i < 12; i++)
            {
                float k = i / 11f;
                beam.SetPosition(i, Vector3.Lerp(from, to, k) + Vector3.forward * Mathf.Sin(k * Mathf.PI) * 6f);
            }
            var c = Color.Lerp(ZenStyle.Teal, Color.white, 0.3f).WithAlpha(Mathf.Clamp01(t * 2));
            beam.startColor = c;
            beam.endColor = c.WithAlpha(c.a * 0.4f);
        }

        void UpdateOverlay(float dt)
        {
            overlayAlpha = Mathf.MoveTowards(overlayAlpha, Active ? 1 : 0, dt * 2.5f);
            overlay.alpha = overlayAlpha;
            if (overlayAlpha <= 0) return;
            if (tourStar == null && tour.Count == 0) title.text = "MEMORY PALACE";
            hint.text = stars.Count == 0
                ? "No memories yet. Say “remember that …” and each one will appear here as a star."
                : $"{stars.Count} MEMORIES  ·  DRAG TO ORBIT  ·  SCROLL TO ZOOM  ·  HOVER A STAR  ·  ESC OR M TO LEAVE";

            // label the brightest stars, and find the one under the mouse
            Star hovered = null;
            float best = 36f;
            var ranked = new List<Star>(stars);
            ranked.Sort((a, b) => (b.importance - b.age / 200f).CompareTo(a.importance - a.age / 200f));
            var showLabel = new HashSet<Star>(ranked.GetRange(0, Mathf.Min(12, ranked.Count)));
            foreach (var s in stars)
            {
                Vector3 screen = Cam.WorldToScreenPoint(Centre + s.pos);
                bool visible = screen.z > 0;
                if (visible)
                {
                    float d = Vector2.Distance(screen, Input.mousePosition);
                    if (d < best) { best = d; hovered = s; }
                    RectTransformUtility.ScreenPointToLocalPointInRectangle(Canvas, screen, Cam, out var local);
                    s.label.rectTransform.anchoredPosition = local + new Vector2(18, 0);
                }
                s.label.gameObject.SetActive(visible && (showLabel.Contains(s) || s == hovered || s == tourStar));
            }

            var shown = tourStar ?? hovered;
            cardGroup.alpha = Mathf.MoveTowards(cardGroup.alpha, shown != null ? 1 : 0, dt * 6);
            if (shown != null)
            {
                cardTitle.text = (shown.kind == "note" ? "NOTE" : "MEMORY") + (string.IsNullOrEmpty(shown.date) ? "" : "  ·  " + shown.date)
                                 + $"  ·  IMPORTANCE {shown.importance * 100:0}%";
                cardBody.text = shown.text;
            }
        }

        void LateUpdate()
        {
            if (Cam == null) return;
            Vector3 wantPos;
            Quaternion wantRot;
            if (Active)
            {
                wantPos = focus + Quaternion.Euler(pitch, yaw, 0) * new Vector3(0, 0, -dist);
                // look a little below the stars, so they sit in the open space above the conversation
                wantRot = Quaternion.LookRotation(focus - wantPos) * Quaternion.Euler(3, 0, 0);
            }
            else if (peek != null && Time.time < peekUntil)
            {
                var target = Centre + peek.pos;
                wantPos = target + new Vector3(0, -3, -19);
                wantRot = Quaternion.LookRotation(target - wantPos);
            }
            else
            {
                peek = null;
                wantPos = CoreCamPos;
                wantRot = Quaternion.identity;
            }
            float k = 1 - Mathf.Exp(-Time.deltaTime * (Active || peek != null ? 2.2f : 2.8f));
            Cam.transform.position = Vector3.Lerp(Cam.transform.position, wantPos, k);
            Cam.transform.rotation = Quaternion.Slerp(Cam.transform.rotation, wantRot, k);
        }

        /// <summary>True while the camera is away from the core (palace open, or peeking at a memory).</summary>
        public bool Away => Active || (peek != null && Time.time < peekUntil)
                            || (Cam != null && (Cam.transform.position - CoreCamPos).sqrMagnitude > 4f);

        // ---- helpers --------------------------------------------------------------------
        static MaterialPropertyBlock block;

        static void Set(Renderer r, Color c, float a)
        {
            if (block == null) block = new MaterialPropertyBlock();
            block.SetColor("_Color", c.WithAlpha(Mathf.Clamp01(a)));
            r.SetPropertyBlock(block);
        }

        static RectTransform NewRect(string name, Transform parent)
        {
            var go = new GameObject(name, typeof(RectTransform));
            go.transform.SetParent(parent, false);
            return (RectTransform)go.transform;
        }

        static void Place(RectTransform rt, Vector2 anchor, Vector2 pos, Vector2 size)
        {
            rt.anchorMin = rt.anchorMax = anchor;
            rt.pivot = new Vector2(0.5f, 1);
            rt.anchoredPosition = pos;
            rt.sizeDelta = size;
        }

        static Text NewText(Transform parent, string text, int size, Color color, TextAnchor anchor, FontStyle style)
        {
            var t = NewRect("Text", parent).gameObject.AddComponent<Text>();
            t.font = ZenStyle.UiFont;
            t.text = text;
            t.fontSize = size;
            t.color = color;
            t.alignment = anchor;
            t.fontStyle = style;
            t.raycastTarget = false;
            t.horizontalOverflow = HorizontalWrapMode.Wrap;
            t.verticalOverflow = VerticalWrapMode.Overflow;
            return t;
        }
    }
}
