// Inspector を日本語にする(OpenekoEars / OpenekoMotion)。数字の意味が分かる名前で出し、テスト用のボタンも付ける。
// 中の値は同じなので、保存済みの調整はそのまま残る。
using UnityEditor;
using UnityEngine;
using Openeko;

static class OpenekoUI
{
    public static void Title(string t) { EditorGUILayout.Space(8); EditorGUILayout.LabelField(t, EditorStyles.boldLabel); }
    public static void F(SerializedObject so, string name, string label, string tip = null)
    {
        var p = so.FindProperty(name);
        if (p != null) EditorGUILayout.PropertyField(p, new GUIContent(label, tip), true);
    }
    public static void C(SerializedProperty parent, string name, string label, string tip = null)
    {
        var p = parent.FindPropertyRelative(name);
        if (p != null) EditorGUILayout.PropertyField(p, new GUIContent(label, tip), true);
    }
    public static bool Btn(string text)
    {
        using (new EditorGUI.DisabledScope(!Application.isPlaying))
            return GUILayout.Button(new GUIContent(text, Application.isPlaying ? null : "Play中に押せます"), GUILayout.MinWidth(70));
    }
}

[CustomEditor(typeof(OpenekoEars))]
public class OpenekoEarsEditor : Editor
{
    public override void OnInspectorGUI()
    {
        var so = serializedObject; so.Update();
        var comp = (OpenekoEars)target;
        using (new EditorGUI.DisabledScope(true)) EditorGUILayout.ObjectField("スクリプト", MonoScript.FromMonoBehaviour(comp), typeof(MonoScript), false);

        EditorGUILayout.HelpBox("ふつうは「動きの大きさ」と「ぴくぴくの間隔」だけ触れば十分です。耳が逆に曲がるときは「外へ倒れる向き」の + と - を入れ替えます。", MessageType.Info);

        OpenekoUI.Title("全体");
        OpenekoUI.F(so, "intensity", "動きの大きさ(倍率)", "0で止まる / 1がふつう / 2で2倍");
        OpenekoUI.F(so, "weightPower", "根本の固定の強さ", "大きいほど、根本は動かず先端だけが動く。小さいと全体がふにゃっと動く");

        OpenekoUI.Title("耳(左右)");
        var ears = so.FindProperty("ears");
        for (int i = 0; ears != null && i < ears.arraySize; i++)
        {
            var el = ears.GetArrayElementAtIndex(i);
            var piv = el.FindPropertyRelative("pivot");
            string nm = piv != null && piv.objectReferenceValue != null ? piv.objectReferenceValue.name : "(未設定)";
            EditorGUILayout.LabelField("耳 " + (i + 1) + "   " + nm, EditorStyles.miniBoldLabel);
            EditorGUI.indentLevel++;
            OpenekoUI.C(el, "pivot", "耳の根本の位置", "ここを中心に曲がる。Sceneで動かして合わせる");
            OpenekoUI.C(el, "sprite", "耳の絵");
            OpenekoUI.C(el, "outwardSign", "外へ倒れる向き", "耳が内側へ倒れてしまうときは、+1 と -1 を入れ替える");
            var w = el.FindPropertyRelative("weights");
            EditorGUILayout.LabelField("重み", (w != null && w.arraySize > 0) ? "設定ずみ" : "未設定(Openeko > Add Ears を押す)");
            EditorGUI.indentLevel--;
        }
        OpenekoUI.F(so, "headPivot", "頭(遅れてついてくる元)", "空でもよい");
        if (GUILayout.Button("重みの画像を反映する (Bake Ear Weights)")) EditorApplication.ExecuteMenuItem("Openeko/旧ML2D/Bake Ear Weights");

        OpenekoUI.Title("何もしないときのゆらぎ");
        OpenekoUI.F(so, "ambientDeg", "ゆらゆらの大きさ(度)");

        OpenekoUI.Title("ぴくぴく");
        OpenekoUI.F(so, "randomTwitch", "自動でぴくぴくする");
        OpenekoUI.F(so, "twitchInterval", "次までの間隔(秒) 最短 / 最長", "耳ごとにバラバラになる");
        OpenekoUI.F(so, "twitchDeg", "ぴくっの大きさ(度)", "先端での角度");
        OpenekoUI.F(so, "twitchCountRange", "ぴくっの回数 最少 / 最多");
        OpenekoUI.F(so, "twitchPulseSeconds", "ぴくっ1回の速さ(秒)", "小さいほど素早い");
        OpenekoUI.F(so, "bothEarsChance", "両耳が一緒に動く確率", "0〜1");

        OpenekoUI.Title("ふにゅん(倒れる)");
        OpenekoUI.F(so, "randomDroop", "ときどき自動でふにゅんとする");
        OpenekoUI.F(so, "droopInterval", "次までの間隔(秒) 最短 / 最長");
        OpenekoUI.F(so, "droopHold", "倒れたままの時間(秒)");
        OpenekoUI.F(so, "droopDeg", "倒れる深さ(度)", "先端での角度");
        OpenekoUI.F(so, "droopSquash", "倒れるときの縮み", "0で縮まない。大きいほど先端が根本へ寄る");
        OpenekoUI.F(so, "droopSmooth", "倒れる/戻る速さ(秒)", "大きいほどゆっくり");

        OpenekoUI.Title("ぴんと立つ");
        OpenekoUI.F(so, "perkDeg", "立てる角度(度)", "マイナス=内側へ寄せて立てる");
        OpenekoUI.F(so, "perkSmooth", "立つ速さ(秒)");

        OpenekoUI.Title("頭への追従");
        OpenekoUI.F(so, "inertiaGain", "頭の動きに遅れて振れる強さ", "0で、頭が動いても耳は揺れない");
        OpenekoUI.F(so, "smoothTime", "追いつく遅さ(秒)", "大きいほど、ふわっと遅れる");

        OpenekoUI.Title("テスト");
        OpenekoUI.F(so, "testKeys", "テストキーを使う", "E=ぴくぴく / R=ふにゅん / Y=ぴんと立つ");
        EditorGUILayout.BeginHorizontal();
        if (OpenekoUI.Btn("ぴくぴく")) comp.Twitch();
        if (OpenekoUI.Btn("ふにゅん")) comp.Droop(1.5f);
        if (OpenekoUI.Btn("ぴんと立つ")) comp.Perk(1.2f);
        EditorGUILayout.EndHorizontal();

        so.ApplyModifiedProperties();
    }
}

