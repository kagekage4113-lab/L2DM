"""F01の17枠読み込みとまばたきの回帰テスト。実素材やUnityは不要。"""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ldsplitface as F


def green(h=80, w=100):
    return np.full((h,w,3), F.KEY, np.uint8)


class SplitFace(unittest.TestCase):
    def test_white(self):
        tile, lash = green(), green()
        tile[25:52,20:80] = 228
        tile[29:32,20:80] = 177
        tile[23:27,20:80] = lash[23:27,20:80] = 31
        self.assertEqual(F._clean_tile('white', tile, lash), 240)
        self.assertFalse(F._ink(tile)[23:27].any())
        self.assertTrue((tile[29:32,20:80]==177).all())
        self.assertEqual(F._clean_tile('white', tile, lash), 0)

    def test_distinct_lines(self):
        tile, brow = green(), green()
        tile[15:17,22:69] = brow[15:17,22:69] = 65
        tile[24:26,24:52] = 45
        self.assertEqual(F._clean_tile('fold', tile, brow), 94)
        self.assertTrue((tile[24:26,24:52]==45).all())
        self.assertEqual(F._clean_tile('fold', tile, green()), 0)

    def test_stroke(self):
        t = green()
        self.assertIsNone(F._closed_stroke(t))
        for i in range(20,81):
            y = 41-round((i-50)**2/180)
            t[y-1:y+2,i] = 30
        self.assertGreater(F._closed_stroke(t)['反り'], .05)

    def test_axis_and_unequal_widths(self):
        boxes = {'L':[5,0,60,60], 'R':[85,0,60,60]}
        layers = {name:green(60,150) for name in ('R07','R08')}
        rgb = np.ones((60,150,3),np.float32)
        for x,y in [(35,32),(115,26)]:
            layers['R07'][y-6:y+6,x-5:x+5] = 0
            rgb[y-6:y+6,x-5:x+5] = 0
            layers['R08'][y-6:y-4,x-9:x+9] = 0
            rgb[y-6:y-4,x-9:x+9] = 0
        ref = SimpleNamespace(rgb=rgb,rgba=np.ones((60,150,4)))
        axis=F.reference_axis(ref,boxes,layers)
        self.assertAlmostEqual(axis['傾き'], -6/80)
        rgb.fill(1)
        self.assertIsNone(F.reference_axis(ref,boxes,layers))
        eyes={s:dict(icx=x,icy=30,xa=x-w,xb=x+w,up=np.full(150,10.),lo=np.full(150,50.))
              for s,x,w in [('L',35,10),('R',115,14)]}
        info={'閉じ線':{},'元絵の両眼軸':axis}
        F.fit_blink(eyes,info)
        for e in eyes.values():
            a,b=e['xa'],e['xb']
            self.assertAlmostEqual((e['closed'][b]-e['closed'][a])/(b-a+1),-6/80)
            self.assertTrue(np.isfinite(e['closed']).all())
        self.assertEqual(info['閉じ方']['左右の高低差px'], -6)

    def test_gaze_no_wrap(self):
        iris=np.zeros((4,20),bool)
        iris[:,1:11]=True
        self.assertEqual(F.gaze_bounds(iris,np.ones_like(iris),8),(-1,9))
        self.assertEqual(F.gaze_bounds(iris,np.zeros_like(iris),8),(0,0))


if __name__ == '__main__':
    unittest.main()

