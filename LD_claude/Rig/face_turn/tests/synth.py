"""作り物の組: 正面の部品を、答えの分かっている回転と手描きのぶれで曲げて「斜めの絵」を作る。本物の斜めの絵ではない。

答え(どの画素がどこへ動いたか)が分かるので、対応の精度を px で測れる。
奥行きの形は faceturn.py の最初の当て(prior)とは別の式にして、同じ仮定で当たってしまわないようにする。"""
import os
import sys
from pathlib import Path

os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')   # いくつか並べて動かすため
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'ld'))
from rig import faceturn as ft, keyform as kf   # noqa: E402


class Truth:
    def __init__(self, ch, angle=30., wobble=1.5, seed=0, vertical=False):
        self.ch, self.angle, self.v = ch, angle, vertical; self.rng = np.random.default_rng(seed)
        self.k = {g: self.rng.uniform(.85, 1.15) for g in ch.groups}
        # 手描きのぶれ: なめらかな乱れ(部品ごと)
        self.wob = {g: self._field(wobble) for g in ch.groups}

    def _field(self, amp, n=6):
        f = self.rng.normal(0, 1, (n, n, 2)); f = np.stack([cv2.resize(f[..., c], (self.ch.w, self.ch.h), interpolation=cv2.INTER_CUBIC) for c in (0, 1)], -1)
        return (f / f.std() * amp).astype(np.float32)

    def z(self, g, p):
        R = self.ch.R; X = (p[..., 0] - self.ch.ax) / R; k = ft.kind_of(g); s = self.k[g]
        cy = self.ch.chin - 1.1 * R; Y = (p[..., 1] - cy) / (1.4 * R)
        dome = np.sqrt(np.clip(1.6 - np.clip(np.abs(X), 0, 1.2) ** 2, .05, None)) / np.sqrt(1.6)
        if k in ('eye', 'brow'):
            return R * .74 * s * dome
        if k == 'mouth':
            return R * .84 * s * np.ones_like(X)
        if k == 'face':
            return R * (.72 * s * dome - .10 + .12 * np.clip(Y, -1, 1))
        if k == 'hair_front':
            return R * .9 * s * dome
        if k == 'hair_side':
            return R * (.10 + .10 * s) * np.ones_like(X)
        if k == 'hair_back':
            return -R * .5 * s * dome
        if k == 'other':
            return -R * .75 * s * np.ones_like(X)
        return np.zeros_like(X)

    def move(self, g, p, angle=None, wob=True):
        a = self.angle if angle is None else angle; t = np.deg2rad(a); d = np.zeros(p.shape)
        if g == 'neck':
            L = getattr(self, '_neck', None)
            if L is None:
                res = {'face': dict(lat=_Fn(lambda q: self.move('face', q)))}; self._neck = L = ft.neck_lattice(self.ch, res)
            return L.sample(p) * (a / self.angle)
        if self.v:
            cy = self.ch.ay; y = p[..., 1] - cy; d[..., 1] = -self.z(g, p) * np.sin(t) + y * (np.cos(t) - 1)
        else:
            d[..., 0] = (p[..., 0] - self.ch.ax) * (np.cos(t) - 1) + self.z(g, p) * np.sin(t)
        if wob:
            i = np.clip(p.astype(int), 0, [self.ch.w - 1, self.ch.h - 1]); d = d + self.wob[g][i[..., 1], i[..., 0]] * abs(a / self.angle)
        return d

    def picture(self, groups=None, angle=None, wob=True, redraw=True, behind={}):
        """斜めの絵(立ち絵の大きさ)。groups だけ、または全部。behind = {まとまり: 奥へ回した時の順}"""
        ch = self.ch; c = np.zeros((ch.h, ch.w, 4), np.float32)
        for it in sorted((i for i in ch.items if i['show']), key=lambda i: (behind.get(i['group'], i['order']), i['n'])):
            g = it['group']
            if groups is not None and g not in groups:
                continue
            if g not in ch.groups:
                ft.paste(c, it['pm'], it['x'], it['y']); continue
            h, w = it['img'].shape[:2]; v, t = kf.grid_mesh((it['x'], it['y'], w, h), 4.)
            q = v + self.move(g, v, angle, wob)
            kf.draw_mesh(c, q, t, v - np.array([it['x'], it['y']]), it['pm'])
        im = ft.to_straight(c)
        return self.redraw(im) if redraw else im

    def redraw(self, im):
        """Gemini が描き直した時のような違い: 縮めて戻す(0.795倍)、色のずれ、JPEG のにじみ"""
        s = .795; a = cv2.resize(cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA), (self.ch.w, self.ch.h), interpolation=cv2.INTER_CUBIC)
        rgb = a[..., :3].astype(np.float32) * self.rng.uniform(.96, 1.04, 3) + self.rng.uniform(-4, 4, 3)
        rgb = cv2.imdecode(cv2.imencode('.jpg', np.clip(rgb, 0, 255).astype(np.uint8), [1, 88])[1], 1)
        return np.dstack([rgb, a[..., 3]])


