// 向き違いの2枚の絵を網目でつなぐ「キーフォーム」の計算と、部品1つを曲げて描く部品(LD リグ R4)。
//   LDKeyformMath : 格子の読み取り・間の値(Unity の物に触らない。ld/rig/keyform.py と同じ答えになる)
//   LDKeyformMesh : 元の絵(SpriteRenderer)や、揺れ・首などが作った網を毎フレーム読み、曲げた網を代わりに描く。
//                   まばたき・口パク・髪の揺れは元の部品がそのまま計算し、その結果を曲げる(Live2D のワープと同じ順番)。
// LDFaceTurn が自動で作るので、手で付けなくてよい。
using System.Collections.Generic;
using UnityEngine;

namespace OpenekoLD
{
    /// <summary>部品のまわりに置いた升目。節ごとに「端の向きで何px動くか」を持つ。座標は立ち絵の px、y は下向き。</summary>
    [System.Serializable]
    public class LDKeyformGrid
    {
        public string group, source; public float hit, err;
        public float x0, y0, step; public int nx, ny; public float[] d;

        /// <summary>点 (x, y) の、端の向きでの動き。升目の外は端の値で止める</summary>
        public void Sample(float x, float y, out float dx, out float dy)
        {
            float u = (x - x0) / step, v = (y - y0) / step;
            u = u < 0f ? 0f : u > nx - 1 ? nx - 1 : u; v = v < 0f ? 0f : v > ny - 1 ? ny - 1 : v;
            int i = (int)u, j = (int)v; if (i > nx - 2) i = nx - 2; if (j > ny - 2) j = ny - 2;
            float a = u - i, b = v - j, w00 = (1 - a) * (1 - b), w10 = a * (1 - b), w01 = (1 - a) * b, w11 = a * b;
            int k = 2 * (j * nx + i), m = k + 2 * nx;
            dx = d[k] * w00 + d[k + 2] * w10 + d[m] * w01 + d[m + 2] * w11;
            dy = d[k + 1] * w00 + d[k + 3] * w10 + d[m + 1] * w01 + d[m + 3] * w11;
        }
    }

    public static class LDKeyformMath
    {
        /// <summary>向き angle での (端の動きに掛ける割合 w, 軸からの距離に掛ける割合 c)。頭を回した時の円の動きで間を埋める。</summary>
        public static void TurnWeights(float angle, float key, out float w, out float c)
        {
            w = 0f; c = 0f;
            if (angle == 0f || key == 0f) return;
            double a = angle * System.Math.PI / 180.0, k = key * System.Math.PI / 180.0, r = System.Math.Sin(a) / System.Math.Sin(k);
            w = (float)r; c = (float)(System.Math.Cos(a) - 1.0 - r * (System.Math.Cos(k) - 1.0));
        }

        /// <summary>0〜1 をなめらかに</summary>
        public static float Smooth(float t) { t = t < 0f ? 0f : t > 1f ? 1f : t; return t * t * (3f - 2f * t); }

        /// <summary>向き別の絵の濃さ s と、正面の絵の濃さ f。ty = 端までの割合</summary>
        public static void Mix(float ty, float from, float to, float fade, out float s, out float f)
        {
            s = Smooth((ty - from) / System.Math.Max(1e-4f, to - from));
            float g = (ty - to) / System.Math.Max(1e-4f, fade); g = g < 0f ? 0f : g > 1f ? 1f : g;
            f = s >= 1f ? 1f - g : 1f;
        }
    }

    /// <summary>1つのまとまりの、いまの向きでの動き(左右と上下を足したもの)</summary>
    public class LDKeyformPose
    {
        public LDKeyformGrid yaw, pitch;      // 使うキー(無ければ null)
        public float wx, cx, wy, cy;          // TurnWeights の値
        public float axisX, axisY; public bool neck;

        public void Move(float x, float y, out float ox, out float oy)
        {
            ox = x; oy = y; float dx, dy;
            if (yaw != null && wx != 0f) { yaw.Sample(x, y, out dx, out dy); ox += dx * wx + (neck ? 0f : (x - axisX) * cx); oy += dy * wx; }
            if (pitch != null && wy != 0f) { pitch.Sample(x, y, out dx, out dy); ox += dx * wy; oy += dy * wy + (neck ? 0f : (y - axisY) * cy); }
        }

