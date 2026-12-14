"""LD eye-only sheets. The only build switch is face4/active.json."""
import json, os, re, secrets, threading
from pathlib import Path
import numpy as np
from PIL import Image
import ldlib as L
import ldfourregions as R
import ldfoursheet as S
import ldfourbase as B
import ldeye4 as E

lock=threading.RLock()
VERSION='F4-v1'
def read(path):
    return json.loads(path.read_text('utf8'))

def save(path,obj):
    path.parent.mkdir(exist_ok=True,parents=True)
    tmp=path.with_suffix('.'+secrets.token_hex(6)+'.tmp')
    tmp.write_bytes(json.dumps(obj,ensure_ascii=False,indent=1,allow_nan=False).encode())
    os.replace(tmp,path)

def identity(d):
    src=d/'source'/'立ち絵.png'
    if not src.is_file(): raise ValueError('先にR00を登録してください')
    files=L.raw_files(str(d/'gemini'),'R00')
    return [R.sha1(str(src)),R.sha1(files[-1]) if files else None, bool(read(d/'spec.json').get('green_in_character'))]

def token(s):
    if not isinstance(s,str) or not re.fullmatch('[a-f0-9]{16}',s):raise ValueError('目4枠の候補が不正です')
    return s

def status(folder):
    d=Path(folder);base=d/'face4'
    def get(key):
        p=base/(key+'.json')
        return read(p).get('id') if p.exists() else None
    active=get('active')
    state=dict(active=active,sheet=get('sheet'),last=get('last'))
    for k in ['sheet','last','active']:
        if state[k]:
            v=read(base/token(state[k])/'info.json')
            try:stale=v['identity']!=identity(d)
            except (OSError,ValueError):stale=True
            if k=='active' and stale:state['stale']=True
            if k=='sheet' and stale:state['sheetStale']=True
            if k!='active':state[k+'Info']=v
    return state

def pending(folder):
    d=Path(folder);p=d/'face4/active.json';rep=d/'out/report.md'
    if not p.exists():return False
    if not rep.exists() or p.stat().st_mtime_ns>rep.stat().st_mtime_ns:return True
    cid=read(p).get('id')
    if not cid:return False
    try:return identity(d)!=read(d/'face4'/token(cid)/'info.json')['identity'] or cid not in rep.read_text('utf8')
    except (OSError,ValueError):return True

def checked(d,cid):
    q=d/'face4'/token(cid);info=read(q/'info.json')
    if not info.get('ok') or info['identity']!=identity(d):
        raise ValueError('検査に合格していないか、R00が変更されています。目4枠を作り直してください')
    if not all((q/'requests'/file).is_file() for file in ('R07.png','R08.png','R09.png','R10.png','顔シート.json')):
        raise ValueError('4枠の採用データが不足しています。再検査してください')
    return q/'requests'

def active(folder):
    d=Path(folder);p=d/'face4/active.json'
    cid=read(p).get('id') if p.exists() else None
    if not cid:return None
    return str(checked(d,cid))

