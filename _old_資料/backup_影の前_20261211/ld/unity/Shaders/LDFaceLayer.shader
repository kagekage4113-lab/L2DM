// LD の目・眉の層を描くシェーダー。カーブ(_CurveTex: 1行の画像。R=上まぶた G=下まぶた B=元の上まぶた A=元の下まぶた / 眉は R=ずらす量)を
// 毎フレーム LDFace.cs が書き込み、それに合わせて「切り抜き」「列ごとにずらす」「細くする」を行う。
// _Mode: 0=白目(切り抜き) 1=黒目(切り抜き+視線でずらす) 2=上まつ毛 3=下まつ毛 4=二重の線 5=眉
Shader "LD/FaceLayer"
{
    Properties
    {
        [PerRendererData] _MainTex ("Sprite", 2D) = "white" {}
        _CurveTex ("Curve", 2D) = "black" {}
        _Mode ("Mode", Float) = 0
        _Size ("Canvas px (w,h)", Vector) = (1,1,0,0)
        _Offset ("Iris offset px (x,y)", Vector) = (0,0,0,0)
        _T ("Lid", Float) = 0
        _Smile ("Smile", Float) = 0
        _Thin ("Thin", Float) = 0.45
        _Trim ("Trim px (start,end)", Vector) = (5,11,0,0)
        _Follow ("Crease follow", Float) = 0.5
        _Iris ("Iris center px (x,y), scale", Vector) = (0,0,1,0)
    }
    SubShader
    {
        Tags { "Queue"="Transparent" "RenderType"="Transparent" "IgnoreProjector"="True" "PreviewType"="Plane" "CanUseSpriteAtlas"="False" }
        Cull Off ZWrite Off Lighting Off
        Blend One OneMinusSrcAlpha
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            sampler2D _MainTex; sampler2D _CurveTex;
            float _Mode, _T, _Smile, _Thin, _Follow; float4 _Size, _Offset, _Trim, _Iris;
            struct appdata { float4 vertex : POSITION; float2 uv : TEXCOORD0; float4 color : COLOR; };
            struct v2f { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; float4 color : COLOR; };
            v2f vert (appdata v) { v2f o; o.pos = UnityObjectToClipPos(v.vertex); o.uv = v.uv; o.color = v.color; return o; }
            float4 frag (v2f i) : SV_Target
            {
                float W = _Size.x, H = _Size.y;
                float px = i.uv.x * W, py = (1 - i.uv.y) * H;           // 左上が原点のピクセル座標
                float4 c = tex2Dlod(_CurveTex, float4(i.uv.x, 0.5, 0, 0));
                float u = c.r * H, lo = c.g * H, up0 = c.b * H, lo0 = c.a * H;
                float sx = px, sy = py, a = 1;
                if (_Mode < 0.5)      { a = saturate(py - u + 0.5) * saturate(lo - py + 0.5); }
                else if (_Mode < 1.5) { a = saturate(py - u + 0.5) * saturate(lo - py + 0.5); float k = max(0.2, _Iris.z); sx = _Iris.x + (px - _Offset.x - _Iris.x) / k; sy = _Iris.y + (py - _Offset.y - _Iris.y) / k; }
                else if (_Mode < 2.5) { sy = up0 + (py - u) / (1 - _Thin * _T); float closing = smoothstep(0.7, 1.0, _T) * (1 - _Smile); a = 1 - closing * saturate(((u - py) - _Trim.x) / (_Trim.y - _Trim.x));
                                        // 目頭・目じりより外(まつ毛の跳ね・縁取りの先)は、閉じるほど消す(閉じた時に、外に取り残されないように)
                                        if (_Trim.w > _Trim.z) { float outE = saturate(max(_Trim.z * W - px, px - _Trim.w * W) / 6.0); a *= 1 - outE * saturate((_T - 0.3) * 2.0); } }
                else if (_Mode < 3.5) { sy = py - (lo - lo0); a = 1 - _Smile * _T; }
                else if (_Mode < 4.5) { sy = py - _Follow * (u - up0); a = 1 - _T; }
                else                  { sy = py - c.r * H; }
                float2 suv = float2(sx / W, 1 - sy / H);
                if (suv.x < 0 || suv.x > 1 || suv.y < 0 || suv.y > 1) return 0;
                float4 col = tex2Dlod(_MainTex, float4(suv, 0, 0)) * i.color;
                col.a *= a; col.rgb *= col.a;
                return col;
            }
            ENDCG
        }
    }
}
