// 首の曲がり: 首の絵を細かい網にして、根本(体側)は動かず、頭との境目ほど大きく曲がる。
// 重みは画像で塗る: Assets/Openeko/Weights/neck_weight.png (黒=動かない=青 / 白=頭と一緒に動く=赤)。
//   塗ったら、メニュー「Openeko > Bake Neck Weights」で反映。
// 曲がる量・頭の位置の補正は OpenekoMotion が毎フレーム入れる(首かしげの連動)。
// 外したいとき: このコンポーネントのチェックを外す(首の絵も元に戻る)。
using System;
using UnityEngine;

namespace Openeko
{
    [DefaultExecutionOrder(50)]
    [DisallowMultipleComponent]
    public class OpenekoNeck : MonoBehaviour
    {
        public SpriteRenderer sprite;                 // 首の絵
        public Transform basePoint;                   // 首の根本(ここを中心に曲がる。Sceneで動かして合わせる)
        public int weightGrid = 0;                    // 重みの細かさ(自動)
        public float[] weights;                       // 頂点ごとの重み 0〜1(自動)
        [Range(0.3f, 3f)] public float weightPower = 1f;   // 大きいほど、頭に近い側だけが曲がる

        [Header("頭へのくっつき(上端だけ、頭と同じ傾きに合わせて伸びる)")]
        public float followRange = 0.25f;             // 首の上端から、どこまで下を頭に合わせるか(0.01 = 元絵で1px)。広いほどゆるやかに伸びる
        public float topExtend = 0f;                  // 首の上端を、さらに上へ伸ばす量(基本は0。切れ目が見えるときだけ少し)
        public float topCutPx = 5f;                   // 絵の上端のふち(暗い線)を隠す幅(px)

        [NonSerialized] public float bendDeg;         // 頭との境目での曲がり角度(OpenekoMotion が入れる)
        [NonSerialized] public Vector2 shift;         // 頭との境目でのずれ(NeckPivot 内の座標。OpenekoMotion が入れる)
        [NonSerialized] public float headDeg;         // 頭の傾き(OpenekoMotion が入れる)
        [NonSerialized] public Vector2 headPos;       // 頭の支点の、いまの位置(NeckPivot 内の座標。OpenekoMotion が入れる)
        [NonSerialized] public float headRestY;       // 頭の支点の、傾いていないときの高さ(NeckPivot 内の座標。OpenekoMotion が入れる)
        float prevHeadDeg; Vector2 prevHeadPos;

        Mesh mesh;
        GameObject meshObj;
        Vector3[] baseVerts, verts;
        float prevBend = float.NaN; Vector2 prevShift;
        Transform space;                              // 首の支点(NeckPivot)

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
            if (sprite == null || sprite.sprite == null || weights == null || weightGrid < 2 || basePoint == null) return;
            int grid = weightGrid, n = grid + 1;
            if (weights.Length != n * n) { Debug.LogWarning("Openeko: 首の重みの数が合いません。Openeko > Bake Neck Weights を押してください。"); return; }
            space = sprite.transform.parent != null ? sprite.transform.parent : sprite.transform;

            var sp = sprite.sprite; var tex = sp.texture; var rect = sp.textureRect; float ppu = sp.pixelsPerUnit; var pv = sp.pivot;
            bool ext = topExtend > 0.0001f;
            int rows = n + (ext ? 1 : 0);                                   // 伸ばす分の、1段ぶんの頂点を上に足す
            baseVerts = new Vector3[n * rows]; verts = new Vector3[n * rows];
            var uvs = new Vector2[n * rows];
            float cutV = Mathf.Clamp01((rect.height - Mathf.Max(0f, topCutPx)) / rect.height);   // これより上は、この高さの色で埋める
            for (int y = 0; y < rows; y++)
                for (int x = 0; x < n; x++)
                {
                    bool extra = y >= n;
                    float u = x / (float)grid;
                    float v = extra ? 1f : y / (float)grid;
                    float py = extra ? rect.height + topExtend * ppu : v * rect.height;
                    baseVerts[y * n + x] = new Vector3((u * rect.width - pv.x) / ppu, (py - pv.y) / ppu, 0f);
                    float vuv = Mathf.Min(v, cutV);
                    uvs[y * n + x] = new Vector2((rect.x + u * rect.width) / tex.width, (rect.y + vuv * rect.height) / tex.height);
                }
            var tris = new int[(rows - 1) * grid * 6]; int t = 0;
            for (int y = 0; y < rows - 1; y++)
                for (int x = 0; x < grid; x++)
                {
                    int i = y * n + x;
                    tris[t++] = i; tris[t++] = i + n; tris[t++] = i + 1;
                    tris[t++] = i + 1; tris[t++] = i + n; tris[t++] = i + n + 1;
                }
            mesh = new Mesh { name = "neck_soft" };
            mesh.MarkDynamic();
            mesh.vertices = baseVerts; mesh.uv = uvs; mesh.triangles = tris;
            mesh.RecalculateBounds();

