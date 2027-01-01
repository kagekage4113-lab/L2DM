// 胸のやわらかい動き: 体の絵を細かい網(メッシュ)に置き換えて、胸の位置を中心に、ふわっと上下にゆらす。
// 手で「重み」を塗る必要はない。胸の目印(chest_L / chest_R)から近いほど大きく動く、という計算で自動で決まる。
// ゆれの元: ①体が上下に動いた反動(呼吸・首かしげ・体のゆれ) ②何もしなくても小さく ③Bounce() で、はずませる(笑うとき等)
using UnityEngine;

namespace Openeko
{
    [DefaultExecutionOrder(100)]
    [RequireComponent(typeof(SpriteRenderer))]
    public class OpenekoSoftBody : MonoBehaviour
    {
        [Header("胸の位置(目印。Sceneで動かして合わせる)")]
        public Transform chestL;
        public Transform chestR;

        [Header("腕の位置(目印。空なら腕は動かさない)")]
        public Transform armL;
        public Transform armR;
        public float armRadius = 0.45f;
        public float armStiffness = 35f;        // 胸よりゆっくり揺れる
        public float armDamping = 5f;
        public float armInertia = 90f;
        public float armIdleAmount = 0.008f;    // 何もしなくても、腕が少し左右に揺れる
        public float armMaxOffset = 0.08f;

        [Header("肩の位置(首かしげで、傾けた側の肩が少し上がる。目印を肩に合わせる)")]
        public Transform shoulderL;             // 画面の左側の肩
        public Transform shoulderR;             // 画面の右側の肩
        public float shoulderRadius = 0.5f;
        [System.NonSerialized] public float liftL, liftR;   // いま持ち上げる量(OpenekoMotion が入れる)

        [Header("動く範囲と大きさ(体の絵の単位。1 = 絵で100px)")]
        public float radius = 0.35f;            // 目印からどれくらいの広さが動くか
        public float maxOffset = 0.10f;         // 動く量の上限(はみ出し防止)

        [Header("ばねの強さ")]
        public float stiffness = 90f;           // 大きいほど、すぐ戻る(ぷるぷる速く)
        public float damping = 7f;              // 大きいほど、早く止まる
        public float inertia = 60f;             // 体の動きに対する反動の強さ(大きいほど、よく揺れる)
        [Range(0f, 1f)] public float stretchX = 0.25f;   // 上下に動いたとき、横へ広がる割合

        [Header("何もしなくても少し動く(呼吸のゆれ)")]
        public float idleAmount = 0.012f;
        public float idleSeconds = 4.0f;

        [Header("メッシュの細かさ")]
        [Range(8, 96)] public int grid = 48;

        [Header("テスト: Bキーではずむ")]
        public float testBounce = 1.0f;

        SpriteRenderer sr;
        Mesh mesh;
        Vector3[] baseVerts, verts;
        Vector2 pL, vL, pR, vR, aL, avL, aR, avR;
        Vector3 prevWorld, prevVelWorld;
        bool ready;
        OpenekoMotion motion;

        void Start()
        {
            motion = GetComponentInParent<OpenekoMotion>();
            sr = GetComponent<SpriteRenderer>();
            var sp = sr.sprite;
            if (sp == null) { Debug.LogWarning("Openeko: SoftBody の絵がありません。"); enabled = false; return; }
            Build(sp);
            prevWorld = transform.position;
            ready = true;
        }

        void Build(Sprite sp)
        {
            var tex = sp.texture; var rect = sp.textureRect; float ppu = sp.pixelsPerUnit; var pv = sp.pivot;
            int n = grid + 1;
            baseVerts = new Vector3[n * n]; verts = new Vector3[n * n];
            var uvs = new Vector2[n * n];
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
            mesh = new Mesh { name = "body_soft" };
            mesh.MarkDynamic();
            mesh.vertices = baseVerts; mesh.uv = uvs; mesh.triangles = tris;
            mesh.RecalculateBounds();

            var g = new GameObject("body_soft");
            g.transform.SetParent(transform, false);
            g.AddComponent<MeshFilter>().sharedMesh = mesh;
            var mr = g.AddComponent<MeshRenderer>();
            var mat = new Material(Shader.Find("Sprites/Default")) { mainTexture = tex };
            mr.sharedMaterial = mat;
            mr.sortingLayerID = sr.sortingLayerID;
            mr.sortingOrder = sr.sortingOrder;
            sr.enabled = false;     // 元の絵は隠して、網のほうを出す
        }

        // はずませる(強さ 1 = ふつう)。笑う・驚く・うなずく、のときに呼ぶ
        public void Bounce(float strength = 1f)
        {
            avL.y += 0.4f * strength; avR.y += 0.4f * strength;
            vL.y += 0.9f * strength; vR.y += 0.9f * strength * 0.9f;
            vL.x += 0.1f * strength; vR.x -= 0.1f * strength;
        }

        void Update()
        {
            if (Input.GetKeyDown(KeyCode.B)) Bounce(testBounce);
        }

