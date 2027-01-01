// 立ち絵の「棒立ち」を動かす: 呼吸・体のゆれ・首かしげ・髪のなびき。
// セットアップ: メニュー「Openeko > Setup Motion」で、自動で必要な入れ物の作成と設定がされる。
// 数字は Inspector で触って、好みに合わせる(Playしたまま変えて試せる。止めたら戻るので、決まった値はメモする)。
using System;
using UnityEngine;

namespace Openeko
{
    [DisallowMultipleComponent]
    public class OpenekoMotion : MonoBehaviour
    {
        [Serializable]
        public class HairItem
        {
            public Transform pivot;                 // 髪の付け根(ここを軸に回る)
            public float ambientDeg = 1.5f;         // 何もしなくても、ゆらゆらする角度
            [Range(0f, 1f)] public float gravityFollow = 0.35f;  // 頭が傾いたとき、髪が下に垂れようとする強さ(0=頭と一緒に傾く)
            public float inertiaGain = 0.04f;       // 頭が動いた時に、遅れて振れる強さ
            public float smoothTime = 0.14f;        // 追いつく遅さ(大きいほど、ふわっと遅れる)
            public float phase = 0f;                // ゆれのタイミングをずらす
            [NonSerialized] public float angle, vel;
        }

        [Header("動かす入れ物")]
        public Transform bodyPivot;
        public Transform headPivot;

        [Header("呼吸")]
        public float breathSeconds = 4.0f;          // 1回の呼吸の長さ
        public float breathLift = 0.012f;           // 体が上下する量(0.01 = 元絵で1px)
        public float breathHeadDeg = 0.3f;          // 呼吸に合わせた頭のうなずき

        [Header("体のゆれ")]
        public float swayDeg = 0.5f;                // 体の左右の傾き
        public float swaySeconds = 6.5f;

        [Header("首かしげ・頭のゆれ")]
        public float headIdleDeg = 1.0f;            // 何もしないときの頭の小さなゆれ
        public float headIdleSeconds = 5.3f;
        public float headTiltSmooth = 0.25f;        // かしげが目標に着く速さ
        [Range(-30f, 30f)] public float tiltTargetDeg = 0f;   // かしげの目標(プラス=左へ傾く)
        public bool randomTilt = true;              // ときどき自動で首をかしげる
        public Vector2 randomTiltInterval = new Vector2(6f, 14f);
        public float randomTiltDeg = 5f;
        public float randomTiltHold = 1.8f;         // かしげたままでいる秒数
        public float tiltKeyDeg = 8f;               // テストキーでかしげる角度
        public float tiltKeyHold = 2.5f;            // テストキーでかしげたままでいる秒数(0=戻すまで)
        public bool tiltKeys = true;                // Zキー=左へかしげる / Xキー=右へかしげる / Cキー=戻す

        [Header("首かしげの連動(首・頭の位置・体・肩)")]
        public OpenekoNeck neck;                    // 首の重み(メニュー Openeko > Add Neck Link で自動設定)
        public OpenekoSoftBody softBody;            // 体の網(肩を持ち上げるのに使う。自動設定)
        [Range(0f, 1f)] public float neckBendRatio = 0.5f;     // 頭の傾きのうち、首の上端が受け持つ割合(0=首は曲がらない)
        [Range(0f, 1f)] public float headRecenter = 0.6f;      // 頭が横へ逃げた分を、体の真上へ戻す割合
        [Range(0f, 1f)] public float neckLean = 0.6f;          // 首が頭と同じ向きに傾いたまま残る割合(0=まっすぐ戻す / 1=戻さない)
        public float bodyLeanRatio = 0.1f;          // 体が、頭と反対へ傾く割合
        public float shoulderLift = -0.004f;        // 肩の上がり方(1度あたり)。マイナス=傾けた側と反対の肩が上がる / プラス=傾けた側の肩が上がる / 0で無効

        [Serializable]
        public class NodPart
        {
            public Transform part;                  // 動かす部品(目・眉・口・前髪など)
            public float follow = 1f;               // 1=顔の中身と同じだけ下がる / 0=動かない / マイナス=逆に上がる
            public float lag = 0f;                  // 顔より遅れて動き出す秒数(髪などの「遅れてついてくる」感じ。0=同時)
            [NonSerialized] public Vector3 applied;
        }

