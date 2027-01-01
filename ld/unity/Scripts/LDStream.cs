// 配信用: OBS などの配信ソフトにキャラだけを映すために、背景を1色か透明に替え、ボタンや説明の文字を消す。
//   使い方: 再生して F11。押すたびに「そのまま → 1色 → 透明 → そのまま」と替わる。メニュー LD > 18 で付くシーン(scene_camera)には、初めから入っている。
//     1色  … OBS の「クロマキー」で抜く。Unity の再生画面でも、書き出したアプリでも使える。
//            色は緑・青・マゼンタから、そのキャラの服や髪が一番消えない物を自動で選ぶ(緑の服のキャラに緑を使わない)。
//     透明 … メニュー LD > 19 で書き出したアプリを、OBS の「ゲームキャプチャ」(透過を許可)で映す時だけ。Unity の再生画面では黒く見える。
//   押すまでは何も変えない。どのキャラも同じ決まり。
using System.Collections.Generic;
using UnityEngine;

namespace Openeko
{
    [DisallowMultipleComponent]
    public sealed class LDStream : MonoBehaviour
    {
        public enum Back { [InspectorName("そのまま")] Keep, [InspectorName("1色(クロマキー用)")] Color, [InspectorName("透明(書き出したアプリ用)")] Clear }
        public enum Key { [InspectorName("自動(キャラの色から選ぶ)")] Auto, [InspectorName("緑")] Green, [InspectorName("青")] Blue, [InspectorName("マゼンタ")] Magenta, [InspectorName("自分で決める")] Own }

        [LDLabel("背景を切り替えるキー")] public KeyCode key = KeyCode.F11;
        [LDLabel("再生した時の背景")] public Back back = Back.Keep;
        [LDLabel("1色にする時の色")] public Key color = Key.Auto;
        [LDLabel("自分で決める色")] public Color own = new Color(0f, 1f, 0f, 1f);
        [LDLabel("1色・透明の間は、ボタンと文字を消す")] public bool hideButtons = true;
        [Tooltip("配信に映したくない時は 0 にしてください。同じ説明は Console にも出ます。")]
        [LDLabel("切り替えた時の説明を出す時間(秒)", 0f, 10f)] public float noteSeconds = 4f;
        [LDLabel("映すカメラ(空なら Main Camera)")] public Camera cam;

        /// <summary>配信用の1色か透明の背景になっているか(まわりの明るさとは見なさない)。</summary>
        public static bool Plain { get; private set; }
        /// <summary>今の背景。</summary>
        public Back Now { get; private set; }
        /// <summary>今の背景の説明(OBS で何を選ぶか)。</summary>
        public string Note { get; private set; }

        // OBS のクロマキーの「緑・青・マゼンタ」と同じ色
        static readonly Color32[] Keys = { new Color32(0, 255, 0, 255), new Color32(0, 153, 255, 255), new Color32(255, 0, 255, 255) };
        static readonly string[] Names = { "緑", "青", "マゼンタ" };
        CameraClearFlags flags; Color was; bool saved, linkShown, rigShown, hidden; LDCameraLink link; LDRigPlayer rig; LDActor actor; bool listShown; float noteUntil; int auto = -1; string autoNote = "";

        void Start() { Note = ""; if (back != Back.Keep) Set(back); }
        void Update() { if (Input.GetKeyDown(key)) Set((Back)(((int)Now + 1) % 3)); }
        void OnDisable() { if (Now != Back.Keep) Set(Back.Keep); }

        /// <summary>背景を替える。Back.Keep で元へ戻る。</summary>
        public void Set(Back b)
        {
            if (cam == null) cam = Camera.main; if (cam == null) { Debug.LogWarning("LD 配信用: カメラがありません。", this); return; }
            if (!saved) { flags = cam.clearFlags; was = cam.backgroundColor; saved = true; }
            Now = b; Plain = b != Back.Keep;
            if (b == Back.Keep) { cam.clearFlags = flags; cam.backgroundColor = was; saved = false; Note = ""; }
            else
            {
                cam.clearFlags = CameraClearFlags.SolidColor;
                if (b == Back.Clear) { cam.backgroundColor = new Color(0f, 0f, 0f, 0f); Note = Application.isEditor ? "背景: 透明(Unity の再生画面では黒く見えます。LD > 19 で書き出したアプリで使ってください)" : "背景: 透明(OBS のゲームキャプチャで「透過を許可」を入れてください)"; }
                else { int k = color == Key.Auto ? Pick() : (int)color - 1; cam.backgroundColor = color == Key.Own ? own : (Color)Keys[k]; Note = color == Key.Own ? "背景: 自分で決めた色" : "背景: " + Names[k] + "(OBS のクロマキーで「" + Names[k] + "」を選んでください)" + (color == Key.Auto ? autoNote : ""); }
            }
            Hide(b != Back.Keep && hideButtons); noteUntil = Note == "" ? 0f : Time.realtimeSinceStartup + noteSeconds; if (Note != "") Debug.Log("LD 配信用: " + Note, this);
        }

