// LD の目・眉を動かす。目は「上まぶたのカーブが下まぶたへ降りる」方式(閉じかけの絵は使わない)、眉は1枚の絵を数値で曲げる。
// 毎フレーム、カーブを1行の画像に書き込み、シェーダー(LD/FaceLayer)がそれに合わせて切り抜き・ずらしを行う。
// 外から: SetExpression(表情) / BlinkNow() / gaze(視線) / 各スライダー
using UnityEngine;

namespace OpenekoLD
{
    [ExecuteAlways]
    public class LDFace : MonoBehaviour
    {
        // ---- データ(メニュー LD > 2 目・眉 で自動設定) ----
        [System.Serializable] public class EyeData { public string name; public float x, y; public int w, h; public float[] up; public float[] lo; public int xa, xb; public string[] layers; public float irisX, irisY; }
        [System.Serializable] public class BrowData { public string name; public float x, y; public int w, h; public int inner, outer; }
        [System.Serializable] class FaceData { public EyeData[] eyes; public BrowData[] brows; }

        public TextAsset faceJson;
        public Shader shader;
        public SpriteRenderer[] eyeL = new SpriteRenderer[5];   // 白目・黒目・上まつ毛・下まつ毛・二重の線
        public SpriteRenderer[] eyeR = new SpriteRenderer[5];
        public SpriteRenderer browL, browR;
        public Transform mouthRoot;                          // 口の大きさ用の入れ物(口パクが口そのものの大きさを動かすので、その外側で拡大する)

        // ---- 口 ----
        [Range(0.5f, 1.6f)] public float mouthSize = 1.1f;  // 口の大きさ(1 = オペねこと同じ)

        // ---- 表情 ----
        public enum Expression
        {
            [InspectorName("ふつう")] Normal, [InspectorName("困り")] Sad, [InspectorName("怒り")] Angry,
            [InspectorName("喜び(笑い目)")] Joy, [InspectorName("驚き")] Surprise, [InspectorName("ジト目")] Jito, [InspectorName("眠い")] Sleepy
        }
        public Expression expression = Expression.Normal;
        public float expressionSeconds = 0.25f;

