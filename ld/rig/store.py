# -*- coding: utf-8 -*-
"""LD Rig Store: キャラごとの骨・部品・向きや姿勢別の絵を、同じ形(rig/ と rig.json)で保管する。

使い方(ld.py から):
  python ld.py rig <フォルダ>                         … rig/ を作る・作り直す(骨を測り、部品を入れ、足りない素材を report.md に出す)
  python ld.py rig <フォルダ> --out <出力先>            … 出力先の rig/ に作る(元のフォルダは変えない)
  python ld.py rig <フォルダ> --unity <Unityプロジェクト>  … 作ってから Assets/LD/<名前>/Rig/ に入れる
  python ld.py rig <フォルダ> --add <絵> <部品> <キー>    … 向き・姿勢別の絵を入れる(例: --add V01.png face_base yaw=30)。緑背景のままでよい
<フォルダ> は次のどれでもよい:
  chars/<名前>(spec.json がある) / Unity に入れてあるキャラ(Layout/rough_layout.json がある) / 腕だけの試作(arm_layout.json がある)

rig/ の中:
  rig.json            骨・パラメータ・部品と骨の結び付き・素材の一覧(形は schema.json)
  parts/<部品>/<キー>.png  素材の絵。front.png は build の部品の写し(作り直すたびに新しくなる)。それ以外は人が入れた絵で、機械は消さない
  generated/          機械が作った物(いつでも作り直せる)。hashes.json に入力のハッシュを残し、変わった物だけ作り直す
  fix.json            手で直した関節の点(任意)。{"joints": {"LeftLowerArm": [x, y]}, "flip": ["LeftLowerLeg"]}。flip は曲がる向きを逆にする骨。作り直しても残る
  report.md           足りない素材・自信の低い骨・合わなかった絵
  check_骨.jpg         関節の点を元絵に重ねた絵
左右の決まり: 骨の Left / Right は VRM と同じキャラ本人の左右("left": "character")。部品名の _L / _R は今までどおり画面の左右。
"""
import os, sys, json, re, shutil, hashlib, datetime
import numpy as np

SCHEMA = 1
HERE = os.path.dirname(os.path.abspath(__file__))
# 画面の左右 → 骨の名前の左右。正面を向いた絵なので、画面の左 = 本人の右。決まりを変える時はここだけ直す
SIDE = {'L': 'Right', 'R': 'Left'}
LEFT_IS = 'character'

PARENT = dict(Hips=None, Spine='Hips', Chest='Spine', Neck='Chest', Head='Neck')
for _s in ('Left', 'Right'):
    PARENT.update({_s + 'Eye': 'Head', _s + 'Shoulder': 'Chest', _s + 'UpperArm': _s + 'Shoulder', _s + 'LowerArm': _s + 'UpperArm', _s + 'Hand': _s + 'LowerArm',
                   _s + 'UpperLeg': 'Hips', _s + 'LowerLeg': _s + 'UpperLeg', _s + 'Foot': _s + 'LowerLeg'})

# 骨 → 画面の中の角度(方法A)のパラメータ (名前の形, 範囲)。設計.md 3章の表。{s} は Left / Right。首と背骨は、1つのパラメータを2本の骨で半分ずつ受け持つ
INPLANE = {'Neck': ('NeckRot', -15, 15), 'Head': ('NeckRot', -15, 15), 'Spine': ('SpineRot', -10, 10), 'Chest': ('SpineRot', -10, 10), 'Shoulder': ('{s}ClavicleRot', -5, 15),
           'UpperArm': ('{s}ShoulderAbd', -40, 100), 'LowerArm': ('{s}ElbowRot', -5, 135), 'Hand': ('{s}WristRot', -35, 20),
           'UpperLeg': ('{s}HipAbd', -15, 45), 'LowerLeg': ('{s}KneeRot', 0, 140), 'Foot': ('{s}AnkleRot', -20, 20)}
# 向き・奥行き(方法B・C)のパラメータ (名前の形, 骨, 人の範囲)。素材が入った分だけ動かしてよい
KEYFORM = [('ParamAngleX', 'Head', -60, 60), ('ParamAngleY', 'Head', -25, 35), ('ParamBodyAngleX', 'Spine', -30, 30), ('SpineFlex', 'Spine', 0, 30),
           ('{s}ShoulderLift', 'UpperArm', 0, 180), ('{s}HipFlex', 'UpperLeg', 0, 90), ('{s}KneeFlex', 'LowerLeg', 0, 130), ('{s}AnkleFlex', 'Foot', -30, 30)]
# 絵のキーの短い名前 → パラメータ。{s} は部品の側
KEY_PARAM = {'yaw': 'ParamAngleX', 'pitch': 'ParamAngleY', 'bodyYaw': 'ParamBodyAngleX', 'spineFlex': 'SpineFlex', 'shoulderAbd': '{s}ShoulderAbd', 'shoulderLift': '{s}ShoulderLift',
             'hipFlex': '{s}HipFlex', 'kneeFlex': '{s}KneeFlex', 'ankleFlex': '{s}AnkleFlex'}
SWAP_KEYS = ('hand', 'mouth')            # 値が数でない差し替え(手の形・口の形)
KEY_RE = re.compile(r'^(front|[A-Za-z][A-Za-z0-9]*=[A-Za-z0-9_.+-]+(,[A-Za-z][A-Za-z0-9]*=[A-Za-z0-9_.+-]+)*)$')


