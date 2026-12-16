#!/bin/sh
# 試験をまとめて流す。作業場所は /root/work/mokou に決め打ち(スクリプトがこの場所を読む)。
# 使い方: リポジトリの一番上で  sh LD_claude/Mokou_ArmIK/Duet/tests/run_all.sh
# 要るもの: python3 (numpy, scipy, Pillow), ffmpeg(動画), mono の mcs(C# の確かめ)
set -e
TOP=$(pwd)
T=$TOP/LD_claude/Mokou_ArmIK/Duet/tests
mkdir -p /root/work/mokou/parts /root/work/mokou/cs
cp $TOP/LD_claude/Mokou_ArmIK/A01.jpeg $TOP/LD_claude/Mokou_ArmIK/C1.jpeg /root/work/mokou/
cp $T/*.py /root/work/mokou/
cp $T/cs/armik_ref.py /root/work/mokou/cs/ref.py
cd /root/work/mokou
python3 key.py            # 緑抜き → parts/A01_key.png, C1_key.png
python3 place.py          # 部品の切り出しと C1 への置き方 → parts/*.png, meta.json
python3 choke.py 1        # 縁を1px内へ → parts/*_c.png
python3 t_base.py         # 重なり順ごとの一致率
python3 t_poses3.py       # 5つの姿勢 → poses.png, zoom.png
python3 t_cont.py         # 動かした時の肘の飛び
python3 t_mask.py         # 肘で前腕を隠す実験 → elbow_mask.png
python3 t_video.py        # Python での再現動画 → arm_ik.mp4
mkdir -p /root/work/mokou/unity_out
python3 export.py /root/work/mokou/unity_out
python3 chk_layout.py /root/work/mokou/unity_out   # Unity 用の配置が組み直しと同じか
cd $TOP
# C# の確かめ: LDArmIK は網目の腕(2回目)で可動域つきの解き方に替えたので、1回目の Python(rig.Arm)とは比べない。
#   今の C# と比べるのは  sh LD_claude/Mokou_ArmIK/Duet/mesh/tests/run_mesh.sh
sh ld/tools/unity_check/armik_check.sh
