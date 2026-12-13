// メニュー「Openeko > Hair Back To Original (横髪だけの元の揺れに戻す)」
//  - たわむ揺れ(OpenekoHairSway)を、すべて外す(髪の絵も元に戻る)
//  - 前髪の「3つの塊」も、あれば外して、元の1枚に戻す
//  - OpenekoMotion の髪の揺れ(まとめて固いまま回る方式)を、Setup Motion の初期値に戻す
using System.Collections.Generic;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoHairRevert
{
    // 付け根の名前の頭 → (ゆらゆら角度, 重力で垂れる強さ, 頭の動きへの反応)
    static readonly (string key, float amb, float grav, float inertia)[] Defaults = {
        ("hair_back_new",  0.8f, 0.30f, 0.025f),
        ("hair_back",      0.8f, 0.30f, 0.025f),
        ("hair_side_L",    2.0f, 0.45f, 0.050f),
        ("hair_side_R",    2.0f, 0.45f, 0.050f),
        ("hair_front_new", 1.0f, 0.25f, 0.030f),
        ("hair_front",     1.0f, 0.25f, 0.030f),
    };

    [MenuItem("Openeko/旧ML2D/Hair Back To Original (横髪だけの元の揺れに戻す)")]
    public static void Run()
    {
        int removed = 0;
        foreach (var s in Object.FindObjectsOfType<OpenekoHairSway>(true))
        {
            Undo.DestroyObjectImmediate(s);        // 外すと、網も消えて絵が元に戻る
            removed++;
        }

        OpenekoSetupHairChunks.Remove();           // 前髪の塊があれば外す(なければ何もしない)

        var motion = Object.FindObjectOfType<OpenekoMotion>();
        int reset = 0;
        if (motion != null && motion.hair != null)
        {
            Undo.RecordObject(motion, "Hair Back To Original");
            foreach (var it in motion.hair)
            {
                if (it == null || it.pivot == null) continue;
                string n = it.pivot.name; if (n.EndsWith("_Pivot")) n = n.Substring(0, n.Length - 6);
                foreach (var d in Defaults)
                    if (n == d.key) { it.ambientDeg = d.amb; it.gravityFollow = d.grav; it.inertiaGain = d.inertia; it.smoothTime = 0.14f; reset++; break; }
            }
            EditorUtility.SetDirty(motion);
        }
        var scene = EditorSceneManager.GetActiveScene();
        EditorSceneManager.MarkSceneDirty(scene);
        Debug.Log("Openeko: たわむ揺れを " + removed + " 個外し、髪の揺れを初期値(横髪が主役)に戻しました(" + reset + " 本)。");
    }
}
