#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新キャラ(魔理沙など)用の、まとめ役。バラバラだったツールを順番に呼ぶ。
  python Tools/new_character.py init   Marisa --display 魔理沙   … 作業フォルダと、GPTに渡す手順書(霊夢版をコピーして名前を直したもの)を作る
  python Tools/new_character.py status Marisa                      … GPTから届いた物と、足りない物の一覧(次に何を頼むか)
  python Tools/new_character.py eyes   Marisa                      … 目のシート3枚 → 層 → まぶた5枚 → 17コマ+ワープ(自動)
  python Tools/new_character.py faces  Marisa                      … 眉と口のシートを切る
  python Tools/new_character.py chunks Marisa                      … 緑の縁を消し、前髪とリボンを揺らす塊に割る
  python Tools/new_character.py cut    Marisa                      … GPTが出した「立ち絵と同じ画面・緑背景」のパーツ(parts_src/raw/)を、透明にして切り詰め、元の位置を記録する(配置が確実になる)
  python Tools/new_character.py spec  Marisa                      … 立ち絵に合わせて、パーツの配置(layout/spec.json)を自動で探して作る(眉・口は仮置き)
  python Tools/new_character.py install Marisa                     … Assets/Marisa/ に Parts / LidWarp を並べる(Layout は spec.json から)
決まり(置き場所):
  Characters/X/source/standing_A.png               立ち絵(真正面)
  Characters/X/sheets/eye_layers.png               目の層シート (3600x880)
  Characters/X/sheets/eye_states.png               目の3状態シート (1800x880)
  Characters/X/sheets/brows_mouths.png             眉と口のシート
  Characters/X/parts_src/raw/<名前>.png            GPTのパーツそのまま(立ち絵と同じ大きさの画面・緑背景。名前は status が教える)。cut で parts/ に切り出す
  Characters/X/parts_src/parts/<名前>.png          切り出した透明パーツ(眉・口の bm_*.png もここ)
