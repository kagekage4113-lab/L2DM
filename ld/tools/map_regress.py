# -*- coding: utf-8 -*-
"""色分けの図(ldmap)・届いた絵の点検(ldcheck)・PSD の行き来(ldpsd)の回帰テスト。作った絵だけで動く。キャラの素材も Gemini も使わない。

  python ld/tools/map_regress.py

確かめること
  1 図の読み取り: 境目が数px ゆがみ、色が少しずれ、全体が動いて少し拡大された図でも、部品の画素が合う。見えている画素は立ち絵の色のまま
  2 左右の横髪を取り違えた図は、入れ替える。体の絵(C1)に無い所を「体」と塗った図は、となりの部品に直す
  3 点検: 立ち絵がそのまま返った図・大きく拡大された図・違う縦横比・消し残りのある体を見つける
  4 頼む一覧: color_map の時だけ M01 が入り、H01 と C2 が消える。無い時は今までと同じ
  5 PSD: 書き出して読み戻すと画素まで同じ。直した層だけが手直しに入り、外せる。Pillow でも読める
"""
import json, os, sys, tempfile
import numpy as np, cv2
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ldmap as M, ldcheck as C, ldpsd as D, ldlib as L, ld_requests as R

W, H = 432, 576; BAD = []
def ok(name, t, note=''):
    print(('○ ' if t else '× ') + name, note); BAD.extend([] if t else [name])

def figure():
    """立ち絵のかわり: 髪・顔・服・スカート・飾りのある人の形。戻り値: RGBA, 番号の地図, spec"""
    spec = dict(name='test', format='v2', side_hair=True, color_map=True, accessories=[dict(id='A1', label='リボン', part='acc', desc='頭の赤いリボン')], sway=[dict(id='S1', label='スカート', part='skirt', desc='青いスカート')])
    ids = [c[0] for c in M.classes(spec)]; z = 4; im = Image.new('RGB', (W * z, H * z)); lb = Image.new('L', im.size); a, b = ImageDraw.Draw(im), ImageDraw.Draw(lb)
    def put(n, kind, xy, col):
        xy = [tuple(v * z for v in p) for p in xy]; (getattr(a, kind)(xy, fill=col, outline=(45, 25, 30), width=2 * z)); getattr(b, kind)(xy, fill=ids.index(n))
    put('R04', 'ellipse', [(130, 60), (302, 290)], (150, 105, 60)); put('BODY', 'polygon', [(150, 250), (282, 250), (320, 400), (300, 540), (132, 540), (112, 400)], (235, 235, 245)); put('S1', 'polygon', [(150, 380), (282, 380), (330, 500), (102, 500)], (60, 90, 190))
    put('FACE', 'rectangle', [(200, 210), (232, 262)], (250, 220, 200)); put('FACE', 'ellipse', [(160, 90), (272, 235)], (255, 230, 212)); put('R06L', 'polygon', [(150, 130), (172, 130), (166, 330), (150, 300)], (205, 150, 90)); put('R06R', 'polygon', [(260, 130), (282, 130), (282, 300), (266, 330)], (205, 150, 90))
    put('R05', 'polygon', [(146, 160), (160, 80), (216, 58), (272, 80), (286, 160), (262, 190), (250, 140), (232, 175), (216, 135), (196, 178), (182, 140), (168, 190)], (220, 165, 100)); put('A1', 'polygon', [(216, 66), (170, 30), (176, 84), (216, 74), (256, 84), (262, 30)], (210, 40, 50))
    rgb = np.array(im.resize((W, H), Image.LANCZOS)); l = np.array(lb.resize((W, H), Image.NEAREST)).astype(int); return np.dstack([rgb, (l > 0).astype(np.uint8) * 255]), l, spec, ids

