using System.Collections.Generic;
using UnityEngine;

namespace Zen
{
    /// <summary>
    /// Zen's avatar: an abstract glowing entity made of ~14,000 particles instead of a face.
    ///
    /// All particles live in one mesh and are moved on the graphics card by the
    /// Zen/Entity shader, so it stays smooth. This script only decides the "mood" numbers:
    /// calm swirls when idle, tight fast spirals while thinking, a bloom of light when an
    /// answer arrives, pulses with every sound of Zen's voice, flickers when unsure,
    /// and a bright nucleus that looks at you (your head through the webcam if eye contact
    /// is on, otherwise your mouse pointer).
    /// </summary>
    public class ZenEntity : MonoBehaviour
    {
        public const int BodyCount = 11000, NucleusCount = 1400, DustCount = 1800;

        // set every frame by HoloCore
        public string State = "idle";
        public Color Mood = Color.cyan;
        public float Energy = 0.5f, Voice, Mic, Doubt, Flicker = 1f, Arousal = 0.3f;
        public Vector2 Look;
        public readonly float[] Bands = new float[8];

        /// <summary>How tightly it spirals right now (0 calm .. 1 reasoning), for tests and other views.</summary>
        /// <summary>Cards that open over the entity (places, why) raise this, so the text stays readable.</summary>
        public static readonly HashSet<object> Covering = new HashSet<object>();
        /// <summary>The card opened last; it closes the others, so cards never pile up.</summary>
        public static object Front;
        float recede;
        public float Spiral => spiral;
        public float BloomAmount => bloom;

        Material material;
        float time, swirlPhase, spiralPhase, spiral, bloom, listen, sleep;
        Vector2 look;
        string lastState;

        static readonly int TId = Shader.PropertyToID("_T"), SwirlId = Shader.PropertyToID("_SwirlPhase"),
            SpiralPhaseId = Shader.PropertyToID("_SpiralPhase"), SpiralId = Shader.PropertyToID("_Spiral"),
            BloomId = Shader.PropertyToID("_Bloom"), EnergyId = Shader.PropertyToID("_Energy"),
            VoiceId = Shader.PropertyToID("_Voice"), MicId = Shader.PropertyToID("_Mic"),
            ListenId = Shader.PropertyToID("_Listen"), DoubtId = Shader.PropertyToID("_Doubt"),
            FlickerId = Shader.PropertyToID("_Flicker"), SleepId = Shader.PropertyToID("_Sleep"),
            SizeId = Shader.PropertyToID("_Size"), AlphaId = Shader.PropertyToID("_Alpha"),
            LookId = Shader.PropertyToID("_Look"), ColorAId = Shader.PropertyToID("_ColorA"),
            ColorBId = Shader.PropertyToID("_ColorB"), BandsId = Shader.PropertyToID("_Bands");

        /// <summary>A bloom of light: Zen found an answer.</summary>
        public void Bloom() => bloom = 1f;

        void Start()
        {
            var shader = Resources.Load<Shader>("ZenEntity");
            if (shader == null) shader = Shader.Find("Zen/Entity");
            if (shader == null) { Debug.LogWarning("Zen: entity shader missing"); enabled = false; return; }
            material = new Material(shader) { name = "ZenEntity" };
            gameObject.AddComponent<MeshFilter>().sharedMesh = BuildMesh();
            var r = gameObject.AddComponent<MeshRenderer>();
            r.sharedMaterial = material;
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            r.receiveShadows = false;
        }

