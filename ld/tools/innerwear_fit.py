"""衣装の原型を脚の原型に合わせて、補正前・補正後・輪郭の重ね絵と数値を出す(InnerWear C1/C2 の比べる道具)。

使い方:
  python tools/innerwear_fit.py --legs-src <脚の原本フォルダ> --out <出力先> [--legs leg_L01_v1,...] [--garments iw_P01_v1,...]
  python tools/innerwear_fit.py --legs-src <脚の原本フォルダ> --calibrate      # 基準(P01 と L01 を原本のまま重ねた位置)から DELTA と MARGIN を測る

補正前 = 衣装の原本と脚の原本を、原本のキャンバスのまま重ねた絵(ユーザーが描いた位置)。
補正後 = basematch.innerwear.solve の式で置いた絵。
脚の原本のキャンバスでの位置は、脚の原本を tools/legbase_import.py と同じ式で測り直して求める(脚の原型のファイルは変えない)。
"""
import sys, os, json, argparse
import numpy as np, cv2
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from basematch import registry, innerwear as IW
import legbase_import as LI

REF_GARMENT, REF_LEG = 'iw_P01_v1', 'leg_L01_v1'


def leg_origin(leg_meta, legs_src):
    """脚の原型の leg.png の (0,0) が、原本のキャンバスのどこか(原本の画素)と縮小率。反転の原型は None。"""
    if leg_meta.get('mirrored'): return None
    name = leg_meta['id'].split('_')[1]
    orig = os.path.join(legs_src, 'original') if os.path.isdir(os.path.join(legs_src, 'original')) else legs_src
    f = next((os.path.join(orig, x) for x in os.listdir(orig) if os.path.splitext(x)[0] == name), None)
    if f is None: return None
    rgb = np.asarray(Image.open(f).convert('RGB')).astype(np.float32) / 255
    _, a, _ = LI.key_green(rgb); meas = LI.measure(a)
    x0, y0, x1, y1 = meas['box']
    return dict(x0=max(0, x0 - 4), y0=y0, scale=.5)


def native_T(g, origin):
    """原本のキャンバスのまま重ねた時の 衣装 → 脚の画像 の変換。"""
    tr = g['meta']['transform']; gs = tr['縮小']; cx0, cy0 = tr['切り抜き'][:2]
    k = origin['scale'] / gs
    return dict(s=k, tx=(cx0 - origin['x0']) * origin['scale'], ty=(cy0 - origin['y0']) * origin['scale'])


def calibrate(legs_src):
    gm = {m['id']: m for m in registry.load_all('innerwear')[0]}; lm = {m['id']: m for m in registry.load_all('leg')[0]}
    g = IW.load_garment(gm[REF_GARMENT]); leg = IW.leg_space(lm[REF_LEG]); T = native_T(g, leg_origin(lm[REF_LEG], legs_src))
    cr = T['ty'] + T['s'] * float(g['lm']['crotchBottom'][1])
    delta = (cr - leg['crotch']) / leg['H']
    bd = IW.band_edges(g); Y = np.round(T['ty'] + T['s'] * bd[:, 0]).astype(int)
    ok = (Y >= leg['top']) & (Y <= leg['bottom'])
    ml = leg['L'][Y[ok]] - (T['tx'] + T['s'] * bd[ok, 1]); mr = (T['tx'] + T['s'] * bd[ok, 2]) - leg['R'][Y[ok]]
    margin = float(np.median(np.concatenate([ml, mr]))) / leg['hipw']
    return dict(DELTA=round(float(delta), 4), MARGIN=round(margin, 4), 股のずれpx=round(float(cr - leg['crotch']), 2),
                左の縁px=round(float(np.median(ml)), 2), 右の縁px=round(float(np.median(mr)), 2), 腰の幅px=round(leg['hipw'], 1), 脚の高さpx=leg['H'])


def outline(mask):
    m = mask.astype(np.uint8)
    return (m - cv2.erode(m, np.ones((3, 3), np.uint8))).astype(bool)


def flat(rgba, bg):
    return rgba[..., :3] * rgba[..., 3:] + np.array(bg, np.float32) * (1 - rgba[..., 3:])


PAD = 120


def panel(leg, before, after, title):
    """[補正前 | 補正後 | 輪郭の重ね] を脚の腰〜股の下の範囲で切り出して並べる。leg は余白つき。"""
    big = leg['rgba']
    tiles = []
    for r in (before, after):
        if r is None: tiles.append(np.full(big.shape[:2] + (3,), .5, np.float32)); continue
        tiles.append(flat(IW.compose(big, r[0]), (.62, .62, .62)))
    ov = flat(big, (1, 1, 1)) * .35 + .65
    ov[outline(leg['mask'])] = (0, .65, 0)
    yc = int(round(leg['crotch'] + IW.DELTA * leg['H'])); ov[yc, :, :] = (.6, 0, .6)
    if before is not None: ov[cv2.dilate(outline(before[1]).astype(np.uint8), np.ones((2, 2), np.uint8)).astype(bool)] = (.95, .1, .1)
    ov[cv2.dilate(outline(after[1]).astype(np.uint8), np.ones((2, 2), np.uint8)).astype(bool)] = (.1, .3, 1)
    da = after[2]; ov[da] = ov[da] * .3 + np.array([1, .55, .1]) * .7
    tiles.append(ov)
    rows = [leg['top'], int(leg['crotch'] + .2 * leg['H'])]
    for r in (before, after):
        if r is not None and r[1].any():
            q = np.flatnonzero(r[1].any(1)); rows += [int(q.min()), int(q.max())]
    y0, y1 = max(0, min(rows) - 20), min(big.shape[0], max(rows) + 20)
    img = (np.clip(np.concatenate([t[y0:y1] for t in tiles], 1), 0, 1) * 255).astype(np.uint8).copy()
    w = big.shape[1]
    for i, t in enumerate(('before (as drawn)', 'after', 'leg=green before=red after=blue deco=orange')):
        cv2.putText(img, t, (i * w + 8, 22), cv2.FONT_HERSHEY_SIMPLEX, .55, (180, 0, 180), 2)
    cv2.putText(img, title, (8, img.shape[0] - 10), cv2.FONT_HERSHEY_SIMPLEX, .55, (0, 0, 0), 2)
    return img


