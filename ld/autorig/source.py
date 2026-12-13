"""キャラの出力フォルダ(chars/<キャラ>/out)から、1パーツ分の入力を集める。読むだけで書き込まない。"""
import hashlib
import json
import os
from dataclasses import dataclass, field

from .coords import placement_from_layout
from .mask import PartError, load_alpha


def project_root():
    """ld/autorig/ から2つ上(L2DM のルート、LD.bat がある所)。"""
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 16), b''):
            h.update(b)
    return h.hexdigest()


@dataclass
class PartInput:
    char: str
    part: str
    part_png: str
    layer_png: str
    layout_path: str
    rig_path: str
    part_alpha: object
    layer_alpha: object
    placement: object
    item: dict
    layout: dict
    rig: dict
    rig_hair: dict = None
    rig_sway: dict = None
    notes: list = field(default_factory=list)


def _load_json(path, tag):
    if not os.path.exists(path):
        raise PartError(f'{tag}: {os.path.basename(path)} がありません: {path}')
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def load_part(char, part, root=None, need_layer=True):
    root = root or project_root()
    out = os.path.join(root, 'chars', char, 'out')
    if not os.path.isdir(out):
        raise PartError(f'{char}/{part}: キャラの出力フォルダがありません: {out}')
    tag = f'{char}/{part}'
    part_png = os.path.join(out, 'unity', 'Parts', part + '.png')
    layer_png = os.path.join(out, 'layers', part + '.png')
    layout_path = os.path.join(out, 'unity', 'Layout', 'rough_layout.json')
    rig_path = os.path.join(out, 'unity', 'Layout', 'ld_rig.json')
    layout = _load_json(layout_path, tag)
    rig = _load_json(rig_path, tag) if os.path.exists(rig_path) else {}
    pa = load_alpha(part_png, tag + ' (Parts)')
    la = load_alpha(layer_png, tag + ' (layers)') if need_layer else None
    h, w = pa.shape
    pl, item = placement_from_layout(layout, part, w, h)
    notes = []
    if la is not None and la.shape != (int(layout['canvasH']), int(layout['canvasW'])):
        notes.append(f'layers の画像 {la.shape[1]}×{la.shape[0]} が全体 {layout["canvasW"]}×{layout["canvasH"]} と違う')
    hair = next((x for x in rig.get('hair', []) if x.get('name') == part), None)
    sway = next((x for x in rig.get('sway', []) if x.get('name') == part), None)
    return PartInput(char, part, part_png, layer_png, layout_path, rig_path, pa, la, pl, item, layout, rig, hair, sway, notes)
