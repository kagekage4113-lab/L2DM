"""立ち絵(部品と骨)と、脚を分けた素材から、脚・首・背骨を曲げた全身の絵を Python で描く。Unity の LDRigLegs・LDRigNeckSpine と同じ計算(legs_check.sh で頂点を比べてある)"""
import json
import math
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import view as V
from rig import hinge as H, legs as G, neckspine as N   # noqa: E402(view が ld を通す)

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..'))
FONT = next((p for p in ('/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf', 'C:/Windows/Fonts/msgothic.ttc') if os.path.exists(p)), None)


def places(name):
    """キャラの名前(chars の中)か「部品のフォルダ:rig のフォルダ」→ (名前, 部品, rig)"""
    if ':' in name:
        n, p, r = name.split(':')
        return n, p, r
    return name, os.path.join(ROOT, 'chars', name, 'out', 'unity'), os.path.join(ROOT, 'chars', name, 'rig')


def rot(p, a):
    c, q = math.cos(a), math.sin(a)
    return np.array([[c, -q, p[0] - c * p[0] + q * p[1]], [q, c, p[1] - q * p[0] - c * p[1]], [0, 0, 1]])


class Avatar:
    def __init__(self, name, work):
        self.name, parts, rig = places(name)
        self.dir = os.path.join(work, self.name)
        G.write(parts, rig, self.dir, log=lambda m: None)
        self.ls = G.Layers(parts)
        rj = json.load(open(os.path.join(rig, 'rig.json'), encoding='utf-8-sig'))
        self.sk, self.bone = G.skeleton(rj), {p['id']: p['bone'] for p in rj['parts']}
        self.J = json.load(open(os.path.join(self.dir, 'legs.json'), encoding='utf-8'))
        self.legs, self.collar, self.hang = {}, 1., .6      # hang: 首を傾けた時に、髪が重力で下へ垂れる割合(Unity では OpenekoHair が揺れながら行う。ここは止まった時の形の近似)
        self.base, self.pivot = np.array(self.sk['Neck'].head, float), np.array(N.pivot_of(self.sk))
        for q in self.J['legs']:
            L = dict(side=q['id'][-1], hip=q['joints'][0], knee=q['joints'][1], foot=q['joints'][2], tip=q['tip'], half=q['half'])
            im = np.asarray(Image.open(os.path.join(self.dir, q['image'])))
            self.legs[q['id'][-1]] = (V.Part(im, q['box'], G.chain_of(self.sk, L), max(4, round(q['half'][1] / 5))), q)
        self.rest = np.asarray(Image.open(os.path.join(self.dir, 'body_rest.png'))) if self.J['body'] else None
        trunk, step = lambda: H.Chain.from_bones(self.sk, ['Hips', 'Spine', 'Chest'], False), max(4, round(self.ls.H / 180))
        self.bent, self.cut = {}, None
        for it in self.ls.items:
            n = it['name']
            if n == 'body' or n == 'body_front' or n.startswith('forearm'):
                self.bent[n] = V.Part(it['im'], (it['x'], it['y']), trunk(), step)
                if n == 'body' and self.rest is not None:
                    self.cut = V.Part(self.rest[:, ::-1] if it['flip'] else self.rest, (it['x'], it['y']), trunk(), step)
            elif n == 'neck' and 'Neck' in self.sk.index:
                self.bent[n] = V.Part(it['im'], (it['x'], it['y']), H.Chain.from_bones(self.sk, ['Neck', 'Head'], True), max(3, step // 2))
        self.w = N.weights(self.bent['neck'].c.P0, self.J['neck']) if self.J.get('neck') and 'neck' in self.bent else None

    def out(self, side): return 1 if side == 'L' else -1       # 画面の左の脚は、時計回りで外へ開く

    def neck(self, b, start=None):
        c = self.bent['neck'].c
        P = N.column(c.P0 if start is None else start, self.base, self.pivot, N.place(self.base, self.pivot, b[0]), b[0] + b[1])
        return N.hold(c.P0, P, self.w, self.collar) if self.w is not None and self.collar else P

    def motion(self, sp, nk):
        a, b = np.radians(sp), np.radians(nk)
        at = lambda n: self.sk[n].head
        chest = rot(at('Spine'), a[0]) @ rot(at('Chest'), a[1])
        return chest, chest @ rot(at('Neck'), b[0]) @ rot(self.pivot, b[1])

    def layers(self, legs=None, sp=(0, 0), nk=(0, 0), scale=.6, crop=None, force=False):
        """(描く順, 名前, 絵) を手前へ順に返す。legs: {'L':(股,膝,足首),…}(度、画面の時計回りが正)。force: 曲げていなくても脚を分けた絵で描く"""
        x0, y0, x1, y1 = crop or (0, 0, self.ls.W, self.ls.H)
        W, Hh = int((x1 - x0) * scale), int((y1 - y0) * scale)
        legs = legs or {}
        on = bool(self.legs) and (force or any(any(v) for v in legs.values()))
        chest, head = self.motion(sp, nk)

        def flat(im, x, y, M):
            t = cv2.copyMakeBorder(im.astype(np.float32) / 255, 2, 2, 2, 2, cv2.BORDER_CONSTANT)
            t = np.dstack([t[..., :3] * t[..., 3:], t[..., 3]])
            if scale < .8:
                t = cv2.GaussianBlur(t, (0, 0), .35 / scale)
            A = np.array([[scale, 0, -x0 * scale + .5 * scale - .5], [0, scale, -y0 * scale + .5 * scale - .5], [0, 0, 1]]) @ M @ np.array([[1, 0, x - 2], [0, 1, y - 2], [0, 0, 1]])
            return cv2.warpAffine(t, A[:2], (W, Hh), flags=cv2.INTER_LINEAR)
        its = [(i['order'], 0, i['name'], i) for i in self.ls.items]
        if on:
            its += [(q['order'], 1 if k == 'L' else 2, 'leg_' + k, k) for k, (_, q) in self.legs.items()]
        for o, _, n, v in sorted(its, key=lambda q: q[:2]):
            if n.startswith('leg_'):
                p = self.legs[v][0]
                yield o, n, p.draw((W, Hh), np.radians(legs.get(v, (0, 0, 0))), scale, (x0, y0))
                continue
            im = v['im']
            if n == 'body' and on:
                im = self.cut.tex
            bn = self.bone.get(n, 'Head' if v['parent'] in ('head', 'face') else 'Hips')
            if n == 'neck' and n in self.bent and (any(nk) or any(sp)):
                p = self.bent[n]
                P = self.neck(np.radians(nk)) @ chest[:2, :2].T + chest[:2, 2]
                yield o, n, V.draw((W, Hh), p.tex, p.G, P, p.c.tris, p.key, scale, (x0, y0))
            elif n in self.bent and n != 'neck' and any(sp):
                yield o, n, (self.cut if n == 'body' and on else self.bent[n]).draw((W, Hh), np.radians(sp), scale, (x0, y0))
            elif n.startswith('hair') and 'front' not in n and self.hang and (any(nk) or any(sp)):
                tex, G, P, tri = self.droop(im, v['x'], v['y'], head, math.radians(sum(nk) + sum(sp)))
                yield o, n, V.draw((W, Hh), tex, G, P, tri, None, scale, (x0, y0))
            else:
                yield o, n, flat(im, v['x'], v['y'], head if bn in ('Head', 'LeftEye', 'RightEye') else chest if bn in ('Chest', 'UpperChest', 'Neck', 'LeftShoulder', 'RightShoulder') else np.eye(3))

    def droop(self, im, x, y, M, t, step=8):
        """頭と一緒に t だけ傾いた髪を、目の高さから下ほど真下へ戻した網目"""
        h, w = im.shape[:2]
        gx, gy = np.linspace(0, w, w // step + 2), np.linspace(0, h, h // step + 2)
        r = self.sk['Neck'].width
        a = t * (1 - self.hang * N.smooth((gy + y - self.pivot[1] + .6 * r) / (3 * r)))
        dy, m = np.diff(gy), (a[1:] + a[:-1]) / 2
        cx, cy = np.concatenate([[0], np.cumsum(-np.sin(m) * dy)]), np.concatenate([[0], np.cumsum(np.cos(m) * dy)])
        o = M[:2, :2] @ [x + w / 2, y] + M[:2, 2]
        X = gx - w / 2
        P = np.stack([o[0] + cx[:, None] + np.cos(a)[:, None] * X, o[1] + cy[:, None] + np.sin(a)[:, None] * X], -1).reshape(-1, 2)
        i = np.arange(P.shape[0]).reshape(len(gy), len(gx))
        tri = np.concatenate([np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:]], -1).reshape(-1, 3), np.stack([i[:-1, :-1], i[1:, 1:], i[1:, :-1]], -1).reshape(-1, 3)])
        return im, np.stack(np.meshgrid(gx, gy), -1).reshape(-1, 2), P, tri

    def tilt(self, deg, body=.2, neck=.5):
        """頭の傾き(画面での合計)を、胸・首・頭に分ける"""
        b, n = deg * body, deg * (1 - body)
        return dict(sp=(b * .4, b * .6), nk=(n * neck, n * (1 - neck)))

    def draw(self, *a, **k):
        out = None
        for _, _, im in self.layers(*a, **k):
            out = im if out is None else V.over(out, im)
        return out

    def pose(self, hip, knee, foot=0.):
        """両脚を同じ形に: 股は外へが正、膝・足首は「すねが外へ」が正。範囲で止める"""
        R = {}
        for k, (_, q) in self.legs.items():
            s, l = self.out(k), q['limits']
            R[k] = (s * float(np.clip(hip, *l['hip'])), s * float(np.clip(knee, *l['knee'])), s * float(np.clip(foot, *l['foot'])))
        return R


def label(im, t, size=15):
    im = Image.fromarray(im)
    ImageDraw.Draw(im).text((4, 2), t, fill=(20, 20, 30), font=ImageFont.truetype(FONT, size) if FONT else None)
    return np.asarray(im)
