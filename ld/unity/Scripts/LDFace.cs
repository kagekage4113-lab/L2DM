// LD の目・眉を動かす。目は「上まぶたのカーブが下まぶたへ降りる」方式(閉じかけの絵は使わない)、眉は1枚の絵を数値で曲げる。
// 毎フレーム、カーブを1行の画像に書き込み、シェーダー(LD/FaceLayer)がそれに合わせて切り抜き・ずらしを行う。
// 外から: SetExpression(表情) / BlinkNow() / gaze(視線) / 各スライダー
using System.Collections.Generic;
using UnityEngine;

namespace OpenekoLD
{
    [ExecuteAlways]
    public class LDFace : MonoBehaviour
    {
        // ---- データ(メニュー LD > 2 目・眉 で自動設定) ----
        [System.Serializable] public class EyeData { public string name; public float x, y; public int w, h; public float[] up; public float[] lo; public float[] closed; public int xa, xb; public string[] layers; public float irisX, irisY; public float gazeMinX = -99f, gazeMaxX = 99f; }   // gazeMinX/MaxX = 黒目が横に動ける範囲(px。白目からはみ出さない所まで。ld.py が測る)
        [System.Serializable] public class BrowData { public string name; public float x, y; public int w, h; public int inner, outer; }
        [System.Serializable] class FaceData { public EyeData[] eyes; public BrowData[] brows; }

        public TextAsset faceJson;
        public Shader shader;
        public SpriteRenderer[] eyeL = new SpriteRenderer[5];   // 白目・黒目・上まつ毛・下まつ毛・二重の線
        public SpriteRenderer[] eyeR = new SpriteRenderer[5];
        public SpriteRenderer browL, browR;
        public Transform mouthRoot;                          // 口の大きさ用の入れ物(口パクが口そのものの大きさを動かすので、その外側で拡大する)

        // ---- カメラや録画した演技の分(LDFaceDrive が毎コマ入れる。強さ 0 なら今までと同じ) ----
        [System.NonSerialized] public float driveWeight;                       // 0〜1。マウスを追う目を止める強さ(下の値には、もう掛けてある)
        [System.NonSerialized] public float driveMouth, driveBlink;            // 0〜1。口の絵を任せる強さ・自動まばたきを止める強さ(言葉で足した動きは、使っている所だけを止める)
        [System.NonSerialized] public float driveOpenL = 1f, driveOpenR = 1f;  // 画面の左・右の目の開き(1=ふつう)。表情のまぶたに掛けるので、眠い目のままでもまばたきする
        [System.NonSerialized] public Vector2 driveGaze;                       // 視線(-1〜1)
        [System.NonSerialized] public float driveBrow, driveSmile;             // 眉の上下(px)・下まぶたの上がり(0〜1)
        [System.NonSerialized] public string driveVowel = "";                  // 口の絵(A/I/U/E/O、閉じていれば空)
        [System.NonSerialized] public bool driveSmileMouth;                    // 閉じた口を、微笑みの絵にする

        // ---- 目の動き(LDEyes が毎コマ入れる。eyesOn が false なら今までと同じ) ----
        [System.NonSerialized] public bool eyesOn;                             // 視線の動かし方を LDEyes に任せる(跳ぶ・追う・首の逆へ回す など)
        [System.NonSerialized] public Vector2 eyeGaze, eyeLook;                // 視線(px。カメラの分は入れない)・頭が追う向き(-1〜1)
        [System.NonSerialized] public Vector2 eyeAddL, eyeAddR;                // 画面の左・右の目だけに足す分(px)
        [System.NonSerialized] public float bellPx, bellBack = .14f;           // 目を閉じる間に黒目が上へ逃げる量(px)・開いた時に戻る時間(秒)
        [System.NonSerialized] public bool artOn;                              // 黒目の絵を、光と瞳孔に分けて描く
        [System.NonSerialized] public float pupilScale = 1f, lightStay;        // 瞳孔の大きさ(1=絵のまま)・黒目が動いた時に光が元の所に残る割合

        // ---- 光と気持ちの反応(LDReact が毎コマ入れる。全部 0 なら今までと同じ) ----
        [System.NonSerialized] public float feelLid, feelRaise;                // 上まぶたを下ろす量(0〜1。マイナスで見開く)・下まぶたを上げる量(0〜1)
        [System.NonSerialized] public float feelStill;                         // 閉じている間に黒目が上へ逃げるのを止める強さ(0〜1。寝ている間に戻しておき、急に開いた時に白目にならないように)
        [System.NonSerialized] public float feelBrow, feelBrowIn;              // 眉の上下・内側の上下(px、上がプラス)
        [System.NonSerialized] public Vector2 tearPool;                         // 目の端(外側)にたまった涙の厚さ(px。x = 画面左の目、y = 右の目)
        [System.NonSerialized] public float tearPx, tearTime;                  // 下まぶたのふちにたまった涙の厚さ(px)・ゆらぎの時刻
        [System.NonSerialized] public Color tearColor = new Color(.72f, .88f, 1f, .6f);   // 涙の色と濃さ
        [System.NonSerialized] public Texture reflectTex;                      // 黒目に映す絵(透明な所は映らない)
        [System.NonSerialized] public float reflectOn, reflectSize = .6f;      // 映る濃さ(0〜1)・映る大きさ(黒目の幅が 1)
        readonly float[] bell01 = new float[2]; readonly LDIrisArt[] art = new LDIrisArt[2]; Texture2D[] artTex;

