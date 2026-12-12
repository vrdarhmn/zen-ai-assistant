using System.Collections.Generic;
using UnityEngine;

namespace Zen
{
    /// <summary>Colours, fonts, generated textures and mesh shapes shared by the whole frontend.</summary>
    public static class ZenStyle
    {
        // ---- palette ---------------------------------------------------------------
        public static readonly Color Background = Hex("#03060d");
        public static readonly Color Panel = new Color(0.035f, 0.075f, 0.13f, 0.78f);
        public static readonly Color PanelEdge = new Color(0.0f, 0.85f, 1f, 0.22f);
        public static readonly Color Text = Hex("#d8eeff");
        public static readonly Color Dim = Hex("#5f7d9c");
        public static readonly Color Cyan = Hex("#00d8ff");
        public static readonly Color Teal = Hex("#3dffc8");
        public static readonly Color Amber = Hex("#ffb020");
        public static readonly Color Violet = Hex("#8a7dff");
        public static readonly Color Green = Hex("#3ddc97");
        public static readonly Color Red = Hex("#ff4f6d");
        public static readonly Color Sleep = Hex("#3b5a80");

        public struct Mood
        {
            public Color color;
            public string label;
            public float spin;     // how fast the rings turn
            public float energy;   // how bright and lively everything is
        }

        public static Mood MoodFor(string state)
        {
            switch (state)
            {
                case "sleeping": return new Mood { color = Sleep, label = "STANDBY  ·  SAY \"HEY ZEN\"", spin = 0.25f, energy = 0.35f };
                case "listening": return new Mood { color = Teal, label = "LISTENING", spin = 1.6f, energy = 1.0f };
                case "thinking": return new Mood { color = Amber, label = "THINKING", spin = 3.2f, energy = 0.85f };
                case "speaking": return new Mood { color = Cyan, label = "SPEAKING", spin = 1.1f, energy = 1.0f };
                case "starting": return new Mood { color = Violet, label = "BOOTING CORE", spin = 2.2f, energy = 0.55f };
                case "offline": return new Mood { color = Red, label = "CORE LINK OFFLINE", spin = 0.15f, energy = 0.25f };
                default: return new Mood { color = Cyan, label = "READY", spin = 0.6f, energy = 0.6f };
            }
        }

        public static Color Hex(string hex)
        {
            ColorUtility.TryParseHtmlString(hex, out var c);
            return c;
        }

        public static Color WithAlpha(this Color c, float a) => new Color(c.r, c.g, c.b, a);

        // ---- fonts -----------------------------------------------------------------
        static Font ui, mono;

        /// <summary>Bahnschrift: the squared, technical font that ships with Windows.</summary>
        public static Font UiFont => ui != null ? ui : ui = OsFont(new[] { "Bahnschrift", "Segoe UI", "Arial" });
        public static Font MonoFont => mono != null ? mono : mono = OsFont(new[] { "Cascadia Mono", "Consolas", "Courier New" });

        static Font OsFont(string[] names)
        {
            var f = Font.CreateDynamicFontFromOSFont(names, 32);
            return f != null ? f : Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
        }

        // ---- materials -------------------------------------------------------------
        public static Material Glow(Texture tex = null) => Make("ZenGlow", "Zen/Glow", tex);
        public static Material Soft(Texture tex = null) => Make("ZenSoft", "Zen/Soft", tex);

        static Material Make(string resource, string shaderName, Texture tex)
        {
            var shader = Resources.Load<Shader>(resource);
            if (shader == null) shader = Shader.Find(shaderName);
            if (shader == null) shader = Shader.Find("Sprites/Default");
            var m = new Material(shader) { mainTexture = tex != null ? tex : Texture2D.whiteTexture };
            return m;
        }

        // ---- generated textures ----------------------------------------------------
        static Texture2D radial, dot, line, scan, vignette, white;

        /// <summary>Soft round glow, bright in the middle.</summary>
        public static Texture2D RadialGlow => radial != null ? radial : radial = MakeRadial(128, 2.2f);

