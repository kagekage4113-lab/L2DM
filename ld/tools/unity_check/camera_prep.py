#!/usr/bin/env python3
"""camera_check.sh 用: rig_player_check.sh の仮の Unity(rig_player_unity.cs.txt)に、目・眉・口・カメラの部品が使う物を足す。
  python3 camera_prep.py <rig_player_unity.cs.txt> <出力.cs>
目と眉のシェーダー(LD/FaceLayer)も、同じ式で描けるようにする(camera_unity.cs.txt の FaceLayer)。"""
import sys
s = open(sys.argv[1], encoding='utf8').read()


def rep(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a); s = s.replace(a, b)


rep('public class OpenekoGaze : MonoBehaviour { public Vector2 FaceGaze; } public class OpenekoEmotion : MonoBehaviour { [NonSerialized] public string current=""; public void SetEmotion(string s){ current=s; } }', '')
rep('public static bool isPlaying; public static bool isFocused=true; }', 'public static bool isPlaying; public static bool isFocused=true, runInBackground, isEditor; public static string dataPath=""; public static string streamingAssetsPath=""; public static readonly List<string> opened=new List<string>(); public static void OpenURL(string s){ opened.Add(s); } }')
rep('public static class Time { public static float deltaTime=1f/60f, time,', 'public static class Time { static readonly System.Diagnostics.Stopwatch real=System.Diagnostics.Stopwatch.StartNew(); public static bool fake=true; public static float realtimeSinceStartup=>fake?time:(float)real.Elapsed.TotalSeconds; public static float deltaTime=1f/60f, time,')
rep('enum KeyCode { None,', 'enum KeyCode { None, F1,F2,F3,F4,F5,F6,F7,F8,F9,F10,F11,F12,')
rep('public class InspectorNameAttribute : Attribute { public InspectorNameAttribute(string s){} }', 'public class InspectorNameAttribute : PropertyAttribute { public readonly string displayName; public InspectorNameAttribute(string s){ displayName=s; } }')
rep('public class MonoBehaviour : Behaviour { ', 'public class MonoBehaviour : Behaviour { public void StopCoroutine(Coroutine c){} ')
rep('enum TextureFormat { RGBA32 }', 'enum TextureFormat { RGBA32, RGBAFloat }')
rep('public class Texture2D : Texture { ', 'public class Texture2D : Texture { public Color[] line; public Texture2D(int w,int h,TextureFormat f,bool m,bool linear):this(w,h,f,m){} public void SetPixels(int x,int y,int w,int h,Color[] c){ if(line==null) line=new Color[width]; Array.Copy(c,0,line,x,w); } public static Texture2D whiteTexture { get { var t=new Texture2D(1,1); t.pix[0]=new Color32(255,255,255,255); return t; } } ')
rep('public static string ToJson(object o,bool b=false)=>"";', 'public static string ToJson(object o,bool b=false)=>MoreJson.Write(o);')
rep('public class TextAsset : Object { ', 'public class TextAsset : Object { public byte[] bytes; ')
rep('public static float Dot(Vector2 a,Vector2 b)', 'public void Normalize(){ float m=magnitude; if(m>1e-5f){ x/=m; y/=m; } else x=y=0; } public static Vector2 SmoothDamp(Vector2 c,Vector2 t,ref Vector2 v,float s)=>new Vector2(Mathf.SmoothDamp(c.x,t.x,ref v.x,s),Mathf.SmoothDamp(c.y,t.y,ref v.y,s)); public static Vector2 ClampMagnitude(Vector2 a,float m)=>a.sqrMagnitude>m*m?a*(m/a.magnitude):a; public static float Dot(Vector2 a,Vector2 b)')
rep('var a)) return null; var q=', 'var a)) return t==typeof(Shader)?Shader.Find("LD/FaceLayer"):null; var q=')
rep('public static Vector2 ClampMagnitude(Vector2 a,float m)', 'public static Vector2 MoveTowards(Vector2 a,Vector2 b,float d){ var v=b-a; float m=v.magnitude; return m<=d||m==0?b:a+v*(d/m); } public static Vector2 ClampMagnitude(Vector2 a,float m)')
rep('public static float PerlinNoise(float a,float b)=>.5f;', 'public static float PerlinNoise(float a,float b)=>MorePerlin.At(a,b);')
rep('namespace UnityEngine.SceneManagement { ', 'namespace UnityEngine.SceneManagement { public enum LoadSceneMode { Single, Additive } public static class SceneManager { public static event Action<Scene,LoadSceneMode> sceneLoaded; public static void Loaded(){ var e=sceneLoaded; if(e!=null) e(default(Scene),LoadSceneMode.Single); } } ')
rep('public static Camera main; public bool orthographic=true;', 'public static Camera main; public bool orthographic=true; public CameraClearFlags clearFlags=CameraClearFlags.SolidColor; public Color backgroundColor=new Color(.2f,.2f,.2f,1);')
rep('public Bounds bounds; public void GetPropertyBlock', 'Bounds own; public Bounds bounds { get{ var s=this as SpriteRenderer; return s!=null&&s.sprite!=null?new Bounds(transform.TransformPoint(s.sprite.bounds.center),s.sprite.bounds.size):own; } set{ own=value; } } public void GetPropertyBlock')
# 本物の Unity は、壊れた JSON に ArgumentException を出す(前は、読む間が合った時だけ別の種類の例外が出て、検査がたまに止まった)
rep('public static T FromJson<T>(string t)=>(T)To(Parse(t),typeof(T),null);', 'public static T FromJson<T>(string t){ try { return (T)To(Parse(t),typeof(T),null); } catch(Exception e){ throw new ArgumentException("JSON parse error: "+e.Message); } }')
# 絵を読み取る(LDStream が、キャラの色を調べる時)
rep('public static RenderTexture active; public static RenderTexture GetTemporary(int w,int h,int d,RenderTextureFormat f,RenderTextureReadWrite r)=>null;', 'internal Color32[] pix; public static RenderTexture active; public static RenderTexture GetTemporary(int w,int h,int d,RenderTextureFormat f,RenderTextureReadWrite r)=>new RenderTexture{width=w,height=h};')
rep('enum RenderTextureReadWrite { Default }', 'enum RenderTextureReadWrite { Default, sRGB }')
rep('public static void Blit(Texture a,RenderTexture b){}', 'public static void Blit(Texture a,RenderTexture b){ b.pix=((Texture2D)a).pix; }')
rep('public void ReadPixels(Rect r,int x,int y){}', 'public void ReadPixels(Rect r,int x,int y){ pix=(Color32[])RenderTexture.active.pix.Clone(); }')
# 名前の番号を、表で引く(目のアップを描く時に、1画素ごとに何度も呼ぶので)
rep('static readonly List<string> ids=new List<string>(); public static int PropertyToID(string s){ int i=ids.IndexOf(s); if(i<0){ i=ids.Count; ids.Add(s); } return i; }', 'static readonly Dictionary<string,int> ids=new Dictionary<string,int>(); public static int PropertyToID(string s){ int i; if(!ids.TryGetValue(s,out i)) ids[s]=i=ids.Count; return i; }')
# 本物の Unity は、設定が付いていない時は空にして返す
rep('{ if(blk!=null) o.tex=blk.tex; }', '{ o.tex=blk!=null?blk.tex:null; }')
# 目・眉の層は、普通の絵の読み方の代わりに、シェーダーの式で色を決める
rep('Sample(tex,l0*uv[a].x+l1*uv[b].x+l2*uv[c].x,l0*uv[a].y+l1*uv[b].y+l2*uv[c].y,out float R,out float G,out float B,out float A);',
    'float R,G,B,A; double tu=l0*uv[a].x+l1*uv[b].x+l2*uv[c].x,tv=l0*uv[a].y+l1*uv[b].y+l2*uv[c].y; if(mat!=null&&mat.shader!=null&&mat.shader.name=="LD/FaceLayer"&&mat.Get<Texture>("_CurveTex",null)!=null) FaceLayer.Frag(mat,tex,(float)tu,(float)tv,out R,out G,out B,out A); else Sample(tex,tu,tv,out R,out G,out B,out A);')
rep('static void Sample(Texture2D t,double u', 'internal static void Sample(Texture2D t,double u')
open(sys.argv[2], 'w', encoding='utf8').write(s)