        // 画面のボタンと文字。消す前に出ていた物だけを、戻す時に出す
        void Hide(bool on)
        {
            if (on == hidden) return; hidden = on;
            if (on) { link = FindObjectOfType<LDCameraLink>(); rig = FindObjectOfType<LDRigPlayer>(); if (link != null) { linkShown = link.showStatus; link.showStatus = false; } if (rig != null) { rigShown = rig.showButtons; rig.showButtons = false; } actor = FindObjectOfType<LDActor>(); if (actor != null) { listShown = actor.showList; actor.showList = false; } }
            else { if (link != null) link.showStatus = linkShown; if (rig != null) rig.showButtons = rigShown; if (actor != null) actor.showList = listShown; }
        }

        // ---------------------------------------------------------------- 色を選ぶ
        int Pick()
        {
            if (auto >= 0) return auto; var px = new List<Color32>(); var seen = new HashSet<Texture>();
            foreach (var r in FindObjectsOfType<SpriteRenderer>()) if (r.sprite != null && r.sprite.texture != null && seen.Add(r.sprite.texture)) Read(r.sprite.texture, px);
            foreach (var r in FindObjectsOfType<MeshRenderer>()) { var t = r.sharedMaterial != null ? r.sharedMaterial.mainTexture : null; if (t != null && seen.Add(t)) Read(t, px); }
            float lost, near; auto = Choose(px, out lost, out near); autoNote = lost <= 0f ? "" : "。似た色の所がうすくなるので、OBS の「類似性」を " + Mathf.Max(10, Mathf.FloorToInt((near - .08f) * 100f) * 10) + " に下げてください"; return auto;
        }

        // 縦横 6px ごとに1点読む(読めない設定の絵も、いったん描いてから読む)
        static void Read(Texture t, List<Color32> into)
        {
            var rt = RenderTexture.GetTemporary(t.width, t.height, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB); var old = RenderTexture.active; var all = new Texture2D(t.width, t.height, TextureFormat.RGBA32, false);
            try { Graphics.Blit(t, rt); RenderTexture.active = rt; all.ReadPixels(new Rect(0, 0, t.width, t.height), 0, 0); var c = all.GetPixels32(); for (int y = 3; y < t.height; y += 6) for (int x = 3; x < t.width; x += 6) { var q = c[y * t.width + x]; if (q.a > 200) into.Add(q); } }
            finally { RenderTexture.active = old; RenderTexture.ReleaseTemporary(rt); Destroy(all); }
        }

        /// <summary>緑(0)・青(1)・マゼンタ(2)のうち、抜いた時に消える所が一番少ない色。同じなら、キャラの色から一番遠い色。lost: それでも消える割合。near: 一番近い色までの近さ。</summary>
        public static int Choose(List<Color32> px, out float lost, out float near)
        {
            int best = 0; lost = 2f; near = -1f; if (px.Count == 0) { lost = 0f; near = 1f; return 0; }
            for (int k = 0; k < 3; k++)
            {
                float u, v; Chroma(Keys[k], out u, out v); int gone = 0; float n = 9f;
                foreach (var p in px) { float a, b; Chroma(p, out a, out b); float d = Mathf.Sqrt((a - u) * (a - u) + (b - v) * (b - v)); if (d < Edge) gone++; n = Mathf.Min(n, d); }
                float g = gone / (float)px.Count; if (g < lost - .0002f || g < lost + .0002f && n > near) { best = k; lost = g; near = n; }
            }
            return best;
        }
        const float Edge = .48f;   // OBS のクロマキーの初めの設定(類似性 400・滑らかさ 80)で、うすくなり始める色の近さ
        static void Chroma(Color32 c, out float u, out float v) { float r = c.r / 255f, g = c.g / 255f, b = c.b / 255f; u = -.1006f * r - .3386f * g + .4392f * b; v = .4392f * r - .3989f * g - .0403f * b; }   // BT.709 の色差

        void OnGUI() { if (Note != "" && Time.realtimeSinceStartup < noteUntil) GUI.Label(new Rect(10f, 10f, 900f, 24f), Note); }
    }
}
