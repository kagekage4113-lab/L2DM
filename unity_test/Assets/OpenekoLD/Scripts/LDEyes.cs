// 生きている目の動き9つ。白目と黒目が別の絵になっている LD のキャラなら、どのキャラにも同じ決まりで効く。
//   使い方: 何もしなくてよい。再生すると、LDFace のあるアバターに自動で付く。数字を変えて残したい時・止めたい時は、アバターに自分で付けて直す(メニュー LD > 18 でも付く)。
//     1 固視微動       … 一点を見つめている間も、黒目が約1秒ごとに小さく跳ねる
//     2 サッケード     … 視線を移す時に跳ぶ。最初は切ってあり、なめらかに移る(見比べて、こちらを標準にした)
//     3 滑動性追従運動 … 動いている物は、同じ速さで追う
//     4 前庭動眼反射   … 頭が回った分だけ、目を逆へ回す(見ている先がずれない)
//     5 輻輳           … 見る物が近いほど、左右の黒目を内側へ寄せる
//     6 対光反射       … 暗いと瞳孔が開き、明るいと縮む(黒目の絵から瞳孔の場所を測る。LDIrisArt)
//     7 ベル現象       … 目を閉じる間だけ、黒目が上へ逃げる
//     8 キャッチライト … 黒目が動いても、光は光の側に残る(黒目の絵から光を分ける。LDIrisArt)
//     9 視線回避       … 考えている時だけ、斜め上を見る(姿勢「悩む」の間。ほかからは Thinking = true)
//   カメラで動かしている間は、本人の目の動きが入っているので、1〜5・9 はその分だけ弱める(二重にしない)。6〜8 はそのまま効く。
// 実行順 -45: LDFaceDrive(-50)の後、LDFace(0)の前。
using System;
using UnityEngine;
using UnityEngine.SceneManagement;
using OpenekoLD;

namespace Openeko
{
    [DefaultExecutionOrder(-45)]
    [DisallowMultipleComponent]
    public sealed class LDEyes : MonoBehaviour
    {
        [LDLabel("使う(切ると、全部今までの目)")] public bool use = true;

        [Header("目で追う物")]
        [Tooltip("空なら、LDFace の「マウスを目で追う」のとおりに動きます。")]
        [LDLabel("目で追う物(空ならマウス)")] public Transform target;

        [Header("1 固視微動(見つめている間の小さな跳ね)")]
        [LDLabel("使う")] public bool micro = true;
        [LDLabel("跳ねる間(秒)", .2f, 4f)] public float microSeconds = 1f;
        [LDLabel("跳ねる大きさ(黒目の幅が 1)", 0f, .3f)] public float microSize = .1f;

        [Header("2 サッケード(切ってある間は、なめらかに移る)")]
        [Tooltip("入れると、視線を移す時に一瞬で跳びます。切ってある間は、LDFace の「視線が追いつく遅さ」でなめらかに移ります。")]
        [LDLabel("使う(視線を跳ばす)")] public bool saccade = false;
        [LDLabel("跳ぶのにかける時間(秒)", .02f, .3f)] public float saccadeSeconds = .06f;
        [Tooltip("見る物が変わってから、目が動き出すまでの時間です。")]
        [LDLabel("気づくまでの時間(秒)", 0f, .5f)] public float saccadeWait = .12f;

        [Header("3 滑動性追従運動(動く物を同じ速さで追う)")]
        [LDLabel("使う")] public bool pursuit = true;
        [Tooltip("これより速い物は追いきれず、少し遅れて付いていきます(2 を使う時は、跳んで追いつきます)。1 で、視線の端から真ん中までを1秒。")]
        [LDLabel("追える速さの上限", .5f, 10f)] public float pursuitMax = 4f;

        [Header("4 前庭動眼反射(頭が回った分だけ、目を逆へ)")]
        [LDLabel("使う")] public bool vor = true;
        [LDLabel("強さ(1 で、回った分ちょうど)", 0f, 2f)] public float vorGain = 1f;
        [Tooltip("横の物を見て頭も付いていく時に、目をどれだけ戻すかです。1 にすると、頭が向いた後は目がほとんど真ん中に戻ります。")]
        [LDLabel("頭が見る方へ付いていく時の強さ", 0f, 1f)] public float vorFollow = .5f;
        [Tooltip("大きくすると、頭を大きく回した時に、黒目が目頭・目じりで切れて見えることがあります。")]
        [LDLabel("逆へ動かす上限(視線の端が 1)", 0f, 1f)] public float vorMax = .7f;

