// 髪のゆれ: 髪の絵を細かい網にして、根元(上)は動かず、毛先ほどよく動く。
//   - 何もしなくても、毛束ごとにタイミングをずらして、ゆらゆらする(横の位置で位相がずれる)
//   - 頭が動くと、毛先が遅れて振れる(根元より毛先のほうが、さらに遅れる)
// 重みは画像で塗る: Assets/Openeko/Weights/<絵の名前>_weight.png (黒=固定 / 白=よく動く)。 塗ったら「Openeko > Bake Hair Weights」。
// 外したいとき: このコンポーネントのチェックを外す(絵も元に戻る)。
using System;
using UnityEngine;

namespace Openeko
{
    [DefaultExecutionOrder(60)]
    [DisallowMultipleComponent]
    public class OpenekoHairSway : MonoBehaviour
    {
        public SpriteRenderer sprite;
        public Transform headPivot;                   // 頭の動きを見る元(空なら OpenekoMotion から自動)
        public int weightGrid = 0;                    // 重みの細かさ(自動)
        public float[] weights;                       // 頂点ごとの重み(自動)

        [Header("全体")]
        [Range(0f, 3f)] public float intensity = 1f;          // 動きの大きさ(倍率)。0で止まる
        [Range(0.3f, 3f)] public float weightPower = 1f;      // 大きいほど、根元が動かず毛先だけが動く

        [Header("何もしなくてもゆらゆら")]
        public float ambientDeg = 3.5f;               // ゆらゆらの角度(毛先での最大)
        public float ambientSpeed = 1.3f;             // ゆらゆらの速さ
        public float strandSpread = 3f;               // 毛束ごとのずれ(大きいほど、横の位置でバラバラに揺れる)

        [Header("頭の動きへの反応")]
        public float turnGain = 0.05f;                // 頭が傾いたとき、遅れて振れる強さ
        public float moveGain = 40f;                  // 頭が横に動いたとき、遅れて振れる強さ
        public float smoothTime = 0.12f;              // 根元側が追いつく遅さ(秒)
        public float tipLag = 1.8f;                   // 毛先は、根元の何倍遅れるか
        public float maxDeg = 18f;                    // 振れる角度の上限(はみ出し防止)

        Mesh mesh; GameObject meshObj;
        Vector3[] baseVerts, verts;
        Vector2 root;
        float a1, v1, a2, v2;
        float prevZ, prevX; bool first = true;

        void OnEnable()
        {
            if (sprite == null) sprite = GetComponent<SpriteRenderer>();
            if (headPivot == null) { var m = FindObjectOfType<OpenekoMotion>(); if (m != null) headPivot = m.headPivot; }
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
            if (weights.Length != n * n) { Debug.LogWarning("Openeko: 髪の重みの数が合いません。Openeko > Bake Hair Weights を押してください。"); return; }
            var sp = sprite.sprite; var tex = sp.texture; var rect = sp.textureRect; float ppu = sp.pixelsPerUnit; var pv = sp.pivot;
            bool flip = sprite.flipX;
            baseVerts = new Vector3[n * n]; verts = new Vector3[n * n];
            var uvs = new Vector2[n * n];
            for (int y = 0; y < n; y++)
                for (int x = 0; x < n; x++)
                {
                    float u = x / (float)grid, v = y / (float)grid;
                    float uu = flip ? 1f - u : u;
                    baseVerts[y * n + x] = new Vector3((u * rect.width - pv.x) / ppu, (v * rect.height - pv.y) / ppu, 0f);
                    uvs[y * n + x] = new Vector2((rect.x + uu * rect.width) / tex.width, (rect.y + v * rect.height) / tex.height);
                }
            var tris = new int[grid * grid * 6]; int t = 0;
            for (int y = 0; y < grid; y++)
                for (int x = 0; x < grid; x++)
                {
                    int i = y * n + x;
                    tris[t++] = i; tris[t++] = i + n; tris[t++] = i + 1;
                    tris[t++] = i + 1; tris[t++] = i + n; tris[t++] = i + n + 1;
                }
            root = new Vector2((0.5f * rect.width - pv.x) / ppu, (rect.height - pv.y) / ppu);    // 絵の上辺の真ん中
            mesh = new Mesh { name = sprite.name + "_sway" };
            mesh.MarkDynamic();
            mesh.vertices = baseVerts; mesh.uv = uvs; mesh.triangles = tris;
            mesh.RecalculateBounds();

            var g = new GameObject(sprite.name + "_sway");
            g.transform.SetParent(sprite.transform, false);
            g.AddComponent<MeshFilter>().sharedMesh = mesh;
            var mr = g.AddComponent<MeshRenderer>();
            mr.sharedMaterial = new Material(Shader.Find("Sprites/Default")) { mainTexture = tex };
            mr.sortingLayerID = sprite.sortingLayerID;
            mr.sortingOrder = sprite.sortingOrder;
            meshObj = g;
            sprite.enabled = false;
            first = true;
        }

        void LateUpdate()
        {
            if (mesh == null) return;
            float dt = Mathf.Max(0.0001f, Time.deltaTime);
            float z = 0f, x = 0f;
            if (headPivot != null) { z = headPivot.eulerAngles.z; if (z > 180f) z -= 360f; x = headPivot.position.x; }
            if (first) { prevZ = z; prevX = x; first = false; }
            float dz = Mathf.DeltaAngle(prevZ, z) / dt, dx = (x - prevX) / dt;
            prevZ = z; prevX = x;

            float target = Mathf.Clamp((-dz * turnGain - dx * moveGain) * intensity, -maxDeg, maxDeg);
            a1 = Mathf.SmoothDamp(a1, target, ref v1, Mathf.Max(0.01f, smoothTime));
            a2 = Mathf.SmoothDamp(a2, target, ref v2, Mathf.Max(0.01f, smoothTime * Mathf.Max(1f, tipLag)));

            float t = Time.time;
            for (int i = 0; i < baseVerts.Length; i++)
            {
                var b = baseVerts[i];
                float w = Mathf.Pow(Mathf.Clamp01(weights[i]), weightPower);
                if (w <= 0.0001f) { verts[i] = b; continue; }
                float xn = b.x - root.x;                                              // 横の位置(毛束ごとのずれ用)
                float amb = Mathf.Sin(t * ambientSpeed + xn * strandSpread) * ambientDeg
                          + Mathf.Sin(t * ambientSpeed * 0.63f + xn * strandSpread * 1.7f + 1.3f) * ambientDeg * 0.5f;
                float ang = (Mathf.Lerp(a1, a2, w) + amb * intensity) * w;
                float r = ang * Mathf.Deg2Rad, c = Mathf.Cos(r), s = Mathf.Sin(r);
                float dxv = b.x - root.x, dyv = b.y - root.y;
                verts[i] = new Vector3(root.x + dxv * c - dyv * s, root.y + dxv * s + dyv * c, 0f);
            }
            mesh.vertices = verts;
            mesh.RecalculateBounds();
        }
    }
}
