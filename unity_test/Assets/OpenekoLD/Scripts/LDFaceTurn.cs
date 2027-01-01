// 顔を横・上下へ向ける(LD リグ R4)。正面の絵と向き別の絵の間を、網目でつないで動かす。
//   「左右の向き」「上下の向き」(度)を動かすだけ。Live2D の角度X・角度Y と同じで、右(画面の右)と上がプラス。
//   データは ld_faceturn.json(メニュー LD > 17 で付く)。向きの絵があるキャラは ld/rig/faceturn.py、絵1枚だけのキャラは ld/rig/onepic.py が作る。形はどちらも同じ。
//   held のキー(onepic.py)は、髪の外の形を動かさない作りなので、間の向きで軸からの距離の直し(c)を足さない。
//   正面(0度)では何も描き替えない。元の絵と揺れの網がそのまま出る。
//   テスト: , (カンマ)=左 / . (ピリオド)=右 / / (スラッシュ)=正面
using System.Collections.Generic;
using UnityEngine;
using Openeko;

namespace OpenekoLD
{
    [DefaultExecutionOrder(10200)]   // 髪・布(10000)と、ついて行く影(10100)が動いた後
    [DisallowMultipleComponent]
    public sealed class LDFaceTurn : MonoBehaviour
    {
        [System.Serializable] class Part { public string name = null, group = null; public int order = 0; public float x = 0, y = 0, w = 0, h = 0; }
        [System.Serializable] public class Key { public string name, axis; public float at; public bool mirrored, held; public LDKeyformGrid[] groups; public LDKeyformImage[] images; public LDKeyformImage[] fills; public LDKeyformOrder[] orders; }
        [System.Serializable] class Doc { public int schema = 0; public float[] canvas = null; public float axisX = 0, axisY = 0, radius = 0; public float[] mix = null; public float fade = .2f, orderFade = .12f; public Key[] keys = null; public Part[] parts = null; }

        [Header("向き(度)")]
        [LDLabel("使う(切ると元の見た目)")] public bool use = true;
        [Tooltip("画面の右がプラス。絵がある向きより先へは回りません。")]
        [LDLabel("左右の向き", -45f, 45f)] public float angleX;
        [Tooltip("上がプラス。上下の向きの絵が無いキャラでは動きません。")]
        [LDLabel("上下の向き", -25f, 25f)] public float angleY;
        [LDLabel("向くまでのなめらかさ(秒)", 0f, 1f)] public float smooth = .18f;

        [Header("範囲")]
        [LDLabel("左右の向きの上限(度)", 0f, 60f)] public float limitX = 45f;
        [LDLabel("上下の向きの上限(度)", 0f, 30f)] public float limitY = 25f;
        [Tooltip("片側の絵しか無い時、反対側は左右を入れ替えた動きで回します。切ると、絵のある側だけ回ります。")]
        [LDLabel("絵の無い反対側も回す")] public bool mirrored = true;

        [Header("視線・マウス")]
        [LDLabel("視線に合わせて顔も向ける")] public bool followGaze;
        [LDLabel("視線がいっぱいの時の向き(度)", 0f, 45f)] public float gazeAngle = 15f;
        [LDLabel("マウスの方を向く")] public bool followMouse;
        [LDLabel("テストキー(, . /)")] public bool testKeys = true;

        [Header("向き別の絵への替わり方(端までの割合)")]
        [LDLabel("向き別の絵を使う")] public bool useImages = true;
        [LDLabel("替わり始め", 0f, 1f)] public float mixFrom = .4f;
        [LDLabel("替わり終わり", 0f, 1f)] public float mixTo = .6f;
        [LDLabel("その後、正面の絵を消す幅", .01f, .5f)] public float mixFade = .2f;
        [Tooltip("帽子と頭、リボンと頭のように重なっていた物が離れて、背景が見えるのを防ぎます。正面では見えません。")]
        [LDLabel("離れて開くすき間を、奥の絵で埋める")] public bool useFills = true;
        [LDLabel("描く順を替える時の、溶かす幅", .01f, .5f)] public float orderFade = .12f;

