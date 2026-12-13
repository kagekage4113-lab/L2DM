// 揺れもの(スカート・ネクタイ・リボンなど): 絵を細かい網(メッシュ)にして、根元は動かさず、先へ行くほど大きく曲げて揺らす。
// 揺れの元: ①体の傾き(下に垂れようとする) ②体の動きの反動(遅れて振れる) ③何もしなくても小さく(風・呼吸)
// 根元の位置は「根元」の目印(子の Anchor)。LD メニュー「8 揺れもの」で自動で置かれる。Scene で動かして合わせてもよい。
using UnityEngine;

namespace Openeko
{
    [DefaultExecutionOrder(110)]
    [RequireComponent(typeof(SpriteRenderer))]
    public class LDSwayBend : MonoBehaviour
    {
        [LDLabel("根元の目印")] public Transform anchor;
        [LDLabel("揺れる長さ(根元から先まで。0=絵の下の端まで)")] public float length = 0f;

        [LDLabel("揺れの大きさ(1=標準。大きいほど大胆)", 0f, 3f)] public float strength = 1f;
        [LDLabel("揺れの速さ(1=標準)", 0.2f, 3f)] public float speed = 1f;
        [LDLabel("やわらかさ(1=標準。0=板のよう / 大きいほど布・毛先のように先が遅れてしなる)", 0f, 3f)] public float softness = 1f;
        [LDLabel("まねする相手(同じ揺れをする。スカートの内側の影など)")] public LDSwayBend copyFrom;

        [Header("細かい設定")]
        [LDLabel("何もしなくても揺れる角度(度)")] public float idleDeg = 1.5f;
        [LDLabel("ゆれの周期(秒)")] public float idleSeconds = 3.2f;
        [LDLabel("体の傾きで下に垂れる割合(0〜1)", 0f, 1f)] public float gravityFollow = 0.7f;
        [LDLabel("体の動きの反動の強さ")] public float inertia = 40f;
        [LDLabel("最大の角度(度)")] public float maxDeg = 12f;

        [Header("ばね")]
        [LDLabel("ばねの強さ(大=すぐ戻る)")] public float stiffness = 40f;
        [LDLabel("止まりやすさ(大=すぐ止まる)")] public float damping = 6f;

        [Header("曲がり方")]
        [LDLabel("曲がりのカーブ(1=まっすぐ回る / 大=先だけ曲がる)", 0.5f, 4f)] public float curve = 1.6f;
        [LDLabel("裾の広がり(揺れた側に、裾が少し広がる)", 0f, 0.5f)] public float flare = 0.15f;
        [LDLabel("回す割合(0=横にずれるだけ / 1=根元のまわりに回す。髪は0:幅の広い束が斜めに傾かない)", 0f, 1f)] public float twist = 0.3f;
        [LDLabel("網の細かさ", 4, 64)] public int grid = 24;
        [LDLabel("しなりの節の数(多いほど、なめらかにしなる)", 1, 6)] public int segments = 4;
        [LDLabel("タイミングのずれ(秒)")] public float phase = 0f;

        SpriteRenderer sr; Mesh mesh; Vector3[] baseVerts, verts; bool ready;
        float ang, vel; Vector3 prevPos, prevVel; float prevRot;
        [System.NonSerialized] public float[] seg; float[] segV;
        [System.NonSerialized] public float usedLen; float minY, maxY;     // 根元から先への、節ごとの角度(度)

        void Start()
        {
            sr = GetComponent<SpriteRenderer>();
            if (sr.sprite == null) { enabled = false; return; }
            Build(sr.sprite);
            prevPos = transform.position; prevRot = transform.eulerAngles.z; ready = true;
        }

        void Build(Sprite sp)
        {
            var tex = sp.texture; var rect = sp.textureRect; float ppu = sp.pixelsPerUnit; var pv = sp.pivot;
            int n = grid + 1;
            baseVerts = new Vector3[n * n]; verts = new Vector3[n * n]; var uvs = new Vector2[n * n];
            for (int y = 0; y < n; y++)
                for (int x = 0; x < n; x++)
                {
                    float u = x / (float)grid, v = y / (float)grid;
                    baseVerts[y * n + x] = new Vector3((u * rect.width - pv.x) / ppu, (v * rect.height - pv.y) / ppu, 0f);
                    uvs[y * n + x] = new Vector2((rect.x + u * rect.width) / tex.width, (rect.y + v * rect.height) / tex.height);
                }
            var tris = new int[grid * grid * 6]; int t = 0;
            for (int y = 0; y < grid; y++)
                for (int x = 0; x < grid; x++)
                {
                    int i = y * n + x;
                    tris[t++] = i; tris[t++] = i + n; tris[t++] = i + 1;
                    tris[t++] = i + 1; tris[t++] = i + n; tris[t++] = i + n + 1;
                }
            mesh = new Mesh { name = name + "_sway" }; mesh.MarkDynamic();
            mesh.vertices = baseVerts; mesh.uv = uvs; mesh.triangles = tris; mesh.RecalculateBounds(); minY = mesh.bounds.min.y; maxY = mesh.bounds.max.y;
            var g = new GameObject(name + "_sway");
            g.transform.SetParent(transform, false);
            g.AddComponent<MeshFilter>().sharedMesh = mesh;
            var mr = g.AddComponent<MeshRenderer>();
            mr.sharedMaterial = new Material(Shader.Find("Sprites/Default")) { mainTexture = tex };
            mr.sortingLayerID = sr.sortingLayerID; mr.sortingOrder = sr.sortingOrder;
            sr.enabled = false;
        }