        // ---- 口 ----
        [Range(0.5f, 1.6f)] public float mouthSize = 1.1f;  // 口の大きさ(1 = オペねこと同じ)

        public enum Mouth
        {
            [InspectorName("表情に合わせる")] Auto, [InspectorName("閉じる")] Closed,
            [InspectorName("微笑み")] Smile, [InspectorName("笑い（開く）")] Joy,
            [InspectorName("むっ")] Flat, [InspectorName("への字（丸い）")] Frown,
            [InspectorName("あ")] A, [InspectorName("い")] I, [InspectorName("う")] U,
            [InspectorName("え")] E, [InspectorName("お")] O, [InspectorName("ω")] Omega,
            [InspectorName("へ")] Chevron, [InspectorName("にやり")] Smirk
        }
        public Mouth mouthShape = Mouth.Auto;
        public SpriteRenderer mouthRenderer;
        public Sprite[] mouthSprites;
        Openeko.OpenekoLipSync lip;
        Sprite lastRest;
        static Mouth Rest(Expression e)
        {
            switch (e)
            {
                case Expression.Joy: case Expression.Smile:
                case Expression.WinkL: case Expression.WinkR: return Mouth.Smile;
                case Expression.Sad: return Mouth.Frown;
                case Expression.Angry: case Expression.Jito: return Mouth.Flat;
                case Expression.Surprise: return Mouth.O;
                case Expression.Stunned: return Mouth.Chevron;
                default: return Mouth.Closed;
            }
        }

        void ApplyMouth()
        {
            if (mouthRenderer == null || mouthSprites == null || mouthSprites.Length <= (int)Mouth.Closed) return;
            var shape = mouthShape == Mouth.Auto ? Rest(expression) : mouthShape;
            if (driveMouth > .5f && mouthShape == Mouth.Auto)
            {
                if (driveSmileMouth && shape == Mouth.Closed) shape = Mouth.Smile;
                bool lipOn = Application.isPlaying && lip && lip.isActiveAndEnabled && lip.mouth == mouthRenderer;
                if (!lipOn && !string.IsNullOrEmpty(driveVowel)) shape = (Mouth)((int)Mouth.A + "AIUEO".IndexOf(driveVowel[0]));   // 口パクの部品が無いキャラは、ここで絵を替える
            }
            var next = (int)shape < mouthSprites.Length ? mouthSprites[(int)shape] : null;
            if (!next) next = mouthSprites[(int)Mouth.Closed];
            if (!next) return;
            // 発話中は口パク側に表示を任せ、無音時に戻す絵だけを指定する。
            if (Application.isPlaying && lip && lip.isActiveAndEnabled && lip.mouth == mouthRenderer)
            {
                if (next != lastRest) { lip.SetRestSprite(next); lastRest = next; }
                return;
            }
            lastRest = null;
            if (mouthRenderer.sprite != next) mouthRenderer.sprite = next;
        }

        // ---- 表情 ----
        public enum Expression
        {
            [InspectorName("ふつう")] Normal, [InspectorName("困り")] Sad, [InspectorName("怒り")] Angry,
            [InspectorName("笑い（喜び）")] Joy, [InspectorName("驚き")] Surprise, [InspectorName("ジト目")] Jito, [InspectorName("眠い")] Sleepy,
            // 既存シーンの番号を保つため、追加分は末尾に置く。
            [InspectorName("真面目")] Serious, [InspectorName("にこり")] Smile,
            [InspectorName("眉 上")] BrowUp, [InspectorName("眉 下")] BrowDown,
            [InspectorName("目を閉じる")] Closed,
            [InspectorName("ウィンク（笑い・画面左）")] WinkL, [InspectorName("ウィンク（笑い・画面右）")] WinkR,
            [InspectorName("ウィンク（通常・画面左）")] CloseL, [InspectorName("ウィンク（通常・画面右）")] CloseR,
            [InspectorName("なぬ！")] Stunned, [InspectorName("瞳小")] TinyIris,
            [InspectorName("はぅ")] Squeeze, [InspectorName("なごみ")] Calm
        }
        public Expression expression = Expression.Normal;
        public float expressionSeconds = 0.25f;
        [Range(0f, 1f)] public float expressionStrength = 1f;   // 表情の強さ(1=そのまま、0=ふつうの顔)