        [Header("5 輻輳(近い物を見ると寄り目)")]
        [LDLabel("使う")] public bool near = true;
        [LDLabel("いちばん近い時に寄せる量(黒目の幅が 1)", 0f, .3f)] public float nearSize = .1f;
        [Tooltip("マウスや追う物が、目と目の間からこの距離(顔の高さが 1)まで離れると、寄り目が無くなります。")]
        [LDLabel("近いと見なす範囲(顔の高さが 1)", .1f, 3f)] public float nearRange = .9f;

        [Header("6 対光反射(暗いと瞳孔が開き、明るいと縮む)")]
        [LDLabel("使う")] public bool pupil = true;
        [Tooltip("カメラの背景の色の明るさを見ます。再生を始めた時の明るさが「ふつう」(絵のままの瞳孔)です。背景が絵の時は切って、下の明るさを動かしてください。")]
        [LDLabel("明るさを背景の色から決める")] public bool autoLight = true;
        [LDLabel("まわりの明るさ(0 暗い・0.5 ふつう・1 明るい)", 0f, 1f)] public float brightness = .5f;
        [LDLabel("真っ暗な時の瞳孔の大きさ", 1f, 2f)] public float pupilOpen = 1.4f;
        [LDLabel("いちばん明るい時の瞳孔の大きさ", .4f, 1f)] public float pupilShut = .65f;
        [LDLabel("縮む時間(秒)", .02f, 2f)] public float pupilShutSeconds = .15f;
        [LDLabel("開く時間(秒)", .02f, 4f)] public float pupilOpenSeconds = .5f;

        [Header("7 ベル現象(閉じる間だけ、黒目が上へ)")]
        [LDLabel("使う")] public bool bell = true;
        [LDLabel("上へ逃げる量(黒目の高さが 1)", 0f, .8f)] public float bellSize = .35f;
        [LDLabel("開いた時に戻る時間(秒)", .02f, 1f)] public float bellSeconds = .14f;

        [Header("8 キャッチライト(光は光の側に残る)")]
        [LDLabel("使う")] public bool catchLight = true;
        [LDLabel("残る割合(0 黒目と一緒・1 動かない)", 0f, 1f)] public float catchStay = .7f;

        [Header("9 視線回避(考えている時だけ、斜め上)")]
        [LDLabel("使う")] public bool avert = true;
        [Tooltip("再生中に入れると、考えている目になります。プログラムからは Thinking = true にします(返事を待つ間など)。姿勢「悩む」の間は自動です。")]
        [LDLabel("いま考えている(試し)")] public bool Thinking;
        [LDLabel("そらす大きさ(1 で、視線の端まで)", 0f, 1f)] public float avertSize = .85f;
        [LDLabel("そらしている時間(秒)最短・最長")] public Vector2 avertSeconds = new Vector2(1.4f, 3f);
        [LDLabel("ちらっと相手を見る時間(秒)最短・最長")] public Vector2 glanceSeconds = new Vector2(.5f, 1f);

        /// <summary>このキャラの絵でできない動き(日本語。無ければ空)。</summary>
        public string Status { get; private set; } = "";
        /// <summary>いまの瞳孔の大きさ(1 = 絵のまま)。</summary>
        public float Pupil { get { return open; } }
        /// <summary>いま目をそらしているか。</summary>
        public bool Averting { get { return avertOn; } }

        /// <summary>いま考えている目か(相手を見る間も入る)。</summary>
        public bool InThought { get { return thinking; } }
        /// <summary>照れて目をそらす向き(1 = 視線の端)と、そらしているか。LDReact が入れる。考えている間は、そちらが先。</summary>
        [NonSerialized] public Vector2 shyTo; [NonSerialized] public bool shy;

        LDFace face; OpenekoMotion motion; LDPosePlayer poses; LDFaceTurn turn; Transform pivot;
        float iris = 28f, tall = 32f, faceHigh = 1f, radius = 1f, roll0; Vector2 rest; bool ready;
        // 視線は「マウスなどを見る向き」の単位(1 = 視線の端)で持つ
        Vector2 eye, soft, ahead, eyeVel, from, to, lastAim, speed; float jumpAt = -1f, waited, moving, still; bool started, leaps;
        Vector2 hop, hopTo; float hopIn, closeNow, closeVel; float open = 1f, heard = 1f, heardFor, normal = -1f, forced = -1f; bool avertOn, thinking; float avertFor; Vector2 avertTo;

        // ---------------------------------------------------------------- 自動で付ける
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Watch() { SceneManager.sceneLoaded -= Loaded; SceneManager.sceneLoaded += Loaded; }
        static void Loaded(Scene s, LoadSceneMode m) { AttachAll(); }

