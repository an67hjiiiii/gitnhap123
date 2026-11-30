import test from 'node:test';
import assert from 'node:assert/strict';
import { money, namedDoc, nearest, parseSay } from '../src/studio/utils/say.ts';

test('tiền: triệu, tỷ, k, số đầy đủ; không có thì thôi', () => {
  assert.equal(money('tạm ứng 20 triệu'), '20.000.000');
  assert.equal(money('mua 1,5 tỷ'), '1.500.000.000');
  assert.equal(money('300k'), '300.000');
  assert.equal(money('5.000.000 đồng'), '5.000.000');
  assert.equal(money('mua máy in 8tr'), '8.000.000');
  assert.equal(money('nghỉ 4 ngày'), undefined);
  assert.equal(money('năm 2026'), undefined);
});

test('đơn nghỉ: tách số ngày, báo trước, phép còn, thâm niên', () => {
  const s = parseSay('tôi làm 3 năm, còn 8 ngày phép, xin nghỉ 2 ngày, báo trước 5 ngày');
  assert.deepEqual([s.kind, s.days, s.notice, s.left, s.years], ['leave', '2', '5', '8', '3']);
});

test('câu ngắn và số viết chữ', () => {
  assert.equal(parseSay('Nghỉ 4 ngày thì trình ai?').days, '4');
  assert.equal(parseSay('xin nghỉ hai ngày').days, '2');
  assert.equal(parseSay('nghỉ phép thì sao').days, undefined);
  assert.equal(parseSay('đơn tạm ứng 20 triệu thuộc thẩm quyền ai').kind, 'advance');
  assert.equal(parseSay('mua máy in 8 triệu thì sếp nào ký').kind, 'purchase');
});

test('làm thêm: giờ và loại ngày', () => {
  const s = parseSay('làm thêm 10 tiếng cuối tuần được bao nhiêu tiền');
  assert.deepEqual([s.kind, s.hours, s.dayType], ['overtime', '10', 'rest']);
});

test('số câu hỏi: về lựa chọn gần nhất', () => {
  assert.equal(nearest(parseSay('ra giúp 12 câu kiểm tra').count, [5, 8, 10, 15], 8), 10);
  assert.equal(nearest(undefined, [5, 8], 8), 8);
});

test('gọi tên tài liệu: đủ rõ mới chọn, mơ hồ thì thôi', () => {
  const docs = [{ source_file: 'Hop_dong_dich_vu_MAU.md' }, { source_file: 'Hop_dong_thue_nha.docx' }, { source_file: 'Noi_quy.md' }];
  assert.equal(namedDoc('soát hợp đồng thuê nhà giúp tôi', docs)?.source_file, 'Hop_dong_thue_nha.docx');
  assert.equal(namedDoc('soát hợp đồng này', docs), undefined);
  assert.equal(namedDoc('xin chào', docs), undefined);
});
