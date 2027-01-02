"""LD を、ほかの Unity プロジェクトへ1回で持っていく。

  python carry.py <別の Unity プロジェクト> [<キャラ> ... | 全部]     (ld/ の中で。Unity は閉じてから)
  python carry.py --look <Unity プロジェクト>                         何が入っていて、何が足りないかを見るだけ

入れる物: 動かす仕組み(スクリプト)・Unity のメニュー・絵の描き方(シェーダー)・姿勢とダンス・立体の腕の共通データ・言葉で足した動き・カメラの画面・口パクの部品、
それと選んだキャラ(部品の絵・骨・脚・立体の腕・顔の向き・組み立て済みの場面)。要るパッケージと、キーボードを読む設定も足す。
python ld.py install も、入れる先に仕組みが無いか古い時は、先にここを通る。キャラ名で分ける処理は無い。

- 前からあるファイルを書き替える時は、前の物を <プロジェクト>/LD_前のファイル/<日時>/ へ写してから替える。消す物は無い。
- 手で直した場面(.unity)は書き替えない。足りない部品は、Unity で「LD > 全部まとめて作る」→「足りない物を足す」で付く。
- 入れた物の一覧は Assets/OpenekoLD/ld_system.json。Unity では「LD > 入っている物を調べる」で見られる。"""
import glob
import json
import os
import re
import shutil
import sys
import time

LD = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(LD), 'unity_test')
# 名前・入れる場所(Assets からの道)・使う所の説明
SYSTEM = [('動かす仕組み', ['OpenekoLD/Scripts', 'Openeko/Scripts', 'Openeko/Sway', 'LDCombinedPreview.cs']), ('Unity のメニュー(LD)', ['Editor']), ('絵の描き方(シェーダー)', ['OpenekoLD/Shaders', 'OpenekoLD/Resources']),
          ('姿勢・表情・ダンス', ['OpenekoLD/Poses']), ('立体の腕と手の共通データ', ['OpenekoLD/Arm3D']), ('言葉で足した動き', ['StreamingAssets/LDMotions']), ('カメラの画面', ['StreamingAssets/LDCamera']), ('口パク(uLipSync)と試しの声', ['uLipSync', 'Openeko/TestAudio'])]
SKIP = ('Editor/LDCombinedBuild.cs', 'Editor/LDContourChecks.cs')      # 作る側の確かめ用。unity_test の中でしか動かない
LIP = 'uLipSync'
PACKAGES = {'com.unity.burst': '1.8.29', 'com.unity.timeline': '1.7.7', 'com.unity.ugui': '1.0.0', **{f'com.unity.modules.{m}': '1.0.0' for m in ('animation', 'audio', 'director', 'imageconversion', 'imgui', 'jsonserialize', 'particlesystem', 'physics', 'physics2d', 'ui')}}
TEXT = ('.cs', '.json', '.shader', '.cginc', '.meta', '.js', '.html', '.md', '.asset', '.asmdef', '.mat', '.unity', '.txt')
LINKS = ('.unity', '.mat', '.asset', '.prefab', '.asmdef')      # ほかのファイルを番号で指す物
STATE = 'OpenekoLD/ld_system.json'
CHAR = [('部品の絵', 'Layout/rough_layout.json'), ('骨(体の動き・ダンス)', 'Rig/rig.json'), ('1本ずつ分けた脚', 'Rig/legs/legs.json'), ('立体の腕と手(わき・肩の直しも込み)', 'Rig/arm3d/arm3d.json'), ('顔の向き(左右・上下)', 'Layout/ld_faceturn.json'), ('組み立てた場面', 'scene_camera.unity')]
NEED = {'立体の腕と手(わき・肩の直しも込み)': '腕を外した体の絵と、腕だけの絵(A01)が要る', '組み立てた場面': 'Unity でキャラのフォルダを選んで「LD > 全部まとめて作る」を押すとできる'}


def read(p):
    with open(p, 'rb') as f: b = f.read()
    return b.replace(b'\r\n', b'\n') if p.endswith(TEXT) else b


