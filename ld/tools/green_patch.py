"""今ある部品へ、緑の抜き直し(key_unmix の unspill・pockets)の「色」と「すき間」だけを移す。
組み直すと、目の当てはめや髪の分け方が 1〜2px 変わり、あとから手を入れた部品(basematch の脚・作り直した目など)も消える。
そこで、同じ素材を前の抜き方と新しい抜き方で組み、その差だけを今の部品へ足す。

  LD_SPILL=0 python3 ld.py build 前/<キャラ>     前の抜き方で組む(chars/<キャラ> の写しを使う)
  LD_SPILL=1 python3 ld.py build 新/<キャラ>     新しい抜き方で組む
  python3 tools/green_patch.py <今の unity フォルダ> 前/<キャラ>/out/unity 新/<キャラ>/out/unity [--write] [--json 結果.json] [--skip 部品名の頭,…]

守ること
- 今の部品の画素が「前の抜き方で組んだ物」と同じ所だけを変える。違う所(作り直した目・差し替えた脚・色の変更)は触らない
- 絵の大きさ・置き場所・外側の輪郭は変えない。透明にするのは、部品の内側に閉じたすき間だけ
- 前と新しいので絵の位置がずれた部品は、ずれを合わせてから色の差だけを移す。合わない部品は触らずに名前を出す"""
import sys, os, json, numpy as np, cv2
from PIL import Image
SAME = 4        # 今の画素と前の抜き方の画素の差が、これ以下なら同じとみなす
BAND = 9        # 縁から何 px 内側までの色を移すか(1152px の絵の時の 7px と、縮める分のゆとり)
FIT = 6.        # 位置を合わせた後、内側の明るさの差の平均がこれを超えたら合っていないとみなす

def load(d):
    l = json.load(open(os.path.join(d, 'Layout', 'rough_layout.json')))
    return {i['png']: i for i in l['items']}
def png(d, n): return np.array(Image.open(os.path.join(d, 'Parts', n + '.png')).convert('RGBA')).astype(np.float32)
lum = lambda x: x[..., 0] * .299 + x[..., 1] * .587 + x[..., 2] * .114

DISK = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
big = lambda c, r: cv2.dilate(c.astype(np.uint8), DISK(r)) > 0
inside = lambda al: cv2.distanceTransform((np.pad(al, 1) > 250).astype(np.uint8), cv2.DIST_L2, 5)[1:-1, 1:-1]      # 縁から内側への距離
gray = lambda x: (lum(x) * x[..., 3] / 255 + 255 * (1 - x[..., 3] / 255)).astype(np.float32)

def place(im, dx, dy, H, W):
    return cv2.warpAffine(im, np.float32([[1, 0, dx], [0, 1, dy]]), (W, H), flags=cv2.INTER_NEAREST)
def warp(im, M):
    H, W = im.shape[:2]; pm = np.dstack([im[..., :3] * im[..., 3:] / 255, im[..., 3]]); pm = cv2.warpAffine(pm, M, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
    return np.dstack([pm[..., :3] * 255 / np.maximum(pm[..., 3:], 1), pm[..., 3]])
def differ(a, b, d=2):
    """2枚が別の絵(または、ずれた絵)か。内側の画素で見る。内側が無い小さい部品は縁で見る"""
    v = (a[..., 3] > 10) | (b[..., 3] > 10); i = (inside(a[..., 3]) > d) & (inside(b[..., 3]) > d)
    if i.sum() > 30: return bool((np.abs(a - b)[i].max(1) > 8).mean() > .0005)
    return bool((((a[..., 3] > 127) != (b[..., 3] > 127)).sum()) > .03 * v.sum())
def fit(a, b):
    """b を a に重ねる変換。合わなければ None"""
    M = np.eye(2, 3, dtype=np.float32)
    try: _, M = cv2.findTransformECC(gray(a), gray(b), M, cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6), None, 3)
    except cv2.error: return None
    if np.abs(M[:, :2] - np.eye(2)).max() > .15: return None
    w = warp(b, M); c = (a[..., 3] > 250) & (w[..., 3] > 250)
    return M if c.sum() >= 10 and np.median(np.abs(lum(a) - lum(w))[c]) <= FIT else None

