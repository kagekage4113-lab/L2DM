import sys, json, numpy as np; sys.path.insert(0,'/root/work/mokou')
from PIL import Image
import rig
D=sys.argv[1]; lay=json.load(open(D+'/arm_layout.json'))
W,H,ppu=lay['width'],lay['height'],lay['pixelsPerUnit']
U=lambda x,y: np.array([(x-W*.5)/ppu,(H*.5-y)/ppu])
P={p['name']:p for p in lay['parts']}
cx=lay['centerX']; c=U(cx,0)*np.array([1,0])
L=lambda x,y: U(x,y)-c
S=L(lay['shoulder']['x'],lay['shoulder']['y']); E=L(lay['elbow']['x'],lay['elbow']['y']); Wr=L(lay['wrist']['x'],lay['wrist']['y'])
# 各スプライトの世界での中心(エディターの localPosition を足し上げる、回転なし)
world={'body':U(P['body']['x']+P['body']['w']/2,P['body']['y']+P['body']['h']/2)}
for mir in [1,-1]:
    sl=S; el=E-S; wl=Wr-E
    up=L(P['upper']['x']+P['upper']['w']/2,P['upper']['y']+P['upper']['h']/2)-S
    fo=L(P['fore']['x']+P['fore']['w']/2,P['fore']['y']+P['fore']['h']/2)-E
    ha=L(P['hand']['x']+P['hand']['w']/2,P['hand']['y']+P['hand']['h']/2)-Wr
    sc=np.array([mir,1])
    world[('upper',mir)]=c+sc*(sl+up); world[('fore',mir)]=c+sc*(sl+el+fo); world[('hand',mir)]=c+sc*(sl+el+wl+ha)
can=Image.new('RGBA',(W,H),(0,255,0,255))
def put(n,ctr,mir=1):
    im=Image.open(f'{D}/{P[n]["file"]}')
    if mir<0: im=im.transpose(Image.FLIP_LEFT_RIGHT)
    px=ctr[0]*ppu+W*.5-im.width/2; py=H*.5-ctr[1]*ppu-im.height/2
    can.alpha_composite(im,(int(round(px)),int(round(py))))
put('body',world['body'])
for mir in [1,-1]:
    for n in ['hand','fore','upper']: put(n,world[(n,mir)],mir)
for n in rig.IMG: rig.IMG[n]=Image.open(f'/root/work/mokou/parts/{n}_c.png')
ref=rig.render([rig.Arm()]).convert('RGB')
A=np.asarray(can.convert('RGB')).astype(int); B=np.asarray(ref).astype(int)
# 左の腕と胴体だけで比べる(右側は反転した腕なので C1 とは別物)
d=np.abs(A[:, :864]-B[:, :864]).max(-1)
print('画面左半分: 色の差の最大',d.max(),' 差が8を超える画素',int((d>8).sum()))
can.convert('RGB').save('/root/work/mokou/unity_layout_check.png')
print('右腕の手首(反転)の世界座標 px:', W*.5+world[('hand',-1)][0]*ppu)