        [System.Serializable]
        public struct Pose
        {
            public float squeeze, calm;
            public float lid, smile, rightLid, rightSmile, lowerRaise;      // 上まぶた(0=開き 1=閉じ)・笑い目の反り・下まぶたの上がり
            public float browHeight, browInner, browArch;   // 眉: 高さ・内側の上げ下げ・曲がり(px、上がプラス)
            public Vector2 gaze;                      // 視線(px、右・上がプラス)
            public float iris;                        // 黒目の大きさ(1=そのまま。驚きで小さくする)
        }
        static Pose P(float lid, float smile, float raise, float bh, float bi, float ba, float gx = 0, float gy = 0)
        { return new Pose { lid = lid, smile = smile, rightLid = lid, rightSmile = smile, lowerRaise = raise, browHeight = bh, browInner = bi, browArch = ba, gaze = new Vector2(gx, gy), iris = 1f }; }
        public static float surpriseIris = 0.8f;
        public static Pose Preset(Expression e)
        {
            switch (e)
            {
                case Expression.Sad: return P(0.2f, 0, 0, 2, 7, -2, 0, -2);
                case Expression.Angry: return P(0.25f, 0, 0.2f, -2, -8, 1);
                case Expression.Joy: return P(1, 1, 0.3f, 4, 0, 3);
                case Expression.Surprise: { var p = P(-0.08f, 0, 0, 8, 1, 3, 0, 2); p.iris = surpriseIris; return p; }
                case Expression.Jito: return P(0.42f, 0, 0.15f, -1, -2, -2);
                case Expression.Sleepy: return P(0.6f, 0, 0.1f, 0, 3, -1);
                case Expression.Serious: return P(.06f, 0, 0, 0, -4, 0);
                case Expression.Smile: return P(.05f, 0, .28f, 2, 2, 3);
                case Expression.BrowUp: return P(0, 0, 0, 6, 0, 0);
                case Expression.BrowDown: return P(0, 0, 0, -5, 0, 0);
                case Expression.Closed: return P(1, 0, 0, 0, 0, 0);
                case Expression.WinkL: case Expression.WinkR:
                case Expression.CloseL: case Expression.CloseR:
                {
                    var p = P(0, 0, 0, 0, 0, 0);
                    float s = e == Expression.WinkL || e == Expression.WinkR ? 1f : 0f;
                    if (e == Expression.WinkL || e == Expression.CloseL) { p.lid = 1; p.smile = s; }
                    else { p.rightLid = 1; p.rightSmile = s; }
                    return p;
                }
                case Expression.Squeeze: { var p = P(1, 0, 0, 1, 2, 0); p.squeeze = 1; return p; }
                case Expression.Calm: { var p = P(1, 0, 0, 0, 0, 0); p.calm = 1; return p; }
                case Expression.Stunned: { var p = P(.4f, 0, .15f, -1, -5, 0); p.iris = .29f; return p; }
                case Expression.TinyIris: { var p = P(-.08f, 0, 0, 4, 0, 1); p.iris = .3f; return p; }
                default: return P(0, 0, 0, 0, 0, 0);
            }
        }

        static Pose Weaken(Pose p, float k)
        {
            return new Pose { squeeze = p.squeeze * k, calm = p.calm * k, lid = p.lid * k, smile = p.smile * k, rightLid = p.rightLid * k, rightSmile = p.rightSmile * k, lowerRaise = p.lowerRaise * k,
                browHeight = p.browHeight * k, browInner = p.browInner * k, browArch = p.browArch * k, gaze = p.gaze * k, iris = 1f + ((p.iris <= 0f ? 1f : p.iris) - 1f) * k };
        }

        // ---- 手で足す量(表情の上に足される) ----
        [Range(-0.2f, 1f)] public float lidAddL, lidAddR;
        [Range(0f, 1f)] public float smileAdd, lowerRaiseAdd;
        [Range(0.5f, 1.3f)] public float irisSize = 1f;   // 黒目の大きさ(表情の上に掛ける)
        [Range(0.5f, 1f)] public float surpriseIrisSize = 0.8f;   // 驚きのときの黒目の大きさ
        public float browHeightAdd, browInnerAdd, browArchAdd;
        public Vector2 gaze;                  // 視線(px)。外から入れる
        public bool irisInWhite = true;   // オフにすると、前と同じ(まぶたの線だけで切る)
        public float gazeLimit = 7f;          // 視線で黒目が動ける最大(px)
        public bool followMouse = true;       // Play中、マウスを目で追う(外から視線を入れるときは切る)
        public float mouseRange = 0.5f;       // 画面の高さの何割マウスが離れたら、視線が最大になるか
        public float gazeSmooth = 0.12f;      // 視線が追いつく遅さ(秒)
        Vector2 mouseGaze, mouseVel;
        /// <summary>いま目が追っている向き(-1〜1、右と上が正)。表情で動く分は入れない。</summary>
        public Vector2 Look { get { return eyesOn ? eyeLook : Vector2.ClampMagnitude((mouseGaze + gaze) / Mathf.Max(.01f, gazeLimit), 1f); } }

        /// <summary>画面の点(px)が、目からどちらへどれだけ離れているか(-1〜1、右と上が正)。</summary>
        public Vector2 Toward(Vector2 screen)
        {
            var cam = Camera.main; if (cam == null || !HasEyes) return Vector2.zero; Vector2 sp = cam.WorldToScreenPoint(EyeMiddle); return Vector2.ClampMagnitude((screen - sp) / Mathf.Max(1f, Screen.height * mouseRange), 1f);
        }
        public bool HasEyes { get { return eyeL != null && eyeR != null && eyeL.Length > 1 && eyeR.Length > 1 && eyeL[0] != null && eyeR[0] != null; } }
        public Vector3 EyeMiddle { get { return (Middle(eyeL[0]) + Middle(eyeR[0])) * 0.5f; } }
        static Vector3 Middle(SpriteRenderer r) { return r.sprite != null ? r.transform.TransformPoint(r.sprite.bounds.center) : r.transform.position; }
        /// <summary>今の表情が目を向けたい方(px)。</summary>
        public Vector2 ExpressionGaze { get { return Preset(expression).gaze * Mathf.Clamp01(expressionStrength); } }
        /// <summary>表情で、いま目が向いている方(px。表情と一緒にゆっくり動く)。</summary>
        public Vector2 ExpressionGazeNow { get { return cur.gaze; } }
        /// <summary>分けた黒目(0 = 画面の左)。分けられない時は null。</summary>
        public LDIrisArt IrisArt(int s) { var r = s == 0 ? eyeL : eyeR; return HasEyes && r[1] != null && r[1].sprite != null ? LDIrisArt.Of(r[1].sprite.texture) : null; }

