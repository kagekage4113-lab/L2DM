// メニュー「Openeko > Register Hair Pivots (髪の付け根を一覧に追加)」
// Avatar の中から、名前が「hair_…_Pivot」の付け根を探して、OpenekoMotion の髪の一覧に足す。
//  - すでに一覧にあるものは、そのまま(数値も触らない)。足りないものだけ追加する。
//  - 前髪を自分で分けて「hair_front_L_Pivot」のような名前の付け根を作った場合も、これで揺れるようになる。
//  - 初期値は名前で決める: front(前髪) / side(横髪) / back(後ろ髪)。足したあとは Inspector で自由に直せる。
using System.Collections.Generic;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoHairRegister
{
    [MenuItem("Openeko/旧ML2D/Register Hair Pivots (髪の付け根を一覧に追加)")]
    public static void Register() { Run(true); }

    internal static int Run(bool log)
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        var motion = Object.FindObjectOfType<OpenekoMotion>();
        if (avatar == null || motion == null) { if (log) Debug.LogError("Openeko: Avatar か OpenekoMotion が見つかりません。"); return 0; }

        var items = new List<OpenekoMotion.HairItem>(motion.hair ?? new OpenekoMotion.HairItem[0]);
        var have = new HashSet<Transform>();
        foreach (var it in items) if (it != null && it.pivot != null) have.Add(it.pivot);

        int added = 0, idx = items.Count;
        foreach (var t in avatar.GetComponentsInChildren<Transform>(true))
        {
            string n = t.name;
            if (!n.StartsWith("hair_") || !n.EndsWith("_Pivot") || have.Contains(t)) continue;
            string low = n.ToLowerInvariant();
            float amb, grav, inertia;
            if (low.Contains("back")) { amb = 0.8f; grav = 0.30f; inertia = 0.025f; }
            else if (low.Contains("side")) { amb = 2.0f; grav = 0.45f; inertia = 0.050f; }
            else { amb = 1.8f; grav = 0.25f; inertia = 0.050f; }        // front など
            items.Add(new OpenekoMotion.HairItem { pivot = t, ambientDeg = amb, gravityFollow = grav, inertiaGain = inertia, smoothTime = 0.14f, phase = 0.9f * (idx++) });
            have.Add(t); added++;
        }
        if (added > 0)
        {
            Undo.RecordObject(motion, "Register Hair Pivots");
            motion.hair = items.ToArray();
            EditorUtility.SetDirty(motion);
            EditorSceneManager.MarkSceneDirty(avatar.scene);
        }
        if (log) Debug.Log(added > 0 ? "Openeko: 髪の付け根を " + added + " 本、一覧に足しました。揺れは OpenekoMotion の「髪」で調整できます。" : "Openeko: 足りない付け根はありませんでした(すべて登録済み)。");
        return added;
    }
}