        /// <summary>Small round spark for particles.</summary>
        public static Texture2D Dot => dot != null ? dot : dot = MakeRadial(32, 1.4f);

        /// <summary>Across a line: bright core with soft edges, so meshes look like glowing tubes.</summary>
        public static Texture2D LineProfile
        {
            get
            {
                if (line != null) return line;
                line = new Texture2D(4, 64, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp, name = "ZenLine" };
                for (int y = 0; y < 64; y++)
                {
                    float v = Mathf.Abs(y / 63f - 0.5f) * 2f;               // 0 centre .. 1 edge
                    float a = Mathf.Clamp01(Mathf.Exp(-v * v * 9f) * 1.15f);
                    for (int x = 0; x < 4; x++) line.SetPixel(x, y, new Color(1, 1, 1, a));
                }
                line.Apply();
                return line;
            }
        }

        /// <summary>Faint horizontal scanlines over the whole screen.</summary>
        public static Texture2D Scanlines
        {
            get
            {
                if (scan != null) return scan;
                scan = new Texture2D(1, 4, TextureFormat.RGBA32, false)
                { wrapMode = TextureWrapMode.Repeat, filterMode = FilterMode.Point, name = "ZenScan" };
                scan.SetPixels(new[] { new Color(0, 0, 0, 0.0f), new Color(0, 0, 0, 0.0f), new Color(0, 0, 0, 0.22f), new Color(0, 0, 0, 0.08f) });
                scan.Apply();
                return scan;
            }
        }

        /// <summary>Darkens the screen edges.</summary>
        public static Texture2D Vignette
        {
            get
            {
                if (vignette != null) return vignette;
                const int n = 128;
                vignette = new Texture2D(n, n, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp, name = "ZenVignette" };
                for (int y = 0; y < n; y++)
                    for (int x = 0; x < n; x++)
                    {
                        float dx = x / (n - 1f) * 2 - 1, dy = y / (n - 1f) * 2 - 1;
                        float d = Mathf.Sqrt(dx * dx * 0.8f + dy * dy);
                        vignette.SetPixel(x, y, new Color(0, 0, 0, Mathf.SmoothStep(0, 0.85f, (d - 0.55f) / 0.9f)));
                    }
                vignette.Apply();
                return vignette;
            }
        }

        public static Texture2D White
        {
            get
            {
                if (white != null) return white;
                white = new Texture2D(2, 2, TextureFormat.RGBA32, false) { name = "ZenWhite" };
                white.SetPixels(new[] { Color.white, Color.white, Color.white, Color.white });
                white.Apply();
                return white;
            }
        }

        static Texture2D MakeRadial(int n, float falloff)
        {
            var t = new Texture2D(n, n, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp, name = "ZenRadial" };
            for (int y = 0; y < n; y++)
                for (int x = 0; x < n; x++)
                {
                    float dx = (x + 0.5f) / n * 2 - 1, dy = (y + 0.5f) / n * 2 - 1;
                    float r = Mathf.Clamp01(Mathf.Sqrt(dx * dx + dy * dy));
                    t.SetPixel(x, y, new Color(1, 1, 1, Mathf.Pow(1 - r, falloff)));
                }
            t.Apply();
            return t;
        }

        static Sprite whiteSprite;

        /// <summary>A plain white sprite for UI images.</summary>
        public static Sprite WhiteSprite => whiteSprite != null ? whiteSprite
            : whiteSprite = Sprite.Create(White, new Rect(0, 0, 2, 2), new Vector2(0.5f, 0.5f), 100);

