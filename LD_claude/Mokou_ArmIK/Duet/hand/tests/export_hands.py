# Unity 用: 手を分けた腕の絵を書き出す。
#   arm_sleeve.png: 上腕と前腕だけを基準姿勢で重ねた1枚(網目の腕の絵)
#   hands/<名前>.png: 差分の手(キャラの手に位置・大きさ・色をそろえた物)と、キャラの元の手(original)
#   arm_layout.json に armTexture・armTopLeft・hands・handNormal・handCrossed を書く
#   使い方: python3 export_hands.py <arm_layout.json のあるフォルダ>
import sys, os, json, shutil, numpy as np; sys.path.insert(0,'/root/work/mokou/mesh')
from meshrig import MeshArm
from PIL import Image
D=sys.argv[1]; HD='/root/work/mokou/hand/out/c1'
m=MeshArm(order=('fore','upper'),wrist_bend=False)
Image.fromarray(np.clip(np.round(m.tex*255),0,255).astype(np.uint8),'RGBA').save(f'{D}/arm_sleeve.png')
info=json.load(open(f'{HD}/hands_c1.json')); os.makedirs(f'{D}/hands',exist_ok=True); hands=[]
for n in ['original','rest','default','open','fist','point','present','think']:
    shutil.copyfile(f'{HD}/hand_{n}.png',f'{D}/hands/{n}.png')
    v=info[n]; hands.append(dict(name=n,file=f'hands/{n}.png',x=v['top_left'][0],y=v['top_left'][1],w=v['size'][0],h=v['size'][1]))
lay=json.load(open(f'{D}/arm_layout.json',encoding='utf8'))
lay.update({'mesh':True,'armTexture':'arm_sleeve.png','armTopLeft':{'x':float(m.org[0]),'y':float(m.org[1])},
            'hands':hands,'handNormal':'original','handCrossed':'rest'})
json.dump(lay,open(f'{D}/arm_layout.json','w',encoding='utf8'),ensure_ascii=False,indent=1)
print('arm_sleeve.png',m.tex.shape[1],'x',m.tex.shape[0],'左上',m.org,'網目',len(m.V0),'頂点',len(m.T),'三角形','手',len(hands),'枚')