        /// <summary>場面の LDFace のあるアバターのうち、まだ付いていない物に付ける。</summary>
        public static void AttachAll()
        {
            foreach (var f in FindObjectsOfType<LDFace>()) if (f.GetComponentInParent<LDEyes>() == null && f.GetComponentInChildren<LDEyes>(true) == null) f.gameObject.AddComponent<LDEyes>();
        }

        T Find<T>() where T : Component { var c = GetComponentInChildren<T>(true); return c != null ? c : GetComponentInParent<T>(); }
        void Awake() { face = Find<LDFace>(); motion = Find<OpenekoMotion>(); poses = Find<LDPosePlayer>(); turn = Find<LDFaceTurn>(); }
        void OnDisable() { Free(); started = false; }
        void Free() { if (face == null) return; face.eyesOn = face.artOn = false; face.eyeAddL = face.eyeAddR = Vector2.zero; face.bellPx = face.lightStay = 0f; face.pupilScale = 1f; }

        // 動き出す前の、目の場所と顔の大きさを測る
        void Measure()
        {
            ready = true; var a = face.IrisArt(0); var b = face.IrisArt(1); LDIrisArt.Pair(a, b); if (a != null && b != null && a.width > 0f && b.width > 0f) { iris = (a.width + b.width) * .5f; tall = (a.height + b.height) * .5f; } else { iris = face.gazeLimit * 4f; tall = iris * 1.15f; }
            pivot = motion != null && motion.headPivot != null ? motion.headPivot : face.transform; rest = pivot.InverseTransformPoint(face.EyeMiddle); roll0 = face.eyeL[0].transform.eulerAngles.z; float unit = Mathf.Max(.0001f, Mathf.Abs(pivot.lossyScale.x));
            SpriteRenderer head = null; foreach (var r in GetComponentsInChildren<SpriteRenderer>(true)) if (r.name == "face_base" && r.sprite != null) head = r;
            if (head != null) { var s = head.sprite.bounds.size; faceHigh = s.y * Mathf.Abs(head.transform.lossyScale.y); radius = s.x * .5f * .83f * Mathf.Abs(head.transform.lossyScale.x) / unit; } else { faceHigh = iris * .06f * unit; radius = iris * .03f; }
        }

        // ---------------------------------------------------------------- 計算
        /// <summary>跳ぶ時の進み方(0〜1)。出だしと止まりがなめらかで、真ん中がいちばん速い。</summary>
        public static float Leap(float u) { u = Mathf.Clamp01(u); return u * u * u * (10f + u * (6f * u - 15f)); }
        static float Blend(float dt, float seconds) { return 1f - Mathf.Exp(-dt / Mathf.Max(.001f, seconds)); }
        static float Pick(Vector2 range) { return UnityEngine.Random.Range(Mathf.Min(range.x, range.y), Mathf.Max(range.x, range.y)); }

        /// <summary>まわりの明るさを外から決める(0 暗い・0.5 ふつう・1 明るい)。マイナスで、背景の色から決めるのに戻す。</summary>
        public void SetLight(float level) { forced = level < 0f ? -1f : Mathf.Clamp01(level); }
        [ContextMenu("暗くする(試し)")] void TryDark() { SetLight(0f); }
        [ContextMenu("明るくする(試し)")] void TryBright() { SetLight(1f); }
        [ContextMenu("明るさを元に戻す")] void TryNormal() { SetLight(-1f); }

