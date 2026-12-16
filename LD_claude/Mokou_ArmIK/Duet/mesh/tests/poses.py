import sys; sys.path.insert(0,'/root/work/mokou/mesh')
from cross import *
from zoomwire import wire
m=MeshArm()
S=m.S; L=np.linalg.norm(m.E-m.S)+np.linalg.norm(m.Wr-m.E)
cases=[('基準姿勢',m.Wr,None),
       ('腕を横に開く',S+np.array([-1.05*L,20]),None),
       ('肘を約90度',S+np.hypot(np.linalg.norm(m.E-m.S),np.linalg.norm(m.Wr-m.E))*np.array([math.sin(math.radians(35)),math.cos(math.radians(35))]),None),
       ('胸元に手を寄せる',np.array([840,800.]),None),
       ('頭の上へ引く(肩は横まで)',S+np.array([-0.35*L,-0.9*L]),None),
       ('腕組み',np.array([930,880.]),np.array([940,935.])),
       ('左下へ引く(肘は体の側へだけ曲がる)',S+np.array([-0.55*L,0.55*L]),None),
       ('胴の向こうへ引く(肩が止まる)',S+np.array([0.95*L,0.25*L]),None)]
tiles=[]; rows=[]
for name,TL,TR in cases:
    kL=pose(m,np.asarray(TL,float)); kR=pose(m,np.asarray(TR,float)) if TR is not None else LimitedIK(m.S,m.E,m.Wr)
    im,PL,PR=render_pair(m,kL,kR,crop=(130,250,1600,1450))
    S_,e,w=kL.joints(); mt=metrics(m,PL)
    row=dict(name=name,interior=round(kL.interior(),1),flex=round(math.degrees(kL.flex()),1),shoulder=round(math.degrees(kL.tu),1),
             miss=round(float(np.hypot(*(w-np.asarray(TL)))),1),**mt)
    rows.append(row); print(row)
    d=ImageDraw.Draw(im); x,y=TL[0]-130,TL[1]-250; d.line((x-10,y,x+10,y),fill=(255,0,255),width=3); d.line((x,y-10,x,y+10),fill=(255,0,255),width=3)
    d.rectangle((0,0,im.width,58),fill=(0,0,0)); d.text((8,4),name,font=F,fill=(255,255,255))
    d.text((8,30),f"肘の内角 {row['interior']}°  肩 {row['shoulder']}°  目標との差 {row['miss']}px  裏返り {row['flips']}",font=F,fill=(255,255,0))
    tiles.append(im.resize((im.width//3,im.height//3),Image.LANCZOS))
cols=4; tw,th_=tiles[0].size
sheet=Image.new('RGB',(tw*cols,th_*2),(0,0,0))
for i,t in enumerate(tiles): sheet.paste(t,((i%cols)*tw,(i//cols)*th_))
sheet.save('mesh_poses.png'); json.dump(rows,open('mesh_poses.json','w'),ensure_ascii=False,indent=1)
