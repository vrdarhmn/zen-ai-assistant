// Zen's post-processing: bloom (bright things spill soft light), a faint
// chromatic fringe towards the screen edges, and a digital glitch used for
// a split second when Zen changes state.
Shader "Hidden/ZenBloom"
{
    Properties
    {
        _MainTex ("Texture", 2D) = "white" {}
    }

    CGINCLUDE
    #include "UnityCG.cginc"

    sampler2D _MainTex, _SourceTex;
    float4 _MainTex_TexelSize;
    half4 _Filter;        // threshold, threshold - knee, 2 * knee, 0.25 / (knee + 0.00001)
    half _Intensity;
    half _Fringe;
    half _Glitch;

    struct v2f { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; };

    v2f vert (appdata_img v)
    {
        v2f o;
        o.pos = UnityObjectToClipPos(v.vertex);
        o.uv = v.texcoord;
        return o;
    }

    half3 Box (float2 uv, float delta)
    {
        float4 o = _MainTex_TexelSize.xyxy * float2(-delta, delta).xxyy;
        half3 s = tex2D(_MainTex, uv + o.xy).rgb + tex2D(_MainTex, uv + o.zy).rgb
                + tex2D(_MainTex, uv + o.xw).rgb + tex2D(_MainTex, uv + o.zw).rgb;
        return s * 0.25h;
    }

    half3 Prefilter (half3 c)
    {
        half brightness = max(c.r, max(c.g, c.b));
        half soft = brightness - _Filter.y;
        soft = clamp(soft, 0, _Filter.z);
        soft = soft * soft * _Filter.w;
        half contribution = max(soft, brightness - _Filter.x) / max(brightness, 0.00001);
        return c * contribution;
    }

    float Hash (float n) { return frac(sin(n) * 43758.5453); }
    ENDCG

    SubShader
    {
        Cull Off ZTest Always ZWrite Off

        Pass // 0: pick out the bright parts, half size
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            half4 frag (v2f i) : SV_Target { return half4(Prefilter(Box(i.uv, 1)), 1); }
            ENDCG
        }

        Pass // 1: blur down
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            half4 frag (v2f i) : SV_Target { return half4(Box(i.uv, 1), 1); }
            ENDCG
        }

        Pass // 2: blur up, adding onto the larger level
        {
            Blend One One
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            half4 frag (v2f i) : SV_Target { return half4(Box(i.uv, 0.5), 1); }
            ENDCG
        }

        Pass // 3: combine with the picture, fringe and glitch
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            half4 frag (v2f i) : SV_Target
            {
                float2 uv = i.uv;
                if (_Glitch > 0.001)
                {
                    // shift a few random horizontal bands sideways
                    float band = floor(uv.y * 38.0 + floor(_Time.y * 24.0) * 7.0);
                    float h = Hash(band);
                    if (h > 0.78) uv.x += (Hash(band + 1.7) - 0.5) * 0.06 * _Glitch;
                }
                float2 fromCentre = uv - 0.5;
                float2 shift = fromCentre * dot(fromCentre, fromCentre) * (_Fringe + _Glitch * 0.03);
                half3 c;
                c.r = tex2D(_SourceTex, uv + shift).r;
                c.g = tex2D(_SourceTex, uv).g;
                c.b = tex2D(_SourceTex, uv - shift).b;
                c += Box(uv, 0.5) * _Intensity;
                // gentle tone curve so stacked glows roll off instead of clipping
                c = c / (1.0 + max(0, max(c.r, max(c.g, c.b)) - 1.0) * 0.5);
                return half4(c, 1);
            }
            ENDCG
        }
    }
}