[CustomEditor(typeof(OpenekoMotion))]
public class OpenekoMotionEditor : Editor
{
    public override void OnInspectorGUI()
    {
        var so = serializedObject; so.Update();
        var comp = (OpenekoMotion)target;
        using (new EditorGUI.DisabledScope(true)) EditorGUILayout.ObjectField("スクリプト", MonoScript.FromMonoBehaviour(comp), typeof(MonoScript), false);

        OpenekoUI.Title("動かす入れ物(自動設定)");
        OpenekoUI.F(so, "bodyPivot", "体の支点");
        OpenekoUI.F(so, "headPivot", "頭の支点");

        OpenekoUI.Title("呼吸");
        OpenekoUI.F(so, "breathSeconds", "1回の呼吸の長さ(秒)");
        OpenekoUI.F(so, "breathLift", "体が上下する量", "0.01 = 元絵で1px");
        OpenekoUI.F(so, "breathHeadDeg", "呼吸に合わせた頭のうなずき(度)");

        OpenekoUI.Title("体のゆれ");
        OpenekoUI.F(so, "swayDeg", "左右の傾き(度)");
        OpenekoUI.F(so, "swaySeconds", "ゆれの周期(秒)");

        OpenekoUI.Title("首かしげ・頭のゆれ");
        OpenekoUI.F(so, "headIdleDeg", "何もしないときの頭のゆれ(度)");
        OpenekoUI.F(so, "headIdleSeconds", "頭のゆれの周期(秒)");
        OpenekoUI.F(so, "headTiltSmooth", "かしげる速さ(秒)", "大きいほどゆっくり");
        OpenekoUI.F(so, "tiltTargetDeg", "かしげる角度(度)", "プラス=左 / マイナス=右。手で動かして確認できる");
        OpenekoUI.F(so, "randomTilt", "ときどき自動でかしげる");
        OpenekoUI.F(so, "randomTiltInterval", "次までの間隔(秒) 最短 / 最長");
        OpenekoUI.F(so, "randomTiltDeg", "自動でかしげる角度(度)");
        OpenekoUI.F(so, "randomTiltHold", "かしげたままの時間(秒)");
        OpenekoUI.F(so, "tiltKeys", "テストキーを使う", "Z=左へかしげる / X=右へかしげる / C=戻す");
        OpenekoUI.F(so, "tiltKeyDeg", "テストキーの角度(度)");
        OpenekoUI.F(so, "tiltKeyHold", "テストキーでかしげたままの時間(秒)", "0なら C を押すまで");

        OpenekoUI.Title("首かしげの連動(首・頭・体・肩)");
        OpenekoUI.F(so, "neckBendRatio", "首が受け持つ割合", "頭の傾きのうち、首の上端が曲がる割合。0=首は曲がらず頭だけ傾く / 1=頭と同じだけ首の上端も傾く");
        OpenekoUI.F(so, "headRecenter", "頭を体の真上へ戻す割合", "傾けて横へ逃げた頭を戻す。大きいほど頭が転がらない。大きすぎると頭が逆へ行く");
        OpenekoUI.F(so, "neckLean", "首が頭と同じ向きに傾く割合", "0=頭を戻すとき首もまっすぐに戻す / 1=首は傾いたまま。首が頭と反対へ寄ってしまうときは、上げる");
        OpenekoUI.F(so, "bodyLeanRatio", "体が反対へ傾く割合", "頭の傾きに対して、体が反対へ傾く割合。0で無効");
        OpenekoUI.F(so, "shoulderLift", "肩の上がり方(1度あたり)", "マイナス=傾けた側と反対の肩が上がる / プラス=傾けた側の肩が上がる / 0で無効");
        OpenekoUI.F(so, "neck", "首の重み(自動設定)");
        OpenekoUI.F(so, "softBody", "体の網(自動設定)");

        OpenekoUI.Title("頷き");
        OpenekoUI.F(so, "nodKeys", "テストキーを使う", "N=1回 / M=2回");
        OpenekoUI.F(so, "nodSeconds", "1回の頷きの長さ(秒)");
        OpenekoUI.F(so, "nodFaceDrop", "目・眉・口が下がる量", "大きいほど深く頷く。0.01 = 元絵で1px");
        OpenekoUI.F(so, "nodChinDrop", "あごが下がる量", "上(額)は動かず、あごほど下がる。0で無効。重みは Openeko > Add Chin");
        OpenekoUI.F(so, "chin", "あごの重み(自動設定)");
        OpenekoUI.F(so, "nodHeadDrop", "頭全体が下がる量");
        OpenekoUI.F(so, "nodHeadSquash", "頭を縦に縮める量", "0で縮めない(基本は0)");
        OpenekoUI.F(so, "nodBodyFollow", "体が一緒に下がる割合");
        var np = so.FindProperty("nodParts");
        EditorGUILayout.LabelField("頷きで動かす部品 (" + (np != null ? np.arraySize : 0) + " 件)  ※ Openeko > Setup Nod で自動登録", EditorStyles.miniLabel);
        for (int i = 0; np != null && i < np.arraySize; i++)
        {
            var el = np.GetArrayElementAtIndex(i);
            var part = el.FindPropertyRelative("part");
            string nm = part != null && part.objectReferenceValue != null ? part.objectReferenceValue.name : "(空)";
            EditorGUI.indentLevel++;
            OpenekoUI.C(el, "follow", nm + " の下がる割合", "1=顔の中身と同じ / 0=動かない / マイナス=逆に上がる");
            OpenekoUI.C(el, "lag", nm + " の遅れ(秒)", "顔より遅れて動き出す。髪は0.05〜0.1くらいで「遅れてついてくる」感じになる。0=同時");
            EditorGUI.indentLevel--;
        }

        OpenekoUI.Title("髪");
        var hair = so.FindProperty("hair");
        for (int i = 0; hair != null && i < hair.arraySize; i++)
        {
            var el = hair.GetArrayElementAtIndex(i);
            var piv = el.FindPropertyRelative("pivot");
            string nm = piv != null && piv.objectReferenceValue != null ? piv.objectReferenceValue.name.Replace("_Pivot", "") : "(空)";
            EditorGUILayout.LabelField(nm, EditorStyles.miniBoldLabel);
            EditorGUI.indentLevel++;
            OpenekoUI.C(el, "pivot", "付け根の支点");
            OpenekoUI.C(el, "ambientDeg", "何もしないときの揺れ(度)");
            OpenekoUI.C(el, "gravityFollow", "頭が傾いたとき下に垂れる強さ", "0=頭と一緒に傾く");
            OpenekoUI.C(el, "inertiaGain", "頭の動きに遅れて振れる強さ");
            OpenekoUI.C(el, "smoothTime", "追いつく遅さ(秒)", "大きいほど、ふわっと遅れる");
            OpenekoUI.C(el, "phase", "揺れのタイミングのずれ");
            EditorGUI.indentLevel--;
        }

        OpenekoUI.Title("テスト");
        EditorGUILayout.BeginHorizontal();
        if (OpenekoUI.Btn("頷き")) comp.Nod(1f, 1);
        if (OpenekoUI.Btn("2回頷く")) comp.Nod(1f, 2);
        EditorGUILayout.EndHorizontal();
        EditorGUILayout.BeginHorizontal();
        if (OpenekoUI.Btn("左へかしげる")) comp.Tilt(comp.tiltKeyDeg, comp.tiltKeyHold);
        if (OpenekoUI.Btn("右へかしげる")) comp.Tilt(-comp.tiltKeyDeg, comp.tiltKeyHold);
        if (OpenekoUI.Btn("戻す")) comp.SetTilt(0f);
        EditorGUILayout.EndHorizontal();

        so.ApplyModifiedProperties();
    }
}


