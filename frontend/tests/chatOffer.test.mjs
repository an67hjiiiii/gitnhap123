import test from 'node:test';
import assert from 'node:assert/strict';
import { chatOffer, FITS, NEXT, SKILL_NAME } from '../src/studio/utils/skillNames.ts';

test('câu hỏi nội dung thường không bị mời dùng kỹ năng dù mô hình chọn nhầm', () => {
  for (const [q, k] of [['Khóa ngoại khác khóa chính thế nào?', 'education:roster'], ['Giá trị hợp đồng là bao nhiêu?', 'legal_admin:contract'], ['Ai là bên A trong hợp đồng?', 'legal_admin:contract'],
    ['Ngân sách marketing năm sau', 'legal_admin:dossier'], ['Khóa chính là gì?', null], ['Giờ làm việc mấy giờ', 'education:lookup']]) assert.equal(chatOffer(q, k), false, q);
});

test('đúng việc thì mời', () => {
  for (const [q, k] of [['nghỉ 4 ngày thì trình ai', 'business_hr:approval'], ['soát hợp đồng xem có bẫy gì', 'legal_admin:contract'], ['tôi đủ tiêu chuẩn thưởng Tết chưa', 'general:conditions'],
    ['làm thêm 10 tiếng được bao nhiêu tiền', 'business_hr:pay'], ['muốn hoãn thi thì lần lượt làm những gì', 'general:procedure']]) assert.equal(chatOffer(q, k), true, q);
});

test('mọi kỹ năng có tên, loại tài liệu và bước tiếp theo hợp lệ', () => {
  const keys = Object.keys(SKILL_NAME);
  assert.equal(keys.length, 16);
  for (const k of keys) { assert.ok(FITS[k]?.length, k); assert.ok(NEXT[k]?.every(n => n === 'composer' || SKILL_NAME[n]), k); assert.ok(!NEXT[k].includes(k), k); }
});
