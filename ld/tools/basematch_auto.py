"""顔と脚の原型を自動で採用する時の、全身でのもう一度の確かめ(A4)。

使い方(ld/ から):
  python3 tools/basematch_auto.py ../chars/Reimu [--jobs 2] [--keep 作業フォルダ]

spec.json の basematch で "auto" にするだけだと、顔は顔の線、脚は脚の線だけで決まる。
顔を変えると、首・顔の影・前髪の影・口の層も作り直されるので、決めた所の外が悪くなることがある
(アリスの顔で、首の周りの一致 0.801→0.794)。この道具は次の順で確かめてから、キャラの out/ を書く。

  1. 今まで通り(顔も脚も比較のみ)と、顔だけ自動・脚だけ自動を、写しで組み立てる
  2. part_match と同じ数え方で、部品ごとの「周りの一致」「見えている所の一致」と全体の一致を比べる
  3. どれかの部品が TOL より下がった部位は、今まで通りに戻す(判定は「要確認」)
  4. 残った部位をまとめて組み立て、もう一度比べる。そこで悪くなったら、両方を今まで通りに戻す
  5. 決まった組み立ての out/ を、キャラの out/ に写す。判定は out/basematch/全身の判定.json

元絵との一致が測れないキャラ(今まで通りでも全体の一致が MIN_MEASURABLE 未満。向きや大きさが元絵と違う時)は、
確かめられないので今まで通りにする(判定は「要確認」)。比べが動かない部位は「対象外」。キャラ専用の値はない。spec.json は書き換えない。
"""
import argparse, json, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); LD = os.path.dirname(HERE)
sys.path.insert(0, LD); sys.path.insert(0, HERE)
import basematch_a4 as a4

MIN_MEASURABLE = .5     # 今まで通りの全体の一致がこれ未満なら、部品ごとの比べ方が当てにならない
VARIANTS = dict(cur=('compare', 'compare'), face=('auto', 'compare'), leg=('compare', 'auto'))


def build(src, work, name, face, leg, timeout):
    d = os.path.join(work, name)
    shutil.copytree(src, d, ignore=shutil.ignore_patterns('out'))
    p = os.path.join(d, 'spec.json')
    s = json.load(open(p, encoding='utf-8'))
    bm = dict(s.get('basematch') or {}); bm.update(face=face, leg=leg); s['basematch'] = bm
    json.dump(s, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    with open(d + '.log', 'w', encoding='utf-8') as lg:
        rc = subprocess.run([sys.executable, 'ld.py', 'build', d], cwd=LD, stdout=lg, stderr=subprocess.STDOUT, timeout=timeout).returncode
    if rc != 0: raise RuntimeError(f'{name} の組み立てが失敗(rc={rc})。{d}.log')
    return d


def adopted(cdir, part):
    v = a4.verdicts(cdir)[part]
    return v.get('採用') if v.get('判定') == '自動採用' else None


def decide(src, work, jobs=2, timeout=1800):
    """src のキャラを work の中で組み立てて比べ、どの組み立てにするかを決める。src は書き換えない。
    返り値: (判定, 組み立てたフォルダ {cur, face, leg[, both]}, 決まった組み立ての名前)"""
    os.makedirs(work, exist_ok=True)
    rep = dict(キャラ=os.path.basename(os.path.normpath(src)), 許す下がり=a4.TOL, 部位={})
    with ThreadPoolExecutor(jobs) as ex:
        fut = {k: ex.submit(build, src, work, k, f, l, timeout) for k, (f, l) in VARIANTS.items()}
        dirs = {k: f.result() for k, f in fut.items()}
    mc = a4.measure(dirs['cur'])
    whole = mc['まとめ']['全体の一致']
    rep['今まで通りの全体の一致'] = whole
    keep = {}
    for part in ('face', 'leg'):
        vv = a4.verdicts(dirs[part])[part]
        pick = adopted(dirs[part], part)
        if vv.get('判定') == '記録なし':
            rep['部位'][part] = dict(判定='対象外', 理由='この組み立てでは比べが動かない(記録なし)'); continue
        if pick is None:
            rep['部位'][part] = dict(判定='現行維持', 理由='部位だけの判定で採用なし', 部位の判定=vv); continue
        if whole < MIN_MEASURABLE:
            rep['部位'][part] = dict(判定='要確認', 候補=pick, 理由=f'元絵との一致が測れない(今まで通りの全体 {whole:.3f})ので、全身で確かめられない。今まで通りにした'); continue
        bad, better = a4.worse_parts(mc, a4.measure(dirs[part]))
        if bad:
            rep['部位'][part] = dict(判定='要確認', 候補=pick, 理由='全身で悪くなる部品がある。今まで通りにした', 悪くなった部品=bad, 良くなった部品=better)
        else:
            keep[part] = pick
            rep['部位'][part] = dict(判定='自動採用', 採用=pick, 良くなった部品=better)
    final = 'cur'
    if len(keep) == 2:
        dirs['both'] = build(src, work, 'both', keep['face'], keep['leg'], timeout)   # ID を渡すと、その原型で作る(合格なので警告なし)
        bad, better = a4.worse_parts(mc, a4.measure(dirs['both']))
        if bad:
            for part in keep: rep['部位'][part].update(判定='要確認', 理由='顔と脚を合わせると全身で悪くなる部品がある。今まで通りにした', 悪くなった部品=bad)
        else: final = 'both'
    elif keep: final = next(iter(keep))
    rep['決まった組み立て'] = NAMES[final]
    return rep, dirs, final


NAMES = dict(cur='今まで通り', face='顔だけ採用', leg='脚だけ採用', both='顔と脚を採用')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('char'); ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--keep', help='写しを残すフォルダ(無ければ一時フォルダを使って消す)')
    ap.add_argument('--timeout', type=int, default=1800)
    a = ap.parse_args()
    src = os.path.abspath(a.char)
    work = os.path.abspath(a.keep) if a.keep else tempfile.mkdtemp(prefix='basematch_auto_')
    try:
        rep, dirs, final = decide(src, work, a.jobs, a.timeout)
        out_dst = os.path.join(src, 'out')
        if os.path.isdir(out_dst): shutil.rmtree(out_dst)
        shutil.copytree(os.path.join(dirs[final], 'out'), out_dst)
        os.makedirs(os.path.join(out_dst, 'basematch'), exist_ok=True)
        with open(os.path.join(out_dst, 'basematch', '全身の判定.json'), 'w', encoding='utf-8') as f:
            json.dump(rep, f, ensure_ascii=False, indent=1)
        print(json.dumps(rep, ensure_ascii=False, indent=1))
    finally:
        if not a.keep: shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    main()
