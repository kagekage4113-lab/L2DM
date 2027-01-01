// @ts-check
// LD のカメラの画面。顔を読んで Unity(LDCameraLink)へ数字だけを送り、Unity の動き・表情・録画を選ぶ。
// 顔と体を読む所は web/(live2d-add-motion-sample-web-ui、MIT License、web/LICENSE)をそのまま使う。
import { FacePose } from "./web/tracking.js";
import { BodyPose } from "./web/body-tracking.js";
import { CameraCapture } from "./web/camera.js";
import { BodyCapture } from "./web/body-camera.js";
import { startBackgroundClock } from "./web/background-clock.js";
import { startFakeFace } from "./web/fake-face.js";
import { LDMap, LABELS, FULL } from "./ld-map.js";
import { ArmGuard } from "./ld-arms.js";

/** @param {string} id @returns {any} */
const $ = (id) => document.getElementById(id);
const KEY = "ld-camera";
const settings = { gain: 1, smooth: 0.35, shut: 0.5, mirror: true, body: true, armHold: true, device: "", ...JSON.parse(localStorage.getItem(KEY) || "{}") };
const save = () => localStorage.setItem(KEY, JSON.stringify(settings));

// ---------------------------------------------------------------- 顔を読む
const face = new FacePose(), body = new BodyPose(), map = new LDMap(), arms = new ArmGuard();
/** @type {(() => void) | null} */ let fakeStop = null;
let mode = "off"; // off | camera | fake
/** @type {number[] | null} */ let still = null;
let firstSeen = 0, centered = false, lastTick = performance.now(), values = null, tracking = false;

const camera = new CameraCapture($("video"), (result, now) => face.update(result, now), (state) => {
  if (state === "stopped") return; // 始める前にも、エラーの前にも来る。止めた時の表示は setMode がする
  say({ starting: "カメラと、顔を読む部品を用意しています。", running: "顔を探しています。カメラの正面を向いてください。",
    cameraBlocked: "カメラを使う許可がありません。ブラウザのアドレスの左にある印から、カメラを「許可」にしてください。",
    cameraUnavailable: "カメラが見つからないか、ほかのソフトが使っています。", modelError: "顔を読む部品を始められませんでした。Chrome か Edge の新しい版で開いてください。" }[state] || "");
  if (state === "running") { void devices(); if (settings.body) bodyCamera.start(); }
  if (["cameraBlocked", "cameraUnavailable", "modelError"].includes(state)) setMode("off", true);
});
const bodyCamera = new BodyCapture($("video"), (result, now, aspect) => { body.update(result, now, aspect); arms.update(result, now, aspect); }, () => {});

/** @param {string} text */
function say(text) { if ($("say").textContent !== text) $("say").textContent = text; }

/** @param {string} next @param {boolean} [keep] 今の説明を残す */
function setMode(next, keep) {
  const was = mode; mode = next;
  if (was === "camera" && next !== "camera") { bodyCamera.stop(); camera.stop(); }
  if (was === "fake" && fakeStop) { fakeStop(); fakeStop = null; }
  if (was !== next) { face.reset(); body.reset(); arms.reset(); firstSeen = 0; still = null; centered = false; }
  $("video").hidden = next !== "camera";
  $("start").textContent = next === "camera" ? "カメラを止める" : "カメラを使う";
  $("fake").textContent = next === "fake" ? "試すのをやめる" : "カメラなしで試す";
  if (next === "off" && !keep) say("止めています。");
  if (next === "fake") { say("作り物の顔で動かしています。首・まばたき・口が動けば、つながっています。"); centered = true; fakeStop = startFakeFace((r, now) => face.update(r, now)); }
  if (next === "camera") void camera.start(settings.device);
}
$("start").onclick = () => setMode(mode === "camera" ? "off" : "camera");
$("fake").onclick = () => setMode(mode === "fake" ? "off" : "fake");
$("center").onclick = () => { const now = performance.now(); if (face.calibrate(now)) { body.calibrate(now); arms.calibrate(now); centered = true; say("今の顔を正面にしました。"); } };

async function devices() {
  const list = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput"), box = $("device");
  box.replaceChildren(...list.map((d, i) => new Option(d.label || `カメラ ${i + 1}`, d.deviceId, false, d.deviceId === settings.device))); box.hidden = list.length < 2;
}
$("device").onchange = () => { settings.device = $("device").value; save(); if (mode === "camera") void camera.start(settings.device); };

for (const [id, key] of [["gain", "gain"], ["smooth", "smooth"]]) { $(id).value = settings[key]; $(id).oninput = () => { settings[key] = Number($(id).value); save(); }; }
$("shut").value = 1.1 - settings.shut; $("shut").oninput = () => { settings.shut = 1.1 - Number($("shut").value); save(); }; // 右へ動かすほど、少しのまばたきで閉じる
$("mirror").checked = settings.mirror; $("mirror").onchange = () => { settings.mirror = $("mirror").checked; $("video").classList.toggle("mirror", settings.mirror); save(); };
$("video").classList.toggle("mirror", settings.mirror);
$("body").checked = settings.body; $("body").onchange = () => { settings.body = $("body").checked; save(); if (mode === "camera") settings.body ? bodyCamera.start() : (bodyCamera.stop(), body.reset(), arms.reset()); };
$("arms").checked = settings.armHold; $("arms").onchange = () => { settings.armHold = $("arms").checked; save(); };

