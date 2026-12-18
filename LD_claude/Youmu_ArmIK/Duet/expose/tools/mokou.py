import sys; sys.path.insert(0,'/root/work/youmu/expose')
from expose import *
D='/root/work/youmu/wt/unity_test/Assets/OpenekoLD/ArmIK/Mokou/'; L=json.load(open(D+'arm_layout.json'))
h=[x for x in L['hands'] if x['name']=='original'][0]
arm=Arm('M',D+'hands/original.png',(h['x'],h['y']))
body=Image.new('RGBA',(L['width'],L['height']),(0,0,0,0)); bp=[p for p in L['parts'] if p['name']=='body'][0]
body.alpha_composite(Image.open(D+bp['file']).convert('RGBA'),(bp['x'],bp['y']))
rest,cnt,n=sweep(arm,.609)
for side,b in (('L',body),('R',body.transpose(Image.FLIP_LEFT_RIGHT))):
    bb=np.array(b)[OY:OY+CH,OX:OX+CW]
    np.savez_compressed(f'/root/work/youmu/expose/mokou_{side}.npz',rest=rest,cnt=cnt,n=n,below=bb,torso=bb[...,3]/255.)
    c=classify(rest,cnt,n,bb,bb[...,3]/255.); print(side,n,{k:int(v.sum()) for k,v in c.items()},'rest',int(rest.sum()))
