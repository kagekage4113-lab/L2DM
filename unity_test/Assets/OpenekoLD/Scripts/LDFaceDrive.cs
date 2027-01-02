// カメラで読んだ顔と、録画した演技を、キャラの今の動き(呼吸・姿勢・ダンス・表情)の上に重ねる。
//   使い方: アバター(Avatar_LD)に付けるだけ(メニュー LD > 18)。値は LDCameraLink(カメラ)と LDActor(録画)が Camera・Acting に入れる。
//   どのキャラも同じ決まりで動く。使える部品を自分で探し、無い所は弱めるか動かさない(Status に出す):
//     首の傾き … 全身リグ(LDRigPlayer)が動いていれば首・背骨をしならせる。無ければ頭の入れ物を回す(角度は小さめで止める)
//     左右の向き … 向き別の絵(LDFaceTurn)があればその角度まで。無ければ「少し横を向く」(OpenekoHeadTurn)まで
//     上下の向き … 向き別の絵が無ければ、うなずきと同じ動き
//     目・眉・口・視線 … LDFace と OpenekoLipSync。前の作りのキャラ(OpenekoBlink・OpenekoGaze)でも動く
//     体 … 左右の傾きと、肩の上がり下がり(bodyY。カメラは送らない)。体のひねりと前後の傾きは、正面の絵1枚では作れないので動かさない
//   値を入れていない時(強さ 0)は、何も変えない。
// 実行順 -50: 表情・口・解き(150)・体の動き(LateUpdate)より先に、今コマの値を渡す。
using System;
using UnityEngine;
using OpenekoLD;

namespace Openeko
{
    [DefaultExecutionOrder(-50)]
    [DisallowMultipleComponent]
    public sealed class LDFaceDrive : MonoBehaviour
    {
        [LDLabel("使う(切ると、カメラも演技も止まる)")] public bool use = true;

        [Header("動きの大きさ(1 で、顔の角度のまま)")]
        [LDLabel("首の傾きの大きさ", 0f, 2f)] public float rollGain = .8f;
        [LDLabel("左右の向きの大きさ", 0f, 2f)] public float yawGain = 1f;
        [LDLabel("上下の向きの大きさ", 0f, 2f)] public float pitchGain = 1f;
        [LDLabel("体の傾きの大きさ", 0f, 2f)] public float bodyGain = 1f;
        [Tooltip("息と同じように、足元は動かさずに上ほど動きます。足元から肩までの高さが 1 です。カメラでは動きません(言葉で足した動きの bodyY)。")]
        [LDLabel("肩が上がり下がりする大きさ", 0f, .05f)] public float liftSize = .018f;
        [LDLabel("視線の大きさ", 0f, 2f)] public float gazeGain = 1f;
        [LDLabel("眉の動きの大きさ(px)", 0f, 20f)] public float browPixels = 7f;
        [LDLabel("口の開きの大きさ", 0f, 3f)] public float mouthGain = 1.4f;

        [Header("止める所(大きくすると、絵のつなぎ目が見えることがあります)")]
        [LDLabel("首の傾きの上限(度) 全身リグがある時", 0f, 22f)] public float rollMaxRig = 18f;
        [LDLabel("首の傾きの上限(度) 全身リグが無い時", 0f, 22f)] public float rollMax = 9f;
        [LDLabel("体の傾きの上限(度) 全身リグがある時", 0f, 12f)] public float leanMaxRig = 8f;
        [LDLabel("体の傾きの上限(度) 全身リグが無い時", 0f, 12f)] public float leanMax = 3f;
        [Tooltip("向き別の絵が無いキャラで、自分の顔をこの角度まで向けた時に、キャラの「少し横を向く」がいっぱいになります。")]
        [LDLabel("横向きの絵が無い時、いっぱいになる角度(度)", 5f, 45f)] public float yawFull = 25f;
        [LDLabel("うつむきがいっぱいになる角度(度)", 5f, 45f)] public float pitchFull = 20f;
        [LDLabel("上を向く時の上限(うつむきを1とした割合)", 0f, 1f)] public float lookUpMax = .5f;

