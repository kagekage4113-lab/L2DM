// 生きて見える動き: まばたきの間・立ち姿の揺れをばらけさせ、目の後に頭が追い、喜ぶと跳ねる。
//   使い方: 何もしなくてよい。再生すると、LD のアバターに自動で付く。数字を変えて残したい時・止めたい時は、アバターに自分で付けて直す(メニュー LD > 18 でも付く)。
//   どのキャラも同じ決まり。大きさは顔の高さから決め、足まで描かれていないキャラは、切れ目が見えないように、沈んでから戻る跳ね方にする。
//     まばたき … 間隔を指数分布にする(短い間が多く、時々長い)。1分の回数はほぼ今までと同じ
//     息       … 足をつけたまま、上ほど大きく伸びる。吸うのは速く、吐くのはゆっくりで、長さは1回ごとに変わる。揺れも足元から
//     揺れ     … 決まった周期の正弦波の代わりに、くり返さない揺れ(パーリンノイズ)
//     頭       … LDFace が見ている方へ、目より遅れて向く(一次遅れ)。前の作りのキャラは OpenekoGaze が同じことをするので、何もしない
//     跳ねる   … 姿勢の一覧(poses.json)で「跳ねる回数」がある姿勢が始まった時と、全身リグの無いキャラの表情が「笑い（喜び）」になった時。高さは放物線
//   カメラや録画した演技で動かしている間は、まばたきと頭はそちらに任せる。
// 実行順 -55: LDFaceDrive(-50)と体の動き(LateUpdate)より先に、今コマの値を渡す。
using System;
using UnityEngine;
using UnityEngine.SceneManagement;
using OpenekoLD;

namespace Openeko
{
    [DefaultExecutionOrder(-55)]
    [DisallowMultipleComponent]
    public sealed class LDLively : MonoBehaviour
    {
        [LDLabel("使う(切ると、全部今までの動き)")] public bool use = true;

        [Header("まばたき(指数分布)")]
        [LDLabel("まばたきの間をばらけさせる")] public bool blink = true;
        [LDLabel("間の平均(秒)", 1f, 10f)] public float blinkMean = 4.2f;
        [LDLabel("一番短い間(秒)", .2f, 3f)] public float blinkMin = .7f;
        [LDLabel("一番長い間(秒)", 4f, 30f)] public float blinkMax = 14f;

        [Header("立ち姿の揺れ(パーリンノイズ)")]
        [LDLabel("揺れをくり返さない")] public bool sway = true;
        [LDLabel("揺れの大きさ(1 で今までと同じくらい)", 0f, 3f)] public float swaySize = 1f;

        [Header("足をつけたまま息をし、揺れる")]
        [Tooltip("切ると、息をする時に足まで上下し、揺れる時に腰を中心に足が反対へ振れる、今までの動きに戻ります。")]
        [LDLabel("足をつけたままにする")] public bool feet = true;
        [Tooltip("1 で、今までの体の上下と同じ量だけ肩が上がります。足元は動かず、上ほど大きく動きます。")]
        [LDLabel("息で肩が上がる大きさ", 0f, 4f)] public float breathSize = 1.5f;
        [LDLabel("1回の息の長さ(秒)最短・最長")] public Vector2 breathRange = new Vector2(3.2f, 4.6f);
        [Tooltip("足元から傾くので、同じ角度でも頭は大きく動きます。その分だけ弱めます。")]
        [LDLabel("揺れと体の傾きの強さ", 0f, 1f)] public float feetLean = .6f;

        [Header("目の後に頭が追う(一次遅れ)")]
        [LDLabel("頭も見ている方へ向ける")] public bool headFollow = true;
        [Tooltip("大きくすると、目だけ先に向いて、頭がゆっくり付いてきます。")]
        [LDLabel("頭が遅れる時間(秒)", .05f, 1.5f)] public float headDelay = .35f;
        [LDLabel("左右へ向く角度(度)", 0f, 30f)] public float headYaw = 14f;
        [LDLabel("上下へ向く角度(度)", 0f, 20f)] public float headPitch = 7f;
        [LDLabel("見ている方へかしげる角度(度)", 0f, 8f)] public float headRoll = 2.5f;
        [LDLabel("姿勢やダンスの間の強さ", 0f, 1f)] public float headInPose = .4f;

