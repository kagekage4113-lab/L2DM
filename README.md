# LD（仮称）

立ち絵1枚と、Gemini に描いてもらった部品の絵から、Unity で動く2Dアバターを作る仕組み。L2DM / ML2D は旧名。

> 全身リグ・ダンス・顔の向き・配信用の背景・キャラメイク・カメラ・生きて見える動き・目の動き・言葉で足す動きは、本物の Unity とブラウザではまだ確かめていない（2027-01-01）。

## まず見る

要る物は Unity **2022.3.62f3** だけ。

1. GitHub の **Code → Download ZIP** で落として展開する。
2. Unity Hub の **Add** で、展開した中の **`unity_test`** を開く。
3. Project で `Assets/LD/Youmu04/scene_rig` をダブルクリックして、再生する。

## 動かし方

| 操作 | すること |
|---|---|
| 頭・手・腰・足の「◎」をマウスでつかむ | その方へ体が動く。離すとその場に残る |
| R キー | 立ち姿へ戻る |
| 左のボタン | 「悩む」「腕組み」「腰に手」「喜ぶ」「しょんぼり」「照れる」「手を振る」「ダンス」 |
| 一番上のボタン | 全身リグを切って、前の動きと見比べる |
| F6 | 言葉で足した動きの一覧（うなずく・びっくり など） |
| F7・F8・F9 | カメラの寄り引き |

プログラムからは、名前1つで姿勢と表情が一緒に変わる。

```csharp
GetComponent<LDRigPlayer>().SetEmotion("joy");     // 喜ぶ。"dance" で踊る。"" でふだんへ戻る
GetComponent<LDRigPlayer>().SetEmotion("うなずく");  // 言葉で足した動き。再生中に F6 で一覧が出る
```

