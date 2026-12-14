"""斜めの襟・非対称の裾に対する回帰テスト。キャラ素材は不要。"""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ldformat
import ldshadow


class NeckAndShadow(unittest.TestCase):
    def test_offset_opening(self):
        face,body,neck = np.zeros((3,180,150,4), np.float32)
        face[10:79,20:120,3]=1
        body[80:160,20:120,3]=1
        for y in range(80,110):
            body[y,61:91-(y-80),3]=0
        neck[40:129,71:84,3]=1
        ref=SimpleNamespace(rgb=np.zeros_like(face[:,:,:3]),opaque=np.ones(face.shape[:2],bool))
        ref.rgb[78:112,61:91]=[.9,.72,.67]
        result=ldformat.fit_open_neck(ref,body,face,neck,{})
        self.assertIsNotNone(result)
        self.assertTrue((np.maximum(result[80:110,60:92,3],body[80:110,60:92,3])>.5).all())
        neck[40:129,60:92,3]=1
        self.assertIsNone(ldformat.fit_open_neck(ref,body,face,neck,{}))
        ref.rgb[:]=0
        neck[:]=0
        neck[40:129,71:84,3]=1
        self.assertIsNone(ldformat.fit_open_neck(ref,body,face,neck,{}))

    def test_independent_depth(self):
        body=np.ones((90,110,4),np.float32)
        ref=SimpleNamespace(rgb=body[:,:,:3].copy())
        caster=np.zeros(body.shape[:2],np.float32)
        caster[:30,:]=1
        visible=np.zeros_like(caster,bool)
        for l,depth in [(15,30),(65,20)]:
            visible[30:,l:l+24]=True
            ref.rgb[30:30+depth,l:l+24]*=.75
        m=ldshadow.measure(ref,caster,visible,'skirt')
        layer=ldshadow.make_layer(caster,m)
        ldshadow.skirt_profile(layer,ref,body,caster,visible,m,{})
        self.assertGreater(layer[54,24,3],.8)
        self.assertLess(layer[54,74,3],.1)
        saved=layer.copy()
        ldshadow.skirt_profile(layer,ref,body,caster,visible,{'measured':False},{})
        np.testing.assert_array_equal(layer,saved)


if __name__=='__main__':
    unittest.main()
