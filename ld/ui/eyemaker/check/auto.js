// 試験: おまかせで、元絵との一致率がどう変わるか。node auto.js <data.json> [絵の出力.png]
const C = require('./scene.js'), { EM, FACE, FIT } = C, MK = require('../designs.js'), { measure } = require('./all.js');
(async () => { const S = C.load(process.argv[2]), N = FACE.EXPR[0][1], b = C.eyesBox(S, -14), rate = p => ['L', 'R'].map(s => FIT.score(FIT.center(p[s]), S.target[s]).rate), a = C.make(S, MK.original()), t = Date.now(), d = await FIT.auto(S.bases, S.target), p = C.make(S, d), x = rate(a), y = rate(p), f = v => v.map(q => (q * 100).toFixed(1)).join(' / ');
  console.log(S.d.name.padEnd(12), '前', f(x), '後', f(y), '白目', d.L.white.type, d.R.white.type, ((Date.now() - t) / 1000).toFixed(1) + '秒', JSON.stringify(measure(p)));
  if (process.argv[3]) { const u = S.under, o = S.over, w = S.brow; S.under = S.ref; S.over = S.brow = null; const r = C.render(S, null, N, 2, b); S.under = u; S.over = o; S.brow = w; C.sheet([r, C.render(S, a, N, 2, b), C.render(S, p, N, 2, b)], 3, process.argv[3]); } })();
