# 差分の手を、キャラの手の位置・大きさ・色にそろえ、C1 の座標で切り出す。
# 出力: out/c1/hand_<名前>.png(C1 と同じ1画素の大きさ、回転なし)と hands_c1.json(左上の位置・重心)
import sys, json, math, numpy as np
sys.path.insert(0,'/root/work/mokou'); import rig
from PIL import Image
NAMES=['default','open','fist','point','present','rest','think']
def stub_frame(v):
    t=np.array([v['mid_at_top'],v['top_y']],float); d=np.array([v['axis_dx_per_dy'],1.0]); d/=np.linalg.norm(d); return t,d
def frame_to(tv,dv,tr,dr):
    a=math.atan2(dr[1],dr[0])-math.atan2(dv[1],dv[0]); ca,sa=math.cos(a),math.sin(a)
    R=np.array([[ca,-sa],[sa,ca]]); t=tr-R@tv
    return np.array([[R[0,0],R[0,1],t[0]],[R[1,0],R[1,1],t[1]],[0,0,1]])
def hist_lut(src,ref,ws,wr):
    """色の分布を合わせる(重み付きの分位点合わせ)。各色 256 段の表を返す"""
    lut=np.zeros((3,256),np.float32); q=np.linspace(0,1,257)[:-1]+1/512
    for c in range(3):
        def quant(x,w):
            o=np.argsort(x); x=x[o]; w=np.cumsum(w[o]); w/=w[-1]; return np.interp(q,w,x)
        qs=quant(src[:,c],ws); qr=quant(ref[:,c],wr)
        lut[c]=np.interp(np.arange(256),qs,qr)
    return lut
def main(out='out'):
    info=json.load(open(f'{out}/hands.json')); reg=json.load(open(f'{out}/register.json'))
    M0=np.array(reg['default_to_char'])
    # 色: 差分の default と、キャラの元の手
    ref=np.asarray(Image.open('/root/work/mokou/parts/hand_c.png')).reshape(-1,4).astype(np.float32)
    src=np.asarray(Image.open(f'{out}/default.png')).reshape(-1,4).astype(np.float32)
    wr=ref[:,3]/255; ws=src[:,3]/255; kr=wr>0.9; ks=ws>0.9
    lut=hist_lut(src[ks,:3],ref[kr,:3],ws[ks],wr[kr])
    td,dd=stub_frame(info['default']); res={}
    import os; os.makedirs(f'{out}/c1',exist_ok=True)
    for n in NAMES:
        im=np.asarray(Image.open(f'{out}/{n}.png')).copy()
        for c in range(3): im[...,c]=np.clip(lut[c][im[...,c]],0,255).astype(np.uint8)
        tv,dv=stub_frame(info[n]); M=M0@frame_to(tv,dv,td,dd)
        inv=np.linalg.inv(M)
        t=Image.fromarray(im).transform((rig.W,rig.H),Image.AFFINE,tuple(inv[:2].ravel()),resample=Image.BICUBIC)
        a=np.asarray(t); bb=t.getbbox(); pad=4
        x0,y0,x1,y1=bb[0]-pad,bb[1]-pad,bb[2]+pad,bb[3]+pad
        t.crop((x0,y0,x1,y1)).save(f'{out}/c1/hand_{n}.png')
        ys,xs=np.nonzero(a[...,3]>128)
        res[n]=dict(top_left=[x0,y0],size=[x1-x0,y1-y0],centroid=[float(xs.mean()),float(ys.mean())],scale=float(math.hypot(M[0,0],M[1,0])))
    # キャラの元の手も同じ形で
    M=rig.base_aff('hand'); im=Image.open('/root/work/mokou/parts/hand_c.png'); inv=np.linalg.inv(M)
    t=Image.fromarray(np.asarray(im.transform((rig.W,rig.H),Image.AFFINE,tuple(inv[:2].ravel()),resample=Image.BICUBIC)))
    bb=t.getbbox(); x0,y0,x1,y1=bb[0]-4,bb[1]-4,bb[2]+4,bb[3]+4; t.crop((x0,y0,x1,y1)).save(f'{out}/c1/hand_original.png')
    a=np.asarray(t); ys,xs=np.nonzero(a[...,3]>128)
    res['original']=dict(top_left=[x0,y0],size=[x1-x0,y1-y0],centroid=[float(xs.mean()),float(ys.mean())],scale=1.0)
    json.dump(res,open(f'{out}/c1/hands_c1.json','w'),indent=1)
    for k,v in res.items(): print(k,v['top_left'],v['size'],[round(c,1) for c in v['centroid']])
if __name__=='__main__': main()