        [Header("喜んで跳ねる(放物線)")]
        [LDLabel("喜ぶと跳ねる")] public bool hop = true;
        [LDLabel("高さ(顔の高さが 1)", 0f, 1f)] public float hopHeight = .2f;
        [LDLabel("1回目の長さ(秒)", .15f, 1f)] public float hopSeconds = .4f;
        [Tooltip("2回目からの高さを、前の回の何割にするか。長さは高さに合わせて短くなります。")]
        [LDLabel("次の回の高さの割合", .1f, 1f)] public float hopFade = .55f;
        [LDLabel("踏み切りと着地でためる時間(秒)", 0f, .4f)] public float hopReady = .14f;

        /// <summary>気分で変わる揺れと息の大きさ・速さ(1 で、そのまま)と、ぶるっと震える頭の傾き(度)。LDTalk が入れる。</summary>
        [NonSerialized] public float moodSize = 1f, moodSpeed = 1f, moodShake; float moodTime;

        OpenekoMotion motion; LDFace face; LDFaceDrive drive; OpenekoBlink old; LDPosePlayer poses; LDRigPlayer rig; Transform body;
        Vector2 look; float seed, px = 3f; int seen; bool joy, given;
        float breathAt, breathLong = 4f; bool found;
        float hopAt = -1f, hopHigh, hopBase, applied, total; int hopTimes;

        // ---------------------------------------------------------------- 自動で付ける
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Watch() { SceneManager.sceneLoaded -= Loaded; SceneManager.sceneLoaded += Loaded; }
        static void Loaded(Scene s, LoadSceneMode m) { AttachAll(); }

        /// <summary>場面の LD のアバターのうち、まだ付いていない物に付ける。</summary>
        public static void AttachAll()
        {
            foreach (var m in FindObjectsOfType<OpenekoMotion>()) if (m.GetComponentInParent<LDLively>() == null && m.GetComponentInChildren<LDLively>(true) == null) m.gameObject.AddComponent<LDLively>();
        }

        T Find<T>() where T : Component { var c = GetComponentInChildren<T>(true); return c != null ? c : GetComponentInParent<T>(); }
        void Awake()
        {
            motion = Find<OpenekoMotion>(); face = Find<LDFace>(); old = Find<OpenekoBlink>(); poses = Find<LDPosePlayer>(); rig = Find<LDRigPlayer>();
            drive = Find<LDFaceDrive>(); if (drive == null && face != null) drive = gameObject.AddComponent<LDFaceDrive>();
            foreach (var r in GetComponentsInChildren<SpriteRenderer>(true)) { if (r.sprite == null) continue; if (r.name == "face_base") px = r.sprite.bounds.size.y * Mathf.Abs(r.transform.lossyScale.y); }
            seed = Mathf.Abs(GetInstanceID() % 997) * .37f + 11.3f; joy = face != null && face.expression == LDFace.Expression.Joy; if (poses != null) seen = poses.Started;
        }
        void OnDisable() { hopAt = -1f; Rise(0f, 1f); Give(false, false, Vector3.zero); if (motion != null) motion.liveFeet = false; }

        // ---------------------------------------------------------------- 計算
        /// <summary>次のまばたきまでの秒数。平均 mean の指数分布(min より短くはしない)。</summary>
        public static float Wait(float min, float mean, float max, float random01)
        {
            min = Mathf.Max(0f, min); float m = Mathf.Max(.01f, mean - min); return Mathf.Min(min - m * (float)Math.Log(Mathf.Max(1e-6f, 1f - Mathf.Clamp01(random01))), Mathf.Max(min, max));
        }
        /// <summary>くり返さない、なめらかな揺れ(およそ -1〜1)。seconds: 行って戻るおよその長さ。</summary>
        public static float Noise(float t, float seconds, float seed)
        {
            float x = t / Mathf.Max(.1f, seconds) * 1.6f; float a = Mathf.PerlinNoise(x + seed, seed * .71f + .37f) * 2f - 1f, b = Mathf.PerlinNoise(x * 2.3f + seed * 1.9f, seed * .29f + 5.17f) * 2f - 1f; return Mathf.Clamp((a + b * .35f) * 1.9f, -1.4f, 1.4f);
        }
        /// <summary>跳ねている時の高さ(0〜1)。u: 1回の中の進み(0〜1)。頂点でゆっくり、足元で速い放物線。</summary>
        public static float Arc(float u) { u = Mathf.Clamp01(u); return 4f * u * (1f - u); }

