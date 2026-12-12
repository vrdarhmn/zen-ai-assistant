// Zen's body: a glowing entity made of thousands of particles, all moved on the GPU.
//
// Each particle is a little camera-facing square. Its place is worked out here every
// frame from a few numbers the C# side sends (ZenEntity.cs):
//   _SwirlPhase   calm swirls: three slow streams orbiting around different axes (idle)
//   _SpiralPhase / _Spiral   tight, fast spiral arms (thinking / reasoning)
//   _Bloom        a burst of light outwards (an answer was found)
//   _Bands[8]     Zen's voice spectrum: every particle listens to one band (lip-sync)
//   _Doubt        when Zen isn't sure, particles blink out and jitter (it flickers)
//   _Look         where Zen is looking: the bright nucleus slides that way
Shader "Zen/Entity"
{
    Properties
    {
        _ColorA ("Mood colour", Color) = (0.3, 0.9, 1, 1)
        _ColorB ("Hot colour", Color) = (1, 1, 1, 1)
    }
    SubShader
    {
        Tags { "Queue" = "Transparent" "RenderType" = "Transparent" "IgnoreProjector" = "True" }
        Blend SrcAlpha One
        ZWrite Off
        Cull Off
        Lighting Off

        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.0
            #include "UnityCG.cginc"

            fixed4 _ColorA, _ColorB;
            float _T, _SwirlPhase, _SpiralPhase, _Spiral, _Bloom, _Energy;
            float _Voice, _Mic, _Listen, _Doubt, _Flicker, _Sleep, _Size, _Alpha;
            float4 _Look;
            float _Bands[8];

            struct appdata
            {
                float4 vertex : POSITION;
                float2 corner : TEXCOORD0;   // -1..1 corner of the little square
                float4 p      : TEXCOORD1;   // angle, height, radius, seed
                float4 q      : TEXCOORD2;   // band, kind (0 body, 1 nucleus, 2 dust), size, lane
            };

            struct v2f
            {
                float4 pos : SV_POSITION;
                float2 corner : TEXCOORD0;
                fixed4 color : COLOR;
            };

            float hash(float n) { return frac(sin(n) * 43758.5453); }

            // rotate v around a unit axis by angle a (Rodrigues)
            float3 rotate(float3 v, float3 axis, float a)
            {
                float s = sin(a), c = cos(a);
                return v * c + cross(axis, v) * s + axis * dot(axis, v) * (1 - c);
            }

            v2f vert (appdata v)
            {
                float theta = v.p.x, h = v.p.y, r = v.p.z, seed = v.p.w;
                int band = (int)v.q.x;
                float kind = v.q.y, size = v.q.z, lane = v.q.w;
                float t = _T;

                // ---- calm swirl: three streams of particles orbiting around tilted axes ----
                float3 axis = lane < 0.5 ? float3(0, 1, 0)
                            : lane < 1.5 ? normalize(float3(0.8, 0.55, 0.2))
                                         : normalize(float3(-0.7, 0.45, -0.55));
                float ring = sqrt(saturate(1 - h * h));
                float shell = lerp(0.55, 1.05, r);
                // stream 0 fills a soft sphere; streams 1 and 2 are flattened into tilted bands,
                // so you can see the swirls flowing around the body
                float hb = lane < 0.5 ? h : h * 0.22;
                float ringb = sqrt(saturate(1 - hb * hb));
                float3 calm = float3(cos(theta) * ringb, hb, sin(theta) * ringb) * shell;
                calm = rotate(calm, axis, _SwirlPhase * (0.7 + seed * 0.6));
                // a soft breathing wobble, different for every particle
                calm *= 1 + 0.06 * sin(t * 0.9 + seed * 37) + 0.04 * sin(h * 5 + theta * 2 + t * 1.3);

                // ---- tight spiral: a fast little galaxy with three arms ----
                float rs = 0.12 + r * 0.78;
                float arm = floor(seed * 3) * 2.0944;                 // 120 degrees apart
                float spread = (hash(seed * 91.7) - 0.5) * 0.55 * rs;
                float a = arm + log(rs) * 2.4 + spread + _SpiralPhase * (0.55 / (rs + 0.18));
                float3 spiral = float3(cos(a) * rs, sin(a) * rs, h * 0.07 * (1.2 - rs));
                spiral = rotate(spiral, float3(1, 0, 0), -0.42);       // tilt a little towards you

                float3 pos = lerp(calm, spiral, _Spiral);

                // ---- nucleus: a dense white-hot ball that looks where Zen looks ----
                float3 lookAt = float3(_Look.x * 0.42, _Look.y * 0.34, -0.38 * length(_Look.xy));
                if (kind > 0.5 && kind < 1.5)
                {
                    float3 n = float3(cos(theta) * ring, h, sin(theta) * ring);
                    n = rotate(n, axis, t * (1.5 + seed) + _SpiralPhase * 0.8);
                    pos = n * (0.08 + r * 0.17) * (1 + 0.35 * _Voice + 0.2 * _Bloom) + lookAt;
                }
                // ---- dust: a faint slow halo further out ----
                else if (kind > 1.5)
                {
                    float3 d = float3(cos(theta) * ring, h * 0.55, sin(theta) * ring) * (1.35 + r * 0.75);
                    pos = rotate(d, float3(0, 1, 0), _SwirlPhase * 0.25 + seed);
                    pos *= 1 + _Bloom * 0.5;
                }
                else
                {
                    // the front of the body leans towards where Zen looks
                    float front = saturate(-normalize(pos).z + 0.3);
                    pos.xy += _Look.xy * 0.16 * front;
                }

                // ---- voice: every particle pulses with one band of the spectrum ----
                float amp = _Bands[band];
                float beat = 0.6 + 0.4 * sin(t * 23 + seed * 61);
                float voicePush = amp * 0.42 * beat + _Voice * 0.12;
                // ---- listening: the entity opens up and moves with your voice ----
                float listen = _Listen * (0.08 + 0.05 * sin(t * 4 + seed * 9)) + _Mic * 0.3;
                // ---- bloom: an answer bursts outwards in light ----
                float bloom = _Bloom * (0.35 + seed * 1.1);
                float sleep = 1 - _Sleep * 0.35;
                if (kind < 0.5) pos *= (1 + voicePush + listen + bloom) * sleep;

                // ---- doubt: jitter in place ----
                float tick = floor(t * 22);
                float3 jitter = float3(hash(seed * 13 + tick), hash(seed * 29 + tick), hash(seed * 47 + tick)) - 0.5;
                pos += jitter * _Doubt * 0.07;

                // ---- billboard: a square that always faces the camera ----
                float4 view = mul(UNITY_MATRIX_MV, float4(pos, 1));
                float s = _Size * size * (1 + amp * 0.9 * (kind < 0.5) + _Bloom * 0.6);
                view.xy += v.corner * s;

                v2f o;
                o.pos = mul(UNITY_MATRIX_P, view);
                o.corner = v.corner;

                // ---- colour: hotter in the middle, mood colour outside ----
                float inner = kind > 0.5 && kind < 1.5 ? 0.85 : (kind > 1.5 ? 0.0 : saturate(1.05 - r) * 0.55);
                fixed3 c = lerp(_ColorA.rgb, _ColorB.rgb, saturate(inner + _Bloom * 0.6 + amp * 0.35));
                float twinkle = 0.6 + 0.4 * sin(t * (2 + seed * 3) + seed * 80);
                float alpha = kind > 1.5 ? 0.16 : (kind > 0.5 ? 0.5 : 0.42);
                alpha *= twinkle * (0.55 + 0.45 * _Energy) * _Alpha * (1 + _Bloom * 0.8 + amp * 0.8);
                // when unsure: particles blink out at random, and the whole body stutters
                float blink = hash(seed * 7.13 + tick) < _Doubt * 0.55 ? 0.06 : 1;
                alpha *= blink * _Flicker;
                o.color = fixed4(c, alpha);
                return o;
            }

            fixed4 frag (v2f i) : SV_Target
            {
                float d = dot(i.corner, i.corner);
                float glow = exp(-d * 4.5) - 0.011;     // soft round dot, zero at the edge
                clip(glow);
                return fixed4(i.color.rgb, i.color.a * glow);
            }
            ENDCG
        }
    }
}
