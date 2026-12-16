import sys, math, numpy as np
sys.path.insert(0,'/root/work/mokou/mesh'); sys.path.insert(0,'/root/work/mokou')
from meshrig import *
CX=864.0
def body_canvas(bg=(0,255,0)):
    c=Image.new('RGBA',(W,H),bg+(255,)); rig.draw(c,'body',rig.base_aff('body'))
    a=np.asarray(c).astype(np.float32)/255.; a[...,:3]*=a[...,3:4]; return a
def to_img(cv,crop=None):
    a=cv.copy(); al=np.maximum(a[...,3:4],1e-6); a[...,:3]=a[...,:3]/al
    im=Image.fromarray((np.clip(a,0,1)*255+.5).astype(np.uint8)).convert('RGB')
    return im.crop(crop) if crop else im
def draw_arm(cv,m,P,mirror=False):
    raster(cv,m.tex*np.concatenate([m.tex[...,3:4]]*3+[np.ones_like(m.tex[...,3:4])],-1),P,m.UV,m.T,CX if mirror else None)
