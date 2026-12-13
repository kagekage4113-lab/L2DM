"""C# の LDMeshCloth と比べるための入力と、Python の結果を書き出す(check.sh から呼ぶ)。
使い方: python meshcloth_dump_ref.py <キャラ> <部品名> <出力フォルダ> [キャラ素材のルート]"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(HERE, '..'))
import autorig_meshcloth as T
from autorig import meshcloth as C3, dispatch as D, export
from autorig.source import load_part, project_root
char, part, out = sys.argv[1], sys.argv[2], sys.argv[3]
root = sys.argv[4] if len(sys.argv) > 4 else project_root()
pin = load_part(char, part, root, need_layer=False)
alpha = pin.part_alpha
anchor = None
if pin.rig_sway and pin.rig_sway.get('anchor'):
    anchor = tuple(pin.placement.canvas_to_img(*pin.rig_sway['anchor']))
ch = D.choose(T.spec_entry(root, char, part), alpha)
fixed, cx, status, warns = T.analyze(alpha, ch.kind, anchor)
d = export.cloth_to_dict(part, ch.kind, alpha, cx, fixed, status, warns, 'x', 0.1)
cl = T.build(alpha, cx, fixed, wind=True)
sm = cl.sm
res = {}
res['home'] = cl.home.tolist()
# つまむ
g, seg = T.grab_point(cl)
start = cl.shown()[g].copy()
lift = T.LIFT_SHARE * cl.length_local
v = cl.grab_nearest(start, 1e9)
seq = []
for f in range(30):
    cl.move_grab(start + np.array([0.0, lift * (f + 1) / 30])); cl.step(1 / 60)
for f in range(60):
    cl.step(1 / 60)
res['held'] = cl.shown().tolist()
# 落ち影・裏地が聞く動き(布の左右の外・裾より下も含めた点)
W_, H_ = sm.w / sm.ppu, sm.h / sm.ppu
# 画素の列のちょうど境目に乗ると、float と double の丸めでどちらの列の裾を使うかが分かれるので、1/3 画素ずらす
probe = [[(-0.6 + 1.2 * i / 24) * W_ + 0.33 / sm.ppu, (-0.8 + 0.9 * j / 12) * H_ + 0.33 / sm.ppu] for j in range(13) for i in range(25)]
res['probe'] = probe
res['follow'] = [cl.displacement_at(np.array(q)).tolist() for q in probe]
cl.release()
for f in range(60):
    cl.step(1 / 60)
res['released'] = cl.shown().tolist()
for f in range(120):
    cl.step(1 / 60)
res['wind'] = cl.shown().tolist()
res['grab'] = int(v); res['start'] = start.tolist(); res['lift'] = float(lift)
res['links'] = int(len(cl.links)); res['tethers'] = int(len(cl.tether_v))
res['pinned'] = int((cl.active & (cl.pin >= 1)).sum())
inp = dict(cols=sm.cols, rows=sm.rows, w=int(sm.w), h=int(sm.h), ppu=sm.ppu,
           rest=np.asarray(sm.rest)[:, :2].ravel().tolist(), along=np.asarray(sm.along).tolist(),
           tris=np.asarray(sm.tris).ravel().tolist(), alpha_bottom_up=np.asarray(alpha[::-1], np.uint8).ravel().tolist())
os.makedirs(out, exist_ok=True)
json.dump(d, open(os.path.join(out, 'data.json'), 'w'))
json.dump(inp, open(os.path.join(out, 'input.json'), 'w'))
json.dump(res, open(os.path.join(out, 'py.json'), 'w'))
print('ok', char, part, 'n', len(res['home']), 'links', res['links'], 'grab', v)
