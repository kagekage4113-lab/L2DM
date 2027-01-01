# 手の絵の「指の骨」を、手の絵の型(ld/rig/hands.json)から、キャラに入っている手の絵へ合わせて書き込む。足りない形(ピースなど)の手も作る。
#   python ld/rig/hands.py add <Unity のキャラのフォルダ> [形…]      足りない形の手(peace・good・heart・ok・side)を、キャラの肌と線の色に合わせて作り、場面と rig.json に入れる
#   python ld/rig/hands.py fit <rig.json> <手の絵の型の画像があるフォルダ> [確かめる画像を出すフォルダ]
#   型は、手の絵の原画ごとに1回だけ決める(キャラごとではない)。同じ原画から作った手なら、どのキャラでも大きさ・向き・位置を自動で合わせる。
import json
import math
import os
import re
import sys

import cv2
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, 'hands.json')


def save(x, p):
    """rig.json を、store.py と同じ書き方で書く(点と数字の列は1行)"""
    s = re.sub(r'\[\s*((?:-?[\d.eE+-]+,\s*)+-?[\d.eE+-]+)\s*\]', lambda m: '[' + ', '.join(c.strip() for c in m.group(1).split(',')) + ']' if m.group(1).count(',') in (1, 5, 7) else m.group(0), json.dumps(x, ensure_ascii=False, indent=1))
    open(p, 'w', encoding='utf-8', newline='\n').write(s + '\n')


def key_green(rgb):
    """緑の背景を抜いた不透明度(形を合わせるためだけに使う)"""
    a = rgb.astype(int)
    return ((a[..., 1] - np.maximum(a[..., 0], a[..., 2])) < 60).astype(np.float32)


def sheet(lib, folder):
    out = {}
    for f, s in lib.items():
        im = Image.open(os.path.join(folder, f))
        a = np.asarray(im.convert('RGBA'))
        al = key_green(a[..., :3]) if s.get('green') else a[..., 3] / 255.
        for n, h in s['hands'].items():
            x, y, w, b = h['box']
            out[n] = dict(h, alpha=al[y:y + b, x:x + w], rgba=a[y:y + b, x:x + w], sheet=f)
    return out


def similar(src, dst):
    """src(型)の形を dst(キャラの手)へ重ねる、拡大・回転・移動。下端(手首の切り口)は絵によって長さが違うので、指先の側を重く見る"""
    def pts(a, n=4000):
        ys, xs = np.nonzero(a > .5)
        k = np.random.RandomState(0).permutation(len(xs))[:n]
        return np.stack([xs[k], ys[k]], 1).astype(float)
    dt = cv2.distanceTransform((dst <= .5).astype(np.uint8), cv2.DIST_L2, 5)
    di = cv2.distanceTransform((dst > .5).astype(np.uint8), cv2.DIST_L2, 5)
    H, W = dst.shape
    ys, xs = np.nonzero(dst > .5)
    top = ys.min() + .2 * (ys.max() - ys.min())
    tip = ys > top
    D = np.stack([xs, ys], 1)[tip][::7].astype(float)
    S = pts(src)
    sd = cv2.distanceTransform((src <= .5).astype(np.uint8), cv2.DIST_L2, 5)

    def cost(q):
        s, a, tx, ty = math.exp(q[0]), q[1], q[2], q[3]
        c, n = s * math.cos(a), s * math.sin(a)
        P = S @ np.array([[c, n], [-n, c]]) + [tx, ty]
        ui, vi = np.clip(P[:, 0], 0, W - 1).astype(int), np.clip(P[:, 1], 0, H - 1).astype(int)
        over = dt[vi, ui] + np.abs(P[:, 0] - ui) + np.abs(P[:, 1] - vi)
        k = P[:, 1] > top
        over = over[k]                                          # 手首の先(腕の側)は切ってあるので見ない
        if len(over) < 200:
            return 99.
        R = (D - [tx, ty]) @ np.array([[c, -n], [n, c]]) / s ** 2
        h, w = src.shape
        ui, vi = np.clip(R[:, 0], 0, w - 1).astype(int), np.clip(R[:, 1], 0, h - 1).astype(int)
        miss = (sd[vi, ui] + np.abs(R[:, 0] - ui) + np.abs(R[:, 1] - vi)) * s
        return np.minimum(over, 12).mean() + np.minimum(miss, 12).mean()
    from scipy.optimize import minimize
    tries = []
    low = lambda a: np.argwhere(a > .5)[:, ::-1].astype(float)
    Ps, Pd = low(src), low(dst)
    w0 = np.ptp(Pd[:, 0]), np.ptp(Pd[:, 1])
    for ang in np.radians(np.arange(-20, 61, 10)):
        for s0 in (.18, .23, .28, .34, .42, .52):
            c, n = s0 * math.cos(ang), s0 * math.sin(ang)
            Q = Ps[::50] @ np.array([[c, n], [-n, c]])
            e = Q[:, 1].max()
            t = Pd[Pd[:, 1] > Pd[:, 1].max() - .5 * w0[1]].mean(0) - Q[Q[:, 1] > e - .5 * w0[1]].mean(0)
            q = np.array([math.log(s0), ang, t[0], t[1]])
            v = cost(q)
            tries.append((v, q))
    best = None
    for v, q in sorted(tries, key=lambda t: t[0])[:8]:
        r = minimize(cost, q, method='Nelder-Mead', options=dict(maxiter=500, xatol=1e-4, fatol=1e-4, initial_simplex=q + np.vstack([np.zeros(4), np.diag([.08, .08, 6, 6])])))
        if best is None or r.fun < best.fun:
            best = r
    r = best
    return r.fun, r.x


