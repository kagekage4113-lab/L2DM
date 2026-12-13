# 揺れ物の振り分け

| キャラ | id | part | 名前 | part で | 説明文で | 形だけで |
|---|---|---|---|---|---|---|
| Reimu | S1 | tie | アスコットタイ | hanging | hanging(desc) | hanging(縦横比 1.568、上下の幅の比 1.462、ready) |
| Reimu | S2 | skirt | スカート | flared_cloth | flared_cloth(desc) | flared_cloth(縦横比 0.807、上下の幅の比 1.61、ready) |
| Sanae | S1 | tie | 首元の青いリボン | hanging | hanging(desc) | hanging(縦横比 1.122、上下の幅の比 0.96、ready) |
| Sanae | S2 | skirt | 青いスカート | flared_cloth | flared_cloth(desc) | flared_cloth(縦横比 0.861、上下の幅の比 1.813、ready) |

## 試験

- 合格: Reimu S1: part を消しても説明文から同じ種類
- 合格: Reimu S1: part も説明文も消して、形だけでも同じ種類
- 合格: Reimu S2: part を消しても説明文から同じ種類
- 合格: Reimu S2: part も説明文も消して、形だけでも同じ種類
- 合格: Sanae S1: part を消しても説明文から同じ種類
- 合格: Sanae S1: part も説明文も消して、形だけでも同じ種類
- 合格: Sanae S2: part を消しても説明文から同じ種類
- 合格: Sanae S2: part も説明文も消して、形だけでも同じ種類
- 合格: 合成: 知らない部品名の細長い形は「垂れる細いもの」
- 合格: 合成: 知らない部品名の下へ広がる形は「広がる布」
- 合格: 合成: 説明文に「マント」→ 肩で留まる布(処理は未実装なので後で review)
- 合格: 合成: 絵も説明も無い → review
- 合格: 合成: 左右反転しても同じ種類
- 合格: 合成: 下が 2 本に分かれた形(尾のあるリボン)は「垂れる細いもの」
- 合格: 合成: 2 倍に拡大しても同じ種類