        [System.Serializable]
        public struct Pose
        {
            public float lid, smile, lowerRaise;      // 上まぶた(0=開き 1=閉じ)・笑い目の反り・下まぶたの上がり
            public float browHeight, browInner, browArch;   // 眉: 高さ・内側の上げ下げ・曲がり(px、上がプラス)
            public Vector2 gaze;                      // 視線(px、右・上がプラス)
            public float iris;                        // 黒目の大きさ(1=そのまま。驚きで小さくする)
        }
        static Pose P(float lid, float smile, float raise, float bh, float bi, float ba, float gx = 0, float gy = 0)
        { return new Pose { lid = lid, smile = smile, lowerRaise = raise, browHeight = bh, browInner = bi, browArch = ba, gaze = new Vector2(gx, gy), iris = 1f }; }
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
                default: return P(0, 0, 0, 0, 0, 0);
            }
        }

        // ---- 手で足す量(表情の上に足される) ----
        [Range(-0.2f, 1f)] public float lidAddL, lidAddR;
        [Range(0f, 1f)] public float smileAdd, lowerRaiseAdd;
        [Range(0.5f, 1.3f)] public float irisSize = 1f;   // 黒目の大きさ(表情の上に掛ける)
        [Range(0.5f, 1f)] public float surpriseIrisSize = 0.8f;   // 驚きのときの黒目の大きさ
        public float browHeightAdd, browInnerAdd, browArchAdd;
        public Vector2 gaze;                  // 視線(px)。外から入れる
        public float gazeLimit = 7f;          // 視線で黒目が動ける最大(px)
        public bool followMouse = true;       // Play中、マウスを目で追う(外から視線を入れるときは切る)
        public float mouseRange = 0.5f;       // 画面の高さの何割マウスが離れたら、視線が最大になるか
        public float gazeSmooth = 0.12f;      // 視線が追いつく遅さ(秒)
        Vector2 mouseGaze, mouseVel;

        // ---- まばたき ----
        public bool autoBlink = true;
        public Vector2 blinkInterval = new Vector2(2.5f, 6f);
        [Range(0f, 1f)] public float doubleBlinkChance = 0.15f;
        public float closeSeconds = 0.08f, openSeconds = 0.12f;

        // ---- 仕上がり ----
        [Range(0f, 0.9f)] public float lashThin = 0.45f;   // 閉じたとき、上まつ毛をどれだけ細くするか
        public Vector2 lashTrim = new Vector2(5, 11);      // 閉じたとき、カーブより何px上から毛先を消し始め、何pxで消し切るか
        public float lowerRaiseRate = 0.35f;               // 下まぶたが上がる最大(目の高さに対する割合)
        public float smileLift = 0.15f;                    // 笑い目の線を、どれだけ上へ持ち上げるか(目の高さに対する割合)
        public float creaseFollow = 0.5f;                  // 二重の線が、まぶたについて下がる割合

        // ---- 内部 ----
        FaceData data; Texture2D[] curveTex; Material[] mats; Color[] buf;
        Pose cur, vel; float blink, blinkTimer, blinkPhase = -1; bool twice;

        void OnEnable() { Init(); }
        void OnDisable() { Release(); }
        void OnValidate() { if (isActiveAndEnabled) { Release(); Init(); } }

        void Release()
        {
            if (curveTex != null) foreach (var t in curveTex) if (t) DestroyImmediate(t);
            if (mats != null) foreach (var m in mats) if (m) DestroyImmediate(m);
            curveTex = null; mats = null; data = null;
        }

        void Init()
        {
            if (faceJson == null || shader == null) return;
            data = JsonUtility.FromJson<FaceData>(faceJson.text);
            if (data == null || data.eyes == null) return;
            curveTex = new Texture2D[4]; mats = new Material[12];
            for (int k = 0; k < 4; k++)
            {
                int w = k < 2 ? data.eyes[k].w : data.brows[k - 2].w;
                var t = new Texture2D(w, 1, TextureFormat.RGBAFloat, false, true) { wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear, hideFlags = HideFlags.DontSave };
                curveTex[k] = t;
            }
            for (int s = 0; s < 2; s++)
            {
                var rs = s == 0 ? eyeL : eyeR; var e = data.eyes[s];
                for (int m = 0; m < 5; m++) mats[s * 5 + m] = Bind(m < rs.Length ? rs[m] : null, m, curveTex[s], e.w, e.h);
                var b = data.brows[s];
                mats[10 + s] = Bind(s == 0 ? browL : browR, 5, curveTex[2 + s], b.w, b.h);
            }
            surpriseIris = surpriseIrisSize; cur = Preset(expression); vel = default(Pose);
            blinkTimer = Random.Range(blinkInterval.x, blinkInterval.y);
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
            var tgt = Preset(expression);
            if (dt > 0)
            {
                float st = Mathf.Max(0.01f, expressionSeconds);
                cur.lid = Mathf.SmoothDamp(cur.lid, tgt.lid, ref vel.lid, st);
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
                if (autoBlink && blinkPhase < 0) { blinkTimer -= dt; if (blinkTimer <= 0) { blinkPhase = 0; twice = Random.value < doubleBlinkChance; } }
                if (blinkPhase >= 0)
                {
                    blinkPhase += dt; float c = Mathf.Max(0.01f, closeSeconds), o = Mathf.Max(0.01f, openSeconds);
                    blink = blinkPhase < c ? blinkPhase / c : 1 - Mathf.Clamp01((blinkPhase - c) / o);
                    blink = blink * blink * (3 - 2 * blink);
                    if (blinkPhase >= c + o)
                    {
                        blink = 0;
                        if (twice) { twice = false; blinkPhase = 0; }
                        else { blinkPhase = -1; blinkTimer = Random.Range(blinkInterval.x, blinkInterval.y); }
                    }
                }
            }
            Apply();
        }

        void Apply()
        {
            if (data == null || mats == null) return;
            if (mouthRoot != null && mouthRoot.localScale.x != mouthSize) mouthRoot.localScale = new Vector3(mouthSize, mouthSize, 1f);
            Vector2 g = cur.gaze + gaze + mouseGaze; if (g.magnitude > gazeLimit) g = g.normalized * gazeLimit;
            for (int s = 0; s < 2; s++)
            {
                var e = data.eyes[s];
                float lid = Mathf.Clamp(cur.lid + (s == 0 ? lidAddL : lidAddR), -0.3f, 1f);
                lid = lid + blink * (1 - lid);
                float sm = Mathf.Clamp01(cur.smile + smileAdd), rs = Mathf.Clamp01(cur.lowerRaise + lowerRaiseAdd);
                WriteEyeCurve(curveTex[s], e, lid, sm, rs);
                for (int m = 0; m < 5; m++)
                {
                    var mat = mats[s * 5 + m]; if (mat == null) continue;
                    mat.SetFloat("_T", Mathf.Max(0, lid)); mat.SetFloat("_Smile", sm); mat.SetFloat("_Thin", lashThin); mat.SetFloat("_Follow", creaseFollow);
                    mat.SetVector("_Trim", new Vector4(lashTrim.x, Mathf.Max(lashTrim.x + 0.5f, lashTrim.y), e.xa / (float)Mathf.Max(1, e.w), e.xb / (float)Mathf.Max(1, e.w)));   // zw = 目頭・目じりの位置(0〜1)
                    mat.SetVector("_Offset", new Vector4(g.x, -g.y, 0, 0));   // 画像は下向きが +y
                    mat.SetVector("_Iris", new Vector4(e.irisX, e.irisY, cur.iris * irisSize, 0));
                }
                var b = data.brows[s];
                WriteBrowCurve(curveTex[2 + s], b, cur.browHeight + browHeightAdd, cur.browInner + browInnerAdd, cur.browArch + browArchAdd);
            }
        }

        void WriteEyeCurve(Texture2D t, EyeData e, float lid, float smile, float raise)
        {
            int w = e.w; float h = e.h;
            if (buf == null || buf.Length < w) buf = new Color[Mathf.Max(w, 256)];
            float loA = Lo(e, e.xa, raise), loB = Lo(e, e.xb, raise);
            for (int x = 0; x < w; x++)
            {
                float up0 = e.up[x], lo0 = e.lo[x], lo = Lo(e, x, raise);
                float k = Mathf.Clamp01((x - e.xa) / (float)Mathf.Max(1, e.xb - e.xa));
                float chord = loA + (loB - loA) * k;
                float closed = chord + (lo - chord) * (1 - 2 * smile) - smile * smileLift * (lo0 - up0);
                float u = up0 + lid * (closed - up0);
                lo = lo + Mathf.Max(0, lid) * smile * (closed - lo);
                lo = Mathf.Max(lo, u);
                buf[x] = new Color(u / h, lo / h, up0 / h, lo0 / h);
            }
            t.SetPixels(0, 0, w, 1, buf); t.Apply(false);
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