        void LateUpdate()
        {
            if (!ready) return;
            float dt = Mathf.Clamp(Time.deltaTime, 0.0001f, 0.05f);

            // 体の動き(加速度)を、反動として受ける
            Vector3 velWorld = (transform.position - prevWorld) / dt;
            Vector3 accWorld = (velWorld - prevVelWorld) / dt;
            prevWorld = transform.position; prevVelWorld = velWorld;
            Vector3 accLocal = transform.InverseTransformVector(accWorld);
            Vector2 push = new Vector2(accLocal.x, accLocal.y) * (-inertia * 0.0006f);

            bool feet = motion != null && motion.isActiveAndEnabled && motion.liveFeet;   // 足をつけて息をする間は、胸も腕も同じ息に合わせる
            float idle = feet ? motion.Breath : Mathf.Sin(Time.time * Mathf.PI * 2f / Mathf.Max(0.1f, idleSeconds));
            Spring(ref pL, ref vL, push, idle * idleAmount, dt, 0f);
            Spring(ref pR, ref vR, push, idle * idleAmount, dt, 0.4f);

            // 腕: 体の動きの反動で、横(ふり子のように)と縦に、ゆっくり揺れる
            Vector2 armPush = new Vector2(accLocal.x, accLocal.y) * (-armInertia * 0.0006f);
            // 肩から肘までを呼吸に合わせてわずかに開く。前腕は肘支点で別に動かす。
            float cycle = Mathf.Max(.1f, motion ? motion.breathSeconds : idleSeconds);
            float amount = motion ? (motion.isActiveAndEnabled ? Mathf.Clamp(motion.breathLift / .012f, -1f, 1f) : 0f) : 1f;
            float idleA = -(feet ? motion.Breath : Mathf.Sin(Time.time * Mathf.PI * 2f / cycle)) * amount * .55f;
            ArmSpring(ref aL, ref avL, armPush, new Vector2(idleA * armIdleAmount, 0f), dt);
            ArmSpring(ref aR, ref avR, armPush, new Vector2(-idleA * armIdleAmount, 0f), dt);
            Vector3 acL = armL != null ? transform.InverseTransformPoint(armL.position) : Vector3.zero;
            Vector3 acR = armR != null ? transform.InverseTransformPoint(armR.position) : Vector3.zero;
            bool useArms = armL != null && armR != null;
            Vector3 shcL = shoulderL != null ? transform.InverseTransformPoint(shoulderL.position) : Vector3.zero;
            Vector3 shcR = shoulderR != null ? transform.InverseTransformPoint(shoulderR.position) : Vector3.zero;
            bool useSh = shoulderL != null && shoulderR != null;
            float invS = 1f / (2f * shoulderRadius * shoulderRadius);
            float invA = 1f / (2f * armRadius * armRadius);

            Vector3 cL = chestL != null ? transform.InverseTransformPoint(chestL.position) : new Vector3(-0.8f, 0.5f, 0f);
            Vector3 cR = chestR != null ? transform.InverseTransformPoint(chestR.position) : new Vector3(0.8f, 0.5f, 0f);
            float inv2s2 = 1f / (2f * radius * radius);
            for (int i = 0; i < baseVerts.Length; i++)
            {
                var b = baseVerts[i];
                float dl = (b.x - cL.x) * (b.x - cL.x) + (b.y - cL.y) * (b.y - cL.y);
                float dr = (b.x - cR.x) * (b.x - cR.x) + (b.y - cR.y) * (b.y - cR.y);
                float wl = Mathf.Exp(-dl * inv2s2), wr = Mathf.Exp(-dr * inv2s2);
                float oy = wl * pL.y + wr * pR.y;
                float ox = wl * pL.x + wr * pR.x + (wl * (b.x - cL.x) * pL.y + wr * (b.x - cR.x) * pR.y) * stretchX;
                if (useArms)
                {
                    float wal = Mathf.Exp(-((b.x - acL.x) * (b.x - acL.x) + (b.y - acL.y) * (b.y - acL.y)) * invA);
                    float war = Mathf.Exp(-((b.x - acR.x) * (b.x - acR.x) + (b.y - acR.y) * (b.y - acR.y)) * invA);
                    ox += wal * aL.x + war * aR.x; oy += wal * aL.y + war * aR.y;
                }
                if (useSh)
                {
                    float wsl = Mathf.Exp(-((b.x - shcL.x) * (b.x - shcL.x) + (b.y - shcL.y) * (b.y - shcL.y)) * invS);
                    float wsr = Mathf.Exp(-((b.x - shcR.x) * (b.x - shcR.x) + (b.y - shcR.y) * (b.y - shcR.y)) * invS);
                    oy += wsl * liftL + wsr * liftR;
                }
                verts[i] = new Vector3(b.x + ox, b.y + oy, 0f);
            }
            mesh.vertices = verts;
        }

        void ArmSpring(ref Vector2 p, ref Vector2 v, Vector2 push, Vector2 idleTarget, float dt)
        {
            var acc = -armStiffness * (p - idleTarget) - armDamping * v + push * armStiffness;
            v += acc * dt;
            p += v * dt;
            if (p.magnitude > armMaxOffset) p = p.normalized * armMaxOffset;
        }

        void Spring(ref Vector2 p, ref Vector2 v, Vector2 push, float idleTargetY, float dt, float phase)
        {
            var target = new Vector2(0f, idleTargetY);
            var acc = -stiffness * (p - target) - damping * v + push * stiffness;
            v += acc * dt;
            p += v * dt;
            if (p.magnitude > maxOffset) p = p.normalized * maxOffset;
        }
    }
}
