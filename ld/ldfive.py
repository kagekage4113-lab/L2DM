"""参考絵からの最大5枚。依頼文とC2の読込で同じ配置表を使う。"""
from pathlib import Path
from PIL import Image

STYLE = """添付の一人を、同じ絵の別ポーズとして描く。参考絵を絵柄とデザインの唯一の基準にする。
顔の輪郭と目鼻の間隔、瞳の模様、頭身、髪束の形、衣装の模様と左右の違いを保つ。線の有無・太さ・色・かすれ、境界の硬さ、筆跡、色数、陰影とハイライトの描き方を写す。輪郭線のない絵に線を足さず、淡い塗りをセル塗りに変えない。ポーズ変更で見える部分は隣の描写から補う。"""

FRONT = '顔、胸、腰はカメラに正対。頭は水平、視線は正面。参考絵の傾き、遠近の強調、腕のポーズ、背景は引き継がない。'
KEY = '背景は端まで純緑（#00FF00）一色。床・落ち影・反射・文字・枠・番号なし。純緑は背景だけに使い、髪や衣装の緑は元の色調を保つ。'
REF = '手元の参考絵をGeminiに添付。最初にR00だけを確認するか、全画像を一括で依頼できます。'
NO_MOVE = 'R00の画面左右、角度、輪郭、線、配色を維持。隠れた部分だけ補い、切り詰め・拡大縮小・中央寄せをしない。'

def labels(items):
    return '、'.join(x['label'] for x in items)


def columns(s):
    main, extra = [], []
    for a in s.get('accessories',[]):
        (extra if a.get('sheet_right') else main).append(a)
    main.extend(sorted(s.get('sway',[]),key=lambda a:a['part']=='skirt'))
    if not extra and len(main)>1:
        extra.append(main.pop(0))
    return [c for c in (main,extra) if c]


def reference(s):
    objects=labels(s.get('accessories',[])+s.get('sway',[]))
    return '\n'.join(filter(None, (
        '縦3:4。基準画像R00は、衣装と装飾をすべて着けた完成立ち絵。',STYLE,
        s.get('view_note') or FRONT,
        '自然に直立し、腕を下げ、手と服の間に細い背景を見せる。両目を開け、口を閉じる。頭頂の飾りから裾の下の両脚まで入れ、四辺に余白を残す。視線と口元、腰の切替、裾の両端を隠さない。',
        s.get('design_note',''),
        ('後で分ける部品は'+objects+'。参考絵にあるものは輪郭と付け根が分かるようにする。' if objects else ''),
        '衣装と装飾は参考絵にある形、色、個数を優先。新しい装飾を足さない。', KEY)))


def body(s):
    sw=s.get('sway',[])
    acc=s.get('accessories',[])
    lines=['縦3:4。R00から固定する体の下地だけを抜き出す。'+NO_MOVE]
    if any(x['part']=='skirt' for x in sw):
        lines+=['上には襟・上衣・袖・腕・手、下には左右の脚と画面内の履物だけを残す。上衣は腰の切替で終える。腰の下から左右の脚の間と外側に緑の空白を作る。裾の広がり、裾線、段フリル、脚の上の裾影を残さない。',
                '脚は見えている太さと位置を保ち、元の裾より少し上まで無地で不透明な作画用の下地として延ばす。']
    else:
        lines+=['首から下の衣服、腕、手、脚と画面内の履物を残す。']
    lines+=['除外するものは頭、髪、顔、首の肌'+('、'+labels(sw+acc) if sw or acc else '')+'。すべて背景色に置き換える。髪や胸飾りで隠れた襟と前立てをつなぎ、腕や指先は動かさない。']
    if s.get('fixed_note'): lines.append(s['fixed_note'])
    if sw or acc:
        lines.append('出力前に、'+labels(sw+acc)+'が体に貼り付いたままなら、そこを除去してから出力。')
    return '\n'.join(lines)