def P(*a): return os.path.join(*a)
def jload(p): return json.load(open(p, encoding='utf-8-sig'))
def jsave(x, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    s = json.dumps(x, ensure_ascii=False, indent=1)
    s = re.sub(r'\[\s*(-?[\d.eE+-]+)\s*,\s*(-?[\d.eE+-]+)\s*\]', r'[\1, \2]', s)     # 点は1行で
    with open(p, 'w', encoding='utf-8', newline='\n') as f: f.write(s + '\n')
def r1(v): return [round(float(v[0]), 1), round(float(v[1]), 1)]
def sha(*paths):
    h = hashlib.sha256()
    for p in paths:
        if isinstance(p, (str, os.PathLike)) and os.path.exists(p): h.update(open(p, 'rb').read())
        else: h.update((os.path.basename(p) if isinstance(p, str) and os.path.isabs(p) else repr(p)).encode())      # 無いファイルは名前だけ(置き場所が変わっても同じハッシュ)
        h.update(b'|')
    return h.hexdigest()[:16]


# ================================================================ 機械が作った物の置き場
def generated(rig, name, inputs, make, version=''):
    """generated/<name> を返す。入力(ファイルのパスか値)のハッシュが前と同じなら作り直さない。make(出力パス) が作る。
    R1・R4・R6 の網目やキーフォームの対応も、これで置く(例: name='arm_L.front.mesh.json')。"""
    g = P(rig, 'generated'); hp = P(g, 'hashes.json'); os.makedirs(g, exist_ok=True)
    H = jload(hp) if os.path.exists(hp) else {}
    h = sha(*inputs, version); out = P(g, name)
    if H.get(name) == h and os.path.exists(out): return out, False
    make(out); H[name] = h; jsave(dict(sorted(H.items())), hp); return out, True


# ================================================================ キー
def parse_key(key, part_side=None):
    """'front' / 'yaw=30' / 'hipFlex=60,kneeFlex=90' / 'hand=rest' → at(パラメータの値)と差し替えの名前"""
    if not KEY_RE.match(key): raise ValueError(f'キーの形が違う: {key}(例: front, yaw=30, kneeFlex=90, hand=rest)')
    at = {}; swap = {}
    if key == 'front': return at, swap
    for kv in key.split(','):
        k, v = kv.split('=')
        if k in SWAP_KEYS: swap[k] = v; continue
        p = KEY_PARAM.get(k, k)
        if '{s}' in p:
            if part_side is None: raise ValueError(f'{key}: 部品名の終わりを _L か _R にすると、どちら側か決まる')
            p = p.format(s=SIDE[part_side])
        at[p] = float(v)
    return at, swap


def side_of(part): return part[-1] if part[-2:] in ('_L', '_R') else None


# ================================================================ 骨
def bones_from(M, face, trust, fix=None):
    """measure.measure の結果 → 骨の一覧。fix: 手で直した関節 {骨の名前: [x, y]}(骨の head)"""
    W, H = M['size']; A = M['A']; J = {}; info = {}
    def put(n, p, c, est, w, how=''): J[n] = np.array(p, float); info[n] = dict(c=c, est=bool(est), w=float(w), how=how)
    hip, waist, neck = M['hip'], M['waist'], M['neck']
    sl, sr = M['arms']['L']['S'], M['arms']['R']['S']; sw = abs(sr[0] - sl[0])
    hc = min(M['legs'][s]['conf']['H'] for s in 'LR'); he = any(M['legs'][s]['est']['H'] for s in 'LR')
    hipc = hip + [0, -.08 * A]
    put('Hips', hipc, hc, he, .62 * A, M['leg_info']['notes'].get('股関節', ''))
    put('Spine', waist['p'], waist['conf'], waist['conf'] < .6, waist.get('w') or .55 * A, waist['how'])
    nb = neck['p'].copy(); chin = face.get('chin') if face else None; fh = (face or {}).get('h') or .55 * A
    fest = not face or face.get('estimated', True); fcx = face.get('cx') if face and face.get('cx') else nb[0]
    if chin is None: chin = neck['top']; fest = True
    nb[1] = max(nb[1], chin + .06 * fh)
    chest = waist['p'] + .42 * (nb - waist['p'])
    put('Chest', chest, round(.8 * min(waist['conf'] + .1, 1), 2), True, .92 * sw, '腰と首の付け根の間')
    put('Neck', nb, .8 if neck['hole'] else .4, not neck['hole'], neck.get('w') or .16 * A, '襟の間' if neck['hole'] else '首の穴が見つからない')
    put('Head', [fcx, chin - .03 * fh], .5 if fest else .9, fest, fh * .95, (face or {}).get('how') or 'あごの位置' if not fest else 'あごは襟の上端とみた')
    tail = {'Head': np.array([fcx, max(0., chin - 1.35 * fh)])}
    for s in 'LR':
        b = SIDE[s]; a = M['arms'][s]; l = M['legs'][s]; sg = -1 if s == 'L' else 1
        e = (face or {}).get('eyes', {}).get(s)
        if e: put(b + 'Eye', e, .8 if 'score' in face else .95, False, .16 * fh, '立ち絵から探した黒目' if 'score' in face else '黒目の中心'); tail[b + 'Eye'] = np.array([e[0], e[1] - .1 * fh])
        put(b + 'Shoulder', nb + .22 * (a['S'] - nb) + [0, .10 * (a['S'][1] - nb[1])], .5, True, .16 * A, '首と肩の間')
        n = a['notes']; t = '、'.join(f'{k}: {v}' for k, v in n.items() if k != '芯とのずれ')
        put(b + 'UpperArm', a['S'], a['conf']['S'], a['est']['S'], a['width']['S'], n.get('腕', '肩の外形の角から'))
        put(b + 'LowerArm', a['E'], a['conf']['E'], a['est']['E'], a['width']['E'], n.get('腕') or n.get('袖') or '腕の芯の折れ目')
        put(b + 'Hand', a['W'], a['conf']['W'], a['est']['W'], a['width']['W'], n.get('腕') or n.get('手首', ''))
        tail[b + 'Hand'] = a['tip']
        ln = l['notes']
        put(b + 'UpperLeg', l['H'], l['conf']['H'], l['est']['H'], l['width']['H'], ln.get('脚') or M['leg_info']['notes'].get('股関節', ''))
        put(b + 'LowerLeg', l['K'], l['conf']['K'], l['est']['K'], l['width']['K'], ln.get('脚') or ln.get('膝', ''))
        put(b + 'Foot', l['F'], l['conf']['F'], l['est']['F'], l['width']['F'], ln.get('脚') or ln.get('足首', '靴の底からの比率'))
        tail[b + 'Foot'] = l['toe']
    for n, p in (fix or {}).items():
        if n not in J: raise ValueError(f'fix.json: {n} という骨は無い')
        d = np.array(p, float) - J[n]; J[n] = np.array(p, float); info[n].update(c=1.0, est=False, how='手で直した(fix.json)')
        if n in tail: tail[n] = tail[n] + d
    child = {}
    for n, p in PARENT.items():
        if p and n in J: child.setdefault(p, []).append(n)
    first = {'Hips': 'Spine', 'Spine': 'Chest', 'Chest': 'Neck', 'Neck': 'Head'}
    out = []
    for n in PARENT:
        if n not in J: continue
        t = tail.get(n); c = first.get(n) or (child.get(n) or [None])[0]
        if t is None: t = J[c] if c else J[n]
        i = info[n]; hx, hy = J[n]
        out.append(dict(name=n, parent=PARENT[n], head=r1(J[n]), tail=r1(t), width=round(i['w'], 1), estimated=i['est'], confidence=round(float(min(1, i['c'] * (trust if i['c'] < 1 else 1))), 2),
                        inside=bool(0 <= hx < W and 0 <= hy < H), how=i['how'], limits={}, human={}, params=[]))
    return out


def base_name(bone):
    for s in ('Left', 'Right'):
        if bone.startswith(s): return bone[len(s):], s
    return bone, None


# ================================================================ 部品
FACE_PARTS = re.compile(r'^(face_base|eye_|brow_|mouth)')
def bone_for(name, parent, box, bones):
    """部品 → 結び付ける骨。組み立ての親(body/neck/head/face)と、体の物は絵の位置(上端)で決める。"""
    B = {b['name']: b for b in bones}
    m = re.match(r'^eye_iris_([LR])$', name)
    if m and SIDE[m[1]] + 'Eye' in B: return SIDE[m[1]] + 'Eye'
    if parent in ('face', 'head') or (parent or '').startswith('head/'): return 'Head'
    if parent == 'neck': return 'Neck'
    m = re.match(r'^(forearm|arm|hand)_([LR])$', name)
    if m: return SIDE[m[2]] + dict(forearm='LowerArm', arm='UpperArm', hand='Hand')[m[1]]
    if 'skirt' in name: return 'Hips'
    y = box[1] + .25 * box[3]                        # 体に付いている側(上のほう)の高さ
    if y >= B['Hips']['head'][1]: return 'Hips'
    if y >= B['Spine']['head'][1]: return 'Spine'
    return 'Chest'


def limbs_in(img, off, bones):
    """体の絵の中に、どの手足の骨が写っているか(関節の間の点が不透明か)"""
    a = img[..., 3]; h, w = a.shape; out = []
    for b in bones:
        n, s = base_name(b['name'])
        if n not in ('UpperArm', 'LowerArm', 'Hand', 'UpperLeg', 'LowerLeg', 'Foot'): continue
        p, q = np.array(b['head']), np.array(b['tail']); hit = 0
        for t in np.linspace(.15, .85, 8):
            x, y = (p + t * (q - p) - off).astype(int)
            hit += 0 <= x < w and 0 <= y < h and a[y, x] > 127
        if hit >= 4: out.append(b['name'])
    return out


def png(p):
    from PIL import Image
    return np.array(Image.open(p).convert('RGBA'))


def put_image(rig, part, key, src):
    dst = P(rig, 'parts', part, key + '.png'); os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst) or sha(src) != sha(dst): shutil.copyfile(src, dst)
    return f'parts/{part}/{key}.png'