        [Header("笑った口のちらつき止め")]
        [LDLabel("笑った口にする所(口の形)", 0f, 1f)] public float smileOn = .45f;
        [Tooltip("「笑った口にする所」より小さくします。間が広いほど、切り替わりにくくなります。")]
        [LDLabel("元の口に戻す所(口の形)", 0f, 1f)] public float smileOff = .28f;

        [Header("なめらかさ")]
        [Tooltip("カメラの値は1秒に30回ほど届きます。その間をつなぐ時間です。長くするとなめらかになり、遅れて動きます。")]
        [LDLabel("カメラの値に追いつく時間(秒)", 0f, .3f)] public float follow = .035f;
        [Tooltip("体は頭より重いので、少し遅れて付いてくるようにしています。")]
        [LDLabel("体が追いつく時間(秒)", 0f, .5f)] public float bodyFollow = .12f;
        [LDLabel("顔を見失った時に、ふだんへ戻る時間(秒)", .05f, 2f)] public float letGo = .35f;

        /// <summary>カメラの値(LDFaceValues の並び)と、届いているか。LDCameraLink が入れる。</summary>
        [NonSerialized] public readonly float[] Camera = LDFaceValues.New(); [NonSerialized] public bool cameraOn;
        /// <summary>録画した演技の値と強さ。LDActor が毎コマ入れる。</summary>
        [NonSerialized] public readonly float[] Acting = LDFaceValues.New(); [NonSerialized] public float actingWeight;
        /// <summary>演技が動かしている数字の種類(LDWordMotion.Head など)。使っていない種類は、まばたき・口パク・マウスを追う目をそのまま続ける。</summary>
        [NonSerialized] public int actingUses = LDWordMotion.All;
        /// <summary>なめらかにした後の、カメラだけの値(録画に使う)。</summary>
        public float[] CameraNow { get { return cam; } }
        /// <summary>カメラの強さ(0〜1)。</summary>
        public float CameraWeight { get { return camW; } }
        /// <summary>見ている方へ頭が追う分(度。右・上・左かしげが正。LDLively が毎コマ入れる)。目・口・体の揺れは変えない。</summary>
        [NonSerialized] public float addYaw, addPitch, addRoll;
        /// <summary>まぶしい・眠いなどで頭が動く分(度。向きは上と同じ。LDReact が毎コマ入れる)。</summary>
        [NonSerialized] public float feelYaw, feelPitch, feelRoll;
        /// <summary>喋る声に合わせて頭が動く分(度。向きは上と同じ。LDSpeak が毎コマ入れる)。</summary>
        [NonSerialized] public float talkYaw, talkPitch, talkRoll;
        /// <summary>カメラと演技で動かしている強さ(0〜1)。</summary>
        public float Weight { get; private set; }
        /// <summary>カメラと演技を重ねた、今コマの値。</summary>
        public float[] Now { get { return now; } }
        /// <summary>このキャラで動かない所・弱めている所(日本語)。</summary>
        public string Status { get; private set; } = "";

        readonly float[] cam = LDFaceValues.New(), now = LDFaceValues.New(); float camW; string vowel = ""; bool given, smiling, acted; float browA, lookW, mouthW, blinkW;
        OpenekoMotion motion; OpenekoHeadTurn turn; LDFaceTurn faceTurn; LDFace face; OpenekoLipSync lip; OpenekoBlink blink; OpenekoGaze gaze; LDRigPlayer rig; Transform browL, browR;

        void Awake() { Find(); }

        /// <summary>使える部品を探し直す(部品を付け外しした時に)。</summary>
        public void Find()
        {
            motion = GetComponentInChildren<OpenekoMotion>(true); face = GetComponentInChildren<LDFace>(true); faceTurn = GetComponentInChildren<LDFaceTurn>(true); rig = GetComponentInChildren<LDRigPlayer>(true);
            lip = GetComponentInChildren<OpenekoLipSync>(true); blink = GetComponentInChildren<OpenekoBlink>(true); gaze = GetComponentInChildren<OpenekoGaze>(true);
            bool art = faceTurn != null && faceTurn.enabled && faceTurn.json != null;
            LDHeadWiring.Ensure(motion, face, !art);                            // うつむき・横向きの部品の一覧が場面に無ければ、いま作る
            turn = GetComponentInChildren<OpenekoHeadTurn>(true);
            var e = GetComponentInChildren<OpenekoEmotion>(true); browL = face == null && e != null && e.browL != null ? e.browL.transform : null; browR = face == null && e != null && e.browR != null ? e.browR.transform : null;
        }