        /// <summary>Move の逆(動いた後の位置 → 元の位置)。影を受ける形を合わせるのに使う</summary>
        public void Back(float x, float y, out float ox, out float oy)
        {
            ox = x; oy = y;
            for (int i = 0; i < 6; i++) { float qx, qy; Move(ox, oy, out qx, out qy); ox += (x - qx) * .9f; oy += (y - qy) * .9f; }
        }
        public bool Moving { get { return (yaw != null && wx != 0f) || (pitch != null && wy != 0f); } }
    }

    /// <summary>元の描画(絵か網)を1つ受け持ち、曲げた網を代わりに描く</summary>
    public sealed class LDKeyformMesh
    {
        public readonly Renderer src; readonly SpriteRenderer sr; readonly MeshFilter smf; readonly Transform tr;
        readonly Layer a = new Layer(), ghost = new Layer(), b = new Layer();
        readonly List<Vector3> sv = new List<Vector3>(); readonly List<Vector2> suv = new List<Vector2>(); readonly List<Color32> sc = new List<Color32>();
        Vector3[] rest; Vector3[] vbuf; Color32[] cbuf; Sprite builtFor; Mesh meshFor; int meshCount = -1; bool hid; int step;
        // 向き別の絵: 頂点の元の位置が、元の網のどの三角形にあるか
        Sprite bSprite; int[] bi; float[] bw; Vector3[] bRest, bOut; Color32[] bCol;
        Material shadowMat; Vector2[] muv;
        readonly MaterialPropertyBlock mpb = new MaterialPropertyBlock();

        class Layer { public GameObject go; public Mesh mesh; public MeshRenderer mr; public Vector2[] uv; public Color32[] col; }

        public LDKeyformMesh(Renderer source, int stepPx)
        {
            src = source; sr = source as SpriteRenderer; smf = sr != null ? null : source.GetComponent<MeshFilter>(); tr = source.transform; step = stepPx;
        }

        public bool Alive { get { return src != null; } }

        /// <summary>この描画がいま画面に出る物か(揺れの網に替わって隠された絵などは出ない)</summary>
        public bool Visible
        {
            get { return src != null && src.enabled && src.gameObject.activeInHierarchy && (hid || !src.forceRenderingOff) && (sr != null ? sr.sprite != null : smf != null && smf.sharedMesh != null); }
        }

        /// <summary>元の描画に戻す(正面の時・外した時)</summary>
        public void Rest()
        {
            if (hid && src != null) src.forceRenderingOff = false;
            hid = false; Show(a, false); Show(ghost, false); Show(b, false);
        }

        public void Release()
        {
            Rest(); Kill(a); Kill(ghost); Kill(b); if (shadowMat != null) Object.Destroy(shadowMat); shadowMat = null;
        }

        static void Show(Layer l, bool on) { if (l.mr != null && l.mr.enabled != on) l.mr.enabled = on; }
        static void Kill(Layer l) { if (l.go != null) Object.Destroy(l.go); if (l.mesh != null) Object.Destroy(l.mesh); l.go = null; l.mesh = null; l.mr = null; }

        /// <summary>元の網(絵の時は升目を作る)を読む</summary>
        bool Read()
        {
            if (sr != null)
            {
                if (builtFor == sr.sprite && rest != null) return true;
                var sp = sr.sprite; var r = sp.rect; var pv = sp.pivot; float ppu = sp.pixelsPerUnit; var tex = sp.texture;
                int nx = Mathf.Max(1, Mathf.CeilToInt(r.width / step)), ny = Mathf.Max(1, Mathf.CeilToInt(r.height / step));
                rest = new Vector3[(nx + 1) * (ny + 1)]; suv.Clear(); float fx = sr.flipX ? -1f : 1f, fy = sr.flipY ? -1f : 1f;
                for (int j = 0; j <= ny; j++)
                    for (int i = 0; i <= nx; i++)
                    {
                        float px = Mathf.Min(i * step, r.width), py = r.height - Mathf.Min(j * step, r.height);     // 上の行から(Python と同じ升目)
                        rest[j * (nx + 1) + i] = new Vector3((px - pv.x) / ppu * fx, (py - pv.y) / ppu * fy, 0f);
                        suv.Add(new Vector2((r.x + px) / tex.width, (r.y + py) / tex.height));
                    }
                var t = new int[nx * ny * 6]; int k = 0;
                for (int j = 0; j < ny; j++)
                    for (int i = 0; i < nx; i++)
                    {
                        int q = j * (nx + 1) + i;
                        t[k++] = q; t[k++] = q + 1; t[k++] = q + nx + 1; t[k++] = q + nx + 2; t[k++] = q + nx + 1; t[k++] = q + 1;
                    }
                Fresh(t, rest.Length); builtFor = sr.sprite; return true;
            }
            var m = smf.sharedMesh; m.GetVertices(sv);
            if (m != meshFor || sv.Count != meshCount)
            {
                m.GetUVs(0, suv); rest = null; Fresh(m.triangles, sv.Count); meshFor = m; meshCount = sv.Count; bSprite = null;
            }
            return sv.Count > 0;
        }

