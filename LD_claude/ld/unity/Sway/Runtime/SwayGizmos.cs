// シーンビューに、揺れの網と柔らかさを色で表示する(エディタの中だけ。ビルドには入らない)。
//   青 = 硬い(根元) → 赤 = 柔らかい(先)。白い四角 = まったく動かない所。緑の線 = 見つけた根元の線。
//   髪は黄色の線が毛束の背骨、丸が節。
// Play していなくても、部品を選ぶと表示される。数値を変えるとその場で色が変わる。
#if UNITY_EDITOR
using System.Collections.Generic;
using UnityEngine;

namespace Openeko
{
    public static class SwayGizmos
    {
        public static readonly Color Hard = new Color(0.2f, 0.55f, 1f, 1f);
        public static readonly Color Soft = new Color(1f, 0.3f, 0.2f, 1f);
        public static readonly Color Pinned = new Color(1f, 1f, 1f, 0.9f);
        public static readonly Color RootLine = new Color(0.2f, 1f, 0.4f, 1f);
        public static readonly Color Spine = new Color(1f, 0.85f, 0.2f, 1f);

        public static bool Visible
        {
            get { return UnityEditor.EditorPrefs.GetBool("Openeko.Sway.Gizmos", true); }
            set { UnityEditor.EditorPrefs.SetBool("Openeko.Sway.Gizmos", value); }
        }

        public static Color SoftColor(float s) { return Color.Lerp(Hard, Soft, Mathf.Clamp01(s)); }

        class Cached { public int key; public SwaySpriteMesh sm; }
        static readonly Dictionary<int, Cached> cache = new Dictionary<int, Cached>();

        /// <summary>Play していないときのプレビュー用に、絵を解析して覚えておく。</summary>
        public static SwaySpriteMesh Preview(SpriteRenderer sr, SwayBaseSettings s, int cols, int rows, int structureKey)
        {
            if (sr == null || sr.sprite == null) return null;
            int key;
            unchecked { key = structureKey * 31 + sr.sprite.GetInstanceID() * 7 + (sr.flipX ? 1 : 0) + (sr.flipY ? 2 : 0); }
            Cached c;
            if (cache.TryGetValue(sr.GetInstanceID(), out c) && c.key == key) return c.sm;
            var sm = new SwaySpriteMesh();
            if (!sm.Analyze(sr.sprite, sr.flipX, sr.flipY, cols, rows, s.rootSide, s.autoDetectRoot, s.alphaThreshold)) sm = null;
            if (s is OpenekoHairSettings) sm?.AlignHairWeights();
            cache[sr.GetInstanceID()] = new Cached { key = key, sm = sm };
            return sm;
        }

        public static void ClearCache() { cache.Clear(); }

        public static void DrawCloth(OpenekoCloth c)
        {
            if (!Visible || c == null) return;
            var s = c.Active;
            var sr = c.GetComponent<SpriteRenderer>();
            SwaySpriteMesh sm = c.IsRunning ? c.MeshInfo : Preview(sr, s, s.gridColumns, s.gridRows, s.StructureKey());
            if (sm == null) return;
            Transform t = c.transform;
            float r = Mathf.Max(0.002f, sm.lengthLocal * t.lossyScale.y * 0.012f);
            int n = sm.rest.Length;
            for (int i = 0; i < n; i++)
            {
                Vector3 p = c.IsRunning ? (Vector3)c.PointWorld(i) : t.TransformPoint(sm.rest[i]);
                p.z = t.position.z;
                float sf = s.Softness(sm.along[i]);
                if (s.Mobility(sm.along[i]) <= 0f) { Gizmos.color = Pinned; Gizmos.DrawCube(p, Vector3.one * r * 1.6f); }
                else { Gizmos.color = SoftColor(sf); Gizmos.DrawSphere(p, r); }
            }
            DrawRootLine(sm, t);
        }

