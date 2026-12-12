using System.Collections.Generic;
using UnityEngine;

namespace Zen
{
    /// <summary>
    /// The holographic core in the middle of the screen: Zen's "face".
    ///
    /// Layers, from the inside out: a breathing heart glow, a cloud of sparks on a
    /// sphere, dashed and solid rings tilted at different angles, orbiting lights,
    /// and a clock-face of ticks. Colour, speed and motion follow Zen's state:
    /// slow and dim when asleep, teal and wide open when listening, amber and
    /// swirling when thinking, rippling with the voice when speaking.
    /// </summary>
    public class HoloCore : MonoBehaviour
    {
        class Ring
        {
            public Transform t;
            public Renderer line, halo;
            public Vector3 axis;
            public float speed;       // degrees per second at spin 1
            public float alpha;
        }

        class Orbiter
        {
            public Transform t;
            public Renderer r;
            public Transform ring;
            public float radius, speed, phase;
        }

        public string State = "starting";
        public float Level;          // 0..1 extra liveliness, e.g. while text is arriving
        public float Voice;          // 0..1 loudness of Zen's voice right now
        public float Mic;            // 0..1 loudness of the microphone right now
        public float FocusProgress = -1;   // 0..1 through a focus session, or -1 for none
        public float Valence;              // -1 sad .. 1 happy (from the last reply)
        public float Arousal = 0.3f;       // 0 calm .. 1 excited
        public float Confidence = 1f;      // 0 unsure .. 1 sure: below ~0.7 the core flickers
        public readonly float[] Bands = new float[8];   // Zen's voice spectrum, low to high
        float flicker = 1f;

        /// <summary>A bloom of light: Zen found an answer.</summary>
        public void Burst() => pulse = Mathf.Max(pulse, 1f);

        const int Bars = 120;
        Mesh wave, focusArc;
        Renderer waveRenderer, focusRenderer, focusTrack;
        Vector3[] waveVerts;
        float voiceSmooth, micSmooth, shownFocus = -2;

        readonly List<Ring> rings = new List<Ring>();
        readonly List<Orbiter> orbiters = new List<Orbiter>();
        Renderer heart, heartCore, haze, flare;
        ParticleSystem sparks;
        ParticleSystem.Particle[] points;
        Vector3[] basePoints;
        Material glowLine, glowSoft;
        Color color;
        float spin = 0.6f, energy = 0.5f, time;
        float pulse;                 // a short flash when the state changes
        string lastState;

        void Start()
        {
            glowLine = ZenStyle.Glow(ZenStyle.LineProfile);
            glowSoft = ZenStyle.Glow(ZenStyle.RadialGlow);
            var mood = ZenStyle.MoodFor(State);
            color = mood.color;
            Build();
        }

