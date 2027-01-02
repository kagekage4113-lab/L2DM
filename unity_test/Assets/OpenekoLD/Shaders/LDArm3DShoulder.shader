// LD の立体の腕(LDArm3D)の、肩の布。元の絵をそのまま貼った網目。番号(Stencil)は袖と同じなので、袖の線はこの上に描かれず、手の影は落ちる。
Shader "LD/Arm3DShoulder"
{
    Properties
    {
        _MainTex ("Shoulder", 2D) = "white" {}
        _Depth ("Body depth", 2D) = "black" {}
        _DepthMax ("Body depth max", Float) = 0
        _Range ("Depth range", Float) = 1600
        _Band ("Depth band", Float) = .02
        _Id ("Id", Float) = 2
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
            v2f vert (appdata v) { return LDVert(v, 0, 0, 0); }
            // more.x(hand): 網目の端(胸の側・腕の側)で薄くして、体と袖の絵になじませる
            fixed4 frag (v2f i) : SV_Target { LDBehind(i); fixed4 c = tex2D(_MainTex, i.uv); c.a *= i.hand; clip(c.a - .02); return c; }
            ENDCG
        }
    }
}