        [Header("データ(メニュー LD > 17 で自動設定)")]
        [LDLabel("網目の細かさ(px。小さいほど細かい)", 3, 32)] public int step = 8;
        [LDLabel("1ユニットのピクセル数")] public float pixelsPerUnit = 100f;
        [LDLabel("顔の向きのデータ")] public TextAsset json;
        [LDLabel("向き別の絵")] public Sprite[] images = new Sprite[0];
        [LDLabel("影のシェーダー(LD/ShadowTurn)")] public Shader shadowShader;

        /// <summary>カメラや録画した演技が足す向き(度。LDFaceDrive が毎コマ入れる。なめらかさは付いているので、そのまま足す)</summary>
        [System.NonSerialized] public float driveX, driveY;

        /// <summary>ほおの赤みと、ほおを伝う涙(LDReact が face_base の下に作る絵)の名前。</summary>
        public const string Blush = "cheek_blush", Tear = "cheek_tear";
        class Item { public string name, group; public Transform tr, frame; public float fx, fy; public int order; public readonly List<LDKeyformMesh> meshes = new List<LDKeyformMesh>(); public int seen = -1; public SpriteRenderer receiver; public string receiverGroup; }

        Doc doc; readonly List<Item> items = new List<Item>(); readonly Dictionary<string, LDKeyformPose> poses = new Dictionary<string, LDKeyformPose>();
        readonly Dictionary<string, Sprite> sprites = new Dictionary<string, Sprite>(); readonly Dictionary<string, Item> byName = new Dictionary<string, Item>();
       
        readonly List<LDKeyformFill> fills = new List<LDKeyformFill>(); Material plain; float curX, curY, velX, velY, keyX; bool turned; OpenekoGaze gaze;

        /// <summary>いま実際に向いている角度(度)</summary>
        public Vector2 Current { get { return new Vector2(curX, curY); } }
        /// <summary>カメラ・演技・頭の追いかけの分も入れて、いま見えている角度(度)</summary>
        public Vector2 Shown { get; private set; }
        /// <summary>この向きまで回せる(絵がある所まで)。x = 左の端(マイナス)、y = 右の端</summary>
        public Vector2 RangeX { get { return Range("yaw"); } }
        public Vector2 RangeY { get { return Range("pitch"); } }

        Vector2 Range(string axis)
        {
            float lo = 0f, hi = 0f;
            if (doc != null) foreach (var k in doc.keys) if (k.axis == axis && (mirrored || !k.mirrored)) { lo = Mathf.Min(lo, k.at); hi = Mathf.Max(hi, k.at); }
            return new Vector2(lo, hi);
        }

        void Awake()
        {
            // 動き出す前の、部品と支点の位置を覚える
            doc = json != null ? JsonUtility.FromJson<Doc>(json.text) : null;
            if (doc == null || doc.keys == null || doc.keys.Length == 0) { Debug.LogWarning("LD 顔の向き: データがありません。メニュー LD > 17 を押してください。", this); doc = null; enabled = false; return; }
            foreach (var s in images) if (s != null) sprites[s.name] = s;
            var all = new Dictionary<string, Transform>();
            foreach (var t in GetComponentsInChildren<Transform>(true)) if (!all.ContainsKey(t.name)) all[t.name] = t;
            foreach (var p in doc.parts)
            {
                Transform t; if (!all.TryGetValue(p.name, out t)) continue;
                var it = new Item { name = p.name, group = p.group, order = p.order, tr = t, frame = Frame(t) };
                var r = transform.InverseTransformPoint(it.frame.position); it.fx = doc.canvas[0] * .5f + r.x * pixelsPerUnit; it.fy = doc.canvas[1] * .5f - r.y * pixelsPerUnit;
                var sh = t.GetComponent<LDShadow>(); if (sh != null) it.receiver = sh.receiver;
                items.Add(it); byName[p.name] = it;
            }
            foreach (var it in items) if (it.receiver != null) { Item q; it.receiverGroup = byName.TryGetValue(it.receiver.name, out q) ? q.group : null; }
            foreach (var it in items) if (!poses.ContainsKey(it.group)) poses[it.group] = new LDKeyformPose { axisX = doc.axisX, axisY = doc.axisY, neck = it.group == "neck" };
            gaze = FindObjectOfType<OpenekoGaze>(); var spr = Shader.Find("Sprites/Default"); if (spr != null) plain = new Material(spr) { hideFlags = HideFlags.DontSave };
            foreach (var k in doc.keys) if (k.fills != null) foreach (var q in k.fills)
            {
                Sprite sp; LDKeyformPose ps; if (!sprites.TryGetValue(q.png, out sp) || !poses.TryGetValue(q.group, out ps)) continue;
                Item host = null; foreach (var it in items) if (it.group == q.group && it.receiver == null && it.tr.GetComponent<SpriteRenderer>() != null) { host = it; break; }
                if (host != null) fills.Add(new LDKeyformFill(k, q, sp, ps, host.frame, host.fx, host.fy, host.tr.GetComponent<SpriteRenderer>(), host.order));
            }
        }

