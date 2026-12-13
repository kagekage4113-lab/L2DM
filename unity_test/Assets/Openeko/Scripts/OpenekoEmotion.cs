// 感情(Emotion)の切り替え: 感情の名前(natural / joy / angry / sorrow / cold / shame / mutter)を受け取って、
//   眉の絵・頬の赤み・耳の姿勢・首かしげ・視線・頷き・胸のはずみ・待機の口 を、まとめて切り替える。
// 感情ごとの設定は Inspector の「感情ごとの設定」で数値を直せる。 セットアップ: メニュー「Openeko > Setup Emotion」
// 外から: SetEmotion("joy")   /   テスト: 数字キー 1〜7 (上から順に) と 0 (ふつう)
// 気持ち悪い動きになったら、このコンポーネントのチェックを外すだけで、切り替えをやめる(最後の状態が残る)。
using System;
using UnityEngine;

namespace Openeko
{
    [DisallowMultipleComponent]
    public class OpenekoEmotion : MonoBehaviour
    {
        [Serializable]
        public class Preset
        {
            public string name = "natural";          // 感情の名前
            public string[] aliases;                 // 別の呼び名(Python側の名前のゆれ用)
            public Sprite browLSprite;               // 左(画面の左)の眉の絵
            public Sprite browRSprite;               // 右の眉の絵
            public float browOffsetY = 0f;           // 眉の上下(プラス=上へ。0.01 = 元絵で1px)
            [Range(-20f, 20f)] public float browTiltDeg = 0f; // 眉の傾き(プラス=眉頭が下がる=怒り / マイナス=眉頭が上がる=悲しい)
            [Range(0, 3)] public int lidLevel = 0;            // まぶたの下がり(0=ふつう 1=少し 2=半分(ジト目) 3=ほとんど閉じる)
            [Range(0f, 1f)] public float cheekAlpha = 0.7f;   // 頬の赤みの濃さ
            [Range(0f, 1f)] public float earDroop = 0f;       // 耳をずっと倒しておく度合い
            [Range(0f, 1f)] public float earPerk = 0f;        // 耳をずっと立てておく度合い
            [Range(-20f, 20f)] public float tiltDeg = 0f;     // 首かしげの角度(プラス=左 / マイナス=右)
            public string gaze = "";                 // 視線(left / right / up / down / camera。空=触らない)
            [Range(0f, 2f)] public float nodStrength = 0f;    // 切り替わるとき頷く強さ(0=頷かない)
            [Range(1, 3)] public int nodTimes = 1;            // 頷く回数
            [Range(0f, 2f)] public float bounce = 0f;         // 切り替わるときの胸のはずみ(0=なし)
            public Sprite restMouth;                 // 話していないときの口の絵(空=そのまま)
            public bool eyesClosedHold = false;      // 目を閉じたままにする(寝るときなど)
            [Range(0f, 5f)] public float earTwitchSeconds = 0f; // この感情のあいだ、耳をぴくぴくさせる間隔(秒。0=しない)
            public bool smileEyes = false;           // 笑い目(^ ^)にする。上まつ毛のアーチだけを出す
        }

        [Header("つなぎ先(自動で探す)")]
        public SpriteRenderer browL, browR, cheekL, cheekR;
        public OpenekoEars ears;
        public OpenekoMotion motion;
        public OpenekoGaze gaze;
        public OpenekoBlink blink;
        public OpenekoLipSync lipSync;
        public OpenekoSoftBody softBody;

        [Header("感情ごとの設定")]
        public Preset[] presets;

        [Header("全体")]
        [Range(0f, 3f)] public float strength = 1f;  // 感情の強さ(全体の倍率)。小さいと控えめ、大きいと大げさ
        public float lidSeconds = 0.09f;             // 感情が変わるとき、まぶたが動く秒数(小さいほど速い)
        public string startEmotion = "natural";
        public float blendSeconds = 0.25f;           // 頬の赤みと眉の上下が切り替わる速さ(大きいほどゆっくり)
        public float autoReturnSeconds = 0f;         // この秒数たつとふつうに戻る(0=戻さない)
        public bool testKeys = true;                 // 数字キー 1〜7 で切り替え / 0 でふつう

