#!/usr/bin/env python3
"""言葉で足した動き(unity_test/Assets/StreamingAssets/LDMotions の中のファイル)の点検と、Unity なしの下見。

  python ld/motion.py                     全部を点検する
  python ld/motion.py うなずく            1つだけ点検する(ファイルの名前でも、別の呼び名でもよい)
  python ld/motion.py --draw うなずく     点検して、こまの絵を作る(tmp_motion/うなずく.png。pillow が要る)
  python ld/motion.py --list              呼べる名前の一覧

「OK」で終われば合格(終了コード 0)。「NG」は直す所、「注意」は直した方がよい所。
点検は Unity の側(LDWordMotion.cs)の計算を呼ばずに、別に書いてある。両方で見るので、片方の間違いに気づける。
書き方: docs/使い方/動きの書き方_AIに渡す.md

独立した点検を置く考え方と、点検の中身(時刻の並び・範囲・始めと終わり・くり返しのつなぎ目・点の間のふくらみ)は、次のプログラムの tools/validate_motions.py を参考に、LD 用に書き直した物。
  live2d-add-motion-sample-web-ui  Copyright (c) 2026 Yuki Shindo  MIT License
  全文: unity_test/Assets/StreamingAssets/LDCamera/web/LICENSE
"""
import glob, json, math, os, re, sys, unicodedata
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = ROOT + '/unity_test/Assets/StreamingAssets/LDMotions'
RECORDINGS = ROOT + '/unity_test/Assets/StreamingAssets/LDRecordings'
POSES = ROOT + '/unity_test/Assets/OpenekoLD/Poses/ld_poses.json'
FACE = ROOT + '/unity_test/Assets/OpenekoLD/Scripts/LDFace.cs'

# 数字の名前: (説明, 力の抜けた値, 下限, 上限, 1秒にこれより速いと NG, 遅れて動き出す秒数)
CH = {
    'angleX': ('顔の左右(度、画面の右がプラス)', 0, -28, 28, 220, .07),
    'angleY': ('顔の上下(度、上がプラス)', 0, -22, 14, 170, .07),
    'angleZ': ('首のかしげ(度、画面の左へ傾くのがプラス)', 0, -18, 18, 130, .11),
    'bodyY': ('肩の上がり下がり(上がプラス、10 でいっぱい)', 0, -12, 12, 140, .14),
    'bodyZ': ('体の傾き(度、画面の左がプラス)', 0, -8, 8, 50, .2),
    'eyeL': ('画面の左の目の開き(0 閉じ・1 ふつう・1.25 見開き)', 1, 0, 1.25, None, .03),
    'eyeR': ('画面の右の目の開き(0 閉じ・1 ふつう・1.25 見開き)', 1, 0, 1.25, None, .03),
    'gazeX': ('視線の左右(-1〜1、画面の右がプラス)', 0, -1, 1, None, 0),
    'gazeY': ('視線の上下(-1〜1、上がプラス)', 0, -1, 1, None, 0),
    'mouthOpen': ('口の開き(0〜1)', 0, 0, 1, None, .04),
    'mouthForm': ('口の形(-1 すぼめる・1 横に引いて笑う)', 0, -1, 1, None, .04),
    'browY': ('眉の上げ下げ(-1〜1)', 0, -1, 1, None, .02),
    'eyeSmile': ('笑った下まぶた(0〜1)', 0, 0, 1, None, .03),
}
FIELDS = {'version': int, 'name': str, 'keys': list, 'about': str, 'loop': bool, 'idle': bool, 'duration': float, 'fadeIn': float, 'fadeOut': float, 'stagger': float, 'pose': str,
          'expression': str, 'expressionStrength': float, 'expressionFrom': float, 'expressionTo': float, 'blush': float, 'hops': int, 'hopHeight': float, 'hopAt': float, 'lines': list}