        /// <summary>いまのまばたきの深さ(0 = していない、1 = 閉じきった)。</summary>
        public float BlinkDepth { get { return blink; } }
        /// <summary>目の大きさ(px。x = 目頭から目じり、y = いちばん開いている所の高さ)。0 = 画面の左。まだ読めていなければ 0。</summary>
        public Vector2 EyeSize(int s)
        {
            if (data == null || data.eyes == null || data.eyes.Length <= s) return Vector2.zero; var e = data.eyes[s]; var k = EyeSpan(s); float h = 0f; for (int x = Mathf.Max(0, (int)k.x); x <= k.y && x < e.w; x++) h = Mathf.Max(h, e.lo[x] - e.up[x]); return new Vector2(Mathf.Max(1f, k.y - k.x), h);
        }
        const float TearAt = .13f;   // 涙がたまる所: 目じりから、目の幅のこれだけ内側
        /// <summary>目の端の涙がこぼれる所(下まぶたの線の上。ワールド座標)。0 = 画面の左。</summary>
        public Vector3 TearSpot(int s)
        {
            var e = data.eyes[s]; var r = (s == 0 ? eyeL : eyeR)[0]; var k = EyeSpan(s); float x = Mathf.Lerp(k.x, k.y, s == 0 ? TearAt : 1f - TearAt), y = e.lo[Mathf.Clamp((int)x, 0, e.w - 1)]; var b = r.sprite.bounds; return r.transform.TransformPoint(new Vector3(b.min.x + b.size.x * x / e.w, b.max.y - b.size.y * y / e.h, 0f));
        }
        // 目頭から目じりまで(px)。白目の絵が肌の上まではみ出しているキャラがいるので、黒目の幅から見て遠すぎる所は入れない
        Vector2 EyeSpan(int s)
        {
            var e = data.eyes[s]; var a = Application.isPlaying ? IrisArt(s) : null; float l = e.xa, r = e.xb; if (a != null && a.width > 0f) { l = Mathf.Max(l, a.center.x - a.width); r = Mathf.Min(r, a.center.x + a.width); } return r - l < 2f ? new Vector2(e.xa, e.xb) : new Vector2(l, r);
        }

        // ---- まばたき ----
        public bool autoBlink = true;
        public Vector2 blinkInterval = new Vector2(2.5f, 6f);
        [Range(0f, 1f)] public float doubleBlinkChance = 0.15f;
        [System.NonSerialized] public System.Func<float> blinkWait;   // 次のまばたきまでの秒数を決める物(LDLively が入れる。無ければ上の範囲から)
        public float closeSeconds = 0.08f, openSeconds = 0.12f;

        // ---- 仕上がり ----
        [Range(0f, 0.9f)] public float lashThin = 0.45f;   // 閉じきった時、まつ毛をどれだけ細くするか(0.45 で、開いている時とほぼ同じ太さ)
        [Range(.3f, .9f)] public float closeDrop = .6f;    // 閉じた線の両端が、目の高さのどこまで下りるか(0 = 上まぶた、1 = 下まぶた)
        [Range(0f, .35f)] public float closeSag = .16f;    // 閉じた線の真ん中が、両端よりどれだけ下へたるむか(目幅に対する割合)
        public float lowerRaiseRate = 0.35f;               // 下まぶたが上がる最大(目の高さに対する割合)
        [Range(0f, .4f)] public float smileLift = .15f;   // 目幅に対する笑い目の弧の高さ
        public float creaseFollow = 0.5f;                  // 二重の線が、まぶたについて下がる割合

        // ---- 内部 ----
        FaceData data; Texture2D[] curveTex, lashTex; LashShape[] lash; Material[] mats; Color[] buf;
        Pose cur, vel; float blink, blinkTimer, blinkPhase = -1; bool twice;

        void OnEnable() { Init(); }
        void OnDisable() { Release(); }
        void OnValidate() { if (isActiveAndEnabled) { Release(); Init(); } }

        void Release()
        {
            if (curveTex != null) foreach (var t in curveTex) if (t) DestroyImmediate(t);
            if (lashTex != null) foreach (var t in lashTex) if (t) DestroyImmediate(t);
            if (mats != null) foreach (var m in mats) if (m) DestroyImmediate(m);
            if (artTex != null) foreach (var t in artTex) if (t) DestroyImmediate(t);
            curveTex = lashTex = null; lash = null; mats = null; data = null; artTex = null; art[0] = art[1] = null;
        }