def parts_from_layout(rig, layout, parts_dir, bones, origin):
    """組み立て済みの部品(rough_layout.json と Parts/)を front として入れる"""
    lay = jload(layout); out = []; T = ['Hips', 'Spine', 'Chest']
    for it in lay['items']:
        f = P(parts_dir, it['png'] + '.png')
        if not os.path.exists(f): continue
        img = png(f); s = float(it.get('scale', 1)); h, w = img.shape[:2]; box = [it['x'], it['y'], w * s, h * s]
        bone = bone_for(it['name'], it.get('parent'), box, bones); inside = [bone]; method = 'static'
        if it['name'] in ('body', 'body_front'):
            lim = limbs_in(img, np.array(box[:2]), bones); inside = (T if it['name'] == 'body' else [bone]) + lim; method = 'hinge' if lim or it['name'] == 'body' else 'static'
        elif it['name'] == 'neck': inside = ['Neck', 'Head']; method = 'hinge'
        elif it['name'].startswith('forearm_'): inside = [bone, bone.replace('LowerArm', 'Hand')]; method = 'hinge'
        name = it['name']
        v = dict(key='front', image=put_image(rig, name, 'front', f), at={}, box=[round(float(x), 2) for x in box], anchors=anchors(inside, bones), source=dict(origin, file=it['png'] + '.png'), fit=None)
        if it.get('flip'): v['flip'] = True
        pt = dict(id=name, bone=bone, bones=inside, order=int(it.get('order', 0)), active=bool(it.get('active', True)), method=method, variants=[v])
        if name == 'mouth':                          # 口の形(同じ大きさ・同じ位置の差し替え)
            pt['method'] = 'swap'
            for m in sorted(os.listdir(parts_dir)):
                k = re.match(r'^mouth_([a-z]+)\.png$', m)
                if k and m != it['png'] + '.png':
                    pt['variants'].append(dict(key='mouth=' + k[1], image=put_image(rig, 'mouth', 'mouth=' + k[1], P(parts_dir, m)), at={}, swap=dict(name=k[1]), box=v['box'], anchors=v['anchors'], source=dict(origin, file=m), fit=None))
        out.append(pt)
    return out


def anchors(names, bones):
    B = {b['name']: b for b in bones}; return {n: B[n]['head'] for n in names if n in B}


def arm_view(lay_path, s):
    """腕の試作の配置を読む。画面の右の腕は、左右反転した座標(親を反転して使う形)で書かれているので、元絵の座標へ直す。
    戻り値: (中身, 点を直す関数, 箱を直す関数, 絵を反転して使うか)"""
    lay = jload(lay_path); c = lay.get('centerX', lay['width'] / 2); mir = s == 'R' and lay['shoulder']['x'] < c
    pt = lambda x, y: [2 * c - x, y] if mir else [x, y]
    box = lambda x, y, w, h: [2 * c - x - w, y, w, h] if mir else [x, y, w, h]
    return lay, pt, box, mir


def arm_joints(lay_path, s):
    lay, pt, _, _ = arm_view(lay_path, s); return {SIDE[s] + n: pt(lay[k]['x'], lay[k]['y']) for k, n in (('shoulder', 'UpperArm'), ('elbow', 'LowerArm'), ('wrist', 'Hand'))}


def parts_from_arm(rig, lay_path, s, order=127, share=None):
    """腕の試作(arm_layout.json: 腕の絵1枚 + 手の絵)を arm_<側> と hand_<側> に入れる。share: 反対の腕の絵をそのまま反転して使う時の、その側"""
    lay, pt, bx, mir = arm_view(lay_path, s); d = os.path.dirname(lay_path); b = SIDE[s]; an = {k: r1(v) for k, v in arm_joints(lay_path, s).items()}; out = []
    put = lambda part, key, f: f'parts/{part}_{share}/{key}.png' if share else put_image(rig, f'{part}_{s}', key, f)
    def var(key, img, box, anc, file, **kw):
        v = dict(key=key, image=img, at={}, box=[round(float(q), 2) for q in box], anchors=anc, source=dict(kind='arm_layout', file=file), fit=None, **kw)
        if mir: v['flip'] = True
        return v
    f = P(d, lay.get('armTexture') or '')
    if os.path.isfile(f):
        h, w = png(f).shape[:2]
        out.append(dict(id='arm_' + s, bone=b + 'UpperArm', bones=[b + 'UpperArm', b + 'LowerArm'], order=order, active=True, method='hinge',
                        variants=[var('front', put('arm', 'front', f), bx(lay['armTopLeft']['x'], lay['armTopLeft']['y'], w, h), an, os.path.basename(f))]))
    vs = []
    for hd in lay.get('hands') or []:
        f = P(d, hd['file'])
        if not os.path.exists(f): continue
        front = hd['name'] == lay.get('handNormal', 'original'); key = 'front' if front else 'hand=' + hd['name']; sw = dict(name=hd['name'])
        if hd['name'] == lay.get('handCrossed'): sw['when'] = 'crossed'
        v = var(key, put('hand', key, f), bx(hd['x'], hd['y'], hd['w'], hd['h']), {b + 'Hand': an[b + 'Hand']}, os.path.basename(f), swap=sw)
        vs.insert(0, v) if front else vs.append(v)
    if vs: out.append(dict(id='hand_' + s, bone=b + 'Hand', bones=[b + 'Hand'], order=order - 1, active=True, method='swap', variants=vs))
    return out


