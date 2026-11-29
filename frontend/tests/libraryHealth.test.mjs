import test from 'node:test';
import assert from 'node:assert/strict';
import { libraryHealth } from '../src/studio/utils/libraryHealth.ts';

const doc = (id, o = {}) => ({ id, name: `${id}.pdf`, failed: false, typed: true, ...o });
const q = (docs, duplicates = []) => ({ docs: docs.map(([source_id, ...issues]) => ({ source_id, source_name: source_id, issues })), duplicates });
const short = { level: 'low', code: 'too_short', message: 'ngắn' };
const bad = { level: 'high', code: 'encoding', message: 'lỗi chữ' };
const low = { level: 'medium', code: 'low_text', message: 'ít chữ' };

test('tài liệu của không gian khác không được tính', () => {
  const h = libraryHealth(q([['a'], ['ngoai', bad]], [{ a: 'a', b: 'n', a_id: 'a', b_id: 'ngoai', score: 1 }]), [doc('a')]);
  assert.deepEqual([h.attention, h.rows.length, h.duplicates.length], [0, 0, 0]);
});

test('tài liệu ngắn đọc được chỉ là ghi chú', () => {
  const h = libraryHealth(q([['a', short], ['b', short]]), [doc('a'), doc('b')]);
  assert.deepEqual([h.attention, h.short], [0, 2]);
});

test('một tài liệu nhiều vấn đề chỉ đếm một lần', () => {
  const h = libraryHealth(q([['a', bad, low]]), [doc('a', { typed: false })]);
  assert.equal(h.attention, 1);
  assert.equal(h.rows[0].reasons.length, 3);
});

test('tệp nạp lỗi không bị đếm thêm ở vấn đề chất lượng', () => {
  const h = libraryHealth(q([['a', { level: 'high', code: 'no_text', message: 'không có chữ' }]]), [doc('a', { failed: true })]);
  assert.deepEqual([h.attention, h.failed, h.quality, h.rows[0].reasons.length], [1, 1, 0, 1]);
});

test('cặp trùng: hai tài liệu, không lặp lại thành vấn đề chất lượng', () => {
  const dup = { level: 'high', code: 'duplicate_doc', message: 'trùng' };
  const near = { level: 'medium', code: 'near_duplicate_docs', message: 'trùng đoạn' };
  const h = libraryHealth(q([['a', dup, near], ['b', dup]], [{ a: 'a', b: 'b', a_id: 'a', b_id: 'b', score: 1 }]), [doc('a'), doc('b')]);
  assert.deepEqual([h.attention, h.rows.length, h.duplicates.length], [2, 0, 1]);
});
