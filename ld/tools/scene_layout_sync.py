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


SR_TMPL = """--- !u!1 &{g}
GameObject:
  m_ObjectHideFlags: 0
  m_CorrespondingSourceObject: {{fileID: 0}}
  m_PrefabInstance: {{fileID: 0}}
  m_PrefabAsset: {{fileID: 0}}
  serializedVersion: 6
  m_Component:
  - component: {{fileID: {t}}}
  - component: {{fileID: {r}}}
  m_Layer: 0
  m_Name: {name}
  m_TagString: Untagged
  m_Icon: {{fileID: 0}}
  m_NavMeshLayer: 0
  m_StaticEditorFlags: 0
  m_IsActive: 1
--- !u!4 &{t}
Transform:
  m_ObjectHideFlags: 0
  m_CorrespondingSourceObject: {{fileID: 0}}
  m_PrefabInstance: {{fileID: 0}}
  m_PrefabAsset: {{fileID: 0}}
  m_GameObject: {{fileID: {g}}}
  serializedVersion: 2
  m_LocalRotation: {{x: 0, y: 0, z: 0, w: 1}}
  m_LocalPosition: {{x: {x:.7g}, y: {y:.7g}, z: {z:.7g}}}
  m_LocalScale: {{x: {s:.7g}, y: {s:.7g}, z: 1}}
  m_ConstrainProportionsScale: 0
  m_Children: []
  m_Father: {{fileID: {father}}}
  m_LocalEulerAnglesHint: {{x: 0, y: 0, z: 0}}
--- !u!212 &{r}
SpriteRenderer:
  m_ObjectHideFlags: 0
  m_CorrespondingSourceObject: {{fileID: 0}}
  m_PrefabInstance: {{fileID: 0}}
  m_PrefabAsset: {{fileID: 0}}
  m_GameObject: {{fileID: {g}}}
  m_Enabled: 1
  m_CastShadows: 0
  m_ReceiveShadows: 0
  m_DynamicOccludee: 1
  m_StaticShadowCaster: 0
  m_MotionVectors: 1
  m_LightProbeUsage: 1
  m_ReflectionProbeUsage: 1
  m_RayTracingMode: 0
  m_RayTraceProcedural: 0
  m_RenderingLayerMask: 1
  m_RendererPriority: 0
  m_Materials:
  - {{fileID: 10754, guid: 0000000000000000f000000000000000, type: 0}}
  m_StaticBatchInfo:
    firstSubMesh: 0
    subMeshCount: 0
  m_StaticBatchRoot: {{fileID: 0}}
  m_ProbeAnchor: {{fileID: 0}}
  m_LightProbeVolumeOverride: {{fileID: 0}}
  m_ScaleInLightmap: 1
  m_ReceiveGI: 1
  m_PreserveUVs: 0
  m_IgnoreNormalsForChartDetection: 0
  m_ImportantGI: 0
  m_StitchLightmapSeams: 1
  m_SelectedEditorRenderState: 0
  m_MinimumChartSize: 4
  m_AutoUVMaxDistance: 0.5
  m_AutoUVMaxAngle: 89
  m_LightmapParameters: {{fileID: 0}}
  m_SortingLayerID: 0
  m_SortingLayer: 0
  m_SortingOrder: {order}
  m_Sprite: {{fileID: 21300000, guid: {guid}, type: 3}}
  m_Color: {{r: 1, g: 1, b: 1, a: 1}}
  m_FlipX: {flip}
  m_FlipY: 0
  m_DrawMode: 0
  m_Size: {{x: {sw:.7g}, y: {sh:.7g}}}
  m_AdaptiveModeThreshold: 0.5
  m_SpriteTileMode: 0
  m_WasSpriteAssigned: 1
  m_MaskInteraction: 0
  m_SpriteSortPoint: 0
"""


