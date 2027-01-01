// LD の立体の腕(LDArm3D)の、手の絵。絵は色を持たず、赤=影の濃さ・緑=線の濃さ・透明度=形。キャラの肌・影・線の色で塗る。
// 番号(Stencil)は肌と同じなので、袖の影も手の絵に落ちる。
Shader "LD/Arm3DHand"
{
    Properties
    {
        _MainTex ("Hands", 2D) = "black" {}
        _Base ("Base", Color) = (1,.95,.9,1)
        _Shade ("Shade", Color) = (.97,.8,.77,1)
        _Line ("Line", Color) = (.24,.17,.17,1)
        _Fade ("Fade (amount, bottom from, bottom to)", Vector) = (1,0,0,0)
        _Depth ("Body depth", 2D) = "black" {}
        _DepthMax ("Body depth max", Float) = 0
        _Range ("Depth range", Float) = 1600
        _Band ("Depth band", Float) = .02
        _Id ("Id", Float) = 1
    }
    SubShader
    {
        Tags { "Queue"="Transparent" "RenderType"="Transparent" "IgnoreProjector"="True" "DisableBatching"="True" }
        Lighting Off ZTest LEqual ZWrite On Cull Off Blend SrcAlpha OneMinusSrcAlpha, One OneMinusSrcAlpha
        Stencil { Ref [_Id] Comp Always Pass Replace }
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "LDArm3D.cginc"
            fixed4 _Base, _Shade, _Line; float4 _Fade;
            v2f vert (appdata v) { return LDVert(v, 0, 0, 0); }
            fixed4 frag (v2f i) : SV_Target
            {
                LDBehind(i); fixed4 t = tex2D(_MainTex, i.uv); float a = t.a * _Fade.x * smoothstep(_Fade.y, _Fade.z, i.uv.y); clip(a - .02);
                return fixed4(lerp(lerp(_Base.rgb, _Shade.rgb, t.r), _Line.rgb, t.g), a);
            }
            ENDCG
        }
    }
}
