# -*- coding: utf-8 -*-
"""枠割りシートの「検査」と「採用」の回帰テスト(Gemini を使わない模擬)。

    python tools/split_regress.py <キャラのフォルダ>... [--build]

キャラのフォルダを一時フォルダへ写してから試すので、元のフォルダは何も変えない。
確かめること:
  1. 正常な返り → 採用できる。採用すると 採用.json と spec の face_split が入る
  2. ひな形がそのまま返った → 止まる
  3. 旧形式(1120×896 の F01 の大きさ) → 縦横比で止まる
  4. 壊れた PNG → 止まる(例外にならない)
  5. R00 が変わった → 止まる。採用中の候補も「R00が違う」になる
  6. 必須の枠が空 → 止まる / 任意の枠(二重)だけ空 → 止まらない
  7. 2件同時の検査 → 名前がぶつからない。一時フォルダー(ldsplit_*)が残らない(例外の時も)
  8. 検査だけ・検査失敗・ひな形の作り直し で、gemini/・spec.json・採用.json・採用中の候補が変わらない
  9. (--build) 採用した候補で組み立てると R07〜R10 が候補から入り、記録に残る。採用をやめると F01 の道に戻る
"""
import os, sys, json, math, glob, shutil, hashlib, tempfile, threading, argparse, subprocess
import numpy as np, cv2
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'tools'))
import ldlib as L, ldsplit
from split_roundtrip import fake_return


def tree_hash(path):
    h = hashlib.sha1()
    if os.path.isfile(path): h.update(open(path, 'rb').read()); return h.hexdigest()
    if not os.path.isdir(path): return None
    for f in sorted(glob.glob(os.path.join(path, '**', '*'), recursive=True)):
        if os.path.isfile(f): h.update(os.path.relpath(f, path).encode()); h.update(open(f, 'rb').read())
    return h.hexdigest()


def guarded(cdir):
    """変わってはいけないもの"""
    ad = ldsplit.adopted(cdir, 'face')
    return dict(gemini=tree_hash(os.path.join(cdir, 'gemini')), spec=tree_hash(os.path.join(cdir, 'spec.json')),
                採用=tree_hash(ldsplit._adopt_file(cdir, 'face')),
                採用中の候補=tree_hash(ad['dir']) if ad else None)


def leftovers():
    return sorted(glob.glob(os.path.join(tempfile.gettempdir(), 'ldsplit_*')))


