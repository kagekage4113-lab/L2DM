"""A5: 使えるキャラを全部、写しで顔と脚の原型を比べて、採用・現行維持・要確認・対象外を数える。

使い方(ld/ から):
  python3 tools/basematch_all.py ../chars <出力先> [--jobs 2] [--chars Reimu Sanae ...] [--keep-work]

キャラのフォルダ(chars/<キャラ>)は読むだけで、書き換えない。キャラごとに basematch_auto.py と同じ手順
(今まで通り・顔だけ自動・脚だけ自動を組み立て、全身の部品ごとの一致で確かめる)を写しの中で行う。

出すもの(<出力先>):
  集計.md / 集計.json            … キャラ・部位ごとの判定と、判定ごとの数
  <キャラ>/判定.json             … そのキャラの判定(対象外・失敗の理由も)
  <キャラ>/out/                  … 何か採用した時だけ。キャラに入れる組み立て(入れ方は basematch_apply.py)
  <キャラ>/比較_<組み立て>.png   … 採用した組み立てと、要確認で外した組み立て(失敗例)の比較画像
  <キャラ>/口_<組み立て>.png     … 顔が変わる組み立ての、口を全部差し替えた絵(止まった絵)
  <キャラ>/組み立て.log           … 失敗した時の記録
判定:
  採用     … 部位だけの判定で合格し、全身の部品ごとの一致でも悪くならない
  現行維持 … 部位だけの判定で合格する候補が無い
  要確認   … 部位だけでは合格したが、全身で悪くなる・全身で測れない(今まで通りにしている)
  対象外   … 素材が無い・比べが動かない
  失敗     … 組み立てが止まった(記録を残す)
"""
import argparse, json, os, shutil, sys, time, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import basematch_a4 as a4
import basematch_auto as auto
import part_match as pm

JP = dict(face='顔', leg='脚')
KINDS = ('採用', '現行維持', '要確認', '対象外', '失敗')


def usable(cdir):
    """組み立てに要る物があるか。無ければ理由を返す。"""
    if not os.path.isfile(os.path.join(cdir, 'spec.json')): return 'spec.json が無い'
    if not os.path.isfile(os.path.join(cdir, 'source', '立ち絵.png')): return '元絵(source/立ち絵.png)が無い'
    if not os.path.isdir(os.path.join(cdir, 'gemini')) or not os.listdir(os.path.join(cdir, 'gemini')): return 'Gemini の部品(gemini/)が無い'
    return None


def kind(v):
    return dict(自動採用='採用').get(v.get('判定'), v.get('判定'))


def pictures(dst, dirs, rep):
    """採用した組み立てと、要確認で外した部位の組み立て(失敗例)の比較画像。"""
    cur = dirs['cur']
    lc = pm.stack(cur); H, W = lc[0][1].shape[:2]
    ref = pm.load(os.path.join(cur, 'source', '立ち絵.png')); cc = pm.compose(lc, H, W)
    zb_all = a4.boxes(cur, lc, H, W)
    want = []
    if rep['決まった組み立て'] != auto.NAMES['cur']:
        k = [x for x, n in auto.NAMES.items() if n == rep['決まった組み立て']][0]
        want.append((k, '採用'))
    for part, v in rep['部位'].items():
        if v.get('判定') == '要確認' and part in dirs: want.append((part, '要確認'))
    made = []
    for k, why in want:
        vd = dirs[k]; parts = ('face', 'leg') if k == 'both' else (k,)
        zb = {z: b for z, b in zb_all.items() if (z == '顔' and 'face' in parts) or (z == '脚' and 'leg' in parts)}
        label = f"{auto.NAMES[k]}({why})"
        cv = pm.compose(pm.stack(vd), H, W)
        a4.picture(os.path.join(dst, f'比較_{auto.NAMES[k]}.png'), ref, cc, cv, label, zb); made.append(f'比較_{auto.NAMES[k]}.png')
        if 'face' in parts and a4.mouth_sheet(os.path.join(dst, f'口_{auto.NAMES[k]}.png'), cur, vd, label): made.append(f'口_{auto.NAMES[k]}.png')
    return made