HEAD, BODY = ('angleX', 'angleY', 'angleZ'), ('bodyY', 'bodyZ')
low = lambda s: unicodedata.normalize('NFC', str(s)).strip().lower()
num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def slopes(t, v, loop):
    """点ごとの傾き(単調な3次の線)。山・谷・止まっている所は 0"""
    n = len(t); h = [b - a for a, b in zip(t, t[1:])]; d = [(b - a) / k for a, b, k in zip(v, v[1:], h)]

    def mid(ha, da, hb, db):
        if da * db <= 0: return 0.0
        a, b = 2 * hb + ha, hb + 2 * ha; return (a + b) / (a / da + b / db)
    m = [0.0] * n
    for i in range(1, n - 1): m[i] = mid(h[i - 1], d[i - 1], h[i], d[i])
    if loop and n > 1: m[0] = m[-1] = mid(h[-1], d[-1], h[0], d[0])
    return m


class Line:
    def __init__(self, t, v, loop): self.t, self.v, self.m = t, v, slopes(t, v, loop)

    def at(self, s):
        t, v, m = self.t, self.v, self.m
        if s <= t[0]: return v[0]
        if s >= t[-1]: return v[-1]
        i = next(k for k in range(1, len(t)) if t[k] >= s); h = t[i] - t[i - 1]; u = (s - t[i - 1]) / h; w = 1 - u
        return v[i - 1] * (1 + 2 * u) * w * w + v[i] * u * u * (3 - 2 * u) + h * u * w * (m[i - 1] * w - m[i] * u)


def sample(d, time, more=1.0):
    """始めてから time 秒の値(出入りの弱め方も入れた、画面に出る物)"""
    late, loop = d.get('stagger', 1) * more, d.get('loop', False); used = [l['id'] for l in d['lines']]; total = d['duration'] + (0 if loop else late * max(CH[i][5] for i in used)); out = {k: c[1] for k, c in CH.items()}
    for l in d['lines']:
        s = time - CH[l['id']][5] * late; x = Line(l['t'], l['v'], loop).at(s % d['duration'] if loop else s); out[l['id']] = x
    a, b = d.get('fadeIn', .12), d.get('fadeOut', .3); w = min(1, time / a) if a > 0 else 1
    if not loop and b > 0: w = min(w, max(0, (total - time) / b))
    w = w * w * (3 - 2 * w); return {k: CH[k][1] + (x - CH[k][1]) * w for k, x in out.items()}


def expressions():
    """LDFace の表情の名前(日本語と英語)"""
    try: text = open(FACE, encoding='utf-8-sig').read()
    except OSError: return None
    body = re.search(r'public enum Expression\s*\{(.*?)\n\s*\}', text, re.S)
    return {low(x) for pair in re.findall(r'\[InspectorName\("([^"]+)"\)\]\s*(\w+)', body.group(1)) for x in pair} if body else None


def poses():
    try: return json.load(open(POSES, encoding='utf-8-sig'))['poses']
    except (OSError, ValueError, KeyError): return None


def load(path):
    def once(pairs):
        seen = {}
        for k, x in pairs:
            if k in seen: raise ValueError(f'「{k}」が2回書いてあります')
            seen[k] = x
        return seen
    return json.load(open(path, encoding='utf-8-sig'), object_pairs_hook=once)


