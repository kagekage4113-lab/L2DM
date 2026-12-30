// 視線: 黒目を白目の中で動かす。外から SetGaze(x, y) で向きを指定する(-1〜1。x=右が+, y=上が+)。
// 何も指定しなくても、ときどき小さく目が泳ぐ(視線のゆらぎ)。
using System;
using System.Collections;
using UnityEngine;

namespace Openeko
{
    [DisallowMultipleComponent]
    public class OpenekoGaze : MonoBehaviour
    {
        [Header("黒目(左右)")]
        public Transform irisL;
        public Transform irisR;

        [Header("動く範囲(ワールド単位。0.01 = 元絵で1px。目いっぱい寄せたときの量)")]
        public float maxX = 0.04f;
        public float maxY = 0.025f;
        [Tooltip("ONなら、外側(耳側)と内側(鼻側)で別の量にする。OFFなら上の maxX だけ(昔の動き)")]
        public bool 外と内で分ける = true;
        public float 外側へ = 0.20f;                // 目じりのほうへ動かせる量(黒目は元から鼻側に寄っているので、外側に余裕がある)
        public float 内側へ = 0.07f;                // 鼻のほうへ動かせる量
        public float 上下 = 0.04f;                  // 上下の量(外と内で分けるときだけ使う。まぶたで切られるので控えめ)

        [Header("動きかた")]
        public float smoothTime = 0.06f;            // 小さいほど素早く視線が動く

        [Header("視線の向き(Playしたまま触れる / コードからは SetGaze)")]
        [Range(-1f, 1f)] public float gazeX = 0f;
        [Range(-1f, 1f)] public float gazeY = 0f;

        [Header("視線のゆらぎ(何もしていないとき、小さく目が泳ぐ)")]
        public bool idleDrift = true;
        public Vector2 driftInterval = new Vector2(1.2f, 3.8f);
        [Range(0f, 1f)] public float driftAmount = 0.35f;

        [Header("目で追う(マウスや、シーンの物)")]
        public bool followMouse = false;            // マウスの位置を目で追う(Lキーで切り替え)
        public bool followTarget = false;           // 下の「追う物」を目で追う
        public Transform lookTarget;                // 追う物(コメント欄の位置に置いた空のオブジェクトなど)
        public Transform headRef;                   // 視線の中心にする所(空なら OpenekoMotion の頭)
        public float followRange = 0.35f;           // 画面の高さの何割ぶん離れたら、目いっぱい寄せるか
        public bool followKey = true;               // Lキーでマウス追従のオン・オフ

        [Serializable]
        public class FacePart
        {
            public Transform part;                  // 視線に合わせて動かす部品(目・眉・口・前髪など)
            public float follow = 1f;               // 1=顔の中身と同じだけ / 0=動かない / マイナス=逆向き
            [NonSerialized] public Vector3 applied;
            [NonSerialized] public float scaleApplied = 1f;
        }

        [Header("視線に顔がついていく(黒目より少し遅れて、顔の中身が同じ向きへずれる)")]
        public bool faceFollow = true;
        public float faceShiftX = 0.07f;            // 横を向いたとき、顔の中身がずれる量(0.01 = 元絵で1px)
        public float faceShiftY = 0.035f;           // 上下を見たとき、顔の中身がずれる量
        public float faceSmooth = 0.16f;            // 顔がついていく遅さ(大きいほど、黒目に遅れる)
        public bool turnLook = true;                // 擬似的に顔を向ける(向いた側を大きく、反対側を細く)
        public float turnStrength = 0.12f;          // 奥行きの強さ(0=なし。0.1〜0.2くらい。違和感があれば下げる)
        public float turnCenterX = 0f;              // 顔の中心の横位置(Faceの中の座標)
        public float turnReach = 1.0f;              // 中心から何ユニット離れたら最大に効かせるか
        public FacePart[] faceParts;                // 動かす部品の一覧(メニュー Openeko > Add Gaze Follow で自動設定)

        // カメラや録画した演技の分(LDFaceDrive が毎コマ入れる。強さ 0 なら今までと同じ)
        [NonSerialized] public float driveWeight;
        [NonSerialized] public Vector2 driveGaze, driveFace;   // 黒目の向き・顔の向き(-1〜1)

        Vector2 faceCur, faceVel;
        public Vector2 FaceGaze { get { return faceCur; } }   // 顔がついていく向き(-1〜1。ゆらぎは含まない)。OpenekoHeadTurn が使う
        Camera cam;
        Vector3 baseL, baseR;
        Vector2 cur, vel;
        Vector2 drift;
        float nextDrift;
        bool ready;

        public void SetGaze(float x, float y) { gazeX = Mathf.Clamp(x, -1f, 1f); gazeY = Mathf.Clamp(y, -1f, 1f); }

        // Pythonから来る gaze_target の文字列(left/right/up/down/camera など)に対応する簡易版
        public void SetGazeByName(string name)
        {
            switch ((name ?? "").ToLowerInvariant())
            {
                case "left":  SetGaze(-1f, 0f); break;
                case "right": SetGaze(1f, 0f); break;
                case "up":    SetGaze(0f, 1f); break;
                case "down":  SetGaze(0f, -1f); break;
                default:      SetGaze(0f, 0f); break;      // camera / 空 / 不明 = まっすぐ
            }
        }

        // テスト: 左 → 右 → 上 → 下 → 斜め → 正面 と視線を動かす(Tキーから呼ばれる)
        Coroutine testCo;
        public void PlayTest()
        {
            if (testCo != null) StopCoroutine(testCo);
            testCo = StartCoroutine(TestRoutine());
        }

