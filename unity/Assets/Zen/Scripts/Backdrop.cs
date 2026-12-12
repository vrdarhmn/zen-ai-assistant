using System.Collections.Generic;
using UnityEngine;

namespace Zen
{
    /// <summary>
    /// The space around the core: a deep blue haze, a glowing grid floor that
    /// drifts towards you, and dust motes floating upwards. It picks up a little
    /// of the core's colour so the whole scene shifts with Zen's mood.
    /// </summary>
    public class Backdrop : MonoBehaviour
    {
        public HoloCore Core;

        const float Spacing = 1.6f;
        Transform grid;
        Renderer gridRenderer, haze, horizon;
        Color tint = ZenStyle.Cyan;

        void Start()
        {
            var soft = ZenStyle.Soft(ZenStyle.RadialGlow);
            haze = ZenStyle.Show("DeepHaze", transform, ZenStyle.Quad(1), soft, ZenStyle.Hex("#0b2a55"));
            haze.transform.localPosition = new Vector3(0, 1.5f, 30);
            haze.transform.localScale = new Vector3(95, 60, 1);

            horizon = ZenStyle.Show("Horizon", transform, ZenStyle.Quad(1), ZenStyle.Glow(ZenStyle.RadialGlow), ZenStyle.Cyan);
            horizon.transform.localPosition = new Vector3(0, -3.3f, 36);
            horizon.transform.localScale = new Vector3(120, 2.2f, 1);

            grid = new GameObject("Grid").transform;
            grid.SetParent(transform, false);
            gridRenderer = ZenStyle.Show("Lines", grid, GridMesh(), ZenStyle.Glow(ZenStyle.LineProfile), ZenStyle.Cyan);
            grid.localPosition = new Vector3(0, -3.4f, 0);

            BuildDust();
            BuildSky();
        }

        // ---- the world reflects real life: time of day and the weather outside ----------
        public string Sky = "clear";
        ParticleSystem rain, snow;
        Renderer stars, flash, fog;
        float nextBolt, boltLight;

        /// <summary>The weather outside, from the bridge: clear, cloud, rain, storm, snow or fog.</summary>
        public void SetSky(string sky)
        {
            Sky = string.IsNullOrEmpty(sky) ? "clear" : sky;
            if (rain == null) return;
            Emit(rain, Sky == "rain" || Sky == "storm" ? (Sky == "storm" ? 420 : 240) : 0);
            Emit(snow, Sky == "snow" ? 90 : 0);
        }

        static void Emit(ParticleSystem ps, float rate)
        {
            var e = ps.emission;
            e.rateOverTime = rate;
            if (rate > 0 && !ps.isPlaying) ps.Play();
        }

        /// <summary>0 at midday, 1 in the middle of the night, smooth through dusk and dawn.</summary>
        public static float Night
        {
            get
            {
                var now = System.DateTime.Now;
                float h = now.Hour + now.Minute / 60f;
                return Mathf.Clamp01((Mathf.Cos(h / 24f * Mathf.PI * 2) + 0.35f) / 1.1f);
            }
        }

        void BuildSky()
        {
            // stars: a wall of points far behind the core that only shows at night
            var verts = new List<Vector3>();
            var uvs = new List<Vector2>();
            var cols = new List<Color>();
            var tris = new List<int>();
            var rnd = new System.Random(7);
            for (int i = 0; i < 520; i++)
            {
                var p = new Vector3((float)rnd.NextDouble() * 150 - 75, (float)rnd.NextDouble() * 52 - 4, 44 + (float)rnd.NextDouble() * 6);
                float s = 0.06f + (float)rnd.NextDouble() * (rnd.NextDouble() < 0.08 ? 0.28f : 0.12f);
                int k = verts.Count;
                verts.AddRange(new[] { p + new Vector3(-s, -s), p + new Vector3(s, -s), p + new Vector3(-s, s), p + new Vector3(s, s) });
                uvs.AddRange(new[] { new Vector2(0, 0), new Vector2(1, 0), new Vector2(0, 1), new Vector2(1, 1) });
                var c = Color.white.WithAlpha(0.3f + (float)rnd.NextDouble() * 0.7f);
                cols.AddRange(new[] { c, c, c, c });
                tris.AddRange(new[] { k, k + 2, k + 1, k + 1, k + 2, k + 3 });
            }
            var m = new Mesh { name = "Stars" };
            m.SetVertices(verts);
            m.SetUVs(0, uvs);
            m.SetColors(cols);
            m.SetTriangles(tris, 0);
            m.RecalculateBounds();
            stars = ZenStyle.Show("Stars", transform, m, ZenStyle.Glow(ZenStyle.Dot), Color.white);

            fog = ZenStyle.Show("Fog", transform, ZenStyle.Quad(1), ZenStyle.Soft(ZenStyle.RadialGlow), Color.white);
            fog.transform.localPosition = new Vector3(0, -1.5f, 12);
            fog.transform.localScale = new Vector3(110, 16, 1);
            flash = ZenStyle.Show("Lightning", transform, ZenStyle.Quad(1), ZenStyle.Glow(ZenStyle.RadialGlow), Color.white);
            flash.transform.localPosition = new Vector3(0, 10, 40);
            flash.transform.localScale = new Vector3(160, 90, 1);

            rain = Weather("Rain", 0.9f, new ParticleSystem.MinMaxCurve(0.02f, 0.035f), new Vector3(-0.6f, -13, 0), ZenStyle.Hex("#9fd8ff").WithAlpha(0.45f), true);
            snow = Weather("Snow", 9f, new ParticleSystem.MinMaxCurve(0.05f, 0.13f), new Vector3(0.2f, -1.1f, 0), Color.white.WithAlpha(0.7f), false);
            SetSky(Sky);
        }

