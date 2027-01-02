#!/usr/bin/env python3
"""rig_player_check.sh 用: Unity の場面(scene.unity)を、仮の Unity(rig_player_unity.cs.txt)が読める形に写す。
  python3 rig_player_scene.py scene <scene.unity> <rig.json> <出力フォルダ>   … 今ある場面をそのまま
  python3 rig_player_scene.py layout <Layout と Parts のフォルダ> <rig.json> <出力フォルダ>  … 場面をまだ組み立てていないキャラ(部品の置き場所だけを同じにする)
  python3 rig_player_scene.py arm   <ArmIK のフォルダ> <rig.json> <出力フォルダ>  … 場面の無い腕の試作(LDArmIKSetup の BuildArm と同じ並びを作る)
場面・素材には書き込まない。リグの部品(LDRigSolver・LDPosePlayer・LDRigPlayer)が場面に無ければ、アバターに付け足す。"""
import glob, json, os, re, struct, sys
import numpy as np, yaml
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(HERE + '/../../..')
POSES = REPO + '/ld/rig/poses.json'
KIND = {'1': 'GameObject', '4': 'Transform', '212': 'SpriteRenderer', '23': 'MeshRenderer', '33': 'MeshFilter', '20': 'Camera'}


class L(getattr(yaml, 'CSafeLoader', yaml.SafeLoader)):
    pass


L.yaml_implicit_resolvers = {k: [r for r in v if r[0] in ('tag:yaml.org,2002:int', 'tag:yaml.org,2002:float', 'tag:yaml.org,2002:null')] for k, v in L.yaml_implicit_resolvers.items()}
L.add_implicit_resolver('tag:yaml.org,2002:float', re.compile(r'^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$'), list('-+0123456789.'))


def image(path, out, guid):
    a = np.array(Image.open(path).convert('RGBA')); f = guid + '.rgba'
    if not os.path.exists(f'{out}/{f}'):
        with open(f'{out}/{f}', 'wb') as o:
            o.write(struct.pack('<ii', a.shape[1], a.shape[0])); o.write(a.tobytes())
    return f


def num(d, k, v=0.0):
    return float(d.get(k, v))


def leg_art(folder, objs, assets, out):
    """分けた脚の絵(rig.legs)があれば、LDRigPlayer に入れる"""
    if not folder or not os.path.exists(folder + '/legs.json'): return
    d = next(o for o in objs if o['type'] == 'LDRigPlayer')['data']
    if 'legsJson' in d: return          # 場面にもう入っている(見本の場面)
    assets['legsjson'] = dict(kind='text', file=os.path.abspath(folder + '/legs.json'), name='legs'); d['legsJson'] = {'fileID': '1', 'guid': 'legsjson'}
    for k, n in (('legL', 'leg_L'), ('legR', 'leg_R'), ('bodyRest', 'body_rest')):
        f = next((p for p in (f'{folder}/Parts/{n}.png', f'{folder}/{n}.png') if os.path.exists(p)), None)
        if f: assets[n] = dict(kind='image', file=image(f, out, n), name=n, ppu=100., px=.5, py=.5); d[k] = {'fileID': '1', 'guid': n}


