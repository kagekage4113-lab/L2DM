using System; using System.IO; using System.Reflection; using System.Collections.Generic; using System.Text;
using UnityEngine; using Openeko;
public static class StartHarness {
  static object F(object o, string n){ return o.GetType().GetField(n, BindingFlags.NonPublic|BindingFlags.Public|BindingFlags.Instance).GetValue(o); }
  static float Dev(LDMeshCloth c, float ppu, bool upOnly){ var p=(Vector2[])F(c,"p"); var home=(Vector2[])F(c,"home"); float m=0; for(int i=0;i<p.Length;i++){ var d=p[i]-home[i]; float v= upOnly? d.y : d.magnitude; if(v>m)m=v; } return m*ppu; }
  static Matrix4x4 Pose(float t, float px, float py){
    float deg=Mathf.Sin(t*2f*Mathf.PI/6.5f)*0.5f*Mathf.PI/180f; float dy=Mathf.Sin(t*2f*Mathf.PI/4f)*0.012f;
    float cs=(float)Math.Cos(deg), sn=(float)Math.Sin(deg); var m=Matrix4x4.identity; m.m00=cs; m.m01=-sn; m.m10=sn; m.m11=cs;
    // 体の支点 (px,py) のまわりに回して、上下に dy
    m.m03 = px - (cs*px - sn*py); m.m13 = py - (sn*px + cs*py) + dy; return m; }
  public static void Main(string[] a){
    string dir=a[0]; float t0=float.Parse(a[1], System.Globalization.CultureInfo.InvariantCulture); bool move=a[2]=="1";
    var inp=(Dictionary<string,object>)MiniJson.Parse(File.ReadAllText(Path.Combine(dir,"input.json")));
    Func<string,float[]> fa = k => { var l=(List<object>)inp[k]; var r=new float[l.Count]; for(int i=0;i<l.Count;i++) r[i]=Convert.ToSingle(l[i]); return r; };
    SwaySpriteMesh.Rest=fa("rest"); SwaySpriteMesh.Along=fa("along"); var tf=fa("tris"); SwaySpriteMesh.Tris=Array.ConvertAll(tf, x=>(int)x);
    SwaySpriteMesh.C=Convert.ToInt32(inp["cols"]); SwaySpriteMesh.R=Convert.ToInt32(inp["rows"]);
    int w=Convert.ToInt32(inp["w"]), h=Convert.ToInt32(inp["h"]); float ppu=Convert.ToSingle(inp["ppu"]);
    var al=fa("alpha_bottom_up"); var pix=new Color32[w*h]; for(int i=0;i<pix.Length;i++) pix[i].a=(byte)al[i];
    var tex=new Texture2D{ width=w, height=h, pix=pix };
    var sp=new Sprite{ rect=new Rect(0,0,w,h), pixelsPerUnit=ppu, texture=tex, pivot=new Vector2(w/2f,h/2f) }; sp.bounds.size=new Vector3(w/ppu,h/ppu,0);
    var c=new LDMeshCloth(); c.srHost=new SpriteRenderer{ sprite=sp }; c.data=new TextAsset{ text=File.ReadAllText(Path.Combine(dir,"data.json")) };
    if(a.Length>4 && typeof(LDMeshCloth).GetField("settleMaxSeconds")!=null) typeof(LDMeshCloth).GetField("settleMaxSeconds").SetValue(c, float.Parse(a[4], System.Globalization.CultureInfo.InvariantCulture));
    if(a.Length>3) c.wind=float.Parse(a[3], System.Globalization.CultureInfo.InvariantCulture);
    Application.isPlaying=true; Time.deltaTime=1f/60f;
    c.transform.localToWorldMatrix=Matrix4x4.identity;          // 置いた時の姿勢(OnEnable の時点)
    typeof(LDMeshCloth).GetMethod("OnEnable", BindingFlags.NonPublic|BindingFlags.Instance).Invoke(c,null);
    var sb=new StringBuilder(); float mx=0, mxUp=0;
    for(int f=1; f<=120; f++){
      float t=t0+(f-1)/60f;
      if(move || f==1) c.transform.localToWorldMatrix=Pose(t, 0f, -3f);   // 体の動き(OpenekoMotion の呼吸と左右のゆれ)が最初のフレームから入る
      Time.frameCount++; c.Advance();
      float d=Dev(c,ppu,false), u=Dev(c,ppu,true); mx=Math.Max(mx,d); mxUp=Math.Max(mxUp,u);
      if(f==10||f==30||f==80||f==120) sb.Append(" f"+f+"="+d.ToString("0.0"));
      if(a.Length>5 && (f==10||f==80)){ var p=(Vector2[])F(c,"p"); var home=(Vector2[])F(c,"home"); var rest=(Vector2[])F(c,"rest"); var js=new StringBuilder("["); for(int i=0;i<p.Length;i++){ var q=rest[i]+(p[i]-home[i]); if(i>0) js.Append(","); js.Append("["+q.x.ToString("R")+","+q.y.ToString("R")+"]"); } File.WriteAllText(a[5]+"_f"+f+".json", js.Append("]").ToString()); }
    }
    Console.WriteLine("t0="+t0+" move="+move+" 最大="+mx.ToString("0.0")+"px 上へ最大="+mxUp.ToString("0.0")+"px "+sb);
  }
}
