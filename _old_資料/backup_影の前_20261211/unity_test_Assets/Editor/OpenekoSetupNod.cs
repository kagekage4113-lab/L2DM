// メニュー「Openeko > Setup Nod」: 頷きで動かす部品(目・眉・口・頬・髪)を、OpenekoMotion に登録する。
//  - すでに登録済みの部品は、Inspector で調整した値(Follow)をそのまま残す。足りないものだけ足す。
//  - 頷きの考え方: 輪郭(face_base)は動かさず、目・眉・口・頬だけを下へずらす → うつむいて見える。
//    前髪は半分だけ下げ、後ろ髪は逆に少し上げる(頭が前へ倒れて見える)。
using System.Collections.Generic;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoSetupNod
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

    [MenuItem("Openeko/旧ML2D/Setup Nod")]
    public static void Setup()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        var m = avatar != null ? avatar.GetComponent<OpenekoMotion>() : null;
        if (m == null) { Debug.LogError("Openeko: 先に Openeko > Setup Motion を実行してください。"); return; }

        // 名前(候補) → 下がる割合
        var spec = new (string[] names, float follow, float lag)[]
        {
            (new[] { "eye_L" }, 1.0f, 0f), (new[] { "eye_R" }, 1.0f, 0f),
            (new[] { "brow_L" }, 1.1f, 0f), (new[] { "brow_R" }, 1.1f, 0f),
            (new[] { "mouth" }, 1.0f, 0f),
            (new[] { "cheek_L" }, 1.0f, 0f), (new[] { "cheek_R" }, 1.0f, 0f),
            // 髪は、顔より少し遅れてついてくる(lag)。前髪は、土台と3つの塊を同じ量・同じ遅れで動かす
            (new[] { "hair_front_new" }, 0.5f, 0.06f),
            (new[] { "hair_front (1)" }, 0.5f, 0.06f),
            (new[] { "hair_front_L_Pivot" }, 0.5f, 0.06f), (new[] { "hair_front_C_Pivot" }, 0.5f, 0.06f), (new[] { "hair_front_R_Pivot" }, 0.5f, 0.06f),
            (new[] { "hair_side_L" }, 0.3f, 0.08f), (new[] { "hair_side_R" }, 0.3f, 0.08f),
            (new[] { "hair_back_new", "hair_back" }, -0.3f, 0.10f),
        };

        var list = new List<OpenekoMotion.NodPart>();
        if (m.nodParts != null) list.AddRange(m.nodParts);
        int added = 0;
        foreach (var s in spec)
        {
            Transform t = null;
            foreach (var n in s.names) { t = FindDeep(avatar.transform, n); if (t != null) break; }
            if (t == null) continue;
            // 髪は「付け根の支点(_Pivot)」ごと動かす
            if (t.parent != null && t.parent.name.EndsWith("_Pivot")) t = t.parent;
            bool exists = false;
            foreach (var p in list) if (p != null && p.part == t) { exists = true; break; }
            if (exists)
            {
                foreach (var p in list) if (p != null && p.part == t && p.lag <= 0f && s.lag > 0f) p.lag = s.lag;   // 遅れだけ足す(数値は触らない)
                continue;
            }
            list.Add(new OpenekoMotion.NodPart { part = t, follow = s.follow, lag = s.lag });
            added++;
        }
        Undo.RecordObject(m, "Setup Nod");
        m.nodParts = list.ToArray();
        EditorUtility.SetDirty(m);
        EditorSceneManager.MarkSceneDirty(avatar.scene);
        Selection.activeGameObject = avatar;
        Debug.Log("Openeko: 頷きの準備ができました(追加 " + added + " 件 / 合計 " + list.Count + " 件)。Playして N キーで確認。深さは Openeko Motion の Nod Face Drop で調整。");
    }
}