# ================================================================ 足りない素材
# (番号, 部品, 満たすキーの形, 題, 何のため, 今どう止まるか, 使い回し, 急ぎ, いつ要るか)
L11 = '脚1本(太ももの付け根のすぐ下から足先まで、いちばん上は丸い端、まっすぐ)'
SHARE_LEG = '1組で全キャラに使い回せる(反対の脚は反転。肌の色は合わせる。靴・靴下はキャラごと)'
# 頼む範囲の決まり(設計.md 7章): 腰・股・お尻・胸など、服の下になる体は描かせない。脚は太ももの付け根のすぐ下から、腕は袖の付け根から。付け根は丸い端
def missing_of(rj, info):
    """骨・部品の一覧から、足りない素材と、それが無いために止めてある動きを出す。どのキャラにも同じ表を当てる。"""
    parts = {p['id']: p for p in rj['parts']}; B = {b['name']: b for b in rj['bones']}; out = []
    def has(part_re, key_re): return any(re.search(part_re, p['id']) and any(re.search(key_re, v['key']) for v in p['variants']) for p in rj['parts'])
    def need(i, title, why, stop, share, pri, params): out.append(dict(id=i, title=title, why=why, now=stop, share=share, priority=pri, params=params))
    if not rj['image']['w']:
        need('R00', '立ち絵と部品', 'まだ絵が無い', '何も動かせない', 'キャラごと', '高', []); return out
    if not parts: need('組み立て', '部品の組み立て(python ld.py build)', '骨は測れたが、部品がまだ無い', '何も動かせない', '新しい絵は要らないか、build が足りない絵を教える', '高', [])
    if not has(r'^face_base$', r'yaw=') or not has(r'^hair_', r'yaw='):
        need('V01+V02+V03', '顔・髪・目眉口を左右30度へ向けた絵', '顔を大きく横へ向ける(ParamAngleX)', '今の擬似の横向き(15度まで)で止める', 'キャラごと。左右がほぼ同じキャラは片側だけ頼み、反対は反転で足りる', '高', ['ParamAngleX'])
    if not has(r'^face_base$', r'pitch='):
        need('V04', '顔を上・下へ15度向けた顔の土台と前髪', '見上げる・見下ろす(ParamAngleY)', '今の擬似のうなずきで止める', 'キャラごと', '中', ['ParamAngleY'])
    if not has(r'^arm_[LR]$', 'front'):
        need('A01', '袖の付け根から先の腕1本(付け根は丸い端)と、腕を外した胴の服(手の形 HND01 も)', '腕を上げる・肘を曲げる(方法A)', '腕は体と1枚の絵なので、絵を網目で切り分けないと曲げられない。曲げると、腕に隠れていて描かれていない服の脇が見える', '腕と胴の服はキャラごと。胴は着ている服のまま頼み、服の下の体は描かせない。片腕だけ頼み、反対は反転で足りる。手の形は肌と絵柄が近ければ使い回せる', '高', [s + p for s in ('Left', 'Right') for p in ('ShoulderAbd', 'ElbowRot', 'WristRot')])
    elif not has(r'^arm_[LR]$', r'shoulderAbd='):
        need('A02+A03', '袖の付け根(袖の下側を袖ぐりまで)と、45度・水平に上げた腕(袖の付け根から手首まで)', '脇の伸びを減らし、腕を高く上げる(方法C)', '肩は外へ100度まで。30度を超えると脇の絵が伸びる', 'キャラごと。片腕だけで足りる', '中', ['LeftShoulderLift', 'RightShoulderLift'])
    legs = [B[s + n] for s in ('Left', 'Right') for n in ('LowerLeg', 'Foot') if s + n in B]
    cut = [b for b in legs if not b['inside']]
    if info.get('legs') == 'hidden': need('L11', L11, '股関節・膝を曲げる(方法A)', '脚の骨は比率で置いただけ', SHARE_LEG, '高', ['LeftHipAbd', 'RightHipAbd', 'LeftKneeRot', 'RightKneeRot'])
    elif cut or info.get('leg_top_cut'):
        need('L11', L11, '股関節・膝を曲げる(方法A)。' + ('膝か足が絵の外で切れている' if cut else 'スカートに隠れた太ももが途中までしか描かれていない'), '絵の外の関節は動かさない' if cut else '脚を横へ開くと付け根のすき間が見えるかもしれない', SHARE_LEG, '高', ['LeftHipAbd', 'RightHipAbd', 'LeftKneeRot', 'RightKneeRot'])
    if not has(r'^(leg|thigh)', r'kneeFlex='):
        need('L12', '膝を前へ曲げた脚1本(L11 と同じ範囲。L12a 腿45度・膝60度前後、L12b 腿90度・膝90度前後)', '座る・しゃがむ・歩く(方法B)', '正面では膝を前へ曲げない', '1組で全キャラに使い回せる(L11 が届いてから、届いた L11 を添付して頼む)', '高', ['LeftHipFlex', 'RightHipFlex', 'LeftKneeFlex', 'RightKneeFlex'])
    if not has(r'^body$', r'bodyYaw='):
        need('V05', '服を着たままの体(首から下)を左右15度ひねった絵', '体の向き(ParamBodyAngleX)', '体は正面のまま。画面の中で横へ曲げるだけ', 'キャラごと。左右がほぼ同じなら片側だけ', '中', ['ParamBodyAngleX'])
    return out


def apply_limits(rj):
    """人の範囲(human)と、今の素材で動かしてよい範囲(limits)を骨とパラメータに入れる。素材の無い動きは 0 に止める。"""
    inside = {}; prm = []
    for p in rj['parts']:
        for v in p['variants']:
            for k, x in v['at'].items(): inside.setdefault(k, [0., 0.]); inside[k] = [min(inside[k][0], x), max(inside[k][1], x)]
    hinge = {n for p in rj['parts'] if p['method'] == 'hinge' for n in p['bones']}
    split = {n for p in rj['parts'] if p['id'].startswith(('arm_', 'forearm_', 'hand_', 'leg_')) for n in p['bones']}
    for b in rj['bones']:
        n, s = base_name(b['name'])
        if n in INPLANE:
            f, lo, hi = INPLANE[n]; pid = f.format(s=s); b['human']['rot'] = [lo, hi]
            arm = (s or '') + 'UpperArm' if n == 'Shoulder' else b['name']                    # 鎖骨は、腕が動かせる時だけ動かす
            ok = b['inside'] and (arm in hinge or arm in split)
            b['limits']['rot'] = [lo, hi] if ok else [0, 0]; b['params'].append(pid)
            q = next((x for x in prm if x['id'] == pid), None)
            if q:                                    # 2本目の骨(頭・胸): 受け持つ分を足す
                q['min'] += b['limits']['rot'][0]; q['max'] += b['limits']['rot'][1]; q['human'] = [q['human'][0] + lo, q['human'][1] + hi]
            else: q = dict(id=pid, bone=b['name'], kind='inplane', min=b['limits']['rot'][0], max=b['limits']['rot'][1], default=0, human=[lo, hi]); prm.append(q)
            if ok and s and arm not in split: q['note'] = '絵が体と1枚なので、切り分けてから動かす'
        for f, bn, lo, hi in KEYFORM:
            if bn != n: continue
            pid = f.format(s=s); r = inside.get(pid, [0., 0.]); ch = 'yaw' if 'AngleX' in f else 'pitch' if 'AngleY' in f else 'lift' if 'Lift' in f else 'flex'
            b['human'][ch] = [lo, hi]; b['limits'][ch] = r; b['params'].append(pid)
            prm.append(dict(id=pid, bone=b['name'], kind='keyform', min=r[0], max=r[1], default=0, human=[lo, hi]))
    rj['params'] = prm


# ================================================================ 検査
def validate(rj, rig=None):
    """形と中身の検査。戻り値: 問題の一覧(空なら合格)"""
    e = []
    try:
        import jsonschema
        for x in jsonschema.Draft202012Validator(jload(P(HERE, 'schema.json'))).iter_errors(rj): e.append('/'.join(map(str, x.absolute_path)) + ': ' + x.message[:160])
    except ImportError:
        for k in ('schema', 'name', 'left', 'image', 'bones', 'params', 'parts', 'missing'):
            if k not in rj: e.append(f'{k} が無い')
    if e: return e
    B = [b['name'] for b in rj['bones']]; PR = {p['id'] for p in rj['params']}
    if len(set(B)) != len(B): e.append('同じ名前の骨がある')
    for i, b in enumerate(rj['bones']):
        if b['parent'] is not None and b['parent'] not in B[:i]: e.append(f'{b["name"]}: 親 {b["parent"]} が前に無い')
        for p in b['params']:
            if p not in PR: e.append(f'{b["name"]}: パラメータ {p} が無い')
        for c, (lo, hi) in b['limits'].items():
            if lo > hi: e.append(f'{b["name"]}.{c}: 範囲が逆')
    ids = [p['id'] for p in rj['parts']]
    if len(set(ids)) != len(ids): e.append('同じ名前の部品がある')
    for p in rj['parts']:
        for n in [p['bone'], *p['bones']]:
            if n not in B: e.append(f'{p["id"]}: 骨 {n} が無い')
        ks = [v['key'] for v in p['variants']]
        if len(set(ks)) != len(ks): e.append(f'{p["id"]}: 同じキーがある')
        for v in p['variants']:
            if not KEY_RE.match(v['key']): e.append(f'{p["id"]}: キー {v["key"]} の形が違う')
            for k in v['at']:
                if k not in PR: e.append(f'{p["id"]}/{v["key"]}: パラメータ {k} が無い')
            if rig and not os.path.exists(P(rig, v['image'])): e.append(f'{p["id"]}/{v["key"]}: 絵 {v["image"]} が無い')
    return e


