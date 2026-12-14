"""InnerWear(衣装の原型)の試験。python tools/innerwear_test.py で全部。Unity は使わない。

緑抜き(飾りを残す・遠いゴミは捨てる・レースの穴は透明のまま)、本体と飾りの分け方、型(brief/shorts)、
原型の読み込み(壊れた原型は外す)、合わせの式(同じ形なら拡大1・ずれ0、ずらした脚に付いていく)、
本物の原本があれば基準(P01 を L01 に描いた位置)との差。
"""
import json, os, shutil, sys, tempfile
import numpy as np, cv2
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); LD = os.path.dirname(HERE)
sys.path.insert(0, LD); sys.path.insert(0, HERE)
from basematch import registry, innerwear as IW
import innerwear_import as II

FAILS = []
def check(name, cond):
    print(('OK  ' if cond else 'NG  ') + name)
    if not cond: FAILS.append(name)

GREEN = np.array([0, 1, .004], np.float32)


def canvas(h=600, w=600):
    return np.ones((h, w, 3), np.float32) * GREEN


def draw_brief(c, x0=200, x1=400, y0=150, y1=300, holes=False):
    """台形 + 股の三角の白いパンツ。"""
    pts = np.array([[x0, y0], [x1, y0], [x1 - 10, y0 + 70], [(x0 + x1) // 2 + 15, y1], [(x0 + x1) // 2 - 15, y1], [x0 + 10, y0 + 70]], np.int32)
    cv2.fillPoly(c, [pts], (1, 1, 1))
    cv2.polylines(c, [pts], True, (.2, .2, .2), 2)
    if holes:
        for x in range(x0 + 20, x1 - 20, 20): cv2.circle(c, (x, y0 + 10), 3, tuple(float(v) for v in GREEN), -1)
    return c


root = tempfile.mkdtemp()
try:
    # ---- 緑抜き
    c = draw_brief(canvas(), holes=True)
    cv2.circle(c, (410, 160), 9, (1, 1, 1), -1)            # 本体の外にくっついていない小さなリボン(近い)
    cv2.circle(c, (580, 580), 6, (1, 1, 1), -1)            # 遠いゴミ
    col, a, g, klog = II.key_green(c)
    check('緑抜き: 近くの小さな飾りを残す', a[160, 410] > .5)
    check('緑抜き: 遠いゴミは捨てる', a[580, 580] < .5)
    check('緑抜き: レースの穴は透明のまま', a[160, 220] < .5)
    check('緑抜き: 縁の緑かぶりを直す(不透明の所に緑が強い色が残らない)', float(((a > .5) & (col[..., 1] - np.maximum(col[..., 0], col[..., 2]) > .04)).sum()) == 0)
    body, deco, r = II.split_body(a)
    check('本体: レースの穴があっても本体は1つにつながる', cv2.connectedComponents(body.astype(np.uint8))[0] == 2)
    check('飾り: くっついていないリボンは本体に入らない', not body[160, 410])
    meas = II.measure(body)
    check('型: 台形のパンツは brief', meas['type'] == 'brief')
    check('点: 腰の左右が本体の外の端', abs(meas['waistLeft'][0] - 200) <= 3 and abs(meas['waistRight'][0] - 400) <= 3)
    check('点: 股の下端', abs(meas['crotchBottom'][1] - 300) <= 3)
    check('点: 飾り込みの外枠を腰幅にしない(リボンの x=419 を右端にしない)', meas['waistRight'][0] < 405)

    # ---- shorts: 股から下に左右の筒
    c2 = canvas(700, 600)
    cv2.rectangle(c2, (200, 100), (400, 300), (1, 1, 1), -1)
    cv2.rectangle(c2, (190, 300), (290, 600), (1, 1, 1), -1); cv2.rectangle(c2, (310, 300), (410, 600), (1, 1, 1), -1)
    cv2.rectangle(c2, (190, 590), (410, 600), (1, 1, 1), -1)   # 裾同士がくっついて脚の間が囲まれる
    _, a2, _, _ = II.key_green(c2); b2, _, _ = II.split_body(a2); m2 = II.measure(b2)
    check('型: 股の下に長い2本の筒は shorts(裾がくっついて囲まれた脚の間も穴として埋めない)', m2['type'] == 'shorts')
    check('点: shorts の股は左右に分かれ始める行', abs(m2['crotch'][1] - 300) <= 4)

    # ---- 原型フォルダと読み込み
    src = os.path.join(root, 'src'); os.makedirs(src)
    Image.fromarray((draw_brief(canvas()) * 255).astype(np.uint8)).save(os.path.join(src, 'P90.png'))
    out = os.path.join(root, 'bases', 'innerwear'); os.makedirs(out)
    gid, meta, chk, _ = II.import_one(os.path.join(src, 'P90.png'), out, .5)
    ok, bad = registry.load_all('innerwear', os.path.join(root, 'bases'))
    check('読み込み: 取り込んだ衣装が候補になる', [m['id'] for m in ok] == [gid])
    os.makedirs(os.path.join(out, 'iw_broken_v1')); open(os.path.join(out, 'iw_broken_v1', 'base.json'), 'w').write('{ 壊れた')
    d = os.path.join(out, 'iw_noimg_v1'); os.makedirs(d)
    json.dump(dict(meta, id='iw_noimg_v1'), open(os.path.join(d, 'base.json'), 'w'))
    ok, bad = registry.load_all('innerwear', os.path.join(root, 'bases'))
    check('読み込み: 壊れた原型・絵の無い原型は外して、理由を返す(止まらない)', [m['id'] for m in ok] == [gid] and len(bad) == 2)
    tr = meta['transform']
    check('変換: 原本 → 切り抜き → 縮小 が base.json にある', tr['縮小'] == .5 and len(tr['切り抜き']) == 4)

    # ---- 合わせの式: 同じ形の脚(腰の縁がパンツの縁と同じ)なら 拡大1 で、縁のずれが小さい
    G = IW.load_garment(ok[0])
    H, W = 500, 300
    legimg = np.zeros((H, W, 4), np.float32); legimg[..., :3] = (1, .85, .7)
    gb = G['body']; gh, gw = gb.shape
    s0, tx0, ty0 = 1.2, 40., 20.
    M = np.array([[s0, 0, tx0], [0, s0, ty0]], np.float32)
    hip = cv2.warpAffine(gb.astype(np.float32), M, (W, H)) > .5
    top = int(np.flatnonzero(hip.any(1)).min()); cr_y = int(ty0 + s0 * G['lm']['crotchBottom'][1])
    leg = np.zeros((H, W), bool)
    rows = np.flatnonzero(hip.any(1))
    for y in range(top, H - 10):
        yy = min(y, int(ty0 + s0 * (G['lm']['waistCenter'][1] + .45 * (G['lm']['crotchBottom'][1] - G['lm']['waistCenter'][1]))))
        xs = np.flatnonzero(hip[yy]); leg[y, xs[0]:xs[-1] + 1] = True
    leg[cr_y - 2:, int(tx0 + s0 * gw / 2) - 3:int(tx0 + s0 * gw / 2) + 4] = False     # 股から下で左右に分かれる
    legimg[..., 3] = leg
    ld_ = os.path.join(root, 'bases', 'leg', 'leg_t_v1'); os.makedirs(ld_)
    Image.fromarray((legimg * 255).astype(np.uint8), 'RGBA').save(os.path.join(ld_, 'leg.png'))
    json.dump(dict(schemaVersion=1, id='leg_t_v1', kind='leg', shape='standard', pose='front', mirrorSafe=True, mask='leg.png', source='試験',
                   landmarks=dict(hipLeft=None, hipRight=None, kneeLeft=None, kneeRight=None)), open(os.path.join(ld_, 'base.json'), 'w'))
    lm_ = registry.load_all('leg', os.path.join(root, 'bases'))[0][0]
    L = IW.leg_space(lm_)
    T = IW.solve(G, L)
    check(f"合わせ: 同じ形の脚なら拡大率がほぼ同じ({T['s']:.3f} と {s0})", abs(T['s'] - s0) < .05)
    check(f"合わせ: 腰の縁のずれが 1.5px 以内({T['err']:.2f})", T['err'] < 1.5)
    # 脚を右へ 30px ずらすと、衣装も 30px 動く
    L2 = dict(L, L=L['L'] + 30, R=L['R'] + 30)
    T2 = IW.solve(G, L2)
    check(f"合わせ: 脚をずらすと衣装も同じだけ動く({T2['tx'] - T['tx']:.1f}px)", abs(T2['tx'] - T['tx'] - 30) < 1)
    P = IW.padded_leg(L, 50)
    rgba, b_, d_, T3, mm = IW.fit(G, P)
    check('合わせ: 沿わせても縦は動かない(股のずれ 0)', abs(mm['股ずれpx']) < .5)
    v, why = IW.verdict(dict(mm, 腰ずれ平均px=5.0))
    check('判定: 腰ずれが基準を超えたら要確認と理由', v == '要確認' and '平均' in why)

    # ---- キャラの上の検査(穴・はみ出し・体の縁)
    H_, W_ = 400, 400
    legc = np.zeros((H_, W_), bool); legc[100:400, 120:280] = True            # 原型の脚(腰から下の四角)
    out = np.zeros((H_, W_, 4), np.float32); out[150:220, 125:275, 3] = 1     # 衣装
    bodyc = out[..., 3] > .5
    Tc = dict(s=1., tx=0., ty=0.)
    Gd = dict(type='brief', landmarks={}, H=1, W=1, lm=dict(crotchBottom=np.array([200., 220.], np.float32)))
    IW_side = IW.side_rows
    IW.side_rows = lambda g: ((150, 200), (150, 200))
    try:
        full = legc.copy()
        m = IW._char_metrics(Gd, Tc, out, bodyc, full, np.zeros_like(full), legc, 160., 300.)
        check(f"キャラ: 体の腰が原型どおりあれば穴 0・はみ出し 0({m['穴']}, {m['突出']})", m['穴'] == 0 and m['突出'] == 0)
        nohip = legc.copy(); nohip[100:260] = False                          # 腰が無い(脚が現行のままの時)
        m = IW._char_metrics(Gd, Tc, out, bodyc, nohip, np.zeros_like(full), legc, 160., 300.)
        check(f"キャラ: スカートの中に腰が無ければ穴を数える({m['穴']}px)", m['穴'] > 1000)
        thin = legc.copy(); thin[:, 120:123] = False; thin[:, 277:280] = False   # 縁が 3px 細いだけ
        m = IW._char_metrics(Gd, Tc, out, bodyc, thin, np.zeros_like(full), legc, 160., 300.)
        check(f"キャラ: 体の縁が少し細いだけなら穴にしない({m['穴']}px)", m['穴'] == 0)
        legs2 = legc.copy(); legs2[220:, 205:218] = False                     # 股より下で太ももの間が空く(原型の内側の線とずれた所)
        m = IW._char_metrics(Gd, Tc, out, bodyc, legs2, np.zeros_like(full), legc, 160., 300.)
        check(f"キャラ: 股より下の太ももの間のすき間は穴にしない({m['穴']}px)", m['穴'] == 0)
        legs3 = legs2.copy(); legs3[220:250, 125:160] = False                  # 太ももの外側が欠ける(体が足りない)
        m = IW._char_metrics(Gd, Tc, out, bodyc, legs3, np.zeros_like(full), legc, 160., 300.)
        check(f"キャラ: 太ももの外側が欠けるのは穴のまま({m['穴']}px)", m['穴'] > 300)
        upper = np.zeros_like(full); upper[100:210] = True
        m = IW._char_metrics(Gd, Tc, out, bodyc, full, upper, legc, 160., 300.)
        check(f"キャラ: 上の層に隠れない衣装を数える({int(m['見えるmask'].sum())}px)", int(m['見えるmask'].sum()) == 10 * 150)
        e = IW._body_edges(thin, bodyc)
        check('キャラ: 体の縁を行ごとに取る', e is not None and e[0][160] == 123 and e[1][160] == 276)
    finally:
        IW.side_rows = IW_side

    # ---- 輪郭だけの原型(試験形状)も、輪郭を塗った脚で衣装を合わせられる
    tb = {m['id']: m for m in registry.load_all('leg')[0]}.get('leg_standard_front_v1')
    if tb and not tb.get('mask'):
        Lt = IW.leg_space(tb)
        check(f"輪郭だけの原型: 塗った脚の枠が 0〜高さ、股が輪郭の位置({Lt['top']}, {Lt['bottom']}, {Lt['crotch']:.1f})",
              Lt['top'] == 0 and Lt['bottom'] == IW.RASTER_H and abs(Lt['crotch'] - .12 * IW.RASTER_H) < 1.5)

    # ---- 色の変更(生地の色ひとつ。線・陰影・透明度を残す)
    yy, xx = np.mgrid[0:120, 0:160]
    img = np.zeros((120, 160, 4), np.float32); img[..., 3] = 1; img[:, :10, 3] = 0           # 左は透明
    shade = .95 - .25 * (xx / 160.)                                                          # 横に陰影
    img[..., :3] = shade[..., None]; img[50:53, :, :3] = .1                                  # 3px の線
    pc = IW.color_params(img)
    check(f"色: 生地の明るさを測る({pc['生地の明るさ']})", .85 < pc['生地の明るさ'] < .96)
    fab = (img[..., 3] > .5); fab[50:53] = False
    L0 = img[..., :3] @ np.array([.299, .587, .114], np.float32)
    for col in ('#FFFFFF', '#111111', '#D02030', '#2850C8'):
        o = IW.recolor(img, pc, col); Lo = o[..., :3] @ np.array([.299, .587, .114], np.float32)
        cr = np.corrcoef(L0[fab], Lo[fab])[0, 1]
        ok = (np.array_equal(o[..., 3], img[..., 3]) and np.allclose(o[50:53, 10:, :3], img[50:53, 10:, :3], atol=1e-4)
              and cr > .98 and (Lo[fab].max() - Lo[fab].min()) > .08)
        check(f"色 {col}: 透明度と線はそのまま、陰影の向きが同じ(相関 {cr:.3f})、陰影の幅 {Lo[fab].max() - Lo[fab].min():.3f}", ok)
    o = IW.recolor(img, pc, '#D02030'); h = o[60:110, 40:150, :3].mean((0, 1))
    check('色: 赤を指定したら赤くなる', h[0] > h[1] + .2 and h[0] > h[2] + .2)
    check('色: 色の指定が無ければ元の絵のまま', np.array_equal(IW.recolor(img, pc, None), img))

    # ---- 裾を縮める(脚の筒がある衣装だけ。股より上は変えない)
    tube = np.zeros((100, 60, 4), np.float32); tube[10:90, 10:50] = [.9, .9, .9, 1]; tube[50:90, 28:32, 3] = 0
    tb = tube[..., 3] > .5
    gt = dict(rgba=tube, body=tb, deco=np.zeros_like(tb), type='shorts',
              lm=dict(crotchBottom=np.array([30., 50.], np.float32), hemLeftOuter=np.array([10., 89.], np.float32),
                      hemRightOuter=np.array([50., 89.], np.float32), waistCenter=np.array([30., 10.], np.float32)))
    gs = IW.shorten(gt, .5)
    rows = np.flatnonzero(gs['body'].any(1))
    check(f'裾: 股から下が半分に縮み(下端 {rows.max()})、股より上は同じ', abs(rows.max() - 69) <= 1 and np.array_equal(gs['rgba'][:50], tube[:50])
          and abs(float(gs['lm']['hemLeftOuter'][1]) - 69.5) < .01 and float(gs['lm']['waistCenter'][1]) == 10.)
    gb_ = dict(gt, lm=dict(gt['lm'], hemLeftOuter=np.array([10., 52.], np.float32), hemRightOuter=np.array([50., 52.], np.float32)))
    check('裾: 脚の筒がある衣装だけを縮める対象にする', IW.has_leg_tubes(gt) and not IW.has_leg_tubes(gb_))

    # ---- はみ出し: 体(おしり・太もも)が衣装の外に出る所を数え、衣装を横に広げて覆う
    Hh = Ww = 400
    gw_ = dict(type='shorts', lm=dict(waistCenter=np.array([200., 100.], np.float32), crotchBottom=np.array([200., 220.], np.float32),
                                     hemLeftOuter=np.array([150., 300.], np.float32), hemRightOuter=np.array([250., 300.], np.float32)))
    Ti = dict(s=1., tx=0., ty=0.)
    bc = np.zeros((Hh, Ww), bool); bc[100:220, 150:251] = True; bc[220:301, 150:199] = True; bc[220:301, 202:251] = True
    ow = np.zeros((Hh, Ww, 4), np.float32); ow[bc] = (1, 1, 1, 1)
    bw = np.zeros((Hh, Ww), bool); bw[60:110, 160:241] = True; bw[110:220, 144:257] = True; bw[220:380, 142:200] = True; bw[220:380, 201:259] = True
    bw[60:250, 272:286] = True                       # 離れた腕は数えない
    _, c0 = IW.overflow(gw_, Ti, ow, bc, bw)
    check(f'はみ出し: 衣装より太い腰と太ももを数え、離れた腕は数えない(腰 {c0["腰"]}、太もも外 {c0["太もも外"]})', c0['腰'] > 500 and c0['太もも外'] > 500)
    o2, b2, d2, w2 = IW.widen(gw_, Ti, ow, bc, np.zeros_like(bc), bw)
    _, c1 = IW.overflow(gw_, Ti, o2, b2, bw)
    xs0 = np.flatnonzero(b2[100]); xs1 = np.flatnonzero(b2[101])
    check(f'はみ出し: 横に広げると 0 になる({c1["計"]}px)、腰の帯の上端は動かない({xs0[0]}〜{xs0[-1]})',
          c1['計'] == 0 and abs(int(xs0[0]) - 150) <= 1 and abs(int(xs0[-1]) - 250) <= 1)
    check(f'はみ出し: 広げは片側で幅の {w2["最大の広げ率"]:.0%}、作り直しは勧めない', 0 < w2['最大の広げ率'] < IW.WIDEN_WARN and not w2['作り直しを勧める'])
    bj = bw.copy(); bj[150:154, 257:330] = True      # 腰の横につながった腕(体の縁が跳ぶ)は追わない
    _, _, _, w3 = IW.widen(gw_, Ti, ow, bc, np.zeros_like(bc), bj)
    check(f'はみ出し: 腰につながった腕へは広げない({w3["最大の広げ率"]:.3f} と {w2["最大の広げ率"]:.3f})', abs(w3['最大の広げ率'] - w2['最大の広げ率']) < .01)
    ok_ = np.zeros((Hh, Ww), bool); ok_[60:110, 160:241] = True; ok_[110:220, 152:249] = True; ok_[220:380, 152:198] = True; ok_[220:380, 203:249] = True
    o4, b4, _, w4 = IW.widen(gw_, Ti, ow, bc, np.zeros_like(bc), ok_)
    check('はみ出し: 体が衣装の中に収まっていれば何もしない', IW.overflow(gw_, Ti, ow, bc, ok_)[1]['計'] == 0 and np.array_equal(o4, ow) and w4['最大の広げ率'] == 0)

    # ---- 本物の原本があれば: 基準(P01 を L01 に描いた位置)と、自動の位置の差
    real = os.path.join(os.path.dirname(LD), 'LD_claude', 'BaseMatch_Duet')
    if os.path.isdir(os.path.join(real, 'LegBase', 'original')) and registry.load_all('innerwear')[0]:
        import innerwear_fit as IF
        gm = {m['id']: m for m in registry.load_all('innerwear')[0]}; lm = {m['id']: m for m in registry.load_all('leg')[0]}
        if 'iw_P01_v1' in gm and 'leg_L01_v1' in lm:
            g = IW.load_garment(gm['iw_P01_v1']); leg = IW.leg_space(lm['leg_L01_v1'])
            Tn = IF.native_T(g, IF.leg_origin(lm['leg_L01_v1'], os.path.join(real, 'LegBase')))
            Ta = IW.solve(g, leg)
            d = max(abs(Ta['tx'] - Tn['tx']), abs(Ta['ty'] - Tn['ty'])); ds = abs(Ta['s'] - Tn['s'])
            check(f'本物: P01 を L01 に合わせた位置が、描いた位置から 1.5px 以内・拡大率の差 1% 以内(位置 {d:.2f}px、拡大 {ds:.4f})', d <= 1.5 and ds <= .01)
    else:
        print('--  本物の原本が無いので基準の試験は飛ばした')
finally:
    shutil.rmtree(root, ignore_errors=True)

print('\n全部合格' if not FAILS else f'\n不合格 {len(FAILS)}: ' + ' / '.join(FAILS))
sys.exit(1 if FAILS else 0)