        [NonSerialized] public string current = "";

        float cheekTarget = 0.7f, cheekNow = 0.7f, cheekVel;
        float browTarget, browNow, browVel, browApplied;
        float browTiltTarget, browTiltNow, browTiltVel;
        Quaternion browBaseRotL = Quaternion.identity, browBaseRotR = Quaternion.identity;
        float returnAt = -1f;
        Sprite originalRest;
        bool ready; int holdState;
        float twitchEvery, nextTwitchAt;

        static Transform FindDeep(Transform root, string name)
        {
            if (root.name == name) return root;
            for (int i = 0; i < root.childCount; i++)
            {
                var r = FindDeep(root.GetChild(i), name);
                if (r != null) return r;
            }
            return null;
        }

        SpriteRenderer Sr(string name)
        {
            var t = FindDeep(transform, name);
            return t != null ? t.GetComponent<SpriteRenderer>() : null;
        }

        void OnEnable()
        {
            if (browL == null) browL = Sr("brow_L");
            if (browR == null) browR = Sr("brow_R");
            if (cheekL == null) cheekL = Sr("cheek_L");
            if (cheekR == null) cheekR = Sr("cheek_R");
            if (ears == null) ears = GetComponent<OpenekoEars>();
            if (motion == null) motion = GetComponent<OpenekoMotion>();
            if (gaze == null) gaze = FindObjectOfType<OpenekoGaze>();
            if (blink == null) blink = FindObjectOfType<OpenekoBlink>();
            if (lipSync == null) lipSync = FindObjectOfType<OpenekoLipSync>();
            if (softBody == null) softBody = FindObjectOfType<OpenekoSoftBody>();
            if (lipSync != null) originalRest = lipSync.restSprite;
            if (cheekL != null) cheekNow = cheekTarget = cheekL.color.a;
            if (browL != null) browBaseRotL = browL.transform.localRotation;
            if (browR != null) browBaseRotR = browR.transform.localRotation;
            ready = true;
        }

        void Start() { if (!string.IsNullOrEmpty(startEmotion)) SetEmotion(startEmotion); }

        void OnDisable()
        {
            if (browApplied != 0f)
            {
                if (browL != null) browL.transform.localPosition -= new Vector3(0f, browApplied, 0f);
                if (browR != null) browR.transform.localPosition -= new Vector3(0f, browApplied, 0f);
                browApplied = 0f;
            }
            if (browL != null) browL.transform.localRotation = browBaseRotL;
            if (browR != null) browR.transform.localRotation = browBaseRotR;
            ready = false;
        }

        Preset Find(string tag)
        {
            if (presets == null || string.IsNullOrEmpty(tag)) return null;
            string k = tag.Trim().ToLowerInvariant();
            foreach (var p in presets)
            {
                if (p == null) continue;
                if (!string.IsNullOrEmpty(p.name) && p.name.Trim().ToLowerInvariant() == k) return p;
                if (p.aliases != null)
                    foreach (var a in p.aliases)
                        if (!string.IsNullOrEmpty(a) && a.Trim().ToLowerInvariant() == k) return p;
            }
            return null;
        }

        // 外から呼べる: 感情を切り替える(見つからない名前は、ふつう(natural)にする)
        public void SetEmotion(string tag)
        {
            var p = Find(tag);
            if (p == null)
            {
                p = Find("natural");
                if (p == null) { Debug.LogWarning("Openeko: 感情の設定が見つかりません: " + tag); return; }
            }
            Apply(p);
        }

        public void SetEmotionByIndex(int index)
        {
            if (presets == null || index < 0 || index >= presets.Length || presets[index] == null) return;
            Apply(presets[index]);
        }

