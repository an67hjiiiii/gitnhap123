import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'vite';

const vite = await createServer({ configFile: false, logLevel: 'error', appType: 'custom', server: { middlewareMode: true, hmr: false, ws: false, watch: null }, optimizeDeps: { noDiscovery: true, include: [] } });
const { orgTerms, uploadScopes, canChangeClass } = await vite.ssrLoadModule('/src/studio/services/api.ts');
test.after(() => vite.close());

const t = orgTerms({ preset: 'business', unit_count: 2 });
const unit = (department_id, name, n) => ({ department_id, name, counts: { DEPARTMENT: n, RESTRICTED: n - 1 } });

test('Ban giám đốc chọn được từng phòng, mỗi dòng gửi đúng phòng', () => {
  const aud = { counts: { COMPANY: 9, DEPARTMENT: null, RESTRICTED: null, SECRET: 2 }, total: 9, unit_name: null, units: [unit('d1', 'Kinh doanh', 5), unit('d2', 'Phòng Nhân sự', 4)] };
  const list = uploadScopes(t, 'EXECUTIVE', aud);
  assert.equal(list.filter(s => s.off).length, 0);
  const sale = list.find(s => s.key === 'DEPARTMENT:d1');
  assert.deepEqual([sale.department_id, sale.title], ['d1', 'Mọi người trong phòng Kinh doanh']);
  assert.match(sale.note, /^5 người/);
  assert.equal(list.find(s => s.key === 'DEPARTMENT:d2').title, 'Mọi người trong Phòng Nhân sự');
});

test('chưa biết danh sách phòng thì chưa cho chọn mức của phòng', () => {
  assert.deepEqual(uploadScopes(t, 'EXECUTIVE', null).filter(s => s.off).map(s => s.classification).sort(), ['DEPARTMENT', 'RESTRICTED']);
});

test('nhân viên chưa thuộc phòng nào thì không chọn được mức của phòng', () => {
  const list = uploadScopes(t, 'STAFF', { counts: { COMPANY: 9, DEPARTMENT: null, RESTRICTED: null }, total: 9, unit_name: null, units: [] });
  assert.ok(list.find(s => s.classification === 'DEPARTMENT').off);
  assert.ok(!list.some(s => s.classification === 'SECRET'));
});

test('Trưởng phòng không đổi được mức tài liệu do Ban giám đốc đăng', () => {
  const me = { level: 'MANAGER', department_id: 'd1' };
  const doc = { mine: false, department_id: 'd1', current: 'RESTRICTED' };
  assert.equal(canChangeClass(me, doc, 'DEPARTMENT', null), true);
  assert.equal(canChangeClass(me, { ...doc, by_executive: true }, 'DEPARTMENT', null), false);
  // tài liệu chung chưa gắn phòng của người khác: không kéo về phòng mình được
  assert.equal(canChangeClass(me, { ...doc, department_id: null, current: 'COMPANY' }, 'DEPARTMENT', null), false);
});