        // つまんで揺らす(LDPoke から)。角速度(度/秒)を足す
        public void Poke(float degPerSec) { vel += degPerSec; }

        void LateUpdate()
        {
            if (!ready) return;
            float dt = Mathf.Clamp(Time.deltaTime, 0.0001f, 0.05f);
            // 体の動き(この絵が乗っている所の動き)
            Vector3 v = (transform.position - prevPos) / dt; Vector3 acc = (v - prevVel) / dt;
            prevPos = transform.position; prevVel = v;
            float rot = Mathf.DeltaAngle(0f, transform.eulerAngles.z);
            // 目標の角度: 体が傾いた分を戻して下に垂れる + 何もしなくても揺れる
            float idle = Mathf.Sin((Time.time + phase) * Mathf.PI * 2f * speed / Mathf.Max(0.1f, idleSeconds)) * idleDeg * strength
                       + Mathf.Sin((Time.time + phase) * Mathf.PI * 2f * speed / Mathf.Max(0.1f, idleSeconds * 0.37f)) * idleDeg * strength * 0.3f;   // 少し不規則に
            float target = -rot * gravityFollow + idle;
            Vector3 accL = transform.InverseTransformVector(acc);
            float push = accL.x * inertia * strength * 0.02f;          // 横に動くと、反対側へ振れる(度/秒²)
            float ks = stiffness * speed * speed, cs = damping * speed, mx = maxDeg * Mathf.Max(0.3f, strength);
            float a = -ks * (ang - target) - cs * vel - push;
            vel += a * dt; ang += vel * dt; ang = Mathf.Clamp(ang, -mx, mx);
            prevRot = rot;
            // 節: 1つ目は上の角度。2つ目からは、1つ前の節を、やわらかいばねで遅れて追う(先ほど遅れて、しなる)
            int n = Mathf.Max(1, segments);
            if (seg == null || seg.Length != n) { seg = new float[n]; segV = new float[n]; }
            if (copyFrom != null && copyFrom.seg != null && copyFrom.seg.Length == n) System.Array.Copy(copyFrom.seg, seg, n);
            else
            {
                seg[0] = ang;
                float sf = Mathf.Clamp01(softness * 0.3f);            // 1(標準) = 内部の 0.3
                float soft = Mathf.Lerp(1f, 0.18f, sf);
                for (int j = 1; j < n; j++)
                {
                    float kj = ks * soft * 2.2f, cj = cs * Mathf.Sqrt(soft) * 1.2f;
                    float aj = -kj * (seg[j] - seg[j - 1]) - cj * segV[j] - push * sf * 0.5f * j / n;
                    segV[j] += aj * dt; seg[j] += segV[j] * dt; seg[j] = Mathf.Clamp(seg[j], -mx * 1.6f, mx * 1.6f);
                }
            }

            Vector3 an = anchor != null ? transform.InverseTransformPoint(anchor.position) : new Vector3(0f, maxY, 0f);
            float len = length > 0f ? length : Mathf.Max(0.01f, an.y - minY);
            if (copyFrom != null && copyFrom.usedLen > 0f) len = copyFrom.usedLen * copyFrom.transform.lossyScale.y / Mathf.Max(1e-5f, transform.lossyScale.y);   // まねする時は、長さもそろえる
            usedLen = len;
            for (int i = 0; i < baseVerts.Length; i++)
            {
                var b = baseVerts[i];
                float d = an.y - b.y;                               // 根元からの下向きの距離
                if (d <= 0f) { verts[i] = b; continue; }
                float k = Mathf.Pow(Mathf.Clamp01(d / len), curve);  // 0(根元)〜1(先)
                float f = Mathf.Clamp01(d / len) * (n - 1); int i0 = Mathf.Min(n - 1, (int)f); int i1 = Mathf.Min(n - 1, i0 + 1);
                float r = Mathf.Lerp(seg[i0], seg[i1], f - i0) * Mathf.Deg2Rad * k;
                float dx = b.x - an.x;
                // 根元の真下を軸に、先へ行くほど大きく回す(曲げ)
                float x = an.x + dx * Mathf.Lerp(1f, Mathf.Cos(r), twist) + d * Mathf.Sin(r);
                float y = an.y - d * Mathf.Cos(r) + dx * Mathf.Sin(r) * twist;
                x += dx * Mathf.Abs(r) * flare * Mathf.Sign(dx * r);     // 振れた側の裾を少し広げる
                verts[i] = new Vector3(x, y, 0f);
            }
            mesh.vertices = verts; mesh.RecalculateBounds();
        }
    }
}
