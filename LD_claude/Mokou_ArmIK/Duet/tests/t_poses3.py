import sys; sys.path.insert(0,'/root/work/mokou')
from seq import *
from PIL import ImageDraw, ImageFont
F=lambda n:ImageFont.truetype('/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf',n)
a=Arm(); a.reset(); ts=targets(a); cur=a.W.copy(); open_T=ts[1][1]
box=(80,100,1150,1350); w,h=box[2]-box[0],box[3]-box[1]
shots=[]
for i,(n,T) in enumerate(ts):
    if i==4:   # 胸元から一度横に伸ばし、伸ばしたまま上へ上げてから曲げる
        cur=drag(a,cur,open_T,n=60,hold=20); up=a.S+np.array([-0.6,-0.8])*(a.L1+a.L2)*1.1; cur=drag(a,cur,up,n=60,hold=20)
    if i>0: cur=drag(a,cur,T,n=60,hold=30); r=a.solve(T)
    else: r=True
    e,wr=a.wrist(); shots.append((n,T,r,a.interior(),np.linalg.norm(wr-T),a.cur,e.copy(),wr.copy(),render([a]).convert('RGB')))
    print(n,'%.1f'%a.interior(),a.cur,r)
o=Image.new('RGB',(w*5,h+70)); d=ImageDraw.Draw(o)
for i,(n,T,r,ang,dv,b,e,wr,im) in enumerate(shots):
    im2=im.crop(box); dd=ImageDraw.Draw(im2); tx,ty=T[0]-box[0],T[1]-box[1]
    dd.line([tx-14,ty,tx+14,ty],fill=(0,0,255),width=4); dd.line([tx,ty-14,tx,ty+14],fill=(0,0,255),width=4)
    o.paste(im2,(i*w,70)); d.text((i*w+10,6),n,fill=(255,255,255),font=F(30))
    d.text((i*w+10,42),f'肘の内角 {ang:.0f}°  届く:{"はい" if r else "いいえ(端で止める)"}  手首と目標の差 {dv:.0f}px',fill=(255,255,0),font=F(22))
o.save('/root/work/mokou/poses.png'); o.resize((o.width*2//5,o.height*2//5),Image.LANCZOS).save('/root/work/mokou/poses_small.png')
# 拡大: 肩と肘
Z=Image.new('RGB',(5*300,2*300+60)); dz=ImageDraw.Draw(Z)
S=a.S
for i,(n,T,r,ang,dv,b,e,wr,im) in enumerate(shots):
    for j,(c,lab) in enumerate([(S,'肩'),(e,'肘')]):
        bx=(int(c[0])-110,int(c[1])-110,int(c[0])+110,int(c[1])+110)
        Z.paste(im.crop(bx).resize((300,300),Image.LANCZOS),(i*300,60+j*300))
    dz.text((i*300+6,4),n,fill=(255,255,255),font=F(20)); dz.text((i*300+6,32),'上:肩 下:肘',fill=(255,255,0),font=F(18))
Z.save('/root/work/mokou/zoom.png')
