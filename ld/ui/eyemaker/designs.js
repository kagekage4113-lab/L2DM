// 目のキャラメイクの中身: プリセット・型・つまみの一覧。画面(app.js)はこの表から作られる
//
// ほかの部位(眉・口・髪の色・肌の色)を足す時は、MAKER.cats に同じ形の項目を足す。
// つまみの種類: tiles(型) slider(数) pad(2軸) color(色) toggle(切り替え) highlights(光の一覧) note(説明) custom(app.js の部品)
//   g = design の中のまとまり, k = 項目。when(side) が false の時は出さない
(function (root) {
'use strict';
const own = s => s.iris.type === 'own', drawn = s => s.iris.type === 'draw', ld = s => s.lash.type === 'draw';
const S = (g, k, label, min, max, lo, hi, extra) => Object.assign({ t: 'slider', g, k, label, min, max, lo, hi }, extra);
const HL = (shape, x, y, size, alpha) => ({ shape, x, y, size, alpha: alpha === undefined ? 100 : alpha, color: '#ffffff' });

const PRESETS = [
  { id: 'big', label: 'ぱっちり', set: { shape: { tpl: 'round', amt: 65, size: 104 }, iris: { size: 104 }, lash: { thick: 108 } } },
  { id: 'kira', label: 'きらきら', set: { shape: { tpl: 'round', amt: 40, size: 106 }, iris: { type: 'draw', pattern: 'soft', light: 90, shadow: 65, size: 104 }, lash: { tufts: 3, tuftLen: 40, tuftFrom: 60 }, hl: [HL('circle', -34, 40, 34), HL('circle', 36, -42, 17, 90), HL('spark', 30, 34, 20, 95)] } },
  { id: 'cool', label: 'つり目', set: { shape: { tpl: 'sharp', amt: 85 }, iris: { size: 96 }, lash: { thick: 106 } } },
  { id: 'soft', label: 'たれ目', set: { shape: { tpl: 'droop', amt: 85 }, lower: { bag: 25 } } },
  { id: 'cat', label: 'ねこ目', set: { shape: { tpl: 'cat', amt: 90 }, iris: { type: 'draw', pattern: 'rays', pat: 70, pupil: 'slit', pupilSize: 46, pupilH: 175, light: 70 }, hl: [HL('circle', -36, 42, 28)], lash: { type: 'draw', thick: 95, wing: 50, wingUp: 50, tufts: 0 } } },
  { id: 'jito', label: 'ジト目', set: { shape: { tpl: 'jito', amt: 85 }, crease: { type: 'draw', y: -10 } } },
  { id: 'adult', label: '切れ長', set: { shape: { tpl: 'almond', amt: 80 }, iris: { size: 98 }, lash: { type: 'draw', thick: 85, inner: 80, outer: 55, wing: 55, wingUp: 25 }, crease: { type: 'draw', y: -5 } } },
  { id: 'doll', label: 'お人形', set: { shape: { tpl: 'round', amt: 85, size: 105 }, iris: { type: 'draw', pattern: 'gem', pat: 60, light: 75 }, hl: [HL('oval', -34, 40, 34), HL('circle', 38, -40, 15, 85)], lash: { type: 'draw', thick: 105, tufts: 5, tuftLen: 45, tuftFrom: 45, tuftLean: 45, wing: 40, wingUp: 35 }, lower: { type: 'draw', from: 50, tufts: 3, tuftLen: 40 }, crease: { type: 'draw' }, white: { type: 'paint', shade: 50 } } },
  { id: 'simple', label: 'シンプル', set: { shape: { tpl: 'normal', amt: 60 }, iris: { type: 'draw', pattern: 'flat', light: 0, shadow: 20, rim: 25, pupilSize: 32 }, hl: [HL('circle', -34, 38, 24)], lash: { type: 'draw', thick: 62, inner: 30, outer: 25, wing: 15, wingUp: 10 }, lower: { type: 'none' }, crease: { type: 'none' }, white: { type: 'paint', shade: 25 } } },
  { id: 'heart', label: 'ハート', set: { shape: { tpl: 'round', amt: 50 }, iris: { type: 'draw', colA: '#c02a72', colB: '#ff9ccb', pattern: 'soft', pupil: 'heart', pupilSize: 50, pupilH: 105, pupilColor: '#7d1246', light: 80 }, hl: [HL('circle', -38, 44, 24), HL('circle', 40, -40, 12, 85)], lash: { tufts: 2, tuftFrom: 70 } } },
];
const COLORS = [['もとの色', null, null], ['赤', '#7a1f28', '#e0675a'], ['桃', '#a63a6b', '#ff9cc0'], ['橙', '#9a4a12', '#ffb04d'], ['金', '#7d5a10', '#ffd95c'], ['茶', '#4a2c1c', '#b0764a'], ['緑', '#1f5a3a', '#7fd48c'], ['水', '#17637d', '#7fe3ee'], ['青', '#1d3f86', '#74b6ff'], ['紫', '#4b2a7d', '#b996ff'], ['銀', '#4a5160', '#c3ccd8'], ['黒', '#17161c', '#5b5564']];
const LINES = [['もとの色', null], ['こげ茶', '#3a211a'], ['茶', '#6a3f2a'], ['黒', '#17141a'], ['赤茶', '#6d2323'], ['紺', '#1f2745'], ['紫', '#3f2850'], ['灰', '#5a5862']];
const PUPILS = [['round', '丸'], ['oval', '縦長'], ['slit', 'ねこ'], ['heart', 'ハート'], ['star', '星'], ['diamond', 'ひし形'], ['flower', '花'], ['cross', '十字'], ['none', 'なし']];
const LIGHTS = [['circle', '丸'], ['oval', 'だ円'], ['spark', 'きらめき'], ['star', '星'], ['heart', 'ハート'], ['window', '窓'], ['crescent', '三日月']];
const LASH = [
  { label: 'もとの絵', set: { lash: { type: 'own' } } }, { label: '自然', set: { lash: { type: 'draw', thick: 95, inner: 60, outer: 35, wing: 25, wingUp: 15, tufts: 0 } } },
  { label: '細い線', set: { lash: { type: 'draw', thick: 55, inner: 35, outer: 20, wing: 12, wingUp: 5, tufts: 0 } } }, { label: '目尻はね', set: { lash: { type: 'draw', thick: 100, inner: 75, outer: 60, wing: 75, wingUp: 60, tufts: 0 } } },
  { label: 'ふさふさ', set: { lash: { type: 'draw', thick: 105, inner: 55, outer: 40, wing: 35, wingUp: 30, tufts: 6, tuftLen: 50, tuftFrom: 35, tuftLean: 45 } } }, { label: '外側だけ', set: { lash: { type: 'draw', thick: 90, inner: 70, outer: 45, wing: 35, wingUp: 25, tufts: 3, tuftLen: 60, tuftFrom: 72, tuftLean: 60 } } },
  { label: '太め', set: { lash: { type: 'draw', thick: 150, inner: 50, outer: 45, wing: 35, wingUp: 20, tufts: 0 } } }];
const IRIS = [{ label: 'もとの絵', set: { iris: { type: 'own' } } }].concat([['soft', 'つや'], ['rays', '放射'], ['ring', '二重の輪'], ['gem', '宝石'], ['flat', 'ベタ塗り']].map(([k, l]) => ({ label: l, set: { iris: { type: 'draw', pattern: k } } })));
const toDraw = { t: 'custom', id: 'irisToDraw', when: own };

const CATS = [
  { id: 'start', label: 'はじめに', sub: 'おまかせ・プリセット', view: 'face', items: [
    { t: 'custom', id: 'auto' }, { t: 'head', label: 'プリセット' }, { t: 'custom', id: 'presets' }, { t: 'head', label: 'マイ目' }, { t: 'custom', id: 'mine' }] },
  { id: 'shape', label: '目の形', sub: '大きさ・つり目たれ目', handles: 'shape', items: [
    { t: 'tiles', label: '型', opts: Object.entries(root.EM.TEMPLATES).map(([k, v]) => ({ label: v.label, set: { shape: { tpl: k } } })) },
    S('shape', 'amt', '型の強さ', 0, 100, 'もとの形', '型どおり', { when: s => s.shape.tpl !== 'own' }),
    S('shape', 'size', '目の大きさ', 70, 135, '小さい', '大きい'), S('shape', 'angle', '目の角度', -60, 60, 'たれ目', 'つり目'),
    { t: 'pad', label: '横と縦', x: ['shape', 'w', 75, 130, '横幅'], y: ['shape', 'h', 60, 140, '縦幅'] }, { t: 'pad', label: '位置', x: ['shape', 'x', -50, 50, '離す'], y: ['shape', 'y', -50, 50, '上へ'] },
    { t: 'head', label: '目頭と目尻' }, { t: 'pad', label: '目頭', x: ['shape', 'inX', -60, 60, '内へ'], y: ['shape', 'inY', -60, 60, '上へ'] }, { t: 'pad', label: '目尻', x: ['shape', 'outX', -60, 60, '外へ'], y: ['shape', 'outY', -60, 60, '上へ'] },
    { t: 'head', label: '上まぶたの丸み' }, S('shape', 'upIn', '目頭側', -60, 60, '低い', '高い'), S('shape', 'upMid', 'まん中', -60, 60, '低い', '高い'), S('shape', 'upOut', '目尻側', -60, 60, '低い', '高い'),
    { t: 'head', label: '下まぶたの丸み' }, S('shape', 'loIn', '目頭側', -60, 60, '浅い', '深い'), S('shape', 'loMid', 'まん中', -60, 60, '浅い', '深い'), S('shape', 'loOut', '目尻側', -60, 60, '浅い', '深い')] },
  { id: 'iris', label: '黒目', sub: '色・模様・大きさ', handles: 'iris', items: [
    { t: 'tiles', label: '描き方', opts: IRIS }, { t: 'colorset', label: '色', g: 'iris', keys: ['colA', 'colB'], sets: COLORS, names: ['上', '下'] },
    S('iris', 'size', '大きさ', 60, 140, '小さい', '大きい'), { t: 'pad', label: '横と縦', x: ['iris', 'w', 70, 130, '横幅'], y: ['iris', 'h', 70, 130, '縦幅'] }, { t: 'pad', label: '位置', x: ['iris', 'x', -60, 60, '外へ'], y: ['iris', 'y', -60, 60, '上へ'] },
    S('iris', 'pat', '模様の強さ', 0, 100, '弱い', '強い', { when: s => drawn(s) && ['rays', 'ring', 'gem'].includes(s.iris.pattern) }), S('iris', 'shadow', '上の影', 0, 100, 'なし', '濃い', { when: drawn }), S('iris', 'light', '下の明るさ', 0, 100, 'なし', '明るい', { when: drawn }),
    S('iris', 'rim', 'ふちの太さ', 0, 100, 'なし', '太い', { when: drawn }), { t: 'color', g: 'iris', k: 'rimColor', label: 'ふちの色', sets: LINES, when: drawn },
    { t: 'toggle', g: 'iris', k: 'guard', label: '黒目が目の端で欠けないようにする' }] },
  { id: 'pupil', label: '瞳孔', sub: '丸・ねこ・ハート', handles: 'iris', items: [toDraw,
    { t: 'tiles', label: '形', when: drawn, opts: PUPILS.map(([k, l]) => ({ label: l, set: { iris: { pupil: k } } })) }, S('iris', 'pupilSize', '大きさ', 10, 85, '小さい', '大きい', { when: drawn }), S('iris', 'pupilH', '縦の長さ', 60, 200, '平たい', '縦長', { when: drawn }),
    { t: 'color', g: 'iris', k: 'pupilColor', label: '色', sets: LINES, when: drawn }] },
  { id: 'hl', label: 'ハイライト', sub: '目の光の数と位置', handles: 'hl', items: [
    { t: 'toggle', g: 'iris', k: 'keepHl', label: 'もとの絵の光を残す', when: own }, { t: 'highlights', shapes: LIGHTS }] },
  { id: 'lash', label: 'まつ毛', sub: '太さ・はね・量', items: [
    { t: 'tiles', label: '型', opts: LASH }, S('lash', 'thick', '太さ', 40, 200, '細い', '太い'), { t: 'color', g: 'lash', k: 'color', label: '線の色', sets: LINES },
    S('lash', 'inner', '目頭側の細さ', 0, 100, '同じ太さ', '細い', { when: ld }), S('lash', 'outer', '目尻側の太さ', 0, 100, '同じ太さ', '太い', { when: ld }), { t: 'pad', label: '目尻のはね', x: ['lash', 'wing', 0, 100, '長さ'], y: ['lash', 'wingUp', -60, 100, '上へ'], when: ld },
    { t: 'head', label: '毛束を足す' }, S('lash', 'tufts', '本数', 0, 9, '0本', '9本', { step: 1 }), S('lash', 'tuftLen', '長さ', 0, 100, '短い', '長い', { when: s => s.lash.tufts > 0 }), S('lash', 'tuftLean', '傾き', -40, 100, 'まっすぐ', '外へ', { when: s => s.lash.tufts > 0 }), S('lash', 'tuftFrom', '生え始め', 5, 90, '目頭から', '目尻だけ', { when: s => s.lash.tufts > 0 })] },
  { id: 'lower', label: '下まぶた', sub: '線・下まつ毛・涙袋', items: [
    { t: 'tiles', label: '線', opts: [{ label: 'もとの絵', set: { lower: { type: 'own' } } }, { label: '描く', set: { lower: { type: 'draw' } } }, { label: 'なし', set: { lower: { type: 'none' } } }] }, S('lower', 'amount', '濃さ', 0, 100, '薄い', '濃い', { when: s => s.lower.type !== 'none' }),
    S('lower', 'thick', '太さ', 40, 220, '細い', '太い', { when: s => s.lower.type === 'draw' }), S('lower', 'from', '引き始め', 0, 85, '目頭から', '目尻だけ', { when: s => s.lower.type === 'draw' }),
    S('lower', 'tufts', '下まつ毛の本数', 0, 7, '0本', '7本', { step: 1 }), S('lower', 'tuftLen', '下まつ毛の長さ', 0, 100, '短い', '長い', { when: s => s.lower.tufts > 0 }), S('lower', 'bag', '涙袋', 0, 100, 'なし', 'はっきり')] },
  { id: 'crease', label: '二重', sub: '幅・太さ・長さ', items: [
    { t: 'tiles', label: '型', opts: [{ label: 'もとの絵', set: { crease: { type: 'own' } } }, { label: '元絵から', set: { crease: { type: 'auto' } } }, { label: '描く', set: { crease: { type: 'draw' } } }, { label: 'なし', set: { crease: { type: 'none' } } }] },
    S('crease', 'y', '幅', -50, 100, '狭い', '広い', { when: s => s.crease.type !== 'none' }), S('crease', 'amount', '濃さ', 0, 100, '薄い', '濃い', { when: s => s.crease.type !== 'none' }), S('crease', 'thick', '太さ', 40, 250, '細い', '太い', { when: s => s.crease.type === 'draw' }),
    S('crease', 'from', '始まり', 0, 60, '目頭から', 'まん中から', { when: s => s.crease.type === 'draw' }), S('crease', 'to', '終わり', 60, 115, '短い', '長い', { when: s => s.crease.type === 'draw' })] },
  { id: 'white', label: '白目', sub: '色と影', items: [
    { t: 'tiles', label: '型', opts: [{ label: 'もとの絵', set: { white: { type: 'own' } } }, { label: '元絵から', set: { white: { type: 'auto' } } }, { label: '塗る', set: { white: { type: 'paint' } } }] },
    { t: 'color', g: 'white', k: 'color', label: '色', when: s => s.white.type === 'paint', sets: [['白', '#ffffff'], ['あたたかい白', '#fff6ee'], ['青白', '#eef4ff'], ['うす桃', '#ffeaf0'], ['灰', '#d9d7de'], ['黒', '#1c1a22']] },
    S('white', 'shade', 'まぶたの影', 0, 100, 'なし', '濃い', { when: s => s.white.type === 'paint' }), { t: 'color', g: 'white', k: 'shadeColor', label: '影の色', when: s => s.white.type === 'paint', sets: [['うす紫', '#b7aec4'], ['灰', '#a9a9b2'], ['青', '#9fb2d6'], ['桃', '#dba9b4'], ['茶', '#c3a794']] }] },
  { id: 'close', label: '閉じ目', sub: 'まばたきの線', pose: '閉じる', items: [
    { t: 'tiles', label: '線の決め方', pose: '閉じる', opts: [{ label: 'もとのまま', set: { close: { type: 'own' } } }, { label: '元絵から', set: { close: { type: 'auto' } } }, { label: '自分で', set: { close: { type: 'set' } } }] },
    S('close', 'depth', '高さ', 5, 90, '上で閉じる', '下で閉じる', { when: s => s.close.type === 'set' }), S('close', 'arc', '反り', -60, 100, '上に反る', '下に反る', { when: s => s.close.type === 'set' })] },
];
const M = { cats: CATS, presets: PRESETS, highlight: HL, shapes: LIGHTS };
// まとまりごとの上書き。hl は一覧ごと入れ替える
M.patch = (side, set) => { const o = root.EM.clone(side); for (const g in set) { if (Array.isArray(set[g])) o[g] = root.EM.clone(set[g]); else Object.assign(o[g], set[g]); } return o; };
M.fromPreset = (id) => { const p = PRESETS.find(q => q.id === id); return M.patch(M.patch(root.EM.side(), { white: { type: 'auto' }, close: { type: 'set' } }), p ? p.set : {}); };
M.original = () => { const d = root.EM.design(); d.L.iris.guard = d.R.iris.guard = false; return d; };
root.MAKER = M; if (typeof module !== 'undefined' && module.exports) module.exports = M;
})(typeof window !== 'undefined' ? window : globalThis);