[CustomEditor(typeof(OpenekoEmotion))]
public class OpenekoEmotionEditor : Editor
{
    public override void OnInspectorGUI()
    {
        var so = serializedObject; so.Update();
        var comp = (OpenekoEmotion)target;
        using (new EditorGUI.DisabledScope(true)) EditorGUILayout.ObjectField("スクリプト", MonoScript.FromMonoBehaviour(comp), typeof(MonoScript), false);
        EditorGUILayout.HelpBox("Play中に、数字キー 1〜7(下の一覧の上から順)で感情を切り替えられます。0 でふつう。外からは SetEmotion(\"joy\") のように呼びます。", MessageType.Info);

        OpenekoUI.Title("いまの感情");
        EditorGUILayout.LabelField("現在", Application.isPlaying ? (string.IsNullOrEmpty(comp.current) ? "(なし)" : comp.current) : "(Play中に表示)");
        var arr = so.FindProperty("presets");
        EditorGUILayout.BeginHorizontal();
        for (int i = 0; arr != null && i < arr.arraySize; i++)
        {
            string nm = arr.GetArrayElementAtIndex(i).FindPropertyRelative("name").stringValue;
            if (OpenekoUI.Btn((i + 1) + " " + nm)) comp.SetEmotionByIndex(i);
            if ((i + 1) % 4 == 0) { EditorGUILayout.EndHorizontal(); EditorGUILayout.BeginHorizontal(); }
        }
        EditorGUILayout.EndHorizontal();

        OpenekoUI.Title("全体");
        OpenekoUI.F(so, "lidSeconds", "まぶたが動く秒数", "感情が変わるときのまぶたの速さ。小さいほど速い(0.05〜0.3くらい)");
        OpenekoUI.F(so, "strength", "感情の強さ(全体の倍率)", "小さいと控えめ、大きいと大げさ。違いが分かりにくいときは上げる");
        OpenekoUI.F(so, "startEmotion", "最初の感情", "再生したときの感情の名前");
        OpenekoUI.F(so, "blendSeconds", "頬の赤み・眉の上下の切り替わる速さ(秒)", "大きいほどゆっくり");
        OpenekoUI.F(so, "autoReturnSeconds", "ふつうへ自動で戻る秒数", "0なら戻さない(次の感情が来るまでそのまま)");
        OpenekoUI.F(so, "testKeys", "テストキーを使う", "数字キー 1〜7 / 0");

        OpenekoUI.Title("感情ごとの設定");
        for (int i = 0; arr != null && i < arr.arraySize; i++)
        {
            var el = arr.GetArrayElementAtIndex(i);
            string nm = el.FindPropertyRelative("name").stringValue;
            el.isExpanded = EditorGUILayout.Foldout(el.isExpanded, (i + 1) + ".  " + nm, true);
            if (!el.isExpanded) continue;
            EditorGUI.indentLevel++;
            OpenekoUI.C(el, "name", "名前", "Pythonから送られてくる感情の名前");
            OpenekoUI.C(el, "aliases", "別の呼び名", "名前のゆれ用(例: happy → joy)");
            OpenekoUI.C(el, "browLSprite", "左の眉の絵");
            OpenekoUI.C(el, "browRSprite", "右の眉の絵");
            OpenekoUI.C(el, "browOffsetY", "眉の上下", "プラス=上へ。0.01 = 元絵で1px");
            OpenekoUI.C(el, "browTiltDeg", "眉の傾き(度)", "プラス=眉頭が下がる(怒り) / マイナス=眉頭が上がる(悲しい)");
            OpenekoUI.C(el, "lidLevel", "まぶたの下がり", "0=ふつう / 1=少し / 2=半分(ジト目) / 3=ほとんど閉じる。まばたきはこの状態から動く");
            OpenekoUI.C(el, "cheekAlpha", "頬の赤みの濃さ");
            OpenekoUI.C(el, "earDroop", "耳を倒す度合い", "この感情の間、ずっと倒しておく");
            OpenekoUI.C(el, "earPerk", "耳を立てる度合い", "この感情の間、ずっと立てておく");
            OpenekoUI.C(el, "tiltDeg", "首かしげの角度(度)", "プラス=左 / マイナス=右");
            OpenekoUI.C(el, "gaze", "視線", "left / right / up / down / camera。空なら触らない");
            OpenekoUI.C(el, "nodStrength", "切り替わるときに頷く強さ", "0なら頷かない");
            OpenekoUI.C(el, "nodTimes", "頷く回数");
            OpenekoUI.C(el, "bounce", "切り替わるときの胸のはずみ", "0ならなし");
            OpenekoUI.C(el, "restMouth", "話していないときの口の絵", "空ならそのまま(笑顔の口などの絵ができたら入れる)");
            OpenekoUI.C(el, "earTwitchSeconds", "耳をぴくぴくさせる間隔(秒)", "この感情のあいだ、耳を繰り返しぴくぴくさせる。0=しない");
            OpenekoUI.C(el, "smileEyes", "笑い目(^ ^)にする", "専用の笑い目の絵を出す(メニュー Setup Smile Eyes で設定)。位置や太さは、まばたき(Openeko Blink)の「笑い目」で直す");
            OpenekoUI.C(el, "eyesClosedHold", "目を閉じたままにする", "寝るときなど");
            if (GUILayout.Button("この感情を削除")) { arr.DeleteArrayElementAtIndex(i); EditorGUI.indentLevel--; break; }
            EditorGUI.indentLevel--;
        }
        if (GUILayout.Button("感情を追加(最後の設定をコピー)")) arr.arraySize++;

        OpenekoUI.Title("つなぎ先(自動で探す。空ならそのままでよい)");
        OpenekoUI.F(so, "browL", "左の眉");
        OpenekoUI.F(so, "browR", "右の眉");
        OpenekoUI.F(so, "cheekL", "左の頬");
        OpenekoUI.F(so, "cheekR", "右の頬");
        OpenekoUI.F(so, "ears", "耳");
        OpenekoUI.F(so, "motion", "動き(頷き・首かしげ)");
        OpenekoUI.F(so, "gaze", "視線");
        OpenekoUI.F(so, "blink", "まばたき");
        OpenekoUI.F(so, "lipSync", "口パク");
        OpenekoUI.F(so, "softBody", "体の網(胸のはずみ)");

        so.ApplyModifiedProperties();
    }
}

