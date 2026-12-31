# 人の動きのデータ(BVH)を、LD の腕の動き(上腕・ひじ・手首の角度の並び)へ写す。できた物は poses.json の motions に入る。
#   python mocap.py <motions_src.json> <BVH のフォルダ> [poses.json]      作り方の表(どのファイルの何秒から何秒か)は motions_src.json
#   考え方:
#     - 奥行きのある3Dの動きを正面へ写し、骨の長さは変えずに向きだけを使う … AnimatedDrawings(Meta、MIT)の retargeter.py と同じ
#     - 腕が手前へ向いて短く見える所は、角度だけだと暴れる。手の位置とひじの位置の両方に一番近くなる角度を、動き全体で一度に解く(腕の絵は縮めない)
#     - 人の可動域の外へは出さない。くり返す所のつなぎ目は、ずれを速さごと少しずつ消す … orangeduck/Motion-Matching(MIT)の inertialize と同じ
#   元のデータの出どころと使ってよい条件は LD_claude/Rig/arm_motion/README.md
import json
import math
import os
import sys
import numpy as np
from scipy.optimize import least_squares
from scipy.signal import butter, filtfilt
from scipy.sparse import lil_matrix

HALF, RATIO = .30, .90                       # LD の絵の、肩幅の半分(腕の長さが 1)と、前腕 ÷ 上腕。15体のまん中の値
UP, FLEX, WRIST = (-25., 112.), (-108., 128.), (-32., 18.)      # 角度の範囲(度)。LDPose の範囲の内側
FEET = ('leftFootX', 'rightFootX', 'leftFootLift', 'rightFootLift')
CH = ('leftArm', 'leftElbow', 'leftWrist', 'rightArm', 'rightElbow', 'rightWrist', 'headRoll', 'lean', 'hipsX', 'hipsY')
JOINT = dict(LS='LeftArm', LE='LeftForeArm', LH='LeftHand', LF='LeftHandIndex1', RS='RightArm', RE='RightForeArm', RH='RightHand', RF='RightHandIndex1',
             LU='LeftUpLeg', RU='RightUpLeg', LG='LeftFoot', RG='RightFoot', N='Neck', H='Hips', T='HeadEnd')


def _rot(ax, d):
    c, s = np.cos(np.radians(d)), np.sin(np.radians(d))
    o, z = np.ones_like(c), np.zeros_like(c)
    m = {'X': [[o, z, z], [z, c, -s], [z, s, c]], 'Y': [[c, z, s], [z, o, z], [-s, z, c]], 'Z': [[c, -s, z], [s, c, z], [z, z, o]]}[ax]
    return np.moveaxis(np.array(m), (0, 1), (-2, -1))


def read_bvh(path):
    """BVH を読み、全部の関節の場所(コマ, 3)と、1秒のコマ数を返す"""
    head, body = open(path).read().split('MOTION')
    J, st, cur = [], [], 0
    for line in head.split('\n'):
        w = line.split()
        if not w:
            continue
        if w[0] in ('ROOT', 'JOINT'):
            J.append(dict(n=w[1], p=st[-1] if st else -1, ch=[]))
            cur = len(J) - 1
        elif w[0] == 'End':
            J.append(dict(n=J[st[-1]]['n'] + 'End', p=st[-1], ch=[]))
            cur = len(J) - 1
        elif w[0] == '{':
            st.append(cur)
        elif w[0] == '}':
            st.pop()
        elif w[0] == 'OFFSET':
            J[cur]['o'] = np.array([float(x) for x in w[1:4]])
        elif w[0] == 'CHANNELS':
            J[cur]['ch'] = w[2:]
    m = body.strip().split('\n')
    dt = float(m[1].split(':')[1])
    D = np.array([[float(v) for v in x.split()] for x in m[2:] if x.strip()])
    P, Q, k, n = {}, {}, 0, len(D)
    for i, j in enumerate(J):
        off, q = np.tile(j['o'], (n, 1)), np.tile(np.eye(3), (n, 1, 1))
        for c in j['ch']:
            if 'pos' in c:
                if j['p'] < 0:
                    off[:, 'XYZ'.index(c[0])] = D[:, k]
            else:
                q = q @ _rot(c[0], D[:, k])
            k += 1
        P[i] = off if j['p'] < 0 else P[j['p']] + np.einsum('nij,nj->ni', Q[j['p']], off)
        Q[i] = q if j['p'] < 0 else Q[j['p']] @ q
    return {j['n']: P[i] for i, j in enumerate(J)}, 1 / dt


