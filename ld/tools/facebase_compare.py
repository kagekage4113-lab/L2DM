"""顔の原型(ld/bases/face の全部)を、キャラごとに比べて、推奨・次点と比較画像を出す。キャラは書き換えない(比較のみ)。

使い方(ld/ から):
  python3 tools/facebase_compare.py ../chars <出力先> [--chars Reimu Sanae ...] [--pose front] [--jobs 2] [--keep-work]

キャラごとに、写しの中で次を組み立てる(spec.json の basematch を写しでだけ変える。脚は今まで通り):
  現行 … face=compare(今まで通りの顔。比べた全原型の点数が out/basematch/face.json に残る)
  推奨 … 顔の線の判定(select.py)で合格した原型のうち、いちばん良くなる物。face=<その ID> で組み立て
  次点 … 推奨の次に良くなる物(合格していなくても、点数の順で)。face=<その ID> で組み立て
--pose で当てる原型の向きを選ぶ(既定 front。右向きの試験は right_shallow、左向きは left_shallow)。

推奨・次点は、全身の部品ごとの一致(part_match と同じ数え方)でも今まで通りと比べる(悪くなった部品を書く)。
提案は「採用の候補」(顔の線で合格、全身でも悪化なし)か「保留」。最後に決めるのはユーザー。

出すもの(<出力先>):
  集計.md / 集計.json    … キャラごとの推奨・次点・提案と、原型ごとの評価状況(合格した数・推奨・次点になった数)
  <キャラ>/判定.json     … 全候補の点数・合否・理由、全身の比べ、再現コマンド
  <キャラ>/比較.png      … 元絵・現行・推奨・次点を同じ倍率で。下の段は 耳・ほお・あご・首 の拡大と差(推奨・次点 と現行の差)
  <キャラ>/あごの線.png  … 全候補のあごの線(青=元絵、赤=その候補)
  <キャラ>/口_推奨.png   … 推奨の顔で、口を全部の形に差し替えた絵(止まった絵)
キャラ専用の値は無い。
"""
import argparse, json, os, shutil, sys, time, traceback
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__)); LD = os.path.dirname(HERE)
sys.path.insert(0, LD); sys.path.insert(0, HERE)
import basematch_a4 as a4
import basematch_auto as auto
import basematch_all as ball
import basematch_report as brep
import part_match as pm
from basematch import observe, select