def add_missing(d, write=False):
    """表(rough_layout.json)にあって場面に無い、表示する部品を、LD > 1 組み立てと同じ置き方で場面に足す(ただの絵として。揺れ・肘の仕組みは付けない)。"""
    path = d + '/scene.unity'; text = open(path, encoding='utf-8').read()
    objs = {}
    for k, fid, s, e, body in docs(text):
        try: y = yaml.load(body, Loader=L)
        except Exception: continue
        if isinstance(y, dict): (ty, v), = list(y.items())[:1]; objs[fid] = (k, v, s, e)
    go = {f: v for f, (k, v, s, e) in objs.items() if k == '1'}; tr = {f: v for f, (k, v, s, e) in objs.items() if k == '4'}
    t_of_go = {str(v['m_GameObject']['fileID']): f for f, v in tr.items()}
    names = {v.get('m_Name') for v in go.values()}
    def T(name, under=None):
        for g, v in go.items():
            if v.get('m_Name') == name and g in t_of_go:
                t = t_of_go[g]
                if under is None or str(tr[t]['m_Father']['fileID']) == under: return t
        return None
    if T('Avatar_LD') is None: return []
    def world(t):
        M = np.eye(3)
        chain = []
        while t and t != '0': chain.append(tr[t]); t = str(tr[t]['m_Father']['fileID'])
        for v in reversed(chain):
            p, q, sc = v['m_LocalPosition'], v['m_LocalRotation'], v['m_LocalScale']; a = 2 * math.atan2(float(q['z']), float(q['w']))
            M = M @ np.array([[math.cos(a) * float(sc['x']), -math.sin(a) * float(sc['y']), float(p['x'])], [math.sin(a) * float(sc['x']), math.cos(a) * float(sc['y']), float(p['y'])], [0, 0, 1]])
        return M
    lay = json.load(open(d + '/Layout/rough_layout.json')); W, H = lay['canvasW'], lay['canvasH']
    piv = {'body': 'BodyPivot', 'neck': 'NeckPivot', 'head': 'HeadPivot', 'face': 'Face'}
    used = {int(f) for f in objs}; nid = [max(used) + 1000]
    def new_id():
        nid[0] += 1; return str(nid[0])
    # 描く順: 古い組み立ての場面は、表と違う番号の付け方をしている(オペねこなど)。今ある部品の(表の順→場面の順)から、
    # 足す部品の場面の順を決める。間に整数が無い時は、同じ順にして z を少し手前(上に描く)にする(Unity は同じ順なら z で並べる)
    srs = {f: v for f, (k, v, s, e) in objs.items() if k == '212'}
    lorder = {i['name']: int(i['order']) for i in lay['items']}
    pairs = sorted({(lorder[go[str(v['m_GameObject']['fileID'])].get('m_Name')], int(v.get('m_SortingOrder', 0))) for v in srs.values() if go.get(str(v['m_GameObject']['fileID']), {}).get('m_Name') in lorder})
    same = all(a == b for a, b in pairs)
    def scene_order(o):
        if same or not pairs: return o, 0.
        lo = [p for p in pairs if p[0] <= o]; hi = [p for p in pairs if p[0] > o]
        if lo and lo[-1][0] == o: return lo[-1][1], 0.
        if not lo: return hi[0][1] - 1, 0.
        sl = max(p[1] for p in lo); su = min(p[1] for p in hi) if hi else sl + 2
        return (sl + 1, 0.) if sl + 1 < su else (sl, -0.001)
    added = []; blocks = []; kids = {}
    for it in lay['items']:
        if not it.get('active', True) or it['name'] in names: continue
        png = d + '/Parts/' + it['png'] + '.png'
        if not os.path.exists(png + '.meta'): added.append((it['name'], '絵か .meta が無いので足さない')); continue
        pb = (it.get('parent') or 'body').split('/'); father = T(piv.get(pb[0], 'BodyPivot'))
        if father and len(pb) > 1: father = T(pb[1], father) or father
        if father is None: added.append((it['name'], '支点が無いので足さない')); continue
        ppu, pv, w, h = sprite_info(png); s = float(it.get('scale', 1))
        exp = np.array([(it['x'] + w * s / 2 - W / 2) / 100, (H / 2 - (it['y'] + h * s / 2)) / 100])
        off = np.array([(.5 - pv[0]) * w / ppu * s, (.5 - pv[1]) * h / ppu * s])   # 絵の中心から支点まで
        Pm = world(father); loc = np.linalg.solve(Pm[:2, :2], exp - off - Pm[:2, 2])
        guid = re.search(r'^guid: ([0-9a-f]+)', open(png + '.meta', encoding='utf-8').read(), re.M).group(1)
        g, t, r = new_id(), new_id(), new_id(); so, z = scene_order(int(it['order']))
        blocks.append(SR_TMPL.format(g=g, t=t, r=r, name=it['name'], x=loc[0], y=loc[1], s=s, father=father, z=z, order=so, guid=guid, flip=1 if it.get('flip') else 0, sw=w / ppu, sh=h / ppu))
        kids.setdefault(father, []).append(t); added.append((it['name'], '足した(親 %s、表の描く順 %d → 場面 %d%s)' % (go[str(tr[father]['m_GameObject']['fileID'])]['m_Name'], it['order'], so, '・手前へ z' if z else '')))
    if write and blocks:
        pieces = []; last = 0
        for father in sorted(kids, key=lambda f: objs[f][2]):
            k, v, s, e = objs[father]; body = text[s:e]
            add = ''.join(f'  - {{fileID: {t}}}\n' for t in kids[father])
            if re.search(r'm_Children: \[\]', body): body = body.replace('m_Children: []', 'm_Children:\n' + add.rstrip('\n'), 1)
            else:
                m = re.search(r'm_Children:\n((?:  - \{fileID: -?\d+\}\n)+)', body); body = body[:m.end()] + add + body[m.end():]
            pieces.append(text[last:s]); pieces.append(body); last = e
        pieces.append(text[last:]); out = ''.join(pieces)
        if not out.endswith('\n'): out += '\n'
        open(path, 'w', encoding='utf-8', newline='').write(out + ''.join(blocks))
    return added


if __name__ == '__main__' and '--add' in sys.argv:
    for n, what in add_missing(sys.argv[1], '--write' in sys.argv): print('   ', n, what)