def low(x, fps, cut):
    b, a = butter(2, min(.99, cut / (fps / 2)))
    return filtfilt(b, a, x, axis=0, padlen=min(len(x) - 1, int(fps)))


def front(P, fps):
    """体の正面から見た場所: x は本人の左(画面の右)、y は上、z は手前。体の向きは、ゆっくりした分だけを追う"""
    G = {k: P[v] for k, v in JOINT.items()}
    lat = (G['LS'] - G['RS']) + (G['LU'] - G['RU'])
    lat[:, 1] = 0
    for _ in range(2):
        lat = lat / np.linalg.norm(lat, axis=1)[:, None]
        lat = low(lat, fps, 1.) if _ == 0 else lat
    fw = np.cross(lat, [0, 1., 0])
    c = G['H']
    out = {k: np.stack([((v - c) * lat).sum(1), v[:, 1] - c[:, 1], ((v - c) * fw).sum(1)], 1) for k, v in G.items()}
    d = c - low(c, fps, .35)
    out['move'] = np.stack([(d * lat).sum(1), d[:, 1]], 1)
    return out


def arm(S, E, W, side, tilt, half, size, smooth, wrist):
    """1本の腕の、上腕の向きとひじの曲げ(度)を、全部のコマで一度に解く。side: 本人の左が +1"""
    L = np.median(np.linalg.norm(E - S, axis=1)) + np.median(np.linalg.norm(W - E, axis=1))
    l1, l2 = 1 / (1 + RATIO), RATIO / (1 + RATIO)
    m1 = np.median(np.linalg.norm(E - S, axis=1)) / L

    def local(p, of, k):                       # 肩から見た場所。体の前にある時は、体の幅の割合をそろえる(両手を合わせる所がずれないように)
        d = (p - of)[:, :2] / L * k
        c, s = np.cos(tilt), np.sin(tilt)
        d = np.stack([(d[:, 0] * c - d[:, 1] * s) * side, d[:, 0] * s + d[:, 1] * c], 1)
        x = d[:, 0] + half
        d[:, 0] = np.where(x < half, x * HALF / half - HALF, x - half)
        return d
    e, w = local(E, S, l1 / m1), local(W, S, 1.)
    n = len(S)
    flat = np.hypot(*(E - S)[:, :2].T) / np.maximum(1e-6, np.linalg.norm(E - S, axis=1))      # 上腕が正面からどれだけ見えているか
    we = .25 + .9 * flat ** 2
    fore = np.hypot(*(W - E)[:, :2].T) / np.maximum(1e-6, np.linalg.norm(W - E, axis=1))
    dirf = np.arctan2(w[:, 0] - e[:, 0], -(w[:, 1] - e[:, 1]))                                # 前腕の画面での向き(真下 0、外が +)

    def res(v):
        u, f = np.radians(v[:n]), np.radians(v[n:])
        a = u - f
        ex, ey = l1 * np.sin(u), -l1 * np.cos(u)
        r = [1.6 * (ex + l2 * np.sin(a) - w[:, 0]), 1.6 * (ey - l2 * np.cos(a) - w[:, 1]), we * (ex - e[:, 0]), we * (ey - e[:, 1]),
             .35 * fore ** 2 * np.sin(a - dirf), .35 * fore ** 2 * (1 - np.cos(a - dirf))]
        return np.concatenate(r + [smooth * np.diff(v[:n], 2), smooth * np.diff(v[n:], 2), .25 * smooth * np.diff(v[:n]), .25 * smooth * np.diff(v[n:])])
    B = lil_matrix((6 * n + 2 * (n - 2) + 2 * (n - 1), 2 * n), dtype=int)
    for k in range(6):
        for i in range(n):
            B[k * n + i, i] = B[k * n + i, n + i] = 1
    r0 = 6 * n
    for off, m, ln in ((0, n - 2, 3), (n, n - 2, 3), (0, n - 1, 2), (n, n - 1, 2)):
        for i in range(m):
            for j in range(ln):
                B[r0 + i, off + i + j] = 1
        r0 += m
    best = None
    for s in (1, -1):                          # 前腕を体の前へ曲げる側と、外から起こす側の両方から始めて、合う方を選ぶ
        u0 = np.clip(np.degrees(np.unwrap(np.arctan2(e[:, 0], -e[:, 1]))), UP[0] + 1, UP[1] - 1)
        d = np.clip(np.linalg.norm(w, axis=1), .02, .999)
        f0 = 180 - np.degrees(np.arccos(np.clip((l1 * l1 + l2 * l2 - d * d) / (2 * l1 * l2), -1, 1)))
        f0 = np.clip(f0 * s, FLEX[0] + 1, FLEX[1] - 1)
        q = least_squares(res, np.concatenate([u0, f0]), jac_sparsity=B, bounds=(np.r_[np.full(n, UP[0]), np.full(n, FLEX[0])], np.r_[np.full(n, UP[1]), np.full(n, FLEX[1])]), max_nfev=60)
        if best is None or q.cost < best.cost:
            best = q
    u, f = best.x[:n], best.x[n:]
    # 手首: 前腕の画面での向きに対する手の向き。絵の手は1枚なので、範囲の中で控えめに返す
    t = low(np.degrees(np.arctan2(wrist[:, 0], wrist[:, 1])), 1., .17)     # 手首は記録の細かいゆれが大きいので、ゆっくりした動きだけ残す(1秒20コマで約3.4回まで)
    err = math.sqrt(np.mean(res(best.x)[:2 * n] ** 2) * 2) / 1.6
    return u, f, t, err


