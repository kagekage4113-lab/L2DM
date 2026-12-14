import sys, json, numpy as np, io, contextlib
LD=sys.argv[1]; tag=sys.argv[2]
sys.path.insert(0,LD)
from pathlib import Path
from autorig import build as B
from autorig.cloth_check import analyze, build, px, D, FPS
from autorig import meshcloth as C3
res={}
for char in ['Koishi','Suika','Sanae','Alice']:
    out=Path('/root/work/repo/chars')/char/'out'; layout=out/'unity/Layout'
    rig=json.loads((layout/'ld_rig.json').read_text(encoding='utf8'))
    index={it['name']:it for it in json.loads((layout/'rough_layout.json').read_text(encoding='utf8'))['items']}
    pivots={p['name']:(p.get('pivot') or p.get('anchor')) for p in rig.get('sway',[])}
    bi,fi=index['skirt_back'],index['sway_skirt']
    ba=B.load_alpha(out/'unity/Parts/skirt_back.png'); fa=B.load_alpha(out/'unity/Parts/sway_skirt.png')
    pv=pivots.get('sway_skirt'); fanchor=(pv[0]-fi['x'],pv[1]-fi['y'])
    off=(fi['x']-bi['x'],fi['y']-bi['y'])
    ffixed,fcx,_,_=analyze(fa,D.FLARED,fanchor,0.1)
    fixed,cx,_,_=analyze(ba,D.FLARED,(fanchor[0]+off[0],fanchor[1]+off[1]),0.1)
    front=build(fa,fcx,ffixed,threshold=0.1); back=build(ba,cx,fixed,threshold=0.1)
    bh,bw=ba.shape; fh,fw=fa.shape
    tie=C3.Tie(back,front,offset=((bw/2-off[0]-fw/2)/back.sm.ppu,-(bh/2-off[1]-fh/2)/back.sm.ppu))
    front.reset(); back.reset(); hist=[]; snap={}
    for f in range(1,301):
        front.step(1/FPS); tie.apply(); back.step(1/FPS)
        d=float(px(back,np.abs(back.shown()-back.rest).max()))
        if f in (10,30,60,120,180,300): hist.append((f,round(d,2)))
        if f in (60,300): snap[f]=back.shown().tolist()
    res[char]=dict(hist=hist,snap=snap)
json.dump(res,open(f'/root/work/rear/cmp/{tag}.json','w'))
for c,v in res.items(): print(tag,c,v['hist'])
