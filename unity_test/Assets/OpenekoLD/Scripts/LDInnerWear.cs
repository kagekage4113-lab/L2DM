// 衣装(インナー)の色を変える。生地の色ひとつ。線・陰影・透明度は元の絵のまま(シェーダー LD/InnerWear)。
// 色はこの絵(SpriteRenderer)だけに渡す(MaterialPropertyBlock)。共有の材質や元の画像には焼き込まないので、
// 別のアバターや別の衣装に色が移らない。色はシーンに保存され、開き直しても同じ色になる。
// LD メニュー「12 衣装の色」で自動で付く(ld.py が書いた Layout/innerwear_color.json の数値)。
// 再生中に色を変えるときは SetColor / ResetColor を呼ぶか、Inspector で変える。
using UnityEngine;

namespace Openeko
{
    [ExecuteAlways, DisallowMultipleComponent, RequireComponent(typeof(SpriteRenderer))]
    public class LDInnerWear : MonoBehaviour
    {
        [LDLabel("衣装ID")] public string garmentId = "";
        [LDLabel("色を変える(オフ=元の絵の色)")] public bool recolor;
        [LDLabel("色")] public Color color = Color.white;
        [LDLabel("元の色に戻す(チェックすると戻る)")] public bool resetToOriginal;

        [Header("元の絵から測った値(ld.py が書く。ふつうは触らない)")]
        [LDLabel("元の色")] public Color originalColor = Color.white;
        [LDLabel("生地の明るさ", 0.05f, 1f)] public float baseLum = 1f;
        [LDLabel("線とみなす暗さ(下)", 0f, 1f)] public float lineLo = 0.25f;
        [LDLabel("線とみなす暗さ(上)", 0f, 1f)] public float lineHi = 0.5f;
        [LDLabel("影の深さ", 0.01f, 1f)] public float depth = 0.2f;
        [LDLabel("暗い色でも残す影の幅", 0f, 0.5f)] public float minShade = 0.12f;
        [LDLabel("一番濃い影の明るさ", 0f, 0.3f)] public float floorLum = 0.02f;

        static readonly int On = Shader.PropertyToID("_IWOn"), HSL = Shader.PropertyToID("_IWHSL"), Base = Shader.PropertyToID("_IWBase"),
                            Line = Shader.PropertyToID("_IWLine"), Shade = Shader.PropertyToID("_IWShade");
        MaterialPropertyBlock mpb; Material runtimeMat; int lastHash;

        // 元の絵から測った値だけを覚えておく(組み直しで色を戻す時に、測った値は新しい方を使うため)
        public struct Measured
        {
            string id; Color orig; float b, lo, hi, d, ms, fl;
            public Measured(LDInnerWear w) { id = w.garmentId; orig = w.originalColor; b = w.baseLum; lo = w.lineLo; hi = w.lineHi; d = w.depth; ms = w.minShade; fl = w.floorLum; }
            public void Restore(LDInnerWear w) { w.garmentId = id; w.originalColor = orig; w.baseLum = b; w.lineLo = lo; w.lineHi = hi; w.depth = d; w.minShade = ms; w.floorLum = fl; }
        }

        public void SetColor(Color c) { color = c; recolor = true; Apply(); }
        public void ResetColor() { color = originalColor; recolor = false; Apply(); }

        void OnEnable() { EnsureMaterial(); Apply(); }
        void OnValidate() { if (resetToOriginal) { resetToOriginal = false; color = originalColor; recolor = false; } lastHash = 0; Apply(); }
        void Update() { if (Hash() != lastHash) Apply(); }

        void OnDisable()
        {
            var sr = GetComponent<SpriteRenderer>();
            if (sr != null) sr.SetPropertyBlock(null);
            if (runtimeMat != null) { if (sr != null && sr.sharedMaterial == runtimeMat) sr.sharedMaterial = null; DestroyImmediate(runtimeMat); runtimeMat = null; }
        }

        // 「12 衣装の色」が材質(LD/InnerWear)を付ける。付いていない時(古いシーンなど)は、再生中だけこの絵専用の材質を作る
        void EnsureMaterial()
        {
            var sr = GetComponent<SpriteRenderer>();
            if (sr == null) return;
            var m = sr.sharedMaterial;
            if (m != null && m.shader != null && m.shader.name == "LD/InnerWear") return;
            if (!Application.isPlaying) { Debug.LogWarning("LD: 衣装の材質が LD/InnerWear ではありません。「LD > 12 衣装の色」を押してください: " + name); return; }
            var sh = Shader.Find("LD/InnerWear");
            if (sh == null) { Debug.LogWarning("LD: シェーダー LD/InnerWear が見つかりません(ビルドする時は Always Included Shaders に入れる)"); return; }
            runtimeMat = new Material(sh) { hideFlags = HideFlags.DontSave }; sr.sharedMaterial = runtimeMat;
        }

        int Hash()
        {
            unchecked
            {
                int h = recolor ? 1 : 0;
                h = h * 31 + color.GetHashCode(); h = h * 31 + baseLum.GetHashCode(); h = h * 31 + lineLo.GetHashCode(); h = h * 31 + lineHi.GetHashCode();
                h = h * 31 + depth.GetHashCode(); h = h * 31 + minShade.GetHashCode(); h = h * 31 + floorLum.GetHashCode();
                return h == 0 ? 1 : h;
            }
        }

        public void Apply()
        {
            var sr = GetComponent<SpriteRenderer>();
            if (sr == null) return;
            if (mpb == null) mpb = new MaterialPropertyBlock();
            sr.GetPropertyBlock(mpb);
            float h, s, l; ToHSL(color, out h, out s, out l);
            mpb.SetFloat(On, recolor ? 1f : 0f);
            mpb.SetVector(HSL, new Vector4(h, s, l, 0));
            mpb.SetFloat(Base, baseLum);
            mpb.SetVector(Line, new Vector4(lineLo, lineHi, 0, 0));
            mpb.SetVector(Shade, new Vector4(depth, minShade, floorLum, 0));
            sr.SetPropertyBlock(mpb);
            lastHash = Hash();
        }

        // innerwear.py の _rgb2hsl と同じ(色はガンマのままの値で扱う)
        static void ToHSL(Color c, out float h, out float s, out float l)
        {
            float mx = Mathf.Max(c.r, Mathf.Max(c.g, c.b)), mn = Mathf.Min(c.r, Mathf.Min(c.g, c.b)); l = (mx + mn) / 2f;
            if (mx - mn < 1e-6f) { h = 0; s = 0; return; }
            float d = mx - mn; s = l > 0.5f ? d / (2f - mx - mn) : d / (mx + mn);
            if (mx == c.r) h = (c.g - c.b) / d + (c.g < c.b ? 6f : 0f);
            else if (mx == c.g) h = (c.b - c.r) / d + 2f;
            else h = (c.r - c.g) / d + 4f;
            h /= 6f;
        }
    }
}
