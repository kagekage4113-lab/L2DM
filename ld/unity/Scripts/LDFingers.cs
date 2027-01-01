// 手の絵の指を、絵の網目で曲げる・開く・握る(rig.json の手の絵に指の骨がある時だけ。無い手は今までどおり1枚の絵のまま)。
//   絵はそのまま使い、指の骨に沿って網目を動かす。手首と手のひらは動かさないので、腕とのつなぎ目は変わらない。
//   動きは3つ: 身ぶりの割り付け(曲げ・開き・にぎる・手のひらの返り)、手が振れた時に指先が少し遅れる分、何もしていない時の小さな動き。
//   指ごとに3つの節を少しずつ回して短く見せる考え方は mvrks-inc/image-to-live2d(Apache-2.0)の digits.py から(式は LD の網目に合わせて書いた)。
//   LDRigPlayer が手の絵ごとに自動で付ける。LDHandSwitch(195)・LDArmMesh(200)の後に描く。
using System;
using UnityEngine;
using Openeko;

[DefaultExecutionOrder(230)]
public sealed class LDFingers : MonoBehaviour
{
    [LDLabel("指を動かす")] public bool use = true;
    [LDLabel("身ぶりの指の動きの大きさ", 0f, 2f)] public float size = 1f;
    [Tooltip("手を振った時に、指先が少し遅れてしなる強さ。0 でしなりません。")]
    [LDLabel("手の振りに指が遅れる強さ", 0f, 2f)] public float drag = 1f;
    [Tooltip("何もしていない時に、小指から順に、ほんの少し曲がったり戻ったりします。0 で止まります。")]
    [LDLabel("ふだんの指の小さな動き", 0f, 2f)] public float idle = 1f;
    [Tooltip("手首を返した時に、手の絵の手首の所を前腕の向きへ曲げて、輪郭がずれないようにします。0 で曲げません。")]
    [LDLabel("手首のつなぎ目を前腕に合わせる", 0f, 1f)] public float wristJoin = 1f;
    [LDLabel("動きが追いつく時間(秒)", 0f, .3f)] public float followSeconds = .04f;

    /// <summary>LDRigPlayer が自動で付けた物(全身リグを切ると外す)。</summary>
    [NonSerialized] public bool auto;
    /// <summary>Inspector の数字をまとめて読む・戻す(全身リグを切って入れ直す時)。</summary>
    public float[] Settings { get { return new[] { use ? 1f : 0f, size, drag, idle, wristJoin, followSeconds }; } set { use = value[0] > 0f; size = value[1]; drag = value[2]; idle = value[3]; wristJoin = value[4]; followSeconds = value[5]; } }

    sealed class Finger { public int id; public float[] x, y, len; public float reach, radius, side; }
    sealed class Hand
    {
        public SpriteRenderer src; public Sprite sprite; public Finger[] fingers; public GameObject go; public MeshRenderer mr; public Mesh mesh; public Material mat;
        public Vector3[] rest, verts; public float[][] w; public float ax, ay, wx, wy, palm, most = 1f, fist = 1f, whip = 1f; public bool on;
    }
    Hand[] hands = new Hand[0]; Transform root; float rest0;
    readonly float[] curl = new float[5], fan = new float[5], c = new float[5], f = new float[5], sway = new float[5], speed = new float[5];
    float grip, side, g, s, lastAngle, omega, clock; bool started;

