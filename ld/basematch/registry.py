"""原型(Base)の読み込み。ld/bases/{face,leg,innerwear}/<id>/base.json を自動で見つける。

フォルダを足すだけで、コードを変えずに次の選別から候補になる。
壊れた原型は候補から外し、外した理由を返す(例外で止めない)。
"""
import json, os

SCHEMA = 1
KINDS = ('face', 'leg', 'innerwear')
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'bases')
RESERVED = ('F', 'R', 'H', 'C', 'A')       # 依頼画像の ID(F01, R03, H01, C1 …)と同じ形の名前は使わない
REQUIRED = dict(face=('eyeScreenLeft', 'eyeScreenRight', 'chin'), leg=('hipLeft', 'hipRight', 'kneeLeft', 'kneeRight'),
                innerwear=('waistLeft', 'waistRight', 'waistCenter', 'crotchBottom'))
SHAPES = dict(face=('standard', 'round', 'long', 'pentagon', 'wide', 'narrow_chin', 'other'),
              leg=('standard', 'slim', 'long', 'short', 'asymmetric', 'closed', 'wide', 'other'),
              innerwear=('brief', 'shorts', 'other'))
POSES = dict(face=('front', 'left_shallow', 'left_deep', 'right_shallow', 'right_deep'), leg=('front', 'oblique', 'other'), innerwear=('front', 'other'))


def _is_point(p):
    return p is None or (isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p))


def validate(meta, folder, kind):
    """問題の一覧(空なら合格)"""
    bad = []
    if meta.get('schemaVersion') != SCHEMA: bad.append(f"schemaVersion が {SCHEMA} でない({meta.get('schemaVersion')!r})")
    i = meta.get('id')
    if not isinstance(i, str) or not i: bad.append('id が無い')
    elif i != os.path.basename(folder): bad.append(f'id({i})とフォルダ名が違う')
    elif len(i) <= 4 and i[:1].upper() in RESERVED and i[1:].isdigit(): bad.append(f'id({i})が依頼画像の ID と同じ形')
    if meta.get('kind') != kind: bad.append(f"kind が {kind} でない({meta.get('kind')!r})")
    if meta.get('shape') not in SHAPES[kind]: bad.append(f"shape が不明({meta.get('shape')!r})")
    if meta.get('pose') not in POSES[kind]: bad.append(f"pose が不明({meta.get('pose')!r})")
    if not isinstance(meta.get('mirrorSafe', False), bool): bad.append('mirrorSafe が true/false でない')
    lm = meta.get('landmarks')
    if not isinstance(lm, dict): bad.append('landmarks が無い'); lm = {}
    for k in REQUIRED[kind]:
        if k not in lm: bad.append(f'landmarks.{k} が無い(見えない点は null)')
    for k, p in lm.items():
        if not _is_point(p): bad.append(f'landmarks.{k} の形が違う')
        elif p is not None and not all(-.5 <= v <= 1.5 for v in p): bad.append(f'landmarks.{k} が範囲外 {p}')
    real = os.path.realpath(folder)
    for key in ('mask', 'image', 'contour', 'neck'):
        f = meta.get(key)
        if f is None: continue
        p = os.path.realpath(os.path.join(folder, f))
        if not p.startswith(real + os.sep): bad.append(f'{key} がフォルダの外を指している')
        elif not os.path.isfile(p): bad.append(f'{key} のファイルが無い({f})')
    if kind == 'face' and not meta.get('image'): bad.append('image(顔の透過画像)が無い')
    if kind == 'leg' and not meta.get('contour') and not meta.get('mask'): bad.append('contour(脚の輪郭)か mask(脚だけの画像)が無い')
    if kind == 'innerwear' and not (meta.get('image') and meta.get('mask')): bad.append('image(衣装の透過画像)か mask(本体の白黒)が無い')
    if not meta.get('source'): bad.append('source(出所)が無い')
    return bad


def load_all(kind, root=None):
    """(使える原型の一覧, 外した原型と理由)。並びは id 順(同点の時に使う)。"""
    assert kind in KINDS
    base = os.path.join(root or ROOT, kind)
    ok, rejected, seen = [], [], {}
    if not os.path.isdir(base): return ok, rejected
    for name in sorted(os.listdir(base)):
        folder = os.path.join(base, name)
        if not os.path.isdir(folder) or name.startswith(('_', '.')): continue
        f = os.path.join(folder, 'base.json')
        try:
            meta = json.load(open(f, encoding='utf-8'))
            if not isinstance(meta, dict): raise ValueError('JSON が辞書でない')
        except Exception as e:
            rejected.append(dict(folder=name, 理由=[f'base.json が読めない: {type(e).__name__}'])); continue
        bad = validate(meta, folder, kind)
        if not bad and meta['id'] in seen: bad = [f"id が重複({seen[meta['id']]} と同じ)"]
        if bad: rejected.append(dict(folder=name, 理由=bad)); continue
        seen[meta['id']] = name
        meta = dict(meta, _dir=folder)
        ok.append(meta)
    return ok, rejected


def path(meta, key):
    return os.path.join(meta['_dir'], meta[key])