def hand_turn(E, W, F, side, tilt):
    a, b = (W - E)[:, :2], (F - W)[:, :2]
    k = np.hypot(*a.T) * np.hypot(*b.T) / np.maximum(1e-9, np.linalg.norm(W - E, axis=1) * np.linalg.norm(F - W, axis=1))
    s = (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) * side
    c = (a * b).sum(1)
    m = np.hypot(s, c)
    return np.stack([-s / np.maximum(1e-9, m) * k,        # LD の手首の返しは、体の内へ曲がる向きがプラス
                     np.where(m > 0, c / np.maximum(1e-9, m), 1)], 1)


def soft(v, lo, hi):
    """範囲の端で急に止まらないように、だんだん効かなくする"""
    return np.where(v > 0, hi * np.tanh(v / hi), lo * np.tanh(v / lo))


def control(X, lf):
    """なめらかな線(3次の B スプライン)が X を通るような、線を引っぱる点。lf は、くり返しの始まりのコマ"""
    n, C = len(X), X.copy()
    a = np.maximum(np.arange(n) - 1, 0)
    b = np.arange(n) + 1
    b[-1] = lf if lf >= 0 else n - 1
    for _ in range(60):
        C += .6 * (X - (C[a] + 4 * C + C[b]) / 6)
    return C


def flip(X):
    """左右を入れ替えた形"""
    o = [3, 4, 5, 0, 1, 2, 6, 7, 8, 9, 11, 10, 13, 12][:X.shape[-1]]
    return X[..., o] * np.array([1, 1, 1, 1, 1, 1, -1, -1, -1, 1, -1, -1, 1, 1][:X.shape[-1]])


def loop_fix(X, a, b, fps, half, M):
    """a コマから b コマまでをくり返す。b の続きが a(を M で入れ替えた形)と合うように、ずれを値と速さの両方で少しずつ消す(片側だけ動かすと目立つので、前後で半分ずつ)"""
    Y = X[a:b].copy()
    v = lambda i: (X[min(len(X) - 1, i + 1)] - X[max(0, i - 1)]) * fps / 2
    dx, dv = X[b] - M(X[a]), v(b) - M(v(a))
    ex, ev = M(dx), M(dv)
    t = np.arange(b - a) / fps
    def decay(x, w, t):                        # 臨界減衰のばね(spring.h の decay_spring_damper_exact)
        y = 4 * math.log(2) / half / 2
        return np.exp(-y * t) * (x + (w + x * y) * t)
    lead = X[:a].copy()                        # くり返しへ入る前の所も、始まりに足した分へなめらかに寄せる
    for i in range(X.shape[1]):
        lead[:, i] += decay(ex[i] / 2, -ev[i] / 2, (a - np.arange(a)) / fps)
        Y[:, i] += decay(ex[i] / 2, ev[i] / 2, t) - decay(dx[i] / 2, -dv[i] / 2, (b - a) / fps - t)
    return lead, Y


