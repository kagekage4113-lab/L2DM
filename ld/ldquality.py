"""LDの部位別検査。出力済みPNGとLayoutだけを使い、再ビルドせず再測定できる。"""
from pathlib import Path
import json
import os
import tempfile

BASE = Path(__file__).resolve().parent
LIMIT_FILE = BASE / 'quality_limits.json'
DEFAULTS = {
    'whole': 90, 'outline': 80, 'eye': 66, 'brow': 80, 'mouth': 80,
    'front': 80, 'side': 75, 'back': 75, 'clothes': 95, 'gaze': 8, 'white': 85,
}
LABELS = dict(whole='全体', outline='顔の輪郭', eye='目', brow='眉', mouth='口',
              front='前髪', side='横髪', back='後ろ髪', clothes='衣装・体', gaze='瞳の欠け', white='白目')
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
    if name in ('body','body_front','collar_back','skirt_inside','skirt_back') or name.startswith(('sway_', 'forearm_')):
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


def visible_white(e, ref, comp, iris):
    """R00と合成の同じ窓で、両方に見える白目の形を独立に推定。出力の白目で窓を切らない。"""
    import cv2
    import numpy as np
    side = e['name']
    row = dict(key='white_'+side, label=label('white_'+side), metric='白目の形', score=None,
               reason='白目の境界を推定できません', missing=True)
    if iris is None or not iris.any(): return row
    x, y, w, h = [e[k] for k in ('x','y','w','h')]
    if x < 0 or y < 0 or y+h>ref.shape[0] or x+w>ref.shape[1]: return row
    iy, ix = np.nonzero(iris)
    cx, cy = float(ix.mean()), float(iy.mean())
    iw, ih = np.ptp(ix)+1, np.ptp(iy)+1
    yy, xx = np.ogrid[:h,:w]
    roi = (abs(yy-cy) <= .59*ih) & (abs(xx-cx) <= .44*w)
    # 頬の色に合わせて暖色寄りの白も対象にする。閾値は元絵・合成で共通。
    cheek = ref[y+int(.8*h):y+h,x:x+w,:3].astype(np.int16)
    skin = cheek[cheek.min(2)>175]
    warmth = np.clip(.45*np.median(skin[:,0]-skin[:,2]), 10, 22) if len(skin)>8 else 15
    def mask(img):
        crop = img[y:y+h,x:x+w].astype(np.int16)
        r,g,b,a = cv2.split(crop)
        # 明るい無彩色や青灰色。赤みのある肌と瞳のハイライトを避ける。
        white = (abs(xx-cx) > .26*iw) & (np.minimum(r,np.minimum(g,b)) >= 172) & (np.ptp(crop[:,:,:3],axis=2) <= 34) & (b >= r-warmth)
        n, lab, stats, cent = cv2.connectedComponentsWithStats((roi & white & (a>190)).astype(np.uint8))
        keep = np.zeros(n,bool)
        for i in range(1,n):
            if stats[i,4] < max(4,.012*iw*ih): continue
            if abs(cent[i,1]-cy) <= .46*ih and abs(cent[i,0]-cx) < iw*.55+w*.24: keep[i]=True
        return keep[lab]
    a, b = mask(ref), mask(comp)
    if a.sum() < max(12,iw*ih*.04): return row
    radius = max(1,round(w/72))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*radius+1,)*2)
    def miss(u,v):
        return int(np.count_nonzero(u & (cv2.dilate(v.astype(np.uint8),kernel)==0)))
    lost, extra = miss(a,b), miss(b,a)
    recall, precision = 1-lost/a.sum(), 1-extra/max(1,b.sum())
    score = 2*recall*precision/max(1e-9, recall+precision)
    row.update(score=round(float(score)*100,2), pixels=int(a.sum()), lost=lost, extra=extra,
               radius=radius, missing=False)
    del row['reason']
    return row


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
        rows.append(visible_white(e,ref,comp,eye_layers.get('eye_iris_'+side)))
        g = gaze_test(e,eye_layers.get('eye_iris_'+side),eye_layers.get('eye_white_'+side))
        rows.append(dict(key='gaze_'+side,label=label('gaze_'+side), score=g.get('loss'),metric='欠け',gaze=g,reason=g.get('reason')))
    return dict(rows=rows,boxes=boxes,canvas=[w,h],holes=int((expected & ~actual).sum()),
                outside=int((actual & ~expected).sum()))


def judge(data, rules):
    warnings = []
    for row in data['rows']:
        k = row['key'].split('_')[0]
        limit = rules[k]
        row['limit'] = limit
        value = row['score']
        if value is None:
            status = '要確認' if row.get('missing') or k=='gaze' else '対象外'
        else:
            bad = value>limit if k=='gaze' else value<limit
            status = '要確認' if bad else '基準内'
        row['status'] = status
        if status=='要確認': warnings.append(row['label'])
    data['warnings'] = warnings
    return data


def markdown(data):
    lines = [START,'## 部位別の一致率','',
             ('**要確認**　'+'、'.join(data['warnings'])) if data['warnings'] else '判定できた部位はすべて基準内です。',
             '', '| 部位 | 指標 | 測定値 | 基準 | 判定 |', '|---|---|---:|---:|---|']
    for r in data['rows']:
        g = r.get('gaze')
        val = r.get('reason') if r['score'] is None else f"{r['score']:g}%"
        if 'lost' in r: val += f"（推定不足 {r['lost']}px、余分 {r['extra']}px、許容 {r['radius']}px）"
        if r.get('tolerance'): val += f"（許容 {r['tolerance']}px、色 {r['color']:g}%）"
        if g and 'neutral' in g:
            val += '（正面 {}、左{}px {}、右{}px {}）'.format(g['neutral'],abs(g['dx'][0]),g['visible'][0],g['dx'][1],g['visible'][1])
        lines.append(f"| {r['label']} | {r['metric']} | {val} | {r['limit']:g}%{'以下' if g else '以上'} | {r['status']} |")
    lines += ['', '全体は従来の色一致率。色は書き出し後の見える範囲で元絵とのRGB各成分差が25/255以内の割合。衣装は肌を含む体と布を集計。顔の輪郭・眉・口は近くの線を双方向で照合したF1値。下の単体パーツの値には隠れる領域も含みます。',
              '白目は元絵と合成から明るい低彩度の領域を別々に推定し、形を双方向で比較したF1値。淡い瞳、髪の重なり、影で誤差が出るため目視も必要。',
              '瞳の欠けは正面の可視画素数に対し、左右に最大4px動かしたときの減少率の大きい方。Unity用の白目とまぶたから推定。',END]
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