        void Init()
        {
            if (faceJson == null || shader == null) return;
            lip = GetComponentInChildren<Openeko.OpenekoLipSync>(true);
            lastRest = null;
            data = JsonUtility.FromJson<FaceData>(faceJson.text);
            if (data == null || data.eyes == null) return;
            curveTex = new Texture2D[4]; mats = new Material[12];
            for (int k = 0; k < 4; k++)
            {
                int w = k < 2 ? data.eyes[k].w : data.brows[k - 2].w;
                var t = new Texture2D(w, 1, TextureFormat.RGBAFloat, false, true) { wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear, hideFlags = HideFlags.DontSave };
                curveTex[k] = t;
            }
            lashTex = new Texture2D[2]; lash = new LashShape[2];
            for (int s = 0; s < 2; s++)
            {
                var rs = s == 0 ? eyeL : eyeR; var e = data.eyes[s];
                for (int m = 0; m < 5; m++) mats[s * 5 + m] = Bind(m < rs.Length ? rs[m] : null, m, curveTex[s], e.w, e.h);
                lash[s] = new LashShape(rs.Length > 2 && rs[2] != null && rs[2].sprite != null ? rs[2].sprite.texture : null, e);
                lashTex[s] = new Texture2D(e.w, 1, TextureFormat.RGBAFloat, false, true) { wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear, hideFlags = HideFlags.DontSave };
                if (mats[s * 5 + 2] != null) mats[s * 5 + 2].SetTexture("_LashTex", lashTex[s]);
                // 黒目は、白目の絵の形で切り抜く(白目の外へ飛び出さない)
                if (mats[s * 5 + 1] != null) mats[s * 5 + 1].SetTexture("_WhiteTex", irisInWhite && rs.Length > 0 && rs[0] != null && rs[0].sprite != null ? rs[0].sprite.texture : Texture2D.whiteTexture);
                var b = data.brows[s];
                mats[10 + s] = Bind(s == 0 ? browL : browR, 5, curveTex[2 + s], b.w, b.h);
            }
            surpriseIris = surpriseIrisSize; cur = Preset(expression); vel = default(Pose);
            blinkTimer = (blinkWait != null ? blinkWait() : Random.Range(blinkInterval.x, blinkInterval.y));
            Apply();
        }

        Material Bind(SpriteRenderer r, int mode, Texture2D curve, int w, int h)
        {
            if (r == null) return null;
            var m = new Material(shader) { hideFlags = HideFlags.DontSave };
            m.SetTexture("_CurveTex", curve); m.SetFloat("_Mode", mode); m.SetVector("_Size", new Vector4(w, h, 0, 0));
            r.sharedMaterial = m; return m;
        }

        public void SetExpression(Expression e) { expression = e; }
        public void BlinkNow() { if (blinkPhase < 0) blinkPhase = 0; }

        void Update()
        {
            if (data == null || mats == null) return;
            float dt = Application.isPlaying ? Time.deltaTime : 0f;
            // 表情へゆっくり近づく
            // マウスを目で追う
            if (Application.isPlaying && followMouse && Camera.main != null && eyeL != null && eyeL.Length > 0 && eyeL[0] != null && eyeR[0] != null)
            {
                var mid = (eyeL[0].bounds.center + eyeR[0].bounds.center) * 0.5f;
                Vector2 sp = Camera.main.WorldToScreenPoint(mid);
                Vector2 d = ((Vector2)Input.mousePosition - sp) / Mathf.Max(1f, Screen.height * mouseRange);
                if (d.magnitude > 1f) d.Normalize();
                mouseGaze = Vector2.SmoothDamp(mouseGaze, d * gazeLimit, ref mouseVel, gazeSmooth);
            }
            else mouseGaze = Vector2.zero;
            surpriseIris = surpriseIrisSize;
            var tgt = Preset(expression); if (expressionStrength < 1f) tgt = Weaken(tgt, Mathf.Clamp01(expressionStrength));
            if (dt > 0)
            {
                float st = Mathf.Max(0.01f, expressionSeconds);
                cur.lid = Mathf.SmoothDamp(cur.lid, tgt.lid, ref vel.lid, st);
                cur.squeeze = Mathf.SmoothDamp(cur.squeeze, tgt.squeeze, ref vel.squeeze, st);
                cur.calm = Mathf.SmoothDamp(cur.calm, tgt.calm, ref vel.calm, st);
                cur.rightLid = Mathf.SmoothDamp(cur.rightLid, tgt.rightLid, ref vel.rightLid, st);
                cur.rightSmile = Mathf.SmoothDamp(cur.rightSmile, tgt.rightSmile, ref vel.rightSmile, st);
                cur.smile = Mathf.SmoothDamp(cur.smile, tgt.smile, ref vel.smile, st);
                cur.lowerRaise = Mathf.SmoothDamp(cur.lowerRaise, tgt.lowerRaise, ref vel.lowerRaise, st);
                cur.browHeight = Mathf.SmoothDamp(cur.browHeight, tgt.browHeight, ref vel.browHeight, st);
                cur.browInner = Mathf.SmoothDamp(cur.browInner, tgt.browInner, ref vel.browInner, st);
                cur.browArch = Mathf.SmoothDamp(cur.browArch, tgt.browArch, ref vel.browArch, st);
                cur.gaze = Vector2.SmoothDamp(cur.gaze, tgt.gaze, ref vel.gaze, st);
                cur.iris = Mathf.SmoothDamp(cur.iris, tgt.iris, ref vel.iris, st);
            }
            else cur = tgt;
            if (cur.iris <= 0) cur.iris = 1f;
            // まばたき(閉じる→開く。止まらない)
            if (dt > 0)
            {
                if (autoBlink && driveBlink <= .5f && blinkPhase < 0) { blinkTimer -= dt; if (blinkTimer <= 0) { blinkPhase = 0; twice = Random.value < doubleBlinkChance; } }
                if (blinkPhase >= 0)
                {
                    blinkPhase += dt; float c = Mathf.Max(0.01f, closeSeconds), o = Mathf.Max(0.01f, openSeconds);
                    blink = blinkPhase < c ? blinkPhase / c : 1 - Mathf.Clamp01((blinkPhase - c) / o);
                    blink = blink * blink * (3 - 2 * blink);
                    if (blinkPhase >= c + o)
                    {
                        blink = 0;
                        if (twice) { twice = false; blinkPhase = 0; }
                        else { blinkPhase = -1; blinkTimer = (blinkWait != null ? blinkWait() : Random.Range(blinkInterval.x, blinkInterval.y)); }
                    }
                }
            }
            Apply();
        }

