"""BaseMatch の共通基盤の試験(A1)。python tools/basematch_test.py で全部。Unity や実キャラは使わない。

候補0件・壊れた原型・ID重複/依頼IDの形・同点・鏡像・見えない所(測れない)・原型の追加と削除・手動指定。
"""
import json, os, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from basematch import registry, select

FAILS = []
def check(name, cond):
    print(('OK  ' if cond else 'NG  ') + name)
    if not cond: FAILS.append(name)

def leg_meta(i, **kw):
    m = dict(schemaVersion=1, id=i, kind='leg', shape='standard', pose='front', mirrorSafe=True, contour='contour.json',
             landmarks=dict(hipLeft=[.25, 0], hipRight=[.75, 0], kneeLeft=[.25, .5], kneeRight=[.75, .5]), source='試験')
    m.update(kw); return m

def put(root, i, meta=None, raw=None, contour=True):
    d = os.path.join(root, 'leg', i); os.makedirs(d, exist_ok=True)
    if contour: open(os.path.join(d, 'contour.json'), 'w').write('{}')
    with open(os.path.join(d, 'base.json'), 'w', encoding='utf-8') as f:
        f.write(raw if raw is not None else json.dumps(meta or leg_meta(i)))

def res(i, iou, px=2.0, defects=None, ok=True):
    return dict(id=i, ok=ok, zones=dict(左=dict(IoU=iou, 最大ずれpx=px, 平均ずれpx=px)), defects=defects or {}, deform=0)