        // ---- mesh shapes -----------------------------------------------------------
        /// <summary>
        /// Flat ring pieces in the XY plane. Each arc is (startDegrees, lengthDegrees).
        /// UV.y runs across the band so the line texture gives it soft glowing edges.
        /// </summary>
        public static Mesh Arcs(float radius, float width, IList<Vector2> arcs, float degreesPerStep = 3f)
        {
            var verts = new List<Vector3>();
            var uvs = new List<Vector2>();
            var tris = new List<int>();
            float r0 = radius - width / 2, r1 = radius + width / 2;
            foreach (var arc in arcs)
            {
                int steps = Mathf.Max(1, Mathf.CeilToInt(Mathf.Abs(arc.y) / degreesPerStep));
                int baseIndex = verts.Count;
                for (int s = 0; s <= steps; s++)
                {
                    float t = s / (float)steps;
                    float a = (arc.x + arc.y * t) * Mathf.Deg2Rad;
                    var dir = new Vector3(Mathf.Cos(a), Mathf.Sin(a), 0);
                    verts.Add(dir * r0); uvs.Add(new Vector2(t, 0));
                    verts.Add(dir * r1); uvs.Add(new Vector2(t, 1));
                    if (s > 0)
                    {
                        int i = baseIndex + s * 2;
                        tris.AddRange(new[] { i - 2, i - 1, i, i - 1, i + 1, i });
                    }
                }
            }
            return Build("ZenArcs", verts, uvs, tris);
        }

        public static Mesh Circle(float radius, float width) => Arcs(radius, width, new[] { new Vector2(0, 360) });

        /// <summary>Evenly spaced dashes around a circle.</summary>
        public static Mesh Dashes(float radius, float width, int count, float fill)
        {
            var arcs = new List<Vector2>();
            float step = 360f / count;
            for (int i = 0; i < count; i++) arcs.Add(new Vector2(i * step, step * fill));
            return Arcs(radius, width, arcs, 2f);
        }

        /// <summary>Clock-face ticks: short radial lines, every `major`-th one longer.</summary>
        public static Mesh Ticks(float radius, int count, float length, float width, int major)
        {
            var verts = new List<Vector3>();
            var uvs = new List<Vector2>();
            var tris = new List<int>();
            for (int i = 0; i < count; i++)
            {
                float a = i * Mathf.PI * 2 / count;
                var dir = new Vector3(Mathf.Cos(a), Mathf.Sin(a), 0);
                var side = new Vector3(-dir.y, dir.x, 0) * width / 2;
                float len = i % major == 0 ? length * 1.9f : length;
                Vector3 p0 = dir * radius, p1 = dir * (radius + len);
                int b = verts.Count;
                verts.AddRange(new[] { p0 - side, p0 + side, p1 - side, p1 + side });
                uvs.AddRange(new[] { new Vector2(0, 0), new Vector2(0, 1), new Vector2(1, 0), new Vector2(1, 1) });
                tris.AddRange(new[] { b, b + 1, b + 2, b + 1, b + 3, b + 2 });
            }
            return Build("ZenTicks", verts, uvs, tris);
        }

        public static Mesh Quad(float size)
        {
            float h = size / 2;
            var verts = new List<Vector3> { new Vector3(-h, -h), new Vector3(h, -h), new Vector3(-h, h), new Vector3(h, h) };
            var uvs = new List<Vector2> { new Vector2(0, 0), new Vector2(1, 0), new Vector2(0, 1), new Vector2(1, 1) };
            return Build("ZenQuad", verts, uvs, new List<int> { 0, 2, 1, 1, 2, 3 });
        }

        static Mesh Build(string name, List<Vector3> verts, List<Vector2> uvs, List<int> tris)
        {
            var m = new Mesh { name = name };
            if (verts.Count > 65000) m.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32;
            m.SetVertices(verts);
            m.SetUVs(0, uvs);
            m.SetTriangles(tris, 0);
            m.RecalculateBounds();
            return m;
        }

        /// <summary>A GameObject that draws `mesh` with `material` and the given tint.</summary>
        public static MeshRenderer Show(string name, Transform parent, Mesh mesh, Material material, Color tint)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            var r = go.AddComponent<MeshRenderer>();
            r.sharedMaterial = material;   // shared: colours go in a property block, no material copies
            var block = new MaterialPropertyBlock();
            block.SetColor("_Color", tint);
            r.SetPropertyBlock(block);
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            r.receiveShadows = false;
            return r;
        }
    }
}
