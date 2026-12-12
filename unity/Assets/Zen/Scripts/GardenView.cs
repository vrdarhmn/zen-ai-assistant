using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace Zen
{
    /// <summary>
    /// The focus garden: a small glowing tree that grows a branch or a few leaves
    /// every time you finish a task, and droops and turns amber while old tasks
    /// sit untouched. It sways gently so it feels alive.
    /// </summary>
    public class GardenView : MonoBehaviour
    {
        RectTransform area, trunkRoot;
        Text caption;
        int growth = -1, open;
        float wilt, shownWilt, grownAt = -10;

        class Part
        {
            public RectTransform rt;
            public Graphic g;
            public float angle, phase;
            public int depth;
            public bool leaf;
        }

        readonly List<Part> parts = new List<Part>();

        public static GardenView Create(RectTransform parent)
        {
            var go = new GameObject("FocusGarden", typeof(RectTransform));
            go.transform.SetParent(parent, false);
            var view = go.AddComponent<GardenView>();
            view.area = (RectTransform)go.transform;
            view.Build();
            return view;
        }

        void Build()
        {
            var soil = new GameObject("Soil", typeof(RectTransform), typeof(RawImage));
            soil.transform.SetParent(area, false);
            var srt = (RectTransform)soil.transform;
            srt.anchorMin = srt.anchorMax = new Vector2(0.5f, 0);
            srt.pivot = new Vector2(0.5f, 0.5f);
            srt.anchoredPosition = new Vector2(0, 26);
            srt.sizeDelta = new Vector2(150, 22);
            var si = soil.GetComponent<RawImage>();
            si.texture = ZenStyle.RadialGlow;
            si.color = ZenStyle.Teal.WithAlpha(0.35f);
            si.raycastTarget = false;

            trunkRoot = new GameObject("Tree", typeof(RectTransform)).GetComponent<RectTransform>();
            trunkRoot.SetParent(area, false);
            trunkRoot.anchorMin = trunkRoot.anchorMax = new Vector2(0.5f, 0);
            trunkRoot.pivot = new Vector2(0.5f, 0);
            trunkRoot.anchoredPosition = new Vector2(0, 26);
            trunkRoot.sizeDelta = Vector2.zero;

            caption = new GameObject("Caption", typeof(RectTransform), typeof(Text)).GetComponent<Text>();
            caption.transform.SetParent(area, false);
            var crt = caption.rectTransform;
            crt.anchorMin = new Vector2(0, 0);
            crt.anchorMax = new Vector2(1, 0);
            crt.pivot = new Vector2(0.5f, 0);
            crt.anchoredPosition = Vector2.zero;
            crt.sizeDelta = new Vector2(0, 16);
            caption.font = ZenStyle.UiFont;
            caption.fontSize = 11;
            caption.fontStyle = FontStyle.Bold;
            caption.alignment = TextAnchor.LowerCenter;
            caption.color = ZenStyle.Dim;
            caption.horizontalOverflow = HorizontalWrapMode.Overflow;
            caption.raycastTarget = false;
            Set(0, 0, 0);
        }

        /// <summary>growth: tasks finished so far. wilt: 0 fresh .. 1 badly neglected. open: tasks left.</summary>
        public void Set(int newGrowth, float newWilt, int openTasks)
        {
            wilt = Mathf.Clamp01(newWilt);
            open = openTasks;
            if (newGrowth != growth)
            {
                if (growth >= 0 && newGrowth > growth) grownAt = Time.time;   // a little celebration
                growth = newGrowth;
                Rebuild();
            }
            caption.text = growth == 0 ? "GARDEN  ·  A SEED"
                         : $"GARDEN  ·  {growth} GROWN" + (wilt > 0.25f ? $"  ·  {open} WAITING" : "");
        }

        void Rebuild()
        {
            foreach (Transform c in trunkRoot) Destroy(c.gameObject);
            parts.Clear();
            var rnd = new System.Random(11);
            int depth = Mathf.Clamp(1 + growth / 2, 1, 6);
            int leaves = Mathf.Min(60, 2 + growth * 3);
            float trunk = Mathf.Lerp(18, 44, Mathf.Clamp01(growth / 12f));
            Branch(trunkRoot, trunk, Mathf.Lerp(2.5f, 6, Mathf.Clamp01(growth / 12f)), 0, 0, depth, rnd, ref leaves);
        }

        void Branch(RectTransform parent, float length, float width, float angle, int level, int maxDepth, System.Random rnd, ref int leavesLeft)
        {
            var b = NewPart("Branch", parent, ZenStyle.WhiteSprite, null);
            b.rt.anchorMin = b.rt.anchorMax = new Vector2(0.5f, 1);
            if (level == 0) b.rt.anchorMin = b.rt.anchorMax = new Vector2(0.5f, 0);
            b.rt.pivot = new Vector2(0.5f, 0);
            b.rt.sizeDelta = new Vector2(width, length);
            b.angle = angle;
            b.depth = level;
            b.phase = (float)rnd.NextDouble() * 6;

            if (level + 1 >= maxDepth)
            {
                int n = Mathf.Min(leavesLeft, 2 + rnd.Next(3));
                for (int i = 0; i < n; i++)
                {
                    var leaf = NewPart("Leaf", b.rt, null, ZenStyle.RadialGlow);
                    leaf.leaf = true;
                    leaf.rt.anchorMin = leaf.rt.anchorMax = new Vector2(0.5f, 1 - i * 0.28f);
                    leaf.rt.pivot = new Vector2(0.5f, 0.5f);
                    float s = 10 + (float)rnd.NextDouble() * 9;
                    leaf.rt.sizeDelta = new Vector2(s, s);
                    leaf.rt.anchoredPosition = new Vector2(((float)rnd.NextDouble() - 0.5f) * 12, 0);
                    leaf.phase = (float)rnd.NextDouble() * 6;
                }
                leavesLeft -= n;
                return;
            }
            int kids = level == 0 ? 2 : 2 + (rnd.NextDouble() < 0.3 ? 1 : 0);
            for (int i = 0; i < kids; i++)
            {
                float spread = kids == 2 ? (i == 0 ? -1 : 1) : (i - 1);
                float a = spread * (22 + (float)rnd.NextDouble() * 14);
                Branch(b.rt, length * (0.72f + (float)rnd.NextDouble() * 0.1f), Mathf.Max(1.2f, width * 0.68f), a, level + 1, maxDepth, rnd, ref leavesLeft);
            }
        }

        Part NewPart(string name, RectTransform parent, Sprite sprite, Texture tex)
        {
            var go = new GameObject(name, typeof(RectTransform));
            go.transform.SetParent(parent, false);
            Graphic g;
            if (tex != null)
            {
                var raw = go.AddComponent<RawImage>();
                raw.texture = tex;
                g = raw;
            }
            else
            {
                var img = go.AddComponent<Image>();
                img.sprite = sprite;
                g = img;
            }
            g.raycastTarget = false;
            var p = new Part { rt = (RectTransform)go.transform, g = g };
            parts.Add(p);
            return p;
        }

        void Update()
        {
            float dt = Time.deltaTime;
            shownWilt = Mathf.MoveTowards(shownWilt, wilt, dt * 0.5f);
            float celebrate = Mathf.Clamp01(1 - (Time.time - grownAt) / 2.5f);
            var healthy = Color.Lerp(ZenStyle.Teal, ZenStyle.Green, 0.4f);
            var bark = Color.Lerp(ZenStyle.Teal.WithAlpha(0.75f), ZenStyle.Hex("#8a6a4a").WithAlpha(0.8f), shownWilt);
            var leafCol = Color.Lerp(healthy, ZenStyle.Amber, shownWilt);
            foreach (var p in parts)
            {
                if (p.rt == null) continue;
                float sway = Mathf.Sin(Time.time * 0.9f + p.phase) * (p.leaf ? 6 : 1.4f * p.depth);
                if (p.leaf)
                {
                    p.rt.localRotation = Quaternion.Euler(0, 0, sway);
                    float pulse = 0.75f + 0.25f * Mathf.Sin(Time.time * 1.7f + p.phase) + celebrate * 0.6f;
                    p.g.color = leafCol.WithAlpha(Mathf.Clamp01(pulse * Mathf.Lerp(0.9f, 0.45f, shownWilt)));
                    p.rt.localScale = Vector3.one * (1 + celebrate * 0.4f);
                }
                else
                {
                    // wilting branches droop away from upright
                    float droop = p.depth == 0 ? 0 : Mathf.Sign(p.angle == 0 ? 1 : p.angle) * shownWilt * (14 + p.depth * 8);
                    p.rt.localRotation = Quaternion.Euler(0, 0, -(p.angle + droop) + sway);
                    p.g.color = bark;
                }
            }
        }
    }
}
