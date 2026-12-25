# -*- coding: utf-8 -*-
"""目のキャラメイク(R5)。画面(ui/eyemaker.html)で作った目を、組み立ての結果(out/)へ入れる。

  python eyemaker.py apply   <キャラのフォルダ>            … 作った目を out/ に入れる(ld.py build の後に呼ぶ。数秒)
  python eyemaker.py restore <キャラのフォルダ>            … out/ の目を、作る前の目に戻す
  python eyemaker.py build   <キャラのフォルダ>            … ld.py build と apply を続けて行う
  python eyemaker.py import  <キャラのフォルダ> <書き出し.json> … 1枚版の画面で保存したファイルを取り込む
  python eyemaker.py page    <出力.html> <キャラのフォルダ>...  … ダブルクリックで開ける1枚版の画面を作る

絵を描く計算は画面側(ui/eyemaker/core.js)だけにある。ここは、描き終わった部品の絵とまぶたの線を受け取って入れる。
キャラ名では分けない。

置き場所:
  chars/<名前>/eyemaker/          … 人が作った物。design.json(つまみの値)・eyes.json(まぶたの線)・eye_*_L/R.png
  chars/<名前>/out/目の元/         … 作る前の目の控え。自動で作る。消しても、組み立て直せば戻る
素材(gemini/)と元絵は変えない。
"""
import os, sys, json, shutil, hashlib, base64, io, tempfile, time
import numpy as np, cv2
from PIL import Image
import ldlib as L, ldshadow

LAYERS = ('white', 'iris', 'lower', 'crease', 'lash')
HERE = os.path.dirname(os.path.abspath(__file__))
UI = os.path.join(HERE, 'ui')
EYE_ORDER = 13                      # ld.ORDER['eye_white']。これより小さい層は目の奥、大きい層は目の手前


def P(*a): return os.path.join(*a)
def _read(p): return json.load(open(p, encoding='utf-8'))
def _write(p, d, **k):
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False, **k)
    os.replace(tmp, p)
