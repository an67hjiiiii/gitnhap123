import test from 'node:test';
import assert from 'node:assert/strict';
import { libraryHealth, savedConflicts, troubles } from '../src/studio/utils/libraryHealth.ts';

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

const pair = (a, b, o = {}) => ({ a, b, a_id: a, b_id: b, score: 1, ...o });

test('6 bản giống nhau là 1 nhóm, không phải 15 cặp', () => {
  const ids = ['a', 'b', 'c', 'd', 'e', 'f'];
  const h = libraryHealth(q(ids.map(i => [i]), ids.flatMap((a, i) => ids.slice(i + 1).map(b => pair(a, b)))), ids.map(i => doc(i)));
  assert.deepEqual([h.duplicates.length, h.duplicates[0].names.length, h.attention], [1, 6, 6]);
});

test('hai nhóm rời được nối khi có cặp bắc cầu', () => {
  const h = libraryHealth(q([['a'], ['b'], ['c'], ['d']], [pair('a', 'b'), pair('c', 'd'), pair('b', 'c')]), ['a', 'b', 'c', 'd'].map(i => doc(i)));
  assert.deepEqual([h.duplicates.length, h.duplicates[0].names.length], [1, 4]);
});

test('cùng mẫu khác số liệu không phải bản trùng', () => {
  const near = { level: 'medium', code: 'near_duplicate_docs', message: 'x' };
  const h = libraryHealth(q([['a', near], ['b', near]], [pair('a', 'b', { numbers_differ: true })]), [doc('a'), doc('b')]);
  assert.deepEqual([h.attention, h.duplicates.length, h.template], [0, 0, 2]);
});

test('mỗi tài liệu một câu dễ hiểu, lỗi nặng đứng trước, số khớp với số cần xem', () => {
  const docs = [doc('a'), doc('b'), doc('c'), doc('d', { failed: true }), doc('e', { typed: false }), doc('ok')];
  const near = { level: 'medium', code: 'near_duplicate_docs', message: 'Có đoạn gần như trùng hoàn toàn với: a.pdf, b.pdf' };
  const h = libraryHealth(q([['c', near], ['d', { level: 'high', code: 'no_text', message: 'không có chữ' }]], [{ a: 'a', b: 'b', a_id: 'a', b_id: 'b', score: 1 }]), docs);
  const t = troubles(h, docs);
  assert.deepEqual(t.map(x => [x.id, x.bad, x.text]), [
    ['d', true, 'Không đọc được'], ['a', false, 'Giống b'], ['b', false, 'Giống a'], ['c', false, 'Có đoạn giống a và 1 tệp'], ['e', false, 'Chưa rõ loại tài liệu']]);
  assert.equal(t.length, h.attention);
});

test('báo giá 103 từ không bị coi là lỗi, kể cả khi máy chủ bản cũ xếp nặng; 3 từ thì báo rõ số từ', () => {
  const few = n => ({ level: 'high', code: 'too_short', message: `Chỉ đọc được ${n} từ; tệp có thể trống.` });
  const docs = [doc('gia'), doc('ghi')];
  const h = libraryHealth(q([['gia', few(103)], ['ghi', few(3)]]), docs);
  assert.deepEqual(troubles(h, docs).map(x => [x.id, x.text]), [['ghi', 'Chỉ đọc được 3 từ']]);
  assert.equal(h.short, 1);
});

test('năm lỗi mới: mỗi tệp một câu, một việc, nặng trước; nhiều lỗi thì lấy lỗi nặng nhất', () => {
  const i = (code, level, message, o = {}) => ({ code, level, message, ...o });
  const docs = ['thieu', 'scan', 'hinh', 'vo', 'cu', 'moi', 'x', 'y', 'ky', 'ok'].map(d => doc(d));
  const h = libraryHealth(q([
    ['thieu', i('pages_unread', 'medium', 'Trang 5, 8 không đọc được chữ (có thể là ảnh scan); AI đang bỏ sót phần này.')],
    ['scan', i('pages_unread', 'high', 'Trang 1, 2 và 4 trang khác không đọc được chữ (x).'), i('pages_picture', 'medium', '5/10 trang chủ yếu là hình; AI chưa xem được hình.')],
    ['hinh', i('pages_picture', 'medium', '12/30 trang chủ yếu là hình; AI chưa xem được hình.')],
    ['vo', i('garbled', 'high', 'Chữ bị vỡ')],
    ['cu', i('replaced', 'medium', 'Bị thay thế/bãi bỏ bởi 05/2026/QĐ (văn bản đó không nêu ngày hiệu lực).', { other_id: 'moi' })],
    ['ky', i('encoding', 'high', 'Có 3 ký tự lỗi')], ['ok', i('pages_picture', 'low', '1/30 trang chủ yếu là hình')],
  ]), docs);
  const t = troubles(h, docs, [{ a_id: 'x', b_id: 'y' }, { a_id: 'ok', b_id: 'da-xoa' }]);
  assert.deepEqual(t.map(x => [x.id, x.bad, x.text, x.act]), [
    ['vo', true, 'Chữ bị vỡ, khó đọc', 'reload'], ['ky', true, 'Có ký tự bị lỗi', 'reload'],
    ['scan', true, 'Trang 1, 2 và 4 trang khác không đọc được', 'reload'],
    ['cu', false, 'Đã bị thay bởi 05/2026/QĐ', 'compare'],
    ['x', false, 'Khác số liệu với y', 'conflict'], ['y', false, 'Khác số liệu với x', 'conflict'],
    ['thieu', false, 'Trang 5, 8 không đọc được', 'reload'], ['hinh', false, '12 trang chủ yếu là hình', 'profile']]);
  assert.equal(t.find(x => x.id === 'cu').other, 'moi');
});

test('mâu thuẫn đã lưu: theo duyệt của người, báo cáo mới thay kết luận cũ, dữ liệu lạ không làm hỏng trang', () => {
  const pair = (id, a, b) => ({ pair_id: id, a: { source_id: a }, b: { source_id: b } });
  const moi = { source_ids: ['a', 'b'], pairs: [pair('P1', 'a', 'b')], results: { P1: { verdict: 'CONTRADICTION' } }, review: { P1: 'CONSISTENT' } };
  const cu = { source_ids: ['a', 'b', 'c'], pairs: [pair('P1', 'a', 'b'), pair('P2', 'b', 'c'), pair('P3', 'c', 'c')], results: { P1: { verdict: 'CONTRADICTION' }, P2: { verdict: 'CONTRADICTION' }, P3: { verdict: 'CONTRADICTION' } } };
  assert.deepEqual(savedConflicts([moi, cu]), [{ a_id: 'b', b_id: 'c' }]);
  assert.deepEqual(savedConflicts([null, {}, { pairs: 'x' }]), []);
});