def make(d,body):
    spec=read(d/'spec.json')
    if spec.get('format')!='v2':raise ValueError('目4枠はv2のキャラ用です')
    ident=identity(d)
    ref=L.Ref(str(d/'source/立ち絵.png'))
    regions=R.detect(ref)
    boxes={a['id']:list(map(int,a['box'])) for a in regions if a['id'] in ('eyeL','eyeR','browL','browR','mouth')}
    if len(boxes)!=5:raise ValueError('両目と口の範囲を推定できませんでした')
    # A pale iris can leave only the upper half in the skin detector.
    # Pad narrow eye regions downwards before the first crop.
    for side in 'LR':
        x,y,r,t=boxes['eye'+side]
        shortage=round(.94*(r-x))-(t-y)
        if shortage>0:
            top=round(.38*shortage)
            boxes['eye'+side]=[x,max(0,y-top),r,min(ref.H,t+shortage-top)]
            boxes['brow'+side][1]=max(0,boxes['brow'+side][1]-top)
        if body.get('boxes'):
            b=list(map(int,body['boxes']['eye'+side]))
            x,y,r,t=b
            if not (0<=x<r<=ref.W and 0<=y<t<=ref.H and min(r-x,t-y)>=10):raise ValueError('目の範囲を画像の中に指定してください')
            old=boxes['eye'+side];dx=(x+r-old[0]-old[2])//2;dy=(y+t-old[1]-old[3])//2
            boxes['brow'+side]=[a+v for a,v in zip(boxes['brow'+side],[dx,dy,dx,dy])]
            boxes['eye'+side]=b
    if boxes['eyeL'][0]>=boxes['eyeR'][0]:raise ValueError('目の左右を確認してください')
    asks={cid:ask for cid,rid,vis,ask in S.FACE17}
    ids=['lash_L','iris_L','lash_R','iris_R']
    cells=[dict(id=k,label=k,src=boxes['eye'+k[-1]],region='eye'+k[-1],ask=asks[k],visible=True,refine=True) for k in ids]
    im,lay=S.make(ref,cells,[2,2],size=(1024,1024))
    lay.update(kind='face',version=VERSION,base_boxes=boxes)
    message=('添付の正方形の画像を編集して、同じ1024×1024のPNGを1枚だけ返してください。2行2列の位置・大きさ・向きは固定。描き直しや左右反転、中央寄せはしないでください。\n'
             '上段は画面左の目、下段は画面右の目。どちらも左列はまつ毛、右列は瞳だけです。\n'
             '左列は上まつ毛、目尻、下まぶたの線だけを残し、瞳を囲む輪や瞳の縁は完全に消してください。\n'
             '右列は虹彩、瞳孔、ハイライトを一緒に残し、まぶたに隠れた虹彩の上端だけ自然に補ってください。まつ毛は残さないでください。\n'
             '眉・二重・肌・白目・髪は全枠から除去。残さない部分は純緑 #00FF00 一色。文字、枠線、影を加えないでください。')
    cid=secrets.token_hex(8);q=d/'face4'/cid;q.mkdir(parents=True)
    Image.fromarray(im).save(q/'F4.png')
    save(q/'layout.json',lay)
    (q/'prompt.txt').write_bytes(message.encode())
    save(q/'info.json',dict(identity=ident,prompt=message,boxes=boxes,size=[ref.W,ref.H]))
    save(q.parent/'sheet.json',dict(id=cid))
    save(q.parent/'last.json',dict(id=None))

def inspect(d,body,decode):
    base=d/'face4';sid=token(body.get('sheet'));sheet=base/sid
    ident=identity(d)
    if sid!=read(base/'sheet.json')['id'] or read(sheet/'info.json')['identity']!=ident:raise ValueError('別のひな形か、R00が変更されています。画面を更新してください')
    lay=read(sheet/'layout.json');ref=L.Ref(str(d/'source/立ち絵.png'))
    ext,data=decode(body['image'])
    cid=secrets.token_hex(8);q=base/cid;q.mkdir()
    f=q/('return.'+ext);f.write_bytes(data)
    with Image.open(f) as img:
        if max(img.size)>8192 or abs(img.width/img.height-1)>.03:raise ValueError('正方形の目4枠だけを貼ってください。従来のF01は専用カードへ')
        img.verify()
    layers,log,notes,blocks=S.unpack(str(f),lay,ref,True,np.asarray(Image.open(sheet/'F4.png').convert('RGB')),strong=not ident[2])
    _check(layers,lay,blocks)
    preview=False
    if not blocks:
        mh,stats=B.fill_base(layers,ref,lay)
        S.face_to_requests(layers,ref,str(q/'requests'),lay,mouths_hi=mh)
        shown=ref.rgba.copy()
        combined=np.zeros_like(ref.rgba)
        for side in 'LR':
            if stats[side]['method']=='arc':notes.append(('左' if side=='L' else '右')+'眉は標準の弧を使用')
            la=layers['lash_'+side];ir=layers['iris_'+side]
            up,lo=L.split_lashes(la,np.zeros((ref.H,ref.W),np.float32))
            wh,rec=E.auto_white(ref,up,ir,lo,nasal=1 if side=='L' else -1) if up is not None else (None,{})
            if wh is None:
                blocks.append(('左' if side=='L' else '右')+'の白目を作れません。'+rec.get('理由','まつ毛を確認してください'))
                continue
            iris=ir.copy();iris[...,3]*=wh[...,3]
            if iris[...,3].sum()<ir[...,3].sum()*.42:blocks.append('瞳が大きく欠けます。範囲や素材を確認してください')
            for layer in [wh,iris,la,layers['brow_'+side]]:combined=L.over(combined,layer)
        b=lay['base_boxes'];x=max(0,min(b['eyeL'][0],b['browL'][0])-8);r=min(ref.W,max(b['eyeR'][2],b['browR'][2])+8)
        y=max(0,min(b['browL'][1],b['browR'][1])-4);t=min(ref.H,max(b['eyeL'][3],b['eyeR'][3])+4)
        if not blocks:
            canvas=np.zeros_like(ref.rgba);canvas[:]=[.99,.90,.83,1]
            pair=np.vstack([shown[y:t,x:r],L.over(canvas,combined)[y:t,x:r]])
            L.save_rgba(pair,str(q/'preview.png'));preview=True
    info=dict(geometry=2,identity=ident,sheet=sid,ok=not blocks,notes=list(dict.fromkeys(blocks+notes)),preview=preview)
    save(q/'info.json',info);save(base/'last.json',dict(id=cid))

