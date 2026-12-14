"""独立したテスト。キャラの素材やUnityは不要。"""
import sys, unittest
from pathlib import Path
from types import SimpleNamespace
import cv2
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import ldeyearea as A

def inputs(size=128, angle=0, lower=True, flip=False):
    lash=np.zeros((128,128),np.float32)
    cv2.ellipse(lash,(64,65),(40,26),0,190,349,1.,6)
    cv2.line(lash,(25,61),(35,76),1.,5)
    cv2.line(lash,(26,59),(12,54),1.,3)
    lo=np.zeros_like(lash)
    cv2.line(lo,(50,91),(76,91),1.,2)
    iris=np.zeros_like(lash)
    cv2.ellipse(iris,(67,65),(23,26),0,0,360,1.,-1)
    m=cv2.getRotationMatrix2D((64,64),angle,size/128)
    m[:,2]+=.5*size-64
    def layer(alpha):
        a=cv2.warpAffine(alpha,m,(size,size))
        if flip:a=a[:,::-1]
        return np.dstack([np.zeros((size,size,3),'f'),a])
    ref=SimpleNamespace(rgba=np.full((size,size,4),[1.,.84,.72,1.],np.float32))
    return ref,layer(lash),layer(iris),layer(lo) if lower else None,-1 if flip else 1

class TestArea(unittest.TestCase):
    def test_opening(self):
        for side in (False,True):
            for angle in (-20,0,20):
                for size in (64,128,256):
                    for line in (True,False):
                        with self.subTest(size=size,angle=angle,lower=line,flip=side):
                            args=inputs(size,angle,line,side)
                            w,log=A.select(*args,None)
                            self.assertIsNotNone(w,log)
                            self.assertTrue(np.isfinite(w).all())
                            a=w[...,3]>.5
                            self.assertEqual(cv2.connectedComponents(a.astype('uint8'))[0],2)
                            self.assertTrue(a[size//2,size//2])
                            v=np.maximum.accumulate(a,0)&np.maximum.accumulate(a[::-1],0)[::-1]
                            self.assertFalse((v&~a).any())
                            self.assertLess(float(np.max((w[...,0]-w[...,2])[a])),.06)
    def test_source_independent(self):
        args=inputs(128,18)
        a,_=A.region(*args,guide=False)
        args[0].rgba[:]=[.7,.1,.15,1.]
        b,_=A.region(*args,guide=False)
        np.testing.assert_array_equal(a[...,3],b[...,3])
    def test_no_lash_or_iris(self):
        for index in (1,2):
            args=inputs()
            args[index][:]=0.
            w,log=A.select(*args,None)
            self.assertIsNone(w)
            self.assertFalse(log['採用'])
    def test_inner_gap_and_tint(self):
        im=np.zeros((40,48,4),'f')
        im[5:34,8:37]=1.
        im[18:20,20:25]=0.
        im[13:17,17:19]=[1.,.88,.79,1.]
        fixed=A._seal(im,{})
        self.assertEqual(fixed[19,21,3],1.)
        self.assertEqual(fixed[15,17,2],1.)
        self.assertEqual(im[19,21,3],0.)

if __name__=='__main__':unittest.main()
