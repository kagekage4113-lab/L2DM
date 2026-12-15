# Unity 用: 部品を C1 の大きさに直して書き出し、arm_layout.json を作る
import sys, json; sys.path.insert(0,'/root/work/mokou')
from rig import *
for n in IMG: IMG[n]=Image.open(f'/root/work/mokou/parts/{n}_c.png')
OUT=sys.argv[1]
a=Arm(); order={'body':0,'hand':1,'fore':2,'upper':3}
parts=[]
for n in ['body','upper','fore','hand']:
    c=Image.new('RGBA',(W,H),(0,0,0,0)); draw(c,n,base_aff(n))
    bb=c.getbbox(); x0,y0,x1,y1=bb[0]-2,bb[1]-2,bb[2]+2,bb[3]+2
    c.crop((x0,y0,x1,y1)).save(f'{OUT}/{n}.png')
    parts.append({'name':n,'file':n+'.png','x':x0,'y':y0,'w':x1-x0,'h':y1-y0,'order':order[n]})
lay={'name':'Mokou','width':W,'height':H,'pixelsPerUnit':100.0,'centerX':864.0,'parts':parts,
     'shoulder':{'x':float(a.S[0]),'y':float(a.S[1])},'elbow':{'x':float(a.E[0]),'y':float(a.E[1])},'wrist':{'x':float(a.W[0]),'y':float(a.W[1])},'mirror':True}
json.dump(lay,open(f'{OUT}/arm_layout.json','w',encoding='utf8'),ensure_ascii=False,indent=1)
print(json.dumps(parts))
