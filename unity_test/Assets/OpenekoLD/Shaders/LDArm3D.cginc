// LD/Arm3D と LD/Arm3DLine の共通部分。網目の xy は画面の中の場所、z は手前への奥行き(元絵の画素)。
// 絵(スプライト)は奥行きを書かないので、腕どうしの前後だけを奥行きで決める。スプライトとの前後は今までどおり描く順(Sorting Order)で決まるように、腕の奥行きはスプライトのすぐ後ろの薄い層に収める。
#include "UnityCG.cginc"
sampler2D _MainTex, _Depth; float4 _CanvasST, _Tip; float _Range, _Band, _DepthMax, _Width, _Shift, _Px, _MinPx, _FoldStep;
struct appdata { float4 vertex : POSITION; float3 normal : NORMAL; float2 uv : TEXCOORD0; float2 canvas : TEXCOORD1; float2 more : TEXCOORD2; };
struct v2f { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; float3 n : TEXCOORD1; float3 canvas : TEXCOORD2; float ink : TEXCOORD3; float hand : TEXCOORD4; };
float4 LDClip(float2 xy, float z)
{
    float4 p = UnityObjectToClipPos(float4(xy, 0, 1)); float d = saturate(.5 + z / (2 * _Range));
#if defined(UNITY_REVERSED_Z)
    p.z = p.z * (1 - _Band * (1 - .98 * d));
#else
    float near01 = .5 - .5 * p.z / p.w; p.z = (1 - 2 * near01 * (1 - _Band * (1 - .98 * d))) * p.w;
#endif
    return p;
}
// 線の太さ。小さく映した時も、画面で _MinPx より細くしない(細すぎると点線に見える)
float LDWide()
{
    float4 c = UnityObjectToClipPos(float4(0, 0, 0, 1)), u = UnityObjectToClipPos(float4(0, 1, 0, 1)); float px = length((u.xy / u.w - c.xy / c.w) * _ScreenParams.xy) * .5;
    return _Width <= 0 ? 0 : max(_Width, _MinPx / max(px, 1e-4));
}
// grow: ふくらませる幅(1 で線の太さ)、shift: ずらす量(腕の座標)、bias: 手前へ寄せる画素
v2f LDVert(appdata v, float grow, float2 shift, float bias)
{
    v2f o; float wide = LDWide(); o.hand = saturate(v.more.x); o.ink = wide > 0 ? pow(saturate(_Width / wide), .6) : 1;   // 太くした分は、線を薄くして、もとの太さの線を縮めた時と同じ濃さにする
    float2 w = (v.normal.xy + _Tip.xy * v.more.x * 1.2) * wide * grow + shift; o.pos = LDClip(v.vertex.xy + w, v.vertex.z + bias); o.uv = v.uv; o.n = v.normal;
    o.canvas = float3((v.canvas + w / _Px) * _CanvasST.xy + _CanvasST.zw, v.vertex.z); return o;
}
// 体の丸みより後ろにある所は描かない
void LDBehind(v2f i)
{
    if (_DepthMax > 0) { float b = tex2D(_Depth, i.canvas.xy).r; float inside = step(.05, b) * step(0, i.canvas.x) * step(i.canvas.x, 1) * step(0, i.canvas.y) * step(i.canvas.y, 1); clip(i.canvas.z - b * _DepthMax + (1 - inside) * 1e5); }
}
