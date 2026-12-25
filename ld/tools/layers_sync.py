# 部品(out/unity/Parts)だけが直された時に、同じ直しを組み立ての層(out/layers)へ写す。
#   python tools/layers_sync.py <直す前の版(コミット)> <キャラのフォルダ>... [--write]
# Parts と layers は同じ絵の写しで、画面(eyemaker.py)は layers を読む。直す前の Parts と layers が同じ画素だけを、今の Parts の画素に替える。
# 腕を分けた部品(forearm_*)は、分ける前の体(body*)へ写す。
import sys, os, io, json, subprocess, numpy as np
from PIL import Image
P = os.path.join
rd = lambda f: np.array(Image.open(f).convert('RGBA'))


def old(rev, path):
    top = subprocess.run(['git', 'rev-parse', '--show-toplevel'], cwd=os.path.dirname(path), capture_output=True, text=True).stdout.strip()
    r = subprocess.run(['git', 'show', f'{rev}:{os.path.relpath(path, top).replace(os.sep, "/")}'], cwd=top, capture_output=True)
    return np.array(Image.open(io.BytesIO(r.stdout)).convert('RGBA')) if r.returncode == 0 else None


def run(rev, cdir, write):
    o = P(os.path.abspath(cdir), 'out'); lay, parts = P(o, 'layers'), P(o, 'unity', 'Parts'); at = {i['name']: i for i in json.load(open(P(o, 'unity', 'Layout', 'rough_layout.json'), encoding='utf-8'))['items']}
    ims, n, left = {}, 0, {}
    for f in sorted(os.listdir(parts)):
        name = f[:-4]
        if not f.endswith('.png'): continue
        b = rd(P(parts, f)); a = old(rev, P(parts, f))
        if a is None or a.shape != b.shape: continue
        d = (a != b).any(2)
        if not d.any(): continue
        if name not in at: left[name] = int(d.sum()); continue
        x, y = int(round(at[name]['x'])), int(round(at[name]['y'])); hit = np.zeros(d.shape, bool)
        for t in ([name] if os.path.exists(P(lay, f)) else [k[:-4] for k in os.listdir(lay) if k.startswith('body')]):
            if t not in ims: ims[t] = rd(P(lay, t + '.png'))
            c = ims[t][y:y + b.shape[0], x:x + b.shape[1]]
            if c.shape != b.shape: continue
            m = d & ((c == a).all(2) | ((a[..., 3] == 0) & (c[..., 3] == 0))); c[m] = b[m]; hit |= m; n += int(m.sum())
        if (d & ~hit).sum(): left[name] = int((d & ~hit).sum())
    if write:
        for t, im in ims.items(): Image.fromarray(im).save(P(lay, t + '.png'))
    print(os.path.basename(os.path.abspath(cdir)), '写した画素', n, '写せなかった画素', left)


if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if x != '--write']
    for c in a[1:]: run(a[0], c, '--write' in sys.argv)
