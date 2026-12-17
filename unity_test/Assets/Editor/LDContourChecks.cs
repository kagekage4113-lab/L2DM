using UnityEngine;
using UnityEditor.SceneManagement;
using System.IO;
using System.Globalization;
// 肘の補正の確かめ: 肩 -40〜100 度・肘 -10〜135 度を 5 度ずつと、深い曲げ(120〜135 度)を 1 度ずつ、補正の強さ・張り・ひねり・外側の形・飾りへの効きを変えて、
// 裏返った三角形と面積の比の最小を sweep.csv に書く。深い曲げは肘側への引き込み 0・0.5・1 と、太さを保つ 0・1 でも確かめる。
// 肘の角度は網目の基準の曲がり(LDArmMesh.RestBendDegrees)から数える。左右反転した腕でも同じ向きになる
// (以前はワールドの角度を使っていたため、反転した腕は 18.7 度ほど浅い姿勢で確かめていた)。
public static class LDContourChecks{
 public static void Run(){
  if(!Object.FindObjectOfType<LDArmMesh>())EditorSceneManager.OpenScene("Assets/LD/"+File.ReadAllText("test-id.txt").Trim()+"/scene.unity");
  using(var log=new StreamWriter("sweep.csv")){
   log.WriteLine("arm,correction,tension,twist,outline,ornament,pull,thick,shoulder,flex,flipped,min_ratio");
   foreach(var mesh in Object.FindObjectsOfType<LDArmMesh>()){
    mesh.Build();
    var tri=mesh.GetComponent<MeshFilter>().sharedMesh.triangles;
    var a=mesh.GetComponentInParent<LDArmIK>();
    float rest=mesh.RestBendDegrees;
    float c0=mesh.contour,t0=mesh.tension,w0=mesh.twist,o0=mesh.outline,n0=mesh.ornament,p0=mesh.pull,k0=mesh.thick;
    int bad=0,total=0;float min=1,deepMin=1;
    System.Action<float,float,float,float,float,float,float,int,int,bool> one=(c,t,w,o,n,pl,th,u,flex,deep)=>{
     mesh.contour=c;mesh.tension=t;mesh.twist=w;mesh.outline=o;mesh.ornament=n;mesh.pull=pl;mesh.thick=th;
     int count=mesh.CheckTriangles(tri,Mathf.Deg2Rad*u,Mathf.Deg2Rad*(rest-flex),out float r);
     log.WriteLine(string.Format(CultureInfo.InvariantCulture,"{0},{1},{2},{3},{4},{5},{6},{7},{8},{9},{10},{11:F6}",a.name,c,t,w,o,n,pl,th,u,flex,count,r));
     if(c>0){total++;if(count!=0)bad++;if(r<min)min=r;if(deep&&r<deepMin)deepMin=r;}
    };
    foreach(var s in new[]{new Vector3(0,0,0),new Vector3(1,.35f,0),new Vector3(1,1,1),new Vector3(1,0,-1),new Vector3(1,1,-1),new Vector3(1,0,1)})
     for(int u=-40;u<=100;u+=5)for(int flex=-10;flex<=135;flex+=5)one(s.x,s.y,s.z,1,.5f,.5f,1,u,flex,false);
    foreach(float c in new[]{.25f,.5f,.75f,1f})foreach(float t in new[]{0f,.35f,1f})foreach(float w in new[]{-1f,0f,1f})
     foreach(var on in new[]{new Vector2(1,.5f),new Vector2(1,0),new Vector2(1.5f,1),new Vector2(0,.5f)})
      foreach(float pl in new[]{0f,.5f,1f})foreach(float th in new[]{0f,1f})for(int flex=120;flex<=135;flex++)one(c,t,w,on.x,on.y,pl,th,0,flex,true);
    mesh.contour=c0;mesh.tension=t0;mesh.twist=w0;mesh.outline=o0;mesh.ornament=n0;mesh.pull=p0;mesh.thick=k0;
    Debug.Log(string.Format(CultureInfo.InvariantCulture,"LD SWEEP {0} rest={1:F3} bad={2}/{3} min={4:F4} deep120-135min={5:F4}",a.name,rest,bad,total,min,deepMin));
    if(bad>0)throw new System.Exception("Inverted arm triangles: "+bad);
   }
  }
 }
}
