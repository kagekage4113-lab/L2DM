// うつむく・横を向く時に動かす頭の部品の一覧が、場面にまだ無いキャラのために、再生が始まる時に同じ決まりで作る。シーンの中身は書き換えない。
//   決まりは、メニュー「LD > 5 うなずき」(LDMotionSetup.ConfigureHead)と同じ。どちらかを直したら、もう片方も直す(camera_check.sh で答えを比べている)。
//   もう一覧があるキャラ(目の層まで入っている物)は、手で直した数字も含めて、そのまま使う。
using System;
using System.Collections.Generic;
using UnityEngine;
using OpenekoLD;

namespace Openeko
{
    public static class LDHeadWiring
    {
        static Transform Deep(Transform t, string n) { if (t.name == n) return t; for (int i = 0; i < t.childCount; i++) { var r = Deep(t.GetChild(i), n); if (r != null) return r; } return null; }

        /// <summary>うなずきの一覧に、目の層が全部入っているか。</summary>
        public static bool HasNod(OpenekoMotion m, LDFace face)
        {
            if (m == null || face == null || m.nodParts == null || m.nodParts.Length == 0) return false;
            foreach (var eye in new[] { face.eyeL, face.eyeR }) if (eye != null) foreach (var r in eye) if (r != null && Array.Find(m.nodParts, p => p != null && p.part != null && r.transform.IsChildOf(p.part)) == null) return false;
            return true;
        }

        /// <summary>足りない物だけを付ける。addTurn: 横を向く部品も、無ければ付ける。</summary>
        public static void Ensure(OpenekoMotion m, LDFace face, bool addTurn)
        {
            if (m == null || face == null || m.headPivot == null) return;
            var turn = m.GetComponent<OpenekoHeadTurn>(); bool nod = !HasNod(m, face), side = addTurn && (turn == null || turn.部品 == null || turn.部品.Length == 0); if (!nod && !side) return;
            var fb = Deep(m.headPivot, "face_base"); var sr = fb != null ? fb.GetComponent<SpriteRenderer>() : null; if (sr == null || sr.sprite == null) return;
            var size = sr.sprite.bounds.size; Lists(m.headPivot, fb, size, out var nods, out var turns);
            if (nod)
            {
                float depth = Mathf.Min(size.y * .042f, size.x * .065f); m.nodFaceDrop = depth; m.nodChinDrop = depth * .64f; m.nodHeadDrop = depth * .14f;
                m.nodParts = nods.ToArray(); m.smoothNod = true; if (m.chin == null) m.chin = Chin(fb.gameObject, sr);
            }
            if (side) { if (turn == null) turn = m.gameObject.AddComponent<OpenekoHeadTurn>(); turn.顔の土台 = fb; turn.部品 = turns.ToArray(); }
        }

        public static void Lists(Transform head, Transform face, Vector3 size, out List<OpenekoMotion.NodPart> nods, out List<OpenekoHeadTurn.Part> turns)
        {
            nods = new List<OpenekoMotion.NodPart>(); turns = new List<OpenekoHeadTurn.Part>(); var seen = new HashSet<Transform>(); float shift = size.x * .029f;
            foreach (var t in head.GetComponentsInChildren<Transform>(true))
            {
                if (t.GetComponent<SpriteRenderer>() == null) continue; string n = t.name;
                bool eye = n.StartsWith("eye_") || n.StartsWith("brow_"), feature = eye || n == "mouth" || n.StartsWith("cheek_") || n == "nose";
                bool hair = n.StartsWith("hair_") || n.StartsWith("ear_") || n.StartsWith("acc") || n.StartsWith("hat") || n == "headset" || n.StartsWith("ribbon");
                if (!feature && !hair && n != "shadow_chin" && t != face) continue;
                var part = t.parent != null && (t.parent.name == n + "_Pivot" || t.parent.name == "mouth_size") ? t.parent : t; if (!seen.Add(part)) continue;   // 動く支点の単位で
                if (t != face) nods.Add(new OpenekoMotion.NodPart { part = part, follow = hair ? .4f : n == "shadow_chin" ? .64f : n.StartsWith("brow_") ? 1.1f : 1f });
                if (n == "shadow_chin") continue;   // 影は face_base の子なので、横の動きを重ねない
                turns.Add(new OpenekoHeadTurn.Part { part = part, 横ずれ = feature ? shift : t == face ? shift * .82f : n.StartsWith("hair_back") ? -shift * .36f : shift * .48f, 円柱 = eye });
            }
        }

        static OpenekoChin Chin(GameObject face, SpriteRenderer sr)
        {
            var c = face.GetComponent<OpenekoChin>(); if (c == null) c = face.AddComponent<OpenekoChin>(); c.sprite = sr; const int g = 32;
            if (c.weightGrid >= 2 && c.weights != null && c.weights.Length == (c.weightGrid + 1) * (c.weightGrid + 1)) return c;
            var w = new float[(g + 1) * (g + 1)];
            for (int y = 0; y <= g; y++) for (int x = 0; x <= g; x++)
            {
                float v = y / (float)g, u = Mathf.Abs(2f * x / g - 1f), jaw = 1f - Mathf.SmoothStep(0f, 1f, v / .54f);
                float nose = (1f - Mathf.SmoothStep(0f, 1f, u / .55f)) * (1f - Mathf.SmoothStep(0f, 1f, Mathf.Abs(v - .24f) / .24f)), scalp = (.4f / .64f) * Mathf.SmoothStep(0f, 1f, (v - .55f) / .25f);
                w[y * (g + 1) + x] = Mathf.Max(scalp, Mathf.Lerp(jaw, 1f, nose));
            }
            c.enabled = false; c.weightGrid = g; c.weights = w; c.enabled = true; return c;   // 重みを入れてから、網を作り直す
        }
    }
}
