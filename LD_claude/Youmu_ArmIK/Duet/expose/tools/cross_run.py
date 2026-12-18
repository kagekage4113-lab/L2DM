import sys,json; sys.path.insert(0,'/root/work/youmu/expose'); sys.path.insert(0,'/root/work/youmu/reach'); from cross import *
import reach
from PIL import ImageFont
F=ImageFont.truetype('/usr/share/fonts/truetype/fonts-japanese-gothic.ttf',22) if os.path.exists('/usr/share/fonts/truetype/fonts-japanese-gothic.ttf') else ImageFont.load_default()
D='/root/work/youmu/wt/unity_test/Assets/LD/Youmu04/Arms/'
def yarm(s):
    L=json.load(open(D+s+'/arm_layout.json')); h=[x for x in L['hands'] if x['name']=='original'][0]; return Arm(s,D+s+'/original.png',(h['x'],h['y']))
yb=reach.layer(0,124).convert('RGBA'); yL,yR=yarm('L'),yarm('R')
MD='/root/work/youmu/wt/unity_test/Assets/OpenekoLD/ArmIK/Mokou/'; ML=json.load(open(MD+'arm_layout.json')); h=[x for x in ML['hands'] if x['name']=='original'][0]
mA=Arm('M',MD+'hands/original.png',(h['x'],h['y']))
mb=Image.new('RGBA',(ML['width'],ML['height'])); bp=[p for p in ML['parts'] if p['name']=='body'][0]; mb.alpha_composite(Image.open(MD+bp['file']).convert('RGBA'),(bp['x'],bp['y']))
panels=[]
for name,body,aL,aR,kL,kR in (('妖夢',yb,yL,yR,.531,.516),('妹紅',mb,mA,mA,.609,.609)):
    for (u,p) in ((-40,120),(-40,135),(-30,105)):
        kk=lambda k: 1-(1-k)*min(max(-u/20,0),1)
        c=body.copy(); back=one(aR,u,p,kk(kR)).transpose(Image.FLIP_LEFT_RIGHT); front=one(aL,u,p,kk(kL))
        if body.size!=back.size: back=back.crop((0,0)+body.size)
        c.alpha_composite(back); c.alpha_composite(front.crop((0,0)+body.size))
        bg=Image.new('RGBA',c.size,(205,225,245,255)); bg.alpha_composite(c)
        cx=body.size[0]//2; panels.append((f'{name} 肩{u} 肘{p}',bg.crop((cx-420,420,cx+420,1220))))
W=3*840+40; out=Image.new('RGB',(W,2*(800+36)),'white'); d=ImageDraw.Draw(out)
for i,(t,im) in enumerate(panels):
    x=(i%3)*860; y=(i//3)*836; out.paste(im.convert('RGB'),(x,y+36)); d.text((x+4,y+4),t,fill='black',font=F)
out.save('/tmp/vis_cross.png'); print(out.size)