def one(src, dst, jobs, timeout, keep_work):
    os.makedirs(dst, exist_ok=True)
    name = os.path.basename(os.path.normpath(src))
    why = usable(src)
    if why:
        rep = dict(キャラ=name, 部位={p: dict(判定='対象外', 理由=why) for p in JP}, 決まった組み立て=auto.NAMES['cur'])
    else:
        work = os.path.join(dst, '_組み立て')
        try:
            rep, dirs, final = auto.decide(src, work, jobs, timeout)
            if final != 'cur':
                shutil.copytree(os.path.join(dirs[final], 'out'), os.path.join(dst, 'out'))
                os.makedirs(os.path.join(dst, 'out', 'basematch'), exist_ok=True)
                json.dump(rep, open(os.path.join(dst, 'out', 'basematch', '全身の判定.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            try: rep['画像'] = pictures(dst, dirs, rep)
            except Exception as e: rep['画像'] = f'作れない: {type(e).__name__}: {e}'
        except Exception as e:
            rep = dict(キャラ=name, 部位={p: dict(判定='失敗', 理由=f'{type(e).__name__}: {e}') for p in JP}, 決まった組み立て=auto.NAMES['cur'])
            with open(os.path.join(dst, '組み立て.log'), 'w', encoding='utf-8') as f:
                f.write(traceback.format_exc())
                for v in ('cur', 'face', 'leg', 'both'):
                    lp = os.path.join(work, v + '.log')
                    if os.path.isfile(lp): f.write(f'\n===== {v}.log の最後 =====\n' + ''.join(open(lp, encoding='utf-8', errors='replace').readlines()[-40:]))
        finally:
            if not keep_work: shutil.rmtree(work, ignore_errors=True)
    json.dump(rep, open(os.path.join(dst, '判定.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return rep


def table(res):
    lines = ['| キャラ | 部位 | 判定 | 原型 | 理由・悪くなった部品 |', '|---|---|---|---|---|']
    cnt = {k: 0 for k in KINDS}
    for c, rep in res.items():
        for p in ('face', 'leg'):
            v = rep['部位'].get(p, {}); k = kind(v); cnt[k] = cnt.get(k, 0) + 1
            pid = v.get('採用') or v.get('候補') or ''
            why = v.get('理由', '') if k != '採用' else ''
            if v.get('悪くなった部品'): why += '：' + '、'.join(v['悪くなった部品'])
            lines.append(f'| {c} | {JP[p]} | {k} | {pid} | {why} |')
    head = ['数（部位ごと）: ' + '、'.join(f'{k} {n}' for k, n in cnt.items()),
            '何か採用したキャラ: ' + ('、'.join(c for c, r in res.items() if r.get('決まった組み立て') not in (None, auto.NAMES['cur'])) or 'なし'), '']
    return '\n'.join(head + lines) + '\n', cnt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('chars_root'); ap.add_argument('out')
    ap.add_argument('--chars', nargs='*'); ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--timeout', type=int, default=1800); ap.add_argument('--keep-work', action='store_true')
    a = ap.parse_args()
    root = os.path.abspath(a.chars_root); out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)
    names = a.chars or sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)) and not d.startswith(('.', '_')))
    for c in names:
        t = time.time()
        rep = one(os.path.join(root, c), os.path.join(out, c), a.jobs, a.timeout, a.keep_work)
        rep['かかった秒'] = round(time.time() - t)
        json.dump(rep, open(os.path.join(out, c, '判定.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        # 集計は出力先にある全部の判定から作り直す(別の実行で足したキャラも入る)
        res = {d: json.load(open(os.path.join(out, d, '判定.json'), encoding='utf-8')) for d in sorted(os.listdir(out))
               if os.path.isfile(os.path.join(out, d, '判定.json'))}
        md, cnt = table(res)
        open(os.path.join(out, '集計.md'), 'w', encoding='utf-8').write(md)
        json.dump(dict(数=cnt, キャラ=res), open(os.path.join(out, '集計.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print(c, rep['決まった組み立て'], {p: kind(v) for p, v in rep['部位'].items()}, flush=True)


if __name__ == '__main__':
    main()