        ParticleSystem Weather(string name, float life, ParticleSystem.MinMaxCurve size, Vector3 velocity, Color color, bool streak)
        {
            var go = new GameObject(name);
            go.transform.SetParent(transform, false);
            go.transform.localPosition = new Vector3(0, 13, 6);
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.loop = true;
            main.startLifetime = life * 1.6f;
            main.startSpeed = 0;
            main.startSize = size;
            main.startColor = color;
            main.maxParticles = 1500;
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            var em = ps.emission;
            em.rateOverTime = 0;
            var shape = ps.shape;
            shape.shapeType = ParticleSystemShapeType.Box;
            shape.scale = new Vector3(46, 0.5f, 26);
            var vel = ps.velocityOverLifetime;
            vel.enabled = true;
            vel.space = ParticleSystemSimulationSpace.World;
            vel.x = new ParticleSystem.MinMaxCurve(velocity.x * 0.8f, velocity.x * 1.2f);
            vel.y = new ParticleSystem.MinMaxCurve(velocity.y * 0.8f, velocity.y * 1.2f);
            vel.z = new ParticleSystem.MinMaxCurve(0, 0);
            if (!streak)
            {
                var noise = ps.noise;
                noise.enabled = true;
                noise.strength = 0.35f;
                noise.frequency = 0.4f;
            }
            var r = go.GetComponent<ParticleSystemRenderer>();
            r.sharedMaterial = ZenStyle.Glow(ZenStyle.Dot);
            if (streak)
            {
                r.renderMode = ParticleSystemRenderMode.Stretch;
                r.velocityScale = 0.045f;
                r.lengthScale = 1f;
            }
            ps.Play();
            return ps;
        }

        static Mesh GridMesh()
        {
            var verts = new List<Vector3>();
            var uvs = new List<Vector2>();
            var cols = new List<Color>();
            var tris = new List<int>();
            const float near = -8, far = 42, half = 40, w = 0.035f;

            void Line(Vector3 a, Vector3 b, float alphaA, float alphaB)
            {
                var dir = (b - a).normalized;
                var side = Vector3.Cross(dir, Vector3.up).normalized * w / 2;
                int i = verts.Count;
                verts.AddRange(new[] { a - side, a + side, b - side, b + side });
                uvs.AddRange(new[] { new Vector2(0, 0), new Vector2(0, 1), new Vector2(1, 0), new Vector2(1, 1) });
                cols.AddRange(new[] { Color.white.WithAlpha(alphaA), Color.white.WithAlpha(alphaA), Color.white.WithAlpha(alphaB), Color.white.WithAlpha(alphaB) });
                tris.AddRange(new[] { i, i + 1, i + 2, i + 1, i + 3, i + 2 });
            }

            float Fade(float z) => Mathf.Clamp01(1 - (z - near) / (far - near)) * Mathf.Clamp01((z - near) / 4f);

            for (float x = -half; x <= half; x += Spacing)        // lines running away from you
                for (float z = near; z < far; z += Spacing * 2)
                    Line(new Vector3(x, 0, z), new Vector3(x, 0, z + Spacing * 2), Fade(z), Fade(z + Spacing * 2));
            for (float z = near; z <= far; z += Spacing)          // lines across
                Line(new Vector3(-half, 0, z), new Vector3(half, 0, z), Fade(z), Fade(z));

            var m = new Mesh { name = "ZenGrid", indexFormat = UnityEngine.Rendering.IndexFormat.UInt32 };
            m.SetVertices(verts);
            m.SetUVs(0, uvs);
            m.SetColors(cols);
            m.SetTriangles(tris, 0);
            m.RecalculateBounds();
            return m;
        }