def bake(m, root):
    P, fps = read_bvh(os.path.join(root, m['file']))
    G = front({k: v[1:] for k, v in P.items()}, fps)            # 1コマ目は T の形の目印
    G = {k: low(v, fps, m.get('cut', 7.)) for k, v in G.items()}
    out = m.get('fps', 20)
    t0, t1 = m['from'], m['to']
    pad = .4
    ts = np.arange(max(0, t0 - pad), min((len(G['N']) - 1) / fps, t1 + pad) + 1e-6, 1 / out)
    g = {k: np.stack([np.interp(ts * fps, np.arange(len(v)), v[:, i]) for i in range(v.shape[1])], 1) for k, v in G.items()}
    up = g['N'] - g['H']
    lean = np.arctan2(up[:, 0], up[:, 1])
    sh = g['LS'] - g['RS']
    tilt = np.arctan2(sh[:, 1], sh[:, 0]) * .5 - lean * .5       # 肩の線と背骨の両方から見た、胴の傾き
    half = np.median(np.linalg.norm(sh, axis=1)) / 2 / (np.median(np.linalg.norm(g['LE'] - g['LS'], axis=1)) + np.median(np.linalg.norm(g['LH'] - g['LE'], axis=1)))
    sm = m.get('smooth', .0025)
    L = arm(g['LS'], g['LE'], g['LH'], 1, tilt, half, 1, sm, hand_turn(g['LE'], g['LH'], g['LF'], 1, tilt))
    R = arm(g['RS'], g['RE'], g['RH'], -1, tilt, half, 1, sm, hand_turn(g['RE'], g['RH'], g['RF'], -1, tilt))
    T = np.median(np.linalg.norm(up, axis=1))
    head = g['T'] - g['N']
    k = m.get('body', 1.)
    deg = np.degrees
    X = np.stack([L[0], L[1], soft(L[2] * m.get('wrist', .5), *WRIST), R[0], R[1], soft(R[2] * m.get('wrist', .5), *WRIST),
                  np.clip(deg(np.arctan2(head[:, 0], head[:, 1])) * .6 * k, -14, 14), np.clip(deg(lean) * .6 * k, -9, 9),
                  np.clip(g['move'][:, 0] / T * .5 * k, -.3, .3), np.clip(-g['move'][:, 1] / T * .5 * k, -.02, .12)], 1)
    if m.get('feet'):                          # 踏みかえる動き: 足と腰を、部屋に止めた向きで見る(体を追いかけると、置いた足がすべって見える)
        s = m['feet']
        i0, i1 = int(t0 * fps), int(t1 * fps)
        lat = (P['LeftUpLeg'] - P['RightUpLeg'])[1 + i0:1 + i1].mean(0) * [1, 0, 1]
        lat /= np.linalg.norm(lat)
        x = {q: np.interp(ts * fps, np.arange(len(P['Hips']) - 1), low(P[JOINT[q]][1:] @ lat, fps, 7.)) / T * s for q in ('H', 'LG', 'RG')}
        y = {q: np.interp(ts * fps, np.arange(len(P['Hips']) - 1), low(P[JOINT[q]][1:, 1], fps, 9.)) / T * s for q in ('LG', 'RG')}
        w = np.median(np.linalg.norm(g['LU'] - g['RU'], axis=1)) / 2 / T * s
        la, lb = (int(np.argmin(abs(ts - q))) for q in m['loop'])
        c = (x['H'][la] + x['H'][lb]) / 2
        lift = lambda v: np.maximum(0, v - np.percentile(v, 20) - .02 * s) * 1.
        X[:, 8] = x['H'] - c
        d = x['LG'] - x['RG']                  # 足が交差する記録は、交差しなくなるまで足を外へ開く(1枚の絵の脚は、交差させると裏返る)
        w = min(w, d[la:lb].min() / 2, -d[la:lb].max() / 2 if m.get('swap') and d[la:lb].max() < 0 else 9.)
        X = np.concatenate([X, np.stack([x['LG'] - c - w, x['RG'] - c + w, lift(y['LG']), lift(y['RG'])], 1)], 1)
    a, b = int(np.argmin(abs(ts - t0))), int(np.argmin(abs(ts - t1)))
    lf = -1
    if 'loop' in m:
        la, lb = (int(np.argmin(abs(ts - x))) for x in m['loop'])
        # つなぎ目は、姿勢と速さが一番近い所を近くから探す
        W = np.array([1, 1, .3, 1, 1, .3, .5, 1, 40, 40, 60, 60, 60, 60][:X.shape[1]])
        k = m.get('near', 5)
        M = flip if m.get('swap') else lambda v: v      # swap: 1回りごとに左右を入れ替えてつなぐ(右へ行った後、左へ戻る)
        V = np.gradient(X, axis=0) * out
        c = [(np.sum((W * (M(X[i]) - X[j])) ** 2) + .02 * np.sum((W * (M(V[i]) - V[j])) ** 2), i, j) for i in range(max(a, la - k), la + k + 1) for j in range(lb - k, min(len(X) - 2, lb + k) + 1)]
        c0, la, lb = min(c)
        print('   くり返し %.2f〜%.2f 秒(%.2f 秒)、つなぎ目のずれ %.1f 度' % (ts[la], ts[lb], (lb - la) / out, math.sqrt(c0)))
        lead, Y = loop_fix(X, la, lb, out, m.get('seam', .25), M)
        X = np.concatenate([lead[a:], Y] + ([flip(Y)] if m.get('swap') else []))
        lf = la - a
    else:
        X = X[a:b + 1]
    print('   手の位置のずれ(腕の長さが 1) 左 %.3f 右 %.3f、%d コマ' % (L[3], R[3], len(X)))
    if m.get('mirror'):
        X = flip(X)
    lifts = X[:, 12:] <= 0 if X.shape[1] > 12 else None
    X = control(X, lf)
    if lifts is not None:
        X[:, 12:] = np.where(lifts, 0, np.maximum(0, X[:, 12:]))      # 置いた足は、置いたまま
    A = np.concatenate([X[:, [0, 1, 3, 4]], X[max(0, lf):][:3, [0, 1, 3, 4]]]) if lf >= 0 else X[:, [0, 1, 3, 4]]
    print('   腕の速さ 最大 %.0f 度/秒、速さの変わり方 最大 %.0f 度/秒2' % (abs(np.diff(A, axis=0)).max() * out, abs(np.diff(A, 2, axis=0)).max() * out * out))
    d = dict(name=m['name'], source=m['source'], fps=out, loopFrom=lf, beats=m.get('beats', 0))
    for i, k in enumerate((CH + FEET)[:X.shape[1]]):
        d[k] = [round(float(v), 4 if k.startswith('hips') or 'Foot' in k else 1) for v in X[:, i]]
    return d


def main(a):
    here = os.path.dirname(os.path.abspath(__file__))
    src = json.load(open(a[0], encoding='utf-8'))
    dst = a[2] if len(a) > 2 else os.path.join(here, 'poses.json')
    P = json.load(open(dst, encoding='utf-8'))
    P['motions'] = []
    for m in src['motions']:
        print(m['name'], m['file'])
        P['motions'].append(bake(m, a[1]))
    write(P, dst)


def write(P, dst):
    """人が読んで直せるように、姿勢は1つを数行、動きは1つの並びを1行で書く"""
    j = lambda x: json.dumps(x, ensure_ascii=False)
    s = open(dst, encoding='utf-8').read() if os.path.exists(dst) else ''
    k = s.find(',\n "motions"')
    body = s[:k] if k >= 0 else s.rstrip().rstrip('}').rstrip()
    t = body + ',\n "motions": [\n' + ',\n'.join('  {' + ',\n   '.join('%s: %s' % (j(a), j(b)) for a, b in m.items()) + '}' for m in P['motions']) + '\n ]\n}\n'
    json.loads(t)
    open(dst, 'w', encoding='utf-8', newline='\n').write(t)


if __name__ == '__main__':
    main(sys.argv[1:])