def arm_art(folder, objs, assets, out):
    """体から切り離した腕(rig.arms)があれば、ひじから先の絵の代わりに置く(LDRigSetup の「切り離した腕を入れる」と同じ並び)"""
    if not folder or not os.path.exists(folder + '/arms.json'): return
    J = json.load(open(folder + '/arms.json'))
    if not J['arms'] or any(o['type'] == 'LDArmMesh' for o in objs): return
    names = {o['id']: o['name'] for o in objs if o['type'] == 'GameObject'}; sr = {names.get(o['go']): o for o in objs if o['type'] == 'SpriteRenderer'}; tr = {o['go']: o for o in objs if o['type'] == 'Transform'}
    body = sr['body']; bt = tr[body['go']]; up = next(o for o in objs if o['type'] == 'Transform' and bt['id'] in o['data']['kids']); n = [0]; R = lambda i: {'fileID': i}
    x, y, w, h = J['body']['box']; c = (bt['data']['p']['x'] - (x + w / 2) / 100, bt['data']['p']['y'] + (y + h / 2) / 100)      # 画素 → 体の親の座標

    def img(f):
        assets['arms_' + f] = dict(kind='image', file=image(f'{folder}/{f}.png', out, 'arms_' + f), name=f, ppu=100., px=.5, py=.5); return {'fileID': '1', 'guid': 'arms_' + f}

    def new(name, parent, x, y, sx=1.):
        n[0] += 1; g, t = f'ag{n[0]}', f'at{n[0]}'; d = dict(p=dict(x=x, y=y, z=0.), s=dict(x=sx, y=1., z=1.), r=dict(x=0., y=0., z=0., w=1.), kids=[])
        o = dict(type='Transform', id=t, go=g, enabled=True, data=d); objs.append(dict(type='GameObject', id=g, go='', name=name, active=True)); objs.append(o); parent['data']['kids'].append(t); return g, t, o

    def comp(ty, g, data):
        n[0] += 1; objs.append(dict(type=ty, id=f'ac{n[0]}', go=g, enabled=True, data=data))
    body['data']['sprite'] = img('body_rest'); W = J['image'][0]
    for a in J['arms']:
        f = sr.get('forearm_' + a['id']); order = f['data']['order'] if f else body['data']['order'] + 2
        if f: objs[:] = [o for o in objs if not (o['type'] == 'SpriteRenderer' and o['go'] == f['go'])]
        g, _, o = new('Arm_' + a['id'], up, c[0] + (W / 100 if a['mirror'] else 0), c[1], -1. if a['mirror'] else 1.); P = lambda q: (q[0] / 100, -q[1] / 100)
        s, e, k, hc = P(a['shoulder']), P(a['elbow']), P(a['wrist']), P(a['hand']); _, ts, so = new('肩の支点', o, *s); _, te, eo = new('肘の支点', so, e[0] - s[0], e[1] - s[1]); _, tw, wo = new('手首の支点', eo, k[0] - e[0], k[1] - e[1]); _, th, _ = new('手の中心', wo, hc[0] - k[0], hc[1] - k[1])
        mg, _, _ = new('腕の網目', o, 0., 0.); comp('MeshFilter', mg, {}); comp('MeshRenderer', mg, dict(order=float(order))); tl = P(a['topLeft'])
        comp('LDArmMesh', mg, dict(shoulder=R(ts), elbow=R(te), wrist=R(tw), handCenter=R(th), texture=img('arm_' + a['id']), frontTexture=img('front_' + a['id']), behindOrder=body['data']['order'] - 1, pixelsPerUnit=100., topLeft=dict(x=tl[0], y=tl[1]), sortingOrder=float(order), step=3., wristBendsSleeve=1., shoulderPin=0., reachPx=round(.6 * a['width'], 1), fadePx=round(.4 * a['width'], 1), **json.loads(os.environ.get('ARM', '{}'))))
        comp('LDArmIK', g, dict(shoulder=R(ts), elbow=R(te), wrist=R(tw), grabPoint=R(th), side=1.))
    assets['rigjson'] = dict(kind='text', file=os.path.abspath(folder + '/rig.json'), name='rig'); d = next(o for o in objs if o['type'] == 'LDRigPlayer')['data']; d['rigJson'] = {'fileID': 0, 'guid': 'rigjson'}
    if 'bodyRest' in d and os.path.exists(folder + '/body_rest_legs.png'): d['bodyRest'] = img('body_rest_legs')


