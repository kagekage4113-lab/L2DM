"""完成したスプライトから Unity の揺れ設定を作る。座標は切り出した画像の左上基準。"""
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt

from . import cloth_check, dispatch, export, strand_motion
from .mask import load_alpha, PartError
from .parts import branches, front_hair, shoulder, side_hair, skirt, tie
from .source import sha256


def _pin_line(points, width):
    x, y = points.T
    order = np.argsort(x)
    return np.interp(np.arange(width) + .5, x[order], y[order])


def _back(alpha, data):
    result = branches.analyze(alpha)
    count = len(result.branches)
    if not 1 <= count <= 12:
        raise PartError(f'検出した枝の数が範囲外です ({count})')
    # 分岐した束の共有部分は重みを混ぜる。透明な縁は最寄りの髪の重みで補う。
    weights = branches.weights(alpha, result)
    h, w = alpha.shape
    ys, xs = distance_transform_edt(weights.sum(0) == 0, return_distances=False, return_indices=True)
    rows = np.linspace(0, h - 1, min(49, h)).round().astype(int)
    cols = np.linspace(0, w - 1, min(33, w)).round().astype(int)
    grid = np.ix_(rows, cols)
    samples = weights[:, ys[grid], xs[grid]]
    paths = []
    for branch in result.branches:
        positions = np.linspace(0, branch.length, 33)
        points = np.column_stack([np.interp(positions, branch.s, col) for col in branch.path.T])
        paths.append(dict(points=export._flat(points)))
    data.update(paths=paths, weightWidth=len(cols), weightHeight=len(rows),
                weights=np.round(samples.ravel(), 5).tolist())
    return result


def _cloth(alpha, data, anchor, choice):
    width = alpha.shape[1]
    if choice.kind == dispatch.HANGING:
        result = tie.analyze(alpha, anchor_img=anchor)
        pins = np.full(width, result.neck_y)
    elif choice.kind == dispatch.SHOULDER:
        result = shoulder.analyze(alpha, anchor_img=anchor)
        if not result.panels:
            raise PartError('肩の固定位置を検出できません')
        x = np.arange(width)
        distances = [np.abs(x - np.clip(x, *p.fixed_x)) for p in result.panels]
        pins = np.choose(np.argmin(distances, axis=0), [_pin_line(p.fixed, width) for p in result.panels])
    else:
        result = skirt.analyze(alpha, anchor_img=anchor)
        pins = _pin_line(result.waist, width)
    if getattr(result, 'root_side', 'top') != 'top':
        raise PartError('下から固定する布は手動設定を使用します')
    data.update(kind=choice.kind, pins=pins.round(2).tolist())
    return result


def _contact_legs(out, item, size):
    """脚の原型の選別(out/basematch/leg.json)が残した、スカートの中の脚の縁を、この部品の画像ローカル px にする。
    無ければ None(脚との接触は使えない。布は今まで通り)。"""
    try:
        rep = json.loads((Path(out) / 'basematch' / 'leg.json').read_text(encoding='utf8'))
    except (OSError, ValueError):
        return None, None
    c = rep.get('接触用の脚') or {}
    legs = c.get('脚') or []
    if len(legs) != 2:
        return None, None
    w, h = size
    res = []
    for L in legs:
        y = L['y0'] + L['step'] * np.arange(len(L['left'])) - item['y']
        keep = (y >= 0) & (y <= h)
        if keep.sum() < 2:
            return None, None
        res.append(dict(y=y[keep], left=np.asarray(L['left'], float)[keep] - item['x'], right=np.asarray(L['right'], float)[keep] - item['x']))
    return res, c.get('元', '')


def _mesh_cloth(layout, name, kind, alpha, anchor, path, problems, made, summary, legs=None, leg_source=''):
    """スカート・ケープなど広がる布を、網目全体でつまめる布にする(Unity の LDMeshCloth、メニュー LD/13)。
    試験(止まっているときずれない・つまむと持ち上がる・離してもプリンのように揺れない など)に通ったものだけ書く。
    legs: 脚との接触(試作。既定はオフ)に使う脚の縁。広がる布(スカート)のときだけ。試験の合否には使わない。"""
    try:
        data, tests = cloth_check.make(name, kind, alpha, anchor, sha256(path))
        if legs is not None and kind == dispatch.FLARED:
            data.update(export.legs_to_dict(legs, leg_source))
            summary[name + ' 脚との接触'] = 'データあり(既定はオフ。脚の形: ' + leg_source + ')'
    except (PartError, ValueError, IndexError, ArithmeticError) as exc:
        problems.append(f'{name} のつまめる布を作れませんでした ({exc})')
        summary[name + ' つまめる布'] = '作れない'
        return
    failed = [f'{t[0]}({t[2]})' for t in tests if not t[1]]
    if failed:
        problems.append(name + ' のつまめる布は試験に通らないので書きませんでした: ' + '、'.join(failed))
        summary[name + ' つまめる布'] = '試験に不合格'
        return
    export.write(str(layout / f'autocloth_{name}.json'), data)
    made.add(name)
    summary[name + ' つまめる布'] = 'あり'


BACKS = {'skirt_back': 'sway_skirt'}      # 後ろの布 → 前の布


