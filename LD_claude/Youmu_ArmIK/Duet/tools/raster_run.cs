// elbow_run と同じ網目・補正で、姿勢ごとに腕を絵として描く(Sprites/Default と同じく 絵の色×頂点の色、描く順は SortForDraw の順)。
// 引数: alpha.bin joints.txt poses.txt rgba.bin out.bin  originX originY W H
//   出力(姿勢ごと): 描いた絵 RGBA(W*H*4)、各画素の 不透明(α>=128)な欠片の数(byte)、最初と最後の不透明な三角形の番号(int32 ×2)
using System; using System.IO; using System.Globalization; using System.Text; using UnityEngine;
class RasterRun { static void Main(string[] a){
  var ci=CultureInfo.InvariantCulture; bool legacy=a.Length>9&&a[9]=="legacy";
  var R=Rig.Load(a[0],a[3],a[1],legacy); int n=R.n,w=R.w,h=R.h; var tex=R.tex; var gx=R.gx; var gy=R.gy; var tr=R.tr; var prof=R.prof;
  float OX=float.Parse(a[5],ci),OY=float.Parse(a[6],ci); int CW=int.Parse(a[7]),CH=int.Parse(a[8]);
  var o=new BinaryWriter(File.Create(a[4]));
  var px=new float[n]; var py=new float[n];
  var img=new float[CW*CH*4]; var cnt=new byte[CW*CH]; var first=new int[CW*CH]; var last=new int[CW*CH];
  foreach(var s in File.ReadAllLines(a[2])){ var p=Array.ConvertAll(s.Trim().Split(' '),q=>float.Parse(q,ci));
    R.Pose(p,px,py); var col32=prof.Colors;
    Array.Clear(img,0,img.Length); Array.Clear(cnt,0,cnt.Length); for(int i=0;i<CW*CH;i++){first[i]=-1;last[i]=-1;}
    for(int t=0;t<tr.Length/3;t++){
      int A=tr[3*t],B=tr[3*t+1],C=tr[3*t+2];
      float ax=px[A]-OX,ay=py[A]-OY,bx=px[B]-OX,by=py[B]-OY,cx=px[C]-OX,cy=py[C]-OY;
      float d=(bx-ax)*(cy-ay)-(cx-ax)*(by-ay); if(Math.Abs(d)<1e-12f)continue;
      int x0=Math.Max(0,(int)Math.Floor(Math.Min(ax,Math.Min(bx,cx)))), x1=Math.Min(CW-1,(int)Math.Ceiling(Math.Max(ax,Math.Max(bx,cx))));
      int y0=Math.Max(0,(int)Math.Floor(Math.Min(ay,Math.Min(by,cy)))), y1=Math.Min(CH-1,(int)Math.Ceiling(Math.Max(ay,Math.Max(by,cy))));
      for(int yy=y0;yy<=y1;yy++)for(int xx=x0;xx<=x1;xx++){
        float qx=xx+.5f,qy=yy+.5f;
        float l1=((bx-qx)*(cy-qy)-(cx-qx)*(by-qy))/d, l2=((cx-qx)*(ay-qy)-(ax-qx)*(cy-qy))/d, l3=1-l1-l2;
        if(l1<-1e-6f||l2<-1e-6f||l3<-1e-6f)continue;
        float ux=l1*gx[A]+l2*gx[B]+l3*gx[C], uy=l1*gy[A]+l2*gy[B]+l3*gy[C];
        int ix=Math.Min(w-1,Math.Max(0,(int)ux)), iy=Math.Min(h-1,Math.Max(0,(int)uy)); int k=(iy*w+ix)*4;
        float ta=tex[k+3]/255f; if(ta<=0)continue;
        float vr=(l1*col32[A].r+l2*col32[B].r+l3*col32[C].r)/255f, vg=(l1*col32[A].g+l2*col32[B].g+l3*col32[C].g)/255f, vb=(l1*col32[A].b+l2*col32[B].b+l3*col32[C].b)/255f;
        int m=(yy*CW+xx)*4; float ia=1-ta;
        img[m]=tex[k]*vr*ta+img[m]*ia; img[m+1]=tex[k+1]*vg*ta+img[m+1]*ia; img[m+2]=tex[k+2]*vb*ta+img[m+2]*ia; img[m+3]=255*ta+img[m+3]*ia;
        if(tex[k+3]>=128){int pi=yy*CW+xx; if(cnt[pi]<255)cnt[pi]++; if(first[pi]<0)first[pi]=t; last[pi]=t;}
      } }
    var bytes=new byte[CW*CH*4]; for(int i=0;i<bytes.Length;i++)bytes[i]=(byte)Math.Min(255,Math.Max(0,Math.Round(i%4==3?img[i]:(img[i-(i%4)+3]>0?img[i]*255f/img[i-(i%4)+3]:0))));
    o.Write(bytes); o.Write(cnt); foreach(var v in first)o.Write(v); foreach(var v in last)o.Write(v); }
  o.Close(); } }