    /// <summary>手の絵と、その指(絵の部品の座標。点は付け根から先へ)を渡す。wrist は手首の支点。</summary>
    public void Build(Transform wrist, SpriteRenderer[] src, Vector2[][][] points, int[][] ids, float[][] radius)
    {
        Clear(); root = wrist; rest0 = wrist.localEulerAngles.z; hands = new Hand[src.Length];
        for (int i = 0; i < src.Length; i++)
        {
            var h = hands[i] = new Hand { src = src[i], fingers = new Finger[points[i].Length] };
            Vector2 w = src[i].transform.InverseTransformPoint(wrist.position); h.wx = w.x; h.wy = w.y; float mx = 0, my = 0;
            for (int k = 0; k < points[i].Length; k++)
            {
                var P = points[i][k]; int n = P.Length; var q = h.fingers[k] = new Finger { id = ids[i][k], radius = radius[i][k], x = new float[n], y = new float[n], len = new float[n - 1] };
                for (int j = 0; j < n; j++) { q.x[j] = P[j].x; q.y[j] = P[j].y; if (j > 0) { q.len[j - 1] = Mathf.Max(1e-5f, (P[j] - P[j - 1]).magnitude); q.reach += q.len[j - 1]; } }
                mx += q.x[0] / points[i].Length; my += q.y[0] / points[i].Length;
            }
            if (points[i].Length == 0) continue; float dx = mx - w.x, dy = my - w.y, d = Mathf.Max(1e-5f, Mathf.Sqrt(dx * dx + dy * dy)); h.ax = dx / d; h.ay = dy / d; h.palm = d;
            // 開く向き: 親指・人差し指は親指の側へ、ほかは小指の側へ
            float side = 0; foreach (var p in h.fingers) foreach (var q in h.fingers) side += (q.id - p.id) * ((q.x[0] - p.x[0]) * -h.ay + (q.y[0] - p.y[0]) * h.ax);
            foreach (var q in h.fingers) q.side = (side >= 0 ? 1 : -1) * (q.id < 2 ? -1 : 1);
        }
        // 指の骨が無い手(握りこぶしなど)は、指は動かさず、手首のつなぎ目だけを合わせる。手の向きと大きさは、ほかの手の平均
        float X = 0, Y = 0, L = 0; int m = 0; foreach (var h in hands) if (h.palm > 0f) { X += h.ax; Y += h.ay; L += h.palm; m++; }
        if (m > 0) foreach (var h in hands) if (h.palm <= 0f) { float d = Mathf.Max(1e-5f, Mathf.Sqrt(X * X + Y * Y)); h.ax = X / d; h.ay = Y / d; h.palm = L / m; }
        started = false;
    }

    /// <summary>今の指の形(0〜1)。values が null なら、ふだんの手。</summary>
    public void Set(double[] v, int curlAt, int fanAt, double grip, double side)
    {
        for (int i = 0; i < 5; i++) { curl[i] = v != null ? size * (float)v[curlAt + i] : 0f; fan[i] = v != null ? size * (float)v[fanAt + i] : 0f; }
        this.grip = Mathf.Clamp01((float)grip); this.side = Mathf.Clamp01((float)side);
    }

    void Make(Hand h)
    {
        var sp = h.src.sprite; h.sprite = sp; var r = sp.rect; float ppu = sp.pixelsPerUnit, step = Mathf.Max(3f, Mathf.Max(r.width, r.height) / 42f);
        int nx = Mathf.Max(2, Mathf.CeilToInt(r.width / step)), ny = Mathf.Max(2, Mathf.CeilToInt(r.height / step)), n = (nx + 1) * (ny + 1);
        h.rest = new Vector3[n]; h.verts = new Vector3[n]; var uv = new Vector2[n]; var col = new Color[n]; var tri = new int[nx * ny * 6]; var t = sp.texture;
        for (int j = 0, k = 0; j <= ny; j++) for (int i = 0; i <= nx; i++, k++)
        {
            float px = r.width * i / nx, py = r.height * j / ny; h.rest[k] = new Vector3((px - sp.pivot.x) / ppu, (py - sp.pivot.y) / ppu, 0f);
            uv[k] = new Vector2((r.x + px) / t.width, (r.y + py) / t.height); col[k] = Color.white;
        }
        for (int j = 0, k = 0; j < ny; j++) for (int i = 0; i < nx; i++) { int a = j * (nx + 1) + i, b = a + nx + 1; tri[k++] = a; tri[k++] = b; tri[k++] = a + 1; tri[k++] = a + 1; tri[k++] = b; tri[k++] = b + 1; }
        // 点ごとの、指への付き方: 骨からの近さ。隣の指と重なる所は、近い方へ分ける
        h.w = new float[h.fingers.Length][]; for (int q = 0; q < h.w.Length; q++) h.w[q] = new float[n];
        for (int k = 0; k < n; k++)
        {
            float sum = 0, top = 0;
            for (int q = 0; q < h.w.Length; q++)
            {
                var F = h.fingers[q]; float d = Away(F, h.rest[k].x, h.rest[k].y) / Mathf.Max(1e-5f, F.radius), a = 1f - Mathf.SmoothStep(0f, 1f, Mathf.Clamp01((d - 1.05f) / 3f)); top = Mathf.Max(top, a); a *= 1f / (.04f + d * d * d * d); h.w[q][k] = a; sum += a;
            }
            if (sum > 0) for (int q = 0; q < h.w.Length; q++) h.w[q][k] *= top / sum;
        }
        if (h.go == null) { h.go = new GameObject("指の網目 " + h.src.name) { hideFlags = HideFlags.DontSave }; h.go.transform.SetParent(h.src.transform, false); h.go.AddComponent<MeshFilter>(); h.mr = h.go.AddComponent<MeshRenderer>(); }
        if (h.mesh == null) { h.mesh = new Mesh { name = "指の網目" }; h.mesh.MarkDynamic(); } else h.mesh.Clear();
        h.mesh.vertices = h.rest; h.mesh.uv = uv; h.mesh.colors = col; h.mesh.triangles = tri; h.mesh.bounds = new Bounds(Vector3.zero, new Vector3(1e3f, 1e3f, 1f)); h.go.GetComponent<MeshFilter>().sharedMesh = h.mesh;
        if (h.mat == null) h.mat = new Material(h.src.sharedMaterial != null ? h.src.sharedMaterial.shader : Shader.Find("Sprites/Default")) { hideFlags = HideFlags.DontSave };
        h.mat.mainTexture = t; h.mr.sharedMaterial = h.mat;
        // 曲げる・握る途中で網目が裏返らない所までを、手の絵ごとに測っておく
        h.whip = 0f; for (int i = 10; i > 0; i--) { h.most = i * .1f; if (!Flipped(h, tri, 0f)) break; }
        for (int i = 10; i >= 0; i--) { h.fist = i * .1f; if (!Flipped(h, tri, 1f)) break; }
        for (int i = 10; i >= 0; i--) { h.whip = i * .1f; if (!Flipped(h, tri, 0f)) break; }
    }

