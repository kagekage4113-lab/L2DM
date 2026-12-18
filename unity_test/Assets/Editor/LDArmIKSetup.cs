// LD/14 腕を手で動かす試作: 部品の画像と arm_layout.json があるフォルダから、テスト用のシーンとプレハブを作る。
//   今あるキャラの素材・シーン・LDForearm には触らない(独立した試作)。
//   arm_layout.json の mesh が true で腕の絵(armTexture)があれば、腕を1枚の網目(LDArmMesh)にする:
//   関節の点は動かさず、肩・肘・手首のまわりの絵を伸び縮みさせて曲げる。画面左の腕を手前、反転した腕を奥に描く。
//   hands(手の絵の一覧)があれば、手は腕の網目と別の絵にして手首の支点の子に置き、LDHandSwitch で入れ替える
//   (腕を組むと「腕組みの手」に替えて、手先を反対の上腕へ向ける)。腕の絵は上腕と前腕だけの物(armTexture)を使う。
//   描く順: 体 0、反転した腕の手 1・網目 2、画面左の腕の手 3・網目 4(手は自分の袖の下、反対の腕の上)。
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
        public bool mesh; public string armTexture; public Pt armTopLeft, handCenter;
        public Part[] hands; public string handNormal = "original", handCrossed = "rest";   // 手を別の絵にする時(網目の腕だけ)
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
        bool useHands = lay.hands != null && lay.hands.Length > 0;
        if (useHands)
            foreach (var p in lay.hands)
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
        Material meshMat = null; Texture2D armTex = null;
        bool useMesh = lay.mesh && !string.IsNullOrEmpty(lay.armTexture) && lay.armTopLeft != null && File.Exists(folder + "/" + lay.armTexture);
        if (lay.mesh && !useMesh) Debug.LogWarning("LD 腕IK: 網目の腕の絵(armTexture)が見つからないので、部品の絵で作ります。");
        if (useMesh)
        {
            // 網目の腕の絵: 頂点を作るため読み取りを許可する(スプライトにはしない)
            string tp = folder + "/" + lay.armTexture;
            var ti = AssetImporter.GetAtPath(tp) as TextureImporter;
            if (ti != null)
            {
                ti.textureType = TextureImporterType.Default;
                ti.isReadable = true;
                ti.alphaIsTransparency = true;
                ti.mipmapEnabled = false;
                ti.wrapMode = TextureWrapMode.Clamp;
                ti.npotScale = TextureImporterNPOTScale.None;
                ti.textureCompression = TextureImporterCompression.Uncompressed;
                ti.SaveAndReimport();
            }
            armTex = AssetDatabase.LoadAssetAtPath<Texture2D>(tp);
            var sh = Shader.Find("Sprites/Default");
            if (armTex == null || sh == null) { Debug.LogWarning("LD 腕IK: 網目の腕の絵か Sprites/Default が読めないので、部品の絵で作ります。"); useMesh = false; }
            else
            {
                string mp = folder + "/arm_mesh.mat";
                meshMat = AssetDatabase.LoadAssetAtPath<Material>(mp);
                if (meshMat == null) { meshMat = new Material(sh); AssetDatabase.CreateAsset(meshMat, mp); }
                meshMat.shader = sh; meshMat.mainTexture = armTex;
                EditorUtility.SetDirty(meshMat);
            }
        }

        var scene = EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects, NewSceneMode.Single);
        float ppu = lay.pixelsPerUnit;
        // 絵の座標(左上原点・y下向き・px) → シーンの座標(絵の中心が原点・y上向き・ユニット)
        System.Func<float, float, Vector3> U = (x, y) => new Vector3((x - lay.width * .5f) / ppu, (lay.height * .5f - y) / ppu, 0f);

        var root = new GameObject(string.IsNullOrEmpty(lay.name) ? "ArmIK" : lay.name + "_ArmIK");
        var body = Find(lay, "body");
        if (body != null) Sprite(root.transform, folder, body, U(body.x + body.w * .5f, body.y + body.h * .5f));

        var cx = lay.centerX > 0f ? lay.centerX : lay.width * .5f;
        // 反転した腕(画面右)を先に作って奥に、画面左の腕を手前に描く(腕を組むと左の腕が上に来る)
        LDArmIK right = null;
        bool sepHands = useMesh && useHands;
        if (lay.mirror) right = BuildArm(root.transform, "Arm_R(反転)", folder, lay, U, cx, -1f, useMesh ? armTex : null, meshMat, sepHands ? 2 : 1);
        var left = BuildArm(root.transform, "Arm_L(画面左)", folder, lay, U, cx, 1f, useMesh ? armTex : null, meshMat, sepHands ? 4 : 2);
        left.showHelp = true;
        // 手の入れ替え: 反対の腕を知らせる
        var hl = left.GetComponent<LDHandSwitch>(); var hr = right != null ? right.GetComponent<LDHandSwitch>() : null;
        if (hl != null) hl.otherArm = right;
        if (hr != null) hr.otherArm = left;
        // 腕どうし・腕と手が重なった所の輪郭線と接触影(両腕の共通の親に置く)
        if (useMesh) root.AddComponent<LDArmOverlap>();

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
        Debug.Log("LD 腕IK: " + scenePath + " を作りました(" + (useMesh ? "網目の腕" : "部品の絵の腕") + ")。再生して手をドラッグ、R キーで基準姿勢に戻ります。肩・肘・手首の支点は Arm_L の子で動かせます。");
    }

    public static LDArmIK BuildArm(Transform root, string name, string folder, Layout lay, System.Func<float, float, Vector3> U, float cx, float mirror, Texture2D armTex, Material meshMat, int meshOrder)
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

        if (armTex != null)
        {
            // 網目の腕: 支点は絵を持たず、腕の親の子の「腕の網目」が支点の回転を読んで絵を伸び縮みさせる
            Transform hc = null;
            if (lay.handCenter != null) hc = Pivot(w, "手の中心", L(lay.handCenter.x, lay.handCenter.y) - L(lay.wrist.x, lay.wrist.y));
            var mg = new GameObject("腕の網目");
            mg.transform.SetParent(arm, false);
            mg.AddComponent<MeshFilter>();
            var mr = mg.AddComponent<MeshRenderer>();
            mr.sharedMaterial = meshMat;
            var am = mg.AddComponent<LDArmMesh>();
            am.shoulder = s; am.elbow = e; am.wrist = w; am.handCenter = hc;
            am.texture = armTex; am.pixelsPerUnit = lay.pixelsPerUnit;
            var tl = L(lay.armTopLeft.x, lay.armTopLeft.y); am.topLeft = new Vector2(tl.x, tl.y);
            am.sortingOrder = meshOrder; mr.sortingOrder = meshOrder;
            bool sep = lay.hands != null && lay.hands.Length > 0;
            am.wristBendsSleeve = !sep;   // 手が別の絵なら、袖口は前腕と一緒に動き、手だけが手首で回る
            am.Build();
            var mik = arm.gameObject.AddComponent<LDArmIK>();
            mik.shoulder = s; mik.elbow = e; mik.wrist = w; mik.hand = null; mik.grabPoint = hc; mik.side = 1f;
            if (sep)
            {
                // 手の絵(手首の支点の子、自分の袖の下)。1枚だけ見せ、LDHandSwitch が入れ替える
                var hg = new GameObject("手の絵").transform; hg.SetParent(w, false);
                var list = new System.Collections.Generic.List<LDHandSwitch.Hand>();
                foreach (var p in lay.hands)
                {
                    var sr = Sprite(hg, folder, p, L(p.x + p.w * .5f, p.y + p.h * .5f) - L(lay.wrist.x, lay.wrist.y));
                    sr.sortingOrder = meshOrder - 1;
                    sr.enabled = p.name == lay.handNormal;
                    list.Add(new LDHandSwitch.Hand { name = p.name, renderer = sr });
                }
                var hs = arm.gameObject.AddComponent<LDHandSwitch>();
                hs.arm = mik; hs.handCenter = hc; hs.hands = list.ToArray();
                if (!string.IsNullOrEmpty(lay.handNormal)) hs.normalHand = lay.handNormal;
                if (!string.IsNullOrEmpty(lay.handCrossed)) hs.crossedHand = lay.handCrossed;
            }
            return mik;
        }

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
