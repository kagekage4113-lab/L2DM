import sys; sys.path.insert(0,'/root/work/mokou/mesh')
from cross import *
def wire(im,P,T,org,col=(0,0,255),mir=False,every=1):
    d=ImageDraw.Draw(im)
    for t in T[::every]:
        p=P[t].copy()
        if mir: p[:,0]=2*CX-p[:,0]
        p-=org
        d.line([tuple(p[0]),tuple(p[1]),tuple(p[2]),tuple(p[0])],fill=col,width=1)
    return im
def elbow_views(m,kL,kR,front='L',box=None,scale=2):
    im,PL,PR=render_pair(m,kL,kR,front=front,crop=None,marks=False)
    S,e,w=kL.joints()
    box=box or (int(e[0])-110,int(e[1])-120,int(e[0])+130,int(e[1])+110)
    a=im.crop(box).resize(((box[2]-box[0])*scale,(box[3]-box[1])*scale),Image.LANCZOS)
    b=im.crop(box)
    wire(b,PL,m.T,np.array(box[:2],float),every=1)
    b=b.resize(a.size,Image.NEAREST)
    c=Image.new('RGB',(a.width*2+10,a.height),(30,30,30)); c.paste(a,(0,0)); c.paste(b,(a.width+10,0)); return c
if __name__=='__main__':
    m=MeshArm()
    kL=pose(m,np.array((930,880.))); kR=pose(m,np.array((940,935.)))
    elbow_views(m,kL,kR).save('elbow_zoom.png')
    S,e,w=kL.joints()
    elbow_views(m,kL,kR,box=(560,600,800,800)).save('shoulder_zoom.png')
