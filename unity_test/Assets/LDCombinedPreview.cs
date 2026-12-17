using System.Collections;
using System.IO;
using System.Linq;
using UnityEngine;
using OpenekoLD;
using Openeko;

[DefaultExecutionOrder(192)]
public class LDCombinedPreview : MonoBehaviour {
 public Shader shadowShader;
 LDArmIK[] arms; LDHandSwitch[] hands; LDFace face; OpenekoMotion motion;
 readonly string[] names={"","default","open","fist","point","present","rest","think"};
 readonly LDFace.Expression[] poses={LDFace.Expression.Normal,LDFace.Expression.Smile,LDFace.Expression.Joy,LDFace.Expression.Angry,LDFace.Expression.Sad,LDFace.Expression.Surprise,LDFace.Expression.WinkL,LDFace.Expression.Jito};
 bool review;int frame;float demo=-1;
 LDArmMesh[] meshes;
 bool baseline; int mode; float manualAngle=-1,showUntil;
 void OnGUI(){
  if(review||Time.unscaledTime>=showUntil||meshes==null||meshes.Length==0)return;
  var m=meshes[0];
  GUI.Box(new Rect(12,12,330,26),mode==2?"Original   /   Tab to compare":mode==0?"Hinge (new)   /   Tab to compare":$"Elbow (previous)   /   tension {m.tension:0.00}     twist {m.twist:0}     shade {m.shade:0.0}");
 }
 // Tab: 0 = hinge (new: straight limbs, V fold, armpit stays attached), 1 = previous elbow correction, 2 = original (no correction)
 public void Profile(bool old){Mode(old?2:0);}
 public void Mode(int n){
  mode=n;baseline=n==2;
  foreach(var m in meshes){m.hinge=n==0;m.contour=n==2?0f:1f;m.seamLine=n==2?0f:1f;}
 }
 void Start(){
  arms=GetComponentsInChildren<LDArmIK>().OrderBy(a=>a.name).ToArray();
  meshes=GetComponentsInChildren<LDArmMesh>();
  Profile(System.Array.IndexOf(System.Environment.GetCommandLineArgs(),"-ldBase")>=0);
  hands=arms.Select(a=>a.GetComponent<LDHandSwitch>()).ToArray();
  face=FindObjectOfType<LDFace>();motion=FindObjectOfType<OpenekoMotion>();
  Application.targetFrameRate=60;
  review=System.Array.IndexOf(System.Environment.GetCommandLineArgs(),"-ldCheck")>=0;
  if(review){Application.runInBackground=true;Time.captureFramerate=30;face.followMouse=false;face.autoBlink=false;StartCoroutine(Record());}
 }
 void SetHands(int n){foreach(var hand in hands) hand.fixedHand=names[n];}
 void ResetAll(){
  foreach(var a in arms)a.ResetPose();
  manualAngle=-1;
  face.expression=poses[0];face.mouthShape=LDFace.Mouth.Auto;SetHands(0);demo=-1;
 }
 void Bend(int n,float q){
  var a=arms[n];a.CanonRestJoints(out var s,out var e,out var w);
  var reach=Vector2.Distance(s,e)+Vector2.Distance(e,w);
  var target=s+reach*new Vector2(n==0?.37f:.335f,n==0?.29f:.43f);
  if(q<=0)a.ResetPose();else a.SolveCanon(Vector2.Lerp(w,target,Mathf.SmoothStep(0,1,q)),Time.deltaTime);
 }
 void Update(){
  foreach(var h in hands){
   var visible=h.hands.FirstOrDefault(x=>x.name==h.Current);
   if(visible!=null)h.arm.hand=visible.renderer;
  }
  if(Input.GetKeyDown(KeyCode.Escape))Application.Quit();
  if(Input.GetKeyDown(KeyCode.R)){ResetAll();return;}
  if(Input.GetKeyDown(KeyCode.N))motion.Nod();
  if(Input.GetKeyDown(KeyCode.Tab)||Input.GetKeyDown(KeyCode.T)||Input.GetKeyDown(KeyCode.Y)||Input.GetKeyDown(KeyCode.V))showUntil=Time.unscaledTime+1.6f;
  if(Input.GetKeyDown(KeyCode.Tab))Mode((mode+1)%3);
  if(Input.GetKeyDown(KeyCode.T))foreach(var m in meshes)m.tension=m.tension<.1f?.35f:m.tension<.5f?1f:0f;
  if(Input.GetKeyDown(KeyCode.Y))foreach(var m in meshes)m.twist=m.twist>=1?-1:m.twist+1;
  if(Input.GetKeyDown(KeyCode.V))foreach(var m in meshes)m.shade=m.shade>0?0:.8f;
  if(Input.GetKeyDown(KeyCode.P)){
   float angle=manualAngle<0?45:manualAngle<50?90:manualAngle<95?120:manualAngle<125?135:45;
   ResetAll();manualAngle=angle;
  }
  if(manualAngle>=0){
   if(arms.Any(a=>a.Dragging))manualAngle=-1;
   else foreach(var a in arms){
    a.CanonRestJoints(out var s,out var e,out var w);
    float upper=120*Mathf.Deg2Rad,fore=upper-manualAngle*Mathf.Deg2Rad;
    a.SolveCanon(s+Vector2.Distance(s,e)*new Vector2(Mathf.Cos(upper),Mathf.Sin(upper))
     +Vector2.Distance(e,w)*new Vector2(Mathf.Cos(fore),Mathf.Sin(fore)),Time.deltaTime);
   }
  }
  for(int i=0;i<8;i++){
   if(Input.GetKeyDown((KeyCode)((int)KeyCode.Alpha0+i))){
    if(Input.GetKey(KeyCode.LeftShift))hands[0].fixedHand=names[i];
    else if(Input.GetKey(KeyCode.RightShift))hands[1].fixedHand=names[i];
    else SetHands(i);
   }
   if(Input.GetKeyDown((KeyCode)((int)KeyCode.A+i)))face.expression=poses[i];
  }
  if(Input.GetKeyDown(KeyCode.Space)){ResetAll();demo=0;}
  if(demo>=0){
   demo+=Time.deltaTime;
   if(arms.Any(a=>a.Dragging))demo=-1;
   else {for(int i=0;i<2;i++)Bend(i,Mathf.Clamp01(Mathf.Min(demo,3.5f-demo)*1.25f));if(demo>3.5f)demo=-1;}
  }
  if(!review)return;
  int t=frame;
  if(t==20){face.expression=poses[1];motion.Nod();}
  if(t==39)face.BlinkNow();
  if(t==84)face.expression=poses[3];
  if(t==129)face.expression=poses[1];
  if(t==151)face.expression=poses[6];
  if(t==180)face.expression=poses[0];
  if(t>=48&&t<=149)for(int i=0;i<2;i++)Bend(i,Mathf.Min(t-48,149-t)/33f);
  if(t>=150&&t<190)SetHands(2);
  if(t==190)ResetAll();
  if(t>=210)SetHands(1+(t-210)/8%7);
  if(t==266)ResetAll();
 }
 IEnumerator Record(){
  var dir=Path.Combine(Application.dataPath,baseline?"../../LD04base":"../../LD04frames");Directory.CreateDirectory(dir);
  var cam=Camera.main;
  var rt=new RenderTexture(1024,1280,24);var tex=new Texture2D(rt.width,rt.height,TextureFormat.RGB24,false);
  while(frame<268){
   yield return new WaitForEndOfFrame();
   if(frame==110 && hands.Any(h=>h.Current!="rest"))Debug.LogError("Crossing failed");
   if(frame==200||frame==267){
    foreach(var arm in arms) {
     arm.CanonRestJoints(out _,out _,out var w0);
     float error=Vector2.Distance(arm.CanonOf(arm.wrist.position),w0)*100;
     Debug.Log($"LD RESET {arm.name} {error:F4}px");
     if(error>.01f)Debug.LogError("Wrist drift");
    }
   }
   if(frame>=217 && frame<=265 && frame%8==1 && hands.Any(h=>h.Current!=names[1+(frame-210)/8]))Debug.LogError("Hand switch failed");
   if(frame%8==0||frame==265) Debug.Log($"LD POSE {frame} {hands[0].Current} {hands[1].Current} flex {arms[0].FlexDegrees:F1} {arms[1].FlexDegrees:F1} {face.expression}");
   if(frame<210||frame%8==1||frame==267){
    Vector3 pos=cam.transform.position;float size=cam.orthographicSize;
    cam.targetTexture=rt;
    float k=Mathf.SmoothStep(0,1,Mathf.Min((frame-14)/36f,(206-frame)/40f));
    if(frame>=210)k=1;
    cam.transform.position=new Vector3(0,4.0f*k,pos.z);
    cam.orthographicSize=Mathf.Lerp(11.65f,7.02f,k);
    cam.Render();RenderTexture.active=rt;
    tex.ReadPixels(new Rect(0,0,rt.width,rt.height),0,0);tex.Apply();
    File.WriteAllBytes(Path.Combine(dir,frame.ToString("D4")+".png"),tex.EncodeToPNG());
    RenderTexture.active=null;cam.targetTexture=null;cam.transform.position=pos;cam.orthographicSize=size;
   }
   frame++;
  }
  Debug.Log("LD CHECK recording complete");Application.Quit();
 }
}
