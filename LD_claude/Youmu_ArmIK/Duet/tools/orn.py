# 飾り・布への効き(ornament)を変えたときの、ベルト・袖口・肌の伸びと面積の変わり方
import numpy as np, json
from rd import run, area
from distort import tex, stretch
out={}
sels={'L':[('妖夢の袖口のふち',None)],'M':[('妹紅のベルト',lambda t:(t[:,:,0]-t[:,:,1]>90)&(t[:,:,3]>200))]}
for side in 'LM':
    j=[float(v) for v in open(f'joints_{side}.txt').read().split()]
    for ang in (90,125,135):
        P=[(0,ang,0,1,0,.8,1,1)]+[(0,ang,1,1,0,.8,1,o) for o in (1,.7,.35,0)]
        D=run(side,P,'orn'); T=D['T']; det=D['det']; dt=det[T].mean(1)
        hi=dt>.5; lo=dt<.05
        r0,a0=stretch(D['x'],D['y'],D['P'][0][0],D['P'][0][1],T)
        row=[]
        for k,o in enumerate((1,.7,.35,0)):
            r,a=stretch(D['x'],D['y'],D['P'][k+1][0],D['P'][k+1][1],T)
            # 補正で増えた分(描き込みの多い三角形 / 肌など描き込みの無い三角形)
            row.append(dict(o=o,detail_extra=float(np.abs(np.log(a[hi]/a0[hi])).max()),detail_rmax=float(r[hi].max()),plain_extra=float(np.abs(np.log(a[lo]/a0[lo])).max()),all_rmax=float(r.max()),minA=float((area(D['P'][k+1][0],D['P'][k+1][1],T)/area(D['x'],D['y'],T)).min())))
        out[f'{side}{ang}']=dict(none_detail_rmax=float(r0[hi].max()),ntri_detail=int(hi.sum()),rows=row)
        print(side,ang,'描き込み三角形',int(hi.sum()),'補正なし伸び',round(float(r0[hi].max()),2))
        for r in row: print('   効き',r['o'],'描き込みの面積変化(log)',round(r['detail_extra'],3),'伸び',round(r['detail_rmax'],2),'| 無地の面積変化',round(r['plain_extra'],3),'| 全体の伸び最大',round(r['all_rmax'],2),'最小面積',round(r['minA'],4))
json.dump(out,open('/root/work/youmu/orn.json','w'),ensure_ascii=False,indent=1)
