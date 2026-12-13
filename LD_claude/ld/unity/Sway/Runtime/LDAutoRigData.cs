// 自動リギングのデータ(Layout/autorig_<部品名>.json)を読む。
// Python(ld/autorig/export.py)が絵の形から作った「中心線・節・固定域」を、OpenekoHair の背骨に使うためのもの。
//
// 座標の決まり(JSON の中):
//   画像ローカル = その部品の PNG の左上が原点、右 +X、下 +Y、単位 px。
//   Unity の Sprite は左下が原点なので、ここで (u, 高さ - v) に直してから SwaySpriteMesh.PxToLocal で部品のローカル座標にする。
//   点の列は [x0, y0, x1, y1, ...] の平らな配列(JsonUtility は入れ子の配列を読めない)。
//
// 安全のための確認(どれかが合わなければ使わず、今まで通りの直線の背骨に戻す):
//   - 版(schemaVersion)が知っているもの
//   - 解析が「使わない」(status = fallback)と判定していない
//   - 絵の幅・高さが同じ
//   - 透明度のハッシュ(アルファ値を左上から行ごとに並べたバイト列の FNV-1a 32bit)が同じ = 絵が描き直されていない
//     (絵の透明度を読めないときはハッシュを確かめられないので、大きさだけで判断し、そのことを知らせる)
//   - 中心線の点が2つ以上あり、数でない値が無く、長さがある
using System;
using UnityEngine;

namespace Openeko
{
    [Serializable]
    public class LDAutoRigImage
    {
        public int width;
        public int height;
        public string sha256;
        public long alphaHash;
        public float alphaThreshold;
    }

    [Serializable]
    public class LDAutoRigData
    {
        public const int SupportedVersion = 1;

        public int schemaVersion;
        public string part;
        public string kind;
        public LDAutoRigImage image;
        public string coordinate;
        public string status;
        public string[] warnings;
        public float length;
        public float fixedLength;
        public string fixedSource;
        public float[] root;
        public float[] tip;
        public float[] nodes;
        public float[] nodeS;
        public float[] centerline;
        public float[] centerS;
        public float[] halfLeft;
        public float[] halfRight;

        public int CenterCount { get { return centerline == null ? 0 : centerline.Length / 2; } }
        public Vector2 CenterPx(int i) { return new Vector2(centerline[i * 2], centerline[i * 2 + 1]); }
        public int NodeCount { get { return nodes == null ? 0 : nodes.Length / 2; } }
        public Vector2 NodePx(int i) { return new Vector2(nodes[i * 2], nodes[i * 2 + 1]); }

        /// <summary>JSON を読む。読めなければ null と理由。</summary>
        public static LDAutoRigData Parse(TextAsset asset, out string reason)
        {
            reason = null;
            if (asset == null) { reason = "データが入っていません"; return null; }
            LDAutoRigData d;
            try { d = JsonUtility.FromJson<LDAutoRigData>(asset.text); }
            catch (Exception e) { reason = "JSON を読めません: " + e.Message; return null; }
            if (d == null) { reason = "JSON が空です"; return null; }
            return d;
        }

        /// <summary>この絵に使ってよいかを確かめる。使えないときは理由を返す(null なら使える)。note には注意を入れる。</summary>
        public string Check(Sprite sprite, out string note)
        {
            note = null;
            if (schemaVersion != SupportedVersion) return "知らない版のデータです(schemaVersion " + schemaVersion + "、読めるのは " + SupportedVersion + ")";
            if (status == "fallback") return "解析が「このデータは使わない」と判定しています";
            if (sprite == null) return "絵(Sprite)がありません";
            if (image == null) return "データに絵の大きさがありません";
            int w = Mathf.RoundToInt(sprite.rect.width), h = Mathf.RoundToInt(sprite.rect.height);
            if (image.width != w || image.height != h)
                return "絵の大きさが違います(データ " + image.width + "×" + image.height + " / 絵 " + w + "×" + h + ")。絵を描き直したら、データも作り直してください";
            int n = CenterCount;
            if (centerline == null || centerline.Length < 4 || centerline.Length % 2 != 0) return "中心線の点が足りません";
            float len = 0f;
            for (int i = 0; i < centerline.Length; i++)
                if (float.IsNaN(centerline[i]) || float.IsInfinity(centerline[i])) return "中心線に数でない値があります";
            for (int i = 1; i < n; i++) len += (CenterPx(i) - CenterPx(i - 1)).magnitude;
            if (len < 1f) return "中心線が短すぎます";
            if (!(fixedLength >= 0f)) fixedLength = 0f;
            uint hash;
            if (TryAlphaHash(sprite, out hash))
            {
                if ((long)hash != image.alphaHash) return "絵が書き換わっています(透明度のハッシュが違う)。データを作り直してください";
            }
            else note = "絵の透明度を読めないので、絵が同じかどうかは大きさだけで確かめました";
            if (status == "review") note = (note == null ? "" : note + " / ") + "解析が「人が見て確かめる」と判定しています";
            return null;
        }

