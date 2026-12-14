using System; using System.Collections.Generic; using System.Reflection; using System.Globalization;
public static class MiniJson {
  public static object Parse(string s){ int i=0; var v=Val(s,ref i); return v; }
  static void Ws(string s,ref int i){ while(i<s.Length&&char.IsWhiteSpace(s[i])) i++; }
  static object Val(string s,ref int i){ Ws(s,ref i); char c=s[i];
    if(c=='{'){ i++; var d=new Dictionary<string,object>(); Ws(s,ref i); if(s[i]=='}'){i++;return d;} while(true){ Ws(s,ref i); var k=(string)Val(s,ref i); Ws(s,ref i); i++; d[k]=Val(s,ref i); Ws(s,ref i); if(s[i]==','){i++;continue;} i++; return d; } }
    if(c=='['){ i++; var l=new List<object>(); Ws(s,ref i); if(s[i]==']'){i++;return l;} while(true){ l.Add(Val(s,ref i)); Ws(s,ref i); if(s[i]==','){i++;continue;} i++; return l; } }
    if(c=='"'){ i++; var sb=new System.Text.StringBuilder(); while(s[i]!='"'){ if(s[i]=='\\'){ i++; char e=s[i]; if(e=='u'){ sb.Append((char)Convert.ToInt32(s.Substring(i+1,4),16)); i+=4; } else sb.Append(e=='n'?'\n':e=='t'?'\t':e); } else sb.Append(s[i]); i++; } i++; return sb.ToString(); }
    if(s.Substring(i).StartsWith("null")){i+=4;return null;} if(s.Substring(i).StartsWith("true")){i+=4;return true;} if(s.Substring(i).StartsWith("false")){i+=5;return false;}
    int st=i; while(i<s.Length&&"+-0123456789.eE".IndexOf(s[i])>=0) i++; return double.Parse(s.Substring(st,i-st),CultureInfo.InvariantCulture); }
  public static object To(Type t, object v){
    if(t==typeof(int)) return v is double? (int)(double)v : 0; if(t==typeof(float)) return v is double? (float)(double)v : 0f; if(t==typeof(string)) return v as string;
    if(t.IsArray){ var et=t.GetElementType(); var l=v as List<object>; if(l==null) return Array.CreateInstance(et,0); var a=Array.CreateInstance(et,l.Count); for(int k=0;k<l.Count;k++) a.SetValue(To(et,l[k]??new Dictionary<string,object>()),k); return a; }
    var o=Activator.CreateInstance(t,true); var d=v as Dictionary<string,object>; if(d==null) return o;
    foreach(var f in t.GetFields(BindingFlags.Public|BindingFlags.Instance)) if(d.ContainsKey(f.Name)) f.SetValue(o,To(f.FieldType,d[f.Name]));
    return o; }
}
