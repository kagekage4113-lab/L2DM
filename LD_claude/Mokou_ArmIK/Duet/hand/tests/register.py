# 差分シートの「ふだんの手(default)」を、キャラの元の手に重ねる変換(拡大・回転・移動)を探す。
# 他の差分は、腕の切り口(上端の帯)の向きと位置をそろえて同じ変換に乗せる。
import sys, json, math, numpy as np
sys.path.insert(0,'/root/work/mokou')
import rig
from PIL import Image
from scipy import ndimage as ndi, optimize
def char_hand_mask():
    im=Image.open('/root/work/mokou/parts/hand_c.png'); M=rig.base_aff('hand')
    c=Image.new('RGBA',(rig.W,rig.H)); inv=np.linalg.inv(M)
    c.alpha_composite(im.transform((rig.W,rig.H),Image.AFFINE,tuple(inv[:2].ravel()),resample=Image.BICUBIC))
    return np.asarray(c)[...,3]>128
def sim(s,a,tx,ty):
    ca,sa=math.cos(a),math.sin(a); return np.array([[s*ca,-s*sa,tx],[s*sa,s*ca,ty],[0,0,1]])
def main():
    info=json.load(open('out/hands.json'))
    tgt=char_hand_mask(); ys,xs=np.nonzero(tgt)
    box=(xs.min()-80,ys.min()-80,xs.max()+80,ys.max()+80)
    T=tgt[box[1]:box[3],box[0]:box[2]]
    dT=ndi.distance_transform_edt(~T)+ndi.distance_transform_edt(T)  # 縁からの距離
    src=np.asarray(Image.open('out/default.png'))[...,3]>128
    sy,sx=np.nonzero(src)
    # 縁の点だけ使う
    edge=src&~ndi.binary_erosion(src); ey,ex=np.nonzero(edge)
    P=np.stack([ex,ey,np.ones_like(ex)],0).astype(float)
    tc=np.array([xs.mean()-box[0],ys.mean()-box[1]]); scx,scy=sx.mean(),sy.mean()
    s0=math.sqrt(T.sum()/src.sum())
    def place(p):
        s,a,dx,dy=p; M=sim(s,a,0,0); c=M[:2,:2]@[scx,scy]
        M[0,2]=tc[0]+dx-c[0]; M[1,2]=tc[1]+dy-c[1]; return M
    # 縁の点を、元の手の縁にどれだけ近いかで測る(chamfer)
    dE=ndi.distance_transform_edt(~(T&~ndi.binary_erosion(T)))
    def cost(p):
        Q=place(p)@P; qx=np.clip(Q[0],0,T.shape[1]-1).astype(int); qy=np.clip(Q[1],0,T.shape[0]-1).astype(int)
        return dE[qy,qx].mean()
    best=None
    for a0 in np.radians(np.arange(-40,41,10)):
        for sc in (0.9,1.0,1.1):
            r=optimize.minimize(cost,[s0*sc,a0,0,0],method='Nelder-Mead',options=dict(xatol=1e-4,fatol=1e-3,maxiter=3000))
            if best is None or r.fun<best.fun: best=r
    M=place(best.x); M=np.array([[1,0,box[0]],[0,1,box[1]],[0,0,1]])@M
    # IoU
    inv=np.linalg.inv(M); im=Image.open('out/default.png')
    w=np.asarray(im.transform((rig.W,rig.H),Image.AFFINE,tuple(inv[:2].ravel()),resample=Image.BILINEAR))[...,3]>128
    iou=(w&tgt).sum()/(w|tgt).sum()
    print('拡大',round(best.x[0],4),'回転',round(math.degrees(best.x[1]),2),'縁の平均距離',round(best.fun,2),'IoU',round(float(iou),3))
    json.dump(dict(default_to_char=M.tolist(),scale=best.x[0],angle_deg=math.degrees(best.x[1]),edge_mean_px=best.fun,iou=float(iou)),open('out/register.json','w'),indent=1)
if __name__=='__main__': main()
