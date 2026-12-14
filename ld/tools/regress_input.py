"""入力の読み込みまわりの回帰テスト(作った画像だけで動く。キャラの素材は使わない)。

  python ld/tools/regress_input.py

確かめること
  1 緑抜き: 輪郭線で囲まれた緑の服・瞳は、不透明のまま元の色。少し緑がかぶっただけの色は、これまでどおり緑を抑える。背景と背景に接する縁は抜ける。囲まれた穴(背景が見える所)も抜ける
  2 白目: 下まぶたの値が無い列(NaN)があっても、白目の層に NaN が出ない
  3 帽子: R00 と同じ座標の素材(5枚方式のC2)は、似た色の物があっても縮めて動かさない
  4 C2の列: 列ごと数px ずれた絵は戻す。大きくずれた絵は作り直しを勧める
"""
import os, sys, tempfile
import numpy as np
import cv2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import ldlib as L, ldfive
from key_unmix import key_unmix

fails = []
def check(name, ok, detail=''):
    print(('OK   ' if ok else 'NG   ') + name + (f'  ({detail})' if detail else ''))
    if not ok: fails.append(name)


def figure(W=240, H=320, shift=(0, 0), scale=1.0):
    """緑背景に、黒い輪郭線で囲んだ緑のスカートと黄色い上着、穴の開いた輪っか、細い紫の紐。"""
    im = np.zeros((H, W, 3), np.uint8); im[:] = (0, 255, 0)
    cx, cy = W / 2 + shift[0], H / 2 + shift[1]
    def P(x, y): return (int(cx + (x - W / 2) * scale), int(cy + (y - H / 2) * scale))
    cv2.rectangle(im, P(80, 60), P(160, 150), (230, 190, 40), -1)
    cv2.rectangle(im, P(80, 60), P(160, 150), (20, 20, 20), 2)
    skirt = np.array([P(70, 150), P(170, 150), P(200, 260), P(40, 260)], np.int32)
    cv2.fillPoly(im, [skirt], (60, 130, 75))                 # くすんだ緑(緑っぽさ 55)
    cv2.fillPoly(im, [np.array([P(90, 180), P(150, 180), P(160, 230), P(80, 230)], np.int32)], (70, 170, 90))   # 明るい緑(80)
    cv2.polylines(im, [skirt], True, (20, 20, 20), 2)
    cv2.circle(im, P(120, 40), int(18 * scale), (200, 60, 60), -1); cv2.circle(im, P(120, 40), int(18 * scale), (20, 20, 20), 2)
    cv2.circle(im, P(120, 40), int(7 * scale), (0, 255, 0), -1)   # 輪っかの穴: 背景が見える
    cv2.line(im, P(30, 100), P(60, 300), (110, 70, 140), 2)
    return im


def test_key():
    im = figure()
    k = key_unmix(im).astype(np.float32) / 255
    a = k[..., 3]
    inner = (slice(190, 220), slice(100, 140))               # 明るい緑の真ん中
    dull = (slice(160, 175), slice(110, 130))                # くすんだ緑
    check('緑抜き: 囲まれた明るい緑は不透明', a[inner].min() > .99, f'最小 {a[inner].min():.2f}')
    check('緑抜き: 囲まれたくすんだ緑は不透明', a[dull].min() > .99, f'最小 {a[dull].min():.2f}')
    d = np.abs(k[inner][..., :3] * 255 - im[inner]).max()
    check('緑抜き: 囲まれた緑は元の色のまま', d < 2, f'最大差 {d:.1f}')
    check('緑抜き: 背景は透明', a[5:20, 5:20].max() < .01)
    check('緑抜き: 輪っかの穴(背景が見える)は透明', a[40, 120] < .05, f'{a[40, 120]:.2f}')
    line = a[200, 40:50].max()
    check('緑抜き: 細い紐は残る', line > .8, f'{line:.2f}')
    # 緑が少しかぶっただけの白(緑っぽさ 12)は、内側でもこれまでどおり緑を抑える
    w = im.copy(); w[95:125, 95:145] = (225, 240, 228)
    kw = key_unmix(w).astype(np.float32)
    g = (kw[100:120, 100:140, 1] - np.maximum(kw[100:120, 100:140, 0], kw[100:120, 100:140, 2])).max()
    check('緑抜き: 緑が少しかぶった白は、内側でも緑かぶりを抑える', g <= 1, f'緑っぽさ {g:.1f}')
    kd = key_unmix(im, strong_despill=True).astype(np.float32)
    d2 = np.abs(kd[inner][..., :3] - im[inner]).max()
    check('緑抜き: 緑を強く抑える設定でも、はっきりした緑の服は元の色', d2 < 2, f'最大差 {d2:.1f}')
    # 毛先のすき間: 白い毛束の間に、純粋な緑まで届かない混ざった緑(74,146,74)が背景から入り込む
    t = np.zeros((120, 120, 3), np.uint8); t[:] = (0, 255, 0)
    cv2.rectangle(t, (20, 10), (100, 110), (220, 220, 225), -1)
    cv2.fillPoly(t, [np.array([(50, 10), (70, 10), (60, 35)], np.int32)], (74, 146, 74))
    kt = key_unmix(t).astype(np.float32)[12:22, 57:63]
    gt = (kt[..., 1] - np.maximum(kt[..., 0], kt[..., 2])).max()
    check('緑抜き: 毛先のすき間の混ざった緑は、従来どおり緑を抑えて半透明', gt <= 1 and kt[..., 3].max() < 200, f'緑っぽさ {gt:.0f}、不透明度 {kt[..., 3].max() / 255:.2f}')
    old = key_unmix(im, band=None).astype(np.float32)[..., 3] / 255
    check('緑抜き: 従来の抜き方(band=None)は今まで通り使える', old[inner].min() < .9, f'従来は {old[inner].min():.2f}')