        void Apply(Preset p)
        {
            bool changed = current != p.name;
            current = p.name;
            if (browL != null && p.browLSprite != null) browL.sprite = p.browLSprite;
            if (browR != null && p.browRSprite != null) browR.sprite = p.browRSprite;
            float k = strength;
            browTarget = p.browOffsetY * k;
            browTiltTarget = p.browTiltDeg * k;
            var nat = Find("natural");
            float cheekBase = nat != null ? nat.cheekAlpha : 0.7f;
            cheekTarget = Mathf.Clamp01(cheekBase + (p.cheekAlpha - cheekBase) * k);      // ふつうの濃さからの差を、強さ倍する
            if (ears != null) ears.SetPosture(p.earDroop * k, p.earPerk * k);
            if (motion != null) motion.SetTilt(p.tiltDeg * k);
            if (blink != null) blink.SetLid(Mathf.Clamp(Mathf.RoundToInt(p.lidLevel * Mathf.Max(1f, k)), 0, 3), lidSeconds);
            if (gaze != null && !string.IsNullOrEmpty(p.gaze)) gaze.SetGazeByName(p.gaze);
            if (lipSync != null) lipSync.SetRestSprite(p.restMouth != null ? p.restMouth : originalRest);
            twitchEvery = p.earTwitchSeconds * (strength > 0.01f ? 1f / Mathf.Max(1f, strength) : 1f);
            if (twitchEvery > 0f) nextTwitchAt = Time.time + 0.4f;
            int hm = p.smileEyes ? 2 : (p.eyesClosedHold ? 1 : 0);
            if (blink != null && hm != holdState) { blink.SetHold(hm > 0, hm == 2, lidSeconds); holdState = hm; }   // 変わるときだけ(まばたきの途中を邪魔しない)
            if (changed)
            {
                if (motion != null && p.nodStrength > 0f) motion.Nod(p.nodStrength, p.nodTimes);
                if (softBody != null && p.bounce > 0f) softBody.Bounce(p.bounce);
            }
            returnAt = (autoReturnSeconds > 0f && p.name != "natural") ? Time.time + autoReturnSeconds : -1f;
        }

        void Update()
        {
            if (!ready) return;
            if (testKeys && presets != null)
            {
                if (Input.GetKeyDown(KeyCode.Alpha0)) SetEmotion("natural");
                for (int i = 0; i < 9 && i < presets.Length; i++)
                    if (Input.GetKeyDown(KeyCode.Alpha1 + i)) SetEmotionByIndex(i);
            }
            if (returnAt > 0f && Time.time >= returnAt) { returnAt = -1f; SetEmotion("natural"); }

            // 感情のあいだ、耳を繰り返しぴくぴくさせる
            if (ears != null && twitchEvery > 0f && Time.time >= nextTwitchAt)
            {
                ears.Twitch();
                nextTwitchAt = Time.time + twitchEvery * UnityEngine.Random.Range(0.7f, 1.4f);
            }
        }

        void LateUpdate()
        {
            if (!ready) return;
            float sm = Mathf.Max(0.01f, blendSeconds);
            cheekNow = Mathf.SmoothDamp(cheekNow, cheekTarget, ref cheekVel, sm);
            if (cheekL != null) { var c = cheekL.color; c.a = cheekNow; cheekL.color = c; }
            if (cheekR != null) { var c = cheekR.color; c.a = cheekNow; cheekR.color = c; }

            browNow = Mathf.SmoothDamp(browNow, browTarget, ref browVel, sm);
            browTiltNow = Mathf.SmoothDamp(browTiltNow, browTiltTarget, ref browTiltVel, sm);
            if (browL != null) browL.transform.localRotation = browBaseRotL * Quaternion.Euler(0f, 0f, -browTiltNow);   // 左の眉は、眉頭(右端)が下がる向きに回す
            if (browR != null) browR.transform.localRotation = browBaseRotR * Quaternion.Euler(0f, 0f, browTiltNow);
            float d = browNow - browApplied;                 // 差分だけ動かす(頷きなど、他の動きを邪魔しない)
            if (Mathf.Abs(d) > 1e-6f)
            {
                if (browL != null) browL.transform.localPosition += new Vector3(0f, d, 0f);
                if (browR != null) browR.transform.localPosition += new Vector3(0f, d, 0f);
                browApplied = browNow;
            }
        }
    }
}
