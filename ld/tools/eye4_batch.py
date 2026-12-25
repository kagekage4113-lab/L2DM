# -*- coding: utf-8 -*-
"""全キャラの目を、条件ごとに測って表にする(Duet_Eye4 用)。

    python tools/eye4_batch.py <作業の親フォルダ> <出力フォルダ>

作業の親フォルダには、ld.py build を済ませた <キャラ>_<条件> のフォルダを置く。
条件: off(従来・新機能オフ) / white(白目だけ) / closed(閉じ線だけ) / all(白目・閉じ線・二重) / four(4枠のみ)。
出力: 測定_<キャラ>_<条件>.json、全キャラ_比較.csv / .json / .md(左右別・従来と比べて良くなった判定と悪くなった判定)。
入力の種類は、source/F01_grid.json があれば「模擬入力(固定17枠に並べ直した F01)」、F17.png があれば「実入力(F17)」、
それ以外は「旧形式の F01」。元絵と顔の部品の位置・大きさが合わない(従来で黒目の中心が黒目の幅の 25% 以上ずれる、
または大きさの比が 25% 以上違う)キャラは「枠ずれ」として、白目の数字を良し悪しに使わない。
"""
import os, sys, json, glob, csv
sys.path.insert(0, os.path.dirname(__file__))
import eye4_check as C

CONDS = ['off', 'white', 'closed', 'all', 'four']
NAMES = dict(off='従来', white='白目だけ', closed='閉じ線だけ', all='白目・閉じ線・二重', four='4枠のみ')


def auto_log(cdir):
    p = os.path.join(cdir, 'out', 'report.md')
    if not os.path.exists(p): return None
    for ln in open(p, encoding='utf-8'):
        if ln.startswith('| 目の自動生成 |'):
            try: return json.loads(ln.split('|', 2)[2].rsplit('|', 1)[0].strip())
            except Exception: return None
    return None


def input_kind(cdir):
    if os.path.exists(os.path.join(cdir, 'source', 'F01_grid.json')): return '模擬入力(固定17枠に並べ直したF01)'
    if os.path.exists(os.path.join(cdir, 'F17.png')): return '実入力(F17)'
    return '旧形式のF01'