# ================================================================ 作る
def _old_variants(rig):
    """前の rig.json から、人が入れた絵(source.kind == 'added')を取り出す"""
    p = P(rig, 'rig.json')
    if not os.path.exists(p): return []
    return [(q, v) for q in jload(p).get('parts', []) for v in q['variants'] if v['source'].get('kind') == 'added' and os.path.exists(P(rig, v['image']))]


HAND = ('fingers', 'handAngle', 'handScale')           # hands.py が合わせた、手の絵の指の骨
def _old_hands(rig):
    """前の rig.json から、手の絵の指の骨を取り出す"""
    p = P(rig, 'rig.json')
    if not os.path.exists(p): return {}
    return {(q['id'], v['key']): (v['box'], {k: v[k] for k in HAND if k in v}) for q in jload(p).get('parts', []) for v in q['variants'] if 'fingers' in v or 'handAngle' in v}


def _keep_hands(rj, old):
    """作り直しても、置き場所と大きさが前と同じ手の絵には、指の骨を残す(違えば hands.py fit をもう一度)"""
    for p in rj['parts']:
        for v in p['variants']:
            box, h = old.get((p['id'], v['key']), (None, {}))
            if box is not None and max(abs(a - b) for a, b in zip(box, v['box'])) < .2: v.update(h)


def _merge_added(rj, added):
    ids = {p['id']: p for p in rj['parts']}
    for q, v in added:
        if q['id'] not in ids:
            n = dict(q, variants=[]); rj['parts'].append(n); ids[q['id']] = n
        t = ids[q['id']]; t['variants'] = [x for x in t['variants'] if x['key'] != v['key']] + [v]
        if v['at'] and t['method'] == 'static': t['method'] = 'keyform'
    for p in rj['parts']: _switch_points(p)


SWITCH = re.compile(r'(ShoulderAbd|ShoulderLift|HipAbd)$')      # 方法C(切り替え)で使う軸。ほかの軸は方法B(間を混ぜる)
FADE = .1            # 切り替えにかける時間(秒)
def _switch_points(p):
    """方法C の絵に「この値から替える」(swap.from)を付ける。決めていなければ、手前の姿勢とのまん中。"""
    for a in sorted({a for v in p['variants'] for a in v['at'] if SWITCH.search(a)}):
        vs = [v for v in p['variants'] if len(v['at']) == 1 and a in v['at']]
        for sg in (1, -1):
            prev = 0.
            for v in sorted((v for v in vs if v['at'][a] * sg > 0), key=lambda v: v['at'][a] * sg):
                x = v['at'][a]; w = v.setdefault('swap', {})
                if 'from' not in w or w.get('auto'): w.update({'from': round((prev + x) / 2, 2), 'fade': w.get('fade', FADE), 'auto': True})
                prev = x


def _measure_chars(cdir, spec, ref):
    from rig import measure as MM
    b = MM.load_body(cdir, spec, ref); M = MM.measure(b['rgba'][..., 3], b['rgba'][..., :3])
    face = MM.load_face(cdir, ref, M['neck'], M['A']); return M, face, b


def _plain(o):
    if isinstance(o, dict): return {k: _plain(v) for k, v in o.items() if k != 'dbg'}
    if isinstance(o, (list, tuple)): return [_plain(v) for v in o]
    if isinstance(o, np.ndarray): return [round(float(v), 3) for v in o]
    if isinstance(o, (np.floating, float)): return round(float(o), 4)
    if isinstance(o, np.integer): return int(o)
    if isinstance(o, np.bool_): return bool(o)
    return o


def _vec(M):
    """JSON から読んだ測定値の点を配列へ戻す"""
    for s in 'LR':
        for k in ('S', 'E', 'W', 'tip'): M['arms'][s][k] = np.array(M['arms'][s][k], float)
        for k in ('H', 'K', 'F', 'toe'): M['legs'][s][k] = np.array(M['legs'][s][k], float)
    M['hip'] = np.array(M['hip'], float); M['waist']['p'] = np.array(M['waist']['p'], float); M['neck']['p'] = np.array(M['neck']['p'], float); return M


def compose_unity(d):
    """Unity に入れてあるキャラの部品を、体だけ・全部の2枚に重ねる(測定用)"""
    lay = jload(P(d, 'Layout', 'rough_layout.json')); W, H = lay['canvasW'], lay['canvasH']
    def draw(sel):
        C = np.zeros((H, W, 4), np.float32)
        for it in sorted((i for i in lay['items'] if sel(i)), key=lambda i: i['order']):
            f = P(d, 'Parts', it['png'] + '.png')
            if not os.path.exists(f): continue
            p = png(f).astype(np.float32) / 255; x, y = int(round(it['x'])), int(round(it['y'])); h, w = p.shape[:2]
            x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h); q = p[y0 - y:y1 - y, x0 - x:x1 - x]; c = C[y0:y1, x0:x1]; a = q[..., 3:]
            c[..., :3] = np.where(a > 0, (q[..., :3] * a + c[..., :3] * c[..., 3:] * (1 - a)) / np.maximum(a + c[..., 3:] * (1 - a), 1e-6), c[..., :3]); c[..., 3:] = a + c[..., 3:] * (1 - a)
        return C
    return lay, draw


