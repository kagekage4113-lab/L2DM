// LD の立体の腕(LDArm3D)の、重なりの影と線。影は、相手の番号(_Other・_Other2・_Other3)の所だけ。線は、自分の番号(_Own)でない所に描く。
Shader "LD/Arm3DLine"
{
    Properties
    {
        _Line ("Line", Color) = (.24,.17,.17,1)
        _Shadow ("Shadow (multiply)", Color) = (.87,.87,.92,1)
        _Width ("Line width", Float) = .017
        _Shift ("Shadow shift", Float) = .07
        _MinPx ("Min line width (screen px)", Float) = 1.1
        _Depth ("Body depth", 2D) = "black" {}
        _DepthMax ("Body depth max", Float) = 0
        _Range ("Depth range", Float) = 1600
        _Band ("Depth band", Float) = .02
        _Own ("Own id", Float) = 1
        _Other ("Other id", Float) = 2
        _Other2 ("Other id 2", Float) = 7
        _Other3 ("Other id 3", Float) = 7
    }
    SubShader
    {
        Tags { "Queue"="Transparent" "RenderType"="Transparent" "IgnoreProjector"="True" "DisableBatching"="True" }
        Lighting Off ZWrite Off ZTest LEqual
        // 影: 光と反対へ少しずらした形を、相手の上にだけ掛け算。番号に印(8)を付け、同じ所に二度掛けない
        Pass
        {
            Cull Back Blend DstColor Zero
            Stencil { Ref [_Other] ReadMask 15 WriteMask 8 Comp Equal Pass Invert }
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "LDArm3D.cginc"
            fixed4 _Shadow;
            v2f vert (appdata v) { return LDVert(v, 1, float2(.35, -.94) * _Shift, -2); }
            fixed4 frag (v2f i) : SV_Target { LDBehind(i); return _Shadow; }
            ENDCG
        }
        Pass
        {
            Cull Back Blend DstColor Zero
            Stencil { Ref [_Other2] ReadMask 15 WriteMask 8 Comp Equal Pass Invert }
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "LDArm3D.cginc"
            fixed4 _Shadow;
            v2f vert (appdata v) { return LDVert(v, 1, float2(.35, -.94) * _Shift, -2); }
            fixed4 frag (v2f i) : SV_Target { LDBehind(i); return _Shadow; }
            ENDCG
        }
        Pass
        {
            Cull Back Blend DstColor Zero
            Stencil { Ref [_Other3] ReadMask 15 WriteMask 8 Comp Equal Pass Invert }
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "LDArm3D.cginc"
            fixed4 _Shadow;
            v2f vert (appdata v) { return LDVert(v, 1, float2(.35, -.94) * _Shift, -2); }
            fixed4 frag (v2f i) : SV_Target { LDBehind(i); return _Shadow; }
            ENDCG
        }
        // 線: 手前にある方のふち
        Pass
        {
            Cull Front Blend SrcAlpha OneMinusSrcAlpha, One OneMinusSrcAlpha
            Stencil { Ref [_Own] ReadMask 7 Comp NotEqual }
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "LDArm3D.cginc"
            fixed4 _Line;
            v2f vert (appdata v) { return LDVert(v, 1, 0, 10 * v.more.y); }
            fixed4 frag (v2f i) : SV_Target { LDBehind(i); return fixed4(_Line.rgb, i.ink); }
            ENDCG
        }
    }
}