[CustomEditor(typeof(OpenekoVoiceReceiver))]
public class OpenekoVoiceReceiverEditor : Editor
{
    public override void OnInspectorGUI()
    {
        var so = serializedObject; so.Update();
        var comp = (OpenekoVoiceReceiver)target;
        using (new EditorGUI.DisabledScope(true)) EditorGUILayout.ObjectField("スクリプト", MonoScript.FromMonoBehaviour(comp), typeof(MonoScript), false);
        EditorGUILayout.HelpBox("Python(アマデウス)から声・感情・視線・字幕を受け取ります。3D版の VoiceReceiver と同じポートは同時に使えません。", MessageType.Info);

        OpenekoUI.Title("通信");
        OpenekoUI.F(so, "port", "ポート番号", "Python側 config.py の UNITY_PORT と同じ数字にする");

        OpenekoUI.Title("つなぐ相手(空なら自動で探す)");
        OpenekoUI.F(so, "audioSource", "声を鳴らす部品(AudioSource)");
        OpenekoUI.F(so, "emotion", "感情");
        OpenekoUI.F(so, "gaze", "視線");
        OpenekoUI.F(so, "motion", "首・頷き");
        OpenekoUI.F(so, "subtitle", "字幕");

        OpenekoUI.Title("字幕");
        OpenekoUI.F(so, "removeSpeakerName", "先頭の名前を消す", "「霊夢:」のような名前を字幕から取る");

        OpenekoUI.Title("しずかになったとき");
        OpenekoUI.F(so, "gazeResetSeconds", "視線を正面に戻すまで(秒)");
        OpenekoUI.F(so, "emotionResetSeconds", "感情をふつうに戻すまで(秒)");
        OpenekoUI.F(so, "neutralEmotion", "ふつうの感情の名前");

        OpenekoUI.Title("ジェスチャー");
        OpenekoUI.F(so, "gestureTiltDeg", "首かしげの角度(度)");
        OpenekoUI.F(so, "gestureNodStrength", "頷きの強さ");

        if (Application.isPlaying)
        {
            OpenekoUI.Title("いまの状態");
            EditorGUILayout.LabelField("待っている音声の数", comp.waitingChunks.ToString());
            EditorGUILayout.LabelField("最後の感情", comp.lastEmotion);
            Repaint();
        }
        so.ApplyModifiedProperties();
    }
}