        void Fresh(int[] tris, int n)
        {
            Kill(a); Kill(ghost); vbuf = new Vector3[n]; cbuf = new Color32[n]; muv = null; bSprite = null;
            Make(a, "", tris, suv.ToArray(), n);
        }

        void Make(Layer l, string tag, int[] tris, Vector2[] uv, int n)
        {
            l.go = new GameObject(src.name + " (向き" + tag + ")"); l.go.hideFlags = HideFlags.DontSave; l.go.layer = src.gameObject.layer;
            l.go.transform.SetParent(tr, false);
            l.mesh = new Mesh(); l.mesh.name = l.go.name; l.mesh.hideFlags = HideFlags.DontSave; l.mesh.MarkDynamic();
            l.mesh.vertices = new Vector3[n]; l.mesh.uv = uv; l.mesh.triangles = tris; l.uv = uv; l.col = new Color32[n];
            l.go.AddComponent<MeshFilter>().sharedMesh = l.mesh; l.mr = l.go.AddComponent<MeshRenderer>();
        }

        /// <summary>曲げて描く。frame = 動きを測る枠(頭か首の支点)、fx,fy = その枠の立ち絵での位置(px)、ppu = 1ユニットのpx。
        /// order = 描く順(元の順のままなら src の順)、ghostAlpha = 元の順で重ねて描く薄い絵の濃さ、
        /// img = 向き別の絵(無ければ null)、alphaA / alphaB = 正面の絵と向き別の絵の濃さ</summary>
        public void Draw(Transform frame, float fx, float fy, float ppu, LDKeyformPose pose, int order, float ghostAlpha,
                         Sprite img, LDKeyformImage at, LDKeyformGrid key, float alphaA, float alphaB, Material plain, LDKeyformPose receiverPose, SpriteRenderer receiver, Shader shadowShader)
        {
            if (!Read()) return;
            Matrix4x4 to = frame.worldToLocalMatrix * tr.localToWorldMatrix, back = to.inverse;
            int n = vbuf.Length; bool swayed = sr == null;
            for (int i = 0; i < n; i++) vbuf[i] = Bend(swayed ? sv[i] : rest[i], ref to, ref back, fx, fy, ppu, pose);
            // 色: 元の絵の色か、元の網の頂点の色
            Color32 c0 = sr != null ? (Color32)sr.color : new Color32(255, 255, 255, 255);
            if (sr == null) { smf.sharedMesh.GetColors(sc); }
            bool has = sr == null && sc.Count == n;
            for (int i = 0; i < n; i++) cbuf[i] = has ? sc[i] : c0;
            Put(a, vbuf, cbuf, alphaA); Style(a, src.sharedMaterial, order);
            if (receiver != null && shadowShader != null) ShadowMask(frame, fx, fy, ppu, receiverPose, receiver, shadowShader);
            Show(a, alphaA > 0f);
            if (ghostAlpha > 0f)
            {
                if (ghost.mr == null) Make(ghost, "・元の順", a.mesh.triangles, a.uv, n);
                Put(ghost, vbuf, cbuf, ghostAlpha * alphaA); Style(ghost, src.sharedMaterial, src.sortingOrder);
            }
            Show(ghost, ghostAlpha > 0f);
            if (img != null && alphaB > 0f)
            {
                if (bSprite != img) BuildB(img, at, key, to, fx, fy, ppu);
                for (int i = 0; i < bOut.Length; i++)
                {
                    var p = bRest[i]; int k = 3 * i;
                    if (swayed)                                          // 髪の揺れ: 元の網の同じ場所の動きを足す
                        for (int q = 0; q < 3; q++) { var s = sv[bi[k + q]]; var r0 = RestOf(bi[k + q]); p.x += (s.x - r0.x) * bw[k + q]; p.y += (s.y - r0.y) * bw[k + q]; }
                    bOut[i] = Bend(p, ref to, ref back, fx, fy, ppu, pose); bCol[i] = has ? sc[0] : c0;
                }
                Put(b, bOut, bCol, alphaB); Style(b, plain, order);
                mpb.Clear(); mpb.SetTexture("_MainTex", img.texture); b.mr.SetPropertyBlock(mpb); Show(b, true);
            }
            else Show(b, false);
            if (!hid) { src.forceRenderingOff = true; hid = true; }
        }