        // 動きを測る枠: 頭と一緒に動く物は HeadPivot、首は NeckPivot
        Transform Frame(Transform t)
        {
            for (var p = t.parent; p != null && p != transform; p = p.parent) if (p.name == "HeadPivot" || p.name == "NeckPivot") return p;
            return transform;
        }

        void Update()
        {
            if (!testKeys) return;
            if (Input.GetKeyDown(KeyCode.Comma)) keyX = -45f;
            if (Input.GetKeyDown(KeyCode.Period)) keyX = 45f;
            if (Input.GetKeyDown(KeyCode.Slash)) keyX = 0f;
        }

        void LateUpdate()
        {
            if (doc == null) return;
            float gx = angleX + keyX, gy = angleY;
            if (followGaze && gaze != null) { var g = gaze.FaceGaze; gx += g.x * gazeAngle; gy += g.y * gazeAngle * .6f; }
            if (followMouse && Camera.main != null)
            {
                Item f; var at = byName.TryGetValue("face_base", out f) ? f.tr.position : transform.position; Vector2 sp = Camera.main.WorldToScreenPoint(at);
                var d = ((Vector2)Input.mousePosition - sp) / Mathf.Max(1f, Screen.height * .5f); gx += Mathf.Clamp(d.x, -1f, 1f) * gazeAngle * 2f; gy += Mathf.Clamp(d.y, -1f, 1f) * gazeAngle;
            }
            Vector2 rx = RangeX, ry = RangeY;
            gx = Mathf.Clamp(gx, Mathf.Max(rx.x, -limitX), Mathf.Min(rx.y, limitX)); gy = Mathf.Clamp(gy, Mathf.Max(ry.x, -limitY), Mathf.Min(ry.y, limitY));
            if (!use) { gx = gy = 0f; }
            if (smooth > .001f && Time.deltaTime > 0f) { curX = Mathf.SmoothDamp(curX, gx, ref velX, smooth); curY = Mathf.SmoothDamp(curY, gy, ref velY, smooth); } else { curX = gx; curY = gy; }
            if (Mathf.Abs(curX - gx) < .02f && Mathf.Abs(curY - gy) < .02f) { curX = gx; curY = gy; }
            if (driveX == 0f && driveY == 0f || !use) { Apply(curX, curY); return; }
            Apply(Mathf.Clamp(curX + driveX, Mathf.Max(rx.x, -limitX), Mathf.Min(rx.y, limitX)), Mathf.Clamp(curY + driveY, Mathf.Max(ry.x, -limitY), Mathf.Min(ry.y, limitY)));
        }

        void OnDisable() { foreach (var it in items) foreach (var m in it.meshes) m.Rest(); foreach (var q in fills) q.Hide(); turned = false; }
        void OnDestroy() { foreach (var it in items) foreach (var m in it.meshes) m.Release(); foreach (var q in fills) q.Release(); if (plain != null) Destroy(plain); }

        /// <summary>使うキー(同じ側で一番遠い角度の物)</summary>
        Key Pick(string axis, float angle, float limit)
        {
            Key best = null;
            foreach (var k in doc.keys) if (k.axis == axis && k.at * angle > 0f && (mirrored || !k.mirrored) && (best == null || Mathf.Abs(k.at) > Mathf.Abs(best.at))) best = k;
            return best;
        }

