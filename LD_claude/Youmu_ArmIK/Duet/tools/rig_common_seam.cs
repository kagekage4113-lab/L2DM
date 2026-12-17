// LDArmMesh.Build と同じ手順(網目・重み・描く順・肘の太さ・描き込みと色・LDElbowProfile)を Unity 無しで行う(確かめ用)。
using System; using System.IO; using System.Globalization; using System.Text; using UnityEngine;
class Rig {
  public int w,h,n; public byte[] al,tex; public float[] gx,gy,x,y,ws,we,ww,det,cr,cg,cb; public int[] tr;
  public float sx,sy,ex,ey,wx,wy,rest,halfPx,bodyA; public LDElbowProfile prof; public bool legacy;
  public static Rig Load(string alphaBin,string rgbaBin,string joints,bool legacy){
    var ci=CultureInfo.InvariantCulture; var R=new Rig(); R.legacy=legacy;
    var rr=File.ReadAllBytes(rgbaBin); int nl=Array.IndexOf(rr,(byte)'\n'); var hd=Encoding.ASCII.GetString(rr,0,nl).Split(' ');
    R.w=int.Parse(hd[0]); R.h=int.Parse(hd[1]); int w=R.w,h=R.h; R.tex=new byte[w*h*4]; Array.Copy(rr,nl+1,R.tex,0,w*h*4);
    R.al=new byte[w*h]; for(int i=0;i<w*h;i++)R.al[i]=R.tex[4*i+3];
    var j=Array.ConvertAll(File.ReadAllText(joints).Trim().Split(' '),q=>float.Parse(q,ci));
    R.sx=j[0];R.sy=j[1];R.ex=j[2];R.ey=j[3];R.wx=j[4];R.wy=j[5]; float hx=j[6],hy=j[7],tlx=j[8],tly=j[9]; R.tlx=tlx; R.tly=tly;
    {var sl=Environment.GetEnvironmentVariable("SEAMLINE"); R.tex0=R.tex; if(!string.IsNullOrEmpty(sl)) R.tex=LDArmHinge.DrawSeamLine(R.tex,w,h,R.sx-tlx,R.sy-tly,R.ex-tlx,R.ey-tly,float.Parse(sl,ci));} int step=(int)j[10]; float sbd=j[11]; bool sep=j[12]!=0;
    LDArmMeshMath.BuildGrid(R.al,w,h,step,.02f,out R.gx,out R.gy,out R.tr);
    int n=R.n=R.gx.Length; R.x=new float[n]; R.y=new float[n]; for(int i=0;i<n;i++){R.x[i]=tlx+R.gx[i]; R.y[i]=tly+R.gy[i];}
    float cone=15f*Mathf.Deg2Rad, an=-sbd*Mathf.Deg2Rad; R.bodyA=an;
    float RCH=100f, FD=60f;
    { int row0=Mathf.Clamp(Mathf.RoundToInt(R.ey-tly),0,h-1), col0=Mathf.Clamp(Mathf.RoundToInt(R.ex-tlx),0,w-1), l0=col0, r0=col0;
      while(l0>0 && R.al[row0*w+l0-1]>=128)l0--; while(r0<w-1 && R.al[row0*w+r0+1]>=128)r0++; float hp=(r0-l0+1)*.5f;
      var er=Environment.GetEnvironmentVariable("REACHR"); var ef=Environment.GetEnvironmentVariable("FADER"); var ec=Environment.GetEnvironmentVariable("CONE");
      if(!string.IsNullOrEmpty(er)) RCH=float.Parse(er,ci)*hp; if(!string.IsNullOrEmpty(ef)) FD=float.Parse(ef,ci)*hp; if(!string.IsNullOrEmpty(ec)) cone=float.Parse(ec,ci)*Mathf.Deg2Rad; }
    R.ws=LDArmMeshMath.Weights(R.x,R.y,R.sx,R.sy,(float)Math.Cos(an),(float)Math.Sin(an),R.ex-R.sx,R.ey-R.sy,cone,RCH,FD);
    R.we=LDArmMeshMath.Weights(R.x,R.y,R.ex,R.ey,R.sx-R.ex,R.sy-R.ey,R.wx-R.ex,R.wy-R.ey,cone,RCH,FD);
    R.ww=sep?new float[n]:LDArmMeshMath.Weights(R.x,R.y,R.wx,R.wy,R.ex-R.wx,R.ey-R.wy,hx-R.wx,hy-R.wy,cone,RCH,FD);
    R.tr=string.IsNullOrEmpty(Environment.GetEnvironmentVariable("HINGE"))?LDArmMeshMath.SortForDraw(R.tr,R.we,R.ww):LDArmHinge.SortForDraw(R.tr,R.x,R.y,R.sx,R.sy,R.ex,R.ey,R.wx,R.wy,(float)Math.Cos(an),(float)Math.Sin(an));
    int row=Mathf.Clamp(Mathf.RoundToInt(R.ey-tly),0,h-1), col=Mathf.Clamp(Mathf.RoundToInt(R.ex-tlx),0,w-1), le=col, ri=col;
    while(le>0 && R.al[row*w+le-1]>=128)le--; while(ri<w-1 && R.al[row*w+ri+1]>=128)ri++;
    R.halfPx=(ri-le+1)*.5f;
    var S=new Vector2(R.sx,R.sy); var E=new Vector2(R.ex,R.ey); var W=new Vector2(R.wx,R.wy);
    if(legacy) R.prof=new LDElbowProfile(R.x,R.y,R.we,S,E,W,R.halfPx);
    else { LDArmDetail.Measure(R.tex,w,h,R.halfPx,R.gx,R.gy,out R.det,out R.cr,out R.cg,out R.cb); R.prof=new LDElbowProfile(R.x,R.y,R.we,S,E,W,R.halfPx,R.det,R.cr,R.cg,R.cb,Environment.GetEnvironmentVariable("NOWS")=="1"?null:R.ws); }
    R.rest=-Vector2.SignedAngle(new Vector2(R.ex-R.sx,R.ey-R.sy),new Vector2(R.wx-R.ex,R.wy-R.ey));
    return R; }
  // p: u_deg flex_deg contour tension twist shade [outline ornament pull thick]
  public void Pose(float[] p,float[] px,float[] py){
    float u=p[0]*Mathf.Deg2Rad, f=(rest-p[1])*Mathf.Deg2Rad;
    if(legacy){ prof.Evaluate(x,y,we,f,p[2],p[3],p[4],p[5]); prof.Apply(ws,ww,new Vector2(sx,sy),new Vector2(ex,ey),new Vector2(wx,wy),u,f,0,px,py); used=1; }
    else used=prof.Pose(x,y,we,ws,ww,Environment.GetEnvironmentVariable("NOGUARD")=="1"?null:tr,new Vector2(sx,sy),new Vector2(ex,ey),new Vector2(wx,wy),u,f,0,p[2],p.Length>6?p[6]:1f,p[3],p[4],p[5],p.Length>7?p[7]:1f,p.Length>8?p[8]:0f,p.Length>9?p[9]:0f,px,py); }
  public float used=1; public float tlx,tly; public float[] seam,snx,sny; public byte[] tex0; public int[] pcs; float seamFor=-1;
  public float[] Seam(){ var e=Environment.GetEnvironmentVariable("SEAM"); if(string.IsNullOrEmpty(e)) return null;  float k=float.Parse(e,CultureInfo.InvariantCulture); if(k<=0) return null; if(seamFor!=k){ seam=LDArmHinge.SeamWeights(tex0,w,h,gx,gy,sx-tlx,sy-tly,ex-tlx,ey-tly,k*halfPx,out snx,out sny); pcs=LDArmHinge.Pieces(x,y,sx,sy,ex,ey,wx,wy,(float)Math.Cos(bodyA),(float)Math.Sin(bodyA)); seamFor=k;} return seam; }
  public void PoseHinge(float[] p,float[] px,float[] py,float corner,float squeeze,float bend,float pin){
    Pose(p,px,py);
    float u=p[0]*Mathf.Deg2Rad, f=(rest-p[1])*Mathf.Deg2Rad;
    LDArmHinge.Pose(x,y,ww,sx,sy,ex,ey,wx,wy,(float)Math.Cos(bodyA),(float)Math.Sin(bodyA),halfPx,u,f,0f,corner,squeeze,bend,pin,px,py,Seam(),snx,sny,tr,pcs); }
}