        void Apply()
        {
            if (data == null || mats == null) return;
            if (mouthRoot != null && mouthRoot.localScale.x != mouthSize) mouthRoot.localScale = new Vector3(mouthSize, mouthSize, 1f);
            ApplyMouth(); SplitIris();
            float dw = Mathf.Clamp01(driveWeight);
            Vector2 g = eyesOn ? eyeGaze + driveGaze * gazeLimit : cur.gaze + gaze + mouseGaze * (1f - dw) + driveGaze * gazeLimit; if (g.magnitude > gazeLimit) g = g.normalized * gazeLimit;
            var off = new Vector2[2]; for (int s = 0; s < 2; s++) { var q = eyesOn ? Vector2.ClampMagnitude(g + (s == 0 ? eyeAddL : eyeAddR), gazeLimit) : g; off[s] = new Vector2(Mathf.Clamp(q.x, data.eyes[s].gazeMinX, data.eyes[s].gazeMaxX), -q.y); }   // 画像は下向きが +y。横は、白目からはみ出さない範囲まで
            for (int s = 0; s < 2; s++)
            {
                var e = data.eyes[s];
                float lid = Mathf.Clamp(s == 0 ? cur.lid + lidAddL : cur.rightLid + lidAddR, -0.3f, 1f);
                if (feelLid != 0f) lid = feelLid > 0f ? lid + feelLid * (1f - lid) : Mathf.Max(-.3f, lid + feelLid * (1f - Mathf.Clamp01(lid)));
                lid = lid + blink * (1 - lid);
                float open = s == 0 ? driveOpenL : driveOpenR; if (open < 1f) lid += (1f - Mathf.Max(0f, open)) * (1f - lid); else if (open > 1f) lid -= Mathf.Min(open - 1f, .25f) * .3f * (1f - Mathf.Clamp01(lid));
                float sm = Mathf.Clamp01((s == 0 ? cur.smile : cur.rightSmile) + smileAdd), rs = Mathf.Clamp01(cur.lowerRaise + lowerRaiseAdd + driveSmile + feelRaise);
                WriteEyeCurve(s, e, lid, sm, rs);
                // 閉じる間だけ、黒目が上へ逃げる。開いた時は、少し遅れて下りてくる
                float up = eyesOn && bellPx > 0f ? Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(.6f, 1f, lid)) : 0f; bell01[s] = eyesOn && bellPx > 0f && Application.isPlaying ? Mathf.Max(up, bell01[s] - Time.deltaTime / Mathf.Max(.01f, bellBack)) : up; off[s].y -= bell01[s] * bellPx * (1f - feelStill);
                for (int m = 0; m < 5; m++)
                {
                    var mat = mats[s * 5 + m]; if (mat == null) continue;
                    if (m == 2) mat.SetVector("_Marks", new Vector4(cur.squeeze, cur.calm, s == 0 ? 1 : -1, 0));
                    mat.SetFloat("_T", Mathf.Max(0, lid)); mat.SetFloat("_Smile", sm); mat.SetFloat("_Thin", lashThin); mat.SetFloat("_Follow", creaseFollow);
                    mat.SetVector("_Trim", new Vector4(0f, 1f, e.xa / (float)Mathf.Max(1, e.w), e.xb / (float)Mathf.Max(1, e.w)));   // zw = 目頭・目じりの位置(0〜1)
                    mat.SetVector("_Offset", new Vector4(off[s].x, off[s].y, 0, 0));
                    mat.SetVector("_Iris", new Vector4(e.irisX, e.irisY, cur.iris * irisSize, 0));
                    if (m < 2) mat.SetVector("_Tear", new Vector4(tearPx, tearTime, Mathf.Max(.7f, (e.xb - e.xa) * .02f), 0)); if (m < 2 && (tearPx > 0f || tearPool.x + tearPool.y > 0f)) { mat.SetColor("_TearColor", tearColor); var k = EyeSpan(s); mat.SetVector("_TearSpan", new Vector4(k.x, k.y, s == 0 ? tearPool.x : tearPool.y, s == 0 ? TearAt : 1f - TearAt)); } else if (m < 2) mat.SetVector("_TearSpan", new Vector4(0, 1, 0, 0));
                    if (m == 1) Reflect(mat, s);
                    if (m == 1) DrawIris(mat, s, off[s], Mathf.Max(.2f, cur.iris * irisSize));
                }
                var b = data.brows[s];
                WriteBrowCurve(curveTex[2 + s], b, cur.browHeight + browHeightAdd + driveBrow + feelBrow, cur.browInner + browInnerAdd + feelBrowIn, cur.browArch + browArchAdd);
            }
        }

