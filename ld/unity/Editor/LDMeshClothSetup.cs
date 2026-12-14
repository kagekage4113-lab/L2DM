// 「LD > 13 スカート・ケープをつまめる網目の布にする (MeshCloth)」
//   Layout/autocloth_<部品名>.json(Python の ld/tools/autorig_meshcloth.py --to-layout が作る)がある部品の
//   OpenekoCloth を止めて(消さない)、LDMeshCloth を付ける。Play 中にマウスで裾をつまむと、たわんで持ち上がる。
//   先に「LD > 8 揺れもの」を済ませておく。今のシーンを壊さないよう、最初に「複製したシーンで試す」を選べる。
//   その布について行く落ち影・裏地(本体の LDSwayBend をまねしている絵、本体の子の落ち影)は、LDSwayFollow で
//   布の動きについて行かせる(古い揺れ LDSwayBend は止めるだけ。設定は残る)。何度押しても同じ形になる。
//   元に戻すときは「LD > 13b 網目の布を外す」(この時に止めた物・足した物を元に戻して、LDMeshCloth を外す)。
//   絵のかたまり(左右に分かれたケープなど)を見分けるには、部品の絵のテクスチャで Read/Write を有効にしておく。
//   スカートの後ろの布(skirt_back。データに tieTo がある)は、「前の布」に tieTo の部品の網目の布を入れる
//   (脚の奥にあり、横の端が前のスカートとつながる)。後ろの布自身は、前の布について行く絵としてはつながない。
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
            "データ " + files.Count + " 個を、同じ名前の部品に入れます(今の布 OpenekoCloth・古い揺れ LDSwayBend は止めるだけで、消しません)。\n" +
            "その布について行く落ち影・裏地も、布の動きについて行くようにします。\n\n" +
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
        var own = new HashSet<string>(files.Keys);       // 自分で網目の布になる部品(ほかの布について行く絵にはしない)
        var ties = new List<KeyValuePair<LDMeshCloth, LDMeshClothData>>();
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
            string linkNote = Switch(avatar.transform, part, kv.Value, own);
            if (!string.IsNullOrEmpty(d.tieTo)) ties.Add(new KeyValuePair<LDMeshCloth, LDMeshClothData>(part.GetComponent<LDMeshCloth>(), d));
            if (!string.IsNullOrEmpty(linkNote)) note = (string.IsNullOrEmpty(note) ? "" : note + " / ") + linkNote;
            if (sr.sprite && sr.sprite.texture && !sr.sprite.texture.isReadable)
                note = (string.IsNullOrEmpty(note) ? "" : note + " / ") + "絵の Read/Write が無効です(離れた絵のかたまりを見分けられません)";
            ok++;
            log.Add(kv.Key + ": 入れました" + (string.IsNullOrEmpty(note) ? "" : "(" + note + ")"));
        }
        // 後ろの布: 横の端を前の布につなぐ
        foreach (var t in ties)
        {
            var mc = t.Key; if (!mc) continue;
            var fp = OpenekoSetupEars.FindDeep(avatar.transform, t.Value.tieTo);
            var front = fp ? fp.GetComponent<LDMeshCloth>() : null;
            Undo.RecordObject(mc, "LD 網目の布");
            mc.frontCloth = front && front.enabled ? front : null;
            if (t.Value.tieShare > 0f) mc.tieShare = t.Value.tieShare;
            EditorUtility.SetDirty(mc);
            log.Add(mc.name + (mc.frontCloth ? ": 脚の奥の後ろの布として、" + t.Value.tieTo + " の横の端につなぎました"
                                             : ": 前の布 " + t.Value.tieTo + " が網目の布になっていないので、つながずに動かします"));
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
        int back, n = RemoveAll(avatar.transform, out back);
        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene());
        EditorUtility.DisplayDialog("LD", "網目の布を " + n + " 個外しました(止めていた揺れ・足した追従を " + back + " 個、元に戻しました)。", "OK");
    }

    /// <summary>部品を網目の布に替える(古い揺れ・今の布は止める。ついて行く絵もつなぐ)。何度押しても同じ形になる。
    /// 戻り値: ついて行く絵についての一言(無ければ null)。</summary>
    public static string Switch(Transform avatar, Transform part, TextAsset data, ICollection<string> own = null)
    {
        // ついて行く絵は、古い揺れを止める前に探す(古い揺れの「まねする相手」でつながっているため)
        var followers = LDFollowLink.Followers(avatar, part);
        if (own != null) followers.RemoveAll(t => own.Contains(t.name));   // 自分で網目の布になる絵(後ろの布など)は、ついて行かせない
        var mc = part.GetComponent<LDMeshCloth>();
        if (!mc) mc = Undo.AddComponent<LDMeshCloth>(part.gameObject);
        Undo.RecordObject(mc, "LD 網目の布");
        mc.data = data; mc.enabled = true;
        EditorUtility.SetDirty(mc);
        // この部品がほかの布について行く絵だったとき(LD > 8 でスカートについて行かせた後ろの布など)は、それを止める
        var follow = part.GetComponent<LDSwayFollow>();
        if (follow && follow.enabled) { Undo.RecordObject(follow, "LD 網目の布"); follow.enabled = false; EditorUtility.SetDirty(follow); LDFollowLink.Remember(mc, follow, false, "LD 網目の布"); }
        // 二重に動かないよう、古い揺れ・今の布は止める(消さない。LD > 13b で戻す)
        var old = part.GetComponent<LDSwayBend>();
        if (old && old.enabled) { Undo.RecordObject(old, "LD 網目の布"); old.enabled = false; EditorUtility.SetDirty(old); LDFollowLink.Remember(mc, old, false, "LD 網目の布"); }
        var cloth = part.GetComponent<OpenekoCloth>();
        if (cloth && cloth.enabled) { Undo.RecordObject(cloth, "LD 網目の布"); cloth.enabled = false; EditorUtility.SetDirty(cloth); LDFollowLink.Remember(mc, cloth, false, "LD 網目の布"); }
        int linked = 0;
        foreach (var f in followers)
            if (LDFollowLink.Link(f, part, "LD 網目の布")) linked++;
        if (followers.Count == 0) return null;
        return "ついて行く絵 " + followers.Count + " 個(" + string.Join("・", followers.ConvertAll(t => t.name)) + ")" + (linked > 0 ? "" : "は設定済み");
    }

    /// <summary>網目の布を外して、LD > 13 の前の形へ戻す。(外した数, 戻した数)</summary>
    public static int RemoveAll(Transform avatar, out int back)
    {
        int n = 0; back = 0;
        foreach (var mc in avatar.GetComponentsInChildren<LDMeshCloth>(true))
        {
            if (mc.setupDisabled.Count + mc.setupAdded.Count > 0) back += LDFollowLink.Restore(mc, "LD 網目の布を外す");
            else
            {
                // 覚えが無い(前の版の LD > 13 で入れた)ときは、止めてある今の布を動かす
                var cloth = mc.GetComponent<OpenekoCloth>();
                if (cloth && !cloth.enabled) { Undo.RecordObject(cloth, "LD 網目の布を外す"); cloth.enabled = true; EditorUtility.SetDirty(cloth); back++; }
            }
            Undo.DestroyObjectImmediate(mc); n++;
        }
        return n;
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
