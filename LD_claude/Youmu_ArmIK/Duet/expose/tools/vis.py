import sys; sys.path.insert(0,'/root/work/youmu/expose')
from expose import *
from scipy import ndimage
def panel(npz,pad=40,scale=1.):
    Z=np.load(npz); rest=Z['rest']; cnt=Z['cnt']; below=Z['below']; torso=Z['torso']
    c=classify(rest,cnt,int(Z['n']),below,torso)
    ys,xs=np.nonzero(rest); y0,y1,x0,x1=max(ys.min()-pad,0),ys.max()+pad,max(xs.min()-pad,0),xs.max()+pad
    bg=np.zeros(below.shape,np.uint8); bg[...]=(226,232,238,255)
    im=Image.fromarray(bg); im.alpha_composite(Image.fromarray(below))
    A=np.array(im).astype(float)
    # 新しく見える所(絵がある): 緑の網、穴: 赤
    for m,col in ((c['drawn'],(0,200,0)),(c['hole'],(255,0,0))):
        A[m,:3]=A[m,:3]*.55+np.array(col)*.45
    edge=rest^ndimage.binary_erosion(rest,iterations=2)
    A[edge,:3]=(40,80,255)
    return Image.fromarray(A.astype(np.uint8)).crop((x0,y0,x1,y1)),c
if __name__=='__main__':
    for s in sys.argv[1:]:
        im,c=panel(f'/root/work/youmu/expose/{s}.npz'); im.convert('RGB').save(f'/tmp/vis_{s}.png'); print(s,im.size)
