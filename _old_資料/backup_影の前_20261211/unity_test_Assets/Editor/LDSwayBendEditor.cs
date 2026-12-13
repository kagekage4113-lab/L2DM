// LDSwayBend の Inspector: よく触る4つだけを出し、ほかは「細かい設定」の中にしまう。
using UnityEditor;
using UnityEngine;
using Openeko;

[CustomEditor(typeof(LDSwayBend))]
public class LDSwayBendEditor : Editor
{
    static bool open;
    static readonly string[] main = { "strength", "speed", "softness", "curve", "flare" };
    public override void OnInspectorGUI()
    {
        serializedObject.Update();
        foreach (var n in main) EditorGUILayout.PropertyField(serializedObject.FindProperty(n));
        open = EditorGUILayout.Foldout(open, "細かい設定", true);
        if (open)
        {
            EditorGUI.indentLevel++;
            var it = serializedObject.GetIterator(); it.NextVisible(true);
            while (it.NextVisible(false))
            {
                if (System.Array.IndexOf(main, it.name) >= 0) continue;
                EditorGUILayout.PropertyField(it, true);
            }
            EditorGUI.indentLevel--;
        }
        serializedObject.ApplyModifiedProperties();
    }
}