        static Vector3 Bend(Vector3 v, ref Matrix4x4 to, ref Matrix4x4 back, float fx, float fy, float ppu, LDKeyformPose pose)
        {
            var p = to.MultiplyPoint3x4(v); float x, y;
            pose.Move(fx + p.x * ppu, fy - p.y * ppu, out x, out y);
            p.x = (x - fx) / ppu; p.y = (fy - y) / ppu; return back.MultiplyPoint3x4(p);
        }

        static void Put(Layer l, Vector3[] v, Color32[] c, float alpha)
        {
            if (alpha >= 1f) l.mesh.colors32 = c;
            else
            {
                for (int i = 0; i < c.Length; i++) { var q = c[i]; q.a = (byte)(q.a * alpha + .5f); l.col[i] = q; }
                l.mesh.colors32 = l.col;
            }
            l.mesh.vertices = v; l.mesh.RecalculateBounds();
        }

        void Style(Layer l, Material m, int order)
        {
            if (l.mr.sharedMaterial != m) l.mr.sharedMaterial = m;
            l.mr.sortingLayerID = src.sortingLayerID; l.mr.sortingOrder = order;
            src.GetPropertyBlock(mpb);
            if (sr != null && sr.sprite != null) mpb.SetTexture("_MainTex", sr.sprite.texture);
            l.mr.SetPropertyBlock(mpb);
        }

        // 元の網の頂点の、揺れる前の位置(絵の中の位置 uv から戻す)
        Vector3 RestOf(int i)
        {
            if (rest != null) return rest[i];
            var s = tr.parent != null ? OwnerSprite() : null; if (s == null) return sv[i];
            rest = new Vector3[suv.Count];
            for (int k = 0; k < rest.Length; k++)
                rest[k] = new Vector3((suv[k].x * s.texture.width - s.rect.x - s.pivot.x) / s.pixelsPerUnit, (suv[k].y * s.texture.height - s.rect.y - s.pivot.y) / s.pixelsPerUnit, 0f);
            return rest[i];
        }

        Sprite OwnerSprite() { var o = tr.GetComponentInParent<SpriteRenderer>(); return o != null ? o.sprite : null; }

        void BuildB(Sprite img, LDKeyformImage at, LDKeyformGrid key, Matrix4x4 to, float fx, float fy, float ppu)
        {
            Kill(b); bSprite = img; Matrix4x4 back = to.inverse;
            int nv = sr != null ? rest.Length : sv.Count; if (nv > 0) RestOf(0);
            // 正面での範囲(立ち絵の px)に余白を足し、格子で動かした先が絵に掛かる升目だけ残す
            float x0 = 1e9f, y0 = 1e9f, x1 = -1e9f, y1 = -1e9f; var c = new Vector2[nv];
            for (int i = 0; i < nv; i++) { var p = to.MultiplyPoint3x4(RestOf(i)); c[i] = new Vector2(fx + p.x * ppu, fy - p.y * ppu); x0 = Mathf.Min(x0, c[i].x); y0 = Mathf.Min(y0, c[i].y); x1 = Mathf.Max(x1, c[i].x); y1 = Mathf.Max(y1, c[i].y); }
            float m = .15f * Mathf.Max(x1 - x0, y1 - y0); x0 -= m; y0 -= m; x1 += m; y1 += m;
            int nx = Mathf.Max(1, Mathf.CeilToInt((x1 - x0) / step)), ny = Mathf.Max(1, Mathf.CeilToInt((y1 - y0) / step)), n = (nx + 1) * (ny + 1);
            bRest = new Vector3[n]; bOut = new Vector3[n]; bCol = new Color32[n]; bi = new int[3 * n]; bw = new float[3 * n];
            var q = new Vector2[n]; var uv = new Vector2[n]; var src3 = a.mesh.triangles; var r = img.rect;
            for (int j = 0; j <= ny; j++)
                for (int i = 0; i <= nx; i++)
                {
                    int k = j * (nx + 1) + i; float x = Mathf.Min(x0 + i * step, x1), y = Mathf.Min(y0 + j * step, y1), dx, dy;
                    key.Sample(x, y, out dx, out dy); q[k] = new Vector2(x + dx, y + dy);
                    uv[k] = new Vector2((r.x + (q[k].x - at.x) * r.width / at.w) / img.texture.width, (r.y + r.height - (q[k].y - at.y) * r.height / at.h) / img.texture.height);
                    bRest[k] = back.MultiplyPoint3x4(new Vector3((x - fx) / ppu, (fy - y) / ppu, 0f));
                    if (sr == null) Locate(c, src3, x, y, k);
                }
            var t = new List<int>();
            for (int j = 0; j < ny; j++)
                for (int i = 0; i < nx; i++)
                {
                    int k = j * (nx + 1) + i; int[] z = { k, k + 1, k + nx + 1, k + nx + 2 };
                    float l = 1e9f, u = 1e9f, rr = -1e9f, dd = -1e9f;
                    foreach (int e in z) { l = Mathf.Min(l, q[e].x); rr = Mathf.Max(rr, q[e].x); u = Mathf.Min(u, q[e].y); dd = Mathf.Max(dd, q[e].y); }
                    if (rr < at.x || l > at.x + at.w || dd < at.y || u > at.y + at.h) continue;
                    t.Add(k); t.Add(k + 1); t.Add(k + nx + 1); t.Add(k + nx + 2); t.Add(k + nx + 1); t.Add(k + 1);
                }
            Make(b, "・別の絵", t.ToArray(), uv, n);
        }