        /// <summary>アルファ値の FNV-1a 32bit(左上から行ごと)。Python の export.alpha_hash と同じ計算。</summary>
        public static bool TryAlphaHash(Sprite sprite, out uint hash)
        {
            hash = 0;
            if (sprite == null || sprite.texture == null || !sprite.texture.isReadable) return false;
            Color32[] pix;
            try { pix = sprite.texture.GetPixels32(); }
            catch { return false; }
            int texW = sprite.texture.width;
            Rect r = sprite.rect;
            int x0 = Mathf.RoundToInt(r.x), y0 = Mathf.RoundToInt(r.y), w = Mathf.RoundToInt(r.width), h = Mathf.RoundToInt(r.height);
            if (pix == null || pix.Length < texW * (y0 + h)) return false;
            uint hv = 2166136261u;
            for (int row = 0; row < h; row++)
            {
                int ty = y0 + h - 1 - row;           // Unity のテクスチャは下の行が先。上から順に読む
                int b = ty * texW + x0;
                for (int col = 0; col < w; col++)
                {
                    hv ^= pix[b + col].a;
                    hv = unchecked(hv * 16777619u);
                }
            }
            hash = hv;
            return true;
        }

        /// <summary>画像ローカル px(左上原点・下が +Y)→ 部品のローカル座標(SwaySpriteMesh.PxToLocal と同じ式)。</summary>
        public static Vector3 ImgToLocal(Sprite sp, bool flipX, bool flipY, Vector2 img)
        {
            float x = (img.x - sp.pivot.x) / sp.pixelsPerUnit;
            float y = (sp.rect.height - img.y - sp.pivot.y) / sp.pixelsPerUnit;
            if (flipX) x = -x;
            if (flipY) y = -y;
            return new Vector3(x, y, 0f);
        }

        /// <summary>中心線を部品のローカル座標にして返す(弧長つき)。</summary>
        public void CenterlineLocal(Sprite sp, bool flipX, bool flipY, out Vector2[] pts, out float[] arc)
        {
            int n = CenterCount;
            pts = new Vector2[n]; arc = new float[n];
            for (int i = 0; i < n; i++)
            {
                pts[i] = ImgToLocal(sp, flipX, flipY, CenterPx(i));
                if (i > 0) arc[i] = arc[i - 1] + (pts[i] - pts[i - 1]).magnitude;
            }
        }

        /// <summary>点 p から折れ線(pts, arc)へいちばん近い点の弧長。</summary>
        public static float ProjectArc(Vector2[] pts, float[] arc, Vector2 p)
        {
            float best = float.PositiveInfinity, bestS = 0f;
            for (int i = 0; i + 1 < pts.Length; i++)
            {
                Vector2 a = pts[i], d = pts[i + 1] - a;
                float l2 = Mathf.Max(1e-12f, d.sqrMagnitude);
                float t = Mathf.Clamp01(Vector2.Dot(p - a, d) / l2);
                float dist = (a + d * t - p).sqrMagnitude;
                if (dist < best) { best = dist; bestS = arc[i] + t * Mathf.Sqrt(l2); }
            }
            return bestS;
        }

        /// <summary>弧長 s の位置(折れ線の上を線形補間)。</summary>
        public static Vector2 PointAtArc(Vector2[] pts, float[] arc, float s)
        {
            int n = pts.Length;
            if (s <= 0f) return pts[0];
            if (s >= arc[n - 1]) return pts[n - 1];
            int lo = 0, hi = n - 1;
            while (hi - lo > 1) { int mid = (lo + hi) / 2; if (arc[mid] <= s) lo = mid; else hi = mid; }
            float seg = Mathf.Max(1e-12f, arc[hi] - arc[lo]);
            return Vector2.Lerp(pts[lo], pts[hi], (s - arc[lo]) / seg);
        }
    }
}
