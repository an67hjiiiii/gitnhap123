import assert from 'node:assert/strict';
import test from 'node:test';
import { checkFile, clearDone, dropUpload, enqueue, getUploads, resetUploads, startUpload } from '../src/studio/utils/uploadQueue.ts';

const f = (name, size = 10) => ({ name, size });
const states = () => getUploads().map(i => `${i.name}:${i.state}`);

test('kiểm tra tệp trước khi gửi', () => {
  assert.equal(checkFile(f('a.PDF'), 20), '');
  assert.match(checkFile(f('a.exe'), 20), /Định dạng/);
  assert.match(checkFile(f('pdf'), 20), /Định dạng/);
  assert.match(checkFile(f('a.pdf', 0), 20), /rỗng/);
  assert.match(checkFile(f('a.pdf', 20_000_001), 20), /20 MB/);
});

test('lỗi không chặn tệp sau, thử lại được, trùng tên phải hỏi, tệp sai không gửi', async () => {
  resetUploads();
  let broken = true;
  const sent = [];
  await enqueue([f('a.pdf'), f('hong.pdf'), f('CU.pdf'), f('x.exe'), f('b.pdf'), f('B.pdf')], 'w', ['cu.pdf'], 20, async x => {
    sent.push(x.name);
    if (x.name === 'hong.pdf' && broken) throw new Error('Máy chủ bận');
  });
  assert.deepEqual(states(), ['a.pdf:done', 'hong.pdf:fail', 'CU.pdf:same', 'x.exe:bad', 'b.pdf:done', 'B.pdf:same']);
  assert.deepEqual(sent, ['a.pdf', 'hong.pdf', 'b.pdf']);
  assert.equal(getUploads()[1].error, 'Máy chủ bận');
  broken = false;
  await startUpload(getUploads()[1].key);
  await startUpload(getUploads()[2].key);
  await startUpload(getUploads()[3].key); // tệp sai: không được gửi
  assert.deepEqual(sent, ['a.pdf', 'hong.pdf', 'b.pdf', 'hong.pdf', 'CU.pdf']);
  clearDone('khác');
  assert.equal(getUploads().length, 6);
  clearDone('w');
  assert.equal(getUploads().length, 0);
});

test('đổi tài khoản giữa chừng: tệp cũ không hiện lại, tệp đang chờ không gửi', async () => {
  resetUploads();
  let release;
  const sent = [];
  const p = enqueue([f('a.pdf'), f('b.pdf')], 'w', [], 20, x => { sent.push(x.name); return new Promise(r => { release = r; }); });
  dropUpload(getUploads()[0].key);
  assert.equal(getUploads().length, 2, 'đang gửi thì không bỏ được');
  resetUploads();
  release();
  await p;
  assert.deepEqual(getUploads(), []);
  assert.deepEqual(sent, ['a.pdf']);
});
