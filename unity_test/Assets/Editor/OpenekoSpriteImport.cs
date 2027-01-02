// Assets/Openeko/Parts 内のPNGを、取り込み時に自動でSprite設定にする。
// (手でInspectorを触らなくてよい。軽量化のため mipmap と Read/Write は切る)
using UnityEditor;
using UnityEngine;

public class OpenekoSpriteImport : AssetPostprocessor
{
    // 設定を変えたら番号を上げる(上げると、パーツが自動で取り込み直される)
    public override uint GetVersion() { return 2; }

    void OnPreprocessTexture()
    {
        if (!assetPath.StartsWith("Assets/Openeko/Parts/") && !assetPath.StartsWith("Assets/Reimu/Parts/") && !assetPath.StartsWith("Assets/OpenekoLD/Parts/") && !(assetPath.StartsWith("Assets/LD/") && (assetPath.Contains("/Parts/") || assetPath.Contains("/Rig/arm3d/")))) return;
        var ti = (TextureImporter)assetImporter;
        ti.textureType = TextureImporterType.Sprite;
        ti.spriteImportMode = SpriteImportMode.Single;
        ti.spritePixelsPerUnit = 100;
        ti.mipmapEnabled = false;
        // LDの髪・布はセットアップで透明度を読む。再取り込み時も設定を維持する。
        if (!assetPath.StartsWith("Assets/LD/")) ti.isReadable = false;
        ti.alphaIsTransparency = true;
        ti.filterMode = FilterMode.Bilinear;
        ti.maxTextureSize = 4096;
        ti.textureCompression = TextureImporterCompression.CompressedHQ;
        // LD のパーツ: 縮小表示で細い毛先がチラつく(キラキラする)のを防ぐため、ミップマップを入れる
        if (assetPath.StartsWith("Assets/OpenekoLD/Parts/") || assetPath.StartsWith("Assets/LD/"))
        {
            ti.mipmapEnabled = true;
            ti.mipmapFilter = TextureImporterMipFilter.BoxFilter;      // Kaiser は線のまわりに明るいふち(髪のすき間の白い点・手の縁の肌色)が出るので、Box にした
            ti.filterMode = FilterMode.Trilinear;
            ti.textureCompression = TextureImporterCompression.Uncompressed;   // 圧縮のにじみも避ける(パーツは数が少ないので容量は問題にならない)
        }

        var s = new TextureImporterSettings();
        ti.ReadTextureSettings(s);
        s.spriteMeshType = SpriteMeshType.FullRect;
        s.spriteAlignment = (int)SpriteAlignment.Center;
        ti.SetTextureSettings(s);
    }
}
