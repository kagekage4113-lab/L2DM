// 試験: 全プリセット(と、でたらめな値)で、まばたき・視線・形が壊れないかを数える
//   node all.js <data.json>...   (data.json は python eyemaker.py data <キャラ> <出力.json>)
const C = require('./scene.js'), { EM, FACE } = C, MK = require('../designs.js');
const vis = (e, st, only) => { const q = FACE.draw(e, st, 1, { only }), a = new Float32Array(e.w * e.h); for (let i = 0; i < a.length; i++) a[i] = q.d[i * 4 + 3]; return a; };
const S0 = (lid, gx) => ({ lid, smile: 0, raise: 0, gx, gy: 0, iris: 1, squeeze: 0, calm: 0 });
function measure(p) {
  const r = { 正面の欠け: 0, 上へはみ出し: 0, 閉じて残る: 0, 端で縦に切れる: 0, 枠の端: 0, 数値: 0, 範囲0: 0 };
  for (const s of ['L', 'R']) { const e = p[s]; r.正面の欠け = Math.max(r.正面の欠け, EM.irisLoss(e)); r.枠の端 += e.touch.length; if (e.gazeMax - e.gazeMin < 2) r.範囲0++;
    for (const k in e.layers) for (const v of e.layers[k].d) if (!(v >= -1e-3 && v <= 1.001)) { r.数値++; break; } for (const v of [e.up, e.lo, e.closed || []]) for (const t of v) if (!isFinite(t)) { r.数値++; break; }
    for (const lid of [0, .25, .5, .75, 1]) for (const g of [e.gazeMin, 0, e.gazeMax]) { const w = vis(e, S0(lid, g), 'white'), i = vis(e, S0(lid, g), 'iris'), cv = FACE.curve(e, lid, 0, 0); let up = 0, left = 0; for (let y = 0; y < e.h; y++) for (let x = 0; x < e.w; x++) { const v = Math.max(w[y * e.w + x], i[y * e.w + x]); if (v < .1) continue; if (y + 1 < cv[x * 4] - .6) up++; if (lid === 1) left++; } r.上へはみ出し = Math.max(r.上へはみ出し, up); r.閉じて残る = Math.max(r.閉じて残る, left); }
    const I = e.layers.iris, W = e.layers.white, cut = g => { let c = 0; for (let y = 0; y < e.h; y++) for (let x = 0; x < e.w; x++) { const X = x + g; if (I.d[(y * e.w + x) * 4 + 3] < .5 || X < 0 || X >= e.w || y <= e.up[X] || y >= e.lo[X]) continue; if (X < e.xa || X > e.xb || W.d[(y * e.w + X) * 4 + 3] < .5) c++; } return c; }; r.端で縦に切れる = Math.max(r.端で縦に切れる, cut(e.gazeMin), cut(e.gazeMax)); }
  return r;
}
module.exports = { measure };
if (require.main === module) { let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647; let bad = 0, n = 0; const max = {};
  for (const f of process.argv.slice(2)) { const S = C.load(f), list = MK.presets.map(p => [p.label, MK.fromPreset(p.id)]);
    for (let k = 0; k < 12; k++) { const q = EM.side(); for (const c of MK.cats) for (const i of c.items) { if (i.t === 'slider') q[i.g][i.k] = Math.round(i.min + (i.max - i.min) * rnd()); if (i.t === 'pad') for (const a of [i.x, i.y]) q[a[0]][a[1]] = Math.round(a[2] + (a[3] - a[2]) * rnd()); if (i.t === 'tiles') { const o = i.opts[Math.floor(rnd() * i.opts.length)]; Object.assign(q, MK.patch(q, o.set)); } } list.push(['でたらめ' + k, q]); }
    for (const [name, q] of list) { const d = EM.design(); d.L = q; d.R = EM.clone(q); const r = measure(C.make(S, d)); n++; const wild = name.startsWith('でた'); if (process.env.V) console.log(name, r.正面の欠け.toFixed(3), JSON.stringify([q.iris.y, q.iris.size, q.shape.loMid, q.shape.h])); for (const k in r) { const K = (wild ? '乱 ' : '型 ') + k; max[K] = Math.max(max[K] || 0, r[k]); } const ng = r.上へはみ出し || r.閉じて残る || r.数値 || r.端で縦に切れる > 14 || (!wild && (r.正面の欠け > .03 || r.枠の端 || r.範囲0)); if (ng) { bad++; console.log(S.d.name, name, JSON.stringify(r)); } } }
  console.log(n + '通り', '気になる物', bad, JSON.stringify(max)); }
