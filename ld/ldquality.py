"""LDの部位別検査。出力済みPNGとLayoutだけを使い、再ビルドせず再測定できる。"""
from pathlib import Path
import json
import os
import tempfile

BASE = Path(__file__).resolve().parent
LIMIT_FILE = BASE / 'quality_limits.json'
DEFAULTS = {
    'whole': 90, 'outline': 80, 'eye': 66, 'brow': 80, 'mouth': 80,
    'front': 80, 'side': 75, 'back': 75, 'clothes': 95, 'gaze': 8,
    # 白目・黒目(左右別、ldeyecheck.py)
    'wiou': 50, 'wover': 12, 'wmiss': 12, 'wcolor': 12,
    'iiou': 45, 'ishift': 12, 'ifront': 20,
}
LABELS = dict(whole='全体', outline='顔の輪郭', eye='目', brow='眉', mouth='口',
              front='前髪', side='横髪', back='後ろ髪', clothes='衣装・体', gaze='瞳の欠け',
              wiou='白目の形', wover='白目のはみ出し', wmiss='白目の欠け', wcolor='白目の色の差',
              iiou='黒目の形', ishift='黒目の中心のずれ', ifront='正面の黒目の欠け')
# この値を超えたら要確認(ほかは下回ったら要確認)
UPPER = {'gaze', 'wover', 'wmiss', 'wcolor', 'ishift', 'ifront'}
# 単位(表示用)。無い物は %
UNITS = {'wcolor': 'ΔE'}
METRICS = dict(wiou='IoU', wover='元絵の白目比', wmiss='元絵の白目比', wcolor='ΔE（中央値）',
               iiou='IoU', ishift='目の幅比', ifront='元絵の黒目比')
EYE_KEYS = ['wiou', 'wover', 'wmiss', 'wcolor', 'iiou', 'ishift', 'ifront']
GROUPS = ['whole','outline','eye_L','eye_R','brow_L','brow_R','mouth','front','side_L','side_R','back','clothes']
START = '<!-- LD-quality -->'
END = '<!-- /LD-quality -->'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path, text):
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as f:
        f.write(text)
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def save(path, data):
    write(path, json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+'\n')


def validate(values):
    # 以前に保存した設定(新しい項目が無い)は既定値で補う。知らない項目は受け付けない
    if isinstance(values, dict) and set(values) <= set(DEFAULTS):
        values = {**DEFAULTS, **values}
    if not isinstance(values, dict) or set(values) != set(DEFAULTS):
        raise ValueError('部位別の基準が不足しているか、設定名が不正です。')
    if any(type(v) not in (int, float) or not 0 <= v <= 100 for v in values.values()):
        raise ValueError('判定基準は0〜100の数値で指定してください。')
    return dict(values)


def limits():
    return validate({**DEFAULTS, **read(LIMIT_FILE)}) if LIMIT_FILE.exists() else DEFAULTS.copy()


def label(key):
    name, _, side = key.partition('_')
    return LABELS[name]+{'L':'（画面左）','R':'（画面右）','':''}[side]


def group(name):
    if name == 'face_base': return 'outline'
    if name.startswith(('eye_white_', 'eye_iris_', 'eye_lash_', 'eye_lower_')): return 'eye_'+name[-1]
    if name.startswith('brow_'): return name
    if name == 'mouth': return 'mouth'
    if name.startswith('hair_front'): return 'front'
    if name.startswith('hair_back'): return 'back'
    if name.startswith('hair_side_'): return 'side_'+name.split('_')[2]
    if name in ('body','body_front','collar_back','skirt_inside') or name.startswith(('sway_', 'forearm_')):
        return 'clothes'
    return None