def arm3d(folder, root, objs, assets, out):
    """立体の腕(rig.arm3d)があれば、メニュー LD > 20 立体の腕 と同じように LDArm3D を付ける"""
    if not os.path.exists(folder + '/arm3d.json'): raise SystemExit('立体の腕がありません: ' + folder)
    d = {}; T = lambda k, f: (assets.__setitem__('a3_' + k, dict(kind='text', file=os.path.abspath(f), name=os.path.basename(f)[:-5])), d.__setitem__(k, {'fileID': '1', 'guid': 'a3_' + k}))
    def I(k, f):
        if os.path.exists(f'{folder}/{f}.png'): assets['a3_' + k] = dict(kind='image', file=image(f'{folder}/{f}.png', out, f"a3_{k}_{int(os.path.getmtime(f'{folder}/{f}.png'))}"), name=f, ppu=100., px=.5, py=.5); d[k] = {'fileID': '1', 'guid': 'a3_' + k}
    T('armJson', folder + '/arm3d.json'); T('meshJson', (os.environ.get('ARM3D_DIR') or REPO + '/ld/rig/arm3d') + '/ld_arm3d.json'); T('posesJson', (os.environ.get('ARM3D_DIR') or REPO + '/ld/rig/arm3d') + '/ld_arm3d_poses.json'); I('sleeveL', 'arm_L'); I('sleeveR', 'arm_R'); I('shoulderL', 'shoulder_L'); I('shoulderR', 'shoulder_R'); I('depth', 'depth'); I('body', 'body_rest'); I('bodyLegs', 'body_rest_legs')
    if os.path.exists(folder + '/rig.json'): T('rigJson', folder + '/rig.json')
    hands = os.environ.get('HANDS') or os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(folder)))) + '/OpenekoLD/Arm3D'      # 手の絵(無ければ立体の手)
    if os.path.exists(hands + '/ld_arm3d_hands.json'): T('handsJson', hands + '/ld_arm3d_hands.json'); assets['a3_handsArt'] = dict(kind='image', file=image(hands + '/ld_arm3d_hands.png', out, f"a3_hands_{int(os.path.getmtime(hands + '/ld_arm3d_hands.png'))}"), name='hands', ppu=100., px=.5, py=.5); d['handsArt'] = {'fileID': '1', 'guid': 'a3_handsArt'}
    objs.append(dict(type='LDArm3D', id='a3', go=root, enabled=True, data=d))


def add_rig(objs, root_go, rig, assets):
    have = {o['type'] for o in objs}
    assets['rigjson'] = {'kind': 'text', 'file': os.path.abspath(rig), 'name': 'rig'}
    assets['posesjson'] = {'kind': 'text', 'file': POSES, 'name': 'ld_poses'}
    if 'LDRigPlayer' in have:
        return False
    objs.append(dict(type='LDRigSolver', id='r1', go=root_go, enabled=False, data={}))
    objs.append(dict(type='LDPosePlayer', id='r2', go=root_go, enabled=False, data={'solver': {'fileID': 'r1'}, 'posesJson': {'fileID': 0, 'guid': 'posesjson'}}))
    objs.append(dict(type='LDRigPlayer', id='r3', go=root_go, enabled=True, data={'rigJson': {'fileID': 0, 'guid': 'rigjson'}}))
    return True


