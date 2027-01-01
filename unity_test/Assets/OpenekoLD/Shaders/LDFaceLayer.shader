// LD の目・眉の層を描くシェーダー。カーブ(_CurveTex: 1行の画像。R=上まぶた G=下まぶた B=元の上まぶた A=元の下まぶた / 眉は R=ずらす量)を
// 毎フレーム LDFace.cs が書き込み、それに合わせて「切り抜き」「列ごとにずらす」「細くする」を行う。
// _Mode: 0=白目(切り抜き) 1=黒目(切り抜き+視線でずらす) 2=上まつ毛 3=下まつ毛 4=二重の線 5=眉
Shader "LD/FaceLayer"
{
    Properties
    {
        [PerRendererData] _MainTex ("Sprite", 2D) = "white" {}
        _CurveTex ("Curve", 2D) = "black" {}
        _LashTex ("Lash (R=middle G=now B=top A=bottom)", 2D) = "black" {}
        _WhiteTex ("White (黒目を切り抜く形)", 2D) = "white" {}
        _Mode ("Mode", Float) = 0
        _Size ("Canvas px (w,h)", Vector) = (1,1,0,0)
        _Offset ("Iris offset px (x,y)", Vector) = (0,0,0,0)
        _T ("Lid", Float) = 0
        _Smile ("Smile", Float) = 0
        _Thin ("Thin", Float) = 0.45
        _Trim ("Trim px (start,end)", Vector) = (5,11,0,0)
        _Follow ("Crease follow", Float) = 0.5
        _Iris ("Iris center px (x,y), scale", Vector) = (0,0,1,0)
        // 黒目の絵を光と瞳孔に分けて描く時(LDEyes。_Art.x が 0 なら、絵をそのまま描く)
        _IrisTex ("Iris without light", 2D) = "black" {}
        _LightTex ("Light in the iris", 2D) = "black" {}
        _Art ("Split on, pupil scale, pupil outer, mix", Vector) = (0,1,2,0)
        _Pupil ("Pupil center px (x,y), radius px (x,y)", Vector) = (0,0,1,1)
        _Light ("Light shift px (x,y), on", Vector) = (0,0,0,0)
        // 黒目に映る物と、下まぶたのふちの涙(LDReact。_ReflectOn と _Tear.x が 0 なら、何も足さない)
        _ReflectTex ("What the eye sees", 2D) = "black" {}
        _Reflect ("Reflection center px (x,y), radius px (x,y)", Vector) = (0,0,1,1)
        _ReflectOn ("Reflection strength", Float) = 0
        _ReflectRaw ("1: color is not multiplied by alpha", Float) = 0
        _Tear ("Tear px, time, line px", Vector) = (0,0,1,0)
        _TearSpan ("Tear from, to, pool px, pool at (0-1)", Vector) = (0,1,0,0)
        _TearColor ("Tear color", Color) = (.72,.88,1,.6)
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
            sampler2D _MainTex; sampler2D _CurveTex; sampler2D _LashTex; sampler2D _WhiteTex; sampler2D _IrisTex; sampler2D _LightTex; float4 _Art, _Pupil, _Light; sampler2D _ReflectTex; float4 _Reflect, _Tear, _TearSpan, _TearColor; float _ReflectOn, _ReflectRaw;
            float _Mode, _T, _Smile, _Thin, _Follow; float4 _Size, _Offset, _Trim, _Iris, _Marks;
            struct appdata { float4 vertex : POSITION; float2 uv : TEXCOORD0; float4 color : COLOR; };
            struct v2f { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; float4 color : COLOR; };
            v2f vert (appdata v) { v2f o; o.pos = UnityObjectToClipPos(v.vertex); o.uv = v.uv; o.color = v.color; return o; }
            // 画面で見える色(ガンマ)で混ぜる時の行き帰り。プロジェクトの色の計算がリニアでもガンマでも、同じ濃さに見えるように
            float3 Seen(float3 c) { return IsGammaSpace() ? c : LinearToGammaSpace(c); }
            float3 Back(float3 c) { return IsGammaSpace() ? c : GammaToLinearSpace(c); }
            float4 Cv(float x) { return tex2Dlod(_CurveTex, float4((x + 0.5) / _Size.x, 0.5, 0, 0)); }
            // 閉じきったまつ毛の太さ(開いている時が 1)
            float LashShut() { return max(.05, .95 * (1 - _Thin) / .55); }
            // まつ毛のはね(本体より上)の長さ: 目が1割あくまでに6割へ戻り、そこから元の長さへ(iki の LASH_KEEP。MIT License、Copyright (c) 2026 Zeikar)
            float Keep(float open) { return open < .1 ? open * 6 : open < .25 ? .6 + (open - .1) / .15 * .25 : .85 + (open - .25) / .75 * .15; }
            float4 frag (v2f i) : SV_Target
            {
                float W = _Size.x, H = _Size.y;
                float px = i.uv.x * W, py = (1 - i.uv.y) * H;           // 左上が原点のピクセル座標
                float4 c = tex2Dlod(_CurveTex, float4(i.uv.x, 0.5, 0, 0));
                float u = c.r * H, lo = c.g * H, up0 = c.b * H, lo0 = c.a * H;
                float sx = px, sy = py, a = 1; float4 k4 = 0;
                if (_Mode < 0.5)      { a = saturate(py - u + 0.5) * saturate(lo - py + 0.5) * saturate(lo - u); }   // 上と下が重なった所(閉じた所)は、縁の半透明も出さない
                else if (_Mode < 1.5) { a = saturate(py - u + 0.5) * saturate(lo - py + 0.5) * saturate(lo - u); float k = max(0.2, _Iris.z); sx = _Iris.x + (px - _Offset.x - _Iris.x) / k; sy = _Iris.y + (py - _Offset.y - _Iris.y) / k;
                                        a *= tex2Dlod(_WhiteTex, float4(i.uv, 0, 0)).a; }   // 黒目は、白目の絵の形で切り抜く(白目の外には出ない)
                else if (_Mode < 2.5) {
                                        // 上まつ毛: 絵のまつ毛の真ん中を通る線(k.r)を、今の線(k.g)へ。上下の縁は線からの近さを保つ。本体より下へ伸びた所(目じりの縦の線)は、目の開きに合わせて縮める
                                        k4 = tex2Dlod(_LashTex, float4(i.uv.x, 0.5, 0, 0)) * H; float open = max(1 - _T, .001), keep = lerp(1, LashShut(), _T) * (1 - .25 * smoothstep(.85, 1, _T) * (1 - _Smile));
                                        float d = py - k4.g, e = max(0, k4.a - k4.r) * keep, f = max(0, k4.r - k4.b) * keep; sy = d > e ? k4.a + (d - e) / min(keep, open) : d < -f ? k4.b + (d + f) / max(.02, keep * lerp(Keep(open), 1, _Smile)) : k4.r + d / keep; }
                else if (_Mode < 3.5) { sy = py - (lo - lo0); a = 1 - _Smile * _T; }
                else if (_Mode < 4.5) { sy = py - _Follow * (u - up0); a = 1 - _T; }
                else                  { sy = py - c.r * H; }
                float2 suv = float2(sx / W, 1 - sy / H);
                float shut = smoothstep(.82, .99, _T);
                if (_Mode > 2.5 && _Mode < 3.5) a *= 1 - shut;
                // 分けた黒目: 瞳孔を、まわりの模様ごとなめらかに広げ・縮める(外側の端では動かさない)
                bool split = _Mode > 0.5 && _Mode < 1.5 && _Art.x > 0.5;
                if (split && abs(_Art.y - 1) > 0.0005)
                {
                    float2 q = (float2(sx, sy) - _Pupil.xy) / _Pupil.zw; float r = max(length(q), 0.0001), k = _Art.y, rim = _Art.z;
                    if (r < rim) { float z = r < k ? 1 / k : (1 + (r - k) * (rim - 1) / (rim - k)) / r; suv = float2((_Pupil.x + q.x * z * _Pupil.z) / W, 1 - (_Pupil.y + q.y * z * _Pupil.w) / H); }
                }
                if (suv.x < 0 || suv.x > 1 || suv.y < 0 || suv.y > 1) a = 0;
                float4 col = tex2Dlod(_MainTex, float4(suv, 0, 0)) * i.color;
                float glow = 0;
                if (split)
                {
                    float4 asIs = tex2Dlod(_MainTex, float4(suv, 0, 0)); col = tex2Dlod(_IrisTex, float4(suv, 0, 0));
                    float4 light = tex2Dlod(_LightTex, float4((sx - _Light.x) / W, 1 - (sy - _Light.y) / H, 0, 0));   // 光は、黒目とは別に置く。色には濃さを掛けてある。全体の濃さは黒目のまま(外へは出ない)
                    col.rgb = col.rgb * (1 - light.a * _Light.z) + light.rgb * _Light.z; col = lerp(asIs, col, _Art.w) * i.color; glow = light.a * _Light.z;
                }
                // 見ている物の映り込み: 丸い鏡なので、左右が逆で、ふちほど縮む。光の下に、うっすら足す(瞳の色は消さない)
                if (_Mode > 0.5 && _Mode < 1.5 && _ReflectOn > 0.001)
                {
                    float2 q = (float2(sx, sy) - _Reflect.xy) / _Reflect.zw; float r2 = dot(q, q);
                    if (r2 < 1) { float2 p = q * (.72 + .28 * r2); float4 seen = tex2Dlod(_ReflectTex, float4(.5 - .5 * p.x, .5 - .5 * p.y, 0, 0)); seen.rgb *= lerp(1, seen.a, _ReflectRaw); float k = _ReflectOn * (1 - smoothstep(.72, 1, r2)) * (1 - glow); float3 add = Seen(seen.rgb / max(seen.a, .001)) * seen.a * k, base = Seen(col.rgb); col.rgb = Back(base + add * (1 - base)); }
                }
                // 涙: 下まぶたの線 lo の上に、表面の光る帯を置く。目の端だけは厚くたまる(白目と黒目の両方に同じ物を描くので、つながって見える)
                if (_Mode < 1.5 && _Tear.x + _TearSpan.z > 0.01)
                {
                    float wide = max(1, _TearSpan.y - _TearSpan.x), t = (px - _TearSpan.x) / wide;
                    if (t > 0 && t < 1)
                    {
                        float g = (t - _TearSpan.w) / .15, thick = (_Tear.x + _TearSpan.z * exp(-g * g)) * sqrt(sqrt(4 * t * (1 - t))) * (1 + .09 * sin(t * 7 + _Tear.y * 1.3) + .05 * sin(t * 15 - _Tear.y * 2.1)), d = lo - py;
                        float3 eye = lerp(Seen(col.rgb), Seen(_TearColor.rgb), saturate(thick - d + .5) * _TearColor.a * (.5 + .5 * saturate(d / max(thick, .01))));
                        float shine = saturate(1.2 - abs(d - thick + .5 * _Tear.z) / _Tear.z) * .85;
                        float pool = max(_TearSpan.z, .01); float2 g1 = float2((t - _TearSpan.w) * wide + pool * .12, d - pool * .5) / (pool * float2(.3, .2)), g2 = float2((t - _TearSpan.w) * wide - pool * .42, d - pool * .24) / (pool * float2(.14, .11));
                        shine = max(shine, .9 * saturate(pool / (2 * _Tear.z)) * max(saturate((1 - dot(g1, g1)) * 2), saturate((1 - dot(g2, g2)) * 2))) * saturate(thick / (2 * _Tear.z));
                        col.rgb = Back(lerp(eye, float3(1, 1, 1), shine));
                    }
                }
                col.a *= a;
                // 閉じきったまつ毛: 太い所だけを、上下を返して重ねる(垂れた弧の形になる)。同じ太さの所へ重ねるので、替わる間も薄くならない
                if (_Mode > 1.5 && _Mode < 2.5 && _T > .7)
                {
                    float s2 = k4.r - (py - k4.g) / lerp(1, LashShut(), _T), in2 = saturate(s2 - k4.b + 2) * saturate(k4.a + 1 - s2);
                    float4 under = tex2Dlod(_MainTex, float4(px / W, 1 - s2 / H, 0, 0)) * i.color; under.a *= in2 * smoothstep(.7, .97, _T) * (1 - _Smile) * step(0, s2) * step(s2, H);
                    float both = under.a + col.a * (1 - under.a); col = float4((under.rgb * under.a + col.rgb * col.a * (1 - under.a)) / max(both, .0001), both);
                }
                // ぎゅっと(＞＜)・点の目は、まつ毛の中央の色で線を引く
                float mark = max(_Marks.x, _Marks.y);
                if (_Mode > 1.5 && _Mode < 2.5 && shut > 0 && mark > 0.001)
                {
                    float span = (_Trim.w - _Trim.z) * W;
                    float mid = .5 * (_Trim.z + _Trim.w) * W;
                    float t = (px - mid) / span;
                    float4 center = Cv(floor(mid));
                    float4 ink = tex2Dlod(_MainTex, float4((floor(mid)+.5)/W, 1-center.b+1.5/H, 0, 0));
                    float3 color = ink.a > .3 ? ink.rgb : float3(.21,.13,.10);
                    float cap = saturate(span * (.5 - abs(t)) + .5);
                    float dy = abs(py - center.r * H);
                    float v = saturate((.5 - t * _Marks.z)) * span * .31;
                    float squeeze = cap * saturate(.5 + span*.065 - abs(dy-v));
                    float calm = cap * saturate(.5 + span*.12 - dy);
                    col = lerp(col, float4(color, lerp(squeeze, calm, saturate(_Marks.y))) * i.color, shut * saturate(mark));
                }
                col.rgb *= col.a;
                return col;
            }
            ENDCG
        }
    }
}