        // ---- construction ------------------------------------------------------------
        void Build()
        {
            var quad = ZenStyle.Quad(1);
            haze = ZenStyle.Show("Haze", transform, quad, glowSoft, color);
            haze.transform.localScale = Vector3.one * 7.5f;
            heart = ZenStyle.Show("Heart", transform, quad, glowSoft, color);
            heartCore = ZenStyle.Show("HeartCore", transform, quad, glowSoft, Color.white);
            flare = ZenStyle.Show("Flare", transform, quad, glowSoft, color);
            flare.transform.localScale = new Vector3(9f, 0.07f, 1);

            // Rings: radius, width, shape, tilt, spin axis, speed, brightness
            AddRing("ClockFace", ZenStyle.Ticks(2.32f, 120, 0.07f, 0.012f, 10), Vector3.zero, Vector3.forward, -4f, 0.55f, false);
            AddRing("OuterArcs", ZenStyle.Arcs(2.12f, 0.055f, new[] { new Vector2(0, 74), new Vector2(120, 74), new Vector2(240, 74) }),
                    Vector3.zero, Vector3.forward, 26f, 0.95f, true);
            AddRing("OuterThin", ZenStyle.Circle(2.2f, 0.01f), Vector3.zero, Vector3.forward, 0, 0.35f, false);
            AddRing("Dashes", ZenStyle.Dashes(1.86f, 0.028f, 48, 0.55f), Vector3.zero, Vector3.forward, -18f, 0.6f, false);
            AddRing("OrbitA", ZenStyle.Circle(1.62f, 0.018f), new Vector3(72, 0, 18), Vector3.forward, 34f, 0.7f, true);
            AddRing("OrbitB", ZenStyle.Circle(1.48f, 0.016f), new Vector3(-64, 28, 0), Vector3.forward, -28f, 0.6f, true);
            AddRing("OrbitC", ZenStyle.Arcs(1.34f, 0.03f, new[] { new Vector2(0, 150), new Vector2(200, 90) }),
                    new Vector3(15, -70, 0), Vector3.forward, 48f, 0.75f, true);
            AddRing("Inner", ZenStyle.Dashes(1.08f, 0.02f, 16, 0.4f), Vector3.zero, Vector3.forward, 60f, 0.7f, false);
            AddRing("Equator", ZenStyle.Circle(3.05f, 0.008f), new Vector3(78, 0, 0), Vector3.forward, 6f, 0.3f, false);

            AddOrbiter(rings[4].t, 1.62f, 70f, 0f);
            AddOrbiter(rings[5].t, 1.48f, -55f, 2.1f);
            AddOrbiter(rings[6].t, 1.34f, 90f, 4.0f);
            AddOrbiter(rings[8].t, 3.05f, 22f, 1.0f);

            BuildSparks();
            BuildWave();

            focusTrack = ZenStyle.Show("FocusTrack", transform, ZenStyle.Circle(2.68f, 0.012f), glowLine, ZenStyle.Teal);
            focusArc = new Mesh { name = "FocusArc" };
            focusRenderer = ZenStyle.Show("FocusArc", transform, focusArc, glowLine, ZenStyle.Teal);
        }

        /// <summary>A ring of bars around the core that moves with Zen's voice and your microphone.</summary>
        void BuildWave()
        {
            wave = new Mesh { name = "VoiceWave" };
            waveVerts = new Vector3[Bars * 4];
            var uvs = new Vector2[Bars * 4];
            var tris = new int[Bars * 6];
            for (int i = 0; i < Bars; i++)
            {
                int v = i * 4;
                uvs[v] = new Vector2(0, 0); uvs[v + 1] = new Vector2(0, 1);
                uvs[v + 2] = new Vector2(1, 0); uvs[v + 3] = new Vector2(1, 1);
                int t = i * 6;
                tris[t] = v; tris[t + 1] = v + 1; tris[t + 2] = v + 2;
                tris[t + 3] = v + 1; tris[t + 4] = v + 3; tris[t + 5] = v + 2;
            }
            wave.vertices = waveVerts;
            wave.uv = uvs;
            wave.triangles = tris;
            wave.bounds = new Bounds(Vector3.zero, Vector3.one * 8);
            waveRenderer = ZenStyle.Show("VoiceWave", transform, wave, glowLine, color);
        }

        void UpdateWave(float dt)
        {
            const float inner = 2.5f, width = 0.022f;
            float spectrum = 0;
            foreach (var b in Bands) spectrum += b;
            spectrum /= Bands.Length;
            float amp = voiceSmooth * 0.65f + micSmooth * 0.45f + (State == "listening" ? 0.05f : 0f) + pulse * 0.15f;
            for (int i = 0; i < Bars; i++)
            {
                // mirror left and right so the shape is symmetrical, like a spectrum
                float k = Mathf.Min(i, Bars - i) / (float)(Bars / 2);
                float shape = 0.55f * Mathf.Abs(Mathf.Sin(k * 9.1f + time * 8.3f))
                            + 0.30f * Mathf.Abs(Mathf.Sin(k * 23.7f - time * 5.1f))
                            + 0.15f * Mathf.Abs(Mathf.Sin(k * 41.3f + time * 13.7f));
                if (spectrum > 0.02f)
                {
                    // real voice spectrum: low notes at the top of the ring, high notes at the bottom
                    float pos = k * (Bands.Length - 1);
                    int b = Mathf.Min(Bands.Length - 2, (int)pos);
                    float band = Mathf.Lerp(Bands[b], Bands[b + 1], pos - b);
                    shape = Mathf.Lerp(shape, band * (0.8f + 0.2f * Mathf.Sin(i * 1.7f + time * 20f)) * 1.6f, 0.8f);
                }
                float h = 0.012f + amp * shape * (1.1f - k * 0.5f);
                float a = (i + 0.5f) / Bars * Mathf.PI * 2 + Mathf.PI / 2;
                var dir = new Vector3(Mathf.Cos(a), Mathf.Sin(a), 0);
                var side = new Vector3(-dir.y, dir.x, 0) * width;
                Vector3 p0 = dir * inner, p1 = dir * (inner + h);
                int v = i * 4;
                waveVerts[v] = p0 - side; waveVerts[v + 1] = p0 + side;
                waveVerts[v + 2] = p1 - side; waveVerts[v + 3] = p1 + side;
            }
            wave.vertices = waveVerts;
            Tint(waveRenderer, Color.Lerp(color, Color.white, 0.25f), 0.25f + 0.75f * Mathf.Clamp01(amp * 2.5f));
        }