def action(folder,cmd,body,decode):
    d=Path(folder)
    with lock:
        if cmd=='make':make(d,body)
        elif cmd=='check':inspect(d,body,decode)
        elif cmd in ('adopt','off'):
            cid=body.get('id') if cmd=='adopt' else None
            if cmd=='adopt':
                checked(d,cid)
                if cid!=read(d/'face4/last.json')['id']:raise ValueError('最新の検査結果を確認してください')
            save(d/'face4/active.json',dict(id=cid))
        else:raise ValueError('操作を選んでください')
        return status(d)


def _check(layers,lay,blocks):
    blocks+=S.face_check(layers,lay)
    if not blocks:
        for side in 'LR':
            la=layers['lash_'+side];ir=layers['iris_'+side]
            if S.iris_ring(la,ir,None,four=True).get('横の縁の重なり',0)>.78:
                blocks.append('瞳を囲む線がまつ毛に残っています。左列から瞳の輪を消してください')
            ib=L.bbox(ir[...,3],.45);lb=L.bbox(la[...,3],.45)
            if not ib or not lb or ib[2]-ib[0] >= (lb[2]-lb[0])*1.14:blocks.append('まつ毛と瞳の位置または幅が不自然です。列を確認してください')

def refit_legacy(requests,ref,tmp,log):
    """採用済みの旧4枠は元ファイルを維持し、確度の高い補正だけ組み立て用の写しに適用。"""
    import shutil
    q=Path(requests).parent
    info=read(q/'info.json')
    if info.get('geometry',1)>=2 or not info.get('sheet'):return requests
    sheet=q.parent/token(info['sheet'])
    f=next(q.glob('return.*'),None)
    if f is None or not (sheet/'layout.json').exists() or not (sheet/'F4.png').exists():return requests
    try:
        lay=read(sheet/'layout.json')
        with Image.open(sheet/'F4.png') as im: template=np.asarray(im.convert('RGB'))
        layers,details,_,blocks=S.unpack(str(f),lay,ref,True,template,strong=not info['identity'][2])
        if blocks:return requests
        _check(layers,lay,blocks)
        if blocks:return requests
        changed={k:v for k,v in details['枠ごと'].items() if v.get('微調整')=='動かした'
                 and (v.get('色の差_前') or 0)>=S.REFINE['max_before']}
        if not changed:return requests
        dest=Path(tmp)/q.name/'requests'
        shutil.copytree(requests,dest)
        for rid,part in [('R07','iris'),('R08','lash')]:
            rgb=S._on_green(ref,layers,[part+'_L',part+'_R'])
            Image.fromarray(rgb).save(dest/(rid+'.png'))
        log['目4枠の再位置合わせ']=changed
        return str(dest)
    except (OSError,ValueError,KeyError,IndexError,TypeError) as exc:
        log['目4枠の再位置合わせ']='採用時の位置を使用: '+str(exc)
        return requests
