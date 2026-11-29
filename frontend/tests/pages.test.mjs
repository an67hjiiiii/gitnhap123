import assert from 'node:assert/strict';
import test from 'node:test';
import { canView, forgetPages, lengthLabel, pageOf, partLabel, rememberPages } from '../src/studio/utils/pages.ts';
import { citeLabel, inlineCites, inlineCiteTokens } from '../src/studio/utils/citations.ts';

const id = 'src_0123456789abcdef';
const docs = [{ id, source_file: 'Lecture 6 - Perf.pdf' }, { id: 'src_bbbbbbbbbbbbbbbb', source_file: 'Quy_che.docx' }];

test('PDF ghi trang, tài liệu không có trang ghi đoạn', () => {
  forgetPages();
  assert.equal(partLabel(`${id}_c0011`), 'đoạn 12');
  rememberPages(id, { name: 'Lecture 6 - Perf.pdf', pages: 80, of: [1, 2, 2, 5], file: 'pdf', secret: false });
  assert.equal(citeLabel(`${id}_c0002`, docs), 'Lecture 6 - Perf · trang 2');
  assert.equal(citeLabel(`${id}_c0003`, docs), 'Lecture 6 - Perf · trang 5');
  assert.equal(citeLabel('src_bbbbbbbbbbbbbbbb_c0004', docs), 'Quy che · đoạn 5');
  assert.equal(pageOf(`${id}_c0099`), undefined);
  assert.equal(partLabel(`${id}_c0099`), 'đoạn 100');
  assert.equal(canView(id), true);
  assert.equal(canView('src_bbbbbbbbbbbbbbbb'), false);
});

test('trích dẫn trong câu: hai đoạn cùng trang chỉ ghi một lần, không lặp tên tệp', () => {
  assert.equal(inlineCites(`Ý một [${id}_c0001] [${id}_c0002].`, docs), 'Ý một (trang 2).');
  assert.equal(inlineCites(`Theo Lecture 6 - Perf.pdf [${id}_c0003] và [src_bbbbbbbbbbbbbbbb_c0000].`, docs), 'Theo Lecture 6 - Perf.pdf (trang 5) và (Quy che · đoạn 1).');
  assert.match(inlineCiteTokens(`Ý [${id}_c0003].`, docs), /\[\[cite:src_0123456789abcdef_c0003\|trang 5\]\]/);
});

test('độ dài và quên dữ liệu khi đổi tài khoản', () => {
  assert.equal(lengthLabel({ page_count: 80, chunks_count: 82 }), '80 trang');
  assert.equal(lengthLabel({ page_count: null, chunks_count: 3 }), '3 đoạn');
  forgetPages();
  assert.equal(pageOf(`${id}_c0003`), undefined);
});