def build(src, out=None, log=print):
    """rig/ を作る。src の種類は中身で見分ける。戻り値: (rig フォルダ, rig.json の中身)"""
    from rig import measure as MM
    src = os.path.abspath(src); rig = P(os.path.abspath(out) if out else src, 'rig'); os.makedirs(P(rig, 'parts'), exist_ok=True)
    added = _old_variants(rig); hands = _old_hands(rig); info = {}; notes = []; pic = None; name = os.path.basename(src)
    fixp = P(rig, 'fix.json'); fix = (jload(fixp).get('joints') or {}) if os.path.exists(fixp) else {}
    mver = sha(P(HERE, 'measure.py'))
    layout = parts_dir = None; arm = {}
    if os.path.exists(P(src, 'spec.json')):
        import ldlib as L
        spec = jload(P(src, 'spec.json')); name = spec.get('name', name); ref_p = P(src, 'source', '立ち絵.png')
        if not os.path.exists(ref_p):
            rj = dict(schema=SCHEMA, name=name, left=LEFT_IS, image=dict(w=0, h=0), bones=[], params=[], parts=[], missing=[], measured=dict(body=None, fit=None, notes=['立ち絵がまだ無い']))
            rj['missing'] = missing_of(rj, info); jsave(rj, P(rig, 'rig.json')); _report(rig, rj, info); log(f'{name}: 立ち絵がまだ無いので、空の rig.json と依頼の一覧だけ作った'); return rig, rj
        g = P(src, 'gemini'); ins = [ref_p, json.dumps(spec.get('green_in_character', False))] + [P(g, f) for f in sorted(os.listdir(g)) if f.startswith(('C1', 'R01'))] if os.path.isdir(g) else [ref_p]
        ins += [P(g, '_sheet', 'R01.png'), P(src, 'out', 'layers', 'face_base.png'), P(src, 'out', 'unity', 'Layout', 'ld_face.json')]
        def mk(o):
            ref = L.Ref(ref_p); M, face, b = _measure_chars(src, spec, ref)
            jsave(_plain(dict(M=M, face=face, body=dict(how=b['how'], fit=b['fit'], trust=b['trust'], notes=b['notes']))), o)
        gp, fresh = generated(rig, 'bones.json', ins, mk, mver); D = jload(gp); M = _vec(D['M']); face = D['face']; body = D['body']; pic = png(ref_p)
        U = P(src, 'out', 'unity'); layout, parts_dir = P(U, 'Layout', 'rough_layout.json'), P(U, 'Parts')
        if not os.path.exists(layout): layout = None; notes.append('部品がまだ組み立てられていない(python ld.py build を先に)。骨だけ測った')
        origin = dict(kind='build')
    elif os.path.exists(P(src, 'Layout', 'rough_layout.json')):
        layout, parts_dir = P(src, 'Layout', 'rough_layout.json'), P(src, 'Parts')
        for s in 'LR':
            q = P(src, 'Arms', s, 'arm_layout.json')
            if os.path.exists(q): arm[s] = q
        lay, draw = compose_unity(src); from_body = lambda i: i['name'] in ('body', 'body_front', 'forearm_L', 'forearm_R')
        ins = [layout] + [P(parts_dir, n + '.png') for n in ('body', 'body_front', 'forearm_L', 'forearm_R', 'face_base')]
        for s, q in arm.items(): ins += [q] + [P(os.path.dirname(q), f) for f in ('arm.png', 'original.png')]
        def mk(o):
            C = _with_arms(draw(from_body), arm); M = MM.measure(C[..., 3], C[..., :3]); face = _unity_face(src, lay)
            jsave(_plain(dict(M=M, face=face, body=dict(how='組み立て済みの部品(Unity)', fit=None, trust=1.0, notes=[]))), o)
        gp, fresh = generated(rig, 'bones.json', ins, mk, mver); D = jload(gp); M = _vec(D['M']); face = D['face']; body = D['body']
        pic = (_with_arms(draw(lambda i: i.get('active', True)), arm) * 255).astype(np.uint8); origin = dict(kind='unity')
    elif os.path.exists(P(src, 'arm_layout.json')):
        q = P(src, 'arm_layout.json'); lay = jload(q); arm = {'L': q}; name = lay.get('name', name) + '_Arm'
        ins = [q, P(src, lay['armTexture'])] + [P(src, p['file']) for p in lay['parts']]
        def comp():
            C = np.zeros((int(lay['height']), int(lay['width']), 4), np.float32); p = next(x for x in lay['parts'] if x['name'] == 'body'); im = png(P(src, p['file']))
            C[int(p['y']):int(p['y']) + im.shape[0], int(p['x']):int(p['x']) + im.shape[1]] = im / 255.; return _with_arms(C, {'L': q, 'R': q} if lay.get('mirror') else {'L': q})
        def mk(o):
            C = comp(); M = MM.measure(C[..., 3], C[..., :3]); jsave(_plain(dict(M=M, face=None, body=dict(how='腕の試作の部品', fit=None, trust=1.0, notes=[]))), o)
        gp, fresh = generated(rig, 'bones.json', ins, mk, mver); D = jload(gp); M = _vec(D['M']); face = D['face']; body = D['body']; pic = (comp() * 255).astype(np.uint8); origin = dict(kind='arm_layout')
    else: raise SystemExit(f'{src}: spec.json も Layout/rough_layout.json も arm_layout.json も無い')
    bones = bones_from(M, face, body['trust'])
    # 人が決めた腕の支点(arm_layout.json)があれば、測った値より優先する(差は report に残す)
    diff = {}; man = {}; share = {}
    if len(arm) == 1:                                # 片腕だけの試作で、反対は反転して使う決まり(mirror)
        (o, q), = arm.items()
        if jload(q).get('mirror'): s = {'L': 'R', 'R': 'L'}[o]; arm[s] = q; share[s] = o
    for s, q in arm.items():
        B = {b['name']: b for b in bones}
        for n, v in arm_joints(q, s).items(): man[n] = v; diff[n] = [round(float(B[n]['head'][i] - v[i]), 1) for i in (0, 1)]
    if man or fix: bones = bones_from(M, face, body['trust'], {**man, **fix})
    for b in bones:
        if b['name'] in man and b['name'] not in fix: b['how'] = '腕の配置(arm_layout.json)の支点'
    for n in (jload(fixp).get('flip') or []) if os.path.exists(fixp) else []:
        b = next((b for b in bones if b['name'] == n), None)
        if b is None: raise ValueError(f'fix.json: {n} という骨は無い')
        b['flip'] = True
    W, H = M['size']
    rj = dict(schema=SCHEMA, name=name, left=LEFT_IS, image=dict(w=int(W), h=int(H)), measured=dict(body=body['how'], fit=body['fit'], armLength=round(M['A'], 1), notes=body['notes'] + (face or {}).get('notes', []) + notes), bones=bones, params=[], parts=[], missing=[])
    if diff: rj['measured']['armLayoutDiff'] = diff
    if layout: rj['parts'] += parts_from_layout(rig, layout, parts_dir, bones, origin)
    for s, q in arm.items(): rj['parts'] += parts_from_arm(rig, q, s, 127 if s == 'L' else 125, share.get(s))
    if origin['kind'] == 'arm_layout' and os.path.exists(P(src, 'body.png')):
        p = next(x for x in jload(P(src, 'arm_layout.json'))['parts'] if x['name'] == 'body')
        bn = ['Hips', 'Spine', 'Chest'] + [n for n in limbs_in(png(P(src, 'body.png')), np.array([p['x'], p['y']]), bones) if n.endswith(('Leg', 'Foot'))]
        rj['parts'].insert(0, dict(id='body', bone='Chest', bones=bn, order=100, active=True, method='hinge', variants=[dict(key='front', image=put_image(rig, 'body', 'front', P(src, 'body.png')), at={}, box=[p['x'], p['y'], p['w'], p['h']], anchors=anchors(bn, bones), source=dict(kind='arm_layout', file='body.png'), fit=None)]))
    _keep_hands(rj, hands); _merge_added(rj, added)
    _drop_stale(rig, rj)
    legs = [M['legs'][s] for s in 'LR']; info['legs'] = 'hidden' if any('脚' in l['notes'] for l in legs) else 'seen'; info['leg_top_cut'] = M['leg_info']['crotch'] is None
    apply_limits(rj); rj['missing'] = missing_of(rj, info)
    err = validate(rj, rig)
    jsave(rj, P(rig, 'rig.json')); _report(rig, rj, info, err); overlay(pic, rj, P(rig, 'check_骨.jpg'))
    log(f'{name}: 骨 {len(bones)}本・部品 {len(rj["parts"])}個・足りない素材 {len(rj["missing"])}件' + ('' if fresh else '(骨は前の測定のまま)') + (f'・検査で {len(err)} 件の問題' if err else '・検査 合格'))
    if err: raise SystemExit('rig.json の検査に通らない:\n' + '\n'.join(err[:20]))
    return rig, rj


