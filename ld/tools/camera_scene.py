#!/usr/bin/env python3
"""カメラで動かすシーン(scene_camera.unity)を、Unity を使わずに作る。メニュー「LD > 18 カメラで動かす」と同じ物を入れる。
  python ld/tools/camera_scene.py [<キャラ> ...]          名前を書かなければ、顔の向きのデータがあるキャラ全部
元のシーン(scene.unity。全身リグ付きの scene_rig.unity があればそちら)を写し、アバターに次を付ける。元のシーンは変えない。
  - 全身リグ(chars/<キャラ>/rig/rig.json がある時)と、分けた脚の絵
  - 顔の向き(Layout/ld_faceturn.json がある時。python -m rig.onepic で、絵1枚から作れる)
  - LDCameraLink・LDActor・LDFaceDrive・LDLively(生きて見える動き)・LDEyes(目の動き)・LDReact(光と気持ちの目の反応)・LDMouth(口の形)・LDStream(配信用の背景)・LDIdle(ふだんのしぐさ)・LDSpeak(喋る時の口と頭)
  - 立体の腕(Rig/arm3d/arm3d.json がある時。python ld/rig/arm3d.py build で作る)
  - 口の差分(LDFace の「口の差分」が空の時)
どのキャラも同じ決まり。無い物は付けないで、できる所だけにする。"""
import hashlib, json, os, re, shutil, sys
ROOT = os.path.abspath(os.path.dirname(os.path.abspath(__file__)) + '/../..'); PROJECT = ROOT + '/unity_test'; A = PROJECT + '/Assets'
MOUTH = ['', 'closed', 'smile', 'joy', 'flat', 'frown', 'a', 'i', 'u', 'e', 'o', 'omega', 'chevron', 'smirk']      # LDFace.Mouth の並び
HEAD = 'fileFormatVersion: 2\nguid: %s\n'
TEXT = 'TextScriptImporter:\n  externalObjects: {}\n  userData: \n  assetBundleName: \n  assetBundleVariant: \n'


def guid(path):
    return re.search(r'guid: (\w+)', open(path + '.meta', encoding='utf8').read()).group(1)


def meta(path, body):
    """.meta が無い時だけ作る。番号は場所の名前から決める(何度作っても同じ)"""
    if not os.path.exists(path + '.meta'):
        with open(path + '.meta', 'w', encoding='utf8', newline='\n') as o: o.write(HEAD % hashlib.md5(os.path.relpath(path, PROJECT).replace(os.sep, '/').encode()).hexdigest() + body)


def rig_files(c):
    d = f'{A}/LD/{c}/Rig'; src = f'{ROOT}/chars/{c}/rig'
    if not os.path.exists(d + '/rig.json'):
        if not os.path.exists(src + '/rig.json'): return False
        os.makedirs(d, exist_ok=True); shutil.copyfile(src + '/rig.json', d + '/rig.json')
    meta(d + '/rig.json', TEXT); legs = src + '/generated/legs'
    if not os.path.exists(d + '/legs/legs.json') and os.path.exists(legs + '/legs.json'):
        os.makedirs(d + '/legs/Parts', exist_ok=True); shutil.copyfile(legs + '/legs.json', d + '/legs/legs.json')
        for k in ('leg_L', 'leg_R', 'body_rest'):
            if os.path.exists(f'{legs}/{k}.png'): shutil.copyfile(f'{legs}/{k}.png', f'{d}/legs/Parts/{k}.png')
    if os.path.exists(d + '/legs/legs.json'):
        meta(d + '/legs/legs.json', TEXT); like = open(f'{A}/LD/{c}/Parts/body.png.meta', encoding='utf8').read().split('\n', 2)[2]      # 絵の取り込みの設定は、体の絵と同じ
        for k in ('leg_L', 'leg_R', 'body_rest'):
            if os.path.exists(f'{d}/legs/Parts/{k}.png'): meta(f'{d}/legs/Parts/{k}.png', like)
    return True


