using System;
using System.IO;
using System.Linq;
using UnityEngine;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEditor.Build.Reporting;
using OpenekoLD;

public static class LDCombinedBuild {
 static string Folder => "Assets/LD/"+File.ReadAllText("test-id.txt").Trim();
 static LDArmIK Mount(string dir,Transform root,int sign,int order) {
  var lay=JsonUtility.FromJson<LDArmIKSetup.Layout>(File.ReadAllText(dir+"/arm_layout.json"));
  foreach(var h in lay.hands) {
   var t=(TextureImporter)AssetImporter.GetAtPath(dir+"/"+h.file);
   t.textureType=TextureImporterType.Sprite;t.spriteImportMode=SpriteImportMode.Single;
   t.spritePixelsPerUnit=lay.pixelsPerUnit;t.alphaIsTransparency=true;t.mipmapEnabled=false;
   t.textureCompression=TextureImporterCompression.Uncompressed;t.SaveAndReimport();
  }
  var path=dir+"/"+lay.armTexture;
  var ti=(TextureImporter)AssetImporter.GetAtPath(path);
  ti.textureType=TextureImporterType.Default;ti.isReadable=true;ti.alphaIsTransparency=true;
  ti.mipmapEnabled=false;ti.wrapMode=TextureWrapMode.Clamp;ti.npotScale=TextureImporterNPOTScale.None;
  ti.textureCompression=TextureImporterCompression.Uncompressed;ti.SaveAndReimport();
  var tex=AssetDatabase.LoadAssetAtPath<Texture2D>(path);
  var mat=AssetDatabase.LoadAssetAtPath<Material>(dir+"/arm.mat");
  if(!mat){mat=new Material(Shader.Find("Sprites/Default")); AssetDatabase.CreateAsset(mat,dir+"/arm.mat");}
  mat.mainTexture=tex;EditorUtility.SetDirty(mat);
  Func<float,float,Vector3> unit=(x,y)=>new Vector3((x-lay.width*.5f)/lay.pixelsPerUnit,(lay.height*.5f-y)/lay.pixelsPerUnit,0);
  var ik=LDArmIKSetup.BuildArm(root,sign==1?"Arm_L":"Arm_R",dir,lay,unit,lay.centerX,sign,tex,mat,order);
  var mesh=ik.GetComponentInChildren<LDArmMesh>();
  ik.extensionMaxDegrees=Mathf.Clamp(Mathf.Abs(Vector2.SignedAngle(ik.elbow.position-ik.shoulder.position,ik.wrist.position-ik.elbow.position))+.5f,5f,15f);
  mesh.contour=1;mesh.step=3;mesh.Build();
  if(!mesh.Built||mesh.VertexCount<20)throw new Exception("Arm mesh missing");
  Debug.Log("LD CHECK "+dir+" vertices="+mesh.VertexCount+" wrist="+ik.wrist.position);
  return ik;
 }
 [MenuItem("LD/15 A01 + HND01")]
 public static void Attach() {
  var dir=Path.GetDirectoryName(EditorSceneManager.GetActiveScene().path).Replace('\\','/');
  var parent=GameObject.Find("Avatar_LD/BodyPivot").transform;
  if(!File.Exists(dir+"/Arms/L/arm_layout.json")||!File.Exists(dir+"/Arms/R/arm_layout.json"))throw new Exception("Missing Arms/L or Arms/R");
  var old=parent.Find("A01");
  if(old)UnityEngine.Object.DestroyImmediate(old.gameObject);
  var anchor=new GameObject("A01").transform;
  anchor.SetParent(parent,true);
  var left=Mount(dir+"/Arms/L",anchor,1,128);
  var right=Mount(dir+"/Arms/R",anchor,-1,125);
  left.GetComponent<LDHandSwitch>().otherArm=right;right.GetComponent<LDHandSwitch>().otherArm=left;
  var preview=anchor.gameObject.AddComponent<LDCombinedPreview>();
  preview.shadowShader=Shader.Find("LD/Shadow");
  if(!preview.shadowShader)throw new Exception("Missing LD/Shadow");
  var camera=Camera.main;
  camera.clearFlags=CameraClearFlags.SolidColor;
  camera.backgroundColor=new Color32(231,237,242,255);
  EditorSceneManager.MarkSceneDirty(parent.gameObject.scene);
 }
 public static void Run(){
  var scene=EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects,NewSceneMode.Single);
  var file=Folder+"/scene.unity";
  EditorSceneManager.SaveScene(scene,file);
  LDMotionSetup.SetupAll();
  if(!UnityEngine.Object.FindObjectOfType<LDFace>())throw new Exception("Failed to set up face");
  Attach();
  EditorSceneManager.SaveScene(scene);AssetDatabase.SaveAssets();
  EditorSceneManager.OpenScene(file);
  if(System.Array.IndexOf(System.Environment.GetCommandLineArgs(),"-sweep")>=0)LDContourChecks.Run();
  var hs=UnityEngine.Object.FindObjectsOfType<LDHandSwitch>();
  if(hs.Length!=2||hs.Any(h=>!h.otherArm||h.hands.Length!=8||h.hands.Any(z=>!z.renderer.sprite)))throw new Exception("Missing hand");
  PlayerSettings.fullScreenMode=FullScreenMode.Windowed;
  PlayerSettings.defaultScreenWidth=780;PlayerSettings.defaultScreenHeight=860;
  PlayerSettings.productName=Path.GetFileName(Folder)+" LD";PlayerSettings.companyName="LD Prototype";PlayerSettings.resizableWindow=true;
  var path=Path.GetFullPath("../"+Path.GetFileName(Folder)+"Player/LD.exe");
  Directory.CreateDirectory(Path.GetDirectoryName(path));
  var build=BuildPipeline.BuildPlayer(new[]{file},path,BuildTarget.StandaloneWindows64,BuildOptions.None);
  Debug.Log("LD CHECK "+build.summary.result+" errors="+build.summary.totalErrors);
  if(build.summary.result!=BuildResult.Succeeded)throw new Exception("build failed");
 }
}
