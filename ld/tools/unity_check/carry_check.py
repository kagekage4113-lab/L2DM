"""carry.py の確かめ(Unity は使わない)。
  python carry_check.py blank <作る所>     空の Unity プロジェクト(2D の標準の中身だけ)を作る
  python carry_check.py all <作業フォルダ>  いろいろな形のプロジェクトへ持っていって、抜け・二重・消してしまう物が無いかを見る"""
import glob
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
import carry  # noqa: E402

bad = 0


def ok(what, yes, more=''):
    global bad; bad += not yes; print(f'   {what}' + (f': {more}' if more else '') + ('  合格' if yes else '  不合格'))


def write(p, t): os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w', encoding='utf-8', newline='\n').write(t)


def blank(d, keys=0, deps=None, unity='2022.3.62f3', pipe='{fileID: 0}'):
    os.makedirs(d + '/Assets/Scenes', exist_ok=True); write(d + '/ProjectSettings/ProjectVersion.txt', f'm_EditorVersion: {unity}\n'); write(d + '/ProjectSettings/GraphicsSettings.asset', f'GraphicsSettings:\n  m_CustomRenderPipeline: {pipe}\n')
    write(d + '/ProjectSettings/ProjectSettings.asset', f'PlayerSettings:\n  activeInputHandler: {keys}\n'); write(d + '/Packages/manifest.json', json.dumps(dict(dependencies={'com.unity.feature.2d': '2.0.1', 'com.unity.ugui': '1.0.0', 'com.unity.modules.audio': '1.0.0', **(deps or {})}), indent=2)); return d


def go(d, *names):
    c = carry.Carry(d, say=lambda *a: None); c.system(); [c.char(n) for n in names]; return c


def closed(d):
    """場面・材質・asmdef が名指ししている番号が、全部そのプロジェクトの中にあるか。→ 無い番号(Unity とパッケージの物は除く)"""
    here = set(carry.guids(d)); known = set(carry.guids(carry.SRC)); return {(os.path.basename(f), g) for f in glob.glob(d + '/Assets/**/*', recursive=True) if f.endswith(('.unity', '.mat', '.asset')) for g in carry.refs(f) if g not in here and (g in known or not g.startswith('0000000000000000'))}


def types(d):
    """持っていかない仕組みの名前を、持っていった仕組みが使っていないか"""
    A = carry.SRC + '/Assets/'; word = r'\b(?:class|struct|enum|interface)\s+(\w+)'; text = lambda f: re.sub(r'//[^\n]*|"(?:\\.|[^"\\\n])*"', '', open(f, encoding='utf-8-sig', errors='ignore').read())
    both = [(os.path.relpath(f, A).replace('\\', '/'), f) for f in glob.glob(A + '**/*.cs', recursive=True)]; inside = {r for r, f in both if os.path.exists(f'{d}/Assets/{r}')}
    have = {n for r, f in both if r in inside for n in re.findall(word, text(f))}; out = {n: r for r, f in both if r not in inside for n in re.findall(word, text(f)) if n not in have}; used = {(n, r) for r, f in both if r in inside for n in set(re.findall(r'\w+', text(f))) & set(out)}; return len(inside), used


