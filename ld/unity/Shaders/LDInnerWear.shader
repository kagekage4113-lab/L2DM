// LD の衣装(インナー)の色を変える。生地の色ひとつ。線・陰影・透明度は元の絵のまま。
// 色と数値は LDInnerWear がこの絵だけに渡す(MaterialPropertyBlock)。材質や元の絵には色を焼き込まない。
// 式は ld/basematch/innerwear.py の recolor と同じ(色の値はガンマのまま。リニアのプロジェクトでは中で直す):
//   明るさ L = 0.299R + 0.587G + 0.114B、陰影 s = L / 生地の明るさ(_IWBase)
//   影の割合 r = (1 - s) / 影の深さ、影の幅 = max(色の明るさ × 影の深さ, 影の最小の幅)、基準 = max(色の明るさ, 影の幅 + 影の下限)
//   新しい明るさ = 基準 - r × 影の幅。色相・彩度は指定の色(_IWHSL)。s が線の暗さより下の所は元の絵を残す。
Shader "LD/InnerWear"
{
    Properties
    {
        [PerRendererData] _MainTex ("Sprite", 2D) = "white" {}
        [PerRendererData] _IWOn ("Recolor", Float) = 0
        [PerRendererData] _IWHSL ("Color HSL", Vector) = (0,0,1,0)
        [PerRendererData] _IWBase ("Base lum", Float) = 1
        [PerRendererData] _IWLine ("Line lo/hi", Vector) = (0.25,0.5,0,0)
        [PerRendererData] _IWShade ("Depth/minShade/floor", Vector) = (0.2,0.12,0.02,0)
    }
    SubShader
    {
        Tags { "Queue"="Transparent" "RenderType"="Transparent" "IgnoreProjector"="True" "PreviewType"="Plane" "CanUseSpriteAtlas"="True" }
        Cull Off ZWrite Off Lighting Off
        Blend One OneMinusSrcAlpha
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            sampler2D _MainTex;
            float _IWOn, _IWBase; float4 _IWHSL, _IWLine, _IWShade;
            struct appdata { float4 vertex : POSITION; float2 uv : TEXCOORD0; float4 color : COLOR; };
            struct v2f { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; float4 color : COLOR; };
            v2f vert (appdata v) { v2f o; o.pos = UnityObjectToClipPos(v.vertex); o.uv = v.uv; o.color = v.color; return o; }
            float hue2(float p, float q, float t)
            {
                t = frac(t);
                return t < 1.0 / 6 ? p + (q - p) * 6 * t : (t < 0.5 ? q : (t < 2.0 / 3 ? p + (q - p) * (2.0 / 3 - t) * 6 : p));
            }
            float3 hsl2rgb(float h, float s, float l)
            {
                float q = l < 0.5 ? l * (1 + s) : l + s - l * s; float p = 2 * l - q;
                return float3(hue2(p, q, h + 1.0 / 3), hue2(p, q, h), hue2(p, q, h - 1.0 / 3));
            }
            float4 frag (v2f i) : SV_Target
            {
                float4 c = tex2D(_MainTex, i.uv);
                float3 rgb = c.rgb;
                if (_IWOn > 0.5)
                {
                    // 式は元の絵の色(ガンマのままの値)で計算する。プロジェクトがリニアなら一度ガンマに直して、最後に戻す
                    #ifndef UNITY_COLORSPACE_GAMMA
                    rgb = LinearToGammaSpace(rgb);
                    #endif
                    float L = dot(rgb, float3(0.299, 0.587, 0.114));
                    float s = L / max(_IWBase, 1e-3);
                    float lt = _IWHSL.z; float d = max(_IWShade.x, 1e-3);
                    float amp = max(lt * d, _IWShade.y); float b0 = max(lt, amp + _IWShade.z);
                    float lo = saturate(b0 - (1 - s) / d * amp);
                    float3 nc = hsl2rgb(_IWHSL.x, _IWHSL.y, lo);
                    float w = saturate((_IWLine.y - s) / max(_IWLine.y - _IWLine.x, 1e-3));
                    rgb = lerp(nc, rgb, w);
                    #ifndef UNITY_COLORSPACE_GAMMA
                    rgb = GammaToLinearSpace(rgb);
                    #endif
                }
                float4 o = float4(rgb, c.a) * i.color;
                o.rgb *= o.a;   // 前もって透明度を掛ける(Blend One OneMinusSrcAlpha)
                return o;
            }
            ENDCG
        }
    }
}