        void BuildDust()
        {
            var go = new GameObject("Dust");
            go.transform.SetParent(transform, false);
            go.transform.localPosition = new Vector3(0, -2, 8);
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.loop = true;
            main.prewarm = true;
            main.startLifetime = 14f;
            main.startSpeed = new ParticleSystem.MinMaxCurve(0.05f, 0.25f);
            main.startSize = new ParticleSystem.MinMaxCurve(0.03f, 0.09f);
            main.startColor = new ParticleSystem.MinMaxGradient(ZenStyle.Cyan.WithAlpha(0.05f), ZenStyle.Cyan.WithAlpha(0.35f));
            main.maxParticles = 400;
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            var emission = ps.emission;
            emission.rateOverTime = 22f;
            var shape = ps.shape;
            shape.shapeType = ParticleSystemShapeType.Box;
            shape.scale = new Vector3(34, 6, 22);
            var vel = ps.velocityOverLifetime;
            vel.enabled = true;
            vel.space = ParticleSystemSimulationSpace.World;
            vel.y = new ParticleSystem.MinMaxCurve(0.08f, 0.22f);
            vel.x = new ParticleSystem.MinMaxCurve(-0.04f, 0.04f);
            vel.z = new ParticleSystem.MinMaxCurve(-0.1f, -0.02f);
            var fade = ps.colorOverLifetime;
            fade.enabled = true;
            var g = new Gradient();
            g.SetKeys(new[] { new GradientColorKey(Color.white, 0), new GradientColorKey(Color.white, 1) },
                      new[] { new GradientAlphaKey(0, 0), new GradientAlphaKey(1, 0.2f), new GradientAlphaKey(1, 0.7f), new GradientAlphaKey(0, 1) });
            fade.color = g;
            var r = go.GetComponent<ParticleSystemRenderer>();
            r.sharedMaterial = ZenStyle.Glow(ZenStyle.Dot);
            ps.Play();
        }

        void Update()
        {
            float dt = Mathf.Min(Time.deltaTime, 0.1f);
            var target = Core != null ? ZenStyle.MoodFor(Core.State).color : ZenStyle.Cyan;
            tint = Color.Lerp(tint, Color.Lerp(ZenStyle.Cyan, target, 0.55f), 1 - Mathf.Exp(-dt * 2f));
            float speed = Core != null && Core.State == "thinking" ? 2.2f : 0.6f;
            grid.localPosition = new Vector3(0, -3.4f, -Mathf.Repeat(Time.time * speed, Spacing * 2));
            // day/night: a warmer, brighter horizon by day; deep indigo, stars and a dimmer scene at night
            float night = Night;
            bool cloudy = Sky != "clear";
            var hazeCol = Color.Lerp(cloudy ? ZenStyle.Hex("#16304c") : ZenStyle.Hex("#0e3d6b"), ZenStyle.Hex("#070f2e"), night);
            var horizonCol = Color.Lerp(tint, ZenStyle.Amber, 0.28f * (1 - night) * (cloudy ? 0.3f : 1));

            boltLight = Mathf.Max(0, boltLight - dt * 3.5f);
            if (Sky == "storm" && Time.time > nextBolt)
            {
                boltLight = Random.Range(0.5f, 1f);
                nextBolt = Time.time + Random.Range(3f, 11f);
            }
            float flicker = boltLight * (0.6f + 0.4f * Mathf.Sin(Time.time * 60));

            Set(gridRenderer, tint, 0.32f * Mathf.Lerp(1, 0.7f, night));
            Set(horizon, horizonCol, 0.22f + 0.08f * (1 - night));
            Set(haze, Color.Lerp(hazeCol, tint, 0.18f), 0.85f);
            Set(stars, Color.white, night * (cloudy ? 0.25f : 0.85f) * (0.9f + 0.1f * Mathf.Sin(Time.time * 1.3f)));
            Set(fog, ZenStyle.Hex("#7a9cc0"), Sky == "fog" ? 0.16f : Sky == "cloud" ? 0.05f : 0);
            Set(flash, ZenStyle.Hex("#cfe2ff"), Mathf.Clamp01(flicker) * 0.35f);
        }

        static MaterialPropertyBlock block;

        static void Set(Renderer r, Color c, float a)
        {
            if (block == null) block = new MaterialPropertyBlock();
            block.SetColor("_Color", c.WithAlpha(a));
            r.SetPropertyBlock(block);
        }
    }
}
