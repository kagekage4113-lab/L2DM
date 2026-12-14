"""キャラの組み立て結果(out/basematch/innerwear.json と leg.json)から、衣装の判定の一覧(CSV)を作る。

使い方: python tools/innerwear_char_table.py <出力.csv> <キャラのフォルダ> [...]
列は依頼書の形: 脚ID・反転, 衣装ID, キャラまたは原型, 腰ずれpx, 穴／突出px, 左右IoU 前→後, 動作・色, 判定と理由。
脚ID は衣装の位置の元にした脚の原型(採用・推薦・縁のずれ最小のどれか)。体の脚(採用した脚)は理由の前に書く。
左右IoU は脚の比べ(leg.json)の、現行 → 採用した脚。採用が現行なら 前と後は同じ。
"""
import csv, json, os, sys


def iou(sc, key):
    z = (sc.get(key) or {}).get('zones') or {}
    if isinstance(z, str): return None
    l, r = z.get('左脚', {}).get('IoU'), z.get('右脚', {}).get('IoU')
    return (l, r) if l is not None and r is not None else None


def rows_for(cdir):
    name = os.path.basename(os.path.normpath(cdir))
    bm = os.path.join(cdir, 'out', 'basematch')
    pj = os.path.join(bm, 'innerwear.json')
    if not os.path.isfile(pj): return [dict(キャラまたは原型=name, 判定と理由='未試験(衣装の比べを組み立てていない)')]
    rep = json.load(open(pj, encoding='utf-8'))
    leg = json.load(open(os.path.join(bm, 'leg.json'), encoding='utf-8')) if os.path.isfile(os.path.join(bm, 'leg.json')) else {}
    sc = leg.get('採点', {}); ad = leg.get('結果', {}).get('採用') or 'current'
    a, b = iou(sc, 'current'), iou(sc, ad)
    io = f'{a[0]:.3f}/{a[1]:.3f} → {b[0]:.3f}/{b[1]:.3f}' if a and b else '—'
    if '結果' not in rep:
        return [dict(キャラまたは原型=name, 判定と理由=f"{rep.get('判定', '対象外')}: {rep.get('理由', '')}")]
    out = []
    for r in rep['結果']:
        f = r['脚の形']; k = r['キャラ']; m = r['原型への合わせ']
        legid = f['原型'] + ('(反転)' if 'mirror' in f['原型'] else '')
        used = '採用' if rep.get('採用') == r['衣装'] else ('比べるだけ' if rep.get('モード') == 'compare' else '使わない')
        out.append({'脚ID・反転': legid, '衣装ID': r['衣装'], 'キャラまたは原型': name,
                    '腰ずれpx(原型への合わせ 平均/最大)': f"{m['腰ずれ平均px']}/{m['腰ずれ最大px']}",
                    '穴／突出px(穴/肌の見え/突出/止まった絵で見える)': f"{k['穴px']}/{k['体の腰の肌がのぞくpx']}/{k['体の外へ出るpx']}/{k['見える画素']}",
                    '左右IoU 前→後': io, '動作・色': f'{used}・Unity未確認',
                    '判定と理由': f"{r['判定']}(体の脚 {f['体の脚']}、位置の元 {f['選び方']}" + (f"、裾を {k['裾を縮めた率']} 倍に縮めた" if k.get('裾を縮めた率', 1) < 1 else '') + (f"、はみ出し {k['広げる前のはみ出しpx']['計']}→{k['はみ出しpx']['計']}px(横に片側で幅の {k['最大の広げ率']:.0%} 広げた)" if k.get('横に広げた') else '') + ")" + (': ' + r['理由'] if r['理由'] else '')})
    return out


def main(outp, dirs):
    cols = ['脚ID・反転', '衣装ID', 'キャラまたは原型', '腰ずれpx(原型への合わせ 平均/最大)', '穴／突出px(穴/肌の見え/突出/止まった絵で見える)', '左右IoU 前→後', '動作・色', '判定と理由']
    with open(outp, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, cols); w.writeheader()
        for d in dirs:
            for r in rows_for(d): w.writerow({c: r.get(c, '') for c in cols})


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