def patch(cur, old, new):
    """cur: 今の部品 / old・new: 前と新しい抜き方の部品(置き場所をそろえ、同じ大きさの枠に入れた物)。戻り値 (直した部品, 説明)"""
    H, W = cur.shape[:2]; info = {}; vis = cur[..., 3] > 10
    if not vis.any(): return None, '絵が無い'
    d9 = differ(old, new, BAND); exact = (np.abs(cur - old).max(2) <= SAME)[vis].mean() > .9; info['mode'] = 'そのまま'
    if not exact:                     # 今の部品が、組み直した物と少し違う(前の版で組んだ物など)
        M = fit(cur, old)
        if M is None: return None, '今の部品と絵が合わない'
        o2 = warp(old, M)
        if d9:
            M = fit(cur, new)
            if M is None: return None, '今の部品と絵が合わない'
        old, new = o2, warp(new, M); info['mode'] = '今の部品へ合わせた'
        same = (cv2.GaussianBlur(np.abs(lum(cur) - lum(old)) * (cur[..., 3] > 200), (0, 0), 1.5) < 14) & (old[..., 3] > 40)
    else:
        same = np.abs(cur - old).max(2) <= SAME
        if d9:
            M = fit(old, new)
            if M is None: return None, '新しい方と絵が合わない'
            new = warp(new, M); info['mode'] = '新しい方を合わせた'
    info['same'] = round(float(same[vis].mean()), 4); soft = info['mode'] != 'そのまま'
    ed = np.minimum(inside(cur[..., 3]), np.minimum(inside(old[..., 3]), inside(new[..., 3]))); out = cur.copy(); hole = np.zeros((H, W), bool); info['holes'] = 0
    # すき間: 前は不透明、新しいのは透明で、部品の外側の輪郭につながっていない所。まわりが今の部品と同じ時だけ
    # (すき間の中は、今の部品では灰色・組み直すと緑、のように違ってよい)
    if not d9:
        full = (cur[..., 3] > 127); outside = np.pad(~full, 1, constant_values=True).astype(np.uint8); _, l = cv2.connectedComponents(outside, connectivity=4); outside = (l == l[0, 0])[1:-1, 1:-1]
        far_out = cv2.distanceTransform((~outside).astype(np.uint8), cv2.DIST_L2, 5); lost = old[..., 3] - new[..., 3]
        k, l, st, _ = cv2.connectedComponentsWithStats(((lost > 25) & vis).astype(np.uint8), connectivity=8)
        for i in range(1, k):
            c = l == i
            if st[i][4] < 4 or lost[c].max() < 128 or far_out[c].min() <= 1.5: continue
            near = big(c, 5) & vis; ring = big(c, 9) & vis & ~near
            if ring.any() and same[ring].mean() < .9: continue
            q = near & (new[..., 3] > 127) & ((np.abs(new - old).max(2) > 3) | c); out[q, :3] = new[q, :3]; out[c, 3] = np.minimum(cur[c, 3], new[c, 3]); out[c, :3] = new[c, :3]
            hole |= near; info['holes'] += int((new[..., 3][c] < 128).sum())
    # 色: 縁の近くだけ。位置を合わせた部品は、色合いの差だけをならして移す(明るさは今のまま)。緑から離れる向きの差だけを使う
    diff = (new - old)[..., :3]; both = (new[..., 3] > 40) & (old[..., 3] > 40)
    if soft:
        w = both.astype(np.float32); cd = (diff - lum(diff)[..., None]) * w[..., None]; diff = cv2.GaussianBlur(cd, (0, 0), .8) / np.maximum(cv2.GaussianBlur(w, (0, 0), .8), .05)[..., None]
        diff[(diff[..., 1] > (diff[..., 0] + diff[..., 2]) / 2)] = 0
    m = same & vis & both & (ed <= BAND) & ~hole; out[m, :3] = (cur[..., :3] + diff)[m]
    far = same & both & (ed > BAND) & ~hole & (np.abs(diff).max(2) > 8); info['far'] = int(far.sum())
    out = out.round().clip(0, 255); ch = (np.abs(out - cur).max(2) > 3) & vis
    info.update(px=int(vis.sum()), changed=int(ch.sum()), inside=int((ch & (ed > BAND)).sum()))
    return out, info

def run(cur, old, new, skip=(), write=False):
    C, O, N = load(cur), load(old), load(new); res = {}
    for n in sorted(C):
        if not os.path.exists(os.path.join(cur, 'Parts', n + '.png')): continue
        if any(n.startswith(s) for s in skip): res[n] = '触らない指定'; continue
        if n not in O or n not in N: res[n] = '組み直した物に無い'; continue
        c = png(cur, n); H, W = c.shape[:2]; o, w = [place(png(d, n), int(round(L[n]['x'] - C[n]['x'])), int(round(L[n]['y'] - C[n]['y'])), H, W) for d, L in ((old, O), (new, N))]
        o, info = patch(c, o, w); res[n] = info
        if o is not None and write and info['changed']: Image.fromarray(o.astype(np.uint8)).save(os.path.join(cur, 'Parts', n + '.png'))
    return res

if __name__ == '__main__':
    a = sys.argv[1:]; opt = lambda k: a[a.index(k) + 1] if k in a else None
    r = run(*a[:3], skip=[s for s in (opt('--skip') or '').split(',') if s], write='--write' in a)
    if opt('--json'): json.dump(r, open(opt('--json'), 'w'), ensure_ascii=False, indent=1)
    for n, i in r.items():
        print(f'{n:22s}', i if isinstance(i, str) else f"同じ{i['same']*100:5.1f}% 直した{i['changed']:6d}/{i['px']:6d} 内側{i['inside']:3d} すき間{i.get('holes', 0):4d}" + ('' if i['mode'] == 'そのまま' else f" ({i['mode']})") + (f" 移さなかった内側の差{i['far']}" if i['far'] else ''))