def scene(path, rig, out):
    proj = path[:path.index('/Assets/')] + '/Assets'; metas = {}
    for m in glob.glob(proj + '/**/*.meta', recursive=True):
        t = open(m, errors='ignore').read(); g = re.search(r'guid: (\w+)', t)
        if g: metas[g.group(1)] = (m[:-5], t)
    raw = re.split(r'\n?--- ', open(path, encoding='utf8').read())[1:]; objs = []; assets = {}; used = set()
    root = None
    for b in raw:
        h, body = b.split('\n', 1); t, i = re.match(r'!u!(\d+) &(-?\d+)', h).groups()
        if t not in KIND and t != '114': continue
        d = yaml.load(body, Loader=L); d = next(iter(d.values())); go = str(int(d['m_GameObject']['fileID'])) if 'm_GameObject' in d else ''
        o = dict(id=i, go=go, enabled=d.get('m_Enabled', 1) == 1)
        if t == '1': o.update(type='GameObject', name=str(d['m_Name']), active=d['m_IsActive'] == 1)
        elif t == '4':
            o.update(type='Transform', data=dict(p=d['m_LocalPosition'], s=d['m_LocalScale'], r=d['m_LocalRotation'], kids=[str(int(c['fileID'])) for c in d['m_Children'] or []]))
            o['top'] = int(d['m_Father']['fileID']) == 0
        elif t in ('212', '23'):
            o.update(type=KIND[t], data=dict(order=float(d['m_SortingOrder'])))
            if t == '212': o['data'].update(sprite=d['m_Sprite'], flipX=d['m_FlipX'] == 1, flipY=d['m_FlipY'] == 1, color=d['m_Color'])
        elif t == '114':
            p = metas.get(d['m_Script'].get('guid', ''))
            if not p: continue
            o.update(type=os.path.basename(p[0])[:-3], data={k: v for k, v in d.items() if not k.startswith('m_')})
        else: o.update(type=KIND[t], data={})
        objs.append(o)

    def refs(v):
        if isinstance(v, dict):
            if 'guid' in v: used.add(str(v['guid']))
            v = {k: refs(x) for k, x in v.items()}
            if 'fileID' in v: v['fileID'] = str(int(v['fileID'])); v.update({'guid': str(v['guid'])} if 'guid' in v else {})
            return v
        if isinstance(v, list): return [refs(x) for x in v]
        return float(v) if isinstance(v, int) and not isinstance(v, bool) else v
    for o in objs:
        if 'data' in o: o['data'] = refs(o['data'])
    for g in used:
        if g not in metas: continue
        f, t = metas[g]
        if f.lower().endswith('.png'):
            ppu = float(re.search(r'spritePixelsToUnits: ([\d.]+)', t).group(1)); al = int(re.search(r'\n  alignment: (\d+)', t).group(1)); pv = re.search(r'spritePivot: \{x: ([-\d.]+), y: ([-\d.]+)\}', t)
            px, py = (float(pv.group(1)), float(pv.group(2))) if al == 9 else ({0: .5, 1: 0, 2: .5, 3: 1, 4: 0, 5: 1, 6: 0, 7: .5, 8: 1}[al], {0: .5, 1: 1, 2: 1, 3: 1, 4: .5, 5: .5, 6: 0, 7: 0, 8: 0}[al])
            assets[g] = dict(kind='image', file=image(f, out, g), name=os.path.basename(f)[:-4], ppu=ppu, px=float(px), py=float(py))
        elif f.endswith(('.json', '.txt')): assets[g] = dict(kind='text', file=os.path.abspath(f), name=os.path.basename(f).rsplit('.', 1)[0])
    names = {o['id']: o['name'] for o in objs if o['type'] == 'GameObject'}
    # 顔の向きのデータ(Layout/ld_faceturn.json)があるキャラには、メニュー LD > 17 と同じように LDFaceTurn を付ける
    ft = os.path.dirname(path) + '/Layout/ld_faceturn.json'
    if os.path.exists(ft) and not any(o['type'] == 'LDFaceTurn' for o in objs):
        assets['faceturn'] = dict(kind='text', file=ft, name='ld_faceturn'); pngs = {i['png'] for k in json.load(open(ft))['keys'] for i in k.get('images') or []}; ims = []
        for q in sorted(pngs):
            f = f'{os.path.dirname(path)}/Parts/{q}.png'
            if not os.path.exists(f): continue
            assets['ft_' + q] = dict(kind='image', file=image(f, out, 'ft_' + q), name=q, ppu=100., px=.5, py=.5); ims.append({'fileID': '1', 'guid': 'ft_' + q})
        go = next(o['go'] for o in objs if o['type'] == 'LDFace')
        for o in objs:
            if o['type'] == 'OpenekoHeadTurn': o['enabled'] = False
        objs.append(dict(type='LDFaceTurn', id='ft', go=go, enabled=True, data={'json': {'fileID': '1', 'guid': 'faceturn'}, 'images': ims, 'testKeys': False}))
    root = next(o['go'] for o in objs if o['type'] == 'Transform' and o['top'] and names[o['go']].startswith('Avatar'))
    add_rig(objs, root, rig, assets); leg_art(os.path.dirname(path) + '/Rig/legs', objs, assets, out)
    if os.environ.get('ARMS'): arm_art(os.path.dirname(rig) + '/generated/arms', objs, assets, out)
    if os.environ.get('ARM3D'): arm3d(os.path.dirname(path) + '/Rig/arm3d', root, objs, assets, out)
    json.dump(dict(root=names[root], objects=objs, assets=assets), open(out + '/scene.json', 'w'), ensure_ascii=False)


