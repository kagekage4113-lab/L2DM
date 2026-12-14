import sys, json
sys.path.insert(0,'/root/work/repo/ld')
from pathlib import Path
from autorig import cloth_check, build as B, export
R=Path('/root/work/repo/chars')
for c in ['Koishi','Suika']:
    out=R/c/'out'; layout=out/'unity/Layout'
    rig=json.loads((layout/'ld_rig.json').read_text(encoding='utf8'))
    index={it['name']:it for it in json.loads((layout/'rough_layout.json').read_text(encoding='utf8'))['items']}
    pivots={p['name']:(p.get('pivot') or p.get('anchor')) for p in rig.get('sway',[])}
    bi,fi=index['skirt_back'],index['sway_skirt']; bp=out/'unity/Parts/skirt_back.png'
    ba=B.load_alpha(bp); fa=B.load_alpha(out/'unity/Parts/sway_skirt.png')
    pv=pivots.get('sway_skirt'); fanchor=(pv[0]-fi['x'],pv[1]-fi['y'])
    data,tests=cloth_check.make_back('skirt_back','sway_skirt',fa,fanchor,ba,(fi['x']-bi['x'],fi['y']-bi['y']),B.sha256(bp))
    assert all(t[1] for t in tests), tests
    p=layout/'autocloth_skirt_back.json'; assert not p.exists()
    export.write(str(p), data); print(c, 'wrote', p, [(t[0],t[2]) for t in tests])
