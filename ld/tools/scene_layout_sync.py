"""Unity の場面(scene.unity)の部品の位置を、Layout/rough_layout.json と Parts の絵から決まる位置(LD > 組み立てと同じ式)と比べる。
  python3 tools/scene_layout_sync.py <Assets/LD/<キャラ>> [--write]
--write で、1.5px より大きくずれた部品の m_LocalPosition だけを書き換える(揺れの支点「<名前>_Pivot」があればそれごと動かす)。
ほかの値(Inspector の数値・並び・回転・大きさ)と、表で非表示の部品は触らない。部品の絵は作り直さない。"""
import sys, os, re, json, glob, math
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'unity_check'))
import yaml
from rig_player_scene import L

def docs(text):
    out = []
    for m in re.finditer(r'^--- !u!(\d+) &(-?\d+)( stripped)?\n(.*?)(?=^--- |\Z)', text, re.S | re.M):
        out.append((m.group(1), m.group(2), m.start(), m.end(), m.group(4)))
    return out

def meta_index(proj):
    g = {}
    for m in glob.glob(proj + '/**/*.meta', recursive=True):
        t = open(m, encoding='utf-8', errors='replace').read(4000)
        mm = re.search(r'^guid: ([0-9a-f]+)', t, re.M)
        if mm: g[mm.group(1)] = m[:-5]
    return g

def sprite_info(png):
    m = open(png + '.meta', encoding='utf-8').read()
    ppu = float(re.search(r'spritePixelsToUnits: ([\d.]+)', m).group(1))
    al = int(re.search(r'^\s+alignment: (\d+)', m, re.M).group(1))
    pv = re.search(r'spritePivot: \{x: ([-\d.e]+), y: ([-\d.e]+)\}', m)
    piv = {0: (.5, .5), 1: (0, 1), 2: (.5, 1), 3: (1, 1), 4: (0, .5), 5: (1, .5), 6: (0, 0), 7: (.5, 0), 8: (1, 0), 9: (float(pv.group(1)), float(pv.group(2))) if pv else (.5, .5)}[al]
    w, h = Image.open(png).size
    return ppu, piv, w, h

def analyse(d, write=False, tol=1.5):
    proj = d[:d.index('/Assets/')] + '/Assets'; G = meta_index(proj)
    path = d + '/scene.unity'; text = open(path, encoding='utf-8').read()
    D = docs(text); objs = {}
    for k, fid, s, e, body in D:
        try: y = yaml.load(body, Loader=L)
        except Exception: continue
        if not isinstance(y, dict): continue
        (ty, v), = list(y.items())[:1]
        objs[fid] = (k, ty, v, s, e)
    go = {f: v for f, (k, ty, v, s, e) in objs.items() if k == '1'}
    tr = {f: v for f, (k, ty, v, s, e) in objs.items() if k == '4'}
    sr = {f: v for f, (k, ty, v, s, e) in objs.items() if k == '212'}
    t_of_go = {str(v['m_GameObject']['fileID']): f for f, v in tr.items()}
    def world(t):
        chain = []
        while t and t != '0':
            chain.append(tr[t]); t = str(tr[t]['m_Father']['fileID'])
        M = np.eye(3)
        for v in reversed(chain):
            p, q, sc = v['m_LocalPosition'], v['m_LocalRotation'], v['m_LocalScale']
            a = 2 * math.atan2(float(q['z']), float(q['w']))
            R = np.array([[math.cos(a) * float(sc['x']), -math.sin(a) * float(sc['y']), float(p['x'])], [math.sin(a) * float(sc['x']), math.cos(a) * float(sc['y']), float(p['y'])], [0, 0, 1]])
            M = M @ R
        return M
    lay = json.load(open(d + '/Layout/rough_layout.json')); W, H = lay['canvasW'], lay['canvasH']
    Px = lambda x, y: np.array([(x - W / 2) / 100, (H / 2 - y) / 100])
    items = {i['name']: i for i in lay['items']}
    res = []; edits = []
    for f, v in sr.items():
        g = str(v['m_GameObject']['fileID']); name = go[g]['m_Name']
        if name not in items or not items[name].get('active', True): continue
        it = items[name]; guid = v['m_Sprite'].get('guid')
        png = G.get(guid)
        if not png or os.path.splitext(os.path.basename(png))[0] != it['png']: continue
        ppu, piv, w, h = sprite_info(png)
        t = t_of_go[g]; M = world(t)
        off = np.array([(.5 - piv[0]) * w / ppu, (.5 - piv[1]) * h / ppu, 1])
        cur = (M @ off)[:2]
        s = float(it.get('scale', 1)); exp = Px(it['x'] + w * s / 2, it['y'] + h * s / 2)
        dpx = (cur - exp) * 100
        res.append((name, round(float(dpx[0]), 1), round(float(dpx[1]), 1)))
        if write and math.hypot(*dpx) > tol:
            # 動かす入れ物: 親が「<名前>_Pivot」なら(揺れの支点)、それごと動かす
            mt = t; par = str(tr[t]['m_Father']['fileID'])
            if par != '0' and go[str(tr[par]['m_GameObject']['fileID'])]['m_Name'] == name + '_Pivot': mt = par
            Pm = world(str(tr[mt]['m_Father']['fileID'])) if str(tr[mt]['m_Father']['fileID']) != '0' else np.eye(3)
            delta = np.linalg.solve(Pm[:2, :2], exp - cur)
            edits.append((mt, delta))
    if write and edits:
        # テキストの localPosition だけを書き換える(ほかの値・並びは触らない)
        pieces = []; last = 0
        for mt, delta in sorted(edits, key=lambda e: objs[e[0]][3]):
            k, ty, v, s, e = objs[mt]; body = text[s:e]
            p = v['m_LocalPosition']; nx, ny = float(p['x']) + delta[0], float(p['y']) + delta[1]
            body2, n = re.subn(r'm_LocalPosition: \{x: [^,]+, y: [^,]+, z: ([^}]+)\}', lambda m: f'm_LocalPosition: {{x: {nx:.7g}, y: {ny:.7g}, z: {m.group(1)}}}', body, count=1)
            assert n == 1
            pieces.append(text[last:s]); pieces.append(body2); last = e
        pieces.append(text[last:]); open(path, 'w', encoding='utf-8', newline='').write(''.join(pieces))
    return res, len(edits)

if __name__ == '__main__':
    r, n = analyse(sys.argv[1], '--write' in sys.argv)
    bad = [x for x in r if math.hypot(x[1], x[2]) > 1.5]
    print(os.path.basename(sys.argv[1]), '部品', len(r), 'ずれ>1.5px', len(bad), ('直した入れ物 %d' % n) if '--write' in sys.argv else '')
    for x in sorted(bad, key=lambda x: -math.hypot(x[1], x[2]))[:12]: print('   ', x)
