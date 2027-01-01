#!/usr/bin/env python3
"""review.sh 用: 仮の Unity(u.cs)に、髪の揺れ(OpenekoHair)と布が使う型を足す。  review_curve.py <u.cs> <足す型の .cs>"""
import sys
s = open(sys.argv[1], encoding='utf8').read()


def rep(a, b):
    global s
    assert s.count(a) == 1, (s.count(a), a); s = s.replace(a, b)


rep('namespace Openeko { using UnityEngine; public class LDSwayFollow : MonoBehaviour {} public class LDPoke : MonoBehaviour { public bool on=true; }  }','namespace Openeko { using UnityEngine; public class LDPoke : MonoBehaviour { public bool on=true; } }')
rep('public class LDForearm : UnityEngine.MonoBehaviour {}','')
rep('public Vector3 MultiplyPoint3x4(Vector3 p)=>','public Vector3 MultiplyVector(Vector3 p)=>new Vector3(m00*p.x+m01*p.y+m02*p.z,m10*p.x+m11*p.y+m12*p.z,m20*p.x+m21*p.y+m22*p.z); public Vector3 MultiplyPoint3x4(Vector3 p)=>')
rep('public static Vector2 up=>new Vector2(0,1);','public static Vector2 up=>new Vector2(0,1); public static Vector2 down=>new Vector2(0,-1); public static Vector2 left=>new Vector2(-1,0);')
rep('public static Vector3 down=>new Vector3(0,-1,0);','public static Vector3 down=>new Vector3(0,-1,0); public static Vector3 ClampMagnitude(Vector3 a,float m)=>a.sqrMagnitude>m*m?a*(m/a.magnitude):a;')
rep('public class Transform : Component, IEnumerable { ','public class Transform : Component, IEnumerable { public Vector3 right=>rotation*Vector3.right; public Vector3 up=>rotation*Vector3.up; ')
rep('public class Sprite : Object { ','public class Sprite : Object { public bool packed; public SpritePackingMode packingMode; public Texture2D associatedAlphaSplitTexture; ')
rep('public static float Min(float a,float b)=>a<b?a:b;','public static float Min(float a,float b)=>a<b?a:b; public static float Min(params float[] a){ float m=a[0]; foreach(var x in a) m=Math.Min(m,x); return m; } public static float Max(params float[] a){ float m=a[0]; foreach(var x in a) m=Math.Max(m,x); return m; }')
rep('enum HideFlags { None=0, DontSave=52,','enum HideFlags { None=0, NotEditable=8, DontSave=52,')
rep('public class MeshRenderer : Renderer {}','public class MeshRenderer : Renderer { public Rendering.ShadowCastingMode shadowCastingMode; public bool receiveShadows; public Rendering.LightProbeUsage lightProbeUsage; public Rendering.ReflectionProbeUsage reflectionProbeUsage; }')
rep('namespace UnityEngine.Rendering { ','namespace UnityEngine.Rendering { public enum ShadowCastingMode { Off } public enum LightProbeUsage { Off } public enum ReflectionProbeUsage { Off } ')
rep('public struct Color{ ','public struct Color{ public static bool operator==(Color a,Color b)=>a.r==b.r&&a.g==b.g&&a.b==b.b&&a.a==b.a; public static bool operator!=(Color a,Color b)=>!(a==b); public override bool Equals(object o)=>o is Color&&this==(Color)o; public override int GetHashCode()=>0; ')
rep('if(t==typeof(int)) return v is double?(int)(double)v:0;','if(t==typeof(int)) return v is double?(int)(double)v:0; if(t==typeof(uint)) return v is double?(uint)(double)v:0u; if(t==typeof(long)) return v is double?(long)(double)v:0L;')
open(sys.argv[1], 'w', encoding='utf8').write(s)
open(sys.argv[2], 'w', encoding='utf8').write(r'''using System; using System.Collections.Generic; using System.Linq;
namespace UnityEngine {
 [Serializable] public class KF { public float time,value,inSlope,outSlope; }
 public struct Keyframe { public float time,value,inTangent,outTangent; public Keyframe(float t,float v,float i=0,float o=0){time=t;value=v;inTangent=i;outTangent=o;} }
 [Serializable] public class AnimationCurve { public KF[] m_Curve=new KF[0]; public AnimationCurve(){} public AnimationCurve(params Keyframe[] k){ m_Curve=k.Select(q=>new KF{time=q.time,value=q.value,inSlope=q.inTangent,outSlope=q.outTangent}).ToArray(); }
  public Keyframe[] keys=>m_Curve.Select(q=>new Keyframe(q.time,q.value,q.inSlope,q.outSlope)).ToArray(); public int length=>m_Curve.Length;
  public float Evaluate(float t){ var k=m_Curve; if(k.Length==0) return 0; if(t<=k[0].time) return k[0].value; if(t>=k[k.Length-1].time) return k[k.Length-1].value; int i=0; while(t>k[i+1].time) i++; var a=k[i]; var b=k[i+1]; float d=b.time-a.time,u=(t-a.time)/d,u2=u*u,u3=u2*u; return (2*u3-3*u2+1)*a.value+(u3-2*u2+u)*d*a.outSlope+(-2*u3+3*u2)*b.value+(u3-u2)*d*b.inSlope; } }
}
namespace UnityEngine { public enum SpritePackingMode { Tight, Rectangle } public class AddComponentMenu : Attribute { public AddComponentMenu(string s){} } public static class Gizmos { public static Color color; public static Matrix4x4 matrix; public static void DrawLine(Vector3 a,Vector3 b){} public static void DrawSphere(Vector3 a,float r){} public static void DrawWireSphere(Vector3 a,float r){} public static void DrawCube(Vector3 a,Vector3 r){} } }
''')
