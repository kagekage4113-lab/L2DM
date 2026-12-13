// メニュー「Openeko > Add Cheeks」: 頬(チーク)を左右に置く。すでにあるものは触らない(手で直した位置を壊さない)。
// 親は Face なので、首をかしげても頭と一緒に動く。位置と大きさは、置いたあとにSceneで直してよい。
using UnityEditor;
using UnityEngine;

public static class OpenekoSetupCheeks
{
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

    // 元絵(1369x1149)のピクセル座標 → ワールド座標(BuildAvatar と同じ)
    static Vector3 Px(float x, float y) { return new Vector3((x - 1369f / 2f) / 100f, (1149f / 2f - y) / 100f, 0f); }

    static void Make(Transform parent, string name, Sprite sp, Vector3 world, float scale, float alpha)
    {
        if (parent.Find(name) != null) { Debug.Log("Openeko: " + name + " はすでにあります(触りません)。"); return; }
        var g = new GameObject(name);
        Undo.RegisterCreatedObjectUndo(g, "Add Cheeks");
        g.transform.SetParent(parent, false);
        g.transform.position = world;
        g.transform.localScale = new Vector3(scale, scale, 1f);
        var sr = g.AddComponent<SpriteRenderer>();
        sr.sprite = sp;
        sr.sortingOrder = 13;                       // 顔(12)の上、髪(20)の下
        sr.color = new Color(1f, 1f, 1f, alpha);    // 薄さ。Inspectorの Color のA(アルファ)で変えられる
    }

    [MenuItem("Openeko/旧ML2D/Add Cheeks")]
    public static void Add()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { Debug.LogError("Openeko: シーンに Avatar が見つかりません。"); return; }
        var face = FindDeep(avatar.transform, "Face");
        if (face == null) { Debug.LogError("Openeko: Face が見つかりません。"); return; }
        var sp = AssetDatabase.LoadAssetAtPath<Sprite>(OpenekoRoot.Dir + "/Parts/cheek.png");
        if (sp == null)
        {
            if (OpenekoRoot.IsReimu) { Debug.Log("Openeko: 霊夢には頬の絵(cheek.png)がありません。顔の土台に赤みが入っているので、頬は飛ばします。"); return; }
            Debug.LogError("Openeko: cheek.png が読み込めません(取り込み中かも)。"); return;
        }
        Make(face, "cheek_L", sp, Px(588f, 372f), 0.13f, 0.7f);
        Make(face, "cheek_R", sp, Px(782f, 372f), 0.13f, 0.7f);
        Selection.activeGameObject = avatar;
        Debug.Log("Openeko: 頬を置きました。位置・大きさは、Sceneで cheek_L / cheek_R を動かして直してください。");
    }
}