def _back_cloth(out, layout, index, rig, problems, made, summary):
    pivots = {p['name']: (p.get('pivot') or p.get('anchor')) for p in rig.get('sway', [])}
    for back, front in BACKS.items():
        if back not in index or front not in made or front not in index:
            continue
        bi, fi = index[back], index[front]
        bpath = out / 'unity/Parts' / (back + '.png'); fpath = out / 'unity/Parts' / (front + '.png')
        try:
            ba, fa = load_alpha(bpath), load_alpha(fpath)
            pv = pivots.get(front)
            fanchor = (pv[0] - fi['x'], pv[1] - fi['y']) if pv else None
            data, tests = cloth_check.make_back(back, front, fa, fanchor, ba, (fi['x'] - bi['x'], fi['y'] - bi['y']), sha256(bpath))
        except (PartError, ValueError, IndexError, ArithmeticError) as exc:
            problems.append(f'{back} の後ろの布を作れませんでした ({exc})')
            summary[back + ' 後ろの布'] = '作れない'
            continue
        failed = [f'{t[0]}({t[2]})' for t in tests if not t[1]]
        if failed:
            problems.append(back + ' の後ろの布は試験に通らないので書きませんでした: ' + '、'.join(failed))
            summary[back + ' 後ろの布'] = '試験に不合格'
            continue
        export.write(str(layout / f'autocloth_{back}.json'), data)
        made.add(back)
        summary[back + ' 後ろの布'] = 'あり(' + front + ' の横の端につなぐ)'


def generate(out, spec, log, problems):
    out = Path(out)
    layout = out / 'unity/Layout'
    rig = json.loads((layout / 'ld_rig.json').read_text(encoding='utf8'))
    items = json.loads((layout / 'rough_layout.json').read_text(encoding='utf8'))['items']
    index = {it['name']: it for it in items}
    entries = {'sway_' + e['part']: e for e in spec.get('sway', [])}
    layers = out / 'layers'
    face = load_alpha(layers / 'face_base.png')
    ys, xs = np.where(face > 127)
    box = (xs.min(), ys.min(), xs.max(), ys.max()) if xs.size else None
    results, summary = [], {}
    cloth_made = set()
    for part in rig.get('hair', []) + rig.get('sway', []):
        name = part['name']
        if name not in index:
            continue
        item = index[name]
        x, y = item['x'], item['y']
        path = out / 'unity/Parts' / (name + '.png')
        try:
            alpha = load_alpha(path)
            h, w = alpha.shape
            pivot = part.get('pivot') or part.get('anchor')
            anchor = (pivot[0] - x, pivot[1] - y) if pivot else None
            data = dict(schemaVersion=1, part=name, coordinate='image_local_px_top_left',
                        image=dict(width=w, height=h, alphaHash=export.alpha_hash(alpha)))
            if name.startswith('hair_side_'):
                res = side_hair.analyze(alpha, pivot_img=anchor)
                data = export.strand_to_dict(name, 'side', res, sha256(path), alpha)
            elif name.startswith('hair_front_') and 'hair_front_base' in index:
                strand = load_alpha(layers / (name + '.png'))
                base = load_alpha(layers / 'hair_front_base.png')
                res = front_hair.junction(strand, base)
                cols = np.arange(x, x + w)
                pins = np.interp(cols, np.arange(res.x0, res.x1), res.strong) - y
                ends = np.interp(cols, np.arange(res.x0, res.x1), res.end) - y
                data.update(kind='front', pins=pins.round(2).tolist(), fadeEnd=ends.round(2).tolist())
                if box:
                    head = np.where(base > 25)[1]
                    facts = strand_motion.facts_from_masks(name, strand > 25, res, box[3]-box[1]+1, head.min(), head.max())
                    motion = strand_motion.motion_from_facts(facts)
                    data.update(gain=motion.gain, frequency=motion.freq_hz, damping=motion.damping, phase=motion.idle_phase)
            elif name.startswith('hair_back'):
                data['kind'] = 'back'
                res = _back(alpha, data)
            elif name.startswith('sway_'):
                choice = dispatch.choose(entries.get(name, {'part': part.get('kind')}), load_alpha(layers / (name + '.png')), box)
                if choice.kind in cloth_check.KINDS:
                    legs, lsrc = _contact_legs(out, item, (w, h)) if choice.kind == dispatch.FLARED else (None, None)
                    _mesh_cloth(layout, name, choice.kind, alpha, anchor, path, problems, cloth_made, summary, legs, lsrc)
                res = _cloth(alpha, data, anchor, choice)
                if choice.status == 'review':
                    problems.append(name + ' の布の種類を確認してください')
            else:
                continue
            data.update(status=res.status, warnings=list(res.warnings))
            summary[name] = data['kind'] + ' ' + res.status
            if res.status != 'ready':
                problems.append(name + ' 自動リギング ' + res.status + ' ' + ' '.join(res.warnings))
            if res.status != 'fallback':
                results.append(data)
        except (PartError, ValueError, IndexError, ArithmeticError) as exc:
            problems.append(f'{name} の自動リギングを省略しました ({exc})')
    # スカートの後ろの布(脚の奥。ld.py が前のスカートから作った skirt_back)。前の布がつまめる布になった時だけ、
    # 横の端を前の布につないだ網目の布にする(Unity の LDMeshCloth の「前の布」)。
    _back_cloth(out, layout, index, rig, problems, cloth_made, summary)
    # 今回つまめる布にならなかった部品の、前回の autocloth_*.json を残さない(Unity で古い布が付かないように)
    for stale in layout.glob('autocloth_*.json'):
        if stale.stem[len('autocloth_'):] not in cloth_made:
            stale.unlink()
    log['自動リギング'] = summary
    tmp = layout / 'ld_autorig.tmp'
    tmp.write_text(json.dumps(dict(parts=results), ensure_ascii=False, allow_nan=False, separators=(',', ':')), encoding='utf8')
    tmp.replace(layout / 'ld_autorig.json')

