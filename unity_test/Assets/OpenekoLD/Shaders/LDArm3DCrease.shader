// LD の立体の腕(LDArm3D)の、手の線(指の節・手のひら・爪)。線の太さは輪郭線と同じ決まり(画面で細くなりすぎない)。
// 網目: 頂点=線の真ん中、normal.xy=太らせる向き(輪郭線の太さが1)、uv=(濃さ, 色 0=影の色・1=線の色・2=爪の色)。
Shader "LD/Arm3DCrease"
{
    Properties
    {
        _Line ("Line", Color) = (.24,.17,.17,1)
        _Soft ("Soft line", Color) = (.9,.65,.63,1)
        _Nail ("Nail", Color) = (1,.8,.76,1)
        _Width ("Line width", Float) = .017
        _MinPx ("Min line width (screen px)", Float) = 1.1
        _Bias ("Toward viewer (px)", Float) = 3
        _Depth ("Body depth", 2D) = "black" {}
        _DepthMax ("Body depth max", Float) = 0
        _Range ("Depth range", Float) = 1600
        _Band ("Depth band", Float) = .02
    }
    SubShader
    {
        Tags { "Queue"="Transparent" "RenderType"="Transparent" "IgnoreProjector"="True" "DisableBatching"="True" }
        Lighting Off ZTest LEqual ZWrite Off Cull Off Blend SrcAlpha OneMinusSrcAlpha, One OneMinusSrcAlpha
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "LDArm3D.cginc"
            fixed4 _Line, _Soft, _Nail; float _Bias;
            v2f vert (appdata v) { return LDVert(v, .5, 0, _Bias); }
            fixed4 frag (v2f i) : SV_Target { LDBehind(i); float nail = step(1.5, i.uv.y); return fixed4(lerp(lerp(_Soft.rgb, _Line.rgb, saturate(i.uv.y)), _Nail.rgb, nail), saturate(i.uv.x) * lerp(i.ink, 1, nail)); }
            ENDCG
        }
    }
}
