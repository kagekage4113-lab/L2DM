#!/bin/sh
# 手の差分(3回目)の試験をまとめて流す。先に網目の腕の試験(mesh/tests/run_mesh.sh)で部品を作っておく。
# 使い方: リポジトリの一番上で  sh LD_claude/Mokou_ArmIK/Duet/hand/tests/run_hand.sh
# 要るもの: python3 (numpy, scipy, Pillow), ffmpeg(動画), mono の mcs(C# の確かめ), IPA ゴシック(画像の文字)
set -e
TOP=$(pwd)
T=$TOP/LD_claude/Mokou_ArmIK/Duet/hand/tests
mkdir -p /root/work/mokou/hand/out /root/work/mokou/mesh/cs /root/work/mokou/mesh/export2
cp $TOP/LD_claude/Mokou_ArmIK/HND01.jpeg /root/work/mokou/hand/
cp $T/key_hands.py $T/register.py $T/build_hands.py /root/work/mokou/hand/
cp $T/hands.py $T/hand_poses.py $T/hand_return.py $T/hand_video.py $T/export_hands.py /root/work/mokou/mesh/
cp $TOP/LD_claude/Mokou_ArmIK/Duet/mesh/tests/*.py /root/work/mokou/mesh/
cd /root/work/mokou/hand
python3 key_hands.py HND01.jpeg out    # 緑を抜いて7つの手を切り出す → out/<名前>.png, hands.json
python3 register.py                    # ふだんの手(default)を妹紅の手に重ねる → out/register.json
python3 build_hands.py                 # 全部の手を妹紅の手首・大きさ・色にそろえる → out/c1/
cd /root/work/mokou/mesh
python3 hand_poses.py      # 8つの姿勢と手首を返した袖口 → hand_poses.png / .json, hand_turn_zoom.png
python3 hand_return.py     # 手首を戻すと基準姿勢に戻るか → hand_return.json
python3 hand_video.py      # 腕を組んでほどく動画 → cross_hands.mp4
python3 -c "import sys; sys.path.insert(0,'.'); from sweep import *; import json; r=sweep(MeshArm(order=('fore','upper'),wrist_bend=False)); print(r); json.dump(r,open('sweep_sleeve.json','w'))"
cp $TOP/unity_test/Assets/OpenekoLD/ArmIK/Mokou/arm_layout.json export2/
python3 export_hands.py export2        # Unity 用の arm_sleeve.png・hands/・arm_layout.json
python3 ref_cs.py cs                   # C# と比べる Python の答え
cd $TOP
C=/root/work/mokou/mesh/cs
sh ld/tools/unity_check/armik_check.sh $C/ik_in.txt $C/ik_py.txt $C/alpha.bin $C/mesh_py.txt $C/hand_in.txt $C/hand_py.txt
cmp /root/work/mokou/mesh/export2/arm_sleeve.png unity_test/Assets/OpenekoLD/ArmIK/Mokou/arm_sleeve.png && echo "arm_sleeve.png はリポジトリの物と同じ"
for f in /root/work/mokou/mesh/export2/hands/*.png; do cmp $f unity_test/Assets/OpenekoLD/ArmIK/Mokou/hands/$(basename $f); done && echo "手の絵はリポジトリの物と同じ"