def _png(p): return np.asarray(Image.open(p).convert('RGBA')).astype(np.float32) / 255
def _u8(x): return (np.clip(np.nan_to_num(x), 0, 1) * 255 + .5).astype(np.uint8)
def _url(x):
    b = io.BytesIO(); Image.fromarray(x if x.dtype == np.uint8 else _u8(x)).save(b, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()
def _from_url(s):
    if not isinstance(s, str) or not s.startswith('data:image/png;base64,'): raise ValueError('目の部品の絵(PNG)がありません')
    return np.asarray(Image.open(io.BytesIO(base64.b64decode(s.split(',', 1)[1]))).convert('RGBA'))


# ------------------------------------------------------------------ 作る前の目(控え)
def _paths(cdir):
    o = P(cdir, 'out'); return dict(out=o, unity=P(o, 'unity'), parts=P(o, 'unity', 'Parts'), lay=P(o, 'unity', 'Layout'),
                                    face=P(o, 'unity', 'Layout', 'ld_face.json'), rough=P(o, 'unity', 'Layout', 'rough_layout.json'),
                                    layers=P(o, 'layers'), keep=P(o, '目の元'), mine=P(cdir, 'eyemaker'))


def keep_original(cdir):
    """out/ が「作る前の目」なら、その控えを 目の元/ に取り直す。作った目が入っている時は、前の控えをそのまま使う。"""
    p = _paths(cdir)
    if not os.path.exists(p['face']): raise ValueError('まだ組み立てていません。先に「作る」を押してください。')
    face = _read(p['face'])
    if len(face.get('eyes') or []) != 2: raise ValueError('このキャラは、組み立てた結果に両目がありません。先に目の素材を確かめてください。')
    if face.get('eyemaker'):
        if not os.path.exists(P(p['keep'], 'eyes.json')): raise ValueError('作る前の目の控えがありません。もう一度組み立ててください。')
        return p
    tmp = p['keep'] + '_新'
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(P(tmp, 'layers'))
    for s in 'LR':
        for k in LAYERS:
            n = f'eye_{k}_{s}.png'
            if os.path.exists(P(p['parts'], n)): shutil.copy(P(p['parts'], n), P(tmp, n))
            if os.path.exists(P(p['layers'], n)): shutil.copy(P(p['layers'], n), P(tmp, 'layers', n))
    rough = _read(p['rough'])
    _write(P(tmp, 'eyes.json'), dict(eyes=face['eyes'], items=[i for i in rough['items'] if i['name'].startswith('eye_')]))
    for n in ('check_合成.png', 'check_全体.png', 'check_口.png', 'quality.json', 'report.md'):
        if os.path.exists(P(p['out'], n)): shutil.copy(P(p['out'], n), P(tmp, n))
    shutil.rmtree(p['keep'], ignore_errors=True); os.rename(tmp, p['keep'])
    return p


def base_hash(p):
    h = hashlib.sha1()
    for n in sorted(os.listdir(p['keep'])):
        if n.startswith('eye_') or n == 'eyes.json': h.update(n.encode()); h.update(open(P(p['keep'], n), 'rb').read())
    return h.hexdigest()[:16]


def _eye_full(p, e, W, H):
    """控えの1つの目を、余白を足した枠に置き直す。戻り値: 画面へ渡す形(絵は RGBA float)"""
    s = e['name']; U = max(8, e['xb'] - e['xa'])
    x0, y0 = int(e['x']), int(e['y']); mx, my = int(.55 * U) + 8, int(.6 * U) + 8
    X0, Y0 = max(0, x0 - mx), max(0, y0 - my); X1, Y1 = min(W, x0 + e['w'] + mx), min(H, y0 + e['h'] + my)
    w, h = X1 - X0, Y1 - Y0; ox, oy = x0 - X0, y0 - Y0
    def arr(v): return [round(float(t) + oy, 2) for t in np.interp(np.arange(w), np.arange(e['w']) + ox, v)]
    out = dict(name=s, x=X0, y=Y0, w=w, h=h, xa=e['xa'] + ox, xb=e['xb'] + ox, up=arr(e['up']), lo=arr(e['lo']),
               closed=arr(e['closed']) if e.get('closed') else None, layers={})
    for k in LAYERS:
        f = P(p['keep'], f'eye_{k}_{s}.png')
        if k not in e['layers'] or not os.path.exists(f): continue
        im = np.zeros((h, w, 4), np.uint8); a = np.asarray(Image.open(f).convert('RGBA'))
        a = a[:min(a.shape[0], h - oy), :min(a.shape[1], w - ox)]; im[oy:oy + a.shape[0], ox:ox + a.shape[1]] = a
        out['layers'][k] = im
    return out


# ------------------------------------------------------------------ 重ね合わせ(ld.py の composite と同じ順・同じ式)
def _stack(p):
    """描く順に並べた (名前, 順, 影を受ける物の名前 or None)。目も口も含む"""
    rough = _read(p['rough']); rig = _read(P(p['lay'], 'ld_rig.json'))
    order = {i['name']: i['order'] / 10 for i in rough['items']}
    oj = P(p['out'], '補正前', 'order.json')
    if os.path.exists(oj):                       # 書き出し用に分けた前腕などを除いた、元の順
        base = {k: float(v) for k, v in _read(oj).items()}
        import ldfix
        for n, c in ldfix.load(os.path.dirname(p['out']))['layers'].items():
            if c.get('order') is not None and n in base: base[n] = float(c['order'])
            if c.get('hide'): base.pop(n, None)
        order = base
    order = {n: o for n, o in order.items() if not n.startswith(('mouth', 'forearm_'))}
    recv = {s['name']: s['receiver'] for s in rig.get('shadows', [])}
    return sorted(((n, o, recv.get(n)) for n, o in order.items()), key=lambda t: t[1])


def _comp(p, W, H, names, box=None, eye=None, start=None):
    x0, y0, x1, y1 = box or (0, 0, W, H)
    c = np.zeros((y1 - y0, x1 - x0, 4), np.float32) if start is None else start.copy()
    def load(n):
        if eye and n in eye: return eye[n][y0:y1, x0:x1]
        f = P(p['layers'], n + '.png')
        return _png(f)[y0:y1, x0:x1] if os.path.exists(f) else None
    for n, o, rc in names:
        x = load(n)
        if x is None: continue
        if rc:
            r = load(rc)
            if r is not None: c = np.concatenate([ldshadow.multiply(c[..., :3], x, r[..., 3]), c[..., 3:]], 2)
        else: c = L.over(c, x)
    return c


# ------------------------------------------------------------------ 画面へ渡す
def data(cdir, auto=True):
    """画面が要る物を全部まとめる: 目の奥の絵・手前の絵・元絵(顔のまわりだけ)と、両目の部品・まぶたの線"""
    p = keep_original(cdir); spec = _read(P(cdir, 'spec.json')); rough = _read(p['rough'])
    W, H = rough['canvasW'], rough['canvasH']
    keep = _read(P(p['keep'], 'eyes.json')); eyes = [_eye_full(p, e, W, H) for e in sorted(keep['eyes'], key=lambda e: e['name'])]
    fb = L.bbox(_png(P(p['layers'], 'face_base.png'))[..., 3], .5); fw, fh = fb[2] - fb[0], fb[3] - fb[1]
    bx = [max(0, int(fb[0] - .45 * fw)), max(0, int(fb[1] - .45 * fh)), min(W, int(fb[2] + .45 * fw)), min(H, int(fb[3] + .4 * fh))]
    for e in eyes: bx = [min(bx[0], e['x']), min(bx[1], e['y']), max(bx[2], e['x'] + e['w']), max(bx[3], e['y'] + e['h'])]
    st = [t for t in _stack(p) if not t[0].startswith('eye_')]
    under = _comp(p, W, H, [t for t in st if t[1] < EYE_ORDER], bx)
    brows = [t for t in st if t[0].startswith('brow_')]
    over = [t for t in st if t[1] >= EYE_ORDER and not t[0].startswith('brow_')]
    ov = _comp(p, W, H, over, bx)
    mouth = _png(P(p['layers'], 'mouth_closed.png'))[bx[1]:bx[3], bx[0]:bx[2]] if os.path.exists(P(p['layers'], 'mouth_closed.png')) else None
    if mouth is not None: ov = L.over(ov, mouth)
    src = P(cdir, 'source', '立ち絵.png')
    ref = _png(src)[bx[1]:bx[3], bx[0]:bx[2]] if os.path.exists(src) else None
    d = dict(format='ld-eyemaker-data', version=1, name=os.path.basename(os.path.abspath(cdir)), display=spec.get('display') or spec['name'],
             canvas=[W, H], gaze_loss=_gaze_loss(), box=[int(v) for v in bx], base=base_hash(p), under=_url(under), over=_url(ov), brow=_url(_comp(p, W, H, brows, bx)),
             ref=_url(ref) if ref is not None else None, brows=_read(p['face']).get('brows') or [], eyes=[])
    au = {}
    if auto:
        try: au = auto_eyes(cdir, p, eyes, W, H)
        except Exception as ex: au = dict(error=f'{type(ex).__name__}: {ex}')
    for e in eyes:
        a = (au.get('eyes') or {}).get(e['name'])
        q = dict(e, layers={k: _url(v) for k, v in e['layers'].items()})
        if a: q['auto'] = dict(a, layers={k: _url(v) for k, v in a['layers'].items()})
        d['eyes'].append(q)
    d['auto'] = dict(error=au.get('error'), log=au.get('log') or {})
    dj = P(p['mine'], 'design.json')
    if os.path.exists(dj): d['design'] = _read(dj)
    d['applied'] = _read(p['face']).get('eyemaker')
    return d


def _gaze_loss():
    import ldquality
    try: return ldquality.limits()['gaze']
    except (OSError, ValueError, KeyError): return ldquality.DEFAULTS['gaze']


def auto_eyes(cdir, p, eyes, W, H):
    """おまかせの材料: Eye4(ldeye4)で、元絵から白目・閉じ目の線・二重を作る。作れない所は理由を残し、元のまま使う"""
    import ldeye4, ldsplitface
    ref = L.Ref(P(cdir, 'source', '立ち絵.png')); res = {}; log = {}
    def full(e, k):
        if k not in e['layers']: return None
        x = np.zeros((H, W, 4), np.float32); x[e['y']:e['y'] + e['h'], e['x']:e['x'] + e['w']] = e['layers'][k] / 255.; return x
    hair = [_png(P(p['layers'], f))[..., 3] for f in os.listdir(p['layers']) if f.startswith(('hair_front', 'hair_side'))]
    hair = np.maximum.reduce(hair) if hair else None
    st = {}; cur = {}
    for e in eyes:
        s = e['name']; r = {}; lash, iris, lower = full(e, 'lash'), full(e, 'iris'), full(e, 'lower'); out = dict(layers={})
        cut = lambda x: _u8(x[e['y']:e['y'] + e['h'], e['x']:e['x'] + e['w']])
        w, rec = ldeye4.auto_white(ref, lash, iris, lower, nasal=1 if s == 'L' else -1)
        r['白目'] = rec.get('理由') or '作った'
        if w is not None:
            c = ldsplitface.white_curve(w, iris); up, lo = c['up'], c['lo']; ok = np.isfinite(up)
            ix = np.nonzero(ok)[0]; X = np.arange(e['x'], e['x'] + e['w'])
            u_, l_ = np.interp(X, ix, up[ix]), np.interp(X, ix, lo[ix])
            out.update(up=[round(float(v) - e['y'], 2) for v in u_], lo=[round(float(v) - e['y'], 2) for v in np.maximum(l_, u_ + 1)],
                       xa=c['xa'] - e['x'], xb=c['xb'] - e['x']); out['layers']['white'] = cut(w); white = w; cur[s] = c
        else:
            white = full(e, 'white'); i = e['layers']['iris'][..., 3] > 127; iy, ix = np.nonzero(i)
            cur[s] = dict(xa=e['xa'] + e['x'], xb=e['xb'] + e['x'], icx=ix.mean() + e['x'], icy=iy.mean() + e['y'],
                          up=np.interp(np.arange(W), np.arange(e['w']) + e['x'], np.array(e['up']) + e['y']),
                          lo=np.interp(np.arange(W), np.arange(e['w']) + e['x'], np.array(e['lo']) + e['y']))
        t = ldeye4.auto_closed(lash, white, iris)
        if t: st[s] = t
        bf = P(p['layers'], f'brow_{s}.png')
        f, rec = ldeye4.auto_fold(ref, lash, _png(bf) if os.path.exists(bf) else None, L.line_color_of(lash), hair)
        r['二重'] = rec.get('理由') or '作った'
        if f is not None: out['layers']['crease'] = cut(f)
        res[s] = out; log[s] = r
    ldsplitface.fit_blink(cur, {'閉じ線': st, '元絵の両眼軸': None})
    for e in eyes:
        c = cur[e['name']].get('closed')
        if c is not None: res[e['name']]['closed'] = [round(float(v) - e['y'], 2) for v in c[e['x']:e['x'] + e['w']]]
        log[e['name']]['閉じ目の線'] = '作った' if c is not None else '作れなかった'
    return dict(eyes=res, log=log)


# ------------------------------------------------------------------ 画面から受け取る
def save(cdir, body):
    """画面の書き出しを chars/<名前>/eyemaker/ に保存する。形が違う物は受け取らない"""
    p = _paths(cdir); eyes = body.get('eyes') or []
    if body.get('format') != 'ld-eyemaker' or [e.get('name') for e in eyes] != ['L', 'R']: raise ValueError('目のキャラメイクの書き出しではありません')
    rough = _read(p['rough']); W, H = rough['canvasW'], rough['canvasH']
    if body.get('canvas') and list(body['canvas']) != [W, H]: raise ValueError('別のキャラの書き出しです(絵の大きさが違います)')
    if body.get('char') and body['char'] != os.path.basename(os.path.abspath(cdir)): raise ValueError(f"これは {body['char']} の目です。このキャラには入れません。つまみの値だけを移す時は「レシピ」を使ってください")
    clean, ims = [], {}
    for e in eyes:
        q = {k: int(e[k]) for k in ('x', 'y', 'w', 'h', 'xa', 'xb')}; q['name'] = e['name']
        if q['x'] < 0 or q['y'] < 0 or q['x'] + q['w'] > W or q['y'] + q['h'] > H or not 0 <= q['xa'] < q['xb'] < q['w']: raise ValueError('目の枠が絵の外です')
        for k in ('up', 'lo', 'closed'):
            if k == 'closed' and not e.get(k): continue
            v = [float(t) for t in e[k]]
            if len(v) != q['w'] or not np.isfinite(v).all(): raise ValueError('まぶたの線の長さが絵と合いません')
            q[k] = v
        for k, u in (e.get('layers') or {}).items():
            if k not in LAYERS or not u: continue
            im = _from_url(u)
            if im.shape[:2] != (q['h'], q['w']): raise ValueError('目の部品の大きさが枠と合いません')
            ims[f'eye_{k}_{q["name"]}.png'] = im
        for k in ('white', 'iris', 'lash'):
            if f'eye_{k}_{q["name"]}.png' not in ims: raise ValueError('白目・黒目・上まつ毛のどれかがありません')
        clean.append(q)
    os.makedirs(p['mine'], exist_ok=True)
    for f in os.listdir(p['mine']):
        if f.startswith('eye_') and f.endswith('.png'): os.remove(P(p['mine'], f))
    for n, im in ims.items(): Image.fromarray(im).save(P(p['mine'], n))
    _write(P(p['mine'], 'eyes.json'), dict(eyes=clean, base=body.get('base')))
    _write(P(p['mine'], 'design.json'), dict(body.get('design') or {}, 使う=True), indent=1)
    return dict(ok=True)


def enabled(cdir):
    f = P(_paths(cdir)['mine'], 'design.json')
    return os.path.exists(f) and bool(_read(f).get('使う', True)) and os.path.exists(P(_paths(cdir)['mine'], 'eyes.json'))


def _install_eyes(p, tmp, stamp):
    """tmp/unity の目だけを out/unity へ移す。ほかの部品は触らない"""
    face, rough = _read(p['face']), _read(p['rough'])
    for f in os.listdir(p['parts']):
        if f.startswith('eye_') and f.endswith('.png'): os.remove(P(p['parts'], f))
    for f in os.listdir(tmp['parts']):
        if f.startswith('eye_') and f.endswith('.png'): shutil.copy(P(tmp['parts'], f), P(p['parts'], f))
    face['eyes'] = tmp['eyes']; face.pop('eyemaker', None)
    if stamp: face['eyemaker'] = stamp
    at = next((i for i, t in enumerate(rough['items']) if t['name'].startswith('eye_')), 0)
    rest = [t for t in rough['items'] if not t['name'].startswith('eye_')]
    rough['items'] = rest[:at] + tmp['items'] + rest[at:]
    _write(p['face'], face); _write(p['rough'], rough, indent=1)


def apply(cdir):
    """作った目を out/ に入れる。まぶたの線・視線の範囲・枠の切り出しは、ld.py の書き出し(export_unity)をそのまま使う"""
    import ld
    t0 = time.time(); p = keep_original(cdir)
    if not enabled(cdir): return dict(ok=False, note='作った目はありません')
    mine = _read(P(p['mine'], 'eyes.json')); rough = _read(p['rough']); W, H = rough['canvasW'], rough['canvasH']
    parts, eye = {}, {}
    for e in mine['eyes']:
        s = e['name']; X = np.arange(W)
        for k in LAYERS:
            f = P(p['mine'], f'eye_{k}_{s}.png')
            if not os.path.exists(f): continue
            x = np.zeros((H, W, 4), np.float32); x[e['y']:e['y'] + e['h'], e['x']:e['x'] + e['w']] = _png(f); parts[f'eye_{k}_{s}'] = x
        full = lambda v: np.interp(X, np.arange(e['w']) + e['x'], np.asarray(v) + e['y'])
        eye[s] = dict(up=full(e['up']), lo=full(e['lo']), xa=e['xa'] + e['x'], xb=e['xb'] + e['x'], auto_white=True)
        if e.get('closed'): eye[s]['closed'] = full(e['closed'])
    with tempfile.TemporaryDirectory(prefix='ldeye_') as td:
        ld.export_unity(td, parts, {}, eye, dict(ld.ORDER), dict(hair=[], sway=[]), W, H)
        U = P(td, 'unity'); f = _read(P(U, 'Layout', 'ld_face.json'))
        if len(f['eyes']) != 2: raise ValueError('作った目を Unity 用に書き出せませんでした。out は変えていません')
        stamp = dict(base=base_hash(p), design=hashlib.sha1(open(P(p['mine'], 'design.json'), 'rb').read()).hexdigest()[:16])
        _install_eyes(p, dict(parts=P(U, 'Parts'), eyes=f['eyes'], items=_read(P(U, 'Layout', 'rough_layout.json'))['items']), stamp)
    for f_ in os.listdir(p['layers']):
        if f_.startswith('eye_') and f_.endswith('.png'): os.remove(P(p['layers'], f_))
    for n, x in parts.items(): L.save_rgba(x, P(p['layers'], n + '.png'))
    notes = []
    if mine.get('base') and mine['base'] != stamp['base']: notes.append('目を作った後に、元の目の素材か組み立ての結果が変わっています。目の画面を開いて、位置を確かめてください。')
    r = _checks(cdir, p, parts, eye, W, H, notes)
    return dict(r, ok=True, sec=round(time.time() - t0, 1), notes=notes)


def _checks(cdir, p, parts, eye, W, H, notes):
    """確認画像・一致率・report.md を、目を替えた後の物に書き直す"""
    import ld, ldquality as quality
    from pathlib import Path
    ref = L.Ref(P(cdir, 'source', '立ち絵.png')); st = _stack(p); have = {t[0] for t in st}
    st = [t for t in st if not t[0].startswith('eye_') or t[0] in parts]
    st += [(n, ld.ORDER['eye_' + n.split('_')[1]], None) for n in parts if n not in have]
    st = sorted(st, key=lambda t: t[1])
    nomouth = _comp(p, W, H, st, eye=parts); mc = P(p['layers'], 'mouth_closed.png')
    comp = L.over(nomouth, _png(mc)) if os.path.exists(mc) else nomouth
    hole = ref.opaque & (comp[..., 3] < .5)
    whole = round(float((np.abs(comp[..., :3] - ref.rgb).max(2)[ref.opaque & (comp[..., 3] > .5)] <= .1).mean()), 3)
    mouth = {f[:-4]: _png(P(p['layers'], f)) for f in sorted(os.listdir(p['layers'])) if f.startswith('mouth_') and f.endswith('.png')}
    ld.save_checks(p['out'], ref, comp, hole, parts, mouth, eye, None, nomouth)
    L.save_rgba(comp, P(p['out'], 'check_合成.png'))
    rep = open(P(p['keep'], 'report.md'), encoding='utf-8').read() if os.path.exists(P(p['keep'], 'report.md')) else ''
    import re
    old = re.search(r'元絵と同じ色の割合: ([0-9.]+)', rep); before = float(old.group(1)) if old else None
    rep = re.sub(r'(元絵と同じ色の割合: )[0-9.]+', lambda m: m.group(1) + str(whole), rep, count=1)
    rep = re.sub(r'(元絵にあるのに何も無い画素: )[0-9]+', lambda m: m.group(1) + str(int(hole.sum())), rep, count=1)
    face = _read(p['face'])
    sec = ['', '## 目のキャラメイク', '- 目は、画面で作った物に替えてあります(作る前の目は out/目の元)。',
           f'- 元絵と同じ色の割合: 作る前 {before} → 今 {whole}(元絵と違う目を作った時は下がります)'] + \
          [f"- 視線で黒目が動ける範囲({'画面左' if e['name'] == 'L' else '画面右'}の目): {e['gazeMinX']}〜{e['gazeMaxX']}px" for e in face['eyes']] + [f'- {n}' for n in notes]
    rep = rep.rstrip('\n') + '\n' + '\n'.join(sec) + '\n'
    try:
        res = quality.judge(quality.measure(cdir, whole), quality.limits()); rep = quality.record(Path(p['out']), res, rep)
    except Exception as ex:                       # 検査だけの失敗で、作った目を捨てない
        rep += f'- 部位別の検査ができませんでした({ex})\n'
    open(P(p['out'], 'report.md'), 'w', encoding='utf-8').write(rep)
    return dict(before=before, after=whole)


def restore(cdir, off=True):
    """作る前の目に戻す(控えの写しをそのまま返す)。作った物(eyemaker/)は消さず、「使わない」にするだけ"""
    p = _paths(cdir)
    if off and os.path.exists(P(p['mine'], 'design.json')):
        d = _read(P(p['mine'], 'design.json')); d['使う'] = False; _write(P(p['mine'], 'design.json'), d, indent=1)
    if not os.path.exists(p['face']) or not _read(p['face']).get('eyemaker'): return dict(ok=True, note='もともと作る前の目です')
    k = _read(P(p['keep'], 'eyes.json')); _install_eyes(p, dict(parts=p['keep'], eyes=k['eyes'], items=k['items']), None)
    for f in os.listdir(p['layers']):
        if f.startswith('eye_') and f.endswith('.png'): os.remove(P(p['layers'], f))
    for f in os.listdir(P(p['keep'], 'layers')): shutil.copy(P(p['keep'], 'layers', f), P(p['layers'], f))
    for n in ('check_合成.png', 'check_全体.png', 'check_口.png', 'quality.json', 'report.md'):
        if os.path.exists(P(p['keep'], n)): shutil.copy(P(p['keep'], n), P(p['out'], n))
    return dict(ok=True)


# ------------------------------------------------------------------ 1枚版の画面
JS = ('core.js', 'face.js', 'fit.js', 'designs.js', 'app.js')
def html(datas=None):
    """画面の HTML。datas を渡すと、キャラの絵まで全部入れた1枚のファイルになる(サーバーなしで開ける)"""
    h = open(P(UI, 'eyemaker.html'), encoding='utf-8').read()
    if datas is None: return h
    css = open(P(UI, 'eyemaker', 'style.css'), encoding='utf-8').read()
    h = h.replace('<link rel="stylesheet" href="/eyemaker/style.css">', '<style>\n' + css + '\n</style>')
    blob = json.dumps(datas, ensure_ascii=False).replace('</', '<\\/')
    js = '<script>window.EYEMAKER_DATA=' + blob + ';</script>\n'
    for f in JS:
        tag = f'<script src="/eyemaker/{f}"></script>'
        if tag not in h: raise ValueError('eyemaker.html に ' + tag + ' がありません')
        h = h.replace(tag, js + '<script>\n' + open(P(UI, 'eyemaker', f), encoding='utf-8').read().replace('</script', '<\\/script') + '\n</script>'); js = ''
    return h


if __name__ == '__main__':
    if len(sys.argv) < 3: raise SystemExit(__doc__)
    c, a = sys.argv[1], sys.argv[2:]
    try:
        if c == 'apply': print(json.dumps(apply(a[0]), ensure_ascii=False))
        elif c == 'restore': print(json.dumps(restore(a[0]), ensure_ascii=False))
        elif c == 'build':
            import ld
            ld.cmd_build(a[0])
            if enabled(a[0]): print('目のキャラメイク:', json.dumps(apply(a[0]), ensure_ascii=False))
        elif c == 'import': save(a[0], _read(a[1])); print(json.dumps(apply(a[0]), ensure_ascii=False))
        elif c == 'data': _write(a[1], data(a[0]))
        elif c == 'page': open(a[0], 'w', encoding='utf-8').write(html([data(d) for d in a[1:]]))
        else: raise SystemExit(__doc__)
    except ValueError as ex: raise SystemExit(str(ex))
