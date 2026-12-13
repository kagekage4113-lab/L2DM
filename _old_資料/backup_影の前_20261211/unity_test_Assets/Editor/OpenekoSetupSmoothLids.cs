// メニュー「Openeko > Setup Smooth Lids (まぶたを滑らかに)」
// まばたきの絵(開き〜f4 の5枚)の間に、自動で作った「間のコマ」(_m0〜_m3)を挟んで、9枚にしてつなぐ。
//  - あくび・うとうと・ジト目などで、まぶたがゆっくり動いても、カクカクしなくなる。
//  - 間のコマの絵は Parts の eye_open_a/b_{lash,crease,opening}_m0〜m3.png(元の絵から作ってある)。
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoSetupSmoothLids
{
    static Sprite Load(string name) { return AssetDatabase.LoadAssetAtPath<Sprite>(OpenekoRoot.Dir + "/Parts/" + name + ".png"); }

    // 5枚 [開き, f1..f4] → 17枚(各コマの間に3枚ずつ: _s{k}_1〜3)。間のコマが足りなければ null
    static Sprite[] Build(Sprite[] frames)
    {
        if (frames == null || frames.Length < 5 || frames[1] == null) return null;
        string baseName = frames[1].name.Replace("_f1", "");
        var o = new Sprite[17];
        for (int k = 0; k < 5; k++)
        {
            if (frames[k] == null) return null;
            o[k * 4] = frames[k];
            if (k < 4)
                for (int j = 1; j <= 3; j++)
                {
                    var sp = Load(baseName + "_s" + k + "_" + j);
                    if (sp == null) return null;
                    o[k * 4 + j] = sp;
                }
        }
        return o;
    }

    [MenuItem("Openeko/旧ML2D/Setup Smooth Lids (まぶたを滑らかに)")]
    public static void Setup()
    {
        var blink = Object.FindObjectOfType<OpenekoBlink>();
        if (blink == null || blink.eyes == null) { Debug.LogError("Openeko: OpenekoBlink が見つかりません。"); return; }
        Undo.RecordObject(blink, "Setup Smooth Lids");
        int ok = 0;
        foreach (var e in blink.eyes)
        {
            if (e == null) continue;
            var l = Build(e.lashFrames); var c = Build(e.creaseFrames); var m = Build(e.openingFrames);
            if (l == null || c == null || m == null) { Debug.LogWarning("Openeko: 間のコマの絵が読み込めません(取り込み中かも)。少し待ってもう一度。"); continue; }
            e.lashFine = l; e.creaseFine = c; e.openingFine = m; ok++;
        }
        EditorUtility.SetDirty(blink);
        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene());
        Debug.Log("Openeko: まぶたを滑らかにしました(" + ok + " 個の目)。");
    }
}
