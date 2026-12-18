# 腕組み(両腕を体の前で交差)で、奥の腕・手が手前の腕や体のすき間から見えないか
import sys; sys.path.insert(0,'/root/work/youmu/expose'); from vis_st import *
def hand_rgba(arm,u,p1,k=1.):
    ur=math.radians(u); fr=math.radians(arm.REST-p1); E2=arm.S+k*R2(arm.E-arm.S,ur); W2=E2+R2(arm.W-arm.E,ur+fr)
    A=math.radians(u+arm.REST-p1); c,sn=math.cos(-A),math.sin(-A); tx,ty=-(W2[0]-OX),-(W2[1]-OY)
    M=(c,-sn,c*tx-sn*ty+arm.W[0]-arm.hxy[0], sn,c,sn*tx+c*ty+arm.W[1]-arm.hxy[1])
    return arm.hand.transform((CW,CH),Image.AFFINE,M,resample=Image.BILINEAR)
def full(im):  # 解析の窓 → 全体の絵
    W0,H0=1728,2304; f=Image.new('RGBA',(W0,H0)); f.alpha_composite(im,(OX,OY)); return f
def one(arm,u,p,k):
    im=rgba(arm.side,u,p,k); h=hand_rgba(arm,u,p,k); out=Image.new('RGBA',(CW,CH)); out.alpha_composite(im); out.alpha_composite(h); return full(out)
