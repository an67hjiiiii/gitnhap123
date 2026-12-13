import test from 'node:test';
import assert from 'node:assert/strict';
import { durationVi } from '../src/studio/utils/time.ts';

test('thời lượng: 60 giây thành 1 phút, 61 giây thành 1 phút 1 giây', () => {
  assert.equal(durationVi(0), '0 giây');
  assert.equal(durationVi(12_340), '12,3 giây');
  assert.equal(durationVi(59_000), '59 giây');
  assert.equal(durationVi(60_000), '1 phút');
  assert.equal(durationVi(61_000), '1 phút 1 giây');
  assert.equal(durationVi(59_960), '1 phút');
  assert.equal(durationVi(125_400), '2 phút 5 giây');
  assert.equal(durationVi(3_600_000), '1 giờ');
});
