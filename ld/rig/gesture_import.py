# mvrks-inc/image-to-live2d(Apache-2.0)の身ぶりの割り付け(gesture_tracks.py)を、LD の身ぶりの形(poses.json の gestures)へ直す。
#   python -I ld/rig/gesture_import.py <image-to-live2d の scripts フォルダ> ld/rig/poses.json
# 持ってくるのは「いつ・どれだけ動かすか」の数字だけ。元は Live2D(Cubism)のパラメータで書いてあるので、度と LD の単位へ直す。
#   元の ParamForeshorten・ParamDepth(前腕を縮めて奥行きに見せる)は、LD では使わない(絵がいびつになるため)。
import ast
import json
import os
import sys

FPS = 30.0
NAME = dict(wave='wave', point='point', love='heart', excited='peace', thumbs_up='good', fist_pump='cheer', think='think', thumbs_up_wink='goodwink')
HAND = dict(Palm='open', Side='side', Point='point', Mini='heart', Peace='peace', Good='good', Fist='fist', Chin='think', Offer='present')
# 元の軸 → (LD の軸, 掛ける数)
AXIS = dict(ArmL=('arm', 1), ElbowL=('elbow', 1), WristL=('wrist', 1), ArmR=('arm2', 1), ElbowR=('elbow2', 1), HandTurnL=('side', 1), GripL=('grip', 1),
            AngleX=('yaw', .8), AngleY=('pitch', -.8), AngleZ=('headRoll', 1), BodyAngleX=('lean', .9), BodyLift=('lift', 1), Turn=('hipsX', .35), Shrug=('shrug', 1),
            EyeBallX=('gazeX', 1), EyeBallY=('gazeY', 1), EyeLOpen=('lidL', 1), EyeROpen=('lidR', 1), EyeLSmile=('smileL', 1), EyeRSmile=('smileR', 1), BrowY=('brow', 1), BrowAngle=('browIn', 1))
for i, f in enumerate(('Thumb', 'Index', 'Middle', 'Ring', 'Little')):
    AXIS['Curl' + f + 'L'] = ('curl%d' % i, 1)
    AXIS['Fan' + f + 'L'] = ('fan%d' % i, 1)
STAY = dict(think=(45, 56))     # ずっと続ける身ぶりの、止まっている間に使う所(コマ)


def tracks_of(path):
    """gesture_tracks.py を実行せずに、辞書だけを読む"""
    env = {}

    def val(n):
        if isinstance(n, ast.Dict):
            d = {}
            for k, v in zip(n.keys, n.values):
                if k is None:
                    d.update(val(v))
                else:
                    d[val(k)] = val(v)
            return d
        if isinstance(n, ast.Name):
            return env[n.id]
        if isinstance(n, (ast.List, ast.Tuple)):
            return [val(x) for x in n.elts]
        return ast.literal_eval(n)
    for n in ast.parse(open(path, encoding='utf-8').read()).body:
        if isinstance(n, ast.Assign):
            env[n.targets[0].id] = val(n.value)
    return env['TRACKS']


def track(name, keys, neutral=0.0, scale=1.0):
    k = []
    for f, v in keys:
        k += [round(f / FPS, 4), round(neutral + (v - neutral) * scale, 4)]
    return dict(axis=name, keys=k)


def convert(tag, length, src):
    g = dict(name=NAME[tag], source='mvrks-inc/image-to-live2d ' + tag, seconds=round(length / FPS, 4), stayFrom=0.0, stayTo=0.0, tracks=[], hands=[])
    for k, keys in src.items():
        if k == 'SignL':
            g['hands'] = [dict(t=round((f - .5) / FPS, 4), hand=HAND[h] if h else '') for f, h in keys]
        elif k in AXIS:
            n, s = AXIS[k]
            if tag in STAY and n in ('arm', 'elbow', 'wrist', 'grip'):
                continue                        # 手を顔に当てて待つ身ぶりは、腕は LD の手の目標(体の場所へ当てる)で動かす
            g['tracks'].append(track(n, keys, 1.0 if n.startswith('lid') else 0.0, s))
    if tag in STAY:
        g['stayFrom'], g['stayTo'] = (round(f / FPS, 4) for f in STAY[tag])
    return g


def main(scripts, out):
    T = tracks_of(os.path.join(scripts, 'gesture_tracks.py'))
    d = json.load(open(out, encoding='utf-8'))
    mine = [g for g in d.get('gestures', []) if not g['source'].startswith('mvrks-inc/image-to-live2d ')]
    d['gestures'] = [convert(t, *T[t]) for t in T] + mine
    write(out, d)
    print(len(d['gestures']), '個の身ぶり', [g['name'] for g in d['gestures']])


def write(path, d):
    """姿勢の所は書いてあるまま残し、gestures の所だけを書きかえる(数字の列は1行)"""
    old = open(path, encoding='utf-8').read().rstrip()
    i = old.find(',\n "gestures": [')
    head = old[:i] if i >= 0 else old[:old.rindex('}')].rstrip()
    J = lambda v: json.dumps(v, ensure_ascii=False)
    out = []
    for g in d['gestures']:
        a = ', '.join('%s: %s' % (J(k), J(v)) for k, v in g.items() if k not in ('tracks', 'hands'))
        t = ',\n'.join('    ' + J(x) for x in g['tracks'])
        out.append('  {%s,\n   "hands": %s,\n   "tracks": [\n%s]}' % (a, J(g['hands']), t))
    open(path, 'w', encoding='utf-8', newline='\n').write(head + ',\n "gestures": [\n' + ',\n'.join(out) + '\n ]\n}\n')


if __name__ == '__main__':
    main(*sys.argv[1:3])