        // 点 (x, y) を含む元の三角形(無ければ一番近い頂点)
        void Locate(Vector2[] c, int[] t, float x, float y, int k)
        {
            for (int i = 0; i + 2 < t.Length; i += 3)
            {
                Vector2 A = c[t[i]], B = c[t[i + 1]], C = c[t[i + 2]]; float det = (B.x - A.x) * (C.y - A.y) - (B.y - A.y) * (C.x - A.x); if (Mathf.Abs(det) < 1e-6f) continue;
                float l1 = ((x - A.x) * (C.y - A.y) - (y - A.y) * (C.x - A.x)) / det, l2 = ((B.x - A.x) * (y - A.y) - (B.y - A.y) * (x - A.x)) / det;
                if (l1 < -1e-4f || l2 < -1e-4f || l1 + l2 > 1.0001f) continue;
                bi[3 * k] = t[i]; bi[3 * k + 1] = t[i + 1]; bi[3 * k + 2] = t[i + 2]; bw[3 * k] = 1f - l1 - l2; bw[3 * k + 1] = l1; bw[3 * k + 2] = l2; return;
            }
            int best = 0; float bd = 1e18f;
            for (int i = 0; i < c.Length; i++) { float d = (c[i].x - x) * (c[i].x - x) + (c[i].y - y) * (c[i].y - y); if (d < bd) { bd = d; best = i; } }
            bi[3 * k] = bi[3 * k + 1] = bi[3 * k + 2] = best; bw[3 * k] = 1f;
        }

        // 落ち影(LD/Shadow): 影を受ける物も曲がるので、受ける形の中の位置を頂点ごとに渡す
        void ShadowMask(Transform frame, float fx, float fy, float ppu, LDKeyformPose pose, SpriteRenderer receiver, Shader shader)
        {
            var m = src.sharedMaterial; if (m == null || receiver.sprite == null) return;
            if (shadowMat == null) shadowMat = new Material(shader) { hideFlags = HideFlags.DontSave };
            shadowMat.CopyPropertiesFromMaterial(m); if (a.mr.sharedMaterial != shadowMat) a.mr.sharedMaterial = shadowMat;
            if (muv == null || muv.Length != vbuf.Length) muv = new Vector2[vbuf.Length];
            var s = receiver.sprite; float tw = s.texture.width, th = s.texture.height;
            Matrix4x4 to = frame.worldToLocalMatrix * tr.localToWorldMatrix, rec = receiver.transform.worldToLocalMatrix * frame.localToWorldMatrix;
            for (int i = 0; i < muv.Length; i++)
            {
                var p = to.MultiplyPoint3x4(vbuf[i]); float x = fx + p.x * ppu, y = fy - p.y * ppu;
                if (pose != null) pose.Back(x, y, out x, out y);
                p.x = (x - fx) / ppu; p.y = (fy - y) / ppu; p = rec.MultiplyPoint3x4(p);
                muv[i] = new Vector2((p.x * s.pixelsPerUnit + s.rect.x + s.pivot.x) / tw, (p.y * s.pixelsPerUnit + s.rect.y + s.pivot.y) / th);
            }
            a.mesh.uv2 = muv;
        }
    }

