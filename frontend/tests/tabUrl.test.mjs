import test from 'node:test';
import assert from 'node:assert/strict';
import { safeNext, searchForTab, tabFromSearch } from '../src/studio/utils/tabUrl.ts';

test('trang theo URL, giá trị lạ về Không gian làm việc', () => {
  assert.equal(tabFromSearch('?tab=toolkit'), 'toolkit');
  assert.equal(tabFromSearch('?tab=<script>'), 'orchestration');
  assert.equal(searchForTab('?a=1', 'office'), '?a=1&tab=office');
  assert.equal(searchForTab('?tab=office', 'orchestration'), '');
});

test('sau đăng nhập không chuyển ra trang lạ', () => {
  assert.equal(safeNext('/studio?tab=office'), '/studio?tab=office');
  for (const bad of [null, 'https://la.vn', '//la.vn', '/studio.la.vn', '/\\\\la.vn', 'javascript:alert(1)']) assert.equal(safeNext(bad), '/studio');
});
