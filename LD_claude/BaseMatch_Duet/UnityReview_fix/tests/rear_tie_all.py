import sys, json, numpy as np, io, contextlib
sys.path.insert(0,'/root/work/repo/ld')
from pathlib import Path
from autorig import cloth_check, build as B
R=Path('/root/work/repo/chars')
for c in sorted(p.name for p in R.iterdir()):
    out=R/c/'out'; layout=out/'unity/Layout'
    if not (out/'unity/Parts/skirt_back.png').exists(): continue
    rig=json.loads((layout/'ld_rig.json').read_text(encoding='utf8'))
    index={it['name']:it for it in json.loads((layout/'rough_layout.json').read_text(encoding='utf8'))['items']}
    pivots={p['name']:(p.get('pivot') or p.get('anchor')) for p in rig.get('sway',[])}
    bi,fi=index['skirt_back'],index['sway_skirt']
    bp=out/'unity/Parts/skirt_back.png'
    ba=B.load_alpha(bp); fa=B.load_alpha(out/'unity/Parts/sway_skirt.png')
    pv=pivots.get('sway_skirt'); fanchor=(pv[0]-fi['x'],pv[1]-fi['y']) if pv else None
    data,tests=cloth_check.make_back('skirt_back','sway_skirt',fa,fanchor,ba,(fi['x']-bi['x'],fi['y']-bi['y']),B.sha256(bp))
    old=layout/'autocloth_skirt_back.json'
    same=None
    if old.exists():
        od=json.loads(old.read_text(encoding='utf8'))
        same = json.dumps(od,sort_keys=True)==json.dumps(json.loads(json.dumps(data)),sort_keys=True)
    print(c, 'pass' if all(t[1] for t in tests) else 'FAIL', [ (t[0],t[2]) for t in tests], 'old json', old.exists(), 'same', same)
