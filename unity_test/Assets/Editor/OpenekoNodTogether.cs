// メニュー「Openeko > Nod: Hair And Ears Together (髪と耳を同時に動かす)」
// 頷くとき、前髪・横髪・後ろ髪・耳を、同じ向きに・同じタイミング(遅れなし)で下げる。
//  - 下がる割合は下の Together(顔の中身を 1 としたときの割合)。 押したあとも、OpenekoMotion の一覧で部品ごとに直せる。
//  - 元に戻したいときは、各部品の「下がる割合」を 0 に、または OpenekoMotion.cs.bak_20261106 を上書きする。
using System.Collections.Generic;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoNodTogether
{
    const float Together = 0.40f;        // 髪と耳が下がる割合(顔の中身=1。大きいほど深く下がる)
    static readonly string[] Names = {
        "hair_front (1)", "hair_front_L_Pivot", "hair_front_C_Pivot", "hair_front_R_Pivot",
        "hair_side_L_Pivot", "hair_side_R_Pivot", "hair_back", "ear_L_Pivot", "ear_R_Pivot",
    };

    [MenuItem("Openeko/旧ML2D/Nod: Hair And Ears Together (髪と耳を同時に動かす)")]
    public static void Run()
    {
        var motion = Object.FindObjectOfType<OpenekoMotion>();
        if (motion == null) { Debug.LogError("Openeko: OpenekoMotion が見つかりません。"); return; }
        var list = new List<OpenekoMotion.NodPart>(motion.nodParts ?? new OpenekoMotion.NodPart[0]);
        int n = 0;
        foreach (var name in Names)
        {
            Transform t = null;
            foreach (var x in Object.FindObjectsOfType<Transform>(true)) if (x.name == name) { t = x; break; }
            if (t == null) continue;
            OpenekoMotion.NodPart np = null;
            foreach (var p in list) if (p != null && p.part == t) { np = p; break; }
            if (np == null) { np = new OpenekoMotion.NodPart { part = t }; list.Add(np); }
            np.follow = Together; np.lag = 0f; n++;
        }
        // 古い名前(使っていない髪)で、後ろ髪が逆向きのまま残っていたら、同じ向きにそろえる
        foreach (var p in list)
            if (p != null && p.part != null && p.part.name.StartsWith("hair_back")) { p.follow = Together; p.lag = 0f; }
        Undo.RecordObject(motion, "Nod Together");
        motion.nodParts = list.ToArray();
        EditorUtility.SetDirty(motion);
        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene());
        Debug.Log("Openeko: 髪と耳を同時に下げる設定にしました(" + n + " 件。下がる割合 " + Together + "、遅れなし)。");
    }
}