def listing(src=SRC):
    """仕組みのファイルの一覧 {名前: [Assets からの道]}"""
    out = {}; A = src + '/Assets'
    for name, tops in SYSTEM:
        got = []
        for t in tops:
            fs = [t] if os.path.isfile(f'{A}/{t}') else [os.path.relpath(f, A).replace('\\', '/') for f in glob.glob(f'{A}/{glob.escape(t)}/**/*', recursive=True) if os.path.isfile(f)]
            got += [f for f in fs if f not in SKIP and f.removesuffix('.meta') not in SKIP]; up = t      # 上のフォルダの .meta も。無いと Unity が別の番号を振る
            while up:
                if os.path.exists(f'{A}/{up}.meta'): got.append(up + '.meta')
                up = os.path.dirname(up)
        out[name] = sorted(set(got))
    return out


def guid(b):
    m = re.search(rb'^guid: ([0-9a-f]{32})', b, re.M); return m.group(1) if m else None


def guids(project):
    out = {}
    for m in glob.glob(f'{glob.escape(project)}/Assets/**/*.meta', recursive=True):
        g = re.search(r'^guid: (\w{32})', open(m, encoding='utf-8', errors='ignore').read(300), re.M)
        if g: out[g.group(1)] = os.path.relpath(m[:-5], project + '/Assets').replace('\\', '/')
    return out


def refs(path):
    """場面や設定のファイルが名指ししている番号"""
    return set(re.findall(r'guid: (\w{32})', open(path, encoding='utf-8', errors='ignore').read())) if path.endswith(('.unity', '.mat', '.asset', '.prefab')) else set()