        void UpdateFocus(float dt)
        {
            bool on = FocusProgress >= 0;
            Tint(focusTrack, ZenStyle.Teal, on ? 0.18f : 0f);
            if (!on) { Tint(focusRenderer, ZenStyle.Teal, 0f); return; }
            float p = Mathf.Clamp01(FocusProgress);
            if (Mathf.Abs(p - shownFocus) > 0.001f)
            {
                shownFocus = p;
                var arc = ZenStyle.Arcs(2.68f, 0.05f, new[] { new Vector2(90, -360 * Mathf.Max(0.002f, 1 - p)) }, 2f);
                focusArc.Clear();
                focusArc.vertices = arc.vertices;
                focusArc.uv = arc.uv;
                focusArc.triangles = arc.triangles;
                focusArc.RecalculateBounds();
                Destroy(arc);
            }
            Tint(focusRenderer, ZenStyle.Teal, 0.75f + 0.25f * Mathf.Sin(time * 2f));
        }

        void AddRing(string name, Mesh mesh, Vector3 tilt, Vector3 axis, float speed, float alpha, bool halo)
        {
            var holder = new GameObject(name).transform;
            holder.SetParent(transform, false);
            holder.localRotation = Quaternion.Euler(tilt);
            var ring = new Ring { t = holder, axis = axis, speed = speed, alpha = alpha };
            ring.line = ZenStyle.Show("Line", holder, mesh, glowLine, color);
            if (halo)
            {
                // the same shape, drawn wide and faint: a cheap bloom
                ring.halo = ZenStyle.Show("Halo", holder, mesh, glowLine, color);
                ring.halo.transform.localScale = Vector3.one * 1.004f;
                ring.halo.GetComponent<MeshFilter>().sharedMesh = Widen(mesh, 7f);
            }
            rings.Add(ring);
        }

        static Mesh Widen(Mesh m, float factor)
        {
            // move each vertex pair (inner/outer edge) apart around its midpoint
            var v = m.vertices;
            for (int i = 0; i + 1 < v.Length; i += 2)
            {
                var mid = (v[i] + v[i + 1]) / 2;
                v[i] = mid + (v[i] - mid) * factor;
                v[i + 1] = mid + (v[i + 1] - mid) * factor;
            }
            var w = Instantiate(m);
            w.vertices = v;
            w.RecalculateBounds();
            return w;
        }

        void AddOrbiter(Transform ring, float radius, float speed, float phase)
        {
            var r = ZenStyle.Show("Orbiter", ring, ZenStyle.Quad(1), glowSoft, Color.white);
            r.transform.localScale = Vector3.one * 0.34f;
            orbiters.Add(new Orbiter { t = r.transform, r = r, ring = ring, radius = radius, speed = speed, phase = phase });
        }