    bool Flipped(Hand h, int[] t, float grip)
    {
        for (int d = -1; d <= 1; d += 2)
        {
            Array.Copy(h.rest, h.verts, h.rest.Length); Fold(h, grip, d);
            for (int i = 0; i + 2 < t.Length; i += 3) if (Area(h.rest, t, i) * Area(h.verts, t, i) < 0f) return true;
        }
        return false;
    }
    static float Area(Vector3[] v, int[] t, int i) { var a = v[t[i]]; var b = v[t[i + 1]]; var c = v[t[i + 2]]; return (b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y); }

    static float Away(Finger F, float x, float y)
    {
        float best = 1e9f;
        for (int j = 0; j < F.len.Length; j++)
        {
            float dx = F.x[j + 1] - F.x[j], dy = F.y[j + 1] - F.y[j], t = Mathf.Clamp01(((x - F.x[j]) * dx + (y - F.y[j]) * dy) / (F.len[j] * F.len[j])), ex = x - F.x[j] - t * dx, ey = y - F.y[j] - t * dy; best = Mathf.Min(best, ex * ex + ey * ey);
        }
        return Mathf.Sqrt(best);
    }

    void LateUpdate()
    {
        float dt = Mathf.Min(Time.deltaTime, .05f), k = followSeconds > 0f ? 1f - Mathf.Exp(-dt / followSeconds) : 1f; clock += dt;
        if (root != null)
        {
            // 手の回る速さ(度/秒)→ 指先の遅れ(ばね)
            var up = root.TransformPoint(Vector3.up) - root.position; float a = Mathf.Atan2(up.y, up.x) * Mathf.Rad2Deg; float turn = started ? Mathf.DeltaAngle(lastAngle, a) : 0f; lastAngle = a; started = true;
            omega += (dt > 0f ? turn / dt - omega : 0f) * Mathf.Min(1f, dt / .03f);
        }
        for (int i = 0; i < 5; i++)
        {
            c[i] += k * (curl[i] - c[i]); f[i] += k * (fan[i] - f[i]);
            float goal = Mathf.Clamp(-.018f * drag * omega, -9f, 9f), stiff = 260f - 22f * i; speed[i] += dt * (stiff * (goal - sway[i]) - 2f * .55f * Mathf.Sqrt(stiff) * speed[i]); sway[i] += dt * speed[i];
        }
        g += k * (grip - g); s += k * (side - s);
        foreach (var h in hands)
        {
            bool show = use && h.src != null && h.src.sprite != null && h.src.enabled && h.src.color.a > 0f;
            if (show)
            {
                if (h.mesh == null || h.sprite != h.src.sprite) Make(h);
                Bend(h); h.mr.sortingLayerID = h.src.sortingLayerID; h.mr.sortingOrder = h.src.sortingOrder; h.mat.color = h.src.color;
            }
            if (h.on != show) { h.on = show; if (h.mr != null) h.mr.enabled = show; if (h.src != null) h.src.forceRenderingOff = show; }
        }
    }

    // 節ごとの、全部曲げた時の見かけの傾き(度)。先の節ほど大きい
    static readonly float[] Tilt = { 13f, 34f, 52f }, Lean = { 2f, 6f, 11f }, Open = { 9f, 7f, 4f, 6f, 9f };

