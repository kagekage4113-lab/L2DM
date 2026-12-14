"""選別の記録(out/basematch/<部位>.json)。"""
import json, os
import numpy as np


def _clean(x):
    if isinstance(x, dict): return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)): return [_clean(v) for v in x]
    if isinstance(x, (np.floating,)): return float(x)
    if isinstance(x, (np.integer,)): return int(x)
    if isinstance(x, np.ndarray): return x.tolist()
    return x


def save(cdir, part, rep):
    d = os.path.join(cdir, 'out', 'basematch'); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, part + '.json'), 'w', encoding='utf-8') as f:
        json.dump(_clean(rep), f, ensure_ascii=False, indent=1)


def save_layers(cdir, part, made):
    """比べた候補の層(RGBA 0〜1)を out/basematch/<部位>_<ID>.png に残す(比較画像を作るため)。"""
    from PIL import Image
    d = os.path.join(cdir, 'out', 'basematch'); os.makedirs(d, exist_ok=True)
    for i, a in made.items():
        Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).save(os.path.join(d, f'{part}_{i}.png'))
