import numpy as np
from PIL import Image
from scipy import ndimage
def key(path):
    a=np.asarray(Image.open(path).convert('RGB')).astype(np.float32)
    r,g,b=a[...,0],a[...,1],a[...,2]
    gd=g-np.maximum(r,b)          # 緑の強さ
    alpha=np.clip(1-(gd-25)/(90-25),0,1)   # 25以下は不透明、90以上は透明
    # 緑かぶりを取る: g を max(r,b) まで下げる(縁だけ)
    g2=np.where(gd>0, np.maximum(r,b)+np.maximum(0,gd)*0.0, g)
    out=np.dstack([r,np.minimum(g,g2),b,alpha*255]).clip(0,255).astype(np.uint8)
    return out
if __name__=='__main__':
    for n in ['A01','C1']:
        o=key(n+'.jpeg'); Image.fromarray(o).save(f'parts/{n}_key.png')
        m=o[...,3]>128; lab,k=ndimage.label(m); sizes=ndimage.sum(m,lab,range(1,k+1))
        big=[(i+1,int(s)) for i,s in enumerate(sizes) if s>2000]
        sl=ndimage.find_objects(lab); print(n,k,[(i,s,(sl[i-1][1].start,sl[i-1][0].start,sl[i-1][1].stop-sl[i-1][1].start,sl[i-1][0].stop-sl[i-1][0].start)) for i,s in big])