def build(src, work, name, face, pose, timeout):
    d = os.path.join(work, name)
    if os.path.isdir(d): shutil.rmtree(d)
    shutil.copytree(src, d, ignore=shutil.ignore_patterns('out', 'out_basematch*'))
    p = os.path.join(d, 'spec.json')
    s = json.load(open(p, encoding='utf-8'))
    bm = dict(s.get('basematch') or {}); bm.update(face=face, leg='compare', facePose=pose); s['basematch'] = bm
    json.dump(s, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    import subprocess
    with open(d + '.log', 'w', encoding='utf-8') as lg:
        rc = subprocess.run([sys.executable, 'ld.py', 'build', d], cwd=LD, stdout=lg, stderr=subprocess.STDOUT, timeout=timeout).returncode
    if rc != 0: raise RuntimeError(f'{name} の組み立てが失敗(rc={rc})')
    return d


def rank(rep):
    """face.json から、全候補の行(合否・改善量)と、推奨・次点。"""
    sc = rep['採点']; cur = dict(id='current', zones=sc['current'].get('zones', {}), defects=sc['current'].get('defects', {}))
    rows = []
    for i, s in sc.items():
        if i == 'current': continue
        if s.get('why'): rows.append(dict(id=i, 判定='作れない', 理由=s['why'])); continue
        c = dict(id=i, zones=s.get('zones', {}), defects=s.get('defects', {}))
        worse, gain, dpx = select.compare(cur, c)
        rows.append(dict(id=i, 判定='不合格' if worse else '合格', IoUの改善=round(gain, 4), 平均ずれの改善px=round(dpx, 2),
                         理由=worse, 変形px=s.get('deform'), 傷=s.get('defects'), 範囲={k: {m: round(v[m], 3) for m in ('IoU', '最大ずれpx') if v.get(m) is not None}
                                                                        for k, v in (s.get('zones') or {}).items() if isinstance(v, dict)}))
    made = [r for r in rows if r['判定'] != '作れない']
    key = lambda r: (r['判定'] != '合格', -(r['IoUの改善'] + .01 * r['平均ずれの改善px']), r['id'])
    made.sort(key=key)
    # 現行と同じ絵の原型(今の原型そのもの)は、推奨・次点にしない(差が無い)
    useful = [r for r in made if not (abs(r['IoUの改善']) < 1e-9 and abs(r['平均ずれの改善px']) < 1e-9)]
    rec = next((r for r in useful if r['判定'] == '合格' and (r['IoUの改善'] >= select.EPS_IOU or r['平均ずれの改善px'] >= select.EPS_PX)), None)
    rest = [r for r in useful if r is not rec]
    if rec is None and rest: rec, rest = None, rest
    nxt = rest[0] if rest else None
    return rows, rec, nxt, made


def short(i):
    return i.replace('face_', '').replace('_front_v1', '').replace('_test_v1', '(試験)').replace('_v1', '')


def regions(cdir):
    """耳・ほお・あご・首 の枠。目の位置(黒目の層)と目の間隔だけで決める。"""
    lay = dict(pm.stack(cdir)); cs = []
    for n in ('eye_iris_L', 'eye_iris_R'):
        if n not in lay: return None
        ys, xs = np.nonzero(lay[n][..., 3] > .5); cs.append((xs.mean(), ys.mean()))
    cs.sort(); d = cs[1][0] - cs[0][0]; mx, my = (cs[0][0] + cs[1][0]) / 2, (cs[0][1] + cs[1][1]) / 2
    H, W = lay['face_base'].shape[:2] if 'face_base' in lay else next(iter(lay.values())).shape[:2]
    def b(x0, y0, x1, y1): return (max(0, int(mx + x0 * d)), max(0, int(my + y0 * d)), min(W, int(mx + x1 * d)), min(H, int(my + y1 * d)))
    face = b(-1.35, -1.1, 1.35, 2.3)
    return face, {'左の耳': b(-1.45, -.15, -.65, .85), '右の耳': b(.65, -.15, 1.45, .85), '左のほお': b(-1.1, .2, -.25, 1.15),
                  '右のほお': b(.25, .2, 1.1, 1.15), 'あご': b(-.5, .7, .5, 1.45), '首': b(-.7, 1.1, .7, 2.1)}


def crop(x, box, size=None):
    x0, y0, x1, y1 = box
    im = Image.fromarray((np.clip(x[y0:y1, x0:x1], 0, 1) * 255).astype(np.uint8))
    return im.resize(size, Image.LANCZOS) if size else im


def picture(path, ref, cols, face_box, regs):
    """上: 元絵・現行・推奨・次点(顔の枠、同じ倍率)。下: 枠ごとに 元絵・現行・推奨・次点・差。"""
    fw = 300; s = fw / (face_box[2] - face_box[0]); fh = int((face_box[3] - face_box[1]) * s)
    top = [('元絵', a4.rgb_on(ref))] + [(t, a4.rgb_on(c)) for t, c in cols]
    cur = cols[0][1]
    rw = 150
    rows = []
    for name, bx in regs.items():
        k = rw / max(1, bx[2] - bx[0]); rh = int((bx[3] - bx[1]) * k)
        tiles = [('元絵', a4.rgb_on(ref))] + [(t.split(' ')[0], a4.rgb_on(c)) for t, c in cols] + [(f"差 {t.split(' ')[0]}", a4.diff_map(cur, c)) for t, c in cols[1:]]
        rows.append((name, [(t, crop(im, bx, (rw, rh))) for t, im in tiles], rh))
    Wc = max(fw * len(top), 110 + rw * max(len(r[1]) for r in rows)) + 10
    Hc = fh + 34 + sum(rh + 26 for _, _, rh in rows) + 10
    C = Image.new('RGB', (Wc, Hc), (255, 255, 255)); d = ImageDraw.Draw(C)
    for i, (t, im) in enumerate(top):
        C.paste(crop(im, face_box, (fw, fh)), (i * fw, 30)); d.text((i * fw + 4, 4), t, fill=(0, 0, 0), font=brep.FONT)
    y = fh + 40
    for name, tiles, rh in rows:
        d.text((4, y + 30), name, fill=(0, 0, 0), font=brep.FONT); x = 110
        for t, im in tiles:
            C.paste(im, (x, y + 24)); d.text((x + 2, y + 2), t, fill=(0, 0, 0), font=brep.FONT); x += rw
        y += rh + 26
    C.save(path)


def jaw_sheet(path, cdir, rep):
    try:
        ok = brep.face_sheet(cdir, rep, path)
    except Exception:
        ok = False
    return ok


def one(src, dst, pose, jobs, timeout, keep_work):
    os.makedirs(dst, exist_ok=True)
    name = os.path.basename(os.path.normpath(src))
    rep = dict(キャラ=name, 向き=pose, 再現=f'python3 tools/facebase_compare.py ../chars <出力先> --chars {name} --pose {pose}')
    why = ball.usable(src)
    if why: rep.update(判定='対象外', 理由=why); return rep
    work = os.path.join(dst, '_組み立て')
    try:
        cur = build(src, work, 'cur', 'compare', pose, timeout)
        fj = os.path.join(cur, 'out', 'basematch', 'face.json')
        if not os.path.isfile(fj):
            rep.update(判定='対象外', 理由='この組み立てでは顔の比べが動かない(記録なし。顔の土台を Gemini が作った・目が切り出せない等)'); return rep
        fr = json.load(open(fj, encoding='utf-8'))
        if fr.get('結果', {}).get('判定') == '対象外':
            rep.update(判定='対象外', 理由=fr['結果'].get('理由')); return rep
        rows, rec, nxt, made = rank(fr)
        rep.update(候補=rows, 現行の点=fr['採点']['current'], 推奨=rec and rec['id'], 次点=nxt and nxt['id'])
        picks = [(k, r) for k, r in (('推奨', rec), ('次点', nxt)) if r]
        with ThreadPoolExecutor(jobs) as ex:
            fut = {k: ex.submit(build, src, work, k, r['id'], pose, timeout) for k, r in picks}
            dirs = {k: f.result() for k, f in fut.items()}
        mc = a4.measure(cur); rep['現行の全体の一致'] = mc['まとめ']['全体の一致']
        whole = {}
        for k, r in picks:
            mv = a4.measure(dirs[k]); bad, better = a4.worse_parts(mc, mv)
            whole[k] = dict(id=r['id'], 全体の一致=mv['まとめ']['全体の一致'], 悪くなった部品=bad, 良くなった部品=better,
                            変わった層=a4.changed_layers(cur, dirs[k]))
        rep['全身'] = whole
        if rec and not whole['推奨']['悪くなった部品'] and mc['まとめ']['全体の一致'] >= auto.MIN_MEASURABLE:
            rep.update(判定='採用の候補', 理由=f"{rec['id']}: 顔の線で合格(IoU +{rec['IoUの改善']:.4f}、平均ずれ {rec['平均ずれの改善px']:+.2f}px)、全身でも悪くなる部品なし")
        elif rec and mc['まとめ']['全体の一致'] < auto.MIN_MEASURABLE:
            rep.update(判定='保留', 理由=f"元絵との一致が測れない(現行の全体 {mc['まとめ']['全体の一致']:.3f})ので、全身で確かめられない")
        elif rec:
            rep.update(判定='保留', 理由='顔の線では合格したが、全身で悪くなる部品がある：' + '、'.join(whole['推奨']['悪くなった部品'][:4]))
        else:
            rep.update(判定='現行のまま', 理由='顔の線で現行より良くなる原型が無い' + (f"(いちばん近いのは {nxt['id']}：{'、'.join(nxt['理由'][:3])})" if nxt else ''))
        # 画像
        layers = {'cur': pm.stack(cur)}; H, W = layers['cur'][0][1].shape[:2]
        ref = pm.load(os.path.join(cur, 'source', '立ち絵.png'))
        cols = [('現行', pm.compose(layers['cur'], H, W))] + [(f"{k} {short(r['id'])}", pm.compose(pm.stack(dirs[k]), H, W)) for k, r in picks]
        rg = regions(cur)
        imgs = []
        if rg:
            picture(os.path.join(dst, '比較.png'), ref, cols, rg[0], rg[1]); imgs.append('比較.png')
        if jaw_sheet(os.path.join(dst, 'あごの線.png'), cur, fr): imgs.append('あごの線.png')
        if rec and a4.mouth_sheet(os.path.join(dst, '口_推奨.png'), cur, dirs['推奨'], f"推奨 {short(rec['id'])}"): imgs.append('口_推奨.png')
        rep['画像'] = imgs
    except Exception as e:
        rep.update(判定='失敗', 理由=f'{type(e).__name__}: {e}')
        with open(os.path.join(dst, '組み立て.log'), 'w', encoding='utf-8') as f:
            f.write(traceback.format_exc())
            for v in ('cur', '推奨', '次点'):
                lp = os.path.join(work, v + '.log')
                if os.path.isfile(lp): f.write(f'\n===== {v}.log の最後 =====\n' + ''.join(open(lp, encoding='utf-8', errors='replace').readlines()[-30:]))
    finally:
        if not keep_work: shutil.rmtree(work, ignore_errors=True)
    return rep


def summary(res, pose):
    L = [f'向き: {pose}（{"正面の原型だけを当てた。斜めの原型は未評価" if pose == "front" else "この向きの原型だけを当てた"}）', '',
         '| キャラ | 提案 | 推奨 | 次点 | 推奨の顔の線 IoU改善 / 平均ずれ改善 | 全身(推奨) | 理由 |', '|---|---|---|---|---|---|---|']
    cnt = {}; per = {}
    for c, r in res.items():
        j = r.get('判定', '-'); cnt[j] = cnt.get(j, 0) + 1
        rows = {x['id']: x for x in r.get('候補', [])}
        rec, nxt = r.get('推奨'), r.get('次点')
        g = rows.get(rec)
        gs = f"+{g['IoUの改善']:.4f} / {g['平均ずれの改善px']:+.2f}px" if g else '-'
        wb = r.get('全身', {}).get('推奨')
        ws = '-' if not wb else ('悪化なし' if not wb['悪くなった部品'] else f"悪化 {len(wb['悪くなった部品'])}件")
        nx = '-' if not nxt else f"{short(nxt)}（{rows[nxt]['判定']}）"
        L.append(f"| {c} | {j} | {short(rec) if rec else '-'} | {nx} | {gs} | {ws} | {r.get('理由', '')} |")
        for x in r.get('候補', []):
            p = per.setdefault(x['id'], dict(合格=0, 不合格=0, 作れない=0, 推奨=0, 次点=0, 不合格の主な理由={}))
            p[x['判定']] = p.get(x['判定'], 0) + 1
            if x['id'] == rec: p['推奨'] += 1
            if x['id'] == nxt: p['次点'] += 1
            if x['判定'] == '不合格':
                for w in x['理由']:
                    k = w.split(':')[0].split(' ')[0]; p['不合格の主な理由'][k] = p['不合格の主な理由'].get(k, 0) + 1
    L += ['', '件数: ' + '、'.join(f'{k} {v}' for k, v in cnt.items()), '',
          '## 原型ごとの評価状況', '', '| 原型 | 合格 | 不合格 | 当てていない | 推奨 | 次点 | 不合格の主な理由 |', '|---|---|---|---|---|---|---|']
    for i in sorted(per):
        p = per[i]; why = '、'.join(f'{k} {n}' for k, n in sorted(p['不合格の主な理由'].items(), key=lambda t: -t[1])[:3])
        L.append(f"| {i} | {p['合格']} | {p['不合格']} | {p['作れない']} | {p['推奨']} | {p['次点']} | {why} |")
    return '\n'.join(L) + '\n', cnt, per


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('chars_root'); ap.add_argument('out')
    ap.add_argument('--chars', nargs='*'); ap.add_argument('--pose', default='front')
    ap.add_argument('--jobs', type=int, default=2); ap.add_argument('--timeout', type=int, default=1800)
    ap.add_argument('--keep-work', action='store_true')
    a = ap.parse_args()
    root = os.path.abspath(a.chars_root); out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)
    names = a.chars or sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)) and not d.startswith(('.', '_')))
    for c in names:
        t = time.time()
        rep = one(os.path.join(root, c), os.path.join(out, c), a.pose, a.jobs, a.timeout, a.keep_work)
        rep['かかった秒'] = round(time.time() - t)
        os.makedirs(os.path.join(out, c), exist_ok=True)
        json.dump(rep, open(os.path.join(out, c, '判定.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        res = {d: json.load(open(os.path.join(out, d, '判定.json'), encoding='utf-8')) for d in sorted(os.listdir(out))
               if os.path.isfile(os.path.join(out, d, '判定.json'))}
        md, cnt, per = summary(res, a.pose)
        open(os.path.join(out, '集計.md'), 'w', encoding='utf-8').write(md)
        json.dump(dict(向き=a.pose, 数=cnt, 原型ごと=per, キャラ=res), open(os.path.join(out, '集計.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print(c, rep.get('判定'), rep.get('推奨'), rep.get('次点'), rep['かかった秒'], flush=True)


if __name__ == '__main__':
    main()