def sheet(s):
    cols=columns(s)
    lines=(['横長のPNGを1枚。画像全体の幅と高さの比は3:2。縦3:4のR00を左右に隙間なく2枚並べ、各列で下記だけ残す。中央に仕切り線を描かない。各半分の左上を基準に座標と余白を保つ。']
           if len(cols)==2 else ['縦3:4。R00の画面上の位置で下記だけ残す。'])
    lines.append(NO_MOVE)
    for side,items in zip(['左半分','右半分'] if len(cols)>1 else ['画面'],cols):
        lines.append(side+'に残すもの　'+labels(items))
        for x in items:
            text=x.get('desc','')
            if x['part']=='hat': text+=' 頭の位置を動かさず、隠れた内側の布まで補う。'
            if x['part']=='skirt': text+=' 腰線から裾まで一体で、手や髪に隠れた布をつなぐ。'
            if x['part']=='wings': text+=' 左右とも背中の付け根から先端まで。腕、胴、羽根の間の隙間は緑。'
            lines.append('・'+x['label']+'　'+text)
    lines.append('同じ列に複数ある場合は上から指定順で、部品間に緑だけの空白を残す。人物の顔・肌・髪・手足・上衣と指定外の部品は緑。')
    return '\n'.join(lines)


def cards(s):
    groups=columns(s)
    rows=[('R00','参考画像から立ち絵を作る',REF,reference(s),
           ['顔や線、塗りが参考絵に近いか','ポーズと目線、手と裾の隙間、飾りを確認'],False),
          ('C1','体','固定する下地。動く衣装と飾りは消します。',body(s),['首の肌と頭が消えているか']+(['体に残さないもの　'+labels(sum(groups,[]))] if groups else []),False)]
    if groups:
        rows.append(('C2','衣装と飾り',' ／ '.join(labels(c) for c in groups),sheet(s),
                     (['左右の幅が同じで中央に線がないか'] if len(groups)==2 else [])+['各部品の上下に空白があるか'],False))
    rows += [('H01','髪シート','横長1枚。髪の重複を避けます。',
              '横長。左から同一縮尺で4枠、互いに広い緑の空白。①顔と体の奥にある後ろ髪。見えている輪郭と色を保ち、顔の後ろを周りの影色の髪で埋める。後ろ姿にはしない。②頭頂と前髪。肩の後ろの髪は含めない。③画面左の横髪。④画面右の横髪。③④は頬の手前から垂れる独立した毛束だけ。細長い束はエクステのように元の幅・長さ・曲線を保つ。根元は前髪に隠れる分だけ。こめかみ全体や首・肩に沿って扇状に広がる奥の髪は①だけに残す。顔、体、C2の飾りは入れない。'+s.get('hair_note',''),
              ['後ろ髪・前髪・画面左・画面右の順か'],False),
             ('F01','顔パーツシート','横長1枚。顔の細部はR00と同じ描き方。',
              '横長。3段を離し、同一倍率で各段を左から次の順に並べる。左右は画面基準。上段4枠は左の上下まつ毛一組／左の瞳／右の瞳／右の上下まつ毛一組。目頭から目尻の幅と上下の間隔、瞳の形と光を保ち、隠れた瞳を補う。中段4枠は左眉／左二重線／右二重線／右眉。眉と二重線は同じ高さに一つずつ、重複させない。二重線がない場合は左右の眉2本だけ。下段5枠は口のみ、あ／い／う／お／口角を上げた開き笑顔。肌、白目、髪は描かない。',
              ['上から4・4・5枠（二重線なしは4・2・5）で上下のまつ毛が対になっているか'],False)]
    return [r if r[0]=='R00' else (*r[:3], '添付R00の線・塗り・質感を保つ。'+KEY+'\n'+r[3], *r[4:]) for r in rows]


def batch(s, received=()):
    todo=[r for r in cards(s) if r[0] not in received]
    if not todo: return ''
    first=todo[0][0]=='R00'
    ids=' → '.join(r[0] for r in todo)
    header=f'{ids} の順に計{len(todo)}枚の独立したPNGを出力。番号ごとに1画像。全体を一覧にした見本や別案は作らない。'
    header+=('添付は絵柄とデザインの参考絵。最初にR00を完成させ、以降は必ずそのR00を共通の元画像として使う。参考絵の元のポーズに戻さない。'
             if first else '添付した確定済みの立ち絵をR00とする。R00の再出力は不要。')
    prefix='添付R00の線・塗り・質感を保つ。'+KEY+'\n'
    header+='全画像でR00の線・塗り・質感を保つ。'+KEY+' 番号は画像外の返答文だけに記す。途中で止まったら未出力番号を知らせる。'
    return '\n\n'.join([header]+['【'+r[0]+'】\n'+r[3].removeprefix(prefix).removesuffix('\n'+KEY) for r in todo])


