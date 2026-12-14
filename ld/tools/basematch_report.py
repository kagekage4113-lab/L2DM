"""BaseMatch の比較画像と測定表を作る。組み立て済みのキャラ(out/basematch/*.json と *_<ID>.png がある物)を読むだけ。

python tools/basematch_report.py <出力先> <キャラのフォルダ> ...
出力: <キャラ>_顔.png / <キャラ>_脚.png(元絵・現行・候補・重ね・差)、表.md、全結果.json
重ね: 顔は 青=元絵のあごの線、赤=その候補のあごの線。脚は 青=スカートの輪郭。
差: 現行と推薦(無ければ次点)の違い。緑=増えた所、赤=減った所。
"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
from basematch import observe
import part_match as pm

def _font(n=20):
    for f in ('/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc', 'C:/Windows/Fonts/meiryo.ttc', 'C:/Windows/Fonts/msgothic.ttc'):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()
FONT = _font()

def rd(p): return np.asarray(Image.open(p).convert('RGBA')).astype(np.float32) / 255
def on(a, bg=.82): return a[..., :3] * a[..., 3:] + bg * (1 - a[..., 3:])
def u8(x): return (np.clip(x, 0, 1) * 255).astype(np.uint8)

def sheet(tiles, out, scale=1.0):
    h, w = tiles[0][1].shape[:2]
    c = Image.new('RGB', (w * len(tiles), h + 30), (255, 255, 255)); d = ImageDraw.Draw(c)
    for i, (t, im) in enumerate(tiles):
        c.paste(Image.fromarray(u8(im)), (i * w, 30)); d.text((i * w + 4, 4), t, fill=(0, 0, 0), font=FONT)
    if scale != 1.0: c = c.resize((int(c.width * scale), int(c.height * scale)), Image.LANCZOS)
    c.save(out)

def diff_tile(a, b):
    """a=現行, b=候補 の不透明の違い。緑=増えた、赤=減った、灰=同じ所"""
    A, B = a[..., 3] > .5, b[..., 3] > .5
    img = np.full(a.shape[:2] + (3,), .82, np.float32); img[A & B] = .6
    img[B & ~A] = [.1, .75, .2]; img[A & ~B] = [.9, .15, .15]
    ch = (np.abs(a[..., :3] - b[..., :3]).max(2) > .15) & A & B; img[ch] = [.95, .75, .1]   # 色だけ変わった所=黄
    return img

def pick(rep):
    v = rep.get('結果', {})
    if v.get('推薦'): return v['推薦']
    if v.get('採用') and v['採用'] != 'current': return v['採用']
    return v.get('次点')

def face_sheet(cdir, rep, out):
    bm = os.path.join(cdir, 'out', 'basematch')
    ids = ['current'] + [i for i in rep['採点'] if i != 'current' and os.path.exists(os.path.join(bm, f'face_{i}.png'))]
    if not os.path.exists(os.path.join(bm, 'face_current.png')): return False
    ref = pm.load(os.path.join(cdir, 'source', '立ち絵.png'))
    lay = dict(pm.stack(cdir)); cs = []
    for n in ('eye_iris_L', 'eye_iris_R'):
        if n not in lay: return False
        a = lay[n][..., 3] > .5; ys, xs = np.nonzero(a); cs.append((xs.mean(), ys.mean()))
    cs.sort(); bt = np.flatnonzero((lay['body'][..., 3] > .5).any(1)).min()
    obs = observe.face_observation(ref, cs[0], cs[1], bt)
    d = obs['eye_dist']; em = obs['eye_mid']
    y0, y1 = int(em[1] - .5 * d), int(em[1] + 1.7 * d); x0, x1 = int(em[0] - 1.2 * d), int(em[0] + 1.2 * d)
    tiles = [('元絵', on(ref)[y0:y1, x0:x1])]
    layers = {i: rd(os.path.join(bm, f'face_{i}.png')) for i in ids}
    for i in ids:
        img = on(layers[i]).copy()
        cp = observe.jaw_profile(observe.cand_skin(layers[i]), obs['seed'], sorted(obs['jaw']), obs['y0'], obs['y1'])
        for x, y in obs['jaw'].items(): img[min(y, img.shape[0] - 1), x] = [0, 0, 1]
        for x, y in cp.items(): img[min(y, img.shape[0] - 1), x] = [1, 0, 0]
        tiles.append(('現行' if i == 'current' else i.replace('_front_v1', '').replace('_test_v1', '(試験)'), img[y0:y1, x0:x1]))
    p = pick(rep)
    if p in layers: tiles.append((f'差 現行→{p.replace("_test_v1", "(試験)")}', diff_tile(layers['current'], layers[p])[y0:y1, x0:x1]))
    tiles = [(t, np.kron(im, np.ones((3, 3, 1)))[:, :, :3] if im.shape[0] < 200 else im) for t, im in tiles]
    sheet(tiles, out); return True

def leg_sheet(cdir, rep, out):
    bm = os.path.join(cdir, 'out', 'basematch')
    if not os.path.exists(os.path.join(bm, 'input_skirt.png')): return False
    ref = pm.load(os.path.join(cdir, 'source', '立ち絵.png')); sk = rd(os.path.join(bm, 'input_skirt.png'))
    ys, xs = np.nonzero(sk[..., 3] > .5)
    if not len(ys): return False
    y0 = max(0, ys.min() - 20); x0 = max(0, xs.min() - 30); x1 = min(sk.shape[1], xs.max() + 30)
    ids = ['current'] + [i for i in rep['採点'] if i != 'current' and os.path.exists(os.path.join(bm, f'leg_{i}.png'))]
    layers = {i: rd(os.path.join(bm, f'leg_{i}.png')) for i in ids}
    m = sk[..., 3] > .5; edge = m & ~np.pad(m[1:-1, 1:-1], 1)
    tiles = [('元絵', on(ref)[y0:, x0:x1])]
    for i in ids:
        img = on(layers[i]).copy(); img[edge] = [.2, .4, 1]
        tiles.append(('現行' if i == 'current' else i.replace('_front_v1', ''), img[y0:, x0:x1]))
    p = pick(rep)
    if p in layers: tiles.append((f'差 現行→{p.replace("_front_v1", "")}', diff_tile(layers['current'], layers[p])[y0:, x0:x1]))
    sheet(tiles, out, scale=.6); return True

def _mean_iou(z): v = [x['IoU'] for x in z.values() if isinstance(x, dict) and x.get('IoU') is not None]; return np.mean(v) if v else None
def _max_px(z): v = [x['最大ずれpx'] for x in z.values() if isinstance(x, dict) and x.get('最大ずれpx') is not None]; return max(v) if v else None

def row(c, part, rep):
    sc = rep.get('採点', {}); cur = sc.get('current', {}); v = rep.get('結果', {}); p = pick(rep)
    cand = sc.get(p, {}) if p else {}
    f = lambda x, n=3: '-' if x is None else (f'{x:.{n}f}' if isinstance(x, float) else str(x))
    zc, zn = cur.get('zones', {}), cand.get('zones', {})
    dc, dn = cur.get('defects', {}), cand.get('defects', {})
    new_def = ', '.join(f'{k}{dn.get(k, 0) - dc.get(k, 0):+d}' for k in sorted(set(dc) | set(dn)) if dn.get(k, 0) != dc.get(k, 0)) if cand else '-'
    reason = v.get('理由', '')
    if v.get('判定') in ('現行維持',) and v.get('候補'):
        r2 = [f"{x['id']}: {x['判定']}" + (f"({'; '.join(x['理由']) if isinstance(x.get('理由'), list) else x.get('理由')})" if x.get('理由') else '') for x in v['候補']]
        reason += ' / ' + ' / '.join(r2)
    return (f"| {c} | {'顔' if part == 'face' else '脚'} | current→{p or '-'} | {f(_mean_iou(zc))}→{f(_mean_iou(zn)) if cand else '-'} | "
            f"{f(_max_px(zc), 1)}→{f(_max_px(zn), 1) if cand else '-'} | {new_def or 'なし'} | {f(cand.get('deform'), 1) if cand else '-'} | Unity未確認 | {v.get('判定', '-')}: {reason} |")

def main(outdir, cdirs):
    os.makedirs(outdir, exist_ok=True)
    lines = ['| キャラ | 部位 | 現行→候補ID | 輪郭IoU 前→後 | 最大ずれpx 前→後 | 新規の穴・突出など | 変形量px | 動作確認 | 採否と理由 |', '|---|---|---|---|---|---|---|---|---|']
    allr, count = {}, {}
    for cdir in cdirs:
        c = os.path.basename(os.path.normpath(cdir)); allr[c] = {}
        for part in ('face', 'leg'):
            f = os.path.join(cdir, 'out', 'basematch', part + '.json')
            if not os.path.exists(f):
                lines.append(f'| {c} | {"顔" if part == "face" else "脚"} | - | - | - | - | - | 未検証 | 結果なし(組み立てで止まった・スカートが無い等) |')
                count['未検証'] = count.get('未検証', 0) + 1; continue
            rep = json.load(open(f, encoding='utf-8')); allr[c][part] = rep
            j = rep.get('結果', {}).get('判定', '-')
            key = {'比較のみ': '改善(推薦あり)', '自動採用': '改善(採用)', '要確認': '要確認', '対象外': '対象外', '手動指定': '手動指定'}.get(j, '維持')
            count[key] = count.get(key, 0) + 1
            lines.append(row(c, part, rep))
            try:
                (face_sheet if part == 'face' else leg_sheet)(cdir, rep, os.path.join(outdir, f'{c}_{"顔" if part == "face" else "脚"}.png'))
            except Exception as e:
                print(c, part, '画像を作れない', type(e).__name__, e)
    txt = '\n'.join(lines) + '\n\n件数: ' + ' / '.join(f'{k} {v}' for k, v in count.items()) + '\n'
    open(os.path.join(outdir, '表.md'), 'w', encoding='utf-8').write(txt)
    json.dump(allr, open(os.path.join(outdir, '全結果.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(txt)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
