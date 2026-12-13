// 開いているシーンの場所で、どのキャラのフォルダ・名前を使うかを返す。
//  Assets/LD/<名前>/ の下 → LD(新しい作り方)。そのフォルダを使う(Parts / Layout / Weights)
//  Assets/OpenekoLD の下 → LD(最初の試作) / Assets/Reimu の下 → 霊夢 / それ以外 → オペねこ(ML2D)
using System.IO;
using UnityEditor.SceneManagement;

public static class OpenekoRoot
{
    static string ScenePath { get { return EditorSceneManager.GetActiveScene().path ?? ""; } }
    public static bool IsReimu { get { return ScenePath.StartsWith("Assets/Reimu"); } }
    public static bool IsLD { get { return ScenePath.StartsWith("Assets/LD/") || ScenePath.StartsWith("Assets/OpenekoLD"); } }
    public static string Dir
    {
        get
        {
            if (ScenePath.StartsWith("Assets/LD/")) return Path.GetDirectoryName(ScenePath).Replace("\\", "/");
            return IsReimu ? "Assets/Reimu" : ScenePath.StartsWith("Assets/OpenekoLD") ? "Assets/OpenekoLD" : "Assets/Openeko";
        }
    }
    public static string AvatarName { get { return IsReimu ? "Avatar_Reimu" : IsLD ? "Avatar_LD" : "Avatar"; } }
}
