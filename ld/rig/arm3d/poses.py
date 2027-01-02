"""立体の腕の姿勢の一覧。`python ld/rig/arm3d.py poses` で ld_arm3d_poses.json になる。

腕の書き方(右腕で書く。x は自分の外側、y は上、z は手前。左腕は左右を逆にして同じ書き方):
  u・l       上腕・前腕の向き
  reach・pole  u・l の代わりに、手首の行き先(体の真ん中の肩の高さから。腕の長さが 1)と、ひじを向ける方
  at         手を当てる所(chin・mouth=顔、elbow・forearm・hand=反対の腕)。reach はそこからのずれになる
  grip       手のどこを当てるか(0=手首、1=指の付け根。手のひらの側)
  f・p       指先の向き・手のひらの向き(手首の曲がりと腕のひねりは、ここから自動で決まる)
  shape      指の形(下の SHAPES)
  hand       手首から先を替える絵の名前(ld_arm3d_hands.json)。絵に指の関節の場所があれば、立体の指の形と向きも、その絵に合わせた物に自動で替わる(f・p・shape は絵が無い時に使う)
指の形は、右手の関節ごとの回転(度)。親指3つ・人さし指・中指・薬指・小指(付け根・中・先)の順。
元: H0541yomi/pink-vtuber の手の身ぶり(CC0)を、MakeHuman の手に合わせて直した物。親指と、指のそろえ方は作り直した。
fist・peace・good・ok・hearts は、この網目の手で指先のすき間と指どうしのめり込みを測りながら角度を詰め直した物。point は fist の親指と3本の指を使う。"""
import json, os


def flat(a, b, c, k=1.):
    return [(0, 0, a * k), (0, 0, b * k), (0, 0, c * k)]


def soft(k=1.):
    return flat(6, 8, 5, k) + flat(8, 10, 6, k) + flat(10, 12, 7, k) + flat(12, 14, 8, k)