        float NextBlink() { return Wait(blinkMin, blinkMean, blinkMax, UnityEngine.Random.value); }

        // ---------------------------------------------------------------- 毎コマ
        void Update()
        {
            float dt = Time.deltaTime, t = Time.time; bool on = use;
            // 頭: 見ている方へ、目より遅れて
            var add = Vector3.zero;
            if (face != null && drive != null)
            {
                float busy = 1f - Mathf.Clamp01(drive.Weight); if (poses != null && poses.Current != null) busy *= headInPose;
                var goal = on && headFollow ? face.Look * busy : Vector2.zero; look += (goal - look) * (1f - Mathf.Exp(-dt / Mathf.Max(.01f, headDelay))); if (goal.sqrMagnitude == 0f && look.sqrMagnitude < 1e-7f) look = Vector2.zero;
                add = new Vector3(look.x * headYaw, look.y * headPitch, -look.x * headRoll);
            }
            if (on) { add.z += moodShake; if (moodSpeed != 1f) moodTime += dt * (moodSpeed - 1f); }   // 速さが変わっても、揺れが飛ばないように、ずれた時間をためる
            Give(on && blink, on && sway, add);
            if (motion != null && on && sway)
            {
                float m = t + moodTime; motion.liveSway = Noise(m, motion.swaySeconds, seed) * motion.swayDeg * swaySize * moodSize; motion.liveIdle = Noise(m, motion.headIdleSeconds, seed + 41.7f) * motion.headIdleDeg * swaySize * moodSize;
            }
            if (motion != null) Feet(on && feet, dt);
            Watching(on); Jump(t, dt);
        }

        /// <summary>息の形(-1 = 吐ききった、1 = 吸いきった)。u: 1回の中の進み(0〜1)。吸うのは速く(4割)、吐くのはゆっくり(88%まで)、残りは止まる。割合は iki(MIT)の idle-motion.ts と同じ。</summary>
        public static float Breathe(float u)
        {
            u = Mathf.Repeat(u, 1f); float k = u < .4f ? u / .4f : u < .88f ? 1f - (u - .4f) / .48f : 0f; return k * k * (3f - 2f * k) * 2f - 1f;
        }
        // 足元の点と肩の高さを、体の絵から測って渡す。息は、1回ごとに長さを変える
        void Feet(bool on, float dt)
        {
            if (on && !found)
            {
                var b = motion.bodyPivot; if (b == null) return; SpriteRenderer big = null; foreach (var r in b.GetComponentsInChildren<SpriteRenderer>(true)) if (r.sprite != null && (big == null || r.name == "body" && big.name != "body" || (r.name == "body") == (big.name == "body") && r.sprite.bounds.size.y > big.sprite.bounds.size.y)) big = r; if (big == null) return;
                var c = big.sprite.bounds; var low = b.InverseTransformPoint(big.transform.TransformPoint(new Vector3(c.center.x, c.min.y, 0f))); motion.liveFoot = new Vector2(low.x, low.y);
                var top = motion.headPivot != null ? b.InverseTransformPoint(motion.headPivot.position).y : b.InverseTransformPoint(big.transform.TransformPoint(c.max)).y; motion.liveTall = Mathf.Max(.1f, top - low.y); found = true;
            }
            motion.liveFeet = on && found; if (!motion.liveFeet) return;
            breathAt += dt * moodSpeed / Mathf.Max(.5f, breathLong); if (breathAt >= 1f) { breathAt = Mathf.Repeat(breathAt, 1f); breathLong = Pick(breathRange) * motion.breathSeconds / 4f; }
            motion.liveBreath = Breathe(breathAt); motion.liveRise = breathSize * moodSize; motion.liveLean = feetLean;
        }
        static float Pick(Vector2 v) { return UnityEngine.Random.Range(Mathf.Min(v.x, v.y), Mathf.Max(v.x, v.y)); }