class _Fn:
    def __init__(self, f): self.f = f
    def sample(self, p): return self.f(np.asarray(p, float)[None])[0] if np.ndim(p) == 1 else self.f(p)


def error(ch, truth, key, g):
    """まとまり g の、不透明な画素での動きのずれ(px): 平均と95%"""
    a = ch.group_image(g)[..., 3] >= 128
    if key['groups'][g]['source'] != 'image':
        a &= ch.visible(g) > 0
    y, x = np.nonzero(a)
    if not len(x):                                                   # 正面で全部隠れている部品
        return float('nan'), float('nan'), float('nan')
    i = np.random.default_rng(0).choice(len(x), min(4000, len(x)), replace=False); p = np.stack([x[i] + .5, y[i] + .5], 1)
    e = np.linalg.norm(key['groups'][g]['lat'].sample(p) - truth.move(g, p), axis=1)
    return e.mean(), np.percentile(e, 95), np.linalg.norm(truth.move(g, p), axis=1).mean()


def worn(ch, g):
    """かぶっている物(帽子・ヘッドドレス)か: 前髪の手前に、前髪の幅の半分より広く重なっている。向いても髪の手前のまま"""
    if 'hair_front' not in ch.groups or max(i['order'] for i in ch.groups[g] if i['show']) < max(i['order'] for i in ch.groups['hair_front'] if i['show']):
        return False
    h = ch.group_image('hair_front')[..., 3] >= 128; m = h & (ch.group_image(g)[..., 3] >= 128)
    return m.any(0).sum() > .5 * h.any(0).sum()


def run(name, mode='pair', angle=30., seed=0, wobble=1.5, log=print):
    ch = ft.Char(ROOT / 'chars' / name); T = Truth(ch, angle, wobble, seed)
    lo = lambda g: min(i['order'] for i in ch.groups[g] if i['show'])
    beh = {g: lo('face') - 1 for g in ch.groups if g == ('hair_side_R' if angle > 0 else 'hair_side_L')}     # 奥の横髪は顔の奥
    beh.update({g: lo('hair_back') - 1 for g in ch.groups if ft.kind_of(g) == 'other' and g != 'neck' and 'hair_back' in ch.groups and not worn(ch, g)})   # 頭の後ろの飾りは髪の奥
    src = dict(whole=T.picture(behind=beh))
    if mode == 'pair':
        for g in ch.groups:
            if ft.kind_of(g) in ('hair_front', 'hair_side', 'hair_back', 'face'):
                src[g] = T.picture([g])
    return ch, T, src, ft.make(ch, {f'yaw{round(angle):+d}': src}, log=log)


if __name__ == '__main__':
    import time
    name, mode = sys.argv[1], sys.argv[2]; t0 = time.time()
    ch, T, src, rig = run(name, mode, float(sys.argv[3]) if len(sys.argv) > 3 else 30.); print('R', ch.R, 'ax', ch.ax, 'time', round(time.time() - t0, 1))
    for g in ch.groups:
        if g != 'neck': print(f'{g:14s} ずれ 平均{error(ch, T, rig.keys["yaw"][0], g)[0]:.2f} 95%{error(ch, T, rig.keys["yaw"][0], g)[1]:.2f}  動いた量 {error(ch, T, rig.keys["yaw"][0], g)[2]:.1f}')
    print('orders', rig.orders, ft.check(rig)); out = Path(sys.argv[4] if len(sys.argv) > 4 else '/home/claude/work')
    kf.imwrite(out / f'{name}_{mode}_whole.png', src['whole'])
    s = ft.sheet(rig, 11); kf.imwrite(out / f'{name}_{mode}_sheet.png', np.vstack([np.hstack(s[:6]), np.hstack(s[5:])])); print('time', round(time.time() - t0, 1))