def draw(l, spec, rng, warp=2.5, shift=(6, -5), scale=1.01, tint=18):
    """生成AIの図のまね: 境目をゆがめ、色をずらし、少し動かす"""
    f = [cv2.GaussianBlur(rng.normal(size=l.shape).astype(np.float32), (0, 0), 6) for _ in 'xy']; f = [v / np.abs(v).max() * warp for v in f]; y, x = np.mgrid[:H, :W].astype(np.float32)
    q = cv2.remap(l.astype(np.uint8), x + f[0], y + f[1], cv2.INTER_NEAREST); col = np.array([c[2] for c in M.classes(spec)], np.float32); col[1:] += rng.uniform(-tint, tint, col[1:].shape); im = col[q].clip(0, 255).astype(np.uint8)
    return cv2.GaussianBlur(cv2.warpAffine(im, np.float32([[scale, 0, shift[0]], [0, scale, shift[1]]]), (W, H), borderValue=(0, 255, 0)), (0, 0), .8)

def main():
    rng = np.random.default_rng(1); src, l, spec, ids = figure()
    with tempfile.TemporaryDirectory() as t:
        d = os.path.join(t, 'test'); [os.makedirs(os.path.join(d, s)) for s in ('source', 'gemini', 'out/layers', 'out/unity/Layout')]; sp = os.path.join(d, 'source', '立ち絵.png'); Image.fromarray(src).save(sp); json.dump(spec, open(os.path.join(d, 'spec.json'), 'w', encoding='utf-8')); ref = L.Ref(sp); f = os.path.join(d, 'gemini', 'M01.png'); save = lambda im, p=f: Image.fromarray(im).save(p)
        # 1
        save(draw(l, spec, rng)); pr = []; g, _ = M.read(f, ref, spec, pr, {}); e = float((g != l)[l > 0].mean()); ok('ゆがんだ図でも部品が合う', e < .03 and not pr, f'(違う画素 {e * 100:.1f}%、注意 {pr})')
        P, g, _ = M.split(f, ref, spec, True, {}, []); o = np.zeros((H, W, 4), np.float32); body = np.dstack([ref.rgb, (np.isin(l, [ids.index('BODY'), ids.index('FACE')])).astype(np.float32)])
        for x in (P['R04'], body, P['S1'], P['R06'], P['R05'], P['A1']): o = D.over(o, x)
        m = cv2.erode(ref.opaque.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0; v = float((np.abs(o[..., :3] - ref.rgb).max(-1) < .1)[m].mean()); ok('重ねると立ち絵に戻る', v > .97, f'(同じ色 {v * 100:.1f}%)'); ok('顔の奥にも後ろ髪がある', float((P['R04'][..., 3] > .9)[(l == ids.index('FACE')) & (np.arange(H)[:, None] < 200)].mean()) > .95)
        x = draw(l, spec, rng, shift=(0, 0), scale=1); pad = np.zeros((round(W * 1.5), W, 3), np.uint8); pad[..., 1] = 255; y0 = (len(pad) - H) // 2; pad[y0:y0 + H] = x; save(pad); pr = []; g, _ = M.read(f, ref, spec, pr, {}); ok('縦長(2:3)で返った図も、上下の余白を外して合わせる', float((g != l)[l > 0].mean()) < .03 and not pr, f'{pr}')
        # 2
        s = l.copy(); a, b = ids.index('R06L'), ids.index('R06R'); s[l == a] = b; s[l == b] = a; save(draw(s, spec, rng)); lg = {}; g, _ = M.read(f, ref, spec, [], lg); ok('左右の取り違えを直す', lg['色分けの図'].get('横髪の左右を入れ替えた') is True and float((g != l)[l > 0].mean()) < .03)
        s = l.copy(); q = (l == ids.index('R04')) & (np.arange(W)[None] > 285); s[q] = ids.index('BODY'); save(draw(s, spec, rng)); c1 = (l == ids.index('BODY')).astype(np.float32); g, _ = M.read(f, ref, spec, [], {}, c1); ok('体の絵に無い「体」を、となりの部品に直す', float((g == ids.index('BODY'))[q].mean()) < .1)
        y, x = np.mgrid[:H, :W]; s = l.copy(); q = (l == ids.index('S1')) & (y > 485); tube = np.isin(l, [a, b]) & (y > 190) & (y < 225); save(draw(l, spec, rng)); base = float((M.read(f, ref, spec, [], {}, c1)[0] == l)[tube].mean()); s[q] = ids.index('FACE'); s[tube] = ids.index('BODY'); save(draw(s, spec, rng)); g, _ = M.read(f, ref, spec, [], {}, c1); ok('白いすそを「顔」の色で塗った図を直す', float((g == ids.index('S1'))[q].mean()) > .9, f'({float((g == ids.index("S1"))[q].mean()):.2f})'); ok('横髪の筒を「体」の色で塗った図を直す', float((g == l)[tube].mean()) > .9 * base, f'({float((g == l)[tube].mean()):.2f}、正しい図なら {base:.2f})')
        # 3
        green = np.zeros((H, W, 3), np.uint8); green[..., 1] = 255; full = np.where(l[..., None] > 0, src[..., :3], green); body = np.where((l == ids.index('BODY'))[..., None], src[..., :3], green); judge = lambda rid, im: (save(im, os.path.join(t, 'x.png')), save(draw(l, spec, rng)), C.run(d, [rid], {rid: os.path.join(t, 'x.png')})[0]['判定'])[2]
        ok('点検: 正しい図は OK', judge('M01', draw(l, spec, rng)) == 'OK'); ok('点検: 立ち絵がそのまま返った図', judge('M01', full) == '頼み直し'); ok('点検: 大きく拡大された図', judge('M01', draw(l, spec, rng, scale=1.2, shift=(-40, -50))) == '頼み直し')
        ok('点検: 体だけの絵は OK', judge('C1', body) == 'OK'); ok('点検: 体にスカートが残っている', judge('C1', np.where((l == ids.index('S1'))[..., None], src[..., :3], body)) == '頼み直し'); ok('点検: 縦横の比が違う', judge('C1', cv2.resize(body, (W, W))) == '頼み直し')
        # 4
        n = [r[0] for r in R.build(spec)]; o_ = [r[0] for r in R.build({k: v for k, v in spec.items() if k != 'color_map'})]; ok('頼む一覧', 'M01' in n and not {'H01', 'C2'} & set(n) and {'H01', 'C2'} <= set(o_) and 'M01' not in o_, f'{n} / 今まで {o_}'); ok('一括の依頼文に図の決まりが入る', '塗り分けの図' in R.batch_prompt(spec))
        # 5
        names = {'hair_back': P['R04'], 'body': body_rgba(src, l, ids), 'hair_front_1': P['R05']}; [L.save_rgba(x, os.path.join(d, 'out', 'layers', k + '.png')) for k, x in names.items()]; json.dump(dict(items=[dict(name=k, order=i * 10, active=True) for i, k in enumerate(names)]), open(os.path.join(d, 'out', 'unity', 'Layout', 'rough_layout.json'), 'w'))
        p, n = D.export(d); size, L_ = D.read_layers(p); same = all((D.rgba(os.path.join(d, 'out', 'layers', k + '.png')) * (im[..., 3:] > 0) == im * (im[..., 3:] > 0)).all() for k, im in L_ if k in names); ok('PSD: 書き出しと読み戻しで同じ', size == (W, H) and n == 3 and same and [k for k, _ in L_][:3] == list(names)); ok('PSD: 同じ物は手直しにしない', D.imp(d, p)[0] == {})
        E = [(k, im.copy(), True) for k, im in L_]; E[2][1][150:160, 200:210] = (255, 0, 0, 255); q = os.path.join(t, 'e.psd'); D.write_psd(q, size, E + [('新しい層', E[0][1], True)], E[0][1]); got, odd, _ = D.imp(d, q); ok('PSD: 直した層だけを受け取る', list(got) == ['hair_front_1'] and odd == ['新しい層'] and list(D.load_edits(d)) == ['hair_front_1']); ok('PSD: 手直しを外せる', D.clear(d) == ['hair_front_1'] and not D.load_edits(d))
        with Image.open(p) as im: ok('PSD: Pillow でも読める', im.size == (W, H) and len(im.layers) == 4)
    print('不合格: ' + '、'.join(BAD) if BAD else '合格'); return bool(BAD)

def body_rgba(src, l, ids): return np.dstack([src[..., :3], (l == ids.index('BODY')) * 255]).astype(np.float32) / 255

if __name__ == '__main__': sys.exit(main())