    // 指を骨に沿って曲げる。test が 1・-1 なら、いっぱいに曲げて、いっぱいに遅らせた形(裏返らない所を測る時)
    void Fold(Hand h, float grip, float test)
    {
        int n = h.rest.Length; bool mirror = h.src.transform.lossyScale.x < 0f;
        for (int q = 0; q < h.fingers.Length; q++)
        {
            var F = h.fingers[q]; int i = F.id, m = F.len.Length; float still = test != 0f ? 0f : idle * Mathf.Clamp01(clock * .5f) * (.5f - .5f * Mathf.Cos(clock * (1.1f + .07f * i) + 1.3f * i)) * (.05f + .02f * i), bend = h.most * (test != 0f ? 1.15f : Mathf.Clamp(c[i] + still, -.3f, 1.15f)), open = test != 0f ? 0f : f[i], lag = h.whip * (test != 0f ? test * 9f : sway[i]), hold = (i == 0 ? .6f : 1f) * grip * h.fist;
            // 節ごとに回して縮めた骨と、元の骨との差を、付け根から順に足す
            var ux = new float[m]; var uy = new float[m];
            for (int j = 0; j < m; j++)
            {
                int t = Mathf.Min(2, j + 3 - m); float a = (F.side * (open * Open[i] - bend * Lean[t]) + (mirror ? -1f : 1f) * lag * (.4f + .6f * (j + 1) / m)) * Mathf.Deg2Rad, z = Mathf.Cos(Tilt[t] * bend * Mathf.Deg2Rad);
                z = Mathf.Lerp(z, t == 0 ? .8f : t == 1 ? .5f : .3f, hold); float dx = F.x[j + 1] - F.x[j], dy = F.y[j + 1] - F.y[j], ca = Mathf.Cos(a), sa = Mathf.Sin(a); ux[j] = z * (ca * dx - sa * dy) - dx; uy[j] = z * (ca * dy + sa * dx) - dy;
            }
            var w = h.w[q];
            for (int k = 0; k < n; k++)
            {
                if (w[k] <= 0f) continue; float x = h.rest[k].x, y = h.rest[k].y, ax = 0, ay = 0;
                for (int j = 0; j < m; j++)
                {
                    float dx = F.x[j + 1] - F.x[j], dy = F.y[j + 1] - F.y[j], t = ((x - F.x[j]) * dx + (y - F.y[j]) * dy) / (F.len[j] * F.len[j]); if (t <= 0f) break; t = Mathf.Min(1f, t); ax += t * ux[j]; ay += t * uy[j];
                }
                h.verts[k].x += w[k] * ax; h.verts[k].y += w[k] * ay;
            }
        }
    }

    void Bend(Hand h)
    {
        int n = h.rest.Length; Array.Copy(h.rest, h.verts, n); Fold(h, g, 0f);
        if (s > .001f)
        {
            // 手のひらが横を向く途中: 手首は動かさず、指先の側ほど細く見せる
            for (int k = 0; k < n; k++)
            {
                float x = h.verts[k].x - h.wx, y = h.verts[k].y - h.wy, al = x * h.ax + y * h.ay, ac = -x * h.ay + y * h.ax, z = 1f - .5f * s * Mathf.SmoothStep(0f, 1f, Mathf.Clamp01(al / (.8f * h.palm)));
                h.verts[k].x = h.wx + al * h.ax - ac * z * h.ay; h.verts[k].y = h.wy + al * h.ay + ac * z * h.ax;
            }
        }
        float turn = root != null ? Mathf.DeltaAngle(rest0, root.localEulerAngles.z) * wristJoin * Mathf.Deg2Rad : 0f;
        if (Mathf.Abs(turn) > .002f)
        {
            float r = .3f * h.palm;
            for (int k = 0; k < n; k++)
            {
                float x = h.verts[k].x - h.wx, y = h.verts[k].y - h.wy, al = x * h.ax + y * h.ay; if (al >= r) continue;
                float a = -turn * (1f - Mathf.SmoothStep(0f, 1f, Mathf.Clamp01((al + r) / (2f * r)))), ca = Mathf.Cos(a), sa = Mathf.Sin(a); h.verts[k].x = h.wx + ca * x - sa * y; h.verts[k].y = h.wy + sa * x + ca * y;
            }
        }
        h.mesh.vertices = h.verts;
    }

    void Clear()
    {
        foreach (var h in hands)
        {
            if (h.src != null && h.on) h.src.forceRenderingOff = false;
            if (h.go != null) Destroy(h.go); if (h.mesh != null) Destroy(h.mesh); if (h.mat != null) Destroy(h.mat);
        }
        hands = new Hand[0];
    }
    void OnDisable() { foreach (var h in hands) if (h.on) { h.on = false; if (h.mr != null) h.mr.enabled = false; if (h.src != null) h.src.forceRenderingOff = false; } }
    void OnDestroy() { Clear(); }
}