// ---------------------------------------------------------------- 毎コマ: 数字を作って送る(画面が隠れていても続ける)
startBackgroundClock((now) => {
  const dt = Math.min(0.25, (now - lastTick) / 1000); lastTick = now;
  const o = { mirror: settings.mirror, sensitivity: settings.gain, smoothing: settings.smooth };
  if (mode !== "off") {
    const f = face.sample(now, dt, o), b = settings.body ? body.sample(now, dt, o) : null;
    if (f.tracking !== tracking) { tracking = f.tracking; $("center").disabled = !tracking; if (mode === "camera") say(tracking ? (centered ? "顔に合わせて動かしています。" : "正面を向いて少し止まってください。そこを正面にします。") : "顔が見えません。カメラの正面を向いてください。"); }
    if (tracking && !centered && face.face) {
      // 正面らしい向きのまま、1.2秒動かなかった時に登録する。傾けたまま登録すると、ずっと傾いてしまう。それまでは、カメラから見た向きのまま動かす
      const { yaw, pitch, roll } = face.face; if (!still || Math.max(Math.abs(yaw - still[0]), Math.abs(pitch - still[1]), Math.abs(roll - still[2])) > 4 || Math.abs(yaw) > 15 || Math.abs(roll) > 10) { still = [yaw, pitch, roll]; firstSeen = now; }
      if (now - firstSeen > 1200 && face.calibrate(now)) { arms.calibrate(now); centered = true; say("今の顔を正面にしました。ずれたら「今の顔を正面にする」を押してください。"); }
    }
    values = map.values(face, f.params, b, dt, { mirror: settings.mirror, shut: settings.shut, body: settings.body, arms: settings.armHold ? arms : null, now });
  } else if (tracking) { tracking = false; $("center").disabled = true; }
  void send(now);
  if (now - lastDraw > 100) { lastDraw = now; draw(now); }
});
let lastDraw = 0;

// ---------------------------------------------------------------- Unity とのやりとり
let busy = false, connected = false, seen = -1, lastSend = 0, wasLive = false, state = null, recAt = 0;
/** @param {string} path @param {unknown} data */
const post = (path, data) => fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data), signal: AbortSignal.timeout(2000) }).then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); });

/** @param {number} now */
async function send(now) {
  const live = mode !== "off" && tracking && !!values;
  if (busy || (!live && !wasLive && now - lastSend < (connected ? 300 : 1000))) return; // 動いていない間は、つながりを確かめるだけ
  busy = true; lastSend = now; wasLive = live;
  try {
    const r = await post("live", { v: 1, w: live ? 1 : 0, p: values || new Array(14).fill(0) }); connected = true;
    if (r.s !== seen) { const s = await (await fetch("state", { cache: "no-store" })).json(); seen = r.s; if (s.id !== undefined) { state = s; render(); } }
  } catch { connected = false; seen = -1; }
  busy = false;
}
/** @param {Record<string, unknown>} c */
const command = (c) => post("cmd", c).catch(() => { connected = false; });

// ---------------------------------------------------------------- 画面
const bars = LABELS.map((label, i) => {
  if (!label) return null; const row = document.createElement("div"); row.className = "bar"; const a = document.createElement("span"); a.textContent = label; const t = document.createElement("i"), f = document.createElement("b"), n = document.createElement("span"); t.append(f); row.append(a, t, n); $("bars").append(row);
  return { f, n, both: ![6, 7, 10, 13].includes(i), full: FULL[i] };
});
/** @param {number} now */
function draw(now) {
  const link = $("link"), text = connected ? (tracking ? "Unity とつながっています。動かしています" : "Unity とつながっています") : "Unity が再生されていません。Unity で再生すると、自動でつながります";
  if (link.textContent !== text) link.textContent = text; link.className = connected ? "" : "bad";
  const rec = connected && state?.recording; $("rec").disabled = !connected || (!rec && !tracking); if (rec) $("recsay").textContent = `録画中 ${((now - recAt) / 1000).toFixed(1)} 秒`;
  if (values && $("bars").parentElement.open) bars.forEach((b, i) => { if (!b) return; const v = Math.max(b.both ? -1 : 0, Math.min(1, values[i] / b.full)); b.f.style.left = b.both ? `${50 + Math.min(0, v) * 50}%` : "0"; b.f.style.width = `${Math.abs(v) * (b.both ? 50 : 100)}%`; b.n.textContent = values[i].toFixed(b.full > 1 ? 0 : 2).replace(/^-(0(\.0+)?)$/, "$1"); });
}
/** @param {string} text @param {() => void} click @param {boolean} [on] */
function button(text, click, on) { const b = document.createElement("button"); b.textContent = text; b.onclick = click; if (on !== undefined) b.setAttribute("aria-pressed", String(on)); return b; }

