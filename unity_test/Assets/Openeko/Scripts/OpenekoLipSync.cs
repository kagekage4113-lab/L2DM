// 口パク: uLipSync が判定した母音(A/I/U/E/O)に合わせて、口のSpriteを切り替える。
//  - 口の開き具合(縦)と横幅は、母音ごとの目標値へ「少しずつ」近づける(パッと変えない)
//  - 母音が替わるとき、前の口の絵と新しい口の絵を、短い時間かけて重ねて切り替える(クロスフェード)
// 使い方は、メニュー「Openeko > Setup Lip Sync」で自動設定される(手で設定しなくてよい)。
using UnityEngine;

namespace Openeko
{
    [DisallowMultipleComponent]
    public class OpenekoLipSync : MonoBehaviour
    {
        [Header("つなぐもの")]
        public uLipSync.uLipSync lipSync;      // 音声を解析して母音を出す部品(同じオブジェクトに付ける)
        public SpriteRenderer mouth;           // 口の絵を表示する部品

        [Header("口の差分(Sprite)")]
        public Sprite closed;
        public Sprite a, i, u, e, o;

        [Header("開き具合の調整")]
        [Range(0f, 1f)] public float closeVolume = 0.05f;   // これより小さい音は「閉じた口」にする
        [Range(0f, 1f)] public float fullVolume = 0.35f;    // この大きさで、口が全開になる
        public float attackSeconds = 0.04f;                 // 口が開くときの速さ(小さいほど速い)
        public float releaseSeconds = 0.10f;                // 口が閉じるときの速さ(大きいほどゆっくり)
        [Range(0.05f, 1f)] public float minOpenScaleY = 0.4f; // 開き始めの口の高さ(全開=1)

        [Header("母音ごとの大きさ(X=横幅, Y=縦の開き の倍率。1=そのまま)")]
        public Vector2 scaleA = new Vector2(1f, 1f);
        public Vector2 scaleI = new Vector2(0.85f, 0.45f);   // 「い」は歯が出すぎないよう、薄く開く程度にする
        public Vector2 scaleU = new Vector2(1f, 1f);
        public Vector2 scaleE = new Vector2(1f, 1f);
        public Vector2 scaleO = new Vector2(1f, 1f);

        [Header("切り替えの滑らかさ")]
        public float shapeSeconds = 0.05f;      // 横幅と縦の目標値へ近づく速さ(大きいほどゆっくり変わる)
        public float crossFadeSeconds = 0.05f;  // 口の絵を重ねて切り替える時間(0で、パッと切り替わる)
        public float minHoldSeconds = 0.05f;    // 口の形(母音)を替える最短の間隔(ちらつき防止)

        [Header("喋っていないときの口(表情で差し替える。空なら closed)")]
        public Sprite restSprite;

        [Header("テスト用(Tキーで鳴らす)")]
        public AudioClip testClip;

        // カメラや録画した演技の口(LDFaceDrive が毎コマ入れる。強さ 0 なら今までと同じ)。声が鳴っている間は、声のほうを使う
        [System.NonSerialized] public float driveWeight, driveOpen;
        [System.NonSerialized] public string driveVowel = "";

        // 声の生の大きさ(RMS)から、口の開き(0〜1)を決める部品(LDSpeak)。無い時・負の数が返った時は、今までの開き方
        [System.NonSerialized] public System.Func<float, float, float> opener;
        [System.NonSerialized] public string sayVowel = "";      // 音なしで言っている文の母音(言っていなければ空)

        // 会話のプログラムから届いた口(LDTalk が毎コマ入れる)。talkOn の間は、開きをこの値にする。talkVowel が空なら、母音は今までどおり uLipSync が聞き分けた物
        [System.NonSerialized] public bool talkOn, talkQuiet;      // talkQuiet: 声を途中で止めた後に、uLipSync に残った最後の音の大きさで口が開いたままになるのを防ぐ
        [System.NonSerialized] public AudioSource talkSource;       // ここがまた鳴り始めたら、talkQuiet は自分で切れる
        [System.NonSerialized] public float talkOpen;
        [System.NonSerialized] public string talkVowel = "";