        void BuildSparks()
        {
            const int n = 520;
            var go = new GameObject("Sparks");
            go.transform.SetParent(transform, false);
            sparks = go.AddComponent<ParticleSystem>();
            sparks.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = sparks.main;
            main.loop = false;
            main.playOnAwake = false;
            main.maxParticles = n;
            main.simulationSpace = ParticleSystemSimulationSpace.Local;
            main.startLifetime = 1e6f;
            main.startSpeed = 0;
            var emission = sparks.emission;
            emission.enabled = false;
            var shape = sparks.shape;
            shape.enabled = false;
            var renderer = go.GetComponent<ParticleSystemRenderer>();
            renderer.sharedMaterial = ZenStyle.Glow(ZenStyle.Dot);
            renderer.renderMode = ParticleSystemRenderMode.Billboard;
            renderer.minParticleSize = 0;
            renderer.maxParticleSize = 0.05f;

            // points spread evenly over a sphere (a Fibonacci spiral)
            basePoints = new Vector3[n];
            points = new ParticleSystem.Particle[n];
            float golden = Mathf.PI * (3 - Mathf.Sqrt(5));
            for (int i = 0; i < n; i++)
            {
                float y = 1 - (i + 0.5f) / n * 2;
                float r = Mathf.Sqrt(1 - y * y);
                float a = golden * i;
                basePoints[i] = new Vector3(Mathf.Cos(a) * r, y, Mathf.Sin(a) * r);
                points[i].startLifetime = 1e6f;
                points[i].remainingLifetime = 1e6f;
                points[i].startSize = 0.03f;
            }
            sparks.Play();
        }

        // ---- animation ---------------------------------------------------------------
        void Update()
        {
            float dt = Mathf.Min(Time.deltaTime, 0.1f);
            time += dt;
            if (State != lastState)
            {
                if (lastState != null) pulse = 1f;
                lastState = State;
            }
            pulse = Mathf.Max(0, pulse - dt * 1.8f);

            var mood = ZenStyle.MoodFor(State);
            float k = 1 - Mathf.Exp(-dt * 3.5f);     // smooth, frame-rate independent easing
            // emotion engine: happy replies warm the core towards mint, worried ones cool it to violet,
            // excitement speeds it up (thinking and listening keep their own colours)
            var target = mood.color;
            if (State == "idle" || State == "speaking" || State == "sleeping")
                target = Color.Lerp(target, Valence >= 0 ? ZenStyle.Hex("#7dffd6") : ZenStyle.Violet, Mathf.Abs(Valence) * 0.45f);
            color = Color.Lerp(color, target, k);
            spin = Mathf.Lerp(spin, mood.spin * (0.8f + Arousal * 0.7f), k);
            energy = Mathf.Lerp(energy, Mathf.Clamp01(mood.energy + Level * 0.3f + Arousal * 0.15f), k);
            // when Zen isn't sure, it literally flickers
            float doubt = Mathf.Clamp01((0.7f - Confidence) / 0.5f);
            float noise = Mathf.PerlinNoise(time * 9f, 0.37f);
            flicker = doubt > 0 ? 1f - doubt * 0.55f * (noise > 0.55f ? 1f : noise * 0.6f) : 1f;

            // follow the real voice/mic: rise fast, fall slowly, like a VU meter
            voiceSmooth = Voice > voiceSmooth ? Mathf.Lerp(voiceSmooth, Voice, 1 - Mathf.Exp(-dt * 30)) : Mathf.Lerp(voiceSmooth, Voice, 1 - Mathf.Exp(-dt * 6));
            micSmooth = Mic > micSmooth ? Mathf.Lerp(micSmooth, Mic, 1 - Mathf.Exp(-dt * 30)) : Mathf.Lerp(micSmooth, Mic, 1 - Mathf.Exp(-dt * 6));
            float fakeBeat = State == "speaking" ? Mathf.Abs(Mathf.Sin(time * 7.5f)) * 0.6f + Mathf.Abs(Mathf.Sin(time * 13.1f)) * 0.4f
                           : State == "listening" ? 0.5f + 0.5f * Mathf.Sin(time * 4f)
                           : 0.5f + 0.5f * Mathf.Sin(time * 1.6f);
            float heard = Mathf.Clamp01(Mathf.Max(voiceSmooth * 1.6f, micSmooth * 1.4f));
            float beat = Mathf.Lerp(fakeBeat, heard, heard > 0.02f ? 0.85f : 0f);

            // the heart: a soft glow that breathes, with a white-hot middle
            float heartSize = 1.55f + 0.35f * energy + 0.35f * beat * energy + pulse * 0.9f;
            heart.transform.localScale = Vector3.one * heartSize * 1.6f;
            Tint(heart, color, (0.55f + 0.35f * energy) * flicker);
            heartCore.transform.localScale = Vector3.one * (0.55f + 0.25f * beat * energy);
            Tint(heartCore, Color.Lerp(color, Color.white, 0.75f), 0.35f + 0.4f * energy);
            Tint(haze, color, 0.06f + 0.06f * energy + pulse * 0.1f);
            Tint(flare, color, 0.05f + 0.12f * energy * beat + pulse * 0.25f);

            foreach (var ring in rings)
            {
                ring.t.Rotate(ring.axis, ring.speed * spin * dt, Space.Self);
                float a = (ring.alpha * (0.35f + 0.65f * energy) + pulse * 0.3f) * flicker;
                Tint(ring.line, color, a);
                if (ring.halo != null) Tint(ring.halo, color, a * 0.16f);
            }

            foreach (var o in orbiters)
            {
                float ang = (o.phase + time * o.speed * Mathf.Deg2Rad * Mathf.Max(0.4f, spin));
                o.t.localPosition = new Vector3(Mathf.Cos(ang), Mathf.Sin(ang), 0) * o.radius;
                o.t.rotation = Quaternion.identity;   // always face the camera
                Tint(o.r, Color.Lerp(color, Color.white, 0.5f), 0.5f + 0.5f * energy);
            }

            UpdateSparks(beat);
            UpdateWave(dt);
            UpdateFocus(dt);
            // the whole core sways gently, so the tilted rings show their depth
            transform.localRotation = Quaternion.Euler(Mathf.Sin(time * 0.21f) * 9f, Mathf.Sin(time * 0.17f) * 16f, 0);
            heart.transform.rotation = heartCore.transform.rotation = haze.transform.rotation = flare.transform.rotation = Quaternion.identity;
        }

