// LD の目・眉(LDFace)の日本語 Inspector と、組み立てメニュー「LD > 2 目・眉」。
using UnityEditor;
using UnityEngine;
using OpenekoLD;

[CustomEditor(typeof(LDFace))]
public class LDFaceEditor : Editor
{
    public override void OnInspectorGUI()
    {
        var so = serializedObject; so.Update();
        var comp = (LDFace)target;
        using (new EditorGUI.DisabledScope(true)) EditorGUILayout.ObjectField("スクリプト", MonoScript.FromMonoBehaviour(comp), typeof(MonoScript), false);
        var missing = comp.MissingParts;
        if (!string.IsNullOrEmpty(missing)) EditorGUILayout.HelpBox("未設定: " + missing + "。この部位は動きません(口と他の部品は動きます)。素材を足して組み立て直すと動きます。", MessageType.Warning);
        EditorGUILayout.HelpBox("目は「上まぶたのカーブが下まぶたへ降りる」方式です。表情を選ぶと、まぶた・眉・視線がその形へゆっくり動きます。下の「手で足す量」は、表情の上に足されます。", MessageType.Info);

        OpenekoUI.Title("口");
        OpenekoUI.F(so, "mouthShape", "口の形", "表情に合わせるか、口だけ指定します。口パク中は無音時の形になります。");
        OpenekoUI.F(so, "mouthSize", "口の大きさ", "1 = オペねこと同じ大きさ。口パク中の形も全部まとめて大きさが変わる");

        OpenekoUI.Title("表情");
        OpenekoUI.F(so, "expression", "表情");
        OpenekoUI.F(so, "expressionSeconds", "切り替えの秒数", "表情を変えたとき、新しい形へ移るまでのおおよその秒数");

        OpenekoUI.Title("手で足す量(表情の上に足す)");
        OpenekoUI.F(so, "lidAddL", "上まぶた 画面左の目", "0=そのまま / 1=閉じる / マイナス=見開く");
        OpenekoUI.F(so, "lidAddR", "上まぶた 画面右の目");
        OpenekoUI.F(so, "smileAdd", "笑い目の反り", "1にすると、閉じたときの線が︵(笑い目)になる");
        OpenekoUI.F(so, "lowerRaiseAdd", "下まぶたの上がり", "上げると、にっこり・目を細めた感じになる");
        OpenekoUI.F(so, "browHeightAdd", "眉の高さ(px)", "プラス=上がる");
        OpenekoUI.F(so, "browInnerAdd", "眉の内側(px)", "プラス=内側(眉頭)が上がる=困り / マイナス=下がる=怒り");
        OpenekoUI.F(so, "browArchAdd", "眉の曲がり(px)", "プラス=山なり");
        OpenekoUI.F(so, "irisSize", "黒目の大きさ", "1=そのまま。表情で決まる大きさに掛ける");
        OpenekoUI.F(so, "surpriseIrisSize", "驚きのときの黒目の大きさ", "MMDのように、驚くと黒目を小さくする");
        OpenekoUI.F(so, "gaze", "視線(px)", "x=右 y=上。外のスクリプトからも入れられる");
        OpenekoUI.F(so, "gazeLimit", "視線の最大(px)", "黒目が動ける最大の距離");
        OpenekoUI.F(so, "irisInWhite", "黒目を白目の中だけに出す", "オンで、黒目を白目の絵の形で切り抜く(白目の外へ飛び出さない)。オフで前と同じ(まぶたの線だけで切る)");
        OpenekoUI.F(so, "followMouse", "マウスを目で追う(Play中)", "外のプログラムから視線を入れるときは切る");
        OpenekoUI.F(so, "mouseRange", "追う範囲(画面の高さの割合)", "マウスがこれだけ離れたら、視線が最大になる");
        OpenekoUI.F(so, "gazeSmooth", "視線が追いつく遅さ(秒)");

        OpenekoUI.Title("まばたき");
        OpenekoUI.F(so, "autoBlink", "自動まばたき");
        OpenekoUI.F(so, "blinkInterval", "間隔(秒) 最短〜最長");
        OpenekoUI.F(so, "doubleBlinkChance", "2回続ける確率");
        OpenekoUI.F(so, "closeSeconds", "閉じる秒数");
        OpenekoUI.F(so, "openSeconds", "開く秒数");
        if (OpenekoUI.Btn("いま まばたき")) comp.BlinkNow();

        OpenekoUI.Title("仕上がり(ふつうは触らない)");
        OpenekoUI.F(so, "lashThin", "閉じたとき まつ毛を細くする量");
        OpenekoUI.F(so, "lashTrim", "閉じたとき 毛先を消す範囲(px) 開始〜終わり", "カーブより上へ飛び出した毛先(目じりの跳ね)を消す");
        OpenekoUI.F(so, "lowerRaiseRate", "下まぶたが上がる最大(割合)");
        OpenekoUI.F(so, "smileLift", "笑い目の弧の高さ（目幅に対する割合）");
        OpenekoUI.F(so, "creaseFollow", "二重の線がついていく割合");

        OpenekoUI.Title("つながり(メニュー LD > 2 目・眉 で自動設定)");
        OpenekoUI.F(so, "faceJson", "カーブのデータ(ld_face.json)");
        OpenekoUI.F(so, "shader", "シェーダー(LD/FaceLayer)");
        OpenekoUI.F(so, "eyeL", "画面左の目の層(白目・黒目・上まつ毛・下まつ毛・二重)");
        OpenekoUI.F(so, "eyeR", "画面右の目の層");
        OpenekoUI.F(so, "browL", "画面左の眉");
        OpenekoUI.F(so, "browR", "画面右の眉");
        OpenekoUI.F(so, "mouthRoot", "口の大きさ用の入れ物(mouth_size)");
        OpenekoUI.F(so, "mouthRenderer", "口の表示先");
        OpenekoUI.F(so, "mouthSprites", "口の差分");
        if (comp.mouthRenderer == null) EditorGUILayout.HelpBox("口の差分を使うには LD > 2 目・眉 を実行してください。", MessageType.Info);
        so.ApplyModifiedProperties();
    }
}