def layout(folder, rig, out):
    lay = json.load(open(folder + '/Layout/rough_layout.json', encoding='utf-8-sig')); rj = json.load(open(rig, encoding='utf-8-sig')); W, H = lay['canvasW'], lay['canvasH']; objs = []; assets = {}; n = [0]; trs = {}; pos = {}
    bone = {b['name']: b['head'] for b in rj['bones']}

    def new(name, parent, x, y, s=1.):
        n[0] += 1; g, t = f'g{n[0]}', f't{n[0]}'; pos[t] = (x, y); px, py = pos.get(parent, (0., 0.))
        objs.append(dict(type='GameObject', id=g, go='', name=name, active=True)); d = dict(p=dict(x=x - px, y=y - py, z=0.), s=dict(x=s, y=s, z=1.), r=dict(x=0., y=0., z=0., w=1.), kids=[])
        objs.append(dict(type='Transform', id=t, go=g, enabled=True, data=d)); trs[t] = d
        if parent: trs[parent]['kids'].append(t)
        return g, t
    at = lambda q: ((q[0] - W * .5) / 100, (H * .5 - q[1]) / 100)
    rg, rt = new('Avatar_LD', None, 0., 0.); _, body = new('BodyPivot', rt, *at(bone['Hips'])); _, neck = new('NeckPivot', body, *at(bone['Neck'])); _, head = new('HeadPivot', neck, *at(bone['Head']))
    for i in lay['items']:
        f = f"{folder}/Parts/{i['png']}.png"
        if not i.get('active', True) or not os.path.exists(f): continue
        w, h = Image.open(f).size; s = float(i.get('scale') or 1); p = i.get('parent'); g, _ = new(i['name'], head if p in ('head', 'face') else neck if i['name'] == 'neck' else body, *at((i['x'] + w * s / 2, i['y'] + h * s / 2)), s)
        assets[i['png']] = dict(kind='image', file=image(f, out, i['png']), name=i['png'], ppu=100., px=.5, py=.5); n[0] += 1
        objs.append(dict(type='SpriteRenderer', id=f'c{n[0]}', go=g, enabled=True, data=dict(order=float(i['order']), sprite={'fileID': '1', 'guid': i['png']}, flipX=bool(i.get('flip')), flipY=False, color=dict(r=1., g=1., b=1., a=1.))))
    add_rig(objs, rg, rig, assets); leg_art(os.path.dirname(rig) + '/generated/legs', objs, assets, out)
    json.dump(dict(root='Avatar_LD', objects=objs, assets=assets), open(out + '/scene.json', 'w'), ensure_ascii=False)


