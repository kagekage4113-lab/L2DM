"""上下の向き(角度Y)の作り物の組。 python pitch.py キャラ 角度(上がプラス)"""
import sys
from synth import Truth, error, ft, kf, np, ROOT

if __name__ == '__main__':
    ch = ft.Char(ROOT / 'chars' / sys.argv[1]); a = float(sys.argv[2]); T = Truth(ch, a, 1.5, 3, vertical=True)
    src = {f'pitch{round(a):+d}': dict(whole=T.picture())}; rig = ft.make(ch, src); k = rig.keys['pitch'][0]
    print({g: round(float(error(ch, T, k, g)[0]), 1) for g in ch.groups if g != 'neck'}, ft.check(rig, 'pitch'))
    s = ft.sheet(rig, 6, pitch=True); kf.imwrite(sys.argv[3], np.hstack(s))
