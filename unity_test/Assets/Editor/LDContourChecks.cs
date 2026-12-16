using UnityEngine;
using UnityEditor.SceneManagement;
using System.IO;
using System.Globalization;
public static class LDContourChecks{
 public static void Run(){
  if(!Object.FindObjectOfType<LDArmMesh>())EditorSceneManager.OpenScene("Assets/LD/"+File.ReadAllText("test-id.txt").Trim()+"/scene.unity");
  using(var log=new StreamWriter("sweep.csv")){
   log.WriteLine("arm,correction,tension,twist,shoulder,flex,flipped,min_ratio");
   foreach(var mesh in Object.FindObjectsOfType<LDArmMesh>()){
    mesh.Build();
    var tri=mesh.GetComponent<MeshFilter>().sharedMesh.triangles;
    var a=mesh.GetComponentInParent<LDArmIK>();
    float rest=Vector2.SignedAngle(a.elbow.position-a.shoulder.position,a.wrist.position-a.elbow.position);
    int bad=0,total=0;float min=1;
    foreach(var setting in new[]{new Vector3(0,0,0),new Vector3(1,.35f,0),new Vector3(1,1,1),new Vector3(1,0,-1),new Vector3(1,1,-1),new Vector3(1,0,1)}){
     mesh.contour=setting.x;mesh.tension=setting.y;mesh.twist=setting.z;
     for(int u=-40;u<=100;u+=5)for(int flex=-10;flex<=135;flex+=5){
      int count=mesh.CheckTriangles(tri,Mathf.Deg2Rad*u,Mathf.Deg2Rad*(rest-flex),out float r);
      log.WriteLine(string.Format(CultureInfo.InvariantCulture,"{0},{1},{2},{3},{4},{5},{6},{7:F6}",a.name,setting.x,setting.y,setting.z,u,flex,count,r));
      if(setting.x>0){total++;if(count!=0)bad++;if(r<min)min=r;}
     }
    }
    mesh.contour=1;mesh.tension=.35f;mesh.twist=0;
    Debug.Log($"LD SWEEP {a.name} bad={bad}/{total} min={min}");
    if(bad>0)throw new System.Exception("Inverted arm triangles: "+bad);
   }
  }
 }
}
