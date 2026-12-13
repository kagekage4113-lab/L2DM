// メニュー「Openeko > Fix Hair Seam Order (前髪の断面を隠す重なり順)」
// 前髪の土台(hair_front2_base)を、3つの塊(L/C/R)より手前に出す。
//  - 土台の下の端は、ぼかして透けるようにしてある。その下に塊が入り込んでいるので、塊が動いても断面の線が見えない。
//  - 土台の順番を 21 にする(塊は 18〜20 のまま)。 ほかの部品と同じ番号にならないよう、21 は空けてある。
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class OpenekoFixHairSeam
{
    [MenuItem("Openeko/旧ML2D/Fix Hair Seam Order (前髪の断面を隠す重なり順)")]
    public static void Run()
    {
        int n = 0;
        foreach (var sr in Object.FindObjectsOfType<SpriteRenderer>(true))
        {
            if (sr.sprite == null || sr.sprite.name != "hair_front2_base") continue;
            Undo.RecordObject(sr, "Fix Hair Seam Order");
            sr.sortingOrder = 21;
            EditorUtility.SetDirty(sr);
            n++;
        }
        if (n > 0) EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene());
        Debug.Log(n > 0 ? "Openeko: 前髪の土台を手前(順番21)にしました。" : "Openeko: hair_front2_base の絵を使った部品が見つかりません。");
    }
}