        // 黒目の絵を「光を消した黒目」と「光」に分けて渡す(元の絵は書き換えない)。数字の変更で作り直した時も、ここで付け直す
        void SplitIris()
        {
            if (!artOn || artTex != null || mats == null || !Application.isPlaying) return;
            artTex = new Texture2D[4]; for (int s = 0; s < 2; s++) art[s] = IrisArt(s); LDIrisArt.Pair(art[0], art[1]);
            for (int s = 0; s < 2; s++) { var a = art[s]; var m = mats[s * 5 + 1]; if (a == null || m == null || !(a.hasLight || a.hasPupil)) { art[s] = null; continue; } artTex[s * 2] = LDIrisArt.Make(a.iris, a.w, a.h); artTex[s * 2 + 1] = LDIrisArt.Make(a.light, a.w, a.h); m.SetTexture("_IrisTex", artTex[s * 2]); m.SetTexture("_LightTex", artTex[s * 2 + 1]); if (a.hasPupil) m.SetVector("_Pupil", new Vector4(a.pupil.x, a.pupil.y, a.pupilSize.x, a.pupilSize.y)); }
        }
        // 見ている物を、黒目の真ん中に小さく映す
        void Reflect(Material mat, int s)
        {
            var a = reflectOn > .001f && reflectTex != null ? IrisArt(s) : null; if (a == null || a.width <= 0f) { mat.SetFloat("_ReflectOn", 0f); return; }
            var c = a.hasPupil ? a.pupil : a.center; float r = a.width * .5f * reflectSize; mat.SetTexture("_ReflectTex", reflectTex); mat.SetVector("_Reflect", new Vector4(c.x, c.y, r, r)); mat.SetFloat("_ReflectRaw", reflectTex is RenderTexture ? 0f : 1f); mat.SetFloat("_ReflectOn", reflectOn);
        }
        void DrawIris(Material mat, int s, Vector2 o, float size)
        {
            var a = artOn ? art[s] : null; if (a == null) { mat.SetVector("_Art", new Vector4(0f, 1f, 2f, 0f)); return; }
            float k = a.hasPupil ? Mathf.Clamp(pupilScale, .4f, 1f + (a.outer - 1f) * .6f) : 1f;
            // 光は、黒目が動いた分のうち lightStay だけ元の所に残る。左右で同じだけ動くように、短い方に合わせて止める
            var want = o * (-Mathf.Clamp01(lightStay) / size); var b = art[1 - s]; float r = a.Reach(want); if (b != null && b.hasLight) r = Mathf.Min(r, b.Reach(want)); var l = LDIrisArt.Hold(want, r);
            mat.SetVector("_Art", new Vector4(1f, k, a.outer, Mathf.Clamp01(Mathf.Max(l.magnitude * 2f, Mathf.Abs(k - 1f) * 20f))));   // w: 光も瞳孔も動いていない間(0)は、元の絵をそのまま出す
            mat.SetVector("_Light", new Vector4(l.x, l.y, a.hasLight ? 1f : 0f, 0f));
        }

        // 閉じ方は iki(https://github.com/zeikar/iki、MIT License、Copyright (c) 2026 Zeikar)の closedLine・lashShape・lashFold・closedLash から移した:
        // 上まつ毛は、絵の太い所の真ん中を通る線を、閉じた線までまっすぐ下ろす。太さは閉じる直前まで保ち、閉じきる所で、上下を返したまつ毛(垂れた形)へ替わる。
        void WriteEyeCurve(int s, EyeData e, float lid, float smile, float raise)
        {
            var t = curveTex[s]; int w = e.w; float h = e.h; var ls = lash[s];
            if (buf == null || buf.Length < w) buf = new Color[Mathf.Max(w, 256)]; if (lashBuf == null || lashBuf.Length < w) lashBuf = new Color[Mathf.Max(w, 256)];
            float loA = Lo(e, e.xa, raise), loB = Lo(e, e.xb, raise), wide = Mathf.Max(1, e.xb - e.xa), top = ls.eyeTop, high = ls.eyeBottom - top;
            // F01 の閉じ目を読めた絵は、その線へ閉じる。読めない絵は、目の高さと幅から決めた、真ん中がたるんだ線へ閉じる。
            bool measured = e.closed != null && e.closed.Length == w;
            float arcH = wide * smileLift;
            if (measured) { loA = e.closed[e.xa]; loB = e.closed[e.xb]; }
            for (int x = 0; x < w; x++)
            {
                float up0 = e.up[x], lo0 = e.lo[x], lo = Lo(e, x, raise);
                float k = Mathf.Clamp((x - e.xa) / wide, -.075f, 1.075f), bow = 4f * k * (1 - k);      // 目の端の外は、少しだけ先まで同じ線をのばす
                float arc = loA + (loB - loA) * Mathf.Clamp01(k) - arcH * bow;
                float shut = measured ? e.closed[x] : Mathf.Min(top + high * closeDrop + wide * closeSag * bow, ls.eyeBottom);
                float closed = Mathf.Lerp(shut, arc, smile);
                float u = up0 + lid * (closed - up0);
                float L = Mathf.Max(0, lid);
                lo = lo + L * smile * (closed - lo);
                lo = lo + (u - lo) * L * L * L;                    // 閉じきる時だけ、下まぶたも上がって合わさる
                lo = Mathf.Max(lo, u);
                buf[x] = new Color(u / h, lo / h, up0 / h, lo0 / h);
                float mid = ls.mid[x], now = lid > 0f ? mid + lid * (closed - mid) : mid + u - up0;
                lashBuf[x] = new Color(mid / h, now / h, ls.top[x] / h, ls.bottom[x] / h);
            }
            t.SetPixels(0, 0, w, 1, buf); t.Apply(false); lashTex[s].SetPixels(0, 0, w, 1, lashBuf); lashTex[s].Apply(false);
        }
        Color[] lashBuf;