        IEnumerator TestRoutine()
        {
            var seq = new Vector2[] { new Vector2(-1, 0), new Vector2(1, 0), new Vector2(0, 1), new Vector2(0, -1), new Vector2(1, 0.6f), new Vector2(-1, -0.6f), Vector2.zero };
            foreach (var v in seq) { SetGaze(v.x, v.y); yield return new WaitForSeconds(0.7f); }
            testCo = null;
        }

        void Start()
        {
            if (irisL != null) baseL = irisL.localPosition;
            if (irisR != null) baseR = irisR.localPosition;
            nextDrift = Time.time + UnityEngine.Random.Range(driftInterval.x, driftInterval.y);
            cam = Camera.main;
            if (headRef == null) { var m = FindObjectOfType<OpenekoMotion>(); if (m != null) headRef = m.headPivot; }
            ready = true;
        }

        // マウスや「追う物」の画面上の位置から、視線の向き(-1〜1)を求める
        bool TryFollow(out Vector2 dir)
        {
            dir = Vector2.zero;
            if (cam == null) cam = Camera.main;
            if (cam == null || headRef == null) return false;
            Vector2 target;
            if (followTarget && lookTarget != null) target = cam.WorldToScreenPoint(lookTarget.position);
            else if (followMouse) target = Input.mousePosition;
            else return false;
            Vector2 origin = cam.WorldToScreenPoint(headRef.position);
            Vector2 d = (target - origin) / Mathf.Max(1f, Screen.height * followRange);
            dir = Vector2.ClampMagnitude(d, 1f);
            return true;
        }

        static Vector3 Local(Transform t, Vector2 world)
        {
            var p = t.parent;
            float s = (p != null) ? Mathf.Max(0.0001f, Mathf.Abs(p.lossyScale.x)) : 1f;
            return new Vector3(world.x / s, world.y / s, 0f);
        }

        void LateUpdate()
        {
            if (!ready) return;
            if (followKey && Input.GetKeyDown(KeyCode.L)) followMouse = !followMouse;
            if (idleDrift && Time.time >= nextDrift)
            {
                drift = new Vector2(UnityEngine.Random.Range(-1f, 1f), UnityEngine.Random.Range(-0.6f, 0.6f)) * driftAmount;
                nextDrift = Time.time + UnityEngine.Random.Range(driftInterval.x, driftInterval.y);
            }
            Vector2 baseGaze = new Vector2(gazeX, gazeY);
            Vector2 f;
            if (TryFollow(out f)) baseGaze = f;                      // 追う相手がいるときは、そちらを向く
            Vector2 goal = new Vector2(Mathf.Clamp(baseGaze.x + drift.x, -1f, 1f), Mathf.Clamp(baseGaze.y + drift.y, -1f, 1f));
            if (driveWeight > 0f) goal = goal * (1f - driveWeight) + driveGaze;
            cur = Vector2.SmoothDamp(cur, goal, ref vel, Mathf.Max(0.001f, smoothTime));
            if (外と内で分ける)
            {
                // 左の目は左(-)が外側、右の目は右(+)が外側
                float xl = cur.x * (cur.x < 0f ? 外側へ : 内側へ);
                float xr = cur.x * (cur.x > 0f ? 外側へ : 内側へ);
                float y = cur.y * 上下;
                if (irisL != null) irisL.localPosition = baseL + Local(irisL, new Vector2(xl, y));
                if (irisR != null) irisR.localPosition = baseR + Local(irisR, new Vector2(xr, y));
            }
            else
            {
                var off = new Vector2(cur.x * maxX, cur.y * maxY);
                if (irisL != null) irisL.localPosition = baseL + Local(irisL, off);
                if (irisR != null) irisR.localPosition = baseR + Local(irisR, off);
            }

            // 顔の中身は、ゆらぎを除いた向きに、黒目より遅れてついていく
            Vector2 faceGoal = faceFollow ? new Vector2(Mathf.Clamp(baseGaze.x, -1f, 1f), Mathf.Clamp(baseGaze.y, -1f, 1f)) : Vector2.zero;
            if (driveWeight > 0f) faceGoal = faceGoal * (1f - driveWeight) + driveFace;
            faceCur = Vector2.SmoothDamp(faceCur, faceGoal, ref faceVel, Mathf.Max(0.001f, driveWeight > 0.5f ? 0.04f : faceSmooth));   // カメラの値は、もうなめらか
            if (faceParts != null)
                foreach (var fp in faceParts)
                {
                    if (fp == null || fp.part == null) continue;
                    var want = new Vector3(faceCur.x * faceShiftX * fp.follow, faceCur.y * faceShiftY * fp.follow, 0f);
                    fp.part.localPosition += want - fp.applied;      // 差分だけ動かす(頷きなど、他の動きを邪魔しない)
                    fp.applied = want;
                    // 擬似的な向き: 中心から離れた部品ほど、向いた側は横に伸び、反対側は縮む
                    float side = Mathf.Clamp((fp.part.localPosition.x - want.x - turnCenterX) / Mathf.Max(0.01f, turnReach), -1f, 1f);
                    float k = turnLook ? 1f + turnStrength * faceCur.x * side * fp.follow : 1f;
                    var sc = fp.part.localScale;
                    sc.x *= k / fp.scaleApplied;
                    fp.part.localScale = sc;
                    fp.scaleApplied = k;
                }
        }
    }
}
