"""C# の LDMeshCloth の「脚との接触」(試作)と比べるための入力と、Python の結果を書き出す(contact_check.sh から呼ぶ)。
使い方: python meshcloth_contact_ref.py <キャラのフォルダ(ld.py build の結果がある所)> <出力フォルダ> [off]
  off: 接触を切って同じ操作をする(float と double の差だけの大きさを見る、比べの物差し)"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(HERE, '..'))
import skirt_leg_contact as T
from autorig import cloth_check as CC, dispatch as D, export, meshcloth as C3
root, out = sys.argv[1], sys.argv[2]
ch = T.load_char(root)
if ch is None or ch['legs'] is None:
    print('脚のデータが無いので比べられません'); sys.exit(2)
alpha = ch['alpha']
fixed, cx, status, warns = CC.analyze(alpha, D.FLARED, ch['anchor'])
d = export.cloth_to_dict('sway_skirt', D.FLARED, alpha, cx, fixed, status, warns, 'x', 0.1)
d.update(export.legs_to_dict(ch['legs'], ch['src']))
d = json.loads(json.dumps(d))                       # JSON に書いた値(丸めた後)で作る
cl = T.make_cloth(C3, ch, True)
cl.set_legs(export.legs_from_dict(d))
on = not (len(sys.argv) > 3 and sys.argv[3] == 'off')
cl.s.leg_contact = on
sm = cl.sm
W = sm.w / sm.ppu; L = cl.length_local
g, seg = CC.grab_point(cl); side = seg[max(0, len(seg) // 8)] if len(seg) > 2 else g
res = dict(home=cl.shown().tolist(), contact=cl.contact_v.tolist())
dx1, dx2 = 0.2 * W / 9, -0.4 * W / 9
seq = dict(side=int(side), drag=[0.15 * W, 0.25 * L], on=on)


def frames(k, delta=None):
    for _ in range(k):
        cl.step(1 / 60, delta)


# 1) 関数だけを比べる: 接触を切って体を大きく動かし、脚の縁より内へ入り込んだ形を作る。
#    その形(p, q, home)を C# にそのまま入れて、入り込みの長さ・1 回の押し戻し・摩擦・伸びでゆるめる強さを比べる
#    (体を動かす揺れは、Python だけでも 100 万分の 1 ずらすと数 px〜20px 変わるので、動きの道すじでは比べない)
cl.s.leg_contact = False
cl.reset()
frames(9, [[1, 0, -dx1], [0, 1, 0]]); frames(60); frames(9, [[1, 0, -dx2], [0, 1, 0]])
res['probe_p'] = cl.p.tolist(); res['probe_q'] = cl.q.tolist(); res['probe_home'] = cl.home.tolist()
res['probe_over'] = cl.contact_over().tolist()
cl.relax_state = 0.0
cl._contact(1 / 600); res['probe_after'] = cl.p.tolist()
cl._contact_friction(); res['probe_q_after'] = cl.q.tolist()
cl._contact_give(); res['probe_give'] = cl.contact_give.tolist()
# 2) 体を動かさずに、横の裾をつまんでななめに引き、離す(接触は on のとき)。道すじを比べる
#    接触があると、触れる・離れるの境目で道すじが細かい差に敏感になるので、Python 自身を 100 万分の 1 ずらした時の差も残す(物差し)
cl.s.leg_contact = on
for eps, suf in ((0.0, ''), (1e-6, '_eps')):
    cl.reset(); cl.p = cl.p + eps; cl.q = cl.q + eps
    start = cl.shown()[side].copy()
    cl.grab_nearest(start, 1e9)
    for f in range(30):
        cl.move_grab(start + np.array(seq['drag']) * (f + 1) / 30); cl.step(1 / 60)
    frames(30); res['held' + suf] = cl.shown().tolist()
    cl.release(); frames(60); res['released' + suf] = cl.shown().tolist()
res['seq'] = seq
inp = dict(cols=sm.cols, rows=sm.rows, w=int(sm.w), h=int(sm.h), ppu=sm.ppu,
           rest=np.asarray(sm.rest)[:, :2].ravel().tolist(), along=np.asarray(sm.along).tolist(),
           tris=np.asarray(sm.tris).ravel().tolist(), alpha_bottom_up=np.asarray(alpha[::-1], np.uint8).ravel().tolist())
os.makedirs(out, exist_ok=True)
json.dump(d, open(os.path.join(out, 'data.json'), 'w'))
json.dump(inp, open(os.path.join(out, 'input.json'), 'w'))
json.dump(res, open(os.path.join(out, 'py.json'), 'w'))
print('ok', os.path.basename(root.rstrip('/')), '接触する点', len(res['contact']))
