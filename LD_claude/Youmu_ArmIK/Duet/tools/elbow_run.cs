// 姿勢ごとに頂点と影の色を書き出す。引数: alpha.bin(使わない) joints.txt poses.txt out.bin [rgba.bin] [legacy]
using System; using System.IO; using System.Globalization; using UnityEngine;
class ElbowRun { static void Main(string[] a){
  var ci=CultureInfo.InvariantCulture; bool legacy=a.Length>5&&a[5]=="legacy";
  var R=Rig.Load(a[0],a[4],a[1],legacy); int n=R.n;
  var o=new BinaryWriter(File.Create(a[3]));
  o.Write(n); o.Write(R.tr.Length/3); o.Write(R.rest); o.Write(R.halfPx);
  foreach(var t in R.tr)o.Write(t); foreach(var v in R.x)o.Write(v); foreach(var v in R.y)o.Write(v); foreach(var v in R.ws)o.Write(v); foreach(var v in R.we)o.Write(v);
  var px=new float[n]; var py=new float[n];
  var lines=File.ReadAllLines(a[2]); o.Write(lines.Length);
  foreach(var s in lines){ var p=Array.ConvertAll(s.Trim().Split(' '),q=>float.Parse(q,ci)); R.Pose(p,px,py);
    foreach(var v in px)o.Write(v); foreach(var v in py)o.Write(v); foreach(var c in R.prof.Colors)o.Write(c.g); o.Write(R.used); }
  if(!legacy){ foreach(var v in R.det)o.Write(v); }
  o.Close(); } }
