"""まつ毛に残る黒目の輪郭線(iris_ring)の回帰テスト。
合成した目で、閉じた輪・切れた輪・輪なし・下まぶたと接する黒目・欠品・ずれ・二度がけを試す。
引数に候補の layers フォルダーを渡すと、実際の層でも結果を表示する(期待値は付けない)。
  python3 tools/ring_regress.py [候補/…/layers ...]"""
import os, sys, numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ldsplit as S

H, W = 160, 200
CX, CY, IW, IH = 100, 85, 30, 36          # 黒目の中心と半径


def layer(mask):
    a = np.zeros((H, W, 4), np.float32); a[..., :3] = .2; a[..., 3] = mask.astype(np.float32); return a


def ellipse(cx, cy, rx, ry, th=-1):
    m = np.zeros((H, W), np.uint8); cv2.ellipse(m, (cx, cy), (rx, ry), 0, 0, 360, 1, th); return m > 0


def eye(ring=True, gap=0, lower_lid=False, half=False):
    white = ellipse(CX, CY, 60, 34)
    iris = ellipse(CX, CY, IW // 2 + 1, IH // 2 + 1) & white if lower_lid else ellipse(CX, CY, IW // 2, IH // 2)
    lash = np.zeros((H, W), np.uint8)
    cv2.ellipse(lash, (CX, CY + 10), (66, 48), 0, 200, 340, 1, 7)          # 上まつ毛の弧
    if lower_lid:
        cv2.ellipse(lash, (CX, CY - 30), (62, 50), 0, 30, 150, 1, 2)        # 下まぶたの線(黒目の下を通る)
    lash = lash > 0
    if ring:
        r = ellipse(CX, CY, IW // 2, IH // 2, 2)
        if half:
            r[CY:, :] = False
        if gap:
            r[CY + 4:CY + 4 + gap, CX + 10:] = False                         # 右下を gap px 切る
        lash |= r
    return layer(lash), layer(iris), layer(white), lash


def kept_upper(before, after_a):
    top = before.copy(); top[CY - IH // 2 + 2:, :] = False                   # 黒目の上端より上 = 上まつ毛
    return float((after_a[top] > .5).sum() / max(1, top.sum()))


ok = fail = 0
def check(name, cond, info=''):
    global ok, fail
    print(('OK  ' if cond else 'NG  ') + name + ('' if cond else '  ' + str({k: v for k, v in info.items() if k != 'まつ毛'} if isinstance(info, dict) else info)))
    ok += cond; fail += (not cond)


la, ir, wh, m = eye()
r = S.iris_ring(la, ir, wh)
check('閉じた輪を外す', r['判定'] == '除去' and r['除去px'] > 50, r)
check('閉じた輪: 上まつ毛は残る', kept_upper(m, r['まつ毛'][..., 3]) > .97, kept_upper(m, r['まつ毛'][..., 3]))
check('閉じた輪: 外した後に輪が残らない', r['外した後の横の縁の重なり'] < .1 and not r['残りあり'], r)
check('元の層は書き換えない', la[..., 3].sum() == m.sum())
r2 = S.iris_ring(r['まつ毛'], ir, wh)
check('二度がけでは何もしない', r2['判定'] is None and r2['除去px'] == 0, r2)

for g in (1, 2, 3):
    la, ir, wh, m = eye(gap=g); r = S.iris_ring(la, ir, wh)
    check(f'{g}px 切れた輪も外す', r['判定'] == '除去' and r.get('すき間を埋めた') and kept_upper(m, r['まつ毛'][..., 3]) > .97, r)

la, ir, wh, m = eye(half=True); r = S.iris_ring(la, ir, wh)
check('下半分が無い輪は外さず確認を促す', r['判定'] == '要確認' and r['除去px'] == 0, r)

la, ir, wh, m = eye(ring=False); r = S.iris_ring(la, ir, wh)
check('輪の無い目には触れない', r['判定'] is None and r['除去px'] == 0, r)

la, ir, wh, m = eye(ring=False, lower_lid=True); r = S.iris_ring(la, ir, wh)
check('下まぶたに接する黒目: 下まぶたの線を消さない', r['除去px'] == 0, r)

la, ir, wh, m = eye()
r = S.iris_ring(la, None, wh); check('黒目が欠品: 何もしない', r['判定'] is None and r['除去px'] == 0, r)
r = S.iris_ring(la, layer(np.zeros((H, W), bool)), wh); check('黒目が空: 何もしない', r['判定'] is None and r['除去px'] == 0, r)
r = S.iris_ring(la, ir, None); check('白目が欠品: 外さず確認を促す', r['判定'] == '要確認' and r['除去px'] == 0, r)
r = S.iris_ring(None, ir, wh); check('まつ毛が欠品: 何もしない', r['判定'] is None, r)

M = np.float32([[1, 0, 50], [0, 1, 0]])
r = S.iris_ring(la, cv2.warpAffine(ir, M, (W, H)), cv2.warpAffine(wh, M, (W, H)))
check('黒目・白目が 50px ずれている: 外さない', r['除去px'] == 0, r)

for d in sys.argv[1:]:
    from PIL import Image
    ld = lambda p: np.array(Image.open(p).convert('RGBA')).astype(np.float32) / 255. if os.path.exists(p) else None
    for sd in 'LR':
        r = S.iris_ring(*(ld(os.path.join(d, f'{n}_{sd}.png')) for n in ('lash', 'iris', 'white')))
        print('    ', d, sd, {k: v for k, v in r.items() if k != 'まつ毛'})

print('合格', ok, '失敗', fail)
sys.exit(1 if fail else 0)