        // 口の形を LDMouth が作っている間は true。絵の重ね替えと大きさの変更をやめ、下の4つを渡すだけにする
        [System.NonSerialized] public bool shaped;
        /// <summary>いま出す口の絵・喋っていない時の口の絵</summary>
        public Sprite Next { get; private set; }
        public Sprite Rest { get; private set; }
        /// <summary>開き具合(0〜1)と、母音ごとの大きさ</summary>
        public float Open { get; private set; }
        public Vector2 Size { get; private set; } = Vector2.one;

        string phoneme = "-";
        float targetVolume = 0f, rawVolume = 0f;
        float smooth = 0f;
        float lastChange = -10f;
        Sprite current;
        Sprite vowelSprite;
        Vector3 baseScale = Vector3.one;
        Vector2 shape = Vector2.one;         // いま表示している横幅/縦の倍率(目標へ近づけていく)

        SpriteRenderer prev;                 // クロスフェードで、消えていくほうの口
        float fade = 1f;                     // 0→1。1で切り替え完了

        void Awake()
        {
            if (mouth != null)
            {
                baseScale = mouth.transform.localScale;
                var g = new GameObject("mouth_prev");
                g.transform.SetParent(mouth.transform, false);
                prev = g.AddComponent<SpriteRenderer>();
                prev.sortingLayerID = mouth.sortingLayerID;
                prev.sortingOrder = mouth.sortingOrder - 1;
                prev.flipX = mouth.flipX;
                prev.color = new Color(1f, 1f, 1f, 0f);
            }
        }

        void OnEnable()
        {
            if (lipSync == null) lipSync = GetComponent<uLipSync.uLipSync>();
            if (lipSync != null) lipSync.onLipSyncUpdate.AddListener(OnLipSyncUpdate);
        }

        void OnDisable()
        {
            if (lipSync != null) lipSync.onLipSyncUpdate.RemoveListener(OnLipSyncUpdate);
        }

        public void OnLipSyncUpdate(uLipSync.LipSyncInfo info)
        {
            phoneme = info.phoneme;
            targetVolume = info.volume; rawVolume = info.rawVolume > 0f || info.volume <= 0f ? info.rawVolume : Mathf.Pow(10f, info.volume - 2.5f);      // 生の大きさを入れない呼び方でも動くように、逆算する
        }

        // 表情の切り替え側から呼ぶ: 喋っていないときの口を替える
        public void SetRestSprite(Sprite s) { restSprite = s; }

        Sprite VowelSprite() { return VowelSprite(phoneme); }
        Sprite VowelSprite(string name)
        {
            switch ((name ?? "").ToUpperInvariant())
            {
                case "A": return a;
                case "I": return i;
                case "U": return u;
                case "E": return e;
                case "O": return o;
                default: return null;      // N や無音
            }
        }

        Vector2 VowelScale(Sprite sp)
        {
            if (sp == a) return scaleA;
            if (sp == i) return scaleI;
            if (sp == u) return scaleU;
            if (sp == e) return scaleE;
            if (sp == o) return scaleO;
            return Vector2.one;
        }

        static float Follow(float tau, float dt)
        {
            return tau <= 0.0001f ? 1f : 1f - Mathf.Exp(-dt / tau);
        }