        bool Art { get { return faceTurn != null && faceTurn.isActiveAndEnabled && faceTurn.use; } }
        bool Rig { get { return rig != null && rig.Running; } }

        void Update()
        {
            if (!use) addYaw = addPitch = addRoll = feelYaw = feelPitch = feelRoll = talkYaw = talkPitch = talkRoll = 0f;      // 切った時に、頭が傾いたまま残らないように
            float dt = Time.deltaTime; bool live = use && cameraOn;
            // カメラ: 届いた値へ追いつく。閉じた目だけは、まばたきが浅くならないようにすぐ閉じる
            float k = follow > .001f ? 1f - Mathf.Exp(-dt / follow) : 1f, kb = bodyFollow > .001f ? 1f - Mathf.Exp(-dt / bodyFollow) : 1f;
            for (int i = 0; i < LDFaceValues.Count; i++) if (live) { float x = LDFaceValues.Clean(i, Camera[i]); cam[i] += (x - cam[i]) * (i >= LDFaceValues.BodyX && i <= LDFaceValues.BodyZ ? kb : k); if ((i == LDFaceValues.EyeL || i == LDFaceValues.EyeR) && x <= .02f) cam[i] = 0f; }
            camW = Mathf.MoveTowards(camW, live ? 1f : 0f, dt / Mathf.Max(.05f, live ? .2f : letGo)); if (camW <= 0f && !live) LDFaceValues.Reset(cam);
            LDFaceValues.Reset(now); float a = use ? Mathf.Clamp01(actingWeight) : 0f, w = Ease(camW);
            LDFaceValues.Layer(now, Acting, a); LDFaceValues.Layer(now, cam, w);
            if (a > 0f || acted) given = true; acted = a > 0f; lookW = Over(a, w, LDWordMotion.Gaze); mouthW = Over(a, w, LDWordMotion.Mouth); blinkW = Over(a, w, LDWordMotion.Lids); if ((actingUses & LDWordMotion.Head) == 0) a = 0f;
            float all = 1f - (1f - a) * (1f - w); Weight = all; bool extra = use && (addYaw != 0f || addPitch != 0f || addRoll != 0f || feelYaw != 0f || feelPitch != 0f || feelRoll != 0f || talkYaw != 0f || talkPitch != 0f || talkRoll != 0f); if (all <= 0f && !given && !extra) { Say(); return; }
            Give(now, all); given = all > 0f || extra; Say();
        }
        float Over(float a, float w, int kind) { return 1f - (1f - ((actingUses & kind) != 0 ? a : 0f)) * (1f - w); }
        static float Ease(float t) { return t * t * (3f - 2f * t); }
        void OnDisable() { cameraOn = false; actingWeight = camW = addYaw = addPitch = addRoll = feelYaw = feelPitch = feelRoll = talkYaw = talkPitch = talkRoll = Weight = 0f; LDFaceValues.Reset(now); LDFaceValues.Reset(cam); lookW = mouthW = blinkW = 0f; acted = false; Give(now, 0f); given = false; }

