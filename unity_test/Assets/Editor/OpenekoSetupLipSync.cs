// メニュー「Openeko > Setup Lip Sync」: 口パクに必要な部品を、Avatarにまとめて付ける。
//  - Avatar/Voice を作り、AudioSource + uLipSync + OpenekoLipSync を付ける
//  - 口の差分Sprite(mouth_*.png)を自動で割り当てる
//  - キャラ別のテスト音声(未設定時はNatural.wav)を割り当てる → 再生中(Play)に T キーで鳴らせる
using UnityEditor;
using UnityEngine;

public static class OpenekoSetupLipSync
{
    static string PartsDir { get { return OpenekoRoot.Dir + "/Parts/"; } }
    const string ProfilePath = "Assets/uLipSync/Assets/Profiles/uLipSync-Profile-Sample-Female.asset";

    static Sprite S(string name)
    {
        var sp = AssetDatabase.LoadAssetAtPath<Sprite>(PartsDir + name + ".png");
        if (sp == null) Debug.LogWarning("Spriteが見つかりません: " + name);
        return sp;
    }

    [MenuItem("Openeko/旧ML2D/Setup Lip Sync")]
    [MenuItem("LD/3 口パク (Setup Lip Sync)", false, 3)]
    public static void Setup()
    {
        var root = GameObject.Find(OpenekoRoot.AvatarName);
        if (root == null) { Debug.LogError("Avatar がありません。先に Openeko > Build Rough Avatar を実行してください。"); return; }

        SpriteRenderer mouthSr = null;
        foreach (var sr in root.GetComponentsInChildren<SpriteRenderer>(true))
            if (sr.gameObject.name == "mouth") { mouthSr = sr; break; }
        if (mouthSr == null) { Debug.LogError("Avatar の中に mouth が見つかりません。"); return; }

        var old = root.transform.Find("Voice");
        var prior = old ? old.GetComponent<Openeko.OpenekoLipSync>() : null;
        AudioClip custom = prior && OpenekoRoot.IsLD ? prior.testClip : null;
        if (old != null) Undo.DestroyObjectImmediate(old.gameObject);

        var voice = new GameObject("Voice");
        Undo.RegisterCreatedObjectUndo(voice, "Setup Lip Sync");
        voice.transform.SetParent(root.transform, false);

        var src = voice.AddComponent<AudioSource>();
        src.playOnAwake = false;
        src.loop = false;
        src.spatialBlend = 0f;                 // 2D(距離で小さくならない)

        var lip = voice.AddComponent<uLipSync.uLipSync>();
        lip.profile = AssetDatabase.LoadAssetAtPath<uLipSync.Profile>(ProfilePath);
        if (lip.profile == null) Debug.LogWarning("uLipSync のプロフィールが見つかりません: " + ProfilePath);

        var ol = voice.AddComponent<Openeko.OpenekoLipSync>();
        ol.lipSync = lip;
        ol.mouth = mouthSr;
        ol.closed = S("mouth_closed");
        ol.a = S("mouth_a"); ol.i = S("mouth_i"); ol.u = S("mouth_u"); ol.e = S("mouth_e"); ol.o = S("mouth_o");
        var fallback = AssetDatabase.LoadAssetAtPath<AudioClip>("Assets/Openeko/TestAudio/Natural.wav");
        ol.testClip = OpenekoLD.LDTestVoice.Resolve(root.scene.path, custom ? custom : fallback);

        Selection.activeGameObject = voice;
        Debug.Log("Openeko: 口パクを設定しました。再生(Play)して、Gameビューをクリックしてから T キーを押すと、テスト音声で口が動きます。");
    }
}