def apply(q, p):
    s = math.exp(q[0])
    c, n = s * math.cos(q[1]), s * math.sin(q[1])
    return [c * p[0] - n * p[1] + q[2], n * p[0] + c * p[1] + q[3]], s


def fit(rig_path, folder, show=None):
    lib = json.load(open(LIB, encoding='utf-8'))['sheets']
    H = sheet({f: s for f, s in lib.items() if not s.get('up')}, folder)
    rig = json.load(open(rig_path, encoding='utf-8'))
    base, tiles = os.path.dirname(rig_path), []
    for p in rig['parts']:
        if not p['id'].startswith('hand_'):
            continue
        for v in p['variants']:
            n = (v.get('swap') or {}).get('name', '')
            t = H.get('default' if n == 'original' else n)
            if t and v['source'].get('kind') == 'hands':      # この道具で作った手は、作る時に指の骨も入れてある
                continue
            if not t or 'fingers' not in t:
                v.pop('fingers', None)
                v.pop('handAngle', None)
                v.pop('handScale', None)
                continue
            im = Image.open(os.path.join(base, v['image'])).convert('RGBA')
            a = np.asarray(im)[..., 3] / 255.
            flip = bool(v.get('flip'))
            e, q = similar(t['alpha'], a)
            F = []
            for f in t['fingers']:
                pts = [apply(q, (f[k], f[k + 1]))[0] for k in range(0, len(f) - 1, 2)]
                r = f[-1] * math.exp(q[0])
                F.append([round(float(c), 2) for c in np.array(pts).ravel()] + [round(r, 2)])
            bx = v['box']
            v['fingers'] = [dict(id=i, points=[round(c + (bx[0] if k % 2 == 0 else bx[1]), 2) if not flip else (round(bx[0] + bx[2] - c, 2) if k % 2 == 0 else round(c + bx[1], 2)) for k, c in enumerate(f[:-1])], radius=f[-1]) for i, f in zip(t['ids'], F)]
            v['handAngle'], v['handScale'] = round(math.degrees(q[1]), 2), round(math.exp(q[0]), 4)
            print('%-8s %-9s 形のずれ %.2f 画素、大きさ %.3f、回転 %.1f 度' % (p['id'], n, e, math.exp(q[0]), math.degrees(q[1])))
            if show:
                k = 4
                g = cv2.resize(np.asarray(Image.alpha_composite(Image.new('RGBA', im.size, (205, 215, 225, 255)), im))[..., :3].copy(), None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
                for c, f in zip(((255, 0, 0), (0, 150, 0), (0, 0, 255), (200, 100, 0), (160, 0, 200)), F):
                    P = (np.array(f[:-1]).reshape(-1, 2) * k).astype(int)
                    cv2.polylines(g, [P.reshape(-1, 1, 2)], False, c, 2)
                    for z in P:
                        cv2.circle(g, tuple(int(i) for i in z), 5, c, -1)
                tiles.append(Image.fromarray(g))
    save(rig, rig_path)
    if show and tiles:
        w, h = max(t.width for t in tiles), max(t.height for t in tiles)
        o = Image.new('RGB', (w * 5, h * ((len(tiles) + 4) // 5)), 'white')
        for i, t in enumerate(tiles):
            o.paste(t, (i % 5 * w, i // 5 * h))
        o.thumbnail((2000, 2000))
        o.save(os.path.join(show, 'fingers.png'))


LEN = .448 / .3135 * 98   # 型の手首の幅 1 に対する大きさ: 型の「Palm」が、HND01 の Open と同じ長さになる割合


def tone(src, ref):
    """明るさの段(256)→ 色。src の明るさの順番を、ref(キャラの手)の同じ順番の所の色に置きかえる。色みはキャラの手から取るので、元の絵の紫がかった影などは残らない"""
    lum = lambda a: a @ np.array([.3, .59, .11])
    q = (np.arange(256) + .5) / 256
    ls, lr = np.sort(lum(src)), lum(ref)
    o = np.argsort(lr)
    n = max(len(o) // 200, 1)
    col = np.stack([np.convolve(np.pad(ref[o, c], n, mode='edge'), np.ones(2 * n + 1) / (2 * n + 1), 'valid') for c in range(3)], 1)
    at = np.interp(np.arange(256), ls + np.arange(len(ls)) * 1e-7, (np.arange(len(ls)) + .5) / len(ls))
    return np.stack([np.interp(at, (np.arange(len(o)) + .5) / len(o), col[:, c]) for c in range(3)], 1)


def make(t, ref, scale, ang, pad=4):
    """型の手を、手首を原点にして、指先がぶら下がる向き ang(真下から時計回り、度)へ回し、色を ref に合わせる。返すのは 絵・左上(手首から)・点の変換"""
    al = np.asarray(t['rgba'])[..., 3:] / 255.
    rgb = np.asarray(t['rgba'])[..., :3].astype(float)
    r = ref.reshape(-1, 4).astype(float)
    k, kr = al.ravel() > .9, r[:, 3] > 230
    lut = tone(rgb.reshape(-1, 3)[k], r[kr, :3])
    L = np.clip(rgb @ np.array([.3, .59, .11]), 0, 255)
    out = np.stack([np.interp(L, np.arange(256), lut[:, c]) for c in range(3)], -1)
    th = math.radians(180 + ang - t['angle'])
    c, n = scale * math.cos(th), scale * math.sin(th)
    M = np.array([[c, -n], [n, c]])
    w0 = np.array(t['wrist'], float)
    ys, xs = np.nonzero(al[..., 0] > .02)
    Q = (np.stack([xs, ys], 1) - w0) @ M.T
    lo = np.floor(Q.min(0)) - pad
    W, H = (np.ceil(Q.max(0)) + pad - lo).astype(int)
    A = np.hstack([M, (-M @ w0 - lo)[:, None]])
    k = 4                                                        # 4倍で描いてから縮める(細い線がぎざぎざにならないように)
    pm = np.dstack([out * al, al * 255]).astype(np.float32)
    big = cv2.warpAffine(pm, A * k, (W * k, H * k), flags=cv2.INTER_AREA if scale * k < 1 else cv2.INTER_LINEAR)
    im = cv2.resize(big, (W, H), interpolation=cv2.INTER_AREA)
    a = im[..., 3:] / 255.
    rgb = np.where(a > 1e-3, im[..., :3] / np.maximum(a, 1e-3), 0)
    return np.dstack([rgb, a * 255]), lo, lambda p: M @ (np.array(p, float) - w0)


def fade_of(ref, x, y, wrist, d):
    """元の手の、手首の先が消えていく所(手首から腕の側への長さ、画素)を測る"""
    a = ref[..., 3] / 255.
    yy, xx = np.mgrid[:a.shape[0], :a.shape[1]]
    s = -((xx + .5 + x - wrist[0]) * d[0] + (yy + .5 + y - wrist[1]) * d[1])
    o = np.abs(-(xx + .5 + x - wrist[0]) * d[1] + (yy + .5 + y - wrist[1]) * d[0]) < 8
    v = [(t, a[o & (np.abs(s - t) < .7)].mean()) for t in range(0, 60) if (o & (np.abs(s - t) < .7)).any()]
    full = max([t for t, q in v if q > .95] or [0])
    gone = min([t for t, q in v if t > full and q < .05] or [full + 8])
    return full, gone


def add(unity, names):
    lib = json.load(open(LIB, encoding='utf-8'))['sheets']
    T = sheet({f: s for f, s in lib.items() if s.get('up')}, os.path.join(HERE, 'hands'))
    rp = os.path.join(unity, 'Rig', 'rig.json')
    rig = json.load(open(rp, encoding='utf-8'))
    ang = measured(rig, 'handAngle')
    k0 = LEN * measured(rig, 'handScale')
    scenes = [os.path.join(unity, f) for f in sorted(os.listdir(unity)) if f.endswith('.unity')]
    for s in 'LR':
        folder = os.path.join(unity, 'Arms', s)
        lp = os.path.join(folder, 'arm_layout.json')
        if not os.path.exists(lp):
            continue
        lay = json.load(open(lp, encoding='utf-8'))
        part = next(p for p in rig['parts'] if p['id'] == 'hand_' + s)
        bone = part['bone']
        d0 = next(h for h in lay['hands'] if h['name'] == 'default')
        v0 = next(v for v in part['variants'] if (v.get('swap') or {}).get('name') == 'default')
        flip, wr = bool(v0.get('flip')), v0['anchors'][bone]
        ref = np.asarray(Image.open(os.path.join(folder, d0['file'])).convert('RGBA'))
        # 絵は L の向きで持っている。左右反転して使う側も、反転する前の向きで考える
        bx = v0['box']
        ox = bx[0] - wr[0] if not flip else -(bx[0] + bx[2] - wr[0])
        down = np.array([-math.sin(math.radians(ang)), math.cos(math.radians(ang))])
        full, gone = fade_of(ref, ox, bx[1] - wr[1], (0, 0), down)
        for n in names:
            t = T[n]
            im, lo, f = make(t, ref, k0 / t['width'], ang)
            H, W = im.shape[:2]
            yy, xx = np.mgrid[:H, :W]
            along = -((xx + .5 + lo[0]) * down[0] + (yy + .5 + lo[1]) * down[1])
            u = np.clip((gone - along) / max(gone - full, 1), 0, 1)
            im[..., 3] *= u * u * (3 - 2 * u)
            ys, xs = np.nonzero(im[..., 3] > 4)
            x0, y0, x1, y1 = max(xs.min() - 1, 0), max(ys.min() - 1, 0), xs.max() + 2, ys.max() + 2
            im = im[y0:y1, x0:x1]
            lo = lo + [x0, y0]
            H, W = im.shape[:2]
            g = Image.fromarray(np.clip(im + .5, 0, 255).astype(np.uint8))
            file = n + '.png'
            g.save(os.path.join(folder, file))
            rel = 'parts/hand_%s/hand=%s.png' % (s, n)
            g.save(os.path.join(unity, 'Rig', rel))
            X = wr[0] + lo[0] if not flip else wr[0] - lo[0] - W
            box = [round(float(X), 2), round(float(wr[1] + lo[1]), 2), float(W), float(H)]
            F = []
            for i, b in zip(t.get('ids', []), t.get('fingers', [])):
                P = [f((b[k], b[k + 1])) for k in range(0, len(b) - 1, 2)]
                F.append(dict(id=i, points=[round(float(c), 2) for p in P for c in (wr[0] + (-p[0] if flip else p[0]), wr[1] + p[1])], radius=round(b[-1] * k0 / t['width'], 2)))
            v = dict(key='hand=' + n, image=rel, at={}, box=box, anchors={bone: wr}, source=dict(kind='hands', file=t['sheet']), fit=None, swap=dict(name=n))
            if F:
                v['fingers'] = F
            if flip:
                v['flip'] = True
            part['variants'] = [q for q in part['variants'] if q['key'] != v['key']] + [v]
            lay['hands'] = [h for h in lay['hands'] if h['name'] != n] + [dict(name=n, file=file, x=round(float(lay['wrist']['x'] + lo[0]), 2), y=round(float(lay['wrist']['y'] + lo[1]), 2), w=W, h=H, order=0)]
            guid = meta(os.path.join(folder, file), os.path.join(folder, d0['file'] + '.meta'))
            old = re.search(r'guid: (\w+)', open(os.path.join(folder, d0['file'] + '.meta'), encoding='utf-8').read()).group(1)
            for sc in scenes:
                put_scene(sc, n, guid, old, (float(lo[0] + W / 2) / 100, -float(lo[1] + H / 2) / 100), (W / 100, H / 100))
            print('hand_%s %-6s %d×%d 画素' % (s, n, W, H))
        nl = '\r\n' if b'\r\n' in open(lp, 'rb').read() else '\n'
        open(lp, 'w', encoding='utf-8', newline=nl).write(json.dumps(lay, ensure_ascii=False, indent=2))
    save(rig, rp)


def measured(rig, key):
    """fit で測った、手の原画(HND01、指先が真下)の向き・大きさ。手ごとのばらつきは真ん中の値にする"""
    a = [v[key] for p in rig['parts'] if p['id'].startswith('hand_') for v in p['variants'] if key in v]
    if not a:
        raise SystemExit('先に fit を流してください(手の向きと大きさが測れていません)')
    return float(np.median(a))


def meta(png, like):
    """Unity の .meta を、隣の手の絵の設定のまま、別の guid で作る(同じ場所・名前なら、いつも同じ guid)"""
    import hashlib
    key = '/'.join(os.path.abspath(png).replace(os.sep, '/').split('/')[-4:])
    g = hashlib.md5(('LD hands ' + key).encode()).hexdigest()
    t = open(like, encoding='utf-8').read()
    t = re.sub(r'(?m)^guid: \w+', 'guid: ' + g, t, count=1)
    t = re.sub(r'spriteID: \w+', 'spriteID: ' + g[:20] + '0' * 12, t)
    open(png + '.meta', 'w', encoding='utf-8', newline='\n').write(t)
    return g


def put_scene(path, name, guid, like, pos, size):
    """場面に、隣の手の絵(like の guid)と同じ設定の絵をもう1枚足し、LDHandSwitch の一覧にも足す。もうあれば、絵と位置だけ直す"""
    import hashlib
    s = open(path, encoding='utf-8').read()
    docs = re.split(r'(?m)^(?=--- )', s)
    at = {re.match(r'--- !u!\d+ &(\d+)', d).group(1): i for i, d in enumerate(docs) if d.startswith('--- ')}
    src = next(i for i, d in enumerate(docs) if d.startswith('--- !u!212 ') and 'guid: ' + like in d)
    go = re.search(r'm_GameObject: \{fileID: (\d+)', docs[src]).group(1)
    tr = re.search(r'component: \{fileID: (\d+)', docs[at[go]]).group(1)
    rid = re.match(r'--- !u!212 &(\d+)', docs[src]).group(1)
    have = next((i for i, d in enumerate(docs) if d.startswith('--- !u!212 ') and 'guid: ' + guid in d), None)
    place = lambda d: re.sub(r'm_LocalPosition: \{[^}]*\}', 'm_LocalPosition: {x: %.6f, y: %.6f, z: 0}' % pos, d)
    siz = lambda d: re.sub(r'm_Size: \{[^}]*\}', 'm_Size: {x: %g, y: %g}' % size, d)
    if have is not None:
        docs[have] = siz(docs[have])
        t2 = re.search(r'component: \{fileID: (\d+)', docs[at[re.search(r'm_GameObject: \{fileID: (\d+)', docs[have]).group(1)]]).group(1)
        docs[at[t2]] = place(docs[at[t2]])
    else:
        b = int(hashlib.md5((guid + os.path.basename(path)).encode()).hexdigest()[:7], 16) + 300000000
        while any(str(b + k) in at for k in range(3)):
            b += 7
        m = {go: str(b), tr: str(b + 1), rid: str(b + 2)}

        def copy(d):
            for k, v in m.items():
                d = re.sub(r'(?<!\d)%s(?!\d)' % k, v, d)
            return d
        new = [re.sub(r'(?m)^  m_Name: .*', '  m_Name: ' + name, copy(docs[at[go]])), place(copy(docs[at[tr]])), siz(copy(docs[src]).replace(like, guid)).replace('m_Enabled: 1', 'm_Enabled: 0')]
        par = re.search(r'm_Father: \{fileID: (\d+)', docs[at[tr]]).group(1)
        docs[at[par]] = docs[at[par]].replace('  m_Father:', '  - {fileID: %s}\n  m_Father:' % m[tr], 1)
        k = next(i for i, d in enumerate(docs) if 'crossedHand:' in d and '{fileID: %s}' % rid in d)
        docs[k] = docs[k].replace('  normalHand:', '  - name: %s\n    renderer: {fileID: %s}\n  normalHand:' % (name, m[rid]), 1)
        docs += [x if x.endswith('\n') else x + '\n' for x in new]
        # 最後に SceneRoots がある時は、その手前に置く
        r = next((i for i, d in enumerate(docs) if d.startswith('--- !u!1660057539 ')), None)
        if r is not None:
            docs.append(docs.pop(r))
    open(path, 'w', encoding='utf-8', newline='\n').write(''.join(docs))


if __name__ == '__main__':
    if sys.argv[1] == 'fit':
        fit(*sys.argv[2:])
    elif sys.argv[1] == 'add':
        add(sys.argv[2], sys.argv[3:] or ['peace', 'good', 'heart', 'ok', 'side'])