        // 1つにした値を、キャラの部品へ渡す。w: 自分で勝手にする動き(首かしげ・まばたき・マウスを追う目)を止める強さ
        void Give(float[] v, float w)
        {
            float roll = v[LDFaceValues.AngleZ] * rollGain + addRoll + feelRoll + talkRoll, lean = v[LDFaceValues.BodyZ] * bodyGain, yaw = v[LDFaceValues.AngleX] * yawGain + addYaw + feelYaw + talkYaw, pitch = v[LDFaceValues.AngleY] * pitchGain + addPitch + feelPitch + talkPitch; bool r = Rig, art = Art;
            if (rig != null && rig.solver != null) { rig.solver.driveHead = r ? -Soft(roll, rollMaxRig) : 0f; rig.solver.driveLean = r ? -Soft(lean, leanMaxRig) : 0f; rig.solver.driveWeight = r ? w : 0f; rig.solver.driveHeadWeight = r ? (addRoll + feelRoll + talkRoll != 0f ? 1f : w) : 0f; }   // 解きは右へ傾くのが正
            Vector2 up = art ? faceTurn.RangeY : Vector2.zero; bool artY = up.y - up.x > 0f;
            if (motion != null)
            {
                motion.driveTilt = r ? 0f : Soft(roll, rollMax); motion.driveSway = r ? 0f : Soft(lean, leanMax); motion.driveCalm = w; motion.driveLift = Soft(v[LDFaceValues.BodyY] * bodyGain / 10f, 1.5f) * liftSize;
                motion.driveNod = artY ? 0f : pitch < 0f ? Soft(-pitch / pitchFull, 1f) : -Soft(pitch / pitchFull, lookUpMax);
            }
            if (faceTurn != null) { float far = art ? (yaw < 0f ? -faceTurn.RangeX.x : faceTurn.RangeX.y) : 0f; faceTurn.driveX = Soft(yaw, Mathf.Min(far, faceTurn.limitX)); faceTurn.driveY = artY ? pitch : 0f; }
            if (turn != null) turn.drive = art ? 0f : Soft(yaw / yawFull, 1f);

            float open = Mathf.Clamp01(v[LDFaceValues.MouthOpen] * mouthGain), form = v[LDFaceValues.MouthForm]; vowel = LDFaceValues.Vowel(open, form, vowel);
            float px = Mathf.Clamp(v[LDFaceValues.BrowY], -1f, 1f) * browPixels; var look = Vector2.ClampMagnitude(new Vector2(v[LDFaceValues.GazeX], v[LDFaceValues.GazeY]) * gazeGain, 1f);
            if (face != null)
            {
                face.driveWeight = lookW; face.driveMouth = mouthW; face.driveBlink = blinkW; face.driveOpenL = v[LDFaceValues.EyeL]; face.driveOpenR = v[LDFaceValues.EyeR]; face.driveGaze = look; face.driveBrow = px; face.driveSmile = v[LDFaceValues.EyeSmile];
                face.driveVowel = vowel; smiling = mouthW > 0f && form > (smiling ? Mathf.Min(smileOff, smileOn) : smileOn); face.driveSmileMouth = smiling;
            }
            if (lip != null) { lip.driveWeight = mouthW; lip.driveOpen = open; lip.driveVowel = vowel; }
            if (blink != null) { blink.driveWeight = blinkW; blink.driveOpenL = v[LDFaceValues.EyeL]; blink.driveOpenR = v[LDFaceValues.EyeR]; }
            if (gaze != null) { gaze.driveWeight = lookW; gaze.driveGaze = look; gaze.driveFace = turn != null ? Vector2.zero : new Vector2(Soft(yaw / yawFull, 1f), 0f); }   // 横を向く部品が無い前の作りでは、視線に付いてくる顔の動きを使う
            if (browL != null && browR != null) { float y = px * .01f; var d = new Vector3(0f, y - browA, 0f); browL.localPosition += d; browR.localPosition += d; browA = y; }
        }

        /// <summary>上限の手前から少しずつ効きを弱めて、上限で止める(急に止まって見えないように)。</summary>
        static float Soft(float x, float max) { return max <= 0f ? 0f : max * (float)Math.Tanh(x / max); }

        int said = -1;
        void Say()
        {
            bool art = Art; int key = (Rig ? 1 : 0) + (art ? 2 : 0) + (turn != null ? 4 : 0) + (motion != null ? 8 : 0) + (rig != null ? 16 : 0); if (key == said) return; said = key;
            string s = ""; if (motion == null) s += "体と頭を動かす部品(OpenekoMotion)がありません。";
            if (!art) s += turn != null || gaze != null ? "横向きの絵が無いので、顔の向きは少しだけです。" : "横を向く部品が無いので、顔の向きは動きません。";
            if (!Rig) s += "全身リグが無いので、首と体の傾きは小さめで止めます。"; Status = s;
        }
    }
}