def gaze_test(e, iris, white):
    """Unityに渡す白目とまぶたで瞳を切る。移動前から隠れている部分は欠けに数えない。"""
    import numpy as np
    if iris is None or white is None or not iris.any() or not white.any():
        return {'reason':'瞳または白目を検出できません'}
    y = np.arange(e['h'])[:, None]
    m = white & (y >= np.asarray(e['up'])) & (y < np.asarray(e['lo']))
    iy, ix = np.nonzero(iris)
    def visible(dx):
        x = ix + dx
        keep = (x >= 0) & (x < e['w'])
        return int(m[iy[keep],x[keep]].sum())
    base = visible(0)
    if not base: return {'reason':'正面で瞳が見えません'}
    offsets = [max(-4, int(e['gazeMinX'])), min(4, int(e['gazeMaxX']))]
    if not any(offsets): return {'reason':'視線の可動範囲がありません'}
    counts = [visible(dx) for dx in offsets]
    return dict(total=len(ix), neutral=base, dx=offsets, visible=counts,
                loss=round(100 * max(0,base-min(counts)) / base, 2))


def measure(cdir, whole=None):
    import cv2
    import numpy as np
    from PIL import Image
    c = Path(cdir)
    out = c/'out'
    unity = out/'unity'
    layout = read(unity/'Layout/rough_layout.json')
    face = read(unity/'Layout/ld_face.json')
    spec = read(c/'spec.json')
    def rgba(p):
        with Image.open(p) as im: return np.asarray(im.convert('RGBA'))
    ref = rgba(c/'source/立ち絵.png')
    comp = rgba(out/'check_合成.png')
    h,w = ref.shape[:2]
    if comp.shape != ref.shape or (w,h) != (layout['canvasW'],layout['canvasH']):
        raise ValueError('元絵と出力のサイズが違います。作り直してください。')
    actual, expected = comp[:,:,3]>127, ref[:,:,3]>127
    both = actual & expected
    ok = both & (cv2.absdiff(comp[:,:,:3], ref[:,:,:3]).max(2) <= 25)
    # 手前の部品で隠れた画素を二重採点しない。影は合成色にのみ反映する。
    owner = np.zeros((h,w),np.uint8)
    present, eye_layers, boxes = set(), {}, {}
    for it in sorted(layout['items'], key=lambda i:i['order']):
        n = it['name']
        if not it.get('active',True) or n.startswith('shadow_'): continue
        mask = rgba(unity/'Parts'/(it['png']+'.png'))[:,:,3] > 127
        x,y = it['x'],it['y']
        ph,pw = mask.shape
        key = group(n)
        if key: present.add(key)
        if n.startswith(('eye_iris_', 'eye_white_')): eye_layers[n] = mask
        if key == 'outline':
            radius = max(2,round(.016*pw))
            inner = cv2.erode(mask.astype('uint8'),np.ones((2*radius+1,)*2,'uint8'),borderValue=0)
            face_edge = mask & ~inner.astype(bool)
        dst = owner[y:y+ph,x:x+pw]
        dst[mask] = 0
        if key in GROUPS:
            dst[face_edge if key=='outline' else mask] = GROUPS.index(key)+1
    # 眉・閉じた口は1pxのずれでも単純な色比較がほぼ0になる。輪郭線を双方から照合する。
    def edges(image):
        mono = cv2.cvtColor(image, cv2.COLOR_RGBA2GRAY)
        return cv2.Canny(cv2.GaussianBlur(mono,(3,3),.65),30,75)>0
    ref_edge, comp_edge = edges(ref), edges(comp)
    radius = max(1, min(5,round(np.mean([e['w'] for e in face['eyes']])*.024))) if face['eyes'] else 2
    def line_score(m):
        x,y,pw,ph = cv2.boundingRect(m.astype('uint8'))
        area = np.s_[max(y-2*radius,0):y+ph+2*radius, max(x-2*radius,0):x+pw+2*radius]
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*radius+1,)*2)
        def near(points):
            return cv2.dilate(points.astype('uint8'),kernel)>0
        band = near(m[area])
        a,b = ref_edge[area] & band, comp_edge[area] & band
        if not a.any() and not b.any(): return None
        if not a.any() or not b.any(): return 0.
        recall = (a & near(b)).sum()/a.sum()
        precision = (b & near(a)).sum()/b.sum()
        return round(float(200*recall*precision/max(1e-8,recall+precision)),2)
    rows = []
    for index,key in enumerate(GROUPS,1):
        m = both if key=='whole' else owner==index
        count = int(m.sum())
        hits = int(np.count_nonzero(m & ok))
        row = dict(key=key, label=label(key), pixels=count, score=None)
        if key=='whole' and whole is not None:
            row['score'] = round(float(whole)*100, 2)
        elif count >= 8:
            row['score'] = round(100*hits/count, 2)
        row['metric'] = '色'
        if (key in ('outline','mouth') or key.startswith('brow_')) and count>=8:
            row.update(metric='線', color=row['score'], score=line_score(m), tolerance=radius)
        if row['score'] is None:
            missing = key not in present
            required = key in ('whole','outline','mouth','clothes','front','back') or key.startswith('eye_')
            if key in ('front','back') and spec.get('hair') is False: required=False
            row['reason'] = ('未検出' if required else '対象なし') if missing else ('線を検出できません' if count>=8 else '見える範囲が小さい')
            row['missing'] = (required and missing) or count>=8
        rows.append(row)
    for e in face['eyes']:
        side = e['name']
        boxes[side] = [e[k] for k in ('x','y','w','h')]
        g = gaze_test(e,eye_layers.get('eye_iris_'+side),eye_layers.get('eye_white_'+side))
        rows.append(dict(key='gaze_'+side,label=label('gaze_'+side), score=g.get('loss'),metric='欠け',gaze=g,reason=g.get('reason')))
    eyes, image, notes = eye_rows(c)
    rows += eyes
    return dict(rows=rows,boxes=boxes,canvas=[w,h],holes=int((expected & ~actual).sum()),
                outside=int((actual & ~expected).sum()), eyes_image=image, eye_notes=notes,
                eyes_source='書き出しデータからの推定（Unityでの撮影値ではない）')


