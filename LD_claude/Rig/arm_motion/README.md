# 腕の動き: 人の動きの記録を LD の絵へ写す

腕の動きを自分で考えて書くのをやめて、**人の動きの記録（モーションキャプチャ）**を、LD の絵の腕の角度へ写した。
「喜ぶ」「手を振る」「ダンス」の3つがこれで動く。「悩む」などの止まった姿勢は形は前のまま、そこへ移る時の腕の動き方だけを変えた。

本物の Unity では未確認（2026-12-31）。仮の Unity の計算と画像で確かめた。

## どこから持ってきたか

| 使った物 | 何に使ったか | 条件 |
|---|---|---|
| [CMU Graphics Lab Motion Capture Database](http://mocap.cs.cmu.edu)（BVH への変換は Bruce Hahne、GitHub の写しは [una-dinosauria/cmu-mocap](https://github.com/una-dinosauria/cmu-mocap)） | 腕・頭・背骨・腰・足の動きそのもの | 研究にも商用の作品にも使え、写し・直し・配り直しができる。**データそのものを売るのは不可**（変換した形でも） |
| [facebookresearch/AnimatedDrawings](https://github.com/facebookresearch/AnimatedDrawings)（Meta） | 3D の動きを2Dの絵へ写す考え方。体の正面へ写し、骨の長さは変えずに向きだけを使う | MIT |
| [orangeduck/Motion-Matching](https://github.com/orangeduck/Motion-Matching)（Daniel Holden） | くり返しのつなぎ目と、動きの途中から移る時のつなぎ方（ずれと速さをばねで消す） | MIT |
| [DNDMLunga/vrm-voice-avatar](https://github.com/DNDMLunga/vrm-voice-avatar) | 姿勢から姿勢へ移る時の腕。上腕 → ひじ → 手首の順に動き出し、少し行き過ぎてから落ち着く | MIT |

コードは写していない。考え方と式を読んで、LD の形に合わせて書いた（`ld/rig/mocap.py`・`ld/rig/pose.py`・`ld/unity/Scripts/LDPose.cs`）。
元の BVH はリポジトリに入れていない。入っているのは、写した後の角度の並び（`ld/rig/poses.json` の `motions`）だけ。

CMU のデータを使った作品に書く文（求められている形）:

> The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217.

### 使わなかった物

| 物 | 理由 |
|---|---|
| 100STYLE（CC BY 4.0、100種類の歩き方と立ち方） | 中身は合いそう。この作業場所からは配布元につながらず、手に入らなかった |
| Bandai Namco Research Motiondataset・ZeroEGGS | 商用不可の条件 |
| AIST++（踊り） | 利用の申し込みに本人の同意が要る |
| VRoid の VRMA 7種 | 配り直しの条件が合わない |
| VMagicMirror・VRArmIK・Kalidokit・text-to-vrma・UniVRMA（MIT） | 参考に読んだ。人の記録の方が自然で、2D の絵にも写しやすかった |

## 使った記録

| LD の動き | 記録 | 使い方 |
|---|---|---|
| 両手を振る（姿勢「喜ぶ」） | 143_25 Waving の後半 | 速さ 0.75。3秒たつと、だんだん小さくなる |
| 手を振る | 143_25 Waving の前半 | 左右を入れ替えて右手に。3秒で終わる |
| ダンス | 111_05 Dance | 右へ5歩。左右を入れ替えた物を続けて、行って戻る。足と腰も記録のまま、歩幅を小さくし、足が交差しない所まで外へ開いた |

「喜ぶ」は最初、80_43 happy（胸の前で両手を合わせて弾む）を写した。正面の1枚の絵では奥行きが消えて腕組みに見えたので、やめた。

## 動きを足す・替える

1. `ld/rig/motions_src.json` に1行足す（ファイル、使う秒、くり返す秒）。
2. `python ld/rig/mocap.py ld/rig/motions_src.json <cmu-mocap の data フォルダ>`（numpy と scipy が要る）。`ld/rig/poses.json` の `motions` が作り直される。
3. `poses.json` の姿勢に `"motion": "動きの名前"` を書く。`"motionSpeed"` は速さ、`"calm"` は小さくなり始める秒数、`"settle"` は行き過ぎの強さ。
4. `unity_test/Assets/OpenekoLD/Poses/ld_poses.json` へ同じ物を写す。
5. `ld/tools/unity_check/solver_check.sh` と `rig_player_check.sh` を流す。

`motions_src.json` の項目: `mirror`（左右を入れ替える）、`swap`（1回りごとに左右を入れ替えてつなぐ）、`feet`（足と腰も使う。数字は歩幅）、`smooth`（大きいほどなめらか。小さいと記録に近いが、かくつく）、`beats`（1回りの拍の数。入れると BPM に合う）、`wrist`（手首の返しの強さ）、`near`（つなぎ目を探す広さ、コマ）。

**前の動きへ戻す時**は、`poses.json` のその姿勢の `"motion"` を `""` にする。前の手の位置と、ダンスの拍はそのまま残してある。

## 写し方

1. 体の向きをゆっくり追いかけて、正面から見た場所に直す。
2. 上腕の向きとひじの曲げを、手とひじの場所の両方に一番近くなるように、動き全体で一度に解く。腕の絵は縮めない。人の可動域の外へは出さない。
3. くり返しのつなぎ目は、値と速さのずれを前後で半分ずつ消す。
4. 角度は、線を引っぱる点（3次の B スプライン）として1秒20コマで入れる。C# と Python が同じ線を引くので、画面のコマ数が違っても、速さが急に変わらない。

角度の並びはキャラの体つきに寄らないので、どのキャラにも同じ物を使う。キャラ専用の処理は無い。

## これで解けない事

- 袖と体が1枚の絵のキャラ（オペねこ・魔理沙など）は、ひじから先しか振れない。動きは人の物になったが、手を上げる所までは行かない。
- 腕を80度より上へ上げるには、腕を上げた絵が要る。
- 手前や奥へ伸ばす動きは、正面の1枚の絵では見えない。そういう記録は選ばない。
- 手の絵が1種類なので、指は動かない。
- 腕組み・腰に手・悩む・照れるは、使えそうな記録が見つからず、形は前に作った物のまま。
