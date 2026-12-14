"""Usage: python test_eye_HD.py C:/path/to/L2DM/ld"""
import cv2,numpy as np,sys
from PIL import Image
sys.path.insert(0,sys.argv[1])
from types import SimpleNamespace as NS
import ldfive as C,ldfoursheet as S,ldeye4 as E
import ldfour as F, tempfile
rng=np.random.default_rng(410)
cv2.setNumThreads(1)
# Registration with an offset, identity, unrelated, and uniform art.
src=np.full((400,300,3),[0,255,0],np.uint8)
for i in range(70):
 x,y=rng.integers([22,22],[275,375]);cv2.circle(src,(int(x),int(y)),int(rng.integers(4,16)),tuple(int(v) for v in rng.integers(10,170,3)),-1)
def ref(a):return NS(rgba=np.dstack([a/255.,a[...,1]<250]).astype('f'))
target=cv2.warpAffine(src,np.float32([[.73,0,18],[0,.73,30]]),(300,400),borderValue=(0,255,0))
a=C._align_large_column(Image.fromarray(src),ref(target));assert a and abs(a[1]['倍率']-.73)<.01
assert C._align_large_column(Image.fromarray(src),ref(src)) is None
assert C._align_large_column(Image.fromarray(src),ref(rng.integers(0,255,src.shape,dtype='uint8'))) is None
assert C._align_large_column(Image.new('RGB',(300,400),'lime'),ref(target)) is None
assert C._align_large_column(Image.new('RGB',(1,1)),ref(target)) is None
print('C2: known transform, aligned, unrelated, blank, tiny OK')
rgb=rng.random((90,110,3),dtype=np.float32)
t=NS(H=90,W=110,rgb=rgb,rgba=np.dstack([rgb,np.ones((90,110),'f')]))
im=np.zeros((90,110,4),'f')
im[25:55,44:74]=t.rgba[25:55,39:69]
out,rec=S._refine(t,im,110,1.)
assert rec['微調整']=='動かした' and rec['移動']==[-5,0],rec
im[25:55,44:74,:3]=rng.random((30,30,3))
out,rec=S._refine(t,im,110,1.)
assert np.array_equal(out,im),rec
print('F4: recover shifted / reject unrelated OK')
for w in [14,34,62,114]:
 x=np.arange(w); a=np.linspace(-1,1,w); top=5+8*a*a;bot=15+14*(1-a*a)
 for spike in [-1,0,1]:
  y=top.copy();y[w//3]+=spike*8
  ir=np.zeros((34,w));ir[7:24,w//3:2*w//3]=1.
  up,lo=E._fit_base(x,y,bot,bot,None,ir,w,{},'blend')
  assert np.isfinite(up+lo).all() and (lo>=up).all() and np.mean(lo>up)>.85
print('12 contours: finite, ordered, open OK')
a=np.zeros((48,100,4),'f')
a[9:40,5:90,3]=1
assert E._continuous_lid(a)
a[18:40,45,3]=0
assert not E._continuous_lid(a)
print('Contour spike rejection OK')