[CustomEditor(typeof(OpenekoHairSway))]
public class OpenekoHairSwayEditor : Editor
{
    public override void OnInspectorGUI()
    {
        var so = serializedObject; so.Update();
        var comp = (OpenekoHairSway)target;
        using (new EditorGUI.DisabledScope(true)) EditorGUILayout.ObjectField("スクリプト", MonoScript.FromMonoBehaviour(comp), typeof(MonoScript), false);
        EditorGUILayout.HelpBox("根元は動かず、毛先ほど揺れる髪です。ふつうは「動きの大きさ」と「ゆらゆらの角度」だけ触れば十分です。重みを塗ったら、メニュー Openeko > Bake Hair Weights。", MessageType.Info);

        OpenekoUI.Title("全体");
        OpenekoUI.F(so, "intensity", "動きの大きさ(倍率)", "0で止まる / 1がふつう / 2で2倍");
        OpenekoUI.F(so, "weightPower", "根元の固定の強さ", "大きいほど、根元は動かず毛先だけが動く");

        OpenekoUI.Title("何もしなくてもゆらゆら");
        OpenekoUI.F(so, "ambientDeg", "ゆらゆらの角度(度)", "毛先での最大の角度");
        OpenekoUI.F(so, "ambientSpeed", "ゆらゆらの速さ");
        OpenekoUI.F(so, "strandSpread", "毛束ごとのずれ", "大きいほど、横の位置でバラバラに揺れる");

        OpenekoUI.Title("頭の動きへの反応");
        OpenekoUI.F(so, "headPivot", "頭の動きを見る元", "空なら自動");
        OpenekoUI.F(so, "turnGain", "頭が傾いたとき、遅れて振れる強さ");
        OpenekoUI.F(so, "moveGain", "頭が横に動いたとき、遅れて振れる強さ");
        OpenekoUI.F(so, "smoothTime", "根元側が追いつく遅さ(秒)", "大きいほど、ふわっと遅れる");
        OpenekoUI.F(so, "tipLag", "毛先の遅れ(根元の何倍)", "1で根元と同じ。大きいほど、毛先がしなる");
        OpenekoUI.F(so, "maxDeg", "振れる角度の上限(度)", "はみ出し防止");
        so.ApplyModifiedProperties();
    }
}

