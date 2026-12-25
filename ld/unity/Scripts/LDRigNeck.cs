// 首を1本の柱としてしならせる計算と、頭の回る中心。Unity の型を使わない(Python の写しは ld/rig/neckspine.py)。
//   人の首は、何個もの骨が少しずつ曲がって全体で弧になり、頭は頭蓋骨の付け根(耳の下、画面では口〜鼻の高さ)で回る。
//   前は「あごの所」で頭を回していたので、傾けるとあごが首の横へ飛び出し、首が途中で折れて見えた。
//   ここでは、襟の所(付け根)はまっすぐ、上の端は頭と同じ向きで、その間をなめらかな1本の曲線でつなぐ。首の太さは変えない。
//   座標は y 下向き、角度は画面の時計回りが正(ラジアン)。
using System;

public static class LDRigNeck
{
    public const double HeadUp = .7;      // 頭の回る中心の高さ(0 = あごの所、1 = 目の高さ)
    const double EyeRatio = .25;          // 目の位置が分からない時の、あごから頭のてっぺんまでに対する目の高さ

    /// <summary>頭の回る中心。chin: rig.json の Head の点(あごの付け根)、top: 頭の先、eyeY: 目の高さ(分からなければ NaN)。あごと頭の先を結ぶ線の上に置く。</summary>
    public static void HeadPivot(double chinX, double chinY, double topX, double topY, double eyeY, double up, out double x, out double y)
    {
        double h = chinY - topY, t = double.IsNaN(eyeY) || Math.Abs(h) < 1e-6 ? EyeRatio : (chinY - eyeY) / h;
        t = up * Math.Max(0, Math.Min(.6, t)); x = chinX + t * (topX - chinX); y = chinY + t * (topY - chinY);
    }

    /// <summary>首の頂点を曲げる。base: 首の付け根、pivot: 頭の回る中心(立ち姿)、now: 今の頭の回る中心、turn: 胸に比べた頭の傾き。x,y は立ち姿(またはほかの物が動かした後)の頂点で、答えで上書きする。</summary>
    public static void Pose(float[] x, float[] y, double baseX, double baseY, double pivotX, double pivotY, double nowX, double nowY, double turn)
    {
        double dx = pivotX - baseX, dy = pivotY - baseY, L = Math.Sqrt(dx * dx + dy * dy); if (L < 1e-6) return;
        double ex = dx / L, ey = dy / L, c = Math.Cos(turn), s = Math.Sin(turn), m0x = dx, m0y = dy, m1x = c * dx - s * dy, m1y = s * dx + c * dy;
        for (int i = 0; i < x.Length; i++)
        {
            double px = x[i] - baseX, py = y[i] - baseY, u = (px * ex + py * ey) / L, w = -px * ey + py * ex, v = Math.Max(0, Math.Min(1, u)), v2 = v * v, v3 = v2 * v;
            double a = 2 * v3 - 3 * v2 + 1, b = v3 - 2 * v2 + v, d = -2 * v3 + 3 * v2, f = v3 - v2;
            double gx = a * baseX + b * m0x + d * nowX + f * m1x, gy = a * baseY + b * m0y + d * nowY + f * m1y;
            double da = 6 * v2 - 6 * v, db = 3 * v2 - 4 * v + 1, df = 3 * v2 - 2 * v, tx = da * (baseX - nowX) + db * m0x + df * m1x, ty = da * (baseY - nowY) + db * m0y + df * m1y, k = Math.Sqrt(tx * tx + ty * ty);
            if (k < 1e-9) continue; tx /= k; ty /= k; double r = (u - v) * L;      // 付け根より下と、中心より上は、端の向きのまままっすぐ
            x[i] = (float)(gx - ty * w + tx * r); y[i] = (float)(gy + tx * w + ty * r);
        }
    }

    /// <summary>首・頭の回転(ラジアン、親に比べて)から、胸の中での今の中心の位置。</summary>
    public static void Place(double baseX, double baseY, double pivotX, double pivotY, double neck, out double nowX, out double nowY)
    {
        double c = Math.Cos(neck), s = Math.Sin(neck), dx = pivotX - baseX, dy = pivotY - baseY; nowX = baseX + c * dx - s * dy; nowY = baseY + s * dx + c * dy;
    }
}
