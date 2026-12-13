// 落ち影: 影を落とす物(スカート・前髪・あご など)の子に置き、受ける物(脚・顔・首)の形の中だけに出す。
// 影の形と濃さは ld.py が元の絵(R00)から測って作った画像。LD メニュー「11 影」で自動で付く。
// 揺れもの(LDSwayBend)の子なら、親と同じ揺れをまねする(copyFrom)。シェーダー: LD/Shadow
// 布の動きについて行く(LDSwayFollow)ときは、影の材質を絵(SpriteRenderer)に付ける。LDSwayFollow の網が毎フレーム
// それを写して描き、元の絵は描かない(二重に出ない)。「影を出す」もそのまま網に伝わる。
using UnityEngine;

namespace Openeko
{
    [DefaultExecutionOrder(130)]   // LDSwayBend(110)が網を作ったあと
    public class LDShadow : MonoBehaviour
    {
        [LDLabel("影を受ける物(この形の中だけに出る)")] public SpriteRenderer receiver;
        [LDLabel("影の濃さ(1=元の絵どおり)", 0f, 2f)] public float strength = 1f;
        [LDLabel("影を出す")] public bool show = true;

        Material mat; Renderer target; Sprite rsp;
        static readonly int W2L = Shader.PropertyToID("_MaskW2L"), ST = Shader.PropertyToID("_MaskST"), RC = Shader.PropertyToID("_MaskRect"),
                            MT = Shader.PropertyToID("_MaskTex"), SG = Shader.PropertyToID("_Strength");

        void Start()
        {
            var sh = Shader.Find("LD/Shadow");
            if (sh == null) { Debug.LogWarning("LD: シェーダー LD/Shadow が見つかりません(ビルドする時は Always Included Shaders に入れる)"); enabled = false; return; }
            var sr = GetComponent<SpriteRenderer>();
            var follow = GetComponent<LDSwayFollow>();
            var sway = follow != null && follow.enabled ? null : transform.Find(name + "_sway");
            mat = new Material(sh);
            if (sway != null && sway.GetComponent<MeshRenderer>() != null)
            {
                target = sway.GetComponent<MeshRenderer>();
                if (sr != null && sr.sprite != null) mat.mainTexture = sr.sprite.texture;
                target.sharedMaterial = mat;
            }
            else if (sr != null) { target = sr; sr.sharedMaterial = mat; }
            if (receiver != null && receiver.sprite != null)
            {
                rsp = receiver.sprite; var tex = rsp.texture; var r = rsp.textureRect; float ppu = rsp.pixelsPerUnit; var pv = rsp.pivot;
                mat.SetTexture(MT, tex);
                mat.SetVector(ST, new Vector4(ppu / tex.width, ppu / tex.height, (r.x + pv.x) / tex.width, (r.y + pv.y) / tex.height));
                mat.SetVector(RC, new Vector4(r.x / tex.width, r.y / tex.height, r.xMax / tex.width, r.yMax / tex.height));
            }
        }

        void LateUpdate()
        {
            if (mat == null) return;
            if (target == null)   // 古い揺れの網が消えたときは、絵に付け直す
            {
                var sr = GetComponent<SpriteRenderer>();
                if (sr == null) return;
                target = sr; sr.sharedMaterial = mat;
            }
            target.enabled = show && receiver != null;
            if (receiver == null) return;
            mat.SetMatrix(W2L, receiver.transform.worldToLocalMatrix);
            mat.SetFloat(SG, strength);
        }
    }
}
