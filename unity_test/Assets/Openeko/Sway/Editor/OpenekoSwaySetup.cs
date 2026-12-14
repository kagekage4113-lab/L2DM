// 揺れを付けるメニュー。
//   Openeko > 揺れ > 選択中の部品に「布の揺れ」を付ける
//   Openeko > 揺れ > 選択中の部品に「髪の揺れ」を付ける
//   Openeko > 揺れ > 名前から布と髪を自動で付ける (選択中とその子)
// 自動のときは部品の名前(英語・日本語どちらでも)からプリセットを選ぶ。例: Skirt→スカート、Tie/ネクタイ→ネクタイ、前髪/Bangs→前髪。
// どれも Ctrl+Z で取り消せる。
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;

namespace Openeko.SwayEditor
{
    public static class OpenekoSwaySetup
    {
        [MenuItem("Openeko/揺れ/選択中の部品に「布の揺れ」を付ける", false, 210)]
        static void AddCloth() { AddTo(false); }

        [MenuItem("Openeko/揺れ/選択中の部品に「髪の揺れ」を付ける", false, 211)]
        static void AddHair() { AddTo(true); }

        [MenuItem("Openeko/揺れ/名前から布と髪を自動で付ける (選択中とその子)", false, 212)]
        public static void AutoSetup()
        {
            // LDは固定層・影・旧メッシュを含むので、リグの指定を優先する。
            foreach (var selected in Selection.gameObjects)
            {
                if (selected.transform.root.name != "Avatar_LD") continue;
                EditorApplication.ExecuteMenuItem("LD/8 揺れもの スカート・ネクタイ・髪の毛先 (Sway)");
                return;
            }
            var done = new List<string>();
            var skipped = new List<string>();
            var seen = new HashSet<SpriteRenderer>();
            foreach (var go in Selection.gameObjects)
            {
                foreach (var sr in go.GetComponentsInChildren<SpriteRenderer>(true))
                {
                    if (!seen.Add(sr)) continue;
                    if (sr.GetComponent<OpenekoCloth>() != null || sr.GetComponent<OpenekoHair>() != null) continue;
                    int clothPreset = GuessCloth(sr.name);
                    int hairPreset = clothPreset < 0 ? GuessHair(sr.name) : -1;
                    if (clothPreset >= 0)
                    {
                        var c = Undo.AddComponent<OpenekoCloth>(sr.gameObject);
                        c.settings.ApplyPreset(clothPreset);
                        c.presetLabel = OpenekoClothSettings.PresetNames[clothPreset];
                        EditorUtility.SetDirty(c);
                        done.Add(sr.name + " → 布「" + c.presetLabel + "」");
                    }
                    else if (hairPreset >= 0)
                    {
                        var h = Undo.AddComponent<OpenekoHair>(sr.gameObject);
                        h.settings.ApplyPreset(hairPreset);
                        h.presetLabel = OpenekoHairSettings.PresetNames[hairPreset];
                        EditorUtility.SetDirty(h);
                        done.Add(sr.name + " → 髪「" + h.presetLabel + "」");
                    }
                    else skipped.Add(sr.name);
                }
            }
            string msg = done.Count == 0
                ? "名前から布・髪と分かる部品が見つかりませんでした。\n部品を選んで「布の揺れを付ける」「髪の揺れを付ける」で付けられます。"
                : "次の部品に揺れを付けました(Ctrl+Z で取り消せます):\n\n" + string.Join("\n", done.ToArray())
                  + "\n\n髪は、OpenekoMotion の「髪」の一覧に入っていると二重に揺れます。各部品の Inspector に警告が出たら、ボタンで一覧から外してください。";
            if (skipped.Count > 0 && done.Count > 0) msg += "\n\n名前から判断できず付けなかった部品: " + skipped.Count + " 個";
            EditorUtility.DisplayDialog("揺れの自動セットアップ", msg, "OK");
            SwayGizmos.ClearCache();
        }

        [MenuItem("Openeko/揺れ/選択中の部品に「布の揺れ」を付ける", true)]
        static bool CanAddCloth() { return Selection.gameObjects.Length > 0; }

        [MenuItem("Openeko/揺れ/選択中の部品に「髪の揺れ」を付ける", true)]
        static bool CanAddHair() { return Selection.gameObjects.Length > 0; }