def wide(path):
    with Image.open(path) as im: return im.width>im.height


def active_sheet(spec, files):
    if not spec.get('five_images'): return None
    c2=files('C2')
    if not c2: return None
    return c2[-1] if len(columns(spec))==1 or wide(c2[-1]) else None


def legacy(spec, files):
    # 旧縦C2は飾りだけ。衣装・装飾とも揃っている時だけ旧方式で読む。
    if not spec.get('cloth_sheet') or not spec.get('legacy_five'): return []
    present=[]
    if not spec.get('separate_accessories'):
        if not files('C2'): return []
        present+=files('C2')
    elif any(not files(a['id']) for a in spec['accessories'] if not a.get('on_sheet')):
        return []
    else:
        for a in spec['accessories']:
            if not a.get('on_sheet'): present+=files(a['id'])
    if files('C3'): return present+files('C3')
    for x in spec['sway']+[a for a in spec['accessories'] if a.get('on_sheet')]:
        if not files(x['id']):return []
        present+=files(x['id'])
    return present


# C2の列は R00 と同じ座標で描く約束。列全体のずれは、列の中の全部品の輪郭でまとめて測る。
# 小さいずれ(Geminiが列ごと少し動かした)は列ごと戻し、大きいずれは特徴点と色を再照合し、根拠が不足すれば作り直しを勧める。
SHIFT_FIX = dict(min_px=1.5, gain=.75, scale=.05, move=24)   # 直す: そのままの線のずれ>min_px、直すと gain 倍以下、倍率差・移動がこの範囲
SHIFT_ASK = dict(after_px=3.0, scale=.05, move=24)           # 作り直しを勧める: 合わせても after_px 超、または倍率差・移動が範囲外


def _align_large_column(cell,ref):
    """Recover a whole-column scale/offset only with distributed, verifiable matches."""
    import cv2,numpy as np
    if not hasattr(cv2,'SIFT_create') or min(cell.size)<16:return None
    image=np.asarray(cell)
    h,w=image.shape[:2]
    ratio=min(1.,1450/h)
    size=(max(1,round(w*ratio)),max(1,round(h*ratio)))
    factor=np.float32([w/size[0],h/size[1]])
    src=cv2.resize(image,size,interpolation=cv2.INTER_AREA)
    target=cv2.resize(ref.rgba,size,interpolation=cv2.INTER_AREA)
    fg=src[...,1].astype(float)-np.maximum(src[...,0],src[...,2])<45
    def describe(rgb,m):
        gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY);gray[~m]=170
        k,des=cv2.SIFT_create(nfeatures=6500,contrastThreshold=.012).detectAndCompute(gray,None)
        return np.array([kp.pt for kp in k]),des
    a,da=describe(src,fg);b,db=describe((target[...,:3]*255).astype('uint8'),target[...,3]>.5)
    if min(len(a),len(b))<10:return None
    pairs=[(p.queryIdx,p.trainIdx) for p,q in cv2.BFMatcher().knnMatch(da,db,k=2) if p.distance<q.distance*.78]
    if len(pairs)<10:return None
    i,j=np.array(pairs).T
    M,ok=cv2.estimateAffinePartial2D(a[i],b[j],ransacReprojThreshold=max(2.5,size[1]*.003),maxIters=4000)
    if M is None:return None
    valid=ok.ravel()>0
    src_pts=a[i[valid]]
    n=int(valid.sum())
    if n<10 or len(np.unique(j[valid]))<9 or M[0,0]<.52 or M[0,0]>1.55 or abs(M[1,0])>.05:return None
    yy,xx=np.where(fg)
    if not len(xx) or np.any(np.ptp(src_pts,axis=0)<np.array([np.ptp(xx),np.ptp(yy)])*.33):return None
    # Reject evidence from a single dense ornament or a fit that clips the art.
    x=xx[::5];y=yy[::5]
    v=np.stack([x,y,np.ones_like(x)])
    fit=M@v
    target_rgb=target[...,:3]*255
    def error(pos):
        u,vv=np.rint(pos).astype(int)
        inside=(u>=0)&(u<size[0])&(vv>=0)&(vv<size[1])
        if inside.mean()<.99:return None
        delta=np.max(np.abs(src[y[inside],x[inside]].astype(float)-target_rgb[vv[inside],u[inside]]),axis=-1)
        return float((delta<33).mean())
    before=error(v[:2]);after=error(fit)
    if after is None or after<max(.32,before+.12):return None
    M[:,:2]*=factor[:,None]/factor[None,:];M[:,2]*=factor
    result=cv2.warpAffine(image,M,(w,h),flags=cv2.INTER_LINEAR,borderValue=(0,255,0))
    return Image.fromarray(result),dict(特徴点=n,倍率=round(float(M[0,0]),4),移動=np.round(M[:,2],1).tolist(),
                  色の一致前後=[round(before,3),round(after,3)],列ごと直した=True)


