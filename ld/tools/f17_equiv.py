# -*- coding: utf-8 -*-
"""F01 の固定17枠と、枠割りシート(F17-v1)が同じ処理になるかを、実際の F01 の返りで比べる。

    python tools/f17_equiv.py <F01 と source/F01_grid.json があるキャラ>... --work <作業フォルダ> [--jitter 0.03] [--skip-f01]

キャラごとに作業フォルダへ2つ複製する。
  A … いまの F01(固定17枠)の道で組み立てる
  B … A と同じ F01 の各枠を R00 の位置に置き直し、F17-v1 のひな形の枠へ描き写した「返り」を作る。
      それを検査 → 採用 → 組み立て(枠割りの道)
最後に ld_face.json の目・まばたき・視線の値と、report の記録を並べて比べる。
Gemini は使わない。B の返りは F01 の絵を写したもの(枠の守り方は実物で試すまで分からない)。
"""
import os, sys, json, shutil, argparse, subprocess
import numpy as np, cv2
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import ldlib as L, ldregions, ldsplit, ldsplitface as SF


def _cell(im, i):
    """F01 の i 番目の枠を、ldsplitface.unpack と同じやり方で切り出す(外枠と番号を緑で消す)"""
    x, y, w, h = SF.rect(i)
    x0, x1 = [round(u * im.shape[1] / SF.SIZE[0]) for u in (x, x + w)]
    y0, y1 = [round(v * im.shape[0] / SF.SIZE[1]) for v in (y, y + h)]
    raw = im[y0:y1, x0:x1].copy(); th, tw = raw.shape[:2]; gr = np.array(SF.KEY, np.uint8)
    raw[:round(th * .10)] = gr; raw[-round(th * .05):] = gr; raw[:, :round(tw * .05)] = gr; raw[:, -round(tw * .05):] = gr
    d = raw[:, :, 1].astype('int16') - np.maximum(raw[:, :, 0], raw[:, :, 2])
    mask = (d < 125).astype('uint8')
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask)
    keep = st[:, 4] >= max(6, tw * th * .00025); keep[0] = False
    raw[cv2.dilate(keep[lab].astype('uint8'), np.ones((3, 3), 'uint8')) == 0] = gr
    return raw


def _place(ref, tile, box):
    a, b, p, q = box
    out = np.full((ref.H, ref.W, 3), SF.KEY, np.uint8)
    t = cv2.resize(tile, (p, q), interpolation=cv2.INTER_AREA)
    m = t[:, :, 1].astype('int16') - np.maximum(t[:, :, 0], t[:, :, 2]) < 225
    sub = out[b:b + q, a:a + p]; sub[m] = t[m]
    return out


def _rgba(g):
    """緑の上の絵 → RGBA(0〜1)"""
    g = g.astype(np.float32)
    d = g[..., 1] - np.maximum(g[..., 0], g[..., 2])
    a = np.clip((200 - d) / 120, 0, 1)
    return np.dstack([g / 255, a])


def f01_parts(cdir, ref):
    """F01 の17枠を、部品IDごとの R00 の大きさの RGBA にする(F17 の部品IDに合わせる)"""
    cfg = json.load(open(os.path.join(cdir, 'source', SF.META), encoding='utf-8'))
    im = np.array(Image.open(L.raw_files(os.path.join(cdir, 'gemini'), 'F01')[-1]).convert('RGB'))
    boxes = cfg['boxes']; out = {}
    names = ['lash_L', 'iris_L', 'iris_R', 'lash_R', 'white_L', 'brow_L', 'brow_R', 'white_R', 'fold_L', 'closed_L', 'closed_R', 'fold_R']
    for i, n in enumerate(names):
        raw = _cell(im, i); th, tw = raw.shape[:2]
        tile = raw[round(th * .1):round(th * .9), round(tw * .1):round(tw * .9)]
        out[n] = _rgba(_place(ref, tile, boxes[n[-1]]))
    for i, n in enumerate(['mouth_a', 'mouth_i', 'mouth_u', 'mouth_o', 'mouth_smile']):
        raw = _cell(im, 12 + i); th, tw = raw.shape[:2]
        out[n] = _rgba(_place(ref, raw[round(th * .1):round(th * .9), round(tw * .1):round(tw * .9)], boxes['M']))
    return out


