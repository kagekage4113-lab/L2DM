// 試験: 眉の3つの動き(高さ・内側・曲がり)と、口の13の形が、全部の型とでたらめな値で壊れないかを数える
//   node parts.js <data.json>...
const C = require('./scene.js'), { EM, FACE } = C, MK = require('../designs.js');
const LINE = ['closed', 'smile', 'flat', 'frown', 'omega', 'chevron', 'smirk'];
// 左右に見て、絵のある列が途中で切れている数(眉がちぎれていないか)
function gaps(im, a, b, th) { let g = 0, on = true; for (let x = Math.max(0, a); x <= Math.min(im.w - 1, b); x++) { let m = 0; for (let y = 0; y < im.h; y++) m = Math.max(m, im.d[(y * im.w + x) * 4 + 3]); if (m > (th || .15)) on = true; else if (on) { g++; on = false; } } return g; }
const bad = im => { for (const v of im.d) if (!(v >= -1e-3 && v <= 1.002)) return 1; return 0; };
const area = im => { let n = 0; for (let i = 3; i < im.d.length; i += 4) n += im.d[i]; return n; };
const BROWQ = FACE.EXPR.map(e => e[1].brow).concat([[10, 0, 0], [-10, 0, 0], [0, 10, 0], [0, -10, 0], [0, 0, 5], [0, 0, -5]]);
function brow(B, p) {
  const o = EM.renderBrow(B, p), r = { 数値: bad(o.im), 空: 0, 切れ目が増えた: 0, 枠の外へ出た: 0, 動きで増えた切れ目: 0, 内外が逆: 0, 最大の傾き: 0 }, a = Math.min(...o.ends), b = Math.max(...o.ends), th = .15 * Math.min(1, p.amount / 100);
  if (area(o.im) < 4) r.空 = 1; if ((o.outer - o.inner) * o.dir <= 0) r.内外が逆 = 1;
  const g0 = gaps(B.im, Math.min(B.inner, B.outer), Math.max(B.inner, B.outer)), g1 = gaps(o.im, a, b, th); r.切れ目が増えた = Math.max(0, g1 - g0);
  // Unity の枠と同じ余白(上下16px)を付けて、動かした時に切れないか
  const q = EM.alphaBox(o.im, .02); if (!q) { r.空 = 1; return r; } const F = Object.assign({}, o, { h: q[3] - q[1] + 33 }); F.im = C.crop(o.im, 0, q[1] - 16, o.w, F.h);
  for (const m of BROWQ) { const v = FACE.drawBrow(F, m, 1), s = Math.max(...Array.from({ length: Math.max(1, b - a) }, (_, i) => Math.abs(FACE.browShift(F, a + i + 1, m) - FACE.browShift(F, a + i, m)))); r.最大の傾き = Math.max(r.最大の傾き, s); let e = 0; for (let x = 0; x < v.w; x++) e = Math.max(e, v.d[x * 4 + 3], v.d[((v.h - 1) * v.w + x) * 4 + 3]); if (e > .02) r.枠の外へ出た++; r.動きで増えた切れ目 = Math.max(r.動きで増えた切れ目, gaps({ w: v.w, h: v.h, d: v.d }, a, b, th) - g1); }
  return r;
}
function mouth(M, p) {
  const r = { 数値: 0, 空: 0, 枠の端: 0, 枠の大きさ違い: 0, うの形が変わった: 0, 閉じた口がちぎれた: 0, 顔から出た: 0 }, O = {}; let box = null;
  for (const k in M.info) { const o = O[k] = EM.renderMouth(M, p, k); r.数値 += bad(o.im); if (area(o.im) < 3) r.空++; if (o.touch) r.枠の端++; const b = [o.x, o.y, o.w, o.h].join(); if (box && box !== b) r.枠の大きさ違い++; box = b; if (LINE.includes(k)) { const q = EM.alphaBox(o.im, .15), q0 = EM.alphaBox(M.layers[k], .15); if (!q) r.空++; else r.閉じた口がちぎれた = Math.max(r.閉じた口がちぎれた, gaps(o.im, q[0], q[2]) - gaps(M.layers[k], q0[0], q0[2])); } }
  if (O.u) { const a = EM.alphaBox(M.layers.u, .3), z = Object.assign({}, p, { upper: 0, lower: 0 }), b = EM.alphaBox(EM.renderMouth(M, z, 'u').im, .3), s = p.size / 100; if (Math.abs((b[2] - b[0] + 1) - (a[2] - a[0] + 1) * s) > 2.1 || Math.abs((b[3] - b[1] + 1) - (a[3] - a[1] + 1) * s) > 2.1) r.うの形が変わった = 1; }
  return r;
}
module.exports = { brow, mouth };
if (require.main === module) {
  let seed = 11, n = 0, ng = 0; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647, max = {}, keep = (t, r) => { for (const k in r) max[t + k] = Math.max(max[t + k] || 0, +r[k].toFixed(3)); };
  const wild = (cats, base) => { const v = Object.assign(EM.side(), { mouth: EM.mouth(), color: EM.color() }); let q = v; for (const c of MK.cats.filter(c => cats.includes(c.id))) for (const i of c.items) { if (i.t === 'tiles') q = MK.patch(q, i.opts[Math.floor(rnd() * i.opts.length)].set); } for (const c of MK.cats.filter(c => cats.includes(c.id))) for (const i of c.items) { if (i.t === 'slider') q[i.g][i.k] = Math.round(i.min + (i.max - i.min) * rnd()); if (i.t === 'pad') for (const a of [i.x, i.y]) q[a[0]][a[1]] = Math.round(a[2] + (a[3] - a[2]) * rnd()); } return q[base]; };
  for (const f of process.argv.slice(2)) {
    const S = C.load(f), B = [...MK.brows.map(b => [b.label, Object.assign(EM.side().brow, b.set.brow)]), ...Array.from({ length: 14 }, (_, i) => ['でたらめ' + i, wild(['brow', 'browcol'], 'brow')])], M = [...MK.mouths.map(m => [m.label, Object.assign(EM.mouth(), m.set.mouth)]), ...Array.from({ length: 8 }, (_, i) => ['でたらめ' + i, wild(['mouth', 'lip', 'fang'], 'mouth')])];
    for (const s in S.brows) for (const [t, p] of B) { const r = brow(S.brows[s], p); n++; keep('眉 ', r); if (r.数値 || r.空 || r.切れ目が増えた || r.枠の外へ出た || r.動きで増えた切れ目 || r.内外が逆) { ng++; console.log(S.d.name, '眉', s, t, JSON.stringify(r)); } }
    if (S.mouth) for (const [t, p] of M) { const r = mouth(S.mouth, p); n++; keep('口 ', r); if (Object.values(r).some(Boolean)) { ng++; console.log(S.d.name, '口', t, JSON.stringify(r)); } }
  }
  console.log(n + '通り', '気になる物', ng, JSON.stringify(max));
}
