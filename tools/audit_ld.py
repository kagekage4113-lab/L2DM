"""LD snapshot audit. Reads the working files and writes UTF-8 CSV only to --output."""
import argparse, csv, hashlib, json, re, sys
from pathlib import Path

def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def same(a,b):
    if not b.is_file() or a.stat().st_size!=b.stat().st_size:
        return False
    return hashlib.sha256(a.read_bytes()).digest()==hashlib.sha256(b.read_bytes()).digest()

def run(home,dest):
    sys.path.insert(0,str(home/'ld'))
    import ld_ui as ui, ldquality as q, ldfour
    ui.CHARS=str(home/'chars')
    rules=q.limits()
    voices=read(home/'ld/test_voices.json') if (home/'ld/test_voices.json').exists() else {}
    assets=home/'unity_test/Assets'
    rows=[]; options=[]; metrics=[]; errors=[]
    for d in sorted((home/'chars').iterdir()):
        if not d.is_dir():continue
        n=d.name
        if not (d/'spec.json').is_file():
            errors.append([n,'specなし・対象外']);continue
        try:
            spec,requests=ui.requests_info(n)
            st=ldfour.status(d) if (d/'face4').is_dir() else {}
            active=bool(st.get('active'))
            if active:ldfour.active(d)
            relevant=[r for r in requests if not (r['rid']=='F01' and active)]
            missing=[r['rid'] for r in relevant if not r['optional'] and not r['files']]
            for k,v in spec.items():
                if k in ('name','display') or k.endswith(('prompt','note','desc')):continue
                if k in ('accessories','sway'):v=[{a:b for a,b in it.items() if a!='desc'} for it in v]
                options.append([n,k,json.dumps(v,ensure_ascii=False)])
            o=d/'out'; report=o/'report.md'; raw=report.read_text(encoding='utf8') if report.is_file() else ''
            face='4枠' if active else ('固定17枠' if '"固定17枠": true' in raw else ('従来' if raw else '未確認'))
            mode='5枚' if spec.get('five_images') else spec.get('format','v1')
            f=[d/'gemini'/x for r in relevant for x in r['files']]+[d/'source/立ち絵.png',d/'spec.json']
            newer=[p.name for p in f if report.exists() and p.exists() and p.stat().st_mtime_ns>report.stat().st_mtime_ns]
            if active and ldfour.pending(d):newer.append('face4')
            voice=('仮' if voices[n].get('provisional') else '設定') if n in voices else '共通/未設定'
            if (assets/'Resources/LDTestVoices'/(n+'.wav')).exists():voice+='/WAV'
            src=o/'unity';dst=assets/'LD'/n
            files=[p for p in src.rglob('*') if p.is_file() and p.suffix in ('.png','.json')]
            diff=sum(not same(p,dst/p.relative_to(src)) for p in files)
            state='未出力' if not files else ('未配置' if not dst.exists() else ('差あり' if diff else '出力分一致'))
            rig=read(src/'Layout/ld_rig.json') if (src/'Layout/ld_rig.json').exists() else {}
            warnings=[];score={};holes='';outside='';status='出力なし'
            if (o/'check_合成.png').is_file():
                try:
                    calc=q.judge(q.measure(d),rules)
                    status='再採点'
                    warnings=calc['warnings']
                    holes=calc['holes'];outside=calc['outside']
                    for r in calc['rows']:
                        score[r['key']]=r.get('score')
                        metrics.append([n,r['key'],r['label'],r['metric'],r.get('score'),r.get('limit'),r['status'],r.get('reason','')])
                except Exception as e:
                    status='計測不可';errors.append([n,str(e)])
            cloth=' / '.join(re.findall(r'"([^"]+)"\s*:\s*"試験に不合格"',raw))
            rows.append([n,spec.get('display'),mode,face,','.join(missing),status,','.join(newer),score.get('whole'),score.get('white_L'),score.get('white_R'),len(warnings) if score else '',','.join(warnings),state,diff if files else '',len(rig.get('elbows',[])) if rig else '',len(rig.get('hair',[])) if rig else '',len(rig.get('sway',[])) if rig else '',cloth,voice,holes,outside])
        except Exception as e:
            errors.append([n,type(e).__name__+': '+str(e)])
    dest.mkdir(parents=True,exist_ok=True)
    for key,header,data in [
        ('characters','ID 表示名 方式 顔 UI未登録 測定 出力より新しい入力 全体色 白目左 白目右 警告数 要確認 Unity素材 出力との差分数 肘数 髪数 揺れ数 布試験不合格 音声 空白px 外側px',rows),
        ('settings','ID 設定 値',options),
        ('quality','ID 部位 表示名 尺度 値 閾値 判定 補足',metrics),
        ('issues','ID 内容',errors)]:
        with (dest/(key+'.csv')).open('w',newline='',encoding='utf-8-sig') as fp:
            w=csv.writer(fp);w.writerow(header.split());w.writerows(data)
    print('characters',len(rows),'measured',sum(r[5]=='再採点' for r in rows),'notes',errors)
    return 1 if any('specなし' not in r[1] for r in errors) or not rows else 0

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    sys.exit(run(a.root.resolve(),a.output.resolve()))