        [Header("頷き(Nod): 顔の中身(目・眉・口)を輪郭より下へずらして、うつむいた感じを出す")]
        public float nodFaceDrop = 0.10f;           // 目・眉・口が下がる量(0.01 = 元絵で1px)。大きいほど深く頷く
        public OpenekoChin chin;                    // あごの重み(メニュー Openeko > Add Chin で自動設定)
        public float nodChinDrop = 0.06f;           // 頷くとき、あごが下がる量(上は動かず、あごほど下がる)
        public NodPart[] nodParts;                  // 動かす部品の一覧(メニュー Openeko > Setup Nod で自動設定)
        public float nodHeadDrop = 0.012f;          // 頭全体が下がる量(小さめでよい)
        public float nodHeadSquash = 0f;            // 頭を縦に縮める量(0で無効。潰れて見えるので基本は0)
        [HideInInspector] public bool smoothNod;  // LD は出入りで速度をゼロにする。旧シーンは元の波形。
        public float nodSeconds = 0.5f;             // 1回の頷きにかかる秒数
        [Range(0f, 1f)] public float nodBodyFollow = 0.35f;   // 体が一緒に下がる割合
        public bool nodKeys = true;                 // Nキー=1回、Mキー=2回(テスト用)

        [Header("髪")]
        public HairItem[] hair;

        Vector3 bodyBasePos, headBasePos;
        Quaternion bodyBaseRot, headBaseRot;
        float tiltCurrent, tiltVel;
        float nextTiltAt, releaseTiltAt, tiltReleaseAt = -1f;
        float autoTilt;
        float prevHeadZ;
        float headAngVel;
        float prevBodyY;
        bool ready;
        Vector3 headBaseScale = Vector3.one, bodyBaseScale = Vector3.one; bool stretched;
        float nodStart = -100f, nodStrength = 1f;
        int nodTimes = 0;
        float prevHeadNodY;
        Vector2 faceOffset = new Vector2(0f, 1.2f);   // 頭の支点から、顔の中心まで

        void Start()
        {
            if (bodyPivot != null) { bodyBasePos = bodyPivot.localPosition; bodyBaseRot = bodyPivot.localRotation; bodyBaseScale = bodyPivot.localScale; prevBodyY = bodyBasePos.y; }
            if (headPivot != null) { headBasePos = headPivot.localPosition; headBaseRot = headPivot.localRotation; prevHeadZ = 0f; headBaseScale = headPivot.localScale; var f = headPivot.Find("Face"); if (f != null) faceOffset = new Vector2(f.localPosition.x, f.localPosition.y); }
            nextTiltAt = Time.time + UnityEngine.Random.Range(randomTiltInterval.x, randomTiltInterval.y);
            ready = true;
        }

        // カメラや録画した演技が、ふだんの動きの上に足す分(LDFaceDrive が毎コマ入れる。全部 0 なら今までと同じ)
        [NonSerialized] public float driveTilt;     // 首かしげ(度、プラス=左)
        [NonSerialized] public float driveSway;     // 体の傾き(度、プラス=左)
        [NonSerialized] public float driveNod;      // うつむき(1=頷きのいちばん下、マイナス=上を向く)
        [NonSerialized] public float driveCalm;     // 1 で、自分で勝手にする頭のゆれと首かしげを止める

        [NonSerialized] public float driveLift;     // 肩の上がり下がり(足元から肩までの高さが 1)。足元は動かず、上ほど動く
        [NonSerialized] public float driveTurnSpeed; // 顔を左右へ振る速さ(度/秒、右が正)。髪が遅れて振れる

        // 生きて見える動き(LDLively が毎コマ入れる。live が 0 なら今までの正弦波)
        [NonSerialized] public float live, liveSway, liveIdle;   // くり返さない体の揺れ・頭の揺れ(度)
        // 足をつけたまま息をし、揺れる(LDLively が毎コマ入れる。liveFeet が false なら今までの、体ごとの上下と、腰を中心にした揺れ)
        [NonSerialized] public bool liveFeet; [NonSerialized] public float liveBreath, liveRise = 1f, liveLean = 1f;   // 息(-1〜1)・肩が上がる大きさ・揺れの強さ
        [NonSerialized] public Vector2 liveFoot; [NonSerialized] public float liveTall = 1f;                              // 足元の場所(bodyPivot から見た座標)・足元から肩までの高さ
        /// <summary>いまの息(-1 = 吐ききった、1 = 吸いきった)。腕と胸も、これに合わせる</summary>
        public float Breath { get { return liveFeet ? liveBreath : Mathf.Sin(Time.time * Mathf.PI * 2f / Mathf.Max(0.1f, breathSeconds)); } }
        [NonSerialized] public float liveVelY;                    // 跳ねている時の、体の上下の速さ(髪が遅れて振れる)

        // 外から呼べる: 首をかしげる(度数, 秒数 0 なら戻すまで保持)
        public void SetTilt(float deg) { tiltTargetDeg = deg; tiltReleaseAt = -1f; }

        // 外から呼べる: 首をかしげる(度数: プラス=左 / マイナス=右, 保持する秒数: 過ぎたら自動で戻る。0なら戻すまで保持)
        public void Tilt(float deg, float holdSeconds = 2.5f)
        {
            tiltTargetDeg = deg;
            tiltReleaseAt = holdSeconds > 0f ? Time.time + holdSeconds : -1f;
        }

