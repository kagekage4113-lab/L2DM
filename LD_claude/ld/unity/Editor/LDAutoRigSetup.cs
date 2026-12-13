// 「LD > 12 自動リギング 横髪を中心線で揺らす (AutoRig)」
//   Layout/autorig_<部品名>.json(Python の ld/tools/autorig_export.py --to-layout が作る)を、
//   同じ名前の部品の OpenekoHair に入れる。入れると、背骨が絵の中心線に沿って曲がる。
//   先に「LD > 8 揺れもの」を済ませておく(OpenekoHair が付いていて、旧方式の LDSwayBend と OpenekoMotion の髪の回転が外れている状態)。
//   今のシーンを壊さないよう、最初に「複製したシーンで試す」を選べる。元に戻すときは「LD > 12b 自動リギングを外す」。
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class LDAutoRigSetup
{
    const string Prefix = "autorig_";

    [MenuItem("LD/12 自動リギング 横髪を中心線で揺らす (AutoRig)", false, 12)]
    public static void Apply()
    {
        if (EditorApplication.isPlayingOrWillChangePlaymode) { Debug.LogWarning("LD: Play を止めてから押してください。"); return; }
        var avatar = GameObject.Find("Avatar_LD");
        if (!avatar) { EditorUtility.DisplayDialog("LD", "シーンに Avatar_LD がありません。先に「LD > 1 組み立て」を押してください。", "OK"); return; }
        var files = FindData();
        if (files.Count == 0)
        {
            EditorUtility.DisplayDialog("LD", "自動リギングのデータ(" + Prefix + "<部品名>.json)が " + OpenekoRoot.Dir + "/Layout/ にありません。\n\n" +
                "Python で次を実行してから、install でコピーしてください:\npython ld/tools/autorig_export.py --char <キャラ> --part <部品名> --out <確認用フォルダ> --to-layout", "OK");
            return;
        }
        var scene = EditorSceneManager.GetActiveScene();
        int choice = EditorUtility.DisplayDialogComplex("LD 自動リギング",
            "データ " + files.Count + " 個を、同じ名前の髪の部品に入れます。\n\n" +
            "「複製して試す」: 今のシーンを別名(" + Path.GetFileNameWithoutExtension(scene.path) + "_autorig)で保存して開き、そちらに入れます。元のシーンは変わりません。",
            "複製して試す", "やめる", "このシーンに入れる");
        if (choice == 1) return;
        if (choice == 0)
        {
            if (string.IsNullOrEmpty(scene.path)) { EditorUtility.DisplayDialog("LD", "このシーンはまだ保存されていません。先に保存してください。", "OK"); return; }
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            string copy = Path.Combine(Path.GetDirectoryName(scene.path), Path.GetFileNameWithoutExtension(scene.path) + "_autorig.unity").Replace('\\', '/');
            if (File.Exists(copy) && !EditorUtility.DisplayDialog("LD", copy + " があります。上書きしますか?", "上書き", "やめる")) return;
            if (!EditorSceneManager.SaveScene(scene, copy, true)) { EditorUtility.DisplayDialog("LD", "シーンを複製できませんでした: " + copy, "OK"); return; }
            EditorSceneManager.OpenScene(copy);
            avatar = GameObject.Find("Avatar_LD");
            if (!avatar) return;
        }

        int ok = 0; var log = new List<string>();
        foreach (var kv in files)
        {
            var part = OpenekoSetupEars.FindDeep(avatar.transform, kv.Key);
            if (!part) { log.Add(kv.Key + ": 部品がシーンにありません"); continue; }
            var hair = part.GetComponent<OpenekoHair>();
            if (!hair) { log.Add(kv.Key + ": OpenekoHair が付いていません(先に「LD > 8 揺れもの」)"); continue; }
            var sr = part.GetComponent<SpriteRenderer>();
            string reason, note = null;
            var d = LDAutoRigData.Parse(kv.Value, out reason);
            if (d != null) reason = d.Check(sr ? sr.sprite : null, out note);
            if (reason != null) { log.Add(kv.Key + ": 入れませんでした(" + reason + ")"); continue; }
            // 二重に動かないよう、旧方式が残っていたら外す
            var old = part.GetComponent<LDSwayBend>();
            if (old) Undo.DestroyObjectImmediate(old);
            Undo.RecordObject(hair, "LD 自動リギング");
            hair.autoRig = kv.Value;
            EditorUtility.SetDirty(hair);
            ok++;
            log.Add(kv.Key + ": 入れました" + (string.IsNullOrEmpty(note) ? "" : "(" + note + ")"));
        }
        // OpenekoMotion の髪の回転に同じ部品が残っていたら外す(残ると二重に動く)
        var motion = avatar.GetComponent<OpenekoMotion>();
        if (motion && motion.hair != null)
        {
            var parts = new HashSet<Transform>();
            foreach (var kv in files)
            {
                var p = OpenekoSetupEars.FindDeep(avatar.transform, kv.Key);
                if (!p || !p.GetComponent<OpenekoHair>() || p.GetComponent<OpenekoHair>().autoRig == null) continue;
                parts.Add(p); if (p.parent && p.parent.name == kv.Key + "_Pivot") parts.Add(p.parent);
            }
            int before = motion.hair.Length;
            var kept = System.Array.FindAll(motion.hair, item => item != null && item.pivot && !parts.Contains(item.pivot));
            if (kept.Length != before)
            {
                Undo.RecordObject(motion, "LD 自動リギング");
                motion.hair = kept; EditorUtility.SetDirty(motion);
                log.Add("OpenekoMotion の髪の回転から " + (before - kept.Length) + " 個外しました(二重に動かないため)");
            }
        }
        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene());
        string msg = "自動リギング: " + ok + " / " + files.Count + " 個\n\n" + string.Join("\n", log) +
                     "\n\n部品を選ぶと、シーンビューに絵の中心線(水色)と背骨が出ます。Play で揺れを確かめてください。";
        Debug.Log("LD: " + msg.Replace("\n\n", "\n"));
        EditorUtility.DisplayDialog("LD 自動リギング", msg, "OK");
    }

    [MenuItem("LD/12b 自動リギングを外す (今まで通りの直線の背骨に戻す)", false, 13)]
    public static void Remove()
    {
        if (EditorApplication.isPlayingOrWillChangePlaymode) { Debug.LogWarning("LD: Play を止めてから押してください。"); return; }
        var avatar = GameObject.Find("Avatar_LD");
        if (!avatar) return;
        int n = 0;
        foreach (var h in avatar.GetComponentsInChildren<OpenekoHair>(true))
        {
            if (h.autoRig == null) continue;
            Undo.RecordObject(h, "LD 自動リギングを外す"); h.autoRig = null; EditorUtility.SetDirty(h); n++;
        }
        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene());
        EditorUtility.DisplayDialog("LD", "自動リギングを " + n + " 個外しました。", "OK");
    }

    // Layout/autorig_<部品名>.json を集める(部品名 → TextAsset)
    static Dictionary<string, TextAsset> FindData()
    {
        var res = new Dictionary<string, TextAsset>();
        string dir = OpenekoRoot.Dir + "/Layout";
        if (!AssetDatabase.IsValidFolder(dir)) return res;
        foreach (var guid in AssetDatabase.FindAssets("t:TextAsset", new[] { dir }))
        {
            string path = AssetDatabase.GUIDToAssetPath(guid);
            if (Path.GetDirectoryName(path).Replace('\\', '/') != dir) continue;
            string file = Path.GetFileNameWithoutExtension(path);
            if (!file.StartsWith(Prefix) || Path.GetExtension(path) != ".json") continue;
            var ta = AssetDatabase.LoadAssetAtPath<TextAsset>(path);
            if (ta) res[file.Substring(Prefix.Length)] = ta;
        }
        return res;
    }
}
