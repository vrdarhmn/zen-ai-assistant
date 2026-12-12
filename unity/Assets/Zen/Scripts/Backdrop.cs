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
            Set(gridRenderer, tint, 0.32f);
            Set(horizon, tint, 0.22f);
            Set(haze, Color.Lerp(ZenStyle.Hex("#0b2a55"), tint, 0.18f), 0.85f);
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
