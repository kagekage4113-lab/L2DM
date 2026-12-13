// メニュー「Openeko > ALL: 全部まとめて設定 …」
// アバターを組み立てて、目・まばたき・口パク・感情・動き・髪・視線…を、作り方メモ(2章)の順に全部つなぐ。
//  - 開いているシーンが Assets/Reimu の下なら霊夢用、それ以外はオペねこ用の設定を使う(OpenekoRoot)。
//  - 途中で失敗しても止めずに、次へ進む。最後に「どの手順で、エラーが何件出たか」を一覧にする。
//  - 一覧で ✕ の手順は、メニューを1つずつ押して、原因を調べる(Console のエラーを見る)。
//  - 耳(ケモミミ)は、人間のキャラでは動かさないので「耳なし」を使う。
using System.Collections.Generic;
using System.Text;
using UnityEditor;
using UnityEngine;

public static class OpenekoSetupAll
{
    class Step { public string label; public string menu; public Step(string l, string m) { label = l; menu = m; } }

    static int errCount;
    static void OnLog(string msg, string stack, LogType t) { if (t == LogType.Error || t == LogType.Exception || t == LogType.Assert) errCount++; }

    static List<Step> Steps(bool ears)
    {
        var s = new List<Step>();
        s.Add(new Step("1 組み立て", OpenekoRoot.IsReimu ? "Openeko/旧ML2D/Build Rough Avatar (Reimu)" : "Openeko/旧ML2D/Build Rough Avatar"));
        s.Add(new Step("2 目(白目・黒目・まつ毛)とまばたき", "Openeko/旧ML2D/Setup Eyes"));
        s.Add(new Step("3 頬", "Openeko/旧ML2D/Add Cheeks"));
        s.Add(new Step("3 胸・腕の揺れ", "Openeko/旧ML2D/Add Chest Physics"));
        s.Add(new Step("4 口パク", "Openeko/旧ML2D/Setup Lip Sync"));
        s.Add(new Step("4 字幕", "Openeko/旧ML2D/Add Subtitle"));
        s.Add(new Step("5 呼吸・頭の動き", "Openeko/旧ML2D/Setup Motion"));
        s.Add(new Step("6 うなずき", "Openeko/旧ML2D/Setup Nod"));
        if (ears) s.Add(new Step("6 耳", "Openeko/旧ML2D/Add Ears"));
        s.Add(new Step("6 あご", "Openeko/旧ML2D/Add Chin"));
        s.Add(new Step("6 首の連動", "Openeko/旧ML2D/Add Neck Link"));
        s.Add(new Step("7 前髪を塊に", "Openeko/旧ML2D/Add Hair Chunks"));
        s.Add(new Step("7 髪の継ぎ目", "Openeko/旧ML2D/Fix Hair Seam Order (前髪の断面を隠す重なり順)"));
        s.Add(new Step("7 毛先を支点に", "Openeko/旧ML2D/Set Hair Tip Pivots (前髪の回転軸を毛先側へ)"));
        s.Add(new Step("7 髪の付け根を登録", "Openeko/旧ML2D/Register Hair Pivots (髪の付け根を一覧に追加)"));
        s.Add(new Step("7 リボンを左右に分けて揺らす", "Openeko/旧ML2D/Add Ribbon Sway (リボンを左右に分けて揺らす)"));
        s.Add(new Step("8 うなずきで髪も一緒に動かす", "Openeko/旧ML2D/Nod: Hair And Ears Together (髪と耳を同時に動かす)"));
        s.Add(new Step("9 感情(7種)", "Openeko/旧ML2D/Setup Emotion"));
        s.Add(new Step("9 笑い目", "Openeko/旧ML2D/Setup Smile Eyes"));
        s.Add(new Step("10 まぶたを連続して動かす", "Openeko/旧ML2D/Setup Warp Lids (まぶたを連続して動かす)"));
        s.Add(new Step("11 あくび・ため息などのしぐさ", "Openeko/旧ML2D/Add Idle Gestures"));
        s.Add(new Step("12 視線に顔がついていく", "Openeko/旧ML2D/Add Gaze Follow"));
        s.Add(new Step("12 ちょっと横を向く(擬似)", "Openeko/旧ML2D/Add Head Turn (ちょっと横を向く)"));
        s.Add(new Step("13 Pythonからの受信", "Openeko/旧ML2D/Add Voice Receiver"));
        s.Add(new Step("14 プレイ中の反応", "Openeko/旧ML2D/Add Play React (プレイ中の反応)"));
        return s;
    }

    static void Run(bool ears)
    {
        string who = OpenekoRoot.IsReimu ? "霊夢(Assets/Reimu)" : "オペねこ(Assets/Openeko)";
        if (!EditorUtility.DisplayDialog("Openeko: 全部まとめて設定",
            "対象: " + who + "\n耳(ケモミミ): " + (ears ? "動かす" : "動かさない(人間)") +
            "\n\nシーンに Avatar がすでにあると、「作り直しますか?」と聞かれます。手で直した位置は失われます。\n" +
            "先にシーンを保存しておくと安心です。\n\n始めますか?", "始める", "やめる")) return;

        AssetDatabase.Refresh();   // 取り込み中の絵を読み込み終えてから始める
        var steps = Steps(ears); var rows = new List<string>(); int bad = 0;
        Application.logMessageReceived += OnLog;
        try
        {
            for (int i = 0; i < steps.Count; i++)
            {
                var st = steps[i];
                EditorUtility.DisplayProgressBar("Openeko: 全部まとめて設定", st.label, (float)i / steps.Count);
                errCount = 0; bool found = false;
                try { found = EditorApplication.ExecuteMenuItem(st.menu); }
                catch (System.Exception e) { Debug.LogError("Openeko(まとめて設定): " + st.label + " で例外: " + e.Message); errCount++; }
                if (!found) { rows.Add("✕ " + st.label + "  (メニューが見つかりません: " + st.menu + ")"); bad++; }
                else if (errCount > 0) { rows.Add("✕ " + st.label + "  (エラー " + errCount + " 件 → Console を見る)"); bad++; }
                else rows.Add("○ " + st.label);
                if (i == 0) AssetDatabase.Refresh();
            }
        }
        finally
        {
            Application.logMessageReceived -= OnLog;
            EditorUtility.ClearProgressBar();
        }
        var sb = new StringBuilder();
        sb.AppendLine("Openeko: 全部まとめて設定の結果(" + who + ")  ✕=" + bad + " 件");
        foreach (var r in rows) sb.AppendLine("  " + r);
        if (bad > 0) sb.AppendLine("✕ の手順は、同じ名前のメニューを1つずつ押して、Console のエラーを見る。(前の手順が失敗したせいで、あとの手順も ✕ になることがある。上から順に直す)");
        Debug.Log(sb.ToString());
        EditorUtility.DisplayDialog("Openeko: 全部まとめて設定", (bad == 0 ? "全部つながりました。\n" : "✕ が " + bad + " 件あります。\n") + "\n" + sb.ToString(), "OK");
    }

    [MenuItem("Openeko/旧ML2D/ALL: 全部まとめて設定 (人間: 耳なし)")]
    public static void RunNoEars() { Run(false); }

    [MenuItem("Openeko/旧ML2D/ALL: 全部まとめて設定 (ケモミミあり)")]
    public static void RunWithEars() { Run(true); }
}
