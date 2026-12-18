using System;
class T{ static void Main(){
  var rnd=new Random(1); float sx=-1f, osx=1f;
  foreach(float m in new[]{0f,.05f}){
    int sw=0; bool was=false; int frames=0;
    for(int k=0;k<600;k++){ // 10秒、手首が中心線の近くをゆっくり行き来し、少し揺れる
      float t=k/60f; float wx=-.3f+.6f*(float)Math.Sin(t*.6)+.03f*(float)(rnd.NextDouble()*2-1);
      bool now=LDHandMath.AcrossKeep(sx,wx,osx,m,was); if(now!=was){sw++;} was=now; frames++; }
    Console.WriteLine($"margin {m}: switches {sw} in {frames} frames");
  }
  // 境目ちょうど: 余裕0と同じか
  int diff=0; for(int i=0;i<2001;i++){ float wx=-1f+i*.001f; if(LDHandMath.AcrossKeep(sx,wx,osx,0f,false)!=LDHandMath.Across(sx,wx,osx)) diff++; if(LDHandMath.AcrossKeep(osx,-wx,sx,0f,true)!=LDHandMath.Across(osx,-wx,sx)) diff++; }
  Console.WriteLine("margin 0 vs Across diff "+diff);
  // 反対の腕(向きが逆)でも同じ幅で効くか
  Console.WriteLine($"右の腕: 越えて {LDHandMath.AcrossKeep(1,-.06f,-1,.05f,false)} 少し {LDHandMath.AcrossKeep(1,-.04f,-1,.05f,false)} 戻り {LDHandMath.AcrossKeep(1,.04f,-1,.05f,true)} {LDHandMath.AcrossKeep(1,.06f,-1,.05f,true)}");
}}