CLOSED = [(0, 0, 75), (0, 0, 95), (0, 0, 65)]
SHAPES = {
    'rest': [(0, 6, 4), (0, 6, 0), (0, 0, 0)] + flat(8, 12, 8) + flat(12, 16, 10) + flat(16, 18, 12) + flat(20, 20, 14),
    'open': [(0, -10, 0), (0, 0, 0), (0, 0, 0), (0, 12, 0), (0, 0, 3), (0, 0, 2), (0, 0, 0), (0, 0, 3), (0, 0, 2), (0, -10, 2), (0, 0, 3), (0, 0, 2), (-1, -20, 4), (0, 0, 4), (0, 0, 2)],
    'straight': [(0, -20, -12), (0, -14, -4), (0, -6, 0)] + soft(),
    'flat': [(0, -20, -12), (0, -14, -4), (0, -6, 0)] + soft(.3),
    # 前ならえ: 指をすき間なくそろえて、まっすぐ伸ばす
    'blade': [(0, -20, -12), (0, -14, -4), (0, -6, 0), (0, -5, -1), (0, 0, -2), (0, 0, -2), (0, 0, -1), (0, 0, -2), (0, 0, -2), (0, 5, -2), (0, 0, -3), (0, 0, -2), (0, 11, -3), (0, 0, -3), (0, 0, -2)],
    'cup': [(0, 12, 18), (0, 8, 10), (0, 0, 10)] + flat(22, 24, 14) + flat(24, 26, 14) + flat(26, 28, 15) + flat(28, 28, 15),
    'round': [(0, 10, 0), (0, 0, 0), (0, 0, 0)] + soft(),
    'fist': [(30.77, -6.83, 10.17), (19.35, -30.3, -15.01), (-5, -24.33, -3.45), (25, -10.61, 65.89), (-7.33, -7.87, 83.13), (13.71, 4.72, 17.84), (3.24, -4.21, 70.85), (0, -6.56, 84.74), (0, -6.49, 55.83), (0.49, -6.36, 63.29), (0, 3.48, 74.38), (0, 2.01, 66.47), (-8.43, -14.5, 67.19), (0, 9, 72.78), (0, 7.66, 38.84)],
    'peace': [(36.02, -34.87, 11.84), (1.36, -34.42, -30.49), (-13.64, 2.01, 4.39), (0, 10, 0), (0, 0, 0), (0, 0, 0), (0, -8, 0), (0, 0, 0), (0, 0, 0), (10.9, 13.27, 26.87), (0, -5.32, 57.6), (0, -3.42, 77.4), (6.06, 13.52, 37.86), (0, 4.98, 32.21), (0, 6.65, 74.42)],
    'point': [(30.77, -6.83, 10.17), (19.35, -30.3, -15.01), (-5, -24.33, -3.45), (0, 0, 0), (0, 0, 0), (0, 0, 0), (3.24, -4.21, 70.85), (0, -6.56, 84.74), (0, -6.49, 55.83), (0.49, -6.36, 63.29), (0, 3.48, 74.38), (0, 2.01, 66.47), (-8.43, -14.5, 67.19), (0, 9, 72.78), (0, 7.66, 38.84)],
    'good': [(-4, 52, -7), (-6, 0, -10), (0, 0, 0), (25, -10.61, 65.89), (-7.33, -7.87, 83.13), (13.71, 4.72, 17.84), (3.24, -4.21, 70.85), (0, -6.56, 84.74), (0, -6.49, 55.83), (0.49, -6.36, 63.29), (0, 3.48, 74.38), (0, 2.01, 66.47), (-8.43, -14.5, 67.19), (0, 9, 72.78), (0, 7.66, 38.84)],
    'ok': [(0, -0.47, 0), (4.93, -26.48, 4), (3, -16, 3.09), (2.5, 0.18, 26.16), (-3, 7.1, 63.04), (-1, 0, 40), (0, 0, 5), (0, 0, 5), (0, 0, 0), (-1, -8, 8), (0, 0, 8), (0, 0, 4), (-2, -16, 12), (0, 0, 10), (0, 0, 5)],
    'heart': [(22, 2, -28), (14, 0, 23), (24, 0, 39), (-10, -15, 50), (0, 0, 40), (0, 0, 10)] + CLOSED * 3,
    'hearts': [(0, 20, 25), (0, 0, 0), (0, 0, 0), (14.45, -22.74, 38.94), (-2, -7.19, 46.18), (-1, -2.05, 19.22), (10.75, -12.95, 39.75), (0, -3.46, 58.2), (0, 0.21, 28.62), (0.48, -6.27, 39.56), (0, -4.83, 59.72), (0, -3.13, 31.15), (-6.79, 5.03, 44.31), (0, 0.68, 51.1), (0, 0.92, 24.39)],
}
UP = dict(u=(.42, -.85, .35), l=(.05, .93, .45))
# name は身ぶり(poses.json の gestures)か姿勢の名前。keys はほかの呼び名。both: 両腕を同じ形(左右は逆)にする
# swing: 前腕を左右に振る角度、pump: 前腕を上下に動かす角度、hz: 1秒に何回
POSES = [
    dict(name='wave', keys=['手を振る'], right=dict(u=(.45, -.85, .3), l=(.3, .93, .3), f=(.18, 1, .12), p=(0, -.1, 1), shape='open', hand='open'), swing=20, hz=1.35),
    dict(name='peace', keys=['ピース'], right=dict(UP, f=(-.12, 1, .05), p=(-.1, 0, 1), shape='peace', hand='peace')),
    dict(name='good', keys=['いいね', 'goodwink', 'ウインク'], right=dict(u=(.3, -.9, .32), l=(.6, .66, .4), f=(.6, .75, .1), p=(-.1, 0, 1), shape='good', hand='good')),
    dict(name='heart', keys=['指ハート'], right=dict(u=(.42, -.85, .35), l=(.1, .97, .2), f=(0, .74, -.67), p=(.12, .67, .74), shape='heart', hand='heart')),
    dict(name='point', keys=['指さす'], right=dict(UP, f=(.05, 1, .1), p=(-.8, 0, .6), shape='point', hand='point')),
    dict(name='ok', keys=['オーケー'], right=dict(u=(.45, -.85, .35), l=(.1, .93, .4), f=(.05, 1, .1), p=(-.1, 0, 1), shape='ok', hand='ok')),
    dict(name='cheer', keys=['喜ぶ'], both=True, right=dict(u=(.55, -.75, .4), l=(.15, .95, .3), f=(0, 1, .15), p=(-.7, 0, .7), shape='fist', hand='fist'), pump=16, hz=1.6),
    dict(name='think', keys=['悩む'], right=dict(at='chin', grip=.9, reach=(.02, -.03, .17), pole=(.5, -1.4, .2), f=(-.35, .93, .1), p=(-.3, -.1, -.9), shape='fist', hand='fist_back'), left=dict(at='elbow', grip=.9, reach=(.02, .03, .09), pole=(1, -1, -.2), f=(-.95, .32, .1), p=(0, .35, -1), shape='hearts')),
    # 指先を真っすぐこちらへ向けると、指の長さが消えて丸い玉が並んで見える。手先を14度下・12度内へ向けて、指の長さを見せる
    dict(name='前ならえ', keys=['front'], both=True, right=dict(u=(0, -.1, 1), l=(-.03, -.12, 1), f=(-.2, -.24, .95), p=(-1, 0, -.06), shape='blade')),
    dict(name='頭の上で丸', keys=['maru'], both=True, right=dict(reach=(.30, .93, .1), pole=(1, 0, 0), f=(-.9, .3, .05), p=(-.3, -.9, .1), shape='round')),
    dict(name='ばんざい', keys=['banzai'], both=True, right=dict(u=(.65, .6, .15), l=(.35, .9, .15), f=(.3, 1, 0), p=(-.1, 0, 1), shape='open', hand='open'), swing=6, hz=1.2),
    dict(name='両手でハート', keys=['hearts'], both=True, right=dict(reach=(.17, -.16, .45), pole=(1, -.6, .3), f=(-.5, .75, -.3), p=(-.75, -.3, .5), shape='hearts')),
    dict(name='お願い', keys=['please'], both=True, right=dict(reach=(.06, -.22, .35), pole=(1, -.8, 0), f=(-.1, .95, .25), p=(-1, 0, 0), shape='flat')),
    dict(name='腰に手', keys=['hips'], both=True, right=dict(reach=(.37, -.6, .02), pole=(1, 0, -.4), f=(-.42, -.3, .8), p=(-.75, -.35, -.45), shape='round')),
    dict(name='腕組み', keys=['cross'], right=dict(at='elbow', grip=.9, reach=(.145, .05, .24), pole=(1, -1, -.2), f=(-1, .22, -.12), p=(.1, -.25, -1), shape='straight'), left=dict(reach=(.08, -.505, .09), pole=(1, -1, -.2), f=(-1, .05, -.2), p=(0, -.3, -1), shape='straight')),
    dict(name='照れる', keys=['shame'], right=dict(reach=(.05, -.72, .27), pole=(1, -.3, -.2), f=(-.62, -.78, .1), p=(-.3, 0, -1), shape='straight'), left=dict(reach=(.09, -.73, .2), pole=(1, -.3, -.2), f=(-.66, -.74, .1), p=(-.3, 0, -1), shape='straight')),
]