class Carry:
    def __init__(self, project, src=SRC, say=print):
        self.p, self.s, self.say = os.path.abspath(project), os.path.abspath(src), say; self.rows, self.old = [], f'{self.p}/LD_前のファイル/' + time.strftime('%Y%m%d_%H%M%S'); self.kept = self.new = 0; self.map = {}
        if not os.path.isdir(self.p + '/Assets'): raise SystemExit(f'Unity のプロジェクトではない(Assets が無い): {self.p}')

    def row(self, name, ok, note=''): self.rows.append(dict(name=name, ok=int(ok), note=note))

    def put(self, rel, keep=False):
        """1つ写す。前の物があって中身が違う時は、よけてから替える。keep: 前の物があれば触らない"""
        b = f'{self.p}/Assets/{rel}'; new = self.want(rel)
        if os.path.exists(b):
            if keep or new == read(b): return False
            if rel.endswith('.meta') and guid(new) != guid(read(b)): return False      # Unity の番号は、先にある方を生かす(その番号でつながっている場面が切れないように)
            os.makedirs(os.path.dirname(f'{self.old}/Assets/{rel}'), exist_ok=True); shutil.copy2(b, f'{self.old}/Assets/{rel}'); self.kept += 1
        os.makedirs(os.path.dirname(b), exist_ok=True)
        with open(b, 'wb') as f: f.write(new)
        self.new += 1; return True

    def want(self, rel):
        """入れる中身。入れる先で番号が違う物は、場面や材質の中の番号を、先の番号に読み替える"""
        b = read(f'{self.s}/Assets/{rel}')
        if self.map and rel.endswith(LINKS): b = re.sub(rb'(guid: |GUID:)([0-9a-f]{32})', lambda m: m.group(1) + self.map.get(m.group(2), m.group(2)), b)
        return b

    def puts(self, files, keep=()):
        """番号の札(.meta)を先に置き、先の番号を調べてから、中身を入れる"""
        for f in files:
            if f.endswith('.meta'): self.put(f)
        self.numbers(files); [self.put(f, f.endswith(keep) if keep else False) for f in files if not f.endswith('.meta')]

    def numbers(self, files):
        for f in files:
            b = f'{self.p}/Assets/{f}'
            if f.endswith('.meta') and os.path.exists(b):
                x, y = guid(read(f'{self.s}/Assets/{f}')), guid(read(b))
                if x and y and x != y: self.map[x] = y

    def doubles(self, files):
        """同じ名前の仕組みが、別の場所にもう入っていないか(2つあると Unity が止まる)"""
        want = {os.path.basename(f): f for f in files if f.endswith('.cs')}; out = []
        for f in glob.glob(f'{glob.escape(self.p)}/Assets/**/*.cs', recursive=True):
            r = os.path.relpath(f, self.p + '/Assets').replace('\\', '/'); w = want.get(os.path.basename(r))
            if w and r != w: out.append(r)
        return out

    def lip_elsewhere(self):
        man = self.manifest()
        if man and any('ulipsync' in k.lower() for k in man['dependencies']): return 'パッケージとして入っている'
        for f in glob.glob(f'{glob.escape(self.p)}/Assets/**/uLipSync.Runtime.asmdef', recursive=True):
            r = os.path.relpath(f, self.p + '/Assets').replace('\\', '/')
            if not r.startswith(LIP + '/'): return os.path.dirname(r) + ' に入っている'
        return ''

    def manifest(self):
        f = self.p + '/Packages/manifest.json'
        try: j = json.loads(open(f, encoding='utf-8-sig').read()); j.setdefault('dependencies', {}); return j
        except Exception: return None

    def version(self):
        try: return re.search(r'm_EditorVersion: (\S+)', open(self.p + '/ProjectSettings/ProjectVersion.txt', encoding='utf-8').read()).group(1)
        except Exception: return ''

    def system(self):
        L = listing(self.s); lip = self.lip_elsewhere()
        if lip: L['口パク(uLipSync)と試しの声'] = [f for f in L['口パク(uLipSync)と試しの声'] if not f.startswith(LIP + '/') and f != LIP + '.meta']
        every = [f for v in L.values() for f in v]; d = self.doubles(every)
        if d: raise SystemExit('同じ名前の仕組みが、別の場所にもう入っています。2つあると Unity が止まるので、まだ何も入れていません。下を消すか、Assets の外へ移してから、もう一度押してください:\n' + '\n'.join('  Assets/' + x for x in d[:12]) + (f'\n  ほか {len(d) - 12} 個' if len(d) > 12 else ''))
        try: before = [f for v in json.load(open(f'{self.p}/Assets/{STATE}', encoding='utf-8'))['files'].values() for f in v]
        except Exception: before = []
        self.puts(every)
        for f in sorted(set(before) - set(every)):      # 新しい LD で無くなったファイルは、残すと二重になるのでよける
            x = f'{self.p}/Assets/{f}'
            if os.path.exists(x) and not (lip and f.startswith(LIP)): os.makedirs(os.path.dirname(f'{self.old}/Assets/{f}'), exist_ok=True); shutil.move(x, f'{self.old}/Assets/{f}'); self.kept += 1
        os.makedirs(f'{self.p}/Assets/OpenekoLD', exist_ok=True); json.dump(dict(schema=1, files=L), open(f'{self.p}/Assets/{STATE}', 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)
        self.packages(); self.keys()

    def packages(self):
        j = self.manifest()
        if j is None: return
        new = int((re.match(r'\d+', self.version()) or ['0'])[0]) in range(6000, 7000); add = {k: '2.0.0' if new and k == 'com.unity.ugui' else v for k, v in PACKAGES.items() if k not in j['dependencies']}
        if not add: return
        f = self.p + '/Packages/manifest.json'; os.makedirs(self.old + '/Packages', exist_ok=True); shutil.copy2(f, self.old + '/Packages/manifest.json'); self.kept += 1
        j['dependencies'].update(add); open(f, 'w', encoding='utf-8', newline='\n').write(json.dumps(j, ensure_ascii=False, indent=2) + '\n'); self.added = sorted(add)

    def keys(self):
        """新しい入力の仕組みだけのプロジェクトでは、LD のキーとマウスが読めずに止まる。両方読める設定(Both)へ"""
        f = self.p + '/ProjectSettings/ProjectSettings.asset'
        try: t = open(f, encoding='utf-8', newline='').read()
        except Exception: return
        if re.search(r'activeInputHandler: 1\b', t):
            os.makedirs(self.old + '/ProjectSettings', exist_ok=True); shutil.copy2(f, self.old + '/ProjectSettings/ProjectSettings.asset'); self.kept += 1
            open(f, 'w', encoding='utf-8', newline='').write(re.sub(r'activeInputHandler: 1\b', 'activeInputHandler: 2', t)); self.both = True

    def char(self, name):
        a = f'{self.s}/Assets/LD/{name}'
        if not os.path.exists(a + '/Layout/rough_layout.json'): raise SystemExit(f'キャラが見つかりません: {name}(ある物: ' + '・'.join(chars(self.s)) + ')')
        for m in ('LD.meta', f'LD/{name}.meta'):
            if os.path.exists(f'{self.s}/Assets/{m}'): self.put(m, True)
        self.puts([os.path.relpath(f, self.s + '/Assets').replace('\\', '/') for f in sorted(glob.glob(glob.escape(a) + '/**/*', recursive=True)) if os.path.isfile(f)], ('.unity',))
        # 場面が名指ししている物で、まだ無い物があれば、それも持っていく
        lip = self.lip_elsewhere(); here = {g: f for g, f in guids(self.s).items() if not (lip and f.startswith(LIP + '/'))}; there = guids(self.p); todo = [f'{self.s}/Assets/LD/{name}/{x}' for x in os.listdir(a) if x.endswith('.unity')]; seen = set()
        while todo:
            f = todo.pop()
            for g in refs(f) - seen:
                seen.add(g)
                if g in here:
                    src = f'{self.s}/Assets/{here[g]}'
                    if g not in there and g.encode() not in self.map and os.path.isfile(src) and here[g] not in SKIP: self.put(here[g]); self.put(here[g] + '.meta')
                    if os.path.isfile(src): todo.append(src)

    # ---------------------------------------------------------------- 入った物・足りない物
    def look(self):
        """→ 仕組みの一覧, {キャラ: 一覧}。入れた後も、見るだけの時も、実際のファイルを見て書く"""
        self.rows = []; A = self.p + '/Assets'; lip = self.lip_elsewhere(); L = listing(self.s); self.numbers([f for v in L.values() for f in v])
        for name, files in L.items():
            if lip: files = [f for f in files if not f.startswith(LIP)]
            files = [f for f in files if not f.endswith('.meta')]; gone = [f for f in files if not os.path.exists(f'{A}/{f}')]; old = [f for f in files if f not in gone and read(f'{A}/{f}') != self.want(f)]
            self.row(name, not gone and not old, (f'{len(files)}個' + (f'(口パクの部品は、{lip}物を使う)' if lip and '口パク' in name else '')) if not gone and not old else '・'.join(([f'{len(gone)}個 無い(例: {os.path.basename(gone[0])})'] if gone else []) + ([f'{len(old)}個 中身が違う(例: {os.path.basename(old[0])})。古いか、手で直した物' ] if old else [])))
        j = self.manifest(); lack = [k for k in PACKAGES if j is not None and k not in j['dependencies']]; self.row('要るパッケージ', j is not None and not lack, '' if j is not None and not lack else '足りない: ' + '・'.join(lack) if j is not None else 'Packages/manifest.json が読めない')
        v = self.version(); major = int((re.match(r'\d+', v) or ['0'])[0]); note = '' if v.startswith('2022.3') else f'{v or "版が分からない"}。LD を作っているのは 2022.3.62f3 で、ほかの版では確かめていない'; self.row('Unity の版', major >= 2022, note)
        try: t = open(self.p + '/ProjectSettings/ProjectSettings.asset', encoding='utf-8').read()
        except Exception: t = ''
        h = re.search(r'activeInputHandler: (\d)', t); self.row('キーボードとマウスの読み方', h and h.group(1) != '1', '' if h and h.group(1) != '1' else 'Edit > Project Settings > Player > Active Input Handling を Both にする')
        try: rp = re.search(r'm_CustomRenderPipeline: \{fileID: (-?\d+)', open(self.p + '/ProjectSettings/GraphicsSettings.asset', encoding='utf-8').read())
        except Exception: rp = None
        urp = (rp and rp.group(1) != '0') or (j is not None and any('render-pipelines' in k for k in j['dependencies'])); self.row('描き方の設定', not urp, '' if not urp else 'URP か HDRP のプロジェクト。立体の腕は線や塗りが欠ける見込みで、まだ対応していない。「Built-in」の 2D か 3D で使う')
        out = {}; here = guids(self.p)
        for c in chars(self.p):
            d = f'{A}/LD/{c}'; out[c] = rows = []
            for n, f in CHAR: ok = os.path.exists(f'{d}/{f}'); rows.append(dict(name=n, ok=int(ok), note='' if ok else self.why(d, n)))
            broken = {g for s in glob.glob(glob.escape(d) + '/*.unity') for g in refs(s) if g not in here and not g.startswith('0000000000000000')}
            if broken and not lip: rows[-1].update(ok=0, note=f'場面がつながっている先が {len(broken)} 個見つからない。もう一度入れ直す')
        return self.rows, out

    def why(self, d, n):
        try: return next(i['note'] for i in json.load(open(d + '/Layout/ld_install.json', encoding='utf-8'))['items'] if not i['ok'] and i['name'] == n)
        except Exception: return NEED.get(n, 'LD の画面で「作る」→「Unity に入れる」を押すとできる')

    def report(self):
        rows, cs = self.look(); mark = lambda r: f'  {"○" if r["ok"] else "×"} {r["name"]}' + (f': {r["note"]}' if r['note'] else '')
        self.say('LD の仕組み'); [self.say(mark(r)) for r in rows]
        for c, rs in cs.items(): self.say(c); [self.say(mark(r)) for r in rs]
        return all(r['ok'] for r in rows)


def chars(project): return sorted(os.path.basename(os.path.dirname(os.path.dirname(f))) for f in glob.glob(glob.escape(project) + '/Assets/LD/*/Layout/rough_layout.json'))


def same(project): return os.path.exists(project) and os.path.samefile(project, SRC)


def system(project, say=print):
    """仕組みだけを入れる(ld.py install が使う)。unity_test そのものなら何もしない"""
    if same(project): return None
    c = Carry(project, say=say); c.system(); say('LD の仕組みも入れました。' + tail(c) if c.new or c.kept else 'LD の仕組みは、もう全部入っています。'); return c


def tail(c):
    s = f'新しく入れた・替えた物 {c.new} 個。'
    if getattr(c, 'added', None): s += '足したパッケージ: ' + '・'.join(c.added) + '。'
    if getattr(c, 'both', False): s += 'キーボードとマウスの読み方を Both にした。'
    return s + (f'替える前の {c.kept} 個は {c.old} に写してある。' if c.kept else '')


def main(a):
    if not a or a[0] in ('-h', '--help'): raise SystemExit(__doc__)
    if a[0] == '--look': return 0 if Carry(a[1]).report() else 1
    if same(a[0]): raise SystemExit('持っていく元(unity_test)と同じ所です。別の Unity プロジェクトを指定してください。')
    c = Carry(a[0]); names = a[1:]; names = chars(c.s) if names == ['全部'] else names
    for n in names:
        if n not in chars(c.s): raise SystemExit(f'キャラが見つかりません: {n}(ある物: ' + '・'.join(chars(c.s)) + ')')
    if os.path.exists(c.p + '/Temp/UnityLockfile'): raise SystemExit('この Unity プロジェクトが開いています。Unity を閉じてから、もう一度押してください。')
    c.system(); [c.char(n) for n in names]; print('持っていきました: ' + c.p + '\n' + tail(c) + '\n'); c.report()
    print('\n次に: Unity で開き、Assets/LD/<キャラ>/scene_camera を再生する。自分の場面に置く時は、その場面を開き、キャラのフォルダを選んで「LD > 今の場面にキャラを置く」。'); return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