def arm(folder, rig, out):
    lay = json.load(open(folder + '/arm_layout.json')); objs = []; assets = {}; n = [0]; ppu = lay.get('pixelsPerUnit', 100.)
    U = lambda x, y: ((x - lay['width'] * .5) / ppu, (lay['height'] * .5 - y) / ppu)
    trs = {}

    def new(name, parent, x=0., y=0., sx=1.):
        n[0] += 1; g = f'g{n[0]}'; t = f't{n[0]}'
        objs.append(dict(type='GameObject', id=g, go='', name=name, active=True)); d = dict(p=dict(x=x, y=y, z=0.), s=dict(x=sx, y=1., z=1.), r=dict(x=0., y=0., z=0., w=1.), kids=[])
        objs.append(dict(type='Transform', id=t, go=g, enabled=True, data=d)); trs[t] = d
        if parent: trs[parent]['kids'].append(t)
        return g, t

    def comp(ty, g, data, on=True):
        n[0] += 1; i = f'c{n[0]}'; objs.append(dict(type=ty, id=i, go=g, enabled=on, data=data)); return {'fileID': i}

    def img(f):
        assets[f] = dict(kind='image', file=image(folder + '/' + f, out, f.replace('/', '_')), name=os.path.basename(f)[:-4], ppu=ppu, px=.5, py=.5); return {'fileID': 1.0, 'guid': f}

    def spr(parent, p, x, y, order, on=True):
        g, _ = new(p['name'], parent, x, y); return comp('SpriteRenderer', g, dict(order=float(order), sprite=img(p['file']), flipX=False, flipY=False, color=dict(r=1., g=1., b=1., a=1.)), on)
    rg, rt = new('Avatar_Arm', None); cx = lay.get('centerX') or lay['width'] * .5
    b = next(p for p in lay['parts'] if p['name'] == 'body'); spr(rt, b, *U(b['x'] + b['w'] / 2, b['y'] + b['h'] / 2), 0)
    iks = []; hs = []
    for name, mir, order in (('Arm_R(反転)', -1., 2), ('Arm_L(画面左)', 1., 4)):
        c = U(cx, 0)[0]; g, t = new(name, rt, c, 0., mir); P = lambda q: (U(q['x'], q['y'])[0] - c, U(q['x'], q['y'])[1])
        s, e, w = P(lay['shoulder']), P(lay['elbow']), P(lay['wrist']); hc = P(lay['handCenter'])
        _, ts = new('肩の支点', t, *s); _, te = new('肘の支点', ts, e[0] - s[0], e[1] - s[1]); _, tw = new('手首の支点', te, w[0] - e[0], w[1] - e[1]); _, th = new('手の中心', tw, hc[0] - w[0], hc[1] - w[1])
        R = lambda i: {'fileID': i}
        mg, _ = new('腕の網目', t); comp('MeshFilter', mg, {}); comp('MeshRenderer', mg, dict(order=float(order))); tl = P(lay['armTopLeft'])
        comp('LDArmMesh', mg, dict(shoulder=R(ts), elbow=R(te), wrist=R(tw), handCenter=R(th), texture=img(lay['armTexture']), pixelsPerUnit=ppu, topLeft=dict(x=tl[0], y=tl[1]), sortingOrder=float(order), wristBendsSleeve=0.))
        ik = comp('LDArmIK', g, dict(shoulder=R(ts), elbow=R(te), wrist=R(tw), grabPoint=R(th), side=1.)); _, hg = new('手の絵', tw); hands = []
        for p in lay['hands']:
            q = U(p['x'] + p['w'] / 2, p['y'] + p['h'] / 2); hands.append(dict(name=p['name'], renderer=spr(hg, p, q[0] - c - w[0], q[1] - w[1], order - 1, p['name'] == lay.get('handNormal', 'original'))))
        hs.append(dict(arm=ik, handCenter=R(th), hands=hands, normalHand=lay.get('handNormal') or 'original', crossedHand=lay.get('handCrossed') or 'rest')); iks.append((ik, g))
    for k in (0, 1): hs[k]['otherArm'] = iks[1 - k][0]; comp('LDHandSwitch', iks[k][1], hs[k])
    comp('LDArmOverlap', rg, {}); add_rig(objs, rg, rig, assets)
    json.dump(dict(root='Avatar_Arm', objects=objs, assets=assets), open(out + '/scene.json', 'w'), ensure_ascii=False)


if __name__ == '__main__':
    os.makedirs(sys.argv[4], exist_ok=True)
    {'scene': scene, 'arm': arm, 'layout': layout}[sys.argv[1]](os.path.abspath(sys.argv[2]), sys.argv[3], sys.argv[4])
