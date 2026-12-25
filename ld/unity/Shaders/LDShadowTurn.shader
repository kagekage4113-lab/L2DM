// LD/Shadow(落ち影)の、顔を向けた時用。違うのは1つだけ: 影を受ける形の中の位置を、頂点ごとに受け取る(TEXCOORD1)。
// 顔が横を向くと、受ける物(顔)の形も曲がるので、世界の位置からは決められない。LDKeyformMesh が渡す。
Shader "LD/ShadowTurn"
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
            float4 _MaskRect; float _Strength;
            struct appdata { float4 vertex : POSITION; float2 uv : TEXCOORD0; float2 muv : TEXCOORD1; float4 color : COLOR; };
            struct v2f { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; float2 muv : TEXCOORD1; float4 color : COLOR; };
            v2f vert (appdata v) { v2f o; o.pos = UnityObjectToClipPos(v.vertex); o.uv = v.uv; o.muv = v.muv; o.color = v.color; return o; }
            float4 frag (v2f i) : SV_Target
            {
                float4 c = tex2D(_MainTex, i.uv) * i.color;
                float inside = step(_MaskRect.x, i.muv.x) * step(_MaskRect.y, i.muv.y) * step(i.muv.x, _MaskRect.z) * step(i.muv.y, _MaskRect.w);
                float a = saturate(c.a * tex2D(_MaskTex, i.muv).a * inside * _Strength);
                return float4(lerp(float3(1, 1, 1), c.rgb, a), 1);
            }
            ENDCG
        }
    }
}
