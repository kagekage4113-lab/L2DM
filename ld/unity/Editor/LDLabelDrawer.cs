// [LDLabel("…")] の付いた項目を、その日本語の名前で表示する。min・max があればスライダー。
using UnityEditor;
using UnityEngine;
using Openeko;

[CustomPropertyDrawer(typeof(LDLabelAttribute))]
public class LDLabelDrawer : PropertyDrawer
{
    public override void OnGUI(Rect position, SerializedProperty property, GUIContent label)
    {
        var a = (LDLabelAttribute)attribute; var lab = new GUIContent(a.label, label.tooltip);
        if (a.slider && property.propertyType == SerializedPropertyType.Float) EditorGUI.Slider(position, property, a.min, a.max, lab);
        else if (a.slider && property.propertyType == SerializedPropertyType.Integer) EditorGUI.IntSlider(position, property, (int)a.min, (int)a.max, lab);
        else EditorGUI.PropertyField(position, property, lab, true);
    }
    public override float GetPropertyHeight(SerializedProperty property, GUIContent label) => EditorGUI.GetPropertyHeight(property, label, true);
}
