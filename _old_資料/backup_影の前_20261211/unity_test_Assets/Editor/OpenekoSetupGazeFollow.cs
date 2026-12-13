// メニュー「Openeko > Add Gaze Follow」: 視線に合わせて顔の中身(目・眉・口など)が少しついていく設定を自動で入れる。
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;
using Openeko;

public static class OpenekoSetupGazeFollow
{
    [MenuItem("Openeko/旧ML2D/Add Gaze Follow")]
    public static void Add()
    {
        var g = Object.FindObjectOfType<OpenekoGaze>();
        var m = Object.FindObjectOfType<OpenekoMotion>();
        if (g == null || m == null || m.headPivot == null) { Debug.LogError("Openeko: OpenekoGaze か OpenekoMotion(頭)が見つかりません。"); return; }
        Undo.RecordObject(g, "Add Gaze Follow");
        var list = new List<OpenekoGaze.FacePart>();
        var face = m.headPivot.Find("Face");
        if (face != null)
            foreach (Transform c in face)
                {
                    // 輪郭(face_base)は動かさない。動かすと首との継ぎ目が見えてしまう
                    bool outline = c.name.ToLower().Contains("face_base");
                    list.Add(new OpenekoGaze.FacePart { part = c, follow = outline ? 0f : 1f });
                }
        // 前髪は顔の中身より少なめに(奥にあるぶん動きを小さく)
        foreach (Transform c in m.headPivot)
            if (c.name.ToLower().Contains("hair_front"))
                list.Add(new OpenekoGaze.FacePart { part = c, follow = 0.5f });
        g.faceParts = list.ToArray();
        g.headRef = m.headPivot;
        EditorUtility.SetDirty(g);
        Selection.activeGameObject = g.gameObject;
        Debug.Log("Openeko: 視線に顔がついていく設定を入れました(" + list.Count + "個)。再生中、マウスで L キー → マウスを目で追います。数値は Gaze の「視線に顔がついていく」で調整。");
    }
}
