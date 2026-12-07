import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { progressLabel } from '../src/studio/utils/progress.ts';
import { savedConflicts } from '../src/studio/utils/libraryHealth.ts';

const readSrc = (rel) => readFileSync(new URL(`../src/studio/${rel}`, import.meta.url), 'utf8');

test('DS-07: progressLabel phản ánh trung thực trạng thái FAILED/NO_EVIDENCE và fallback kế hoạch', () => {
  assert.equal(progressLabel({ stage: 'task_completed', task_id: 'T1', status: 'FAILED' }), 'Nhiệm vụ 1: không hoàn thành');
  assert.equal(progressLabel({ stage: 'task_completed', task_id: 'T2', status: 'NO_EVIDENCE' }), 'Nhiệm vụ 2: chưa thấy căn cứ');
  assert.equal(progressLabel({ stage: 'task_completed', task_id: 'T3', status: 'COMPLETE' }), 'Nhiệm vụ 3: xong');
  assert.equal(
    progressLabel({ stage: 'validated_plan_handoff', verification_valid: false }),
    'Dùng kế hoạch dự phòng để giao việc cho các tác tử',
  );
  assert.equal(
    progressLabel({ stage: 'validated_plan_handoff', verification_valid: true }),
    'Kế hoạch đạt, giao việc cho các tác tử',
  );
});

test('DS-18: savedConflicts không xóa cảnh báo mâu thuẫn cũ khi báo cáo mới bị ERROR hoặc chưa xét', () => {
  const older = {
    source_ids: ['a', 'b'],
    pairs: [{ pair_id: 'p1', a: { source_id: 'a' }, b: { source_id: 'b' } }],
    results: { p1: { verdict: 'CONTRADICTION' } },
  };
  const newerError = {
    source_ids: ['a', 'b'],
    pairs: [{ pair_id: 'p1', a: { source_id: 'a' }, b: { source_id: 'b' } }],
    results: { p1: { verdict: 'ERROR' } },
  };
  const newerConsistent = {
    source_ids: ['a', 'b'],
    pairs: [{ pair_id: 'p1', a: { source_id: 'a' }, b: { source_id: 'b' } }],
    results: { p1: { verdict: 'CONSISTENT' } },
  };
  assert.deepEqual(savedConflicts([newerError, older]), [{ a_id: 'a', b_id: 'b' }]);
  assert.deepEqual(savedConflicts([newerConsistent, older]), []);
});

test('DS-13, DS-14, DS-15, DS-16, DS-19, DS-20: hợp đồng state/guard trong các component Studio đã được khóa chặt', () => {
  const composer = readSrc('components/ComposerView.tsx');
  assert.match(composer, /targetId\s*=\s*reportId\.current/);
  assert.match(composer, /if\s*\(mine\s*===\s*session\.current\)\s*reportId\.current\s*=\s*created\.report_id/);

  const tasks = readSrc('components/TasksView.tsx');
  assert.match(tasks, /replace\(',', '\.'\)/);
  assert.match(tasks, /Number\.isFinite\(parsedDays\)/);

  const orgWiz = readSrc('components/OrgWizard.tsx');
  assert.match(orgWiz, /const detail = await getSpace\(r\.space_id\)/);
  assert.match(orgWiz, /Không tải được danh sách phòng ban/);

  const checklist = readSrc('components/ChecklistView.tsx');
  assert.match(checklist, /run\(checked\.length > 0 && \(checked\.length < reqs\.length \|\| errors > 0\)\)/);

  const consistency = readSrc('components/ConsistencyView.tsx');
  assert.match(consistency, /judge\(checked\.length > 0 && checked\.length < pairs\.length\)/);

  const evalView = readSrc('components/EvaluationView.tsx');
  assert.match(evalView, /runRef\.current\s*=\s*st;/);

  const playground = readSrc('components/RetrievalPlaygroundModal.tsx');
  assert.match(playground, /const seq = \+\+reqSeq\.current/);
  assert.match(playground, /if \(seq !== reqSeq\.current\) return;/);
  assert.match(playground, /if \(seq === reqSeq\.current\) setIsLoading\(false\)/);
});