            var g = new GameObject("neck_soft");
            g.transform.SetParent(sprite.transform, false);
            g.AddComponent<MeshFilter>().sharedMesh = mesh;
            var mr = g.AddComponent<MeshRenderer>();
            mr.sharedMaterial = new Material(Shader.Find("Sprites/Default")) { mainTexture = tex };
            mr.sortingLayerID = sprite.sortingLayerID;
            mr.sortingOrder = sprite.sortingOrder;
            meshObj = g;
            sprite.enabled = false;
            prevBend = float.NaN;
        }

        void LateUpdate()
        {
            if (mesh == null) return;
            if (Mathf.Approximately(bendDeg, prevBend) && (shift - prevShift).sqrMagnitude < 1e-10f
                && Mathf.Approximately(headDeg, prevHeadDeg) && (headPos - prevHeadPos).sqrMagnitude < 1e-10f) return;
            prevBend = bendDeg; prevShift = shift; prevHeadDeg = headDeg; prevHeadPos = headPos;
            float extraDeg = headDeg - bendDeg;                       // 上端で、首の傾きと頭の傾きの差
            float range = Mathf.Max(0.01f, followRange);

            // 絵の座標 → 首の支点の座標 へ変える行列(曲げる計算は、頭と同じ座標系でする)
            Matrix4x4 toSpace = space.worldToLocalMatrix * sprite.transform.localToWorldMatrix;
            Matrix4x4 back = toSpace.inverse;
            Vector3 B = space.InverseTransformPoint(basePoint.position);
            for (int i = 0; i < baseVerts.Length; i++)
            {
                float w = Mathf.Pow(Mathf.Clamp01(i < weights.Length ? weights[i] : 1f), weightPower);   // 伸ばした部分は、頭と同じ(重み1)
                Vector3 p = toSpace.MultiplyPoint3x4(baseVerts[i]);
                float rx = p.x - B.x, ry = p.y - B.y;
                float a = bendDeg * w * Mathf.Deg2Rad;
                float c = Mathf.Cos(a), s = Mathf.Sin(a);
                float restY = p.y;                                        // 曲げる前の高さ
                p.x = B.x + rx * c - ry * s + shift.x * w;
                p.y = B.y + rx * s + ry * c + shift.y * w;
                // 上端ぎわだけ、頭の支点を中心に、頭と同じ傾きまで追加で回す(首が頭にくっついて伸びる)
                float tF = Mathf.Clamp01(1f - (headRestY - restY) / range);
                tF = tF * tF * (3f - 2f * tF);
                if (tF > 0f)
                {
                    float a2 = extraDeg * tF * Mathf.Deg2Rad;
                    float c2 = Mathf.Cos(a2), s2 = Mathf.Sin(a2);
                    float qx = p.x - headPos.x, qy = p.y - headPos.y;
                    p.x = headPos.x + qx * c2 - qy * s2;
                    p.y = headPos.y + qx * s2 + qy * c2;
                }
                verts[i] = back.MultiplyPoint3x4(p);
            }
            mesh.vertices = verts;
            mesh.RecalculateBounds();
        }
    }
}
