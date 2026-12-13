// メニュー「Openeko > Set Hair Tip Pivots (前髪の回転軸を毛先側へ)」
// 前髪の3つの塊(hair_front_L / _C / _R)の回転の軸を、ハイライトより下(毛先に近い所)へ移す。
//  - ハイライトまで一緒に動くと不自然なので、ハイライトは動かさず、毛先だけが揺れるようにする。
//  - 塊の絵の見た目の位置は変えない(軸だけを動かす)。再生を止めた状態で押す。
//  - 軸の高さ・横位置は、下の定数(元絵のピクセル座標)で変えられる。
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class OpenekoSetHairTipPivots
{
    // 塊の名前, 軸の x, 軸の y (元絵 hair_front2 のピクセル。左上が原点。ハイライトは 240 行目まで)
    static readonly (string key, float px, float py)[] Pivots = {
        ("L",  95f, 262f), ("C", 270f, 262f), ("R", 455f, 262f),
    };

    [MenuItem("Openeko/旧ML2D/Set Hair Tip Pivots (前髪の回転軸を毛先側へ)")]
    public static void Run()
    {
        if (Application.isPlaying) { Debug.LogError("Openeko: 再生を止めてから押してください。"); return; }
        int done = 0;
        foreach (var p in Pivots)
        {
            var chunk = FindByName("hair_front_" + p.key);
            var sr = chunk != null ? chunk.GetComponent<SpriteRenderer>() : null;
            var piv = chunk != null ? chunk.parent : null;
            if (sr == null || sr.sprite == null || piv == null || piv.name != "hair_front_" + p.key + "_Pivot")
            { Debug.LogWarning("Openeko: 前髪の塊が見つかりません(飛ばします): hair_front_" + p.key); continue; }

            var sp = sr.sprite; float ppu = sp.pixelsPerUnit; var pv = sp.pivot; float H = sp.rect.height;
            Vector3 world = sr.transform.TransformPoint(new Vector3((p.px - pv.x) / ppu, (H - p.py - pv.y) / ppu, 0f));
            world.z = piv.position.z;

            Undo.RecordObject(piv, "Set Hair Tip Pivots"); Undo.RecordObject(chunk, "Set Hair Tip Pivots");
            piv.localRotation = Quaternion.identity;
            var keep = chunk.position;                       // 絵の見た目の位置を覚えておく
            piv.position = world;                            // 軸を毛先側へ
            chunk.position = keep;                           // 絵は元の位置に戻す
            EditorUtility.SetDirty(piv); EditorUtility.SetDirty(chunk);
            done++;
        }
        if (done > 0) EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene());
        Debug.Log("Openeko: 前髪の回転軸を " + done + " 個、毛先側へ移しました。");
    }

    static Transform FindByName(string name)
    {
        foreach (var t in Object.FindObjectsOfType<Transform>(true)) if (t.name == name) return t;
        return null;
    }
}