def side(d):
    return {k: (v if isinstance(v, str) else v if isinstance(v, (int, float)) else [round(float(x), 4) for x in v]) for k, v in (d or {}).items()}


def drawn(d, pics):
    """絵の手に合わせた指の形と向き。絵は前腕が真下へ伸びる向きなので、画面での前腕の傾きだけ回す"""
    h = pics.get((d or {}).get('hand'))
    if not h or 'rot' not in h: return d
    d = dict(d, shape='絵_' + h['name'])
    if 'at' in d or 'l' not in d: return d      # 手を当てる姿勢は、当てる向きを守る
    x, y = d['l'][0], d['l'][1]; n = (x * x + y * y) ** .5; c, s = y / n, -x / n; turn = lambda v: (c * v[0] - s * v[1], s * v[0] + c * v[1], v[2])
    return dict(d, f=turn([-h['finger'][0], *h['finger'][1:]]), p=turn([-h['palm'][0], *h['palm'][1:]]))


def write(path):
    hp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ld_arm3d_hands.json'); pics = {h['name']: h for h in json.load(open(hp, encoding='utf-8'))['hands']} if os.path.exists(hp) else {}
    SHAPES.update({'絵_' + h['name']: [h['rot'][3 * i:3 * i + 3] for i in range(15)] for h in pics.values() if 'rot' in h})
    out = dict(schema=1, shapes=[dict(name=k, rot=[round(float(x), 2) for j in v for x in j]) for k, v in SHAPES.items()], poses=[])
    for s in out['shapes']: assert len(s['rot']) == 45, s['name']
    for p in POSES: out['poses'].append(dict(name=p['name'], keys=p.get('keys', []), right=side(drawn(p['right'], pics)), left=side(drawn(p['right'] if p.get('both') else p.get('left'), pics)), swing=p.get('swing', 0), pump=p.get('pump', 0), hz=p.get('hz', 1)))
    json.dump(out, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1); print(len(out['shapes']), '種の指の形、', len(out['poses']), '個の姿勢 →', path)
