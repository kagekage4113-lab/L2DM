# -*- coding: utf-8 -*-
"""枠割りシートの「行って戻る」試験(Gemini を使わない模擬)。

    python tools/split_roundtrip.py <キャラのフォルダ>... [--kinds face,hair,c2] [--out 結果フォルダ]

ひな形を作り、Gemini が返しそうなずれ(枠ごとに 倍率 0.92〜1.08・位置 枠の ±5%・シート全体の縦横の伸び)を
わざと入れた「返ってきたシート」を作って戻す。戻した部品が R00 の正しい位置に何 px で戻ったかを測る。
さらに、欠品・枠越え・混入 をわざと入れたシートで、検査が見つけるかも確かめる。

これで確かめられるのは「戻す仕組み」と「検査」だけ。Gemini が枠を守って描くか は、実物で試すまで分からない。
"""
import os, sys, json, argparse, math
import numpy as np, cv2
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import ldlib as L, ldregions, ldsplit


def fake_return(sheet, lay, ref, rng, jitter=True):
    """ひな形の各枠の絵(R00 の範囲のうち、元絵の不透明な所)を、少し動かして緑の上に描き直す。戻り値: (画像, 枠ごとの正解の変換)"""
    W, H = lay['size']
    out = np.zeros((H, W, 3), np.uint8); out[..., 1] = 255
    truth = {}
    for c in lay['cells']:
        x0, y0, x1, y1 = c['frame']; s = c['scale']; ox, oy = c['offset']
        sx0, sy0, sx1, sy1 = c['src']
        part = np.zeros((ref.H, ref.W, 4), np.float32)
        part[sy0:sy1, sx0:sx1] = ref.rgba[sy0:sy1, sx0:sx1]
        # 部品らしく: 範囲の縁から少し内側だけ(四角い切り口をそのまま返す Gemini はいない)
        m = np.zeros((ref.H, ref.W), np.float32)
        cv2.ellipse(m, (int((sx0 + sx1) / 2), int((sy0 + sy1) / 2)), (int((sx1 - sx0) * .46), int((sy1 - sy0) * .46)), 0, 0, 360, 1, -1)
        part[..., 3] *= m
        js = rng.uniform(.92, 1.08) if jitter else 1.0
        jx = rng.uniform(-.05, .05) * (x1 - x0) if jitter else 0.
        jy = rng.uniform(-.05, .05) * (y1 - y0) if jitter else 0.
        # R00 → シート(ひな形の変換) のあとに、枠の中心まわりの ずれ(js, jx, jy) を足す
        fcx, fcy = (x0 + x1) / 2, (y0 + y1) / 2
        A = np.float32([[s * js, 0, js * ox + (1 - js) * fcx + jx], [0, s * js, js * oy + (1 - js) * fcy + jy]])
        w_ = cv2.warpAffine(part, A, (W, H), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        a = w_[..., 3:4]
        out = (out * (1 - a) + np.clip(w_[..., :3], 0, 1) * 255 * a).astype(np.uint8)
        truth[c['id']] = dict(scale=js, dx=jx, dy=jy, part=part)
    return out, truth


def centroid(a):
    ys, xs = np.nonzero(a > .5)
    return (float(xs.mean()), float(ys.mean())) if len(xs) else (np.nan, np.nan)


def iou(a, b):
    a, b = a > .5, b > .5
    return float((a & b).sum()) / max(1, int((a | b).sum()))


def run(cdir, kinds, outdir, seed=0):
    rng = np.random.default_rng(seed)
    name = os.path.basename(os.path.normpath(cdir)); res = {}
    for kind in kinds:
        try:
            p, lay = ldsplit.make_for(cdir, kind)
        except ValueError as e:
            res[kind] = dict(とばした=str(e)); continue
        ref = L.Ref(os.path.join(cdir, lay['ref_file']))
        sheet = np.array(Image.open(p['sheet']).convert('RGB'))
        img, truth = fake_return(sheet, lay, ref, rng)
        img = cv2.resize(img, (1344, 756), interpolation=cv2.INTER_AREA)       # Gemini の 16:9 で返る想定(1.6% 縦に縮む)
        f = os.path.join(outdir, f'{name}_{kind}_返り(模擬).png'); Image.fromarray(img).save(f)
        rows = {}
        for refine in (False, True):
            layers, log, problems, _ = ldsplit.unpack(f, lay, ref, refine=refine)
            for c in lay['cells']:
                t = truth[c['id']]['part'][..., 3]
                if c['id'] not in layers: continue
                ca, cb = centroid(layers[c['id']][..., 3]), centroid(t)
                d = math.hypot(ca[0] - cb[0], ca[1] - cb[1])
                rows.setdefault(c['id'], {})['微調整あり' if refine else '微調整なし'] = dict(中心のずれpx=round(d, 2), 重なり=round(iou(layers[c['id']][..., 3], t), 3), 元絵に見える=c['visible'])
            if refine:
                ldsplit.overlay(ref, layers, os.path.join(outdir, f'{name}_{kind}_戻した確認.png'))
                res_problems = problems
        # 検査の試験: 欠品・枠越え・混入 を入れる
        bad = cv2.resize(np.array(Image.open(f).convert('RGB')), tuple(lay['size']), interpolation=cv2.INTER_AREA)
        c0, c1 = lay['cells'][0], lay['cells'][-1]
        x0, y0, x1, y1 = c0['frame']; bad[y0:y1, x0:x1] = (0, 255, 0)                          # 欠品
        x0, y0, x1, y1 = c1['frame']; cv2.circle(bad, (x1 + 2, (y0 + y1) // 2), 14, (40, 30, 30), -1)   # 枠越え
        mid = lay['cells'][len(lay['cells']) // 2]; x0, y0, x1, y1 = mid['frame']
        rr = max(10, int(.09 * min(x1 - x0, y1 - y0))); e = rr + 8   # 枠の 1% を少し超える塊(それより小さい塊は数えない作り)
        for px_, py_ in ((x0 + e, y0 + e), (x1 - e, y0 + e), (x0 + e, y1 - e), (x1 - e, y1 - e)):
            cv2.circle(bad, (px_, py_), rr, (200, 40, 40), -1)   # 混入(枠の四隅に、別の部品の塊を足す)
        fb = os.path.join(outdir, f'{name}_{kind}_返り(わざと壊した).png'); Image.fromarray(bad).save(fb)
        _, _, prob_bad, _ = ldsplit.unpack(fb, lay, ref, refine=False)
        res[kind] = dict(枠の数=len(lay['cells']), 枠ごと=rows, 模擬の問題=res_problems,
                         壊したシートの問題=prob_bad,
                         見つけた=dict(欠品=any(c0['id'] in x and '欠品' in x for x in prob_bad),
                                    枠越え=any('枠越え' in x for x in prob_bad),
                                    混入=any('混入' in x and mid['id'] in x for x in prob_bad)))
    return res


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('chars', nargs='+'); ap.add_argument('--kinds', default='face,hair,c2'); ap.add_argument('--out', default='split_roundtrip')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); allres = {}
    for c in a.chars:
        allres[os.path.basename(os.path.normpath(c))] = run(c, a.kinds.split(','), a.out)
    json.dump(allres, open(os.path.join(a.out, '結果.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    # 要約
    for n, r in allres.items():
        for k, v in r.items():
            if 'とばした' in v: print(n, k, 'とばした:', v['とばした']); continue
            vis = [x for x in v['枠ごと'].values() if x.get('微調整あり', {}).get('元絵に見える')]
            new = [x for x in v['枠ごと'].values() if not x.get('微調整あり', {}).get('元絵に見える', True)]
            f = lambda xs, k_, m: round(float(np.mean([x[m][k_] for x in xs])), 2) if xs else None
            print(n, k, '枠', v['枠の数'], '| 見える部品 中心のずれ 前', f(vis, '中心のずれpx', '微調整なし'), '後', f(vis, '中心のずれpx', '微調整あり'),
                  '重なり 前', f(vis, '重なり', '微調整なし'), '後', f(vis, '重なり', '微調整あり'),
                  '| 描き替える部品 ずれ', f(new, '中心のずれpx', '微調整あり'), '| 検査', v['見つけた'], '| 模擬の問題', len(v['模擬の問題']))
