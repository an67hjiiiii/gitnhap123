import test from 'node:test';
import assert from 'node:assert/strict';
import { burst } from '../src/studio/services/live.ts';

test('thay đổi dồn dập: báo ngay lần đầu, phần sau gộp thành một lần', async () => {
  let n = 0;
  const hit = burst(() => { n++; }, 20);
  hit(); hit(); hit();
  assert.equal(n, 1);
  await new Promise(r => setTimeout(r, 35));
  assert.equal(n, 2);
  await new Promise(r => setTimeout(r, 35));
  assert.equal(n, 2);
  hit();
  assert.equal(n, 3);
});