def eye_rows(c):
    """白目・黒目の左右別の行。検査だけが失敗しても他の判定とビルドは続ける。"""
    try:
        import ldeyecheck
        res = ldeyecheck.measure(str(c), image_dir=str(c/'out'))
    except Exception as exc:   # 目の検査の失敗で部位別判定全体を止めない
        res = {'eyes': {sd: dict(status='測定不可', notes=[f'目の検査ができませんでした（{type(exc).__name__}: {exc}）']) for sd in 'LR'}}
    rows, notes = [], {}
    for sd in ('L', 'R'):
        r = res['eyes'].get(sd) or dict(status='測定不可', notes=['書き出しデータにこの目が無い'])
        w, col, i = r.get('white') or {}, r.get('white_color') or {}, r.get('iris') or {}
        st = r.get('status', '測定不可')
        def row(key, score, detail=None, reason=None, state=None):
            state = state or st
            if state != '測定済み': score, reason = None, reason or state
            return dict(key=key+'_'+sd, label=label(key+'_'+sd), score=None if score is None else round(float(score), 2),
                        metric=METRICS[key], eye=detail or {}, reason=reason, eyestate=state)
        pct = lambda v: None if v is None else 100*v
        wd = dict(src_px=w.get('src_px'), out_px=w.get('out_px'), over_px=w.get('over_px'), miss_px=w.get('miss_px'),
                  over_where=w.get('over_where'), miss_where=w.get('miss_where'))
        rows += [row('wiou', pct(w.get('iou')), wd),
                 row('wover', pct(w.get('over')), wd),
                 row('wmiss', pct(w.get('miss')), wd)]
        cs = st if st != '測定済み' or col.get('dE_median') is not None else '測定不可'
        rows.append(row('wcolor', col.get('dE_median'), dict(px=col.get('px'), dE_p90=col.get('dE_p90')), col.get('reason'), cs))
        ist = '測定済み' if st == '要目視' and i else st   # 白目が小さいだけなら黒目は測る
        ist = i.get('status', ist) if ist == '測定済み' else ist
        idt = dict(src_px=i.get('src_px'), out_px=i.get('out_px'), shift_px=i.get('shift_px'))
        rows += [row('iiou', pct(i.get('iou')), idt, state=ist),
                 row('ishift', pct(i.get('shift')), idt, state=ist),
                 row('ifront', pct(i.get('front_miss')), idt, state=st if st == '測定不可' else '測定済み')]
        notes[sd] = list(r.get('notes', []))
    return rows, res.get('image'), notes


