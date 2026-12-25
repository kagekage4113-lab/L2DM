#!/bin/sh
# 腕IK(LDArmIK・LDArmIKSetup)を Unity の無い所で確かめる(mono の mcs が要る)。
#   1) 仮の Unity の型で組み立てる(型・名前の誤りが無いか)。本物の Unity で組み立てた確認ではない。
#   2) IK の計算を本物の足し算・三角関数で動かし、Python の答え(引数で渡した py.txt)と比べる: sh armik_check.sh <in.txt> <py.txt> [<alpha.bin> <mesh_py.txt>]
#      in.txt と py.txt は LD_claude/Mokou_ArmIK/Duet/mesh/tests/ref_cs.py が作る(ik_in.txt・ik_py.txt)。
#   3) 腕の網目(LDArmMeshMath)を同じ絵から作り、重み・動かした頂点を Python と比べる(3つ目・4つ目の引数があれば)。
#   4) 手の入れ替えと手首の返し(LDHandMath)を Python と比べる(5つ目・6つ目の引数 hand_in.txt・hand_py.txt があれば)。
#   肘の補正(LDElbowProfile・LDArmDetail)の計算は elbow_check.sh で確かめる。
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
U="$HERE/../../unity"
W=$(mktemp -d)
for f in fake_unity_types fake_openeko_types fake_unity_editor armik_extra; do cp "$HERE/$f.cs.txt" "$W/$f.cs"; done
# 共通の仮の型に、腕IKで使う項目だけを足す(元のファイルは変えない)
sed -i 's/public bool Contains(Vector3 p){return false;} }/public bool Contains(Vector3 p){return false;} public void Expand(float a){} }/' "$W/fake_unity_types.cs"
sed -i 's/public class Camera : Behaviour {/public class Camera : Behaviour { public Color backgroundColor;/' "$W/fake_unity_types.cs"
sed -i 's/public void Apply(){} public void Apply(bool a,bool b){}/public void Apply(){} public void Apply(bool a){} public void Apply(bool a,bool b){}/' "$W/fake_unity_types.cs"
sed -i 's/public RequireComponent(Type t){}/public RequireComponent(Type t){} public RequireComponent(Type t, Type u){}/' "$W/fake_unity_types.cs"
sed -i 's/public class TextureImporter : AssetImporter { public bool isReadable; }/public class TextureImporter : AssetImporter { public bool isReadable, alphaIsTransparency, mipmapEnabled; public TextureImporterType textureType; public SpriteImportMode spriteImportMode; public float spritePixelsPerUnit; public UnityEngine.TextureWrapMode wrapMode; public TextureImporterNPOTScale npotScale; public TextureImporterCompression textureCompression; }/' "$W/fake_unity_editor.cs"
sed -i 's/public static bool IsValidFolder(string s){return true;}/public static bool IsValidFolder(string s){return true;} public static void CreateAsset(UnityEngine.Object o, string p){}/' "$W/fake_unity_editor.cs"
sed -i 's/public static UnityEngine.SceneManagement.Scene GetActiveScene()/public static UnityEngine.SceneManagement.Scene NewScene(NewSceneSetup a, NewSceneMode b){return default(UnityEngine.SceneManagement.Scene);} public static bool SaveScene(UnityEngine.SceneManagement.Scene s, string p){return true;} public static UnityEngine.SceneManagement.Scene GetActiveScene()/' "$W/fake_unity_editor.cs"
sed -i 's/public static Sprite Create(Texture2D t, Rect r, Vector2 p, float ppu){return null;}/public static Sprite Create(Texture2D t, Rect r, Vector2 p, float ppu){return null;} public static Sprite Create(Texture2D t, Rect r, Vector2 p, float ppu, uint e, SpriteMeshType m){return null;} } public enum SpriteMeshType { FullRect, Tight } public class SpriteDummyX {/' "$W/fake_unity_types.cs"
sed -i 's/public void SetPixels32(Color32\[\] c){}/public void SetPixels32(Color32[] c){} public void ReadPixels(Rect r,int x,int y){}/' "$W/fake_unity_types.cs"
echo "== 1) 組み立て(仮の Unity の型)"
mcs -target:library -nowarn:0169,0649,0414,0219,0109 -out:"$W/u.dll" "$W/fake_unity_types.cs"
mcs -target:library -nowarn:0169,0649,0414,0219,0109 -r:"$W/u.dll" -out:"$W/rt.dll" "$W/fake_openeko_types.cs" \
  "$U/Scripts/LDLabel.cs" "$U/Scripts/LDArmIK.cs" "$U/Scripts/LDArmMeshMath.cs" "$U/Scripts/LDArmMesh.cs" \
  "$U/Scripts/LDElbowProfile.cs" "$U/Scripts/LDArmDetail.cs" "$U/Scripts/LDArmHinge.cs" "$U/Scripts/LDRigHinge.cs" "$U/Scripts/LDRigSeam.cs" "$U/Scripts/LDRigMeshTools.cs" "$U/Scripts/LDRigBones.cs" "$U/Scripts/LDRigChain.cs" "$U/Scripts/LDRigPartMesh.cs" "$U/Scripts/LDHandMath.cs" "$U/Scripts/LDHandSwitch.cs" "$U/Scripts/LDArmOverlapMath.cs" "$U/Scripts/LDArmOverlap.cs" "$W/armik_extra.cs"