def test_white_nan():
    H, W = 60, 80
    lash = np.zeros((H, W, 4), np.float32); lash[20, 20:60] = (0, 0, 0, 1)
    up = np.full(W, np.nan); up[20:60] = 20
    lo = np.full(W, np.nan); lo[22:58] = 34                  # 目尻の列は NaN のまま
    curve = dict(up=up, lo=lo, xa=20, xb=59, icx=40, icy=27)
    w = L.make_white(lash, curve, H, W)
    check('白目: 下まぶたが NaN の列があっても NaN を出さない', np.isfinite(w).all())
    check('白目: 白目自体は作られる', (w[..., 3] > .5).sum() > 100, f'{int((w[..., 3] > .5).sum())} 画素')


class _Ref:
    def __init__(self, rgba):
        self.rgba = rgba; self.H, self.W = rgba.shape[:2]; self.rgb = rgba[..., :3]; self.opaque = rgba[..., 3] > .5
        g = cv2.cvtColor((self.rgb * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
        self.dt = cv2.distanceTransform(255 - cv2.Canny(g, 50, 130), cv2.DIST_L2, 5)


def test_hat():
    H, W = 400, 300
    ref = np.zeros((H, W, 4), np.float32)
    def hat(img, x0, y0, s):
        cv2.ellipse(img, (int(x0 + 60 * s), int(y0 + 40 * s)), (int(60 * s), int(25 * s)), 0, 180, 360, (.35, .6, .35, 1), -1)
        cv2.rectangle(img, (int(x0), int(y0 + 38 * s)), (int(x0 + 120 * s), int(y0 + 46 * s)), (.2, .4, .2, 1), -1)
    hat(ref, 90, 40, 1.0)
    cv2.rectangle(ref, (40, 120), (260, 380), (.35, .6, .35, 1), -1)   # 同じ緑の服(帽子が吸い付きやすい)
    part = np.zeros_like(ref); hat(part, 90, 40, 1.0)
    out = L.align_cover(_Ref(ref), part, log := {}, 'hat', near=True)
    rec = log['hat_上半分で合わせた']
    check('帽子: R00と同じ座標の素材は倍率1のまま', abs(rec['倍率'] - 1) < .02, str(rec))
    b0, b1 = L.bbox(part[..., 3], .5), L.bbox(out[..., 3], .5)
    check('帽子: 位置もほぼ動かさない', max(abs(np.array(b0) - np.array(b1))) <= 3, f'{b0} → {b1}')


def test_column():
    W, H = 240, 320
    ref_rgb = figure(W, H)
    ref = _Ref(key_unmix(ref_rgb).astype(np.float32) / 255)
    base = L.fit_similarity(ref, key_unmix(figure(W, H)).astype(np.float32) / 255)[0]   # ずれの無い絵でも線の太さ分の距離はある
    for name, sh, sc, expect_fix, expect_ask in (('数pxのずれ', (-6, -8), 1.0, True, False),
                                                  ('ずれなし', (0, 0), 1.0, False, False),
                                                  ('大きなずれ', (-40, 30), .85, False, True)):
        cell = Image.fromarray(figure(W, H, sh, sc))
        fixed, rec = ldfive.register_column(cell, ref, False)
        check(f'C2の列: {name} → 列ごと直す={expect_fix}', rec.get('列ごと直した') == expect_fix, str(rec))
        check(f'C2の列: {name} → 作り直しを勧める={expect_ask}', bool(rec.get('作り直しを勧める')) == expect_ask)
        if expect_fix:
            k = key_unmix(np.asarray(fixed)).astype(np.float32) / 255
            r = L.fit_similarity(ref, k)
            check(f'C2の列: {name} → 直した後の線のずれがずれ無しと同程度', r[0] < base + .3, f'{r[0]:.2f}px（ずれ無し {base:.2f}px）')


def test_rows_and_white():
    import ldquality as q
    brows = [(x,40,x+16,44) for x in (2,27,52,77)]
    folds = [(x+3,50,x+10,53) for x in (2,27,52,77)]
    for middle,ok in [([brows,folds],True),([brows,folds[1:3]],True),
                      ([brows[::3]],True),([brows,brows],False)]:
        rows = [[0]*4, *middle, [0]*5]
        L.normalize_face_rows(rows,100,{'段ごとの数':list(map(len,rows))})
        check('F01: '+str(list(map(len,middle))), (list(map(len,rows)) == L.SHEET_LAYOUT)==ok)
        if ok: check('F01: 眉を保持',rows[1][::3]==brows[::3])
    e = dict(name='L',x=0,y=0,w=64,h=48)
    r = np.full((48,64,4),[252,219,196,255],np.uint8)
    r[15:33,12:52,:3] = 243
    iris = np.zeros((48,64),bool)
    iris[14:34,24:40] = True
    r[iris,:3] = 50
    bad = r.copy()
    bad[:,40:]=[252,219,196,255]
    check('白目: 一致', q.visible_white(e,r,r,iris)['score']==100)
    check('白目: 不足', q.visible_white(e,r,bad,iris)['lost']>0)
    check('白目: 余分', q.visible_white(e,bad,r,iris)['extra']>0)
    check('白目: 未検出', q.visible_white(e,r,bad,None)['score'] is None)


if __name__ == '__main__':
    test_rows_and_white()
    test_key(); test_white_nan(); test_hat(); test_column()
    print('\n' + ('すべて OK' if not fails else f'NG {len(fails)} 件: ' + '、'.join(fails)))
    sys.exit(1 if fails else 0)
