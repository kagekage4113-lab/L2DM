// メニュー「Openeko > Add Chest Physics」: body に胸のやわらかい動きを付ける。
// 胸の目印(chest_L / chest_R)を body の下に作る。すでにあるものは触らない。
// 目印の位置は、Scene画面で動かして、胸の中心に合わせる。
using UnityEditor;
using UnityEngine;
using Openeko;

public static class OpenekoSetupChest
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

    [MenuItem("Openeko/旧ML2D/Add Chest Physics")]
    public static void Add()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { Debug.LogError("Openeko: シーンに Avatar が見つかりません。"); return; }
        var body = FindDeep(avatar.transform, "body");
        if (body == null || body.GetComponent<SpriteRenderer>() == null) { Debug.LogError("Openeko: body(絵つき)が見つかりません。"); return; }
        var sp = body.GetComponent<SpriteRenderer>().sprite;
        if (sp == null) { Debug.LogError("Openeko: body に絵がありません。"); return; }

        var sb = body.GetComponent<OpenekoSoftBody>();
        if (sb == null) sb = Undo.AddComponent<OpenekoSoftBody>(body.gameObject);

        // 胸の初期位置: 体の絵(376x372px)の中の、だいたいの場所(左上が原点)
        Transform Mark(string name, float px, float py)
        {
            var t = body.Find(name);
            if (t != null) return t;
            var g = new GameObject(name);
            Undo.RegisterCreatedObjectUndo(g, "Add Chest Physics");
            g.transform.SetParent(body, false);
            float ppu = sp.pixelsPerUnit;
            var r = sp.textureRect; var pv = sp.pivot;
            g.transform.localPosition = new Vector3((px - pv.x) / ppu, ((r.height - py) - pv.y) / ppu, 0f);
            return g.transform;
        }
        sb.chestL = Mark("chest_L", 105f, 170f);
        sb.chestR = Mark("chest_R", 270f, 170f);
        // 腕の目印(腕のまん中あたり)
        if (sb.armL == null) sb.armL = Mark("arm_L", 45f, 245f);
        if (sb.armR == null) sb.armR = Mark("arm_R", 330f, 245f);
        EditorUtility.SetDirty(sb);
        Selection.activeGameObject = body.gameObject;
        Debug.Log("Openeko: 胸の動きを付けました。Sceneで chest_L / chest_R を胸の中心に、arm_L / arm_R を腕のまん中に動かして、Playして B キーで確認してください。");
    }
}
