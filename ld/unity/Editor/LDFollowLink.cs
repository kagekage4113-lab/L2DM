// 落ち影・スカートの裏地など「本体(スカート・ケープ)の揺れについて行く絵」をつなぐ。LD > 8・11・13・13b が使う。
//   ついて行かせる: LDSwayFollow を付けて本体を入れる。その絵の古い揺れ(LDSwayBend)は止める(消さない。設定は残る)。
//   本体がつまめる網目の布(LDMeshCloth)なら、変えた物を布に覚えさせ、LD > 13b で元に戻す(保存して開き直しても戻せる)。
//   ついて行く絵の見つけ方は、名前ではなくつながりで決める: 本体の LDSwayBend を「まねする相手」にしている絵、
//   本体の子にある落ち影(LDShadow。LD > 11 で子になる)、本体を入れた LDSwayFollow。
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;
using Openeko;

public static class LDFollowLink
{
    /// <summary>LDSwayFollow が揺れを読める本体か(髪・布・網目の布のどれかが付いている)。</summary>
    public static bool HasDriver(Transform source)
    {
        return source && (source.GetComponent<OpenekoHair>() || source.GetComponent<OpenekoCloth>() || source.GetComponent<LDMeshCloth>());
    }

    /// <summary>part を source の揺れについて行かせる。何か変えたら true。何度押しても同じ形になる。</summary>
    public static bool Link(Transform part, Transform source, string undo)
    {
        if (!part || !source || part == source) return false;
        var ssr = source.GetComponent<SpriteRenderer>();
        if (!part.GetComponent<SpriteRenderer>() || !ssr || !HasDriver(source)) return false;
        var mc = source.GetComponent<LDMeshCloth>();
        bool changed = false;
        var bend = part.GetComponent<LDSwayBend>();
        if (bend && bend.enabled)
        {
            Undo.RecordObject(bend, undo); bend.enabled = false; EditorUtility.SetDirty(bend);
            Remember(mc, bend, false, undo); changed = true;
        }
        var follow = part.GetComponent<LDSwayFollow>();
        if (!follow)
        {
            follow = Undo.AddComponent<LDSwayFollow>(part.gameObject);
            Remember(mc, follow, true, undo); changed = true;
        }
        if (follow.source != ssr || !follow.enabled)
        {
            Undo.RecordObject(follow, undo); follow.source = ssr; follow.enabled = true; EditorUtility.SetDirty(follow);
            changed = true;
        }
        return changed;
    }

    /// <summary>LD > 11: 落ち影 t を、影を落とす物 caster の子にして揺れについて行かせ、受ける物 recv の形の中だけに出す。</summary>
    public static LDShadow AttachShadow(Transform t, Transform caster, SpriteRenderer recv, string undo)
    {
        if (!t || !caster) return null;
        // 影を落とす物の子にする(一緒に動く)。見た目の位置は変えない
        if (t.parent != caster) Undo.SetTransformParent(t, caster, undo);
        Link(t, caster, undo);
        var sh = t.GetComponent<LDShadow>();
        if (!sh) sh = Undo.AddComponent<LDShadow>(t.gameObject);
        Undo.RecordObject(sh, undo);
        sh.receiver = recv;
        EditorUtility.SetDirty(sh);
        if (!t.gameObject.activeSelf) { Undo.RecordObject(t.gameObject, undo); t.gameObject.SetActive(true); }   // 組み立ての時は隠してある
        return sh;
    }

    /// <summary>本体 part について行く絵(本体の外。重なりなし)。</summary>
    public static List<Transform> Followers(Transform root, Transform part)
    {
        var res = new List<Transform>();
        if (!root || !part) return res;
        var bend = part.GetComponent<LDSwayBend>();
        var sr = part.GetComponent<SpriteRenderer>();
        foreach (var b in root.GetComponentsInChildren<LDSwayBend>(true))
            if (bend && b.copyFrom == bend) Add(res, b.transform, part);
        foreach (var s in root.GetComponentsInChildren<LDShadow>(true))
            if (s.transform.parent == part) Add(res, s.transform, part);
        foreach (var f in root.GetComponentsInChildren<LDSwayFollow>(true))
            if (sr && f.source == sr) Add(res, f.transform, part);
        return res;
    }

    static void Add(List<Transform> res, Transform t, Transform part)
    {
        if (t && t != part && !res.Contains(t)) res.Add(t);
    }

    /// <summary>網目の布に、止めた物(added=false)・足した物(added=true)を覚えさせる。</summary>
    public static void Remember(LDMeshCloth mc, Behaviour b, bool added, string undo)
    {
        if (!mc || !b) return;
        var list = added ? mc.setupAdded : mc.setupDisabled;
        if (list.Contains(b)) return;
        Undo.RecordObject(mc, undo);
        list.Add(b);
        EditorUtility.SetDirty(mc);
    }

    /// <summary>LD > 13 の前の形へ戻す(布はまだ消さない)。戻した数を返す。</summary>
    public static int Restore(LDMeshCloth mc, string undo)
    {
        if (!mc) return 0;
        int n = 0;
        // 足した追従: 本体にほかの揺れ(布・髪)が残るなら、そちらについて行くよう残す(その絵の古い揺れは止めたまま)
        Transform src = mc.transform;
        bool other = src.GetComponent<OpenekoHair>() || src.GetComponent<OpenekoCloth>();
        var kept = new HashSet<GameObject>();
        foreach (var b in mc.setupAdded)
        {
            if (!b) continue;
            if (other) { kept.Add(b.gameObject); continue; }
            Undo.DestroyObjectImmediate(b); n++;
        }
        foreach (var b in mc.setupDisabled)
        {
            if (!b || b.enabled) continue;
            if (b is LDSwayBend && kept.Contains(b.gameObject)) continue;
            Undo.RecordObject(b, undo); b.enabled = true; EditorUtility.SetDirty(b); n++;
        }
        Undo.RecordObject(mc, undo);
        mc.setupAdded.Clear(); mc.setupDisabled.Clear();
        EditorUtility.SetDirty(mc);
        return n;
    }
}
