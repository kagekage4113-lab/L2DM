using System; using UnityEngine;
namespace UnityEditor {
  [AttributeUsage(AttributeTargets.All)] public class CustomEditor : Attribute { public CustomEditor(Type t){} }
  [AttributeUsage(AttributeTargets.All)] public class MenuItem : Attribute { public MenuItem(string s,bool b,int p){} public MenuItem(string s){} }
  public class SerializedObject { public void Update(){} public bool ApplyModifiedProperties(){return true;} }
  public class Editor : ScriptableObject { public SerializedObject serializedObject; public UnityEngine.Object target; public virtual void OnInspectorGUI(){} }
  public class MonoScript : UnityEngine.Object { public static MonoScript FromMonoBehaviour(MonoBehaviour m){return null;} }
  public enum MessageType { None, Info, Warning, Error }
  public static class EditorGUI { public class DisabledScope : IDisposable { public DisabledScope(bool b){} public void Dispose(){} } }
  public static class EditorGUILayout { public static UnityEngine.Object ObjectField(string l, UnityEngine.Object o, Type t, bool b){return o;} public static void HelpBox(string s, MessageType m){} }
  public static class EditorUtility { public static bool DisplayDialog(string a,string b,string c){return true;} public static void SetDirty(UnityEngine.Object o){} }
  public static class AssetDatabase { public static T LoadAssetAtPath<T>(string p) where T:UnityEngine.Object {return default(T);} }
  public static class Undo { public static T AddComponent<T>(GameObject g) where T:Component {return default(T);} public static void RecordObject(UnityEngine.Object o,string s){} public static void RegisterCreatedObjectUndo(UnityEngine.Object o,string s){} public static void SetTransformParent(Transform t, Transform p, string s){} }
  public static class Selection { public static GameObject activeGameObject; }
}
public static class OpenekoRoot { public static string Dir = ""; }
static class OpenekoUI { public static void Title(string s){} public static void F(UnityEditor.SerializedObject so,string p,string l){} public static void F(UnityEditor.SerializedObject so,string p,string l,string t){} public static bool Btn(string s){return false;} }