def fit_one(g, lm, legs_src, leg=None):
    """1 組の 補正前・拡大だけ・補正後 と数値。"""
    leg = leg or IW.padded_leg(IW.leg_space(lm), PAD)
    org = leg_origin(lm, legs_src)
    Tb = native_T(g, org) if org else None
    before = IW.place(g, leg, Tb, do_hug=False) if Tb else None
    a_rgba, a_body, a_deco, Ta, fa = IW.fit(g, leg)
    iso = IW.place(g, leg, Ta, do_hug=False)
    m = lambda T, r: IW.measure_fit(g, leg, IW.shift(T, PAD), r[1], r[2])
    return leg, Tb, Ta, before, iso, (a_rgba, a_body, a_deco), (m(Tb, before) if Tb else None), m(Ta, iso), fa


def leg_unpadded(leg):
    p = leg.get('pad', 0)
    return dict(leg, top=leg['top'] - p, bottom=leg['bottom'] - p, crotch=leg['crotch'] - p, crotch_x=leg['crotch_x'] - p, L=leg['L'][p:-p] - p, R=leg['R'][p:-p] - p, pad=0) if p else leg


def run(legs_src, out, leg_ids=None, g_ids=None):
    os.makedirs(out, exist_ok=True)
    gms = [m for m in registry.load_all('innerwear')[0] if not g_ids or m['id'] in g_ids]
    lms = [m for m in registry.load_all('leg')[0] if (not leg_ids or m['id'] in leg_ids)]
    rows = []
    untested = [m['id'] for m in lms if not m.get('mask')]          # 輪郭だけの試験原型(脚の絵が無い)は別枠: 未試験
    lms = [m for m in lms if m.get('mask')]
    for lm in lms:
        leg = IW.padded_leg(IW.leg_space(lm), PAD)
        for gm in gms:
            g = IW.load_garment(gm)
            _, Tb, Ta, before, iso, after, fb, fi, fa = fit_one(g, lm, legs_src, leg)
            name = f"{lm['id']}__{gm['id']}"
            Image.fromarray(panel(leg, before, after, name)).save(os.path.join(out, name + '.png'))
            rows.append(dict(脚=lm['id'], 反転=bool(lm.get('mirrored')), 衣装=gm['id'], 型=g['type'],
                             補正前=dict(変換={k: round(v, 3) for k, v in Tb.items()}, **fb) if Tb else None,
                             拡大と移動だけ=dict(変換={k: round(Ta[k], 3) for k in ('s', 'tx', 'ty')}, **fi),
                             補正後=fa, 判定=IW.verdict(fa)[0], 理由=IW.verdict(fa)[1]))
            f3 = lambda f: f and (f['腰ずれ平均px'], f['股ずれpx'], f['股の横ずれpx'], f['突出px'], f['肌の見えpx'])
            print(name, 'before', f3(fb), 'iso', f3(fi), 'after', f3(fa), 's', round(Ta['s'], 3), 'warp', fa['最大のずらし率'])
    for u in untested:
        for gm in gms: rows.append(dict(脚=u, 反転=False, 衣装=gm['id'], 判定='未試験', 理由='輪郭だけの試験原型で脚の絵が無い(形の試験の別枠)'))
    write_csv(rows, os.path.join(out, '合わせ_一覧.csv'))
    json.dump(dict(DELTA=IW.DELTA, MARGIN=IW.MARGIN, BAND=IW.BAND, 許しpx=IW.TOL_PX, 単位='脚の原型の画像(原本の1/2)の画素', 結果=rows),
              open(os.path.join(out, '合わせ_数値.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return rows


def write_csv(rows, path):
    """依頼書の列。脚の原型への合わせ(形の試験)なので、左右IoU・動作・色はこの段では「—」(実キャラ C4・Unity C3 で埋める)。"""
    import csv
    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['脚ID・反転', '衣装ID', 'キャラまたは原型', '腰ずれpx(平均/最大、前→後)', '穴／突出px(肌の見え/突出、後)', '左右IoU 前→後', '動作・色', '判定と理由'])
        for r in rows:
            a, b = r.get('補正後'), r.get('補正前')
            dev = '—' if not a else (f"{b['腰ずれ平均px']}/{b['腰ずれ最大px']} → " if b else '原本なし → ') + f"{a['腰ずれ平均px']}/{a['腰ずれ最大px']}"
            w.writerow([r['脚'] + ('(反転)' if r['反転'] else ''), r['衣装'], '原型', dev,
                        '—' if not a else f"{a['肌の見えpx']}/{a['突出px']}", '—(実キャラで測る)', '未試験', r['判定'] + ('' if not r.get('理由') else ': ' + r['理由'])])


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--legs-src', required=True); ap.add_argument('--out')
    ap.add_argument('--legs'); ap.add_argument('--garments'); ap.add_argument('--calibrate', action='store_true')
    A = ap.parse_args()
    if A.calibrate:
        print(json.dumps(calibrate(A.legs_src), ensure_ascii=False)); return
    run(A.legs_src, A.out, A.legs and A.legs.split(','), A.garments and A.garments.split(','))


if __name__ == '__main__':
    main()
