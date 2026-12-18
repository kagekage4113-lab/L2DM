import sys; sys.path.insert(0,'/root/work/youmu/expose'); from vis_st import *
from PIL import ImageFont
F=ImageFont.truetype('/usr/share/fonts/truetype/fonts-japanese-gothic.ttf',22)
rows=[]
for name,side,npz,bz in (('妖夢 左腕','L','stretch_L.npz','youmu_L.npz'),('妹紅','M','stretch_M.npz','mokou_L.npz')):
    below=np.load(bz)['below']
    h=heat(side,npz,below); r=REST(side)
    sh=onbg(rgba(side,100,r),below); el=onbg(rgba(side,0,135),below)
    j=[float(v) for v in open(f'{CS}/joints_{side}.txt').read().split()]; Sx,Sy,Ex,Ey=j[0]-OX,j[1]-OY,j[2]-OX,j[3]-OY
    a=h.crop((int(Sx-330),int(Sy-140),int(Sx+170),int(Sy+620)))
    b=sh.crop((int(Sx-170),int(Sy-260),int(Sx+330),int(Sy+240)))
    c=el.crop((int(Ex-200),int(Ey-250),int(Ex+200),int(Ey+150)))
    rows.append((name,a,b,c))
W=sum(x.width for x in rows[0][1:])+40; H=sum(max(x.height for x in r[1:])+40 for r in rows)
out=Image.new('RGB',(W,H),'white'); d=ImageDraw.Draw(out); y=0
for name,a,b,c in rows:
    x=0
    for im,t in ((a,name+' 伸びた所(黄1.3倍 橙1.6 赤2 紫=折り返し)'),(b,'肩を外へ100度'),(c,'肘を135度')):
        out.paste(im.convert('RGB'),(x,y+34)); d.text((x+4,y+4),t,fill='black',font=F); x+=im.width+20
    y+=max(i.height for i in (a,b,c))+40
out.save('/tmp/vis_st.png'); print(out.size)
