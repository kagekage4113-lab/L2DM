# LD（仮称）

立ち絵1枚と、Gemini に描いてもらった部品の絵から、Unity で動く2Dアバターを作る仕組み。L2DM / ML2D は旧名。

**2026-12-27 の版。** この README だけで、見る・作る・動かす・直すまで分かるように書いてある。
新しい分（全身リグ・ダンス・顔の横向き・キャラメイク）は、**本物の Unity・Windows・ブラウザではまだ確かめていない**。同じ C# を Unity の無い所（mono）で動かした数字と、描いた画像で確かめた。

目次: [1 今できること](#1-今できること) ／ [2 まず見る](#2-まず見る) ／ [3 新しいキャラを作る](#3-新しいキャラを作る) ／ [4 全身リグを付ける](#4-全身リグを付ける) ／ [5 姿勢・表情・ダンス](#5-姿勢表情ダンス) ／ [6 顔を横に向ける](#6-顔を横に向ける) ／ [7 キャラメイク](#7-キャラメイク) ／ [8 腕](#8-腕) ／ [9 コードを直す人へ](#9-コードを直す人へcodex-など) ／ [10 まだ無いもの](#10-まだ無いもの未確認) ／ [11 フォルダと詳しい説明](#11-フォルダと詳しい説明)

---

## 1. 今できること

| できること | どのキャラで | 状態 |
|---|---|---|
| 立ち絵と Gemini の絵から部品を作り、Unity へ入れる | 全キャラ | 使える |
| まばたき・口パク・うなずき・髪と布の揺れ・影 | 全キャラ | 使える |
| 全身リグ: 頭・手・腰・足をつかんで動かす。人の動く範囲で止まる | 見本は `Youmu04`。ほかは 4 の手順で付ける | Unity 未確認 |
| 姿勢と表情を名前で呼ぶ（悩む・腕組み・喜ぶ など） | 全身リグを付けたキャラ | Unity 未確認 |
| ダンス（120拍、8拍のくり返し） | 腕まで踊るのは `Youmu04`。ほかは体・首・ひじから先 | Unity 未確認 |
| 顔を左右へ約26度向ける | 霊夢 | Unity 未確認 |
| キャラメイク（目・眉・口・色） | 霊夢・魔理沙・オペねこ全身で最後まで通した | ブラウザ未確認 |
| 今の絵から腕を自動で切り離す | 6体 | 試作。**平たく見えるので Unity には入れない**（8 を見る） |

## 2. まず見る

要る物: Unity **2022.3.62f3**。

1. GitHub の **Code → Download ZIP** で落として展開する。
2. Unity Hub の **Add** で、展開した中の **`unity_test`** を開く。
3. Project で `Assets/LD/Youmu04/scene_rig` をダブルクリックして、再生する。

| 操作 | すること |
|---|---|
| 頭・手・腰・足の「◎」をマウスでつかむ | その方へ体が動く。離すとその場に残る |
| R キー | 立ち姿へ戻る |
| 左のボタン | 「悩む」「腕組み」「腰に手」「喜ぶ」「しょんぼり」「照れる」「手を振る」「ダンス」 |
| 一番上のボタン | 全身リグを切って、前の動きと見比べる |
| F7・F8・F9 | カメラの寄り引き |

ほかのキャラは `Assets/LD/<名前>/scene`（全身リグ無し）。

## 3. 新しいキャラを作る

要る物: Python 3.10 以上。部品の絵は Gemini で作る。

### 画面で作る（Windows、おすすめ）

1. **`LD.bat`** をダブルクリックする。初めての時は、要るライブラリを自動で入れる。ブラウザで http://127.0.0.1:8765 が開く。
2. **新しいキャラ**: 背景が透明の立ち絵 PNG（正面）を入れる。依頼文と、緑背景の立ち絵ができる。
3. **パーツを集める**: カードを選ぶ →「文をコピー」「立ち絵をコピー」→ Gemini の**新しいチャット**に貼る → 出た絵を「画像をコピー」→ この画面で Ctrl+V。
4. **作る**: 部品・確認画像・レポートができる。
5. **Unity に入れる**: Unity プロジェクトのフォルダを入れてコピーする。

### 命令で作る（どの OS でも）

```
cd ld
python -m pip install -r requirements.txt
python ld.py init    ../chars/名前 立ち絵.png        フォルダ・spec.json・依頼文・緑背景の立ち絵を作る
python ld.py status  ../chars/名前                   届いた絵と、足りない絵
python ld.py build   ../chars/名前                   部品を作る → out/ と out/report.md（数分かかる）
python ld.py install ../chars/名前 ../unity_test     Assets/LD/名前/ へ入れる
```

- 依頼文は `chars/名前/依頼/`。何を頼むかは、その中の `00_一覧.md`。標準は **C1 体・C2 飾りと揺れもの・H01 髪・F01 顔**。
- 届いた絵は `chars/名前/gemini/` に、**依頼の番号で始まる名前**で置く（`C1.png`、`H01.png` など）。
- 飾り・髪の色が緑かどうか・横髪の有無は `spec.json` で決める。直したら `init` をもう一度押すと、依頼文が作り直される。
- **もうあるキャラは、用が無ければ `build` をし直さない。** 今の `out/` は作った時期がまちまちで、作り直すと細かい所が変わる（魔理沙で試すと、見た目はほぼ同じで、小さな差が出た）。し直す時は、前の `out/` を残して見比べる。
- 白目・閉じた口・口角・「え」の口・まばたきの途中は、頼まずに自動で作る。

### Unity での組み立て

1. Project で `Assets/LD/名前` を選ぶ → メニュー **LD > 0 シーンを作る**。
2. できたシーンを開いて → **LD > 1〜11 一括セットアップ**。1つずつなら 1 組み立て・2 目・3 口パク・4 体と髪・5 うなずき・6 耳・7 胸・8 揺れもの・9 つまむ・10 ズーム・11 影。
3. スカートやケープをつまめる布にする時は **LD > 13**。

「組み直す」を選ぶと手で直した数値は消える。残したい数値は先に控える。

## 4. 全身リグを付ける

`Youmu04` には付けてある。ほかのキャラは、3 でシーンを作った後に次をする（例は美鈴）。

```
cd ld
python ld.py rig    ../chars/Meiling --unity ../unity_test     骨を測り、rig.json を Assets/LD/Meiling/Rig/ へ入れる
python -m rig.legs  ../chars/Meiling --unity ../unity_test     脚を1本ずつに分けた絵を入れる（あれば自動で使う）
```

Unity で:

1. `Assets/LD/Meiling/Rig` を選ぶ → **LD > 16 全身リグ > rig.json を読み込む**。
2. `Assets/LD/Meiling/scene` を開く → **LD > 16 全身リグ > 全身リグを付けたシーンを作る**。`scene_rig` という写しができる。元のシーンは変わらない。
3. 再生する。操作は 2 と同じ。

- 測った骨は `chars/名前/rig/check_骨.jpg` で見る。足りない絵は `chars/名前/rig/report.md`。
- 関節の点が違う時は `chars/名前/rig/fix.json` に正しい点を書いて、もう一度 `ld.py rig` を動かす。例: `{"joints": {"LeftLowerArm": [600, 700]}}`（元絵の画素、左上が原点）。
- 骨の Left / Right は**キャラ本人の左右**（VRM と同じ）。部品名の `_L` / `_R` は**画面の左右**。逆になる。

調整は `Avatar_LD` の Inspector（項目名は日本語）:

| 部品 | よく触る項目 |
|---|---|
| `LDRigPlayer` | 全身リグを使う／襟のすき間を埋める／スカートが体の傾きに付いてくる割合／腕を上げた絵が無い時の上げる上限(度)／膝を前へ曲げた絵が無い時の膝の上限(度)／脚を横へ開く上限(度)／感情ごとの表情 |
| `LDRigSolver` | 首の傾きの上限(度)／頭の回る中心の高さ など |
| `LDPosePlayer` | ダンスの速さ／ダンスの大きさ／左右を入れ替える |

## 5. 姿勢・表情・ダンス

チャットなどの外のプログラムから、名前1つで姿勢と表情を一緒に変えられる。

```csharp
var rig = GetComponent<LDRigPlayer>();   // Avatar_LD に付いている
rig.SetEmotion("think");   // 悩む姿勢 + 困り顔 + 考える手
rig.SetEmotion("dance");   // 踊り続ける
rig.SetEmotion("");        // ふだんへ戻す
```

| 姿勢 | 呼べる名前 |
|---|---|
| 悩む | think・worry・nayamu・考える |
| 腕組み | cross・angry・udegumi |
| 腰に手 | proud・hips・dya |
| 喜ぶ | joy・cheer・happy |
| しょんぼり | sorrow・slump・sad |
| 照れる | shame・shy |
| 手を振る | wave・hello・bye |
| ダンス | dance・踊る・odoru |

- どの感情にどの表情と手を当てるかは、Inspector「感情ごとの表情」。
- ダンスを曲に合わせる時は「ダンスの速さ」に **曲の BPM ÷ 120** を入れる。
- 姿勢を足す・直す時は `ld/rig/poses.json`。1つを写して、名前（`name`）・呼ぶ名前（`keys`）・頭や腰の角度・手の行き先を変える。ダンスは `beats` に、1拍ごとの体の形と腕の角度が入っている。**直したら `unity_test/Assets/OpenekoLD/Poses/ld_poses.json` にも同じ物を写す。**
- ダンスの腕は、肩 → ひじ → 手首の順に少し遅れて動く。遅れと手先の引きずりは `elbowLag`・`wristLag`・`wristDrag`。

詳しくは [`LD_claude/Rig/player/README.md`](LD_claude/Rig/player/README.md)。

## 6. 顔を横に向ける

霊夢で試せる。`Assets/LD/Reimu/scene` を開く → **LD > 17 顔を横に向ける** → 再生 → `,`（左）`.`（右）`/`（正面）。

ほかのキャラは、**頭だけを右へ約30度向けた立ち絵**が1枚要る。頼み方の見本は [`V00_霊夢_顔だけ右30度.md`](LD_claude/Rig/依頼/V00_霊夢_顔だけ右30度.md)。`chars/名前/rig/parts/whole/yaw+30.png` に置いて:

```
cd ld
python -m rig.faceturn ../chars/名前 --install ../unity_test
```

先に `ld.py install` でキャラを入れておく。左右どちらか1枚でよい。反対向きは左右を入れ替えて動かす。

## 7. キャラメイク

`LD.bat` → 右上の「キャラメイク」。目・眉・口・色（髪・肌・目・服）をつまみで変え、「書き出す」で `out/` へ入る。その後は 3 の「Unity に入れる」からやり直す。全身リグの絵の色も、「作る」（`build`）で自動で合わせ直す。詳しくは [`LD_claude/Rig/chara_maker/README.md`](LD_claude/Rig/chara_maker/README.md)。

## 8. 腕

腕の動きの自然さは、**腕が最初から別の絵かどうか**で決まる。

| 絵の形 | 動く所 |
|---|---|
| 腕と、腕を外した体が別の絵（`Youmu04`、妹紅の試作） | 肩・ひじ・手首が全部動く |
| 袖と体がくっついた1枚の絵（今の標準の C1） | 体と一緒に動く。ひじから先が別の絵なら、そこだけ振れる |

**今の絵から切り離す試作**（`ld/rig/arms.py`）:

```
cd ld
python -m rig.arms ../chars/Marisa        → chars/Marisa/rig/generated/arms/
```

オペねこ全身・魔理沙・咲夜・美鈴・鈴仙・妹紅で切れた。ただし、下ろした袖をそのまま回すだけなので、肩の丸みや上げた時のしわが無く、平たく不自然に見える。**そのため Unity のシーンには入れていない。** 仕組みは [`LD_claude/Rig/arms/README.md`](LD_claude/Rig/arms/README.md)。

**次の案（まだ作っていない）**: Gemini に最初から腕を分けて描いてもらう。

1. 腕を外した体と、腕だけの絵（A01）。頼む文の案は [`A01_腕と腕を外した胴.md`](LD_claude/Rig/依頼/A01_腕と腕を外した胴.md)、できた絵の見本は [`Youmu_ArmIK/Materials/A01.jpeg`](LD_claude/Youmu_ArmIK/Materials/A01.jpeg)。
2. 腕を横へ上げた絵（A03）。頼む文の案は [`Gemini依頼_腕.md`](LD_claude/Youmu_ArmIK/Duet/expose/Gemini依頼_腕.md)。
3. 足りない物: この2枚を標準の依頼（`ld/ld_requests.py`）へ足すこと、A01 を自動で切って体に合わせる取り込み、上げた腕の絵へ差し替える仕組み。`Youmu04` と妹紅の腕は、人が位置を合わせて入れた。

## 9. コードを直す人へ（Codex など）

### 守ること

1. **キャラ専用の処理を作らない。** キャラの名前で分けない。絵の大きさ・形と、部品の性質（スカート・ネクタイなど）だけで決める。初めて見る絵でも動くこと。
2. **オペねこの耳は触らない。**
3. **確かめていないのに「直した・できた」と書かない。** 本物の Unity で見ていない物は「Unity未確認」と書く。
4. Inspector の項目名は**日本語**（`[LDLabel("…")]`）。調整したい数値は変数にして外へ出す。
5. **1枚の絵を縮めたり歪めたりして奥行きを偽らない。** 前腕を縮めて胸へ手を当てる試しは、いびつに見えて不採用になった。向きや姿勢が大きく変わる時は、別の絵へ差し替える。
6. 関節の位置は動かさない。曲がりは網目の伸び縮みで見せる。動く範囲は人と同じまで。首が折れて見える・つなぎ目が離れて見えるのは不合格。
7. 服の下の体（腰・股・お尻・胸）は、描かせない・見せない。動かして見えそうな所は、服か内側の衣装で隠す。

### 同じファイルが2か所にある

`unity_test` は、`ld/unity` の写しを持っている。**片方を直したら、もう片方にも写す。**

| もと | 写し |
|---|---|
| `ld/unity/Scripts/` | `unity_test/Assets/OpenekoLD/Scripts/` |
| `ld/unity/Shaders/` | `unity_test/Assets/OpenekoLD/Shaders/` |
| `ld/unity/Editor/` | `unity_test/Assets/Editor/` |
| `ld/unity/Sway/` | `unity_test/Assets/Openeko/Sway/` |
| `ld/rig/poses.json` | `unity_test/Assets/OpenekoLD/Poses/ld_poses.json` |

`LDArmIKSetup.cs` の1行（`BuildArm` が `public` か）だけは、わざと違う。改行の形（CRLF と LF）が違うファイルもある。

計算は C# と Python の両方にあり、同じ答えになるように作ってある。片方だけ直すと下の検査が落ちる。

| C# | Python |
|---|---|
| `LDRigSolverCore.cs`・`LDPose.cs` | `ld/rig/solver.py`・`pose.py` |
| `LDRigChain.cs`・`LDRigHinge.cs`・`LDRigBones.cs` | `ld/rig/hinge.py`・`bones.py` |
| `LDRigNeckSpine.cs`・`LDRigNeck.cs` | `ld/rig/neckspine.py` |
| `LDRigLegs.cs` | `ld/rig/legs.py` |
| `LDFaceTurn.cs`・`LDKeyformMesh.cs` | `ld/rig/faceturn.py`・`keyform.py` |

### Unity 無しの検査

Linux か WSL。要る物は `mono-mcs`・`mono-runtime` と、Python の `numpy opencv-python scipy pillow pyyaml`。

```
sh   ld/tools/unity_check/solver_check.sh         全身の解き・姿勢・ダンス。C# と Python の差
sh   ld/tools/unity_check/rig_core_check.sh       関節の曲げ方（約1分）
sh   ld/tools/unity_check/rig_player_check.sh     全部つないだ動き。12の場面（数分）
SCENES="" sh ld/tools/unity_check/rig_player_check.sh     妖夢04と妹紅の試作だけ（速い）
bash ld/tools/unity_check/legs_check.sh           脚・首・背骨・襟
sh   ld/tools/unity_check/armik_check.sh          腕の部品の組み立て
```

どれも、うまくいくと「合格」「通った」で終わる。絵も出す時は `DRAW=1 sh …/rig_player_check.sh <作業フォルダ>`。本物の Unity で動かした確認の代わりにはならない。

### 枝（ブランチ）

`main` と `claude/rig-base` は 2026-12-25 の版（`c1547ec`）。その後に足したのは、腕の切り離しの試作とこの README で、`claude/rig-human-joints` にある。

まだ合わせていない枝:

| 枝 | 中身 |
|---|---|
| `claude/basematch` | 顔と脚の原型の自動選び。霊夢の顔だけ替えた版 |
| `claude/innerwear` | 内側の衣装の自動合わせと色替え |
| `claude/eye-white-iris-check` | 白目と黒目の採点 |
| `claude/hair-layout-part-match` | 髪の部品ごとの一致率の道具 |
| `codex/eye-anchor-20261214`・`codex/ld-audit-20261214` | Codex の前の作業 |

## 10. まだ無いもの・未確認

- **Unity 未確認**: 全身リグ、姿勢、ダンス、顔の横向き。見つけた違いは、場面の名前と姿勢の名前を添えて直す。
- **深くしゃがむ・膝を前へ上げる**: 膝を前へ曲げた脚の絵（L12a・L12b）が要る。頼む文は [`LD_claude/Rig/依頼/`](LD_claude/Rig/依頼)。それまで膝は横へ4度、腰は脚の長さの5%までで止める。
- **腕を真上へ上げる**: 腕を上げた絵（A03）が要る。それまで80度で止める。
- **手の形**: 手の絵が開いた1種類だけのキャラは、腕組みの手先が不自然。
- **襟のすき間が少し残る**: パチュリー・萃香・アリス・美鈴。
- **作り直しが要る**: `chars/Aya/out`・`chars/Patchouli/out` は組み立てが崩れている。`Koishi`・`Suika`・`Youmu` は `out` が無い。
- 頼み直し待ち: 妖夢の C2、こいしの第三の目、萃香の頭のリボン。

## 11. フォルダと詳しい説明

| 場所 | 中身 |
|---|---|
| `LD.bat` | 画面の起動 |
| `ld/` | 本体（Python）。[`ld/README.md`](ld/README.md) に、組み立ての細かい決まり |
| `ld/rig/` | 全身リグの計算（骨・脚・首・姿勢・腕・顔の向き） |
| `ld/unity/` | Unity の C# とシェーダーのもと |
| `ld/tools/` | 検査と調べる道具 |
| `chars/` | キャラごと。元絵 `source/`、Gemini の絵 `gemini/`、依頼文 `依頼/`、結果 `out/`、骨と素材 `rig/` |
| `unity_test/` | 試す Unity プロジェクト |
| `LD_claude/` | 作業ごとの説明と記録 |
| `方針.md` | 2026-12-10 からの決まりと記録 |
| `AG/`・`_old_資料/`・`_使わない/` | 前の試し。今は使わない |

全身リグの詳しい説明（`LD_claude/Rig/`）: [設計](LD_claude/Rig/設計.md)・[試し方](LD_claude/Rig/試し方.md)・[素材の保管](LD_claude/Rig/store/README.md)・[解きと姿勢](LD_claude/Rig/solver/README.md)・[つなぐ部品とダンス](LD_claude/Rig/player/README.md)・[脚と首と背骨](LD_claude/Rig/legs/README.md)・[関節](LD_claude/Rig/core/README.md)・[顔の横向き](LD_claude/Rig/face_turn/README.md)・[目](LD_claude/Rig/eye_maker/README.md)・[キャラメイク](LD_claude/Rig/chara_maker/README.md)・[緑の抜き方](LD_claude/Rig/green_key/README.md)・[腕の切り離し](LD_claude/Rig/arms/README.md)

ほか: [妖夢の腕](LD_claude/Youmu_ArmIK/GPTへの引き継ぎ_腕.md)・[布](LD_claude/AutoCloth/README.md)・[前のロードマップ](docs/ROADMAP.md)・[進行状況](docs/PROGRESS.md)・[前の仕様](docs/SYSTEM.md)・[初期の概要](docs/INITIAL_README.md)
