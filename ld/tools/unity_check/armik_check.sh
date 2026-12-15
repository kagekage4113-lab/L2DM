#!/bin/sh
# 腕IK(LDArmIK・LDArmIKSetup)を Unity の無い所で確かめる(mono の mcs が要る)。
#   1) 仮の Unity の型で組み立てる(型・名前の誤りが無いか)。本物の Unity で組み立てた確認ではない。
#   2) IK の計算を本物の足し算・三角関数で動かし、Python の答え(引数で渡した py.txt)と比べる: sh armik_check.sh <in.txt> <py.txt>
#      in.txt と py.txt は LD_claude/Mokou_ArmIK/Duet/tests/armik_ref.py が作る。
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
U="$HERE/../../unity"
W=$(mktemp -d)
for f in fake_unity_types fake_openeko_types fake_unity_editor armik_extra; do cp "$HERE/$f.cs.txt" "$W/$f.cs"; done
# 共通の仮の型に、腕IKで使う項目だけを足す(元のファイルは変えない)
sed -i 's/public bool Contains(Vector3 p){return false;} }/public bool Contains(Vector3 p){return false;} public void Expand(float a){} }/' "$W/fake_unity_types.cs"
sed -i 's/public class Camera : Behaviour {/public class Camera : Behaviour { public Color backgroundColor;/' "$W/fake_unity_types.cs"
sed -i 's/public class TextureImporter : AssetImporter { public bool isReadable; }/public class TextureImporter : AssetImporter { public bool isReadable, alphaIsTransparency, mipmapEnabled; public TextureImporterType textureType; public SpriteImportMode spriteImportMode; public float spritePixelsPerUnit; }/' "$W/fake_unity_editor.cs"
sed -i 's/public static UnityEngine.SceneManagement.Scene GetActiveScene()/public static UnityEngine.SceneManagement.Scene NewScene(NewSceneSetup a, NewSceneMode b){return default(UnityEngine.SceneManagement.Scene);} public static bool SaveScene(UnityEngine.SceneManagement.Scene s, string p){return true;} public static UnityEngine.SceneManagement.Scene GetActiveScene()/' "$W/fake_unity_editor.cs"
echo "== 1) 組み立て(仮の Unity の型)"
mcs -target:library -nowarn:0169,0649,0414,0219,0109 -out:"$W/u.dll" "$W/fake_unity_types.cs"
mcs -target:library -nowarn:0169,0649,0414,0219,0109 -r:"$W/u.dll" -out:"$W/rt.dll" "$W/fake_openeko_types.cs" \
  "$U/Scripts/LDLabel.cs" "$U/Scripts/LDArmIK.cs" "$W/armik_extra.cs"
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
    res[k][0]=max(res[k][0],np.abs(a[:4]-b[:4]).max()); res[k][1]+=a[4]!=b[4]; res[k][2]+=1
bad=0
for k,(e,f,n) in res.items():
    print(f'   動き{k+1}({n}フレーム): 肘・手首の位置の差 最大 {e:.4f}、肘の向きが違うフレーム {int(f)}'); bad+=(e>0.05)+(f>0)
print('   合格(差 0.05 以内、肘の向きは全フレーム同じ)' if bad==0 else '   不合格'); sys.exit(1 if bad else 0)
PY
fi
