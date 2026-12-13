# 揺れ物の振り分け

| キャラ | id | part | 名前 | part で | 説明文で | 形だけで |
|---|---|---|---|---|---|---|
| Reimu | S1 | tie | アスコットタイ | hanging | hanging(desc) | hanging(縦横比 1.544、上下の幅の比 1.504、ready) |
| Reimu | S2 | skirt | スカート | flared_cloth | flared_cloth(desc) | flared_cloth(縦横比 0.811、上下の幅の比 1.619、ready) |
| Sanae | S1 | tie | 首元の青いリボン | hanging | hanging(desc) | 絵が無い |
| Sanae | S2 | skirt | 青いスカート | flared_cloth | flared_cloth(desc) | 絵が無い |

## 試験

- 合格: Reimu S1: part を消しても説明文から同じ種類
- 合格: Reimu S1: part も説明文も消して、形だけでも同じ種類
- 合格: Reimu S2: part を消しても説明文から同じ種類
- 合格: Reimu S2: part も説明文も消して、形だけでも同じ種類
- 合格: Sanae S1: part を消しても説明文から同じ種類
- 合格: Sanae S2: part を消しても説明文から同じ種類
- 合格: 合成: 知らない部品名の細長い形は「垂れる細いもの」
- 合格: 合成: 知らない部品名の下へ広がる形は「広がる布」
- 合格: 合成: 説明文に「マント」→ 肩で留まる布(処理は未実装なので後で review)
- 合格: 合成: 絵も説明も無い → review
- 合格: 合成: 左右反転しても同じ種類
- 合格: 合成: 2 倍に拡大しても同じ種類