    /// <summary>この部品は、端までの割合が at を越えたら、描く順を order(奥)にする</summary>
    [System.Serializable] public class LDKeyformOrder { public string name; public int order; public float at; }
    /// <summary>向き別の絵。mixTo が 0 より大きい時は、替わる所(端までの割合)をこの絵だけ変える。group・order は、奥に敷く続きの絵(fills)だけが使う</summary>
    [System.Serializable] public class LDKeyformImage { public string name, png, group; public float x, y, w, h, mixFrom, mixTo; public int order; }

    /// <summary>重なっていた物が離れて開くすき間を埋める「続きの絵」。全部の部品の奥に置き、まとまりと一緒に曲げる。座標は正面の立ち絵の px</summary>
    public sealed class LDKeyformFill
    {
        public readonly LDFaceTurn.Key key; readonly LDKeyformImage at; readonly Sprite img; readonly LDKeyformPose pose; readonly Transform frame; readonly float fx, fy; readonly SpriteRenderer host; readonly int hostOrder;
        GameObject go; Mesh mesh; MeshRenderer mr; Vector2[] rest; Vector3[] v;

        public LDKeyformFill(LDFaceTurn.Key k, LDKeyformImage image, Sprite sprite, LDKeyformPose p, Transform f, float x, float y, SpriteRenderer h, int order)
        { key = k; at = image; img = sprite; pose = p; frame = f; fx = x; fy = y; host = h; hostOrder = order; }

        public void Hide() { if (mr != null && mr.enabled) mr.enabled = false; }
        public void Release() { if (go != null) Object.Destroy(go); if (mesh != null) Object.Destroy(mesh); go = null; mesh = null; mr = null; }

        public void Draw(float ppu, int step, Material plain)
        {
            if (mr == null) Build(step, plain);
            for (int i = 0; i < v.Length; i++) { float x, y; pose.Move(rest[i].x, rest[i].y, out x, out y); v[i] = new Vector3((x - fx) / ppu, (fy - y) / ppu, 0f); }
            mesh.vertices = v; mesh.RecalculateBounds(); mr.sortingLayerID = host.sortingLayerID; mr.sortingOrder = host.sortingOrder + at.order - hostOrder; mr.enabled = host.gameObject.activeInHierarchy;
        }

        void Build(int step, Material plain)
        {
            int nx = Mathf.Max(1, Mathf.CeilToInt(at.w / step)), ny = Mathf.Max(1, Mathf.CeilToInt(at.h / step)), n = (nx + 1) * (ny + 1);
            rest = new Vector2[n]; v = new Vector3[n]; var uv = new Vector2[n]; var t = new int[nx * ny * 6]; var r = img.rect; int k = 0;
            for (int j = 0; j <= ny; j++)
                for (int i = 0; i <= nx; i++)
                {
                    float px = Mathf.Min(i * step, at.w), py = Mathf.Min(j * step, at.h); int q = j * (nx + 1) + i;
                    rest[q] = new Vector2(at.x + px, at.y + py); uv[q] = new Vector2((r.x + px * r.width / at.w) / img.texture.width, (r.y + r.height - py * r.height / at.h) / img.texture.height);
                    if (i == nx || j == ny) continue;
                    t[k++] = q; t[k++] = q + 1; t[k++] = q + nx + 1; t[k++] = q + nx + 2; t[k++] = q + nx + 1; t[k++] = q + 1;
                }
            go = new GameObject(at.name + " (向き・奥の絵)"); go.hideFlags = HideFlags.DontSave; go.layer = host.gameObject.layer; go.transform.SetParent(frame, false);
            mesh = new Mesh(); mesh.name = go.name; mesh.hideFlags = HideFlags.DontSave; mesh.MarkDynamic(); mesh.vertices = v; mesh.uv = uv; mesh.triangles = t;
            var c = new Color32[n]; for (int i = 0; i < n; i++) c[i] = new Color32(255, 255, 255, 255); mesh.colors32 = c;
            go.AddComponent<MeshFilter>().sharedMesh = mesh; mr = go.AddComponent<MeshRenderer>(); mr.sharedMaterial = plain;
            var mpb = new MaterialPropertyBlock(); mpb.SetTexture("_MainTex", img.texture); mr.SetPropertyBlock(mpb);
        }
    }
}
