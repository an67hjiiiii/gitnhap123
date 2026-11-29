import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const STUDIO_DIR = path.resolve(import.meta.dirname, '..', 'src', 'studio');

test('Ô tài liệu trong không gian không có ô tích: luôn hỏi trên mọi tài liệu', () => {
  for (const f of ['WorkspaceContext.tsx', 'Workspace.tsx']) {
    const src = fs.readFileSync(path.join(STUDIO_DIR, 'components', f), 'utf8');
    assert.doesNotMatch(src, /onPick|cx-kb-chk/);
  }
});

test('ResultsHub không đưa noteText vào dependency của loadReview (tránh gọi lại 3 API)', () => {
  const src = fs.readFileSync(path.join(STUDIO_DIR, 'components', 'ResultsHub.tsx'), 'utf8');
  assert.match(src, /noteTextRef/);
  assert.match(src, /noteTextRef\.current\(n\)/);
  assert.doesNotMatch(src, /\[spaceId,\s*noteText\]/);
});

test('SavedResultsView không gắn onClick lên thẻ li lồng button', () => {
  const src = fs.readFileSync(path.join(STUDIO_DIR, 'components', 'SavedResultsView.tsx'), 'utf8');
  assert.match(src, /<button[\s\S]*className="sav-row-main"/);
  assert.doesNotMatch(src, /<li[\s\S]{0,220}onClick=/);
});

test('ForgotPasswordPage kết nối API thật thay vì thông báo giả', () => {
  const src = fs.readFileSync(path.join(STUDIO_DIR, 'pages', 'ForgotPasswordPage.tsx'), 'utf8');
  assert.match(src, /requestPasswordReset/);
  assert.match(src, /completePasswordReset/);
  assert.doesNotMatch(src, /chưa được kết nối API/);
});
