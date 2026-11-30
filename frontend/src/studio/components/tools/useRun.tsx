// Tự lưu kết quả của kỹ năng vào Kết quả & công việc, mở lại được, và gợi ý bước tiếp theo.
// Chỉ lưu ở không gian cá nhân: nội dung tổ chức không được giữ lại sau khi rời đi (máy chủ cũng chặn).
import React, { useEffect, useRef, useState } from 'react';
import { AlertCircle, ArrowRight, Check, CircleSlash } from 'lucide-react';
import { canSaveReports, getReport, saveReport, updateReport } from '../../services/api';
import { adoptPending } from '../../utils/pendingReport';
import '../../styles/skills-2026.css';
import { NEXT, SKILL_NAME } from '../../utils/skillNames';

export type Run = { status: 'idle' | 'saving' | 'saved' | 'error' | 'org'; error: string; opened: string; saveNow: () => Promise<void>; adopt: (id: string) => void };
type Opts = {
  tool: string;                         // khóa "bộ:id"
  ready: boolean;                       // đã có kết quả trọn vẹn (không lưu bản đang chạy dở)
  title: string;
  state: Record<string, unknown>;       // đủ để dựng lại màn hình
  ids?: string[];                       // tài liệu đã dùng
  restore?: (state: any, ids: string[]) => void;
  hold?: boolean;                       // đang chạy tiếp trên cùng kết quả: giữ một bản, không tạo bản mới
  kind?: string; payload?: Record<string, unknown>; workspaceId?: string | number | null;  // năm kỹ năng có loại báo cáo riêng
};

export function useRun({ tool, ready, title, state, ids = [], restore, kind = 'skill', payload, workspaceId, hold }: Opts): Run {
  const [status, setStatus] = useState<Run['status']>('idle');
  const [error, setError] = useState('');
  const [opened, setOpened] = useState('');
  const id = useRef('');
  const mine = useRef(canSaveReports());  // lúc mở kỹ năng đang ở không gian cá nhân? đổi không gian giữa chừng không được lưu lẫn
  const last = useRef('');       // nội dung đã nằm ở máy chủ
  const skip = useRef(false);    // vừa mở bản đã lưu: nội dung đầu tiên chính là bản đó
  const chain = useRef<Promise<void>>(Promise.resolve());
  const body = JSON.stringify(payload ?? { tool, source_ids: ids, state });
  const now = useRef({ body, title, ready }); now.current = { body, title, ready };

  const push = () => {
    // nối tiếp: hai lần lưu gần nhau không được tạo hai bản
    chain.current = chain.current.then(async () => {
      const { body: b, title: t, ready: ok } = now.current;
      if (!ok || b === last.current) return;
      if (!mine.current || !canSaveReports()) { setStatus('org'); return; }
      setStatus('saving');
      try {
        const p = JSON.parse(b), name = t.slice(0, 190);
        if (id.current) await updateReport(id.current, p);
        else id.current = (await saveReport({ kind, title: name, workspace_id: typeof workspaceId === 'string' && workspaceId.startsWith('ws_') ? workspaceId : null, payload: p })).report_id;
        last.current = b; setStatus('saved'); setError('');
      } catch (e: any) { setStatus('error'); setError(e.message || 'Chưa lưu được.'); }
    });
    return chain.current;
  };
  const adopt = (rid: string) => { id.current = rid; skip.current = true; };

  useEffect(() => {
    if (kind !== 'compare' && !(kind === 'skill' && restore)) return;  // năm loại báo cáo riêng tự mở qua SavedReportsSelect
    const rid = adoptPending(kind, tool);
    if (!rid) return;
    adopt(rid);
    if (!restore) return;
    getReport(rid).then(r => { restore(r.payload.state, r.payload.source_ids ?? []); setOpened(r.title); }).catch(e => { setStatus('error'); setError(`Chưa mở được kết quả đã lưu: ${e.message}`); });
  }, []);

  useEffect(() => {
    if (!ready) { if (!skip.current && !hold) { id.current = ''; last.current = ''; setStatus(s => (s === 'error' ? s : 'idle')); } return; }
    if (skip.current) { skip.current = false; last.current = body; setStatus('saved'); return; }
    if (body === last.current) return;
    const t = window.setTimeout(() => { void push(); }, 700);
    return () => window.clearTimeout(t);
  }, [ready, body]);
  // rời trang trước khi hết 0,7 giây: vẫn lưu
  useEffect(() => () => { if (now.current.ready && !skip.current && now.current.body !== last.current) void push(); }, []);

  return { status, error, opened, saveNow: () => push(), adopt };
}

/** Dải dưới kết quả: đã tự lưu chưa, làm gì tiếp. */
export const RunBar: React.FC<{ run: Run; tool: string; seed?: string; children?: React.ReactNode }> = ({ run, tool, seed, children }) => {
  if (run.status === 'idle') return null;
  const go = (tab: string) => window.dispatchEvent(new CustomEvent('oq-go', { detail: tab }));
  const open = (key: string) => { const [pack, id] = key.split(':'); window.dispatchEvent(new CustomEvent('oq-open-tool', { detail: { pack, id, seed } })); };
  return <section className="rb" aria-label="Kết quả và bước tiếp theo">
    <p className={`rb-s is-${run.status}`} role="status">
      {run.status === 'saving' ? <><i className="spin is-dark" />Đang lưu…</>
        : run.status === 'saved' ? <><Check size={16} />{run.opened ? 'Đang mở bản đã lưu' : 'Đã tự lưu'}<button type="button" onClick={() => go('results')}>Xem ở Kết quả</button></>
        : run.status === 'org' ? <><CircleSlash size={16} />Không gian tổ chức không lưu kết quả, hãy xuất tệp nếu cần giữ</>
        : <><AlertCircle size={16} />{run.error}<button type="button" onClick={() => void run.saveNow()}>Thử lưu lại</button></>}
    </p>
    <div className="rb-n">{children}{(NEXT[tool] ?? []).map(k => k === 'composer'
      ? <button key={k} type="button" className="rb-b" onClick={() => go('composer')}>Soạn thảo AI<ArrowRight size={15} /></button>
      : <button key={k} type="button" className="rb-b" onClick={() => open(k)}>{SKILL_NAME[k]}<ArrowRight size={15} /></button>)}</div>
  </section>;
};