def judge(data, rules):
    warnings = []
    rules = {**DEFAULTS, **rules}
    for row in data['rows']:
        k = row['key'].split('_')[0]
        limit = rules[k]
        row['limit'] = limit
        row['upper'] = k in UPPER
        value = row['score']
        if value is None:
            if row.get('eyestate') in ('測定不可', '要目視'):   # 目の検査で測れなかった所。警告にもせず、ビルドも止めない
                status = row['eyestate']
            else:
                status = '要確認' if row.get('missing') or k=='gaze' else '対象外'
        else:
            bad = value>limit if k in UPPER else value<limit
            status = '要確認' if bad else '基準内'
        row['status'] = status
        if status=='要確認': warnings.append(row['label'])
    keys = {r['key'] for r in data['rows']}
    data['unmeasured'] = sorted({k for k in EYE_KEYS for sd in 'LR' if f'{k}_{sd}' not in keys})   # 以前の結果には無い項目
    data['warnings'] = warnings
    return data


def value_text(r):
    """表の測定値の文字"""
    if r['score'] is None: return r.get('reason') or '未測定'
    return f"{r['score']:g}" + (' ΔE' if UNITS.get(r['key'].split('_')[0]) == 'ΔE' else '%')


def limit_text(r):
    k = r['key'].split('_')[0]
    unit = ' ΔE' if UNITS.get(k) == 'ΔE' else '%'
    return f"{r['limit']:g}{unit}{'以下' if r.get('upper', k in UPPER) else '以上'}"


def where_text(d):
    if not d: return ''
    tot = sum(d.values())
    t = [f'{k}{v}px' for k, v in sorted(d.items(), key=lambda t: -t[1]) if v and v >= .25*tot]
    return '・'.join(t[:2])


