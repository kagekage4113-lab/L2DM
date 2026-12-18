import sys; sys.path.insert(0,'/root/work/youmu/expose'); sys.path.insert(0,'/root/work/youmu/reach')
from expose import *
import reach
def comp(img):  # 全体の絵(1728x2304) → 解析の窓
    return np.array(img)[OY:OY+CH,OX:OX+CW]
below=reach.layer(0,124)
torso=reach.layer(0,124,skip=('hair_back','hair_back_L','hair_back_R','face_base'))
res={}
for side in 'LR':
    D=f'/root/work/youmu/wt/unity_test/Assets/LD/Youmu04/Arms/{side}/'; L=json.load(open(D+'arm_layout.json'))
    h=[x for x in L['hands'] if x['name']=='original'][0]
    arm=Arm(side,D+'original.png',(h['x'],h['y']))
    b,t=(below,torso) if side=='L' else (below.transpose(Image.FLIP_LEFT_RIGHT),torso.transpose(Image.FLIP_LEFT_RIGHT))
    rest,cnt,n=sweep(arm,.531 if side=='L' else .516)
    np.savez_compressed(f'/root/work/youmu/expose/youmu_{side}.npz',rest=rest,cnt=cnt,n=n,below=comp(b),torso=comp(t)[...,3]/255.)
    c=classify(rest,cnt,n,comp(b),comp(t)[...,3]/255.)
    print(side,n,{k:int(v.sum()) for k,v in c.items()},'rest',int(rest.sum()))
