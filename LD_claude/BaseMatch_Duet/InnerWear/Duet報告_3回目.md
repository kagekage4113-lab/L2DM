# InnerWear 3回目の報告(C3: 色の変更と Unity)

ブランチ `claude/innerwear`(main と claude/basematch は変えていない)。**Unity・Windows では未確認**(手元に Unity が無い)。下の「Windows での確かめ方」で見てください。

## できたこと

- **生地の色ひとつを変える式**(Python の `basematch/innerwear.py` の `recolor` と、Unity のシェーダー `LD/InnerWear` が同じ式)。
  - 線(生地より十分暗い所)は元の絵のまま、透明度(レースの穴)もそのまま、陰影の向きは元の絵と同じ。
  - 白なら元の陰影の比のまま。黒は濃い灰色の生地にして、影の幅を一定以上残すので、黒でもシワが消えない。
  - 色見本: `結果_3回目/色見本.jpg`(左から 元の絵・白・黒・赤・青)。数値は `色見本.json`。陰影の相関は白・赤・青で 0.999 以上、黒で 0.94〜0.997。黒の陰影の幅(5%〜95%)は 0.12〜0.13。
- **Unity の部品**(`ld/unity` が正、`unity_test/Assets` にも同じものを置いた):
  - `Scripts/LDInnerWear.cs`: 衣装の絵に付ける。Inspector は日本語で「衣装ID」「色を変える(オフ=元の絵の色)」「色」「元の色に戻す(チェックすると戻る)」。測った値(生地の明るさ・影の深さなど)も出るが、ふつうは触らない。再生中は `SetColor` / `ResetColor` でも変えられる。
  - 色はこの絵だけに渡す(MaterialPropertyBlock)。材質(`Assets/LD/LD_InnerWear.mat`、キャラ共通)や元の画像には色を入れないので、別のアバターに色が移らない。色はシーンに保存される。
  - `Shaders/LDInnerWear.shader`: プロジェクトがリニアでも、元の絵の色の値で計算するように中で直す(unity_test はリニア)。
  - `Editor/LDInnerWearSetup.cs`: メニュー「LD > 12 衣装の色 (InnerWear)」。配置に innerwear があれば LDInnerWear を付ける(2回押しても1つだけ。色を変えてあれば残す。衣装が変わった時だけ元の色に戻す)。配置に無ければ、前に付けた innerwear の層を外す。
  - 「LD > 1〜11 一括セットアップ」の最後に 12 も行う(名前はそのまま)。「組み直す」でも、同じ衣装なら色を残す。
- **ld.py**: `innerWear.mode: auto` で衣装が付いた時だけ `out/unity/Layout/innerwear_color.json`(色を変える数値)を書く。`Parts/innerwear.png` は元の絵の色のまま。`install` は、衣装を外した時に前に入れた `innerwear.png` と `innerwear_color.json` を消す。
- spec の `color`(例 `"#D02030"`)は Unity で最初の色になる。書いていない時と、元の色とほぼ同じ時(差が 16/255 以下。例えば `#FFFFFF`)は元の絵の色のまま。

## 確かめたこと(Python)

- 早苗(脚 auto、衣装 auto P01、色 #D02030): `innerwear.png` は元の色のまま(平均 0.93 の白)、`innerwear_color.json` が出た。
- 同じキャラで `mode: off` に戻すと、Unity の出力 52 ファイルが衣装なしと完全に同じ。install し直すと Unity 側の `innerwear.png` と `innerwear_color.json` も消えた。
- `python tools/innerwear_test.py`(色の試験 7件を追加、全部合格)、`python tools/basematch_test.py`(全部合格)。

## Windows での確かめ方(未確認の所)

1. `cd ld` → 早苗の spec に `"basematch": {"leg": "auto"}, "innerWear": {"mode": "auto", "id": "P01"}` → `python ld.py build ..\LD_claude\chars\Sanae` → `python ld.py install ..\LD_claude\chars\Sanae ..\unity_test`
2. Unity を複製したプロジェクトで開く。Project で `Assets/LD/Sanae` を選び「LD > 0 シーンを作る」→「LD > 1〜11 一括セットアップ」。Console に「衣装 iw_P01_v1 に色の設定を付けました」が出るか。
3. Hierarchy の `innerwear` を選び、LDInnerWear の「色を変える」をオン、「色」を白・黒・赤・青にして、シワと線が残るか、レースの穴が透けるか。
4. 「LD > 13 スカート・ケープをつまめる網目の布にする」→ 再生してスカートを上げ、衣装が見えるか、スカートの影が衣装の上に1回だけ落ちるか、脚との間にすき間が無いか。脚の接触は OFF を基準に、ON でも見る。
5. 再生中に色を変える。止めた後に色がどうなるか(再生中の変更は Unity の決まりで戻る)。
6. シーンを保存して開き直し、色が残るか。もう一度「12 衣装の色」と一括セットアップ(配置を維持)を押して、LDInnerWear が2つにならないか、色が残るか。
7. 別のキャラ(衣装なし)を同じプロジェクトに入れて、色が移らないか。
8. spec を `"innerWear": {"mode": "off"}` に戻して build と install → 一括セットアップ(配置を維持)で、innerwear の層が外れるか。
9. 「LD > 13b 網目の布を外す」で元に戻るか。

ビルドで使う時は、Project Settings > Graphics の Always Included Shaders に `LD/InnerWear` を入れる(LD/Shadow と同じ)。

## 変えたファイル

- `ld/basematch/innerwear.py`: `color_params`・`recolor`・`unity_color_info`
- `ld/ld.py`: `innerwear_color.json` の書き出しと消し、install の古い衣装の消し
- `ld/unity/Scripts/LDInnerWear.cs`・`Shaders/LDInnerWear.shader`・`Editor/LDInnerWearSetup.cs`(新規)、`Editor/LDMotionSetup.cs`(一括に 12 と、組み直しで色を残す)
- `unity_test/Assets/` の同じ場所(Editor、OpenekoLD/Scripts、OpenekoLD/Shaders)に同じファイルと .meta
- `ld/tools/innerwear_color_swatch.py`(色見本)、`ld/tools/innerwear_test.py`(色の試験)

戻し方: `git revert` でこのコミットを戻す。spec に innerWear が無い(または off)なら、Unity の出力は今まで通り。

## 残り

- C3 の装飾の別の色(P04 のリボンなど)はまだ。飾りと本体は分けてあるので、分け方が安定していると確かめてから足す。
- C4: 残りのキャラ。魔理沙・咲夜は本物の脚の原型待ち。ドロワーズ(P02)は、スカートの下から裾が見えてよいかの決め待ち。
