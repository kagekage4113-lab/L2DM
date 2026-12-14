import sys, json, shutil, filecmp
sys.path.insert(0,'/root/work/repo/ld')
from pathlib import Path
from autorig import build as B
R=Path('/root/work/repo/chars'); W=Path('/root/work/regen')
chars=sys.argv[1:] or sorted(p.name for p in R.iterdir() if (p/'out/unity/Layout/ld_rig.json').exists())
for c in chars:
    src=R/c/'out'; dst=W/c/'out'
    if dst.exists(): shutil.rmtree(dst)
    for sub in ['unity/Layout','unity/Parts','layers']:
        shutil.copytree(src/sub, dst/sub)
    before={p.name:p.read_bytes() for p in (src/'unity/Layout').glob('autocloth_*.json')}
    for p in (dst/'unity/Layout').glob('autocloth_*.json'): p.unlink()
    spec=json.loads((R/c/'spec.json').read_text(encoding='utf8'))
    problems=[]
    try:
        B.generate(dst, spec, {}, problems)
    except Exception as e:
        print(c,'ERROR',repr(e)); continue
    after={p.name:p.read_bytes() for p in (dst/'unity/Layout').glob('autocloth_*.json')}
    changed=[n for n in before if n in after and before[n]!=after[n]]
    print(c,'new:',sorted(set(after)-set(before)),'gone:',sorted(set(before)-set(after)),'changed:',changed,'problems:',[p for p in problems if '布' in p or 'cloth' in p][:4], flush=True)
