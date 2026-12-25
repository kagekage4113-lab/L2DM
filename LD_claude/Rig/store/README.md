# R2 素材の保管エンジン（LD Rig Store、2026-12-25）

ブランチ `claude/rig-store`（`claude/ld-rig-plan` 3d87595 から。main は変えていない）。設計は `LD_claude/Rig/設計.md` の3章・5章。

キャラごとの骨の位置と、向き・姿勢別の絵を、どのキャラも同じ形で `chars/<名前>/rig/` にしまう。足りない絵も自動で一覧になる。
**まだ何も動かさない（読むだけ）。Unity の画面・本物の Unity での組み立ては未確認。**

![全キャラ1](images/骨_全キャラ_1.jpg)
![全キャラ2](images/骨_全キャラ_2.jpg)
![妖夢04と妹紅の腕](images/骨_妖夢04と妹紅の腕.jpg)

青 = 本人の左、赤 = 本人の右、白抜きの丸 = 絵から直接測れず推定で置いた点。灰色は絵の外。

---

## 1. 使い方

```
cd ld
python ld.py rig ../chars/Reimu                              骨を測り、rig/ を作る(作り直す)
python ld.py rig ../chars/Reimu --add V01.png face_base yaw=30   届いた絵を入れる(緑背景のままでよい)
python ld.py rig ../chars/Reimu --unity ../unity_test        Assets/LD/Reimu/Rig/ に入れる
```

Unity では、入れたフォルダを選んで `LD > 16 全身リグ > rig.json を読み込む`。同じフォルダに `LDRig_<名前>.asset` ができ、骨・可動域・部品・足りない素材が Inspector に日本語で出る。シーンは変わらない。
試す時は、unity_test に見本（妖夢04）が入っているので、`Assets/LD/Youmu04` を選んでメニューを押すだけでよい。

| rig/ の中 | 中身 |
|---|---|
| `rig.json` | 骨・パラメータ・部品と骨の結び付き・素材の一覧（形は `ld/rig/schema.json`） |
| `parts/<部品>/<キー>.png` | 絵。`front` は build の部品の写し、ほかは `--add` で入れた絵（作り直しても消えない） |
| `generated/` | 機械が作った物。消しても同じ物ができる。入力のハッシュが同じなら作り直さない |
| `fix.json`（任意） | 関節を手で直す時だけ置く。`{"joints": {"LeftLowerArm": [600, 700]}, "flip": ["LeftLowerLeg"]}`（点は元絵の画素、`flip` は曲がる向きを逆にする骨）。作り直しても残る |
| `report.md`・`check_骨.jpg` | 足りない素材・自信の低い関節、点を元絵に重ねた絵 |

キー: `yaw=30`・`pitch=15`・`bodyYaw=15`・`shoulderAbd=90`・`kneeFlex=90`・`hipFlex=60`・`hand=rest`・`mouth=a`。組にする時は `hipFlex=60,kneeFlex=90`。

## 2. 確かめた結果

| 確かめたこと | 結果 |
|---|---|
| chars の21体で止まらない | 21体とも通った。Reimu_30deg は立ち絵がまだ無いので、依頼の一覧だけ。AG_test は spec.json の無い試し用のフォルダなので数に入れていない（通すと、その旨を出して終わる） |
| schema.json の検査 | 21体と見本2つ、全部合格 |
| 骨の位置（全員の重ねた絵を見た） | 目で置いた目安との差のまん中の値は、腕の長さの 肩2.6%・肘4.3%・手首2.6%・股関節5.7%・膝3.5%・足首5.1%（`測定の答え合わせ.md`。目安も Claude が目で置いた点で、正解ではない） |
| 作り直し | 2回目も1バイトも変わらない。generated/ を消しても、フォルダの場所を変えても同じ。`--add` の絵と fix.json は残る |
| C#（LDRigAsset）と Python が同じ値を読むか | rig.json 24個・46,289個の値で差 0。絵の選び方 1,614通りも同じ（`tools/rig_check.sh`、mono と仮の Unity の型） |

今の腕の支点（arm_layout.json）との差（測った点 − 支点、px。絵の幅は 1728px）。支点がある時は、測った値ではなく支点を使う。

| | 肩 | 肘 | 手首 |
|---|---|---|---|
| 妖夢04 画面左 | −20.4, −0.3 | −1.6, +19.3 | −1.1, +1.9 |
| 妖夢04 画面右 | +21.1, +1.2 | +1.3, +19.7 | +0.4, +1.4 |
| 妹紅（腕の試作、画面左） | −13.0, −1.2 | −12.0, +57.8 | −7.5, +13.0 |

妹紅の肘が57.8px 下に出るのは、ふくらんだ袖で肘の折れ目が絵に出ないため。

### 点が怪しいキャラ

- **Openeko**: 手を前で組み、絵の下で切れている。手首は比率で置いたので絵の外へ出ていて、実際の手とは合わない（肩・肘は合っている）。
- **Cirno**: 画面右の膝が少し高い（腕の長さの10%）。**Koishi**: 画面左の肩が少し内側（8%）。**Sakuya**: 肩がフリルに引かれて少し高い（5%）。**Aya**: 下駄のぶん足首が低い（12〜14%）。
- **Suika・Remilia・Flandre** の膝、スカートの中の股関節は推定。
- **Alice・Chen・Marisa・Meiling・Mokou・OpenekoFull・Reimu・Reisen・Sakuya・Sanae** は足（か膝も）が絵の外。その関節は動かない設定（0）にしてある。