        void Give(bool b, bool s, Vector3 add)
        {
            if (face != null) face.blinkWait = b ? (Func<float>)NextBlink : null; if (old != null) old.blinkWait = b ? (Func<float>)NextBlink : null;
            if (motion != null) motion.live = s ? 1f : 0f;
            if (drive != null) { drive.addYaw = add.x; drive.addPitch = add.y; drive.addRoll = add.z; }
        }

        // 喜んだか: 姿勢が始まった時と、全身リグの無いキャラの表情
        void Watching(bool on)
        {
            if (poses != null && poses.Started != seen) { seen = poses.Started; var p = poses.Current; if (p == null || p.hops <= 0) { if (hopAt >= 0f) hopTimes = Mathf.Min(hopTimes, Done() + 1); } else if (on && hop) Hop(p.hops, p.hopHeight); }
            bool now = face != null && face.expression == LDFace.Expression.Joy; if (now && !joy && on && hop && (rig == null || !rig.Running) && (drive == null || drive.Weight < .5f)) Hop(2, 1f); joy = now;
        }

        /// <summary>跳ねる。times: 回数、size: 高さ(1 で Inspector の高さ)。もう跳ねている間は、足さない。</summary>
        public void Hop(int times = 2, float size = 1f)
        {
            if (hopAt >= 0f || times <= 0 || size <= 0f) return; float high = hopHeight * size * px; hopBase = Mathf.Max(0f, high - Room()); hopHigh = high; hopTimes = Mathf.Min(times, 8); hopAt = 0f;
        }
        [ContextMenu("跳ねる(試し)")] void Try() { Hop(2, 1f); }

        // 足まで描かれていないキャラが、切れ目を見せずに上がれる高さ。足が見えているなら、いくらでも
        float Room()
        {
            float low = float.MaxValue; foreach (var r in GetComponentsInChildren<SpriteRenderer>(true)) if (r.sprite != null && r.gameObject.activeInHierarchy) low = Mathf.Min(low, r.transform.TransformPoint(r.sprite.bounds.min).y);
            var cam = UnityEngine.Camera.main; float edge = cam != null && cam.orthographic ? cam.transform.position.y - cam.orthographicSize : float.MinValue;
            if (rig != null && rig.Running && rig.FeetCut) return Mathf.Max(0f, edge - low);
            return low > edge + .02f * px ? float.MaxValue : Mathf.Max(0f, edge - low);
        }

        float High(int i) { return hopHigh * Mathf.Pow(hopFade, i); }
        float Long(int i) { return hopSeconds * Mathf.Sqrt(Mathf.Pow(hopFade, i)); }   // 同じ重さで落ちるように、低い跳びは短い
        int Done() { float a = hopAt - hopReady; int i = 0; while (i < hopTimes && a > Long(i)) { a -= Long(i); i++; } return i; }

        void Jump(float t, float dt)
        {
            if (hopAt < 0f) { if (applied != 0f) Rise(0f, dt); return; }
            hopAt += dt; float a = hopAt, y, dip; int i = 0;
            if (a < hopReady) { float k = a / hopReady; y = -hopBase * k * k * (3f - 2f * k); dip = k; }
            else
            {
                a -= hopReady; while (i < hopTimes && a > Long(i)) { a -= Long(i); i++; }
                if (i < hopTimes) { float u = a / Long(i); y = -hopBase + High(i) * Arc(u); dip = Mathf.Max(0f, 1f - Mathf.Min(u, 1f - u) * 6f); }
                else { float back = hopReady * 1.8f + .02f, k = Mathf.Clamp01(a / back); y = -hopBase * (1f - k * k * (3f - 2f * k)); dip = 1f - k; if (k >= 1f) hopAt = -1f; }
            }
            if (drive != null) drive.addPitch -= dip * 4f * Mathf.Min(1f, hopHigh / Mathf.Max(.01f, hopHeight * px));   // 踏み切りと着地で、少しうつむく
            Rise(y, dt);
        }
        // アバターごと上下させる。足した分だけを覚えて、置き場所は変えない。髪は速さに合わせて遅れて振れる
        void Rise(float y, float dt)
        {
            if (y != applied) transform.position += new Vector3(0f, y - applied, 0f); if (motion != null) motion.liveVelY = dt > 0f ? (y - applied) / dt : 0f; applied = y;
        }
    }
}
