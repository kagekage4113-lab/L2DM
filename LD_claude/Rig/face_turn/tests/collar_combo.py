"""顔の横向き(faceturn)と、首の傾き・襟の補正(neckspine / LDRigCollar)を同時に使った時の、襟と首のすき間・裏返りを数える。

  python collar_combo.py キャラ [出力.png]     順番は Unity と同じ: 首の骨で曲げて襟に留めた網を、顔の向きがもう一度曲げる"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT / 'LD_claude/Rig/legs/tools'), str(ROOT / 'ld'), str(ROOT / 'LD_claude/Rig/face_turn/tests')]
import cv2   # noqa: E402
import numpy as np   # noqa: E402
import avatar as AV   # noqa: E402
import check_all as CK   # noqa: E402
import view as V   # noqa: E402
import synth   # noqa: E402
from rig import faceturn as ft, keyform as kf   # noqa: E402


class Turned(AV.Avatar):
    rig, yaw = None, 0.

    def layers(self, legs=None, sp=(0, 0), nk=(0, 0), scale=.6, crop=None, force=False):
        x0, y0, x1, y1 = crop or (0, 0, self.ls.W, self.ls.H); W, H = int((x1 - x0) * scale), int((y1 - y0) * scale); chest, head = self.motion(sp, nk); ch = self.rig.ch
        rows = []
        for it, q, t, uv, pm, al in self.rig.layers(self.yaw, 0.):
            if it['name'] == 'neck':
                p = self.bent['neck']; P = self.neck(np.radians(nk)) if any(nk) else p.c.P0
                Q = self.rig.move('neck', P.astype(float), self.yaw, 0.) if self.yaw else P
                self.flips = int((area(Q, p.c.tris) * area(p.c.P0, p.c.tris) <= 0).sum()); rows.append(('neck', V.draw((W, H), p.tex, p.G, Q @ chest[:2, :2].T + chest[:2, 2], p.c.tris, p.key, scale, (x0, y0)), it['order'])); continue
            up = it['group'] in ch.groups or (it.get('parent') or '').split('/')[0] in ('head', 'face'); M = head if up else np.eye(3); c = np.zeros((H, W, 4), np.float32)
            kf.draw_mesh(c, (q @ M[:2, :2].T + M[:2, 2] - [x0, y0]) * scale, t, uv, pm, al); c[..., :3] /= 255
            c = c[..., [2, 1, 0, 3]]; rows.append((it['name'], c, it['order']))
        for n, c, o in rows:
            yield o, n, c


def area(P, t):
    a, b, c = P[t[:, 0]], P[t[:, 1]], P[t[:, 2]]; return (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])


def main():
    name = sys.argv[1]; ch = ft.Char(ROOT / 'chars' / name); src = ft.load_sources(ch)
    rig = ft.make(ch, src, log=lambda *_: None) if src else synth.run(name, 'whole', 30., 1, log=lambda *_: None)[3]
    A = Turned(name, tempfile.mkdtemp()); A.rig = rig; ks = [k['angle'] for k in rig.keys['yaw']]; pics = []; bad = 0
    print(name, '襟の上端', A.J['neck']['top'], '顔の向きで首が動かなくなる高さ', ft.collar_top(ch))
    for y in [0.] + ks:
        A.yaw = y; row = []
        for d in (0, 30, -30):
            g = []
            for on in (0., 1.):
                A.collar = on; g.append(CK.gap(A, d)); 
            row.append(f'傾き{d:+d}度 すき間 {g[0]}→{g[1]} 裏返り {A.flips}'); bad += A.flips
            c = [int(ch.ax - 1.9 * ch.R), int(ch.chin - 2.6 * ch.R), int(ch.ax + 1.9 * ch.R), int(ch.chin + 1.1 * ch.R)]; im = A.draw(nk=(d / 2, d / 2), scale=1., crop=c); pics.append(np.clip((im[..., :3] + (1 - im[..., 3:]) * np.array([.7, .78, .86])) * 255, 0, 255).astype(np.uint8)[..., ::-1])
        print(f'  顔{y:+.0f}度  ' + ' / '.join(row))
    if len(sys.argv) > 2:
        kf.imwrite(sys.argv[2], np.vstack([np.hstack(pics[i:i + 3]) for i in range(0, len(pics), 3)]))
    sys.exit(bool(bad))


if __name__ == '__main__':
    main()
