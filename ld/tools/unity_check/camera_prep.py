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
rep('public class Texture2D : Texture { ', 'public class Texture2D : Texture { public Color[] line; public void SetPixels32(int x,int y,int w,int h,Color32[] c){ for(int j=0;j<h;j++) Array.Copy(c,j*w,pix,(y+j)*width+x,w); } public Texture2D(int w,int h,TextureFormat f,bool m,bool linear):this(w,h,f,m){} public void SetPixels(int x,int y,int w,int h,Color[] c){ if(line==null) line=new Color[width]; Array.Copy(c,0,line,x,w); } public static Texture2D whiteTexture { get { var t=new Texture2D(1,1); t.pix[0]=new Color32(255,255,255,255); return t; } } ')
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
# 足した動きのボタン(LDActor)
rep('public static class GUI { ', 'public class GUIStyle { public int fontSize; public bool wordWrap; public GUIStyle(GUIStyle s){} public GUIStyle(){} } public class GUISkin { public GUIStyle label=new GUIStyle(); } public static class GUI { public static GUISkin skin=new GUISkin(); public static void Box(Rect r,string s){} public static void Label(Rect r,string s,GUIStyle g){} public static Vector2 BeginScrollView(Rect r,Vector2 v,Rect q)=>v; public static void EndScrollView(){} ')
# 光と気持ちの反応(LDReact)が使う物。Camera.Render は、その時に見えている物を、黒と白の背景で2回描いて、透明さを求める
rep('public static bool GetKeyDown(KeyCode k)=>false;', 'public static bool anyKey; public static bool GetKeyDown(KeyCode k)=>false;')
rep('public void Encapsulate(Vector3 p){}', 'public void Encapsulate(Vector3 p){} public void Encapsulate(Bounds b){ var a=min; var c=max; var d=b.min; var e=b.max; var lo=new Vector3(Math.Min(a.x,d.x),Math.Min(a.y,d.y),Math.Min(a.z,d.z)); var hi=new Vector3(Math.Max(c.x,e.x),Math.Max(c.y,e.y),Math.Max(c.z,e.z)); center=(lo+hi)*.5f; size=hi-lo; }')
rep('public static int Min(int a,int b)=>a<b?a:b;', 'public static float Max(float a,float b,float c)=>Math.Max(a,Math.Max(b,c)); public static int Min(int a,int b)=>a<b?a:b;')
rep('public static Vector3 Scale(Vector3 a,Vector3 b)', 'public static float Dot(Vector3 a,Vector3 b)=>a.x*b.x+a.y*b.y+a.z*b.z; public static Vector3 Scale(Vector3 a,Vector3 b)')
rep('public static Color clear=>new Color(0,0,0,0);', 'public static Color clear=>new Color(0,0,0,0); public static Color Lerp(Color a,Color b,float t){ t=Mathf.Clamp01(t); return new Color(a.r+(b.r-a.r)*t,a.g+(b.g-a.g)*t,a.b+(b.b-a.b)*t,a.a+(b.a-a.a)*t); }')
rep('public class Transform : Component, IEnumerable { ', 'public class Transform : Component, IEnumerable { public Vector3 forward=>new Vector3(0,0,1); ')
rep('public class RenderTexture : Texture { ', 'public class RenderTexture : Texture { public RenderTexture(){} public RenderTexture(int w,int h,int d,RenderTextureFormat f){ width=w; height=h; pix=new Color32[w*h]; } public void Release(){} ')
rep('public Vector3 ScreenToWorldPoint(Vector3 v)', 'public RenderTexture targetTexture; public Rect rect; public float aspect; public bool allowHDR, allowMSAA; public int cullingMask=-1; public static int renders; public void CopyFrom(Camera c){ orthographicSize=c.orthographicSize; backgroundColor=c.backgroundColor; clearFlags=c.clearFlags; } public void Render(){ renders++; StageRun.Stage.Snap(targetTexture,transform.position,orthographicSize); } public Vector3 ScreenToWorldPoint(Vector3 v)')
rep('public void StopCoroutine(Coroutine c){}', 'public void StopCoroutine(Coroutine c){} public void Invoke(string s,float t){} public void CancelInvoke(string s){}')
rep('buf[i]=.93f;', 'buf[i]=Back;')
rep('public static byte[] Draw(', 'public static float Back=.93f; public static void Snap(RenderTexture t,Vector3 p,float half){ float b=Back,u=Blur,unit=t.height/(2*half); int w=t.width,h=t.height; Blur=Math.Max(1,100f/unit); Back=0; var k=Draw(w,h,p.x,p.y,unit,out _); Back=1; var l=Draw(w,h,p.x,p.y,unit,out _); Back=b; Blur=u; for(int y=0;y<h;y++) for(int x=0;x<w;x++){ int o=3*(y*w+x); int a=255-Math.Max(l[o]-k[o],Math.Max(l[o+1]-k[o+1],l[o+2]-k[o+2])); t.pix[(h-1-y)*w+x]=new Color32(k[o],k[o+1],k[o+2],(byte)Math.Max(0,a)); } } public static byte[] Draw(')
# 名前の番号を、表で引く(目のアップを描く時に、1画素ごとに何度も呼ぶので)
rep('static readonly List<string> ids=new List<string>(); public static int PropertyToID(string s){ int i=ids.IndexOf(s); if(i<0){ i=ids.Count; ids.Add(s); } return i; }', 'static readonly Dictionary<string,int> ids=new Dictionary<string,int>(); public static int PropertyToID(string s){ int i; if(!ids.TryGetValue(s,out i)) ids[s]=i=ids.Count; return i; }')
# 本物の Unity は、設定が付いていない時は空にして返す
rep('{ if(blk!=null) o.tex=blk.tex; }', '{ o.tex=blk!=null?blk.tex:null; }')
# 目・眉の層は、普通の絵の読み方の代わりに、シェーダーの式で色を決める
rep('Sample(tex,l0*uv[a].x+l1*uv[b].x+l2*uv[c].x,l0*uv[a].y+l1*uv[b].y+l2*uv[c].y,out float R,out float G,out float B,out float A);',
    'float R,G,B,A; double tu=l0*uv[a].x+l1*uv[b].x+l2*uv[c].x,tv=l0*uv[a].y+l1*uv[b].y+l2*uv[c].y; if(mat!=null&&mat.shader!=null&&mat.shader.name=="LD/FaceLayer"&&mat.Get<Texture>("_CurveTex",null)!=null) FaceLayer.Frag(mat,tex,(float)tu,(float)tv,out R,out G,out B,out A); else Sample(tex,tu,tv,out R,out G,out B,out A);')
rep('static void Sample(Texture2D t,double u', 'internal static void Sample(Texture2D t,double u')
open(sys.argv[2], 'w', encoding='utf8').write(s)