def markdown(data):
    lines = [START,'## 部位別の一致率','',
             ('**要確認**　'+'、'.join(data['warnings'])) if data['warnings'] else '判定できた部位はすべて基準内です。',
             '', '| 部位 | 指標 | 測定値 | 基準 | 判定 |', '|---|---|---:|---:|---|']
    eye = [r for r in data['rows'] if r['key'].split('_')[0] in EYE_KEYS]
    for r in data['rows']:
        if r in eye: continue
        g = r.get('gaze')
        val = value_text(r)
        if r.get('tolerance'): val += f"（許容 {r['tolerance']}px、色 {r['color']:g}%）"
        if g and 'neutral' in g:
            val += '（正面 {}、左{}px {}、右{}px {}）'.format(g['neutral'],abs(g['dx'][0]),g['visible'][0],g['dx'][1],g['visible'][1])
        lines.append(f"| {r['label']} | {r['metric']} | {val} | {limit_text(r)} | {r['status']} |")
    lines += ['', '全体は従来の色一致率。色は書き出し後の見える範囲で元絵とのRGB各成分差が25/255以内の割合。衣装は肌を含む体と布を集計。顔の輪郭・眉・口は近くの線を双方向で照合したF1値。下の単体パーツの値には隠れる領域も含みます。',
              '瞳の欠けは正面の可視画素数に対し、左右に最大4px動かしたときの減少率の大きい方。Unity用の白目とまぶたから推定。']
    lines += ['', '### 白目・黒目（左右別）', '']
    if eye:
        lines += ['合成側は'+data.get('eyes_source', '書き出しデータからの推定')+'。左右は画面から見た向き。', '',
                  '| 項目 | 画面左 | 画面右 | 基準 |', '|---|---|---|---:|']
        for k in EYE_KEYS:
            rs = {r['key'][-1]: r for r in eye if r['key'].split('_')[0] == k}
            if not rs: continue
            cells = []
            for sd in 'LR':
                r = rs.get(sd)
                if not r: cells.append('未測定'); continue
                if r['score'] is None:
                    why = r.get('reason')
                    cells.append(f"**{r['status']}**" + (f"（{why}）" if why and why != r['status'] else '')); continue
                t = value_text(r)
                d = r.get('eye') or {}
                if k == 'wover' and r['score'] is not None and d.get('over_px'): t += f"（{d['over_px']}px：{where_text(d.get('over_where'))}）"
                if k == 'wmiss' and r['score'] is not None and d.get('miss_px'): t += f"（{d['miss_px']}px：{where_text(d.get('miss_where'))}）"
                if k == 'wiou' and r['score'] is not None: t += f"（元絵 {d.get('src_px')}px／合成 {d.get('out_px')}px）"
                if k == 'ishift' and r['score'] is not None and d.get('shift_px'): t += f"（横 {d['shift_px'][0]:+g}px、縦 {d['shift_px'][1]:+g}px）"
                if k == 'wcolor' and r['score'] is not None: t += f"（共通 {d.get('px')}px）"
                cells.append(t + ('' if r['status'] in ('基準内',) else f" **{r['status']}**"))
            any_r = next(iter(rs.values()))
            lines.append(f"| {LABELS[k]} | {cells[0]} | {cells[1]} | {limit_text(any_r)} |")
        for sd, ns in (data.get('eye_notes') or {}).items():
            for n in ns: lines.append(f"- {'画面左' if sd=='L' else '画面右'}の目: {n}")
        lines += ['', '白目のはみ出し・欠けは元絵の白目の面積に対する割合。縁の1pxのずれと、黒目のある所（元絵・合成のどちらか）は数えない。'
                  '黒目のずれは中心の距離を目の幅で割った値。正面の黒目の欠けは元絵で見えている黒目のうち、正面の合成で見えない割合（視線を動かして増える分は「瞳の欠け」）。']
        if data.get('eyes_image'): lines.append(f"確認画像: {data['eyes_image']}（元絵／元絵から取り出した白目・黒目／合成／白目の差／黒目の差）")
    else:
        lines.append('未測定（この結果は白目・黒目の判定を入れる前に作られました。作り直すと測ります）')
    lines.append(END)
    return '\n'.join(lines)


def annotate(report,data):
    report = report.replace('## 要確認: なし','## その他の要確認事項（なし）')
    if START in report and END in report:
        return report.split(START,1)[0]+markdown(data)+report.split(END,1)[1]
    key = '\n## パーツごと'
    i = report.find(key)
    if i < 0: i = len(report)
    return report[:i]+'\n'+markdown(data)+'\n'+report[i:]


def record(out, data, report):
    text = annotate(report,data)
    save(out/'quality.json',data)
    write(out/'report.md',text)
    return text



if __name__ == '__main__':
    # 作り直さずに測り直す: python ldquality.py <キャラのフォルダ>...（out/ に quality.json と report.md を書く）
    import sys
    for arg in sys.argv[1:]:
        c = Path(arg)
        out = c/'out'
        whole = None
        try:
            old = read(out/'quality.json')
            whole = next((r['score'] / 100 for r in old.get('rows', []) if r['key'] == 'whole' and r['score'] is not None), None)
        except (OSError, ValueError):
            pass
        rep = (out/'report.md').read_text(encoding='utf-8') if (out/'report.md').exists() else ''
        data = judge(measure(c, whole), limits())
        record(out, data, rep)
        print(c.name, '要確認:', '、'.join(data['warnings']) or 'なし')