[CustomEditor(typeof(OpenekoTransparentWindow))]
public class OpenekoTransparentWindowEditor : Editor
{
    public override void OnInspectorGUI()
    {
        var so = serializedObject; so.Update();
        var comp = (OpenekoTransparentWindow)target;
        using (new EditorGUI.DisabledScope(true)) EditorGUILayout.ObjectField("スクリプト", MonoScript.FromMonoBehaviour(comp), typeof(MonoScript), false);
        EditorGUILayout.HelpBox("配信用に背景を透明にします。Windowsのビルドでだけ働きます(エディタでは透けません)。\nPlayer設定で「Use DXGI Flip Model Swapchain for D3D11」をオフ、Fullscreen Mode は Windowed にしてください。OBSは「ウィンドウキャプチャ」で「透過を許可」を入れます。", MessageType.Info);
        OpenekoUI.Title("透過");
        OpenekoUI.F(so, "transparent", "背景を透明にする");
        OpenekoUI.F(so, "borderless", "窓の枠をなくす");
        OpenekoUI.F(so, "alwaysOnTop", "いつも一番手前に出す");
        OpenekoUI.F(so, "targetCamera", "対象のカメラ", "空なら Main Camera");
        OpenekoUI.Title("操作(ビルドしたときのみ)");
        OpenekoUI.F(so, "dragWithRightMouse", "右ボタンのドラッグで窓を動かす");
        OpenekoUI.F(so, "toggleKey", "透過のオン・オフのキー");
        so.ApplyModifiedProperties();
    }
}