        [MenuItem("Openeko/揺れ/名前から布と髪を自動で付ける (選択中とその子)", true)]
        static bool CanAutoSetup() { return Selection.gameObjects.Length > 0; }

        static void AddTo(bool hair)
        {
            int n = 0;
            foreach (var go in Selection.gameObjects)
            {
                var sr = go.GetComponent<SpriteRenderer>();
                if (go.GetComponent("LDSwayBend") || go.GetComponent("LDSwayFollow")) continue;
                if (sr == null || go.GetComponent<OpenekoHair>() || go.GetComponent<OpenekoCloth>()) continue;
                if (hair)
                {
                    if (go.GetComponent<OpenekoHair>() != null) continue;
                    var h = Undo.AddComponent<OpenekoHair>(go);
                    int p = GuessHair(go.name); if (p < 0) p = 1;
                    h.settings.ApplyPreset(p); h.presetLabel = OpenekoHairSettings.PresetNames[p];
                    EditorUtility.SetDirty(h);
                }
                else
                {
                    if (go.GetComponent<OpenekoCloth>() != null) continue;
                    var c = Undo.AddComponent<OpenekoCloth>(go);
                    int p = GuessCloth(go.name); if (p < 0) p = 1;
                    c.settings.ApplyPreset(p); c.presetLabel = OpenekoClothSettings.PresetNames[p];
                    EditorUtility.SetDirty(c);
                }
                n++;
            }
            if (n == 0) EditorUtility.DisplayDialog("Openeko", "絵(SpriteRenderer)が付いた部品を選んでください。", "OK");
            SwayGizmos.ClearCache();
        }

        static bool IsFixedLayer(string s)
        {
            return s.StartsWith("shadow_") || s.EndsWith("_root") || s.EndsWith("_base")
                || s == "skirt_inside" || s == "skirt_back" || s == "collar_back";
        }

        static bool Has(string s, params string[] keys)
        {
            foreach (var k in keys) if (s.Contains(k)) return true;
            return false;
        }

        /// <summary>名前から布のプリセットを当てる。分からなければ -1。</summary>
        public static int GuessCloth(string rawName)
        {
            string s = rawName.ToLowerInvariant();
            if (IsFixedLayer(s)) return -1;
            if (Has(s, "skirt", "スカート")) return Has(s, "pleat", "プリーツ") ? 0 : 1;
            if (Has(s, "necktie", "ネクタイ") || s == "tie" || s.StartsWith("tie_") || s.EndsWith("_tie") || s.Contains("_tie_")) return 2;
            if (Has(s, "ribbon", "リボン", "bow_")) return 3;
            if (Has(s, "frill", "lace", "フリル", "レース")) return 4;
            if (Has(s, "cape", "cloak", "mantle", "マント", "ケープ")) return 5;
            if (Has(s, "sleeve", "cuff", "袖", "そで")) return 6;
            if (Has(s, "collar", "襟", "えり")) return 7;
            if (Has(s, "veil", "chiffon", "ベール", "シフォン", "ヴェール")) return 8;
            return -1;
        }

        /// <summary>名前から髪のプリセットを当てる。分からなければ -1。</summary>
        public static int GuessHair(string rawName)
        {
            string s = rawName.ToLowerInvariant();
            if (IsFixedLayer(s)) return -1;
            if (Has(s, "ahoge", "アホ毛", "あほ毛")) return 4;
            if (Has(s, "braid", "三つ編み", "みつあみ")) return 5;
            if (Has(s, "twin", "pony", "ツイン", "ポニー", "ポニテ")) return 3;
            bool hairWord = Has(s, "hair", "髪", "かみ");
            if (Has(s, "bang", "fringe", "前髪") || (hairWord && Has(s, "front", "_f", "前"))) return 0;
            if (s.StartsWith("hair_back")) return 2;
            if (Has(s, "sideburn", "横髪", "もみあげ") || (hairWord && Has(s, "side", "横", "_l", "_r"))) return 1;
            if (Has(s, "後ろ髪", "後髪", "うしろ髪") || (hairWord && Has(s, "back", "後"))) return 2;
            if (Has(s, "tail", "しっぽ", "尻尾")) return 3;
            if (hairWord) return 1;
            return -1;
        }
    }
}
