// 部品の絵から網目を作って動かす物(LDArmMesh・LDRigPartMesh)が共通で使う、Unity の型の小さな道具。
using UnityEngine;

public static class LDRigMeshTools
{
    // 絵の画素を読む(読み取りを許可していなければ null)
    public static Color32[] Pixels(Texture2D t)
    {
        if (t == null) return null;
        Color32[] p;
        try { p = t.GetPixels32(); } catch (UnityException) { p = null; }
        return p == null || p.Length != t.width * t.height ? null : p;
    }

    // Unity の画素(下の行から)⇔ 上の行からの RGBA
    public static byte[] TopDown(Color32[] pix, int w, int h)
    {
        var rgba = new byte[w * h * 4];
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { var c = pix[(h - 1 - y) * w + x]; int k = 4 * (y * w + x); rgba[k] = c.r; rgba[k + 1] = c.g; rgba[k + 2] = c.b; rgba[k + 3] = c.a; }
        return rgba;
    }
    public static Color32[] BottomUp(byte[] o, int w, int h)
    {
        var c = new Color32[w * h];
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { int k = 4 * (y * w + x); c[(h - 1 - y) * w + x] = new Color32(o[k], o[k + 1], o[k + 2], o[k + 3]); }
        return c;
    }
    // 上の行からの濃さ
    public static byte[] Alpha(byte[] rgba) { var a = new byte[rgba.Length / 4]; for (int i = 0; i < a.Length; i++) a[i] = rgba[4 * i + 3]; return a; }

    // 基準姿勢からの z の回転(ラジアン、Unity の向き: 反時計回りが正)
    public static float DeltaZ(Quaternion rest, Quaternion now)
    {
        var q = Quaternion.Inverse(rest) * now;
        float a = 2f * Mathf.Atan2(q.z, q.w);
        if (a > Mathf.PI) a -= 2f * Mathf.PI; else if (a < -Mathf.PI) a += 2f * Mathf.PI;
        return a;
    }

    // 作った物を消す(再生中とそうでない時で消し方が違う)
    public static void Kill(Object o) { if (o == null) return; if (Application.isPlaying) Object.Destroy(o); else Object.DestroyImmediate(o); }
}