[CustomEditor(typeof(OpenekoIdle))]
public class OpenekoIdleEditor : Editor
{
    public override void OnInspectorGUI()
    {
        var so = serializedObject; so.Update();
        var comp = (OpenekoIdle)target;
        using (new EditorGUI.DisabledScope(true)) EditorGUILayout.ObjectField("スクリプト", MonoScript.FromMonoBehaviour(comp), typeof(MonoScript), false);
        EditorGUILayout.HelpBox("話していないとき、ときどき勝手にしぐさをします。話し始めたり感情が変わると、すぐやめます。\nテスト: F1=あくび F2=ため息 F3=きょろきょろ F4=迷う F5=耳づくろい F6=うとうと", MessageType.Info);

        OpenekoUI.Title("いつするか");
        OpenekoUI.F(so, "idleGestures", "しぐさを自動でする");
        OpenekoUI.F(so, "interval", "しぐさの間隔(秒)", "x=短い方 / y=長い方。この間でランダム");
        OpenekoUI.F(so, "quietSeconds", "話し終えてから待つ秒数");
        OpenekoUI.F(so, "neutralEmotion", "この感情のときだけする");

        OpenekoUI.Title("どれをするか(重み。0でしない)");
        OpenekoUI.F(so, "yawnWeight", "あくび");
        OpenekoUI.F(so, "sighWeight", "ため息");
        OpenekoUI.F(so, "lookAroundWeight", "きょろきょろ");
        OpenekoUI.F(so, "hesitateWeight", "首をかしげて迷う");
        OpenekoUI.F(so, "earGroomWeight", "耳づくろい");
        OpenekoUI.F(so, "drowsyWeight", "うとうと");

        OpenekoUI.Title("しぐさの大きさ");
        OpenekoUI.F(so, "moveSpeed", "しぐさ全体の速さ", "1=ふつう / 2=半分の時間。まぶた以外(首・耳・視線)にも効く");
        OpenekoUI.F(so, "lidSpeed", "まぶたの速さ(倍率)", "まぶたが落ちる・開く速さだけ。1=0.35秒 / 3=約0.12秒。大きいほど速い");
        OpenekoUI.F(so, "yawnSeconds", "あくびの長さ(秒)", "口を開けて目を閉じている間。速さの影響を受けない");
        OpenekoUI.F(so, "tiltDeg", "首をかしげる角度(度)");
        OpenekoUI.F(so, "testKeys", "テストキーを使う", "F1〜F6");

        OpenekoUI.Title("うとうとの「Zzz」");
        OpenekoUI.F(so, "zzz", "「Zzz」を出す");
        OpenekoUI.F(so, "zzzOffset", "出る位置(頭から)", "右・上がプラス。ずれていたらここで直す");
        OpenekoUI.F(so, "zzzSize", "「Z」の大きさ");
        OpenekoUI.F(so, "zzzColor", "「Z」の色");
        OpenekoUI.F(so, "zzzRiseSpeed", "昇っていく速さ");

        OpenekoUI.Title("つなぐ相手(空なら自動で探す)");
        OpenekoUI.F(so, "emotion", "感情"); OpenekoUI.F(so, "motion", "首・頷き"); OpenekoUI.F(so, "ears", "耳");
        OpenekoUI.F(so, "gaze", "視線"); OpenekoUI.F(so, "blink", "まばたき"); OpenekoUI.F(so, "lipSync", "口パク"); OpenekoUI.F(so, "audioSource", "声(AudioSource)");

        EditorGUILayout.BeginHorizontal();
        if (OpenekoUI.Btn("あくび")) comp.Play("yawn");
        if (OpenekoUI.Btn("ため息")) comp.Play("sigh");
        if (OpenekoUI.Btn("きょろきょろ")) comp.Play("look");
        EditorGUILayout.EndHorizontal();
        EditorGUILayout.BeginHorizontal();
        if (OpenekoUI.Btn("迷う")) comp.Play("hesitate");
        if (OpenekoUI.Btn("耳づくろい")) comp.Play("ear");
        if (OpenekoUI.Btn("うとうと")) comp.Play("drowsy");
        EditorGUILayout.EndHorizontal();
        so.ApplyModifiedProperties();
    }
}
