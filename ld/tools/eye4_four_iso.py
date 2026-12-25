"""4枠の試験が、使わない枠(白目・二重・閉じ目)や前回の出力に左右されないことを確かめる。

  python tools/eye4_four_iso.py <4枠のキャラフォルダ> <作業フォルダ>

  キャラフォルダは spec.json の "eye_auto" が {"four": true} のもの(採用済みの枠割り候補を含む)。
  作業フォルダに次の3つを作って組み立て、out/unity が全部同じかを比べる。
    そのまま : 元のまま(out は消して空から)
    空       : 白目・二重・閉じ目の枠の層と返り、grid_white/grid_fold、顔シート.json の閉じ線と重複除去を消す
    でたらめ : 同じ物を雑音の画像と、ありえない閉じ線・重複除去の値に置きかえる
  同じなら「使わない枠は読んでいない」。違えば違うファイルを出して 1 で終わる。
"""
import json, os, shutil, subprocess, sys, glob, filecmp
import numpy as np
from PIL import Image

DROP = ('white_L', 'white_R', 'fold_L', 'fold_R', 'closed_L', 'closed_R')
GRID = ('grid_white', 'grid_fold')


def _copy(src, dst):
    if os.path.exists(dst): shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns('out'))
    for d in glob.glob(os.path.join(dst, 'gemini', '_sheet')): shutil.rmtree(d)


def _targets(cdir):
    fs = []
    for cand in glob.glob(os.path.join(cdir, 'split', 'face', '候補', '*')):
        for sub in ('layers', 'requests'):
            for n in DROP + GRID:
                fs.append(os.path.join(cand, sub, n + '.png'))
    return [f for f in fs if os.path.exists(f)], glob.glob(os.path.join(cdir, 'split', 'face', '候補', '*', 'requests', '顔シート.json'))


def make_empty(cdir):
    fs, recs = _targets(cdir)
    for f in fs: os.remove(f)
    for r in recs:
        d = json.load(open(r, encoding='utf-8')); d['閉じ線'] = {}; d['重複除去px'] = {}
        json.dump(d, open(r, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def make_garbage(cdir, seed=0):
    rng = np.random.default_rng(seed)
    fs, recs = _targets(cdir)
    for f in fs:
        im = Image.open(f); a = rng.integers(0, 256, (im.height, im.width, 4), dtype=np.uint8)
        Image.fromarray(a, 'RGBA').save(f)
    for r in recs:
        d = json.load(open(r, encoding='utf-8'))
        d['閉じ線'] = {s: dict(中心=[10, 1000], 反り=.5 if s == 'L' else -.5) for s in 'LR'}
        d['重複除去px'] = {'fold_L': 999}
        json.dump(d, open(r, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def build(cdir, ld_dir):
    r = subprocess.run([sys.executable, 'ld.py', 'build', cdir], cwd=ld_dir, capture_output=True, text=True)
    open(cdir + '.log', 'w').write(r.stdout + r.stderr)
    return r.returncode


def diff_tree(a, b):
    out = []
    c = filecmp.dircmp(a, b)
    def walk(c, p=''):
        out.extend(p + x for x in c.left_only + c.right_only + c.diff_files)
        for k, s in c.subdirs.items(): walk(s, p + k + '/')
    walk(c)
    # 同じ名前でも中身の比較を浅くしない
    for root, _, files in os.walk(a):
        for f in files:
            pa = os.path.join(root, f); pb = os.path.join(b, os.path.relpath(pa, a))
            if os.path.exists(pb) and not filecmp.cmp(pa, pb, shallow=False):
                rel = os.path.relpath(pa, a)
                if rel not in out: out.append(rel)
    return out


def main():
    src, work = sys.argv[1], sys.argv[2]
    ld_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.makedirs(work, exist_ok=True)
    runs = {}
    for name, fn in (('そのまま', None), ('空', make_empty), ('でたらめ', make_garbage)):
        d = os.path.join(work, name); _copy(src, d)
        if fn: fn(d)
        runs[name] = (d, build(d, ld_dir))
    res = {k: dict(終了コード=rc) for k, (d, rc) in runs.items()}
    base = os.path.join(runs['そのまま'][0], 'out', 'unity')
    bad = False
    for k in ('空', 'でたらめ'):
        dd = diff_tree(base, os.path.join(runs[k][0], 'out', 'unity'))
        res[k]['そのままと違うファイル'] = dd; bad |= bool(dd) or runs[k][1] != 0
    res['判定'] = '同じ(使わない枠は読んでいない)' if not bad else '違いあり'
    print(json.dumps(res, ensure_ascii=False, indent=1))
    json.dump(res, open(os.path.join(work, '4枠の切り離し.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