        public static void DrawHair(OpenekoHair h)
        {
            if (!Visible || h == null) return;
            var s = h.Active;
            var sr = h.GetComponent<SpriteRenderer>();
            SwaySpriteMesh sm = h.IsRunning ? h.MeshInfo : Preview(sr, s, s.gridColumns, s.gridRows, s.StructureKey());
            if (sm == null) return;
            Transform t = h.transform;
            float r = Mathf.Max(0.002f, sm.lengthLocal * t.lossyScale.y * 0.01f);
            int n = sm.rest.Length;
            for (int i = 0; i < n; i++)
            {
                Vector3 p = h.IsRunning ? t.TransformPoint(sm.deformed[i]) : t.TransformPoint(sm.rest[i]);
                float weight = h.VertexWeight(sm, i);
                if (weight <= 0f)
                {
                    Gizmos.color = Pinned;
                    Gizmos.DrawCube(p, Vector3.one * r * 1.4f);
                }
                else
                {
                    Gizmos.color = SoftColor(weight);
                    Gizmos.DrawSphere(p, r * .7f);
                }
            }
            // 自動リギングのデータがあれば、絵の中心線(水色)と、それに沿った背骨を出す
            if (DrawAutoRig(h, t, r)) { DrawRootLine(sm, t); return; }
            // 毛束の背骨
            int S = Mathf.Clamp(s.strands, 1, 12), J = Mathf.Clamp(s.jointsPerStrand, 2, 12);
            float p0 = Mathf.Clamp(s.pinnedRange, 0f, 0.9f);
            for (int k = 0; k < S; k++)
            {
                Vector3 prev = Vector3.zero;
                float acr = Mathf.Lerp(sm.acrossMin, sm.acrossMax, S == 1 ? 0.5f : (k + 0.5f) / S);
                float bPx = acr * sm.lenAcrossPx;
                float root = sm.RootAtAcrossPx(bPx), tip = sm.TipAtAcrossPx(bPx);
                for (int j = 0; j < J; j++)
                {
                    Vector3 p;
                    if (h.IsRunning && k < h.StrandCount && j < h.JointCount) p = h.JointWorld(k, j);
                    else
                    {
                        float sj = p0 + (1f - p0) * j / (J - 1);
                        p = t.TransformPoint(sm.AxisToLocal(root + sj * (tip - root), bPx));
                    }
                    p.z = t.position.z;
                    Gizmos.color = j == 0 ? Pinned : Spine;
                    Gizmos.DrawSphere(p, r * (j == 0 ? 2.2f : 1.6f));
                    if (j > 0) Gizmos.DrawLine(prev, p);
                    prev = p;
                }
            }
            DrawRootLine(sm, t);
        }

        static readonly Color AutoRigLine = new Color(0.3f, 0.9f, 1f, 0.9f);

        static bool DrawAutoRig(OpenekoHair h, Transform t, float r)
        {
            if (h.autoRig == null) return false;
            Vector2[] center, joints; string state;
            if (!h.AutoRigPreview(out center, out joints, out state)) return false;
            Gizmos.color = AutoRigLine;
            for (int i = 1; i < center.Length; i++)
            {
                Vector3 a = t.TransformPoint(center[i - 1]), b = t.TransformPoint(center[i]);
                a.z = b.z = t.position.z;
                Gizmos.DrawLine(a, b);
            }
            int n = h.UsingAutoRig ? h.JointCount : joints.Length;
            Vector3 prev = Vector3.zero;
            for (int j = 0; j < n; j++)
            {
                Vector3 p = h.UsingAutoRig ? (Vector3)h.JointWorld(0, j) : t.TransformPoint(joints[j]);
                p.z = t.position.z;
                Gizmos.color = j == 0 ? Pinned : Spine;
                Gizmos.DrawSphere(p, r * (j == 0 ? 2.2f : 1.6f));
                if (j > 0) Gizmos.DrawLine(prev, p);
                prev = p;
            }
            return true;
        }

        static void DrawRootLine(SwaySpriteMesh sm, Transform t)
        {
            Gizmos.color = RootLine;
            Vector3 prev = Vector3.zero;
            for (int k = 0; k < sm.lineCount; k++)
            {
                float b = sm.lenAcrossPx * k / Mathf.Max(1, sm.lineCount - 1);
                Vector3 p = t.TransformPoint(sm.AxisToLocal(sm.lineRootPx[k], b));
                if (k > 0) Gizmos.DrawLine(prev, p);
                prev = p;
            }
        }
    }
}
#endif
