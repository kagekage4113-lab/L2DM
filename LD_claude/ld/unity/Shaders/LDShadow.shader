// LD の落ち影。影の絵(_MainTex)を、受ける物(脚・首・顔など)の形(_MaskTex)の中だけに描く。
// 掛け算: 下の色 × lerp(1, 割合, 濃さ)。色は付けず、下の色を暗くするだけ(_MainTex の RGB = 暗くする割合、A = 濃さ)。
// 影は、影を落とす物(スカート・前髪など)と一緒に動く(揺れもの LDSwayBend の網でも動く)。受ける物の形は、受ける物の位置で決まる。
// _MaskW2L: 世界 → 受ける物の座標 / _MaskST: 受ける物の座標 → 画像の UV(xy=倍率, zw=ずらし) / _MaskRect: 画像の中の、その絵の範囲(UV)
Shader "LD/Shadow"
{
    Properties
    {
        [PerRendererData] _MainTex ("Shadow", 2D) = "white" {}
        _MaskTex ("Receiver", 2D) = "white" {}
        _MaskST ("Receiver UV scale/offset", Vector) = (1,1,0,0)
        _MaskRect ("Receiver UV rect", Vector) = (0,0,1,1)
        _Strength ("Strength", Float) = 1
    }
    SubShader
    {
        Tags { "Queue"="Transparent" "RenderType"="Transparent" "IgnoreProjector"="True" "PreviewType"="Plane" "CanUseSpriteAtlas"="False" }
        Cull Off ZWrite Off Lighting Off
        Blend DstColor Zero
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            sampler2D _MainTex; sampler2D _MaskTex;
            float4 _MaskST, _MaskRect; float _Strength; float4x4 _MaskW2L;
            struct appdata { float4 vertex : POSITION; float2 uv : TEXCOORD0; float4 color : COLOR; };
            struct v2f { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; float4 color : COLOR; float2 muv : TEXCOORD1; };
            v2f vert (appdata v)
            {
                v2f o; o.pos = UnityObjectToClipPos(v.vertex); o.uv = v.uv; o.color = v.color;
                float4 w = mul(unity_ObjectToWorld, v.vertex);
                float4 l = mul(_MaskW2L, w);
                o.muv = l.xy * _MaskST.xy + _MaskST.zw;
                return o;
            }
            float4 frag (v2f i) : SV_Target
            {
                float4 c = tex2D(_MainTex, i.uv) * i.color;
                float inside = step(_MaskRect.x, i.muv.x) * step(_MaskRect.y, i.muv.y) * step(i.muv.x, _MaskRect.z) * step(i.muv.y, _MaskRect.w);
                float m = tex2D(_MaskTex, i.muv).a * inside;
                float a = saturate(c.a * m * _Strength);
                return float4(lerp(float3(1, 1, 1), c.rgb, a), 1);
            }
            ENDCG
        }
    }
}
