// スカートの後ろの布の内側: 裾を持ち上げた時だけ、脚の奥に見せる。立体のスカート(LDSkirt)が作って動かす。
//   絵は無いので、スカートの絵の色を平均して暗くした色で塗り、布の向きで明るさを少し変える。キャラごとの設定は無い。
using UnityEngine;
using OpenekoLD;

namespace Openeko
{
    public sealed class LDSkirtBack
    {
        public delegate void Edges(int row, out Vector2 left, out Vector2 right);
        readonly GameObject go; readonly Mesh mesh; readonly MeshRenderer mr; readonly MaterialPropertyBlock block = new MaterialPropertyBlock(); readonly Color tint, rim; readonly int cols, rows; readonly Vector3[] v; readonly Color32[] c; int order;

        /// <param name="cols">後ろの布の横の点の数(左右の端を含む)</param>
        public LDSkirtBack(Transform parent, SpriteRenderer skirt, int cols, int rows)
        {
            this.cols = cols; this.rows = rows; go = new GameObject(skirt.name + " (後ろの布の内側)") { hideFlags = HideFlags.DontSave, layer = skirt.gameObject.layer }; go.transform.SetParent(parent, false);
            // 裾の線の分、2段多い(線と、その外の透明へのぼかし)
            int n = cols * (rows + 3), k = 0; v = new Vector3[n]; c = new Color32[n]; var uv = new Vector2[n]; var t = new int[6 * (cols - 1) * (rows + 2)]; for (int j = 0; j < rows + 2; j++) for (int i = 0; i < cols - 1; i++) { int a = j * cols + i; t[k++] = a; t[k++] = a + 1; t[k++] = a + cols; t[k++] = a + 1; t[k++] = a + cols + 1; t[k++] = a + cols; }
            mesh = new Mesh { name = skirt.name + "_SkirtBack", hideFlags = HideFlags.DontSave }; mesh.MarkDynamic(); mesh.vertices = v; mesh.uv = uv; mesh.triangles = t; go.AddComponent<MeshFilter>().sharedMesh = mesh; mr = go.AddComponent<MeshRenderer>(); mr.enabled = false; block.SetTexture("_MainTex", Texture2D.whiteTexture);
            // 色: 絵の下半分の、不透明な所の平均。白いフリルより布の色が勝つように、鮮やかな画素ほど重くする
            var a4 = LDArmMesh.ReadSprite(skirt.sprite, out int w, out int h); float r = 0, g = 0, b = 0, m = 1e-4f; if (a4 != null) for (int y = h / 4; y < h; y += 3) for (int x = 0; x < w; x += 3) { int q = 4 * (y * w + x); if (a4[q + 3] < 250) continue; float R = a4[q] / 255f, G = a4[q + 1] / 255f, B = a4[q + 2] / 255f, s = .15f + Mathf.Max(R, Mathf.Max(G, B)) - Mathf.Min(R, Mathf.Min(G, B)); r += R * s; g += G * s; b += B * s; m += s; }
            m /= .58f; tint = new Color(r / m, g / m, b / m, 1f); rim = new Color(tint.r * .35f, tint.g * .35f, tint.b * .35f, 1f);
            // 体・脚・裏地の絵より奥、後ろ髪より手前
            order = skirt.sortingOrder - 1; foreach (var q in parent.root.GetComponentsInChildren<SpriteRenderer>(true)) if (q.name == "body" || q.name.StartsWith("skirt_inside", System.StringComparison.Ordinal)) order = Mathf.Min(order, q.sortingOrder - 1);
        }

        public void Draw(SpriteRenderer skirt, LDSkirtCore core, int ring, int across, int down, float open, Edges edge, float metres, float sin)
        {
            bool show = open > .02f && skirt.enabled; if (mr.enabled != show) mr.enabled = show; if (!show) return; float k = 1f / metres, tall = Mathf.Abs(core.rest[core.At(0, down)].y) * k; var col = skirt.color;
            for (int j = 0; j <= down; j++)
            {
                float inset = Mathf.Lerp(.2f, .03f, Mathf.Clamp01((j / (float)down - .35f) / .5f));   /* 上の方は前の布に隠れるので、横からのぞかないように狭くする */ edge(j, out Vector2 l, out Vector2 r); int first = core.At(across, j); LDV3 a = core.Local(core.At(ring, j)), b = core.Local(first); float lo = Mathf.Min(a.x, b.x), hi = Mathf.Max(a.x, b.x), ya = a.y - a.z * sin, yb = b.y - b.z * sin; for (int i = 0; i < cols; i++) { float x = core.Local(core.At(across + i, j)).x; lo = Mathf.Min(lo, x); hi = Mathf.Max(hi, x); }
                for (int i = 0; i < cols; i++)
                {
                    var p = core.Local(core.At(across + i, j)); float u = Mathf.Clamp01((p.x - lo) / Mathf.Max(1e-5f, hi - lo)), e = Mathf.Lerp(inset, 1f - inset, u), s = 1f - i / (float)(cols - 1); var at = Vector2.Lerp(l, r, e); at.y += Mathf.Clamp((p.y - p.z * sin - Mathf.Lerp(ya, yb, s)) * k, -.3f * tall, .03f * tall) * Mathf.Clamp01(8f * u * (1f - u));   /* 布が大きく開いても、前の布の輪郭の外へは出さない */ int q = j * cols + i; v[q] = at;
                    var side = core.Local(core.At(across + i + 1, j)) - core.Local(core.At(across + i - 1, j)); float len = side.Length, turn = len > 1e-6f ? side.z / len : 0f, f = Mathf.Clamp(.92f + .28f * turn - .12f * (1f - j / (float)down), .6f, 1.15f); c[q] = new Color(tint.r * f * col.r, tint.g * f * col.g, tint.b * f * col.b, col.a);
                }
            }
            for (int i = 0; i < cols; i++) { int q = down * cols + i; var line = new Color(rim.r * col.r, rim.g * col.g, rim.b * col.b, col.a); v[q + cols] = v[q] + new Vector3(0f, -.016f, 0f); c[q] = Color.Lerp(c[q], line, .5f); c[q + cols] = line; line.a = 0f; v[q + 2 * cols] = v[q] + new Vector3(0f, -.034f, 0f); c[q + 2 * cols] = line; }
            mesh.vertices = v; mesh.colors32 = c; mesh.RecalculateBounds(); mr.sharedMaterial = skirt.sharedMaterial; mr.sortingLayerID = skirt.sortingLayerID; mr.sortingOrder = order; mr.SetPropertyBlock(block);
        }

        public void Kill() { if (go != null) Object.Destroy(go); if (mesh != null) Object.Destroy(mesh); }
    }
}