        // 外から呼べる: 頷く(強さ 1=ふつう, 回数)
        public void Nod(float strength = 1f, int times = 1)
        {
            nodStart = Time.time; nodStrength = Mathf.Max(0f, strength); nodTimes = Mathf.Max(1, times);
        }

        // 頷きの波形(0〜1)。下がるのは速く、戻るのはゆっくり。
        float NodCurve(float t)
        {
            if (nodTimes <= 0) return 0f;
            float e = (t - nodStart) / Mathf.Max(0.05f, nodSeconds);
            if (e < 0f || e >= nodTimes) return 0f;
            int idx = Mathf.FloorToInt(e);
            float f = e - idx;
            float f2 = f < 0.4f ? (f / 0.4f) * 0.5f : 0.5f + ((f - 0.4f) / 0.6f) * 0.5f;
            float amp = 1f - 0.15f * idx;           // 2回目以降は少し浅く
            if (smoothNod) return Mathf.SmoothStep(0f, 1f, 1f - Mathf.Abs(2f * f2 - 1f)) * Mathf.Max(0f, amp);
            return Mathf.Sin(f2 * Mathf.PI) * amp;
        }

        void LateUpdate()
        {
            if (!ready) return;
            float dt = Mathf.Max(Time.deltaTime, 0.0001f);
            float t = Time.time;
            float TwoPi = Mathf.PI * 2f;

            if (tiltKeys)
            {
                if (Input.GetKeyDown(KeyCode.Z)) Tilt(tiltKeyDeg, tiltKeyHold);
                if (Input.GetKeyDown(KeyCode.X)) Tilt(-tiltKeyDeg, tiltKeyHold);
                if (Input.GetKeyDown(KeyCode.C)) SetTilt(0f);
            }
            if (tiltReleaseAt > 0f && t >= tiltReleaseAt) { tiltTargetDeg = 0f; tiltReleaseAt = -1f; }
            if (nodKeys)
            {
                if (Input.GetKeyDown(KeyCode.N)) Nod(1f, 1);
                if (Input.GetKeyDown(KeyCode.M)) Nod(1f, 2);
            }
            float nodC = NodCurve(t) * nodStrength + driveNod;
            float headNodY = -nodHeadDrop * nodC;

            // 呼吸と体のゆれ
            float breath = Breath;
            float bodyY = bodyBasePos.y + breath * breathLift * (liveFeet ? liveRise : 1f) + headNodY * nodBodyFollow + driveLift * liveTall;
            if (bodyPivot != null)
            {
                bodyPivot.localPosition = new Vector3(bodyBasePos.x, bodyY, bodyBasePos.z);
                float sway = (live > 0f ? liveSway : Mathf.Sin(t * TwoPi / Mathf.Max(0.1f, swaySeconds)) * swayDeg) - tiltCurrent * bodyLeanRatio + driveSway;
                if (liveFeet)
                {
                    // 足元の点を動かさずに、そこから傾け、そこから上へ伸びる(上ほど大きく動く。肩で breathLift * liveRise)
                    float tall = 1f + breath * breathLift * liveRise / Mathf.Max(0.1f, liveTall) + driveLift;
                    bodyPivot.localRotation = bodyBaseRot * Quaternion.Euler(0f, 0f, sway * liveLean);
                    Vector2 f0 = bodyBaseRot * liveFoot, f1 = bodyPivot.localRotation * new Vector2(liveFoot.x, liveFoot.y * tall);
                    bodyPivot.localPosition = new Vector3(bodyBasePos.x + f0.x - f1.x, bodyBasePos.y + f0.y - f1.y + headNodY * nodBodyFollow, bodyBasePos.z);
                    bodyPivot.localScale = new Vector3(bodyBaseScale.x, bodyBaseScale.y * tall, bodyBaseScale.z); stretched = true;
                }
                else
                {
                    bodyPivot.localRotation = bodyBaseRot * Quaternion.Euler(0f, 0f, sway);
                    if (stretched) { bodyPivot.localScale = bodyBaseScale; stretched = false; }
                }
            }

            // ときどき首をかしげる
            if (randomTilt && driveCalm < 0.5f)
            {
                if (t >= nextTiltAt)
                {
                    autoTilt = randomTiltDeg * (UnityEngine.Random.value < 0.5f ? -1f : 1f);
                    releaseTiltAt = t + randomTiltHold;
                    nextTiltAt = releaseTiltAt + UnityEngine.Random.Range(randomTiltInterval.x, randomTiltInterval.y);
                }
                if (autoTilt != 0f && t >= releaseTiltAt) autoTilt = 0f;
            }
            else autoTilt = 0f;

            // 頭
            if (headPivot != null)
            {
                float idle = (live > 0f ? liveIdle : Mathf.Sin(t * TwoPi / Mathf.Max(0.1f, headIdleSeconds)) * headIdleDeg) * (1f - driveCalm);
                tiltCurrent = Mathf.SmoothDamp(tiltCurrent, tiltTargetDeg + autoTilt, ref tiltVel, headTiltSmooth);
                float nod = breath * breathHeadDeg;
                float tilt = tiltCurrent + driveTilt;
                float z = tilt + idle + nod;
                headPivot.localRotation = headBaseRot * Quaternion.Euler(0f, 0f, z);
                // 首かしげの連動: 首の上端が曲がり、頭が横へ逃げた分を体の真上へ戻す
                Vector2 T = new Vector2(headBasePos.x, headBasePos.y);
                float phi = tilt * neckBendRatio;
                Vector2 Tp = T;
                if (neck != null && neck.basePoint != null)
                {
                    Vector3 b3 = headPivot.parent != null ? headPivot.parent.InverseTransformPoint(neck.basePoint.position) : neck.basePoint.position;
                    Vector2 B = new Vector2(b3.x, b3.y);
                    Tp = B + (Vector2)(Quaternion.Euler(0f, 0f, phi) * (T - B));
                }
                Vector2 c0 = T + faceOffset;
                Vector2 c1 = Tp + (Vector2)(Quaternion.Euler(0f, 0f, z) * faceOffset);
                float sx = -(c1.x - c0.x) * headRecenter;
                if (neck != null && neck.basePoint != null)
                {
                    // 頭を戻すとき、首の上端が「頭と反対向き」へ行かないよう、戻す量に上限をつける
                    float dxN = Tp.x - T.x;
                    float maxBack = Mathf.Abs(dxN) * (1f - neckLean);
                    sx = dxN < 0f ? Mathf.Clamp(sx, 0f, maxBack) : Mathf.Clamp(sx, -maxBack, 0f);
                }
                headPivot.localPosition = new Vector3(Tp.x + sx, Tp.y + headNodY, headBasePos.z);
                if (neck != null)
                {
                    neck.bendDeg = phi; neck.shift = new Vector2(sx, headNodY);
                    neck.headDeg = z; neck.headPos = new Vector2(Tp.x + sx, Tp.y + headNodY); neck.headRestY = T.y;
                }
                if (softBody != null)
                {
                    softBody.liftL = tilt * shoulderLift;
                    softBody.liftR = -tilt * shoulderLift;
                }
                headPivot.localScale = new Vector3(headBaseScale.x * (1f + nodHeadSquash * 0.5f * nodC),
                                                   headBaseScale.y * (1f - nodHeadSquash * nodC), headBaseScale.z);
                headAngVel = (z - prevHeadZ) / dt;
                prevHeadZ = z;
            }
            float bodyVelY = (bodyY - prevBodyY) / dt;
            prevBodyY = bodyY;
            // 顔の中身を、輪郭に対して下へずらす(Live2Dの「角度Y」と同じ考え方)
            if (nodParts != null)
            {
                for (int i = 0; i < nodParts.Length; i++)
                {
                    var np = nodParts[i];
                    if (np == null || np.part == null) continue;
                    float c = np.lag > 0.0001f ? NodCurve(t - np.lag) * nodStrength + driveNod : nodC;    // 遅れ付きの頷き
                    var want = new Vector3(0f, -nodFaceDrop * c * np.follow, 0f);
                    np.part.localPosition += want - np.applied;      // 差分だけ動かす(他のスクリプトの動きを邪魔しない)
                    np.applied = want;
                }
            }
            if (chin != null) chin.drop = nodChinDrop * nodC;
            float headVelY = (headNodY - prevHeadNodY) / dt;
            prevHeadNodY = headNodY;

            // 髪: 頭の動きに遅れてなびく + 重力で下に垂れる + 何もしなくてもゆらゆら
            if (hair != null)
            {
                for (int i = 0; i < hair.Length; i++)
                {
                    var h = hair[i];
                    if (h == null || h.pivot == null) continue;
                    float ambient = Mathf.Sin(t * 1.7f + h.phase) * h.ambientDeg
                                  + Mathf.Sin(t * 0.9f + h.phase * 1.7f) * h.ambientDeg * 0.5f;
                    float target = -(headAngVel + driveTurnSpeed) * h.inertiaGain - prevHeadZ * h.gravityFollow
                                   - (bodyVelY + headVelY + liveVelY) * 20f * h.inertiaGain + ambient;
                    h.angle = Mathf.SmoothDamp(h.angle, target, ref h.vel, Mathf.Max(0.01f, h.smoothTime));
                    h.pivot.localRotation = Quaternion.Euler(0f, 0f, h.angle);
                }
            }
        }
    }
}
