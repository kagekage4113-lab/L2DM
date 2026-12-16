# 手を分けた腕で、いつもの8姿勢と、手首を返した時の袖口の拡大を描く
import sys; sys.path.insert(0,'/root/work/mokou/mesh')
from hands import *
from PIL import ImageDraw, ImageFont
F=ImageFont.truetype('/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf',20)
def make():
    m=MeshArm(order=('fore','upper'),wrist_bend=False); return m,HandSet()
def run(m,hs,TL,TR,n=240):
    L=Rigged(m,hs); R=Rigged(m,hs)
    for a in (L,R): a.rule.prev=a.rule.name
    solve_pair(L,R,np.asarray(TL,float),np.asarray(TR if TR is not None else m.Wr,float),n)
    return L,R
if __name__=='__main__':
    m,hs=make(); S=m.S; Lr=np.linalg.norm(m.E-m.S)+np.linalg.norm(m.Wr-m.E)
    cases=[('基準姿勢',m.Wr,None),('腕を横に開く',S+np.array([-1.05*Lr,20]),None),
       ('肘を約90度',S+np.hypot(np.linalg.norm(m.E-m.S),np.linalg.norm(m.Wr-m.E))*np.array([math.sin(math.radians(35)),math.cos(math.radians(35))]),None),
       ('胸元に手を寄せる',np.array([840,800.]),None),('頭の上へ引く',S+np.array([-0.35*Lr,-0.9*Lr]),None),
       ('腕組み',np.array([930,880.]),np.array([940,935.])),('左下へ引く',S+np.array([-0.55*Lr,0.55*Lr]),None),('胴の向こうへ引く',S+np.array([0.95*Lr,0.25*Lr]),None)]
    tiles=[]; rows=[]
    for name,TL,TR in cases:
        L,R=run(m,hs,TL,TR)
        cv=body_canvas(); R.draw(cv,True); L.draw(cv,False); im=to_img(cv,(130,250,1600,1450))
        row=dict(name=name,hand_L=L.rule.name,turn_L=round(math.degrees(L.rule.th),1),hand_R=R.rule.name,turn_R=round(math.degrees(R.rule.th),1)); rows.append(row); print(row)
        d=ImageDraw.Draw(im); d.rectangle((0,0,im.width,58),fill=(0,0,0)); d.text((8,4),name,font=F,fill=(255,255,255))
        d.text((8,30),f"左の手 {L.rule.name} 手首 {row['turn_L']}°  右の手 {R.rule.name} 手首 {row['turn_R']}°",font=F,fill=(255,255,0))
        tiles.append(im.resize((im.width//3,im.height//3),Image.LANCZOS))
    tw,th_=tiles[0].size; sheet=Image.new('RGB',(tw*4,th_*2))
    for i,t in enumerate(tiles): sheet.paste(t,((i%4)*tw,(i//4)*th_))
    sheet.save('hand_poses.png'); json.dump(rows,open('hand_poses.json','w'),ensure_ascii=False,indent=1)
    # 手首を返した時の袖口(基準姿勢で -70, 0, +70 度)
    zs=[]
    for th in (-20,0,35):
        A=Rigged(m,hs)
        for nm in ('original','rest'):
            A.rule.name=nm; A.rule.mix=1; A.rule.th=math.radians(th)
            cv=body_canvas((40,40,60)); A.draw(cv,False); im=to_img(cv,(430,1060,700,1400))
            d=ImageDraw.Draw(im); d.text((6,4),f'{nm} {th}°',font=F,fill=(255,255,0)); zs.append(im)
    z=Image.new('RGB',(270*6,340))
    for i,t in enumerate(zs): z.paste(t,(i*270,0))
    z.save('hand_turn_zoom.png')