let wasRec = false;
function render() {
  const s = state; $("who").textContent = s.character ? `— ${s.character}` : ""; $("limits").textContent = s.status || "";
  if (s.recording && !wasRec) recAt = performance.now(); if (!s.recording) $("recsay").textContent = s.message || "カメラを使っている間の動きを、60秒まで録れます。"; wasRec = !!s.recording;
  $("rec").textContent = s.recording ? "止めて残す" : "録画する"; $("cancel").hidden = !s.recording;
  $("poses").replaceChildren(...(s.poses?.length ? [button("ふだん", () => command({ cmd: "stopPose" }), !s.pose), ...s.poses.map((p) => button(p, () => command({ cmd: "play", name: p }), s.pose === p))] : [note("このキャラの場面には全身リグが無いので、姿勢とダンスは選べません。")]));
  const ms = s.motions || []; $("motions").replaceChildren(...(ms.length ? ms.map((m) => { const on = s.motion === m.name, b = button(m.name + (m.loop ? "(くり返す)" : ""), () => command(on ? { cmd: "stopMotion" } : { cmd: "play", name: m.name, value: Number($("msize").value) }), on); b.title = m.about; return b; }) : [note("StreamingAssets/LDMotions に動きのファイルを置くと、ここに出ます。")]));
  $("badmotions").textContent = (s.badMotions || []).length ? `使えないファイル: ${s.badMotions.join(" / ")}` : "";
  $("faces").replaceChildren(button("選ばない", () => command({ cmd: "expression", name: "" }), !s.expression), ...(s.expressions || []).map((e) => button(e, () => command({ cmd: "expression", name: e, value: Number($("power").value) }), s.expression === e)));
  if (!$("takes").contains(document.activeElement) || document.activeElement?.tagName !== "INPUT") $("takes").replaceChildren(...(s.recordings || []).map(take));
}
/** @param {string} t */
function note(t) { const p = document.createElement("p"); p.className = "note"; p.textContent = t; return p; }
/** @param {any} r */
function take(r) {
  const d = document.createElement("div"), row = document.createElement("div"), name = document.createElement("span"); d.className = "take"; row.className = "row"; name.className = "name"; name.textContent = `${r.name}(${r.length.toFixed(1)}秒${r.loop ? "・くり返し" : ""})`;
  const on = state.playing === r.name; row.append(name, button(on ? "止める" : "再生", () => command(on ? { cmd: "stopRecorded" } : { cmd: "play", name: r.name }), on));
  const more = document.createElement("details"), sum = document.createElement("summary"), e = document.createElement("div"); sum.textContent = "直す"; e.className = "row";
  /** @param {string} label @param {number} v @param {number} step */
  const num = (label, v, step) => { const l = document.createElement("label"), i = document.createElement("input"); i.type = "number"; i.step = String(step); i.min = "0"; i.value = String(Math.round(v * 100) / 100); l.append(label + " ", i); e.append(l); return i; };
  const all = () => ({ name: r.name, from: Number(from.value), to: Math.min(Number(to.value), r.duration), speed: Number(speed.value), smooth: Number(smooth.value), loop: loop.checked });
  const from = num("始め(秒)", r.from, 0.1), to = num("終わり(秒)", r.to, 0.1), speed = num("速さ", r.speed, 0.1), l = document.createElement("label"), loop = document.createElement("input"); loop.type = "checkbox"; loop.checked = r.loop; l.append(loop, " くり返す"); e.append(l);
  const soft = document.createElement("label"), smooth = document.createElement("input"); smooth.type = "range"; smooth.min = "0"; smooth.max = "1"; smooth.step = "0.05"; smooth.value = String(r.smooth || 0); smooth.style.width = "110px"; soft.append("なめらかさ ", smooth); e.append(soft);
  e.append(button("試す", () => void command({ cmd: "try", ...all() })), button("元の長さと速さに戻す", () => { from.value = "0"; to.value = String(Math.round(r.duration * 100) / 100); speed.value = "1"; smooth.value = "0"; }));
  e.append(button("直して残す", () => { (/** @type {HTMLElement} */ (document.activeElement))?.blur(); void command({ cmd: "edit", ...all() }); }));
  let sure = false; const out = button("一覧から外す", () => { if (!sure) { sure = true; out.textContent = "本当に外す"; setTimeout(() => { sure = false; out.textContent = "一覧から外す"; }, 4000); return; } void command({ cmd: "remove", name: r.name }); }); e.append(out);
  more.append(sum, e); d.append(row, more); return d;
}
$("rec").onclick = () => command(state?.recording ? { cmd: "recordStop", name: $("name").value, loop: $("loop").checked } : { cmd: "recordStart" });
$("cancel").onclick = () => command({ cmd: "recordCancel" });
$("power").onchange = () => { if (state?.expression) void command({ cmd: "expression", name: state.expression, value: Number($("power").value) }); };

const q = new URLSearchParams(location.search); if (q.has("fake")) setMode("fake"); else if (q.has("camera")) setMode("camera"); // 確かめ用
