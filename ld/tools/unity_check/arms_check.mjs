// camera_check.sh 用: 手を上げた時に体まで傾かないか(ld-arms.js)。作り物の肩・ひじ・手首・腰を、本物と同じ部品(body-tracking.js・ld-map.js)に通す。  node arms_check.mjs
const at = new URL('../../../unity_test/Assets/StreamingAssets/LDCamera/', import.meta.url), { BodyPose } = await import(at + 'web/body-tracking.js'), { LDMap } = await import(at + 'ld-map.js'), { ArmGuard } = await import(at + 'ld-arms.js');
let bad = 0; const ok = (what, pass, more = '') => { console.log(`   ${what}: ${more}  ${pass ? '合格' : '不合格'}`); if (!pass) bad = 1; };
// 体の傾き tilt(度)と、左手を上げた角度 raise(度。肩も一緒に上がる)。画面の座標(0〜1、横長 4:3)
function body(tilt, raise, hide) {
  const rad = (d) => d * Math.PI / 180, p = Array.from({ length: 33 }, () => ({ x: 0, y: 0, z: 0, visibility: 1, presence: 1 })), up = raise / 110 * 0.035;
  const put = (i, x, y) => { const c = Math.cos(rad(tilt)), s = Math.sin(rad(tilt)); p[i] = { x: x * c - y * s, y: x * s + y * c, z: 0, visibility: 1, presence: 1 }; };
  put(11, .2, -.45 - up); put(12, -.2, -.45); put(23, .14, 0); put(24, -.14, 0);
  const arm = (sh, el, wr, sx, sy, a, b) => { const ex = sx + .25 * Math.sin(rad(a)), ey = sy + .25 * Math.cos(rad(a)); put(el, ex, ey); put(wr, ex + .22 * Math.sin(rad(a + b)), ey + .22 * Math.cos(rad(a + b))); };
  arm(11, 13, 15, .2, -.45 - up, 12 + raise, 10 + raise * .5); arm(12, 14, 16, -.2, -.45, -12, -10);
  const image = p.map((q) => ({ ...q, x: .5 + q.x * .8, y: .65 + q.y * .8 * 4 / 3 })); if (hide) for (const i of [13, 15]) image[i].visibility = .1; return { worldLandmarks: [p], landmarks: [image] };
}
function run(guard, shape) {
  const pose = new BodyPose(), map = new LDMap(), arms = guard ? new ArmGuard() : null, face = { face: null, neutral: null }, flat = { angleX: 0, angleY: 0, angleZ: 0, gazeX: 0, gazeY: 0, mouthOpen: 0, mouthForm: 0, browY: 0, eyeSmile: 0 }, out = [];
  for (let i = 0, now = 1000; i < 60 * 6; i++, now += 1000 / 60) { if (i % 6 === 0) { const r = body(...shape(i / 60)); pose.update(r, now, 4 / 3); arms?.update(r, now, 4 / 3); } out.push(map.values(face, flat, pose.sample(now, 1 / 60, { mirror: true, sensitivity: 1, smoothing: .35 }), 1 / 60, { mirror: true, shut: .5, body: true, arms, now })[5]); } return out;
}
const go = (t) => Math.max(0, Math.min(1, (t - 2) / .5)) - Math.max(0, Math.min(1, (t - 4) / .5)), most = (v) => Math.max(...v.map(Math.abs)), f = (x) => x.toFixed(1);
const wave = (t) => [0, 110 * go(t)], lean = (t) => [8 * go(t), 0], a = most(run(false, wave)), b = most(run(true, wave)), c = most(run(false, lean)), d = most(run(true, lean)), e = run(true, wave);
ok('手を上げても、体は傾かない', a > 3 && b < a * .4, `止めない時 ${f(a)}度 → 止めた時 ${f(b)}度`);
ok('体ごと傾けた時は、今までどおり傾く', Math.abs(c - d) < .6 && d > 4, `止めない時 ${f(c)}度、止めた時 ${f(d)}度`);
ok('手を下ろすと、元へ戻る', Math.abs(e.at(-1)) < .5, `${f(Math.abs(e.at(-1)))}度`);
const old = (() => { const pose = new BodyPose(), out = []; for (let i = 0, now = 1000; i < 360; i++, now += 1000 / 60) { if (i % 6 === 0) pose.update(body(...wave(i / 60)), now, 4 / 3); const s = pose.sample(now, 1 / 60, { mirror: true, sensitivity: 1, smoothing: .35 }); out.push(Math.round(-s.params.bodyAngleZ * s.weight * 1000) / 1000); } return out; })(), off = run(false, wave);
ok('切ると、今までの式と同じ', off.every((x, i) => x === old[i] || Math.abs(x) + Math.abs(old[i]) === 0), `360 コマの差 最大 ${Math.max(...off.map((x, i) => Math.abs(x - old[i])))}`);
process.exit(bad);