        /// <summary>この向きの形を作る(LateUpdate から。ほかの部品から直接呼んでもよい)</summary>
        public void Apply(float x, float y)
        {
            Key kx = Pick("yaw", x, limitX), ky = Pick("pitch", y, limitY);
            Shown = Vector2.zero; if (kx == null && ky == null) { if (turned) foreach (var it in items) foreach (var m in it.meshes) m.Rest(); foreach (var q in fills) q.Hide(); turned = false; return; }
            turned = true;
            float wx = 0, cx = 0, wy = 0, cy = 0, tx = 0;
            if (kx != null) { float l = Mathf.Abs(kx.at); x = Mathf.Clamp(x, -l, l); LDKeyformMath.TurnWeights(x, kx.at, out wx, out cx); tx = Mathf.Abs(x) / l; }
            if (ky != null) { float l = Mathf.Abs(ky.at); y = Mathf.Clamp(y, -l, l); LDKeyformMath.TurnWeights(y, ky.at, out wy, out cy); } Shown = new Vector2(kx != null ? x : 0f, ky != null ? y : 0f);
            foreach (var kv in poses) { var p = kv.Value; p.yaw = Find(kx, kv.Key); p.pitch = Find(ky, kv.Key); p.wx = wx; p.cx = kx != null && kx.held ? 0f : cx; p.wy = wy; p.cy = ky != null && ky.held ? 0f : cy; }
            foreach (var q in fills) if (useFills && q.key == kx) q.Draw(pixelsPerUnit, Mathf.Max(3, step), plain); else q.Hide();
            foreach (var it in items)
            {
                Collect(it);
                var pose = poses[it.group]; LDKeyformPose rp = null; if (it.receiverGroup != null) poses.TryGetValue(it.receiverGroup, out rp);
                LDKeyformImage im = null; Sprite sp = null;
                if (useImages && kx != null && kx.images != null) foreach (var q in kx.images) if (q.name == it.name) { im = q; sprites.TryGetValue(q.png, out sp); break; }
                float s = 0f, f = 1f; if (sp != null) LDKeyformMath.Mix(tx, im.mixTo > 0f ? im.mixFrom : mixFrom, im.mixTo > 0f ? im.mixTo : mixTo, mixFade, out s, out f);
                var g = pose.yaw; LDKeyformOrder od = null;
                if (kx != null && kx.orders != null && it.receiver == null) foreach (var q in kx.orders) if (q.name == it.name) { od = q; break; }
                foreach (var m in it.meshes)
                {
                    if (!m.Visible) { m.Rest(); continue; }
                    if (!pose.Moving && it.receiver == null) { m.Rest(); continue; }
                    int o = m.src.sortingOrder; float ghost = 0f;
                    if (od != null && tx > od.at) { o += od.order - it.order; ghost = 1f - Mathf.Clamp01((tx - od.at) / orderFade); }
                    bool blush = m.src.name == Blush || m.src.name == Tear;   // ほおの赤みと涙は、向き別の絵に替えず、そのまま曲げる
                    m.Draw(it.frame, it.fx, it.fy, pixelsPerUnit, pose, o, ghost, blush ? null : sp, im, g, blush ? 1f : f, s, plain, rp, it.receiver, shadowShader);
                }
            }
        }

        static LDKeyformGrid Find(Key k, string group)
        {
            if (k != null) foreach (var g in k.groups) if (g.group == group) return g; return null;
        }

        // この部品が描いている物(絵・揺れの網・口の切り替え中の絵など)を集める。揺れの網は後から作られるので、子の数が変わったら集め直す
        void Collect(Item it)
        {
            if (it.tr == null) return;
            int n = 0; foreach (Transform c in it.tr) if (!Ours(c)) n++;
            for (int i = it.meshes.Count - 1; i >= 0; i--) if (!it.meshes[i].Alive) { it.meshes[i].Release(); it.meshes.RemoveAt(i); it.seen = -1; }
            if (it.seen == n) return;
            it.seen = n; Add(it, it.tr.GetComponent<SpriteRenderer>());
            foreach (Transform c in it.tr)
            {
                if (Ours(c) || byName.ContainsKey(c.name)) continue;
                Add(it, c.GetComponent<SpriteRenderer>()); var mr = c.GetComponent<MeshRenderer>(); if (mr != null && c.GetComponent<MeshFilter>() != null) Add(it, mr);
            }
        }

        static bool Ours(Transform c) { return c.name.Contains(" (向き"); }

        void Add(Item it, Renderer r)
        {
            if (r == null) return; foreach (var m in it.meshes) if (m.src == r) return;
            it.meshes.Add(new LDKeyformMesh(r, Mathf.Max(3, step)));
        }
    }
}