def render_f17(parts, lay, ref, rng, jitter):
    """F17 のひな形の変換(X = s*x + ox)で、各部品を自分の枠へ描き写す"""
    W, H = lay['size']
    out = np.zeros((H, W, 3), np.uint8); out[..., 1] = 255
    for c in lay['cells']:
        if c['id'] not in parts: continue
        x0, y0, x1, y1 = c['frame']; s = c['scale']; ox, oy = c['offset']
        js = rng.uniform(1 - jitter, 1 + jitter); jx = rng.uniform(-jitter, jitter) * (x1 - x0); jy = rng.uniform(-jitter, jitter) * (y1 - y0)
        fcx, fcy = (x0 + x1) / 2, (y0 + y1) / 2
        A = np.float32([[s * js, 0, js * ox + (1 - js) * fcx + jx], [0, s * js, js * oy + (1 - js) * fcy + jy]])
        w_ = cv2.warpAffine(parts[c['id']], A, (W, H), flags=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        clip = np.zeros((H, W, 1), np.float32); clip[y0:y1, x0:x1] = 1
        a = np.clip(w_[..., 3:4], 0, 1) * clip
        out = (out * (1 - a) + np.clip(w_[..., :3], 0, 1) * 255 * a).astype(np.uint8)
    return out


def build(cdir, log):
    r = subprocess.run([sys.executable, os.path.join(HERE, 'ld.py'), 'build', cdir], cwd=HERE, capture_output=True, text=True, timeout=1500)
    open(log, 'w', encoding='utf-8').write(r.stdout + r.stderr)
    return r.returncode


def face(cdir):
    f = os.path.join(cdir, 'out', 'unity', 'Layout', 'ld_face.json')
    return json.load(open(f, encoding='utf-8')) if os.path.exists(f) else None


def _eyes(fj):
    """ld_face.json の目の値(左右)を取り出す。形が変わっても落ちないよう、名前で探す"""
    eyes = fj.get('eyes') or {}
    if isinstance(eyes, list): eyes = {e.get('name') or str(i): e for i, e in enumerate(eyes)}
    return eyes


def _abs(e):
    """目の値を R00 の座標にする(ld_face.json は層の左上からの値)"""
    x, y = e['x'], e['y']
    r = dict(黒目の中心x=x + e['irisX'], 黒目の中心y=y + e['irisY'], 目頭x=x + e['xa'], 目尻x=x + e['xb'],
             視線の幅=e['gazeMaxX'] - e['gazeMinX'], 視線の左=e['gazeMinX'], 視線の右=e['gazeMaxX'])
    cl = e.get('closed')
    if cl:
        c = np.array(cl, float); i = int(np.clip(round(e['irisX']), 0, len(c) - 1))
        r['閉じ線の高さ(黒目の位置)'] = y + c[i]
        r['閉じ線の反り'] = float(c[i] - (c[0] + c[-1]) / 2)
        r['閉じ線_非数'] = int((~np.isfinite(c)).sum())
    up = np.array(e['up'], float); lo = np.array(e['lo'], float); ok = np.isfinite(up) & np.isfinite(lo)
    r['白目の高さ(最大)'] = float((lo - up)[ok].max()) if ok.any() else None
    return r


def compare(fa, fb):
    res = {}
    ea, eb = _eyes(fa), _eyes(fb)
    for side in sorted(set(ea) & set(eb)):
        a, b = _abs(ea[side]), _abs(eb[side])
        res[side] = {k: dict(A=round(float(a[k]), 2), B=round(float(b[k]), 2), 差=round(float(b[k]) - float(a[k]), 2))
                     for k in a if k in b and a[k] is not None and b[k] is not None}
        res[side]['閉じ線'] = dict(A='あり' if 'closed' in ea[side] else 'なし', B='あり' if 'closed' in eb[side] else 'なし')
    return res


def run(src, work, jitter, skip_f01, seed=0):
    name = os.path.basename(os.path.normpath(src))
    A, B = os.path.join(work, name, 'A_F01'), os.path.join(work, name, 'B_F17')
    reuse = skip_f01 and os.path.exists(A) and face(A)       # 前に組み立てた A をそのまま使う
    for d in (B,) + (() if reuse else (A,)):
        if os.path.exists(d): shutil.rmtree(d)
        shutil.copytree(src, d)
        shutil.rmtree(os.path.join(d, 'out'), ignore_errors=True)    # 複製元の古い組み立て結果と比べないよう消す
    rep = dict(キャラ=name)
    if not reuse:
        rep['A_組み立て'] = build(A, os.path.join(work, name, 'A_build.log'))
    rep['A_固定17枠'] = '"固定17枠": true' in open(os.path.join(A, 'out', 'report.md'), encoding='utf-8').read() if os.path.exists(os.path.join(A, 'out', 'report.md')) else None
    # B: F01 の絵を F17 の枠へ。F01 は残したまま(採用した候補が優先されることも確かめる)
    data = ldregions.current(B); ref = L.Ref(os.path.join(B, data['ref']['file']))
    parts = f01_parts(B, ref)
    p, lay = ldsplit.make_for(B, 'face')
    sheet = render_f17(parts, lay, ref, np.random.default_rng(seed), jitter)
    ret = os.path.join(work, name, 'F17_返り.png'); Image.fromarray(sheet).save(ret)
    r = ldsplit.inspect(B, 'face', ret)
    rep['B_検査'] = dict(採用できる=r['採用できる'], 止める理由=r['blocks'], 気になる点=r['problems'])
    if not r['採用できる']: return rep
    ldsplit.adopt(B, 'face', r['id'])
    rep['B_組み立て'] = build(B, os.path.join(work, name, 'B_build.log'))
    fa, fb = face(A), face(B)
    rec = json.load(open(os.path.join(ldsplit.adopted(B, 'face')['dir'], 'requests', '顔シート.json'), encoding='utf-8'))
    rep['B_顔シートの記録'] = {k: rec.get(k) for k in ('固定17枠', '版', '閉じ線', '重複除去px')}
    rep['B_両眼軸'] = (rec.get('元絵の両眼軸') or {}).get('傾き度')
    if fa and fb: rep['目の差(B−A)'] = compare(fa, fb)
    return rep


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('chars', nargs='+'); ap.add_argument('--work', required=True)
    ap.add_argument('--jitter', type=float, default=0.); ap.add_argument('--skip-f01', action='store_true')
    a = ap.parse_args()
    allr = [run(c, a.work, a.jitter, a.skip_f01) for c in a.chars]
    json.dump(allr, open(os.path.join(a.work, 'f17_equiv.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(allr, ensure_ascii=False, indent=1))