顔を左右に向ける: `Assets/LD/<名前>/scene_camera` を開いて再生し、`,`（左）`.`（右）`/`（正面）。11体全部で動く。**F11** で背景が1色か透明になり、OBS に映せる（[OBS で配信に映す](docs/使い方/8_カメラで動かす.md#obs-で配信に映す)）。

目の動きを見る: `Assets/LD/OpenekoFull/scene_camera` を開いて再生し、マウスを動かす。ほかのキャラの `scene` でも自動で付く（[目の動き](docs/使い方/3_姿勢・表情・ダンス.md#目の動き)）。カメラで自分の顔に合わせる時も同じシーン（[カメラで動かす](docs/使い方/8_カメラで動かす.md)）。

ほかのキャラの場面は `Assets/LD/<名前>/scene`。全身リグは、下の「全身リグを付ける」の手順で付けられる。

## 新しいキャラを作る

1. **`LD.bat`** をダブルクリックする（Python 3.10 以上が要る）。ブラウザで画面が開く。
2. 背景が透明の立ち絵を入れる → 出てきた文と立ち絵を Gemini に貼る → 描いてもらった絵を画面に貼る。
3. **作る** → **Unity に入れる**。

## 分野ごとの説明

| したいこと | 読む所 |
|---|---|
| キャラを作る・目や色を変える・Unity で組み立てる | [キャラを作る](docs/使い方/1_キャラを作る.md) |
| ほかのキャラも、つかんで動かせるようにする | [全身リグを付ける](docs/使い方/2_全身リグを付ける.md) |
| 姿勢・表情・ダンスを呼ぶ、足す、曲に合わせる。まばたき・揺れ・目の動きを直す | [姿勢・表情・ダンス](docs/使い方/3_姿勢・表情・ダンス.md) |
| **言葉で頼んで、新しい動きを足す**（うなずく・びっくり など23個は最初から入っている） | [言葉で動きを足す](docs/使い方/9_言葉で動きを足す.md) |
| 顔を左右・上下に向ける | [顔を左右・上下に向ける](docs/使い方/4_顔を横に向ける.md) |
| スカートの揺れを見る・変える | [スカートの揺れ](docs/使い方/11_スカート.md) |
| 腕はどこまで動くか、次に何が要るか | [腕の今と、次の案](docs/使い方/5_腕.md) |
| コードを直す（守ること・検査・ブランチ） | [コードを直す人へ](docs/使い方/6_コードを直す人へ.md) |
| カメラで自分の顔に合わせて動かす、演技を録画する、OBS に映す | [カメラで動かす](docs/使い方/8_カメラで動かす.md) |
| AI の会話プログラムとつないで、おしゃべりする | [会話とつなぐ](docs/使い方/10_会話とつなぐ.md) |
| 顔の向きのしくみ、ほかの無料の道具との比べ | [絵1枚のまま顔を向ける](LD_claude/Rig/one_picture/README.md)・[6つの道具との比べ](LD_claude/Rig/one_picture/6つの道具.md) |
| ほかの作品と比べて、どこを入れ替えたか | [ほかの作品との比べ](LD_claude/Rig/best_parts/README.md)・[Mesh Avatar Studio との比べ](LD_claude/Rig/mesh_avatar/README.md) |
| 未確認の所、足りない絵 | [まだ無いもの・未確認](docs/使い方/7_まだ無いもの.md) |

## 今できること

| できること | どのキャラで | 状態 |
|---|---|---|
| 立ち絵と Gemini の絵から部品を作り、Unity へ入れる | 全キャラ | 使える |
| まばたき・口パク・うなずき・髪と布の揺れ・影 | 全キャラ | 使える |
| 全身リグ: 頭・手・腰・足をつかんで動かす。人の動く範囲で止まる | 見本は `Youmu04`。ほかは手順で付ける | Unity 未確認 |
| 姿勢と表情を名前で呼ぶ（悩む・腕組み・喜ぶ など） | 全身リグを付けたキャラ | Unity 未確認 |
| [言葉で足す動き](docs/使い方/9_言葉で動きを足す.md)（AI がファイルを1つ書く。最初から23個） | 全キャラ（腕は全身リグを付けたキャラだけ） | Unity 未確認 |
| [ふだんのしぐさ](docs/使い方/3_姿勢・表情・ダンス.md#ふだんのしぐさ)（きょろきょろ・うとうと など）、[喋る時の口と頭](docs/使い方/3_姿勢・表情・ダンス.md#喋る時の口と頭) | 全キャラ（再生すると自動で付く） | Unity 未確認 |
| ダンス（120拍、8拍のくり返し） | 腕まで踊るのは `Youmu04`。ほかは体・首・ひじから先 | Unity 未確認 |
| 顔を左右28度・上下12〜14度向ける（絵1枚のまま） | Unity にある11体。咲夜は左右22度、霊夢は横向きの絵で左右26度 | Unity 未確認 |
| 背景を1色か透明にして OBS へ映す | `scene_camera` がある11体 | Unity・OBS 未確認 |
| [See-through](docs/使い方/1_キャラを作る.md) で切り分けた絵からキャラを作る | 公開の見本1枚で通した | 試し |
| [生きて見える動き](docs/使い方/3_姿勢・表情・ダンス.md)（まばたきの間・くり返さない揺れ・目の後に頭・喜ぶと跳ねる） | 全キャラ（再生すると自動で付く） | Unity 未確認 |
| [立体のスカート](docs/使い方/11_スカート.md)（裾が遅れて付いて来る・ふくらむ・つまめる） | スカートのあるキャラ（再生すると自動で付く） | Unity 未確認 |
| [口の動き](docs/使い方/3_姿勢・表情・ダンス.md#口の動き)（閉じた線から開く・あごも下がる）、足をつけたままの息と揺れ | 全キャラ（再生すると自動で付く） | Unity 未確認 |
| [目の動き9つ](docs/使い方/3_姿勢・表情・ダンス.md)（動く物を追う・瞳孔・瞳の光・考える時に目をそらす など） | 全キャラ（再生すると自動で付く） | Unity 未確認 |
| [光と気持ちの目の反応](docs/使い方/3_姿勢・表情・ダンス.md#光と気持ちの目の反応)（照れて目をそらす・まぶしがる・眠くなる・瞳に映る・涙がたまる） | 全キャラ（再生すると自動で付く） | Unity 未確認 |
| カメラで動かす、演技の録画、動きと表情を別々に選ぶ | 11体の `scene_camera`。新しいキャラはメニュー LD > 18 | Unity・カメラ 未確認 |
| [会話のプログラムから、声・感情・「考え中」を受けて話す](docs/使い方/10_会話とつなぐ.md)（自作の Python・AITuber OnAir） | 11体の `scene_camera`。ほかはメニュー LD > 23 | Unity・AITuber OnAir 未確認 |
| キャラメイク（目・眉・口・色） | 霊夢・魔理沙・オペねこ全身で最後まで通した | ブラウザ未確認 |
| 今の絵から腕を自動で切り離す | 6体 | 試作。**平たく見えるので Unity には入れない** |

## 使わせてもらった物

| 物 | 使っている所 | 条件 |
|---|---|---|
| [iki](https://github.com/zeikar/iki)（Copyright (c) 2026 Zeikar） | 絵1枚のまま顔を向ける計算 | MIT License（[条文](LD_claude/Rig/one_picture/LICENSE-iki.txt)） |
| iki | まばたきの、まつ毛の閉じ方 | MIT License（[条文](LD_claude/Rig/best_parts/LICENSES.txt)） |
| iki・[Anime2.5DRig](https://github.com/852wa/Anime2.5DRig)（Copyright (c) 2026 hakoniwa） | 口の開き方、あご、息 | MIT License（[条文](LD_claude/Rig/best_parts/LICENSES.txt)） |
| live2d-add-motion-sample-web-ui・MediaPipe | カメラで顔を読む画面、言葉で足す動きの点検と点のつなぎ方 | MIT License・Apache License 2.0（[表示と条文](unity_test/Assets/StreamingAssets/LDCamera/README.md)） |
| [still2rig-psd](https://github.com/shinshin86/still2rig-psd)（Copyright (c) 2026 Yuki Shindo） | 色分けの図で切り分ける・隠れた髪の描き足し・届いた絵の点検・PSD の受け渡しの考え方 | MIT License（[条文](LD_claude/Rig/still2rig/LICENSE-still2rig-psd.txt)） |
| [mesh-avatar-studio](https://github.com/shinshin86/mesh-avatar-studio)（Copyright (c) 2026 Yuki Shindo） | ふだんのしぐさ、音の切れ目で閉じる口、手を上げた時の体、出来ばえの点検 | MIT License（[条文](LD_claude/Rig/mesh_avatar/LICENSES.txt)） |
| [AITuber OnAir](https://github.com/shinshin86/aituber-onair)（Copyright (c) 2025 Yuki Shindo） | 声から1音ごとの口の開きを作る計算、感情ごとの揺れ、言葉から表情を選ぶ決まり | MIT License（[条文](LD_claude/Rig/talk/LICENSES.txt)） |
| [uLipSync](https://github.com/hecomi/uLipSync)（hecomi） | 声に合わせた口パク | MIT License |

## フォルダ

| 場所 | 中身 |
|---|---|
| `LD.bat` | 画面の起動 |
| `ld/` | 本体（Python）。[`ld/README.md`](ld/README.md) に、組み立ての細かい決まり |
| `ld/rig/` | 全身リグの計算（骨・脚・首・姿勢・腕・顔の向き） |
| `ld/unity/` | Unity の C# とシェーダーのもと |
| `ld/tools/` | 検査と調べる道具 |
| `chars/` | キャラごと。元絵 `source/`、Gemini の絵 `gemini/`、依頼文 `依頼/`、結果 `out/`、骨と素材 `rig/` |
| `unity_test/` | 試す Unity プロジェクト |
| `docs/使い方/` | 分野ごとの説明 |
| `LD_claude/` | 作業ごとの説明と記録 |
| `方針.md` | 2026-12-10 からの決まりと記録 |
| `AG/`・`_old_資料/`・`_使わない/` | 前の試し。今は使わない |