def check(path, d, taken, pose_list, faces):
    """(NG の一覧, 注意の一覧)。taken: ほかで使っている呼び名 {名前: どこ}"""
    ng, warn = [], []
    if not isinstance(d, dict): return ['全体が { } になっていません'], []
    for k, x in d.items():
        if k not in FIELDS: ng.append(f'「{k}」という項目はありません。使える項目: {"、".join(FIELDS)}'); continue
        want = FIELDS[k]; ok = num(x) if want is float else isinstance(x, int) and not isinstance(x, bool) if want is int else isinstance(x, want)
        if not ok: ng.append(f'{k} の書き方が違います({ {float: "数字", int: "整数", str: "文字", bool: "true か false", list: "[ ] の並び"}[want] }にします)')
    if ng: return ng, warn
    if d.get('version') != 1: ng.append('"version": 1 を入れます')
    name = d.get('name', ''); file = os.path.splitext(os.path.basename(path))[0]
    if not name.strip(): ng.append('name(名前)がありません')
    elif low(name) != low(file): ng.append(f'ファイルの名前「{file}」と name「{name}」をそろえます')
    if re.search(r'[\\/:*?"<>|]', name) or len(name) > 40: ng.append('name に使えない字があるか、40字より長いです')
    if not d.get('about', '').strip(): warn.append('about(どんな動きか)を書いておくと、後で AI が選びやすくなります')
    names = [name] + d.get('keys', [])
    if not all(isinstance(k, str) and k.strip() for k in names): ng.append('keys(別の呼び名)は、空でない文字の並びにします')
    else:
        for k in names:
            if low(k) in taken: ng.append(f'「{k}」は {taken[low(k)]} で使っています。ほかの名前にします')
        if len({low(k) for k in names}) != len(names): ng.append('keys に、同じ名前が2回あります')
    T, loop = d.get('duration', 0), d.get('loop', False)
    if not num(T) or not .3 <= T <= 60: ng.append('duration(長さ)は 0.3〜60 秒にします'); return ng, warn
    for k, a, b in (('fadeIn', 0, 2), ('fadeOut', 0, 2), ('stagger', 0, 2), ('expressionStrength', 0, 1), ('blush', 0, 1), ('hops', 0, 8), ('hopHeight', 0, 2), ('hopAt', 0, T), ('expressionFrom', 0, T), ('expressionTo', 0, T)):
        if k in d and not a <= d[k] <= b: ng.append(f'{k} は {a:g}〜{b:g} にします(今は {d[k]:g})')
    if d.get('expressionTo') and d['expressionTo'] <= d.get('expressionFrom', 0): ng.append('expressionTo は expressionFrom より後にします')
    if d.get('pose') and pose_list is not None and not any(low(d['pose']) in [low(p['name'])] + [low(k) for k in p.get('keys', [])] for p in pose_list): ng.append(f'姿勢「{d["pose"]}」はありません。使える姿勢: {"、".join(p["name"] for p in pose_list)}')
    if d.get('expression') and faces is not None and low(d['expression']) not in faces: ng.append(f'表情「{d["expression"]}」はありません。使える表情は docs/使い方/動きの書き方_AIに渡す.md にあります')
    if d.get('idle') and loop: ng.append('くり返す動きは、idle(何もしていない時に自分からする動き)にできません')
    if d.get('idle') and (d.get('pose') or d.get('expression')): warn.append('idle の動きに姿勢か表情があります。呼んでいないのに、腕や気持ちが急に出て見えます')
    if loop and d.get('hops'): warn.append('くり返す動きの hops は、始めの1回だけ跳ねます')
    lines = d.get('lines', []); seen = {}
    if not lines: ng.append('lines(動き)が空です'); return ng, warn
    for l in lines:
        if not isinstance(l, dict) or set(l) - {'id', 't', 'v'} or not isinstance(l.get('id'), str): ng.append('lines の1つずつは {"id": 名前, "t": [時刻], "v": [値]} にします'); continue
        i, t, v = l['id'], l.get('t'), l.get('v')
        if i not in CH: ng.append(f'「{i}」という数字はありません。使える名前: {"、".join(CH)}'); continue
        if i in seen: ng.append(f'{i} が2回あります。1つにまとめます'); continue
        if not isinstance(t, list) or not isinstance(v, list) or not all(map(num, t)) or not all(map(num, v)): ng.append(f'{i}: t と v は、数字の並びにします'); continue
        if len(t) != len(v): ng.append(f'{i}: t が {len(t)} 個、v が {len(v)} 個です。同じ数にします'); continue
        if len(t) < 2: ng.append(f'{i}: 点は2つ以上要ります'); continue
        late = [b for a, b in zip(t, t[1:]) if b <= a]
        if late: ng.append(f'{i}: 時刻は、前から後ろへ並べます({late[0]:g} 秒の所)'); continue
        if abs(t[0]) > 1e-6 or abs(t[-1] - T) > 1e-4: ng.append(f'{i}: 最初の時刻は 0、最後は duration と同じ {T:g} にします(今は {t[0]:g} と {t[-1]:g})')
        what, rest, lo, hi, fast, _ = CH[i]; seen[i] = (t, v); line = Line(t, v, loop)
        over = [x for x in v if not lo - 1e-6 <= x <= hi + 1e-6]
        if over: ng.append(f'{i}: {over[0]:g} は大きすぎます。{lo:g}〜{hi:g} にします({what})')
        if loop and abs(v[0] - v[-1]) > 1e-6: ng.append(f'{i}: くり返す動きは、始めと終わりの値を同じにします(今は {v[0]:g} と {v[-1]:g})')
        if not loop and (abs(v[0] - rest) > 1e-6 or abs(v[-1] - rest) > 1e-6): ng.append(f'{i}: 1回だけの動きは、{rest:g} で始めて {rest:g} で終えます(今は {v[0]:g} と {v[-1]:g})')
        n = max(2, int(T * 120)); xs = [line.at(T * k / n) for k in range(n + 1)]
        if max(xs) > max(v) + 1e-6 or min(xs) < min(v) - 1e-6: ng.append(f'{i}: 点の間で、点の値からはみ出します')
        if fast:
            top, at = max((abs(b - a) * n / T, k * T / n) for k, (a, b) in enumerate(zip(xs, xs[1:])))
            if top > fast: ng.append(f'{i}: {at:.2f} 秒のあたりが速すぎます(1秒に {top:.0f}。{fast} まで)。時間をあけるか、小さくします')
        near = [b for a, b in zip(t, t[1:]) if b - a < .05]
        if near and i not in ('eyeL', 'eyeR'): warn.append(f'{i}: {near[0]:g} 秒の所は、前の点と 0.05 秒もあいていません')
        if all(abs(x - rest) < 1e-6 for x in v): warn.append(f'{i}: ずっと {rest:g} のままなので、書かなくてよいです')
    if ng: return ng, warn
    heads = [i for i in HEAD if i in seen and max(abs(x) for x in seen[i][1]) > 3]
    if heads and not any(i in seen for i in BODY): warn.append('頭だけが動いて、体が止まったままです。bodyZ(体の傾き)か bodyY(肩)も少し動かすと、人形に見えにくくなります')
    if heads and not any(i in seen for i in ('gazeX', 'gazeY', 'eyeL', 'eyeR')) and not d.get('expression'): warn.append('目が動いていません。視線かまぶたも少し動かすと、生きて見えます')
    if d.get('stagger', 1) < .3 and heads: warn.append('stagger が小さいので、目・頭・体が同時に動いて見えます')
    if 'mouthOpen' in seen and loop: warn.append('くり返す動きに mouthOpen があります。声を出していない間も口が動きます')
    for i in heads:
        t, v = seen[i]; flat = [(a, b) for a, b, x, y in zip(t, t[1:], v, v[1:]) if abs(x - y) < 1e-6 and abs(x) > 3 and b - a > 1.6]
        if flat: warn.append(f'{i}: {flat[0][0]:g}〜{flat[0][1]:g} 秒の間、ぴたりと止まっています。1〜2度だけ動かすと、固まって見えません')
    return ng, warn