def main(root, out):
    os.makedirs(out, exist_ok=True)
    chars = sorted({os.path.basename(d).rsplit('_', 1)[0] for d in glob.glob(os.path.join(root, '*_*')) if os.path.isdir(d)})
    res = {}
    for ch in chars:
        for c in CONDS:
            d = os.path.join(root, f'{ch}_{c}')
            if not os.path.isdir(d): continue
            if not os.path.exists(os.path.join(d, 'out', 'unity', 'Layout', 'ld_face.json')):
                res[(ch, c)] = dict(失敗='組み立てに失敗(out/unity が無い)'); continue
            try:
                r = C.check(d)
            except Exception as ex:
                r = dict(失敗=f'測れない({type(ex).__name__}: {ex})')
            r['自動生成の記録'] = auto_log(d); r['入力'] = input_kind(d)
            res[(ch, c)] = r
            json.dump(r, open(os.path.join(out, f'測定_{ch}_{c}.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    rows = []
    for ch in chars:
        base = res.get((ch, 'off'))
        if not base or '失敗' in base: continue
        frame = '合う'
        for e in base['eyes']:
            ir = e.get('黒目', {})
            if ir.get('中心のずれ', 0) >= .25 or abs(ir.get('大きさの比', 1) - 1) >= .25: frame = '枠ずれ'
            if e.get('見え方') == '測れない' and e.get('理由', '').startswith('黒目の層'): frame = '測れない'
        for c in CONDS:
            r = res.get((ch, c))
            if r is None: continue
            if '失敗' in r:
                rows.append(dict(キャラ=ch, 条件=NAMES[c], 目='-', 入力=input_kind(os.path.join(root, f'{ch}_{c}')), 枠=frame, 判定=r['失敗'])); continue
            for e in r['eyes']:
                b = [x for x in base['eyes'] if x['目'] == e['目']]
                b = b[0] if b else {}
                w = e.get('白目', {}); bw = b.get('白目', {})
                al = (r.get('自動生成の記録') or {}).get('白目', {}).get(e['目'], {})
                fl = set(e['判定']) - {'基準内'}; bf = set(b.get('判定', [])) - {'基準内'}
                strip = lambda s: {x.split(':')[0] for x in s}
                rows.append(dict(
                    キャラ=ch, 条件=NAMES[c], 目='画面左' if e['目'] == 'L' else '画面右', 入力=r['入力'], 枠=frame,
                    見え方=e.get('見え方'), 理由=e.get('理由', ''), 髪の重なり=e.get('髪の重なり'), 見える白目px=e.get('見える白目px'),
                    白目IoU=w.get('IoU'), 白目の足りない割合=w.get('足りない割合'), 白目の余分な割合=w.get('余分な割合'),
                    足りない場所=json.dumps(w.get('足りない場所', {}), ensure_ascii=False), 余分な場所=json.dumps(w.get('余分な場所', {}), ensure_ascii=False),
                    目頭のずれ=(e.get('目頭目尻のずれ') or {}).get('目頭'), 目尻のずれ=(e.get('目頭目尻のずれ') or {}).get('目尻'),
                    黒目の切られた割合=e.get('黒目', {}).get('切られた割合'), 黒目の中心のずれ=e.get('黒目', {}).get('中心のずれ'),
                    黒目の大きさの比=e.get('黒目', {}).get('大きさの比'), まつ毛の輪=(e.get('まつ毛の輪') or {}).get('割合'),
                    視線の穴px=max((e.get('視線の穴px') or {0: 0}).values()), 閉じ際の残りpx=e.get('閉じ際に線の下へ残るpx'),
                    白目の自動生成=('-' if c in ('off', 'closed') else ('できず: ' + al.get('理由', '') if al.get('理由') else ('できた' if al else '記録なし'))),
                    判定='・'.join(sorted(fl)) or '基準内',
                    従来より良くなった='・'.join(sorted(strip(bf) - strip(fl))) if c != 'off' else '',
                    従来より悪くなった='・'.join(sorted(strip(fl) - strip(bf))) if c != 'off' else '',
                    左右の開き具合の差=r.get('左右の開き具合の差')))
    json.dump(rows, open(os.path.join(out, '全キャラ_比較.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if rows:
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with open(os.path.join(out, '全キャラ_比較.csv'), 'w', encoding='utf-8-sig', newline='') as f:
            wr = csv.DictWriter(f, keys); wr.writeheader(); wr.writerows(rows)
    # 見やすい表(Markdown): 従来・白目だけ・4枠のみ
    md = ['| キャラ | 目 | 入力 | 枠 | 見え方 | 従来 欠け/はみ出し | 白目自動 欠け/はみ出し | 4枠のみ 欠け/はみ出し | 白目自動で良くなった | 白目自動で悪くなった |', '|' + '---|' * 10]
    pct = lambda v: '-' if v is None else f'{v * 100:.0f}%'
    for ch in chars:
        for side in ('画面左', '画面右'):
            g = {r['条件']: r for r in rows if r['キャラ'] == ch and r.get('目') == side}
            if '従来' not in g: continue
            o = g['従来']; wv = g.get('白目だけ', {}); fv = g.get('4枠のみ', {})
            md.append(f"| {ch} | {side} | {o['入力']} | {o['枠']} | {o['見え方']}{('（' + o['理由'] + '）') if o['理由'] else ''} | "
                      f"{pct(o['白目の足りない割合'])} / {pct(o['白目の余分な割合'])} | "
                      f"{pct(wv.get('白目の足りない割合'))} / {pct(wv.get('白目の余分な割合'))} | "
                      f"{pct(fv.get('白目の足りない割合')) + ' / ' + pct(fv.get('白目の余分な割合')) if fv else '-'} | "
                      f"{wv.get('従来より良くなった', '') or '-'} | {wv.get('従来より悪くなった', '') or '-'} |")
    open(os.path.join(out, '全キャラ_比較.md'), 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    return rows


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
