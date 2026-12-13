// あごの重み: 顔の輪郭(face_base)を細かい網にして、頷くとき、あご(下)ほど大きく下がる。上(額)は動かない。
//   → 「頭ぜんたいが手前に落ちる」感じが出る。
// 重みは画像で塗る: Assets/Openeko/Weights/face_base_weight.png (黒=動かない / 白=よく下がる)。
//   塗ったら、メニュー「Openeko > Bake Chin Weights」で反映。
// 下がる量は OpenekoMotion の「あごが下がる量」で決まる(頷きの波形に合わせて毎フレーム入る)。
// 外したいとき: このコンポーネントのチェックを外す(輪郭の絵も元に戻る)。
using System;
using UnityEngine;

namespace Openeko
{
    [DefaultExecutionOrder(50)]
    [DisallowMultipleComponent]
    public class OpenekoChin : MonoBehaviour
    {
        public SpriteRenderer sprite;                 // 顔の輪郭の絵
        public int weightGrid = 0;                    // 重みの細かさ(自動)
        public float[] weights;                       // 頂点ごとの重み 0〜1(自動)
        [Range(0.3f, 3f)] public float weightPower = 1f;   // 大きいほど、あごの先だけが下がる

        [NonSerialized] public float drop;            // いま下げる量(OpenekoMotion が入れる)

        Mesh mesh;
        GameObject meshObj;
        Vector3[] baseVerts, verts;
        float prevDrop = float.NaN;

        void OnEnable()
        {
            if (sprite == null) sprite = GetComponent<SpriteRenderer>();
            BuildMesh();
        }

        void OnDisable()
        {
            if (meshObj != null) Destroy(meshObj);
            meshObj = null; mesh = null;
            if (sprite != null) sprite.enabled = true;
        }

        void BuildMesh()
        {
            mesh = null;
            if (sprite == null || sprite.sprite == null || weights == null || weightGrid < 2) return;
            int grid = weightGrid, n = grid + 1;
            if (weights.Length != n * n) { Debug.LogWarning("Openeko: あごの重みの数が合いません。Openeko > Bake Chin Weights を押してください。"); return; }

            var sp = sprite.sprite; var tex = sp.texture; var rect = sp.textureRect; float ppu = sp.pixelsPerUnit; var pv = sp.pivot;
            baseVerts = new Vector3[n * n]; verts = new Vector3[n * n];
            var uvs = new Vector2[n * n];
            for (int y = 0; y < n; y++)
                for (int x = 0; x < n; x++)
                {
                    float u = x / (float)grid, v = y / (float)grid;
                    baseVerts[y * n + x] = new Vector3((u * rect.width - pv.x) / ppu, (v * rect.height - pv.y) / ppu, 0f);
                    uvs[y * n + x] = new Vector2((rect.x + u * rect.width) / tex.width, (rect.y + v * rect.height) / tex.height);
                }
            var tris = new int[grid * grid * 6]; int t = 0;
            for (int y = 0; y < grid; y++)
                for (int x = 0; x < grid; x++)
                {
                    int i = y * n + x;
                    tris[t++] = i; tris[t++] = i + n; tris[t++] = i + 1;
                    tris[t++] = i + 1; tris[t++] = i + n; tris[t++] = i + n + 1;
                }
            mesh = new Mesh { name = "face_base_soft" };
            mesh.MarkDynamic();
            mesh.vertices = baseVerts; mesh.uv = uvs; mesh.triangles = tris;
            mesh.RecalculateBounds();

            var g = new GameObject("face_base_soft");
            g.transform.SetParent(sprite.transform, false);
            g.AddComponent<MeshFilter>().sharedMesh = mesh;
            var mr = g.AddComponent<MeshRenderer>();
            mr.sharedMaterial = new Material(Shader.Find("Sprites/Default")) { mainTexture = tex };
            mr.sortingLayerID = sprite.sortingLayerID;
            mr.sortingOrder = sprite.sortingOrder;
            meshObj = g;
            sprite.enabled = false;
            prevDrop = float.NaN;
        }

        void LateUpdate()
        {
            if (mesh == null) return;
            if (Mathf.Approximately(drop, prevDrop)) return;   // 変わっていなければ何もしない
            prevDrop = drop;
            for (int i = 0; i < baseVerts.Length; i++)
            {
                float w = Mathf.Pow(Mathf.Clamp01(weights[i]), weightPower);
                var b = baseVerts[i];
                verts[i] = new Vector3(b.x, b.y - drop * w, 0f);
            }
            mesh.vertices = verts;
            mesh.RecalculateBounds();
        }
    }
}
