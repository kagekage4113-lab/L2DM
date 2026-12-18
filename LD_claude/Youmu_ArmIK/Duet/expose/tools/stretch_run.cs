// 姿勢ごとに腕の網目を曲げ、三角形がどれだけ伸びたか(一番伸びた向きの倍率)を出す。引数: alpha.bin joints.txt poses.txt rgba.bin out.bin
//   出力: 三角形の数 n(int32)、元の重心 x,y(float32 ×n)、姿勢ごとに 伸びの倍率(float32 ×n)。面積が裏返った三角形は -1
using System; using System.IO; using System.Globalization; using UnityEngine;
class StretchRun { static void Main(string[] a){
  var ci=CultureInfo.InvariantCulture; var R=Rig.Load(a[0],a[3],a[1],false); int n=R.n; var tr=R.tr; int nt=tr.Length/3;
  var o=new BinaryWriter(File.Create(a[4])); o.Write(nt);
  for(int t=0;t<nt;t++) o.Write((R.x[tr[3*t]]+R.x[tr[3*t+1]]+R.x[tr[3*t+2]])/3f); for(int t=0;t<nt;t++) o.Write((R.y[tr[3*t]]+R.y[tr[3*t+1]]+R.y[tr[3*t+2]])/3f);
  var px=new float[n]; var py=new float[n]; var q=Array.ConvertAll(Environment.GetEnvironmentVariable("HINGE").Split(','),z=>float.Parse(z,ci));
  foreach(var s in File.ReadAllLines(a[2])){ var p=Array.ConvertAll(s.Trim().Split(' '),z=>float.Parse(z,ci)); R.PoseHinge(p,px,py,q[0],q[1],q[2],q[3]);
    for(int t=0;t<nt;t++){ int A=tr[3*t],B=tr[3*t+1],C=tr[3*t+2];
      double ux=R.x[B]-R.x[A],uy=R.y[B]-R.y[A],vx=R.x[C]-R.x[A],vy=R.y[C]-R.y[A], Ux=px[B]-px[A],Uy=py[B]-py[A],Vx=px[C]-px[A],Vy=py[C]-py[A];
      double d=ux*vy-uy*vx; if(Math.Abs(d)<1e-9){o.Write(0f);continue;}
      // J*(u v) = (U V) → J = (U V)(u v)^-1
      double i00=vy/d,i01=-vx/d,i10=-uy/d,i11=ux/d;
      double j00=Ux*i00+Vx*i10, j01=Ux*i01+Vx*i11, j10=Uy*i00+Vy*i10, j11=Uy*i01+Vy*i11;
      double det=j00*j11-j01*j10; if(det<=0){o.Write(-1f);continue;}
      double ss=j00*j00+j01*j01+j10*j10+j11*j11, smax=Math.Sqrt((ss+Math.Sqrt(Math.Max(ss*ss-4*det*det,0)))/2);
      o.Write((float)smax); } }
  o.Close(); } }
