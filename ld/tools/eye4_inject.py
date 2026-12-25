# -*- coding: utf-8 -*-
"""わざと壊した目で、eye4_check の見逃しと誤検出を数える(Duet_Eye4 用)。

    python tools/eye4_inject.py <作業フォルダ> <キャラのフォルダ> [<キャラのフォルダ> ...] [--json 出力.json]

キャラのフォルダの out/unity を作業フォルダへ写し、片目ずつ次の壊し方を1つだけ入れて測り直す。
元のフォルダは変えない。壊し方の大きさは目の幅・黒目の大きさに対する割合で、キャラごとには変えない。
  目頭の欠け     … 白目の層の、目の開いた所の目頭側の端から目の幅の 18% を消す(黒目の横は残す)
  目尻のはみ出し … 白目の層を目尻側へ目の幅の 12% 延ばし、目の開いた所の下の線も目尻側の半分で 4px 下げる
  黒目の縮小     … 黒目の層を中心のまま 80% にする
  黒目のずれ     … 黒目の層を目尻側へ黒目の幅の 15% ずらす
  まつ毛の輪     … 黒目の層の横と下の縁(幅2px)の色を、上まつ毛の層に写す
  閉じ際の残り   … 上まつ毛の層の、黒目の下の方(中心から黒目の高さの 35% 下)に、黒目の幅の 30%×2px の黒目の色のかけらを置く
見逃し = 壊した目に、その壊し方の判定が出ない。壊す前からその判定が出ていた目は、見分けたことにしない(別に数える)。
正面の絵で見た目が変わらなかった壊し方(瞼や髪の下だけが変わった等)は「正面で見た目が変わらない」として見逃しに数えない(閉じ際の残り・まつ毛の輪は正面で見えなくても数える)。
"""
import os, sys, json, shutil, argparse
import numpy as np, cv2
from PIL import Image
sys.path.insert(0, os.path.dirname(__file__))
import eye4_check as C

DEFECTS = {
    '目頭の欠け': '白目の欠け',
    '目尻のはみ出し': '白目のはみ出し',
    '黒目の縮小': '黒目の大きさ',
    '黒目のずれ': '黒目の位置',
    'まつ毛の輪': 'まつ毛に黒目の輪',
    '閉じ際の残り': '閉じ際に線の下へ絵が残る',
}


def _rd(p): return np.asarray(Image.open(p).convert('RGBA')).astype(np.float32) / 255
def _wr(p, a): Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)).save(p)


def _affine(im, M):
    pm = im.copy(); pm[..., :3] *= pm[..., 3:]
    o = cv2.warpAffine(pm, M, (im.shape[1], im.shape[0]), flags=cv2.INTER_LINEAR, borderValue=0)
    a = o[..., 3:]; o[..., :3] = np.where(a > 1e-4, o[..., :3] / np.maximum(a, 1e-4), 0)
    return o


def inject(U, e, kind, nasal):
    """U = out/unity の写し。e = ld_face.json の目。nasal = 目頭の向き(+1 = 右)"""
    n = e['name']; P = lambda k: os.path.join(U, 'Parts', f'eye_{k}_{n}.png')
    wl, il, ll = _rd(P('white')), _rd(P('iris')), _rd(P('lash'))
    ew = max(1, e['xb'] - e['xa'])
    ib = C._box(il[..., 3] > .5); icx, icy = ib[4], ib[5]; iw, ih = ib[2] - ib[0] + 1, ib[3] - ib[1] + 1
    X = np.arange(wl.shape[1])[None, :]; Y = np.arange(wl.shape[0])[:, None]
    if kind == '目頭の欠け':
        end = e['xb'] if nasal > 0 else e['xa']        # 見えている目の開きの端から(層が瞼の下へ伸びている分では測らない)
        cut = (np.abs(X - end) < .18 * ew) & (np.sign(X - icx) == nasal) & (np.abs(X - icx) > .5 * iw)
        wl[..., 3] *= ~cut; _wr(P('white'), wl)
    elif kind == '目尻のはみ出し':
        d = int(round(.12 * ew)); sg = -nasal
        out = wl.copy()
        for k in range(1, d + 1):
            sh = np.roll(wl, k * sg, 1)
            if sg > 0: sh[:, :k] = 0
            else: sh[:, -k:] = 0
            m = (sh[..., 3] > out[..., 3])[..., None]
            out = np.where(m, sh, out)
        _wr(P('white'), out)
        lo = np.asarray(e['lo'], np.float32); up = np.asarray(e['up'], np.float32)
        side = (np.sign(np.arange(len(lo)) - icx) == sg)
        lo = np.where(side, lo + 4, lo)
        # 目尻の端も目の幅の 12% 外へ(開いた所の端を延ばす)
        if sg > 0:
            xb = min(len(lo) - 1, e['xb'] + d)
            for x in range(e['xb'] + 1, xb + 1): up[x] = up[e['xb']]; lo[x] = lo[e['xb']] + 4
            e['xb'] = xb
        else:
            xa = max(0, e['xa'] - d)
            for x in range(xa, e['xa']): up[x] = up[e['xa']]; lo[x] = lo[e['xa']] + 4
            e['xa'] = xa
        e['lo'] = lo.tolist(); e['up'] = up.tolist()
        return True
    elif kind == '黒目の縮小':
        M = cv2.getRotationMatrix2D((float(icx), float(icy)), 0, .8)
        _wr(P('iris'), _affine(il, M))
    elif kind == '黒目のずれ':
        M = np.float32([[1, 0, -nasal * .15 * iw], [0, 1, 0]])
        _wr(P('iris'), _affine(il, M))
    elif kind == 'まつ毛の輪':
        a = (il[..., 3] > .5).astype(np.uint8)
        band = a.astype(bool) & ~cv2.erode(a, np.ones((5, 5), np.uint8)).astype(bool) & (Y > icy - .15 * ih)
        ll[band] = il[band]; ll[band, 3] = 1
        _wr(P('lash'), ll)
    elif kind == '閉じ際の残り':
        a = (il[..., 3] > .5)
        col = np.median(il[a][:, :3], 0)
        x0, x1 = int(icx - .15 * iw), int(icx + .15 * iw); y0 = int(round(icy + .35 * ih))
        ll[y0:y0 + 2, max(0, x0):x1 + 1, :3] = col; ll[y0:y0 + 2, max(0, x0):x1 + 1, 3] = 1
        _wr(P('lash'), ll)
    return False


