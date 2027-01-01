// メニュー「LD > 17 顔を横に向ける」: 顔の向きのデータ(Layout/ld_faceturn.json)があるキャラに LDFaceTurn を付ける。
//   データは ld.py install で、絵1枚から自動で入る(向きの違う絵があれば、その絵から作る)。無いキャラには付けない(今の OpenekoHeadTurn のまま)。
//   何度押してもよい(角度・なめらかさなど、手で直した値は残る)。
using System.Collections.Generic;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using OpenekoLD;

public static class LDFaceTurnSetup
{
    [System.Serializable] class Img { public string png = null; }
    [System.Serializable] class Key { public Img[] images = null, fills = null; public string name = null; public float at = 0; public bool mirrored = false; }
    [System.Serializable] class Doc { public Key[] keys = null; }

    [MenuItem("LD/17 顔を横に向ける (Face Turn)", false, 17)]
    public static void Setup()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { EditorUtility.DisplayDialog("LD", "シーンにアバターがありません。先に「LD > 1 組み立て」を押してください。", "OK"); return; }
        string dir = OpenekoRoot.Dir; var json = AssetDatabase.LoadAssetAtPath<TextAsset>(dir + "/Layout/ld_faceturn.json");
        if (json == null)
        {
            EditorUtility.DisplayDialog("LD", "このキャラには、顔の向きのデータ(Layout/ld_faceturn.json)がまだありません。\n「python ld.py install」をやり直すと、絵から自動で作って入ります。\n今は、今までの「少し横を向く」動きのままにします。", "OK"); return;
        }
        var t = avatar.GetComponent<LDFaceTurn>(); if (t == null) t = Undo.AddComponent<LDFaceTurn>(avatar);
        Undo.RecordObject(t, "LD 顔の向き"); t.json = json; t.shadowShader = Shader.Find("LD/ShadowTurn");
        var list = new List<Sprite>(); var doc = JsonUtility.FromJson<Doc>(json.text); string say = "";
        foreach (var k in doc.keys ?? new Key[0])
        {
            say += " " + k.name + (k.mirrored ? "(左右の入れ替え)" : "");
            var all = new List<Img>(k.images ?? new Img[0]); all.AddRange(k.fills ?? new Img[0]);
            foreach (var i in all)
            {
                var s = AssetDatabase.LoadAssetAtPath<Sprite>(dir + "/Parts/" + i.png + ".png");
                if (s != null) list.Add(s); else Debug.LogWarning("LD 顔の向き: 絵がありません: " + i.png);
            }
        }
        t.images = list.ToArray();
        // 少し横を向く擬似の動きとは、二重に動かさない
        var old = avatar.GetComponent<Openeko.OpenekoHeadTurn>(); if (old != null && old.enabled) { Undo.RecordObject(old, "LD 顔の向き"); old.enabled = false; }
        EditorUtility.SetDirty(t); EditorSceneManager.MarkSceneDirty(avatar.scene); Selection.activeGameObject = avatar;
        Debug.Log("LD: 顔の向きを付けました。向き:" + say + "。Play して「左右の向き」を動かすか、, (左) . (右) / (正面) で試せます。");
    }
}