def run(src, do_build, work):
    name = os.path.basename(os.path.normpath(src)); cdir = os.path.join(work, name)
    shutil.copytree(src, cdir, ignore=shutil.ignore_patterns('out', 'split', 'sheets', '_sheet'))
    res = {}; ok = {}
    p, lay = ldsplit.make_for(cdir, 'face')
    ref = L.Ref(os.path.join(cdir, lay['ref_file']))
    sheet = np.array(Image.open(p['sheet']).convert('RGB'))
    rng = np.random.default_rng(1)
    good, _ = fake_return(sheet, lay, ref, rng)
    good = cv2.resize(good, (1344, 756), interpolation=cv2.INTER_AREA)
    f = lambda n: os.path.join(work, f'{name}_{n}.png')
    Image.fromarray(good).save(f('正常'))
    shutil.copyfile(p['sheet'], f('未編集'))
    old = good if not os.path.exists(os.path.join(cdir, 'gemini', 'F01.png')) else np.array(Image.open(os.path.join(cdir, 'gemini', 'F01.png')).convert('RGB'))
    Image.fromarray(cv2.resize(old, (1120, 896), interpolation=cv2.INTER_AREA)).save(f('旧形式'))
    open(f('壊れた'), 'wb').write(b'\x89PNG\r\n\x1a\n' + os.urandom(300))
    req = next(c for c in lay['cells'] if c.get('required', True) and c['visible'])
    opt = [c for c in lay['cells'] if not c.get('required', True)]
    W, H = lay['size']
    g2 = cv2.resize(good, (W, H), interpolation=cv2.INTER_AREA).copy()
    x0, y0, x1, y1 = req['frame']; g2[y0:y1, x0:x1] = (0, 255, 0); Image.fromarray(g2).save(f('必須が空'))
    g3 = cv2.resize(good, (W, H), interpolation=cv2.INTER_AREA).copy()
    for c in opt: x0, y0, x1, y1 = c['frame']; g3[y0:y1, x0:x1] = (0, 255, 0)
    Image.fromarray(g3).save(f('任意だけ空'))

    # ---- 1. 正常 → 採用
    base = guarded(cdir)
    r = ldsplit.inspect(cdir, 'face', f('正常'))
    ok['検査だけでは何も変わらない'] = guarded(cdir) == base
    ok['正常は採用できる'] = r['採用できる']; res['正常'] = r['problems']
    ad = ldsplit.adopt(cdir, 'face', r['id'])
    spec = json.load(open(os.path.join(cdir, 'spec.json'), encoding='utf-8'))
    ok['採用で face_split'] = spec.get('face_split') is True and ad['id'] == r['id']
    ok['書き出し R07〜R10・白目・二重'] = all(os.path.exists(os.path.join(ad['dir'], 'requests', x + '.png')) for x in ('R07', 'R08', 'R09', 'R10', 'grid_white', 'grid_fold'))
    rec_ = os.path.join(ad['dir'], 'requests', '顔シート.json')
    rec_ = json.load(open(rec_, encoding='utf-8')) if os.path.exists(rec_) else {}
    ok['書き出し: F01 と同じ記録(固定17枠)'] = rec_.get('固定17枠') is True and rec_.get('版') == lay.get('version') and isinstance(rec_.get('閉じ線'), dict)
    r10 = np.array(Image.open(os.path.join(ad['dir'], 'requests', 'R10.png')))
    ok['R10 は5等分の正方形'] = r10.shape[1] == 5 * r10.shape[0]
    # 黒目が白目から外れた部品は、F01 と同じく止める
    lyr = {n: np.zeros((40, 80, 4), np.float32) for n in ('iris_L', 'white_L', 'lash_L', 'iris_R', 'white_R', 'lash_R')}
    for sd, x in (('L', 5), ('R', 45)):
        lyr['white_' + sd][10:30, x:x + 30, 3] = 1; lyr['lash_' + sd][5:10, x:x + 30, 3] = 1; lyr['iris_' + sd][12:28, x + 8:x + 20, 3] = 1
    ok['黒目と白目がそろえば止めない'] = ldsplit.face_check(lyr, lay) == []
    lyr['white_L'][..., 3] = 0; lyr['white_L'][30:40, 0:40, 3] = 1
    ok['黒目が白目から外れたら止める'] = any('白目から外れ' in b for b in ldsplit.face_check(lyr, lay))
    ok['parts.json に部品ID'] = set(json.load(open(os.path.join(ad['dir'], 'parts.json'), encoding='utf-8'))['parts']) == {c['id'] for c in lay['cells']}
    good_id = r['id']
    base = guarded(cdir)

    # ---- 2〜6 失敗する返り(どれも 採用 は変わらない)
    for case, want in (('未編集', 'ひな形がほとんどそのまま'), ('旧形式', '縦横比'), ('壊れた', '戻せませんでした'), ('必須が空', '欠品: 必須の枠')):
        r = ldsplit.inspect(cdir, 'face', f(case))
        ok[f'{case}は止まる'] = (not r['採用できる']) and any(want in b for b in r['blocks'])
        ok[f'{case}でも何も変わらない'] = guarded(cdir) == base
        try: ldsplit.adopt(cdir, 'face', r['id']); ok[f'{case}は採用を断る'] = False
        except ValueError: ok[f'{case}は採用を断る'] = True
        ok[f'{case}のあとも何も変わらない'] = guarded(cdir) == base
        res[case] = r['blocks']
    if opt:
        r = ldsplit.inspect(cdir, 'face', f('任意だけ空'))
        ok['任意だけ空は止まらない'] = r['採用できる']; res['任意だけ空'] = r['problems']
        ok['任意だけ空でも何も変わらない'] = guarded(cdir) == base

    # ---- 7. 2件同時 + 例外の時の後始末
    before = leftovers(); out = {}
    th = [threading.Thread(target=lambda i=i: out.__setitem__(i, ldsplit.inspect(cdir, 'face', f('正常')))) for i in range(2)]
    [t.start() for t in th]; [t.join() for t in th]
    ok['同時の検査で名前がぶつからない'] = out[0]['id'] != out[1]['id'] and out[0]['採用できる'] and out[1]['採用できる']
    real = L.key
    def boom(*a, **k): raise RuntimeError('わざと失敗')
    L.key = boom
    try: r = ldsplit.inspect(cdir, 'face', f('正常'))
    finally: L.key = real
    ok['例外は止まるだけ'] = not r['採用できる'] and any('わざと失敗' in b for b in r['blocks'])
    ok['一時フォルダーが残らない'] = leftovers() == before
    ok['同時・例外でも何も変わらない'] = guarded(cdir) == base

    # ---- 8. ひな形の作り直し(regions を少し動かしてから)で、採用中の候補は変わらない
    rg = os.path.join(cdir, 'regions.json'); d = json.load(open(rg, encoding='utf-8'))
    for x in d['regions']:
        if x['id'] == 'eyeL': x['box'][0] -= 6; x['edited'] = True
    json.dump(d, open(rg, 'w', encoding='utf-8'), ensure_ascii=False)
    ldsplit.make_for(cdir, 'face')
    ok['作り直しても採用は変わらない'] = guarded(cdir) == base and ldsplit.adopted(cdir, 'face')['id'] == good_id

    # ---- 5. R00 が変わった
    r00 = os.path.join(cdir, lay['ref_file']); keep = open(r00, 'rb').read()
    im = Image.open(r00); a = np.array(im); a[0, 0] = (a[0, 0] + 7) % 255; Image.fromarray(a).save(r00)
    r = ldsplit.inspect(cdir, 'face', f('正常'))
    ok['R00変更は止まる'] = not r['採用できる'] and any('R00' in b for b in r['blocks'])
    ok['R00変更で採用中も印が付く'] = ldsplit.adopted(cdir, 'face')['R00が違う'] is True
    try: ldsplit.adopt(cdir, 'face', good_id); ok['R00変更後は採用を断る'] = False
    except ValueError: ok['R00変更後は採用を断る'] = True
    open(r00, 'wb').write(keep)
    ok['R00を戻せば採用中に戻る'] = ldsplit.adopted(cdir, 'face')['R00が違う'] is False

    # ---- 9. 組み立て
    if do_build:
        def build():
            pr = subprocess.run([sys.executable, 'ld.py', 'build', cdir], cwd=HERE, capture_output=True, text=True)
            lg = os.path.join(cdir, 'out', 'report.md')
            return pr.returncode, pr.stdout + (open(lg, encoding='utf-8').read() if os.path.exists(lg) else ''), pr.stdout[-600:] + pr.stderr[-600:]
        rc, lg, txt = build()
        sh = os.path.join(cdir, 'gemini', '_sheet')
        ad = ldsplit.adopted(cdir, 'face')
        same = all(tree_hash(os.path.join(sh, x + '.png')) == tree_hash(os.path.join(ad['dir'], 'requests', x + '.png')) for x in ('R07', 'R08', 'R09', 'R10', 'grid_white', 'grid_fold'))
        ok['組み立て: 採用した候補を使う'] = rc == 0 and same and '顔シート(枠割り)' in lg
        ok['組み立て: F01 の固定17枠と同じ処理'] = rc == 0 and 'F01の固定17枠と同じ処理' in lg and '"固定17枠": true' in lg
        fj = os.path.join(cdir, 'out', 'unity', 'Layout', 'ld_face.json')
        eyes = json.load(open(fj, encoding='utf-8')).get('eyes', []) if os.path.exists(fj) else []
        ok['組み立て: 閉じ目の線が両目に入る'] = len(eyes) == 2 and all(len(e.get('closed') or []) == e['w'] and all(math.isfinite(v) for v in e['closed']) for e in eyes)
        res['組み立て'] = txt if rc else 'ok'
        first = {x: tree_hash(os.path.join(sh, x + '.png')) for x in ('R07', 'R08', 'R09', 'R10', 'grid_white', 'grid_fold')}
        rc2, _, _ = build()
        ok['組み立て: もう一度でも同じ'] = rc2 == 0 and first == {x: tree_hash(os.path.join(sh, x + '.png')) for x in ('R07', 'R08', 'R09', 'R10', 'grid_white', 'grid_fold')}
        ldsplit.unadopt(cdir, 'face')
        rc3, lg3, _ = build()
        ok['採用をやめると F01 に戻る'] = rc3 == 0 and '顔シート(枠割り)' not in lg3
        meta_ = os.path.exists(os.path.join(cdir, 'source', 'F01_grid.json'))   # 座標表があれば F01 の固定17枠が同じ書き出しを作り直す
        ok['採用をやめると白目・二重の書き出しも消える'] = meta_ or not any(os.path.exists(os.path.join(sh, x + '.png')) for x in ('grid_white', 'grid_fold'))
    return ok, res


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('chars', nargs='+'); ap.add_argument('--build', action='store_true'); ap.add_argument('--keep')
    a = ap.parse_args()
    work = a.keep or tempfile.mkdtemp(prefix='split_regress_'); os.makedirs(work, exist_ok=True)
    bad = 0
    for c in a.chars:
        ok, res = run(c, a.build, work)
        n = os.path.basename(os.path.normpath(c))
        for k, v in ok.items():
            print(('OK  ' if v else 'NG  ') + n, k); bad += not v
        print('    ', json.dumps(res, ensure_ascii=False)[:1500])
    if not a.keep: shutil.rmtree(work, ignore_errors=True)
    print('失敗', bad); sys.exit(1 if bad else 0)
