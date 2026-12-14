"""A5: basematch_all.py が出した組み立てを、キャラ1体ずつ入れる・戻す。

使い方(ld/ から):
  python3 tools/basematch_apply.py apply  <basematch_all の出力>/<キャラ> ../chars/<キャラ>
  python3 tools/basematch_apply.py revert ../chars/<キャラ>

apply  … キャラの今の out/ を out_basematch前/ に名前を変えて残し、採用した組み立ての out/ を写す。
          out_basematch前/ が既にある時(入れたまま)は何もしない。
revert … 入れた out/(out/basematch/全身の判定.json がある物)を out_basematch後/ に名前を変えて残し、
          out_basematch前/ を out/ に戻す。どちらも消さない(要らなければ手で消す)。
入れる前に out/ が無かったキャラは、戻すと out/ が無い状態に戻る。
out_basematch前/・out_basematch後/ は手元の控え(.gitignore で外している)。リポジトリでは、入れる前の out/ は git の履歴にある。
spec.json と元の素材(source・gemini)は触らない。
"""
import os, shutil, sys

BEFORE, AFTER = 'out_basematch前', 'out_basematch後'
MISSING = '.入れる前はoutが無かった'


def apply(res_dir, char):
    src = os.path.join(res_dir, 'out')
    if not os.path.isfile(os.path.join(src, 'basematch', '全身の判定.json')):
        sys.exit(f'{res_dir} には入れる組み立てが無い(採用なし・要確認・対象外)')
    out, before = os.path.join(char, 'out'), os.path.join(char, BEFORE)
    if os.path.exists(before): sys.exit(f'{before} が既にある。先に revert するか、確かめてから手で片付ける')
    if os.path.exists(out): os.rename(out, before)
    else:                                      # 前に out が無かった時は、無かったことを印で残す(戻す時に out を無くす)
        os.makedirs(before); open(os.path.join(before, MISSING), 'w').close()
    shutil.copytree(src, out)
    print(f'入れた: {out}(前の out は {before})')


def revert(char):
    out, before, after = (os.path.join(char, n) for n in ('out', BEFORE, AFTER))
    if not os.path.isdir(before): sys.exit(f'{before} が無い。入れていないか、もう戻している')
    if not os.path.isfile(os.path.join(out, 'basematch', '全身の判定.json')): sys.exit(f'{out} は入れた組み立てではない。手で確かめる')
    if os.path.exists(after): sys.exit(f'{after} が既にある。手で片付けてからもう一度')
    os.rename(out, after); os.rename(before, out)
    if os.path.isfile(os.path.join(out, MISSING)) and os.listdir(out) == [MISSING]:
        os.remove(os.path.join(out, MISSING)); os.rmdir(out)     # 入れる前は out が無かった
    print(f'戻した: {out}(入れていた物は {after})')


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == 'apply': apply(os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]))
    elif len(sys.argv) == 3 and sys.argv[1] == 'revert': revert(os.path.abspath(sys.argv[2]))
    else: sys.exit(__doc__)
