// メニュー「Openeko > Setup Motion」: 動きに必要な準備を、いまのシーンに自動でする。
//  - 新しい髪(後ろ髪・サイド・前髪)を、頭(HeadPivot)の下に入れる
//  - 髪ごとに「付け根の支点」を作って、そこを軸に揺れるようにする
//  - 襟(collar_back)を体(BodyPivot)の下に入れる
//  - Avatar に OpenekoMotion を付けて、つなぐ
// 何回押してもよい(すでに済んでいるところは飛ばす)。位置は変わらない。
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;
using Openeko;

public static class OpenekoSetupMotion
{
    static Transform FindDeep(Transform root, string name)
    {
        if (root.name == name) return root;
        for (int i = 0; i < root.childCount; i++)
        {
            var r = FindDeep(root.GetChild(i), name);
            if (r != null) return r;
        }
        return null;
    }

    [MenuItem("Openeko/旧ML2D/Setup Motion")]
    public static void Setup()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { Debug.LogError("Openeko: シーンに Avatar が見つかりません。"); return; }
        var head = FindDeep(avatar.transform, "HeadPivot");
        var body = FindDeep(avatar.transform, "BodyPivot");
        if (head == null || body == null) { Debug.LogError("Openeko: HeadPivot / BodyPivot が見つかりません。"); return; }

        // 髪: 名前 → (ゆらゆら角度, 重力で垂れる強さ, 位相)
        var spec = new (string name, float amb, float grav, float inertia, float phase)[]
        {
            ("hair_back_new",  0.8f, 0.30f, 0.025f, 0.0f),
            ("hair_side_L",    2.0f, 0.45f, 0.050f, 1.3f),
            ("hair_side_R",    2.0f, 0.45f, 0.050f, 2.6f),
            ("hair_front_new", 1.0f, 0.25f, 0.030f, 0.7f),
        };
        var items = new List<OpenekoMotion.HairItem>();
        foreach (var s in spec)
        {
            var t = FindDeep(avatar.transform, s.name) ?? FindDeep(avatar.transform, s.name.Replace("_new", ""));
            if (t == null) { Debug.LogWarning("Openeko: 見つかりません(飛ばします): " + s.name); continue; }
            Transform piv;
            if (t.parent != null && t.parent.name.EndsWith("_Pivot")) piv = t.parent;
            else
            {
                var sr = t.GetComponent<SpriteRenderer>();
                if (sr == null) continue;
                var b = sr.bounds;
                var g = new GameObject(t.name + "_Pivot");
                Undo.RegisterCreatedObjectUndo(g, "Setup Motion");
                g.transform.SetParent(head, false);
                g.transform.position = new Vector3(b.center.x, b.max.y, t.position.z);
                Undo.SetTransformParent(t, g.transform, "Setup Motion");   // 見た目の位置は変えない
                piv = g.transform;
            }
            items.Add(new OpenekoMotion.HairItem { pivot = piv, ambientDeg = s.amb, gravityFollow = s.grav, inertiaGain = s.inertia, phase = s.phase });
        }

        var collar = FindDeep(avatar.transform, "collar_back");
        if (collar != null && collar.parent != body) Undo.SetTransformParent(collar, body, "Setup Motion");

        var m = avatar.GetComponent<OpenekoMotion>();
        if (m == null) m = Undo.AddComponent<OpenekoMotion>(avatar);
        m.bodyPivot = body; m.headPivot = head; m.hair = items.ToArray();
        EditorUtility.SetDirty(m);
        OpenekoHairRegister.Run(false);              // 自分で作った髪の付け根(hair_…_Pivot)も一覧に足す
        Selection.activeGameObject = avatar;
        Debug.Log("Openeko: 動きの準備ができました。Playして、Avatar の Openeko Motion の数字を触って調整してください。");
    }
}
