"""Unity に入れ済みのキャラ(Assets/LD/<キャラ>/)で、網目の布のデータ(Layout/autocloth_<部品名>.json)が無い部品に、
入れ済みの絵から作って書く。chars/ の素材が無いキャラ(別の所で組み立てたキャラ)や、布データができる前に入れたキャラ用。
ふだんは ld.py build → install で自動で入るので要らない。

使い方(L2DM のルートで):
  python ld/tools/autocloth_installed.py unity_test               # Assets/LD/ の全キャラ
  python ld/tools/autocloth_installed.py unity_test Youmu04 Flandre
  python ld/tools/autocloth_installed.py unity_test --dry-run      # 書かずに、作れるか・作れない理由だけ出す
  python ld/tools/autocloth_installed.py unity_test --redo         # 今ある autocloth_*.json も作り直す

ld.py build と同じ決め方(キャラ名・部品名では変えない):
  - 揺れもの(Layout/ld_rig.json の sway)のうち、広がる布・肩で留まる布だけ(種類は ld_autorig.json、無ければ
    rig の kind と絵の形で dispatch.py が決める)。垂れる細いもの(ネクタイなど)は今の揺れ方のまま。
  - 試験(cloth_check.check)に通ったものだけ書く。通らない・作れないときは理由を出す。
  - スカートの後ろの布(skirt_back)は、前の布(sway_skirt)のデータがある時だけ、横の端を前の布につないで作る。
Unity では確かめていない(Python で同じ計算をしただけ)。書いた後、Unity で「LD > 13」を押す。
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from autorig import cloth_check, dispatch, export  # noqa: E402
from autorig.mask import PartError, load_alpha  # noqa: E402
from autorig.source import sha256  # noqa: E402

BACKS = {'skirt_back': 'sway_skirt'}      # 後ろの布 → 前の布(autorig/build.py と同じ)


def _read(path):
    return json.loads(Path(path).read_text(encoding='utf8'))


def _kinds(lay, rig, parts):
    """揺れものの名前 → 種類。ld_autorig.json にあればそれ、無ければ rig の kind と絵の形で決める。"""
    auto = {}
    if (lay / 'ld_autorig.json').exists():
        auto = {p['part']: p.get('kind') for p in _read(lay / 'ld_autorig.json').get('parts', [])}
    out = {}
    for s in rig.get('sway', []):
        n = s['name']
        if auto.get(n):
            out[n] = auto[n]
            continue
        png = parts / (n + '.png')
        if png.exists():
            out[n] = dispatch.choose({'part': s.get('kind') or n[len('sway_'):]}, load_alpha(png)).kind
    return out


def run_char(d, dry, redo):
    lay, parts = d / 'Layout', d / 'Parts'
    if not (lay / 'ld_rig.json').exists() or not (lay / 'rough_layout.json').exists():
        return [f'{d.name}: Layout に ld_rig.json / rough_layout.json がないので飛ばしました']
    rig = _read(lay / 'ld_rig.json')
    index = {it['name']: it for it in _read(lay / 'rough_layout.json')['items']}
    pivots = {s['name']: (s.get('pivot') or s.get('anchor')) for s in rig.get('sway', [])}
    kinds = _kinds(lay, rig, parts)
    log, made = [], set()
    for name, kind in kinds.items():
        target = lay / f'autocloth_{name}.json'
        if kind not in cloth_check.KINDS:
            continue
        if target.exists() and not redo:
            log.append(f'{d.name}/{name}: もうあります'); made.add(name); continue
        it, png = index.get(name), parts / (name + '.png')
        if it is None or not png.exists():
            log.append(f'{d.name}/{name}: 絵か配置がないので作れません'); continue
        pv = pivots.get(name)
        anchor = (pv[0] - it['x'], pv[1] - it['y']) if pv else None
        try:
            data, tests = cloth_check.make(name, kind, load_alpha(png), anchor, sha256(png))
        except (PartError, ValueError, IndexError, ArithmeticError) as exc:
            log.append(f'{d.name}/{name}: 作れません({exc})'); continue
        failed = [f'{t[0]}({t[2]})' for t in tests if not t[1]]
        if failed:
            log.append(f'{d.name}/{name}: 試験に通らないので書きません: ' + '、'.join(failed)); continue
        if not dry:
            export.write(str(target), data)
        made.add(name)
        log.append(f'{d.name}/{name}: ' + ('作れます(書いていません)' if dry else '書きました') + f'({kind})')
    for back, front in BACKS.items():
        target = lay / f'autocloth_{back}.json'
        bpng, fpng = parts / (back + '.png'), parts / (front + '.png')
        if not bpng.exists() or front not in made or back not in index or front not in index:
            continue
        if target.exists() and not redo:
            log.append(f'{d.name}/{back}: もうあります'); continue
        bi, fi = index[back], index[front]
        pv = pivots.get(front)
        fanchor = (pv[0] - fi['x'], pv[1] - fi['y']) if pv else None
        try:
            data, tests = cloth_check.make_back(back, front, load_alpha(fpng), fanchor, load_alpha(bpng),
                                                (fi['x'] - bi['x'], fi['y'] - bi['y']), sha256(bpng))
        except (PartError, ValueError, IndexError, ArithmeticError) as exc:
            log.append(f'{d.name}/{back}: 後ろの布を作れません({exc})'); continue
        failed = [f'{t[0]}({t[2]})' for t in tests if not t[1]]
        if failed:
            log.append(f'{d.name}/{back}: 後ろの布は試験に通らないので書きません: ' + '、'.join(failed)); continue
        if not dry:
            export.write(str(target), data)
        log.append(f'{d.name}/{back}: ' + ('作れます(書いていません)' if dry else '書きました') + f'(後ろの布、{front} につなぐ)')
    if not any(k in cloth_check.KINDS for k in kinds.values()):
        log.append(f'{d.name}: 広がる布・肩で留まる布に割り振られた部品がありません(布として分けた絵がない)')
    return log


def main():
    ap = argparse.ArgumentParser(description='入れ済みのキャラに網目の布のデータを作る')
    ap.add_argument('project', help='Unity プロジェクトのフォルダ(Assets がある所)')
    ap.add_argument('chars', nargs='*', help='キャラ(Assets/LD/ の下のフォルダ名)。省略で全部')
    ap.add_argument('--dry-run', action='store_true'); ap.add_argument('--redo', action='store_true')
    a = ap.parse_args()
    root = Path(a.project) / 'Assets' / 'LD'
    names = a.chars or sorted(p.name for p in root.iterdir() if p.is_dir())
    for n in names:
        for line in run_char(root / n, a.dry_run, a.redo):
            print(line)


if __name__ == '__main__':
    main()
