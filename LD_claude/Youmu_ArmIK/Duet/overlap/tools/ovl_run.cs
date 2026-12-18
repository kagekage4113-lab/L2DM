// 重なった所の線と影(LDArmOverlapMath)を、両腕を同じ絵の上で動かして描く(確かめ用)。
// 引数: L(alpha joints rgba) R(alpha joints rgba) poses hands CX OX OY CW CH out
//   poses の行: uL fL kL uR fR kR(度・度・上腕の見かけの割合)。R は L と同じ向きで計算し、x を 2CX-x にして置く。
//   hands の行(姿勢ごとに2行 L,R): alpha.bin w h a b c d e f opacity order  (a..f: 窓の座標 → 手の絵の画素)
//   環境変数: LW 線の太さ, LS 線の濃さ, CUT 切り口の線, GAP 線を出す下の絵のずれ, ESH 肘の内側の影, SO 自分の影, SR 反対の腕の影, SH 手の影, OFF ずれ, SOFT ぼかし, DIR 向き(度, y 下向き), FADE 肘で消す長さ
//   出力(姿勢ごと): R の層 RGBA、L の層 RGBA(窓 CW×CH)
using System; using System.IO; using System.Globalization; using System.Collections.Generic; using UnityEngine;
class OvlRun {
  static float E(string k,float d){var v=Environment.GetEnvironmentVariable(k); return string.IsNullOrEmpty(v)?d:float.Parse(v,CultureInfo.InvariantCulture);}
  static void Main(string[] a){
    var ci=CultureInfo.InvariantCulture;
    var RL=Rig.Load(a[0],a[2],a[1],false); var RR=Rig.Load(a[3],a[5],a[4],false);
    float CX=float.Parse(a[8],ci),OX=float.Parse(a[9],ci),OY=float.Parse(a[10],ci); int CW=int.Parse(a[11]),CH=int.Parse(a[12]);
    var rigs=new[]{RR,RL}; var orders=new[]{125,128}; var mirror=new[]{true,false};
    var arms=new LDArmOverlapMath.Arm[2];
    for(int i=0;i<2;i++){ var R=rigs[i]; var pc=LDArmHinge.Pieces(R.x,R.y,R.sx,R.sy,R.ex,R.ey,R.wx,R.wy,(float)Math.Cos(R.bodyA),(float)Math.Sin(R.bodyA));
      arms[i]=LDArmOverlapMath.Build(R.tex,R.w,R.h,R.gx,R.gy,R.tr,pc,R.ex-R.tlx,R.ey-R.tly,R.wx-R.tlx,R.wy-R.tly,R.halfPx,R.cr,R.cg,R.cb);
      Console.Error.WriteLine($"arm {i}: cuts {arms[i].cuts.Length}/{arms[i].cutPoints} edge {arms[i].m} line {arms[i].lineWidthPx}px rgb({arms[i].lineR},{arms[i].lineG},{arms[i].lineB}) measured={arms[i].lineMeasured} half {R.halfPx}"); }
    var s=new LDArmOverlapMath.Settings{ lineWidth=E("LW",.25f), lineStrength=E("LS",.8f), shadowOwn=E("SO",.15f), shadowOther=E("SR",.12f), shadowHand=E("SH",.15f), offset=E("OFF",.1f), soft=E("SOFT",.6f), elbowFade=E("FADE",.8f), lineGap=E("GAP",.5f), cutLine=E("CUT",1f), cutWidth=E("CW",.8f)};
    float dg=E("DIR",90f)*Mathf.Deg2Rad; s.dirX=(float)Math.Cos(dg); s.dirY=(float)Math.Sin(dg);
    var hl=File.ReadAllLines(a[7]); int hi=0;
    var o=new BinaryWriter(File.Create(a[13]));
    foreach(var line in File.ReadAllLines(a[6])){ var p=Array.ConvertAll(line.Trim().Split(' '),q=>float.Parse(q,ci));
      var shade=new float[2][]; var rib=new LDArmOverlapMath.Ribbon[2]; var hands=new List<LDArmOverlapMath.Hand>();
      var pxs=new float[2][]; var pys=new float[2][];
      for(int i=0;i<2;i++){ var R=rigs[i]; float u=i==0?p[3]:p[0], f=i==0?p[4]:p[1], k=i==0?p[5]:p[2];
        var px=new float[R.n]; var py=new float[R.n];
        Environment.SetEnvironmentVariable("FSU",k.ToString(ci));
        R.PoseHinge(new float[]{u,f,1,.35f,0,E("ESH",.8f),1,.5f,.5f,1},px,py,1,1,3,2);
        if(mirror[i]) for(int v=0;v<R.n;v++) px[v]=2*CX-px[v];
        pxs[i]=px; pys[i]=py; arms[i].Pose(px,py,1f,orders[i]); shade[i]=new float[R.n]; rib[i]=new LDArmOverlapMath.Ribbon();
        shade[i]=(float[])shade[i]; }
      for(int j=0;j<2;j++){ var q=hl[hi++].Trim().Split(' '); if(q[0]=="-")continue;
        var al=File.ReadAllBytes(q[0]); var H=new LDArmOverlapMath.Hand{alpha=al,w=int.Parse(q[1]),h=int.Parse(q[2]),opacity=float.Parse(q[9],ci),order=int.Parse(q[10])};
        var M=new float[6]; for(int z=0;z<6;z++)M[z]=float.Parse(q[3+z],ci);
        // 窓の座標 → 手の絵: M。共通の座標(全体の絵)→ 窓: R の手は x を 2CX-x に戻してから
        bool mr=j==1; // 行の順は L, R
        if(!mr){ H.toPx=new[]{M[0],M[1],M[2]-M[0]*OX-M[1]*OY, M[3],M[4],M[5]-M[3]*OX-M[4]*OY}; }
        else { H.toPx=new[]{-M[0],M[1],M[2]+M[0]*(2*CX-OX)-M[1]*OY, -M[3],M[4],M[5]+M[3]*(2*CX-OX)-M[4]*OY}; }
        H.owner=mr?arms[0]:arms[1]; hands.Add(H); }
      var dumpE=Environment.GetEnvironmentVariable("DUMPEDGE"); if(!string.IsNullOrEmpty(dumpE)){ using(var dw=new StreamWriter(dumpE)){ for(int i=0;i<2;i++){ var A=arms[i]; for(int k=0;k<A.m;k++) dw.WriteLine($"{i} {A.side[k]} {A.t[k].ToString(ci)} {A.ex[k].ToString(ci)} {A.ey[k].ToString(ci)} {A.enx[k].ToString(ci)} {A.eny[k].ToString(ci)}"); } } }
      var dumpM=Environment.GetEnvironmentVariable("DUMPMESH"); if(!string.IsNullOrEmpty(dumpM)){ using(var dw=new StreamWriter(dumpM)){ var A=arms[1]; dw.WriteLine(string.Join(" ",Array.ConvertAll(pxs[1],q=>q.ToString(ci)))); dw.WriteLine(string.Join(" ",Array.ConvertAll(pys[1],q=>q.ToString(ci)))); dw.WriteLine(string.Join(" ",A.pieces)); dw.WriteLine(string.Join(" ",A.lowerTris)); dw.WriteLine(string.Join(" ",A.foreTris)); dw.WriteLine(string.Join(" ",Array.ConvertAll(A.gx,q=>q.ToString(ci)))); dw.WriteLine(string.Join(" ",Array.ConvertAll(A.gy,q=>q.ToString(ci)))); } }
      var sw=System.Diagnostics.Stopwatch.StartNew();
      LDArmOverlapMath.Evaluate(arms,hands.ToArray(),s,shade,rib);
      Console.Error.WriteLine($"evaluate {sw.Elapsed.TotalMilliseconds:F1} ms, ribbon tris L {rib[1].tris.Count/3} R {rib[0].tris.Count/3}");
      for(int i=0;i<2;i++){ var R=rigs[i]; var A=arms[i]; var img=new float[CW*CH*4];
        var col=R.prof.Colors; var vr=new float[R.n]; var vg=new float[R.n]; var vb=new float[R.n];
        for(int v=0;v<R.n;v++){ float c=shade[i][v]; vr[v]=col[v].r/255f*LDArmOverlapMath.DarkMul(c,A.darkR[v]); vg[v]=col[v].g/255f*LDArmOverlapMath.DarkMul(c,A.darkG[v]); vb[v]=col[v].b/255f*LDArmOverlapMath.DarkMul(c,A.darkB[v]); }
        if(Environment.GetEnvironmentVariable("TINT")=="1"){ for(int v=0;v<R.n;v++){ int pp=A.pieces[v]; if(pp==2){vg[v]*=.6f;vb[v]*=.6f;} else if(pp==1){vr[v]*=.6f;vg[v]*=.8f;} } }
        if(Environment.GetEnvironmentVariable("ORIG")=="1"){ Tex(img,CW,CH,OX,OY,R.tr,pxs[i],pys[i],R,vr,vg,vb); var bb=new byte[CW*CH*4]; for(int z=0;z<bb.Length;z++)bb[z]=(byte)Math.Min(255,Math.Max(0,Math.Round(z%4==3?img[z]:(img[z-(z%4)+3]>0?img[z]*255f/img[z-(z%4)+3]:0)))); o.Write(bb); continue; }
        var only=Environment.GetEnvironmentVariable("ONLY")??"";
        if(only!="fore") Tex(img,CW,CH,OX,OY,A.lowerTris,pxs[i],pys[i],R,vr,vg,vb);
        if(only=="lower"){ var b2=new byte[CW*CH*4]; for(int z=0;z<b2.Length;z++)b2[z]=(byte)Math.Min(255,Math.Max(0,Math.Round(z%4==3?img[z]:(img[z-(z%4)+3]>0?img[z]*255f/img[z-(z%4)+3]:0)))); o.Write(b2); continue; }
        var rb=rib[i]; for(int t=0;t<rb.tris.Count/3;t++) Solid(img,CW,CH,OX,OY,rb,rb.tris[3*t],rb.tris[3*t+1],rb.tris[3*t+2]);
        Tex(img,CW,CH,OX,OY,A.foreTris,pxs[i],pys[i],R,vr,vg,vb);
        for(int t=0;t<rb.topTris.Count/3;t++) Solid(img,CW,CH,OX,OY,rb,rb.topTris[3*t],rb.topTris[3*t+1],rb.topTris[3*t+2]);
        var bytes=new byte[CW*CH*4]; for(int z=0;z<bytes.Length;z++)bytes[z]=(byte)Math.Min(255,Math.Max(0,Math.Round(z%4==3?img[z]:(img[z-(z%4)+3]>0?img[z]*255f/img[z-(z%4)+3]:0))));
        o.Write(bytes); } }
    o.Close(); }
  static void Tex(float[] img,int CW,int CH,float OX,float OY,int[] tr,float[] px,float[] py,Rig R,float[] vr,float[] vg,float[] vb){
    int w=R.w,h=R.h; var tex=R.tex;
    for(int t=0;t<tr.Length/3;t++){ int A=tr[3*t],B=tr[3*t+1],C=tr[3*t+2];
      float ax=px[A]-OX,ay=py[A]-OY,bx=px[B]-OX,by=py[B]-OY,cx=px[C]-OX,cy=py[C]-OY;
      float d=(bx-ax)*(cy-ay)-(cx-ax)*(by-ay); if(Math.Abs(d)<1e-12f)continue;
      int x0=Math.Max(0,(int)Math.Floor(Math.Min(ax,Math.Min(bx,cx)))), x1=Math.Min(CW-1,(int)Math.Ceiling(Math.Max(ax,Math.Max(bx,cx))));
      int y0=Math.Max(0,(int)Math.Floor(Math.Min(ay,Math.Min(by,cy)))), y1=Math.Min(CH-1,(int)Math.Ceiling(Math.Max(ay,Math.Max(by,cy))));
      for(int yy=y0;yy<=y1;yy++)for(int xx=x0;xx<=x1;xx++){ float qx=xx+.5f,qy=yy+.5f;
        float l1=((bx-qx)*(cy-qy)-(cx-qx)*(by-qy))/d, l2=((cx-qx)*(ay-qy)-(ax-qx)*(cy-qy))/d, l3=1-l1-l2;
        if(l1<-1e-6f||l2<-1e-6f||l3<-1e-6f)continue;
        float ux=l1*R.gx[A]+l2*R.gx[B]+l3*R.gx[C], uy=l1*R.gy[A]+l2*R.gy[B]+l3*R.gy[C];
        float fx=ux-.5f, fy=uy-.5f; int x0b=(int)Math.Floor(fx), y0b=(int)Math.Floor(fy); float ax_=fx-x0b, ay_=fy-y0b; float sa=0,sr=0,sg=0,sb=0;
        for(int dy2=0;dy2<2;dy2++)for(int dx2=0;dx2<2;dx2++){ int xx2=Math.Min(w-1,Math.Max(0,x0b+dx2)), yy2=Math.Min(h-1,Math.Max(0,y0b+dy2)); float wt2=(dx2==1?ax_:1-ax_)*(dy2==1?ay_:1-ay_); int k2=(yy2*w+xx2)*4; float a2=tex[k2+3]/255f*wt2; sa+=a2; sr+=tex[k2]*a2; sg+=tex[k2+1]*a2; sb+=tex[k2+2]*a2; }
        if(sa<=0)continue; float c0r=sr/sa,c0g=sg/sa,c0b=sb/sa, ta=sa;
        float mr=l1*vr[A]+l2*vr[B]+l3*vr[C], mg=l1*vg[A]+l2*vg[B]+l3*vg[C], mb=l1*vb[A]+l2*vb[B]+l3*vb[C];
        int m=(yy*CW+xx)*4; float ia=1-ta;
        img[m]=c0r*mr*ta+img[m]*ia; img[m+1]=c0g*mg*ta+img[m+1]*ia; img[m+2]=c0b*mb*ta+img[m+2]*ia; img[m+3]=255*ta+img[m+3]*ia; } } }
  static void Solid(float[] img,int CW,int CH,float OX,float OY,LDArmOverlapMath.Ribbon rb,int A,int B,int C){
    float ax=rb.x[A]-OX,ay=rb.y[A]-OY,bx=rb.x[B]-OX,by=rb.y[B]-OY,cx=rb.x[C]-OX,cy=rb.y[C]-OY;
    float d=(bx-ax)*(cy-ay)-(cx-ax)*(by-ay); if(Math.Abs(d)<1e-12f)return;
    int x0=Math.Max(0,(int)Math.Floor(Math.Min(ax,Math.Min(bx,cx)))), x1=Math.Min(CW-1,(int)Math.Ceiling(Math.Max(ax,Math.Max(bx,cx))));
    int y0=Math.Max(0,(int)Math.Floor(Math.Min(ay,Math.Min(by,cy)))), y1=Math.Min(CH-1,(int)Math.Ceiling(Math.Max(ay,Math.Max(by,cy))));
    for(int yy=y0;yy<=y1;yy++)for(int xx=x0;xx<=x1;xx++){ float qx=xx+.5f,qy=yy+.5f;
      float l1=((bx-qx)*(cy-qy)-(cx-qx)*(by-qy))/d, l2=((cx-qx)*(ay-qy)-(ax-qx)*(cy-qy))/d, l3=1-l1-l2;
      if(l1<-1e-6f||l2<-1e-6f||l3<-1e-6f)continue;
      float ta=(l1*rb.a[A]+l2*rb.a[B]+l3*rb.a[C])/255f; if(ta<=0)continue; int m=(yy*CW+xx)*4; float ia=1-ta;
      img[m]=rb.r*ta+img[m]*ia; img[m+1]=rb.g*ta+img[m+1]*ia; img[m+2]=rb.b*ta+img[m+2]*ia; img[m+3]=255*ta+img[m+3]*ia; } }
}
