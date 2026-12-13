// メニュー「Openeko > Add Head Turn (ちょっと横を向く)」: 顔と体が、少しだけ横を向く動きを入れる(擬似。10〜15度くらい)。
//  - 手前の部品ほど大きく、奥の部品は逆向きに少し動かす。数字は、あとから Openeko Head Turn の「動かす部品」で直せる。
//  - 何回押してもよい(部品の一覧は作り直す。手で直した数字は初期値に戻る)。
using System.Collections.Generic;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoSetupHeadTurn
{
    // 名前の前置き, 横ずれ(0.01=1px), 横の細り
    static readonly (string prefix, float shift, float narrow)[] Table = {
        ("mouth",       0.11f, 0f),
        ("eye_",        0.11f, 0f),
        ("brow_",       0.11f, 0f),
        ("cheek_",      0.10f, 0f),
        ("nose",        0.10f, 0f),
        ("face_base",   0.08f, 0.0f),   // 鼻は顔の土台の絵に入っている。口・目は、これとほぼ同じ量で動かす(差が大きいと、鼻と口がずれて見える)
        ("hair_front",  0.08f, 0.02f),
        ("hair_side_",  0.05f, 0.02f),
        ("hair_tube_",  0.05f, 0f),
        ("hair_back",  -0.04f, 0.02f),
        ("ribbon",     -0.05f, 0.01f),
        ("neck",        0.03f, 0.02f),
        ("body",        0.03f, 0.03f),
    };

    [MenuItem("Openeko/旧ML2D/Add Head Turn (ちょっと横を向く)")]
    public static void Add()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { Debug.LogError("Openeko: シーンに Avatar が見つかりません。"); return; }
        var ht = avatar.GetComponent<OpenekoHeadTurn>();
        if (ht == null) ht = Undo.AddComponent<OpenekoHeadTurn>(avatar);
        Undo.RecordObject(ht, "Add Head Turn");
        var list = new List<OpenekoHeadTurn.Part>();
        // 子を持つ「まとまり」(eye_L など)は、その親だけ動かす。中の部品は一緒に動く。
        foreach (var t in avatar.GetComponentsInChildren<Transform>(true))
        {
            if (t == avatar.transform || t.name.EndsWith("Pivot") || t.name == "Face") continue;
            // 目の中の部品(white, iris, mask…)・塊(…_L_Pivot の子)は、親が動けば付いてくるので、名前の前置きが合うものだけ拾う
            string n = t.name;
            foreach (var row in Table)
            {
                if (!n.StartsWith(row.prefix)) continue;
                if (n.Contains("_warp") || n.Contains("_Pivot")) break;
                // 親が登録済みなら、二重に動かさない
                bool parentIn = false;
                for (var q = t.parent; q != null && q != avatar.transform; q = q.parent)
                    foreach (var e in list) if (e.part == q) parentIn = true;
                if (parentIn) break;
                list.Add(new OpenekoHeadTurn.Part { part = t, 横ずれ = row.shift, 横の細り = row.narrow });
                break;
            }
        }
        // 霊夢: 目・眉・口・頬は円柱で回す(顔の外にはみ出さない)。口の横ずれは「半幅×sin(角度)」≒ 顔の土台の横ずれ(0.08)に合わせる
        if (OpenekoRoot.IsReimu)
        {
            Transform fb = null;
            foreach (var t in avatar.GetComponentsInChildren<Transform>(true)) if (t.name.StartsWith("face_base")) { fb = t; break; }
            ht.顔の土台 = fb;
            ht.顔の幅の割合 = 0.83f;
            ht.最大の角度 = 3.7f;
            foreach (var e in list)
            {
                string n = e.part.name;
                if (n.StartsWith("eye_") || n.StartsWith("brow_") || n.StartsWith("mouth") || n.StartsWith("cheek_") || n.StartsWith("nose")) e.円柱 = true;
            }
            // 視線の「向いた側を大きく」は円柱と喧嘩する(目が大きくなってはみ出す)ので切る
            var g = Object.FindObjectOfType<OpenekoGaze>();
            if (g != null) { Undo.RecordObject(g, "Head Turn"); g.turnLook = false; g.faceShiftX = Mathf.Min(g.faceShiftX, 0.04f); EditorUtility.SetDirty(g); }
        }
        ht.部品 = list.ToArray();
        ht.gaze = Object.FindObjectOfType<OpenekoGaze>();
        EditorUtility.SetDirty(ht);
        EditorSceneManager.MarkSceneDirty(avatar.scene);
        Selection.activeGameObject = avatar;
        Debug.Log("Openeko: 顔と体が少し横を向く設定を入れました(" + list.Count + " 個)。Play して、, (左) / . (右) / / (正面) キーで試せます。強さは Openeko Head Turn の「動かす部品」で直せます。");
    }
}