def run(work, cdirs):
    rows = []
    for cd in cdirs:
        name = os.path.basename(cd.rstrip('/'))
        ref = os.path.join(cd, 'source', '立ち絵.png')
        base = C.check(cd, ref)
        front0 = {k: v['front'].copy() for k, v in C.LAST.items()}
        for be in base['eyes']:
            for kind, flag in DEFECTS.items():
                W = os.path.join(work, f'{name}_{be["目"]}_{kind}')
                if os.path.exists(W): shutil.rmtree(W)
                shutil.copytree(os.path.join(cd, 'out', 'unity'), os.path.join(W, 'out', 'unity'))
                fp = os.path.join(W, 'out', 'unity', 'Layout', 'ld_face.json')
                face = json.load(open(fp, encoding='utf-8'))
                es = face['eyes']; e = [x for x in es if x['name'] == be['目']][0]
                mid = np.mean([x['x'] + x['irisX'] for x in es]) if len(es) == 2 else None
                nasal = (1 if mid > e['x'] + e['irisX'] else -1) if mid is not None else (1 if e['name'] == 'L' else -1)
                if inject(os.path.join(W, 'out', 'unity'), e, kind, nasal):
                    json.dump(face, open(fp, 'w', encoding='utf-8'), ensure_ascii=False)
                r = C.check(W, ref)
                after = [x for x in r['eyes'] if x['目'] == be['目']][0]
                f1 = C.LAST.get(be['目'], {}).get('front'); f0 = front0.get(be['目'])
                changed = int((np.abs(np.nan_to_num(f1) - np.nan_to_num(f0)).max(2) > .08).sum()) if f0 is not None and f1 is not None else -1
                moved = changed != 0 or kind in ('閉じ際の残り', 'まつ毛の輪')     # この2つは正面では見えず、まばたきで見える
                had = any(f.startswith(flag) for f in be['判定'])
                hit = any(f.startswith(flag) for f in after['判定'])
                new_other = sorted(set(after['判定']) - set(be['判定']) - {'基準内'} - {f for f in after['判定'] if f.startswith(flag)})
                rows.append(dict(キャラ=name, 目=be['目'], 見え方=be.get('見え方'), 壊し方=kind, 判定=flag,
                                 壊す前から出ていた=had, 見分けた=(hit and not had), 見逃し=(not hit and moved),
                                 正面で変わった画素=changed, 正面で見た目が変わらない=not moved,
                                 ほかに増えた判定=new_other))
                shutil.rmtree(W)
    return rows


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('work'); ap.add_argument('cdirs', nargs='+'); ap.add_argument('--json')
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    rows = run(a.work, a.cdirs)
    if a.json: json.dump(rows, open(a.json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for k in DEFECTS:
        rs = [r for r in rows if r['壊し方'] == k]
        print(k, '入れた', len(rs), '見分けた', sum(r['見分けた'] for r in rs), '見逃し', sum(r['見逃し'] for r in rs), '見た目が変わらない', sum(r["正面で見た目が変わらない"] for r in rs),
              '前から', sum(r['壊す前から出ていた'] for r in rs))
