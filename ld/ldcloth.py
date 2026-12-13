"""C3の原寸レイヤーを縦方向の空白で分離し、着衣C1との重複を処理する。"""
import os
import numpy as np
import cv2
from PIL import Image
import ldlib as L


def split(path, ref, items, out, strong, log):
    raw = np.array(Image.open(path).convert('RGB').resize((ref.W,ref.H),Image.LANCZOS))
    alpha = L.key(path,ref.W,ref.H,strong_despill=strong)[...,3]
    # 連結成分の面積順では、左右の角や分かれたリボンを取り違える。
    # 同じ高さにある小片を一緒に保ち、段の間を横切る緑の帯だけで切り分ける。
    n,lab,stats,_ = cv2.connectedComponentsWithStats((alpha>.35).astype('uint8'))
    keep = np.flatnonzero(stats[:,4] >= max(8,ref.H*ref.W//40000))
    mask = np.isin(lab,keep[keep!=0])
    rows = np.flatnonzero(mask.any(axis=1))
    gaps = np.flatnonzero(np.diff(rows) >= max(4,ref.H//150))
    if not len(rows) or len(gaps)<len(items)-1:
        raise SystemExit('C3で部品がつながっているか、不足しています。上下の間に緑の空白が必要です。')
    gaps = sorted(gaps,key=lambda i:rows[i+1]-rows[i],reverse=True)[:len(items)-1]
    cuts = [0]+sorted(int((rows[i]+rows[i+1])//2) for i in gaps)+[ref.H]
    result = {}
    for it,y0,y1 in zip(items,cuts,cuts[1:]):
        m = mask[y0:y1]
        yy,xx = np.where(m)
        if len(xx)<40 or (it['part']=='skirt' and (np.ptp(xx)<ref.W*.1 or np.ptp(yy)<ref.H*.035)):
            raise SystemExit('C3 の'+it['label']+'の範囲を確認してください。')
        result[it['id']] = [int(xx.min()),int(yy.min()+y0),int(xx.max()),int(yy.max()+y0)]
    # すべての検査を通過するまで以前の切り出し結果を上書きしない。
    for it,y0,y1 in zip(items,cuts,cuts[1:]):
        img=np.full_like(raw,[0,255,0])
        img[y0:y1]=raw[y0:y1]
        Image.fromarray(img).save(os.path.join(out,it['id']+'.png'))
    log['C3']=result


def match(body,layer):
    area = layer[...,3]>.6
    close = np.max(np.abs(body[...,:3]-layer[...,:3]),axis=2)<.15
    covered = area & (body[...,3]>.5)
    return area,close,covered.sum()/max(1,area.sum()),(covered&close).sum()/max(1,area.sum())


def remove_back(body, back, log):
    # 背面シートがC1にも残った時は同じ色の部分だけを除く。重なる袖や手を消さない。
    area,close,_,score=match(body,back)
    if score < .35: return body
    core=(area&close).astype('uint8')
    kernel=np.ones((5,5),'uint8')
    region=cv2.morphologyEx(core,cv2.MORPH_CLOSE,kernel)
    # 外周だけ、アンチエイリアスも含めて消す
    outside=cv2.dilate((body[...,3]<.3).astype('uint8'),np.ones((9,9),'uint8'))
    erase=(region | (cv2.dilate(region,kernel)&outside)).astype(bool)
    b=body.copy()
    b[erase,3]=0
    log['C1背面の重複除去']=dict(一致率=round(float(score),3),画素=int(erase.sum()))
    return b


def detach(body, parts, sways, log, ref):
    b=body.copy()
    for item,name in sways:
        if item['part'] not in ('tie','skirt'): continue
        layer=parts[name]
        area,close,overlap,score=match(b,layer)
        info=dict(被覆=round(float(overlap),3),同色=round(float(score),3))
        log['C1照合 '+name]=info
        if score<.45:
            if item['part']=='skirt' and overlap>.75:
                raise SystemExit('C1と衣装のスカートが一致しません。C3の位置と倍率を確認してください。')
            info['処理']='分離済み、または一致が低いため維持'
            continue
        # 隠れている指先や上衣の裾は、布と違う色が面で残っているところを保護。
        k=np.ones((5,5),'uint8')
        diff=(area & ~close & (b[...,3]>.5)).astype('uint8')
        protected=cv2.morphologyEx(diff,cv2.MORPH_OPEN,k)
        protected=cv2.dilate(protected,np.ones((3,3),'uint8')).astype(bool)
        # 着衣C1の方が元絵に近ければ、分離する布の中の色をC1から引き継ぐ。
        # 元絵は照合にだけ使う。手や袖が重なった場所はC3の補完を残す。
        olderr=np.max(np.abs(layer[...,:3]-ref.rgb),axis=2)
        newerr=np.max(np.abs(b[...,:3]-ref.rgb),axis=2)
        interior=area & (b[...,3]>.9) & ref.opaque & ~protected
        copy=interior & (newerr<olderr) & (newerr<.10)
        layer[copy,:3]=b[copy,:3]
        info['着衣から色を維持']=int(copy.sum())
        if item['part']=='skirt':
            # 裾側面の背景に接する縁だけ。脚や袖と接する部分は触らない。
            ring=cv2.dilate(area.astype('uint8'),k)>0
            external=cv2.dilate((b[...,3]<.1).astype('uint8'),k)>0
            y,x=np.where(area)
            edge=ring & external & ~protected & (np.arange(len(b))[:,None]>y.min()+.16*np.ptp(y))
            improve=np.abs(b[...,3]-ref.rgba[...,3])<np.abs(layer[...,3]-ref.rgba[...,3])
            use=edge & improve & ((b[...,3]<.1) | (newerr<.12))
            layer[use]=b[use]
        if item['part']=='tie':
            # 襟元の穴は周囲のシャツから補う。元の透明領域には広げない。
            m=(cv2.dilate(area.astype('uint8'),np.ones((3,3),'uint8'))>0) & ~protected & (b[...,3]>.3)
            rgb=(np.clip(b[...,:3],0,1)*255).astype('uint8')
            rgb=cv2.inpaint(rgb,m.astype('uint8'),max(2,round(b.shape[0]*.003)),cv2.INPAINT_TELEA)
            b[m,:3]=rgb[m]/255.
        else:
            # 腰の縫い目・脚の付け根は外側へ削らない。背景に接する裾だけ補正。
            edge=cv2.dilate((b[...,3]<.2).astype('uint8'),np.ones((9,9),'uint8'))>0
            m=(area | (edge & (cv2.dilate(area.astype('uint8'),k)>0))) & ~protected
            b[m,3]=0
        info['処理']='重複を分離'
        info['画素']=int(m.sum())
    return b


def leg_labels(stats,skirt):
    # 全身構図では靴底と画像下端に余白がある。裾の下まで続く成分を脚とする。
    yy,xx=np.where(skirt[...,3]>.5)
    if not len(yy):return set()
    bottom=yy.max()
    return {i for i, (x,y,w,h,size) in enumerate(stats) if i and size>200
            and y+h>bottom+max(3,skirt.shape[0]*.005) and x<xx.max() and x+w>xx.min()}
