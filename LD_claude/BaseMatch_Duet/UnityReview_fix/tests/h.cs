using System; using System.Reflection; using UnityEngine; using OpenekoLD;
namespace Openeko { public class OpenekoLipSync : MonoBehaviour { public SpriteRenderer mouth; public void SetRestSprite(Sprite s){} } }
public static class H {
  static string Eye(string n,int w){ var up=new string[w]; var lo=new string[w]; for(int i=0;i<w;i++){up[i]="1";lo[i]="5";} return "{\"name\":\""+n+"\",\"x\":0,\"y\":0,\"w\":"+w+",\"h\":10,\"up\":["+string.Join(",",up)+"],\"lo\":["+string.Join(",",lo)+"],\"xa\":1,\"xb\":"+(w-2)+"}"; }
  static string Brow(int w){ return "{\"name\":\"b\",\"x\":0,\"y\":0,\"w\":"+w+",\"h\":8,\"inner\":1,\"outer\":"+(w-2)+"}"; }
  static int fails=0;
  static void Run(string label, string json, string expectMissing){
    var f=new LDFace(); f.faceJson=new TextAsset{ text=json }; f.shader=new Shader();
    f.eyeL=new SpriteRenderer[5]; f.eyeR=new SpriteRenderer[5]; for(int i=0;i<5;i++){f.eyeL[i]=new SpriteRenderer(); f.eyeR[i]=new SpriteRenderer();}
    f.browL=new SpriteRenderer(); f.browR=new SpriteRenderer();
    var mouth=new SpriteRenderer(); f.mouthRenderer=mouth; f.mouthSprites=new Sprite[14]; f.mouthSprites[1]=new Sprite{name="closed"}; f.mouthSprites[7]=new Sprite{name="a"};
    f.mouthShape=LDFace.Mouth.A;
    var t=typeof(LDFace); string err="";
    try { t.GetMethod("Init",BindingFlags.NonPublic|BindingFlags.Instance).Invoke(f,null);
          Time.deltaTime=0.016f; Application.isPlaying=true;
          for(int k=0;k<3;k++) t.GetMethod("Update",BindingFlags.NonPublic|BindingFlags.Instance).Invoke(f,null);
          f.mouthShape=LDFace.Mouth.O; t.GetMethod("Update",BindingFlags.NonPublic|BindingFlags.Instance).Invoke(f,null);
    } catch(Exception e){ err=(e.InnerException??e).GetType().Name+": "+(e.InnerException??e).Message; }
    string miss=f.MissingParts; string ms=mouth.sprite==null?"null":mouth.sprite.name;
    bool ok=err=="" && miss==expectMissing && ms=="closed";
    if(!ok) fails++;
    Console.WriteLine((ok?"合格 ":"不合格 ")+label+" | 例外="+(err==""?"なし":err)+" | 未設定="+(miss==""?"なし":miss)+" | 口(お→無いので閉じ)="+ms);
  }
  public static int Main(){
    string E2="["+Eye("L",20)+","+Eye("R",18)+"]", B2="["+Brow(12)+","+Brow(14)+"]";
    Run("全部そろう", "{\"eyes\":"+E2+",\"brows\":"+B2+"}", "");
    Run("目と眉が空(萃香と同じ)", "{\"eyes\":[],\"brows\":[]}", "目_L・目_R・眉_L・眉_R");
    Run("eyes・brows が無い", "{}", "目_L・目_R・眉_L・眉_R");
    Run("目は null", "{\"eyes\":null,\"brows\":"+B2+"}", "目_L・目_R");
    Run("眉が空", "{\"eyes\":"+E2+",\"brows\":[]}", "眉_L・眉_R");
    Run("右目だけ欠ける", "{\"eyes\":["+Eye("L",20)+"],\"brows\":"+B2+"}", "目_R");
    Run("左眉が空要素", "{\"eyes\":"+E2+",\"brows\":[{},"+Brow(14)+"]}", "眉_L");
    Run("右目の up が短い", "{\"eyes\":["+Eye("L",20)+",{\"w\":18,\"h\":10,\"up\":[1,2],\"lo\":[3,4]}],\"brows\":"+B2+"}", "目_R");
    Run("左目が null 要素", "{\"eyes\":[null,"+Eye("R",18)+"],\"brows\":"+B2+"}", "目_L");
    Console.WriteLine(fails==0?"すべて合格":"不合格 "+fails+" 件");
    return fails;
  }
}