def _drop_stale(rig, rj):
    """機械が前に写した絵で、もう使っていない物だけ消す(人が入れた絵は rig.json に残っているので消えない)"""
    keep = {os.path.normpath(v['image']) for p in rj['parts'] for v in p['variants']}; rec = P(rig, 'generated', 'copied.json')
    old = jload(rec) if os.path.exists(rec) else []
    for f in old:
        if os.path.normpath(f) not in keep and os.path.exists(P(rig, f)):
            os.remove(P(rig, f)); d = os.path.dirname(P(rig, f))
            if not os.listdir(d): os.rmdir(d)
    jsave(sorted(v['image'] for p in rj['parts'] for v in p['variants'] if v['source'].get('kind') != 'added'), rec)


def _with_arms(C, arm):
    """体の絵(腕なし)に、腕の試作の腕と手を重ねる"""
    H, W = C.shape[:2]
    for s, q in arm.items():
        lay, pt, bx, mir = arm_view(q, s); d = os.path.dirname(q); hd = [h for h in lay.get('hands') or [] if h['name'] == lay.get('handNormal', 'original')]
        for f, x, y in [(h['file'], h['x'], h['y']) for h in hd] + [(lay['armTexture'], lay['armTopLeft']['x'], lay['armTopLeft']['y'])]:
            p = png(P(d, f)).astype(np.float32) / 255; p = p[:, ::-1] if mir else p; h, w = p.shape[:2]; x, y = (int(round(t)) for t in bx(x, y, w, h)[:2])
            x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h); u = p[y0 - y:y1 - y, x0 - x:x1 - x]; c = C[y0:y1, x0:x1]; a = u[..., 3:]
            c[..., :3] = np.where(a > 0, u[..., :3] * a + c[..., :3] * (1 - a), c[..., :3]); c[..., 3:] = np.maximum(a, c[..., 3:])
    return C


def _unity_face(d, lay):
    it = next((i for i in lay['items'] if i['name'] == 'face_base'), None)
    if it is None: return None
    a = png(P(d, 'Parts', it['png'] + '.png'))[..., 3] > 127; xs = np.flatnonzero(a.any(0)); ys = np.flatnonzero(a.any(1)); cx = (xs[0] + xs[-1] + 1) / 2
    yc = np.flatnonzero(a[:, int(cx) - 3:int(cx) + 4].any(1)); f = dict(chin=float(it['y'] + yc.max()), cx=float(it['x'] + cx), h=float(ys[-1] + 1 - ys[0]), top=float(it['y'] + ys[0]), estimated=False, eyes={})
    fj = P(d, 'Layout', 'ld_face.json')
    if os.path.exists(fj): f['eyes'] = {e['name']: [e['x'] + e['irisX'], e['y'] + e['irisY']] for e in jload(fj).get('eyes', []) if 'irisX' in e}
    return f


# ================================================================ 絵を足す
def add(folder, img, part, key, out=None, request=None):
    """向き・姿勢別の絵を1枚入れる。絵は立ち絵と同じ縦横比の全体(緑背景か透明)。部品の所だけ切り抜いて parts/ に置く。"""
    import ldlib as L
    rig = P(out or folder, 'rig'); rp = P(rig, 'rig.json')
    if not os.path.exists(rp): build(folder, out)
    rj = jload(rp); at, sw = parse_key(key, side_of(part)); W, H = rj['image']['w'], rj['image']['h']
    if key == 'front': raise SystemExit('front は build の部品から自動で入る。向き・姿勢のキーを付ける(例: yaw=30)')
    raw = png(img); h, w = raw.shape[:2]
    if abs(w / h - W / H) > .02 * W / H: raise SystemExit(f'絵の縦横比 {w}x{h} が立ち絵 {W}x{H} と違う。立ち絵と同じ画面のまま描いた絵を使う(位置が決まらないため)')
    if raw[..., 3].min() < 250:
        import cv2
        x = cv2.resize(raw, (W, H), interpolation=cv2.INTER_AREA if w > W else cv2.INTER_LINEAR).astype(np.float32) / 255
    else:
        sp = P(folder, 'spec.json'); strong = not (jload(sp).get('green_in_character', False) if os.path.exists(sp) else False); x = L.key(img, W, H, strong_despill=strong)
    b = L.bbox(x[..., 3], .02)
    if b is None or (x[..., 3] > .5).mean() > .9: raise SystemExit('部品が切り抜けない(背景が緑 #00FF00 か透明かを確かめる)')
    b = (max(b[0] - 2, 0), max(b[1] - 2, 0), min(b[2] + 2, W), min(b[3] + 2, H)); rel = f'parts/{part}/{key}.png'; os.makedirs(P(rig, 'parts', part), exist_ok=True)
    L.save_rgba(x[b[1]:b[3], b[0]:b[2]], P(rig, rel))
    base = next((p for p in rj['parts'] if p['id'] == part), None)
    if base is None:
        s = side_of(part); m = re.match(r'^(arm|forearm|hand|leg|thigh|shin|foot)_', part)
        bn = SIDE[s] + dict(arm='UpperArm', forearm='LowerArm', hand='Hand', leg='UpperLeg', thigh='UpperLeg', shin='LowerLeg', foot='Foot')[m[1]] if s and m else 'Chest'
        base = dict(id=part, bone=bn, bones=[bn], order=120, active=False, method='keyform', variants=[]); rj['parts'].append(base)
    v = dict(key=key, image=rel, at=at, box=[int(b[0]), int(b[1]), int(b[2] - b[0]), int(b[3] - b[1])], anchors={}, source=dict(kind='added', file=os.path.basename(img), date=datetime.date.today().isoformat()), fit=None)
    if request: v['source']['request'] = request
    if sw: v['swap'] = dict(name=next(iter(sw.values())))
    base['variants'] = [q for q in base['variants'] if q['key'] != key] + [v]; jsave(rj, rp)
    return build(folder, out)