"""
import os, sys, re, shutil, subprocess, argparse, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = os.path.join(ROOT, 'Tools')

# 必須 / あれば使う パーツ(名前 → 何か)
REQUIRED = {
    'hair_back': '後ろ髪', 'hair_front': '前髪', 'hair_side_L': '横髪(左)', 'hair_side_R': '横髪(右)',
    'face_base_ear': '顔の土台(耳つき。ケモミミなら耳なし)', 'neck': '首', 'body_gpt': '体(髪を消して描き足したもの)',
}
OPTIONAL = {
    'ribbon': 'リボン(後ろ髪のリボン。揺らす)', 'hair_tube_L': 'おさげ・毛束(左)', 'hair_tube_R': 'おさげ・毛束(右)',
    'hat': '帽子(魔理沙など)', 'cheek': '頬(共通のものを使うなら不要)',
}
SHEETS = {'eye_layers.png': '目の層シート', 'eye_states.png': '目の3状態シート', 'brows_mouths.png': '眉と口のシート'}

def cdir(n): return os.path.join(ROOT, 'Characters', n)
def run(args, cwd=ROOT):
    print('  $', ' '.join(args)); r = subprocess.run([sys.executable] + args, cwd=cwd)
    if r.returncode != 0: sys.exit('失敗: ' + ' '.join(args))

def init(a):
    c = cdir(a.name)
    for d in ('source', 'sheets', 'parts_src/parts', 'parts_src/eyes', 'layout'):
        os.makedirs(os.path.join(c, d), exist_ok=True)
    src = os.path.join(ROOT, 'GPT渡し用_霊夢'); dst = os.path.join(ROOT, 'GPT渡し用_' + a.display)
    if os.path.isdir(dst): print('手順書は既にある:', dst)
    else:
        shutil.copytree(src, dst)
        for f in glob.glob(os.path.join(dst, '*.md')):
            s = open(f, encoding='utf-8').read().replace('霊夢', a.display).replace('Reimu', a.name)
            open(f, 'w', encoding='utf-8').write(s)
        note = ('\n> 【要書き換え】この手順書は霊夢版をコピーして名前だけ直したもの。髪型・服・飾り(帽子など)の説明は、'
                '%sの立ち絵に合わせて直してから GPT に渡す。\n' % a.display)
        p = os.path.join(dst, '00_はじめに.md'); open(p, 'a', encoding='utf-8').write(note)
        print('GPT渡し用の手順書を作った:', dst)
    print('作業フォルダ:', c)
    print('次: 立ち絵を %s/source/standing_A.png に置いて、手順書の A→B→C→D の順に GPT へ。届いたら status。' % c)

def status(a):
    c = cdir(a.name); ok = True
    print('== %s ==' % a.name)
    st = os.path.join(c, 'source', 'standing_A.png')
    print(('○' if os.path.exists(st) else '✕'), '立ち絵 source/standing_A.png'); ok &= os.path.exists(st)
    pd = os.path.join(c, 'parts_src', 'parts')
    rawd = os.path.join(c, 'parts_src', 'raw')
    if os.path.isdir(rawd) and glob.glob(os.path.join(rawd, '*.png')) and not glob.glob(os.path.join(pd, '*.png')): print('△ raw/ にある。cut を先に実行')
    for k, v in REQUIRED.items():
        have = os.path.exists(os.path.join(pd, k + '.png')) or (k == 'body_gpt' and os.path.exists(os.path.join(pd, 'body_gpt2.png')))
        print(('○' if have else '✕'), k, v); ok &= have
    for k, v in OPTIONAL.items():
        print(('○' if os.path.exists(os.path.join(pd, k + '.png')) else '－'), k, v, '(任意)')
    for k, v in SHEETS.items():
        have = os.path.exists(os.path.join(c, 'sheets', k)); print(('○' if have else '✕'), 'sheets/' + k, v); ok &= have
    # 立ち絵と同じ画面か
    try:
        from PIL import Image
        if os.path.exists(st):
            W, H = Image.open(st).size
            for f in sorted(glob.glob(os.path.join(pd, '*.png'))):
                w, h = Image.open(f).size
                if (w, h) != (W, H) and not os.path.basename(f).startswith('bm_'):
                    print('  △', os.path.basename(f), '%dx%d は立ち絵(%dx%d)と大きさが違う → 切り抜き済み。配置(spec.json)を人が確認' % (w, h, W, H))
    except Exception as e: print('(大きさの確認は飛ばした:', e, ')')
    print('→ 全部そろった' if ok else '→ ✕ を GPT に頼む(手順書は GPT渡し用_* の各ファイル)')

def eyes(a):
    c = cdir(a.name); r = lambda *p: os.path.join('Characters', a.name, *p)
    sh = lambda n: r('sheets', n)
    run(['Tools/cut_face_sheets.py', 'eyelayers', sh('eye_layers.png'), '--out', r('eyes_cut')])
    run(['Tools/make_eye_layers.py', r('eyes_cut', 'dir8'), r('eyes_cut', 'dir1'), '--out', r('eye_layers')])
    run(['Tools/cut_face_sheets.py', 'eyestates', sh('eye_states.png'), '--out', r('parts_B3')])
    run(['Tools/make_lid_keyframes.py', '--eye-layers', r('eye_layers'), '--b3', r('parts_B3'), '--out', r('lid_parts')])
    run(['Tools/fix_lid_opening.py', '--parts', r('lid_parts'), '--overlap', '6'])
    run(['Tools/make_lid_frames.py', 'all', '--parts', r('lid_parts'), '--out', r('lid_warp')])
    print('目のまぶた一式を作った: ' + r('lid_parts') + ' / ' + r('lid_warp'))

def faces(a):
    r = lambda *p: os.path.join('Characters', a.name, *p)
    run(['Tools/cut_face_sheets.py', 'brows_mouths', r('sheets', 'brows_mouths.png'), '--out', r('parts_src', 'parts')])
    print('眉と口を切った(bm_*.png)。大きさと位置は、立ち絵に合わせて人が確認する。')

def chunks(a):
    r = lambda *p: os.path.join('Characters', a.name, *p)
    pd = r('parts_src', 'parts')
    dirs = [pd, r('parts_src', 'eyes'), r('lid_parts'), r('eye_layers')]
    run(['Tools/despill_parts.py'] + [d for d in dirs if os.path.isdir(os.path.join(ROOT, d))])
    out = r('chunks'); os.makedirs(os.path.join(ROOT, out), exist_ok=True)
    if os.path.exists(os.path.join(ROOT, pd, 'hair_front.png')): run(['Tools/make_chunks.py', 'hair', pd + '/hair_front.png', out])
    if os.path.exists(os.path.join(ROOT, pd, 'ribbon.png')): run(['Tools/make_chunks.py', 'ribbon', pd + '/ribbon.png', out])
    print('塊を作った:', out)

def cut(a):
    import json, numpy as np
    from PIL import Image
    sys.path.insert(0, T)
    from check_inplace import keyed_alpha
    c = cdir(a.name); raw = os.path.join(c, 'parts_src', 'raw'); out = os.path.join(c, 'parts_src', 'parts'); os.makedirs(out, exist_ok=True)
    st = Image.open(os.path.join(c, 'source', 'standing_A.png')); xyp = os.path.join(c, 'parts_src', 'part_xy.json')
    xy = json.load(open(xyp)) if os.path.exists(xyp) else {}
    for f in sorted(glob.glob(os.path.join(raw, '*.png'))):
        n = os.path.splitext(os.path.basename(f))[0]; im = Image.open(f).convert('RGB')
        if im.size != st.size: print('✕', n, '大きさが立ち絵と違う', im.size, st.size, '→ GPTに「同じ画面で」と頼み直す'); continue
        rgb = np.asarray(im); al = keyed_alpha(rgb, [0, 255, 0]); ys, xs = np.where(al > 0.04)
        if len(xs) == 0: print('✕', n, '何も写っていない'); continue
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        rgba = np.dstack([rgb, (al * 255).astype(np.uint8)])[y0:y1, x0:x1]
        Image.fromarray(rgba, 'RGBA').save(os.path.join(out, n + '.png')); xy[n] = [int(x0), int(y0)]
        print('○ %-16s 左上(%d,%d) %dx%d' % (n, x0, y0, x1 - x0, y1 - y0))
    json.dump(xy, open(xyp, 'w'), ensure_ascii=False)
    print('位置を記録した:', xyp, '→ 次: 緑の縁を消す chunks(despill) と、spec')

ORDER = {'hair_back': 1, 'ribbon': 2, 'neck': 3, 'body': 4, 'face_base': 6, 'hair_side_L': 19, 'hair_side_R': 19,
         'hair_front': 19, 'hair_tube_L': 20, 'hair_tube_R': 21, 'hat': 22}
FILES = {'hair_back': 'hair_back', 'ribbon': 'ribbon', 'neck': 'neck', 'body': 'body_gpt2|body_gpt', 'face_base': 'face_base_ear',
         'hair_side_L': 'hair_side_L', 'hair_side_R': 'hair_side_R', 'hair_front': 'hair_front', 'hair_tube_L': 'hair_tube_L',
         'hair_tube_R': 'hair_tube_R', 'hat': 'hat'}
# 眉・口の仮置き(顔の土台の幅・高さに対する割合。霊夢の実測)。必ず目で見て直す
BROW_MOUTH = [('brow_L', 0.227, 0.303, 0.19), ('brow_R', 0.770, 0.303, 0.19), ('mouth', 0.503, 0.800, 0.17)]
BROW_VARIANTS = ['sad', 'joy', 'angry']; MOUTH_VARIANTS = ['a', 'i', 'u', 'e', 'o', 'smile', 'frown', 'flat']

def spec(a):
    import json
    from PIL import Image
    c = cdir(a.name); rel = lambda *p: os.path.join('Characters', a.name, *p)
    st = rel('source', 'standing_A.png'); W, H = Image.open(os.path.join(ROOT, st)).size
    pd = os.path.join(c, 'parts_src', 'parts'); lay = os.path.join(c, 'layout'); os.makedirs(lay, exist_ok=True)
    # 1) 立ち絵のどこにあるか(倍率1付近)
    names = []; fmap = {}
    for k, pat in FILES.items():
        for cand in pat.split('|'):
            if os.path.exists(os.path.join(pd, cand + '.png')): fmap[k] = cand; names.append(cand); break
    xyp = os.path.join(c, 'parts_src', 'part_xy.json'); xy = json.load(open(xyp)) if os.path.exists(xyp) else {}
    found = {n: dict(x=xy[n][0], y=xy[n][1], score=1.0) for n in names if n in xy}
    rest = [n for n in names if n not in found]
    if rest:   # 位置の記録がないパーツだけ、画素の一致で探す(隠れの多い顔の土台などは外れることがある)
        print('位置の記録なし → 画素の一致で探す(cut を使うほうが確実):', rest)
        jp = os.path.join(lay, '_located.json')
        run(['Tools/locate_parts.py', '--standing', st, '--parts', rel('parts_src', 'parts'), '--names'] + rest + ['--json', rel('layout', '_located.json')])
        for n, v in json.load(open(jp)).items(): found[n] = dict(x=v['x'], y=v['y'], score=min(v['match'], 0.59))
    items = []
    for k, cand in fmap.items():
        f = found.get(cand) if isinstance(found, dict) else None
        if not f: print('✕ 位置が見つからない:', k); continue
        flag = '' if f['score'] >= 0.6 else '  ← 一致度が低い(隠れている部品は普通。目で確認)'
        print('%-12s (%4d,%4d) 一致度%.2f%s' % (k, f['x'], f['y'], f['score'], flag))
        items.append(dict(name=k, file=rel('parts_src', 'parts', cand + '.png'), png=k, order=ORDER.get(k, 10), imgx=f['x'], imgy=f['y'], scale=1.0, flip=False, active=True))
    # 2) 目: 参照の完成形を探す(倍率0.12〜0.3)
    for nm, e in (('eye_L', 'a'), ('eye_R', 'b')):
        ref = rel('eye_layers', 'eye_open_%s_reference.png' % e)
        if not os.path.exists(os.path.join(ROOT, ref)): print('(目の層がまだ。eyes を先に)'); break
        d = os.path.join(lay, '_eyeref_' + e); os.makedirs(d, exist_ok=True); shutil.copy2(os.path.join(ROOT, ref), os.path.join(d, nm + '.png'))
        run(['Tools/register_parts.py', '--standing', st, '--parts', rel('layout', '_eyeref_' + e), '--out', rel('layout', '_eyefound_' + e), '--scale-range', '0.10', '0.30'])
        fe = json.load(open(os.path.join(lay, '_eyefound_' + e, 'layout_found.json')))
        fe = fe.get('items', fe)[nm]
        print('%-12s (%6.1f,%6.1f) 倍率%.2f 一致度%.2f' % (nm, fe['x'], fe['y'], fe['scale'], fe['score']))
        items.append(dict(name=nm, file=ref, png=nm, order=7, imgx=fe['x'], imgy=fe['y'], scale=fe['scale'], flip=False, active=True))
    # 3) 眉と口: 顔の土台の箱の割合で仮置き
    fb = next((i for i in items if i['name'] == 'face_base'), None)
    if fb:
        fw, fh = Image.open(os.path.join(ROOT, fb['file'])).size
        for nm, rx, ry, sc in BROW_MOUTH:
            base = dict(order=8, scale=sc, flip=False, cx=round(fb['imgx'] + rx * fw), cy=round(fb['imgy'] + ry * fh))
            bm = {'brow_L': 'bm_normal_a', 'brow_R': 'bm_normal_b', 'mouth': 'bm_closed'}[nm]
            items.append(dict(name=nm, file=rel('parts_src', 'parts', bm + '.png'), png=nm, active=True, **base))
            if nm.startswith('brow'):
                for v in BROW_VARIANTS:
                    items.append(dict(name='brow_%s_%s' % (v, nm[-1]), file=rel('parts_src', 'parts', 'bm_%s_%s.png' % (v, 'a' if nm[-1] == 'L' else 'b')), png='brow_%s_%s' % (v, nm[-1]), active=False, **base))
            else:
                for v in MOUTH_VARIANTS:
                    items.append(dict(name='mouth_' + v, file=rel('parts_src', 'parts', 'bm_%s.png' % v), png='mouth_' + v, active=False, **base))
    out = {'canvasW': W, 'canvasH': H, 'items': items}
    json.dump(out, open(os.path.join(lay, 'spec.json'), 'w'), ensure_ascii=False, indent=1)
    print('配置を作った: Characters/%s/layout/spec.json' % a.name)
    print('次: python Tools/assemble_preview.py --spec %s --standing %s --out %s  で確認画像と rough_layout.json。眉・口(仮置き)は目で見て直す。' % (rel('layout', 'spec.json'), st, rel('layout')))

def install(a):
    c = cdir(a.name); dst = os.path.join(ROOT, 'Assets', a.name)
    for d in ('Parts', 'Layout', 'LidWarp'): os.makedirs(os.path.join(dst, d), exist_ok=True)
    n = 0
    for pat in ('lid_parts/*.png', 'chunks/*.png', 'eye_layers/eye_open_*_white.png', 'eye_layers/eye_open_*_iris.png', 'eye_layers/eye_open_*_lowerlash.png'):
        for f in glob.glob(os.path.join(c, pat)): shutil.copy2(f, os.path.join(dst, 'Parts')); n += 1
    for f in glob.glob(os.path.join(c, 'lid_warp', '*.bytes')): shutil.copy2(f, os.path.join(dst, 'LidWarp')); n += 1
    st = os.path.join(c, 'source', 'standing_A.png')
    if os.path.exists(st): shutil.copy2(st, os.path.join(dst, 'Parts', 'reference_standing.png'))
    print('Assets/%s に %d 個を置いた。' % (a.name, n))
    print('まだ人/別手順: spec.json を作って assemble_preview.py で Parts の配置絵と rough_layout.json を作る(顔のパーツの位置は目視で確認)。')

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
    for n, f in (('init', init), ('status', status), ('eyes', eyes), ('faces', faces), ('cut', cut), ('chunks', chunks), ('spec', spec), ('install', install)):
        p = sp.add_parser(n); p.add_argument('name'); p.set_defaults(f=f)
        if n == 'init': p.add_argument('--display', default=None)
    a = ap.parse_args()
    if getattr(a, 'display', 'x') is None: a.display = a.name
    a.f(a)