        void Update()
        {
            if (testClip != null && Input.GetKeyDown(KeyCode.T))
            {
                var src = GetComponent<AudioSource>();
                if (src != null) { src.Stop(); src.clip = testClip; src.Play(); }
                // ついでに、視線とまばたきのテストも一緒に動かす
                var gz = FindObjectOfType<OpenekoGaze>(); if (gz != null) gz.PlayTest();
                var bl = FindObjectOfType<OpenekoBlink>(); if (bl != null) bl.BlinkNow();
                var sub = FindObjectOfType<OpenekoSubtitle>(); if (sub != null) sub.Play();
            }
            if (mouth == null) return;
            float dt = Time.deltaTime;

            // 音の大きさをなめらかに追う(開くときは速く、閉じるときはゆっくり)
            if (talkQuiet && (talkSource == null || talkSource.isPlaying)) talkQuiet = false;
            float targetVolume = talkOn || talkQuiet ? 0f : this.targetVolume;
            smooth = Mathf.Lerp(smooth, targetVolume, Follow(targetVolume > smooth ? attackSeconds : releaseSeconds, dt));

            Sprite rest = restSprite != null ? restSprite : closed;
            float open01 = Mathf.Clamp01((smooth - closeVolume) / Mathf.Max(0.0001f, fullVolume - closeVolume));

            float byTalk = opener != null ? opener(talkOn || talkQuiet ? 0f : rawVolume, dt) : -1f; if (byTalk >= 0f) open01 = byTalk;
            bool saying = opener != null && !string.IsNullOrEmpty(sayVowel);

            // カメラの口: 声が鳴っていない時だけ
            bool byFace = !talkOn && driveWeight > 0.01f && smooth <= closeVolume && !saying && !(byTalk > 0.02f);
            if (byFace) open01 = string.IsNullOrEmpty(driveVowel) ? 0f : Mathf.Clamp01(driveOpen);

            if (talkOn) open01 = Mathf.Clamp01(talkOpen);

            // 母音の形は、最短の間隔を空けて替える
            var v = byFace ? VowelSprite(driveVowel) : talkOn && !string.IsNullOrEmpty(talkVowel) ? VowelSprite(talkVowel) : saying ? VowelSprite(sayVowel) : VowelSprite();
            if (talkOn && v == null && vowelSprite == null) v = a;      // まだ母音が分からない、話し始め
            if (v != null && v != vowelSprite && Time.time - lastChange >= minHoldSeconds)
            {
                vowelSprite = v;
                lastChange = Time.time;
            }

            Sprite next = (open01 <= 0.02f || vowelSprite == null) ? rest : vowelSprite;

            Next = next; Rest = rest; Open = next == rest ? 0f : open01; Size = next == rest ? Vector2.one : VowelScale(next);
            if (shaped)
            {
                current = next; fade = 1f; shape = Vector2.one; mouth.sprite = next != null ? next : mouth.sprite; mouth.color = Color.white; mouth.transform.localScale = baseScale;
                if (prev != null) prev.color = new Color(1f, 1f, 1f, 0f);
                return;
            }

            // 口の絵の切り替え: 前の絵を残して、重ねながら入れ替える
            if (next != null && next != current)
            {
                if (current != null && crossFadeSeconds > 0.0001f && prev != null)
                {
                    prev.sprite = current;
                    prev.color = new Color(1f, 1f, 1f, 1f - Mathf.Clamp01(fade));   // 途中で替わっても、見た目が飛ばないように
                    fade = 0f;
                }
                else
                {
                    fade = 1f;
                }
                mouth.sprite = next;
                current = next;
            }
            if (fade < 1f)
            {
                fade = Mathf.Min(1f, fade + dt / Mathf.Max(0.0001f, crossFadeSeconds));
                mouth.color = new Color(1f, 1f, 1f, fade);
                if (prev != null) prev.color = new Color(1f, 1f, 1f, 1f - fade);
            }
            else
            {
                mouth.color = Color.white;
                if (prev != null) prev.color = new Color(1f, 1f, 1f, 0f);
            }

            // 横幅と縦の開き: 母音ごとの目標値へ、少しずつ近づける
            Vector2 target = (current == rest) ? Vector2.one : VowelScale(current);
            float openY = (current == rest) ? 1f : Mathf.Lerp(minOpenScaleY, 1f, open01);
            Vector2 goal = new Vector2(target.x, target.y * openY);
            shape = Vector2.Lerp(shape, goal, Follow(shapeSeconds, dt));
            mouth.transform.localScale = new Vector3(baseScale.x * shape.x, baseScale.y * shape.y, baseScale.z);
        }
    }
}