def build(c):
    d = f'{A}/LD/{c}'; src = next((p for p in (d + '/scene_rig.unity', d + '/scene.unity') if os.path.exists(p)), None)
    if src is None: raise SystemExit(f'{c}: シーンがありません')
    text = open(src, encoding='utf8', newline='').read(); nl = '\r\n' if '\r\n' in text else '\n'; text = text.replace('\r\n', '\n')
    head, *blocks = re.split(r'(?m)^(?=--- !u!)', text); S = f'{A}/OpenekoLD/Scripts/'; used = {int(x) for x in re.findall(r'(?m)^--- !u!\d+ &(-?\d+)', text)}

    def find(script): return next((i for i, b in enumerate(blocks) if b.startswith('--- !u!114') and f'guid: {guid(script)}' in b), None)
    go = next(i for i, b in enumerate(blocks) if b.startswith('--- !u!1 ') and re.search(r'(?m)^  m_Name: Avatar_LD$', b)); gid = re.match(r'--- !u!1 &(-?\d+)', blocks[go]).group(1); n = [int(hashlib.md5(('camera ' + c).encode()).hexdigest()[:7], 16) + 1000000000]; added = []

    def add(script, fields='', on=True):
        while n[0] in used: n[0] += 1
        i = n[0]; used.add(i); added.append(i)
        blocks.append(f'--- !u!114 &{i}\nMonoBehaviour:\n  m_ObjectHideFlags: 0\n  m_CorrespondingSourceObject: {{fileID: 0}}\n  m_PrefabInstance: {{fileID: 0}}\n  m_PrefabAsset: {{fileID: 0}}\n  m_GameObject: {{fileID: {gid}}}\n  m_Enabled: {int(on)}\n  m_EditorHideFlags: 0\n  m_Script: {{fileID: 11500000, guid: {guid(S + script + ".cs")}, type: 3}}\n  m_Name: \n  m_EditorClassIdentifier: \n{fields}'); return i
    T = lambda p, f=4900000: f'{{fileID: {f}, guid: {guid(p)}, type: 3}}'; say = []
    if find(S + 'LDRigPlayer.cs') is not None: say.append('全身リグ')
    elif rig_files(c):
        s = add('LDRigSolver', on=False); q = add('LDPosePlayer', f'  solver: {{fileID: {s}}}\n  posesJson: {T(A + "/OpenekoLD/Poses/ld_poses.json")}\n', False); r = d + '/Rig'; f = ''
        if os.path.exists(r + '/legs/legs.json') and os.path.exists(r + '/legs/Parts/body_rest.png'):
            f = f'  useLegArt: 1\n  legsJson: {T(r + "/legs/legs.json")}\n' + ''.join(f'  {k}: {T(f"{r}/legs/Parts/{p}.png", 2800000) if os.path.exists(f"{r}/legs/Parts/{p}.png") else "{fileID: 0}"}\n' for k, p in (('legL', 'leg_L'), ('legR', 'leg_R'), ('bodyRest', 'body_rest')))
        add('LDRigPlayer', f'  useRig: 1\n  rig: {{fileID: 0}}\n  rigJson: {T(r + "/rig.json")}\n  solver: {{fileID: {s}}}\n  poses: {{fileID: {q}}}\n{f}  showButtons: 0\n'); say.append('全身リグ')
    a3 = d + '/Rig/arm3d'
    if os.path.exists(a3 + '/arm3d.json.meta') and find(S + 'LDArm3D.cs') is None:
        P = lambda k, f, t: f'  {k}: {T(f, t)}\n' if os.path.exists(f + '.meta') else ''; L = A + '/OpenekoLD/'
        add('LDArm3D', '  use3D: 1\n' + P('armJson', a3 + '/arm3d.json', 4900000) + P('meshJson', L + 'Arm3D/ld_arm3d.json', 4900000) + P('posesJson', L + 'Arm3D/ld_arm3d_poses.json', 4900000) + P('rigJson', a3 + '/rig.json', 4900000) + P('shader', L + 'Shaders/LDArm3D.shader', 4800000) + P('lineShader', L + 'Shaders/LDArm3DLine.shader', 4800000) + P('shoulderShader', L + 'Shaders/LDArm3DShoulder.shader', 4800000) + P('handShader', L + 'Shaders/LDArm3DHand.shader', 4800000) + P('creaseShader', L + 'Shaders/LDArm3DCrease.shader', 4800000) + P('handsArt', L + 'Arm3D/ld_arm3d_hands.png', 2800000) + P('handsJson', L + 'Arm3D/ld_arm3d_hands.json', 4900000)
            + ''.join(P(k, f'{a3}/{f}.png', 2800000) for k, f in (('sleeveL', 'arm_L'), ('sleeveR', 'arm_R'), ('shoulderL', 'shoulder_L'), ('shoulderR', 'shoulder_R'), ('depth', 'depth'), ('body', 'body_rest'), ('bodyLegs', 'body_rest_legs')))); say.append('立体の腕')
    ft = d + '/Layout/ld_faceturn.json'
    if os.path.exists(ft) and find(S + 'LDFaceTurn.cs') is None:
        meta(ft, TEXT)
        names = [i['png'] for k in json.load(open(ft, encoding='utf-8-sig'))['keys'] for i in (k.get('images') or []) + (k.get('fills') or [])]; ims = [f'{d}/Parts/{p}.png' for p in names]; ims = [p for p in ims if os.path.exists(p)]
        like = open(d + '/Parts/body.png.meta', encoding='utf8').read().split('\n', 2)[2]
        for p in ims: meta(p, like)
        add('LDFaceTurn', f'  json: {T(ft)}\n  images:\n' + ''.join(f'  - {T(p, 21300000)}\n' for p in ims) + f'  shadowShader: {T(A + "/OpenekoLD/Shaders/LDShadowTurn.shader", 4800000)}\n'); say.append('顔の向き')
        i = find(f'{A}/Openeko/Scripts/OpenekoHeadTurn.cs')
        if i is not None: blocks[i] = blocks[i].replace('  m_Enabled: 1\n', '  m_Enabled: 0\n')      # 少し横を向く擬似の動きとは、二重に動かさない
    i = find(S + 'LDFace.cs')
    if i is not None and '  mouthRenderer:' not in blocks[i]:
        m = next((b for b in blocks if b.startswith('--- !u!1 ') and re.search(r'(?m)^  m_Name: mouth$', b)), None); ids = re.findall(r'component: \{fileID: (-?\d+)\}', m or ''); r = next((x for x in ids if any(b.startswith(f'--- !u!212 &{x}\n') for b in blocks)), None)
        if r:
            pic = lambda k: f'{d}/Parts/mouth_{k}.png'; blocks[i] = blocks[i].rstrip('\n') + f'\n  mouthRenderer: {{fileID: {r}}}\n  mouthSprites:\n' + ''.join(f'  - {T(pic(k), 21300000) if k and os.path.exists(pic(k)) else "{fileID: 0}"}\n' for k in MOUTH); say.append('口の差分')
    dr = add('LDFaceDrive', '  use: 1\n'); ac = add('LDActor', f'  drive: {{fileID: {dr}}}\n'); add('LDCameraLink', f'  drive: {{fileID: {dr}}}\n  actor: {{fileID: {ac}}}\n'); add('LDLively', '  use: 1\n'); add('LDEyes', '  use: 1\n'); add('LDReact', '  use: 1\n'); add('LDMouth', '  use: 1\n'); add('LDStream', '  back: 0\n'); add('LDIdle', '  use: 1\n'); add('LDSpeak', '  use: 1\n')
    parts = list(re.finditer(r'(?m)^  - component: \{fileID: -?\d+\}\n', blocks[go])); e = parts[-1].end(); blocks[go] = blocks[go][:e] + ''.join(f'  - component: {{fileID: {i}}}\n' for i in added) + blocks[go][e:]
    # SceneRoots(!u!1660057539)は最後に置く決まり
    last = [b for b in blocks if b.startswith('--- !u!1660057539')]; blocks[:] = [b for b in blocks if b not in last] + last
    out = d + '/scene_camera.unity'
    with open(out, 'w', encoding='utf8', newline='') as o: o.write((head + ''.join(b if b.endswith('\n') else b + '\n' for b in blocks)).replace('\n', nl))
    meta(out, 'DefaultImporter:\n  externalObjects: {}\n  userData: \n  assetBundleName: \n  assetBundleVariant: \n'); print(f'{c}: {os.path.relpath(out, ROOT)} (' + '・'.join(say + ['カメラ']) + ')')


if __name__ == '__main__':
    every = [c for c in sorted(os.listdir(A + '/LD')) if os.path.exists(f'{A}/LD/{c}/Layout/ld_faceturn.json') and os.path.exists(f'{A}/LD/{c}/scene.unity')]
    for c in sys.argv[1:] or every: build(c)