        // ---------------------------------------------------------------- 毎コマ
        void Update()
        {
            if (face == null || !face.HasEyes || !face.isActiveAndEnabled) return;
            if (!ready) Measure();   // 切ってあっても、動き出す前に測っておく
            if (!use) { if (started || face.eyesOn || face.artOn) Free(); started = false; return; }
            float dt = Time.deltaTime; if (dt <= 0f) return; float self = 1f - Mathf.Clamp01(face.driveWeight), limit = Mathf.Max(.01f, face.gazeLimit);
            // どこを見たいか
            Vector2 look = Vector2.zero; bool seeing = false; Vector2 at = Vector2.zero; var cam = Camera.main;
            if (cam != null && (target != null || face.followMouse)) { at = target != null ? (Vector2)cam.WorldToScreenPoint(target.position) : (Vector2)Input.mousePosition; look = face.Toward(at); seeing = true; }
            Think(dt, self); if (avertOn) { look = avertTo * avertSize; seeing = false; } else if (shy && !thinking && self > .5f) { look = shyTo; seeing = false; }
            Vector2 mood = (saccade ? face.ExpressionGaze : face.ExpressionGazeNow) / limit, more = face.gaze / limit + mood, aim = saccade ? Vector2.ClampMagnitude(look * self + more, 1f) : look * self;
            if (!started) { started = true; lastAim = soft = aim; eye = saccade ? aim : Vector2.ClampMagnitude(aim + more, 1f); leaps = saccade; eyeVel = speed = Vector2.zero; jumpAt = -1f; hopIn = microSeconds; }
            if (leaps != saccade) { leaps = saccade; soft = eye - more; lastAim = aim; speed = ahead = eyeVel = Vector2.zero; jumpAt = -1f; waited = 0f; }   // 再生中に 2 を切り替えた時
            Move(aim, more, dt);
            Hop(dt, self);
            // 頭の傾きの分だけ、見ている向きを戻す。頭が回った分だけ、逆へ
            var g = eye * limit; if (vor) { float r = -Mathf.DeltaAngle(roll0, face.eyeL[0].transform.eulerAngles.z) * self * Mathf.Min(1f, vorGain) * Mathf.Deg2Rad, c = Mathf.Cos(r), s = Mathf.Sin(r); g = new Vector2(c * g.x - s * g.y, s * g.x + c * g.y); g -= Head() * (iris * Mathf.Deg2Rad * vorGain * self * Mathf.Lerp(1f, vorFollow, eye.magnitude)); g = Vector2.ClampMagnitude(g, limit * Mathf.Max(vorMax, eye.magnitude)); }
            face.eyeGaze = g + hop; face.eyeLook = Vector2.ClampMagnitude(eye - mood, 1f);
            // 近い物ほど寄り目
            float want = 0f; if (near && seeing) { Vector2 mid = cam.WorldToScreenPoint(face.EyeMiddle), top = cam.WorldToScreenPoint(face.EyeMiddle + new Vector3(0f, faceHigh, 0f)); want = Mathf.SmoothStep(1f, 0f, (at - mid).magnitude / Mathf.Max(1e-4f, (top - mid).magnitude * nearRange)) * self; }
            closeNow = Mathf.SmoothDamp(closeNow, want, ref closeVel, .09f); float inward = closeNow * nearSize * iris; face.eyeAddL = new Vector2(inward, 0f); face.eyeAddR = new Vector2(-inward, 0f);
            // 閉じる間・瞳孔・光
            face.bellPx = bell ? bellSize * tall : 0f; face.bellBack = bellSeconds; Light(dt, cam); face.artOn = pupil || catchLight; face.pupilScale = pupil ? open : 1f; face.lightStay = catchLight ? catchStay : 0f; face.eyesOn = true;
            if (Status == "" && face.artOn) { var a = face.IrisArt(0); var b = face.IrisArt(1); Status = a == null || b == null ? "黒目の絵を読めないので、瞳孔と光は動きません。" : a.Note != "" ? a.Note : b.Note != "" ? b.Note : " "; }
        }

        // 2 跳ぶ(切ってあれば、なめらかに移る)・3 追う
        void Move(Vector2 aim, Vector2 more, float dt)
        {
            Vector2 step = aim - lastAim; lastAim = aim; bool cut = step.magnitude > Mathf.Max(.06f, pursuitMax * dt * 1.5f); speed = cut ? Vector2.zero : Vector2.Lerp(speed, step / dt, Blend(dt, .04f)); moving = speed.magnitude > .04f ? moving + dt : 0f;
            bool chase = pursuit && moving > .06f && speed.magnitude <= pursuitMax;
            if (!saccade)
            {
                // 前と同じ動き方。動く物を追う間だけ、遅れる分(速さ × なめらかさ)先を目指すので、ちょうど同じ速さで付いていく
                ahead = cut ? Vector2.zero : Vector2.Lerp(ahead, chase ? speed * face.gazeSmooth : Vector2.zero, Blend(dt, .05f));
                soft = Vector2.SmoothDamp(soft, aim + ahead, ref eyeVel, face.gazeSmooth); eye = Vector2.ClampMagnitude(soft + more, 1f); still = !chase && (aim - soft).magnitude < .1f ? still + dt : 0f; return;
            }
            if (jumpAt >= 0f) { Leaping(dt, chase); return; }
            var miss = aim - eye; float slack = chase ? .3f : .1f; waited = miss.magnitude > slack ? waited + dt : 0f;
            if (waited > 0f && waited >= saccadeWait * (chase ? .5f : 1f)) { from = eye; to = aim + (chase ? speed * saccadeSeconds : Vector2.zero); jumpAt = waited = 0f; still = 0f; Leaping(dt, false); return; }
            if (chase) { eye += speed * dt + miss * Blend(dt, .12f); still = 0f; } else { if (miss.magnitude <= slack) eye += miss * Blend(dt, .2f); still += dt; }
            eye = Vector2.ClampMagnitude(eye, 1f);
        }
        void Leaping(float dt, bool chase) { jumpAt += dt; if (chase) to += speed * dt; float u = jumpAt / Mathf.Max(.001f, saccadeSeconds); eye = Vector2.ClampMagnitude(from + (to - from) * Leap(u), 1f); if (u >= 1f) jumpAt = -1f; }