        /// <summary>One little square (4 corners) per particle, with its random "genes" in the UVs.</summary>
        static Mesh BuildMesh()
        {
            int n = BodyCount + NucleusCount + DustCount;
            var verts = new Vector3[n * 4];
            var corner = new Vector2[n * 4];
            var p = new Vector4[n * 4];
            var q = new Vector4[n * 4];
            var tris = new int[n * 6];
            var rng = new System.Random(20261213);
            float R() => (float)rng.NextDouble();
            var corners = new[] { new Vector2(-1, -1), new Vector2(-1, 1), new Vector2(1, -1), new Vector2(1, 1) };

            for (int i = 0; i < n; i++)
            {
                float kind = i < BodyCount ? 0 : i < BodyCount + NucleusCount ? 1 : 2;
                float theta = R() * Mathf.PI * 2;
                float h = R() * 2 - 1;                      // uniform height = even spread over a sphere
                float radius = Mathf.Pow(R(), 0.7f);
                float seed = R();
                // particles low on the body listen to deep notes, high ones to bright notes
                int band = Mathf.Clamp(Mathf.FloorToInt((h + 1) * 4 + (R() - 0.5f) * 1.6f), 0, 7);
                float size = kind == 1 ? 1.4f + R() * 1.2f : kind == 2 ? 0.5f + R() * 0.6f : 0.6f + R() * 0.9f;
                float lane = i % 3;
                var genes = new Vector4(theta, h, radius, seed);
                var more = new Vector4(band, kind, size, lane);
                for (int c = 0; c < 4; c++)
                {
                    int v = i * 4 + c;
                    corner[v] = corners[c];
                    p[v] = genes;
                    q[v] = more;
                }
                int t = i * 6, b = i * 4;
                tris[t] = b; tris[t + 1] = b + 1; tris[t + 2] = b + 2;
                tris[t + 3] = b + 1; tris[t + 4] = b + 3; tris[t + 5] = b + 2;
            }

            var mesh = new Mesh { name = "ZenEntityParticles", indexFormat = UnityEngine.Rendering.IndexFormat.UInt32 };
            mesh.vertices = verts;
            mesh.SetUVs(0, corner);
            mesh.SetUVs(1, p);
            mesh.SetUVs(2, q);
            mesh.triangles = tris;
            // the shader moves everything, so tell Unity it can be anywhere near the core
            mesh.bounds = new Bounds(Vector3.zero, Vector3.one * 12);
            return mesh;
        }

        void Update()
        {
            if (material == null) return;
            float dt = Mathf.Min(Time.deltaTime, 0.1f);
            time += dt;

            if (State != lastState)
            {
                // finishing a thought blooms, even before the words arrive
                if (lastState == "thinking" && State != "thinking") bloom = Mathf.Max(bloom, 0.8f);
                lastState = State;
            }

            bool thinking = State == "thinking";
            bool asleep = State == "sleeping" || State == "offline";
            spiral = Mathf.Lerp(spiral, thinking ? 1f : 0f, 1 - Mathf.Exp(-dt * (thinking ? 2.2f : 1.4f)));
            listen = Mathf.Lerp(listen, State == "listening" ? 1f : 0f, 1 - Mathf.Exp(-dt * 4f));
            sleep = Mathf.Lerp(sleep, asleep ? 1f : 0f, 1 - Mathf.Exp(-dt * 1.5f));
            bloom = Mathf.Max(0, bloom - dt * 0.75f);

            // calm swirls drift slowly; reasoning spins the spiral arms fast
            float swirlSpeed = asleep ? 0.1f : (0.3f + Arousal * 0.35f) * (State == "listening" ? 1.5f : 1f);
            swirlPhase += dt * swirlSpeed;
            spiralPhase += dt * (0.4f + spiral * 5.5f);

            look = Vector2.Lerp(look, Vector2.ClampMagnitude(Look, 1f), 1 - Mathf.Exp(-dt * 5f));
            // the whole body turns a little towards you too
            transform.localRotation = Quaternion.Euler(look.y * 14f, -look.x * 20f, 0);

            material.SetFloat(TId, time);
            material.SetFloat(SwirlId, swirlPhase);
            material.SetFloat(SpiralPhaseId, spiralPhase);
            material.SetFloat(SpiralId, Mathf.SmoothStep(0, 1, spiral));
            material.SetFloat(BloomId, bloom * bloom * (3 - 2 * bloom));
            material.SetFloat(EnergyId, Energy);
            material.SetFloat(VoiceId, Voice);
            material.SetFloat(MicId, Mic);
            material.SetFloat(ListenId, listen);
            material.SetFloat(DoubtId, Doubt);
            material.SetFloat(FlickerId, Flicker);
            material.SetFloat(SleepId, sleep);
            material.SetFloat(SizeId, 0.026f);
            recede = Mathf.MoveTowards(recede, Covering.Count > 0 ? 1 : 0, Time.deltaTime * 3);
            material.SetFloat(AlphaId, (1f - sleep * 0.45f) * (1f - 0.85f * recede));
            material.SetVector(LookId, new Vector4(look.x, look.y, 0, 0));
            material.SetColor(ColorAId, Mood);
            material.SetColor(ColorBId, Color.Lerp(Mood, Color.white, 0.8f));
            material.SetFloatArray(BandsId, Bands);
        }
    }
}
