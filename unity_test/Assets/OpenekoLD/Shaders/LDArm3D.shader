// LD の立体の腕(LDArm3D)の、肌と袖。2色の塗り + 輪郭線。描く順は Sorting Order、腕どうしの前後は奥行きで決める。
// 番号(Stencil): 画面の左の肌 1・袖 2、右の肌 3・袖 4。重なりの線と影(LD/Arm3DLine)が、相手の上だけに描くのに使う。
Shader "LD/Arm3D"
{
    Properties
    {
        _MainTex ("Sleeve", 2D) = "white" {}
        _Base ("Base", Color) = (1,.95,.9,1)
        _Shade ("Shade", Color) = (.97,.8,.77,1)
        _Line ("Line", Color) = (.24,.17,.17,1)
        _Hollow ("Hollow tint", Vector) = (.05,.20,.20,0)
        _Light ("Light", Vector) = (-.35,.55,.76,0)
        _ShadeAt ("Shade start", Float) = .12
        _ShadeSoft ("Shade softness", Float) = .1
        _HandLight ("Hand light", Vector) = (-.22,.28,.93,0)
        _HandShadeAt ("Hand shade start", Float) = .45
        _Cloth ("Cloth", Float) = 0
        _Width ("Line width", Float) = .017
        _FoldStep ("Min depth step for inner lines (px)", Float) = 0
        _MinPx ("Min line width (screen px)", Float) = 1.1
        _Depth ("Body depth", 2D) = "black" {}
        _DepthMax ("Body depth max", Float) = 0
        _Range ("Depth range", Float) = 1600
        _Band ("Depth band", Float) = .02
        _Id ("Id", Float) = 1
    }
    SubShader
    {
        Tags { "Queue"="Transparent" "RenderType"="Transparent" "IgnoreProjector"="True" "DisableBatching"="True" }
        Lighting Off Blend Off ZTest LEqual ZWrite On
        Stencil { Ref [_Id] Comp Always Pass Replace }
        Pass
        {
            Cull Back
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "LDArm3D.cginc"
            fixed4 _Base, _Shade; float4 _Light, _Hollow, _HandLight; float _ShadeAt, _ShadeSoft, _HandShadeAt, _Cloth;
            v2f vert (appdata v) { return LDVert(v, 0, 0, 0); }
            fixed4 frag (v2f i) : SV_Target
            {
                LDBehind(i); if (_Cloth > .5) { fixed4 c = tex2D(_MainTex, i.uv); return fixed4(c.rgb * _Base.rgb, 1); }
                // 手は、見ている側からの光で塗る(手がどちらを向いても影が少なく、描いた絵の手と同じ平らな塗りになる)
                float3 n = normalize(i.n); float s = smoothstep(-_ShadeSoft, _ShadeSoft, dot(n, _Light.xyz) - _ShadeAt), h = smoothstep(-.06, .06, dot(n, _HandLight.xyz) - _HandShadeAt);
                return fixed4(lerp(_Shade.rgb, _Base.rgb, lerp(s, h, i.hand)) * (1 - saturate(i.uv.x) * (1 - i.hand) * _Hollow.xyz), 1);
            }
            ENDCG
        }
        // 輪郭線: ふくらませた裏側
        Pass
        {
            Cull Front Blend SrcAlpha OneMinusSrcAlpha, One OneMinusSrcAlpha
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "LDArm3D.cginc"
            fixed4 _Line;
            v2f vert (appdata v) { return LDVert(v, 1, 0, -_FoldStep * v.uv.y); }
            fixed4 frag (v2f i) : SV_Target { LDBehind(i); return fixed4(_Line.rgb, i.ink); }
            ENDCG
        }
        // 袖口から見える、袖の内側
        Pass
        {
            Cull Front
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "LDArm3D.cginc"
            fixed4 _Shade; float _Cloth;
            v2f vert (appdata v) { return LDVert(v, 0, 0, _Width > 0 ? .5 : 0); }
            fixed4 frag (v2f i) : SV_Target { clip(_Cloth - .5); LDBehind(i); return _Shade; }
            ENDCG
        }
    }
}
