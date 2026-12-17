# 上腕の内側の縁がどれだけ寄ったか(肘からの距離ごと)。120度。妖夢 左 と 妹紅
import numpy as np, matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from width import inner_width
import re
fp=re.search(r"'([^']+\.ttf)'",open('common.py').read()).group(1)
fm.fontManager.addfont(fp); plt.rcParams['font.family']=fm.FontProperties(fname=fp).get_name()
fig,axs=plt.subplots(1,2,figsize=(11,4.2),dpi=110)
res={}
for ax,(side,name) in zip(axs,(('L','妖夢 左'),('M','妹紅 長袖'))):
    for pl,lab,c in ((None,'補正なし','#999999'),(0,'前回(引き込み0)','#4a7bd0'),(.5,'今回の標準(0.5)','#d0543a'),(1,'引き込み1','#e8a33a')):
        s=(0,120,0,.35,0,.8,1,.5,0) if pl is None else (0,120,1,.35,0,.8,1,.5,pl)
        w,r=inner_width(side,[s],tag='pp'); x=np.arange(.25,5,.5)
        ax.plot(x,-w[0],'-o',color=c,label=lab,ms=4); res[f'{side},{lab}']=[round(float(v),1) for v in -w[0]]
    ax.set_title(f'{name}・肘120度'); ax.set_xlabel('肘からの距離(肘の太さの半分の何倍か)  → 肩'); ax.set_ylabel('内側の縁が寄った量 (px)')
    ax.grid(alpha=.3); ax.set_ylim(bottom=0)
axs[0].legend()
fig.tight_layout(); fig.savefig('/root/work/youmu/pull_profile.png')
import json; json.dump(res,open('/root/work/youmu/pull_profile.json','w'),ensure_ascii=False,indent=1)
print(res)
