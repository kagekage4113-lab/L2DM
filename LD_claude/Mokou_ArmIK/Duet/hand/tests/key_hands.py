# 手の差分シート(緑背景・4列2段)から手を切り抜く。汎用: シートの格子と名前だけ渡す。
import sys, json, numpy as np
from PIL import Image
from scipy import ndimage as ndi
NAMES=['default','open','fist','point','present','rest','think']
def key_green(rgb):
    r,g,b=[rgb[...,i].astype(np.float32) for i in range(3)]
    # 緑の強さ: g が r,b の大きい方をどれだけ上回るか
    gx=g-np.maximum(r,b)
    a=1-np.clip((gx-25)/(90-25),0,1)          # 25以下は不透明、90以上は透明
    # 緑のにじみを消す(despill): g を max(r,b) に寄せる
    g2=np.minimum(g,np.maximum(r,b)+8)
    out=np.stack([r,g2,b],-1)
    return out,a
def main(sheet,cols=4,rows=2,outdir='out'):
    im=np.asarray(Image.open(sheet).convert('RGB'))
    H,W=im.shape[:2]; cw,ch=W//cols,H//rows; info={}
    for k,n in enumerate(NAMES):
        cx,cy=(k%cols)*cw,(k//cols)*ch
        cell=im[cy:cy+ch,cx:cx+cw]
        rgb,a=key_green(cell)
        # いちばん大きい塊だけ残す(JPEGのごみを消す)
        lab,nl=ndi.label(a>0.5); sz=ndi.sum(np.ones_like(a),lab,range(1,nl+1))
        keep=lab==(1+int(np.argmax(sz)))
        keep=ndi.binary_dilation(keep,iterations=2)
        a=a*keep
        rgba=np.dstack([rgb,a*255]).clip(0,255).astype(np.uint8)
        Image.fromarray(rgba).save(f'{outdir}/{n}.png')
        # 手首の切り口: 上端から入ってくる腕の帯。上から 10〜80px の各行の中点と幅
        m=a>0.5; rowsx=[]
        top0=np.nonzero(m.any(1))[0].min()
        for y in range(top0+5,top0+130):
            xs=np.nonzero(m[y])[0]
            if len(xs): rowsx.append((y,xs.min(),xs.max()))
        ys=np.array([r[0] for r in rowsx],float); mid=np.array([(r[1]+r[2])/2 for r in rowsx]); wd=np.array([r[2]-r[1] for r in rowsx],float)
        p=np.polyfit(ys,mid,1)   # x = p0*y + p1
        top=np.nonzero(m.any(1))[0].min()
        info[n]=dict(cell=[cx,cy],top_y=int(top),axis_dx_per_dy=float(p[0]),mid_at_top=float(np.polyval(p,top)),stub_width=float(np.median(wd)),bbox=list(map(int,Image.fromarray(rgba).getbbox())))
    json.dump(info,open(f'{outdir}/hands.json','w'),indent=1,ensure_ascii=False)
    print(json.dumps(info,ensure_ascii=False))
if __name__=='__main__': main(*sys.argv[1:2], outdir=sys.argv[2] if len(sys.argv)>2 else 'out')
