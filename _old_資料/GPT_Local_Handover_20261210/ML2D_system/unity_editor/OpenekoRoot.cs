// 開いているシーンが Assets/Reimu の下にあれば霊夢用、それ以外はオペねこ用のフォルダ・名前を返す。
// (Setup Eyes / Smooth Lids / Warp Lids / Emotion / LipSync などが、どちらのキャラでも動くようにするため)
using UnityEditor.SceneManagement;

public static class OpenekoRoot
{
    public static bool IsReimu
    {
        get { var p = EditorSceneManager.GetActiveScene().path; return p != null && p.StartsWith("Assets/Reimu"); }
    }
    public static string Dir { get { return IsReimu ? "Assets/Reimu" : "Assets/Openeko"; } }
    public static string AvatarName { get { return IsReimu ? "Avatar_Reimu" : "Avatar"; } }
}
