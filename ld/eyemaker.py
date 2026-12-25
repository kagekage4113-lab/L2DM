# -*- coding: utf-8 -*-
"""キャラメイク(目・眉・口・色)。画面(ui/eyemaker.html)で作った物を、組み立ての結果(out/)へ入れる。

  python eyemaker.py apply   <キャラのフォルダ>            … 作った物を out/ に入れる(ld.py build が最後に呼ぶ。数秒)
  python eyemaker.py restore <キャラのフォルダ>            … out/ を、作る前の組み立てに戻す
  python eyemaker.py build   <キャラのフォルダ>            … ld.py build と apply を続けて行う(python ld.py build と同じ)
  python eyemaker.py import  <キャラのフォルダ> <書き出し.json> … 1枚版の画面で保存したファイルを取り込む
  python eyemaker.py data    <キャラのフォルダ> <出力.json>  … 画面へ渡す物をファイルにする(試験用)
  python eyemaker.py page    <出力.html> <キャラのフォルダ>...  … ダブルクリックで開ける1枚版の画面を作る

目・眉・口の絵を描く計算は画面側(ui/eyemaker/core.js)だけにある。ここは、描き終わった絵を受け取って入れる。
色だけは、組み立て直した時にも塗り直せるように、同じ式をここにも持つ(tone)。キャラ名では分けない。

置き場所:
  chars/<名前>/eyemaker/          … 人が作った物。design.json(つまみの値)・eyes.json(部品の枠とまぶたの線)・eye_*/brow_*/mouth_*.png。変えた部位だけ入る
  chars/<名前>/out/作る前/         … 作る前の組み立ての控え。書き出した時に自動で作る。消しても、組み立て直せば戻る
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


# ------------------------------------------------------------------ 作る前の組み立て(控え)
CHECKS = ('check_合成.png', 'check_全体.png', 'check_口.png', 'quality.json', 'report.md')
LAYOUT = ('ld_face.json', 'rough_layout.json')


def _paths(cdir):
    o = P(cdir, 'out'); return dict(out=o, unity=P(o, 'unity'), parts=P(o, 'unity', 'Parts'), lay=P(o, 'unity', 'Layout'),
                                    face=P(o, 'unity', 'Layout', 'ld_face.json'), rough=P(o, 'unity', 'Layout', 'rough_layout.json'),
                                    layers=P(o, 'layers'), keep=P(o, '作る前'), old_keep=P(o, '目の元'), mine=P(cdir, 'eyemaker'))


def _mirror(src, dst):
    """src の中のファイルと同じ物だけが dst にあるようにする"""
    os.makedirs(dst, exist_ok=True); have = set(os.listdir(src))
    for f in os.listdir(dst):
        if f not in have and os.path.isfile(P(dst, f)): os.remove(P(dst, f))
    for f in have:
        if os.path.isfile(P(src, f)): shutil.copy(P(src, f), P(dst, f))


def _ready(p):
    if not os.path.exists(p['face']): raise ValueError('まだ組み立てていません。先に「作る」を押してください。')
    face = _read(p['face'])
    if len(face.get('eyes') or []) != 2: raise ValueError('このキャラは、組み立てた結果に両目がありません。先に目の素材を確かめてください。')
    return bool(face.get('eyemaker'))


def _source(cdir):
    """作る前の組み立てがある所。作った物を入れた後は控え(out/作る前)、入れる前は out/ そのもの。読むだけで、何も書かない"""
    p = _paths(cdir); made = _ready(p)
    if not made: return p
    if os.path.exists(P(p['keep'], 'Layout', 'ld_face.json')):
        k = p['keep']; return dict(p, layers=P(k, 'layers'), parts=P(k, 'Parts'), face=P(k, 'Layout', 'ld_face.json'), rough=P(k, 'Layout', 'rough_layout.json'))
    if os.path.exists(P(p['old_keep'], 'eyes.json')): _restore_old(p); return p
    raise ValueError('作る前の控えがありません。もう一度組み立ててください。')


def _restore_old(p):
    """最初の版(目だけの画面)の控え out/目の元 から、作る前の目に戻す"""
    k = _read(P(p['old_keep'], 'eyes.json')); face, rough = _read(p['face']), _read(p['rough'])
    for d, s in ((p['parts'], p['old_keep']), (p['layers'], P(p['old_keep'], 'layers'))):
        for f in os.listdir(d):
            if f.startswith('eye_') and f.endswith('.png'): os.remove(P(d, f))
        for f in os.listdir(s):
            if f.startswith('eye_') and f.endswith('.png'): shutil.copy(P(s, f), P(d, f))
    face['eyes'] = k['eyes']; face.pop('eyemaker', None); _swap_items(rough, 'eye_', k['items'])
    _write(p['face'], face); _write(p['rough'], rough, indent=1)
    for n in CHECKS:
        if os.path.exists(P(p['old_keep'], n)): shutil.copy(P(p['old_keep'], n), P(p['out'], n))


def _keep(cdir):
    """入れる前に、out/ を「作る前」にそろえる。作った物が入っていれば控えから戻し、入っていなければ控えを取り直す"""
    s = _source(cdir); p = _paths(cdir); k = p['keep']
    if s['layers'] != p['layers']: _put_back(p); return p
    tmp = k + '_新'; shutil.rmtree(tmp, ignore_errors=True); os.makedirs(P(tmp, 'Layout'))
    _mirror(p['layers'], P(tmp, 'layers')); _mirror(p['parts'], P(tmp, 'Parts'))
    for n in LAYOUT: shutil.copy(P(p['lay'], n), P(tmp, 'Layout', n))
    for n in CHECKS:
        if os.path.exists(P(p['out'], n)): shutil.copy(P(p['out'], n), P(tmp, n))
    shutil.rmtree(k, ignore_errors=True); os.rename(tmp, k)
    return p


def _put_back(p):
    k = p['keep']; _mirror(P(k, 'layers'), p['layers']); _mirror(P(k, 'Parts'), p['parts'])
    for n in LAYOUT: shutil.copy(P(k, 'Layout', n), P(p['lay'], n))
    for n in CHECKS:
        if os.path.exists(P(k, n)): shutil.copy(P(k, n), P(p['out'], n))


def _swap_items(rough, prefix, items):
    """rough_layout の、名前が prefix で始まる部品を入れ替える(並び順の位置は変えない)"""
    at = next((i for i, t in enumerate(rough['items']) if t['name'].startswith(prefix)), 0)
    rest = [t for t in rough['items'] if not t['name'].startswith(prefix)]
    rough['items'] = rest[:at] + items + rest[at:]


def base_hash(p):
    h = hashlib.sha1()
    for n in sorted(os.listdir(p['parts'])):
        if n.startswith(('eye_', 'brow_', 'mouth_', 'face_base')): h.update(n.encode()); h.update(open(P(p['parts'], n), 'rb').read())
    f = _read(p['face']); h.update(json.dumps([f['eyes'], f.get('brows')], sort_keys=True).encode())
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
        f = P(p['parts'], f'eye_{k}_{s}.png')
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


# ------------------------------------------------------------------ 色のまとまり
# 絵の中の色を「髪・肌・服の色ごと」に見分ける。部品の名前(髪・顔・それ以外)と、絵から測った色だけで決める(キャラ名では分けない)。
# 色を変える式は、画面(ui/eyemaker/core.js の EM.tone)と同じ。片方を直したら、もう片方も直す(check/color.js で同じになるか比べる)
_M1 = np.array([[.4122214708, .5363325363, .0514459929], [.2119034982, .6806995451, .1073969566], [.0883024619, .2817188376, .6299787005]])
_M2 = np.array([[.2104542553, .793617785, -.0040720468], [1.9779984951, -2.428592205, .4505937099], [.0259040371, .7827717662, -.808675766]])
_I2 = np.array([[1, .3963377774, .2158037573], [1, -.1055613458, -.0638541728], [1, -.0894841775, -1.291485548]])
_I1 = np.array([[4.0767416621, -3.3077115913, .2309699292], [-1.2684380046, 2.6097574011, -.3413193965], [-.0041960863, -.7034186147, 1.707614701]])
_F = np.array([.7, 2.2, 2.2], np.float32)          # 明るさより、色みの違いを大きく見る
NONE, HAIR, SKIN, EAR, CLOTH = 0, 1, 2, 3, 4       # まとまりの番号。服は 4 から


def oklab(c):
    c = np.asarray(c, np.float64); l = np.where(c <= .04045, c / 12.92, ((np.maximum(c, 0) + .055) / 1.055) ** 2.4); return np.cbrt(l @ _M1.T) @ _M2.T
def _okrgb(q):
    l = (np.asarray(q, np.float64) @ _I2.T) ** 3 @ _I1.T; return np.where(l <= .0031308, 12.92 * l, 1.055 * np.maximum(l, 1e-12) ** (1 / 2.4) - .055)
def _hex(q): return '#%02x%02x%02x' % tuple(int(v * 255 + .5) for v in np.clip(_okrgb(q), 0, 1))
def _rgbhex(h): return np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])
def _is_color(c): return isinstance(c, str) and len(c) == 7 and c[0] == '#' and all(t in '0123456789abcdefABCDEF' for t in c[1:])


def _kin(m, q):
    """色 q が、まとまりの中心の色 m と同じ生地(明るい所・影)か。同じなら近さ、違えば 9"""
    dl = q[0] - m[0]; cm, cq = float(np.hypot(m[1], m[2])), float(np.hypot(q[1], q[2])); dc = float(np.hypot(m[1] - q[1], m[2] - q[2]))
    h = abs(np.degrees(np.angle(complex(m[1], m[2]) * complex(q[1], -q[2]))))
    if m[0] > .85 and .012 < cm <= .05 and h < 28 and -.22 < dl < .1 and cq < .085: return h / 40 + abs(dl) / .3      # うすい色の布の、色の付いた影
    if cm > .05:
        if cq <= .03: return 9
        return h / 26 + abs(dl) / .32 if h < 26 and -.32 < dl < .3 and cq > .4 * cm * (1 if dl > 0 else .6) else 9
    dn, up = (.3, .2) if m[0] > .8 else (.16, .2) if m[0] < .45 else (.22, .18)
    return dc / .05 + abs(dl) / .25 if cq <= .055 and dc < .045 and -dn < dl < up else 9


def _kmeans(x, k):
    x = np.asarray(x, np.float32)
    if len(x) > 40000: x = x[np.linspace(0, len(x) - 1, 40000).astype(int)]
    k = min(k, len(x)); cv2.setRNGSeed(1)
    _, lb, c = cv2.kmeans(x * _F, k, None, (3, 50, 1e-5), 2, cv2.KMEANS_PP_CENTERS)
    return c / _F, np.bincount(lb.ravel(), minlength=k) / len(x)


def _bundle(x, k):
    """色を、生地ごとのまとまり(中心の色 main と、明るい所・影の色 c)に分ける。多い順"""
    if len(x) < 60: return []
    c, n = _kmeans(x, k); G = []
    for i in np.argsort(-n):
        if n[i] <= 0: continue
        d = [min(_kin(g['main'], c[i]), _kin(c[i], g['main'])) for g in G]; j = int(np.argmin(d)) if d else -1
        if d and d[j] < 9: G[j]['c'].append(c[i]); G[j]['n'] += float(n[i])
        else: G.append(dict(main=c[i], c=[c[i]], n=float(n[i])))
    return sorted(G, key=lambda g: -g['n'])


def _near(q, pal, w=(.7, 2.2, 2.2)):
    out = np.full(q.shape[:-1], 1e9, np.float32); w = np.array(w, np.float32); q = q.astype(np.float32) * w
    for c in pal: out = np.minimum(out, ((q - np.asarray(c, np.float32) * w) ** 2).sum(-1))
    return np.sqrt(out)


def _color_name(q):
    l, c, h = float(q[0]), float(np.hypot(q[1], q[2])), float(np.degrees(np.arctan2(q[2], q[1]))) % 360
    if c < .035: return '白' if l > .88 else '黒' if l < .42 else '灰色'
    if l < .5 and 35 < h < 110: return '茶色'
    for lim, n in ((12, '桃色'), (38, '赤' if l < .72 else '桃色'), (72, '橙'), (112, '黄色'), (165, '緑'), (225, '青緑' if l < .6 else '水色'), (285, '青' if l < .72 else '水色'), (330, '紫'), (361, '桃色')):
        if h < lim: return n


def _edges(rgb, on, lab):
    """2つのまとまりの境目の画素(色が混ざった所)を、「どちらが何割か」で持つ。戻り値 RGB = まとまり1, まとまり2, 2の割合"""
    out = np.zeros(lab.shape + (3,), np.uint8); out[..., 0] = lab
    ids = [i for i in np.unique(lab[on]) if i]; k3, k7 = np.ones((3, 3), np.uint8), (7, 7); S = {}; lu = np.where(on, rgb.mean(2), 9.).astype(np.float32); low = cv2.erode(lu, k3)
    for i in ids + [0]:
        m = on & (lab == i); core = cv2.erode(m.astype(np.uint8), k3).astype(np.float32)
        n = cv2.boxFilter(core, -1, k7, normalize=False); S[i] = (m, n, cv2.boxFilter(rgb.astype(np.float32) * core[..., None], -1, k7, normalize=False) / np.maximum(n, 1)[..., None])
    for i in ids + [0]:
        near = cv2.dilate(S[i][0].astype(np.uint8), k3, iterations=2) > 0
        for j in ids + [0]:
            if i == j or (i == 0 and j == 0): continue
            z = S[j][0] & near & (S[i][1] > 0) & (S[j][1] > 0) & (out[..., 2] == 0)      # j に入った画素のうち、i が混ざっている物
            if not z.any(): continue
            a, b, c = S[j][2][z], S[i][2][z], rgb[z]; v = b - a; vv = (v ** 2).sum(1); t = ((c - a) * v).sum(1) / np.maximum(vv, 1e-6)
            r = np.abs(c - a - np.clip(t, 0, 1)[:, None] * v).max(1); ok = (vv > .01) & (r < .1) & (t > .06)
            yy, xx = np.nonzero(z); A, B = np.full(len(yy), j, np.uint8), np.full(len(yy), i, np.uint8); al, bl, m = a.mean(1), b.mean(1), low[z]
            # 濃い服のふちに、服よりもっと濃い線がある時: 混ざっている相手は服ではなく線なので、その割合は色を変えない(白黒を入れ替えた時に、線が点々に切れないように)
            ln = (np.minimum(al, bl) < .3) & (m < np.minimum(al, bl) - .035); t = np.where(ln, np.clip(np.where(al < bl, (c.mean(1) - m) / np.maximum(bl - m, .05), (al - c.mean(1)) / np.maximum(al - m, .05)), .004, 1), t); A[ln & (al < bl)] = 0; B[ln & (al >= bl)] = 0
            out[yy[ok], xx[ok], 0], out[yy[ok], xx[ok], 1] = A[ok], B[ok]; out[yy[ok], xx[ok], 2] = np.clip(t[ok] * 255, 1, 255).astype(np.uint8)
    return out


def _real(cb, lay, use, skin):
    """服の色のまとまりから、2つの色が混ざっただけの所(境目の細い帯)と、ごく小さい物を外す"""
    keep = [g for g in cb if g['n'] >= .015]
    for g in sorted(keep, key=lambda g: g['n'])[:]:
        if g['n'] > .12 or len(keep) < 3: continue
        n = k = 0
        for name, v in lay.items():
            if not use(name): continue
            z = v['vis'] & ~skin(v['q']); d = [_near(v['q'], h['c']) for h in keep]; j = next(i for i, h in enumerate(keep) if h is g)
            m = (z & (d[j] <= np.minimum.reduce(d))).astype(np.uint8); n += int(m.sum()); k += int(cv2.erode(m, np.ones((5, 5), np.uint8)).sum())
        rgb = lambda h: np.clip(_okrgb(np.array(h['main'], np.float64)), 0, 1); c = rgb(g); mixed = False
        for a in keep:
            for b in keep + [None]:
                if a is g or b is g or a is b: continue
                p, q = rgb(a), rgb(b) if b else np.array([.99, .9, .82]); t = np.clip((c - p) @ (q - p) / max((q - p) @ (q - p), 1e-6), 0, 1); mixed |= .12 < t < .88 and np.abs(p + t * (q - p) - c).max() < .11
        if k < .02 * n or (mixed and k < .3 * n): keep = [h for h in keep if h is not g]
    return keep


def color_groups(s):
    """作る前の部品から、色のまとまりと、部品ごとの印(どの画素がどのまとまりか)を作る。
    戻り値: (まとまりの一覧, {部品名: (箱, 印 h×w×3, 絵のある所)})"""
    st = _stack(s); lay = {}; cover = None
    for n, o, rc in reversed(st):
        f = P(s['layers'], n + '.png')
        if n.startswith(('eye_', 'brow_', 'mouth', 'shadow_')) or rc or not os.path.exists(f): continue
        x = _png(f); cover = np.zeros(x.shape[:2], bool) if cover is None else cover; b = L.bbox(x[..., 3], .004)
        if b is None: continue
        x = x[b[1]:b[3], b[0]:b[2]]; cv_ = cover[b[1]:b[3], b[0]:b[2]]; a = x[..., 3]; q = oklab(x[..., :3]).astype(np.float32); on = a > .5
        l = np.where(on, q[..., 0], .9).astype(np.float32); line = on & (cv2.morphologyEx(l, cv2.MORPH_CLOSE, np.ones((9, 9))) - q[..., 0] > .10) & (q[..., 0] < .62) & ((np.hypot(q[..., 1], q[..., 2]) < .09) | (q[..., 0] < .4))      # 細くて濃い色の飾り(赤い縁取りなど)は、線にしない
        lay[n] = dict(x=x, b=b, q=q, on=on, line=line, vis=(a > .9) & ~cv_ & ~line); cover[b[1]:b[3], b[0]:b[2]] |= on
    if 'face_base' not in lay: return [], {}
    pick = lambda f: np.concatenate([v['q'][v['vis']] for n, v in lay.items() if f(n)] + [np.zeros((0, 3), np.float32)])
    is_hair, is_skin, is_ear = (lambda n: n.startswith('hair_')), (lambda n: n in ('face_base', 'neck')), (lambda n: n.startswith('ear_'))
    # 肌: 顔と首の、見えている所の色
    f = pick(lambda n: n == 'face_base'); f = f if len(f) else lay['face_base']['q'][lay['face_base']['on']]
    m = np.median(f[f[:, 0] >= np.median(f[:, 0])], 0); sk = pick(is_skin); sk = sk[(np.hypot(sk[:, 1] - m[1], sk[:, 2] - m[2]) < .08) & (sk[:, 0] > m[0] - .35)]
    turn = lambda q: np.abs(np.degrees(np.angle((q[..., 1] + 1j * q[..., 2]) * complex(m[1], -m[2]))))          # 肌の色みとの向きの差(ほおの赤みと、桃色の服を分ける)
    sk = sk[turn(sk) < np.where(sk[:, 0] > m[0] - .08, 20, 60)]; pal = _kmeans(sk if len(sk) > 50 else np.repeat(m[None], 50, 0), 10)[0]; cs = float(np.hypot(m[1], m[2]))
    skin = lambda q: (_near(q, pal, (.5, 1, 1)) < .02) & (turn(q) < np.clip(24 + 250 * (m[0] - .06 - q[..., 0]), 24, 60)) & (np.hypot(q[..., 1], q[..., 2]) > .6 * cs)
    G = {SKIN: dict(kind='skin', main=m, c=list(pal))}
    hv = pick(is_hair); hb = _bundle(hv[~skin(hv)], 12) if len(hv) else []
    if hb: G[HAIR] = dict(kind='hair', main=hb[0]['main'], c=hb[0]['c'])
    rest = pick(lambda n: not (is_hair(n) or is_skin(n) or is_ear(n))); cb = _bundle(rest[~skin(rest)], 18) if len(rest) else []
    cb = _real(cb, lay, lambda n: not (is_hair(n) or is_skin(n) or is_ear(n)), skin)
    for i, g in enumerate(cb[:5]): G[CLOTH + i] = dict(kind='cloth', main=g['main'], c=g['c'], share=round(g['n'], 3))
    cl = [i for i in G if i >= CLOTH]; labs = {}
    for n, v in lay.items():
        q, on, line = v['q'], v['on'], v['line']; lb = np.zeros(on.shape, np.uint8); far = np.full(on.shape, 9., np.float32)
        if is_skin(n): ids = [SKIN]
        elif is_ear(n): ids = [HAIR] if HAIR in G else []
        elif is_hair(n): ids = ([HAIR] if HAIR in G else []) + cl
        else: ids = cl
        for i in ids:
            d = _near(q, G[i]['c'])
            if is_hair(n) and i >= CLOTH: d = d + .06 + (9 if _kin(G[HAIR]['main'], G[i]['main']) < 9 else 0)    # 髪の部品の中の飾り。髪と似た色の服とは分けない
            lb = np.where(d < far, i, lb).astype(np.uint8); far = np.minimum(far, d)
        lim = .5 if is_skin(n) or is_hair(n) else .16                                      # 服の中で、どの色とも遠い所(小さな金具など)は変えない
        lb[far > lim] = 0
        if is_ear(n): lb[(lb == HAIR) & (far < .3)] = EAR
        elif not is_hair(n) and not is_skin(n): 
            # 肌: 顔の色に近い所と、そこから続いている肌の影(指先など。服の色にもっと近い所は服のまま)
            s0 = skin(q) & on; hy = np.hypot(q[..., 1], q[..., 2]); more = on & ~line & (turn(q) < 34) & (hy > .7 * cs) & (hy < 3.2 * cs) & (q[..., 0] > m[0] - .4) & (far > .045)
            k, cc, sta, _ = cv2.connectedComponentsWithStats((s0 | more).astype(np.uint8), connectivity=4); own = np.bincount(cc[s0], minlength=k); ok = own >= np.maximum(20, .35 * sta[:, 4]); ok[0] = False; lb[ok[cc]] = SKIN
            nc = np.stack([_near(q, G[i]['c']) for i in cl]).argmin(0) if cl else None          # 服に囲まれた、小さな肌色の所(うすい色の服の光・模様)は服
            for i in cl + ([SKIN] if cl else []):                                          # 肌に囲まれた、肌と似た色の所(ひざや手の赤み)も肌
                k, cc, sta, _ = cv2.connectedComponentsWithStats((on & ~line & (lb == i)).astype(np.uint8), connectivity=8)
                for j in np.nonzero(sta[:, 4] < 1500)[0]:
                    if j == 0 or sta[j, 4] < 6: continue
                    x0, y0, w0, h0 = sta[j, :4]; sl = (slice(max(0, y0 - 3), y0 + h0 + 3), slice(max(0, x0 - 3), x0 + w0 + 3)); c0 = cc[sl] == j; ring = (cv2.dilate(c0.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0) & ~c0 & on[sl] & ~line[sl]
                    if ring.sum() > 8 and i != SKIN and (lb[sl][ring] == SKIN).mean() > .7 and _near(np.median(q[sl][c0], 0), pal, (.5, 1, 1)) < .09: lb[sl][c0] = SKIN
                    if ring.sum() > 8 and i == SKIN and (lb[sl][ring] >= CLOTH).mean() > .7: lb[sl][c0] = np.array(cl, np.uint8)[nc[sl][c0]]
            for i in cl:                                                                   # 線の向こうが肌の、くすんだ肌色の小さな所(指先・そでの影の中の腕・すその影の中の脚)は肌
                k, cc, sta, _ = cv2.connectedComponentsWithStats((on & ~line & (lb == i)).astype(np.uint8), connectivity=4)
                for j in np.nonzero(sta[:, 4] < 4000)[0]:
                    if j == 0 or sta[j, 4] < 6: continue
                    x0, y0, w0, h0 = sta[j, :4]; sl = (slice(max(0, y0 - 5), y0 + h0 + 5), slice(max(0, x0 - 5), x0 + w0 + 5)); c0 = cc[sl] == j; t = np.median(q[sl][c0], 0); hc = float(np.hypot(t[1], t[2])) / cs
                    if turn(t) > (55 if t[0] < m[0] - .12 else 40) or not .8 < hc < 2.3: continue     # 影の中の肌は、赤みへ寄る
                    ring = (cv2.dilate(c0.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0) & ~c0 & on[sl] & ~line[sl]
                    if ring.sum() > 8 and (lb[sl][ring] == SKIN).mean() > .35: lb[sl][c0] = SKIN
        # 線は、いちばん近い塗りのまとまりに入れる。小さなごみは、まわりに合わせる
        fill = on & ~line; lb[~fill] = 0
        for i in np.unique(lb[fill]):
            k, cc, sta, _ = cv2.connectedComponentsWithStats((fill & (lb == i)).astype(np.uint8), connectivity=8); tiny = np.zeros(k, bool); tiny[1:] = sta[1:, 4] < 10; fill &= ~tiny[cc]
        if fill.any():
            _, idx = cv2.distanceTransformWithLabels((~fill).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
            tab = np.zeros(idx.max() + 1, np.uint8); tab[idx[fill]] = lb[fill]; lb = np.where(fill, lb, tab[idx]).astype(np.uint8)
        v['lb'] = lb; labs[n] = (v['b'], _edges(v['x'][..., :3], on, lb), on)
    if any((v['lb'] == EAR).any() for v in lay.values()): G[EAR] = dict(kind='ear', main=G[HAIR]['main'], c=G[HAIR]['c'])
    out = []
    for i in sorted(G):
        g = G[i]; a = np.concatenate([v['q'][v['on'] & (v['lb'] == i) & v['vis']] for v in lay.values()]); al = np.concatenate([v['q'][v['on'] & (v['lb'] == i)][:, 0] for v in lay.values()])
        if len(a) < 40:
            if i >= CLOTH or not len(al): continue
            a = np.concatenate([v['q'][v['on'] & (v['lb'] == i)] for v in lay.values()])
        v0, v1 = np.percentile(a[:, 0], [50, 85]); mn = np.median(a[(a[:, 0] >= v0) & (a[:, 0] <= v1 + 1e-6)], 0)     # 光の当たっている塗りの色(影と光の筋は入れない)
        ls, lh, ll = float(np.percentile(a[:, 0], 5)), float(np.percentile(a[:, 0], 98)), float(np.percentile(al, 1))
        ls = min(ls, float(mn[0]) - .03); lh = max(lh, float(mn[0]) + .005); ll = min(max(ll, ls - .05) if ls < .35 else ll, ls - .02)      # 黒い服は、線と塗りの明るさが近い。線をひとまとまりに濃く残す
        r = [round(float(t), 5) for t in mn]; out.append(dict(id=int(i), kind=g['kind'], main=r, ls=round(ls, 5), lh=round(lh, 5), ll=round(max(ll, .0), 5), hex=_hex(r), name=_color_name(r), share=g.get('share')))
    return out, labs


def tone(q, g, to):
    """まとまり g の色 q(OKLab)を、目当ての色 to へ替えた sRGB。明るい所・影・線の順番と段は残す(core.js の EM.tone と同じ式)"""
    q = np.asarray(q, np.float64); m, t = np.array(g['main']), oklab(_rgbhex(to)); sm = lambda a, b, v: (lambda u: u * u * (3 - 2 * u))(np.clip((v - a) / (b - a), 0, 1))
    D, H = m[0] - g['ls'], g['lh'] - m[0]; Dn = max(.055, D * min(1.35, max(.8, (t[0] + .25) / (m[0] + .25))))
    b0 = max(min(t[0], .985 - min(H, .05)), Dn + .13); s0 = b0 - Dn; h1 = min(.995, b0 + H); l1 = max(.02, min(g['ll'] + .15 * (b0 - m[0]), s0 - min(.5 * (g['ls'] - g['ll']), .08) - .015))
    l = np.interp(q[..., 0], [0, max(.001, g['ll']), g['ls'], m[0], max(g['lh'], m[0] + .001), max(1.001, g['lh'] + .002)], [0, l1, s0, b0, h1, min(1., h1 + (1 - min(1., g['lh'])) + .002)])
    c0, ct = float(np.hypot(m[1], m[2])), float(np.hypot(t[1], t[2])); p = float(sm(.012, .045, c0)); ab = q[..., 1:]
    pr = (ab @ m[1:]) / max(c0 * c0, 1e-9); q0 = np.maximum(q[..., 0], .05); dk = l / b0
    k = (np.clip(pr * m[0] / q0, 0, 1.5) * dk)[..., None]; pr = pr[..., None]; g_ = (min(1., .35 + .65 * ct / max(c0, 1e-6)) * np.minimum(1.2, l / q0))[..., None]; kn = ((1 - .5 * np.clip((q[..., 0] - m[0]) / max(1 - m[0], .01), 0, 1)) * np.minimum(1, dk))[..., None]
    new = p * (k * t[1:] + (ab - pr * m[1:]) * g_) + (1 - p) * (kn * t[1:] + (ab - m[1:]) * g_); w = (.35 + .65 * sm(g['ll'], g['ls'], q[..., 0]))[..., None]; new = ab + (new - ab) * w
    lo, hi = np.zeros(q.shape[:-1]), np.ones(q.shape[:-1])                        # 画面に出せない色は、明るさを変えずに色みだけ弱める
    fit = lambda f: np.concatenate([l[..., None], new * f[..., None]], -1); ok = lambda f: (lambda c: ((c >= -.002) & (c <= 1.002)).all(-1))(_okrgb(fit(f))); full = ok(hi)
    for _ in range(8): mid = (lo + hi) / 2; o = ok(mid); lo = np.where(o, mid, lo); hi = np.where(o, hi, mid)
    return np.clip(_okrgb(fit(np.where(full, 1., lo))), 0, 1)


def paint_groups(u8, lab, G, to):
    """u8: RGBA(0〜255)。lab: 印。to: {番号: '#rrggbb'}。変えないまとまりの画素は、1つも変えない"""
    if not to: return u8
    G = {g['id']: g for g in G}; out = u8.copy(); A, B, W = lab[..., 0], lab[..., 1], lab[..., 2]; on = u8[..., 3] > 0; rgb = u8[..., :3]
    for i, c in to.items():
        z = on & (A == i) & (W == 0)
        if z.any(): U, inv = np.unique(rgb[z], axis=0, return_inverse=True); out[..., :3][z] = np.floor(tone(oklab(U / 255.), G[i], c) * 255 + .5).astype(np.uint8)[inv.ravel()]
    z = on & (W > 0) & (np.isin(A, list(to)) | np.isin(B, list(to)))
    if z.any():
        c, a, b, w = rgb[z] / 255., A[z], B[z], (W[z] / 255.)[:, None]; mid = np.full((256, 3), np.nan)
        for i, g in G.items(): mid[i] = np.clip(_okrgb(np.array(g['main'])), 0, 1)
        v = mid[b] - mid[a]; v = np.where(np.isfinite(v), v, 0); ca, cb = np.clip(c - w * v, 0, 1), np.clip(c + (1 - w) * v, 0, 1); da, db = np.zeros_like(c), np.zeros_like(c)
        for i, h in to.items():
            k = a == i; da[k] = tone(oklab(ca[k]), G[i], h) - ca[k]; k = b == i; db[k] = tone(oklab(cb[k]), G[i], h) - cb[k]
        out[..., :3][z] = np.floor(np.clip(c + (1 - w) * da + w * db, 0, 1) * 255 + .5).astype(np.uint8)
    return out


def color_plan(G, color):
    """つまみの色(design.color)を、このキャラのまとまりに当てる。戻り値: ({番号: 色}, 当てられなかった服の色)"""
    c = color or {}; to, miss = {}, []; have = {g['id'] for g in G}
    if _is_color(c.get('hair')) and HAIR in have:
        to[HAIR] = c['hair']
        if c.get('ears') and EAR in have: to[EAR] = c['hair']
    if _is_color(c.get('skin')) and SKIN in have: to[SKIN] = c['skin']
    for f, t in (c.get('cloth') or {}).items():
        if not (_is_color(f) and _is_color(t)): continue
        q = oklab(_rgbhex(f)); d = [(float(np.linalg.norm(oklab(_rgbhex(g['hex'])) - q)), g['id']) for g in G if g['id'] >= CLOTH]
        if d and min(d)[0] < .06: to[min(d)[1]] = t
        else: miss.append(f)
    return to, miss


# ------------------------------------------------------------------ 画面へ渡す
def data(cdir, auto=True):
    """画面が要る物を全部まとめる: 目の奥の絵・手前の絵・色の印(全身)、元絵(顔のまわり)、両目・眉・口の部品"""
    p = _source(cdir); spec = _read(P(cdir, 'spec.json')); rough = _read(p['rough']); face = _read(p['face'])
    W, H = rough['canvasW'], rough['canvasH']
    eyes = [_eye_full(p, e, W, H) for e in sorted(face['eyes'], key=lambda e: e['name'])]
    fb = L.bbox(_png(P(p['layers'], 'face_base.png'))[..., 3], .5); fw, fh = fb[2] - fb[0], fb[3] - fb[1]
    fx = [max(0, int(fb[0] - .45 * fw)), max(0, int(fb[1] - .45 * fh)), min(W, int(fb[2] + .45 * fw)), min(H, int(fb[3] + .4 * fh))]
    for e in eyes: fx = [min(fx[0], e['x']), min(fx[1], e['y']), max(fx[2], e['x'] + e['w']), max(fx[3], e['y'] + e['h'])]
    G, labs = color_groups(p)
    st = [t for t in _stack(p) if not t[0].startswith(('eye_', 'brow_'))]; lo, hi = [t for t in st if t[1] < EYE_ORDER], [t for t in st if t[1] >= EYE_ORDER]
    cu, co = _comp(p, W, H, lo), _comp(p, W, H, hi); a = np.maximum(cu[..., 3], co[..., 3]); bb = L.bbox(a, .02)
    bx = [max(0, min(bb[0] - 6, fx[0])), max(0, min(bb[1] - 6, fx[1])), min(W, max(bb[2] + 6, fx[2])), min(H, max(bb[3] + 6, fx[3]))]
    cut = lambda x, b=bx: x[b[1]:b[3], b[0]:b[2]]
    src = P(cdir, 'source', '立ち絵.png'); ref = _png(src) if os.path.exists(src) else None
    brows = [dict(b, im=_url(np.asarray(Image.open(P(p['parts'], f"brow_{b['name']}.png")).convert('RGBA')))) for b in face.get('brows') or []]
    mi = next((i for i in rough['items'] if i['name'] == 'mouth'), None); mouth = None
    if mi:
        ims = {f[6:-4]: np.asarray(Image.open(P(p['parts'], f)).convert('RGBA')) for f in sorted(os.listdir(p['parts'])) if f.startswith('mouth_') and f.endswith('.png')}
        h, w = ims['closed'].shape[:2]; mouth = dict(x=mi['x'], y=mi['y'], w=w, h=h, layers={k: _url(v) for k, v in ims.items() if v.shape[:2] == (h, w)})
    d = dict(format='ld-eyemaker-data', version=2, name=os.path.basename(os.path.abspath(cdir)), display=spec.get('display') or spec['name'],
             canvas=[W, H], gaze_loss=_gaze_loss(), box=[int(v) for v in bx], facebox=[int(v) for v in fx], base=base_hash(p), under=_url(cut(cu)), over=_url(cut(co)),
             under_map=_url(cut(_flat_map(cu, lo, labs))), over_map=_url(cut(_flat_map(co, hi, labs))), groups=G,
             ref=_url(cut(ref, fx)) if ref is not None else None, brows=brows, mouth=mouth, eyes=[])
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
    d['applied'] = _read(_paths(cdir)['face']).get('eyemaker')
    return d


def _flat_map(comp, names, labs):
    """重ねた絵の、見えている所の印(いちばん上の部品のまとまり)"""
    H, W = comp.shape[:2]; lb = np.zeros((H, W), np.uint8)
    for n, o, rc in names:
        if n not in labs: continue
        b, m, on = labs[n]; lb[b[1]:b[3], b[0]:b[2]][on] = m[..., 0][on]
    return _edges(comp[..., :3], comp[..., 3] > .5, lb)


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
MOUTHS = ('closed', 'smile', 'flat', 'frown', 'a', 'i', 'u', 'e', 'o', 'joy', 'omega', 'chevron', 'smirk')


def save(cdir, body):
    """画面の書き出しを chars/<名前>/eyemaker/ に保存する。変えていない部位は入って来ない。形が違う物は受け取らない"""
    p = _paths(cdir); eyes = body.get('eyes') or []; brows = body.get('brows') or []; mo = body.get('mouth')
    if body.get('format') != 'ld-eyemaker' or [e.get('name') for e in eyes] not in ([], ['L', 'R']): raise ValueError('キャラメイクの書き出しではありません')
    rough = _read(p['rough']); W, H = rough['canvasW'], rough['canvasH']
    if body.get('canvas') and list(body['canvas']) != [W, H]: raise ValueError('別のキャラの書き出しです(絵の大きさが違います)')
    if body.get('char') and body['char'] != os.path.basename(os.path.abspath(cdir)): raise ValueError(f"これは {body['char']} の書き出しです。このキャラには入れません。つまみの値だけを移す時は「レシピ」を使ってください")
    clean, ims, cb, cm = [], {}, [], None
    def box(e, inside=True):
        q = {k: int(e[k]) for k in ('x', 'y', 'w', 'h')}
        if not (0 < q['w'] <= W and 0 < q['h'] <= H) or q['x'] < 0 or q['y'] < 0 or q['x'] + q['w'] > W or q['y'] + q['h'] > H: raise ValueError('部品の枠が絵の外です')
        return q
    def pic(u, q):
        im = _from_url(u)
        if im.shape[:2] != (q['h'], q['w']): raise ValueError('部品の大きさが枠と合いません')
        return im
    for e in eyes:
        q = dict(box(e), xa=int(e['xa']), xb=int(e['xb']), name=e['name'])
        if not 0 <= q['xa'] < q['xb'] < q['w']: raise ValueError('目の枠が絵の外です')
        for k in ('up', 'lo', 'closed'):
            if k == 'closed' and not e.get(k): continue
            v = [float(t) for t in e[k]]
            if len(v) != q['w'] or not np.isfinite(v).all(): raise ValueError('まぶたの線の長さが絵と合いません')
            q[k] = v
        for k, u in (e.get('layers') or {}).items():
            if k in LAYERS and u: ims[f'eye_{k}_{q["name"]}.png'] = pic(u, q)
        for k in ('white', 'iris', 'lash'):
            if f'eye_{k}_{q["name"]}.png' not in ims: raise ValueError('白目・黒目・上まつ毛のどれかがありません')
        clean.append(q)
    for e in brows:
        if e.get('name') not in ('L', 'R'): raise ValueError('眉の名前が違います')
        q = dict(box(e), name=e['name']); q.update({k: int(e[k]) for k in ('inner', 'outer') if k in e}); ims[f'brow_{q["name"]}.png'] = pic(e['im'], q); cb.append(q)
    if mo:
        cm = box(mo); cm['names'] = [k for k in MOUTHS if k in (mo.get('layers') or {})]
        if 'closed' not in cm['names']: raise ValueError('閉じた口の絵がありません')
        for k in cm['names']: ims[f'mouth_{k}.png'] = pic(mo['layers'][k], cm)
    os.makedirs(p['mine'], exist_ok=True)
    for f in os.listdir(p['mine']):
        if f.startswith(('eye_', 'brow_', 'mouth_')) and f.endswith('.png'): os.remove(P(p['mine'], f))
    for n, im in ims.items(): Image.fromarray(im).save(P(p['mine'], n))
    _write(P(p['mine'], 'eyes.json'), dict(eyes=clean, brows=cb, mouth=cm, base=body.get('base')))
    _write(P(p['mine'], 'design.json'), dict(body.get('design') or {}, 使う=True), indent=1)
    return dict(ok=True)


def _mine(p):
    """作った物: (部品の枠, 色)。どちらも無ければ None"""
    f = P(p['mine'], 'design.json')
    if not os.path.exists(f) or not os.path.exists(P(p['mine'], 'eyes.json')): return None
    d = _read(f); c = d.get('color') or {}; e = _read(P(p['mine'], 'eyes.json'))
    has = e.get('eyes') or e.get('brows') or e.get('mouth') or _is_color(c.get('hair')) or _is_color(c.get('skin')) or any((c.get('cloth') or {}).values())
    return (e, c) if d.get('使う', True) and has else None


def enabled(cdir): return _mine(_paths(cdir)) is not None


def apply(cdir):
    """作った目・眉・口・色を out/ に入れる。枠の切り出しやまぶたの線は、ld.py の書き出し(export_unity)をそのまま使う"""
    import ld
    t0 = time.time(); p = _paths(cdir); got = _mine(p); made = _ready(p)
    if got is None:                                        # 何も変えていない書き出し: 作る前と同じ物にする
        if made: _source(cdir); _put_back(p) if os.path.isdir(p['keep']) and _read(p['face']).get('eyemaker') else None
        return dict(ok=True, same=True, before=None, after=None, notes=['変えた所が無いので、作る前と同じです。'], note='変えた所はありません')
    mine, color = got; p = _keep(cdir); base = base_hash(p); notes = []
    rough = _read(p['rough']); face = _read(p['face']); W, H = rough['canvasW'], rough['canvasH']
    G, labs = color_groups(p); to, miss = color_plan(G, color)
    parts, eye, mouth = {}, {}, {}
    def full(n, e):
        f = P(p['mine'], n + '.png')
        if not os.path.exists(f): return None
        x = np.zeros((H, W, 4), np.float32); x[e['y']:e['y'] + e['h'], e['x']:e['x'] + e['w']] = _png(f); return x
    for e in mine.get('eyes') or []:
        s = e['name']; X = np.arange(W)
        for k in LAYERS:
            x = full(f'eye_{k}_{s}', e)
            if x is not None: parts[f'eye_{k}_{s}'] = x
        line = lambda v: np.interp(X, np.arange(e['w']) + e['x'], np.asarray(v) + e['y'])
        eye[s] = dict(up=line(e['up']), lo=line(e['lo']), xa=e['xa'] + e['x'], xb=e['xb'] + e['x'], auto_white=True)
        if e.get('closed'): eye[s]['closed'] = line(e['closed'])
    for e in mine.get('brows') or []:
        x = full('brow_' + e['name'], e)
        if x is None or L.bbox(x[..., 3], .3) is None: notes.append(('画面左' if e['name'] == 'L' else '画面右') + 'の眉の絵が空なので、元の眉のままにしました。')
        else: parts['brow_' + e['name']] = x
    for k in (mine.get('mouth') or {}).get('names', []): mouth['mouth_' + k] = full('mouth_' + k, mine['mouth'])
    if parts or mouth:
        with tempfile.TemporaryDirectory(prefix='ldeye_') as td:
            ld.export_unity(td, parts, mouth, eye, dict(ld.ORDER), dict(hair=[], sway=[]), W, H)
            U = P(td, 'unity'); f = _read(P(U, 'Layout', 'ld_face.json')); items = _read(P(U, 'Layout', 'rough_layout.json'))['items']; made_ = P(U, 'Parts')
            if eye and len(f['eyes']) != 2: raise ValueError('作った目を Unity 用に書き出せませんでした。out は作る前のままです')
            for pre in (['eye_'] if eye else []) + [n for n in parts if n.startswith('brow_')] + (['mouth'] if mouth else []):
                for n in os.listdir(p['parts']):
                    if n.startswith(pre) and n.endswith('.png') and (pre != 'mouth' or n[:-4] in mouth): os.remove(P(p['parts'], n))
                for n in os.listdir(made_):
                    if n.startswith(pre) and n.endswith('.png'): shutil.copy(P(made_, n), P(p['parts'], n))
                _swap_items(rough, pre, [t for t in items if t['name'].startswith(pre)])
            if eye: face['eyes'] = f['eyes']
            nb = {b['name']: b for b in f['brows']}
            for e in mine.get('brows') or []:                 # 眉の動きの基準の幅(短い眉は、絵より広い)
                if e['name'] in nb and e.get('inner', 0) != e.get('outer', 0): b = nb[e['name']]; b['inner'], b['outer'] = e['x'] + e['inner'] - b['x'], e['x'] + e['outer'] - b['x']
            face['brows'] = [nb.get(b['name'], b) for b in face.get('brows') or []]
        if eye:
            for f_ in os.listdir(p['layers']):
                if f_.startswith('eye_') and f_.endswith('.png'): os.remove(P(p['layers'], f_))
        for n, x in {**parts, **mouth}.items(): L.save_rgba(x, P(p['layers'], n + '.png'))
    if to: _paint_out(p, rough, G, labs, to)
    if miss: notes.append('色を変える服の色が、このキャラに見つかりませんでした。「色」の「服」で選び直してください。')
    if mine.get('base') and mine['base'] != base: notes.append('作った後に、元の素材か組み立ての結果が変わっています。画面を開いて、位置を確かめてください。')
    face['eyemaker'] = dict(base=base, design=hashlib.sha1(open(P(p['mine'], 'design.json'), 'rb').read()).hexdigest()[:16])
    _write(p['face'], face); _write(p['rough'], rough, indent=1)
    r = _checks(cdir, p, eye, W, H, notes, [w for w, v in (('目', eye), ('眉', any(n.startswith('brow_') for n in parts)), ('口', mouth), ('色', to)) if v])
    return dict(r, ok=True, sec=round(time.time() - t0, 1), notes=notes)


def _paint_out(p, rough, G, labs, to):
    """色を、組み立ての層(layers/)と Unity 用の部品(Parts/)の両方に塗る。腕を分けた部品は、分ける前の体の印を使う"""
    at = {i['png']: (int(i['x']), int(i['y'])) for i in rough['items']}; H, W = rough['canvasH'], rough['canvasW']; full = {}
    def lab_of(n):
        if n in full: return full[n]
        m = np.zeros((H, W, 3), np.uint8)
        for s in ([n] if n in labs else ['body', 'body_front'] if n.startswith('forearm_') else []):
            if s in labs: b, v, on = labs[s]; z = on | (m[b[1]:b[3], b[0]:b[2]].max(2) == 0); m[b[1]:b[3], b[0]:b[2]][z] = v[z]
        full[n] = m; return m
    for n in labs:
        f = P(p['layers'], n + '.png'); u = np.asarray(Image.open(f).convert('RGBA')); v = paint_groups(u, lab_of(n), G, to)
        if v is not u and (v != u).any(): Image.fromarray(v).save(f)
    for n, (x, y) in at.items():
        f = P(p['parts'], n + '.png')
        if n.startswith(('eye_', 'brow_', 'mouth', 'shadow_')) or not os.path.exists(f): continue
        u = np.asarray(Image.open(f).convert('RGBA')); m = lab_of(n)[y:y + u.shape[0], x:x + u.shape[1]]
        if m.shape[:2] != u.shape[:2]: continue
        v = paint_groups(u, m, G, to)
        if (v != u).any(): Image.fromarray(v).save(f)


def _checks(cdir, p, eye, W, H, notes, what):
    """確認画像・一致率・report.md を、作った物に替えた後の物に書き直す"""
    import ld, ldquality as quality
    from pathlib import Path
    ref = L.Ref(P(cdir, 'source', '立ち絵.png')); files = {f[:-4] for f in os.listdir(p['layers']) if f.endswith('.png')}; st = [t for t in _stack(p) if t[0] in files]; have = {t[0] for t in st}
    st += [(n, ld.ORDER['eye_' + n.split('_')[1]], None) for n in sorted(files) if n.startswith('eye_') and n not in have]
    st = sorted(st, key=lambda t: t[1])
    nomouth = _comp(p, W, H, st); mc = P(p['layers'], 'mouth_closed.png')
    comp = L.over(nomouth, _png(mc)) if os.path.exists(mc) else nomouth
    hole = ref.opaque & (comp[..., 3] < .5)
    whole = round(float((np.abs(comp[..., :3] - ref.rgb).max(2)[ref.opaque & (comp[..., 3] > .5)] <= .1).mean()), 3)
    mouth = {f[:-4]: _png(P(p['layers'], f)) for f in sorted(os.listdir(p['layers'])) if f.startswith('mouth_') and f.endswith('.png')}
    ld.save_checks(p['out'], ref, comp, hole, {}, mouth, eye, None, nomouth)
    L.save_rgba(comp, P(p['out'], 'check_合成.png'))
    rep = open(P(p['keep'], 'report.md'), encoding='utf-8').read() if os.path.exists(P(p['keep'], 'report.md')) else ''
    import re
    old = re.search(r'元絵と同じ色の割合: ([0-9.]+)', rep); before = float(old.group(1)) if old else None
    rep = re.sub(r'(元絵と同じ色の割合: )[0-9.]+', lambda m: m.group(1) + str(whole), rep, count=1)
    rep = re.sub(r'(元絵にあるのに何も無い画素: )[0-9]+', lambda m: m.group(1) + str(int(hole.sum())), rep, count=1)
    face = _read(p['face'])
    sec = ['', '## キャラメイク', f'- {"・".join(what)}は、画面で作った物に替えてあります(作る前の組み立ては out/作る前)。',
           f'- 元絵と同じ色の割合: 作る前 {before} → 今 {whole}(元絵と違う形や色にした時は下がります)'] + \
          [f"- 視線で黒目が動ける範囲({'画面左' if e['name'] == 'L' else '画面右'}の目): {e['gazeMinX']}〜{e['gazeMaxX']}px" for e in face['eyes'] if eye] + [f'- {n}' for n in notes]
    rep = rep.rstrip('\n') + '\n' + '\n'.join(sec) + '\n'
    try:
        res = quality.judge(quality.measure(cdir, whole), quality.limits()); rep = quality.record(Path(p['out']), res, rep)
    except Exception as ex:                       # 検査だけの失敗で、作った物を捨てない
        rep += f'- 部位別の検査ができませんでした({ex})\n'
    open(P(p['out'], 'report.md'), 'w', encoding='utf-8').write(rep)
    return dict(before=before, after=whole)


def restore(cdir, off=True):
    """作る前の組み立てに戻す(控えの写しをそのまま返す)。作った物(eyemaker/)は消さず、「使わない」にするだけ"""
    p = _paths(cdir)
    if off and os.path.exists(P(p['mine'], 'design.json')):
        d = _read(P(p['mine'], 'design.json')); d['使う'] = False; _write(P(p['mine'], 'design.json'), d, indent=1)
    if not os.path.exists(p['face']) or not _read(p['face']).get('eyemaker'): return dict(ok=True, note='もともと作る前の組み立てです')
    if _source(cdir)['layers'] != p['layers']: _put_back(p)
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
            if enabled(a[0]): print('キャラメイク:', json.dumps(apply(a[0]), ensure_ascii=False))
        elif c == 'import': save(a[0], _read(a[1])); print(json.dumps(apply(a[0]), ensure_ascii=False))
        elif c == 'data': _write(a[1], data(a[0]))
        elif c == 'page': open(a[0], 'w', encoding='utf-8').write(html([data(d) for d in a[1:]]))
        else: raise SystemExit(__doc__)
    except ValueError as ex: raise SystemExit(str(ex))
