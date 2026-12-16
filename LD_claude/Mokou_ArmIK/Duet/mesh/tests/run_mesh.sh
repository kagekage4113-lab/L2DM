#!/bin/sh
# 網目の腕の試験をまとめて流す。作業場所は /root/work/mokou(部品の画像)と /root/work/mokou/mesh に決め打ち。
# 使い方: リポジトリの一番上で  sh LD_claude/Mokou_ArmIK/Duet/mesh/tests/run_mesh.sh
# 要るもの: python3 (numpy, scipy, Pillow), ffmpeg(動画), mono の mcs(C# の確かめ), IPA ゴシック(画像の文字)
set -e
TOP=$(pwd)
T1=$TOP/LD_claude/Mokou_ArmIK/Duet/tests
T=$TOP/LD_claude/Mokou_ArmIK/Duet/mesh/tests
mkdir -p /root/work/mokou/parts /root/work/mokou/mesh/cs /root/work/mokou/mesh/export
cp $TOP/LD_claude/Mokou_ArmIK/A01.jpeg $TOP/LD_claude/Mokou_ArmIK/C1.jpeg /root/work/mokou/
cp $T1/*.py /root/work/mokou/
cp $T/*.py /root/work/mokou/mesh/
cd /root/work/mokou
python3 key.py; python3 place.py; python3 choke.py 1      # 部品の切り出し(1回目の報告と同じ)
cd /root/work/mokou/mesh
python3 poses.py          # 8つの姿勢 → mesh_poses.png / .json
python3 cross.py          # 腕組み → cross.png
python3 zoomwire.py       # 肘と肩の拡大と網目 → elbow_zoom.png, shoulder_zoom.png
python3 cont.py           # 動かした時の飛び → cont.json
python3 sweep.py          # 可動域の中の全姿勢で裏返りを数える → sweep.json
python3 video.py          # 腕組みの動画(Python での再現) → cross_mesh.mp4
cp $TOP/unity_test/Assets/OpenekoLD/ArmIK/Mokou/arm_layout.json export/
python3 export_mesh.py export        # Unity 用の arm.png と arm_layout.json の網目の項目
python3 ref_cs.py cs                 # C# と比べる Python の答え
cd $TOP
sh ld/tools/unity_check/armik_check.sh /root/work/mokou/mesh/cs/ik_in.txt /root/work/mokou/mesh/cs/ik_py.txt /root/work/mokou/mesh/cs/alpha.bin /root/work/mokou/mesh/cs/mesh_py.txt
cmp /root/work/mokou/mesh/export/arm.png unity_test/Assets/OpenekoLD/ArmIK/Mokou/arm.png && echo "arm.png はリポジトリの物と同じ"
