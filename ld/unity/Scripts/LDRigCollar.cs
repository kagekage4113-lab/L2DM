// 首を傾けた時に、首の縁が襟から離れて間に後ろの髪や背景が見えるのを直す計算。Unity の型を使わない(Python の写しは ld/rig/neckspine.py)。
//   襟はゆがめず、首の絵のほうを直す: 襟の上端から下では、首の縁を立ち姿の位置より内側へ動かさない(首の付け根が襟に付いたまま伸びる)。
//   襟より上へは、首の太さの半分ほどでなめらかに元の曲がりへ戻る。首の真ん中は動かさない。
//   首の頂点なら何で動かした後でも使える(顔の横向きで首を動かした時も同じ)。座標は y 下向き、単位は何でもよい(全部同じなら)。
using System;

public static class LDRigCollar
{
    public const float Ramp = 1.1f;   // 襟の上端から上へ、補正が消えるまでの高さ(首の太さの半分の倍)

    // 頂点ごとの強さ。cx: 首の真ん中、half: 首の太さの半分、top・edge: 画面の左・右の、襟の上端の高さと首の縁の位置
    public static void Weights(float[] x0, float[] y0, float cx, float half, float topL, float topR, float edgeL, float edgeR, out float[] left, out float[] right)
    {
        int n = x0.Length; left = new float[n]; right = new float[n]; float r = Ramp * half;
        for (int i = 0; i < n; i++)
        {
            left[i] = S((y0[i] - (topL - r)) / r) * S((cx - x0[i]) / Math.Max(cx - edgeL, 1e-3f * half));
            right[i] = S((y0[i] - (topR - r)) / r) * S((x0[i] - cx) / Math.Max(edgeR - cx, 1e-3f * half));
        }
    }

    // 立ち姿より内側へ入った分を戻す(横だけ)。amount: 効き(0〜1)
    public static void Hold(float[] x0, float[] x, float[] left, float[] right, float amount)
    {
        for (int i = 0; i < x.Length; i++)
        {
            float d = x[i] - x0[i];
            if (d > 0f) x[i] -= amount * d * left[i]; else if (d < 0f) x[i] -= amount * d * right[i];
        }
    }
    static float S(float t) => LDRigHinge.Smooth(LDRigHinge.Clamp01(t));
}
