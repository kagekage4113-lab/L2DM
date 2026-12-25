// LD/16 全身リグ: rig.json と parts/ の絵を読み込んで、LDRigAsset(.asset)を作る。まだ何も動かさない(読むだけ)。
//   使い方: python ld.py rig <キャラ> --unity <プロジェクト> で Assets/LD/<名前>/Rig/ に入れる
//           → Project で、その名前のフォルダ(か Rig フォルダ・rig.json)を選んで、メニューを押す。
//   もう一度押すと、同じ LDRigAsset の中身を新しくする(ほかから参照していても外れない)。シーンには触らない。
using System.Collections.Generic;
using System.IO;
using Openeko;
using UnityEditor;
using UnityEngine;

public static class LDRigImport
{
    const string Title = "LD 全身リグ";
    public const float PixelsPerUnit = 100f;            // LD のほかの部品(OpenekoSpriteImport)と同じ

    [MenuItem("LD/16 全身リグ/rig.json を読み込む", false, 16)]
    public static void Import()
    {
        var found = FindSelected();
        if (found.Count == 0) { EditorUtility.DisplayDialog(Title, "rig.json が見つかりません。\nProject で、キャラのフォルダ(例: Assets/LD/Reimu)か rig.json を選んでから押してください。\n無い時は、先に python ld.py rig <キャラのフォルダ> --unity <このプロジェクト> を実行します。", "OK"); return; }
        AssetDatabase.Refresh();                             // コピーしたばかりの絵を取り込ませる
        var msg = new List<string>(); LDRigAsset last = null;
        foreach (var p in found)
        {
            try { string m; last = Load(p, out m); msg.Add(m); }
            catch (System.Exception e) { msg.Add(p + ": 読み込めませんでした。" + e.Message); Debug.LogError("[LD 全身リグ] " + p + ": " + e); }
        }
        AssetDatabase.SaveAssets();
        if (last) Selection.activeObject = last;
        Debug.Log("[LD 全身リグ]\n" + string.Join("\n", msg.ToArray()));
        EditorUtility.DisplayDialog(Title, string.Join("\n\n", msg.ToArray()), "OK");
    }

    /// <summary>選んだ物から rig.json を探す(選んだファイル、その中の rig.json、Rig/rig.json)</summary>
    static List<string> FindSelected()
    {
        var r = new List<string>();
        foreach (var o in Selection.objects)
        {
            string p = AssetDatabase.GetAssetPath(o); if (string.IsNullOrEmpty(p)) continue;
            string dir = AssetDatabase.IsValidFolder(p) ? p : Path.GetDirectoryName(p).Replace('\\', '/');
            foreach (var c in new[] { p, dir + "/rig.json", dir + "/Rig/rig.json" })
                if (Path.GetFileName(c) == "rig.json" && File.Exists(c)) { if (!r.Contains(c)) r.Add(c); break; }
        }
        return r;
    }

    /// <summary>rig.json を1つ読み、同じフォルダに LDRig_名前.asset を作る(あれば中身を新しくする)</summary>
    public static LDRigAsset Load(string jsonPath, out string message)
    {
        string dir = Path.GetDirectoryName(jsonPath).Replace('\\', '/');
        var fresh = ScriptableObject.CreateInstance<LDRigAsset>(); fresh.pixelsPerUnit = PixelsPerUnit;
        fresh.Read(File.ReadAllText(jsonPath));             // 形が違えばここで止まり、前の .asset は変わらない
        int images = 0; var lost = new List<string>();
        AssetDatabase.StartAssetEditing();
        try { foreach (var p in fresh.parts) foreach (var v in p.variants) SetImport(dir + "/" + v.image); }
        finally { AssetDatabase.StopAssetEditing(); }
        foreach (var p in fresh.parts)
            foreach (var v in p.variants)
            {
                v.sprite = AssetDatabase.LoadAssetAtPath<Sprite>(dir + "/" + v.image);
                if (v.sprite) images++; else lost.Add(v.image);
            }
        string path = dir + "/LDRig_" + fresh.characterName + ".asset";
        fresh.name = "LDRig_" + fresh.characterName;
        var a = AssetDatabase.LoadAssetAtPath<LDRigAsset>(path);
        if (a) { EditorUtility.CopySerialized(fresh, a); EditorUtility.SetDirty(a); Object.DestroyImmediate(fresh); }
        else { a = fresh; AssetDatabase.CreateAsset(a, path); }
        int est = 0; foreach (var b in a.bones) if (b.estimated) est++;
        message = a.characterName + ": 骨 " + a.bones.Length + "本(うち推定 " + est + "本)、部品 " + a.parts.Length + "個、絵 " + images + "枚、足りない素材 " + a.missing.Length + "件";
        if (lost.Count > 0) message += "\n絵が見つからない: " + string.Join(", ", lost.ToArray());
        return a;
    }

    /// <summary>Rig/parts の絵を Sprite にする。ほかの LD の部品と同じ設定(OpenekoSpriteImport は /Parts/ だけを見るので、ここで付ける)</summary>
    static void SetImport(string path)
    {
        var ti = AssetImporter.GetAtPath(path) as TextureImporter; if (ti == null) return;
        var s = new TextureImporterSettings(); ti.ReadTextureSettings(s);
        if (ti.textureType == TextureImporterType.Sprite && ti.isReadable && ti.mipmapEnabled && s.spriteMeshType == SpriteMeshType.FullRect && ti.textureCompression == TextureImporterCompression.Uncompressed && ti.maxTextureSize == 4096 && Mathf.Abs(ti.spritePixelsPerUnit - PixelsPerUnit) < .001f) return;
        ti.textureType = TextureImporterType.Sprite; ti.spriteImportMode = SpriteImportMode.Single; ti.spritePixelsPerUnit = PixelsPerUnit;
        ti.alphaIsTransparency = true; ti.maxTextureSize = 4096; ti.textureCompression = TextureImporterCompression.Uncompressed;
        ti.isReadable = true;                                // 網目を作る時に透明度を読む
        ti.mipmapEnabled = true; ti.mipmapFilter = TextureImporterMipFilter.BoxFilter; ti.filterMode = FilterMode.Trilinear; ti.wrapMode = TextureWrapMode.Clamp;
        ti.ReadTextureSettings(s); s.spriteMeshType = SpriteMeshType.FullRect; s.spriteAlignment = (int)SpriteAlignment.Center; ti.SetTextureSettings(s);
        ti.SaveAndReimport();
    }
}
