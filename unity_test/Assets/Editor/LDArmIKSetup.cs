// LD/14 腕を手で動かす試作: 部品の画像と arm_layout.json があるフォルダから、テスト用のシーンとプレハブを作る。
//   今あるキャラの素材・シーン・LDForearm には触らない(独立した試作)。
//   使い方: Project でフォルダ(例 Assets/OpenekoLD/ArmIK/Mokou)を選んでメニューを押す → 作ったシーンで再生 → 手をドラッグ。
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class LDArmIKSetup
{
    [System.Serializable] public class Pt { public float x, y; }
    [System.Serializable] public class Part { public string name, file; public float x, y, w, h; public int order; }
    [System.Serializable] public class Layout
    {
        public string name; public float width, height, pixelsPerUnit = 100f, centerX;
        public Part[] parts; public Pt shoulder, elbow, wrist; public bool mirror = true;
    }

    const string DefaultFolder = "Assets/OpenekoLD/ArmIK/Mokou";

    [MenuItem("LD/14 腕を手で動かす試作 (Arm IK)", false, 14)]
    public static void Build()
    {
        string folder = SelectedFolder();
        string jsonPath = folder + "/arm_layout.json";
        if (!File.Exists(jsonPath)) { EditorUtility.DisplayDialog("LD 腕IK", "arm_layout.json が見つかりません。\n部品のフォルダ(例 " + DefaultFolder + ")を選んでから押してください。", "OK"); return; }
        var lay = JsonUtility.FromJson<Layout>(File.ReadAllText(jsonPath));
        if (lay == null || lay.parts == null || lay.shoulder == null || lay.elbow == null || lay.wrist == null) { Debug.LogWarning("LD 腕IK: arm_layout.json の中身が足りません。"); return; }
        if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;

        string scenePath = folder + "/ArmIK_Test.unity";
        if (File.Exists(scenePath) && !EditorUtility.DisplayDialog("LD 腕IK", scenePath + " を作り直します(このフォルダの試作用シーンだけ)。", "作り直す", "やめる")) return;

        // 部品の画像をスプライトとして読み込む
        foreach (var p in lay.parts)
        {
            var ti = AssetImporter.GetAtPath(folder + "/" + p.file) as TextureImporter;
            if (ti == null) continue;
            ti.textureType = TextureImporterType.Sprite;
            ti.spriteImportMode = SpriteImportMode.Single;
            ti.spritePixelsPerUnit = lay.pixelsPerUnit;
            ti.alphaIsTransparency = true;
            ti.mipmapEnabled = false;
            ti.SaveAndReimport();
        }

        var scene = EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects, NewSceneMode.Single);
        float ppu = lay.pixelsPerUnit;
        // 絵の座標(左上原点・y下向き・px) → シーンの座標(絵の中心が原点・y上向き・ユニット)
        System.Func<float, float, Vector3> U = (x, y) => new Vector3((x - lay.width * .5f) / ppu, (lay.height * .5f - y) / ppu, 0f);

        var root = new GameObject(string.IsNullOrEmpty(lay.name) ? "ArmIK" : lay.name + "_ArmIK");
        var body = Find(lay, "body");
        if (body != null) Sprite(root.transform, folder, body, U(body.x + body.w * .5f, body.y + body.h * .5f));

        var cx = lay.centerX > 0f ? lay.centerX : lay.width * .5f;
        var left = BuildArm(root.transform, "Arm_L(画面左)", folder, lay, U, cx, 1f);
        LDArmIK right = null;
        if (lay.mirror) right = BuildArm(root.transform, "Arm_R(反転)", folder, lay, U, cx, -1f);
        left.showHelp = true;

        var cam = Camera.main;
        if (cam != null)
        {
            cam.orthographic = true;
            cam.orthographicSize = lay.height * .5f / ppu * .62f;
            cam.transform.position = new Vector3(0f, (lay.height * .5f - lay.shoulder.y) / ppu - cam.orthographicSize * .25f, -10f);
            cam.backgroundColor = new Color(.85f, .87f, .9f);
        }

        EditorSceneManager.SaveScene(scene, scenePath);
        PrefabUtility.SaveAsPrefabAssetAndConnect(root, folder + "/ArmIK_Test.prefab", InteractionMode.AutomatedAction);
        Selection.activeGameObject = left.gameObject;
        Debug.Log("LD 腕IK: " + scenePath + " を作りました。再生して手をドラッグ、R キーで基準姿勢に戻ります。肩・肘・手首の支点は Arm_L の子で動かせます。");
    }

    static LDArmIK BuildArm(Transform root, string name, string folder, Layout lay, System.Func<float, float, Vector3> U, float cx, float mirror)
    {
        // 腕の親は体の中心線に置く。反対側は x の大きさを -1 にするだけで、同じ絵と同じリグを使う。
        var arm = new GameObject(name).transform;
        arm.SetParent(root, false);
        var c = U(cx, 0f); c.y = 0f;
        arm.localPosition = c;
        arm.localScale = new Vector3(mirror, 1f, 1f);
        System.Func<float, float, Vector3> L = (x, y) => U(x, y) - c;   // 腕の親の中の座標

        var s = Pivot(arm, "肩の支点", L(lay.shoulder.x, lay.shoulder.y));
        var e = Pivot(s, "肘の支点", L(lay.elbow.x, lay.elbow.y) - L(lay.shoulder.x, lay.shoulder.y));
        var w = Pivot(e, "手首の支点", L(lay.wrist.x, lay.wrist.y) - L(lay.elbow.x, lay.elbow.y));

        var up = Find(lay, "upper"); var fo = Find(lay, "fore"); var ha = Find(lay, "hand");
        if (up != null) Sprite(s, folder, up, L(up.x + up.w * .5f, up.y + up.h * .5f) - L(lay.shoulder.x, lay.shoulder.y));
        if (fo != null) Sprite(e, folder, fo, L(fo.x + fo.w * .5f, fo.y + fo.h * .5f) - L(lay.elbow.x, lay.elbow.y));
        SpriteRenderer hr = null;
        if (ha != null) hr = Sprite(w, folder, ha, L(ha.x + ha.w * .5f, ha.y + ha.h * .5f) - L(lay.wrist.x, lay.wrist.y));

        var ik = arm.gameObject.AddComponent<LDArmIK>();
        ik.shoulder = s; ik.elbow = e; ik.wrist = w; ik.hand = hr; ik.side = 1f;
        return ik;
    }

    static Transform Pivot(Transform parent, string name, Vector3 local)
    {
        var t = new GameObject(name).transform; t.SetParent(parent, false); t.localPosition = local; return t;
    }

    static SpriteRenderer Sprite(Transform parent, string folder, Part p, Vector3 local)
    {
        var g = new GameObject(p.name); g.transform.SetParent(parent, false); g.transform.localPosition = local;
        var sr = g.AddComponent<SpriteRenderer>();
        sr.sprite = AssetDatabase.LoadAssetAtPath<Sprite>(folder + "/" + p.file);
        sr.sortingOrder = p.order;
        if (sr.sprite == null) Debug.LogWarning("LD 腕IK: " + p.file + " を読み込めませんでした。");
        return sr;
    }

    static Part Find(Layout lay, string n) { foreach (var p in lay.parts) if (p.name == n) return p; return null; }

    static string SelectedFolder()
    {
        var o = Selection.activeObject;
        if (o != null)
        {
            var path = AssetDatabase.GetAssetPath(o);
            if (!string.IsNullOrEmpty(path))
            {
                if (AssetDatabase.IsValidFolder(path)) return path;
                var dir = Path.GetDirectoryName(path).Replace('\\', '/');
                if (File.Exists(dir + "/arm_layout.json")) return dir;
            }
        }
        return DefaultFolder;
    }
}
