// メニュー「Openeko > Setup Emotion」: 感情の切り替え(OpenekoEmotion)を Avatar につける。
//  - 感情ごとの設定(眉・頬・耳・首かしげ・視線・頷き・はずみ)の初期値を作る。 すでにある設定は触らない。
//  - 数値は Avatar の Openeko Emotion「感情ごとの設定」で直せる。
//  - 初期値に戻したいときは「Openeko > Reset Emotion Presets」。
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoSetupEmotion
{
    static Sprite Brow(string kind, string side)
    {
        return AssetDatabase.LoadAssetAtPath<Sprite>(OpenekoRoot.Dir + "/Parts/brow_" + kind + "_" + side + ".png");
    }

    // 話していないときの口: 笑い(smile) / まっすぐ(flat) / への字(frown)。画像は Parts の mouth_smile / mouth_flat / mouth_frown
    static Sprite Mouth(string emotion)
    {
        string f;
        switch (emotion) { case "joy": f = "smile"; break; case "angry": case "sorrow": f = "frown"; break; case "cold": case "shame": case "mutter": f = "flat"; break; default: return null; }
        return AssetDatabase.LoadAssetAtPath<Sprite>(OpenekoRoot.Dir + "/Parts/mouth_" + f + ".png");
    }

    static OpenekoEmotion.Preset P(string name, string[] aliases, string brow, float browY, float browTilt, int lid, float cheek,
                                   float droop, float perk, float tilt, string gaze, float nod, int nodTimes, float bounce, bool smile = false, float earTwitch = 0f)
    {
        return new OpenekoEmotion.Preset
        {
            name = name, aliases = aliases, restMouth = Mouth(name),
            browLSprite = Brow(brow, "a"), browRSprite = Brow(brow, "b"),
            smileEyes = smile, earTwitchSeconds = earTwitch, browOffsetY = browY, browTiltDeg = browTilt, lidLevel = lid, cheekAlpha = cheek, earDroop = droop, earPerk = perk, tiltDeg = tilt,
            gaze = gaze, nodStrength = nod, nodTimes = nodTimes, bounce = bounce,
        };
    }

    static OpenekoEmotion.Preset[] Defaults()
    {
        return new[]
        {
            //  名前       別名                                 眉       眉Y     眉傾き 目  頬    倒れ  立ち  首傾き 視線      頷き 回数 はずみ
            P("natural", new[] { "neutral", "normal" },        "normal", 0f,     0f,   0, 0.70f, 0f,   0f,   0f,  "camera", 0f,  1, 0f),
            P("joy",     new[] { "happy", "smile" },           "joy",    0.08f, -4f,   0, 1.00f, 0f,   0.5f, 2f,  "camera", 1.2f, 2, 1.3f, true, 1.1f),
            P("angry",   new[] { "anger" },                    "angry", -0.04f,  8f,   1, 0.30f, 0.7f, 0f,   0f,  "camera", 0f,  1, 0f),
            P("sorrow",  new[] { "sad", "sorry" },             "sad",    0.03f, -8f,   1, 0.45f, 0.85f, 0f,  6f,  "down",   0f,  1, 0f),
            P("cold",    new[] { "cool", "disdain" },          "normal",-0.01f,  0f,   2, 0.20f, 0.3f, 0f,   0f,  "camera", 0f,  1, 0f),
            P("shame",   new[] { "embarrassed", "shy", "blush" }, "sad", 0.02f, -5f,   0, 1.00f, 0.5f, 0f,   8f,  "down",   0f,  1, 0f),
            P("mutter",  new[] { "murmur", "whisper" },        "normal", 0f,     0f,   1, 0.60f, 0.3f, 0f,   4f,  "down",   0f,  1, 0f),
        };
    }

    [MenuItem("Openeko/旧ML2D/Setup Emotion")]
    public static void Setup() { Run(false); }

    [MenuItem("Openeko/旧ML2D/Reset Emotion Presets (初期値に戻す)")]
    public static void Reset()
    {
        if (!EditorUtility.DisplayDialog("感情の設定を初期値に戻す", "感情ごとの設定をすべて初期値で上書きします。\n自分で直した数値は消えます。よいですか?", "戻す", "やめる")) return;
        Run(true);
    }

    static void Run(bool reset)
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { Debug.LogError("Openeko: シーンに Avatar が見つかりません。"); return; }
        var comp = avatar.GetComponent<OpenekoEmotion>();
        if (comp == null) comp = Undo.AddComponent<OpenekoEmotion>(avatar);
        else Undo.RecordObject(comp, "Setup Emotion");

        if (reset || comp.presets == null || comp.presets.Length == 0) comp.presets = Defaults();

        // 足りない絵(眉)だけ補う。 すでに設定してあるものは触らない
        foreach (var p in comp.presets)
        {
            if (p == null) continue;
            string kind = null;
            switch (p.name) { case "joy": kind = "joy"; break; case "angry": kind = "angry"; break; case "sorrow": case "shame": kind = "sad"; break; default: kind = "normal"; break; }
            if (p.browLSprite == null) p.browLSprite = Brow(kind, "a");
            if (p.browRSprite == null) p.browRSprite = Brow(kind, "b");
        }

        comp.ears = avatar.GetComponent<OpenekoEars>();
        comp.motion = avatar.GetComponent<OpenekoMotion>();
        EditorUtility.SetDirty(comp);
        EditorSceneManager.MarkSceneDirty(avatar.scene);
        Selection.activeGameObject = avatar;
        Debug.Log("Openeko: 感情の切り替えをつけました。Playして、数字キー 1〜7(上から順)と 0(ふつう)で試してください。数値は Avatar の Openeko Emotion「感情ごとの設定」。");
    }
}
