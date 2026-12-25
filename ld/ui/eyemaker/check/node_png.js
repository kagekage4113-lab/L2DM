// 試験用: node で PNG を読み書きする(外の部品を使わない)
const zlib = require('zlib'), fs = require('fs');
function decode(buf) {
  let p = 8, w, h, bd, ct, id = []; while (p < buf.length) { const n = buf.readUInt32BE(p), t = buf.toString('latin1', p + 4, p + 8), d = buf.subarray(p + 8, p + 8 + n); if (t === 'IHDR') { w = d.readUInt32BE(0); h = d.readUInt32BE(4); bd = d[8]; ct = d[9]; if (d[12]) throw new Error('interlace'); } if (t === 'IDAT') id.push(d); p += 12 + n; }
  if (bd !== 8 || (ct !== 6 && ct !== 2)) throw new Error('RGBA/RGB 8bit だけ'); const bp = ct === 6 ? 4 : 3, r = zlib.inflateSync(Buffer.concat(id)), st = w * bp, o = new Uint8Array(st * h);
  for (let y = 0; y < h; y++) { const f = r[y * (st + 1)]; for (let x = 0; x < st; x++) { const v = r[y * (st + 1) + 1 + x], a = x >= bp ? o[y * st + x - bp] : 0, b = y ? o[(y - 1) * st + x] : 0, c = x >= bp && y ? o[(y - 1) * st + x - bp] : 0; let q = 0; if (f === 1) q = a; else if (f === 2) q = b; else if (f === 3) q = (a + b) >> 1; else if (f === 4) { const e = a + b - c, A = Math.abs(e - a), B = Math.abs(e - b), C = Math.abs(e - c); q = A <= B && A <= C ? a : B <= C ? b : c; } o[y * st + x] = v + q; } }
  if (bp === 4) return { w, h, u: o }; const u = new Uint8Array(w * h * 4); for (let i = 0; i < w * h; i++) { u[i * 4] = o[i * 3]; u[i * 4 + 1] = o[i * 3 + 1]; u[i * 4 + 2] = o[i * 3 + 2]; u[i * 4 + 3] = 255; } return { w, h, u };
}
const T = (() => { const t = []; for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
const crc = b => { let c = 0xffffffff; for (const v of b) c = T[(c ^ v) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
function encode(w, h, u) {
  const raw = Buffer.alloc((w * 4 + 1) * h); for (let y = 0; y < h; y++) Buffer.from(u.buffer, u.byteOffset + y * w * 4, w * 4).copy(raw, y * (w * 4 + 1) + 1);
  const ch = (t, d) => { const o = Buffer.alloc(12 + d.length); o.writeUInt32BE(d.length, 0); o.write(t, 4, 'latin1'); d.copy(o, 8); o.writeUInt32BE(crc(o.subarray(4, 8 + d.length)), 8 + d.length); return o; }, hd = Buffer.alloc(13); hd.writeUInt32BE(w, 0); hd.writeUInt32BE(h, 4); hd[8] = 8; hd[9] = 6;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), ch('IHDR', hd), ch('IDAT', zlib.deflateSync(raw)), ch('IEND', Buffer.alloc(0))]);
}
const fromUrl = s => decode(Buffer.from(s.split(',')[1], 'base64')), toUrl = (w, h, u) => 'data:image/png;base64,' + encode(w, h, u).toString('base64');
module.exports = { decode, encode, fromUrl, toUrl, write: (f, w, h, u) => fs.writeFileSync(f, encode(w, h, u)) };
