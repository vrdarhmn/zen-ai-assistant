using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace Zen
{
    /// <summary>
    /// Places, made visible: a radar card with you in the middle and the places Zen found as glowing dots at
    /// their real direction and distance (north is up), a numbered list beside it, and a route card with
    /// distance, travel time and the traffic delay. Click the card to close it.
    /// </summary>
    public class PlacesView : MonoBehaviour
    {
        public Hud Hud;

        const float Top = 78, W = 760, H = 300, R = 118;   // card size and radar radius (pixels)
        RectTransform root, card, radar, dots, list, sweep;
        CanvasGroup group;
        Text heading, scaleLabel, info;
        RawImage you, youHalo;
        RectTransform routeLine;
        float shownAt = -100, until;
        readonly List<(RawImage img, float delay)> pins = new List<(RawImage, float)>();

        static readonly Dictionary<string, Color> Colors = new Dictionary<string, Color>
        {
            { "food", ZenStyle.Amber }, { "cafe", ZenStyle.Amber }, { "dessert", ZenStyle.Amber },
            { "shopping", ZenStyle.Violet }, { "hotel", ZenStyle.Teal }, { "university", ZenStyle.Cyan },
            { "school", ZenStyle.Cyan }, { "hospital", ZenStyle.Red }, { "pharmacy", ZenStyle.Red },
            { "fuel", ZenStyle.Green }, { "bank", ZenStyle.Green }, { "atm", ZenStyle.Green },
        };

        void Start() => Init();

        void Init()
        {
            if (root != null) return;
            root = Hud.Root;
            card = Hud.Rect("PlacesCard", root);
            Hud.Place(card, new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -Top - 46), new Vector2(W, H));
            var toast = root.Find("Toast");
            if (toast != null) card.SetSiblingIndex(toast.GetSiblingIndex());
            group = card.gameObject.AddComponent<CanvasGroup>();
            group.alpha = 0;
            group.blocksRaycasts = false;

            var bg = Hud.Img("Background", card, new Color(0.02f, 0.05f, 0.09f, 0.95f));
            Hud.Stretch(bg.rectTransform);
            Hud.Outline(card, ZenStyle.Cyan.WithAlpha(0.5f));
            var close = bg.gameObject.AddComponent<Button>();   // click anywhere to close
            close.transition = Selectable.Transition.None;
            close.onClick.AddListener(() => until = Time.time);

            heading = Hud.Label(card, "", 14, ZenStyle.Cyan, TextAnchor.UpperLeft, FontStyle.Bold);
            Hud.Place(heading.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(22, -12), new Vector2(-44, 20));

            // the radar: rings of tiny dots, a north tick, a turning sweep, you in the middle
            radar = Hud.Rect("Radar", card);
            Hud.Place(radar, new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(22 + R, -14), new Vector2(R * 2, R * 2));
            var glow = Hud.Raw("Glow", radar, ZenStyle.RadialGlow, ZenStyle.Cyan.WithAlpha(0.10f));
            Hud.Place(glow.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(R * 2.3f, R * 2.3f));
            for (int ring = 1; ring <= 3; ring++)
            {
                float rr = R * ring / 3f;
                int n = 24 + ring * 16;
                for (int i = 0; i < n; i++)
                {
                    float a = i * Mathf.PI * 2 / n;
                    var d = Hud.Img("Ring", radar, ZenStyle.Cyan.WithAlpha(ring == 3 ? 0.45f : 0.22f));
                    Hud.Place(d.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f),
                              new Vector2(Mathf.Cos(a), Mathf.Sin(a)) * rr, new Vector2(2, 2));
                }
            }
            foreach (var (pos, size) in new[] { (Vector2.zero, new Vector2(R * 2, 1)), (Vector2.zero, new Vector2(1, R * 2)) })
            {
                var cross = Hud.Img("Cross", radar, ZenStyle.Cyan.WithAlpha(0.12f));
                Hud.Place(cross.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), pos, size);
            }
            var north = Hud.Label(radar, "N", 11, ZenStyle.Cyan.WithAlpha(0.8f), TextAnchor.LowerCenter, FontStyle.Bold);
            Hud.Place(north.rectTransform, new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 0), new Vector2(0, 2), new Vector2(20, 14));

            sweep = Hud.Rect("Sweep", radar);
            Hud.Place(sweep, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, Vector2.zero);
            for (int i = 0; i < 10; i++)   // a fading fan of lines behind the leading edge
            {
                var s = Hud.Img("Beam", sweep, ZenStyle.Cyan.WithAlpha(0.35f * (1 - i / 10f)));
                s.rectTransform.pivot = new Vector2(0, 0.5f);
                s.rectTransform.anchoredPosition = Vector2.zero;
                s.rectTransform.sizeDelta = new Vector2(R, i == 0 ? 2 : 1);
                s.rectTransform.localRotation = Quaternion.Euler(0, 0, i * 2.2f);
            }

            routeLine = Hud.Img("RouteLine", radar, ZenStyle.Teal.WithAlpha(0.8f)).rectTransform;
            routeLine.pivot = new Vector2(0, 0.5f);
            routeLine.gameObject.SetActive(false);

            dots = Hud.Rect("Dots", radar);
            Hud.Stretch(dots);

            youHalo = Hud.Raw("YouHalo", radar, ZenStyle.Dot, ZenStyle.Teal);
            Hud.Place(youHalo.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(30, 30));
            you = Hud.Raw("You", radar, ZenStyle.Dot, Color.white);
            Hud.Place(you.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(14, 14));

            scaleLabel = Hud.Label(card, "", 11, ZenStyle.Dim, TextAnchor.LowerLeft);
            Hud.Place(scaleLabel.rectTransform, new Vector2(0, 0), new Vector2(0, 0), new Vector2(0, 0), new Vector2(22, 8), new Vector2(R * 2 + 20, 16));

            // right side: the list (places) or the route facts
            list = Hud.Rect("List", card);
            Hud.Place(list, new Vector2(0, 0), new Vector2(1, 1), new Vector2(0, 1), new Vector2(R * 2 + 56, -44), new Vector2(-(R * 2 + 78), -58));
            info = Hud.Label(card, "", 15, ZenStyle.Text, TextAnchor.UpperLeft);
            info.supportRichText = true;
            Hud.Place(info.rectTransform, new Vector2(0, 0), new Vector2(1, 1), new Vector2(0, 1), new Vector2(R * 2 + 56, -48), new Vector2(-(R * 2 + 78), -62));
        }

        // ---- geometry ----------------------------------------------------------------------------------
        /// <summary>Metres east and north of here (good enough over a few kilometres).</summary>
        static Vector2 Offset(double lat0, double lon0, double lat, double lon) =>
            new Vector2((float)((lon - lon0) * 111320 * System.Math.Cos(lat0 * System.Math.PI / 180)), (float)((lat - lat0) * 110540));

        /// <summary>A round radar range that fits the farthest point.</summary>
        static float Range(float far)
        {
            foreach (var r in new[] { 250f, 500f, 1000f, 2000f, 3000f, 5000f, 10000f, 20000f, 50000f })
                if (far <= r * 0.95f) return r;
            return Mathf.Ceil(far / 50000f) * 50000f;
        }

        static string Distance(double m) => m < 1000 ? $"{Mathf.RoundToInt((float)m / 10) * 10} m" : $"{m / 1000:0.#} km";

        static string Duration(double s)
        {
            int min = Mathf.Max(1, Mathf.RoundToInt((float)s / 60));
            return min < 60 ? $"{min} min" : $"{min / 60} h {min % 60} min";
        }

        static List<double> Pair(Dictionary<string, object> d, string key)
        {
            var o = new List<double>();
            if (d.TryGetValue(key, out var v) && v is List<object> l)
                foreach (var x in l) o.Add(System.Convert.ToDouble(x));
            return o.Count == 2 ? o : null;
        }

        void Clear()
        {
            foreach (Transform c in dots) Destroy(c.gameObject);
            foreach (Transform c in list) Destroy(c.gameObject);
            pins.Clear();
            info.text = "";
            routeLine.gameObject.SetActive(false);
        }

        RawImage Pin(Vector2 at, Color c, string number, float delay)
        {
            var halo = Hud.Raw("Halo", dots, ZenStyle.Dot, c.WithAlpha(0.35f));
            Hud.Place(halo.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), at, new Vector2(26, 26));
            var dot = Hud.Raw("Pin", halo.rectTransform, ZenStyle.Dot, Color.Lerp(c, Color.white, 0.35f));
            Hud.Place(dot.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(11, 11));
            if (!string.IsNullOrEmpty(number))
            {
                var n = Hud.Label(halo.rectTransform, number, 11, Color.white, TextAnchor.MiddleLeft, FontStyle.Bold);
                Hud.Place(n.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, 0.5f), new Vector2(8, 7), new Vector2(30, 14));
            }
            pins.Add((halo, delay));
            return halo;
        }

        void Show(float seconds)
        {
            shownAt = Time.time;
            until = Time.time + seconds;
            ZenEntity.Front = this;
        }

        // ---- places ------------------------------------------------------------------------------------
        public void ShowPlaces(Dictionary<string, object> d)
        {
            Init();
            Clear();
            var here = Pair(d, "here");
            var items = d.TryGetValue("items", out var v) ? v as List<object> : null;
            if (here == null || items == null || items.Count == 0) return;
            string cat = d.Str("category");
            heading.text = (cat == "everything" ? "NEAREST TO YOU" : "NEARBY  ·  " + cat.ToUpperInvariant()) + $"  ·  {items.Count} FOUND";
            heading.color = ZenStyle.Cyan;

            var offsets = new List<Vector2>();
            float far = 1;
            foreach (var o in items)
            {
                var p = o as Dictionary<string, object>;
                var off = p == null ? Vector2.zero : Offset(here[0], here[1], p.Num("lat"), p.Num("lon"));
                offsets.Add(off);
                far = Mathf.Max(far, off.magnitude);
            }
            float range = Range(far);
            scaleLabel.text = $"outer ring {Distance(range)}  ·  north is up";

            int rows = Mathf.Min(items.Count, 8);
            for (int i = 0; i < items.Count; i++)
            {
                var p = items[i] as Dictionary<string, object>;
                if (p == null) continue;
                string kind = p.Str("category");
                var c = Colors.TryGetValue(kind, out var cc) ? cc : ZenStyle.Teal;
                Pin(offsets[i] / range * R, c, (i + 1).ToString(), 0.25f + i * 0.12f);
                if (i >= rows) continue;

                var row = Hud.Rect("Row", list);
                Hud.Place(row, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(0, -i * 28), new Vector2(0, 26));
                var swatch = Hud.Raw("Swatch", row, ZenStyle.Dot, c);
                Hud.Place(swatch.rectTransform, new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0), new Vector2(12, 12));
                string detail = p.Str("kind");
                if (cat == "everything" && !string.IsNullOrEmpty(kind)) detail = kind;
                var name = Hud.Label(row, $"<b>{i + 1}.</b> {Trim(p.Str("name"), 38)}" +
                                          (string.IsNullOrEmpty(detail) ? "" : $"  <color=#5f7d9c>{Trim(detail, 18)}</color>"),
                                     14, ZenStyle.Text, TextAnchor.MiddleLeft);
                name.horizontalOverflow = HorizontalWrapMode.Overflow;
                Hud.Place(name.rectTransform, new Vector2(0, 0), new Vector2(1, 1), new Vector2(0, 0.5f), new Vector2(20, 0), new Vector2(-100, 0));
                var dist = Hud.Label(row, Distance(p.Num("distance")), 14, c, TextAnchor.MiddleRight, FontStyle.Bold);
                Hud.Place(dist.rectTransform, new Vector2(1, 0), new Vector2(1, 1), new Vector2(1, 0.5f), Vector2.zero, new Vector2(80, 0));
            }
            if (items.Count > rows)
            {
                var more = Hud.Label(list, $"+ {items.Count - rows} more on the radar", 12, ZenStyle.Dim, TextAnchor.UpperLeft);
                Hud.Place(more.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, 1), new Vector2(20, -rows * 28 - 4), new Vector2(0, 18));
            }
            Show(45);
        }

        // ---- a route -------------------------------------------------------------------------------------
        public void ShowRoute(Dictionary<string, object> d)
        {
            Init();
            Clear();
            var here = Pair(d, "here");
            var there = Pair(d, "there");
            if (here == null || there == null) return;
            string mode = d.Str("mode", "car");
            string how = mode == "foot" ? "WALKING" : mode == "bike" ? "CYCLING" : "DRIVING";
            heading.text = $"SHORTEST ROUTE  ·  {how}";
            heading.color = ZenStyle.Teal;

            var off = Offset(here[0], here[1], there[0], there[1]);
            float range = Range(Mathf.Max(1, off.magnitude));
            scaleLabel.text = $"outer ring {Distance(range)}  ·  straight line shown";
            var at = off / range * R;
            Pin(at, ZenStyle.Teal, "", 0.3f);
            routeLine.gameObject.SetActive(true);
            routeLine.anchorMin = routeLine.anchorMax = new Vector2(0.5f, 0.5f);
            routeLine.anchoredPosition = Vector2.zero;
            routeLine.sizeDelta = new Vector2(0, 2);   // grows in Update
            routeLine.localRotation = Quaternion.Euler(0, 0, Mathf.Atan2(at.y, at.x) * Mathf.Rad2Deg);
            routeTarget = at.magnitude;

            double dur = d.Num("duration");
            string traffic;
            if (d.TryGetValue("delay", out var dl) && dl != null)
            {
                double delay = System.Convert.ToDouble(dl);
                traffic = delay < 60 ? "<color=#3ddc97>Traffic is clear</color>"
                        : delay < 600 ? $"<color=#ffb020>Traffic adds {Duration(delay)}</color>"
                        : $"<color=#ff4f6d>Heavy traffic: +{Duration(delay)}</color>";
            }
            else traffic = mode == "car" ? "<color=#5f7d9c>No live traffic (add a TomTom key),\nsay \"show it on the map\" to see it</color>" : "";

            info.text = $"<size=13><color=#5f7d9c>TO</color></size>\n<size=20><b>{Trim(d.Str("name"), 40)}</b></size>\n\n" +
                        $"<size=13><color=#5f7d9c>DISTANCE          TIME</color></size>\n" +
                        $"<size=26><b><color=#3dffc8>{Distance(d.Num("distance")),-10}</color></b></size>   <size=26><b>{Duration(dur)}</b></size>\n\n" +
                        traffic;
            Show(45);
        }

        float routeTarget;

        public void ShowLocation(Dictionary<string, object> d)
        {
            Init();
            Clear();
            heading.text = "YOU ARE HERE";
            heading.color = ZenStyle.Teal;
            double acc = d.Num("accuracy");
            scaleLabel.text = acc > 0 ? $"accurate to about {Distance(acc)}" : "";
            info.text = $"<size=20><b>{Trim(d.Str("address"), 120)}</b></size>\n\n" +
                        $"<size=13><color=#5f7d9c>{d.Num("lat"):0.0000}, {d.Num("lon"):0.0000}</color></size>";
            Show(20);
        }

        static string Trim(string s, int n) => string.IsNullOrEmpty(s) ? "" : s.Length <= n ? s : s.Substring(0, n - 1) + "…";

        /// <summary>Returns true if the message was one of ours.</summary>
        public bool Handle(string type, object data)
        {
            var d = data as Dictionary<string, object>;
            switch (type)
            {
                case "places": if (d != null) ShowPlaces(d); return true;
                case "route": if (d != null) ShowRoute(d); return true;
                case "location": if (d != null) ShowLocation(d); return true;
            }
            return false;
        }

        void Update()
        {
            if (card == null) return;
            float dt = Time.deltaTime, age = Time.time - shownAt;
            bool show = Time.time < until && ZenEntity.Front == (object)this;
            group.alpha = Mathf.MoveTowards(group.alpha, show ? 1 : 0, dt * 4);
            group.blocksRaycasts = group.alpha > 0.5f;
            if (show) ZenEntity.Covering.Add(this); else ZenEntity.Covering.Remove(this);
            if (group.alpha <= 0) return;

            sweep.localRotation = Quaternion.Euler(0, 0, -Time.time * 120);
            float beat = 0.5f + 0.5f * Mathf.Sin(Time.time * 3);
            youHalo.rectTransform.sizeDelta = Vector2.one * (22 + 14 * beat);
            youHalo.color = ZenStyle.Teal.WithAlpha(0.5f - 0.3f * beat);
            foreach (var (img, delay) in pins)   // pins pop in one after another, then glow
            {
                float t = Mathf.Clamp01((age - delay) * 5);
                img.rectTransform.localScale = Vector3.one * (t < 1 ? Mathf.Lerp(0, 1.25f, t) : 1 + 0.08f * Mathf.Sin(Time.time * 4 + delay * 10));
            }
            if (routeLine.gameObject.activeSelf)
                routeLine.sizeDelta = new Vector2(routeTarget * Mathf.Clamp01(age * 1.5f), 2);
        }
    }
}
