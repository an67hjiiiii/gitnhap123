import test from 'node:test';
import assert from 'node:assert/strict';
import { FrameStrip, quadMatrix } from '../src/studio/components/landing/frames.ts';

test('matrix3d đưa bốn góc mặt LED đúng vào bốn góc kính trong ảnh', () => {
  const q = [[120, 80], [900, 60], [880, 560], [140, 600]];
  const m = quadMatrix(352, 224, q).match(/-?[\d.e-]+/g).slice(1).map(Number);
  [[0, 0], [352, 0], [352, 224], [0, 224]].forEach(([x, y], i) => {
    const w = m[3] * x + m[7] * y + m[15];
    assert.ok(Math.abs((m[0] * x + m[4] * y + m[12]) / w - q[i][0]) < 0.5);
    assert.ok(Math.abs((m[1] * x + m[5] * y + m[13]) / w - q[i][1]) < 0.5);
  });
});

test('chỉ giữ ít khung đã giải mã, khung lỗi dùng khung gần nhất', async () => {
  let open = 0, peak = 0;
  globalThis.fetch = async u => ({ ok: !u.endsWith('/5'), blob: async () => u });
  globalThis.createImageBitmap = async b => { open++; peak = Math.max(peak, open); return { id: Number(b.split('/').pop()), close: () => { open--; } }; };
  const s = new FrameStrip(i => `x/${i}`, 40, 3);
  await s.loadAll();
  assert.equal(s.loaded, 39);
  for (let i = 0; i < 40; i++) { s.get(i); await new Promise(r => setTimeout(r, 1)); }
  assert.ok(peak <= 12, `giải mã cùng lúc ${peak}`);
  assert.equal(s.get(39).id, 39);
  s.get(5); await new Promise(r => setTimeout(r, 1));
  assert.ok([4, 6].includes(s.get(5).id));
  s.destroy(); assert.equal(open, 0);
});

test('CSS landing không đặt kiểu lên lớp của Studio (CSS đã nạp ở lại khi chuyển trang)', async () => {
  const { readFileSync, readdirSync, statSync } = await import('node:fs');
  const root = new URL('../src/studio/', import.meta.url);
  const tsx = d => readdirSync(d).flatMap(f => { const p = new URL(f, d); return statSync(p).isDirectory() ? (f === 'landing' ? [] : tsx(new URL(f + '/', d))) : f.endsWith('.tsx') && !/^Landing/.test(f) ? [readFileSync(p, 'utf8')] : []; });
  const used = new Set(tsx(root).flatMap(s => [...s.matchAll(/className=(?:"([^"]*)"|\{([^}]*)\})/g)].flatMap(m => (m[1] ?? m[2]).match(/[\w-]+/g) ?? [])));
  for (const f of ['landing-story.css', 'landing-hero.css', 'landing-pages.css', 'landing-calm.css', 'landing-new.css']) {
    let css; try { css = readFileSync(new URL('styles/' + f, root), 'utf8'); } catch { continue; }
    css = css.replace(/\/\*[\s\S]*?\*\//g, '').replace(/url\([^)]*\)/g, '');
    // Chỉ xét lớp đứng đầu bộ chọn: đó là lớp nếu trùng sẽ chạm vào Studio.
    const own = [...css.matchAll(/(?:^|[},])\s*\.([a-zA-Z][\w-]*)/g)].map(m => m[1]);
    assert.deepEqual([...new Set(own)].filter(c => (used.has(c) || c.startsWith('is-')) && c !== 'lp'), [], f);
  }
});
