"""F01 17枠の定型シート。作成済みLDの座標から下絵を配置し、同じ座標を再利用する。"""
import json
from hashlib import sha256
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

LABELS = ['左 まつ毛','左 瞳','右 瞳','右 まつ毛','左 白目','左 眉','右 眉','右 白目',
          '左 二重線','左 閉じ目','右 閉じ目','右 二重線','あ','い','う','お','笑い']
SIDE = 'LLRR' * 3
SIZE = (2000, 1600)
KEY = (0, 255, 0)
META = 'F01_grid.json'


def rect(i):
    row, col = divmod(i, 4) if i < 12 else (3, i-12)
    w = 500 if row < 3 else 400
    return col*w, row*400, w, 400


def template(char, dest, font=None):
    """既存の目・口の検出結果からひな形を作る。元絵と旧F01は変更しない。"""
    import ldlib as L
    c, dest = Path(char), Path(dest)
    dest.mkdir(exist_ok=True, parents=True)
    r00 = Path(L.raw_files(c/'gemini', 'R00')[-1])
    im = Image.open(r00).convert('RGB')
    data = c/'out/unity'
    read = lambda f: json.loads((data/'Layout'/f).read_text('utf-8'))
    eyes = {e['name']: (round(e['x']+e['irisX']), round(e['y']+e['irisY']))
            for e in read('ld_face.json')['eyes']}
    mouth = next(p for p in read('rough_layout.json')['items'] if p['name']=='mouth')
    mw, mh = Image.open(data/'Parts'/(mouth['png']+'.png')).size
    dist = eyes['R'][0]-eyes['L'][0]
    if dist < 28: raise ValueError('両目の位置を確認してください')
    unit = round(dist*1.25/5)
    boxes = {s:[round(x-2.5*unit), round(y-2.62*unit), 5*unit, 4*unit] for s,(x,y) in eyes.items()}
    m = round(.88*dist)
    boxes['M'] = [round(mouth['x']+(mw-m)/2), round(mouth['y']+(mh-m)/2), m, m]
    sheet = Image.new('RGB', SIZE, KEY)
    for i in range(17):
        x,y,w,h = rect(i)
        a,b,p,q = boxes[SIDE[i] if i<12 else 'M']
        if not (0<=a<a+p<=im.width and 0<=b<b+q<=im.height):
            raise ValueError('下絵が画面からはみ出します')
        tile = im.crop((a,b,a+p,b+q)).resize((w*4//5,h*4//5),Image.Resampling.LANCZOS)
        sheet.paste(tile,(x+w//10,y+h//10))
    sheet.save(dest/'02_ひな形.png')
    if font:
        legend = sheet.copy()
        d = ImageDraw.Draw(legend)
        face = ImageFont.truetype(str(font),24)
        for i,title in enumerate(LABELS):
            x,y,w,h = rect(i)
            d.rectangle((x,y,x+w-1,y+h-1), fill=None, outline='#153342',width=3)
            d.rectangle((x,y,x+w-1,y+39),fill='#153342')
            d.text((x+w/2,y+18),f'{i+1:02d}   {title}',fill='white',font=face,anchor='mm')
        legend.save(dest/'番号つき見本.png')
    info = dict(version=1, r00=sha256(r00.read_bytes()).hexdigest(), boxes=boxes, size=im.size)
    (c/'source'/META).write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    return info


if __name__ == '__main__':
    import sys
    template(*sys.argv[1:])

def unpack(path, ref, outdir):
    """座標表がある試験キャラの横5:縦4だけを扱う。従来のF01には介入しない。"""
    import cv2
    import numpy as np
    import ldlib as L
    out = Path(outdir)
    c = out.parent.parent
    meta = c/'source'/META
    if not meta.is_file(): return None
    with Image.open(path) as src:
        if abs(src.width/src.height / 1.25 - 1) > .075: return None
        if src.width < 720: raise SystemExit('F01の解像度が低すぎます。元サイズのPNGを貼ってください。')
        im = src.convert('RGB')
    cfg = json.loads(meta.read_text('utf8'))
    fs = L.raw_files(c/'gemini','R00')
    if (cfg.get('version')!=1 or not fs or cfg['size'] != [ref.W,ref.H] or
            cfg['r00'] != sha256(Path(fs[-1]).read_bytes()).hexdigest()):
        raise SystemExit('F01のひな形作成後にR00が変わりました。現在の立ち絵からひな形を作り直してください。')
    boxes = cfg['boxes']
    layers = {}
    record = dict(固定17枠=True,画像=list(im.size),白目='5・8枠の画像を使用')
    gr = np.array(KEY, np.uint8)
    mouths = []
    guides = {}
    record.update(重複除去px={},閉じ線={})
    for i,kind in enumerate(['R08','R07','R07','R08','white','R09','R09','white',
                             'fold','closed','closed','fold'] + ['mouth']*5):
        x,y,w,h = rect(i)
        x0,x1 = [round(u*im.width/SIZE[0]) for u in (x,x+w)]
        y0,y1 = [round(v*im.height/SIZE[1]) for v in (y,y+h)]
        raw = np.array(im.crop((x0,y0,x1,y1)))
        th,tw = raw.shape[:2]
        # 外枠の線と番号の位置は使わない。5%の横余白、上下に余白を用意。
        raw[:round(th*.10)] = gr
        raw[-round(th*.05):] = gr
        raw[:,:round(tw*.05)] = gr
        raw[:,-round(tw*.05):] = gr
        d = raw[:,:,1].astype('int16') - np.maximum(raw[:,:,0],raw[:,:,2])
        mask = (d < 125).astype('uint8')
        n,lab,stats,_ = cv2.connectedComponentsWithStats(mask)
        keep = stats[:,4] >= max(6,tw*th*.00025)
        keep[0] = False
        mask = keep[lab]
        if mask.mean() > .48:
            raise SystemExit(f'F01 {i+1}枠に下絵や背景が残っています。生成後の緑背景のシートを貼ってください。')
        if not mask.any() and kind not in ('fold','closed'):
            raise SystemExit(f'F01 {i+1}枠（{LABELS[i]}）が空です。17枠の位置を確認してください。')
        raw[cv2.dilate(mask.astype('uint8'),np.ones((3,3),'uint8'))==0] = gr
        if i>=12:
            mouths.append(cv2.resize(raw,(320,320),interpolation=cv2.INTER_AREA))
            continue
        side = SIDE[i]
        a,b,p,q = boxes[side]
        if not (0<=a<a+p<=ref.W and 0<=b<b+q<=ref.H):
            raise SystemExit('F01のひな形の座標が範囲外です。')
        tile = raw[round(th*.1):round(th*.9),round(tw*.1):round(tw*.9)]
        if kind in ('R08','R09'):
            guides[kind,side]=tile.copy()
        if kind in ('white','fold'):
            guide = guides['R08' if kind=='white' else 'R09',side]
            count = _clean_tile(kind,tile,guide)
            if count: record['重複除去px'][kind+'_'+side] = count
        if kind=='closed':
            stroke = _closed_stroke(tile)
            if stroke:
                stroke['中心']=round(b+stroke['中心']*q,3)
                record['閉じ線'][side]=stroke
        tile = cv2.resize(tile,(p,q),interpolation=cv2.INTER_AREA)
        if kind not in layers:
            layers[kind] = np.full((ref.H,ref.W,3),gr,np.uint8)
        sub = layers[kind][b:b+q,a:a+p]
        m = tile[:,:,1].astype('int16') - np.maximum(tile[:,:,0],tile[:,:,2]) < 225
        sub[m] = tile[m]
    layers['R10'] = np.hstack(mouths)
    # 目と白目が重ならない配置を出力前に検出する。
    def main_mask(name):
        rgb = layers[name].astype('int16')
        return rgb[:,:,1] - np.maximum(rgb[:,:,0],rgb[:,:,2]) < 100
    for side in 'LR':
        x,y,w,h = boxes[side]
        a = np.s_[y:y+h,x:x+w]
        iris, white, lash = [main_mask(k)[a] for k in ('R07','white','R08')]
        for mask, label in [(iris,'瞳'),(white,'白目'),(lash,'まつ毛')]:
            if not L.components(mask.astype('float32'),th=.5,min_px=32):
                raise SystemExit('F01の'+side+'側の'+label+'が小さすぎます。枠の順序を確認してください。')
        if (iris & white).sum() < .35 * iris.sum():
            raise SystemExit('F01の'+side+'側の瞳が白目から外れています。白目は瞳の後ろも含めて塗ってください。')
    record['元絵の両眼軸']=reference_axis(ref,boxes,layers)
    out.mkdir(parents=True,exist_ok=True)
    for name,im in layers.items():
        Image.fromarray(im).save(out/(name+'.png' if name.startswith('R') else 'grid_'+name+'.png'))
    return True,record,[]


def white_curve(white, iris):
    """実際の白目の縁に沿って、まばたき時の上下のカーブを用意する。"""
    import numpy as np
    import cv2
    m = (white[:,:,3]>.45).astype(np.uint8)
    n,lab = cv2.connectedComponents(m)
    iy,ix = np.nonzero(iris[:,:,3]>.5)
    counts = np.bincount(lab[iy,ix],minlength=n)
    if n<2 or not counts[1:].any():
        raise SystemExit('F01の白目に瞳が重なりません。5・8枠の位置を確認してください。')
    mask = lab == 1+int(np.argmax(counts[1:]))
    xs = np.flatnonzero(mask.any(0))
    if len(xs)<5: raise SystemExit('F01の白目の幅が足りません。')
    white[:,:,3] *= cv2.dilate(mask.astype(np.uint8),np.ones((3,3),np.uint8))
    up = np.full(mask.shape[1],np.nan)
    lo = np.full_like(up,np.nan)
    up[xs] = mask[:,xs].argmax(0)-.5
    lo[xs] = mask.shape[0]-.5-mask[::-1,xs].argmax(0)
    return dict(xa=int(xs[0]),xb=int(xs[-1]),icx=float(ix.mean()),icy=float(iy.mean()),up=up,lo=lo)


def mouths(sheet):
    import numpy as np
    import ldlib as L
    shapes = []
    for i,cell in enumerate(np.hsplit(sheet,5)):
        b = L.bbox(cell[:,:,3],.12)
        if not b: raise SystemExit(f'F01 {13+i}枠の口を確認してください。')
        x,y,r,t = b
        shapes.append(cell[y:t,x:r].copy())
    return shapes



def _components(mask):
    import cv2
    import numpy as np
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    for i in np.argsort(-stats[1:,4])+1:
        yield lab==i, stats[i]


def _ink(tile):
    import numpy as np
    t = tile.astype(np.float32)
    return t[:,:,1]-np.maximum(t[:,:,0],t[:,:,2]) < 110


def _clean_tile(kind, tile, guide):
    """17枠の原寸で照合。白目の影や、眉の下の短い二重線は残す。"""
    import cv2
    import numpy as np
    fg, ref = _ink(tile), _ink(guide)
    if not fg.any() or not ref.any(): return 0
    r = max(2,round(tile.shape[1]*.024))
    near = cv2.dilate(ref.astype(np.uint8), np.ones((2*r+1,)*2,np.uint8))>0
    erase = np.zeros_like(fg)
    if kind=='fold':
        # 眉と位置・横幅が一致する成分のみ消す。線の長さだけでは判断しない。
        by,bx = np.nonzero(ref)
        for comp,(x,y,w,h,area) in _components(fg):
            if (w >= .58*(np.ptp(bx)+1) and abs(y+h/2-np.median(by)) < 1.6*r
                    and near[comp].mean() >= .70):
                erase |= comp
    else:
        lum = tile @ np.array([.299,.587,.114],np.float32)
        light = np.percentile(lum[fg],70)
        if light<145: return 0
        dark = fg & (lum < min(155,.65*light))
        for comp,(x,y,w,h,area) in _components(dark):
            if near[comp].mean()>.42 and w>tile.shape[1]*.06:
                erase |= comp
        if erase.any():
            # 混色の細い縁だけを追加で除き、白目の明るい陰影は残す。
            edge = cv2.dilate(erase.astype(np.uint8),np.ones((3,3),np.uint8))>0
            erase |= edge & (lum<min(168,.72*light)) & fg
            if erase.sum()>.47*fg.sum(): return 0
    if not erase.any(): return 0
    rim = cv2.dilate(erase.astype(np.uint8),np.ones((5,5),np.uint8))>0
    tile[erase | (rim & ~fg)] = KEY
    return int(erase.sum())


def _closed_stroke(tile):
    """太い閉じ線の上下の中央を放物線で近似。上の細線や目尻の跳ねは除外。"""
    import numpy as np
    for m, (x,y,w,h,area) in _components(_ink(tile)):
        if w < .14*tile.shape[1] or h > .48*w or area < .002*tile.shape[0]*tile.shape[1]: continue
        xx = np.arange(x,x+w)
        yy = (m[:,xx].argmax(0)+len(m)-1-m[::-1,xx].argmax(0))*.5
        t = np.linspace(-.5,.5,w)
        use = abs(t)<.40
        if use.sum()<5: return None
        a,b,d = np.polyfit(t[use],yy[use],2)
        if abs(b)>.35*w or abs(a)>.85*w: return None
        return dict(中心=float(d/len(m)),反り=float(np.clip(-a/(4*w),-.09,.10)))
    return None


def reference_axis(ref, boxes, layers):
    """R00の各眼を独立に局所照合。視線や両眼幅の違いを顔の3D角度とみなさない。"""
    import numpy as np
    import cv2
    points = {}
    for side in 'LR':
        x,y,w,h = boxes[side]
        region = np.s_[y:y+h,x:x+w]
        target = (1-ref.rgb[region] @ np.float32([.299,.587,.114])) * ref.rgba[region][:,:,3]
        tpl = np.zeros((h,w), np.float32)
        for name in ('R07','R08'):
            c = layers[name][region]
            val = 1-(c @ np.float32([.299,.587,.114]))/255
            tpl = np.maximum(tpl, val*_ink(c))
        yy,xx = np.nonzero(tpl>.08)
        if len(xx)<10: return None
        a,b = int(xx.min()),int(xx.max())+1
        top,bot = int(yy.min()),int(yy.max())+1
        pad = max(2,round(.07*w))
        u,v = max(0,a-pad),max(0,top-pad)
        search = target[v:bot+pad,u:b+pad].astype(np.float32,copy=False)
        if tpl[top:bot,a:b].std()<1e-5 or search.std()<1e-5: return None
        score = cv2.matchTemplate(search,tpl[top:bot,a:b],cv2.TM_CCOEFF_NORMED)
        _,peak,_,(px,py)=cv2.minMaxLoc(score)
        if peak < .45: return None
        points[side]=(x+u+px+(b-a)/2,y+v+py+(bot-top)/2,round(peak,3))
    l,r = points['L'],points['R']
    if r[0]<=l[0] or abs(r[1]-l[1])>.36*(r[0]-l[0]): return None
    slope = (r[1]-l[1])/(r[0]-l[0])
    return dict(左右の中心と相関=points,傾き度=round(float(np.degrees(np.arctan(slope))),2),傾き=slope)


def fit_blink(eyes, info):
    """閉じ目の中心と弧は10・11枠。高さの左右差と傾きは元絵の両眼軸。
    片側が欠けても推定可能なよう、開いた瞳の中心からの距離を基準にする。"""
    import numpy as np
    if set(eyes)!=set('LR'): return
    l,r=eyes['L'],eyes['R']
    if r['icx']<=l['icx']: return
    axis=info.get('元絵の両眼軸')
    slope=axis['傾き'] if axis else np.clip((r['icy']-l['icy'])/(r['icx']-l['icx']),-.32,.32)
    dy=slope*(r['icx']-l['icx'])
    mid=(r['icy']+l['icy'])/2
    centers={'L':mid-dy/2,'R':mid+dy/2}
    offsets=[]
    for sd,e in eyes.items():
        stroke=info['閉じ線'].get(sd)
        w=e['xb']-e['xa']+1
        if stroke and -.12*w < stroke['中心']-e['icy'] < .42*w:
            offsets.append((stroke['中心']-e['icy'])/w)
    drop=float(np.clip(np.median(offsets),.03,.30)) if offsets else .12
    for sd,e in eyes.items():
        a,b=e['xa'],e['xb']
        width=b-a+1
        t=np.clip((np.arange(len(e['up']))-a)/(b-a),0,1)-.5
        arc=(info['閉じ線'].get(sd) or {}).get('反り',.035)
        center=centers[sd]+drop*width
        m=int(np.clip(round(e['icx']),a,b))
        center=np.clip(center,e['up'][m]+1,e['lo'][m]-1)
        e['closed']=center+width*(slope*t-4*arc*t*t)
    info['閉じ方']=dict(検出本数=len(offsets),中心の下げ幅比=round(drop,3),左右の高低差px=round(float(dy),2))


def gaze_bounds(iris, visible, max_loss):
    """基準を超える手前まで。端の画素を反対側に回り込ませない。"""
    import numpy as np
    iy,ix=np.nonzero(iris)
    base=int(visible[iy,ix].sum())
    def limit(sign):
        delta=0
        if base:
            for d in range(1,min(16,visible.shape[1])):
                x=ix+sign*d
                keep=(x>=0)&(x<visible.shape[1])
                if visible[iy[keep],x[keep]].sum()<base*(1-max_loss/100): break
                delta=sign*d
        return delta
    return limit(-1),limit(1)

