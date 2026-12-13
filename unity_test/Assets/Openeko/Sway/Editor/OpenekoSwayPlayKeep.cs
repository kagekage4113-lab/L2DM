// Play 中に Inspector や調整パネルで変えた揺れの値を、Play を止めたあとも残す。
// Unity はふつう Play を止めると値が戻るので、「決まった値はメモする」手間をなくすためのもの。
// ・残すのは OpenekoCloth / OpenekoHair の個別設定だけ(プロフィールはアセットなので、もともと残る)。
// ・Play 中に値が変わった部品だけを書き戻し、Ctrl+Z で元に戻せる。
// ・切り替えは「Openeko > 揺れ > 調整パネル」の「Play中の変更を、止めたあとも残す」。
using System;
using System.Collections.Generic;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace Openeko.SwayEditor
{
    [InitializeOnLoad]
    public static class OpenekoSwayPlayKeep
    {
        const string PrefKey = "Openeko.Sway.KeepPlayChanges";
        const string BeforeKey = "Openeko.Sway.KeepBefore";
        const string AfterKey = "Openeko.Sway.KeepAfter";

        public static bool Enabled
        {
            get { return EditorPrefs.GetBool(PrefKey, true); }
            set { EditorPrefs.SetBool(PrefKey, value); }
        }

        [Serializable] class Entry { public string scene; public string path; public string type; public string json; public string preset; public string weights; }
        [Serializable] class Pack { public List<Entry> entries = new List<Entry>(); }

        static OpenekoSwayPlayKeep()
        {
            EditorApplication.playModeStateChanged += OnChanged;
        }

        static void OnChanged(PlayModeStateChange st)
        {
            if (st == PlayModeStateChange.ExitingEditMode)
            {
                SessionState.SetString(BeforeKey, Enabled ? JsonUtility.ToJson(Capture()) : "");
                SessionState.EraseString(AfterKey);
            }
            else if (st == PlayModeStateChange.ExitingPlayMode)
            {
                if (!Enabled) { SessionState.EraseString(AfterKey); return; }
                var before = new Dictionary<string, Entry>();
                string bj = SessionState.GetString(BeforeKey, "");
                if (!string.IsNullOrEmpty(bj))
                {
                    var bp = JsonUtility.FromJson<Pack>(bj);
                    if (bp != null) foreach (var e in bp.entries) before[Key(e)] = e;
                }
                var now = Capture();
                var changed = new Pack();
                foreach (var e in now.entries)
                {
                    Entry old;
                    if (before.TryGetValue(Key(e), out old) && old.json == e.json && old.weights == e.weights && old.preset == e.preset) continue;
                    changed.entries.Add(e);
                }
                SessionState.SetString(AfterKey, JsonUtility.ToJson(changed));
            }
            else if (st == PlayModeStateChange.EnteredEditMode)
            {
                string aj = SessionState.GetString(AfterKey, "");
                SessionState.EraseString(AfterKey);
                SessionState.EraseString(BeforeKey);
                if (string.IsNullOrEmpty(aj)) return;
                var pack = JsonUtility.FromJson<Pack>(aj);
                if (pack == null || pack.entries.Count == 0) return;
                int done = 0;
                var names = new List<string>();
                foreach (var e in pack.entries)
                {
                    var comp = Find(e);
                    if (comp == null) continue;
                    Undo.RecordObject(comp, "Play中の揺れの調整を残す");
                    var c = comp as OpenekoCloth; var h = comp as OpenekoHair;
                    if (c != null) { EditorJsonUtility.FromJsonOverwrite(e.json, c.settings); c.presetLabel = e.preset; }
                    if (h != null)
                    {
                        if (!string.IsNullOrEmpty(e.json) && !h.profile)
                        {
                            EditorJsonUtility.FromJsonOverwrite(e.json, h.settings);
                            h.presetLabel = e.preset;
                        }
                        if (!string.IsNullOrEmpty(e.weights))
                            h.weights = JsonUtility.FromJson<HairWeights>(e.weights);
                    }
                    EditorUtility.SetDirty(comp);
                    if (comp.gameObject.scene.IsValid()) EditorSceneManager.MarkSceneDirty(comp.gameObject.scene);
                    done++; names.Add(comp.name);
                }
                if (done > 0) Debug.Log("[Openeko] Play中に変えた揺れの設定を " + done + " 個残しました: " + string.Join("、", names.ToArray()) + "  (元に戻すには Ctrl+Z。保存はシーンの保存で)");
            }
        }

        static string Key(Entry e) { return e.scene + "|" + e.path + "|" + e.type; }

        static Pack Capture()
        {
            var p = new Pack();
            foreach (var c in UnityEngine.Object.FindObjectsOfType<OpenekoCloth>(true))
            {
                if (c.profile != null) continue;
                p.entries.Add(new Entry { scene = c.gameObject.scene.path, path = PathOf(c.transform), type = "cloth", json = EditorJsonUtility.ToJson(c.settings), preset = c.presetLabel });
            }
            foreach (var h in UnityEngine.Object.FindObjectsOfType<OpenekoHair>(true))
            {
                p.entries.Add(new Entry { scene = h.gameObject.scene.path, path = PathOf(h.transform), type = "hair", json = h.profile ? "" : EditorJsonUtility.ToJson(h.settings),
                    preset = h.presetLabel, weights = JsonUtility.ToJson(h.weights) });
            }
            return p;
        }

        // 「名前[兄弟の何番目]/名前[...]」の形で、階層の場所を書く
        static string PathOf(Transform t)
        {
            var parts = new List<string>();
            while (t != null) { parts.Insert(0, t.name + "[" + t.GetSiblingIndex() + "]"); t = t.parent; }
            return string.Join("/", parts.ToArray());
        }

        static MonoBehaviour Find(Entry e)
        {
            Scene scene = default(Scene);
            for (int i = 0; i < SceneManager.sceneCount; i++)
            {
                var s = SceneManager.GetSceneAt(i);
                if (s.path == e.scene) { scene = s; break; }
            }
            if (!scene.IsValid() || !scene.isLoaded) return null;
            string[] parts = e.path.Split('/');
            Transform cur = null;
            GameObject[] roots = scene.GetRootGameObjects();
            for (int d = 0; d < parts.Length; d++)
            {
                string name; int idx;
                Parse(parts[d], out name, out idx);
                Transform next = null;
                if (d == 0)
                {
                    if (idx >= 0 && idx < roots.Length && roots[idx].name == name) next = roots[idx].transform;
                    else foreach (var r in roots) if (r.name == name) { next = r.transform; break; }
                }
                else
                {
                    if (idx >= 0 && idx < cur.childCount && cur.GetChild(idx).name == name) next = cur.GetChild(idx);
                    else for (int k = 0; k < cur.childCount; k++) if (cur.GetChild(k).name == name) { next = cur.GetChild(k); break; }
                }
                if (next == null) return null;
                cur = next;
            }
            if (cur == null) return null;
            if (e.type == "cloth") return cur.GetComponent<OpenekoCloth>();
            return cur.GetComponent<OpenekoHair>();
        }

        static void Parse(string part, out string name, out int idx)
        {
            idx = -1; name = part;
            int b = part.LastIndexOf('[');
            if (b > 0 && part.EndsWith("]"))
            {
                name = part.Substring(0, b);
                int.TryParse(part.Substring(b + 1, part.Length - b - 2), out idx);
            }
        }
    }
}