def register_column(cell, ref, strong):
    """列の画像(RGB)を R00 の大きさで見て、列全体の倍率と移動を測る。戻り値: (直した列, 記録)"""
    import tempfile, os, numpy as np, cv2, ldlib as L
    fd, t = tempfile.mkstemp(suffix='.png'); os.close(fd)
    try:
        cell.save(t); k = L.key(t, ref.W, ref.H, strong_despill=strong)
    finally:
        os.remove(t)
    r = L.fit_similarity(ref, k)
    if r is None: return cell, dict(測れない='輪郭が少ない')
    d0, d1, s, dx, dy, cx, cy = r
    rec = dict(そのままの線のずれpx=round(d0, 2), 合わせた後px=round(d1, 2), 倍率=round(float(s), 3), 移動=[int(dx), int(dy)])
    small = abs(s - 1) <= SHIFT_FIX['scale'] and max(abs(dx), abs(dy)) <= SHIFT_FIX['move']
    if small and d0 > SHIFT_FIX['min_px'] and d1 < SHIFT_FIX['gain'] * d0:
        # R00 座標での変換を、列の画像の画素へ直して当てる(はみ出す所は背景の緑)
        fx, fy = cell.width / ref.W, cell.height / ref.H
        M = np.float32([[s, 0, (cx - s * cx + dx) * fx], [0, s, (cy - s * cy + dy) * fy]])
        a = cv2.warpAffine(np.asarray(cell), M, cell.size, flags=cv2.INTER_LINEAR, borderValue=(0, 255, 0))
        cell = Image.fromarray(a); rec['列ごと直した'] = True
    else:
        rec['列ごと直した'] = False
    if d1 > SHIFT_ASK['after_px'] or abs(s - 1) > SHIFT_ASK['scale'] or max(abs(dx), abs(dy)) > SHIFT_ASK['move']:
        aligned=_align_large_column(cell,ref)
        if aligned:
            corrected,fit=aligned
            rec['大きなずれの再照合']=fit
            rec['列ごと直した']=True
            return corrected,rec
        rec['作り直しを勧める'] = True
    return cell, rec


def unpack(path, spec, ref, out, strong, log, problems=None):
    import tempfile, ldcloth
    cols=columns(spec)
    with Image.open(path) as img, tempfile.TemporaryDirectory(dir=out) as tmp:
        w,h=img.size
        if abs(w/h/(.75*len(cols))-1)>.15:
            raise SystemExit('C2の縦横比を確認してください。各列は縦3:4です。')
        for i,items in enumerate(cols):
            cell=img.crop((round(i*w/len(cols)),0,round((i+1)*w/len(cols)),h)).convert('RGB')
            side=('左','右')[i] if len(cols)>1 else ''
            cell,rec=register_column(cell,ref,strong)
            log.setdefault('C2の列の位置',{})['C2'+side]=rec
            ask=('C2'+side+'（'+labels(items)+'）がR00と同じ位置で描かれていません'
                 f'（線のずれ{rec["そのままの線のずれpx"]}px、倍率{rec["倍率"]}、移動{rec["移動"]}）。C2の作り直しを勧めます'
                 if rec.get('作り直しを勧める') else '')
            if ask and problems is not None: problems.append(ask)
            cell_path=str(Path(tmp)/'column.png')
            cell.save(cell_path)
            info={}
            try: ldcloth.split(cell_path,ref,items,tmp,strong,info)
            except SystemExit as ex:
                raise SystemExit('C2'+side+' '+labels(items)+'　'+str(ex).replace('C3','C2')+('\n'+ask if ask else '')) from ex
            log.setdefault('C2の切り分け',{}).update(info['C3'])
        for x in sum(cols,[]):
            file=x['id']+'.png'
            (Path(tmp)/file).replace(Path(out)/file)
