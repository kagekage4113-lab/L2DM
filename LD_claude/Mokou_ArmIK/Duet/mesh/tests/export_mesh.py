# Unity 用: 網目の腕の絵 arm.png(上腕・前腕・手を基準姿勢で重ねた 1 枚)を書き出し、arm_layout.json に網目の項目を足す。
#   使い方: python3 export_mesh.py <arm_layout.json のあるフォルダ>
import sys, json, math, numpy as np; sys.path.insert(0,'/root/work/mokou/mesh')
from meshrig import MeshArm
from PIL import Image
D=sys.argv[1]; m=MeshArm()
Image.fromarray(np.clip(np.round(m.tex*255),0,255).astype(np.uint8),'RGBA').save(f'{D}/arm.png')
lay=json.load(open(f'{D}/arm_layout.json',encoding='utf8'))
hc=m.Wr+100*np.array([math.cos(m.jw.ac),math.sin(m.jw.ac)])   # 手の向き(手首から手の絵の重心へ)
# 手の絵の重心そのもの(つかむ所)
import rig
hm=np.asarray(rig.IMG['hand'])[...,3]>128; yy,xx=np.nonzero(hm); M=rig.base_aff('hand')
c=np.array([M[0,0]*xx.mean()+M[0,2], M[1,1]*yy.mean()+M[1,2]])
lay.update({'mesh':True,'armTexture':'arm.png','armTopLeft':{'x':float(m.org[0]),'y':float(m.org[1])},
            'handCenter':{'x':round(float(c[0]),2),'y':round(float(c[1]),2)}})
json.dump(lay,open(f'{D}/arm_layout.json','w',encoding='utf8'),ensure_ascii=False,indent=1)
print('arm.png',m.tex.shape[1],'x',m.tex.shape[0],'左上',m.org,'手の中心',c.round(1),'手の向き',np.degrees(m.jw.ac).round(1))
