"""C# の LDMeshCloth の「後ろの布」(前の布の横の端につなぐ)と比べるための入力と、Python の結果を書き出す(check.sh から呼ぶ)。
使い方: python meshcloth_tie_ref.py <キャラ> <後ろの布の部品名> <前の布の部品名> <出力フォルダ> [キャラ素材のルート]"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(HERE, '..'))
import autorig_meshcloth as T
from autorig import meshcloth as C3, dispatch as D, export
from autorig.source import load_part, project_root
char, back_name, front_name, out = sys.argv[1:5]
root = sys.argv[5] if len(sys.argv) > 5 else project_root()
lay = {i['name']: i for i in json.load(open(os.path.join(root, 'chars', char, 'out', 'unity', 'Layout', 'rough_layout.json'), encoding='utf8'))['items']}


def setup(part, anchor_from=None, kind=None):
    pin = load_part(char, part, root, need_layer=False)
    alpha = pin.part_alpha
    anchor = None
    if pin.rig_sway and pin.rig_sway.get('anchor'):
        anchor = tuple(pin.placement.canvas_to_img(*pin.rig_sway['anchor']))
    if anchor is None and anchor_from is not None:
        anchor = anchor_from
    kind = kind or D.choose(T.spec_entry(root, char, part), alpha).kind
    fixed, cx, status, warns = T.analyze(alpha, kind, anchor)
    d = export.cloth_to_dict(part, kind, alpha, cx, fixed, status, warns, 'x', 0.1)
    cl = T.build(alpha, cx, fixed, wind=True)
    sm = cl.sm
    inp = dict(cols=sm.cols, rows=sm.rows, w=int(sm.w), h=int(sm.h), ppu=sm.ppu,
               rest=np.asarray(sm.rest)[:, :2].ravel().tolist(), along=np.asarray(sm.along).tolist(),
               tris=np.asarray(sm.tris).ravel().tolist(), alpha_bottom_up=np.asarray(alpha[::-1], np.uint8).ravel().tolist())
    return cl, d, inp, anchor


front, fd, finp, fanchor = setup(front_name)
fi, bi = lay[front_name], lay[back_name]
off = (fi['x'] - bi['x'], fi['y'] - bi['y'])
back, bd, binp, _ = setup(back_name, None if fanchor is None else (fanchor[0] + off[0], fanchor[1] + off[1]), front.s and D.FLARED)
bd.update(tieTo=front_name, tieShare=C3.TIE_SHARE)
# 後ろの布のローカル → 前の布のローカル(どちらも絵の真ん中が原点、上が +)
ox = (back.sm.w / 2 - off[0] - front.sm.w / 2) / back.sm.ppu
oy = -(back.sm.h / 2 - off[1] - front.sm.h / 2) / back.sm.ppu
tie = C3.Tie(back, front, offset=(ox, oy))
def frame():
    front.step(1 / 60); tie.apply(); back.step(1 / 60)
res = dict(offset=[ox, oy], tied=int(len(tie.idx)), home=back.shown().tolist(), weights=tie.w.tolist())
g, _ = T.grab_point(front)
start = front.shown()[g].copy(); lift = T.LIFT_SHARE * front.length_local
front.grab_nearest(start, 1e9)
for f in range(30):
    front.move_grab(start + np.array([0.0, lift * (f + 1) / 30])); frame()
for f in range(60):
    frame()
res['held'] = back.shown().tolist(); res['front_held'] = front.shown().tolist()
front.release()
for f in range(60):
    frame()
res['released'] = back.shown().tolist()
res['start'] = start.tolist(); res['lift'] = float(lift)
for sub, d, inp in (('front', fd, finp), ('back', bd, binp)):
    os.makedirs(os.path.join(out, sub), exist_ok=True)
    json.dump(d, open(os.path.join(out, sub, 'data.json'), 'w'))
    json.dump(inp, open(os.path.join(out, sub, 'input.json'), 'w'))
json.dump(res, open(os.path.join(out, 'py.json'), 'w'))
print('ok', char, back_name, '<-', front_name, 'tied', res['tied'], 'offset', [round(v, 4) for v in res['offset']])