直したい時は fix.json に正しい点を書く。

### 見つけた、前からの問題（直していない）

- `chars/Aya/out` と `chars/Patchouli/out` は組み立てが崩れている（顔が大きくずれ、Aya の確認画像は真っ黒）。骨は立ち絵から測り直して避けたが、rig/parts の `front` はこの崩れた部品の写しなので、**2体は build のやり直しが要る**。
- `chars/Aya/gemini/_sheet/R01.png` に Patchouli、`chars/Flandre/gemini/_sheet/R01.png` に Aya の体が入っている（古い絵の混ざり）。色が立ち絵と合わない絵は使わないようにした。
- Koishi・Suika・Youmu は out が無く、部品 0個（骨だけ）。build すれば入る。Youmu は C2 の頼み直しが先。

## 3. 足りない素材

全キャラの一覧は `足りない素材_全キャラ.md`。1組で全員に使えるのは **L11（太ももから足までの脚）** と **L12（膝を曲げた脚）** で、集める手間に対して一番効く。
顔の横向き（V01〜V03）は、左右がほぼ同じキャラなら片側だけでよい。
設計の表に無い **A01（胴から切り離した腕と、腕の無い胴）** を足した。chars の全員は腕と胴が1枚の絵で、腕を曲げると後ろの描かれていない胴が見えるため。

妖夢04と妹紅の腕の素材は `samples/Youmu04`・`samples/Mokou_Arm` に新しい形で入れた。chars の Youmu・Mokou とは別の絵なので、そちらには混ぜていない。

## 4. R6・R7 が知っておくこと

1. **骨の Left / Right はキャラ本人の左右（VRM と同じ）。部品名の `_L` / `_R` は今までどおり画面の左右。** 正面の絵では、画面の左の `arm_L` は `RightUpperArm` に付く。rig.json の `left: "character"` がこの決まり。設計5.2節の見本は `arm_L` が `LeftUpperArm` なので逆。VRM の動きをそのまま流せるよう、こちらにした。変えるなら store.py の `SIDE` と `LEFT_IS` の2行で全部変わる。
2. 首の傾き `NeckRot`（±30）は Neck と Head、背骨 `SpineRot`（±20）は Spine と Chest が半分ずつ受け持つ。骨の `limits` は1本分（±15・±10）、`params` はその合計。鎖骨は `LeftClavicleRot`・`RightClavicleRot`（-5〜15、仮）。骨の `flip` は任意で、fix.json に書いた骨だけに付く。角度の向きは設計3章のとおり。
3. **`limits` は今の素材で動かしてよい範囲、`human` は人の範囲。** 向き・奥行き（yaw・pitch・flex・lift）は、絵が入った角度までしか広がらない。今は全部 0。`params` に `note`「切り分けてから動かす」がある物は、範囲はあるが、体の絵から切り分ける網目が要る。
4. **絵の選び方は `LDRigAsset.Pick(部品, 値, 差し替えの名前)`**（Python は `store.pick`）。答えは絵と重み。顔・体の向きは間を混ぜる（方法B）、腕・脚を上げた絵は `swap.from` を越えたら切り替える（方法C、`fade` 秒は再生側）。軸が2つ動いた時は、大きい方の軸だけを使う。2軸の補間は R4 の決めた形に合わせて足す。`front` が無い部品は、当てはまる絵が無ければ答えが空。
5. 絵の `flip: true` は、左右反転して `box` に置く。`box`・`anchors`・骨は、すべて元絵の画素（左上が原点）。Unity の座標には `ToLocal`。
6. 網目など機械が作る物は `store.generated(rig, 名前, 入力, 作る関数, 版)` に渡すと、入力が変わった時だけ作り直される。
7. `inside: false` の関節は絵の外。`estimated` と `confidence` で、信じてよい点か分かる。
8. 今の C# のデータの型は `LDRigData…` で始まる（R1 の `LDRigBones` などとぶつからないように）。`ld/rig/` に `__init__.py` は置いていない（どのブランチとも結合で当たらない）。

## 5. 設計.md へ足してほしいこと（案）

1. 5.2節の見本の `arm_L` の骨を `RightUpperArm` に直し、左右の決まり（上の1）を書く。
2. rig.json に足した項目: `name`・`left`・`measured`・`missing`、骨の `human`・`inside`・`how`、絵の `box`・`flip`・`swap.name/when/auto`、パラメータの `bone`・`human`・`note`。
3. 7章の表に A01 を足す。

## 6. 未確認

- 本物の Unity での組み立てと、メニュー・Inspector の見た目。
- 向き・姿勢別の本物の絵を入れること（まだ1枚も無いので、C1 の絵を仮に入れて仕組みだけ確かめた）。
- 正面以外の絵（斜め・横向きの立ち絵）での骨の測定。