        /// <summary>上まつ毛の絵の、太い所の上の縁・下の縁・真ん中(列ごと。px、上が 0)。はね・毛先は入れない。</summary>
        sealed class LashShape
        {
            static readonly Dictionary<Texture2D, Color32[]> read = new Dictionary<Texture2D, Color32[]>();      // 数字を変えるたびに、絵を読み直さない
            public readonly float[] top, bottom, mid; public readonly float eyeTop = float.MaxValue, eyeBottom;
            public LashShape(Texture2D src, EyeData e)
            {
                int w = e.w; top = new float[w]; bottom = new float[w]; mid = new float[w];
                for (int x = Mathf.Max(0, e.xa); x <= e.xb && x < w; x++) { eyeTop = Mathf.Min(eyeTop, e.up[x]); eyeBottom = Mathf.Max(eyeBottom, e.lo[x]); }
                Color32[] px = null; if (src != null && !(read.TryGetValue(src, out px) && px != null)) read[src] = px = LDIrisArt.Pixels(src); float[] a = new float[w], b = new float[w]; bool[] has = new bool[w]; var thick = new List<float>();
                if (px != null)
                {
                    int tw = src.width, th = src.height; float fy = e.h / (float)th;
                    for (int x = 0; x < w; x++)
                    {
                        int tx = Mathf.Min(tw - 1, (int)((x + .5f) * tw / w)), run = 0, best = 0, end = 0;      // 1列の中で、いちばん長く続く所がまつ毛の本体(離れて描かれた二重の線は入れない)
                        for (int y = 0; y < th; y++) if (px[(th - 1 - y) * tw + tx].a >= 96) { if (++run > best) { best = run; end = y + 1; } } else run = 0;
                        if (best > 0) { has[x] = true; a[x] = (end - best) * fy; b[x] = end * fy; thick.Add(best * fy); }
                    }
                }
                if (thick.Count == 0) { for (int x = 0; x < w; x++) { bottom[x] = e.up[x]; top[x] = e.up[x] - 3f; mid[x] = e.up[x] - 1.5f; } return; }
                thick.Sort(); float usual = thick[thick.Count / 2]; int wide = Mathf.RoundToInt(usual); for (int x = 0; x < w; x++) if (has[x]) b[x] = Mathf.Min(b[x], a[x] + usual * 1.3f);      // 目じりから下へ伸びる縦の線は、本体に入れない
                var near = new int[w];
                for (int x = 0; x < w; x++) { int n = -1; for (int d = 0; d < w && n < 0; d++) n = x - d >= 0 && has[x - d] ? x - d : x + d < w && has[x + d] ? x + d : -1; near[x] = n; }
                float[] ma = new float[w], mb = new float[w]; var v = new List<float>();
                for (int x = 0; x < w; x++) if (has[x])
                {
                    int reach = 0; while (reach < wide && x - reach - 1 >= 0 && has[x - reach - 1] && x + reach + 1 < w && has[x + reach + 1]) reach++; reach = Mathf.Max(2, reach);
                    for (int q = 0; q < 2; q++) { v.Clear(); for (int d = -reach; d <= reach; d++) if (x + d >= 0 && x + d < w && has[x + d]) v.Add((q == 0 ? a : b)[x + d]); v.Sort(); (q == 0 ? ma : mb)[x] = v[v.Count / 2]; }
                }
                for (int x = 0; x < w; x++)
                {
                    float sum = 0f; for (int d = -4; d <= 4; d++) { int n = near[Mathf.Clamp(x + d, 0, w - 1)]; sum += (ma[n] + mb[n]) * .5f; } mid[x] = sum / 9f;
                    top[x] = has[x] ? ma[x] : mid[x]; bottom[x] = has[x] ? mb[x] : mid[x];
                }
            }
        }
        float Lo(EyeData e, int x, float raise) { return e.lo[x] - raise * lowerRaiseRate * (e.lo[x] - e.up[x]); }

        void WriteBrowCurve(Texture2D t, BrowData b, float height, float inner, float arch)
        {
            int w = b.w; float h = b.h;
            if (buf == null || buf.Length < w) buf = new Color[Mathf.Max(w, 256)];
            for (int x = 0; x < w; x++)
            {
                float s = Mathf.Clamp01((x - b.inner) / (float)(b.outer - b.inner));   // 0=内側の端 1=外側の端
                float dy = -(height + inner * (1 - s) + arch * 4 * s * (1 - s));         // 上がプラス → 画像では -y
                buf[x] = new Color(dy / h, 0, 0, 0);
            }
            t.SetPixels(0, 0, w, 1, buf); t.Apply(false);
        }
    }
}