public static class LDFaceSetup
{
    [MenuItem("LD/2 目・眉 (Setup Face)", false, 2)]
    public static void Setup()
    {
        var root = GameObject.Find("Avatar_LD");
        if (root == null) { EditorUtility.DisplayDialog("LD", "シーンに Avatar_LD がありません。先に「LD > 1 組み立て」を押してください。", "OK"); return; }
        var json = AssetDatabase.LoadAssetAtPath<TextAsset>(OpenekoRoot.Dir + "/Layout/ld_face.json");
        var sh = Shader.Find("LD/FaceLayer");
        if (json == null || sh == null) { Debug.LogError("LD: ld_face.json か LD/FaceLayer シェーダーが見つかりません"); return; }
        var notFound = new System.Collections.Generic.List<string>();
        SpriteRenderer R(string n)
        {
            foreach (var r in root.GetComponentsInChildren<SpriteRenderer>(true)) if (r.gameObject.name == n) return r;
            notFound.Add(n); return null;
        }
        string[] layers = { "white", "iris", "lash", "lower", "crease" };
        var face = root.GetComponent<LDFace>() ?? Undo.AddComponent<LDFace>(root);
        Undo.RecordObject(face, "Setup LD Face");
        face.faceJson = json; face.shader = sh;
        face.eyeL = new SpriteRenderer[5]; face.eyeR = new SpriteRenderer[5];
        for (int i = 0; i < 5; i++) { face.eyeL[i] = R("eye_" + layers[i] + "_L"); face.eyeR[i] = R("eye_" + layers[i] + "_R"); }
        face.browL = R("brow_L"); face.browR = R("brow_R");
        // 口の大きさ用の入れ物: mouth の外側に mouth_size を作り、そこを拡大する(口の中心で大きくなる)
        var noMouth = new System.Collections.Generic.List<string>();
        var mouth = R("mouth");
        if (mouth != null)
        {
            var mt = mouth.transform;
            if (mt.parent == null || mt.parent.name != "mouth_size")
            {
                var box = new GameObject("mouth_size");
                Undo.RegisterCreatedObjectUndo(box, "Setup LD Face");
                box.transform.SetParent(mt.parent, false);
                box.transform.position = mouth.bounds.center;
                Undo.SetTransformParent(mt, box.transform, "Setup LD Face");
            }
            face.mouthRoot = mt.parent;
            face.mouthRenderer = mouth;
            face.mouthSprites = new Sprite[System.Enum.GetValues(typeof(LDFace.Mouth)).Length];
            for (int i = 1; i < face.mouthSprites.Length; i++)
            {
                string key = ((LDFace.Mouth)i).ToString().ToLowerInvariant();
                face.mouthSprites[i] = AssetDatabase.LoadAssetAtPath<Sprite>(OpenekoRoot.Dir + "/Parts/mouth_" + key + ".png");
                if (i != (int)LDFace.Mouth.Closed && !face.mouthSprites[i]) noMouth.Add("mouth_" + key);
            }
            if (!face.mouthSprites[(int)LDFace.Mouth.Closed]) face.mouthSprites[(int)LDFace.Mouth.Closed] = mouth.sprite;
        }
        face.enabled = false; face.enabled = true;   // 作り直し
        EditorUtility.SetDirty(face);
        Selection.activeGameObject = root;
        // 足りない部位をまとめて知らせる(止めずに先へ進む。一括セットアップの途中でも止まらない)
        var lack = new System.Collections.Generic.List<string>();
        var data = face.MissingParts;
        if (!string.IsNullOrEmpty(data)) lack.Add("目・眉のデータ: " + data);
        if (notFound.Count > 0) lack.Add("見つからない層: " + string.Join("・", notFound.ToArray()));
        if (noMouth.Count > 0) lack.Add("口の差分の絵: " + string.Join("・", noMouth.ToArray()) + "(閉じた口で代わりに表示)");
        if (lack.Count == 0) Debug.Log("LD: 目・眉をつなぎました。Inspector の「表情」を切り替えるか、Play でまばたきを確認してください。");
        else Debug.LogWarning("LD: 目・眉をつなぎました。未設定の部位があります。\n- " + string.Join("\n- ", lack.ToArray()) + "\n未設定の部位は動きませんが、口と他の部品はそのまま確認できます。");
    }
}
