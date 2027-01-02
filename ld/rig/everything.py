"""作った部品を Unity に入れる時に、動くための素材も全部1回で用意する(python ld.py install が呼ぶ。画面の「Unity に入れる」も同じ)。

  python -m rig.everything <キャラのフォルダ> <Unityプロジェクト>      (ld/ の中で)

  1) 顔の向き(rig.onepic)  2) 骨と部品の一覧(rig.store)  3) 分けた脚(rig.legs)  4) 腕の切り離し(rig.arms)
  5) 立体の腕(rig/arm3d.py)  6) シーンがもうある時は、カメラで動かすシーン(tools/camera_scene.py)
前の物から順に使うので、並びは変えない。どれかが作れなくても止めずに、できる所だけ入れて、作れなかった訳を一覧に書く。キャラ名で分ける処理は無い。
一覧は Assets/LD/<名前>/Layout/ld_install.json にも置く(Unity のメニュー「LD > 全部まとめて作る」が最後に見せる)。"""
import json
import os
import subprocess
import sys

LD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(LD)


def call(*args):
    """別の Python で動かす(1つが止まっても、ほかへ響かない)。→ 通ったか、言葉"""
    q = subprocess.run([sys.executable, *args], cwd=LD, capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    return q.returncode == 0, (q.stdout + q.stderr).strip()


def last(s): return (s.splitlines() or [''])[-1].strip()


def run(cdir, project, say=print):
    """→ [dict(name, ok, note)]。ok: 1 入った・0 入らなかった"""
    c, project = os.path.abspath(cdir), os.path.abspath(project); name = json.load(open(c + '/spec.json', encoding='utf-8'))['name']; d = f'{project}/Assets/LD/{name}'; rows = []

    def add(what, ok, note=''):
        rows.append(dict(name=what, ok=int(ok), note=note)); say(f'  {"○" if ok else "×"} {what}' + (f': {note}' if note else ''))
    say(f'{name}: 動くための素材')
    add('部品の絵', True)
    ok, s = call('-m', 'rig.onepic', c, '--install', project); add('顔の向き(左右・上下)', ok, '' if ok else '作れなかったので、少し横を向く今までの動きになる。' + last(s))
    ok, s = call('ld.py', 'rig', c, '--unity', project); add('骨(体の動き・ダンス)', ok, '' if ok else last(s)); bones = ok
    if bones:
        ok, s = call('-m', 'rig.legs', c, '--unity', project); add('1本ずつ分けた脚', ok, '' if ok else last(s))
        arms, split = c + '/rig/generated/arms/arms.json', os.path.exists(d + '/Arms/L/arm_layout.json'); why = ''
        if not split:
            ok, s = call('-m', 'rig.arms', c); J = json.load(open(arms, encoding='utf-8')) if ok else {}
            if not ok: why = last(s)
            elif {a['id'] for a in J['arms']} != {'L', 'R'}: why = '腕を体の絵から切り離せない。' + '／'.join(sorted({str(v) for v in J['failed'].values()})) + '。腕を外した体と、腕の絵(A01)が1枚ずつあれば付く'
        if not why:
            ok, s = call('rig/arm3d.py', 'build', d, c); why = '' if ok else last(s)
        if why and os.path.exists(d + '/Rig/arm3d/arm3d.json'): why += '。前に作った立体の腕がそのまま残っている'
        add('立体の腕と手(わき・肩の直しも込み)', not why, why)
    # シーンは、まだ無ければ Unity の方で作る。手で直した数値を消さないように、もうある scene_camera は作り直さない
    how = 'Unity で Assets/LD/%s を選んで「LD > 全部まとめて作る」を押すとできる' % name
    if os.path.exists(d + '/scene_camera.unity'): add('全部つないだシーン', True, 'もうある scene_camera はそのまま。足りない部品は、開いて「LD > 18」を押すと付く')
    elif os.path.exists(d + '/scene.unity') and os.path.samefile(project, ROOT + '/unity_test'): ok, s = call('tools/camera_scene.py', name); add('全部つないだシーン', ok, 'scene_camera' if ok else last(s) + '。' + how)
    else: rows.append(dict(name='全部つないだシーン', ok=0, note=how)); say('  ・ 次に: ' + how)
    os.makedirs(d + '/Layout', exist_ok=True); json.dump(dict(schema=1, name=name, items=[r for r in rows if 'シーン' not in r['name']]), open(d + '/Layout/ld_install.json', 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)
    return rows


if __name__ == '__main__':
    if len(sys.argv) != 3: raise SystemExit(__doc__)
    run(*sys.argv[1:])
