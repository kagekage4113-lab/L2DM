"""Run with python -B ld/tools/regress_eye_anchor.py. No character assets needed."""
import unittest, sys
from pathlib import Path
import numpy as np
import cv2
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import ldanchor as A

def fixture():
    z=np.zeros((160,266),'f')
    face=cv2.ellipse(z.copy(),(133,80),(122,77),0,0,360,1,-1)
    def layer(a):
        return np.dstack([np.full((*z.shape,3),.14,'f'),a])
    u=cv2.ellipse(z.copy(),(79,88),(36,27),0,200,343,1,6)
    cv2.line(u,(48,76),(38,70),1,4)
    v=cv2.line(z.copy(),(68,111),(92,111),1,2)
    p=cv2.ellipse(z.copy(),(82,86),(18,24),0,0,360,1,-1)
    rgb=np.full((*z.shape,4),[.99,.86,.78,1.],'f')
    rgb[(u+v+p)>0,:3]=.14
    rgb[70:77,47:113,:3]=np.where((u+p)[70:77,47:113,None]>0,.14,.89)
    return rgb,face,layer(p),layer(np.fliplr(p)),layer(u),layer(v)

class Placement(unittest.TestCase):
    def test_clean_and_recovery(self):
        r,f,i,o,u,d=fixture()
        for s in ['L','R']:
            a,b,info=A.fit_eye(r,f,i,o,u,d,s)
            self.assertIs(a,u,info);self.assertIs(b,d,info)
            for dx,dy in [(8,10),(-11,-8),(0,33)]:
                l=np.roll(u,(dy,dx),(0,1));low=np.roll(d,(dy,dx),(0,1))
                a,b,info=A.fit_eye(r,f,i,o,l,low,s)
                self.assertEqual(info['upper']['status'],'move',info)
                np.testing.assert_array_equal(a[...,3],u[...,3])
                np.testing.assert_array_equal(b[...,3],d[...,3])
            r,f,i,o,u,d=[np.ascontiguousarray(np.fliplr(x)) for x in (r,f,i,o,u,d)]
    def test_missing_and_invalid(self):
        r,f,i,o,u,d=fixture()
        for face,p,q in [(f,None,o),(f,i,i),(f,o,i),(f,i*0,o),(f*0,i,o)]:
            a,b,info=A.fit_eye(r,face,p,q,u,d,'L')
            self.assertIs(a,u);self.assertIs(b,d)
            self.assertIn('status',info)
    def test_no_evidence(self):
        r,f,i,o,u,d=fixture()
        r[...,:3]=.95
        a,b,info=A.fit_eye(r,f,i,o,u,None,'L')
        self.assertIs(a,u);self.assertIsNone(b)
    def test_sparse(self):
        r,f,i,o,u,d=fixture()
        d[...,3]=0;d[94:96,52:54,3]=1
        a,b,info=A.fit_eye(r,f,i,o,u,d,'L')
        self.assertIs(b,d)
        self.assertIs(i,A.reconnect(r,f,u,i,info))
    def test_reconnect(self):
        r,f,i,o,u,d=fixture()
        p=np.roll(i,11,0)
        info={'upper':{'status':'move'}}
        fixed=A.reconnect(r,f,u,p,info)
        self.assertEqual(info['iris']['shift'],[0,-11])
        np.testing.assert_array_equal(fixed[...,3],i[...,3])
        self.assertIs(A.reconnect(r,f,u,p,{}),p)
if __name__=='__main__':unittest.main()
