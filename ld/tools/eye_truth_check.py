# -*- coding: utf-8 -*-
"""目の判定の確かめ(キャラ名による特別扱いではなく、抽出の検査用)。
  python tools/eye_truth_check.py [chars のフォルダ]
1) 手作業の正解(eye_truth.json: 早苗の左右・霊夢の画面左・鈴仙の画面右)と、元絵からの自動抽出を比べる
2) 霊夢の書き出しデータをわざと壊し(白目の下を削る・白目を目尻側へ広げる・黒目だけずらす)、別々に見分けられるかを見る
"""
import json, os, shutil, sys, tempfile
import numpy as np, cv2
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import ldeyecheck as E

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(HERE)), 'chars')
k3 = np.ones((3, 3), np.uint8)
dl = lambda m: cv2.dilate(m.astype(np.uint8), k3) > 0

def poly(shape, pts, k=8):
    m = np.zeros((shape[0] * k, shape[1] * k), np.uint8)
    cv2.fillPoly(m, [np.round(np.array(pts) * k).astype(np.int32)], 1)
    return cv2.resize(m.astype(np.float32), (shape[1], shape[0]), interpolation=cv2.INTER_AREA) > .5

def truth():
    T = json.load(open(os.path.join(HERE, 'eye_truth.json'), encoding='utf-8'))
    print('1) 手作業の正解との比較(白目の正解 = 手で囲んだ目の開いた所 − 黒目 − 線)')
    for ch, eyes in T.items():
        if ch.startswith('_'): continue
        cdir = os.path.join(ROOT, ch)
        src = np.asarray(Image.open(os.path.join(cdir, 'source', '立ち絵.png')).convert('RGBA')).astype(np.float32) / 255
        face = E._load(cdir)[0]
        for e in face['eyes']:
            sd = e['name']
            if sd not in eyes: continue
            H, W = src.shape[:2]
            op = poly((H, W), eyes[sd]['open']); ir = poly((H, W), eyes[sd]['iris']) & op
            tw = op & ~ir & (E._lab(src[..., :3])[..., 0] > 55)
            ex, ey, ew, eh = int(e['x']), int(e['y']), int(e['w']), int(e['h'])
            mx, my = int(.35 * ew), int(.45 * eh)
            x0, y0, x1, y1 = max(0, ex - mx), max(0, ey - my), min(W, ex + ew + mx), min(H, ey + eh + my)
            hint = (ex + e.get('irisX', ew / 2), ey + e.get('irisY', eh / 2))
            sx = E.extract(src[..., :3], src[..., 3], (x0, y0, x1, y1), hint, ew, (ex, ey, ew, eh))
            tw_r, ti_r, sw, si = tw[y0:y1, x0:x1], ir[y0:y1, x0:x1], sx['white'], sx['iris']
            n = max(1, tw_r.sum())
            print(f"  {ch} {sd}: 白目 IoU {E._iou(sw, tw_r):.2f}(1pxの余裕つき 余分 {(sw & ~dl(tw_r)).sum() / n:.0%} 不足 {(tw_r & ~dl(sw)).sum() / n:.0%})"
                  f"  黒目 IoU {E._iou(si, ti_r):.2f}")

def synth():
    print('2) わざと壊した例(霊夢の画面左の目)')
    base = os.path.join(ROOT, 'Reimu'); tmp = tempfile.mkdtemp()
    def fresh(name):
        d = os.path.join(tmp, name); os.makedirs(os.path.join(d, 'out'))
        shutil.copytree(os.path.join(base, 'source'), os.path.join(d, 'source'))
        shutil.copytree(os.path.join(base, 'out', 'unity'), os.path.join(d, 'out', 'unity')); return d
    jl = lambda p: json.load(open(p, encoding='utf-8'))
    js = lambda p, o: json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
    def show(name, d):
        r = E.measure(d)['eyes']['L']; w, i = r['white'], r['iris']
        print(f"  [{name}] 白目 はみ出し {w['over']:.0%}{w['over_where']} 欠け {w['miss']:.0%}{w['miss_where']} | 黒目 ずれ {i['shift_px']}px 正面の欠け {i['front_miss']:.0%}")
    show('元のまま', fresh('base'))
    d = fresh('cut'); fp = os.path.join(d, 'out/unity/Layout/ld_face.json'); f = jl(fp)
    e = next(e for e in f['eyes'] if e['name'] == 'L'); e['lo'] = [v - 4 for v in e['lo']]; js(fp, f); show('白目の下を4px削る', d)
    d = fresh('wide'); fp = os.path.join(d, 'out/unity/Layout/ld_face.json'); f = jl(fp)
    e = next(e for e in f['eyes'] if e['name'] == 'L'); n = 5; xa, xb = e['xa'], e['xb']
    src_c = lambda c: xb - (xb - c) * (xb - xa) / (xb - xa + n)
    cols = np.arange(e['w'], dtype=float); m = np.where(cols < xb, src_c(cols), cols)
    for k in ('up', 'lo'): e[k] = list(np.interp(m, np.arange(len(e[k])), e[k]))
    e['xa'] = xa - n; js(fp, f)
    lay = jl(os.path.join(d, 'out/unity/Layout/rough_layout.json'))
    it = next(t for t in lay['items'] if t['name'] == 'eye_white_L')
    pp = os.path.join(d, 'out/unity/Parts', it.get('png', it['name']) + '.png'); im = np.asarray(Image.open(pp).convert('RGBA')).astype(np.float32)
    off = e['x'] - int(round(it['x'])); pc = np.arange(im.shape[1], dtype=float); mm = np.where(pc - off < xb, src_c(pc - off) + off, pc)
    out = np.stack([np.stack([np.interp(mm, pc, im[y, :, ch]) for ch in range(4)], -1) for y in range(im.shape[0])])
    Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(pp); show('白目を目尻側へ5px広げる', d)
    d = fresh('iris'); lp = os.path.join(d, 'out/unity/Layout/rough_layout.json'); lay = jl(lp)
    next(t for t in lay['items'] if t['name'] == 'eye_iris_L')['x'] += 3; js(lp, lay); show('黒目だけ3px鼻側へ', d)
    shutil.rmtree(tmp, ignore_errors=True)

if __name__ == '__main__':
    truth(); synth()