root = tempfile.mkdtemp()
try:
    ok, bad = registry.load_all('leg', root)
    check('原型が0件: 空のまま、止まらない', ok == [] and bad == [])
    v = select.choose([res('current', .9)], 'auto')
    check('候補0件: 現行維持', v['採用'] == 'current' and v['判定'] == '現行維持')

    put(root, 'leg_a_v1')
    put(root, 'leg_broken_v1', raw='{ これは JSON ではない')
    put(root, 'leg_wrong_v1', meta=leg_meta('leg_other_name'))
    put(root, 'R03', meta=leg_meta('R03'))
    put(root, 'leg_nofile_v1', contour=False)
    put(root, 'leg_outside_v1', meta=leg_meta('leg_outside_v1', contour='../leg_a_v1/contour.json'))
    put(root, 'leg_badpt_v1', meta=leg_meta('leg_badpt_v1', landmarks=dict(hipLeft=[9, 9], hipRight=None, kneeLeft=None, kneeRight=None)))
    put(root, 'leg_nolm_v1', meta=leg_meta('leg_nolm_v1', landmarks=dict(hipLeft=[.2, 0])))
    put(root, '_draft', meta=leg_meta('_draft'))
    ok, bad = registry.load_all('leg', root)
    ids = [m['id'] for m in ok]; badf = {b['folder'] for b in bad}
    check('正しい原型だけ読む', ids == ['leg_a_v1'])
    check('壊れたJSONは外す', 'leg_broken_v1' in badf)
    check('IDとフォルダ名の違いは外す', 'leg_wrong_v1' in badf)
    check('依頼IDの形(R03)は外す', 'R03' in badf)
    check('輪郭ファイルが無いものは外す', 'leg_nofile_v1' in badf)
    check('フォルダの外を指すものは外す', 'leg_outside_v1' in badf)
    check('範囲外の点は外す', 'leg_badpt_v1' in badf)
    check('必須の点が無いものは外す', 'leg_nolm_v1' in badf)
    check('_ で始まるフォルダは読まない', '_draft' not in badf and '_draft' not in ids)

    put(root, 'leg_b_v1')
    ok, _ = registry.load_all('leg', root)
    check('原型の追加: フォルダを足すだけで候補になる', [m['id'] for m in ok] == ['leg_a_v1', 'leg_b_v1'])
    shutil.rmtree(os.path.join(root, 'leg', 'leg_b_v1'))
    ok, _ = registry.load_all('leg', root)
    check('原型の削除: フォルダを消すだけで候補から消える', [m['id'] for m in ok] == ['leg_a_v1'])

    v = select.choose([res('current', .90), res('leg_b_v1', .95), res('leg_a_v1', .95)], 'auto')
    check('同点: ID順で先の方', v['採用'] == 'leg_a_v1')
    v = select.choose([res('current', .90), res('x', .9001)], 'auto')
    check('僅差: 現行のまま(要確認)', v['採用'] == 'current' and v['判定'] in ('要確認', '現行維持'))
    v = select.choose([res('current', .90), res('x', .95, px=5.0)], 'auto')
    check('1か所でも悪化(最大ずれ)なら不採用', v['採用'] == 'current')
    v = select.choose([res('current', .90), res('x', .95, defects={'二重線px': 10})], 'auto')
    check('新しい二重線が出たら不採用', v['採用'] == 'current')
    v = select.choose([res('current', .90), res('x', .95)], 'compare')
    check('比較のみ: 推薦だけで現行のまま', v['採用'] == 'current' and v.get('推薦') == 'x')
    v = select.choose([res('current', .90), res('x', .95)], 'current')
    check('現行維持の設定', v['採用'] == 'current')
    v = select.choose([res('current', .90), res('x', .80)], 'x')
    check('ID指定: 悪くても指定どおり、警告つき', v['採用'] == 'x' and v.get('警告'))
    v = select.choose([res('current', .90)], 'nothing_v1')
    check('ID指定で見つからない: 現行維持', v['採用'] == 'current')
    v = select.choose([res('current', .90), res('x', .95, ok=False)], 'auto')
    check('作れなかった候補は採らない', v['採用'] == 'current')
    cur = dict(id='current', ok=True, zones=dict(左=dict(IoU=None)), defects={}, deform=0)
    v = select.choose([cur, res('x', .95)], 'auto')
    check('見えない所しかない(測れない): 対象外', v['判定'] == '対象外' and v['採用'] == 'current')
    cur = dict(id='current', ok=True, zones=dict(左=dict(IoU=.9, 最大ずれpx=2, 平均ずれpx=2), 右=dict(IoU=.9, 最大ずれpx=2, 平均ずれpx=2)), defects={}, deform=0)
    cand = dict(id='x', ok=True, zones=dict(左=dict(IoU=.95, 最大ずれpx=1, 平均ずれpx=1)), defects={}, deform=0)
    v = select.choose([cur, cand], 'auto')
    check('現行で測れた所を候補が測れない: 不採用', v['採用'] == 'current')

    # 鏡像: 左右反転しても同じ形の原型(mirrorSafe)なら、反転した観測にも同じ判定になること(脚の幾何で確認)
    import numpy as np
    from basematch import legs
    real, _ = registry.load_all('leg')
    std = [m for m in real if m['id'] == 'leg_standard_front_v1']
    if std:
        C = legs.load_contour(std[0])
        ys = np.linspace(100, 300, 30).astype(np.float32)
        l0, r0 = legs._leg_edges(C, 0, 400, 50, 100, 0, 0, ys)
        l1, r1 = legs._leg_edges(C, 1, 400, 50, 100, 0, 0, ys)
        W = 100 + 400 * C['aspect']
        mid = (100 + 400 * C['aspect'] + 100) / 2
        check('鏡像: 左右の脚が中心で左右対称', np.allclose((l0 + r1) / 2, mid, atol=1e-2) and np.allclose((r0 + l1) / 2, mid, atol=1e-2))
        # 脚だけの画像(mask)からも原型を作れること: 輪郭を画像に描いて読み直し、画素で比べる
        from PIL import Image
        Hh = 600; img = np.zeros((Hh + 20, int(Hh * C['aspect']) + 20), np.uint8); yy = np.arange(0, Hh + 1).astype(np.float32)
        for k in (0, 1):
            l, r = legs._leg_edges(C, k, Hh, 10, 10, 0, 0, yy + 10)
            for y, a, b_ in zip(yy.astype(int) + 10, l, r):
                if not np.isnan(a): img[y, int(round(a)):int(round(b_)) + 1] = 255
        f = os.path.join(root, 'leg', 'leg_mask_v1'); os.makedirs(f); Image.fromarray(img).save(os.path.join(f, 'mask.png'))
        m = leg_meta('leg_mask_v1', mask='mask.png'); m.pop('contour')
        json.dump(m, open(os.path.join(f, 'base.json'), 'w'))
        okm, _ = registry.load_all('leg', root); mm = [x for x in okm if x['id'] == 'leg_mask_v1']
        C2 = legs.load_contour(mm[0]) if mm else None
        if C2:
            v = np.linspace(.2, .9, 8)
            px = lambda CC, kk: legs._edge(CC[kk], v) * CC['aspect']
            dev = max(np.abs((px(C, k) - px(C, k)[0]) - (px(C2, k) - px(C2, k)[0])).max() for k in ('outerLeft', 'innerLeft', 'outerRight')) * Hh
        check('脚だけの画像から作った原型が、元の輪郭と 3px 以内', bool(C2) and dev < 3)
    # 見えている本当の縁の行(join から下)は、今まで通りの絵のまま。スカートの中と、裾に切られた縁の行だけ描き直す
    Hk, Wk = 60, 80
    cur_b = np.zeros((Hk, Wk, 4), np.float32); cur_b[..., 0] = 1; cur_b[..., 3] = 1
    cand_b = np.zeros((Hk, Wk, 4), np.float32); cand_b[..., 1] = 1; cand_b[..., 3] = 1
    sk_u = np.zeros((Hk, Wk), bool); sk_u[:20] = True
    edges = {y: (10, 30) for y in range(20, 60)}
    obs_k = dict(legs=[dict(edges=edges, clean_first=25, join=[22, 30])])
    out_k = legs.keep_visible(cand_b, cur_b, sk_u, obs_k)
    check('見える本当の縁の行は今まで通り、スカートの中と切られた縁の行は原型',
          np.all(out_k[:20, ..., 1] == 1) and np.all(out_k[22:, 10:20, 0] == 1) and np.all(out_k[20:22, 10:20, 1] == 1)
          and np.all(out_k[30:, 20:31, 0] == 1) and np.all(out_k[20:30, 20:31, 1] == 1) and np.all(out_k[20:, 50:, 1] == 1))
finally:
    shutil.rmtree(root)
print(f'\n{"全部合格" if not FAILS else "不合格 " + str(len(FAILS)) + " 件"}')
sys.exit(1 if FAILS else 0)