def main(w):
    shutil.rmtree(w, ignore_errors=True); every = carry.chars(carry.SRC)
    d = blank(w + '/a', keys=1); c = go(d, *every); rows, cs = c.look(); ok('空のプロジェクトへ全員', all(r['ok'] for r in rows) and sorted(cs) == every, f'{len(every)}体・{c.new}個' + '／'.join(r['name'] + ' ' + r['note'] for r in rows if not r['ok']))
    gone = closed(d); ok('場面が名指ししている物が全部ある', not gone, '' if not gone else str(sorted(gone)[:5])); n, used = types(d); ok('仕組みが使う型が全部ある', not used, f'スクリプト {n}個 {sorted(used)[:4] or ""}')
    find = {m for f in glob.glob(d + '/Assets/**/*.cs', recursive=True) for m in re.findall(r'Shader\.Find\("(LD/[^"]+)"', open(f, encoding='utf-8-sig').read())}; names = {re.search(r'Shader "([^"]+)"', open(f, encoding='utf-8-sig').read()).group(1): re.search(r'guid: (\w+)', open(f + '.meta').read()).group(1) for f in glob.glob(d + '/Assets/OpenekoLD/Shaders/*.shader')}; always = {g for f in glob.glob(d + '/Assets/OpenekoLD/Resources/LDShaders/*.mat') for g in carry.refs(f)}
    ok('名前で探すシェーダーがあり、アプリにした時にも入る', find <= set(names) and set(names.values()) <= always, f'{len(names)}個')
    full = [x for x in every if all(r['ok'] for r in cs[x])]; print('   全部そろうキャラ: ' + '・'.join(full)); [print(f'   {x}: 無い物 ' + '・'.join(r['name'] for r in cs[x] if not r['ok'])) for x in every if x not in full]
    c = go(d, *every); ok('もう一度入れても、何も変わらない', c.new == 0 and c.kept == 0, f'{c.new}個')
    f = d + '/Assets/LD/Marisa/scene_camera.unity'; write(f, open(f, encoding='utf-8').read() + '# 手で直した\n'); g = d + '/Assets/OpenekoLD/Scripts/LDEyes.cs'; write(g, '// 手で直した\n'); write(d + '/Assets/StreamingAssets/LDMotions/自分の動き.json', '{}'); c = go(d, 'Marisa')
    old = glob.glob(d + '/LD_前のファイル/*/Assets/OpenekoLD/Scripts/LDEyes.cs'); ok('手で直した場面と、自分で足した動きは残る', '手で直した' in open(f, encoding='utf-8').read() and os.path.exists(d + '/Assets/StreamingAssets/LDMotions/自分の動き.json')); ok('直したスクリプトは、前の物を写してから替える', len(old) == 1 and '手で直した' in open(old[0], encoding='utf-8').read() and len(open(g, encoding='utf-8').read()) > 1000)
    os.remove(d + '/Assets/OpenekoLD/Arm3D/ld_arm3d.json'); rows, _ = carry.Carry(d).look(); r = next(x for x in rows if '立体の腕' in x['name']); ok('1つ消えると、一覧で分かる', not r['ok'] and 'ld_arm3d.json' in r['note'], r['note'])
    d = blank(w + '/b'); write(d + '/Assets/MyGame/LDFace.cs', 'class X {}')
    try: go(d); ok('同じ仕組みが別の場所にある時は、何も入れずに言う', False)
    except SystemExit as e: ok('同じ仕組みが別の場所にある時は、何も入れずに言う', 'MyGame/LDFace.cs' in str(e) and not os.path.exists(d + '/Assets/OpenekoLD'))
    d = blank(w + '/c', deps={'com.hecomi.ulipsync': '3.1.0'}); go(d, 'Sanae'); ok('uLipSync がもうある時は、二重に入れない', not os.path.exists(d + '/Assets/uLipSync'))
    d = blank(w + '/d'); c = go(d); m = d + '/Assets/OpenekoLD/Scripts/LDFace.cs.meta'; t = open(m).read(); mine = 'a' * 32; write(m, re.sub(r'guid: \w+', 'guid: ' + mine, t)); go(d, 'Sanae'); s = open(d + '/Assets/LD/Sanae/scene_camera.unity', encoding='utf-8').read(); ok('番号の違う写しがもうある時も、場面がつながる', mine in open(m).read() and mine in s and not closed(d))
    d = blank(w + '/e', pipe='{fileID: 11400000, guid: abc}', unity='6000.0.30f1'); go(d); rows, _ = carry.Carry(d).look(); n = {r['name']: r for r in rows}; ok('URP と、違う版の Unity は、そう言う', not n['描き方の設定']['ok'] and '6000' in n['Unity の版']['note'])
    return 1 if bad else 0


if __name__ == '__main__':
    if sys.argv[1] == 'blank': blank(sys.argv[2], keys=1)
    else: sys.exit(main(os.path.abspath(sys.argv[2])))