        // 1 見つめている間の小さな跳ね。前の所から、決めた大きさまでの範囲で次の所を選ぶ
        void Hop(float dt, float self)
        {
            float size = microSize * iris; if (!micro || self < .5f) hopTo = Vector2.zero;
            else if (still > .25f && (hopIn -= dt) <= 0f)
            {
                hopIn = microSeconds * UnityEngine.Random.Range(.65f, 1.35f); var was = hopTo; for (int i = 0; i < 12; i++) { float a = UnityEngine.Random.value * Mathf.PI * 2f, r = Mathf.Sqrt(UnityEngine.Random.value) * size * .5f; hopTo = new Vector2(Mathf.Cos(a) * r, Mathf.Sin(a) * r * .7f); if ((hopTo - was).magnitude > size * .45f) break; }
            }
            hop = Vector2.MoveTowards(hop, hopTo, size * dt / .02f);
        }

        // 4 頭が正面からどれだけ回って見えるか(度、右と上が正)。向き別の絵で回る分と、目・口をずらして見せている分
        Vector2 Head()
        {
            Vector2 d = (Vector2)pivot.InverseTransformPoint(face.EyeMiddle) - rest; float r = Mathf.Max(.0001f, radius); var h = new Vector2(Mathf.Asin(Mathf.Clamp(d.x / r, -.8f, .8f)), Mathf.Asin(Mathf.Clamp(d.y / r, -.8f, .8f))) * Mathf.Rad2Deg; return turn != null && turn.isActiveAndEnabled ? h + turn.Shown : h;
        }

        /// <summary>いまのまわりの明るさ(0 暗い・0.5 ふつう・1 明るい)。</summary>
        public float LightLevel() { return LightLevel(Camera.main); }
        float LightLevel(Camera cam)
        {
            float level = brightness; if (forced >= 0f) level = forced; else if (autoLight && !LDStream.Plain)      // 配信用の緑などの背景に替えた時は、明るくなったと見なさない
            {
                float now = Bright(cam != null && cam.clearFlags != CameraClearFlags.SolidColor ? RenderSettings.ambientLight : cam != null ? cam.backgroundColor : new Color(.5f, .5f, .5f, 1f)); if (normal < 0f) normal = now; level = now < normal ? .5f * now / Mathf.Max(.001f, normal) : .5f + .5f * (now - normal) / Mathf.Max(.001f, 1f - normal);
            }
            return level;
        }
        // 6 まわりの明るさに合わせて、少し遅れて瞳孔が変わる
        void Light(float dt, Camera cam)
        {
            float level = LightLevel(cam), want = level < .5f ? Mathf.Lerp(pupilOpen, 1f, level * 2f) : Mathf.Lerp(1f, pupilShut, level * 2f - 1f); if (Mathf.Abs(want - heard) > .003f) { heardFor += dt; if (heardFor >= .18f) heard = want; } else heardFor = 0f;
            open += (heard - open) * Blend(dt, heard < open ? pupilShutSeconds : pupilOpenSeconds); if (Mathf.Abs(heard - open) < .0005f) open = heard;
        }
        static float Bright(Color c) { return Mathf.Clamp01(.3f * c.r + .59f * c.g + .11f * c.b); }

        // 9 考えている間は斜め上を見て、ときどき相手を見る
        void Think(float dt, float self)
        {
            var p = poses != null ? poses.Current : null; bool now = avert && self > .5f && (Thinking || p != null && p.avert);
            if (!now) { thinking = avertOn = false; return; } avertFor -= dt; if (thinking && avertFor > 0f) return;
            avertOn = !thinking || !avertOn; if (!avertOn) { avertFor = Pick(glanceSeconds); thinking = true; return; }
            float side = thinking ? (UnityEngine.Random.value < .7f ? Mathf.Sign(avertTo.x) : -Mathf.Sign(avertTo.x)) : UnityEngine.Random.value < .5f ? -1f : 1f; avertTo = new Vector2(side * UnityEngine.Random.Range(.6f, .8f), UnityEngine.Random.Range(.5f, .75f)).normalized; avertFor = Pick(avertSeconds); thinking = true;
        }
    }
}
