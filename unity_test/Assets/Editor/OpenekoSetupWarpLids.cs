// メニュー「Openeko > Setup Warp Lids (まぶたを連続して動かす)」
// まつ毛と二重の線を「網」にして、コマの間を連続して動かす(絵の切り替えをやめる)。目の開きの切り抜きも、形を補間して作る。
//  - まず「間のコマ」(17コマ)をつなぎ(Setup Smooth Lids と同じ)、そのあと動きのデータ(LidWarp/eye_a_warp.bytes など)をつなぐ。
//  - 元に戻したいとき: Openeko Blink の各目の「Warp Data」を空にする(従来のコマ切り替えに戻る)。
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoSetupWarpLids
{
    [MenuItem("Openeko/旧ML2D/Setup Warp Lids (まぶたを連続して動かす)")]
    public static void Setup()
    {
        OpenekoSetupSmoothLids.Setup();          // 17コマをつなぐ
        var blink = Object.FindObjectOfType<OpenekoBlink>();
        if (blink == null || blink.eyes == null) return;
        Undo.RecordObject(blink, "Setup Warp Lids");
        int ok = 0;
        foreach (var e in blink.eyes)
        {
            if (e == null || e.lashFrames == null || e.lashFrames.Length < 2 || e.lashFrames[1] == null) continue;
            string n = e.lashFrames[1].name;                       // eye_open_a_lash_f1
            string side = n.Contains("_a_") ? "a" : (n.Contains("_b_") ? "b" : null);
            if (side == null) continue;
            var ta = AssetDatabase.LoadAssetAtPath<TextAsset>(OpenekoRoot.Dir + "/LidWarp/eye_" + side + "_warp.bytes");
            if (ta == null) { Debug.LogWarning("Openeko: 動きのデータが読み込めません(取り込み中かも): eye_" + side + "_warp.bytes"); continue; }
            e.warpData = ta; ok++;
        }
        EditorUtility.SetDirty(blink);
        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene());
        Debug.Log("Openeko: まぶたを連続して動かす設定にしました(" + ok + " 個の目)。再生し直して確認してください。");
    }
}