        void UpdateSparks(float beat)
        {
            if (sparks == null) return;
            float radius = 0.92f + 0.12f * energy;
            float swirl = State == "thinking" ? 1.6f : 0.25f;
            var c = Color.Lerp(color, Color.white, 0.3f);
            for (int i = 0; i < basePoints.Length; i++)
            {
                var p = basePoints[i];
                // spin each latitude at a different speed when thinking
                float twist = time * swirl * (0.6f + p.y * p.y);
                float cs = Mathf.Cos(twist), sn = Mathf.Sin(twist);
                p = new Vector3(p.x * cs - p.z * sn, p.y, p.x * sn + p.z * cs);

                float wave = 0;
                if (State == "speaking")
                {
                    // each latitude of the sphere listens to one frequency band: the voice becomes visible
                    int band = Mathf.Clamp((int)((p.y + 1) * 0.5f * Bands.Length), 0, Bands.Length - 1);
                    wave = Mathf.Sin(time * 11f - p.y * 6f) * 0.06f * beat + Bands[band] * 0.22f * Mathf.Abs(Mathf.Sin(time * 17f + i * 0.31f));
                }
                else if (State == "listening") wave = Mathf.Sin(time * 5f + i) * 0.04f + 0.08f * beat;
                else wave = Mathf.Sin(time * 1.3f + i * 0.37f) * 0.02f;
                points[i].position = p * (radius + wave + pulse * 0.25f);

                float twinkle = 0.55f + 0.45f * Mathf.Sin(time * 3f + i * 12.9898f);
                points[i].startColor = c.WithAlpha((0.25f + 0.6f * energy) * twinkle);
                points[i].startSize = 0.022f + 0.02f * energy * twinkle;
            }
            sparks.SetParticles(points, points.Length);
        }

        static readonly int ColorId = Shader.PropertyToID("_Color");
        static MaterialPropertyBlock block;

        static void Tint(Renderer r, Color c, float alpha)
        {
            if (r == null) return;
            if (block == null) block = new MaterialPropertyBlock();
            block.SetColor(ColorId, c.WithAlpha(Mathf.Clamp01(alpha)));
            r.SetPropertyBlock(block);
        }
    }
}