# ================================================================ 選ぶ(実行時と同じ決まり。C# の LDRigAsset と答え合わせする)
def pick(part, values):
    """パラメータの値から、使う絵を決める。戻り値: [(キー, 重み)] 重みの合計は1。front が無い部品で、当てはまる絵が無ければ空(何も出さない)。
    数の軸(at)は、値をはさむ2枚の間を直線で混ぜる割合(方法B)。swap.from がある絵は、その値を越えたら切り替える(方法C)。軸が複数ある時は、まず一番動いている軸を使う。差し替え(swap.name)は values['hand'] などの名前で選ぶ。"""
    V = part['variants']; front = next((v for v in V if v['key'] == 'front'), None); none = [(front['key'], 1.0)] if front else []
    for k in SWAP_KEYS:
        if k in values:
            m = [v for v in V if v.get('swap', {}).get('name') == values[k]]
            if m: return [(m[0]['key'], 1.0)]
    axes = sorted({a for v in V for a in v['at']}); best = None
    for a in axes:
        x = float(values.get(a, 0))
        if best is None or abs(x) > abs(best[1]) + 1e-9: best = (a, x)
    if best is None or abs(best[1]) < 1e-9: return none
    a, x = best
    sw = [v for v in V if len(v['at']) == 1 and a in v['at'] and 'from' in v.get('swap', {})]
    if sw:                                           # 方法C: from を越えた物のうち、一番遠い物に切り替える(混ぜない。fade は再生側の時間)
        on = [v for v in sw if v['swap']['from'] * x > 0 and abs(x) >= abs(v['swap']['from'])]
        return [(max(on, key=lambda v: abs(v['swap']['from']))['key'], 1.0)] if on else none
    pts = sorted(([(0.0, front['key'])] if front else []) + [(v['at'][a], v['key']) for v in V if len(v['at']) == 1 and a in v['at']])
    if not pts: return none
    if x <= pts[0][0]: return [(pts[0][1], 1.0)]
    if x >= pts[-1][0]: return [(pts[-1][1], 1.0)]
    for (x0, k0), (x1, k1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            t = (x - x0) / (x1 - x0) if x1 > x0 else 0
            return [(k, w) for k, w in ((k0, 1 - t), (k1, t)) if w > 1e-9]


# ================================================================ 報告と確認の絵
JP = dict(Hips='腰', Spine='背骨(腰のくびれ)', Chest='胸', Neck='首の付け根', Head='頭', Eye='目', Shoulder='鎖骨', UpperArm='肩', LowerArm='肘', Hand='手首', UpperLeg='股関節', LowerLeg='膝', Foot='足首')
def jp(b): n, s = base_name(b); return JP[n] + {None: '', 'Left': '(本人の左・画面の右)', 'Right': '(本人の右・画面の左)'}[s]


def _report(rig, rj, info, err=()):
    m = rj['measured']; L_ = [f'# {rj["name"]} の骨と素材', '', '`python ld.py rig` が作る。手で直しても次に消える(関節を直す時は fix.json)。', '']
    if err: L_ += ['## 検査で見つかった問題', *[f'- {x}' for x in err], '']
    if m.get('body'): L_ += [f'- 測った絵: {m["body"]}' + (f'(立ち絵と同じ色の割合 {m["fit"]:.2f})' if m.get('fit') is not None else ''), f'- 腕の長さ(肩→肘→手首): {m.get("armLength", 0):.0f} px']
    L_ += [f'- 注意: {x}' for x in m['notes']] + ['']
    low = [b for b in rj['bones'] if b['estimated'] or b['confidence'] < .6 or not b['inside']]
    if low:
        L_ += ['## 自信の低い関節', '絵から直接測れず、体の比率で置いた点など。check_骨.jpg で白抜きの丸。', '', '| 関節 | 自信 | 理由 |', '|---|---:|---|']
        L_ += [f'| {jp(b["name"])} | {b["confidence"]:.2f} | {b["how"] or "比率"}{"" if b["inside"] else " **絵の外**"} |' for b in low] + ['']
    if m.get('armLayoutDiff'):
        L_ += ['## 腕の配置(arm_layout.json)の支点と、自動で測った点の差', '支点は人が決めた値を使っている。差は「測った点 − 支点」(px)。', '', '| 関節 | x | y |', '|---|---:|---:|'] + [f'| {jp(k)} | {v[0]:+.1f} | {v[1]:+.1f} |' for k, v in m['armLayoutDiff'].items()] + ['']
    L_ += ['## 足りない素材と、そのために止めてある動き', '', '| 番号 | 素材 | 何のため | 今は | 使い回し | 急ぎ |', '|---|---|---|---|---|---|'] + [f'| {x["id"]} | {x["title"]} | {x["why"]} | {x["now"]} | {x["share"]} | {x["priority"]} |' for x in rj['missing']]
    ad = [(p, v) for p in rj['parts'] for v in p['variants'] if v['source'].get('kind') == 'added']
    if ad: L_ += ['', '## 入れてある向き・姿勢別の絵', *[f'- {p["id"]}: {v["key"]}({v["source"].get("file", "")})' for p, v in ad]]
    with open(P(rig, 'report.md'), 'w', encoding='utf-8', newline='\n') as f: f.write('\n'.join(L_) + '\n')


def overlay(pic, rj, out):
    """関節の点と骨を元絵に重ねる。絵の外の骨も見えるように、下と横を広げる。丸の中が白 = 推定"""
    from PIL import Image, ImageDraw
    if pic is None or not rj['bones']: return
    H, W = pic.shape[:2]; k = 1000 / H; pts = np.array([p for b in rj['bones'] for p in (b['head'], b['tail'])]); pad = 12
    x0, y0 = min(0, pts[:, 0].min() - pad), 0; x1, y1 = max(W, pts[:, 0].max() + pad), max(H, min(pts[:, 1].max() + pad, 1.6 * H))
    C = Image.new('RGB', (int((x1 - x0) * k), int((y1 - y0) * k)), (205, 210, 220)); im = Image.fromarray(pic, 'RGBA').resize((int(W * k), int(H * k)), Image.LANCZOS)
    bg = Image.new('RGBA', im.size, (232, 236, 242, 255)); bg.alpha_composite(im); bg = Image.blend(bg, Image.new('RGBA', im.size, (255, 255, 255, 255)), .25); C.paste(bg.convert('RGB'), (int(-x0 * k), 0))
    d = ImageDraw.Draw(C); T = lambda p: ((p[0] - x0) * k, (p[1] - y0) * k); col = {'Left': (30, 90, 230), 'Right': (220, 40, 40), None: (0, 130, 110)}
    for b in rj['bones']:
        c = col[base_name(b['name'])[1]]; d.line([T(b['head']), T(b['tail'])], fill=(255, 255, 255), width=7); d.line([T(b['head']), T(b['tail'])], fill=c, width=3)
    for b in rj['bones']:
        c = col[base_name(b['name'])[1]]; x, y = T(b['head']); r = 5 if 'Eye' in b['name'] else 7
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255) if b['estimated'] else c, outline=c if b['estimated'] else (255, 255, 255), width=2)
    C.save(out, quality=86)


# ================================================================ Unity へ
def install(rig, project, name):
    dst = P(project, 'Assets', 'LD', name, 'Rig')
    if not os.path.isdir(P(project, 'Assets')): raise SystemExit(f'{project}: Unity のプロジェクトではない(Assets が無い)')
    rj = jload(P(rig, 'rig.json')); want = {'rig.json'} | {v['image'] for p in rj['parts'] for v in p['variants']}
    for f in sorted(want): os.makedirs(os.path.dirname(P(dst, f)), exist_ok=True); shutil.copyfile(P(rig, f), P(dst, f))
    print('コピーしました:', dst, '\nUnity で、このフォルダを選んで「LD > 16 全身リグ > rig.json を読み込む」を押してください。'); return dst


def main(argv):
    try: _main(argv)
    except ValueError as e: raise SystemExit(f'エラー: {e}')


def _main(argv):
    a = list(argv); opt = {}
    if '--add' in a: i = a.index('--add'); opt['add'] = a[i + 1:i + 4]; del a[i:i + 4]
    for k in ('--out', '--unity', '--request'):
        if k in a: i = a.index(k); opt[k[2:]] = a[i + 1]; del a[i:i + 2]
    if len(a) != 1 or ('add' in opt and len(opt['add']) != 3): raise SystemExit(__doc__)
    if 'add' in opt: rig, rj = add(a[0], *opt['add'], out=opt.get('out'), request=opt.get('request'))
    else: rig, rj = build(a[0], opt.get('out'))
    if 'unity' in opt: install(rig, opt['unity'], rj['name'])
