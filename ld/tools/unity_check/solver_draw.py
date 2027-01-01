# 全身の解きの棒人間の連続画像(solver_ref.py draw から使う。Pillow が要る)
import glob, math, os
from PIL import Image, ImageDraw, ImageFont
import solver as V
import pose as Q
import solver_ref as R

SC, INK = .36, (45, 45, 45)


def font(n):
    f = [p for k in ('*CJK*', 'ipa*.ttf', 'Noto*JP*') for p in glob.glob('/usr/share/fonts/**/' + k, recursive=True)]
    return ImageFont.truetype(sorted(f)[0], n) if f else ImageFont.load_default()


def figure(s, title='', marks=(), ground=1085, size=(864, 1152), top=0):
    im = Image.new('RGB', (int(size[0] * SC), int((size[1] - top) * SC)), (252, 252, 252))
    d = ImageDraw.Draw(im)
    q = lambda p: (p[0] * SC, (p[1] - top) * SC)
    if s.legs[0]:
        d.line([q((0, ground)), q((size[0], ground))], fill=(205, 205, 205))
    pts = s.points()
    order = [n for n in pts if 'Leg' in n or 'Foot' in n] + ['Spine', 'Chest', 'Neck', 'Head'] + [n for n in pts if 'Shoulder' in n or 'Arm' in n or 'Hand' in n]
    for n in order:
        if n not in pts:
            continue
        a, b = pts[n]
        c = (205, 80, 60) if n.startswith('Right') else (50, 110, 205) if n.startswith('Left') else INK
        if n == 'Head':
            r, ang = math.hypot(a[0] - b[0], a[1] - b[1]) / 2, s.A[-1]
            cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            f = lambda x, y: q((cx + V.rot(x, y, ang)[0], cy + V.rot(x, y, ang)[1]))
            d.polygon([f(r * .8 * math.cos(t * math.pi / 16), r * math.sin(t * math.pi / 16)) for t in range(32)], outline=c, fill=(255, 255, 255))
            B = s.bones().values()                 # 可動域の中で実際に向いた角度
            ex, ey = math.sin(math.radians(sum(v['twist'] for v in B))) * r * .8, math.sin(math.radians(sum(v['flex'] for k, v in s.bones().items() if 'Leg' not in k))) * r + r * .1
            for e in (-.3, .3):
                x, y = f(e * r + ex, ey)
                d.ellipse([x - 2, y - 4, x + 2, y + 4], fill=INK)
        else:
            d.line([q(a), q(b)], fill=c, width=6)
        x, y = q(a)
        d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=INK)
    for p in marks:
        x, y = q(p)
        d.ellipse([x - 7, y - 7, x + 7, y + 7], outline=(240, 140, 0), width=3)
    d.text((6, 4), title, fill=INK, font=font(17))
    return im


def sheet(rows, path):
    w, h = max(i.size[0] for r in rows for i in r), max(i.size[1] for r in rows for i in r)
    o = Image.new('RGB', (w * max(map(len, rows)), h * len(rows)), (255, 255, 255))
    for y, r in enumerate(rows):
        for x, i in enumerate(r):
            o.paste(i, (x * w, y * h))
    o.save(path)


def main(out):
    os.makedirs(out, exist_ok=True)
    bones = R.skeleton(**R.YOUMU)['bones']

    def run(label, steps, fill):
        """steps: [(見出し, 0〜1)]。目標を少しずつ動かし、その時々の姿を並べる"""
        s, r, last = V.Solver(bones), [], 0.0
        for t in steps:
            for k in range(1, 41):
                g = V.Goal()
                m = fill(g, last + (t - last) * k / 40)
                s.step(g, R.DT)
            for _ in range(30):
                s.step(g, R.DT)
            last = t
            r.append(figure(s, '%s %d%%' % (label, t * 100) if t else label, m or ()))
        return r
    T = (0, .25, .5, .75, 1)

    def crouch(g, t):
        g.hips_dy, g.hips_w = 55 * t, 1

    def side(g, t):
        g.hips_dx, g.hips_w = 80 * t, 1

    def reach(g, t):
        p = (283 - 230 * t, 584 - 120 * math.sin(math.pi * t) + 60 * t)
        g.hands[1] = V.HandGoal(1, *p)
        return [p]

    def look(g, t):
        g.yaw, g.pitch, g.head_roll, g.head_roll_w = 40 * t, 6 * t, 18 * t, 1

    def leg(g, t):
        g.feet[1] = V.FootGoal(-150 * t, -110 * t, 15 * t, 0)
        return [(362 - 150 * t, 1005 - 110 * t)]
    sheet([run('腰を落とす', T, crouch), run('腰を横へ', T, side), run('手を伸ばす', T, reach), run('振り向く', T, look), run('足を上げる', T, leg)], out + '/1_目標を動かす.png')
    ps, rows = Q.load(R.POSES), []
    for name in ('悩む', '腕組み'):
        s, g = V.Solver(bones), V.Goal()
        pl, r = Q.Player(s, g, Q.load_gestures(R.POSES)), []
        pl.play(Q.find(ps, name))
        for f in range(49):
            if f % 8 == 0:
                r.append(figure(s, '%s %.2f秒' % (name, f * R.DT), top=40))
            pl.update(R.DT)
            s.step(g, R.DT)
        rows.append(r)
    sheet(rows, out + '/2_姿勢へ移る.png')
    rows = []
    for k in (R.YOUMU, R.CHIBI):
        r = []
        for p in ps:
            s, g = V.Solver(R.skeleton(**k)['bones']), V.Goal()
            pl = Q.Player(s, g, Q.load_gestures(R.POSES))
            pl.play(p)
            for _ in range(90):
                pl.update(R.DT)
                s.step(g, R.DT)
            r.append(figure(s, p['name'], top=40))
        rows.append(r)
    sheet(rows, out + '/3_姿勢の一覧.png')
    deep = []
    for lim, t in ((None, '今の絵だけ'), (R.DEPTH, '膝を前へ曲げた絵がある時')):
        s = V.Solver(R.skeleton(limits=lim, **R.YOUMU)['bones'])
        for dy in (0, 60, 130, 200):
            g = V.Goal()
            g.hips_dy, g.hips_w = dy, 1
            for _ in range(80):
                s.step(g, R.DT)
            deep.append(figure(s, '%s 腰-%d' % (t, dy)))
    sheet([deep[:4], deep[4:]], out + '/4_深くしゃがむ.png')
    chars(ps, out)


def chars(ps, out):
    """絵から測った本物の骨(chars/*/rig/rig.json。無ければ描かない)"""
    real = [(n, r) for n, r in R.rigs()[20:] if not V.Solver(r['bones']).arms[0].lock]
    rows = []
    for n, r in real[::max(1, len(real) // 7)][:7]:
        f, row = 1152 / r['image']['h'], []
        for b in r['bones']:
            b['head'], b['tail'] = [v * f for v in b['head']], [v * f for v in b['tail']]
        for t in ('', '腰を下げる', '悩む', '腕組み', '腰に手', 'しょんぼり', '照れる'):
            s, g = V.Solver(r['bones']), V.Goal()
            pl = Q.Player(s, g, Q.load_gestures(R.POSES))
            pl.play(Q.find(ps, t))
            for _ in range(90):
                pl.update(R.DT)
                if t.startswith('腰を'):
                    g.hips_dy, g.hips_w = .18 * s.U, 1
                s.step(g, R.DT)
            row.append(figure(s, n + ' ' + t, ground=1110))
        rows.append(row)
    if rows:
        sheet(rows, out + '/5_絵から測った骨.png')