mcs -target:library -nowarn:0169,0649,0414,0219,0109 -r:"$W/u.dll" -r:"$W/rt.dll" -out:"$W/e.dll" "$W/fake_unity_editor.cs" "$U/Editor/LDArmIKSetup.cs"
echo "   通った"
if [ -n "$2" ]; then
  echo "== 2) IK の計算を動かして Python と比べる"
  cp "$HERE/armik_run.cs.txt" "$W/armik_run.cs"
  mcs -nowarn:0169,0649,0414,0219 -out:"$W/r.exe" "$W/armik_run.cs" "$U/Scripts/LDArmIK.cs" "$U/Scripts/LDLabel.cs"
  LANG=C.UTF-8 mono "$W/r.exe" "$1" "$W/cs.txt"
  python3 - "$2" "$W/cs.txt" <<'PY'
import sys, numpy as np
P=open(sys.argv[1]).read().split('\n'); C=open(sys.argv[2]).read().split('\n')
k=-1; res={}
for p,c in zip(P,C):
    if p=='reset': k+=1; res[k]=[0,0,0]; continue
    if not p: continue
    a=np.array(p.split(),float); b=np.array(c.split(),float)
    res[k][0]=max(res[k][0],np.abs(a[:4]-b[:4]).max()); res[k][1]=max(res[k][1],abs(a[4]-b[4])); res[k][2]+=1
bad=0
for k,(e,f,n) in res.items():
    print(f'   動き{k+1}({n}フレーム): 肘・手首の位置の差 最大 {e:.4f}px、肘の曲げの差 最大 {f:.4f}度'); bad+=(e>0.05)+(f>0.05)
print('   合格(位置の差 0.05px 以内、曲げの差 0.05 度以内)' if bad==0 else '   不合格'); sys.exit(1 if bad else 0)
PY
fi
if [ -n "$4" ]; then
  echo "== 3) 腕の網目を作って動かし、Python と比べる"
  cp "$HERE/armmesh_run.cs.txt" "$W/armmesh_run.cs"
  mcs -nowarn:0169,0649,0414,0219 -out:"$W/m.exe" "$W/armmesh_run.cs" "$U/Scripts/LDArmMeshMath.cs"
  LANG=C.UTF-8 mono "$W/m.exe" "$3" "$4" "$W/mesh_cs.txt"
  python3 "$HERE/armmesh_compare.py" "$4" "$W/mesh_cs.txt"
fi
if [ -n "$6" ]; then
  echo "== 4) 手の入れ替えと手首の返しを Python と比べる"
  cp "$HERE/handmath_run.cs.txt" "$W/handmath_run.cs"
  mcs -nowarn:0169,0649,0414,0219 -out:"$W/h.exe" "$W/handmath_run.cs" "$U/Scripts/LDHandMath.cs"
  LANG=C.UTF-8 mono "$W/h.exe" "$5" "$W/hand_cs.txt"
  python3 - "$6" "$W/hand_cs.txt" <<'PY'
import sys, numpy as np
P=[l.split() for l in open(sys.argv[1]).read().strip().split('\n')]; C=[l.split() for l in open(sys.argv[2]).read().strip().split('\n')]
nb=0; dq=0; dt=0; df=0
for p,c in zip(P,C):
    nb+=(p[0]!=c[0])+(p[5]!=c[5]); a=np.array(p[1:5],float); b=np.array(c[1:5],float)
    dq=max(dq,np.abs(a[:2]-b[:2]).max()); dt=max(dt,abs(a[2]-b[2])); df=max(df,abs(a[3]-b[3]))
print(f'   {len(P)} 通り: 組んでいるか・中心線を越えたかの食い違い {nb}、近い点の差 最大 {dq:.4f}px、手首の返しの差 最大 {np.degrees(dt):.4f}度、追いつきの差 最大 {np.degrees(df):.4f}度')
ok=nb==0 and dq<0.05 and np.degrees(dt)<0.05 and np.degrees(df)<0.05
print('   合格' if ok else '   不合格'); sys.exit(0 if ok else 1)
PY
fi
