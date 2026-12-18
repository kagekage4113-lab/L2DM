// 手の入れ替えと手首の返しの計算(Unity の型を使わない。テストから Python と比べる)。
//   座標はすべて「そろえた座標」(画面左の腕の向き、y は下向き)。角度はラジアン。
public static class LDHandMath
{
    static float Wrap(float a)
    {
        const float P = 3.14159265358979f;
        a = (a + P) % (2f * P); if (a < 0f) a += 2f * P; return a - P;
    }

    /// <summary>手首 wx が体の中心線(自分の肩 sx と反対の肩 osx の真ん中)を越えて反対側にあるか。</summary>
    public static bool Across(float sx, float wx, float osx)
    {
        float cx = (sx + osx) * .5f;
        return System.Math.Sign(wx - cx) != System.Math.Sign(sx - cx);
    }

    /// <summary>Across に「余裕」を付けたもの(境目で手が行ったり来たりしないように)。
    /// 今が越えた側(was)なら、自分の側へ margin 戻るまで越えたままにする。今が自分の側なら、反対側へ margin 越えた時に越えたとする。
    /// margin は肩どうしの間の長さに対する割合。0 なら Across と同じ。</summary>
    public static bool AcrossKeep(float sx, float wx, float osx, float margin, bool was)
    {
        float cx = (sx + osx) * .5f, side = System.Math.Sign(sx - cx);
        float m = margin * System.Math.Abs(sx - osx);
        float d = (wx - cx) * -side;   // 反対側へ越えた長さ(自分の側ではマイナス)
        if (margin <= 0f) return Across(sx, wx, osx);
        return was ? d > -m : d > m;
    }

    /// <summary>腕を組んでいるか。手首 w が体の中心線(自分の肩 s と反対の肩 os の真ん中)を越え、
    /// 反対の上腕(os→oe)までの距離が上腕の長さ×nearFrac より近い時。qx,qy は反対の上腕でいちばん近い点。</summary>
    public static bool Crossed(float sx, float wx, float wy, float osx, float osy, float oex, float oey, float nearFrac, out float qx, out float qy)
    {
        float ux = oex - osx, uy = oey - osy, l2 = ux * ux + uy * uy;
        float t = l2 > 1e-12f ? ((wx - osx) * ux + (wy - osy) * uy) / l2 : 0f;
        if (t < 0f) t = 0f; else if (t > 1f) t = 1f;
        qx = osx + t * ux; qy = osy + t * uy;
        float dx = wx - qx, dy = wy - qy;
        float dist = (float)System.Math.Sqrt(dx * dx + dy * dy), len = (float)System.Math.Sqrt(l2);
        return Across(sx, wx, osx) && dist < nearFrac * len;
    }

    /// <summary>手先を点 q へ向ける手首の回り(正が小指側)。handDir0 は基準姿勢で手首から手の中心への向き、
    /// tu・tf は上腕・前腕の回り。親指側 radial・小指側 ulnar(ラジアン)で止める。</summary>
    public static float Turn(float handDir0, float tu, float tf, float wx, float wy, float qx, float qy, float radial, float ulnar)
    {
        float th = Wrap((float)System.Math.Atan2(qy - wy, qx - wx) - (handDir0 + tu + tf));
        if (th < -radial) th = -radial; else if (th > ulnar) th = ulnar;
        return th;
    }

    /// <summary>目標の角度へ近づける(この秒数で残りの約 6 割)。</summary>
    public static float Follow(float cur, float target, float dt, float seconds)
    {
        float k = seconds > 0f ? 1f - (float)System.Math.Exp(-dt / seconds) : 1f;
        return cur + k * Wrap(target - cur);
    }
}
