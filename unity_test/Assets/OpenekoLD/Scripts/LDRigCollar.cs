// 首を傾けた時に、首の縁が襟から離れて間に後ろの髪や背景が見えるのを直す計算。Unity の型を使わない(Python の写しは ld/rig/neckspine.py)。
//   襟はゆがめず、首の絵のほうを直す: 襟の上端から下では、首の縁を立ち姿の位置より内側へ動かさない(首の付け根が襟に付いたまま伸びる)。
//   襟より上へは、首の太さの半分ほどでなめらかに元の曲がりへ戻る。首の真ん中は動かさない。
//   首の頂点なら何で動かした後でも使える(顔の横向きで首を動かした時も同じ)。座標は y 下向き、単位は何でもよい(全部同じなら)。
using System;

public static class LDRigCollar
{
    public const float Ramp = 1.1f;   // 襟の上端から上へ、補正が消えるまでの高さ(首の太さの半分の倍)
    const float Reach = .35f;         // 首の縁のまわりで襟を探す幅(同上)

    // 襟の上端と首の縁を絵から測る(neckspine.py の collar と同じ)。neck: 首の絵の濃さ(幅 w・高さ h、左上が x0,y0)、cloth(x,y): 首より手前の服があるか、
    //   joint: 首の付け根の点、chin: 頭の関節の点。測れなければ false
    public static bool Measure(byte[] neck, int w, int h, int x0, int y0, Func<int, int, bool> cloth, float jointX, float jointY, float chinX, float chinY, out float cx, out float half, out float topL, out float topR, out float edgeL, out float edgeR)
    {
        cx = half = topL = topR = edgeL = edgeR = 0f; int y1 = (int)chinY, y2 = (int)jointY, mid = (y1 + y2) / 2;
        Func<int, int, int> edge = (y, s) =>
        {
            int r = y - y0; if (r < 0 || r >= h) return int.MinValue;
            float t = Math.Max(0f, Math.Min(1f, (jointY - y) / Math.Max(jointY - chinY, 1f))); int c = (int)Math.Round(jointX + (chinX - jointX) * t - x0), best = int.MaxValue, at = int.MinValue;
            for (int i = 0; i < w;)      // 真ん中を含む(一番近い)連なりの端
            {
                if (neck[r * w + i] <= 127) { i++; continue; }
                int j = i; while (j + 1 < w && neck[r * w + j + 1] > 127) j++;
                int d = Math.Max(Math.Max(i - c, c - j), 0); if (d < best) { best = d; at = s < 0 ? i : j + 1; }
                i = j + 1;
            }
            return at == int.MinValue ? at : x0 + at;
        };
        int m0 = edge(mid, -1), m1 = edge(mid, 1); if (m0 == int.MinValue || m1 == int.MinValue) return false;
        float hf = (m1 - m0) / 2f; var top = new float[2]; var eg = new float[2];
        for (int i = 0; i < 2; i++)
        {
            int s = i == 0 ? -1 : 1, found = y2;
            for (int y = (int)(y1 - .2f * hf); y < (int)(y2 + 3f * hf); y++)
            {
                int x = edge(y, s); if (x == int.MinValue) continue;
                float a = x - s * .1f * hf, b = x + s * Reach * hf; int lo = Math.Max((int)Math.Min(a, b), 0), hi = (int)Math.Max(a, b); bool all = true;
                for (int k = 0; k < 3 && all; k++) { bool any = false; for (int q = lo; q <= hi && !any; q++) any = cloth(q, y + k); all = any; }
                if (all) { found = y; break; }
            }
            int e = edge(found, s); top[i] = found; eg[i] = e != int.MinValue ? e : i == 0 ? m0 : m1;
        }
        cx = (eg[0] + eg[1]) / 2f; half = Math.Max((eg[1] - eg[0]) / 2f, 1f); topL = top[0]; topR = top[1]; edgeL = eg[0]; edgeR = eg[1]; return true;
    }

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
