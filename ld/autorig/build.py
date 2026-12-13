"""完成したスプライトから Unity の揺れ設定を作る。座標は切り出した画像の左上基準。"""
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt

from . import dispatch, export, strand_motion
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
    log['自動リギング'] = summary
    tmp = layout / 'ld_autorig.tmp'
    tmp.write_text(json.dumps(dict(parts=results), ensure_ascii=False, allow_nan=False, separators=(',', ':')), encoding='utf8')
    tmp.replace(layout / 'ld_autorig.json')