# ---------------------------------------------------------------- 下見の絵
def draw(d, out):
    """丸い顔で、こまの絵と動きの線を1枚に描く。キャラの絵ではなく、向きと順番を見るための物"""
    from PIL import Image, ImageDraw, ImageFont
    font = None
    for p in ('C:/Windows/Fonts/meiryo.ttc', 'C:/Windows/Fonts/YuGothM.ttc', '/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc', '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc'):
        if os.path.exists(p): font = ImageFont.truetype(p, 15); break
    loop, T = d.get('loop', False), d['duration']; total = T if loop else T + d.get('stagger', 1) * max(CH[l['id']][5] for l in d['lines']); n, cols, C = 20, 10, 130; off = T if loop else 0      # くり返しは、2周目を描く(始めの出入りを除く)
    used = [l['id'] for l in d['lines']]; W = cols * C; top = 30; H = top + 2 * (C + 20) + 26 * len(used) + 16; im = Image.new('RGB', (W * 2, H * 2), 'white'); g = ImageDraw.Draw(im); S = 2
    def text(x, y, s, c=(40, 40, 40)): g.text((x * S, y * S), s if font or s.isascii() else s.encode('ascii', 'ignore').decode(), fill=c, font=font.font_variant(size=15 * S) if font else None)
    text(8, 6, f'{d["name"]}  {T:g}秒{"(くり返す)" if loop else ""}  ' + ' '.join(f'{a}:{d[k]}' for k, a in (('pose', '姿勢'), ('expression', '表情'), ('hops', '跳ねる')) if d.get(k)))
    for k in range(n):
        time = total * k / (n if loop else n - 1); v = sample(d, off + time); cx, cy = (k % cols + .5) * C, top + (k // cols) * (C + 20) + 62; bz = -math.radians(v['bodyZ']); az = -math.radians(v['angleZ']); foot = cy + 62; up = v['bodyY'] * .5
        sh = (cx + math.sin(bz) * 38, foot - math.cos(bz) * 24 - up); head = (sh[0] + math.sin(bz) * 10 + math.sin(az) * 32, sh[1] - 32 * math.cos(az)); line = lambda p, w=2, c=(60, 60, 70): g.line([(x * S, y * S) for x, y in p], fill=c, width=w * S)
        g.rounded_rectangle([(sh[0] - 26) * S, sh[1] * S, (sh[0] + 26) * S, foot * S], 8 * S, outline=(120, 130, 150), width=2 * S); R = 28
        g.ellipse([(head[0] - R) * S, (head[1] - R) * S, (head[0] + R) * S, (head[1] + R) * S], outline=(60, 60, 70), fill=(255, 246, 238), width=2 * S)
        sx, sy = v['angleX'] * .55, -v['angleY'] * .6
        def at(x, y): x += sx; y += sy; return head[0] + x * math.cos(az) - y * math.sin(az), head[1] + x * math.sin(az) + y * math.cos(az)
        for s, e in ((-1, 'eyeL'), (1, 'eyeR')):
            o = max(0, v[e]); x = s * 11; h = 6.5 * o
            if h < 1: line([at(x - 5, -1 - 3 * v['eyeSmile'] * (q == 1)) if q == 1 else at(x + (q - 1) * 6, 1) for q in range(3)])
            else:
                a = at(x, 0); g.ellipse([(a[0] - 5) * S, (a[1] - h) * S, (a[0] + 5) * S, (a[1] + h) * S], outline=(60, 60, 70), fill='white', width=S); b = at(x + 2.4 * v['gazeX'], -3 * v['gazeY'] * min(1, o)); r = min(2.8, h); g.ellipse([(b[0] - r) * S, (b[1] - r) * S, (b[0] + r) * S, (b[1] + r) * S], fill=(40, 90, 150))
            line([at(x - 5, -11 - 4 * v['browY']), at(x + 5, -11 - 4 * v['browY'])])
        mw = 7 + 4 * v['mouthForm']; mo = 8 * v['mouthOpen']; a, b, c = at(-mw, 13 - 2 * max(0, v['mouthForm'])), at(0, 13 + mo), at(mw, 13 - 2 * max(0, v['mouthForm'])); line([a, b, c, at(0, 13), a] if mo > 1 else [a, at(0, 13 + 1.5 * v['mouthForm']), c], 2, (170, 60, 60)); text(cx - 16, top + (k // cols) * (C + 20) + C + 0, f'{time:.2f}', (130, 130, 130))
    y = top + 2 * (C + 20)
    for i in used:
        rest, lo, hi = CH[i][1:4]; x0, x1 = 110, W - 16; f = lambda z: y + 22 - 20 * (z - lo) / (hi - lo); text(8, y + 2, i); line([(x0, f(rest)), (x1, f(rest))], 1, (215, 215, 215)); line([(x0 + (x1 - x0) * k / 300, f(sample(d, off + total * k / 300)[i])) for k in range(301)], 2, (43, 109, 106)); y += 26
    im = im.resize((W, H)); os.makedirs(os.path.dirname(out), exist_ok=True); im.save(out); return out


def main(a):
    want = [x for x in a if not x.startswith('--')]; files = sorted(glob.glob(DIR + '/*.json')); files += [x for x in want if os.path.isfile(x) and os.path.abspath(x) not in map(os.path.abspath, files)]; ps, fs = poses(), expressions(); data = {}; bad = {}
    if set(a) - set(want) - {'--draw', '--list'}: print(__doc__); return 2
    for f in files:
        try: data[f] = load(f)
        except (ValueError, OSError) as e: bad[f] = f'読めません。JSON の形を直します: {e}'
    if ps is None: print('注意: 姿勢の一覧が読めないので、姿勢の名前は確かめていません')
    if fs is None: print('注意: 表情の一覧が読めないので、表情の名前は確かめていません')
    base = {}
    for p in ps or []:
        for k in [p['name']] + p.get('keys', []): base[low(k)] = f'姿勢「{p["name"]}」'
    for f in glob.glob(RECORDINGS + '/*.json'): base[low(os.path.splitext(os.path.basename(f))[0])] = '録画した演技'
    names = lambda d: [str(k) for k in [d.get('name', '')] + (d.get('keys') if isinstance(d.get('keys'), list) else [])] if isinstance(d, dict) else []
    if '--list' in a:
        for p in ps or []: print(f'姿勢  {p["name"]}  ({"・".join(p.get("keys", []))})')
        for d in data.values(): print(f'動き  {d.get("name")}  ({"・".join(d.get("keys", []))})  {d.get("about", "")}')
        return 0
    def hit(f): return not want or any(low(w) in [low(os.path.splitext(os.path.basename(f))[0])] + [low(k) for k in names(data.get(f))] or os.path.abspath(w) == os.path.abspath(f) for w in want)
    todo = [f for f in files if hit(f)]; count = warned = 0
    if not todo: print('NG: ' + ('その名前の動きがありません: ' + '、'.join(want) if want else '動きのファイルがありません: ' + DIR)); return 1
    for f in todo:
        taken = dict(base); [taken.setdefault(low(k), f'動き「{d.get("name")}」') for g, d in data.items() if g != f for k in names(d)]
        ng, warn = ([bad[f]], []) if f in bad else check(f, data[f], taken, ps, fs); count += len(ng); warned += len(warn); print(f'{"NG" if ng else "OK"}  {os.path.basename(f)}')
        for x in ng: print('    NG: ' + x)
        for x in warn: print('    注意: ' + x)
        if '--draw' in a and not ng: print('    絵: ' + os.path.relpath(draw(data[f], f'{ROOT}/tmp_motion/{data[f]["name"]}.png'), ROOT))
    print('---'); print(f'NG: 直す所が {count} か所あります' if count else f'OK: {len(todo)} 個の動きは、全部合格です' + (f'(注意 {warned})' if warned else '')); return 1 if count else 0


if __name__ == '__main__':
    for s in (sys.stdout, sys.stderr): s.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]))
