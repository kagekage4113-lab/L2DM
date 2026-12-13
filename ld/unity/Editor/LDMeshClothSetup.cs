// 「LD > 13 スカート・ケープをつまめる網目の布にする (MeshCloth)」
//   Layout/autocloth_<部品名>.json(Python の ld/tools/autorig_meshcloth.py --to-layout が作る)がある部品の
//   OpenekoCloth を止めて(消さない)、LDMeshCloth を付ける。Play 中にマウスで裾をつまむと、たわんで持ち上がる。
//   先に「LD > 8 揺れもの」を済ませておく。今のシーンを壊さないよう、最初に「複製したシーンで試す」を選べる。
//   元に戻すときは「LD > 13b 網目の布を外す」(LDMeshCloth を外して、OpenekoCloth を動かす)。
//   絵のかたまり(左右に分かれたケープなど)を見分けるには、部品の絵のテクスチャで Read/Write を有効にしておく。
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class LDMeshClothSetup
{
    const string Prefix = "autocloth_";

    [MenuItem("LD/13 スカート・ケープをつまめる網目の布にする (MeshCloth)", false, 14)]
    public static void Apply()
    {
        if (EditorApplication.isPlayingOrWillChangePlaymode) { Debug.LogWarning("LD: Play を止めてから押してください。"); return; }
        var avatar = GameObject.Find("Avatar_LD");
        if (!avatar) { EditorUtility.DisplayDialog("LD", "シーンに Avatar_LD がありません。先に「LD > 1 組み立て」を押してください。", "OK"); return; }
        var files = FindData();
        if (files.Count == 0)
        {
            EditorUtility.DisplayDialog("LD", "網目の布のデータ(" + Prefix + "<部品名>.json)が " + OpenekoRoot.Dir + "/Layout/ にありません。\n\n" +
                "ld.py build で、布に割り振られた部品(スカート・ケープなど)は自動で作られます。build と install をやり直してください。\n" +
                "作られないときは、build の report.md の「要確認」に理由が出ています。", "OK");
            return;
        }
        var scene = EditorSceneManager.GetActiveScene();
        int choice = EditorUtility.DisplayDialogComplex("LD 網目の布",
            "データ " + files.Count + " 個を、同じ名前の部品に入れます(今の布 OpenekoCloth は止めるだけで、消しません)。\n\n" +
            "「複製して試す」: 今のシーンを別名(" + Path.GetFileNameWithoutExtension(scene.path) + "_meshcloth)で保存して開き、そちらに入れます。元のシーンは変わりません。",
            "複製して試す", "やめる", "このシーンに入れる");
        if (choice == 1) return;
        if (choice == 0)
        {
            if (string.IsNullOrEmpty(scene.path)) { EditorUtility.DisplayDialog("LD", "このシーンはまだ保存されていません。先に保存してください。", "OK"); return; }
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            string copy = Path.Combine(Path.GetDirectoryName(scene.path), Path.GetFileNameWithoutExtension(scene.path) + "_meshcloth.unity").Replace('\\', '/');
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
            var sr = part.GetComponent<SpriteRenderer>();
            if (!sr) { log.Add(kv.Key + ": 絵(SpriteRenderer)がありません"); continue; }
            if (part.GetComponent<OpenekoHair>()) { log.Add(kv.Key + ": 髪として動いている部品なので入れませんでした"); continue; }
            // 「LD > 8 揺れもの」と同じく、Assets/LD/ の部品の絵は透明度を読めるようにする(絵が同じかの確認と、かたまりの見分けに使う)
            if (sr.sprite && sr.sprite.texture && !sr.sprite.texture.isReadable)
            {
                string path = AssetDatabase.GetAssetPath(sr.sprite);
                var importer = AssetImporter.GetAtPath(path) as TextureImporter;
                if (importer && path.StartsWith("Assets/LD/")) { importer.isReadable = true; importer.SaveAndReimport(); }
            }
            string reason, note = null;
            var d = LDMeshClothData.Parse(kv.Value, out reason);
            if (d != null) reason = d.Check(sr.sprite, out note);
            if (reason != null) { log.Add(kv.Key + ": 入れませんでした(" + reason + ")"); continue; }
            // 二重に動かないよう、旧方式は外す・今の布は止める
            var old = part.GetComponent<LDSwayBend>();
            if (old) Undo.DestroyObjectImmediate(old);
            var cloth = part.GetComponent<OpenekoCloth>();
            if (cloth && cloth.enabled) { Undo.RecordObject(cloth, "LD 網目の布"); cloth.enabled = false; EditorUtility.SetDirty(cloth); }
            var mc = part.GetComponent<LDMeshCloth>();
            if (!mc) mc = Undo.AddComponent<LDMeshCloth>(part.gameObject);
            Undo.RecordObject(mc, "LD 網目の布");
            mc.data = kv.Value; mc.enabled = true;
            EditorUtility.SetDirty(mc);
            if (sr.sprite && sr.sprite.texture && !sr.sprite.texture.isReadable)
                note = (string.IsNullOrEmpty(note) ? "" : note + " / ") + "絵の Read/Write が無効です(離れた絵のかたまりを見分けられません)";
            ok++;
            log.Add(kv.Key + ": 入れました" + (string.IsNullOrEmpty(note) ? "" : "(" + note + ")"));
        }
        // つまむ道具に、網目の布をつまむ設定があることを知らせる
        var poke = avatar.GetComponent<LDPoke>();
        if (!poke) log.Add("つまんで試すには「LD > 9 つまんで揺らす」で LDPoke を付けてください");
        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene());
        string msg = "網目の布: " + ok + " / " + files.Count + " 個\n\n" + string.Join("\n", log) +
                     "\n\nPlay して、マウスの左ボタンで裾を押したまま上へ動かすと、つまんで持ち上げられます。部品を選んで「網をシーンビューに出す」をオンにすると網と固定点(黄)が見えます。";
        Debug.Log("LD: " + msg.Replace("\n\n", "\n"));
        EditorUtility.DisplayDialog("LD 網目の布", msg, "OK");
    }

    [MenuItem("LD/13b 網目の布を外す (今までの布 OpenekoCloth に戻す)", false, 15)]
    public static void Remove()
    {
        if (EditorApplication.isPlayingOrWillChangePlaymode) { Debug.LogWarning("LD: Play を止めてから押してください。"); return; }
        var avatar = GameObject.Find("Avatar_LD");
        if (!avatar) return;
        int n = 0;
        foreach (var mc in avatar.GetComponentsInChildren<LDMeshCloth>(true))
        {
            var cloth = mc.GetComponent<OpenekoCloth>();
            if (cloth && !cloth.enabled) { Undo.RecordObject(cloth, "LD 網目の布を外す"); cloth.enabled = true; EditorUtility.SetDirty(cloth); }
            Undo.DestroyObjectImmediate(mc); n++;
        }
        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene());
        EditorUtility.DisplayDialog("LD", "網目の布を " + n + " 個外しました。", "OK");
    }

    // Layout/autocloth_<部品名>.json を集める(部品名 → TextAsset)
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
